"""AnnotationService: the one door to a label, and the schema it has to satisfy.

The progress sweep reads `ASSET_PROGRESS_TRANSITIONS` rather than restating it,
so `progress_after_annotating` cannot drift into a move the table forbids.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from io import BytesIO
from itertools import product
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from tests.fixtures.store_reads import CountingUnitOfWork, executed_statements

from visionset.kernel import (
    AnnotationGeometryOutOfBounds,
    AnnotationNotFound,
    AnnotationNotFromModel,
    AssetNotInJob,
    AssetNotWritable,
    BatchNotInAnnotation,
    DisallowedGeometry,
    DuplicateClassificationTag,
    EntityAlreadyExists,
    InvalidAnnotation,
    InvalidAttributeValue,
    JobFinished,
    JobNotFound,
    LabelClassNotInSchema,
    MissingRequiredAttribute,
    UnknownAttribute,
)
from visionset.kernel.domain import (
    ASSET_PROGRESS_TRANSITIONS,
    Annotation,
    AnnotationJob,
    AnnotationOperation,
    AnnotationReplacement,
    AnnotationsWritten,
    Asset,
    AssetProgress,
    Attribute,
    BatchState,
    BboxGeometry,
    BrowserSuggestionSource,
    ClassificationGeometry,
    ComponentRole,
    ConnectionType,
    GeometryType,
    InferenceComponent,
    InferenceConnection,
    InferenceProvenance,
    LabelClass,
    ModelCapability,
    OriginComponent,
    PolygonGeometry,
    ServedCapability,
    SuggestionSource,
    Task,
    label_source,
    progress_after_annotating,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    JobService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)

SIGN = LabelClass(
    name="sign",
    geometries=(GeometryType.BBOX,),
    attributes=(
        Attribute(name="occluded", kind="boolean", required=True),
        Attribute(name="weather", kind="select", options=("dry", "wet")),
    ),
)
LANE = LabelClass(name="lane", geometries=(GeometryType.POLYGON,))
KIOSK = LabelClass(
    name="kiosk",
    geometries=(GeometryType.CLASSIFICATION_TAG,),
    attributes=(
        Attribute(name="operator", kind="string"),
        Attribute(name="height", kind="number"),
        Attribute(name="lit", kind="boolean"),
        Attribute(name="condition", kind="select", options=("new", "worn")),
    ),
)
#: A class the project only learns about in schema version 2.
GHOST = LabelClass(name="ghost", geometries=(GeometryType.BBOX,))

UNANNOTATED = AssetProgress.UNANNOTATED
PRE_LABELED = AssetProgress.PRE_LABELED
ANNOTATED = AssetProgress.ANNOTATED
SKIPPED = AssetProgress.SKIPPED
REVIEW_PENDING = AssetProgress.REVIEW_PENDING
ACCEPTED = AssetProgress.ACCEPTED

#: The shortest legal walk from ``unannotated`` to each state.
_ROUTES: dict[AssetProgress, tuple[AssetProgress, ...]] = {
    UNANNOTATED: (),
    PRE_LABELED: (PRE_LABELED,),
    ANNOTATED: (ANNOTATED,),
    SKIPPED: (SKIPPED,),
    REVIEW_PENDING: (ANNOTATED, REVIEW_PENDING),
    ACCEPTED: (ANNOTATED, REVIEW_PENDING, ACCEPTED),
}

#: The same walks starting from ``annotated``, which is where an asset that
#: already carries labels sits. Only the settled states, because those are the
#: ones ``WRITABLE_PROGRESS`` refuses.
_ONWARD_FROM_ANNOTATED: dict[AssetProgress, tuple[AssetProgress, ...]] = {
    SKIPPED: (SKIPPED,),
    REVIEW_PENDING: (REVIEW_PENDING,),
    ACCEPTED: (REVIEW_PENDING, ACCEPTED),
}


def _box(asset_id: UUID, **overrides: Any) -> Annotation:
    """A valid ``sign``: a bbox carrying the one attribute that class requires."""
    fields: dict[str, Any] = {
        "asset_id": asset_id,
        "label_class": "sign",
        "schema_version": 1,
        "geometry": BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0),
        "attributes": {"occluded": False},
        "provenance": "human",
    }
    return Annotation(**{**fields, **overrides})


class Fixture:
    """A workspace with one three-asset batch, ready to be approved and worked."""

    def __init__(
        self,
        tmp_path: Path,
        name: str = "ws",
        *,
        assets: int = 3,
        classes: Sequence[LabelClass] = (SIGN, LANE, KIOSK),
        asset_width: int | None = None,
        asset_height: int | None = None,
    ) -> None:
        self.workspace = WorkspaceService.init(tmp_path / name)
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.schemas = SchemaService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.project = ProjectService(self.workspace).create(f"{name}-project")
        self.schemas.create_version(self.project.id, list(classes))
        self.asset_width = asset_width
        self.asset_height = asset_height
        self.assets = [self._asset(f"{name}-{index}") for index in range(assets)]
        self.batch = self.batches.create(self.project.id, "first", self.assets)

    def _asset(self, seed: str) -> UUID:
        content_hash = self.workspace.blob_store.put(BytesIO(seed.encode()))
        with self.workspace.unit_of_work() as uow:
            return uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=content_hash,
                    uri=f"/tmp/{seed}.png",
                    width=self.asset_width,
                    height=self.asset_height,
                )
            ).id

    def approved(self) -> AnnotationJob:
        """Approve the batch into one job, and stop there — nobody opened it."""
        self.batches.approve(self.batch.id)
        return self.batches.jobs(self.batch.id)[0]

    def working(self) -> AnnotationJob:
        """Approve, open the batch, and start its one job: annotation can happen."""
        job = self.approved()
        self.batches.start(self.batch.id)
        self.jobs.start(job.id)
        return self.jobs.get(job.id)

    def close_the_batch(self, job: AnnotationJob) -> None:
        """Settle every asset, finish the job, and complete the batch."""
        for asset_id in self.assets:
            self.jobs.mark(job.id, asset_id, ANNOTATED)
        self.jobs.complete(job.id)
        self.batches.complete(self.batch.id)

    def asset_in(self, job: AnnotationJob, progress: AssetProgress, index: int = 0) -> UUID:
        """One asset, walked to ``progress`` through JobService's real moves."""
        asset_id = self.assets[index]
        for step in _ROUTES[progress]:
            self.jobs.mark(job.id, asset_id, step)
        return asset_id

    def settle(self, job: AnnotationJob, asset_id: UUID, progress: AssetProgress) -> None:
        """Walk an asset that already carries labels onward to a settled state."""
        for step in _ONWARD_FROM_ANNOTATED[progress]:
            self.jobs.mark(job.id, asset_id, step)

    def progress_of(self, job: AnnotationJob, asset_id: UUID) -> AssetProgress:
        return self.jobs.get(job.id).progress[asset_id]

    def close(self) -> None:
        self.workspace.close()


# --- reading ------------------------------------------------------------------


def test_an_annotation_comes_back_as_it_went_in(tmp_path: Path) -> None:
    """Under its own id, stamped with the job it was written in whatever the caller claims.

    Nothing is filled in: an optional attribute may be absent, and a class that
    declares none takes none. Two boxes under one class are two facts.
    """
    fixture = Fixture(tmp_path)
    job = fixture.working()
    first, second, third = fixture.assets
    lane = Annotation(
        asset_id=first,
        label_class="lane",
        schema_version=1,
        geometry=PolygonGeometry(points=[(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)]),
        provenance="human",
    )
    proposed = [_box(first), _box(first, job_id=uuid4()), lane]
    mine = fixture.annotations.add(job.id, proposed)
    fixture.annotations.add(job.id, [_box(second)])

    assert mine == [one.model_copy(update={"job_id": job.id}) for one in proposed]
    assert [one.attributes for one in mine] == [{"occluded": False}, {"occluded": False}, {}]
    assert [fixture.annotations.get(one.id) for one in mine] == mine
    assert fixture.annotations.for_asset(job.id, first) == mine
    assert fixture.annotations.for_asset(job.id, third) == []
    fixture.close()


