"""No decoder is loaded or launched by accident, proved in a fresh interpreter.

Server-side decoding exists through one door only: the system decoder program,
run as a subprocess by ``visionset/video/ffmpeg_decoder.py`` behind the
``VideoDecoder`` port, when a person asks for a video ingest
(``docs/content/architecture/decisions/a-server-decoder-is-an-optional-system-program.md``).

`tests/scripts/no_server_video_decode.test.mjs` bans decoder *names* in tracked
files outside that module, and says plainly what that cannot see: a name assembled
at run time (`"ff" + "mpeg"`, a binary read from the environment), a decoder
nobody has listed yet, and a dependency that decodes without naming itself. No
pattern closes those holes, because the thing to look at is not the text but what
the process does.

This file looks at what the process does. It imports every module the
distribution ships, builds the application, and records two facts that no spelling
can hide:

- **which modules ended up loaded.** A decoding library is a module in
  `sys.modules` whatever route brought it — a direct import, an extra, or a
  dependency three levels down.
- **which programs were started.** An audit hook sees the executable a
  `subprocess` call was actually given, after any string concatenation or
  environment lookup has already happened. Importing and building the app may
  start no program at all; a decoder program may be started only from the adapter
  module, and only once a caller asks it something.

A subprocess, on `test_optional_runtime.py`'s terms: `sys.modules` in *this*
interpreter has been filled by the rest of the suite, so the only honest place to
ask "what did importing this load?" is an interpreter that has imported nothing
else.

What this still does not prove is that nothing *would* decode given the right
input: it covers import, application construction and the adapter's own entry
points, not every code path. It is a runtime tripwire to stand beside the
name-based one, not a sandbox.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import visionset.video.ffmpeg_decoder as adapter

#: Top-level modules that read a clip on this machine. Deliberately the module
#: names rather than the distribution names the script gate scans for — `av`,
#: `imageio_ffmpeg` and `decord` are what `sys.modules` holds.
DECODER_MODULES = frozenset(
    {
        "av",
        "decord",
        "ffmpeg",
        "imageio",
        "imageio_ffmpeg",
        "moviepy",
        "skvideo",
        "torchcodec",
        "vidgear",
    }
)

#: Program names that must never be started. Compared against the basename of what
#: was actually executed, lower-cased and stripped of an `.exe` suffix.
DECODER_PROGRAMS = frozenset({"ffmpeg", "ffprobe", "ffplay", "avconv", "avprobe"})

#: The one module allowed to start a program from ``DECODER_PROGRAMS``.
ADAPTER = Path(adapter.__file__).resolve()

#: Records ``[program, file that called subprocess]`` for every program started.
_HOOK = """
import json
import subprocess
import sys

spawned = []


def _caller():
    frame = sys._getframe(2)
    while frame is not None and frame.f_code.co_filename == subprocess.__file__:
        frame = frame.f_back
    return "" if frame is None else frame.f_code.co_filename


def _hook(event, args):
    if event in ("subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn", "os.system"):
        spawned.append([str(args[0]), _caller()])


sys.addaudithook(_hook)
"""

_PROBE = (
    _HOOK
    + """
import importlib
import pkgutil

import visionset

unimportable = []
for info in pkgutil.walk_packages(visionset.__path__, "visionset.", onerror=lambda name: None):
    try:
        importlib.import_module(info.name)
    except ImportError:
        # A module that needs an extra which is not installed. It loaded nothing.
        unimportable.append(info.name)

from visionset.server.main import create_app

create_app()

from visionset.video import default_decoder

default_decoder()

loaded = sorted({name.split(".")[0] for name in sys.modules})
print(json.dumps({"loaded": loaded, "spawned": spawned, "unimportable": unimportable}))
"""
)


def _observe(probe: str = _PROBE) -> dict[str, list]:
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def _program(command: str) -> str:
    name = command.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name.removesuffix(".exe")


def _unsanctioned(spawned: list[list[str]]) -> list[list[str]]:
    """Every decoder program started from anywhere but the adapter module."""
    return [
        [command, caller]
        for command, caller in spawned
        if _program(command) in DECODER_PROGRAMS
        and (not caller or Path(caller).resolve() != ADAPTER)
    ]


def test_importing_everything_and_building_the_app_uses_no_decoder() -> None:
    observed = _observe()
    loaded = DECODER_MODULES & set(observed["loaded"])
    assert not loaded, f"the distribution pulled in a server-side video decoder: {sorted(loaded)}"
    assert not observed["spawned"], (
        f"importing the distribution and building the app started programs: {observed['spawned']}"
    )


def test_a_decoder_program_starts_only_from_the_adapter_when_asked() -> None:
    if shutil.which(adapter.FFMPEG) is None or shutil.which(adapter.FFPROBE) is None:
        pytest.skip("no system decoder installed to start")
    observed = _observe(
        _HOOK
        + """
from visionset.video import default_decoder

default_decoder().identity()
print(json.dumps({"spawned": spawned}))
"""
    )
    assert observed["spawned"], "asking the decoder who it is started nothing"
    assert not _unsanctioned(observed["spawned"]), observed["spawned"]


def test_the_narrowed_rule_still_fires_outside_the_adapter() -> None:
    """The adapter is exempt by file, not by program: the same call elsewhere is caught."""
    elsewhere = str(Path(__file__).resolve())
    assert _unsanctioned([["/usr/bin/ff" + "probe", elsewhere]])
    assert _unsanctioned([["FF" + "MPEG.EXE", ""]])
    assert not _unsanctioned([["/usr/bin/ff" + "probe", str(ADAPTER)]])
    assert not _unsanctioned([["/usr/bin/git", elsewhere]])


def test_the_probe_sees_what_it_claims_to() -> None:
    """A tripwire nobody has seen fire is one nobody knows works.

    The program name is assembled the way the script gate cannot read — two
    halves joined at run time — and the decoder module is faked into
    `sys.modules` rather than installed, so this needs no real decoder.
    """
    probe = """
import json
import subprocess
import sys

spawned = []


def hook(event, args):
    if event == "subprocess.Popen":
        spawned.append(str(args[0]))


sys.addaudithook(hook)

name = "ff" + "mpeg"
try:
    subprocess.run([name, "-version"], capture_output=True)
except OSError:
    pass  # not installed here; the audit event fires before the exec fails

sys.modules["av"] = object()
print(json.dumps({"loaded": sorted(sys.modules), "spawned": spawned}))
"""
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout.strip().splitlines()[-1])
    assert "av" in DECODER_MODULES & set(observed["loaded"])
    assert any(_program(command) in DECODER_PROGRAMS for command in observed["spawned"])
