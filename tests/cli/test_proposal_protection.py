"""``inference propose|accept`` leave a person's labels alone and store native-pixel geometry."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from tests.cli._flow import jobs_of, ok, payload, project, run, workspace
from tests.fixtures.local_inference import require_local_inference
from tests.fixtures.media import write_image
from tests.inference import test_upernet_semantic as upernet
from tests.inference.test_rfdetr_segmentation import lit

from visionset.inference import (
    STUB_MODEL_ID,
    STUB_MULTI_REVISION,
    STUB_TEXT_REVISION,
)
from visionset.inference import proposals as proposals_module
from visionset.inference.stub_provider import SQUARE_FRACTION
from visionset.kernel.domain import (
    AssetProgress,
    BboxGeometry,
    ConnectionType,
    MaskGeometry,
    PolygonGeometry,
)
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    AnnotationService,
    InferenceConnectionService,
    JobService,
    WorkspaceService,
)

SIZE = (640, 480)
CLASSES = [
    {"name": "sign", "geometries": ["bbox"]},
    {"name": "car", "geometries": ["bbox"]},
    {"name": "lane", "geometries": ["polygon"]},
]
BOX = {"type": "bbox", "x": 3.0, "y": 4.0, "width": 20.0, "height": 10.0}


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def _opened(root: Path, tmp_path: Path, *, images: int = 2) -> tuple[str, str, list[str]]:
    """A started batch of 640 x 480 stills, its job, the job's assets, and two stand-ins."""
    project(root, "scenes")
    schema = tmp_path / "schema.json"
    schema.write_text(json.dumps({"classes": CLASSES}), encoding="utf-8")
    ok(root, "schema", "apply", str(schema), "--project", "scenes")
    incoming = tmp_path / "incoming"
    for index in range(images):
        write_image(incoming / f"still-{index}.png", size=SIZE, seed=index)
    batch = ok(root, "ingest", str(incoming), "--project", "scenes")
    ok(root, "batch", "approve", batch)
    ok(root, "batch", "start", batch)
    for name, revision in (("multi", STUB_MULTI_REVISION), ("words", STUB_TEXT_REVISION)):
        ok(
            root,
            *("inference", "create", name, "--type", "local", "--model", STUB_MODEL_ID),
            *("--revision", revision, "--device", "cpu", "--precision", "fp32"),
        )
        ok(root, "inference", "download", name)
    ok(
        root,
        *("inference", "create", "outlines", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", "stub", "--device", "cpu", "--precision", "fp32"),
    )
    ok(root, "inference", "download", "outlines")
    (job,) = jobs_of(root, batch)
    assets = [line.split()[0] for line in ok(root, "job", "next", job, "-n", "10").splitlines()[1:]]
    return batch, job, assets


def _label(asset: str, **overrides: Any) -> dict[str, Any]:
    return {
        "asset_id": asset,
        "label_class": "sign",
        "geometry": BOX,
        "provenance": "human",
        **overrides,
    }


def _annotate(root: Path, tmp_path: Path, job: str, *labels: dict[str, Any]) -> None:
    path = tmp_path / "labels.json"
    path.write_text(json.dumps(list(labels)), encoding="utf-8")
    ok(root, "annotation", "add", job, str(path))


def _propose(root: Path, tmp_path: Path, job: str, asset: str, *argv: str) -> tuple[Path, Any]:
    document = payload(root, "inference", "propose", job, asset, *argv)
    path = tmp_path / f"proposed-{len(list(tmp_path.glob('proposed-*.json')))}.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path, document


def _snapshot(root: Path, job: str, asset: str) -> tuple[list[dict[str, Any]], AssetProgress]:
    with WorkspaceService.open(root) as service:
        stored = AnnotationService(service).for_asset(UUID(job), UUID(asset))
        progress = JobService(service).get(UUID(job)).progress[UUID(asset)]
    return [one.model_dump(mode="json") for one in stored], progress


def _refusal(root: Path, *argv: str) -> str:
    result = run(root, *argv, "--json")
    assert result.exit_code == 1, result.output
    code: str = json.loads(result.stdout)["error"]["code"]
    return code


def test_proposing_on_a_reviewed_asset_writes_nothing_and_leaves_the_reviewed_label_alone(
    root: Path, tmp_path: Path
) -> None:
    _, job, (asset, _) = _opened(root, tmp_path)
    ok(root, "job", "start", job)
    _annotate(root, tmp_path, job, _label(asset))
    before = _snapshot(root, job, asset)
    assert before[1] is AssetProgress.ANNOTATED

    _, proposed = _propose(root, tmp_path, job, asset, "multi")

    assert [one["label_class"] for one in proposed["proposals"]] == ["sign", "car"]
    assert _snapshot(root, job, asset) == before


def test_an_unreviewed_acceptance_on_a_reviewed_asset_is_refused_and_the_label_is_untouched(
    root: Path, tmp_path: Path
) -> None:
    _, job, (asset, _) = _opened(root, tmp_path)
    ok(root, "job", "start", job)
    _annotate(root, tmp_path, job, _label(asset))
    path, _ = _propose(root, tmp_path, job, asset, "multi")
    before = _snapshot(root, job, asset)

    assert _refusal(root, "inference", "accept", str(path)) == "ASSET_NOT_WRITABLE"

    assert _snapshot(root, job, asset) == before


def test_a_reviewed_acceptance_lands_beside_a_reviewed_label_and_replaces_nothing(
    root: Path, tmp_path: Path
) -> None:
    _, job, (asset, _) = _opened(root, tmp_path)
    ok(root, "job", "start", job)
    _annotate(root, tmp_path, job, _label(asset))
    (reviewed,), _ = _snapshot(root, job, asset)
    path, proposed = _propose(root, tmp_path, job, asset, "multi")

    accepted = payload(root, "inference", "accept", str(path), "--reviewed")

    stored, progress = _snapshot(root, job, asset)
    assert progress is AssetProgress.ANNOTATED
    assert stored[0] == reviewed
    assert {one["id"] for one in stored[1:]} == {one["id"] for one in proposed["proposals"]}
    assert len(accepted["written"]) == len(proposed["proposals"]) == 2


@pytest.mark.parametrize("reviewed", [[], ["--reviewed"]])
def test_an_asset_marked_skipped_takes_no_acceptance_either_way(
    root: Path, tmp_path: Path, reviewed: list[str]
) -> None:
    _, job, (asset, _) = _opened(root, tmp_path)
    path, _ = _propose(root, tmp_path, job, asset, "multi")
    ok(root, "job", "start", job)
    ok(root, "job", "mark", job, asset, "--progress", "skipped")
    before = _snapshot(root, job, asset)

    assert _refusal(root, "inference", "accept", str(path), *reviewed) == "ASSET_NOT_WRITABLE"

    assert _snapshot(root, job, asset) == (before[0], AssetProgress.SKIPPED) == before


@pytest.mark.parametrize("reviewed", [[], ["--reviewed"]])
def test_a_completed_job_takes_no_acceptance_and_proposes_no_more(
    root: Path, tmp_path: Path, reviewed: list[str]
) -> None:
    _, job, (asset, other) = _opened(root, tmp_path)
    path, _ = _propose(root, tmp_path, job, asset, "multi")
    ok(root, "job", "start", job)
    _annotate(root, tmp_path, job, _label(asset))
    ok(root, "job", "mark", job, other, "--progress", "skipped")
    ok(root, "job", "complete", job)
    before = _snapshot(root, job, asset)

    assert _refusal(root, "inference", "accept", str(path), *reviewed) == "JOB_FINISHED"
    assert _refusal(root, "inference", "propose", job, asset, "multi") == "JOB_FINISHED"

    assert _snapshot(root, job, asset) == before


def test_a_batch_no_longer_open_takes_no_acceptance(root: Path, tmp_path: Path) -> None:
    batch, job, (asset, other) = _opened(root, tmp_path)
    path, _ = _propose(root, tmp_path, job, asset, "multi")
    ok(root, "job", "start", job)
    _annotate(root, tmp_path, job, _label(asset))
    ok(root, "job", "mark", job, other, "--progress", "skipped")
    ok(root, "job", "complete", job)
    ok(root, "batch", "complete", batch)
    before = _snapshot(root, job, asset)

    refused = _refusal(root, "inference", "accept", str(path), "--reviewed")

    assert refused == "BATCH_NOT_IN_ANNOTATION"
    assert _snapshot(root, job, asset) == before


def test_a_proposal_made_against_a_schema_pin_that_moved_is_stale_and_writes_nothing(
    root: Path, tmp_path: Path
) -> None:
    batch, job, (asset, _) = _opened(root, tmp_path)
    path, _ = _propose(root, tmp_path, job, asset, "multi")
    wider = tmp_path / "wider.json"
    wider.write_text(
        json.dumps({"classes": [*CLASSES, {"name": "tree", "geometries": ["bbox"]}]}),
        encoding="utf-8",
    )
    ok(root, "schema", "apply", str(wider), "--project", "scenes")
    ok(root, "batch", "repin", batch)

    for flags in ([], ["--reviewed"]):
        assert _refusal(root, "inference", "accept", str(path), *flags) == "PROPOSAL_STALE"

    assert _snapshot(root, job, asset) == ([], AssetProgress.UNANNOTATED)


def test_a_document_with_one_forged_proposal_stores_none_of_the_genuine_ones(
    root: Path, tmp_path: Path
) -> None:
    _, job, (asset, _) = _opened(root, tmp_path)
    _, proposed = _propose(root, tmp_path, job, asset, "multi")
    genuine, other = proposed["proposals"]
    forged = {**other, "geometry": {**other["geometry"], "width": 1.0}}
    document = tmp_path / "forged.json"
    document.write_text(json.dumps({**proposed, "proposals": [genuine, forged]}), encoding="utf-8")

    for flags in ([], ["--reviewed"]):
        assert _refusal(root, "inference", "accept", str(document), *flags) == "PROPOSAL_MISMATCH"

    assert _snapshot(root, job, asset) == ([], AssetProgress.UNANNOTATED)


@pytest.mark.parametrize(
    "text", ["not json", "[]", json.dumps({"origin": {}, "proposals": []}), "{}"]
)
def test_a_document_that_is_not_a_proposal_set_is_a_usage_error_and_writes_nothing(
    root: Path, tmp_path: Path, text: str
) -> None:
    _, job, (asset, _) = _opened(root, tmp_path)
    document = tmp_path / "bad.json"
    document.write_text(text, encoding="utf-8")

    result = run(root, "inference", "accept", str(document))

    assert result.exit_code == 2
    assert _snapshot(root, job, asset) == ([], AssetProgress.UNANNOTATED)


def _stored_geometry(root: Path, job: str, asset: str) -> dict[str, Any]:
    with WorkspaceService.open(root) as service:
        found = AnnotationService(service).for_asset(UUID(job), UUID(asset))
    return {one.label_class: one.geometry for one in found}


def test_accepted_boxes_are_in_the_assets_native_pixels(root: Path, tmp_path: Path) -> None:
    _, job, (asset, _) = _opened(root, tmp_path)
    width, height = SIZE
    path, proposed = _propose(root, tmp_path, job, asset, "multi")

    ok(root, "inference", "accept", str(path))

    stored = _stored_geometry(root, job, asset)
    side = min(width, height) / SQUARE_FRACTION
    assert {name: type(geometry) for name, geometry in stored.items()} == {
        "sign": BboxGeometry,
        "car": BboxGeometry,
    }
    for geometry in stored.values():
        assert (geometry.width, geometry.height) == (side, side)
        assert geometry.x >= 0 and geometry.x + geometry.width <= width
    assert sorted(geometry.x for geometry in stored.values()) == pytest.approx(
        [width / 3, width * 2 / 3]
    )
    assert [one["geometry"] for one in proposed["proposals"]] == [
        stored[one["label_class"]].model_dump(mode="json") for one in proposed["proposals"]
    ]


def test_accepted_outlines_are_in_the_assets_native_pixels(root: Path, tmp_path: Path) -> None:
    _, job, (asset, _) = _opened(root, tmp_path)
    width, height = SIZE
    path, proposed = _propose(root, tmp_path, job, asset, "words", "--segmenter", "outlines")
    (proposal,) = proposed["proposals"]
    assert proposal["label_class"] == "lane"

    ok(root, "inference", "accept", str(path))

    polygon = _stored_geometry(root, job, asset)["lane"]
    assert isinstance(polygon, PolygonGeometry)
    xs, ys = [x for x, _ in polygon.points], [y for _, y in polygon.points]
    side = min(width, height) / SQUARE_FRACTION
    assert max(xs) <= width and max(ys) <= height
    assert max(xs) - min(xs) > 1 and max(ys) - min(ys) > 1
    assert max(ys) - min(ys) == pytest.approx(side, abs=2)
    assert polygon.model_dump(mode="json") == proposal["geometry"]


def test_accepted_masks_are_the_assets_native_size_whatever_the_models_working_size(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    require_local_inference()
    batch, job, (asset, _) = _opened(root, tmp_path)
    schema = tmp_path / "masks.json"
    schema.write_text(
        json.dumps(
            {
                "classes": [
                    {"name": name, "geometries": ["mask"]}
                    for name in ("Floor", "wall", "person", "tree")
                ]
            }
        ),
        encoding="utf-8",
    )
    ok(root, "schema", "apply", str(schema), "--project", "scenes", "--allow-destructive")
    ok(root, "batch", "repin", batch, "--allow-destructive")
    with WorkspaceService.open(root) as service:
        InferenceConnectionService(service).create(
            "semantic",
            connection_type=ConnectionType.HTTP,
            model_id="openmmlab/upernet-convnext-tiny",
            model_revision=upernet.PINNED["openmmlab/upernet-convnext-tiny"][0],
            endpoint_url="http://localhost:9",
        )
    pool = upernet._Pool(upernet.room_runner())
    monkeypatch.setattr(proposals_module, "resident", lambda: pool)

    path, proposed = _propose(root, tmp_path, job, asset, "semantic")
    ok(root, "inference", "accept", str(path))

    height, width = SIZE[1], SIZE[0]
    stored = _stored_geometry(root, job, asset)
    assert set(stored) == {"Floor", "wall", "person"}
    for geometry in stored.values():
        assert isinstance(geometry, MaskGeometry)
        assert geometry.size == (height, width)
    xs = [x for x, _ in lit(stored["person"])]
    assert max(xs) > upernet.W
    assert [one["geometry"] for one in proposed["proposals"]] == [
        stored[one["label_class"]].model_dump(mode="json") for one in proposed["proposals"]
    ]
