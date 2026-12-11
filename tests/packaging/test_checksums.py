"""The checksum verification `wheel_path()` applies to a built `dist/`."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest
from tests.packaging._wheel import _checked, run_checked, verify_checksum

NAME = "visionset-0.0.0-py3-none-any.whl"


def _dist(tmp_path: Path, content: bytes, digest_of: bytes) -> tuple[Path, Path]:
    wheel = tmp_path / NAME
    wheel.write_bytes(content)
    sums = tmp_path / "SHA256SUMS"
    sums.write_text(f"{hashlib.sha256(digest_of).hexdigest()}  {NAME}\n", encoding="utf-8")
    return wheel, sums


def test_a_matching_digest_passes(tmp_path: Path) -> None:
    wheel, sums = _dist(tmp_path, b"wheel", b"wheel")

    verify_checksum(wheel, sums)


def test_a_mismatched_digest_fails_loudly(tmp_path: Path) -> None:
    wheel, sums = _dist(tmp_path, b"tampered", b"wheel")

    with pytest.raises(RuntimeError, match="does not match"):
        verify_checksum(wheel, sums)


def test_a_wheel_the_sums_do_not_list_fails(tmp_path: Path) -> None:
    wheel, sums = _dist(tmp_path, b"wheel", b"wheel")
    sums.write_text("", encoding="utf-8")

    with pytest.raises(RuntimeError, match="does not list"):
        verify_checksum(wheel, sums)


def test_a_missing_sums_file_is_an_error_only_when_required(tmp_path: Path) -> None:
    wheel = tmp_path / NAME
    wheel.write_bytes(b"wheel")

    assert _checked(wheel, required=False) == wheel
    with pytest.raises(RuntimeError, match="SHA256SUMS is missing"):
        _checked(wheel, required=True)


def test_a_failing_command_reports_its_stderr_and_stdout() -> None:
    script = "import sys; print('out-marker'); print('err-marker', file=sys.stderr); sys.exit(3)"
    with pytest.raises(AssertionError) as failure:
        run_checked([sys.executable, "-c", script])
    message = str(failure.value)
    assert "exited 3" in message
    assert "err-marker" in message
    assert "out-marker" in message