def test_reading_is_not_gated_on_the_batch_being_open(tmp_path: Path) -> None:
    """A label outlives the work that produced it; only writes need an open batch."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0])])
    fixture.close_the_batch(job)
    assert fixture.batches.get(fixture.batch.id).state is BatchState.COMPLETED

    assert fixture.annotations.get(stored.id) == stored
    assert fixture.annotations.for_asset(job.id, fixture.assets[0]) == [stored]
    fixture.close()


def test_an_unknown_job_or_asset_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    with pytest.raises(JobNotFound):
        fixture.annotations.for_asset(uuid4(), fixture.assets[0])
    with pytest.raises(JobNotFound):
        fixture.annotations.add(uuid4(), [])
    with pytest.raises(AssetNotInJob, match="fixed"):
        fixture.annotations.for_asset(job.id, uuid4())
    with pytest.raises(AssetNotInJob, match="fixed"):
        fixture.annotations.add(job.id, [_box(uuid4())])
    fixture.close()


# --- schema violations are a hard reject --------------------------------------


def test_an_annotation_the_pinned_version_rejects_is_not_stored(tmp_path: Path) -> None:
    """The geometry rule is per class, never the version's union."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    triangle = PolygonGeometry(points=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)])
    rejected: list[tuple[dict[str, Any], type[InvalidAnnotation], str]] = [
        ({"label_class": "unicorn"}, LabelClassNotInSchema, "not in schema version 1"),
        (
            {"label_class": "lane", "attributes": {}},
            DisallowedGeometry,
            "accepts polygon .* carries a bbox",
        ),
        ({"geometry": triangle}, DisallowedGeometry, "accepts bbox .* carries a polygon"),
        ({"attributes": {}}, MissingRequiredAttribute, "requires attribute 'occluded'"),
        (
            {"attributes": {"occluded": False, "colour": "red"}},
            UnknownAttribute,
            "does not declare 'colour'",
        ),
        (
            {"attributes": {"occluded": "yes"}},
            InvalidAttributeValue,
            "is a boolean but got str",
        ),
        (
            {"attributes": {"occluded": True, "weather": "foggy"}},
            InvalidAttributeValue,
            "'foggy' is not one of its options",
        ),
    ]

    for overrides, error, match in rejected:
        # one base for the family, so a surface answers 422 without naming five classes
        assert issubclass(error, InvalidAnnotation)
        with pytest.raises(error, match=match):
            fixture.annotations.add(job.id, [_box(asset_id, **overrides)])

        assert fixture.annotations.for_asset(job.id, asset_id) == [], match
        assert fixture.progress_of(job, asset_id) is UNANNOTATED, match
    fixture.close()


def test_add_accepts_a_box_outside_an_unmeasured_asset(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()

    stored = fixture.annotations.add(
        job.id,
        [_box(fixture.assets[0], geometry=BboxGeometry(x=101, y=20, width=5, height=5))],
    )

    assert len(stored) == 1
    fixture.close()


def test_add_reads_each_asset_once_however_many_boxes_it_carries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path, asset_width=100, asset_height=80)
    job = fixture.working()
    counted: list[CountingUnitOfWork] = []
    unit_of_work = fixture.workspace.unit_of_work

    @contextmanager
    def counting() -> Iterator[Any]:
        with unit_of_work() as uow:
            counted.append(CountingUnitOfWork(uow))
            yield counted[-1]

    monkeypatch.setattr(fixture.workspace, "unit_of_work", counting)
    fixture.annotations.add(
        job.id, [_box(asset_id) for asset_id in fixture.assets[:2] for _ in range(3)]
    )

    reads = sum((one.asset_reads for one in counted), Counter[UUID]())
    assert reads == dict.fromkeys(fixture.assets[:2], 1)
    fixture.close()


def test_add_refuses_a_payload_repeating_an_id_and_stores_none_of_it(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, asset_width=100, asset_height=80)
    job = fixture.working()
    box = _box(fixture.assets[0])

    with pytest.raises(EntityAlreadyExists, match=str(box.id)):
        fixture.annotations.add(job.id, [_box(fixture.assets[1]), box, box])

    for asset_id in fixture.assets[:2]:
        assert fixture.annotations.for_asset(job.id, asset_id) == []
    fixture.close()


def test_add_costs_the_same_statements_however_many_boxes_it_carries(
    tmp_path: Path,
) -> None:
    counts = []
    for boxes_per_asset in (1, 10):
        fixture = Fixture(tmp_path / str(boxes_per_asset), asset_width=100, asset_height=80)
        job = fixture.working()
        payload = [
            _box(asset_id) for asset_id in fixture.assets[:2] for _ in range(boxes_per_asset)
        ]
        with executed_statements() as statements:
            stored = fixture.annotations.add(job.id, payload)
        assert stored == [box.model_copy(update={"job_id": job.id}) for box in payload]
        counts.append(len(statements))
        fixture.close()
    assert counts[0] == counts[1]


def test_a_write_never_hydrates_a_whole_job_or_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path, asset_width=100, asset_height=80)
    job = fixture.working()
    unit_of_work = fixture.workspace.unit_of_work

    class _Forbidden:
        def get(self, entity_id: UUID) -> Any:
            raise AssertionError(f"a write hydrated {entity_id} with its whole child collection")

    class _Guarded(CountingUnitOfWork):
        @property
        def annotation_jobs(self) -> Any:
            return _Forbidden()

        @property
        def batches(self) -> Any:
            return _Forbidden()

    @contextmanager
    def guarded() -> Iterator[Any]:
        with unit_of_work() as uow:
            yield _Guarded(uow)

    monkeypatch.setattr(fixture.workspace, "unit_of_work", guarded)
    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0])])
    moved = stored.geometry.model_copy(update={"x": 5.0})
    fixture.annotations.update(job.id, [stored.model_copy(update={"geometry": moved})])
    fixture.annotations.delete(job.id, [stored.id])
    fixture.close()


def test_add_refuses_a_later_box_on_an_asset_an_earlier_box_already_read(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, asset_width=100, asset_height=80)
    job = fixture.working()
    first, second = fixture.assets[:2]

    with pytest.raises(AnnotationGeometryOutOfBounds) as raised:
        fixture.annotations.add(
            job.id,
            [
                _box(first),
                _box(second),
                _box(second, geometry=BboxGeometry(x=101, y=20, width=5, height=5)),
            ],
        )

    assert raised.value.index == 2
    assert str(raised.value) == (
        f"a bbox annotation on asset {second} has no overlap with its 100 by 80 pixel frame"
    )
    for asset_id in (first, second):
        assert fixture.annotations.for_asset(job.id, asset_id) == []
        assert fixture.progress_of(job, asset_id) is UNANNOTATED
    fixture.close()


def test_enter_unreviewed_refuses_a_model_box_outside_a_measured_asset(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, asset_width=100, asset_height=80)
    job = fixture.working()

    with pytest.raises(AnnotationGeometryOutOfBounds) as raised:
        fixture.annotations.enter_unreviewed(
            job.id,
            [
                _box(
                    fixture.assets[0],
                    geometry=BboxGeometry(x=101, y=20, width=5, height=5),
                    provenance="model",
                    model_ref="model-v1",
                )
            ],
        )

    assert raised.value.index == 0
    assert fixture.annotations.for_asset(job.id, fixture.assets[0]) == []
    assert fixture.progress_of(job, fixture.assets[0]) is UNANNOTATED
    fixture.close()


