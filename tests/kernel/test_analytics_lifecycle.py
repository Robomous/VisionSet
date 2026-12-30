"""One dataset from import to a corrected second release, counted at every stage.

Each service has its own tests. These hold the stages to each other: the members one stage names
are the members the next one freezes, writes or corrects. The world and every number expected of
it are derived in ``tests/fixtures/lifecycle.py``; nothing here is read back from an answer.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.curation import MODEL
from tests.fixtures.lifecycle import (
    EXPORT_FORMAT,
    FOLDS,
    NAMES,
    PROMOTED,
    SIGNS_ONLY,
    SPLIT,
    Lifecycle,
    lifecycle_stages,
)

from visionset.formats.registry import exporters
from visionset.kernel import AnalyticsSelectionStale
from visionset.kernel.domain import (
    AnalyticsComparisonQuery,
    AnalyticsComparisonSide,
    AnalyticsMetric,
    BatchScopeRequest,
    ExportScopeRequest,
    IngestEntryOutcome,
    IngestScopeRequest,
    PreviewScopeRequest,
    PreviewUnit,
    SplitScopeRequest,
)
from visionset.kernel.services import (
    AnalyticsRefreshService,
    AnalyticsService,
    CorrectionService,
    IngestProfileService,
    ReleaseService,
)
from visionset.kernel.services.preview_scope_service import PreviewScopeService

Stages = Mapping[str, Lifecycle]

ASSET, OCCURRENCE, ANNOTATION = PreviewUnit.ASSET, PreviewUnit.OCCURRENCE, PreviewUnit.ANNOTATION
#: Class: annotations and the distinct assets carrying one.
V1_CLASSES = {"car": (5, 4), "sign": (2, 2), "tram": (1, 1)}
V2_CLASSES = {"car": (2, 2), "sign": (3, 2), "tram": (1, 1)}


@pytest.fixture(scope="module")
def stages(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stages]:
    """Every stage, read by all the tests and changed by none."""
    found = lifecycle_stages(tmp_path_factory.mktemp("lifecycle"))
    yield found
    for world in found.values():
        world.workspace.close()


def _previews(world: Lifecycle) -> PreviewScopeService:
    return PreviewScopeService(world.workspace, exporters=exporters())


def _counts(world: Lifecycle, request: PreviewScopeRequest) -> dict[str, int]:
    scope = _previews(world).open(world.project_id, request)
    return {one.unit.value: one.count for one in scope.units if one.count is not None}


def _members(
    world: Lifecycle, request: PreviewScopeRequest, unit: PreviewUnit, **filters: Any
) -> list[Any]:
    token = _previews(world).open(world.project_id, request).token
    assert token is not None
    page = _previews(world).members(world.project_id, token, unit, limit=200, **filters)
    assert page.total == len(page.items)
    return list(page.items)


def _named(world: Lifecycle, members: list[Any]) -> set[str]:
    return world.names([one.asset_id for one in members])


def _buckets(world: Lifecycle, metric: str, tag: str | None = None, **knobs: Any) -> dict[str, Any]:
    """Each non-empty bucket's value and the names its selection resolves to."""
    found = world.query(metric, tag, **knobs)
    named = {
        one.key: (one.value, world.selected(one.selection.token))
        for one in found.buckets
        if one.value
    }
    assert all(one.assets == len(named[one.key][1]) for one in found.buckets if one.value)
    return named


def _classes(world: Lifecycle, tag: str | None = None) -> dict[str, tuple[float, int]]:
    return {
        key: (value, len(names))
        for key, (value, names) in _buckets(world, "class_counts", tag).items()
    }


def _answers(world: Lifecycle, tag: str | None = None) -> dict[str, Any]:
    """Every metric under every grouping, without the moment it was computed."""
    found = {}
    for info in AnalyticsService(world.workspace).list_metrics(world.scope(tag)):
        for grouping in info.group_by or (None,):
            answer = world.query(
                info.name, tag, group_by=grouping, embedding_model=MODEL, mode="compute"
            )
            document = answer.model_dump(mode="json")
            del document["scope"]["computed_at"]
            found[f"{info.name}/{grouping}"] = document
    return found


def _export_request(world: Lifecycle, tag: str) -> ExportScopeRequest:
    return ExportScopeRequest(
        release_id=world.releases[tag].id, format_name=EXPORT_FORMAT, class_selection=SIGNS_ONLY
    )


