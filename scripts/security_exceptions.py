"""The one place a security scan finding may be excused, and when the excuse lapses.

Every entry in security/exceptions.toml names what it excuses (`id`), which scan it
applies to (`scope`), who answers for it (`owner`), why (`reason`) and the last day it
holds (`expires`). An entry that is missing a field, names an unknown scope, has
already expired or reaches too far into the future fails the scan instead of being
applied, so an exception cannot quietly become permanent.

    uv run python -m scripts.security_exceptions check
    uv run python -m scripts.security_exceptions ignore pip-audit
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "security" / "exceptions.toml"
SCOPES = ("pip-audit", "pnpm-audit", "licence", "secret")
REQUIRED = ("id", "scope", "owner", "reason", "expires")
MAX_DAYS = 365
ROOT = DEFAULT_PATH.parent.parent
GHSA = r"GHSA(-[23456789cfghjmpqrvwx]{4}){3}"
ID_FORMATS = {
    "pip-audit": re.compile(rf"^({GHSA}|PYSEC-\d{{4}}-\d+|CVE-\d{{4}}-\d{{4,}})$"),
    "pnpm-audit": re.compile(rf"^{GHSA}$"),
    "licence": re.compile(r"^[A-Za-z0-9@/._*-]+$"),
    "secret": re.compile(r"^[0-9a-f]{7,40}:[^:\s]+:[^:\s]+:\d+$"),
}


@dataclass(frozen=True)
class Exemption:
    id: str
    scope: str
    owner: str
    reason: str
    expires: dt.date


def read_entries(path: Path = DEFAULT_PATH) -> list[dict[str, object]]:
    with path.open("rb") as handle:
        return list(tomllib.load(handle).get("exception", []))


def locked_packages(root: Path = ROOT) -> set[str]:
    """Names in uv.lock and pnpm-lock.yaml, lower-cased, for matching licence ids."""
    names: set[str] = set()
    with (root / "uv.lock").open("rb") as handle:
        names.update(str(p["name"]).lower() for p in tomllib.load(handle).get("package", []))
    pattern = re.compile(r"^ {2}'?(@?[^@\s']+(?:/[^@\s']+)?)@", re.MULTILINE)
    lock = root / "pnpm-lock.yaml"
    in_packages = False
    for line in lock.read_text().splitlines():
        if line.startswith("packages:"):
            in_packages = True
        elif line and not line.startswith(" "):
            in_packages = False
        elif in_packages and (match := pattern.match(line)):
            names.add(match[1].lower())
    return names


def _id_problems(entry: dict[str, object], packages: set[str] | None) -> str | None:
    scope, ident = entry.get("scope"), entry.get("id")
    if scope not in ID_FORMATS or not isinstance(ident, str) or not ident.strip():
        return None
    if not ID_FORMATS[str(scope)].match(ident):
        return f"id {ident!r} is not a valid {scope} id"
    if scope == "licence":
        if not ident.strip("*"):
            return "a bare wildcard excuses every package"
        if packages is not None and not any(fnmatch.fnmatch(n, ident.lower()) for n in packages):
            return f"id {ident!r} matches no locked package"
    return None


def problems(
    entries: list[dict[str, object]], today: dt.date, packages: set[str] | None = None
) -> list[str]:
    found: list[str] = []
    for index, entry in enumerate(entries, start=1):
        label = f"exception #{index} ({entry.get('id', '?')})"
        for key in REQUIRED:
            value = entry.get(key)
            if value is None or (isinstance(value, str) and not value.strip()):
                found.append(f"{label}: missing {key}")
        if entry.get("scope") is not None and entry["scope"] not in SCOPES:
            found.append(f"{label}: scope must be one of {', '.join(SCOPES)}")
        if (bad := _id_problems(entry, packages)) is not None:
            found.append(f"{label}: {bad}")
        expires = entry.get("expires")
        if expires is None:
            continue
        if not isinstance(expires, dt.date) or isinstance(expires, dt.datetime):
            found.append(f"{label}: expires must be an unquoted ISO date such as 2027-01-31")
        elif expires < today:
            found.append(f"{label}: expired on {expires}")
        elif (expires - today).days > MAX_DAYS:
            found.append(f"{label}: expires {expires}, more than {MAX_DAYS} days away")
    return found


def active(
    entries: list[dict[str, object]],
    scope: str,
    today: dt.date,
    packages: set[str] | None = None,
) -> list[Exemption]:
    if problems(entries, today, packages):
        raise ValueError("exceptions file has problems; run `check`")
    return [
        Exemption(
            str(e["id"]),
            str(e["scope"]),
            str(e["owner"]),
            str(e["reason"]),
            e["expires"],  # type: ignore[arg-type]
        )
        for e in entries
        if e["scope"] == scope
    ]


def main(argv: list[str] | None = None, today: dt.date | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, default=DEFAULT_PATH)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    ignore = sub.add_parser("ignore")
    ignore.add_argument("scope", choices=SCOPES)
    args = parser.parse_args(argv)

    today = today or dt.datetime.now(dt.UTC).date()
    entries = read_entries(args.file)
    packages = locked_packages()
    found = problems(entries, today, packages)
    if found:
        for line in found:
            print(f"security exceptions: {line}", file=sys.stderr)
        return 1
    if args.command == "ignore":
        for exemption in active(entries, args.scope, today, packages):
            print(exemption.id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
