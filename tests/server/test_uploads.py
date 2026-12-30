"""The upload staging rules, without HTTP.

`test_wire_models.py`'s shape: these are pure functions with invariants worth
pinning on their own, and asserting them through a request would test the
routing instead. What a route does with the result is `test_sources.py`.
"""

from __future__ import annotations

import ast
import asyncio
import errno
import hashlib
import os
import time
from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import Any

import pytest
from fastapi import UploadFile
from starlette.datastructures import Headers

import visionset.server as server_package
from visionset.kernel import WorkspaceDiskFull, WorkspaceNotWritable
from visionset.kernel.services import WorkspaceService
from visionset.server import dependencies
from visionset.server.dependencies import DispatcherHandle, WorkspaceHandle
from visionset.server.uploads import (
    FALLBACK_NAME,
    UPLOADS_DIRNAME,
    _SharedSpoolParser,
    safe_name,
    stage,
    sweep_uploads,
)


def part(name: str | None, content: bytes = b"bytes") -> UploadFile:
    return UploadFile(file=BytesIO(content), filename=name)


# --- naming ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sent", "expected"),
    [
        ("clip.mp4", "clip.mp4"),
        ("../../etc/passwd", "passwd"),
        ("/absolute/photo.png", "photo.png"),
        (r"C:\Users\me\photo.png", "photo.png"),
        ("  spaced.png  ", "spaced.png"),
    ],
)
def test_a_filename_is_reduced_to_its_last_component(sent: str, expected: str) -> None:
    assert safe_name(sent) == expected


@pytest.mark.parametrize("sent", [None, "", "   ", ".", "..", "../", "evil\x00.png"])
def test_a_filename_that_names_nothing_usable_falls_back(sent: str | None) -> None:
    """Replaced, not refused: a badly named part is not a reason to lose a good upload."""
    assert safe_name(sent) == FALLBACK_NAME


# --- staging -----------------------------------------------------------------


def test_a_staged_part_lands_under_uploads_with_its_bytes(tmp_path: Path) -> None:
    staged = stage(tmp_path, [part("a.png", b"image bytes")])

    assert staged.directory.parent == tmp_path / UPLOADS_DIRNAME
    assert staged.names == ("a.png",)
    assert (staged.directory / "a.png").read_bytes() == b"image bytes"


def test_the_same_bytes_under_the_same_name_stage_to_the_same_directory(tmp_path: Path) -> None:
    """What makes a repeated upload return the same `Source` rather than a second one."""
    first = stage(tmp_path, [part("clip.mp4", b"video bytes")])
    second = stage(tmp_path, [part("clip.mp4", b"video bytes")])

    assert first.directory == second.directory
    assert len(list((tmp_path / UPLOADS_DIRNAME).iterdir())) == 1


def test_different_bytes_stage_apart(tmp_path: Path) -> None:
    first = stage(tmp_path, [part("clip.mp4", b"one")])
    second = stage(tmp_path, [part("clip.mp4", b"two")])

    assert first.directory != second.directory


def test_the_same_bytes_under_a_different_name_stage_apart(tmp_path: Path) -> None:
    """The name is inside the digest: a file renamed is a different thing to offer."""
    first = stage(tmp_path, [part("a.png", b"same")])
    second = stage(tmp_path, [part("b.png", b"same")])

    assert first.directory != second.directory


def test_the_order_parts_arrive_in_does_not_fork_the_directory(tmp_path: Path) -> None:
    forward = stage(tmp_path, [part("a.png", b"one"), part("b.png", b"two")])
    backward = stage(tmp_path, [part("b.png", b"two"), part("a.png", b"one")])

    assert forward.directory == backward.directory
    assert forward.names == ("a.png", "b.png")


def test_two_parts_under_one_filename_both_survive(tmp_path: Path) -> None:
    """A directory source reads its files by name, so collapsing them would drop one."""
    staged = stage(tmp_path, [part("photo.png", b"one"), part("photo.png", b"two")])
    first, second = sorted((b"one", b"two"), key=lambda data: hashlib.sha256(data).hexdigest())

    assert staged.names == ("photo.png", "photo-2.png")
    assert (staged.directory / "photo.png").read_bytes() == first
    assert (staged.directory / "photo-2.png").read_bytes() == second