def _export(world: Lifecycle, tag: str, dest: Path) -> dict[str, bytes]:
    """The files a signs-only export writes, by path."""
    ReleaseService(world.workspace).export(
        world.releases[tag].id,
        exporters()[EXPORT_FORMAT],
        dest,
        allow_lossy=True,
        class_selection=SIGNS_ONLY,
    )
    return {
        str(path.relative_to(dest)): path.read_bytes() for path in dest.rglob("*") if path.is_file()
    }


def _written(files: Mapping[str, bytes]) -> dict[str, dict[str, list[str]]]:
    """Each fold's images, named by the bytes written, and the labels their document gives."""
    return {
        fold: {
            NAMES[sha256(files[f"{fold}/{entry['image']}"]).hexdigest()]: [
                one["label"] for one in entry["annotations"]
            ]
            for entry in json.loads(files[f"{fold}/annotations.json"])
        }
        for fold in FOLDS
    }


# --- import and review --------------------------------------------------------------------------


def test_an_import_tells_files_images_assets_and_frames_apart(stages: Stages) -> None:
    world = stages["imported"]
    profiles = IngestProfileService(world.workspace)

    street = profiles.attempt(world.attempts["street"])
    assert (street.entries.offered, street.entries.read, street.entries.failed) == (9, 8, 1)
    assert (street.items.total, street.items.new, street.items.repeated) == (8, 7, 1)
    clip = profiles.attempt(world.attempts["clip"])
    assert (clip.entries.offered, clip.items.new, clip.items.repeated) == (3, 2, 1)
    assert clip.occurrences.count == 3

    # car-2-copy.jpg is read first, so car-2.jpg is the repeat.
    (repeated,) = profiles.inputs(
        world.attempts["street"], outcome=IngestEntryOutcome.REPEATED
    ).items
    assert (repeated.name, repeated.asset_id) == ("car-2.jpg", world.assets["car-2"])
    (failed,) = profiles.inputs(world.attempts["street"], outcome=IngestEntryOutcome.FAILED).items
    request = IngestScopeRequest(job_id=world.attempts["street"])
    assert _counts(world, request) == {"file_entry": 1}
    (entry,) = _members(world, request, PreviewUnit.FILE_ENTRY)
    assert entry.name == failed.name == "broken.jpg"


def test_a_batch_holds_what_its_import_read_and_says_what_it_lacks(stages: Stages) -> None:
    world = stages["imported"]
    profiles = IngestProfileService(world.workspace)
    street = profiles.batch(world.batches["street"], model=MODEL)
    clip = profiles.batch(world.batches["clip"])

    read = profiles.inputs(world.attempts["street"]).items
    request = BatchScopeRequest(batch_id=world.batches["street"])
    held = _named(world, _members(world, request, ASSET))
    assert held == world.names({one.asset_id for one in read if one.asset_id is not None})
    assert held == {"car-1", "car-2", "near", "empty", "rare", "nosize", "skipped"}
    assert (street.batch.assets, street.project.assets) == (7, 10)
    assert (street.labels.unreviewed, street.labels.reviewed_empty) == (7, 0)

    sizes = street.batch.dimensions
    assert [(one.width, one.height, one.count) for one in sizes.sizes] == [(64, 48, 6)]
    assert (sizes.unrecorded, sizes.min_width, sizes.min_height) == (1, 64, 48)
    assert street.diversity is not None
    assert (street.diversity.current, street.diversity.missing) == (3, 4)
    (group,) = street.diversity.groups
    assert world.names(group.asset_ids) == {"car-1", "near"}

    assert (clip.batch.assets, clip.batch.occurrences) == (2, 3)
    frames = _members(world, BatchScopeRequest(batch_id=world.batches["clip"]), OCCURRENCE)
    assert [(one.position, one.asset_id) for one in frames] == [
        (0, world.assets["loop"]),
        (1, world.assets["still"]),
        (2, world.assets["loop"]),
    ]


