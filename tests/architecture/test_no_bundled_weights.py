"""VisionSet bundles no model weights: the user fetches them, under the admission policy.

The wheel test refuses a weight file inside a built wheel, but only when a wheel exists. This
reads the index, so a weight file that is merely staged fails the unit suite before it can
reach a build, in whatever directory it was put. It also reads every file an npm package of
`frontend/` could pack: what its `files` names, walked whole, so a weight a build copies into
`dist/` fails where the packages were built. Before a build there is no `dist/`, so that run
covers only the files a package ships from its source tree. With
`VISIONSET_REQUIRE_BUILT_PACKAGES=1` every `files` entry must exist, so a run after the build
cannot pass by finding nothing.
Standard library only, so it runs with no install.
"""

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from tests.packaging._wheel import WEIGHT_SUFFIXES

REPO_ROOT = Path(__file__).resolve().parents[2]
PUBLISH_NPM = REPO_ROOT / ".github/workflows/publish-npm.yml"
REQUIRE_BUILT_ENV = "VISIONSET_REQUIRE_BUILT_PACKAGES"

#: What npm packs whatever `files` says.
ALWAYS_PACKED = re.compile(r"^(package\.json|(readme|license|licence)(\..*)?)$", re.IGNORECASE)


def is_weight(name: str) -> bool:
    return name.lower().endswith(WEIGHT_SUFFIXES)


def test_no_model_weights_are_tracked() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
    ).stdout.decode()
    found = [name for name in listed.split("\0") if is_weight(name)]
    assert not found, f"model weights are fetched by the user, never committed: {found}"


def frontend_packages() -> dict[str, tuple[Path, dict[str, Any]]]:
    found = {}
    for path in sorted((REPO_ROOT / "frontend").glob("*/package.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        found[manifest["name"]] = (path.parent, manifest)
    return found


def packable(root: Path, manifest: dict[str, Any]) -> list[str]:
    """Every file under ``root`` npm could pack, relative to it.

    A superset of the tarball: ignore files are not honoured, so nothing npm would pack is
    left out. A package without ``files`` packs its whole directory.
    """
    names: set[str] = set()
    for one in root.iterdir():
        if one.is_file() and ALWAYS_PACKED.match(one.name):
            names.add(one.name)
    patterns = manifest.get("files", ["**/*"])
    for pattern in patterns:
        for match in root.glob(pattern):
            inside = match.rglob("*") if match.is_dir() else (match,)
            names.update(
                one.relative_to(root).as_posix()
                for one in inside
                if one.is_file() and "node_modules" not in one.relative_to(root).parts
            )
    return sorted(names)


def test_the_published_packages_are_the_public_ones() -> None:
    """The check below covers every package, so this only pins which ones reach npm."""
    published = set(
        re.findall(r"pnpm --filter (@visionset/[\w-]+) publish", PUBLISH_NPM.read_text())
    )
    public = {
        name for name, (_, manifest) in frontend_packages().items() if not manifest.get("private")
    }
    assert published, f"no publish step found in {PUBLISH_NPM.name}"
    assert published == public
    for name in public:
        assert "files" in frontend_packages()[name][1], f"{name} would pack its whole directory"


@pytest.mark.parametrize("name", sorted(frontend_packages()))
def test_no_packable_file_of_a_frontend_package_is_a_model_weight(name: str) -> None:
    root, manifest = frontend_packages()[name]
    found = [one for one in packable(root, manifest) if is_weight(one)]
    assert not found, f"{name} would pack model weights, which the user fetches instead: {found}"


def test_a_weight_anywhere_under_a_packed_directory_is_found(tmp_path: Path) -> None:
    (tmp_path / "dist/models").mkdir(parents=True)
    (tmp_path / "dist/models/Encoder.ONNX").write_bytes(b"\0")
    (tmp_path / "dist/index.js").write_text("export {}")
    (tmp_path / "src").mkdir()
    (tmp_path / "src/decoder.onnx").write_bytes(b"\0")
    (tmp_path / "README.md").write_text("readme")
    listed = packable(tmp_path, {"files": ["dist"]})
    assert listed == ["README.md", "dist/index.js", "dist/models/Encoder.ONNX"]
    assert [one for one in listed if is_weight(one)] == ["dist/models/Encoder.ONNX"]
    assert "src/decoder.onnx" in packable(tmp_path, {})


def unbuilt(root: Path, manifest: dict[str, Any]) -> list[str]:
    """The ``files`` entries that match nothing on disk under ``root``."""
    return [pattern for pattern in manifest.get("files", ()) if not any(root.glob(pattern))]


@pytest.mark.parametrize(
    "name", sorted(name for name, (_, found) in frontend_packages().items() if "files" in found)
)
def test_a_required_build_finds_every_packed_entry_on_disk(name: str) -> None:
    if os.environ.get(REQUIRE_BUILT_ENV) != "1":
        pytest.skip(f"{REQUIRE_BUILT_ENV}=1 is set only where the packages were built")
    root, manifest = frontend_packages()[name]
    assert not unbuilt(root, manifest), f"{name} is not built, so its weight check read nothing"


def test_a_package_whose_dist_is_missing_is_unbuilt(tmp_path: Path) -> None:
    (tmp_path / "THIRD-PARTY-NOTICES.md").write_text("notices")
    manifest = {"files": ["dist", "THIRD-PARTY-NOTICES.md"]}
    assert unbuilt(tmp_path, manifest) == ["dist"]
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist/index.js").write_text("export {}")
    assert unbuilt(tmp_path, manifest) == []
