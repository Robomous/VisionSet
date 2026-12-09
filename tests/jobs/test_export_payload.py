"""The export payload carries a recipe and a class selection by value, never by name."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest
from tests.kernel.test_export_class_selection import _released
from tests.kernel.test_export_seam import ImageWriter
from tests.kernel.test_release_service import Fixture

from visionset.formats import registry
from visionset.jobs import export
from visionset.jobs.export import payload_for
from visionset.kernel import InvalidClassSelection
from visionset.kernel.domain import (
    AugmentOp,
    AugmentStep,
    ClassSelection,
    RecipeSpec,
    ResizeStep,
    ResizeStrategy,
    export_class_selection,
    read_export_report,
)
from visionset.kernel.services import EXPORT_REPORT_FILENAME, EXPORTS_DIRNAME

SPEC = RecipeSpec(
    target="yolo11",
    steps=(
        ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=640, height=640),
        AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST, amount=0.3),
    ),
    variants_per_asset=2,
)


def test_the_payload_snapshots_the_spec_beside_its_name() -> None:
    payload = payload_for(
        uuid4(), "ultralytics", target="yolo11", allow_lossy=True, recipe=("r", SPEC)
    )

    assert payload["recipe"] == {"name": "r", "spec": SPEC.model_dump(mode="json")}
    assert RecipeSpec.model_validate(payload["recipe"]["spec"]) == SPEC  # type: ignore[index]


def test_no_recipe_is_carried_as_null() -> None:
    payload = payload_for(uuid4(), "ultralytics", target=None, allow_lossy=False)
    assert payload["recipe"] is None


def test_a_class_selection_is_carried_by_value_and_read_back() -> None:
    chosen = ClassSelection.of(exclude=["truck", "car", "car"])
    payload = payload_for(
        uuid4(), "ultralytics", target=None, allow_lossy=False, class_selection=chosen
    )

    assert payload["class_selection"] == {"include": [], "exclude": ["car", "truck"]}
    assert export_class_selection(json.loads(json.dumps(payload))) == chosen


def test_an_unfiltered_payload_is_the_one_it_always_was() -> None:
    release_id = uuid4()
    plain = payload_for(release_id, "ultralytics", target=None, allow_lossy=False)
    unfiltered = payload_for(
        release_id, "ultralytics", target=None, allow_lossy=False, class_selection=ClassSelection()
    )

    assert unfiltered == plain
    assert "class_selection" not in plain
    assert export_class_selection(plain) is None


def test_a_recorded_selection_the_export_would_refuse_is_refused() -> None:
    with pytest.raises(InvalidClassSelection):
        export_class_selection({"class_selection": {"include": ["a"], "exclude": ["b"]}})
    with pytest.raises(InvalidClassSelection):
        export_class_selection({"class_selection": ["a"]})


@pytest.mark.parametrize("names", [[1], ["car", None], [["car"]], [True]])
def test_a_recorded_non_string_name_is_refused_not_coerced(names: list[object]) -> None:
    for key in ("include", "exclude"):
        with pytest.raises(InvalidClassSelection, match="lists class names"):
            export_class_selection({"class_selection": {key: names}})


def test_the_worker_applies_the_payloads_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path)
    release = _released(fixture)
    fixture.close()
    monkeypatch.setattr(registry, "exporters", lambda: {"image-writer": ImageWriter()})
    payload = payload_for(
        release.id,
        "image-writer",
        target=None,
        allow_lossy=False,
        class_selection=ClassSelection.of(exclude=["car"]),
    )

    export.run(tmp_path / "ws", payload, _Reporter())

    written = tmp_path / "ws" / EXPORTS_DIRNAME / str(release.id) / "image-writer"
    report = read_export_report((written / EXPORT_REPORT_FILENAME).read_bytes())
    selected = report.compatibility.class_selection
    assert selected is not None
    assert (selected.exclude, selected.removed_annotations) == (("car",), 2)


class _Reporter:
    def report(self, *, processed: int, total: int | None = None, failures: object = ()) -> None:
        pass

    def is_cancelled(self) -> bool:
        return False