def test_a_review_tells_empty_skipped_and_never_judged_apart(stages: Stages) -> None:
    world = stages["reviewed"]
    profiles = IngestProfileService(world.workspace)

    def labels(batch: str) -> tuple[int, int, int, int]:
        found = profiles.batch(world.batches[batch]).labels
        return found.labeled, found.reviewed_empty, found.unreviewed, found.skipped

    assert labels("street") == (5, 1, 1, 1)
    assert labels("clip") == (1, 1, 0, 0)
    assert labels("later") == (0, 0, 1, 0)

    street = BatchScopeRequest(batch_id=world.batches["street"])
    # The skipped image keeps its label, so the batch holds one more than it promotes.
    assert _counts(world, street) == {"asset": 7, "occurrence": 0, "annotation": 8}
    promotable = set()
    for batch in ("street", "clip", "later"):
        members = _members(world, BatchScopeRequest(batch_id=world.batches[batch]), ASSET)
        promotable |= _named(world, [one for one in members if one.promotable])
    assert promotable == PROMOTED


# --- the dataset, the preview and the release ---------------------------------------------------


@pytest.mark.parametrize("tag", [None, "v1"], ids=["dataset", "release"])
def test_the_dataset_and_its_release_answer_with_the_promoted_images(
    stages: Stages, tag: str | None
) -> None:
    world = stages["released"]

    assert _buckets(world, "class_counts", tag) == {
        "car": (5, {"car-1", "car-2", "near", "loop"}),
        "sign": (2, {"car-2", "nosize"}),
        "tram": (1, {"rare"}),
    }
    assert _buckets(world, "object_count_histogram", tag) == {
        "0": (2, {"empty", "still"}),
        "1": (4, {"near", "loop", "rare", "nosize"}),
        "2": (2, {"car-1", "car-2"}),
    }
    assert _buckets(world, "diversity", tag, embedding_model=MODEL) == {
        "near_duplicate": (1, {"car-1", "near"}),
        "singleton": (1, {"rare"}),
    }
    sizes = world.query("image_dimensions", tag)
    assert sizes.coverage is not None and sizes.histogram is not None
    assert (sizes.coverage.total, sizes.coverage.measured, sizes.coverage.missing) == (8, 7, 1)
    assert sum(sizes.histogram.counts) == 7 and min(sizes.histogram.edges) == 64
    assert sizes.reason == "1 image(s) with no recorded width and height"

    page = AnalyticsService(world.workspace).resolve_selection(world.selection(tag, "car"))
    assert (page.total, page.assets) == (5, 4)
    seen_at = [one.position for one in page.items if one.asset_id == world.assets["loop"]]
    assert seen_at == [0, 2]


def test_only_the_dataset_knows_which_empty_images_a_person_judged(stages: Stages) -> None:
    world = stages["released"]
    assert _buckets(world, "reviewed_negatives") == {"reviewed_empty": (2, {"empty", "still"})}
    assert world.query("reviewed_negatives", "v1").status == "unavailable"


def test_the_previewed_folds_are_the_ones_the_release_is_cut_into(stages: Stages) -> None:
    before, after = stages["promoted"], stages["released"]
    request = SplitScopeRequest(dataset_id=before.dataset_id, recipe=SPLIT)
    preview = ReleaseService(before.workspace).preview_split(before.dataset_id, SPLIT)
    releases, release = ReleaseService(after.workspace), after.releases["v1"]
    assignment = releases.assignment(release.id)

    assert _counts(before, request) == {"asset": 8, "occurrence": 3, "annotation": 8}
    assert (preview.asset_count, preview.annotation_count) == (8, 8)
    assert (release.asset_count, release.annotation_count) == (8, 8)
    for fold, names in FOLDS.items():
        assert _named(before, _members(before, request, ASSET, fold=fold)) == names
        assert after.names(getattr(assignment, fold)) == names
    assert _buckets(after, "split_breakdown", "v1") == {
        "train": (5, FOLDS["train"]),
        "val": (1, FOLDS["val"]),
        "test": (2, FOLDS["test"]),
    }

    report = releases.split_report(release.id)
    assert preview.report == report
    assert {fold: getattr(report, fold).annotations for fold in FOLDS} == {
        "train": {"car": 4, "sign": 1, "tram": 0},
        "val": {"car": 0, "sign": 0, "tram": 1},
        "test": {"car": 1, "sign": 1, "tram": 0},
    }
    negatives = {fold: getattr(report.balance, fold).negatives for fold in FOLDS}
    assert negatives == {"train": 1, "val": 1, "test": 0}
    tram = _members(before, request, ANNOTATION, label_class="tram")
    assert [(one.asset_id, one.fold) for one in tram] == [(before.assets["rare"], "val")]
    leaked = _buckets(after, "split_leakage", "v1", embedding_model=MODEL)
    assert leaked == {"similar:train:test": (1, {"car-1", "near"})}


