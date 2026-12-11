"""A recipe over a text class is judged the same way at every door."""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tests.formats.test_icdar import SIGN, WORD
from tests.formats.test_ultralytics import Fixture
from tests.surfaces import _world as world_
from tests.surfaces._scenario import ALL
from tests.surfaces._surfaces import Outcome
from tests.surfaces.test_cross_surface_parity import _surface

from visionset.kernel.domain import Annotation, BboxGeometry, SplitRecipe


def _world(tmp_path: Path) -> world_.World:
    fixture = Fixture(tmp_path, images=1, classes=(WORD, SIGN))

    def box(label_class: str, x: float, **attributes: Any) -> Annotation:
        return Annotation(
            asset_id=uuid4(),
            label_class=label_class,
            schema_version=1,
            geometry=BboxGeometry(x=x, y=4, width=8, height=8),
            attributes=attributes,
            provenance="human",
        )

    fixture.label({0: [box("word", 4, text="STOP"), box("sign", 36)]})
    release_id = fixture.publish(
        world_.TAG, split=SplitRecipe(train=1.0, val=0.0, test=0.0, seed=1)
    )
    project_id = fixture.project.id
    dataset_id = fixture.projects.get_dataset(project_id).id
    fixture.close()
    return world_.World(
        tmp_path / "ws", project_id=project_id, dataset_id=dataset_id, release_id=release_id
    )


def _assess(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *ops: str) -> dict[str, Outcome]:
    world = _world(tmp_path / "origin")
    spec = {
        "target": None,
        "steps": [{"kind": "augment", "op": op} for op in ops],
        "variants_per_asset": 1,
    }
    outcomes: dict[str, Outcome] = {}
    for name in ALL:
        scratch = tmp_path / name
        scratch.mkdir()
        with ExitStack() as stack:
            surface = _surface(name, world, scratch, stack, monkeypatch)
            outcomes[name] = surface.recipe_assess_read(
                tag=world_.TAG, spec=spec, format_name="coco"
            )
    return outcomes


def _verdicts(outcome: Outcome) -> dict[tuple[str, str], tuple[str, list[str]]]:
    return {
        (entry["step"], entry["label_class"]): (entry["verdict"], entry["reasons"])
        for entry in outcome["ok"]["assessment"]["resolution"]
    }


def test_every_door_refuses_a_mirror_only_for_the_text_class(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes = _assess(tmp_path, monkeypatch, "hflip", "brightness_contrast")

    for name, outcome in outcomes.items():
        assert outcome == outcomes["sdk"], f"{name} differs from sdk"
    verdicts = _verdicts(outcomes["sdk"])
    assert verdicts["hflip", "word"] == ("refused", ["semantics_unrepresentable"])
    assert verdicts["hflip", "sign"] == ("supported", [])
    assert verdicts["brightness_contrast", "word"] == ("supported", [])
    assert verdicts["brightness_contrast", "sign"] == ("supported", [])
    assert outcomes["sdk"]["ok"]["assessment"]["refusal"]["code"] == "AUGMENTATION_INCOMPATIBLE"
    messages = outcomes["sdk"]["ok"]["assessment"]["refusal"]["message"]
    assert "falsify the transcription" in messages


def test_every_door_runs_a_recipe_that_cannot_falsify_a_transcription(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes = _assess(tmp_path, monkeypatch, "gaussian_blur", "noise")

    for name, outcome in outcomes.items():
        assert outcome == outcomes["sdk"], f"{name} differs from sdk"
    assert outcomes["sdk"]["ok"]["assessment"]["refusal"] is None
    assert {verdict for verdict, _ in _verdicts(outcomes["sdk"]).values()} == {"supported"}


def test_every_door_refuses_an_operation_that_can_cut_a_text_region(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes = _assess(tmp_path, monkeypatch, "translate")

    for name, outcome in outcomes.items():
        assert outcome == outcomes["sdk"], f"{name} differs from sdk"
    verdicts = _verdicts(outcomes["sdk"])
    assert verdicts["translate", "word"][0] == "refused"
    assert "semantics_unrepresentable" in verdicts["translate", "word"][1]
    assert verdicts["translate", "sign"] == ("conditional", ["loss_requires_consent"])
    assert "cut a text region" in outcomes["sdk"]["ok"]["assessment"]["refusal"]["message"]
