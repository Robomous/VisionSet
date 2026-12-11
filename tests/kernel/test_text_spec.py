"""A class's text designation: validation, evolution, drafts, storage and the manifest."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from tests.kernel.test_release_service import Fixture
from tests.kernel.test_release_tracks import _asset
from tests.kernel.test_schema_service import _annotate, _services

from visionset.kernel.adapters import SqliteMetadataStore
from visionset.kernel.domain import (
    DEPTH_ORIGIN_MANIFEST_VERSION,
    MANIFEST_VERSION,
    TEXT_MANIFEST_VERSION,
    Annotation,
    AnnotationSchema,
    Attribute,
    BboxGeometry,
    ChangeKind,
    DepthOrigin,
    DraftAttribute,
    DraftLabelClass,
    DraftTextSpec,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestDepth,
    TextSpec,
    diff_classes,
    manifest_version_for,
    validate_schema_annotation,
)
from visionset.kernel.services import SchemaService, WorkspaceService

ATTRIBUTES = (
    Attribute(name="text", kind="string"),
    Attribute(name="legible", kind="boolean"),
    Attribute(name="quality", kind="select", options=("good", "bad")),
    Attribute(name="order", kind="number"),
)
SPEC = TextSpec(transcription="text", legibility="legible", reading_order="order")


def _word(
    text_spec: TextSpec | None = SPEC,
    *,
    geometries: tuple[GeometryType, ...] = (GeometryType.OBB,),
    attributes: tuple[Attribute, ...] = ATTRIBUTES,
) -> LabelClass:
    return LabelClass(name="word", geometries=geometries, attributes=attributes, text=text_spec)


@pytest.mark.parametrize(
    "geometries",
    [
        (GeometryType.BBOX,),
        (GeometryType.OBB,),
        (GeometryType.POLYGON,),
        (GeometryType.BBOX, GeometryType.OBB, GeometryType.POLYGON),
    ],
)
def test_a_text_class_may_be_a_box_a_rotated_box_or_a_polygon(
    geometries: tuple[GeometryType, ...],
) -> None:
    assert _word(geometries=geometries).text == SPEC


def test_the_transcription_alone_is_a_designation() -> None:
    declared = _word(TextSpec(transcription="text"))

    assert declared.text is not None
    assert declared.text.legibility is None
    assert declared.text.reading_order is None


def test_a_select_cannot_be_the_legibility() -> None:
    with pytest.raises(
        ValidationError, match="must be boolean and is a select.*which a select cannot say"
    ):
        _word(TextSpec(transcription="text", legibility="quality"))


def test_names_are_stripped_and_matched_exactly() -> None:
    assert TextSpec(transcription=" text ").transcription == "text"
    with pytest.raises(ValidationError, match="declares no such attribute"):
        _word(TextSpec(transcription="Text"))


@pytest.mark.parametrize(
    ("spec", "reason"),
    [
        (TextSpec(transcription="missing"), "'missing' as its transcription attribute"),
        (TextSpec(transcription="text", legibility="missing"), "'missing' as its legibility"),
        (TextSpec(transcription="text", reading_order="missing"), "'missing' as its reading"),
        (TextSpec(transcription="legible"), "must be string and is a boolean"),
        (TextSpec(transcription="text", legibility="order"), "must be boolean and is a number"),
        (TextSpec(transcription="text", reading_order="legible"), "must be number"),
    ],
)
def test_a_designation_names_attributes_the_class_declares_with_the_kind_each_needs(
    spec: TextSpec, reason: str
) -> None:
    with pytest.raises(ValidationError, match=reason):
        _word(spec)


@pytest.mark.parametrize(
    "fields",
    [
        {"transcription": "text", "legibility": "text"},
        {"transcription": "text", "reading_order": "TEXT"},
        {"transcription": "text", "legibility": "legible", "reading_order": "legible"},
    ],
)
def test_the_three_roles_are_three_attributes(fields: dict[str, str]) -> None:
    with pytest.raises(ValidationError, match="three different attributes"):
        TextSpec(**fields)


@pytest.mark.parametrize("name", ["", "   "])
def test_a_blank_name_is_no_designation(name: str) -> None:
    with pytest.raises(ValidationError, match="blank name is none"):
        TextSpec(transcription=name)
    with pytest.raises(ValidationError, match="blank name is none"):
        TextSpec(transcription="text", legibility=name)


@pytest.mark.parametrize(
    "geometries",
    [
        (GeometryType.MASK,),
        (GeometryType.KEYPOINTS,),
        (GeometryType.POLYLINE,),
        (GeometryType.CLASSIFICATION_TAG,),
        (GeometryType.BBOX, GeometryType.MASK),
    ],
)
def test_a_text_class_is_never_drawn_as_anything_but_a_box_or_a_polygon(
    geometries: tuple[GeometryType, ...],
) -> None:
    with pytest.raises(ValidationError, match="bbox, obb or polygon only"):
        _word(geometries=geometries)


def test_an_empty_transcription_is_a_valid_value_and_legibility_marks_unreadable() -> None:
    schema = AnnotationSchema(
        project_id=uuid4(), version=1, classes=(_word(geometries=(GeometryType.BBOX,)),)
    )
    box = BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0)

    validate_schema_annotation(
        label_class="word",
        geometry=box,
        attributes={"text": "", "legible": False},
        schema=schema,
    )
    assert _word().text is not None
    assert _word().text.legibility == "legible"
    assert _word().text.transcription == "text"


def test_a_class_without_a_designation_serializes_as_it_always_did() -> None:
    legacy = {"name": "car", "geometries": ["bbox"], "color": None, "attributes": []}

    assert LabelClass.model_validate(legacy).model_dump(mode="json") == legacy


def test_a_designation_round_trips_through_json() -> None:
    declared = _word()

    assert LabelClass.model_validate(declared.model_dump(mode="json")) == declared


# --- evolution ---------------------------------------------------------------------------


def _kinds(before: LabelClass, after: LabelClass) -> list[tuple[ChangeKind, str | None, str]]:
    return [
        (change.kind, change.attribute, change.detail)
        for change in diff_classes([before], [after]).changes
    ]


def test_gaining_a_designation_or_a_role_is_additive() -> None:
    bare = _word(None)

    gained = diff_classes([bare], [_word(TextSpec(transcription="text"))]).changes
    widened = diff_classes([_word(TextSpec(transcription="text"))], [_word()]).changes

    assert [(c.kind, c.attribute) for c in gained] == [(ChangeKind.ADDITIVE, "text")]
    assert {(c.kind, c.attribute) for c in widened} == {
        (ChangeKind.ADDITIVE, "legible"),
        (ChangeKind.ADDITIVE, "order"),
    }


def test_an_unchanged_designation_is_no_change() -> None:
    assert not diff_classes([_word()], [_word()]).changes


def test_dropping_the_designation_is_additive_and_guards_nothing() -> None:
    changes = diff_classes([_word()], [_word(None)]).changes

    assert {change.attribute for change in changes} == {"text", "legible", "order"}
    assert all(change.kind is ChangeKind.ADDITIVE for change in changes)
    assert all(change.orphans is None for change in changes)


def test_retargeting_a_role_is_additive() -> None:
    more = (*ATTRIBUTES, Attribute(name="reading", kind="string"))
    before = _word(attributes=more)
    after = _word(
        TextSpec(transcription="reading", legibility="legible", reading_order="order"),
        attributes=more,
    )

    (change,) = diff_classes([before], [after]).changes

    assert change.kind is ChangeKind.ADDITIVE
    assert change.orphans is None
    assert change.attribute == "reading"
    assert "moved from 'text' to 'reading'" in change.detail


def test_removing_a_designated_attribute_is_destructive_as_any_attribute_is() -> None:
    before = _word(TextSpec(transcription="text"))
    after = _word(None, attributes=tuple(a for a in ATTRIBUTES if a.name != "text"))

    changes = diff_classes([before], [after]).changes

    assert ChangeKind.DESTRUCTIVE in {c.kind for c in changes}


def test_dropping_the_designation_over_annotations_succeeds_and_keeps_the_values(
    tmp_path: Path,
) -> None:
    workspace, projects, schemas = _services(tmp_path)
    project = projects.create("words")
    schemas.create_version(project.id, [_word()])
    _annotate(workspace, project.id, "word", attributes={"text": "STOP", "legible": True})
    _annotate(workspace, project.id, "word", attributes={"text": "", "legible": False})

    published = schemas.create_version(project.id, [_word(None)])

    assert published.published.classes[0].text is None
    assert published.published.classes[0].attributes == ATTRIBUTES
    workspace.close()


def test_retargeting_the_transcription_over_annotations_succeeds(tmp_path: Path) -> None:
    more = (*ATTRIBUTES, Attribute(name="reading", kind="string"))
    workspace, projects, schemas = _services(tmp_path)
    project = projects.create("words")
    schemas.create_version(project.id, [_word(attributes=more)])
    _annotate(workspace, project.id, "word", attributes={"text": ""})
    retargeted = TextSpec(transcription="reading", legibility="legible", reading_order="order")

    published = schemas.create_version(project.id, [_word(retargeted, attributes=more)])

    assert published.published.classes[0].text == retargeted
    workspace.close()


def test_a_designation_change_advances_open_pins_like_any_additive_version(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [_word()])
    batch = fixture.batches.create(fixture.project.id, "first", fixture.asset_ids)
    fixture.batches.approve(batch.id)

    published = fixture.schemas.create_version(fixture.project.id, [_word(None)])

    assert fixture.batches.get(batch.id).schema_version == 2
    assert batch.id in published.advanced_batches
    fixture.close()


@pytest.mark.parametrize(
    ("attributes", "match"),
    [
        (tuple(a for a in ATTRIBUTES if a.name != "text"), "rename or delete that attribute"),
        (
            tuple(
                Attribute(name="text", kind="number") if a.name == "text" else a for a in ATTRIBUTES
            ),
            "to retype it",
        ),
    ],
)
def test_a_refusal_for_a_designated_attribute_names_the_way_out(
    attributes: tuple[Attribute, ...], match: str
) -> None:
    with pytest.raises(ValidationError, match=f"text designation in the same version.*{match}"):
        _word(attributes=attributes)


def test_a_refusal_for_a_stray_geometry_names_the_way_out() -> None:
    with pytest.raises(ValidationError, match="text designation in the same version"):
        _word(geometries=(GeometryType.OBB, GeometryType.MASK))


def test_a_release_of_a_text_class_is_manifest_18_and_verifies(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.schemas.create_version(fixture.project.id, [_word(geometries=(GeometryType.BBOX,))])
    batch = fixture.batches.create(fixture.project.id, "first", fixture.asset_ids)
    fixture.batches.approve(batch.id)
    (job,) = fixture.batches.jobs(batch.id)
    fixture.batches.start(batch.id)
    fixture.jobs.start(job.id)
    for asset_id in fixture.asset_ids:
        fixture.annotations.add(
            job.id,
            [
                Annotation(
                    asset_id=asset_id,
                    label_class="word",
                    schema_version=1,
                    geometry=BboxGeometry(x=1.0, y=2.0, width=30.0, height=40.0),
                    attributes={"text": "", "legible": False},
                    provenance="human",
                )
            ],
        )
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch.id)
    fixture.datasets.promote(batch.id)

    release = fixture.releases.publish(fixture.dataset_id, "v1")
    manifest = fixture.releases.manifest(release.id)

    assert manifest.manifest_version == TEXT_MANIFEST_VERSION == 18
    assert manifest.classes[0].text == SPEC
    assert fixture.releases.verify(release.id).ok
    fixture.close()


def test_a_designation_is_pinned_with_the_version_that_published_it(tmp_path: Path) -> None:
    workspace, projects, schemas = _services(tmp_path)
    project = projects.create("words")
    schemas.create_version(project.id, [_word(None)])
    schemas.create_version(project.id, [_word()])

    assert schemas.get(project.id, 1).classes[0].text is None
    assert schemas.get(project.id, 2).classes[0].text == SPEC
    workspace.close()


# --- drafts ------------------------------------------------------------------------------


def _draft(spec: DraftTextSpec | None, **fields: Any) -> DraftLabelClass:
    return DraftLabelClass(
        name="word",
        geometries=(GeometryType.OBB,),
        attributes=(DraftAttribute(name="text", kind="string"),),
        text=spec,
        **fields,
    )


def test_a_draft_designation_may_be_unfinished_until_it_is_published() -> None:
    unfinished = _draft(DraftTextSpec())

    with pytest.raises(ValueError, match="blank name is none"):
        unfinished.to_label_class()


def test_a_finished_draft_designation_converts_to_the_published_one() -> None:
    converted = _draft(DraftTextSpec(transcription="text")).to_label_class()

    assert converted.text == TextSpec(transcription="text")


def test_a_draft_designation_naming_a_missing_attribute_is_refused_at_publish() -> None:
    with pytest.raises(ValueError, match="declares no such attribute"):
        _draft(DraftTextSpec(transcription="reading")).to_label_class()


def test_a_draft_without_a_designation_converts_to_a_class_without_one() -> None:
    assert _draft(None).to_label_class().text is None


# --- storage -----------------------------------------------------------------------------


def test_a_stored_class_that_predates_the_designation_loads_with_none(tmp_path: Path) -> None:
    """No migration: ``annotation_schema.classes`` is a JSON document and the field is optional."""
    workspace, projects, schemas = _services(tmp_path)
    project = projects.create("words")
    schemas.create_version(project.id, [_word(None)])
    workspace.close()

    store = SqliteMetadataStore(tmp_path / "ws" / "visionset.db")
    with store.engine.begin() as connection:
        connection.execute(
            text("update annotation_schema set classes = :classes"),
            {
                "classes": '[{"name": "word", "geometries": ["obb"], "color": null, '
                '"attributes": [{"name": "text", "kind": "string", "required": false, '
                '"options": null, "default": null}]}]'
            },
        )
    store.close()

    reopened = WorkspaceService.open(tmp_path / "ws")
    (loaded,) = SchemaService(reopened).get(project.id, 1).classes
    assert loaded.text is None
    assert loaded.attributes == (Attribute(name="text", kind="string"),)
    reopened.close()


def test_a_designation_survives_the_store(tmp_path: Path) -> None:
    workspace, projects, schemas = _services(tmp_path)
    project = projects.create("words")
    schemas.create_version(project.id, [_word()])
    workspace.close()

    reopened = WorkspaceService.open(tmp_path / "ws")
    assert SchemaService(reopened).get(project.id, 1).classes[0].text == SPEC
    reopened.close()


# --- the manifest ------------------------------------------------------------------------


def test_only_a_release_designating_text_needs_the_new_manifest_version() -> None:
    assert TEXT_MANIFEST_VERSION == MANIFEST_VERSION == 18
    assert manifest_version_for([], classes=[_word(None)]) == 3
    assert manifest_version_for([], classes=[_word()]) == TEXT_MANIFEST_VERSION


def test_text_outranks_a_stated_depth_origin() -> None:
    depth = ManifestDepth(
        content_hash="e" * 64,
        valid_pixel_count=3,
        min_depth_m=1.0,
        max_depth_m=2.0,
        origin=DepthOrigin.MEASURED,
    )
    stated = _asset(1, 0).model_copy(update={"depth": depth})

    assert manifest_version_for((stated,)) == DEPTH_ORIGIN_MANIFEST_VERSION
    assert manifest_version_for((stated,), classes=[_word()]) == 18


def test_an_earlier_manifest_version_cannot_carry_a_designation() -> None:
    with pytest.raises(ValidationError, match="needs version 18"):
        Manifest(manifest_version=17, schema_version=1, classes=(_word(),), assets=())
    Manifest(
        manifest_version=TEXT_MANIFEST_VERSION, schema_version=1, classes=(_word(),), assets=()
    )
