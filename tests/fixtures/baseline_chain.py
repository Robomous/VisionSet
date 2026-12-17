"""The packaged revision chain cut to its baseline, for tests about the baseline alone."""

from __future__ import annotations

import shutil
from pathlib import Path

from visionset.kernel.adapters.revision_runner import RevisionChain, packaged_chain
from visionset.kernel.adapters.revisions import FORMATS

BASELINE = FORMATS[0]


def baseline_chain(directory: Path) -> RevisionChain:
    """The first revision copied into ``directory``, which must not exist yet."""
    directory.mkdir()
    for file in packaged_chain().directory.iterdir():
        if file.name.startswith(f"{BASELINE[0]}_") and file.name.endswith(".py"):
            shutil.copy(str(file), directory / file.name)
    return RevisionChain(directory, {BASELINE[0]: BASELINE[1]})
