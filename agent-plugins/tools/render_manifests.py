"""Write the client files from `metadata.json`, `VERSION` and the reporting policy, or check them.

python3 agent-plugins/tools/render_manifests.py          # write
python3 agent-plugins/tools/render_manifests.py --check  # exit 1 on drift
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from bundle import (
    PLUGIN_ROOT,
    REPO,
    REPOSITORY_FILES,
    BundleError,
    load_metadata,
    read_version,
    render,
    render_repository_files,
    stale,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render the agent-plugin client files.")
    parser.add_argument("--check", action="store_true", help="fail instead of writing")
    parser.add_argument("--root", type=Path, default=PLUGIN_ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--repo-root", type=Path, default=REPO, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root: Path = args.root
    try:
        metadata, version = load_metadata(), read_version()
        files = render(metadata, version)
        repository_files = render_repository_files(metadata, version)
    except BundleError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    targets = [(root, files, stale(root, files))]
    targets.append(
        (
            args.repo_root,
            repository_files,
            stale(args.repo_root, repository_files, REPOSITORY_FILES),
        )
    )
    drift = [path for _, _, paths in targets for path in paths]
    if args.check:
        if drift:
            print(
                "error: generated plugin files are stale: "
                + ", ".join(drift)
                + "\n       run: python3 agent-plugins/tools/render_manifests.py",
                file=sys.stderr,
            )
            return 1
        return 0
    for base, rendered, paths in targets:
        for relative in paths:
            target = base / relative
            if relative in rendered:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(rendered[relative], encoding="utf-8")
                print(f"wrote {relative}")
            else:
                target.unlink()
                print(f"removed {relative}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
