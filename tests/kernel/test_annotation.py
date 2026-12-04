from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    PROMOTABLE_PROGRESS,
    SETTLED_PROGRESS,
    WRITABLE_PROGRESS,
    Annotation,
    AssetProgress,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    InferenceProvenance,
    ModelCapability,
    ServedCapability,
    SuggestionSource,
    Task,
    progress_after_annotating,
    suggestion_inference,
)
from visionset.kernel.services.release_service import _manifest_annotation


def _make(**overrides: object) -> Annotation:
    data: dict[str, object] = {
        "asset_id": uuid4(),
        "label_class": "car",
        "schema_version": 1,
        "geometry": {"type": "bbox", "x": 1.0, "y": 2.0, "width": 10.0, "height": 20.0},
        "provenance": "human",
    }
    data.update(overrides)
    return Annotation.model_validate(data)


def test_id_is_uuid_generated_at_creation() -> None:
    a, b = _make(), _make()
    assert isinstance(a.id, UUID)
    assert a.id != b.id  # never index-based identity


def test_model_provenance_requires_model_ref() -> None:
    with pytest.raises(ValidationError, match="model_ref"):
        _make(provenance="model")


def test_model_provenance_with_ref_is_valid() -> None:
    a = _make(provenance="model", model_ref="yolo11n@sha256:abc", confidence=0.9)
    assert a.model_ref == "yolo11n@sha256:abc"


def test_only_a_model_s_label_carries_an_inference_record() -> None:
    record = {"model_id": "acme/detector", "model_revision": "abc123", "prompt": "text_detect"}
    with pytest.raises(ValidationError, match="inference record"):
        _make(inference=record)
    assert _make(provenance="model", model_ref="acme/detector@abc123", inference=record).inference


def test_the_inference_record_is_not_part_of_a_release_manifest() -> None:
    """A manifest's hash covers its labels, so a field it gained would move every new hash."""
    plain = _make(provenance="model", model_ref="acme/detector@abc123", confidence=0.9)
    recorded = plain.model_copy(
        update={
            "inference": InferenceProvenance(
                model_id="acme/detector", model_revision="abc123", task=Task.DETECT
            )
        }
    )
    assert _manifest_annotation(recorded).model_dump_json() == (
        _manifest_annotation(plain).model_dump_json()
    )


def test_confidence_bounds() -> None:
    with pytest.raises(ValidationError):
        _make(confidence=1.5)
    with pytest.raises(ValidationError):
        _make(confidence=-0.1)


def test_schema_version_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        _make(schema_version=0)


def test_unknown_provenance_rejected() -> None:
    with pytest.raises(ValidationError):
        _make(provenance="alien")


def test_a_model_s_labels_land_pre_labeled_rather_than_awaiting_review() -> None:
    assert (
        progress_after_annotating(AssetProgress.UNANNOTATED, has_annotations=True, judged=False)
        is AssetProgress.PRE_LABELED
    )


def test_a_person_editing_a_pre_labeled_frame_takes_it_over() -> None:
    """Responsibility follows the edit; nobody presses a button for it."""
    assert (
        progress_after_annotating(AssetProgress.PRE_LABELED, has_annotations=True)
        is AssetProgress.ANNOTATED
    )


def test_deleting_the_last_label_returns_a_pre_labeled_frame_to_unannotated() -> None:
    assert (
        progress_after_annotating(AssetProgress.PRE_LABELED, has_annotations=False)
        is AssetProgress.UNANNOTATED
    )


def test_pre_labeled_is_editable_but_never_reaches_the_dataset() -> None:
    assert AssetProgress.PRE_LABELED in WRITABLE_PROGRESS
    assert AssetProgress.PRE_LABELED not in PROMOTABLE_PROGRESS
    assert AssetProgress.PRE_LABELED not in SETTLED_PROGRESS


def test_judged_is_the_default_so_a_person_writing_a_label_is_unchanged() -> None:
    assert (
        progress_after_annotating(AssetProgress.UNANNOTATED, has_annotations=True)
        is AssetProgress.ANNOTATED
    )


def test_unjudged_changes_nothing_else() -> None:
    """Only the one edge moves; every other answer is what it always was."""
    for current in AssetProgress:
        for has_annotations in (True, False):
            if current is AssetProgress.UNANNOTATED and has_annotations:
                continue
            if current is AssetProgress.PRE_LABELED and has_annotations:
                continue
            assert progress_after_annotating(
                current, has_annotations=has_annotations, judged=False
            ) is progress_after_annotating(current, has_annotations=has_annotations)


def test_an_unjudged_write_onto_a_pre_labeled_frame_leaves_it_pre_labeled() -> None:
    """A model superseding its own labels is not a person taking the frame over."""
    assert (
        progress_after_annotating(AssetProgress.PRE_LABELED, has_annotations=True, judged=False)
        is None
    )


def test_an_unjudged_write_that_leaves_no_label_returns_a_pre_labeled_frame_to_unannotated() -> (
    None
):
    assert (
        progress_after_annotating(AssetProgress.PRE_LABELED, has_annotations=False, judged=False)
        is AssetProgress.UNANNOTATED
    )


def test_a_shape_two_offered_tasks_produce_records_no_task() -> None:
    """The pre-label rule: a shape that is not one task's is attributed to neither."""
    now = datetime(2026, 12, 1, tzinfo=UTC)
    connection = InferenceConnection(
        name="masks",
        connection_type=ConnectionType.HTTP,
        model_id="acme/masks",
        model_revision="1",
        endpoint_url="http://127.0.0.1:9/predict",
        created_at=now,
        updated_at=now,
    )
    offers = [
        ServedCapability(
            task=task, prompt=ModelCapability.UNPROMPTED, produces=frozenset({GeometryType.MASK})
        )
        for task in (Task.SEGMENT, Task.SEMANTIC)
    ]
    label = _make(
        geometry={"type": "mask", "size": [2, 3], "counts": "131N"},
        provenance="model",
        model_ref="acme/masks@1",
    )

    record = suggestion_inference(
        label,
        SuggestionSource(connection_id=connection.id, prompt=ModelCapability.UNPROMPTED),
        connection,
        offers,
    )

    assert (record.task, record.prompt, record.runtime) == (
        None,
        ModelCapability.UNPROMPTED,
        "http",
    )
