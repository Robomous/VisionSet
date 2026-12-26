"""Peak memory that recorded runs measured, per curated checkpoint revision and runtime.

Only figures a published run states for that exact revision, on a runtime the checkpoint's
manifest records a run on, are listed; every other admission record says its memory was not
measured. A figure is the peak of the run that recorded it, not a budget: nothing refuses a
load or a run on it. ``cuda`` and ``cuda:1`` are both the ``cuda`` runtime.
"""

from __future__ import annotations

from typing import Final

from visionset.kernel.domain.admission_record import MemoryKey, MemoryMeasurement

_REAL_RUN: Final = "docs/content/inference-model-reference.md#real-inference-on-demand"

_POINT_RUN: Final = (
    "fp32, peak device memory torch allocated in the process, model load included; the "
    "highest figure the row gives across cuda and cuda:1, both filed under cuda (recorded "
    "run, 2026-12-01)"
)
_OWL_RUN: Final = (
    "fp32, peak allocated memory as the page states it; which device and which phase of "
    "the run it was taken on are not recorded, and it is filed under cuda (OWLv2 and "
    "OWL-ViT on photographs, 2026-12-05, run on cpu, cuda and cuda:1)"
)

MEASURED_MEMORY: Final[dict[MemoryKey, MemoryMeasurement]] = {
    ("Zigeng/SlimSAM-uniform-77", "79c09c1ce6b4ae51f00634ed171d9b8e888f6911", "cuda"): (
        MemoryMeasurement(peak_mib=2566, measured=_POINT_RUN, source=_REAL_RUN)
    ),
    ("facebook/sam2.1-hiera-tiny", "de431c4043854a71d8101e17995dfe596bf101a5", "cuda"): (
        MemoryMeasurement(peak_mib=502, measured=_POINT_RUN, source=_REAL_RUN)
    ),
    ("IDEA-Research/grounding-dino-tiny", "a2bb814dd30d776dcf7e30523b00659f4f141c71", "cuda"): (
        MemoryMeasurement(
            peak_mib=1916,
            measured=f"{_POINT_RUN}; detection and pre-labeling of a two-image batch",
            source=_REAL_RUN,
        )
    ),
    ("google/owlv2-base-patch16-ensemble", "cfd3195ba4ea9592eec887ded089f4c08eff231d", "cuda"): (
        MemoryMeasurement(peak_mib=771, measured=_OWL_RUN, source=_REAL_RUN)
    ),
    ("google/owlvit-base-patch32", "cbc355fb364588351c5d51c7f74465e8e7ec6f72", "cuda"): (
        MemoryMeasurement(peak_mib=620, measured=_OWL_RUN, source=_REAL_RUN)
    ),
}