#: One class, two shapes. The whole point of #584: a sign photographed close up is
#: worth outlining and one at the end of the street is worth boxing, and they are
#: the same class.
BOTH = LabelClass(
    name="sign",
    geometries=(GeometryType.BBOX, GeometryType.POLYGON),
    attributes=(Attribute(name="occluded", kind="boolean", required=True),),
)


def test_a_class_accepting_two_geometries_accepts_either_of_them(tmp_path: Path) -> None:
    """Both, in one call, under one class — which is the feature.

    Written as one `add` rather than two so the all-or-nothing write is exercised
    too: a gate that admitted the box and refused the polygon would store neither
    and this would fail on the count rather than on the refusal.
    """
    fixture = Fixture(tmp_path, classes=(BOTH,))
    job = fixture.working()

    stored = fixture.annotations.add(
        job.id,
        [
            _box(fixture.assets[0]),
            _box(
                fixture.assets[0],
                geometry=PolygonGeometry(points=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]),
            ),
        ],
    )

    assert [one.geometry.type for one in stored] == [GeometryType.BBOX, GeometryType.POLYGON]

    # Membership, not "anything goes" — the half a widened gate loses silently.
    with pytest.raises(DisallowedGeometry, match="accepts bbox, polygon"):
        fixture.annotations.add(
            job.id,
            [_box(fixture.assets[1], geometry=ClassificationGeometry(), attributes={})],
        )
    assert fixture.annotations.for_asset(job.id, fixture.assets[1]) == []
    fixture.close()


# --- provenance is the model's own rule, never the service's ------------------


def test_a_model_annotation_without_a_model_ref_cannot_be_built() -> None:
    """It never reaches a service, which is why there is no `InvalidProvenance`."""
    with pytest.raises(ValidationError, match="model_ref"):
        _box(uuid4(), provenance="model")

    assert _box(uuid4(), provenance="model", model_ref="yolo@3").model_ref == "yolo@3"
    for confidence in (-0.1, 1.5):
        with pytest.raises(ValidationError, match="confidence"):
            _box(uuid4(), confidence=confidence)


# --- identity: the id is the annotation's, the version is the batch's ---------


def test_the_stored_version_is_the_batch_pin_not_the_projects_active_one(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    # **A narrowing version, and it has to be**: an additive one now moves this
    # batch's pin onto it (#381), so the divergence this test is about would not
    # exist. Dropping `kiosk` while adding `ghost` is destructive, so the pin stays
    # where it was and the two versions genuinely differ — which is the only state
    # in which "the pin judges, not the active version" is a claim at all.
    fixture.schemas.create_version(fixture.project.id, [SIGN, LANE, GHOST], allow_destructive=True)
    assert fixture.schemas.get_active(fixture.project.id).version == 2
    assert fixture.batches.get(fixture.batch.id).schema_version == 1

    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0], schema_version=99)])
    assert stored.schema_version == 1
    assert fixture.annotations.get(stored.id).schema_version == 1

    # and the pin is what judges, too: a class only version 2 knows is refused
    with pytest.raises(LabelClassNotInSchema, match="version 1"):
        fixture.annotations.add(
            job.id, [_box(fixture.assets[1], label_class="ghost", attributes={})]
        )
    fixture.close()


def test_update_addresses_by_uuid_and_keeps_the_stored_asset(tmp_path: Path) -> None:
    """Moving a label to another asset is a delete and an add, never an edit."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0])])

    (replaced,) = fixture.annotations.update(
        job.id,
        [
            _box(
                fixture.assets[1],  # ignored: the stored asset wins
                id=stored.id,
                geometry=BboxGeometry(x=9.0, y=9.0, width=1.0, height=1.0),
                attributes={"occluded": True},
            )
        ],
    )

    assert replaced.id == stored.id
    assert replaced.asset_id == fixture.assets[0]
    assert replaced.attributes == {"occluded": True}
    assert fixture.annotations.for_asset(job.id, fixture.assets[1]) == []
    assert fixture.annotations.for_asset(job.id, fixture.assets[0]) == [replaced]
    fixture.close()


_MODEL_MADE: dict[str, Any] = {
    "provenance": "model",
    "model_ref": "acme/detector@abc123",
    "confidence": 0.62,
}
_CLAIMED_MODEL: dict[str, Any] = {
    "provenance": "model",
    "model_ref": "other/model@1",
    "confidence": 0.9,
}
_MOVED = BboxGeometry(x=5.0, y=5.0, width=10.0, height=10.0)


def test_an_edit_claiming_another_origin_is_refused(tmp_path: Path) -> None:
    """Who made a label is not the editor's to change, and the culprit is named."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    honest, model, human = fixture.annotations.add(
        job.id,
        [
            _box(fixture.assets[0]),
            _box(fixture.assets[0], **_MODEL_MADE),
            _box(fixture.assets[0]),
        ],
    )

    for stored, claimed in (
        (model, {}),
        (model, {**_MODEL_MADE, "model_ref": "other/model@1"}),
        (model, {**_MODEL_MADE, "confidence": 0.9}),
        (human, _CLAIMED_MODEL),
        (human, {"confidence": 0.9}),
    ):
        with pytest.raises(InvalidAnnotation, match="edit cannot make it") as refused:
            fixture.annotations.update(
                job.id,
                [
                    _box(fixture.assets[0], id=honest.id, geometry=_MOVED),
                    _box(fixture.assets[0], id=stored.id, geometry=_MOVED, **claimed),
                ],
            )

        assert refused.value.index == 1, claimed
        assert fixture.annotations.for_asset(job.id, fixture.assets[0]) == [honest, model, human]
    fixture.close()


