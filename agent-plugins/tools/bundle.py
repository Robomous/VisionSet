"""The VisionSet agent-plugin bundle: `metadata.json` plus `VERSION`, rendered for each client.

Everything a client reads from the plugin root is produced by `render`. The generated files
are committed so a repository install needs no build step, and `render_manifests.py --check`
holds the committed bytes to what this module produces.
"""

from __future__ import annotations

import json
import posixpath
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
METADATA = REPO / "agent-plugins" / "metadata.json"
PLUGIN_ROOT = REPO / "agent-plugins" / "packages" / "visionset"
VERSION_FILE = REPO / "VERSION"

# The launcher owns the start deadline the Codex startup timeout is derived from.
if str(PLUGIN_ROOT / "runtime") not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT / "runtime"))
from launcher import host_startup_timeout  # noqa: E402

CLAUDE_MANIFEST = ".claude-plugin/plugin.json"
CODEX_MANIFEST = ".codex-plugin/plugin.json"
CLAUDE_MCP = ".mcp.json"
CODEX_MCP = "codex.mcp.json"
GEMINI_MANIFEST = "gemini-extension.json"
RUNTIME_BUNDLE = "runtime/bundle.json"
# The reporting policy ships with the plugin, so a client that copied only the plugin root
# still carries it. Its source of truth is the documentation page; this is a projection.
REPORTING_POLICY = "reporting/policy.md"
REPORTING_POLICY_SOURCE = "docs/content/reporting.md"
MANIFESTS = (
    CLAUDE_MANIFEST,
    CODEX_MANIFEST,
    CLAUDE_MCP,
    CODEX_MCP,
    GEMINI_MANIFEST,
    RUNTIME_BUNDLE,
)
GENERATED = (*MANIFESTS, REPORTING_POLICY)

# Repository marketplaces sit at the repository root, where `claude plugin marketplace add` and
# `codex plugin marketplace add` look when given this repository.
CLAUDE_MARKETPLACE = ".claude-plugin/marketplace.json"
CODEX_MARKETPLACE = ".agents/plugins/marketplace.json"
MARKETPLACES = (CLAUDE_MARKETPLACE, CODEX_MARKETPLACE)
# The MCP server serves the same reporting policy as a resource, for a client without the plugin.
# It ships in the Python distribution, so its copy lives in the package.
MCP_REPORTING_POLICY = "src/visionset/mcp/reporting.md"
REPOSITORY_FILES = (*MARKETPLACES, MCP_REPORTING_POLICY)
MARKETPLACE_NAME = "visionset"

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
# Listing fields Claude Code reads only for an Anthropic-directory listing; each must be https.
_URL_FIELDS = ("support_url", "documentation_url", "privacy_policy_url")
_OPTIONAL = (*_URL_FIELDS, "keywords", "network_hosts")
ICON = "./assets/icon.png"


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
    support_url: str
    documentation_url: str
    privacy_policy_url: str
    keywords: tuple[str, ...]
    network_hosts: tuple[str, ...]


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
    extra = set(data) - set(_FIELDS) - set(_OPTIONAL)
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
    for key in _URL_FIELDS:
        value = data.get(key)
        if not isinstance(value, str) or not value.startswith("https://"):
            raise BundleError(f"metadata.json: {key} must be an https URL")
    lists: dict[str, tuple[str, ...]] = {}
    for key in ("keywords", "network_hosts"):
        items = data.get(key)
        if (
            not isinstance(items, list)
            or not items
            or not all(isinstance(item, str) and item.strip() for item in items)
        ):
            raise BundleError(f"metadata.json: {key} must be a non-empty list of strings")
        lists[key] = tuple(items)
    return Metadata(
        **{key: data[key] for key in (*_FIELDS, *_URL_FIELDS)},
        keywords=lists["keywords"],
        network_hosts=lists["network_hosts"],
    )


def load_metadata(path: Path = METADATA) -> Metadata:
    return parse_metadata(json.loads(path.read_text(encoding="utf-8")))


def compatibility_range(metadata: Metadata, pep440: str) -> str:
    return metadata.compatibility.replace(VERSION_PLACEHOLDER, pep440)


