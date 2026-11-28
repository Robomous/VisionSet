"""The VisionSet agent-plugin bundle: `metadata.json` plus `VERSION`, rendered for each client.

Everything a client reads from the plugin root is produced by `render`. The generated files
are committed so a repository install needs no build step, and `render_manifests.py --check`
holds the committed bytes to what this module produces.
"""

from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
METADATA = REPO / "agent-plugins" / "metadata.json"
PLUGIN_ROOT = REPO / "agent-plugins" / "packages" / "visionset"
VERSION_FILE = REPO / "VERSION"

# The runtime's own timeouts bound the Codex startup timeout below.
if str(PLUGIN_ROOT / "runtime") not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT / "runtime"))
from bootstrap import INSTALL_TIMEOUT, VALIDATION_TIMEOUT  # noqa: E402
from discover import PROBE_TIMEOUT  # noqa: E402

CLAUDE_MANIFEST = ".claude-plugin/plugin.json"
CODEX_MANIFEST = ".codex-plugin/plugin.json"
CLAUDE_MCP = ".mcp.json"
CODEX_MCP = "codex.mcp.json"
RUNTIME_BUNDLE = "runtime/bundle.json"
GENERATED = (CLAUDE_MANIFEST, CODEX_MANIFEST, CLAUDE_MCP, CODEX_MCP, RUNTIME_BUNDLE)

DISTRIBUTION = "visionset"
CONSOLE_SCRIPT = "visionset"
REQUIRES_PYTHON = ">=3.11"
INTERPRETER = "python3"
# Isolated mode: no PYTHONPATH, PYTHONSTARTUP or user site reaches the launcher before it runs.
INTERPRETER_FLAGS = ("-I",)
LAUNCHER = "runtime/launch.py"
# Codex hands a server only HOME, LANG, LOGNAME, PATH, SHELL, TERM and USER, plus what the
# declaration names. These are the variables the launcher, discovery and bootstrap read: the
# workspace, the plugin's own switches, proxies, and the pip settings bootstrap passes through.
CODEX_ENV_VARS = (
    "VISIONSET_WORKSPACE",
    "VISIONSET_PLUGIN_EXECUTABLE",
    "VISIONSET_PLUGIN_DATA",
    "VISIONSET_PLUGIN_NO_BOOTSTRAP",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "no_proxy",
    "PIP_INDEX_URL",
    "PIP_EXTRA_INDEX_URL",
    "PIP_FIND_LINKS",
    "PIP_NO_INDEX",
    "PIP_TRUSTED_HOST",
    "PIP_CERT",
    "PIP_CLIENT_CERT",
    "PIP_PROXY",
    "PIP_RETRIES",
    "PIP_TIMEOUT",
    "PIP_CONFIG_FILE",
    "PIP_KEYRING_PROVIDER",
    "PIP_CACHE_DIR",
    "PIP_NO_CACHE_DIR",
    "PIP_DEFAULT_TIMEOUT",
    "PIP_USE_FEATURE",
)

# The compatibility range is a PEP 440 specifier rendered from VERSION. While the project is
# 0.0.x it is exactly the current version; widening it is a change to the architecture
# decision, not to metadata.json alone.
VERSION_PLACEHOLDER = "{VERSION}"
COMPATIBILITY_TEMPLATES = ("==" + VERSION_PLACEHOLDER,)

# The same mapping `scripts/sync_versions.mjs` applies to the frontend packages, so the
# plugin and the npm packages carry one spelling of a release.
_PEP440 = re.compile(r"^(\d+\.\d+\.\d+)(?:\.?(dev|a|b|rc)(\d+))?$")
_PRERELEASE = {"a": "alpha", "b": "beta", "rc": "rc", "dev": "dev"}

_FIELDS = ("name", "description", "license", "repository", "publisher", "compatibility")


def codex_startup_timeout() -> int:
    """How long Codex waits for a first start, from the bounds of every phase of one.

    Codex kills a server that misses it with no signal the launcher can catch, which would
    orphan a running pip, so it must outlast an uncontended cold start: discovery's two probes,
    the interpreter probe, the install deadline (venv and pip, with its retry), `pip --version`
    and `pip config list`, the two validation probes, then the launcher's check of the new
    runtime and its re-check. Rounded up to whole five-minute steps. Waiting on another
    start's lock is not covered. Claude Code has no such key; its users set MCP_TIMEOUT.
    """
    phases = (
        2 * PROBE_TIMEOUT
        + PROBE_TIMEOUT
        + INSTALL_TIMEOUT
        + 2 * PROBE_TIMEOUT
        + 2 * VALIDATION_TIMEOUT
        + 4 * PROBE_TIMEOUT
    )
    step = 300
    return int(math.ceil(phases / step) * step)