@pytest.mark.parametrize(
    "sent",
    [{}, {"model_ref": _MODEL_MADE["model_ref"], "confidence": _MODEL_MADE["confidence"]}],
    ids=["left-out", "resent"],
)
def test_an_edit_keeps_who_made_the_label(tmp_path: Path, sent: dict[str, Any]) -> None:
    """A box a person moved is still a model's box, with the model's own ref and score."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0], **_MODEL_MADE)])
    edit = AnnotationReplacement(
        id=stored.id,
        label_class=stored.label_class,
        geometry=_MOVED,
        attributes=stored.attributes,
        provenance=stored.provenance,
        **sent,
    )

    (replaced,) = fixture.annotations.update(job.id, [edit])

    kept = (stored.provenance, stored.model_ref, stored.confidence)
    assert (replaced.provenance, replaced.model_ref, replaced.confidence) == kept
    assert replaced.geometry == _MOVED
    assert fixture.annotations.get(stored.id) == replaced
    fixture.close()


def test_an_id_that_is_not_stored_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()

    with pytest.raises(AnnotationNotFound, match="no annotation"):
        fixture.annotations.update(job.id, [_box(fixture.assets[0], id=uuid4())])
    with pytest.raises(AnnotationNotFound, match="no annotation"):
        fixture.annotations.delete(job.id, [uuid4()])
    fixture.close()


def test_an_annotation_from_another_workspace_reads_as_missing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    stranger = Fixture(tmp_path, "two")
    theirs_job = stranger.working()
    (theirs,) = stranger.annotations.add(theirs_job.id, [_box(stranger.assets[0])])

    with pytest.raises(AnnotationNotFound):
        fixture.annotations.get(theirs.id)
    fixture.close()
    stranger.close()


# --- progress follows the annotations, and only for three of its states ------


def test_every_move_annotating_can_make_is_one_the_table_allows() -> None:
    """Read against `ASSET_PROGRESS_TRANSITIONS`, so the rule cannot drift from it.

    The states nothing moves are people's decisions, and stay with `JobService.mark`.
    """
    moved = set()
    for current in AssetProgress:
        for has_annotations, undone in product((True, False), repeat=2):
            target = progress_after_annotating(
                current, has_annotations=has_annotations, acceptance_undone=undone
            )
            if target is not None:
                assert target in ASSET_PROGRESS_TRANSITIONS[current], current
                moved.add(current)
    assert moved == {UNANNOTATED, ANNOTATED, PRE_LABELED}


def test_progress_follows_the_first_label_in_and_the_last_label_out(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    assert fixture.progress_of(job, asset_id) is UNANNOTATED

    first, second = fixture.annotations.add(job.id, [_box(asset_id), _box(asset_id)])
    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.annotations.update(job.id, [_box(asset_id, id=first.id, attributes={"occluded": True})])
    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.annotations.delete(job.id, [first.id])
    assert fixture.progress_of(job, asset_id) is ANNOTATED

    # The same id twice in one call is one deletion.
    assert fixture.annotations.delete(job.id, [second.id, second.id]) == 1
    assert fixture.progress_of(job, asset_id) is UNANNOTATED
    fixture.close()


def test_a_decision_somebody_made_is_not_overwritten_by_a_label(tmp_path: Path) -> None:
    """Skipping, submitting and accepting are people's calls, not consequences.

    The gate stands in front of all three writes, not only the one that adds: an
    asset reaches a settled state carrying labels, so update and delete are the two
    that a caller actually has something to aim at.
    """
    fixture = Fixture(tmp_path)
    job = fixture.working()
    for asset_id, decided in zip(fixture.assets, _ONWARD_FROM_ANNOTATED, strict=True):
        (stored,) = fixture.annotations.add(job.id, [_box(asset_id)])
        fixture.settle(job, asset_id, decided)

        with pytest.raises(AssetNotWritable, match=decided.value):
            fixture.annotations.add(job.id, [_box(asset_id)])
        with pytest.raises(AssetNotWritable):
            fixture.annotations.update(
                job.id, [_box(asset_id, id=stored.id, attributes={"occluded": True})]
            )
        with pytest.raises(AssetNotWritable):
            fixture.annotations.delete(job.id, [stored.id])

        assert fixture.progress_of(job, asset_id) is decided
        assert fixture.annotations.for_asset(job.id, asset_id) == [stored], decided
    fixture.close()


def test_taking_a_skip_back_makes_the_asset_writable_again(tmp_path: Path) -> None:
    """The refusal names a state, and the transition table is how a caller leaves it.

    ``skipped -> unannotated`` is the take-it-back edge, and it is the whole
    remedy for the one settled state that has one. ``accepted`` has no exit, which
    is why correcting that needs a new batch rather than a progress move.
    """
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.asset_in(job, SKIPPED)

    fixture.jobs.mark(job.id, asset_id, UNANNOTATED)
    (stored,) = fixture.annotations.add(job.id, [_box(asset_id)])

    assert fixture.progress_of(job, asset_id) is ANNOTATED
    assert [a.id for a in fixture.annotations.for_asset(job.id, asset_id)] == [stored.id]
    fixture.close()


def test_progress_keeps_the_stored_order_when_annotations_move_it(tmp_path: Path) -> None:
    """The dict is rewritten one key at a time, so `position` — and paging — hold."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    fixture.annotations.add(job.id, [_box(fixture.assets[1])])

    assert list(fixture.jobs.get(job.id).progress) == fixture.assets
    assert [a.id for a in fixture.jobs.next_pending(job.id, 9)] == [
        fixture.assets[0],
        fixture.assets[2],
    ]
    fixture.close()


# --- work only happens inside an open batch -----------------------------------


def test_no_annotation_is_written_before_a_batch_opens_or_after_it_completes(
    tmp_path: Path,
) -> None:
    """A write into a closed batch is a bug whether or not the payload is also wrong,
    and the refusal is of the call, so it blames no position in it."""
    approved, completed = Fixture(tmp_path, "approved"), Fixture(tmp_path, "completed")
    waiting = approved.approved()
    done = completed.working()
    (stored,) = completed.annotations.add(done.id, [_box(completed.assets[0])])
    completed.close_the_batch(done)

    for fixture, job, held in ((approved, waiting, uuid4()), (completed, done, stored.id)):
        asset_id = fixture.assets[0]
        for payload in ([_box(asset_id)], [_box(asset_id, label_class="unicorn")], []):
            with pytest.raises(BatchNotInAnnotation, match="in annotation") as refusal:
                fixture.annotations.add(job.id, payload)
            assert refusal.value.index is None
        with pytest.raises(BatchNotInAnnotation):
            fixture.annotations.update(job.id, [_box(asset_id, id=held)])
        with pytest.raises(BatchNotInAnnotation):
            fixture.annotations.delete(job.id, [held])
        fixture.close()


def test_no_annotation_is_written_into_a_finished_job(tmp_path: Path) -> None:
    """The gate the batch gate above cannot stand in for.

    `JobService.complete` does not complete the batch — `BatchService` derives
    that separately — so the ordinary state of a finished job is inside a batch
    that is still `in_annotation`. `require_open_batch` passes there, the asset's
    progress is `annotated` and therefore writable, and every one of these three
    calls used to be accepted: labels landing in work whose own record already
    said it was over, where nobody would look for them.
    """
    fixture = Fixture(tmp_path)
    job = fixture.working()
    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0])])
    for asset_id in fixture.assets:
        fixture.jobs.mark(job.id, asset_id, ANNOTATED)
    fixture.jobs.complete(job.id)
    assert fixture.batches.get(fixture.batch.id).state is BatchState.IN_ANNOTATION

    with pytest.raises(JobFinished, match="does not re-open"):
        fixture.annotations.add(job.id, [_box(fixture.assets[0])])
    with pytest.raises(JobFinished):
        fixture.annotations.add(job.id, [])
    with pytest.raises(JobFinished):
        fixture.annotations.update(job.id, [_box(fixture.assets[0], id=stored.id)])
    with pytest.raises(JobFinished):
        fixture.annotations.delete(job.id, [stored.id])

    # Nothing moved: the box that was there is still there, unchanged.
    assert [a.id for a in fixture.annotations.for_asset(job.id, fixture.assets[0])] == [stored.id]
    fixture.close()


# --- all or nothing -----------------------------------------------------------


# --- which one was at fault ---------------------------------------------------


def test_a_refusal_names_the_position_of_the_annotation_that_caused_it(tmp_path: Path) -> None:
    """Nothing was written, so the position is the only handle on the culprit."""
    fixture = Fixture(tmp_path)
    job = fixture.working()

    with pytest.raises(MissingRequiredAttribute) as refusal:
        fixture.annotations.add(
            job.id,
            [
                _box(fixture.assets[0]),
                _box(fixture.assets[1]),
                _box(fixture.assets[2], attributes={}),
            ],
        )

    assert refusal.value.index == 2
    fixture.close()


def test_the_position_is_the_callers_own_on_update(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    first, second = fixture.annotations.add(
        job.id, [_box(fixture.assets[0]), _box(fixture.assets[1])]
    )

    with pytest.raises(LabelClassNotInSchema) as refusal:
        fixture.annotations.update(
            job.id,
            [
                first.model_copy(update={"attributes": {"occluded": True}}),
                second.model_copy(update={"label_class": "ghost"}),
            ],
        )

    assert refusal.value.index == 1
    fixture.close()


def test_a_repeated_id_does_not_shift_the_position_a_deletion_blames(tmp_path: Path) -> None:
    """``[a, a, b]`` deduplicates to two, but ``b`` is still the caller's index 2."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0])])
    stranger = uuid4()

    with pytest.raises(AnnotationNotFound) as refusal:
        fixture.annotations.delete(job.id, [stored.id, stored.id, stranger])

    assert refusal.value.index == 2
    fixture.close()


# --- attribute values round-trip through the store ----------------------------


def test_every_attribute_kind_survives_a_close_and_a_reopen(tmp_path: Path) -> None:
    """Read back from a genuinely re-opened file, not from an in-memory copy."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    values: dict[str, Any] = {
        "operator": "city",
        "height": 2.5,
        "lit": True,
        "condition": "worn",
    }
    (stored,) = fixture.annotations.add(
        job.id,
        [
            Annotation(
                asset_id=fixture.assets[0],
                label_class="kiosk",
                schema_version=1,
                geometry=ClassificationGeometry(),
                attributes=values,
                provenance="human",
            )
        ],
    )
    root = fixture.workspace.root
    fixture.close()

    reopened = WorkspaceService.open(root)
    again = AnnotationService(reopened).get(stored.id)
    assert again.attributes == values
    assert again.geometry == ClassificationGeometry()
    reopened.close()