def _dump(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


_LINK = re.compile(r"\]\(([^)\s]+)\)")


def project_policy(text: str, source: str, repository: str) -> str:
    """`text`, from the repository file `source`, with every relative link made absolute.

    A client copies the plugin into its own cache, where no repository exists, so a relative
    link would dangle; the absolute one names the file on `main`. An in-page anchor is kept,
    because the projection keeps every heading.
    """

    def absolute(match: re.Match[str]) -> str:
        target = match.group(1)
        if target.startswith(("https://", "http://", "#", "mailto:")):
            return match.group(0)
        path, _, anchor = target.partition("#")
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
        if resolved.startswith("../") or resolved == ".." or posixpath.isabs(resolved):
            raise BundleError(f"{source}: link {target!r} leaves the repository")
        return f"]({repository}/blob/main/{resolved}{'#' + anchor if anchor else ''})"

    header = (
        f"<!-- Generated from {source}. Edit that page and render again, never this copy. -->\n\n"
    )
    return header + _LINK.sub(absolute, text)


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
    codex = dict(
        manifest,
        keywords=list(metadata.keywords),
        skills="./skills/",
        mcpServers=f"./{CODEX_MCP}",
    )
    manifest = dict(
        manifest,
        keywords=list(metadata.keywords),
        documentationUrl=metadata.documentation_url,
        supportUrl=metadata.support_url,
        privacyPolicyUrl=metadata.privacy_policy_url,
        icon=ICON,
        network={"hosts": list(metadata.network_hosts)},
    )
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
        "startup_timeout_sec": host_startup_timeout(),
    }
    # Gemini CLI expands ${extensionPath} and ${/} in `args`, and starts the server in the
    # user's directory, so the launcher sees the same cwd a Claude Code start does.
    gemini = {
        "name": metadata.name,
        "version": plugin_version(pep440),
        "description": metadata.description,
        "mcpServers": {
            metadata.name: {
                "command": INTERPRETER,
                "args": [
                    *INTERPRETER_FLAGS,
                    "${extensionPath}${/}" + LAUNCHER.replace("/", "${/}"),
                ],
            }
        },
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
        GEMINI_MANIFEST: _dump(gemini),
        RUNTIME_BUNDLE: _dump(runtime),
        REPORTING_POLICY: reporting_policy(metadata),
    }


def reporting_policy(metadata: Metadata) -> str:
    source = (REPO / REPORTING_POLICY_SOURCE).read_text(encoding="utf-8")
    return project_policy(source, REPORTING_POLICY_SOURCE, metadata.repository)


def render_marketplaces(metadata: Metadata, pep440: str) -> dict[str, str]:
    """The repository marketplace files, keyed by their path relative to the repository root."""
    source = "./" + PLUGIN_ROOT.relative_to(REPO).as_posix()
    claude = {
        "name": MARKETPLACE_NAME,
        "owner": {"name": metadata.publisher},
        "metadata": {"description": metadata.description},
        "plugins": [
            {
                "name": metadata.name,
                "source": source,
                "description": metadata.description,
                "version": plugin_version(pep440),
                "license": metadata.license,
                "homepage": metadata.repository,
            }
        ],
    }
    codex = {
        "name": MARKETPLACE_NAME,
        "interface": {"displayName": "VisionSet"},
        "plugins": [
            {
                "name": metadata.name,
                "source": {"source": "local", "path": source},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": "Developer Tools",
            }
        ],
    }
    return {CLAUDE_MARKETPLACE: _dump(claude), CODEX_MARKETPLACE: _dump(codex)}


def render_repository_files(metadata: Metadata, pep440: str) -> dict[str, str]:
    """Generated files outside the plugin root, keyed by their path relative to the repository."""
    return {
        **render_marketplaces(metadata, pep440),
        MCP_REPORTING_POLICY: reporting_policy(metadata),
    }


def stale(root: Path, files: dict[str, str], generated: tuple[str, ...] = GENERATED) -> list[str]:
    """Generated paths whose committed bytes differ from `files`, are missing, or are orphans."""
    out = []
    for relative, text in files.items():
        target = root / relative
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            out.append(relative)
    for relative in generated:
        if relative not in files and (root / relative).exists():
            out.append(relative)
    return sorted(out)
