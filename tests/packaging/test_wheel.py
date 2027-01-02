"""The one artifact VisionSet ships, checked as an artifact.

Everything else in this suite tests a source checkout. What a user gets is a
wheel, and three things can be wrong with it that no source test can see: **the
compiled UI is not inside it**, **the version metadata disagrees with `VERSION`**,
and **something enormous came along for the ride**. Each of those installs
cleanly, starts cleanly, and is wrong.

The first is the one worth naming. `uv build` copies `src/visionset/_static/` as
package data *at the moment it runs*, and a fresh checkout's `_static/` holds two
placeholder files — so a wheel built before `pnpm bundle:static` contains no app
at all. It installs. `visionset server` starts. `/app/` answers a 404 naming a script
the user cannot run, because they do not have the repository. There is no error
and no traceback anywhere in that sequence.

**This directory is ``tests/packaging/`` and not ``tests/dist/``**, which is not
taste: pytest's default ``norecursedirs`` includes ``dist``, so a directory by
that name is silently never collected — no error, no warning, and a suite that
reports every other test passing. Overriding ``norecursedirs`` would have fixed
it and would also have started collecting real build output; renaming costs
nothing.

**Opt-in locally, required in CI**, a variation on the optional-binary rule. These
install into a fresh virtual environment and start a server, which is about a
minute — so they skip unless `VISIONSET_REQUIRE_WHEEL=1` says a wheel exists and
must be tested, or `VISIONSET_WHEEL` names one. CI's `wheel` job sets the first
after running `scripts/build_dist.sh`, so a build step that silently produced
nothing goes red rather than quietly shrinking the suite.
"""

from __future__ import annotations

import json
import re
import socket
import subprocess
import time
import zipfile
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from tests.packaging._wheel import VERSION, WEIGHT_SUFFIXES, clean_env, console_script, wheel_path