def test_a_row_written_without_attributes_reads_as_none_recorded(tmp_path: Path) -> None:
    """What migration 5 does to the annotations that were already on disk.

    Their column arrives by `ALTER TABLE`, and its `server_default` is what makes
    them mean "no values recorded" rather than break on the next read.
    """
    fixture = Fixture(tmp_path)
    fixture.working()
    legacy = uuid4()

    store = fixture.workspace.metadata_store
    with store.engine.begin() as connection:  # type: ignore[attr-defined]
        connection.execute(
            text(
                "insert into annotation (id, asset_id, label_class, schema_version, "
                "geometry, provenance) "
                "values (:id, :asset, 'lane', 1, :geometry, 'import')"
            ),
            {
                "id": legacy.hex,
                "asset": fixture.assets[0].hex,
                "geometry": '{"type": "polygon", "points": [[0, 0], [4, 0], [4, 4]]}',
            },
        )

    assert fixture.annotations.get(legacy).attributes == {}
    fixture.close()


# --- the loop closes ----------------------------------------------------------


def test_annotating_every_asset_carries_the_batch_to_completed(tmp_path: Path) -> None:
    """The M1 exit criterion in miniature: no `mark`, and nothing reaches past a service."""
    fixture = Fixture(tmp_path)
    job = fixture.working()

    for asset in fixture.jobs.next_pending(job.id, 99):
        fixture.annotations.add(job.id, [_box(asset.id)])

    assert fixture.jobs.job_progress(job.id)[ANNOTATED] == len(fixture.assets)
    assert fixture.jobs.complete(job.id).state.value == "completed"
    assert fixture.batches.complete(fixture.batch.id).state is BatchState.COMPLETED
    fixture.close()


# --- one tag per (asset, class) -----------------------------------------------


def _tag(asset_id: UUID, **overrides: Any) -> Annotation:
    """A valid ``kiosk``: the schema's one classification-tag class."""
    fields: dict[str, Any] = {
        "asset_id": asset_id,
        "label_class": "kiosk",
        "schema_version": 1,
        "geometry": ClassificationGeometry(),
        "provenance": "human",
    }
    return Annotation(**{**fields, **overrides})


def test_a_second_tag_of_the_same_class_on_one_asset_is_refused(tmp_path: Path) -> None:
    """A ``ClassificationGeometry`` has zero fields, so the second tag is the
    same statement made twice — not a second fact the way two boxes are."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    first, second = fixture.assets[:2]

    # Caught within one call too, and blamed on the position that could not be honoured.
    with pytest.raises(DuplicateClassificationTag) as refusal:
        fixture.annotations.add(job.id, [_tag(first), _tag(first)])
    assert refusal.value.index == 1
    assert fixture.annotations.for_asset(job.id, first) == []

    tag, _ = fixture.annotations.add(job.id, [_tag(first), _tag(second)])
    with pytest.raises(DuplicateClassificationTag):
        fixture.annotations.add(job.id, [_tag(first)])

    # The row being replaced is itself stored, and is not its own duplicate.
    assert fixture.annotations.update(job.id, [tag]) == [tag]
    fixture.close()


def test_an_update_cannot_collide_with_a_tag_already_there(tmp_path: Path) -> None:
    """Two classes, one asset, and a replacement that would make them one."""
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(
        fixture.project.id,
        [
            SIGN,
            LANE,
            KIOSK,
            LabelClass(name="booth", geometries=(GeometryType.CLASSIFICATION_TAG,)),
        ],
    )
    job = fixture.working()
    asset_id = fixture.assets[0]
    stored = fixture.annotations.add(job.id, [_tag(asset_id), _tag(asset_id, label_class="booth")])

    with pytest.raises(DuplicateClassificationTag):
        fixture.annotations.update(job.id, [stored[1].model_copy(update={"label_class": "kiosk"})])
    fixture.close()


# --- which round produced this label (audit G3) -------------------------------


def test_replacing_a_label_records_the_round_that_replaced_it(tmp_path: Path) -> None:
    """``job_id`` and ``asset_id`` go opposite ways on an update, on purpose.

    ``asset_id`` is preserved from the stored annotation, because moving a label
    to another asset is a delete and an add rather than an edit. ``job_id`` is
    stamped with the job doing the replacing, because it answers *which round
    produced the label as it now stands* — and a replacement is a thing this
    round produced. Preserving it would make the field mean "first written in",
    which goes stale the moment a correction round edits.
    """
    fixture = Fixture(tmp_path)
    job = fixture.working()
    (stored,) = fixture.annotations.add(job.id, [_box(fixture.assets[0])])

    (replaced,) = fixture.annotations.update(
        job.id, [stored.model_copy(update={"job_id": None, "label_class": SIGN.name})]
    )

    assert replaced.job_id == job.id
    assert replaced.asset_id == stored.asset_id


def _prediction(asset_id: UUID, **overrides: Any) -> Annotation:
    """A valid ``sign`` a model produced: model provenance, ref and score."""
    fields: dict[str, Any] = {
        "provenance": "model",
        "model_ref": "acme/detector@abc123",
        "confidence": 0.62,
    }
    return _box(asset_id, **{**fields, **overrides})


def test_unreviewed_labels_land_pre_labeled_and_stay_editable(tmp_path: Path) -> None:
    """The labels and the move are one write, so neither can be seen alone."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]

    (stored,) = fixture.annotations.enter_unreviewed(job.id, [_prediction(asset_id)])

    assert stored.provenance == "model"
    assert stored.model_ref == "acme/detector@abc123"
    assert fixture.progress_of(job, asset_id) is AssetProgress.PRE_LABELED
    # The point of the whole change: a person can correct it with no move first.
    fixture.annotations.add(job.id, [_box(asset_id)])
    assert fixture.progress_of(job, asset_id) is AssetProgress.ANNOTATED
    fixture.close()


def _pre_labeled(tmp_path: Path) -> tuple[Fixture, AnnotationJob, UUID, Annotation]:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (guess,) = fixture.annotations.enter_unreviewed(job.id, [_prediction(asset_id)])
    return fixture, job, asset_id, guess


def test_undoing_an_acceptance_returns_the_frame_to_review(tmp_path: Path) -> None:
    fixture, job, asset_id, guess = _pre_labeled(tmp_path)
    for _ in ("accept", "redo"):
        accepted = fixture.annotations.add(job.id, [_prediction(asset_id), _prediction(asset_id)])
        assert fixture.progress_of(job, asset_id) is ANNOTATED
        fixture.annotations.delete(job.id, [accepted[0].id])
        assert fixture.progress_of(job, asset_id) is ANNOTATED
        fixture.annotations.delete(job.id, [accepted[1].id])
        assert fixture.progress_of(job, asset_id) is PRE_LABELED
    assert fixture.annotations.for_asset(job.id, asset_id) == [guess]

    for _ in ("save as it stands", "retry"):
        fixture.annotations.update(job.id, [guess])
        assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.close()


