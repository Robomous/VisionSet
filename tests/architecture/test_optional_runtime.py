"""The optional runtime stays optional, proved in a fresh interpreter.

`pyproject.toml` puts torch, torchvision, transformers, accelerate and
huggingface_hub in `dependencies`, behind platform markers, and
`visionset/inference/_extra.py` reaches every one of them from inside a function —
torchvision by never naming it at all, since it is `transformers` that imports it.
Neither of those is self-enforcing: a single module-level `import torch` anywhere under
`visionset.inference` would leave the metadata unchanged and make roughly two
gigabytes of CUDA wheels a condition of starting the server.

It is a condition of *starting* rather than of running a model because
`visionset.jobs` imports its handler modules at package import to populate the
registry, and the API process imports `visionset.jobs` in its lifespan — so the
download handler is on the startup path of every deployment, including the ones
that will never predict anything.

A subprocess, on `test_kernel_purity.py`'s terms: `sys.modules` in *this*
interpreter has already been filled by the rest of the suite, so the only honest
place to ask "what did importing this load?" is an interpreter that has imported
nothing else.

**And an environment where the five are installed, or this proves nothing.** Where
they are absent the assertion holds whatever the code does — a module-level
`import torch` would raise rather than register — so the run that gives this file
its meaning is CI's `inference-smoke` job, which installs the extra from the
lockfile's runtime half and runs it there.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from packaging.requirements import Requirement

from visionset.inference import MODULES
from visionset.inference._extra import ONNX_MODULES
from visionset.tracking._mlflow import MODULES as TRACKING_MODULES

#: Everything a deployment imports before it has done any work. The server's
#: application module, the job registry, and the inference package itself —
#: which is the one under test, and is imported here rather than assumed to be
#: pulled in by the other two.
_PROBE = """
import sys
import visionset
import visionset.server.main
import visionset.cli.main
import visionset.jobs
import visionset.inference
import visionset.inference.transformers_provider
import visionset.inference.weights
import visionset.inference.rtmpose_provider
import visionset.inference.pose_pipeline
import visionset.tracking

forbidden = {names}
loaded = forbidden & set(sys.modules)
assert not loaded, f"a base import pulled in the optional runtime: {{loaded}}"
"""


def test_a_base_install_imports_none_of_the_optional_runtime() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            _PROBE.format(names=set(MODULES) | set(TRACKING_MODULES) | set(ONNX_MODULES)),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(("preset", "expected"), [(None, "1"), ("0", "0")])
def test_importing_the_inference_package_asks_for_the_metal_cpu_fallback(
    preset: str | None, expected: str
) -> None:
    """And does so *before* the array library could have been imported.

    ``PYTORCH_ENABLE_MPS_FALLBACK`` is read while torch initialises rather than
    when an unimplemented operator is reached, so setting it after a device has
    been resolved would be too late. The claim worth making is therefore about
    ordering, and the only interpreter that can answer it is one that has
    imported nothing else — in this one, the suite has already imported both.

    The probe controls the variable itself: a developer who exports it would
    otherwise be told the code sets it when nothing did. An exported ``0`` must
    survive the import, because it is the only way to turn the fallback off.
    """
    probe = f"""
import os
import sys

import visionset.inference

assert os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK") == {expected!r}, "not what was asked for"
loaded = {set(MODULES)} & set(sys.modules)
assert not loaded, f"the fallback was set after the runtime loaded: {{loaded}}"
"""
    env = {key: value for key, value in os.environ.items() if key != "PYTORCH_ENABLE_MPS_FALLBACK"}
    if preset is not None:
        env["PYTORCH_ENABLE_MPS_FALLBACK"] = preset
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr


def test_creating_the_application_loads_none_of_it_either() -> None:
    """Importing is not the whole of startup — `create_app()` runs too.

    A route module reaching for a provider at import, or a dependency resolving
    one eagerly, would not show up in the test above and would show up here.
    """
    probe = f"""
import sys
from visionset.server.main import create_app

app = create_app()
forbidden = {set(MODULES)}
loaded = forbidden & set(sys.modules)
assert not loaded, f"building the application pulled in the optional runtime: {{loaded}}"
"""
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_configuring_a_connection_loads_none_of_it_either(tmp_path: Path) -> None:
    """The kernel's connection service, driven for real in an interpreter of its own.

    "Creating a connection downloads nothing" is the boundary the inference slice
    exists to draw, and the honest form of it is transitive: not merely that the
    service names no runtime, but that nothing it reaches names one either. A
    caller does not stop at importing the module — it opens a workspace and
    writes a row — so the probe does that, and asks the question afterwards.

    **A fresh interpreter is not a stylistic choice here.** `sys.modules` is
    process-global, so in the suite's own process the answer is decided by
    whatever ran earlier: with the extra installed, the inference tests import the
    runtime legitimately, long before a test in `tests/kernel` could ask. Asked in
    a process that has imported nothing else, the same assertion answers about the
    code instead of about the collection order.
    """
    probe = f"""
import sys
from pathlib import Path

from visionset.kernel.domain import ConnectionType
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