class BundleError(ValueError):
    pass


@dataclass(frozen=True)
class Metadata:
    name: str
    description: str
    license: str
    repository: str
    publisher: str
    compatibility: str


def plugin_version(pep440: str) -> str:
    match = _PEP440.match(pep440)
    if match is None:
        raise BundleError(
            f"VERSION {pep440!r} is not X.Y.Z, X.Y.Z.devN, X.Y.ZaN, X.Y.ZbN or X.Y.ZrcN"
        )
    base, tag, number = match.groups()
    return base if tag is None else f"{base}-{_PRERELEASE[tag]}.{number}"


def read_version(path: Path = VERSION_FILE) -> str:
    return path.read_text(encoding="utf-8").strip()


def parse_metadata(data: Any) -> Metadata:
    if not isinstance(data, dict):
        raise BundleError("metadata.json: expected an object")
    extra = set(data) - set(_FIELDS)
    if extra:
        raise BundleError(f"metadata.json: unknown key(s) {sorted(extra)}")
    for key in _FIELDS:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise BundleError(f"metadata.json: {key} must be a non-empty string")
    if data["compatibility"] not in COMPATIBILITY_TEMPLATES:
        raise BundleError(
            f"metadata.json: compatibility must be one of {list(COMPATIBILITY_TEMPLATES)}"
        )
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", data["name"]):
        raise BundleError("metadata.json: name must be kebab-case")
    return Metadata(**{key: data[key] for key in _FIELDS})


def load_metadata(path: Path = METADATA) -> Metadata:
    return parse_metadata(json.loads(path.read_text(encoding="utf-8")))


def compatibility_range(metadata: Metadata, pep440: str) -> str:
    return metadata.compatibility.replace(VERSION_PLACEHOLDER, pep440)


def _dump(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def render(metadata: Metadata, pep440: str) -> dict[str, str]:
    """Every generated file, keyed by its path relative to the plugin root."""
    manifest = {
        "name": metadata.name,
        "version": plugin_version(pep440),
        "description": metadata.description,
        "author": {"name": metadata.publisher},
        "homepage": metadata.repository,
        "repository": metadata.repository,
        "license": metadata.license,
    }
    codex = dict(manifest, skills="./skills/", mcpServers=f"./{CODEX_MCP}")
    # Claude Code substitutes ${CLAUDE_PLUGIN_ROOT} in args and starts the server in the
    # project directory. Codex substitutes nothing and resolves `cwd` against its cached
    # copy of the plugin root, so its launcher path is relative to that.
    claude_server = {
        "command": INTERPRETER,
        "args": [*INTERPRETER_FLAGS, f"${{CLAUDE_PLUGIN_ROOT}}/{LAUNCHER}"],
    }
    codex_server = {
        "command": INTERPRETER,
        "args": [*INTERPRETER_FLAGS, f"./{LAUNCHER}"],
        "cwd": ".",
        "env_vars": list(CODEX_ENV_VARS),
        "startup_timeout_sec": codex_startup_timeout(),
    }
    runtime = {
        "distribution": DISTRIBUTION,
        "console_script": CONSOLE_SCRIPT,
        "version": pep440,
        "compatibility": compatibility_range(metadata, pep440),
        "requires_python": REQUIRES_PYTHON,
    }
    return {
        CLAUDE_MANIFEST: _dump(manifest),
        CODEX_MANIFEST: _dump(codex),
        CLAUDE_MCP: _dump({"mcpServers": {metadata.name: claude_server}}),
        CODEX_MCP: _dump({"mcpServers": {metadata.name: codex_server}}),
        RUNTIME_BUNDLE: _dump(runtime),
    }


def stale(root: Path, files: dict[str, str]) -> list[str]:
    """Generated paths whose committed bytes differ from `files`, are missing, or are orphans."""
    out = []
    for relative, text in files.items():
        target = root / relative
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            out.append(relative)
    for relative in GENERATED:
        if relative not in files and (root / relative).exists():
            out.append(relative)
    return sorted(out)