def test_the_arrival_order_of_two_parts_under_one_filename_does_not_fork_the_set(
    tmp_path: Path,
) -> None:
    forward = stage(tmp_path / "a", [part("photo.png", b"one"), part("photo.png", b"two")])
    backward = stage(tmp_path / "b", [part("photo.png", b"two"), part("photo.png", b"one")])

    assert forward.directory.name == backward.directory.name
    for name in forward.names:
        assert (forward.directory / name).read_bytes() == (backward.directory / name).read_bytes()


def test_a_traversing_filename_cannot_escape_the_staging_directory(tmp_path: Path) -> None:
    staged = stage(tmp_path, [part("../../escaped.png", b"nope")])

    assert staged.names == ("escaped.png",)
    assert not (tmp_path.parent / "escaped.png").exists()


def test_nothing_is_left_behind_under_a_staging_name(tmp_path: Path) -> None:
    """The private directory is a rename away from being the published one."""
    stage(tmp_path, [part("a.png")])

    assert not [
        entry for entry in (tmp_path / UPLOADS_DIRNAME).iterdir() if entry.name.startswith(".")
    ]


def test_the_directory_is_named_for_the_whole_part_set(tmp_path: Path) -> None:
    """Pinned rather than described, so the addressing scheme cannot drift silently."""
    staged = stage(tmp_path, [part("a.png", b"one")])

    content = hashlib.sha256(b"one").hexdigest()
    assert staged.directory.name == hashlib.sha256(f"a.png:{content}\n".encode()).hexdigest()


def test_an_upload_that_dies_partway_leaves_no_staging_directory(tmp_path: Path) -> None:
    """The cleanup arm, which every passing upload steps around.

    `test_nothing_is_left_behind_under_a_staging_name` makes the same claim for a
    run that *worked*, where the rename is what removes the private directory —
    so the `except` that removes it when the rename is never reached had nothing
    exercising it. That is the arm that matters: a client disconnecting mid-body
    is the ordinary way an upload ends, and a staging directory per abandoned
    attempt accumulates under a path nothing ever cleans.

    The failure is injected at the second part rather than the first, so the
    directory provably exists and holds bytes at the moment the exception is
    raised — a cleanup that only ever ran against an empty directory would prove
    much less.
    """

    class Severed(BytesIO):
        """Fails the way a dropped connection does, mid-stream.

        The break is on the *stream*, not on `UploadFile.read`: `_write` takes the
        spooled `upload.file` and reads it in chunks, deliberately — so a double
        overriding the async `read` would never be consulted and the part would
        stage cleanly, which is a test that passes while touching nothing.
        """

        def read(self, size: int | None = -1) -> bytes:
            raise OSError("connection reset")

    staging_root = tmp_path / UPLOADS_DIRNAME

    with pytest.raises(OSError, match="connection reset"):
        stage(
            tmp_path,
            [part("a.png", b"one"), UploadFile(file=Severed(b"never read"), filename="b.png")],
        )

    # The original is re-raised rather than swallowed into a half-staged upload,
    # and nothing survives: no private directory, and no published one either,
    # because the digest that would have named it was never computed.
    assert not staging_root.exists() or list(staging_root.iterdir()) == []


# --- one spool per request ---------------------------------------------------


