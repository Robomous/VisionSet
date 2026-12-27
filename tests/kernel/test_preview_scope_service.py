"""PreviewScopeService: populations that are neither a dataset nor a release, and their tokens."""

from __future__ import annotations

import hashlib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.fixtures.media import write_image
from tests.fixtures.workspace_state import dump
from tests.kernel.test_annotation_conformance import _CLASSES, Fixture, _valid

from visionset.formats.registry import exporters
from visionset.kernel import (
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
    BatchNotFound,
    DatasetNotFound,
    IngestJobNotFound,
    LossyExportNotConsented,
    PreprocessingDriverNotFound,
    ReleaseNotFound,
)
from visionset.kernel.domain import (
    ANALYTICS_MAX_TOKEN_LENGTH,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AssetProgress,
    AugmentOp,
    AugmentStep,
    BatchScopeRequest,
    ClassSelection,
    ExportBudget,
    ExportScopeRequest,
    FrameOccurrence,
    GeometryType,
    IngestFailure,
    IngestFailureKind,
    IngestScopeRequest,
    IngestState,
    LabelClass,
    PreviewMember,
    PreviewScope,
    PreviewScopeRequest,
    PreviewUnit,
    RecipeSpec,
    SplitGrouping,
    SplitRecipe,
    SplitScopeRequest,
    encode_token,
    read_preview_token,
    read_selection,
)
from visionset.kernel.services import (
    AnalyticsService,
    CorrectionService,
    IngestService,
    SourceService,
)
from visionset.kernel.services import preview_scope_service as module
from visionset.kernel.services.preview_scope_service import PreviewScopeService
from visionset.preprocessing import registry as preprocessing_registry

SPLIT = SplitRecipe(train=0.5, val=0.25, test=0.25, seed=7)
AUGMENTED = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.HFLIP),), variants_per_asset=2)