#: The ceiling the counted part of a wheel may not cross, a guard rather than a
#: budget. Everything but `ORT_PREFIX` is counted — see `MAX_ORT_BYTES`.
#:
#: It exists for megabyte-sized accidents: a dependency tree, a test corpus, a
#: virtualenv, a workspace. It carries about 5% headroom over the counted size
#: (~3.2 MB compressed at 0.2.0), so ordinary feature work does not touch it and a
#: pull request does not edit this line. It is re-based only during release
#: preparation, to about 5% over the then-current size (#1809); CI's job summary
#: reports the remaining headroom on every build.
#:
#: History of the per-pull-request bumps this replaced:
#: Raised from 2752 to 2768 KiB for sequence-aware track proposals (#1585): the wheel measured
#: 2826347 bytes, 8 KB over the old ceiling.
#: Raised from 2768 to 2800 KiB for RTMPose pose proposals (#1506): the wheel measured 2852000
#: bytes, 17 KB over the old ceiling, of which the new provider, pipeline, port and manifest are
#: about 19 KB compressed.
#: Raised from 2800 to 2816 KiB for the detector-to-pose proposal flow (#1482): the wheel measured
#: 2867758 bytes, 558 bytes over the old ceiling, from the new panel code and its copy.
#: Raised from 2816 to 2832 KiB for the shared pre-label orchestration (#1623): the wheel measured
#: 2887697 bytes, 4 KB over the old ceiling, from the new run-ownership module and its migration.
#: Raised from 2832 to 2848 KiB for the CLI resource-discovery commands (#1620): the wheel measured
#: 2900025 bytes, 57 bytes over the old ceiling, from the new source, asset and inspection modules.
#: Raised from 2848 to 2864 KiB for abandoned pre-label run recovery (#1634): the wheel measured
#: 2919232 bytes, 2880 bytes over the old ceiling, from the Windows liveness probe, the run fence
#: and the recovery operation with its REST route and CLI command.
#: Raised from 2864 to 2880 KiB for pre-label statistics and terminal progress (#1650): the wheel
#: measured 2935611 bytes, 2875 bytes over the old ceiling, from the statistics module, its wire
#: shapes and the progress renderer.
#: Raised from 2880 to 2896 KiB for export class selection (#1659): the wheel measured 2950140
#: bytes, 1020 bytes over the old ceiling, from the selection module, its filter and the
#: CLI, MCP and REST options.
#: Raised from 2896 to 2912 KiB for the vignette augmentation (#1680): the wheel measured
#: 2965643 bytes, 139 bytes over the old ceiling, from the operation, its driver and the
#: regenerated wire shapes.
#: Raised from 2912 to 2960 KiB for depth maps (#1714): the wheel measured 3019960 bytes,
#: 38072 bytes over the old ceiling, from the depth domain, service, formats, estimator,
#: routes, the viewer and the regenerated wire shapes.
#: Raised from 2960 to 2976 KiB for sequence keyframes (#1727): the wheel measured 3031497
#: bytes, 457 bytes over the old ceiling, from the keyframe module, the shared occurrence
#: judgment and the snapshot read.
#: Raised from 2976 to 2992 KiB for OCR text regions (#1713): the wheel measured 3058610
#: bytes, 11186 bytes over the old ceiling, from the ICDAR 2015 format, the text-region
#: judgment, the recognition task and the editor control.
#: Raised from 2992 to 3008 KiB for positive and negative examples (#1733): the change adds
#: 7033 bytes to a wheel built without the UI, which puts the full wheel near 3065643 bytes,
#: 1835 bytes over the old ceiling, from the example module and its service.
#: Raised from 3136 to 3280 KiB for the Alembic epic (#1858): the wheel measured 3203209 bytes,
#: 8055 bytes under the old ceiling, which is a re-base to 5% headroom under the rule above.
#: Raised from 3280 to 3440 KiB for the analytics, quality, sequence and migration work since:
#: the wheel measured 3346732 bytes, 143523 more than at the last re-base and 11988 under the old
#: ceiling, from about 13000 added source lines (analytics, the sequence benchmark, embedding
#: representativeness, the Alembic baseline) and the frontend bundle. The bundle carries no
#: source maps, no duplicate files and nothing outside the app; its 13 font files are 288997
#: bytes, 217628 of them subsets beyond Latin. This is a re-base to 5% headroom: 175828 bytes.
#: Raised from 3440 to 3456 KiB for region prompts and phrase mapping (#1755): the wheel measured
#: 3529127 bytes, 6567 bytes over the old ceiling, from the region prompt, the exemplar proposal
#: flow, the phrase mapping, their wire shapes and the regenerated client.
#: Raised from 3456 to 3472 KiB for repropagation and undoing an accepted propagation (#1763):
#: the wheel measured 3551141 bytes, 12197 bytes over the old ceiling, from the sequence refresh
#: run, its REST, CLI and MCP surfaces, the editor's correction and undo controls and the
#: regenerated client, on top of the analytics score views (#1852).
#: Raised from 3472 to 3646 KiB ahead of the 0.3.0 release preparation (#2018): the wheel
#: measured 3555049 bytes, 208317 more than at the last re-base and 279 under the old ceiling.
#: This is a re-base to 5% headroom: 178455 bytes.
#: Raised from 3646 to 3696 KiB in the 0.3.0 release preparation (#2112): the wheel measured
#: 3604011 bytes. This is a re-base to 5% headroom: 180693 bytes.
#: Raised from 3696 to 3729 KiB in the 0.3.1 release preparation: the wheel measured
#: 3636564 bytes. This is a re-base to 5% headroom: 181932 bytes.
#: Raised from 3729 to 3927 KiB outside a release preparation, with a maintainer's approval
#: (#2023): `main` measured 3814714 bytes, 3782 under the old ceiling, and the Radix update for
#: #2023 measured 3829414. This is a re-base to 5% headroom over the latter: 191834 bytes.
#: Raised from 3927 to 3946 KiB in the 0.4.1 release preparation: the wheel measured
#: 3847600 bytes. This is a re-base to 5% headroom: 193104 bytes.
MAX_WHEEL_BYTES = 3946 * 1024

#: The one deliberately enormous thing inside, measured separately so the guard
#: above keeps its teeth.
#:
#: `_static/ort/` is ONNX Runtime's WebAssembly runtime, ~25 MB uncompressed and
#: ~6.4 MB deflated, and it has to be in the wheel: browser inference runs the
#: model on the user's machine, and the wheel is the only thing that serves the
#: app. Folding it into `MAX_WHEEL_BYTES` would have meant raising that ceiling
#: past 8 MB, which is the same as deleting it — the accidents it exists to catch
#: are megabyte-sized. So the rest of the wheel is still held to `MAX_WHEEL_BYTES` and this
#: payload is bounded on its own, where a version bump that doubles it is a
#: sentence about ONNX Runtime rather than a mystery about the wheel.
ORT_PREFIX = "visionset/_static/ort/"
MAX_ORT_BYTES = 10 * 1024 * 1024

