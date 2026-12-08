#!/usr/bin/env python3
"""Install a built VisionSet wheel the way a stranger's `pip install` does, then use it.

`tests/packaging` installs the wheel under uv.lock's pins so a release nobody has vetted yet
cannot turn every pull request red. That protects the test and tells you nothing about what
`pip install visionset` resolves today. This script is the other half: plain pip, a clean
venv, no constraints, no override, no cool-down, no cache, so every transitive dependency is
whatever PyPI serves right now. Run it on a release candidate, and again whenever a
dependency release is suspected of breaking installs; it is minutes and gigabytes, which is
why it is not in routine CI.

    bash scripts/build_dist.sh
    python scripts/verify_public_install.py [--wheel dist/visionset-X.whl] [--report out.md]

It exits non-zero on the first failed check and prints a Markdown report either way: the
platform, the interpreter, every resolved dependency version and each check's result.
It verifies only the machine it runs on and says so in the report.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
STARTUP_TIMEOUT_SECONDS = 90.0

# Anything that would steer pip toward the repository's own resolution and hide a failure.
STEERING_PREFIXES = ("PIP_", "UV_", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "VISIONSET_")


class CheckFailed(Exception):
    pass


def clean_env(**extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(STEERING_PREFIXES)}
    env["PIP_CONFIG_FILE"] = os.devnull
    env["PIP_NO_CACHE_DIR"] = "1"
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    env.update(extra)
    return env


def run(
    argv: list[str], *, cwd: Path, env: dict[str, str], timeout: float = 3600
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, check=False
    )


def newest_wheel() -> Path:
    built = sorted((REPO_ROOT / "dist").glob("visionset-*.whl"), key=lambda p: p.stat().st_mtime)
    if not built:
        raise CheckFailed("no wheel in dist/; run `bash scripts/build_dist.sh` or pass --wheel")
    return built[-1]


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def get(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


class Report:
    def __init__(self) -> None:
        self.results: list[tuple[str, str, str]] = []

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.results.append((name, "pass" if ok else "FAIL", detail))
        print(
            f"[{'pass' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""), flush=True
        )
        if not ok:
            raise CheckFailed(f"{name}: {detail}")


def write_png(python: Path, path: Path, color: int) -> None:
    code = (
        "import sys; from PIL import Image; "
        f"Image.new('RGB', (64, 48), ({color}, 90, 160)).save(sys.argv[1])"
    )
    result = subprocess.run([str(python), "-c", code, str(path)], capture_output=True, text=True)
    if result.returncode:
        raise CheckFailed(f"could not draw a test image: {result.stderr}")


def runtime_expected() -> bool:
    """Whether the default install carries the inference runtime here (pyproject's markers)."""
    machine = platform.machine()
    return platform.python_implementation() == "CPython" and (
        (sys.platform == "linux" and machine in {"x86_64", "aarch64"})
        or (sys.platform == "darwin" and machine == "arm64")
        or (sys.platform == "win32" and machine == "AMD64")
    )


def runtime_verdict(document: dict[str, object]) -> str | None:
    """None when `inference providers --json` agrees with the platform, else why not.

    A supported platform must report every family runnable; any other must refuse each one
    with a typed code, never crash and never claim support it cannot deliver.
    """
    families = [
        verdict
        for item in document.get("items", [])  # type: ignore[attr-defined]
        for verdict in item["runtime"].values()
    ]
    if not families:
        return "no provider reported a runtime verdict"
    profile = document.get("runtime")
    if not isinstance(profile, dict):
        return "no runtime profile in the document"
    if runtime_expected():
        refused = [v for v in families if not v["supported"]]
        if refused or profile.get("tier") != "modern":
            return f"a supported platform reported tier {profile.get('tier')!r}, refusals {refused}"
        return None
    untyped = [v for v in families if v["supported"] or not v["code"]]
    return f"an unsupported platform did not refuse cleanly: {untyped}" if untyped else None


def verify(wheel: Path, workdir: Path, python: str, report: Report) -> dict[str, object]:
    env = clean_env()
    venv = workdir / "venv"
    bindir = venv / ("Scripts" if sys.platform == "win32" else "bin")
    vpython, vpip, cli = bindir / "python", bindir / "pip", bindir / "visionset"

    made = run([python, "-m", "venv", str(venv)], cwd=workdir, env=env)
    report.add("clean venv", made.returncode == 0, made.stderr.strip())

    # No `--constraint`, no `--override`, no `--index-url`, no cache: ordinary resolution.
    started = time.monotonic()
    installed = run([str(vpip), "install", str(wheel)], cwd=workdir, env=env)
    elapsed = time.monotonic() - started
    (workdir / "pip-install.log").write_text(installed.stdout + installed.stderr, "utf-8")
    report.add("pip install <wheel>", installed.returncode == 0, installed.stderr[-2000:])

    checked = run([str(vpip), "check"], cwd=workdir, env=env)
    report.add("pip check", checked.returncode == 0, (checked.stdout + checked.stderr).strip())

    frozen = run([str(vpip), "freeze", "--all"], cwd=workdir, env=env).stdout.splitlines()

    version = (REPO_ROOT / "VERSION").read_text("utf-8").strip()
    out = run([str(cli), "--version"], cwd=workdir, env=env)
    report.add(
        "visionset --version", version in out.stdout, f"{out.stdout.strip()} (VERSION {version})"
    )

    imports = run(
        [str(vpython), "-I", "-c", "import visionset, visionset.cli.main, visionset.server.main"],
        cwd=workdir,
        env=env,
    )
    report.add("import visionset, cli, server", imports.returncode == 0, imports.stderr.strip())

    ws = workdir / "ws"
    made_ws = run([str(cli), "init", str(ws)], cwd=workdir, env=env)
    report.add("visionset init", made_ws.returncode == 0, made_ws.stderr.strip())

    def cmd(*args: str) -> subprocess.CompletedProcess[str]:
        return run([str(cli), *args, "--workspace", str(ws)], cwd=workdir, env=env)

    created = cmd("project", "create", "public-install", "--json")
    report.add("project create", created.returncode == 0, created.stderr.strip())
    schema = workdir / "schema.json"
    schema.write_text(
        json.dumps({"classes": [{"name": "sign", "geometries": ["bbox"]}]}), encoding="utf-8"
    )
    applied = cmd("schema", "apply", str(schema), "--project", "public-install")
    report.add("schema apply", applied.returncode == 0, (applied.stderr or applied.stdout).strip())
    images = workdir / "images"
    images.mkdir()
    for index in range(2):
        write_png(vpython, images / f"{index}.png", 40 + index * 60)
    ingested = cmd("ingest", str(images), "--project", "public-install")
    report.add("ingest", ingested.returncode == 0, (ingested.stderr or ingested.stdout).strip())

    providers = run([str(cli), "inference", "providers", "--json"], cwd=workdir, env=env)
    report.add("inference providers", providers.returncode == 0, providers.stderr.strip()[-1500:])
    runtime = json.loads(providers.stdout)
    verdict = runtime_verdict(runtime)
    report.add("runtime detection matches this platform", verdict is None, verdict or "")

    listed = cmd("project", "list")
    report.add("project list", "public-install" in listed.stdout, listed.stderr.strip())

    port = free_port()
    server = subprocess.Popen(
        [str(cli), "server", "--workspace", str(ws), "--port", str(port)],
        cwd=workdir,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        health: tuple[int, str] | None = None
        while time.monotonic() < deadline:
            if server.poll() is not None:
                raise CheckFailed(f"the server exited early:\n{server.communicate()[0]}")
            try:
                health = get(f"{base}/health")
                break
            except OSError:
                time.sleep(0.2)
        report.add(
            "GET /health answers 200",
            health is not None and health[0] == 200,
            f"{health}" if health else "never answered",
        )
        app_status, app_body = get(f"{base}/app/")
        report.add("GET /app/ serves the bundle", app_status == 200 and "/app/assets/" in app_body)
    finally:
        server.terminate()
        try:
            server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=20)

    extra = run([str(vpip), "install", f"{wheel}[onnx]"], cwd=workdir, env=env)
    report.add("pip install <wheel>[onnx]", extra.returncode == 0, extra.stderr[-2000:])
    rechecked = run([str(vpip), "check"], cwd=workdir, env=env)
    report.add(
        "pip check with the onnx extra",
        rechecked.returncode == 0,
        (rechecked.stdout + rechecked.stderr).strip(),
    )

    return {"frozen": frozen, "runtime": runtime, "install_seconds": elapsed}


def render(
    wheel: Path, python: str, report: Report, outcome: dict[str, object], failure: str | None
) -> str:
    lines = [
        "# Public pip installation",
        "",
        f"- Result: {'FAILED: ' + failure if failure else 'all checks passed'}",
        f"- Wheel: `{wheel.name}`",
        f"- Platform: `{platform.platform()}` (`{platform.machine()}`)",
        f"- Interpreter: `{python}` -> Python {_py_version(python)}",
        f"- pip install wall time: {outcome.get('install_seconds', 0):.0f}s",
        "- Scope: this machine and interpreter only; nothing else is verified by this run.",
        "",
        "## Checks",
        "",
        "| Check | Result | Detail |",
        "| --- | --- | --- |",
    ]
    for name, status, detail in report.results:
        lines.append(f"| {name} | {status} | {detail.replace('|', '/')[:200]} |")
    runtime = outcome.get("runtime")
    if runtime:
        lines += ["", "## Runtime verdict (`visionset inference providers --json`)", "", "```json"]
        lines += [json.dumps(runtime, indent=2)[:6000], "```"]
    frozen = outcome.get("frozen")
    if isinstance(frozen, list):
        lines += ["", f"## Resolved packages ({len(frozen)})", "", "```"]
        lines += list(frozen) + ["```"]
    return "\n".join(lines) + "\n"


def _py_version(python: str) -> str:
    out = subprocess.run(
        [python, "-c", "import platform; print(platform.python_version())"],
        capture_output=True,
        text=True,
        check=False,
    )
    return out.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--wheel", type=Path, help="the wheel to install; default: newest in dist/")
    parser.add_argument("--python", default=sys.executable, help="interpreter for the new venv")
    parser.add_argument("--report", type=Path, help="also write the Markdown report here")
    parser.add_argument("--keep", action="store_true", help="keep the temporary directory")
    args = parser.parse_args()

    report = Report()
    outcome: dict[str, object] = {}
    failure: str | None = None
    wheel = args.wheel or None
    workdir = Path(tempfile.mkdtemp(prefix="visionset-public-install-"))
    try:
        wheel = (args.wheel or newest_wheel()).resolve()
        outcome = verify(wheel, workdir, args.python, report)
    except CheckFailed as error:
        failure = str(error)
    finally:
        text = render(wheel or Path("?"), args.python, report, outcome, failure)
        print("\n" + text)
        if args.report:
            args.report.write_text(text, encoding="utf-8")
        if args.keep:
            print(f"kept {workdir}")
        else:
            shutil.rmtree(workdir, ignore_errors=True)
    return 1 if failure else 0


if __name__ == "__main__":
    sys.exit(main())
