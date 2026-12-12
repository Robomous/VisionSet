"""VisionSet bundles no model weights: the user fetches them, under the admission policy.

The wheel test refuses a weight file inside a built wheel, but only when a wheel exists. This
reads the index, so a weight file that is merely staged fails the unit suite before it can
reach a build, in whatever directory it was put.
"""

import subprocess
from pathlib import Path

from tests.packaging._wheel import WEIGHT_SUFFIXES

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_no_model_weights_are_tracked() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, capture_output=True, check=True
    ).stdout.decode()
    found = [name for name in listed.split("\0") if name.lower().endswith(WEIGHT_SUFFIXES)]
    assert not found, f"model weights are fetched by the user, never committed: {found}"