#: Nothing matching these may be inside. Each is something that has ended up in
#: somebody's wheel: a dependency tree, a test corpus, a virtualenv, a workspace.
FORBIDDEN = (
    "node_modules/",
    ".venv/",
    "workspace-data/",
    "visionset.db",
    ".git/",
    ".env",
    "/tests/",
    "/e2e/",
)

#: Media suffixes. `_static/` legitimately holds none today — the app ships as
#: HTML, CSS, JavaScript and one WebAssembly runtime — so any of these is
#: something nobody meant to ship.
FORBIDDEN_SUFFIXES = (
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".mp4",
    ".mov",
    ".avi",
    ".jpg",
    ".jpeg",
    ".tiff",
    ".bmp",
    # Model weights are fetched by the user under the admission policy, never bundled.
    # ONNX Runtime's own `.wasm` payload remains the deliberately packaged exception.
    *WEIGHT_SUFFIXES,
)

#: How long the freshly installed server gets to bind a socket.
#:
#: Generous, because a cold import of fastapi, pydantic and sqlalchemy on a shared
#: CI runner is seconds rather than milliseconds, and this is the one place in the
#: suite where a wall-clock number decides a pass. It is a *ceiling*, not a
#: sleep — the loop returns the moment `/health` answers.
STARTUP_TIMEOUT_SECONDS = 60.0


WHEEL = wheel_path()


@pytest.fixture(scope="module")
def names() -> list[str]:
    with zipfile.ZipFile(WHEEL) as archive:
        return archive.namelist()


# --- what is inside -----------------------------------------------------------


def test_the_compiled_app_travels_inside_the_wheel(names: list[str]) -> None:
    """The delivery thesis, and the failure that has no error message.

    A wheel built before `pnpm bundle:static` carries `_static/README.md` and
    `_static/.gitkeep` and nothing else. It installs, it starts, and `/app/`
    answers a 404 naming a script its user does not have.
    """
    assert "visionset/_static/index.html" in names
    assert any(name.startswith("visionset/_static/assets/") for name in names)
    assert any(name.endswith(".js") for name in names)
    assert any(name.endswith(".css") for name in names)


def test_the_browser_inference_runtime_travels_inside_the_wheel(names: list[str]) -> None:
    """The same failure as above, one directory over and with no 404 to read.

    ONNX Runtime's WebAssembly runtime is fetched by the inference worker at the
    moment a user first asks this device for a suggestion — not at page load — so a
    wheel without it serves an app that looks entirely healthy until that click,
    and then fails inside a worker where the SPA fallback has already answered the
    404 with HTML. `frontend/app/vite.config.ts` copies the directory out of
    `@visionset/browser-inference`'s build output for exactly this reason, and
    nothing else in the suite would notice if that plugin were removed.
    """
    assert any(name.startswith(ORT_PREFIX) for name in names)
    assert any(name.endswith(".wasm") for name in names)


def test_the_bundle_was_built_for_the_ui_prefix(names: list[str]) -> None:
    """The bundle-base trap, and it is invisible once the wheel is built.

    A bundle built with the dev base references `/assets/…`, which the SPA
    fallback answers with `index.html` at **200** — so the page loads blank
    rather than failing, and the browser console is the only place it shows.
    """
    with zipfile.ZipFile(WHEEL) as archive:
        index = archive.read("visionset/_static/index.html").decode("utf-8")

    assert "/app/assets/" in index
    assert re.search(r'src=["\']/assets/', index) is None


def test_the_package_itself_is_all_there(names: list[str]) -> None:
    for expected in (
        "visionset/__init__.py",
        "visionset/cli/main.py",
        "visionset/server/main.py",
        "visionset/mcp/main.py",
        "visionset/kernel/services/workspace_service.py",
        "visionset/formats/ultralytics/__init__.py",
        "visionset/formats/yolov5_yaml/__init__.py",
        "visionset/formats/darknet/__init__.py",
        "visionset/formats/coco/__init__.py",
        "visionset/formats/voc/__init__.py",
        "visionset/formats/verification.json",
    ):
        assert expected in names, expected


