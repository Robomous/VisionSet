"""The admission record of every shipped curated checkpoint on every runtime.

Each record is derived from the curated entry and its manifest. An admitted
entry's files must be pinned, in trusted formats, and weigh something; a
runtime nothing records a run on is stated as such. The records are published
in docs/content/architecture/backend/admission-record.md, and this file holds
that table to them.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.inference.test_curated_admission import ENTRIES, REPO_ROOT, backend_manifests

from visionset.kernel.domain import (
    AdmissionState,
    ArtifactFile,
    ArtifactManifest,
    CuratedModel,
    EvidenceVerdict,
)
from visionset.kernel.domain.admission_record import (
    PICKLE_FORMATS,
    TRUSTED_FORMATS,
    AdmissionRecord,
    RuntimeEvidence,
    admission_records,
)
from visionset.kernel.domain.inference import OFFERED_DEVICES

DOCS = REPO_ROOT / "docs/content/architecture/backend/admission-record.md"

MANIFESTS = backend_manifests()
RECORDS = admission_records(ENTRIES, MANIFESTS)
ADMITTED = [record for record in RECORDS if record.verdict.state is AdmissionState.ADMITTED]


def record_id(record: AdmissionRecord) -> str:
    return f"{record.model_id}@{record.runtime}"


def test_every_entry_has_one_record_per_offered_runtime() -> None:
    assert ADMITTED, "no admitted record; an empty catalog would pass every case below"
    keys = [(record.model_id, record.runtime) for record in RECORDS]
    assert len(keys) == len(set(keys))
    for entry in ENTRIES:
        runtimes = {record.runtime for record in RECORDS if record.model_id == entry.model_id}
        assert set(OFFERED_DEVICES) <= runtimes, entry.model_id


@pytest.mark.parametrize("record", ADMITTED, ids=record_id)
def test_an_admitted_record_rests_on_pinned_trusted_weights(record: AdmissionRecord) -> None:
    assert record.has_manifest
    assert record.all_files_pinned
    assert record.formats <= TRUSTED_FORMATS
    assert not record.formats & PICKLE_FORMATS
    assert record.weight_bytes > 0
    assert record.weights_license is EvidenceVerdict.PERMITTED
    assert record.findings == ()


@pytest.mark.parametrize("record", RECORDS, ids=record_id)
def test_a_runtime_without_a_recorded_run_is_never_admitted_on_it(record: AdmissionRecord) -> None:
    manifest = MANIFESTS.get((record.model_id, record.revision))
    recorded = manifest is not None and record.runtime in manifest.runtimes
    assert (record.runtime_evidence is RuntimeEvidence.RECORDED) is recorded
    if not recorded:
        assert record.runtime_verdict.state is not AdmissionState.ADMITTED


def test_a_record_states_the_manifest_bytes_and_measures_nothing() -> None:
    for record in RECORDS:
        manifest = MANIFESTS.get((record.model_id, record.revision))
        listed = manifest.files if manifest is not None else ()
        weights = sum(one.size for one in listed if one.path.endswith((".safetensors", ".onnx")))
        assert record.weight_bytes == weights, record.model_id


def _entry(**overrides: Any) -> CuratedModel:
    admitted = next(entry for entry in ENTRIES if entry.admission.curatable)
    return admitted.model_copy(update=overrides)


def _manifest(entry: CuratedModel, *files: ArtifactFile) -> ArtifactManifest:
    return MANIFESTS[(entry.model_id, entry.model_revision)].model_copy(
        update={"files": files, "runtimes": ()}
    )


def _file(path: str, *, size: int = 10, sha256: str = "a" * 64) -> ArtifactFile:
    """Built without validation: the record re-derives what a manifest would refuse."""
    return ArtifactFile.model_construct(path=path, size=size, sha256=sha256)


def _one(entry: CuratedModel, manifest: ArtifactManifest | None) -> AdmissionRecord:
    manifests = {} if manifest is None else {(entry.model_id, entry.model_revision): manifest}
    (record,) = admission_records([entry], manifests, runtimes=["cpu"])
    return record


def test_a_valid_manifest_yields_no_finding() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file("config.json")))
    assert record.findings == ()
    assert record.formats == {"safetensors", "json"}
    assert record.weight_bytes == 10


def test_an_unpinned_file_is_a_finding() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file("c.json", sha256="")))
    assert not record.all_files_pinned
    assert record.findings == ("a listed file has no whole SHA-256",)


@pytest.mark.parametrize("suffix", sorted(PICKLE_FORMATS))
def test_a_pickle_format_is_a_finding(suffix: str) -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file(f"model.{suffix}")))
    assert record.findings == (f"untrusted file formats: {suffix}",)


def test_pickle_weights_alone_are_not_trusted_weights() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("pytorch_model.BIN")))
    assert record.weight_bytes == 0
    assert record.findings == (
        "untrusted file formats: bin",
        "no weights in a trusted format",
        "no pinned weight bytes",
    )


@pytest.mark.parametrize(
    "digest",
    [
        "a" * 64 + "\n",
        "a" * 64 + "b",
        "A" * 64,
        "a" * 63,
        "g" * 64,
    ],
    ids=["trailing-newline", "extra-character", "upper-case", "63-characters", "not-hex"],
)
def test_a_digest_that_is_not_whole_lower_case_hex_is_not_pinned(digest: str) -> None:
    """The manifest refuses each of these, upper case included, so the record never
    normalises one: a file that reaches it with such a digest is unpinned."""
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors", sha256=digest)))
    assert not record.all_files_pinned
    assert record.findings == ("a listed file has no whole SHA-256",)


@pytest.mark.parametrize("suffix", ["py", "so", "gguf"])
def test_an_untrusted_format_that_is_not_pickle_is_a_finding(suffix: str) -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file(f"x.{suffix}")))
    assert record.findings == (f"untrusted file formats: {suffix}",)


def test_a_file_with_no_suffix_is_named_as_such() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file("LICENSE")))
    assert "" in record.formats
    assert record.findings == ("untrusted file formats: (no suffix)",)


def test_a_manifest_listing_no_files_pins_nothing() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry))
    assert record.has_manifest
    assert record.file_count == 0
    assert not record.all_files_pinned
    assert record.weight_bytes == 0
    assert record.findings == ("the manifest lists no files",)


@pytest.mark.parametrize(
    "update",
    [
        {"model_id": "someone/else"},
        {"revision": "f" * 40},
        {"source": "source-revision"},
    ],
    ids=["model-id", "revision", "source-revision"],
)
def test_a_manifest_for_another_artifact_is_refused(update: dict[str, Any]) -> None:
    entry = _entry()
    manifest = _manifest(entry, _file("model.safetensors"))
    if "source" in update:
        update = {"source": manifest.source.model_copy(update={"revision": "f" * 40})}
    with pytest.raises(ValueError, match="describes"):
        _one(entry, manifest.model_copy(update=update))


def test_a_missing_manifest_is_a_finding_and_pins_nothing() -> None:
    record = _one(_entry(), None)
    assert not record.has_manifest
    assert not record.all_files_pinned
    assert record.formats == frozenset()
    assert record.weight_bytes == 0
    assert record.findings == ("no artifact manifest pins its files",)


def test_zero_weight_bytes_is_a_finding() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors", size=0)))
    assert record.findings == ("no pinned weight bytes",)


def test_a_runtime_with_no_recorded_run_says_so_and_stays_pending() -> None:
    entry = _entry()
    manifest = _manifest(entry, _file("model.safetensors")).model_copy(
        update={"runtimes": ("cpu",)}
    )
    cpu, cuda, browser = admission_records(
        [entry],
        {(entry.model_id, entry.model_revision): manifest},
        runtimes=["cpu", "cuda", "browser"],
    )
    assert cpu.runtime_evidence is RuntimeEvidence.RECORDED
    assert cpu.runtime_verdict.state is AdmissionState.ADMITTED
    assert cuda.runtime_evidence is RuntimeEvidence.NONE
    assert cuda.runtime_verdict.state is AdmissionState.PENDING
    assert cuda.runtime_verdict.reason == "no evidence for this runtime: cuda"
    assert browser.runtime == "browser"
    assert browser.runtime_verdict.state is AdmissionState.PENDING


def test_a_recorded_runtime_outside_the_requested_ones_is_not_dropped() -> None:
    entry = _entry()
    manifest = _manifest(entry, _file("model.safetensors")).model_copy(
        update={"runtimes": ("browser",)}
    )
    records = admission_records(
        [entry], {(entry.model_id, entry.model_revision): manifest}, runtimes=["cpu"]
    )
    assert [(one.runtime, one.runtime_evidence) for one in records] == [
        ("cpu", RuntimeEvidence.NONE),
        ("browser", RuntimeEvidence.RECORDED),
    ]


def test_a_recorded_run_never_admits_an_unreviewed_checkpoint() -> None:
    entry = _entry(evidence=None)
    manifest = _manifest(entry, _file("model.safetensors")).model_copy(
        update={"runtimes": ("cpu",)}
    )
    record = _one(entry, manifest)
    assert record.verdict.state is AdmissionState.UNREVIEWED
    assert record.weights_license is EvidenceVerdict.UNKNOWN
    assert record.weights_licenses == ()
    assert record.runtime_verdict.state is AdmissionState.UNREVIEWED


def test_a_denied_checkpoint_stays_denied_on_a_runtime_with_no_evidence() -> None:
    sam3 = [one for one in RECORDS if one.model_id == "facebook/sam3"]
    assert len(sam3) == len(OFFERED_DEVICES)
    for record in sam3:
        assert record.verdict.state is AdmissionState.DENIED
        assert record.runtime_evidence is RuntimeEvidence.NONE
        assert record.runtime_verdict.state is AdmissionState.DENIED, record.runtime


def test_an_unreviewed_checkpoint_with_no_evidence_for_a_runtime_is_pending() -> None:
    entry = _entry(evidence=None)
    record = _one(entry, _manifest(entry, _file("model.safetensors")))
    assert record.runtime_evidence is RuntimeEvidence.NONE
    assert record.runtime_verdict.state is AdmissionState.PENDING
    assert record.runtime_verdict.reason == "no evidence for this runtime: cpu"


def _bytes(value: int) -> str:
    return f"{value:,}" if value else "-"


def _runtime(record: AdmissionRecord) -> str:
    return "recorded" if record.runtime_evidence is RuntimeEvidence.RECORDED else "no evidence"


def rendered_table() -> list[str]:
    runtimes = list(OFFERED_DEVICES)
    lines = [
        "| Model | Revision | Verdict | Weights licence | Manifest | All pinned | Formats "
        "| Weight bytes | " + " | ".join(f"`{one}`" for one in runtimes) + " |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | "
        + " | ".join("---" for _ in runtimes)
        + " |",
    ]
    for entry in ENTRIES:
        mine = {one.runtime: one for one in RECORDS if one.model_id == entry.model_id}
        first = mine[runtimes[0]]
        licence = first.weights_license.value
        if first.weights_licenses:
            licence += " (" + ", ".join(f"`{one}`" for one in first.weights_licenses) + ")"
        cells = [
            f"`{first.model_id}`",
            f"`{first.revision}`",
            first.verdict.state.value,
            licence,
            "yes" if first.has_manifest else "no",
            "yes" if first.all_files_pinned else "no",
            ", ".join(f"`{one}`" for one in sorted(first.formats)) or "-",
            _bytes(first.weight_bytes),
            *(_runtime(mine[one]) for one in runtimes),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def test_every_runtime_a_manifest_records_is_a_column() -> None:
    assert all(record.runtime in OFFERED_DEVICES for record in RECORDS)


def test_the_published_records_are_the_derived_ones() -> None:
    expected = rendered_table()
    text = DOCS.read_text().splitlines()
    start = text.index(expected[0])
    published = text[start : start + len(expected) + 1]
    assert published[: len(expected)] == expected, f"regenerate the table in {DOCS.name}"
    assert len(published) == len(expected) or not published[-1].startswith("|"), (
        f"{DOCS.name} lists a row no record backs"
    )