def test_parts_over_the_memory_bound_share_one_file_and_read_back_apart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A spool takes a descriptor when it rolls over, so one rollover is one descriptor."""
    rollovers: list[object] = []
    real = SpooledTemporaryFile.rollover

    def counted(self: SpooledTemporaryFile[bytes]) -> None:
        rollovers.append(self)
        real(self)

    monkeypatch.setattr(SpooledTemporaryFile, "rollover", counted)
    contents = [bytes([65 + index]) * (1024 * 1024 + 1 + index) for index in range(4)]
    body = b"".join(
        b'--b\r\nContent-Disposition: form-data; name="files"; filename="%d"\r\n\r\n%s\r\n'
        % (index, content)
        for index, content in enumerate(contents)
    )

    async def stream() -> AsyncIterator[bytes]:
        for start in range(0, len(body), 1_000_000):
            yield body[start : start + 1_000_000]
        yield b"--b--\r\n"

    headers = Headers({"content-type": "multipart/form-data; boundary=b"})
    with SpooledTemporaryFile[bytes](max_size=1024 * 1024) as spool:
        form = asyncio.run(_SharedSpoolParser(headers, stream(), spool).parse())
        parts = [value for _, value in form.multi_items() if not isinstance(value, str)]
        files = [part.file for part in parts]

        assert rollovers == [spool]
        first, last = files[0], files[3]
        halves = [first.read(1000), last.read(1000), first.read(), last.read()]
        assert halves[0] + halves[2] == contents[0]
        assert halves[1] + halves[3] == contents[3]
        assert [file.seek(-1, os.SEEK_END) for file in files] == [len(c) - 1 for c in contents]
        asyncio.run(parts[0].close())
        assert files[1].read(2) == b"B"


# --- nothing is read whole ---------------------------------------------------


#: Every server module that handles a multipart part, and therefore every module
#: the rule below is about. Derived rather than listed: a module that starts
#: taking `UploadFile` joins this set without anybody remembering to add it.
def _part_handling_modules() -> list[Path]:
    root = Path(server_package.__file__).parent
    return sorted(
        path for path in root.rglob("*.py") if "UploadFile" in path.read_text(encoding="utf-8")
    )


def _whole_file_reads(source: str) -> list[str]:
    """Every ``x.read()`` with no size argument, named by its receiver.

    AST rather than a text search, so the sentence in this module's own docstring
    — which says the words ``upload.read()`` out loud — is not itself a
    violation, and so a `read(_CHUNK)` one line away is not a false positive.
    """
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "read"
            and not node.args
            and not node.keywords
        ):
            found.append(ast.unparse(node))
    return found


def test_no_part_handling_module_reads_a_handle_whole() -> None:
    """The streaming rule, made executable instead of only written down.

    `uploads.py`'s docstring has said since it was written that `upload.read()`
    must not appear in it, and the image path has honoured it. The video-frame
    route did not: it read every part of a chunk whole, so thirty-two parts
    Starlette had already spooled to disk came back as thirty-two copies in
    memory and were then copied again through the decoder. Prose did not catch
    that, because prose does not fail a build.

    A no-argument `read()` is the whole signature of the mistake: it is the one
    spelling that ignores how big the thing is. `read(_CHUNK)` is the rule being
    followed, and a size ceiling somewhere else is no substitute — an unbounded
    read of a bounded file is still a copy nobody needed.
    """
    modules = _part_handling_modules()
    # The sweep is derived, so it can also find nothing and pass. `uploads.py` is
    # the module this rule was written for and will always be in the set; naming
    # it is what keeps a vacuous sweep from reading as a clean one.
    assert "uploads.py" in {path.name for path in modules}

    offenders = {
        path.name: calls
        for path in modules
        if (calls := _whole_file_reads(path.read_text(encoding="utf-8")))
    }
    assert offenders == {}


class _FullFile:
    def write(self, data: bytes) -> int:
        raise OSError(errno.ENOSPC, "No space left on device")

    def close(self) -> None:
        pass


def test_a_full_disk_while_staging_is_a_disk_full_error_and_leaves_no_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "open", lambda self, *args, **kwargs: _FullFile())

    with pytest.raises(WorkspaceDiskFull, match="Free up space") as caught:
        stage(tmp_path, [part("a.png")])

    assert str(tmp_path) not in str(caught.value)
    assert list((tmp_path / UPLOADS_DIRNAME).iterdir()) == []


@pytest.mark.parametrize("code", [errno.EACCES, errno.EPERM, errno.EROFS])
def test_a_refused_directory_while_staging_is_a_not_writable_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    def refuse(self: Path, *args: Any, **kwargs: Any) -> None:
        raise OSError(code, "refused")

    monkeypatch.setattr(Path, "mkdir", refuse)

    with pytest.raises(WorkspaceNotWritable, match="uploads directory"):
        stage(tmp_path, [part("a.png")])


class _UnreadableSource(BytesIO):
    def __init__(self, code: int) -> None:
        super().__init__()
        self._code = code

    def read(self, size: int | None = -1) -> bytes:
        raise OSError(self._code, "source unreadable")


@pytest.mark.parametrize("code", [errno.ENOSPC, errno.EACCES, errno.EPERM])
def test_an_error_reading_the_clients_bytes_propagates_untranslated(
    tmp_path: Path, code: int
) -> None:
    with pytest.raises(OSError, match="source unreadable") as caught:
        stage(tmp_path, [UploadFile(file=_UnreadableSource(code), filename="a.png")])

    assert caught.value.errno == code
    assert not isinstance(caught.value, WorkspaceDiskFull | WorkspaceNotWritable)
    assert list((tmp_path / UPLOADS_DIRNAME).iterdir()) == []


def test_a_refused_write_while_staging_is_a_not_writable_error(tmp_path: Path) -> None:
    (tmp_path / UPLOADS_DIRNAME).mkdir()
    (tmp_path / UPLOADS_DIRNAME).chmod(0o500)
    try:
        if os.access(tmp_path / UPLOADS_DIRNAME, os.W_OK):
            pytest.skip("permissions are not enforced for this user")
        with pytest.raises(WorkspaceNotWritable, match="uploads directory"):
            stage(tmp_path, [part("a.png")])
    finally:
        (tmp_path / UPLOADS_DIRNAME).chmod(0o700)


# --- the sweep ---------------------------------------------------------------

LATER = time.time() + 5 * 86400


def _leftovers(root: Path) -> list[Path]:
    uploads = root / UPLOADS_DIRNAME
    made = [uploads / f".staging-{'a' * 32}", uploads / f".parts-{'b' * 32}"]
    for directory in made:
        directory.mkdir(parents=True)
        (directory / "0").write_bytes(b"part")
    return made


def test_the_sweep_removes_a_killed_requests_staging_directories(tmp_path: Path) -> None:
    leftovers = _leftovers(tmp_path)

    assert sweep_uploads(tmp_path, now=LATER) == 2
    assert not any(path.exists() for path in leftovers)


def test_the_sweep_never_removes_a_staged_set(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    staged = stage(tmp_path, [part("a.png", b"kept")]).directory
    uploads = tmp_path / UPLOADS_DIRNAME
    foreign = [uploads / ".staging-old", uploads / "notes", uploads / f".staging-{'c' * 31}"]
    for directory in foreign:
        directory.mkdir()
    (uploads / f".parts-{'d' * 32}").write_bytes(b"a file, not a directory")

    assert sweep_uploads(tmp_path, now=LATER) == 0
    assert not caplog.records
    assert (staged / "a.png").read_bytes() == b"kept"
    assert all(path.exists() for path in foreign)


def test_the_sweep_waits_until_a_leftover_is_stale(tmp_path: Path) -> None:
    leftovers = _leftovers(tmp_path)

    assert sweep_uploads(tmp_path) == 0
    assert all(path.exists() for path in leftovers)


def test_a_fresh_part_inside_keeps_a_leftover(tmp_path: Path) -> None:
    leftover = _leftovers(tmp_path)[0]
    os.utime(leftover / "0", (LATER, LATER))

    assert sweep_uploads(tmp_path, now=LATER) == 1
    assert leftover.exists()


def test_a_workspace_without_uploads_is_not_an_error(tmp_path: Path) -> None:
    assert sweep_uploads(tmp_path, now=LATER) == 0


def test_starting_the_dispatcher_sweeps_upload_leftovers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    leftovers = _leftovers(root)
    monkeypatch.setattr(dependencies, "sweep_uploads", lambda root: sweep_uploads(root, now=LATER))
    handle = WorkspaceHandle(lambda: WorkspaceService.open(root))
    dispatcher = DispatcherHandle(handle)

    dispatcher.start()
    try:
        assert not any(path.exists() for path in leftovers)
    finally:
        dispatcher.stop()
        handle.close()
