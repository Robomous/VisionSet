"""Documentation snippets, checked against the code they describe.

Every fenced block in ``README.md`` and the tracked ``docs/content`` pages is
extracted. Python blocks must parse and every ``visionset`` import must resolve;
JSON blocks must parse; every ``visionset ...`` shell command must name a real
subcommand and real options in the Typer tree. Nothing is executed.

A block that is wrong on purpose goes in ``NOT_VALID``; one that is wrong
against the code goes in ``KNOWN_DRIFT``. Both are keyed by ``(file, language,
ordinal)`` and a stale entry is itself a failure.
"""

from __future__ import annotations

import ast
import importlib
import json
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import typer.main
from tests.docs._fences import REPO, Fence, UnterminatedFence, all_fences, extract_fences

from visionset.cli.main import app

Key = tuple[str, str, int]

PYTHON = {"python", "py"}
JSON = {"json"}
SHELL = {"bash", "sh", "shell", "console", "zsh"}

IGNORED_INFO = {"", "mermaid", "text", "http", "ts", "tsx", "toml", "yaml", "powershell"}
"""Info strings no check reads. A new one fails the roster test, forcing a decision."""

NOT_VALID: dict[Key, str] = {
    (
        "docs/content/annotations.md",
        "json",
        1,
    ): "shape sketch with bare height and width identifiers",
    ("docs/content/api.md", "json", 4): "two example bodies in one block",
    ("docs/content/inference.md", "json", 1): "elided with an ellipsis",
    ("docs/content/inference.md", "json", 5): "elided point lists",
    ("docs/content/preprocessing.md", "json", 2): "elided steps and hashes",
}
"""Fences that are fragments or templates on purpose."""

KNOWN_DRIFT: dict[Key, str] = {}
"""Fences that disagree with the code. Each is a finding, not an exemption."""

SKIPPED_TOOLS = {
    "pytest": "test runner, not part of the CLI tree",
    "mypy": "type checker",
    "lint-imports": "import-linter",
    "ruff": "linter",
    "pip": "installer",
    "uv": "installer",
    "pnpm": "frontend tooling",
    "npm": "frontend tooling",
    "node": "frontend tooling",
    "docker": "container tooling",
    "yolo": "the Ultralytics trainer, a consumer of an export",
    "git": "version control",
    "cd": "shell builtin",
    "export": "shell builtin",
    "curl": "HTTP client; the endpoints are pinned by the REST tests",
    "mkdir": "coreutils",
    "echo": "coreutils",
    "cat": "coreutils",
    "ls": "coreutils",
    "rm": "coreutils",
    "cp": "coreutils",
    "mv": "coreutils",
    "grep": "coreutils",
    "printf": "coreutils",
    "tail": "coreutils",
    "awk": "coreutils",
    "date": "coreutils",
    "sha256sum": "coreutils",
    "id": "coreutils",
    "read": "shell builtin",
    "jq": "JSON filter on a visionset command's output",
    "gh": "GitHub CLI",
    "gemini": "third-party agent client the release verification installs into",
    "mlflow": "third-party server the tracking page configures",
    "hf": "Hugging Face Hub CLI that fills the cache local inference reads",
    "python": "interpreter; a script argument is checked for existence",
    "python3": "interpreter; a script argument is checked for existence",
    "bash": "interpreter; a script argument is checked for existence",
}
"""Commands that are not `visionset`. Anything else at a command position fails."""

_REDIRECT_TARGET = "\0redirect"
_PLACEHOLDER = re.compile(r"<[A-Za-z][\w .:/-]*>")
_OPERATOR = re.compile(r"^[;&|()<>]+$")
_ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
_PROMPT = re.compile(r"^\s*\$ ")
_NUMBER = re.compile(r"^-\d")

_ROOT = typer.main.get_command(app)


def _per_key(fences: list[Fence], langs: set[str]) -> dict[Key, Fence]:
    return {(f.file, f.lang, f.ordinal): f for f in fences if f.lang in langs}


