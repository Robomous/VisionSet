"""Check the licences of what VisionSet ships against security/licences.toml.

    uv export --locked --no-emit-project --no-dev --all-extras --no-hashes --no-header -o req.txt
    uv run python -m scripts.licence_audit python req.txt
    uv run python -m scripts.licence_audit npm

`python` asks PyPI for each pinned release's declared licence; `npm` reads
`pnpm licenses list --prod --json` for the three published packages. A licence is read
from, in order, the SPDX `License-Expression`, the trove classifiers, then a short
`License` field. A package whose licence cannot be read, or is not allowed, fails unless
a non-expired `licence` entry in security/exceptions.toml names it.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import fnmatch
import http.client
import json
import re
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from scripts import security_exceptions

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = ROOT / "security" / "licences.toml"
RETRY_PAUSES = (1.0, 3.0, 9.0)
NPM_PACKAGES = ("annotator", "app", "browser-inference", "media", "ui-core")
NPM_MAY_BE_EMPTY = frozenset({"annotator"})

CLASSIFIERS = {
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: BSD License": "BSD",
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
    "License :: OSI Approved :: The Unlicense (Unlicense)": "Unlicense",
    "License :: CC0 1.0 Universal (CC0 1.0) Public Domain Dedication": "CC0-1.0",
}
TEXT_ALIASES = {
    "mit": "MIT",
    "mit license": "MIT",
    "bsd": "BSD",
    "bsd license": "BSD",
    "bsd-2-clause": "BSD-2-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "3-clause bsd license": "BSD-3-Clause",
    "apache 2.0": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "apache 2.0 license": "Apache-2.0",
    "isc license": "ISC",
    "mpl-2.0": "MPL-2.0",
    "mpl-2.0 and mit": "MPL-2.0 AND MIT",
    "psf": "PSF-2.0",
}
TOKEN = re.compile(r"\(|\)|[^\s()]+")


def load_allowed(path: Path = ALLOWLIST) -> set[str]:
    with path.open("rb") as handle:
        return set(tomllib.load(handle)["allowed"])


def disallowed(expression: str, allowed: set[str]) -> list[str]:
    """Return the ids that stop `expression` from being satisfied; empty means accepted."""
    tokens = [
        t.upper() if t.upper() in {"AND", "OR", "WITH"} else t
        for t in TOKEN.findall(expression.replace("LicenseRef-", "LicenseRef:"))
    ]
    position = 0

    def peek() -> str | None:
        return tokens[position] if position < len(tokens) else None

    def take() -> str:
        nonlocal position
        position += 1
        return tokens[position - 1]

    def atom() -> list[str]:
        if peek() == "(":
            take()
            inner = either()
            if peek() != ")":
                raise IndexError("unclosed parenthesis")
            take()
            return inner
        name = take()
        if peek() == "WITH":
            take()
            name = f"{name} WITH {take()}"
        return [] if name in allowed else [name.replace("LicenseRef:", "LicenseRef-")]

    def both() -> list[str]:
        out = atom()
        while peek() == "AND":
            take()
            out = out + atom()
        return out

    def either() -> list[str]:
        options = [both()]
        while peek() == "OR":
            take()
            options.append(both())
        return [] if any(not option for option in options) else options[0]

    if not tokens:
        return ["(no licence declared)"]
    try:
        bad = either()
    except IndexError:
        return ["(unparseable expression)"]
    return bad if position == len(tokens) else ["(unparseable expression)"]


def declared_python_licence(info: dict[str, object]) -> str | None:
    expression = info.get("license_expression")
    if isinstance(expression, str) and expression.strip():
        return expression.strip()
    classified = [
        CLASSIFIERS.get(c, c)
        for c in info.get("classifiers") or []  # type: ignore[union-attr]
        if isinstance(c, str) and c.startswith("License ::")
    ]
    if classified:
        return " AND ".join(dict.fromkeys(classified))
    text = info.get("license")
    if isinstance(text, str) and text.strip() and "\n" not in text.strip() and len(text) <= 100:
        normal = text.strip()
        return TEXT_ALIASES.get(normal.lower(), normal)
    return None


def transient(error: Exception) -> bool:
    if isinstance(error, urllib.error.HTTPError):
        return error.code == 429 or error.code >= 500
    return True


def fetch_info(name: str, version: str) -> dict[str, object]:
    url = f"https://pypi.org/pypi/{name}/{version}/json"
    for pause in (*RETRY_PAUSES, None):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310
                return json.load(response)["info"]
        except (OSError, http.client.HTTPException) as error:
            if pause is None or not transient(error):
                raise
            time.sleep(pause)
    raise AssertionError("unreachable")


def pinned(requirements: str) -> list[tuple[str, str]]:
    found = []
    for line in requirements.splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s;]+)", line)
        if match:
            found.append((match[1], match[2]))
    return found


def excused(name: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(name.lower(), p.lower()) for p in patterns)


def audit_python(
    requirements: str,
    allowed: set[str],
    patterns: list[str],
    fetch: Callable[[str, str], dict[str, object]] | None = None,
) -> list[str]:
    fetch = fetch or fetch_info
    packages = pinned(requirements)
    if not packages:
        return ["no pinned requirements found in the input"]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        infos = list(pool.map(lambda p: fetch(*p), packages))
    failures = []
    for (name, version), info in zip(packages, infos, strict=True):
        if excused(name, patterns):
            continue
        licence = declared_python_licence(info)
        bad = disallowed(licence, allowed) if licence else ["(no licence declared)"]
        if bad:
            failures.append(
                f"{name}=={version}: {licence or 'unknown'} -> not allowed: {', '.join(bad)}"
            )
    return failures


def audit_npm(
    listings: dict[str, dict[str, list[dict[str, object]]]], allowed: set[str], patterns: list[str]
) -> list[str]:
    failures = []
    for package, by_licence in listings.items():
        if not by_licence and package not in NPM_MAY_BE_EMPTY:
            failures.append(f"{package}: pnpm listed no dependencies; is the package name right?")
        for licence, entries in by_licence.items():
            bad = disallowed(licence, allowed)
            if not bad:
                continue
            for entry in entries:
                if not excused(str(entry["name"]), patterns):
                    failures.append(
                        f"{package}: {entry['name']}: {licence} -> not allowed: {', '.join(bad)}"
                    )
    return failures


def npm_listings() -> dict[str, dict[str, list[dict[str, object]]]]:
    listings = {}
    for package in NPM_PACKAGES:
        result = subprocess.run(
            ["pnpm", "--filter", f"@visionset/{package}", "licenses", "list", "--prod", "--json"],
            capture_output=True,
            text=True,
            check=True,
            cwd=ROOT,
        )
        listings[package] = json.loads(result.stdout or "{}")
    return listings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="target", required=True)
    py = sub.add_parser("python")
    py.add_argument("requirements", type=Path)
    sub.add_parser("npm")
    args = parser.parse_args(argv)

    entries = security_exceptions.read_entries()
    today = dt.datetime.now(dt.UTC).date()
    stale = security_exceptions.problems(entries, today)
    if stale:
        print("\n".join(f"security exceptions: {line}" for line in stale), file=sys.stderr)
        return 1
    patterns = [e.id for e in security_exceptions.active(entries, "licence", today)]
    allowed = load_allowed()
    try:
        if args.target == "python":
            failures = audit_python(args.requirements.read_text(), allowed, patterns)
        else:
            failures = audit_npm(npm_listings(), allowed, patterns)
    except (http.client.HTTPException, subprocess.CalledProcessError, OSError) as error:
        print(f"licence audit could not complete: {error}", file=sys.stderr)
        return 2
    for line in failures:
        print(line, file=sys.stderr)
    print(f"licence audit ({args.target}): {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