def test_work_after_an_acceptance_must_be_undone_too(tmp_path: Path) -> None:
    """The save sends deletes, then edits, then creations, so any of them can come last."""
    fixture, job, asset_id, guess = _pre_labeled(tmp_path)
    (accepted,) = fixture.annotations.add(job.id, [_prediction(asset_id)])
    (drawn,) = fixture.annotations.add(job.id, [_box(asset_id)])
    fixture.annotations.update(
        job.id, [guess.model_copy(update={"attributes": {"occluded": True}})]
    )

    fixture.annotations.delete(job.id, [accepted.id, drawn.id])
    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.annotations.update(job.id, [guess])
    assert fixture.progress_of(job, asset_id) is PRE_LABELED

    fixture.close()


def test_an_undo_that_empties_the_frame_first_still_returns_it_to_review(tmp_path: Path) -> None:
    fixture, job, asset_id, guess = _pre_labeled(tmp_path)
    (accepted,) = fixture.annotations.add(job.id, [_prediction(asset_id, confidence=0.9)])
    fixture.annotations.delete(job.id, [guess.id])

    fixture.annotations.delete(job.id, [accepted.id])
    assert fixture.progress_of(job, asset_id) is UNANNOTATED
    fixture.annotations.add(job.id, [guess.model_copy(update={"id": uuid4()})])
    assert fixture.progress_of(job, asset_id) is PRE_LABELED
    fixture.close()


def test_a_save_that_undoes_the_acceptance_and_draws_can_itself_be_undone(tmp_path: Path) -> None:
    fixture, job, asset_id, _ = _pre_labeled(tmp_path)
    (accepted,) = fixture.annotations.add(job.id, [_prediction(asset_id)])
    fixture.annotations.delete(job.id, [accepted.id])
    (drawn,) = fixture.annotations.add(job.id, [_box(asset_id)])
    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.annotations.delete(job.id, [drawn.id])
    assert fixture.progress_of(job, asset_id) is PRE_LABELED

    fixture.jobs.mark(job.id, asset_id, ANNOTATED)
    (drawn,) = fixture.annotations.add(job.id, [_box(asset_id)])
    fixture.annotations.delete(job.id, [drawn.id])
    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.close()


@pytest.mark.parametrize(
    "judgment", ["confirm", "bulk confirm", "edit", "draw", "retake", "restate"]
)
def test_a_frame_a_person_judged_stays_annotated_when_an_acceptance_is_undone(
    tmp_path: Path, judgment: str
) -> None:
    fixture, job, asset_id, guess = _pre_labeled(tmp_path)
    if judgment == "confirm":
        fixture.jobs.mark(job.id, asset_id, ANNOTATED)
    elif judgment == "bulk confirm":
        fixture.jobs.confirm_pre_labeled(job.id)
    elif judgment == "edit":
        fixture.annotations.update(
            job.id, [guess.model_copy(update={"attributes": {"occluded": True}})]
        )
    elif judgment == "draw":
        (drawn,) = fixture.annotations.add(job.id, [_box(asset_id)])
        fixture.annotations.delete(job.id, [drawn.id])
    judged_after = judgment in {"retake", "restate"}
    assert (fixture.progress_of(job, asset_id) is PRE_LABELED) is judged_after

    (accepted,) = fixture.annotations.add(job.id, [_prediction(asset_id)])
    if judgment == "retake":
        fixture.jobs.mark(job.id, asset_id, REVIEW_PENDING)
    if judged_after:
        fixture.jobs.mark(job.id, asset_id, ANNOTATED)
    fixture.annotations.delete(job.id, [accepted.id])
    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.close()


def test_entering_unreviewed_labels_refuses_any_asset_not_untouched(tmp_path: Path) -> None:
    """Only a model's labels, only onto untouched assets, and all of a call or none."""
    fixture = Fixture(tmp_path, assets=4)
    job = fixture.working()
    guessed, drawn, skipped, untouched = fixture.assets
    enter = fixture.annotations.enter_unreviewed
    held = {
        guessed: enter(job.id, [_prediction(guessed)]),
        drawn: fixture.annotations.add(job.id, [_box(drawn)]),
        skipped: [],
        untouched: [],
    }
    fixture.jobs.mark(job.id, skipped, SKIPPED)

    for asset_id in (guessed, drawn, skipped):
        with pytest.raises(AssetNotWritable):
            enter(job.id, [_prediction(asset_id)])
    with pytest.raises(AnnotationNotFromModel):
        enter(job.id, [_box(untouched)])
    with pytest.raises(LabelClassNotInSchema):
        enter(job.id, [_prediction(untouched), _prediction(untouched, label_class="ghost")])

    for asset_id, labels in held.items():
        assert fixture.annotations.for_asset(job.id, asset_id) == labels
    assert fixture.jobs.get(job.id).progress == {
        guessed: PRE_LABELED,
        drawn: ANNOTATED,
        skipped: SKIPPED,
        untouched: UNANNOTATED,
    }
    fixture.close()


def test_a_failure_inside_the_call_leaves_neither_labels_nor_a_move(tmp_path: Path) -> None:
    """The crash window the composition would have: labels at ``annotated``.

    Provoked at the last possible moment — the progress write — so the labels are
    already in the session when it fails. Both must roll back, or the asset is
    left carrying unreviewed labels at a state that claims somebody wrote them.
    """
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    service = AnnotationService(fixture.workspace)

    def explode(*_: Any, **__: Any) -> None:
        raise RuntimeError("the worker died here")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("visionset.kernel.services.annotation_service._refresh_progress", explode)
        with pytest.raises(RuntimeError):
            service.enter_unreviewed(job.id, [_prediction(asset_id)])

    assert fixture.annotations.for_asset(job.id, asset_id) == []
    assert fixture.progress_of(job, asset_id) is AssetProgress.UNANNOTATED
    fixture.close()


def test_a_skipped_and_restored_asset_keeps_its_labels_and_is_refused(tmp_path: Path) -> None:
    """``annotated -> skipped -> unannotated`` deletes no labels, so progress
    alone lies about the asset being untouched. A model must not land beside a
    person's boxes just because the marker cycled back to ``unannotated``."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (human,) = fixture.annotations.add(job.id, [_box(asset_id)])
    fixture.jobs.mark(job.id, asset_id, AssetProgress.SKIPPED)
    fixture.jobs.mark(job.id, asset_id, AssetProgress.UNANNOTATED)
    assert fixture.progress_of(job, asset_id) is AssetProgress.UNANNOTATED

    with pytest.raises(AssetNotWritable):
        fixture.annotations.enter_unreviewed(job.id, [_prediction(asset_id)])

    assert fixture.annotations.for_asset(job.id, asset_id) == [human]
    assert fixture.progress_of(job, asset_id) is AssetProgress.UNANNOTATED
    fixture.close()


def test_a_replacing_write_supersedes_a_models_labels_and_stays_pre_labeled(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (first,) = fixture.annotations.enter_unreviewed(job.id, [_prediction(asset_id)])
    captured: list[AnnotationsWritten] = []
    fixture.workspace.event_bus.subscribe(AnnotationsWritten, captured.append)

    (second,) = fixture.annotations.enter_unreviewed(
        job.id, [_prediction(asset_id, confidence=0.41)], replacing={asset_id}
    )

    remaining = fixture.annotations.for_asset(job.id, asset_id)
    assert [a.id for a in remaining] == [second.id]
    assert first.id not in {a.id for a in remaining}
    assert fixture.progress_of(job, asset_id) is AssetProgress.PRE_LABELED
    (event,) = captured
    assert event.operation is AnnotationOperation.ADD
    assert event.annotation_ids == (second.id,)

    # And a person can still take the replaced frame over.
    fixture.annotations.add(job.id, [_box(asset_id)])
    assert fixture.progress_of(job, asset_id) is ANNOTATED
    fixture.close()


def test_a_replacing_write_that_lands_nothing_returns_the_frame_to_unannotated(
    tmp_path: Path,
) -> None:
    """The model no longer finds anything here: the stale guess goes, and the
    frame reads as untouched — which is what it now is."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    asset_id = fixture.assets[0]
    (outgoing,) = fixture.annotations.enter_unreviewed(job.id, [_prediction(asset_id)])
    captured: list[AnnotationsWritten] = []
    fixture.workspace.event_bus.subscribe(AnnotationsWritten, captured.append)

    assert fixture.annotations.enter_unreviewed(job.id, [], replacing={asset_id}) == []

    (event,) = captured
    assert event.operation is AnnotationOperation.DELETE
    assert event.asset_ids == (asset_id,)
    assert event.annotation_ids == (outgoing.id,)
    assert fixture.annotations.for_asset(job.id, asset_id) == []
    assert fixture.progress_of(job, asset_id) is AssetProgress.UNANNOTATED
    fixture.close()


