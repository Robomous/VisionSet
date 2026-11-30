from pathlib import Path

import pytest

from visionset.formats._reading import contained
from visionset.kernel.errors import ImportSourceUnreadable


def test_contained_returns_the_path_it_checked(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "real.txt").write_text("x")
    (src / "alias.txt").symlink_to(src / "real.txt")
    root = src.resolve()

    assert contained(src, root, src / "alias.txt") == root / "real.txt"


def test_contained_refuses_a_link_out_of_the_source(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (tmp_path / "outside.txt").write_text("x")
    (src / "escape.txt").symlink_to(tmp_path / "outside.txt")

    with pytest.raises(ImportSourceUnreadable):
        contained(src, src.resolve(), src / "escape.txt")
