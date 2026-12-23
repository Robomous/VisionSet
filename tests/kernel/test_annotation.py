import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    BROWSER_RUNTIME,
    PROMOTABLE_PROGRESS,
    SETTLED_PROGRESS,
    WRITABLE_PROGRESS,
    Annotation,
    AssetProgress,
    BrowserSuggestionSource,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    InferenceProvenance,
    ModelCapability,
    ServedCapability,
    SuggestionSource,
    Task,
    browser_inference,
    progress_after_annotating,
    suggestion_inference,
)
from visionset.kernel.errors import InvalidAnnotation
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


def _stage(role: str, model: str, **extra: object) -> dict[str, object]:
    return {"role": role, "model_id": model, "model_revision": "r1"} | extra


def _composite(*stages: dict[str, object], model: str = "acme/sam") -> InferenceProvenance:
    return InferenceProvenance.model_validate(
        {"model_id": model, "model_revision": "r1", "components": stages}
    )


def test_a_composite_record_keeps_its_stages_in_order() -> None:
    record = _composite(_stage("detector", "acme/dino"), _stage("segmenter", "acme/sam"))
    assert [one.role.value for one in record.components] == ["detector", "segmenter"]


def test_a_composite_record_needs_two_distinct_roles_ending_at_the_producer() -> None:
    for stages in (
        (_stage("segmenter", "acme/sam"),),
        (_stage("detector", "acme/dino"), _stage("detector", "acme/sam")),
        (_stage("segmenter", "acme/sam"), _stage("detector", "acme/dino")),
    ):
        with pytest.raises(ValidationError):
            _composite(*stages)
            pytest.fail(f"{stages!r} was accepted")


def test_a_component_never_records_prompts_secrets_or_free_text() -> None:
    for parameters in (
        {"prompt": "a red car"},
        {"api_key": "x"},
        {"label": "a red car on the left"},
        {"Threshold": 1},
        {"box_threshold\n": 1},
        {"t": float("inf")},
        {"mode": "fp16\n"},
    ):
        with pytest.raises(ValidationError):
            _composite(
                _stage("detector", "acme/dino", parameters=parameters),
                _stage("segmenter", "acme/sam"),
            )
            pytest.fail(f"{parameters!r} was accepted")


def test_a_single_model_record_has_no_components_and_keeps_its_stored_id() -> None:
    from uuid import uuid5

    from visionset.kernel.adapters._mappers import (
        INFERENCE_PROVENANCE_NAMESPACE,
        inference_provenance_id,
    )

    record = InferenceProvenance(model_id="acme/sam", model_revision="r1", runtime="sam")
    legacy = {
        "model_id": "acme/sam",
        "model_revision": "r1",
        "task": None,
        "prompt": None,
        "runtime": "sam",
    }
    expected = uuid5(
        INFERENCE_PROVENANCE_NAMESPACE, json.dumps(legacy, sort_keys=True, separators=(",", ":"))
    )
    assert record.components == ()
    assert inference_provenance_id(record) == expected


def test_a_composite_record_does_not_change_the_manifest_form_of_a_label() -> None:
    plain = _make(provenance="model", model_ref="acme/sam@r1", confidence=0.9)
    composite = plain.model_copy(
        update={
            "inference": _composite(
                _stage("detector", "acme/dino"), _stage("segmenter", "acme/sam")
            )
        }
    )
    assert _manifest_annotation(composite).model_dump_json() == (
        _manifest_annotation(plain).model_dump_json()
    )


def test_a_whole_float_parameter_is_the_same_record_as_the_int() -> None:
    def record(value: float) -> InferenceProvenance:
        return _composite(
            _stage("detector", "acme/dino", parameters={"limit": value}),
            _stage("segmenter", "acme/sam"),
        )

    assert record(1.0) == record(1)
    assert record(1.0).components[0].parameters == {"limit": 1}


@pytest.mark.parametrize(
    ("model_ref", "model_id", "revision"),
    [("acme/sam@abc", "acme/sam", "abc"), ("acme@hub/sam@abc", "acme@hub/sam", "abc")],
)
def test_a_browser_claim_splits_model_ref_at_its_last_at_sign(
    model_ref: str, model_id: str, revision: str
) -> None:
    record = browser_inference(
        _make(provenance="model", model_ref=model_ref),
        BrowserSuggestionSource(prompt=ModelCapability.POINT_SUGGEST),
    )

    assert record == InferenceProvenance(
        model_id=model_id,
        model_revision=revision,
        prompt=ModelCapability.POINT_SUGGEST,
        runtime=BROWSER_RUNTIME,
    )


@pytest.mark.parametrize("model_ref", ["acme/sam", "acme/sam@", "@abc"])
def test_a_browser_claim_needs_a_model_and_a_revision(model_ref: str) -> None:
    with pytest.raises(InvalidAnnotation, match="model_id@revision"):
        browser_inference(
            _make(provenance="model", model_ref=model_ref),
            BrowserSuggestionSource(prompt=ModelCapability.POINT_SUGGEST),
        )
