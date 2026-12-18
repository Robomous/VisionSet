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


def test_run_embeds_the_confirmed_regions_of_a_batch_and_a_second_run_reuses_them(
    root: Path, rig: tuple[str, str, str, str], fake_embedder: type[FakeEmbedder]
) -> None:
    name, batch, _, first = rig

    done = _json(root, "embed", "run", "-p", name, "--batch", batch)
    again = _json(root, "embed", "run", "-p", name, "--batch", batch)

    assert (done["computed"], done["reused"], done["excluded"]) == (1, 0, 0)
    (outcome,) = done["outcomes"]
    assert (outcome["kind"], outcome["asset_id"], outcome["status"]) == (
        "region",
        first,
        "computed",
    )
    assert done["model"] == {
        "model_id": MODEL.model_id,
        "revision": MODEL.revision,
        "preprocessing_hash": MODEL.preprocessing_hash,
    }
    assert (again["computed"], again["reused"]) == (0, 1)
    assert len(fake_embedder.requests) == 1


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


def test_run_names_what_it_did_in_words(root: Path, rig: tuple[str, str, str, str]) -> None:
    name, batch, *_ = rig
    result = run(root, "embed", "run", "-p", name, "--batch", batch)
    assert result.exit_code == 0, result.output
    assert "1 subject(s): 1 computed, 0 reused, 0 excluded" in result.stdout


def test_an_asset_nobody_confirmed_is_left_out(root: Path, rig: tuple[str, str, str, str]) -> None:
    name, batch, job, first = rig
    ok(root, "job", "mark", job, first, "--progress", "unannotated")
    done = _json(root, "embed", "run", "-p", name, "--batch", batch)
    assert done["outcomes"] == []


def test_list_marks_a_vector_current_until_the_region_rule_changes(
    root: Path, rig: tuple[str, str, str, str]
) -> None:
    name, batch, _, first = rig
    _json(root, "embed", "run", "-p", name, "--batch", batch)

    now = _json(root, "embed", "list", "-p", name, "--asset", first)
    other_rule = _json(root, "embed", "list", "-p", name, "--asset", first, "--mask-outside")

    (item,) = now["items"]
    assert (item["kind"], item["asset_id"], item["dimension"], item["current"]) == (
        "region",
        first,
        4,
        True,
    )
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{6})?Z", item["created_at"])
    (stale,) = other_rule["items"]
    assert stale["key"] == item["key"]
    assert stale["current"] is False


def test_list_prints_a_table_with_the_key_first(root: Path, rig: tuple[str, str, str, str]) -> None:
    name, batch, _, first = rig
    _json(root, "embed", "run", "-p", name, "--batch", batch)
    result = run(root, "embed", "list", "-p", name, "--batch", batch)
    header, row = result.stdout.splitlines()
    assert header.split() == ["KEY", "KIND", "ASSET", "ANNOTATION", "DIM", "STATE"]
    assert row.split()[1:3] == ["region", first]
    assert row.split()[-1] == "current"


def test_list_of_an_asset_with_no_vectors_is_an_empty_listing(
    root: Path, rig: tuple[str, str, str, str]
) -> None:
    name, _, _, first = rig
    assert _json(root, "embed", "list", "-p", name, "--asset", first)["items"] == []


@pytest.mark.parametrize("command", ["run", "list"])
def test_a_selection_names_assets_or_a_batch_and_not_neither_or_both(
    root: Path, rig: tuple[str, str, str, str], command: str
) -> None:
    name, batch, _, first = rig
    neither = _refusal(root, "embed", command, "-p", name)
    both = _refusal(root, "embed", command, "-p", name, "--batch", batch, "--asset", first)
    assert neither["code"] == both["code"] == "VALIDATION_ERROR"


def test_a_region_rule_that_is_not_valid_is_refused(
    root: Path, rig: tuple[str, str, str, str]
) -> None:
    name, batch, *_ = rig
    refusal = _refusal(root, "embed", "run", "-p", name, "--batch", batch, "--context-margin", "9")
    assert refusal["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("budget", ["0", "501"])
def test_a_subset_budget_out_of_range_is_the_kernel_refusal_not_a_usage_error(
    root: Path, rig: tuple[str, str, str, str], budget: str
) -> None:
    name, *_ = rig
    refusal = _refusal(root, "dataset", "subset", "-p", name, "--budget", budget)
    assert refusal["code"] == "INVALID_SUBSET_PARAMETERS"


@pytest.mark.parametrize(("flag", "value"), [("--limit", "2"), ("--limit", "501"), ("--k", "0")])
def test_a_projection_parameter_out_of_range_is_the_kernel_refusal_not_a_usage_error(
    root: Path, rig: tuple[str, str, str, str], flag: str, value: str
) -> None:
    name, *_ = rig
    refusal = _refusal(root, "dataset", "projection", "-p", name, flag, value)
    assert refusal["code"] == "INVALID_PROJECTION_PARAMETERS"


def test_weights_missing_from_the_cache_are_a_refusal_and_nothing_is_stored(
    root: Path, rig: tuple[str, str, str, str], fake_embedder: type[FakeEmbedder]
) -> None:
    name, batch, _, first = rig
    fake_embedder.failure = InferenceConnectionNotSetUp("its files are missing")

    result = run(root, "embed", "run", "-p", name, "--batch", batch)

    assert result.exit_code == 1
    assert _json(root, "embed", "list", "-p", name, "--asset", first)["items"] == []


def test_an_unknown_project_is_refused(root: Path) -> None:
    assert (
        _refusal(
            root, "embed", "list", "-p", "nope", "--asset", "00000000-0000-0000-0000-000000000001"
        )["code"]
        == "PROJECT_NOT_FOUND"
    )


def test_only_the_curated_checkpoint_is_embedded(
    root: Path, rig: tuple[str, str, str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embed_command, "SiglipEmbedder", SiglipEmbedder)
    name, batch, *_ = rig
    refusal = _refusal(root, "embed", "run", "-p", name, "--batch", batch, "--model", "acme/other")
    assert refusal["code"] == "INFERENCE_CONNECTION_NOT_RUNNABLE"


def test_the_device_and_model_asked_for_reach_the_embedder(
    root: Path, rig: tuple[str, str, str, str], fake_embedder: type[FakeEmbedder]
) -> None:
    name, batch, *_ = rig
    ok(root, "embed", "run", "-p", name, "--batch", batch, "--device", "cuda:1")
    assert fake_embedder.constructed == [
        {"model_id": "google/siglip2-base-patch16-224", "device": "cuda:1"}
    ]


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
