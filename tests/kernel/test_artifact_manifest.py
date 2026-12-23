"""`ArtifactManifest`: an artifact that can move, is incomplete or is not admitted
cannot be described as curated."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    AdmissionEvidence,
    AdmissionState,
    ArtifactManifest,
    content_revision,
    require_distinct_identities,
)
from visionset.kernel.domain.artifact import ArtifactFile

COMMIT = "b7320756a13354e7530a63935656d35b2f91a290"
SHA = "a" * 64
OTHER_SHA = "b" * 64


def evidence(verdict: str = "permitted") -> dict[str, Any]:
    item = {
        "source": "https://example.org/LICENSE",
        "revision": COMMIT,
        "verified_on": date(2026, 12, 3),
        "verdict": verdict,
        "license": "Apache-2.0",
    }
    return {axis: [item] for axis in AdmissionEvidence.model_fields}


def checkpoint(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "model_id": "facebook/sam2.1-hiera-base-plus",
        "revision": COMMIT,
        "kind": "checkpoint",
        "source": {
            "repository": "https://huggingface.co/facebook/sam2.1-hiera-base-plus",
            "revision": COMMIT,
        },
        "files": [
            {"path": "config.json", "size": 5705, "sha256": SHA},
            {"path": "model.safetensors", "size": 323476296, "sha256": OTHER_SHA},
        ],
        "adapter": {"name": "sam", "version": 1},
        "offers": [{"task": "segment", "prompt": "point_suggest"}],
        "runtimes": ["cpu"],
        "evidence": evidence(),
        "curated": True,
    }
    fields.update(overrides)
    return fields


def onnx(**overrides: Any) -> dict[str, Any]:
    files = [
        {"path": "encoder.onnx", "size": 10, "sha256": SHA},
        {"path": "decoder.onnx", "size": 20, "sha256": OTHER_SHA},
    ]
    tensor = {"name": "x", "dtype": "float32", "shape": ["dynamic", 3]}
    fields = checkpoint(
        model_id="robomous/efficient-sam-ti",
        revision=content_revision(ArtifactFile.model_validate(f) for f in files),
        kind="onnx",
        files=files,
        runtimes=["browser"],
        onnx={
            "opset": 17,
            "dtype": "float32",
            "execution_providers": ["wasm"],
            "graphs": [
                {"file": "encoder.onnx", "inputs": [tensor], "outputs": [tensor]},
                {"file": "decoder.onnx", "inputs": [tensor], "outputs": [tensor]},
            ],
            "conversion": {
                "checkpoint_path": "weights/model.pt",
                "checkpoint_size": 1,
                "checkpoint_sha256": SHA,
                "tool": "torch.onnx.export",
                "tool_version": "2.14.0",
                "exporter": "scripts/export.py",
            },
        },
    )
    fields.update(overrides)
    return fields


def test_an_admitted_checkpoint_and_an_onnx_conversion_are_accepted() -> None:
    """Without this, a manifest that refused everything would pass the file."""
    assert ArtifactManifest.model_validate(checkpoint()).admission.curatable
    assert ArtifactManifest.model_validate(onnx()).revision == "aaaaaaaaaaaa-bbbbbbbbbbbb"


def test_a_revision_that_can_move_is_refused() -> None:
    for revision in (
        "main",
        "HEAD",
        "v1.0",
        COMMIT[:12],
        COMMIT.upper(),
        "",
    ):
        with pytest.raises(ValidationError, match="40-character commit"):
            ArtifactManifest.model_validate(checkpoint(revision=revision))
            pytest.fail(f"{revision!r} was accepted")


def test_an_onnx_conversion_from_a_moving_source_is_refused() -> None:
    with pytest.raises(ValidationError, match="40-character commit"):
        ArtifactManifest.model_validate(onnx(source={"repository": "r", "revision": "main"}))


def test_a_checkpoint_is_its_own_source_revision() -> None:
    with pytest.raises(ValidationError, match="its own revision"):
        ArtifactManifest.model_validate(
            checkpoint(source={"repository": "r", "revision": "0" * 40})
        )


def test_an_incomplete_file_list_is_refused() -> None:
    for files in (
        [],
        [{"path": "model.safetensors", "size": 1}],
        [{"path": "model.safetensors", "size": 1, "sha256": "a" * 63}],
        [{"path": "model.safetensors", "size": 1, "sha256": "A" * 64}],
        [{"path": "model.safetensors", "size": 0, "sha256": SHA}],
        [{"path": "config.json", "size": 1, "sha256": SHA}],
    ):
        with pytest.raises(ValidationError):
            ArtifactManifest.model_validate(checkpoint(files=files))
            pytest.fail(f"{files!r} was accepted")


def test_an_executable_or_escaping_file_is_refused() -> None:
    for path in (
        "pytorch_model.bin",
        "model.pt",
        "model.ckpt",
        "weights.pkl",
        "modeling_custom.py",
        "lib.so",
        "run.sh",
        "../model.safetensors",
        "/etc/model.safetensors",
        "a\\model.safetensors",
    ):
        files = [*checkpoint()["files"], {"path": path, "size": 1, "sha256": SHA}]
        with pytest.raises(ValidationError):
            ArtifactManifest.model_validate(checkpoint(files=files))
            pytest.fail(f"{path!r} was accepted")


def test_curated_requires_admission() -> None:
    for verdict in (
        "unknown",
        "restricted",
    ):
        with pytest.raises(ValidationError, match="marked curated"):
            ArtifactManifest.model_validate(checkpoint(evidence=evidence(verdict)))
            pytest.fail(f"{verdict!r} was accepted")


def test_an_unadmitted_artifact_may_be_described_when_not_curated() -> None:
    for verdict in (
        "unknown",
        "restricted",
    ):
        manifest = ArtifactManifest.model_validate(
            checkpoint(evidence=evidence(verdict), curated=False)
        )
        assert manifest.admission.state is not AdmissionState.ADMITTED, verdict


def test_curated_has_no_default() -> None:
    fields = checkpoint()
    del fields["curated"]
    with pytest.raises(ValidationError, match="curated"):
        ArtifactManifest.model_validate(fields)


def test_an_onnx_revision_that_names_other_bytes_is_refused() -> None:
    with pytest.raises(ValidationError, match="derived from its files"):
        ArtifactManifest.model_validate(onnx(revision="aaaaaaaaaaaa-cccccccccccc"))


def test_every_onnx_file_has_one_graph_signature() -> None:
    fields = onnx()
    fields["onnx"]["graphs"] = fields["onnx"]["graphs"][:1]
    with pytest.raises(ValidationError, match="graph signature"):
        ArtifactManifest.model_validate(fields)


def test_an_onnx_manifest_states_its_graphs() -> None:
    with pytest.raises(ValidationError, match="opset, graphs and conversion"):
        ArtifactManifest.model_validate(onnx(onnx=None))


def test_a_checkpoint_manifest_lists_no_graph() -> None:
    with pytest.raises(ValidationError, match="no ONNX graph"):
        ArtifactManifest.model_validate(checkpoint(onnx=onnx()["onnx"]))


def test_offers_and_runtimes_are_distinct_and_from_the_vocabulary() -> None:
    for field, value in (
        ("offers", [{"task": "segment", "prompt": "point_suggest"}] * 2),
        ("offers", [{"task": "depth", "prompt": "point_suggest"}]),
        ("offers", [{"task": "segment", "prompt": "telepathy"}]),
        ("offers", []),
        ("runtimes", ["cpu", "cpu"]),
    ):
        with pytest.raises(ValidationError):
            ArtifactManifest.model_validate(checkpoint(**{field: value}))
            pytest.fail(f"{(field, value)!r} was accepted")


def test_a_checkpoint_may_be_verified_for_depth_and_a_conversion_never() -> None:
    depth = [{"task": "depth", "prompt": "unprompted"}]
    assert ArtifactManifest.model_validate(checkpoint(offers=depth)).offers[0].task.value == "depth"
    with pytest.raises(ValidationError, match="never verified for depth"):
        ArtifactManifest.model_validate(onnx(offers=depth))


def test_a_checkpoint_no_run_was_recorded_for_says_so_with_no_runtimes() -> None:
    assert ArtifactManifest.model_validate(checkpoint(runtimes=[])).runtimes == ()


def test_one_model_identity_is_listed_once() -> None:
    require_distinct_identities(["a/x", "a/y"])
    with pytest.raises(ValueError, match="duplicate model identity"):
        require_distinct_identities(["a/x", "a/y", "a/x"])


def test_a_path_that_is_not_its_own_normal_form_is_refused() -> None:
    for path in (
        "./model.safetensors",
        "weights//model.safetensors",
        "weights/model.safetensors/",
        "C:model.safetensors",
        "model\x00.safetensors",
        "model\n.safetensors",
    ):
        with pytest.raises(ValidationError, match="normalised path"):
            ArtifactFile(path=path, size=1, sha256=SHA)
            pytest.fail(f"{path!r} was accepted")


def test_a_path_is_kept_in_nfc() -> None:
    decomposed = "café.json"
    assert ArtifactFile(path=decomposed, size=1, sha256=SHA).path == "café.json"


def test_a_trailing_newline_is_not_part_of_a_digest_or_a_commit() -> None:
    with pytest.raises(ValidationError, match="64 lower-case"):
        ArtifactFile(path="model.safetensors", size=1, sha256=SHA + "\n")
    with pytest.raises(ValidationError, match="40-character commit"):
        ArtifactManifest.model_validate(checkpoint(revision=COMMIT + "\n"))


def test_a_suffix_is_recognised_whatever_its_case() -> None:
    graph = {"path": "graph.ONNX", "size": 1, "sha256": "c" * 64}
    with pytest.raises(ValidationError, match="no ONNX graph"):
        ArtifactManifest.model_validate(checkpoint(files=[*checkpoint()["files"], graph]))
    files = [*onnx()["files"], graph]
    revision = content_revision(ArtifactFile.model_validate(f) for f in files)
    with pytest.raises(ValidationError, match="graph signature"):
        ArtifactManifest.model_validate(onnx(files=files, revision=revision))
    weights = {"path": "w.SAFETENSORS", "size": 1, "sha256": "d" * 64}
    files = [*onnx()["files"], weights]
    revision = content_revision(ArtifactFile.model_validate(f) for f in files)
    with pytest.raises(ValidationError, match="not the checkpoint"):
        ArtifactManifest.model_validate(onnx(files=files, revision=revision))


def test_a_model_identity_differing_only_in_case_is_the_same_identity() -> None:
    with pytest.raises(ValueError, match="duplicate model identity"):
        require_distinct_identities(["Org/Model", "org/model"])
