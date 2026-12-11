"""A transcription is carried or asked about the same way at every door."""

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

from visionset.kernel.domain import Annotation, BboxGeometry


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

    fixture.label(
        {
            0: [
                box("word", 4, text="STOP"),
                box("word", 20, legible=False),
                box("sign", 36),
            ]
        }
    )
    release_id = fixture.publish(world_.TAG)
    fixture.close()
    return world_.World(tmp_path / "ws", release_id=release_id)


def _everywhere(
    verb: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, format_name: str, **options: Any
) -> dict[str, Outcome]:
    world = _world(tmp_path / "origin")
    outcomes: dict[str, Outcome] = {}
    for name in ALL:
        scratch = tmp_path / name
        scratch.mkdir()
        with ExitStack() as stack:
            surface = _surface(name, world, scratch, stack, monkeypatch)
            outcomes[name] = getattr(surface, verb)(format_name, **options)
    return outcomes


def test_every_door_reports_a_transcription_a_format_drops_and_asks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes = _everywhere("export_check", tmp_path, monkeypatch, "cvat-images")

    for name, outcome in outcomes.items():
        assert outcome == outcomes["sdk"], f"{name} differs from sdk"
    report = outcomes["sdk"]["ok"]["report"]
    assert "transcription" in report["uncarried"]
    assert report["consent_required"]


def test_every_door_refuses_to_drop_a_transcription_without_consent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes = _everywhere("export", tmp_path, monkeypatch, "cvat-images", allow_lossy=False)

    for name, outcome in outcomes.items():
        assert outcome == outcomes["sdk"], f"{name} differs from sdk"
    refused = outcomes["sdk"]["refused"]
    assert refused["code"] == "LOSSY_EXPORT_NOT_CONSENTED"
    assert "transcription" in refused["detail"]["compatibility"]["uncarried"]


def test_every_door_writes_the_transcription_through_the_format_that_carries_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checks = _everywhere("export_check", tmp_path / "check", monkeypatch, "icdar2015")
    exports = _everywhere("export", tmp_path / "export", monkeypatch, "icdar2015", allow_lossy=True)

    for name in ALL:
        assert checks[name] == checks["sdk"], f"{name} check differs from sdk"
        assert exports[name] == exports["sdk"], f"{name} export differs from sdk"
    report = checks["sdk"]["ok"]["report"]
    assert "transcription" not in report["uncarried"]
    assert any(
        row["label_class"] == "sign" and row["status"] == "dropped" for row in report["classes"]
    )
    assert exports["sdk"]["ok"]["format"] == "icdar2015"