workspace = WorkspaceService.init(Path({str(tmp_path / "ws")!r}), name="inference")
try:
    connections = InferenceConnectionService(workspace)
    made = connections.create(
        "local",
        connection_type=ConnectionType.LOCAL,
        model_id="some/model",
        model_revision="abc123",
        device="cpu",
        precision="fp32",
    )
    connections.get(made.id)
    connections.list()
finally:
    workspace.close()

forbidden = {set(MODULES)}
loaded = forbidden & set(sys.modules)
assert not loaded, f"configuring a connection pulled in the optional runtime: {{loaded}}"
"""
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_the_runtime_is_declared_with_exactly_the_modules_the_guard_names() -> None:
    """The metadata and the guard say the same thing, or one of them is lying.

    `MODULES` is what the base import graph must stay clear of; `dependencies` is
    what `pip install visionset` puts there on a supported platform. A module in
    one and not the other is either a dependency nothing checks for or a check for
    something nobody installs.

    Every declaration of a runtime package carries a marker: the runtime is a
    positive allowlist of platforms, so an unmarked one would make an unsupported
    platform's install fail. The `local-inference` extra is an alias that must stay
    empty, so that asking for it can never add anything the default does not.

    Compared on the *distribution* names normalised to their import names, which
    differ for exactly one of them — `huggingface-hub` installs
    `huggingface_hub`.
    """
    project = _project()
    runtime = _runtime_requirements(project)
    assert {r.name.replace("-", "_") for r in runtime} == set(MODULES)
    assert all(r.marker is not None for r in runtime)
    assert project["optional-dependencies"]["local-inference"] == []


def test_every_runtime_marker_says_what_the_runtime_layer_says_is_published() -> None:
    """``published_for`` restates the markers; over the whole grid the two agree.

    A vacuous marker (always true) or a drifted one would install the runtime
    where the runtime layer promises it is absent, or the reverse.
    """
    from visionset.inference.runtime import published_for

    for requirement in _runtime_requirements(_project()):
        assert requirement.marker is not None, requirement.name
        for system, sys_platform, machine, implementation, python in _GRID:
            environment = {
                "implementation_name": implementation,
                "platform_python_implementation": _IMPLEMENTATIONS[implementation],
                "sys_platform": sys_platform,
                "platform_system": system,
                "platform_machine": machine,
                "os_name": "nt" if sys_platform == "win32" else "posix",
                "python_version": python,
                "python_full_version": f"{python}.0",
            }
            installed = requirement.marker.evaluate(environment)
            promised = published_for(system, machine, _IMPLEMENTATIONS[implementation])
            assert installed == promised, (requirement.name, environment)


_PLATFORMS: tuple[tuple[str, str, str], ...] = (
    ("Linux", "linux", "x86_64"),
    ("Linux", "linux", "aarch64"),
    ("Windows", "win32", "AMD64"),
    ("Windows", "win32", "ARM64"),
    ("Darwin", "darwin", "arm64"),
    ("Darwin", "darwin", "x86_64"),
)
_IMPLEMENTATIONS: dict[str, str] = {"cpython": "CPython", "pypy": "PyPy"}
_GRID: tuple[tuple[str, str, str, str, str], ...] = tuple(
    (system, sys_platform, machine, implementation, python)
    for system, sys_platform, machine in _PLATFORMS
    for implementation in _IMPLEMENTATIONS
    for python in ("3.11", "3.12", "3.13", "3.14")
)


def _project() -> dict[str, Any]:
    import tomllib

    metadata = tomllib.loads(
        (Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    )
    project: dict[str, Any] = metadata["project"]
    return project


def _runtime_requirements(project: dict[str, Any]) -> list[Requirement]:
    requirements = [Requirement(line) for line in project["dependencies"]]
    return [r for r in requirements if r.name.replace("-", "_") in MODULES]


def test_disabled_tracking_imports_no_client_and_opens_no_connection() -> None:
    """The default, driven through a whole run with the network unplugged.

    Every way out of the process is replaced before anything is imported, so a
    client constructed or a request sent anywhere on this path fails the probe —
    and an ``MLFLOW_TRACKING_URI`` is set, because a URI alone is not consent.
    """
    probe = f"""
import os
import socket
import sys

attempts = []

def refuse(*args, **kwargs):
    attempts.append(args[:1])
    raise OSError("network unplugged for this probe")

socket.socket.connect = refuse
socket.socket.connect_ex = refuse
socket.create_connection = refuse
socket.getaddrinfo = refuse

os.environ.pop("VISIONSET_MLFLOW_ENABLED", None)
os.environ["MLFLOW_TRACKING_URI"] = "http://tracking.invalid:5000"

import visionset.server.main
import visionset.jobs
from visionset.tracking import RunStatus, build_tracker, load_tracking_settings

tracker = build_tracker(load_tracking_settings())
run_id = tracker.start_run("export", tags={{"k": "v"}})
tracker.log_params(run_id, {{"a": 1}})
tracker.log_metrics(run_id, {{"m": 1.0}})
tracker.end_run(run_id, RunStatus.FINISHED)

assert run_id is None
assert not attempts, f"disabled tracking reached the network: {{attempts}}"
loaded = {set(TRACKING_MODULES)} & set(sys.modules)
assert not loaded, f"disabled tracking imported the client: {{loaded}}"
"""
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
