"""Guards that keep a scan from passing because it looked at nothing.

    python3 -m scripts.scan_reports unmark requirements.txt audit/
    python3 -m scripts.scan_reports pip-audit-report audit/
    python3 -m scripts.scan_reports sbom sbom/*.cdx.json

`unmark` drops environment markers from a `uv export` and writes `audit/layer-N.txt`, because
pip-audit skips a line whose marker does not match the runner and the wheel is installed on
more than one platform and Python; run pip-audit on each layer into `layer-N.json`.
`pip-audit-report` fails on any reported vulnerability and on any pinned requirement no report
audited. `sbom` fails on a file that is not CycloneDX JSON or lists no components, except an
SBOM named in `--allow-empty`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PIN = re.compile(r"^([A-Za-z0-9_.-]+)==([^\s;\\]+)")


def normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def unmark(text: str) -> list[str]:
    """Marker-free requirement files, in layers so no package is pinned twice in one.

    pip-audit refuses a file that pins a package at two versions, which is exactly what a
    marker-split lock (numpy 2.4 on one Python, 2.5 on another) becomes once the markers go.
    """
    blocks: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        match = PIN.match(line)
        if match:
            line = re.sub(r"\s*;[^\\]*?(\s*\\)?$", lambda m: m.group(1) or "", line)
            blocks.append((normal(match[1]), [line]))
        elif blocks and line.startswith(" ") and not line.lstrip().startswith("#"):
            blocks[-1][1].append(line)
    layers: list[list[str]] = []
    seen: dict[str, int] = {}
    for name, lines in blocks:
        index = seen.get(name, 0)
        seen[name] = index + 1
        if index == len(layers):
            layers.append([])
        layers[index].extend(lines)
    return ["\n".join(layer) + "\n" for layer in layers]


def pins(requirements: str) -> set[tuple[str, str]]:
    return {(normal(m[1]), m[2]) for line in requirements.splitlines() if (m := PIN.match(line))}


def check_pip_audit(reports: list[object], requirements: str) -> list[str]:
    expected = pins(requirements)
    if not expected:
        return ["no pinned requirements in the audited files"]
    audited: set[tuple[str, str]] = set()
    problems: list[str] = []
    for report in reports:
        if not isinstance(report, dict) or not isinstance(report.get("dependencies"), list):
            return ["a pip-audit report has no dependency list"]
        for dep in report["dependencies"]:
            name, version = normal(str(dep.get("name", ""))), str(dep.get("version", ""))
            if "skip_reason" in dep:
                problems.append(f"{name}=={version} was skipped: {dep['skip_reason']}")
                continue
            audited.add((name, version))
            for vuln in dep.get("vulns", []):
                problems.append(
                    f"{name}=={version}: {vuln.get('id')} {vuln.get('description', '')[:120]}"
                )
    problems += [f"{n}=={v} was not audited" for n, v in sorted(expected - audited)]
    return problems


def check_sbom(path: Path, allow_empty: set[str]) -> list[str]:
    try:
        document = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        return [f"{path.name}: not JSON ({error})"]
    if not isinstance(document, dict) or document.get("bomFormat") != "CycloneDX":
        return [f"{path.name}: bomFormat is not CycloneDX"]
    if not document.get("components") and path.name not in allow_empty:
        return [f"{path.name}: lists no components"]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    un = sub.add_parser("unmark")
    un.add_argument("source", type=Path)
    un.add_argument("directory", type=Path)
    rep = sub.add_parser("pip-audit-report")
    rep.add_argument("directory", type=Path)
    bom = sub.add_parser("sbom")
    bom.add_argument("files", type=Path, nargs="+")
    bom.add_argument("--allow-empty", action="append", default=[])
    args = parser.parse_args(argv)

    if args.command == "unmark":
        args.directory.mkdir(parents=True, exist_ok=True)
        for number, layer in enumerate(unmark(args.source.read_text())):
            (args.directory / f"layer-{number}.txt").write_text(layer)
        return 0
    if args.command == "pip-audit-report":
        layers = sorted(args.directory.glob("layer-*.txt"))
        try:
            reports = [json.loads(p.with_suffix(".json").read_text()) for p in layers]
        except (OSError, ValueError) as error:
            print(f"pip-audit report unreadable: {error}", file=sys.stderr)
            return 1
        problems = check_pip_audit(reports, "\n".join(p.read_text() for p in layers))
        label = "pip-audit"
    else:
        problems = [p for f in args.files for p in check_sbom(f, set(args.allow_empty))]
        label = "sbom"
    for line in problems:
        print(f"{label}: {line}", file=sys.stderr)
    if not problems:
        print(f"{label}: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