def test_the_entry_points_ship_so_the_command_and_the_plugins_exist(
    names: list[str],
) -> None:
    """Without this file there is no `visionset` command and no exporter at all.

    Format discovery is `importlib.metadata` over the `visionset.formats` group,
    which reads *installed* metadata — so a wheel whose entry points did not make
    it is one where `visionset format list` is empty and nothing says why.
    """
    (entry_points,) = [name for name in names if name.endswith("entry_points.txt")]
    with zipfile.ZipFile(WHEEL) as archive:
        declared = archive.read(entry_points).decode("utf-8")

    assert "visionset = visionset.cli.main:app" in declared
    assert "[visionset.formats]" in declared
    for plugin in ("ultralytics", "yolov5-yaml", "darknet", "coco", "voc"):
        assert f"{plugin} = visionset.formats." in declared
    assert "dummy" not in declared
    assert "[visionset.preprocessing]" in declared
    for plugin in ("pillow-resize", "pillow-augment"):
        assert f"{plugin} = visionset.preprocessing.pillow:" in declared


# --- what is not -------------------------------------------------------------


def test_nothing_enormous_came_along_for_the_ride(names: list[str]) -> None:
    for name in names:
        assert not any(part in name for part in FORBIDDEN), name
        assert not name.lower().endswith(FORBIDDEN_SUFFIXES), name


def test_the_wheel_stays_under_its_ceiling() -> None:
    """A guard, not a budget. See `MAX_WHEEL_BYTES`.

    Everything but the ORT runtime, which has its own ceiling — see `MAX_ORT_BYTES`
    for why the two are counted apart.
    """
    with zipfile.ZipFile(WHEEL) as archive:
        size = sum(
            entry.compress_size
            for entry in archive.infolist()
            if not entry.filename.startswith(ORT_PREFIX)
        )
    assert size < MAX_WHEEL_BYTES, f"{WHEEL.name} is {size} bytes without the ORT runtime"


def test_the_ort_runtime_stays_under_its_own_ceiling() -> None:
    """See `MAX_ORT_BYTES`."""
    with zipfile.ZipFile(WHEEL) as archive:
        size = sum(
            entry.compress_size
            for entry in archive.infolist()
            if entry.filename.startswith(ORT_PREFIX)
        )
    assert size < MAX_ORT_BYTES, f"{ORT_PREFIX} is {size} bytes"


def test_no_source_maps_ship(names: list[str]) -> None:
    """They would roughly double the wheel and are useless without the sources."""
    assert not [name for name in names if name.endswith(".map")]


# --- what it says it is -------------------------------------------------------


def test_the_wheel_metadata_agrees_with_the_version_file(names: list[str]) -> None:
    """One source of truth, checked at the far end of the pipeline.

    `VERSION` is read by hatch at build time, by `__init__` at runtime through
    installed metadata, and by `pnpm version:sync` for the frontend. This is the
    place they can silently disagree: a stale `dist/` from before a version bump
    looks exactly like a fresh one.
    """
    assert WHEEL.name.startswith(f"visionset-{VERSION}-")
    (metadata,) = [name for name in names if name.endswith(".dist-info/METADATA")]
    with zipfile.ZipFile(WHEEL) as archive:
        declared = archive.read(metadata).decode("utf-8")

    assert f"Version: {VERSION}\n" in declared
    assert f"visionset-{VERSION}.dist-info/" in metadata


# --- installing it ------------------------------------------------------------


def _command(venv: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(console_script(venv)), *arguments],
        capture_output=True,
        text=True,
        check=False,
        env=clean_env(),
    )


def test_the_installed_command_reports_the_version_the_wheel_claims(
    installed: Path,
) -> None:
    result = _command(installed, "--version")

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == VERSION


def test_the_installed_command_finds_every_exporter(installed: Path) -> None:
    """Entry-point discovery, from the *installed* metadata rather than the source tree."""
    result = _command(installed, "format", "list", "--json")

    assert result.returncode == 0, result.stderr
    names = [item["name"] for item in json.loads(result.stdout)["items"]]
    assert names == [
        "bdd100k-lane",
        "classification",
        "classification-dir",
        "coco",
        "coco-panoptic",
        "createml",
        "culane",
        "curvelanes",
        "cvat-images",
        "cvat-video",
        "darknet",
        "depth-tiff",
        "dota",
        "icdar2015",
        "kitti",
        "kitti-depth",
        "labelme",
        "mot",
        "open-images",
        "openlane-2d",
        "segmentation-png",
        "tfrecord",
        "tusimple",
        "ultralytics",
        "voc",
        "yolo-depth",
        "yolo-obb",
        "yolov5-yaml",
    ]


