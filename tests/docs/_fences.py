# usage: from tests.docs._fences import Fence, extract_fences, tracked_markdown
"""Fenced code blocks out of Markdown: file, line, info string, body."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

_OPENER = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")


class UnterminatedFence(AssertionError):
    pass


@dataclass(frozen=True)
class Fence:
    file: str
    line: int
    """One-based line of the opening fence."""
    info: str
    body: str
    ordinal: int
    """Position among the fences of the same file and language, from 1."""

    @property
    def lang(self) -> str:
        return self.info.split()[0].lower() if self.info.split() else ""

    @property
    def where(self) -> str:
        return f"{self.file}:{self.line}"


def extract_fences(text: str, file: str = "<memory>") -> list[Fence]:
    fences: list[Fence] = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        opener = _OPENER.match(lines[i])
        if opener is None or (opener[2][0] == "`" and "`" in opener[3]):
            i += 1
            continue
        indent, marker, info = len(opener[1]), opener[2], opener[3].strip()
        closer = re.compile(rf"^ {{0,3}}{re.escape(marker[0])}{{{len(marker)},}}\s*$")
        start, body = i + 1, []
        i += 1
        while i < len(lines) and not closer.match(lines[i]):
            body.append(re.sub(rf"^ {{0,{indent}}}", "", lines[i]))
            i += 1
        if i >= len(lines):
            raise UnterminatedFence(f"{file}:{start} opens a fence that never closes")
        lang = info.split()[0].lower() if info.split() else ""
        ordinal = 1 + sum(1 for f in fences if f.lang == lang)
        fences.append(Fence(file, start, info, "\n".join(body), ordinal))
        i += 1
    return fences


def tracked_markdown() -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files", "README.md", "docs/content/**/*.md", "docs/content/*.md"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    return sorted(set(listed))


def all_fences() -> list[Fence]:
    found: list[Fence] = []
    for rel in tracked_markdown():
        found.extend(extract_fences((REPO / rel).read_text(encoding="utf-8"), rel))
    return found
