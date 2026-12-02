"""Build the Gemini CLI release archive from the plugin root, reproducibly, and check it.

python3 agent-plugins/tools/build_archive.py --out-dir <dir>

Gemini installs an extension from a GitHub release asset, and the manifest must sit at the
archive root, which a repository clone cannot offer. The archive holds the manifest, the
reporting policy, the launcher runtime and the skills, with sorted entries, a zero mtime and no
owner, so the same tree always yields the same bytes. Gemini picks an asset by a `<platform>.`
name prefix when a release carries more than one asset, so the one archive is written once per
supported platform.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath

from bundle import (
    GEMINI_MANIFEST,
    PLUGIN_ROOT,
    RUNTIME_BUNDLE,
    BundleError,
    load_metadata,
    plugin_version,
    read_version,
    render,
)

PLATFORMS = ("linux", "darwin")
INCLUDED = (GEMINI_MANIFEST, "reporting", "runtime", "skills")
REQUIRED = (GEMINI_MANIFEST, RUNTIME_BUNDLE, "runtime/launch.py", "runtime/launcher.py")


def asset_name(platform: str, pep440: str) -> str:
    return f"{platform}.visionset-gemini-extension-{plugin_version(pep440)}.tar.gz"


def git_files(root: Path, *flags: str) -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", *flags, "--", *INCLUDED],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise BundleError(f"git ls-files failed in {root}: {result.stderr.decode().strip()}")
    return sorted(name for name in result.stdout.decode().split("\0") if name)


def members(root: Path) -> list[str]:
    untracked = git_files(root, "--others", "--exclude-standard")
    if untracked:
        raise BundleError(f"{untracked[0]}: not tracked by git, so it would ship unreviewed")
    tracked = git_files(root, "--cached")
    for name in tracked:
        if (root / name).is_symlink():
            raise BundleError(f"{name}: is a symlink")
    return tracked


def build_tar(root: Path = PLUGIN_ROOT) -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for relative in members(root):
            data = (root / relative).read_bytes()
            info = tarfile.TarInfo(relative)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return raw.getvalue()


def compress(tar: bytes) -> bytes:
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0, compresslevel=9) as gz:
        gz.write(tar)
    return out.getvalue()


def build(root: Path = PLUGIN_ROOT) -> bytes:
    return compress(build_tar(root))


def verify(archive: bytes, pep440: str) -> list[str]:
    """What an installed copy needs: required files, the version pin, and contained paths."""
    errors: list[str] = []
    files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for member in tar.getmembers():
            path = PurePosixPath(member.name)
            if not member.isfile():
                errors.append(f"{member.name}: not a regular file")
            elif path.is_absolute() or ".." in path.parts:
                errors.append(f"{member.name}: escapes the archive root")
            else:
                extracted = tar.extractfile(member)
                assert extracted is not None
                files[member.name] = extracted.read()
    errors += [f"{name}: missing" for name in REQUIRED if name not in files]
    if errors:
        return errors
    manifest = json.loads(files[GEMINI_MANIFEST])
    if manifest["version"] != plugin_version(pep440):
        errors.append(
            f"{GEMINI_MANIFEST}: version {manifest['version']!r} is not {plugin_version(pep440)!r}"
        )
    if json.loads(files[RUNTIME_BUNDLE])["version"] != pep440:
        errors.append(f"{RUNTIME_BUNDLE}: version is not {pep440!r}")
    for server in manifest["mcpServers"].values():
        launcher = server["args"][-1].removeprefix("${extensionPath}${/}").replace("${/}", "/")
        if launcher not in files:
            errors.append(f"{GEMINI_MANIFEST}: {launcher!r} is not in the archive")
    if not any(name.startswith("skills/") and name.endswith("/SKILL.md") for name in files):
        errors.append("no skill in the archive")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Gemini CLI release archive.")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=PLUGIN_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        version = read_version()
        current = render(load_metadata(), version)
        if (args.root / GEMINI_MANIFEST).read_text(encoding="utf-8") != current[GEMINI_MANIFEST]:
            raise BundleError(f"{GEMINI_MANIFEST} is stale; run render_manifests.py")
        tar = build_tar(args.root)
        archive = compress(tar)
        errors = verify(archive, version)
    except BundleError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if errors:
        for message in errors:
            print(f"error: {message}", file=sys.stderr)
        return 1
    if args.out_dir.exists() and any(args.out_dir.iterdir()):
        print(f"error: {args.out_dir} is not empty; remove it first", file=sys.stderr)
        return 2
    args.out_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(archive).hexdigest()
    print(f"{hashlib.sha256(tar).hexdigest()}  uncompressed tar (identical across zlib versions)")
    for platform in PLATFORMS:
        name = asset_name(platform, version)
        (args.out_dir / name).write_bytes(archive)
        print(f"{digest}  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