ALL = all_fences()
PYTHON_FENCES = _per_key(ALL, PYTHON)
JSON_FENCES = _per_key(ALL, JSON)
SHELL_FENCES = _per_key(ALL, SHELL)


def _label(key: Key) -> str:
    return f"{key[0]}#{key[1]}{key[2]}"


def check_python(fence: Fence) -> str | None:
    try:
        tree = ast.parse(fence.body)
    except SyntaxError as exc:
        return f"does not parse: {exc.msg} (block line {exc.lineno})"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [(a.name, ()) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules = [(node.module, tuple(a.name for a in node.names))]
        else:
            continue
        for module, names in modules:
            if module.split(".")[0] != "visionset":
                continue
            try:
                loaded = importlib.import_module(module)
            except ImportError as exc:
                return f"cannot import {module}: {exc}"
            for name in names:
                if name == "*" or hasattr(loaded, name):
                    continue
                try:
                    importlib.import_module(f"{module}.{name}")
                except ImportError:
                    return f"{module} has no {name!r}"
    return None


def check_json(fence: Fence) -> str | None:
    try:
        json.loads(fence.body)
    except json.JSONDecodeError as exc:
        return f"does not parse: {exc}"
    return None


def _options(command: Any) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for param in command.params:
        for name in [*param.opts, *param.secondary_opts]:
            if name.startswith("-"):
                found[name] = param
    for name in command.context_settings.get("help_option_names", ["--help"]):
        found.setdefault(name, None)
    return found


def _takes_values(param: Any) -> int:
    if param is None or param.is_flag or param.count:
        return 0
    return max(param.nargs, 1)


def check_command(tokens: list[str]) -> str | None:
    """Resolve ``tokens`` (after ``visionset``) against the Typer command tree."""
    command: Any = _ROOT
    path = ["visionset"]
    pending = 0
    only_positionals = False
    for token in tokens:
        if pending:
            pending -= 1
            continue
        if not only_positionals and token == "--":
            only_positionals = True
            continue
        if (
            not only_positionals
            and token.startswith("-")
            and token != "-"
            and not _NUMBER.match(token)
        ):
            options = _options(command)
            name, has_value = (token.split("=", 1)[0], "=" in token)
            if name.startswith("--") or len(name) == 2:
                known = name in options
                param = options.get(name)
            else:
                known = all(f"-{c}" in options for c in name[1:])
                param = options.get(name[:2])
                if known and _takes_values(param) == 0:
                    has_value = True
            if not known:
                return f"`{' '.join(path)}` has no option {name}"
            if not has_value:
                pending = _takes_values(param)
            continue
        if hasattr(command, "commands"):
            sub = command.commands.get(token)
            if sub is None:
                return f"`{' '.join(path)}` has no subcommand {token!r}"
            command, path = sub, [*path, token]
    return None


def _segments(line: str) -> list[list[str]]:
    line = _PLACEHOLDER.sub("PLACEHOLDER", _PROMPT.sub("", line))
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = "#"
    try:
        tokens = list(lexer)
    except ValueError:
        return []
    segments: list[list[str]] = [[]]
    for token in tokens:
        if _OPERATOR.match(token):
            segments.append([])
            if "<" in token or ">" in token:
                segments[-1].append(_REDIRECT_TARGET)
        else:
            segments[-1].append(token)
    return [s for s in segments if s and s[0] != _REDIRECT_TARGET]


def _logical_lines(body: str) -> list[str]:
    lines = re.sub(r"\\\n\s*", " ", body).split("\n")
    if any(_PROMPT.match(line) for line in lines):
        return [line for line in lines if _PROMPT.match(line)]
    return lines


def check_shell(fence: Fence) -> list[str]:
    errors: list[str] = []
    for line in _logical_lines(fence.body):
        for segment in _segments(line):
            while segment and _ASSIGNMENT.match(segment[0]):
                segment = segment[1:]
            if segment and segment[0].endswith("$"):
                segment = segment[1:]
            if segment[:1] == ["uv"] and segment[1:2] == ["run"]:
                segment = [t for t in segment[2:] if t != "--no-sync"]
            if segment and segment[0].endswith("/bin/visionset"):
                segment[0] = "visionset"
            if not segment:
                continue
            tool, rest = segment[0], segment[1:]
            if tool == "visionset":
                problem = check_command(rest)
                if problem:
                    errors.append(f"{line.strip()!r}: {problem}")
            elif tool in {"python", "python3", "bash"} and rest and not rest[0].startswith("-"):
                if not (REPO / rest[0]).is_file():
                    errors.append(f"{line.strip()!r}: {rest[0]} does not exist")
            elif tool.startswith("./"):
                continue
            elif tool not in SKIPPED_TOOLS and not _ASSIGNMENT.match(tool):
                errors.append(f"{line.strip()!r}: unclassified command {tool!r}")
    return errors


def _failure(fence: Fence) -> str | None:
    if fence.lang in PYTHON:
        return check_python(fence)
    if fence.lang in JSON:
        return check_json(fence)
    return "; ".join(check_shell(fence)) or None


def _key(fence: Fence) -> Key:
    return (fence.file, fence.lang, fence.ordinal)


def _checked(fences: dict[Key, Fence]) -> list[Fence]:
    return list(fences.values())


def _ids(fences: dict[Key, Fence]) -> list[str]:
    return [_label(k) for k in fences]


def _assert_clean(fence: Fence) -> None:
    exempt = {**NOT_VALID, **KNOWN_DRIFT}
    if _key(fence) in exempt:
        pytest.skip(exempt[_key(fence)])
    problem = _failure(fence)
    assert problem is None, f"{fence.where}: {problem}"


@pytest.mark.parametrize("fence", _checked(PYTHON_FENCES), ids=_ids(PYTHON_FENCES))
def test_python_fence_parses_and_imports_resolve(fence: Fence) -> None:
    _assert_clean(fence)


@pytest.mark.parametrize("fence", _checked(JSON_FENCES), ids=_ids(JSON_FENCES))
def test_json_fence_parses(fence: Fence) -> None:
    _assert_clean(fence)


@pytest.mark.parametrize("fence", _checked(SHELL_FENCES), ids=_ids(SHELL_FENCES))
def test_shell_fence_commands_resolve_against_the_cli(fence: Fence) -> None:
    _assert_clean(fence)


def test_exemptions_are_not_stale() -> None:
    every = {**PYTHON_FENCES, **JSON_FENCES, **SHELL_FENCES}
    stale = []
    for table in (NOT_VALID, KNOWN_DRIFT):
        for key, reason in table.items():
            fence = every.get(key)
            assert reason.strip(), f"{_label(key)} has no reason"
            if fence is None:
                stale.append(f"{_label(key)}: no such fence")
            elif _failure(fence) is None:
                stale.append(f"{_label(key)}: now passes, remove the entry")
    assert not stale, stale
    assert not NOT_VALID.keys() & KNOWN_DRIFT.keys()


def test_ignored_info_strings_are_exactly_the_known_set() -> None:
    checked = PYTHON | JSON | SHELL
    seen = {f.info for f in ALL if f.lang not in checked}
    assert seen == IGNORED_INFO, (
        f"unknown: {sorted(seen - IGNORED_INFO)}, no longer used: {sorted(IGNORED_INFO - seen)}"
    )


def test_checked_info_strings_are_plain_languages() -> None:
    checked = PYTHON | JSON | SHELL
    odd = {f.info for f in ALL if f.lang in checked and f.info != f.lang}
    assert not odd, f"info strings with extra attributes need a decision: {sorted(odd)}"


def test_extraction_finds_the_documentation() -> None:
    assert len(PYTHON_FENCES) >= 40
    assert len(SHELL_FENCES) >= 60
    assert len(JSON_FENCES) >= 20
    assert any(f.file == "README.md" for f in ALL)
    tutorial = [f for f in SHELL_FENCES.values() if f.file == "docs/content/tutorial.md"]
    assert any("visionset batch approve" in f.body for f in tutorial)


def test_commands_are_actually_checked() -> None:
    assert check_command(["batch", "approve", "B", "--jobs-of", "100", "--start"]) is None
    assert check_command(["batch", "nonesuch"]) is not None
    assert check_command(["batch", "approve", "--no-such-flag"]) is not None
    assert check_command(["--version"]) is None


def test_python_and_json_checks_bite() -> None:
    def fence(lang: str, body: str) -> Fence:
        return Fence("x.md", 1, lang, body, 1)

    assert check_python(fence("python", "from visionset.kernel import NoSuchThing")) is not None
    assert check_python(fence("python", "import visionset.nonesuch")) is not None
    assert check_python(fence("python", "def (")) is not None
    assert check_python(fence("python", "import visionset\nfrom visionset.cli import main")) is None
    assert check_json(fence("json", "{ ... }")) is not None
    assert check_json(fence("json", "{}")) is None


def test_shell_check_bites_and_reads_prompts_and_redirects() -> None:
    def errors(body: str) -> list[str]:
        return check_shell(Fence("x.md", 1, "bash", body, 1))

    assert errors("visionset batch approve B --jobs-of 3") == []
    assert errors("visionset batch approve B --nope")
    assert errors("visionset nonesuch")
    assert errors("frobnicate --now")
    assert errors("echo hi > out.txt") == []
    assert errors("$ visionset batch list\nBATCH  STATE\nb1  open") == []
    assert errors("visionset batch approve B \\\n  --nope")


def test_every_documented_command_is_counted() -> None:
    resolved = sum(
        1
        for f in SHELL_FENCES.values()
        for line in _logical_lines(f.body)
        for seg in _segments(line)
        if seg[0] == "visionset" or seg[:3] == ["uv", "run", "visionset"]
    )
    assert resolved >= 100


class TestExtractor:
    def test_plain_and_tilde_and_longer_fences(self) -> None:
        text = "\n".join(
            [
                "intro",
                "```python",
                "a = 1",
                "```",
                "~~~json",
                "{}",
                "~~~",
                "````md",
                "```bash",
                "nested",
                "```",
                "````",
            ]
        )
        found = extract_fences(text, "x.md")
        assert [(f.lang, f.line, f.body) for f in found] == [
            ("python", 2, "a = 1"),
            ("json", 5, "{}"),
            ("md", 8, "```bash\nnested\n```"),
        ]

    def test_indented_opener_strips_its_indent(self) -> None:
        found = extract_fences("1. step\n\n   ```bash\n   visionset init x\n   ```\n", "x.md")
        assert [f.body for f in found] == ["visionset init x"]

    def test_four_space_indent_is_code_not_a_fence(self) -> None:
        assert extract_fences("    ```bash\n    x\n    ```\n") == []

    def test_unterminated_fence_fails(self) -> None:
        with pytest.raises(UnterminatedFence):
            extract_fences("```python\nx = 1\n")

    def test_shorter_closer_does_not_close_a_longer_fence(self) -> None:
        with pytest.raises(UnterminatedFence):
            extract_fences("````\n```\n")

    def test_ordinals_count_per_language(self) -> None:
        found = extract_fences("```python\na\n```\n```bash\nb\n```\n```python\nc\n```\n")
        assert [(f.lang, f.ordinal) for f in found] == [("python", 1), ("bash", 1), ("python", 2)]

    def test_untagged_fence_has_empty_language(self) -> None:
        assert [f.lang for f in extract_fences("```\nx\n```\n")] == [""]


def test_repo_root_is_the_checkout() -> None:
    assert (REPO / "README.md").is_file() and Path(__file__).is_relative_to(REPO)