def test_a_replacing_write_refuses_a_frame_a_person_took_over(tmp_path: Path) -> None:
    """Confirming, editing, skipping and submitting for review are judgments; a model's
    re-run never undoes one."""
    fixture = Fixture(tmp_path, assets=4)
    job = fixture.working()
    edited, confirmed, skipped, submitted = fixture.assets
    fixture.annotations.enter_unreviewed(job.id, [_prediction(one) for one in fixture.assets])
    fixture.annotations.add(job.id, [_box(edited)])
    fixture.jobs.mark(job.id, confirmed, ANNOTATED)
    fixture.jobs.mark(job.id, skipped, SKIPPED)
    fixture.jobs.mark(job.id, submitted, ANNOTATED)
    fixture.jobs.mark(job.id, submitted, REVIEW_PENDING)

    for asset_id in fixture.assets:
        before = fixture.annotations.for_asset(job.id, asset_id)
        with pytest.raises(AssetNotWritable):
            fixture.annotations.enter_unreviewed(
                job.id, [_prediction(asset_id, confidence=0.41)], replacing={asset_id}
            )
        assert fixture.annotations.for_asset(job.id, asset_id) == before
    fixture.close()


def test_a_refused_replacing_write_leaves_the_old_labels_in_place(tmp_path: Path) -> None:
    """Labels out and labels in are one transaction: a frame never holds half of two rounds.

    ``replacing`` names frames a model already labeled; an untouched frame is
    entered through the ordinary path, never through the replacing one.
    """
    fixture = Fixture(tmp_path)
    job = fixture.working()
    guessed, untouched = fixture.assets[:2]
    old = fixture.annotations.enter_unreviewed(job.id, [_prediction(guessed)])
    bad_class = [_prediction(guessed), _prediction(guessed, label_class="no-such-class")]

    for labels, asset_id, refusal in (
        ([_prediction(untouched)], untouched, AssetNotWritable),
        ([], uuid4(), AssetNotInJob),
        ([_box(guessed)], guessed, AnnotationNotFromModel),
        (bad_class, guessed, InvalidAnnotation),
    ):
        with pytest.raises(refusal):
            fixture.annotations.enter_unreviewed(job.id, labels, replacing={asset_id})
        assert fixture.annotations.for_asset(job.id, guessed) == old, refusal
        assert fixture.annotations.for_asset(job.id, untouched) == [], refusal
    assert fixture.progress_of(job, guessed) is PRE_LABELED
    fixture.close()