class World:
    """Eight images in one batch, labeled and promoted by :meth:`promote`."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.fixture = Fixture(tmp_path, images=8)
        self.project_id = self.fixture.project.id
        self.assets = self.fixture.assets
        self.previews = PreviewScopeService(
            self.fixture.workspace, exporters=exporters(), drivers=preprocessing_registry.drivers()
        )

    def promote(self) -> None:
        job = self.fixture.working()
        self.fixture.annotations.add(job.id, [_valid(one, "sign") for one in self.assets])
        self.fixture.close_out(job)

    def open(self, request: PreviewScopeRequest) -> PreviewScope:
        return self.previews.open(self.project_id, request)

    def members(self, scope: PreviewScope, unit: PreviewUnit, size: int = 3) -> list[Any]:
        """Every member, page by page, checked against the count the scope gave."""
        assert scope.token is not None
        found: list[PreviewMember] = []
        while True:
            page = self.previews.members(
                self.project_id, scope.token, unit, limit=size, offset=len(found)
            )
            assert page.total == scope.unit(unit).count
            found += page.items
            if len(page.items) < size:
                assert len(found) == page.total
                return found

    def is_stale(self, scope: PreviewScope, unit: PreviewUnit = PreviewUnit.ASSET) -> bool:
        assert scope.token is not None
        try:
            self.previews.members(self.project_id, scope.token, unit)
        except AnalyticsSelectionStale:
            return True
        return False

    def split(self, recipe: SplitRecipe = SPLIT) -> SplitScopeRequest:
        return SplitScopeRequest(dataset_id=self.fixture.dataset_id, recipe=recipe)

    def release(self, tag: str = "v1", split: SplitRecipe | None = SPLIT) -> UUID:
        return self.fixture.releases.publish(self.fixture.dataset_id, tag, split=split).id

    def occur(self, *assets: UUID, start: int = 0) -> None:
        with self.fixture.workspace.unit_of_work() as uow:
            source = uow.sources.list(self.project_id)[0]
            for position, asset_id in enumerate(assets, start=start):
                uow.frame_occurrences.add(
                    FrameOccurrence(
                        source_id=source.id, position=position, timestamp=None, asset_id=asset_id
                    )
                )

    def edit_a_label(self) -> None:
        with self.fixture.workspace.unit_of_work() as uow:
            uow.annotations.add(_valid(self.assets[0], "sign"))


@pytest.fixture()
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _available(scope: PreviewScope) -> dict[str, int]:
    return {one.unit.value: one.count for one in scope.units if one.count is not None}


# --- ingest -----------------------------------------------------------------


def test_an_ingest_names_its_failed_entries_and_no_asset(world: World) -> None:
    """Including an asset the run reused: nothing stored says which assets a run read."""
    folder = world.tmp_path / "second"
    folder.mkdir()
    write_image(folder / "again.png", seed=0)
    (folder / "notes.txt").write_text("not an image")
    source = SourceService(world.fixture.workspace).register_images(world.project_id, folder)
    run = IngestService(world.fixture.workspace).ingest(source.id, batch_id=world.fixture.batch_id)
    assert run.created == 0 and run.deduplicated == 1

    scope = world.open(IngestScopeRequest(job_id=run.job_id))

    assert _available(scope) == {"file_entry": 1}
    entries = scope.unit(PreviewUnit.FILE_ENTRY)
    assert entries.unlisted == 1 and entries.reason is not None
    (failed,) = world.members(scope, PreviewUnit.FILE_ENTRY)
    assert (failed.position, failed.name) == (0, "notes.txt")
    assert "not which assets it read" in str(scope.unit(PreviewUnit.ASSET).reason)
    assert str(world.tmp_path) not in scope.model_dump_json() + failed.model_dump_json()
    with pytest.raises(AnalyticsScopeUnsupported, match="cannot list asset members"):
        world.members(scope, PreviewUnit.ASSET)


def test_two_failures_with_one_name_stay_apart_and_a_resumed_run_is_another_report(
    world: World,
) -> None:
    workspace = world.fixture.workspace
    failure = IngestFailure(name="a.png", kind=IngestFailureKind.CORRUPT, reason="will not decode")
    with workspace.unit_of_work() as uow:
        source = uow.sources.list(world.project_id)[0]
        (job,) = uow.ingest_jobs.list(source.id)
        reported = {"state": IngestState.FAILED, "failures": (failure, failure)}
        uow.ingest_jobs.update(job.model_copy(update=reported))
    request = IngestScopeRequest(job_id=job.id)
    scope = world.open(request)

    found = world.members(scope, PreviewUnit.FILE_ENTRY)
    assert [(one.position, one.name) for one in found] == [(0, "a.png"), (1, "a.png")]

    IngestService(workspace).resume(job.id)
    assert world.is_stale(scope, PreviewUnit.FILE_ENTRY)
    assert _available(world.open(request)) == {"file_entry": 0}


def test_an_attempt_that_has_not_started_has_no_count_rather_than_zero(world: World) -> None:
    workspace = world.fixture.workspace
    with workspace.unit_of_work() as uow:
        source = uow.sources.list(world.project_id)[0]
    job = IngestService(workspace).enqueue(source.id)

    entries = world.open(IngestScopeRequest(job_id=job.id)).unit(PreviewUnit.FILE_ENTRY)
    assert entries.count is None and entries.reason is not None


# --- batch ------------------------------------------------------------------


def test_a_repeated_frame_is_one_asset_and_several_occurrences(world: World) -> None:
    first, second = world.assets[:2]
    world.occur(first, second, first)

    scope = world.open(BatchScopeRequest(batch_id=world.fixture.batch_id))

    assert _available(scope) == {"asset": 8, "occurrence": 3, "annotation": 0}
    assert scope.schema_version is None and any("draft" in note for note in scope.notes)
    assert [one.asset_id for one in world.members(scope, PreviewUnit.ASSET)] == world.assets
    seen = world.members(scope, PreviewUnit.OCCURRENCE, size=2)
    assert [(one.position, one.asset_id) for one in seen] == [(0, first), (1, second), (2, first)]
    world.occur(second, start=3)
    assert world.is_stale(scope)


def test_a_batch_reports_its_own_progress_and_a_pre_labeled_asset_as_unreviewed(
    world: World,
) -> None:
    """An asset reused by a second open batch has the progress of the batch asked about."""
    fixture = world.fixture
    shared = world.assets[0]
    other = fixture.batches.create(world.project_id, "other", [shared]).id
    job, other_job = fixture.working(), fixture.working(other)
    fixture.annotations.add(job.id, [_valid(shared, "sign")])
    guess = _valid(shared, "sign").model_copy(
        update={"provenance": "model", "model_ref": "m", "confidence": 0.5}
    )
    with fixture.workspace.unit_of_work() as uow:
        uow.annotations.add(guess.model_copy(update={"job_id": other_job.id}))
        uow.set_asset_progress(
            other_job.id,
            shared,
            expected=other_job.progress[shared],
            progress=AssetProgress.PRE_LABELED,
            touched_at=datetime.now(UTC),
        )

    mine = world.open(BatchScopeRequest(batch_id=fixture.batch_id))
    theirs = world.open(BatchScopeRequest(batch_id=other))

    assert mine.schema_version == 1
    judged = world.members(mine, PreviewUnit.ASSET)[0]
    guessed = world.members(theirs, PreviewUnit.ASSET)[0]
    assert (judged.progress, judged.reviewed, judged.promotable) == ("annotated", True, True)
    assert (guessed.progress, guessed.reviewed, guessed.promotable) == ("pre_labeled", False, False)
    assert mine.evidence_revision != theirs.evidence_revision


# --- split ------------------------------------------------------------------


def test_a_proposed_split_is_the_split_its_release_gets(world: World) -> None:
    world.promote()
    world.occur(*world.assets, world.assets[0])
    scope = world.open(world.split())
    folds = {one.asset_id: one.fold for one in world.members(scope, PreviewUnit.ASSET)}
    by_fold = Counter(one.fold for one in world.members(scope, PreviewUnit.ANNOTATION))
    assert {one.fold for one in world.members(scope, PreviewUnit.OCCURRENCE)} == set(folds.values())

    release_id = world.release()

    published = world.fixture.releases.assignment(release_id)
    report = world.fixture.releases.split_report(release_id)
    for fold in ("train", "val", "test"):
        held = {asset_id for asset_id, one in folds.items() if one == fold}
        assert held == set(getattr(published, fold))
        assert by_fold[fold] == getattr(report, fold).annotations["sign"]
    assert not world.is_stale(scope), "publishing changes no evidence"
    assert scope.evidence_revision != str(release_id)


def _new_schema(world: World) -> None:
    current = world.fixture.schemas.get_active(world.project_id).classes
    added = LabelClass(name="unused", geometries=(GeometryType.BBOX,))
    world.fixture.schemas.create_version(world.project_id, [*current, added])


def _new_group(world: World) -> None:
    with world.fixture.workspace.unit_of_work() as uow:
        asset = uow.assets.get(world.assets[0])
        assert asset is not None
        uow.assets.update(asset.model_copy(update={"group_label": "scene"}))


def _unreviewed_work(world: World) -> None:
    """The dataset is refused publication from here on, so the old cut no longer exists."""
    correction = world.fixture.batches.create_correction(
        world.fixture.batch_id, "again", world.assets[:1]
    )
    job = world.fixture.working(correction.id)
    world.fixture.annotations.add(job.id, [_valid(world.assets[0], "sign")])


@pytest.mark.parametrize(
    "change",
    [World.edit_a_label, _new_schema, _new_group, _unreviewed_work],
    ids=lambda f: f.__name__,
)
def test_a_split_token_is_refused_once_its_evidence_moves(world: World, change: Any) -> None:
    world.promote()
    grouped = SPLIT.model_copy(update={"group_by": SplitGrouping.GROUP_LABEL})
    scope = world.open(world.split(grouped))
    assert not world.is_stale(scope)
    change(world)
    assert world.is_stale(scope)


def test_a_split_token_binds_its_recipe_consent_and_algorithm(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.promote()
    scope = world.open(world.split())
    assert scope.token is not None
    payload = read_preview_token(scope.token)
    assert payload is not None

    for changed in (
        {"recipe": SPLIT.model_copy(update={"seed": 8})},
        {"allow_unreviewed": True},
    ):
        request = payload.request.model_copy(update=changed)
        swapped = payload.model_copy(update={"request": request}).model_dump(mode="json")
        with pytest.raises(AnalyticsSelectionStale):
            world.previews.members(world.project_id, encode_token(swapped), PreviewUnit.ASSET)

    monkeypatch.setattr(module, "SPLIT_ASSIGNMENT_VERSION", 2)
    assert world.is_stale(scope)


# --- export -----------------------------------------------------------------


def test_an_export_plan_holds_the_images_the_export_writes(world: World) -> None:
    """Labels outside the class selection are not in it, and a variant is no new annotation."""
    world.promote()
    with world.fixture.workspace.unit_of_work() as uow:
        uow.annotations.add(_valid(world.assets[0], "lane"))
    release_id = world.release()
    selection = ClassSelection(include=("sign",))
    request = ExportScopeRequest(
        release_id=release_id, format_name="coco", recipe=AUGMENTED, class_selection=selection
    )
    scope = world.open(request)
    samples = world.members(scope, PreviewUnit.DERIVED_SAMPLE)
    labels = world.members(scope, PreviewUnit.ANNOTATION)

    result = world.fixture.releases.export(
        release_id,
        exporters()["coco"],
        world.tmp_path / "out",
        allow_lossy=True,
        recipe=AUGMENTED,
        drivers=preprocessing_registry.drivers(),
        class_selection=selection,
    )

    assert result.preprocessing is not None
    assert {(one.source_content_hash, one.variant) for one in samples} == {
        (one.source_content_hash, one.variant) for one in result.preprocessing.mapping
    }
    assert len(samples) == 16
    assert {one.fold for one in samples if one.variant} == {"train"}
    assert len(labels) == result.source_annotation_count == 8
    assert _available(scope)["asset"] == 8


def test_an_export_token_binds_what_decides_the_export(world: World) -> None:
    world.promote()
    request = ExportScopeRequest(release_id=world.release(), format_name="coco", recipe=AUGMENTED)
    scope = world.open(request)
    assert scope.token is not None
    installed = exporters()

    class Newer(type(installed["coco"])):  # type: ignore[misc]
        version = "2"

    undriven = PreviewScopeService(world.fixture.workspace, exporters=installed)
    replaced = PreviewScopeService(
        world.fixture.workspace,
        exporters={"coco": Newer()},
        drivers=preprocessing_registry.drivers(),
    )
    for service in (undriven, replaced):
        with pytest.raises(AnalyticsSelectionStale):
            service.members(world.project_id, scope.token, PreviewUnit.ASSET)
    # A release is frozen, so an edit of the dataset is not its evidence.
    world.edit_a_label()
    assert not world.is_stale(scope)


def test_a_refused_export_is_unavailable_with_the_refusal(world: World) -> None:
    world.promote()
    unsplit = ExportScopeRequest(
        release_id=world.release(split=None), format_name="coco", recipe=AUGMENTED
    )
    scope = world.open(unsplit)
    assert _available(scope) == {}
    assert "split" in str(scope.unit(PreviewUnit.DERIVED_SAMPLE).reason)

    tight = PreviewScopeService(
        world.fixture.workspace,
        exporters=exporters(),
        drivers=preprocessing_registry.drivers(),
        export_budget=ExportBudget(max_files=1),
    )
    split = unsplit.model_copy(update={"release_id": world.release("v2")})
    assert _available(tight.open(world.project_id, split)) == {}


def test_an_export_without_its_drivers_is_refused_as_the_export_is(world: World) -> None:
    world.promote()
    release_id = world.release()
    undriven = PreviewScopeService(world.fixture.workspace, exporters=exporters())
    scope = undriven.open(
        world.project_id,
        ExportScopeRequest(release_id=release_id, format_name="coco", recipe=AUGMENTED),
    )
    with pytest.raises(PreprocessingDriverNotFound) as refused:
        world.fixture.releases.export(
            release_id, exporters()["coco"], world.tmp_path / "out", recipe=AUGMENTED
        )

    assert _available(scope) == {}
    assert scope.unit(PreviewUnit.ASSET).reason == str(refused.value)


def test_an_export_that_needs_consent_says_so(world: World) -> None:
    world.promote()
    with world.fixture.workspace.unit_of_work() as uow:
        uow.annotations.add(_valid(world.assets[0], "lane"))
    release_id = world.release()
    lossy = world.open(ExportScopeRequest(release_id=release_id, format_name="voc"))
    whole = world.open(ExportScopeRequest(release_id=release_id, format_name="coco"))

    with pytest.raises(LossyExportNotConsented):
        world.fixture.releases.export(release_id, exporters()["voc"], world.tmp_path / "out")
    assert [note for note in lossy.notes if "consented" in note]
    world.fixture.releases.export(release_id, exporters()["coco"], world.tmp_path / "whole")
    assert whole.notes == ()


def test_a_token_no_preview_could_mint_is_refused_as_invalid(world: World) -> None:
    world.promote()
    scope = world.open(
        ExportScopeRequest(release_id=world.release(), format_name="coco", recipe=AUGMENTED)
    )
    payload = read_preview_token(str(scope.token))
    assert payload is not None
    document = payload.model_dump(mode="json")
    document["request"]["recipe"]["target"] = "\ud800"

    with pytest.raises(AnalyticsTokenInvalid):
        world.previews.members(world.project_id, encode_token(document), PreviewUnit.ASSET)
    with pytest.raises(ValueError, match="PreviewUnit"):
        world.previews.members(world.project_id, str(scope.token), "nonsense")  # type: ignore[arg-type]


def test_a_request_too_large_for_a_token_still_previews(tmp_path: Path) -> None:
    classes = [
        LabelClass(name=f"{index:03}-" + "x" * 90, geometries=(GeometryType.BBOX,))
        for index in range(ANALYTICS_MAX_TOKEN_LENGTH // 100)
    ]
    fixture = Fixture(tmp_path, images=2, classes=[*_CLASSES, *classes])
    job = fixture.working()
    fixture.annotations.add(job.id, [_valid(one, "sign") for one in fixture.assets])
    fixture.close_out(job)
    release = fixture.releases.publish(fixture.dataset_id, "v1")
    scope = PreviewScopeService(fixture.workspace, exporters=exporters()).open(
        fixture.project.id,
        ExportScopeRequest(
            release_id=release.id,
            format_name="coco",
            class_selection=ClassSelection(exclude=tuple(one.name for one in classes)),
        ),
    )
    assert scope.token is None and "too large" in str(scope.token_reason)
    assert _available(scope)["derived_sample"] == 2


# --- every kind --------------------------------------------------------------


def _requests(world: World) -> dict[type[Exception], PreviewScopeRequest]:
    with world.fixture.workspace.unit_of_work() as uow:
        (job,) = uow.ingest_jobs.list(uow.sources.list(world.project_id)[0].id)
    return {
        IngestJobNotFound: IngestScopeRequest(job_id=job.id),
        BatchNotFound: BatchScopeRequest(batch_id=world.fixture.batch_id),
        DatasetNotFound: world.split(),
        ReleaseNotFound: ExportScopeRequest(release_id=world.release(), format_name="coco"),
    }


def test_another_project_reads_no_scope_and_resolves_no_token(world: World) -> None:
    world.promote()
    foreign = world.fixture.projects.create("elsewhere").id
    for refusal, request in _requests(world).items():
        token = world.open(request).token
        assert token is not None
        with pytest.raises(refusal):
            world.previews.open(foreign, request)
        for unit in PreviewUnit:
            with pytest.raises(refusal):
                world.previews.members(foreign, token, unit)


def test_a_preview_token_is_no_selection_and_a_selection_token_still_is(world: World) -> None:
    world.promote()
    analytics = AnalyticsService(world.fixture.workspace)
    corrections = CorrectionService(world.fixture.workspace)
    for request in _requests(world).values():
        token = world.open(request).token
        assert token is not None and read_selection(token) is None
        for refused in (
            lambda token=token: corrections.plan(token, "fix"),
            lambda token=token: corrections.create(token, "fix"),
            lambda token=token: analytics.resolve_selection(token),
            lambda token=token: analytics.selected_assets(token),
        ):
            with pytest.raises(AnalyticsScopeUnsupported, match="not a dataset or a release"):
                refused()

    scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=world.fixture.dataset_id)
    result = analytics.query(AnalyticsQuery(scope=scope, metric=AnalyticsMetric.CLASS_COUNTS))
    assert result.selection is not None
    assert analytics.resolve_selection(result.selection.token).total == 8
    assert corrections.plan(result.selection.token, "fix").asset_count == 8
    for token in (result.selection.token, "x", encode_token({"preview": 1})):
        with pytest.raises(AnalyticsTokenInvalid):
            world.previews.members(world.project_id, token, PreviewUnit.ASSET)
    with pytest.raises(AnalyticsTokenInvalid):
        corrections.plan(encode_token({"preview": 1}), "fix")


def test_a_page_is_bounded_as_a_selection_page_is(world: World) -> None:
    token = world.open(BatchScopeRequest(batch_id=world.fixture.batch_id)).token
    assert token is not None
    for window in ({"limit": 0}, {"limit": 201}, {"offset": -1}):
        with pytest.raises(ValidationError):
            world.previews.members(world.project_id, token, PreviewUnit.ASSET, **window)
    past = world.previews.members(world.project_id, token, PreviewUnit.ASSET, offset=99)
    assert past.items == () and past.total == 8


def test_no_read_changes_the_workspace(world: World) -> None:
    world.promote()
    requests = _requests(world)

    def state() -> tuple[list[str], dict[str, str]]:
        root = world.fixture.root
        files = {
            str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*")
            if path.is_file() and "visionset.db" not in path.name
        }
        return dump(root), files

    before = state()
    for request in requests.values():
        scope = world.open(request)
        assert scope.token is not None
        for one in scope.units:
            if one.available:
                world.previews.members(world.project_id, scope.token, one.unit)
    assert state() == before