def test_the_installed_command_reads_the_shipped_verification_descriptor(installed: Path) -> None:
    """The descriptor is package data; a wheel without it would call every built-in unproven."""
    result = _command(installed, "format", "matrix", "--json")

    assert result.returncode == 0, result.stderr
    document = json.loads(result.stdout)
    assert document["descriptor_version"] >= 1
    assert {row["status"] for row in document["items"]} == {"validated"}


def test_the_installed_server_serves_the_real_app(installed: Path, tmp_path: Path) -> None:
    """The acceptance criterion, end to end: pip, then a browser could use it.

    Asserts the *bundle* came back rather than merely a 200 — the SPA fallback
    answers `index.html` for anything under `/app/` that looks like a browser
    request, so a status code alone proves almost nothing.
    """
    workspace = tmp_path / "ws"
    result = _command(installed, "init", str(workspace))
    assert result.returncode == 0, result.stderr

    foreign_cwd = tmp_path / "elsewhere"
    foreign_cwd.mkdir()
    with _serving(installed, workspace, _free_port(), foreign_cwd) as base:
        index = _get(f"{base}/app/")
        assert "/app/assets/" in index
        # `/` is a redirect to `/app/`, which urllib follows, so this proves the
        # front door works and not merely the mount.
        assert _get(base) == index
        # …and the API is still at the root, which is why the app is not.
        assert '"status"' in _get(f"{base}/health")


def _free_port() -> int:
    """A port nothing is listening on, chosen by the kernel.

    Not a constant: a hard-coded port collides with a previous run that outlived
    its test, and the failure is a **404 from somebody else's server** rather
    than a refused connection — which reads as a bug in the wheel. There is a
    race between closing this socket and the server binding it, and it is the
    right trade: the alternative is a number that is wrong on somebody's machine
    forever.
    """
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _serving(venv: Path, workspace: Path, port: int, cwd: Path) -> _Server:
    return _Server(venv, workspace, port, cwd)


class _Server:
    """`visionset server` for the duration of a `with`, or say why it never came up."""

    def __init__(self, venv: Path, workspace: Path, port: int, cwd: Path) -> None:
        self._cwd = cwd
        self._venv = venv
        self._workspace = workspace
        self._port = port
        self._process: subprocess.Popen[str] | None = None

    def __enter__(self) -> str:
        try:
            return self._start()
        except BaseException:
            # **`__exit__` is not called when `__enter__` raises**, so a server
            # that came up but never answered would outlive the test and hold its
            # port — which the next run meets as a 404 from a stranger rather than
            # as a refused connection.
            self.__exit__()
            raise

    def _start(self) -> str:
        self._process = subprocess.Popen(
            [
                str(console_script(self._venv)),
                "server",
                "--workspace",
                str(self._workspace),
                "--port",
                str(self._port),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=clean_env(),
            cwd=self._cwd,
        )
        base = f"http://127.0.0.1:{self._port}"
        # Polled against a deadline rather than a fixed number of tries: a
        # refused connection comes back instantly, so a bare loop would spend its
        # whole budget in milliseconds and report a timeout that never happened.
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                output = self._process.communicate()[0]
                raise AssertionError(f"the server exited before answering:\n{output}")
            try:
                urlopen(f"{base}/health", timeout=1).read()
            except (URLError, OSError):
                time.sleep(0.1)
                continue
            return base
        raise AssertionError(f"the server never answered /health within {STARTUP_TIMEOUT_SECONDS}s")

    def __exit__(self, *_: object) -> None:
        if self._process is None:
            return
        self._process.terminate()
        try:
            self._process.wait(timeout=20)
        except subprocess.TimeoutExpired:  # pragma: no cover - a hung server
            self._process.kill()
            self._process.wait(timeout=20)


def _get(url: str) -> str:
    with urlopen(url, timeout=10) as response:
        return response.read().decode("utf-8")