# --- the filtered export ------------------------------------------------------------------------


def test_a_filtered_export_writes_the_members_its_preview_named(
    stages: Stages, tmp_path: Path
) -> None:
    """A class filter drops labels and never images, so the images the matching analytics
    selection leaves out are written too, as negatives."""
    world = stages["released"]
    request = _export_request(world, "v1")

    files = _export(world, "v1", tmp_path / "out")
    written = _written(files)

    assert len(files) == 12, "eight images, a document per fold and the export's report"
    accounting = json.loads(files["visionset-export-report.json"])["class_selection"]
    assert (accounting["removed_annotations"], accounting["affected_assets"]) == (6, 5)
    assert written == {
        fold: {name: ["sign"] if name in {"car-2", "nosize"} else [] for name in names}
        for fold, names in FOLDS.items()
    }
    counts = {"asset": 8, "occurrence": 3, "annotation": 2, "derived_sample": 8}
    assert _counts(world, request) == counts
    for unit in (ASSET, PreviewUnit.DERIVED_SAMPLE):
        planned = _members(world, request, unit)
        assert _by_fold(world, planned) == {fold: set(images) for fold, images in written.items()}
    labeled = {name for images in written.values() for name, found in images.items() if found}
    assert _named(world, _members(world, request, ANNOTATION)) == labeled
    assert world.selected(world.selection("v1", "sign")) == labeled


def _by_fold(world: Lifecycle, members: list[Any]) -> dict[str, set[str]]:
    return {fold: _named(world, [one for one in members if one.fold == fold]) for fold in FOLDS}


# --- the correction and the second release ------------------------------------------------------


def test_a_selection_becomes_a_correction_of_each_batch_it_came_from(stages: Stages) -> None:
    before, after = stages["released"], stages["corrected"]
    plan = CorrectionService(before.workspace).plan(before.selection(None, "car"), "fix")

    assert (plan.asset_count, plan.left_out) == (4, ())
    planned = {one.name: (one.parent_batch_id, one.asset_count) for one in plan.batches}
    assert planned == {
        "fix - street": (before.batches["street"], 3),
        "fix - clip": (before.batches["clip"], 1),
    }
    corrected = {
        name: _named(after, _members(after, BatchScopeRequest(batch_id=after.batches[name]), ASSET))
        for name in planned
    }
    assert corrected == {"fix - street": {"car-1", "car-2", "near"}, "fix - clip": {"loop"}}


def test_the_correction_reaches_the_dataset_and_the_second_release(
    stages: Stages, tmp_path: Path
) -> None:
    world = stages["corrected"]
    for tag in (None, "v2"):
        assert _buckets(world, "class_counts", tag) == {
            "car": (2, {"car-1", "near"}),
            "sign": (3, {"car-2", "nosize"}),
            "tram": (1, {"rare"}),
        }
    assert _buckets(world, "reviewed_negatives") == {
        "reviewed_empty": (3, {"empty", "still", "loop"})
    }
    report = ReleaseService(world.workspace).split_report(world.releases["v2"].id)
    assert {fold: getattr(report, fold).annotations for fold in FOLDS} == {
        "train": {"car": 1, "sign": 2, "tram": 0},
        "val": {"car": 0, "sign": 0, "tram": 1},
        "test": {"car": 1, "sign": 1, "tram": 0},
    }
    assert report.balance.train.negatives == 2
    written = _written(_export(world, "v2", tmp_path / "out"))
    assert {fold: set(images) for fold, images in written.items()} == FOLDS
    labels = {name: found for images in written.values() for name, found in images.items() if found}
    assert labels == {"car-2": ["sign", "sign"], "nosize": ["sign"]}


