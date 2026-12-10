"""Two exports to one directory never discard each other's output (#1420).

The export that finds the directory reserved is refused before it writes, and
a failing or cancelled export removes only what it wrote. Overlap is staged by
running the competitor from inside the first export's plugin or checkpoint, so
the interleaving is deterministic; a second process holds the reservation where
the claim is about processes.
"""

from __future__ import annotations

import errno
import logging
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.kernel.test_export_budget import _released
from tests.kernel.test_export_seam import AUGMENTED, ImageWriter, MarkingDriver, drivers_of

from visionset.kernel import ExportDestinationNotEmpty, ExportDestinationRefused
from visionset.kernel.adapters import directory_reservation
from visionset.kernel.adapters.directory_reservation import DirectoryReservation
from visionset.kernel.services import release_service
from visionset.kernel.services.release_service import ExportInterrupted


class _Meanwhile(ImageWriter):
    """Runs ``meanwhile`` while the directory is still empty, writes, then fails if asked to."""

    def __init__(self, meanwhile: Callable[[], None], *, fail: bool) -> None:
        self._meanwhile = meanwhile
        self._fail = fail

    def export(self, release, manifest, dest, *, content) -> None:  # type: ignore[no-untyped-def]
        self._meanwhile()
        (dest / "first.bin").write_bytes(b"first")
        if self._fail:
            raise RuntimeError("the plugin died")
        super().export(release, manifest, dest, content=content)


def _files(dest: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(dest)): path.read_bytes()
        for path in sorted(dest.rglob("*"))
        if path.is_file()
    }


def test_an_export_into_a_directory_another_is_writing_is_refused_before_it_writes(
    tmp_path: Path,
) -> None:
    fixture, service, release, _ = _released(tmp_path)
    dest = tmp_path / "out"
    refused: list[ExportDestinationRefused] = []

    def compete() -> None:
        with pytest.raises(ExportDestinationRefused, match="another export") as caught:
            service.export(release.id, ImageWriter(), dest)
        refused.append(caught.value)
        assert _files(dest) == {}

    with pytest.raises(RuntimeError, match="the plugin died"):
        service.export(release.id, _Meanwhile(compete, fail=True), dest)

    assert len(refused) == 1
    assert not dest.exists()
    fixture.close()


def test_a_cancelled_export_does_not_take_a_refused_competitors_attempt_with_it(
    tmp_path: Path,
) -> None:
    fixture, service, release, _ = _released(tmp_path)
    dest = tmp_path / "out"
    beside = tmp_path / "beside"
    (dest / "kept").mkdir(parents=True)
    (dest / "kept" / "mine.txt").write_text("keep")

    def stop(done: int, total: int) -> None:
        if done == 1:
            with pytest.raises(ExportDestinationRefused, match="another export"):
                service.export(release.id, ImageWriter(), dest, allow_non_empty=True)
            service.export(release.id, ImageWriter(), beside)
            raise ExportInterrupted

    with pytest.raises(ExportInterrupted):
        service.export(
            release.id,
            ImageWriter(),
            dest,
            allow_non_empty=True,
            recipe=AUGMENTED,
            drivers=drivers_of(MarkingDriver()),
            checkpoint=stop,
        )

    assert _files(dest) == {"kept/mine.txt": b"keep"}
    assert "visionset-export-report.json" in _files(beside)
    fixture.close()


def _finish_first(
    monkeypatch: pytest.MonkeyPatch, run: Callable[[], object]
) -> list[dict[str, bytes]]:
    """Run ``run`` to completion once, between an export's destination check and its write."""
    checked = release_service._require_intact_blobs
    finished: list[dict[str, bytes]] = []
    started: list[bool] = []

    def then_compete(*args: object, **kwargs: bool) -> None:
        checked(*args, **kwargs)  # type: ignore[arg-type]
        if not started:
            started.append(True)
            result = run()
            finished.append(_files(result.directory))  # type: ignore[attr-defined]

    monkeypatch.setattr(release_service, "_require_intact_blobs", then_compete)
    return finished


def test_an_export_that_finished_after_the_check_is_seen_under_the_reservation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, service, release, _ = _released(tmp_path)
    dest = tmp_path / "out"
    finished = _finish_first(monkeypatch, lambda: service.export(release.id, ImageWriter(), dest))

    with pytest.raises(ExportDestinationNotEmpty):
        service.export(release.id, _Meanwhile(lambda: None, fail=True), dest)

    assert finished and _files(dest) == finished[0]
    fixture.close()


def test_an_export_finished_before_the_reservation_outlives_the_creators_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, service, release, _ = _released(tmp_path)
    dest = tmp_path / "out"
    real = release_service.reserve
    finished: list[dict[str, bytes]] = []

    def finish_first(directory: Path) -> DirectoryReservation:
        if not finished:
            finished.append({})
            finished[0] = _files(service.export(release.id, ImageWriter(), dest).directory)
        return real(directory)

    monkeypatch.setattr(release_service, "reserve", finish_first)

    with pytest.raises(RuntimeError, match="the plugin died"):
        service.export(release.id, _Meanwhile(lambda: None, fail=True), dest, allow_non_empty=True)

    assert finished[0] and _files(dest) == finished[0]
    fixture.close()


@pytest.mark.parametrize("outer_first", [True, False], ids=["outer-first", "inner-first"])
def test_nested_destinations_conflict_and_siblings_do_not(
    tmp_path: Path, outer_first: bool
) -> None:
    fixture, service, release, _ = _released(tmp_path)
    outer = tmp_path / "out"
    inner = outer / "sub"
    first, second = (outer, inner) if outer_first else (inner, outer)

    def compete() -> None:
        with pytest.raises(ExportDestinationRefused, match="another export"):
            service.export(release.id, ImageWriter(), second, allow_non_empty=True)
        service.export(release.id, ImageWriter(), tmp_path / "sibling")

    with pytest.raises(RuntimeError, match="the plugin died"):
        service.export(release.id, _Meanwhile(compete, fail=True), first, allow_non_empty=True)

    assert not [path for path in outer.rglob("*") if path.is_file()]
    assert "visionset-export-report.json" in _files(tmp_path / "sibling")
    fixture.close()


def test_a_file_system_that_cannot_lock_a_directory_exports_unreserved_with_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    fixture, service, release, _ = _released(tmp_path)

    def unlockable(fd: int, operation: int) -> None:
        raise OSError(errno.ENOLCK, "No locks available")

    monkeypatch.setattr(directory_reservation.fcntl, "flock", unlockable)

    with caplog.at_level(logging.WARNING):
        result = service.export(release.id, ImageWriter(), tmp_path / "out")

    assert result.source_file_count == 5
    assert "cannot reserve" in caplog.text
    fixture.close()


def test_another_process_holding_the_directory_refuses_an_export_until_it_dies(
    tmp_path: Path,
) -> None:
    fixture, service, release, _ = _released(tmp_path)
    dest = tmp_path / "out"
    dest.mkdir()
    holder = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys; from pathlib import Path; "
            "from visionset.kernel.adapters.directory_reservation import reserve; "
            "held = reserve(Path(sys.argv[1])); print('held', flush=True); sys.stdin.read()",
            str(dest),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(ExportDestinationRefused, match="another export"):
            service.export(release.id, ImageWriter(), dest)
        assert _files(dest) == {}
    finally:
        holder.kill()
        holder.wait(timeout=30)

    assert service.export(release.id, ImageWriter(), dest).source_file_count == 5
    fixture.close()
