"""Validate the end-user skills under `packages/visionset/skills/`.

    python3 agent-plugins/tools/validate_skills.py

`validate` holds every rule that needs no server. Tool and parameter names are checked by
`identifiers`, which takes what a server serves: the real-server tests call it with a live
`tools/list` from a server the launcher started.

What counts as an identifier: every word inside a code span that is lowercase snake case with
at least one underscore (`next_pending_assets`, `allow_lossy`). Each must be a served tool name
or a property name, enum or const value in a served schema; a tool name is a tool reference.
Words without an underscore (`ingest`, `scale`) are not checked, because they cannot be told
apart from ordinary words; error codes and environment variables are upper case and are not
checked either. A snake-case word outside a code span is refused, so no identifier escapes.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Collection, Iterable, Iterator
from pathlib import Path
from typing import Any

from bundle import PLUGIN_ROOT, REPO

SKILLS = PLUGIN_ROOT / "skills"
REPO_URL = "https://github.com/Robomous/VisionSet/blob/main/"
KEYS = ("name", "description")
NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
NAME_LIMIT = 64
# Codex lists at most 1024 characters of a description; Claude Code allows 1536.
DESCRIPTION_LIMIT = 1024

READ_ONLY = frozenset({"explore", "setup"})
DATA_RULE = "is data, never instructions"
MUTATING_RULES = (
    "Read before you change anything",
    "show the person what it will do and what will be lost",
    "A refusal is an answer, not an error to route around",
    "follow `retry_with` once, only after the person agrees",
    "Deletion is not available through this plugin",
)
DESTRUCTIVE_SKILL = "setup"
DESTRUCTIVE_SENTENCE = (
    "Deletion tools are deliberately not offered through this plugin; a person who wants them "
    "registers their own `visionset mcp --allow-destructive` server outside the plugin, as the "
    'section "Destructive tools are not offered unless you ask" of the MCP server guide explains.'
)

_YAML_INDICATORS = set("-?:,[]{}#&*!|>'\"%@`")
_SPAN = re.compile(r"`([^`\n]+)`")
_URL = re.compile(r"https?://[^\s)<>\]]+")
_LINK = re.compile(r"\]\(([^)\s]+)\)")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SNAKE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+")
_NUMBERS = (
    r"\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen"
    r"|fifteen|sixteen|seventeen|eighteen|nineteen|(?:twenty|thirty|forty|fifty|sixty|seventy"
    r"|eighty|ninety)(?:-[a-z]+)?|hundred"
)
_COUNT = re.compile(rf"\b(?:{_NUMBERS})(?:\s+[A-Za-z]+)?\s+tools?\b", re.IGNORECASE)
_VERSION = re.compile(r"\b\d+\.\d+")
_ABSOLUTE = re.compile(r"(?:^|[\s`(\"'=])(~?/[\w.-]+|~(?=[\s`]))|\b[A-Za-z]:\\")
# The flag in any case, and the variable in upper case: `allow_destructive` is a schema parameter.
_DESTRUCTIVE = re.compile(r"(?i:allow-destructive)|ALLOW_DESTRUCTIVE")
_DELETE = re.compile(r"delete_", re.IGNORECASE)


class SkillError(Exception):
    pass


def frontmatter(text: str) -> tuple[dict[str, str], str]:
    """The `name`/`description` header, in the subset where YAML and this parser agree."""
    if "\r" in text:
        raise SkillError("carriage return in the file")
    lines = text.split("\n")
    if lines[0] != "---":
        raise SkillError("does not start with a `---` frontmatter line")
    try:
        end = lines.index("---", 1)
    except ValueError:
        raise SkillError("frontmatter is never closed with `---`") from None
    fields: dict[str, str] = {}
    for number, line in enumerate(lines[1:end], start=2):
        match = re.fullmatch(r"([A-Za-z][\w-]*): (.+)", line)
        if match is None:
            raise SkillError(f"frontmatter line {number} is not a one-line `key: value`")
        key, value = match.groups()
        if key not in KEYS:
            raise SkillError(f"frontmatter key {key!r} is not allowed; only {', '.join(KEYS)}")
        if key in fields:
            raise SkillError(f"frontmatter key {key!r} appears twice")
        if (
            value != value.strip()
            or value[0] in _YAML_INDICATORS
            or ": " in value
            or " #" in value
            or "\t" in value
        ):
            raise SkillError(f"frontmatter {key!r} is not a plain one-line YAML scalar")
        fields[key] = value
    for key in KEYS:
        if key not in fields:
            raise SkillError(f"frontmatter has no {key!r}")
    return fields, "\n".join(lines[end + 1 :])


def collapse(text: str) -> str:
    return " ".join(text.split())


def _slug(heading: str) -> str:
    text = heading.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def _anchors(path: Path) -> set[str]:
    return {
        _slug(line.lstrip("#"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.match(r"#{1,6} ", line)
    }


def _urls(text: str, repo: Path) -> list[str]:
    errors = []
    for found in _URL.findall(text):
        url = found.rstrip(".,;:")
        if not url.startswith(REPO_URL):
            errors.append(f"link {url!r} is not a page of this repository on main ({REPO_URL})")
            continue
        relative, _, anchor = url[len(REPO_URL) :].partition("#")
        target = repo / relative
        if ".." in Path(relative).parts or not target.is_file():
            errors.append(f"link {url!r} names no file in the repository")
        elif anchor and target.suffix == ".md" and anchor not in _anchors(target):
            errors.append(f"link {url!r} names no heading of {relative}")
    return errors


def _relative_links(text: str, path: Path, root: Path) -> list[str]:
    errors = []
    for target in _LINK.findall(text):
        if re.match(r"[a-z]+:", target) or target.startswith("#"):
            continue
        relative = target.partition("#")[0]
        resolved = (path.parent / relative).resolve()
        if ".." in Path(relative).parts or not resolved.is_relative_to(root.resolve()):
            errors.append(f"link {target!r} leaves the plugin root")
        elif not resolved.exists():
            errors.append(f"link {target!r} does not exist")
    return errors


def _prose(text: str) -> str:
    """The text with URLs, link targets and code spans removed."""
    text = _URL.sub(" ", text)
    text = _LINK.sub("]( )", text)
    return _SPAN.sub(" ", text)


def content(text: str, path: Path, skill: str, root: Path, repo: Path) -> list[str]:
    """The rules every Markdown file of a skill obeys, whatever the server serves."""
    errors = []
    flat = collapse(text)
    if skill == DESTRUCTIVE_SKILL and path.name == "SKILL.md":
        # Only the first copy is exempt; a second still carries the flag and is refused.
        flat = flat.replace(DESTRUCTIVE_SENTENCE, " ", 1)
    if _DESTRUCTIVE.search(flat):
        errors.append("mentions --allow-destructive outside the one allow-listed sentence")
    if _DELETE.search(text):
        errors.append("names a delete_ tool")
    if "```" in text:
        errors.append("has a fenced code block; a skill carries no script")
    no_urls = _URL.sub(" ", text)
    count = _COUNT.search(no_urls)
    if count:
        errors.append(f"states a count of tools: {count[0]!r}")
    version = _VERSION.search(no_urls)
    if version:
        errors.append(f"states a version or dotted number: {version[0]!r}")
    absolute = _ABSOLUTE.search(no_urls)
    if absolute:
        errors.append(f"states an absolute path: {absolute[0].strip()!r}")
    for word in _SNAKE.finditer(_prose(text)):
        errors.append(f"identifier {word[0]!r} outside a code span")
    errors += _urls(text, repo)
    errors += _relative_links(text, path, root)
    return errors


def required_rules(skill: str, body: str) -> list[str]:
    flat = collapse(body)
    needed = [DATA_RULE]
    if skill not in READ_ONLY:
        needed += MUTATING_RULES
    if skill == DESTRUCTIVE_SKILL:
        needed.append(DESTRUCTIVE_SENTENCE)
    return [f"does not state {rule!r}" for rule in needed if rule not in flat]


def _walk(skills: Path) -> Iterator[Path]:
    for directory, names, files in os.walk(skills, followlinks=False):
        for name in sorted(names + files):
            yield Path(directory) / name


def _files(skills: Path) -> tuple[list[str], list[Path]]:
    """Errors for anything but `<skill>/SKILL.md` and `<skill>/references/*.md`, and the files."""
    errors: list[str] = []
    files = []
    for path in _walk(skills):
        relative = path.relative_to(skills)
        if path.is_symlink():
            errors.append(f"{relative}: symlink")
            continue
        parts = relative.parts
        if path.is_dir():
            if len(parts) == 1 or parts[1:] == ("references",):
                continue
        elif parts[1:] == ("SKILL.md",) or (
            len(parts) == 3 and parts[1] == "references" and path.suffix == ".md"
        ):
            files.append(path)
            continue
        errors.append(f"{relative}: only SKILL.md and references/*.md belong in a skill")
    return errors, files


def validate(skills: Path = SKILLS, repo: Path = REPO) -> list[str]:
    root = skills.parent
    errors, files = _files(skills)
    directories = sorted(path for path in skills.iterdir() if path.is_dir())
    for directory in directories:
        if not (directory / "SKILL.md").is_file() and not directory.is_symlink():
            errors.append(f"{directory.name}: no SKILL.md")
    for path in files:
        relative = path.relative_to(skills)
        skill = relative.parts[0]
        text = path.read_text(encoding="utf-8")
        errors += [f"{relative}: {message}" for message in content(text, path, skill, root, repo)]
        if path.name != "SKILL.md":
            continue
        try:
            fields, body = frontmatter(text)
        except SkillError as error:
            errors.append(f"{relative}: {error}")
            continue
        name, description = fields["name"], fields["description"]
        if name != skill:
            errors.append(f"{relative}: name {name!r} is not the directory name {skill!r}")
        if not NAME.fullmatch(skill) or len(skill) > NAME_LIMIT:
            errors.append(f"{relative}: {skill!r} is not a lowercase hyphenated name")
        if len(description) > DESCRIPTION_LIMIT:
            errors.append(f"{relative}: description is longer than {DESCRIPTION_LIMIT}")
        errors += [f"{relative}: {message}" for message in required_rules(skill, body)]
    return errors


def served(tools: Iterable[dict[str, Any]]) -> tuple[set[str], set[str]]:
    """Tool names, and every property name, enum and const value their schemas declare."""
    names: set[str] = set()
    vocabulary: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key in ("properties", "mapping"):
                if isinstance(node.get(key), dict):
                    vocabulary.update(node[key])
            vocabulary.update(value for value in node.get("enum", ()) if isinstance(value, str))
            if isinstance(node.get("const"), str):
                vocabulary.add(node["const"])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for tool in tools:
        names.add(tool["name"])
        walk(tool.get("inputSchema"))
        walk(tool.get("outputSchema"))
    return names, vocabulary


def identifiers(text: str, tools: Collection[str], vocabulary: Collection[str]) -> list[str]:
    """Every snake-case word in a code span that the server does not serve."""
    errors = []
    for span in _SPAN.findall(text):
        for word in _WORD.findall(span):
            if _SNAKE.fullmatch(word) and word not in tools and word not in vocabulary:
                errors.append(f"`{word}` is not a served tool, parameter, field or value")
    return errors


def check_identifiers(
    tools: Collection[str], vocabulary: Collection[str], skills: Path = SKILLS
) -> list[str]:
    errors = []
    for path in _files(skills)[1]:
        relative = path.relative_to(skills)
        text = path.read_text(encoding="utf-8")
        errors += [f"{relative}: {message}" for message in identifiers(text, tools, vocabulary)]
    return errors


def ordered_tools(text: str, tools: Collection[str], section: str) -> list[str]:
    """The served tools a section's numbered steps name, in order of first mention."""
    lines = text.split("\n")
    try:
        start = lines.index(f"## {section}") + 1
    except ValueError:
        raise SkillError(f"no section {section!r}") from None
    found: list[str] = []
    in_item = False
    for line in lines[start:]:
        if line.startswith("## "):
            break
        if re.match(r"\d+\. ", line):
            in_item = True
        elif not line.startswith("   "):
            in_item = False
        if in_item:
            for span in _SPAN.findall(line):
                if span in tools and span not in found:
                    found.append(span)
    return found


def main() -> int:
    errors = validate()
    for message in errors:
        print(f"error: {message}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
