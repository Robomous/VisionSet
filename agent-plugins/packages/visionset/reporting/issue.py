"""Prepare, check and submit a VisionSet issue through the person's own GitHub CLI session.

python3 -I <plugin root>/reporting/issue.py status
python3 -I <plugin root>/reporting/issue.py search --terms "<generic words>"
python3 -I <plugin root>/reporting/issue.py prepare --title="<title>" --body-file <draft>
python3 -I <plugin root>/reporting/issue.py submit --title="<title>" --body-file <draft> \
    --approval <digest>

The rules are `policy.md` beside this file. Nothing here installs `gh`, logs in, reads or
prints a token, or writes anywhere but one new issue in the one repository on github.com, and
only `submit` writes, only with the digest `prepare` printed for exactly that title and body,
so text changed after prepare, the text the person was shown, is refused. The body that was
checked is the body sent, on stdin. Every `gh` call is an argument list, never a shell string,
and gh's host and repository overrides are removed from its environment. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

REPOSITORY = "Robomous/VisionSet"
GH_REPOSITORY = f"github.com/{REPOSITORY}"
# Variables that would point gh at another host or repository than the one checked.
GH_OVERRIDES = ("GH_HOST", "GH_REPO", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
NEW_ISSUE_URL = f"https://github.com/{REPOSITORY}/issues/new/choose"
SECURITY_URL = f"https://github.com/{REPOSITORY}/security/policy"
ISSUE_URL = re.compile(rf"^https://github\.com/{re.escape(REPOSITORY)}/issues/\d+$")
GH_TIMEOUT = 60
SEARCH_LIMIT = 10
MAX_TITLE = 256
MAX_BODY = 60000

# What a public report must never carry. Each pattern is replaced by its placeholder;
# the order matters, because a URL or a secret can contain a path or an address.
_REDACTIONS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "secret",
        re.compile(
            r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
            r"sk-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|"
            r"xox[abprs]-[A-Za-z0-9-]{10,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+)"
        ),
        "<secret>",
    ),
    (
        "secret",
        re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
        r"\1 <secret>",
    ),
    (
        "secret",
        re.compile(
            r"(?i)\b([\w-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key)[\w-]*)"
            r"(\s*[=:]\s*)(?!<)[^\s,;'\"]{8,}"
        ),
        r"\1\2<secret>",
    ),
    (
        "url",
        re.compile(
            r"\b(?:https?|ftp|s3|gs|file)://(?!github\.com/Robomous/VisionSet(?![\w.-]))"
            r"(?!pypi\.org/project/visionset(?![\w.-]))[^\s)>\]'\"]+"
        ),
        "<url>",
    ),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "<email>"),
    (
        "address",
        re.compile(
            r"(?<![\w.])(?!127\.0\.0\.1(?![\w.]))(?!0\.0\.0\.0(?![\w.]))"
            r"(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\.?\d|\w)"
        ),
        "<ip>",
    ),
    ("path", re.compile(r"(?i)\b[A-Z]:\\[^\s'\"<>|]+"), "<path>"),
    ("path", re.compile(r"(?<![\w.<>/])~/[^\s'\"<>|)]+"), "<path>"),
    # VisionSet's own REST routes are evidence, not private paths.
    ("path", re.compile(r"(?<![\w.<>/])/(?!api/)(?:[\w.@+-]+/)+[\w.@+-]*"), "<path>"),
)

# A report never credits an agent; see the authorship section of the policy.
_ATTRIBUTION = re.compile(
    r"(?im)^\W*(?:co-authored-by:|(?:generated|created|written)\s+(?:with|by|using)\s+"
    r".*\b(?:claude|anthropic|chatgpt|gpt-?\d|openai|codex|copilot|gemini|cursor|aider|"
    r"devin|ai)\b)"
)


class ReportError(Exception):
    def __init__(self, message: str, code: int = 2) -> None:
        super().__init__(message)
        self.code = code


def redact(text: str) -> tuple[str, list[str]]:
    """`text` with private material replaced, and the kinds that were replaced."""
    kinds: list[str] = []
    for kind, pattern, placeholder in _REDACTIONS:
        text, count = pattern.subn(placeholder, text)
        if count and kind not in kinds:
            kinds.append(kind)
    return text, kinds


def approval_digest(title: str, body: str) -> str:
    material = "\0".join((REPOSITORY, title, body)).encode("utf-8")
    return hashlib.sha256(material).hexdigest()[:16]


def _emit(document: dict[str, object]) -> None:
    print(json.dumps(document, indent=2, ensure_ascii=False))


class GhTimeout(ReportError):
    pass


def _gh(arguments: Sequence[str], stdin: str = "") -> subprocess.CompletedProcess[str]:
    executable = shutil.which("gh")
    if executable is None:
        raise ReportError("gh is not installed", 3)
    env = {key: value for key, value in os.environ.items() if key not in GH_OVERRIDES}
    try:
        return subprocess.run(
            [executable, *arguments],
            capture_output=True,
            text=True,
            timeout=GH_TIMEOUT,
            check=False,
            input=stdin,
            env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise GhTimeout("gh did not answer in time", 5) from error
    except OSError as error:
        raise ReportError(f"gh could not run: {type(error).__name__}", 3) from error


def gh_status() -> str:
    """`ready`, `missing` or `unauthenticated`; nothing gh prints is passed on."""
    if shutil.which("gh") is None:
        return "missing"
    try:
        result = _gh(["auth", "status", "--hostname", "github.com"])
    except GhTimeout:
        return "unauthenticated"
    except ReportError:
        return "missing"
    return "ready" if result.returncode == 0 else "unauthenticated"


def _fallback(status: str) -> dict[str, object]:
    return {
        "gh": status,
        "form": NEW_ISSUE_URL,
        "security": SECURITY_URL,
    }


def _unknown() -> dict[str, object]:
    return {
        "created": "unknown",
        "next": "gh gave no issue address, so one may or may not exist; search the issues "
        "before trying again",
        "form": NEW_ISSUE_URL,
    }


def _read_body(path: Path) -> str:
    try:
        body = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ReportError(f"cannot read the draft: {type(error).__name__}") from error
    if not body.strip():
        raise ReportError("the draft body is empty")
    if len(body) > MAX_BODY:
        raise ReportError("the draft body is too long for an issue; shorten the evidence")
    return body


def _check_title(title: str) -> str:
    title = title.strip()
    if not title or len(title) > MAX_TITLE or "\n" in title:
        raise ReportError("the title must be one non-empty line")
    return title


def _refuse_unsafe(title: str, body: str) -> None:
    _, kinds = redact(f"{title}\n{body}")
    if kinds:
        raise ReportError(
            "the draft still holds private material ("
            + ", ".join(kinds)
            + "); run prepare and show the person the redacted draft"
        )
    if _ATTRIBUTION.search(f"{title}\n{body}"):
        raise ReportError("the draft credits an agent; a report carries no agent attribution")


def command_status(_: argparse.Namespace) -> int:
    status = gh_status()
    _emit({"gh": status} if status == "ready" else _fallback(status))
    return 0


def command_search(args: argparse.Namespace) -> int:
    terms = " ".join(args.terms.split())
    if not terms:
        raise ReportError("give a few generic search words")
    if redact(terms)[1]:
        raise ReportError("search with generic words only, never a private path, URL or value")
    status = gh_status()
    if status != "ready":
        _emit(_fallback(status))
        return 3
    result = _gh(
        [
            "issue",
            "list",
            "--repo",
            GH_REPOSITORY,
            "--state",
            "all",
            "--limit",
            str(SEARCH_LIMIT),
            "--search",
            terms,
            "--json",
            "number,title,state,url",
        ]
    )
    if result.returncode != 0:
        raise ReportError("the search failed; search the issues page by hand", 4)
    try:
        found = json.loads(result.stdout or "[]")
    except json.JSONDecodeError as error:
        raise ReportError("gh returned something that is not a result list", 4) from error
    _emit({"query": terms, "issues": found})
    return 0


def command_prepare(args: argparse.Namespace) -> int:
    raw_title = _check_title(args.title)
    title, title_kinds = redact(raw_title)
    body, body_kinds = redact(_read_body(args.body_file))
    if _ATTRIBUTION.search(f"{title}\n{body}"):
        raise ReportError("the draft credits an agent; remove that line")
    if body_kinds:
        args.body_file.write_text(body, encoding="utf-8")
    _emit(
        {
            "destination": f"https://github.com/{REPOSITORY}/issues",
            "title": title,
            "draft": str(args.body_file),
            "redacted": sorted(set(title_kinds + body_kinds)),
            "approval": approval_digest(title, body),
            "next": "show the person the title, the whole body and the destination; submit "
            "only if they approve this exact text",
        }
    )
    return 0


def command_submit(args: argparse.Namespace) -> int:
    title = _check_title(args.title)
    body = _read_body(args.body_file)
    if args.approval != approval_digest(title, body):
        raise ReportError(
            "the approval does not match this title and body; prepare again and show the "
            "person the final text"
        )
    _refuse_unsafe(title, body)
    status = gh_status()
    if status != "ready":
        _emit(_fallback(status))
        return 3
    try:
        result = _gh(
            [
                "issue",
                "create",
                "--repo",
                GH_REPOSITORY,
                f"--title={title}",
                "--body-file",
                "-",
            ],
            stdin=body,
        )
    except GhTimeout:
        _emit(_unknown())
        return 5
    if result.returncode != 0:
        _emit({"created": False, **_fallback(status)})
        return 4
    url = (result.stdout or "").strip().splitlines()[-1:] or [""]
    if not ISSUE_URL.match(url[0]):
        _emit(_unknown())
        return 5
    _emit({"created": True, "url": url[0]})
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="is an authenticated gh available").set_defaults(
        run=command_status
    )
    search = commands.add_parser("search", help="look for an existing issue, read-only")
    search.add_argument("--terms", required=True)
    search.set_defaults(run=command_search)
    for name, run in (("prepare", command_prepare), ("submit", command_submit)):
        sub = commands.add_parser(name)
        sub.add_argument("--title", required=True)
        sub.add_argument("--body-file", required=True, type=Path)
        if name == "submit":
            sub.add_argument("--approval", required=True)
        sub.set_defaults(run=run)
    return root


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        code: int = args.run(args)
    except ReportError as error:
        print(f"error: {error}", file=sys.stderr)
        return error.code
    return code


if __name__ == "__main__":
    raise SystemExit(main())
