"""``visionset embed``: the vectors of a project at a terminal (#1769)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import jobs_of, ok, run, started_batch, workspace

from visionset.cli import embed as embed_command
from visionset.inference.siglip_embedder import SiglipEmbedder
from visionset.kernel.domain import (
    EmbeddingKey,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingVector,
)
from visionset.kernel.errors import InferenceConnectionNotSetUp

MODEL = EmbeddingModel(
    model_id="google/siglip2-base-patch16-224", revision="a" * 40, preprocessing_hash="p"
)
BBOX = {"type": "bbox", "x": 1.0, "y": 2.0, "width": 8.0, "height": 6.0}


class FakeEmbedder:
    """Stands for the SigLIP 2 driver: a vector is a function of the key, every call recorded."""

    requests: list[EmbeddingRequest] = []
    constructed: list[dict[str, Any]] = []
    failure: Exception | None = None

    def __init__(self, read_content: Callable[[str], bytes], **options: Any) -> None:
        self.read_content = read_content
        self.options = options
        type(self).constructed.append(options)
        self.model = MODEL

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        type(self).requests.append(request)
        if type(self).failure is not None:
            raise type(self).failure
        for key in request.expected_keys():
            digest = sha256(key.encode()).digest()
            yield EmbeddingResult(
                EmbeddingKey(key), EmbeddingVector.of(digest[i] / 255 for i in range(4))
            )


@pytest.fixture(autouse=True)
def fake_embedder(monkeypatch: pytest.MonkeyPatch) -> type[FakeEmbedder]:
    FakeEmbedder.requests = []
    FakeEmbedder.constructed = []
    FakeEmbedder.failure = None
    monkeypatch.setattr(embed_command, "SiglipEmbedder", FakeEmbedder)
    return FakeEmbedder


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def rig(root: Path, tmp_path: Path) -> tuple[str, str, str, str]:
    """A started batch of six stills; the first carries one human box and is confirmed."""
    name, batch = started_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)
    first, *_ = [
        line.split()[0] for line in ok(root, "job", "next", job, "-n", "10").splitlines()[1:]
    ]
    body = [{"asset_id": first, "label_class": "sign", "geometry": BBOX, "provenance": "human"}]
    path = tmp_path / "labels.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    ok(root, "annotation", "add", job, str(path))
    ok(root, "job", "mark", job, first, "--progress", "annotated")
    return name, batch, job, first


def _json(root: Path, *argv: str) -> dict[str, Any]:
    result = run(root, *argv, "--json")
    assert result.exit_code == 0, result.output
    document: dict[str, Any] = json.loads(result.stdout)
    return document


def _refusal(root: Path, *argv: str) -> dict[str, Any]:
    result = run(root, *argv, "--json")
    assert result.exit_code == 1, result.output
    error: dict[str, Any] = json.loads(result.stdout)["error"]
    return error


def test_run_embeds_confirmed_regions_once_and_list_reads_them_back(
    root: Path, rig: tuple[str, str, str, str], fake_embedder: type[FakeEmbedder]
) -> None:
    name, batch, _, first = rig
    embed = ("embed", "run", "-p", name, "--batch", batch)

    said = run(root, *embed, "--device", "cuda:1")
    assert said.exit_code == 0, said.output
    assert "1 subject(s): 1 computed, 0 reused, 0 excluded" in said.stdout
    assert fake_embedder.constructed == [
        {"model_id": "google/siglip2-base-patch16-224", "device": "cuda:1"}
    ]
    again = _json(root, *embed)
    assert (again["computed"], again["reused"], again["excluded"]) == (0, 1, 0)
    (outcome,) = again["outcomes"]
    assert (outcome["kind"], outcome["asset_id"]) == ("region", first)
    assert again["model"] == {
        "model_id": MODEL.model_id,
        "revision": MODEL.revision,
        "preprocessing_hash": MODEL.preprocessing_hash,
    }
    assert len(fake_embedder.requests) == 1

    header, row = ok(root, "embed", "list", "-p", name, "--batch", batch).splitlines()
    assert header.split() == ["KEY", "KIND", "ASSET", "ANNOTATION", "DIM", "STATE"]
    assert row.split()[1:3] == ["region", first]
    assert row.split()[-1] == "current"

    (item,) = _json(root, "embed", "list", "-p", name, "--asset", first)["items"]
    assert (item["dimension"], item["current"]) == (4, True)
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{6})?Z", item["created_at"])
    other_rule = _json(root, "embed", "list", "-p", name, "--asset", first, "--mask-outside")
    (stale,) = other_rule["items"]
    assert (stale["key"], stale["current"]) == (item["key"], False)


def test_run_with_assets_embeds_each_whole_image_as_well(
    root: Path, rig: tuple[str, str, str, str]
) -> None:
    name, batch, *_ = rig
    done = _json(root, "embed", "run", "-p", name, "--batch", batch, "--regions", "--assets")
    kinds = sorted(one["kind"] for one in done["outcomes"])
    assert kinds == ["asset"] * 6 + ["region"]
    assert done["computed"] == 7


def test_run_with_assets_alone_embeds_no_region(root: Path, rig: tuple[str, str, str, str]) -> None:
    name, _, _, first = rig
    done = _json(root, "embed", "run", "-p", name, "--asset", first, "--assets")
    assert [one["kind"] for one in done["outcomes"]] == ["asset"]


def test_a_selection_or_parameter_out_of_range_is_the_kernel_refusal_not_a_usage_error(
    root: Path, rig: tuple[str, str, str, str]
) -> None:
    name, batch, _, first = rig
    for command in ("run", "list"):
        for selection in ((), ("--batch", batch, "--asset", first)):
            refusal = _refusal(root, "embed", command, "-p", name, *selection)
            assert refusal["code"] == "VALIDATION_ERROR", (command, selection)
    for argv, code in (
        (("embed", "run", "--batch", batch, "--context-margin", "9"), "VALIDATION_ERROR"),
        (("dataset", "subset", "--budget", "0"), "INVALID_SUBSET_PARAMETERS"),
        (("dataset", "subset", "--budget", "501"), "INVALID_SUBSET_PARAMETERS"),
        (("dataset", "projection", "--limit", "2"), "INVALID_PROJECTION_PARAMETERS"),
        (("dataset", "projection", "--limit", "501"), "INVALID_PROJECTION_PARAMETERS"),
        (("dataset", "projection", "--k", "0"), "INVALID_PROJECTION_PARAMETERS"),
    ):
        assert _refusal(root, *argv, "-p", name)["code"] == code, argv


def test_weights_missing_from_the_cache_are_a_refusal_and_nothing_is_stored(
    root: Path, rig: tuple[str, str, str, str], fake_embedder: type[FakeEmbedder]
) -> None:
    name, batch, _, first = rig
    fake_embedder.failure = InferenceConnectionNotSetUp("its files are missing")

    result = run(root, "embed", "run", "-p", name, "--batch", batch)

    assert result.exit_code == 1
    assert _json(root, "embed", "list", "-p", name, "--asset", first)["items"] == []


def test_only_the_curated_checkpoint_is_embedded(
    root: Path, rig: tuple[str, str, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embed_command, "SiglipEmbedder", SiglipEmbedder)
    name, batch, *_ = rig
    refusal = _refusal(root, "embed", "run", "-p", name, "--batch", batch, "--model", "acme/other")
    assert refusal["code"] == "INFERENCE_CONNECTION_NOT_RUNNABLE"


def test_more_whole_images_than_one_request_allows_are_embedded_in_turns(
    root: Path,
    rig: tuple[str, str, str, str],
    fake_embedder: type[FakeEmbedder],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(embed_command, "MAX_EMBEDDING_SUBJECTS", 4)
    name, batch, *_ = rig
    done = _json(root, "embed", "run", "-p", name, "--batch", batch, "--assets")
    assert done["computed"] == 6
    assert [len(one.assets) for one in fake_embedder.requests] == [4, 2]