def test_the_two_releases_differ_by_exactly_the_correction(stages: Stages) -> None:
    world = stages["corrected"]
    found = AnalyticsService(world.workspace).compare(
        AnalyticsComparisonQuery(
            baseline=AnalyticsComparisonSide(scope=world.scope("v1")),
            proposed=AnalyticsComparisonSide(scope=world.scope("v2")),
            metric=AnalyticsMetric.CLASS_COUNTS,
        )
    )
    assert found.compatible
    assert [(one.key, one.baseline, one.proposed, one.delta) for one in found.deltas] == [
        ("car", 5, 2, -3),
        ("sign", 2, 3, 1),
        ("tram", 1, 1, 0),
    ]
    overlap = found.overlap
    assert world.selected(overlap.shared.token) == PROMOTED
    assert (overlap.only_baseline.assets, overlap.only_proposed.assets) == (0, 0)


def test_the_first_release_is_what_it_was_before_the_correction(
    stages: Stages, tmp_path: Path
) -> None:
    before, after = stages["released"], stages["corrected"]
    release = before.releases["v1"]

    def frozen(world: Lifecycle, dest: Path) -> dict[str, Any]:
        releases = ReleaseService(world.workspace)
        with releases.open_manifest(release) as manifest:
            stored = manifest.read()
        return {
            "row": releases.get(release.id),
            "manifest": stored,
            "verified": releases.verify(release.id),
            "folds": releases.assignment(release.id),
            "report": releases.split_report(release.id),
            "answers": _answers(world, "v1"),
            "export": _export(world, "v1", dest),
        }

    was, now = frozen(before, tmp_path / "before"), frozen(after, tmp_path / "after")
    for part, value in was.items():
        assert now[part] == value, part
    assert was["verified"].manifest_intact and was["verified"].checked == 8
    assert not (was["verified"].missing or was["verified"].corrupt)
    assert _classes(after, "v1") == V1_CLASSES
    assert _classes(after, "v2") == V2_CLASSES
    assert _answers(before) != _answers(after), "the live dataset did move"


def test_tokens_of_the_dataset_go_stale_and_a_releases_do_not(stages: Stages) -> None:
    before, after = stages["released"], stages["corrected"]
    live, frozen = before.selection(None, "car"), before.selection("v1", "car")
    preview = ReleaseService(before.workspace).preview_split(before.dataset_id, SPLIT).token
    export = _previews(before).open(before.project_id, _export_request(before, "v1")).token
    assert preview is not None and export is not None
    assert before.selected(live) == before.selected(frozen) == {"car-1", "car-2", "near", "loop"}

    with pytest.raises(AnalyticsSelectionStale):
        after.selected(live)
    with pytest.raises(AnalyticsSelectionStale):
        CorrectionService(after.workspace).plan(live, "again")
    with pytest.raises(AnalyticsSelectionStale):
        _previews(after).split_members(after.dataset_id, preview, ASSET)

    assert after.selected(frozen) == {"car-1", "car-2", "near", "loop"}
    kept = _previews(after).members(after.project_id, export, ANNOTATION)
    assert _named(after, list(kept.items)) == {"car-2", "nosize"}


# --- cancellation -------------------------------------------------------------------------------


def test_a_cancelled_refresh_changes_no_later_answer_and_no_release(
    stages: Stages, tmp_path: Path
) -> None:
    """Two copies of one workspace: a refresh runs whole in one and is cancelled in the other."""
    whole = stages["promoted"].copy(tmp_path / "whole")
    cancelled = stages["promoted"].copy(tmp_path / "cancelled")
    try:
        refreshing = AnalyticsRefreshService(whole.workspace)
        run = refreshing.refresh(whole.dataset_id)
        assert refreshing.status(whole.dataset_id).kept == run.computed > 0

        asked = iter(range(run.answers))
        refreshing = AnalyticsRefreshService(cancelled.workspace)
        stopped = refreshing.refresh(
            cancelled.dataset_id, should_stop=lambda: next(asked) == run.answers // 2
        )
        assert stopped.stopped_early and stopped.computed == run.answers // 2
        assert refreshing.status(cancelled.dataset_id).kept == 0

        assert _answers(cancelled) == _answers(whole)
        assert _classes(cancelled) == V1_CLASSES
        published = [world.publish("v1") for world in (whole, cancelled)]
        assert published[0].manifest_hash == published[1].manifest_hash
        assert _classes(cancelled, "v1") == V1_CLASSES
    finally:
        whole.workspace.close()
        cancelled.workspace.close()