def test_a_replacing_write_and_a_fresh_entry_can_share_one_call(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    first, second = fixture.assets[0], fixture.assets[1]
    fixture.annotations.enter_unreviewed(job.id, [_prediction(first)])

    stored = fixture.annotations.enter_unreviewed(
        job.id, [_prediction(first, confidence=0.5), _prediction(second)], replacing={first}
    )

    assert len(stored) == 2
    assert fixture.progress_of(job, first) is AssetProgress.PRE_LABELED
    assert fixture.progress_of(job, second) is AssetProgress.PRE_LABELED
    fixture.close()


_SEGMENTER_REF = "acme/segmenter@0123abc"
_POINT_OFFERS = (
    ServedCapability(
        task=Task.SEGMENT,
        prompt=ModelCapability.POINT_SUGGEST,
        produces=frozenset({GeometryType.POLYGON}),
    ),
    ServedCapability(
        task=Task.DETECT,
        prompt=ModelCapability.POINT_SUGGEST,
        produces=frozenset({GeometryType.BBOX}),
    ),
)


def _offers_of(family: str | None) -> tuple[ServedCapability, ...]:
    return _POINT_OFFERS if family == "sam2" else ()


def _segmenter(fixture: Fixture) -> InferenceConnection:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with fixture.workspace.unit_of_work() as uow:
        return uow.inference_connections.add(
            InferenceConnection(
                name="segmenter",
                connection_type=ConnectionType.LOCAL,
                model_id="acme/segmenter",
                model_revision="0123abc",
                device="cpu",
                precision="fp32",
                model_family="sam2",
                provider_id="sam",
                created_at=now,
                updated_at=now,
            )
        )


def _suggested(asset_id: UUID, **overrides: Any) -> Annotation:
    made = {"provenance": "model", "model_ref": _SEGMENTER_REF, "confidence": 0.8}
    return _box(asset_id, **{**made, **overrides})


def test_a_suggested_label_records_how_the_connection_made_it(tmp_path: Path) -> None:
    """Model and driver come from the stored connection; the task from the label's shape."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    connection = _segmenter(fixture)

    (stored,) = fixture.annotations.add(
        job.id,
        [_suggested(fixture.assets[0])],
        suggested_by=[
            SuggestionSource(connection_id=connection.id, prompt=ModelCapability.POINT_SUGGEST)
        ],
        offers_of=_offers_of,
    )

    assert stored.inference == InferenceProvenance(
        model_id="acme/segmenter",
        model_revision="0123abc",
        task=Task.DETECT,
        prompt=ModelCapability.POINT_SUGGEST,
        runtime="sam",
    )
    assert fixture.annotations.get(stored.id).inference == stored.inference
    fixture.close()


def test_a_label_naming_no_connection_records_nothing(tmp_path: Path) -> None:
    """Unknown stays unknown: nothing is inferred from ``model_ref``."""
    fixture = Fixture(tmp_path)
    job = fixture.working()
    _segmenter(fixture)

    (stored,) = fixture.annotations.add(
        job.id, [_suggested(fixture.assets[0])], suggested_by=[None], offers_of=_offers_of
    )

    assert stored.inference is None
    fixture.close()


def test_an_edit_keeps_the_stored_inference_record(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    connection = _segmenter(fixture)
    (stored,) = fixture.annotations.add(
        job.id,
        [_suggested(fixture.assets[0])],
        suggested_by=[
            SuggestionSource(connection_id=connection.id, prompt=ModelCapability.POINT_SUGGEST)
        ],
        offers_of=_offers_of,
    )

    (replaced,) = fixture.annotations.update(
        job.id,
        [
            AnnotationReplacement(
                id=stored.id,
                label_class=stored.label_class,
                geometry=_MOVED,
                attributes=stored.attributes,
                provenance="model",
            )
        ],
    )

    assert replaced.inference is not None
    assert replaced.inference == stored.inference
    assert fixture.annotations.get(stored.id).inference == stored.inference
    fixture.close()


def test_a_claim_the_connection_does_not_support_is_refused_whole(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    connection = _segmenter(fixture)
    person = {"provenance": "human", "model_ref": None, "confidence": None}
    unsupported: list[tuple[dict[str, Any], dict[str, Any], str]] = [
        ({"model_ref": "acme/segmenter@ffff"}, {}, "runs acme/segmenter@0123abc"),
        (person, {}, "only for a provenance='model' label"),
        ({}, {"prompt": ModelCapability.TEXT_DETECT}, "not asked with text_detect"),
        ({}, {"task": Task.SEGMENT}, "does not answer segment in bbox"),
        ({}, {"connection_id": UUID(int=7)}, "which does not exist"),
    ]

    for label, source, refusal in unsupported:
        claim = {"connection_id": connection.id, "prompt": ModelCapability.POINT_SUGGEST, **source}
        with pytest.raises(InvalidAnnotation, match=refusal) as refused:
            fixture.annotations.add(
                job.id,
                [_suggested(fixture.assets[0]), _suggested(fixture.assets[0], **label)],
                suggested_by=[None, SuggestionSource(**claim)],
                offers_of=_offers_of,
            )

        assert refused.value.index == 1, refusal
        assert fixture.annotations.for_asset(job.id, fixture.assets[0]) == [], refusal
    fixture.close()


def test_a_browser_claim_is_recorded_as_claimed_and_kept(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    claim = BrowserSuggestionSource(prompt=ModelCapability.POINT_SUGGEST, task=Task.DETECT)

    (stored,) = fixture.annotations.add(
        job.id, [_suggested(fixture.assets[0])], suggested_by=[claim]
    )

    assert stored.inference == InferenceProvenance(
        model_id="acme/segmenter",
        model_revision="0123abc",
        task=Task.DETECT,
        prompt=ModelCapability.POINT_SUGGEST,
        runtime="browser",
    )
    assert stored.model_ref == _SEGMENTER_REF
    assert fixture.annotations.get(stored.id).inference == stored.inference
    fixture.close()


def test_a_browser_claim_that_cannot_be_recorded_is_refused_whole(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.working()
    connection = _segmenter(fixture)
    browser = BrowserSuggestionSource(prompt=ModelCapability.POINT_SUGGEST)
    server = SuggestionSource(connection_id=connection.id, prompt=ModelCapability.POINT_SUGGEST)
    person = {"provenance": "human", "model_ref": None, "confidence": None}
    refused_claims = [
        ({}, label_source(server, browser), "never both"),
        (person, browser, "only for a provenance='model' label"),
        ({"model_ref": "acme/segmenter"}, browser, "model_id@revision"),
    ]

    for label, claim, refusal in refused_claims:
        with pytest.raises(InvalidAnnotation, match=refusal) as refused:
            fixture.annotations.add(
                job.id,
                [_suggested(fixture.assets[0]), _suggested(fixture.assets[0], **label)],
                suggested_by=[None, claim],
                offers_of=_offers_of,
            )

        assert refused.value.index == 1, refusal
        assert fixture.annotations.for_asset(job.id, fixture.assets[0]) == [], refusal
    fixture.close()


_BOX_OFFERS = (
    ServedCapability(
        task=Task.SEGMENT,
        prompt=ModelCapability.BOX_SUGGEST,
        produces=frozenset({GeometryType.POLYGON}),
    ),
)


def _pipeline_offers_of(family: str | None) -> tuple[ServedCapability, ...]:
    return _BOX_OFFERS if family == "sam2" else ()


def _detector(fixture: Fixture) -> InferenceConnection:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with fixture.workspace.unit_of_work() as uow:
        return uow.inference_connections.add(
            InferenceConnection(
                name="detector",
                connection_type=ConnectionType.LOCAL,
                model_id="acme/detector",
                model_revision="77",
                device="cpu",
                precision="fp32",
                model_family="grounding_dino",
                provider_id="grounding-dino",
                created_at=now,
                updated_at=now,
            )
        )


def _outline(asset_id: UUID) -> Annotation:
    return _suggested(
        asset_id, geometry=PolygonGeometry(points=[(0.0, 0.0), (9.0, 0.0), (9.0, 9.0)])
    )


def _stages(detector_id: UUID, segmenter_id: UUID, **detector: Any) -> tuple[OriginComponent, ...]:
    return (
        OriginComponent(
            connection_id=detector_id,
            component=InferenceComponent(
                role=ComponentRole.DETECTOR,
                model_id="acme/detector",
                model_revision="77",
                task=Task.DETECT,
                prompt=ModelCapability.TEXT_DETECT,
                runtime="grounding-dino",
                parameters={"minimum_confidence": 0.3},
            ).model_copy(update=detector),
        ),
        OriginComponent(
            connection_id=segmenter_id,
            component=InferenceComponent(
                role=ComponentRole.SEGMENTER,
                model_id="acme/segmenter",
                model_revision="0123abc",
                task=Task.SEGMENT,
                prompt=ModelCapability.BOX_SUGGEST,
                runtime="sam",
                parameters={"minimum_confidence": 0},
            ),
        ),
    )


def test_a_pipeline_claim_records_both_stages_in_order(tmp_path: Path) -> None:
    """A detect-and-outline label written again (an undone delete) keeps its whole record."""
    fixture = Fixture(tmp_path, classes=(BOTH,))
    job = fixture.working()
    detector, segmenter = _detector(fixture), _segmenter(fixture)
    stages = _stages(detector.id, segmenter.id)

    (stored,) = fixture.annotations.add(
        job.id,
        [_outline(fixture.assets[0])],
        suggested_by=[
            SuggestionSource(
                connection_id=segmenter.id,
                prompt=ModelCapability.BOX_SUGGEST,
                task=Task.SEGMENT,
                components=stages,
            )
        ],
        offers_of=_pipeline_offers_of,
    )

    assert stored.inference == InferenceProvenance(
        model_id="acme/segmenter",
        model_revision="0123abc",
        task=Task.SEGMENT,
        prompt=ModelCapability.BOX_SUGGEST,
        runtime="sam",
        components=tuple(stage.component for stage in stages),
    )
    assert fixture.annotations.get(stored.id).inference == stored.inference
    fixture.close()


def test_a_pipeline_claim_whose_stage_moved_is_refused_whole(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, classes=(BOTH,))
    job = fixture.working()
    detector, segmenter = _detector(fixture), _segmenter(fixture)

    for stages, refusal in (
        (_stages(UUID(int=7), segmenter.id), "ran the detector .* which does not exist"),
        (_stages(detector.id, segmenter.id, model_revision="66"), "no longer runs the detector"),
        (_stages(detector.id, segmenter.id, runtime="http"), "no longer runs the detector"),
    ):
        with pytest.raises(InvalidAnnotation, match=refusal) as refused:
            fixture.annotations.add(
                job.id,
                [_outline(fixture.assets[0]), _outline(fixture.assets[0])],
                suggested_by=[
                    None,
                    SuggestionSource(
                        connection_id=segmenter.id,
                        prompt=ModelCapability.BOX_SUGGEST,
                        task=Task.SEGMENT,
                        components=stages,
                    ),
                ],
                offers_of=_pipeline_offers_of,
            )

        assert refused.value.index == 1, refusal
        assert fixture.annotations.for_asset(job.id, fixture.assets[0]) == [], refusal
    fixture.close()


def test_a_pipeline_claim_must_end_at_the_named_connection() -> None:
    stages = _stages(uuid4(), uuid4())

    with pytest.raises(ValidationError, match="last stage"):
        SuggestionSource(
            connection_id=uuid4(), prompt=ModelCapability.BOX_SUGGEST, components=stages
        )
    with pytest.raises(ValidationError, match="each role appears once"):
        SuggestionSource(
            connection_id=stages[1].connection_id,
            prompt=ModelCapability.BOX_SUGGEST,
            components=(stages[1], stages[1]),
        )


def test_an_empty_add_is_a_no_op_that_announces_and_changes_nothing(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    job = fixture.approved()
    fixture.batches.start(fixture.batch.id)
    captured: list[AnnotationsWritten] = []
    fixture.workspace.event_bus.subscribe(AnnotationsWritten, captured.append)
    before = fixture.jobs.get(job.id)

    assert fixture.annotations.add(job.id, []) == []

    assert captured == []
    assert fixture.jobs.get(job.id) == before
    assert before.state.value == "pending"
    assert fixture.batches.get(fixture.batch.id).state is BatchState.IN_ANNOTATION
    assert all(fixture.annotations.for_asset(job.id, a) == [] for a in fixture.assets)
    fixture.close()
