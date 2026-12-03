# usage: from visionset.inference.evidence import RUNTIME, apache_card
"""The admission evidence the curated entries of this distribution's drivers share.

Each entry's own evidence sits beside it in the module of the driver that offers
it; what is the same for every checkpoint run through ``transformers`` — the
implementation, the runtime libraries, the way weights are fetched and checked —
is stated once here. ``uv.lock`` pins the dependency versions read below.
"""

from __future__ import annotations

from datetime import date
from typing import Final

from visionset.kernel.domain import AdmissionEvidence, Evidence, EvidenceVerdict, Relicense

VERIFIED_ON: Final = date(2026, 12, 3)

_PERMITTED: Final = EvidenceVerdict.PERMITTED


_DIRECT_ONLY: Final = (
    "; a direct dependency only - the transitive set (accelerator wheels such as NVIDIA's "
    "CUDA libraries, Pillow, numpy) is not evaluated, an open limitation awaiting a "
    "maintainer decision"
)


def _pypi(name: str, version: str, license: str, stated: str | None = None) -> Evidence:
    """``stated`` is what the metadata says where it is not an SPDX id; ``license``
    is then the SPDX normalisation of it."""
    said = "" if stated is None else f", normalised from '{stated}'"
    return Evidence(
        source=f"https://pypi.org/project/{name}/{version}/",
        revision=version,
        verified_on=VERIFIED_ON,
        verdict=_PERMITTED,
        license=license,
        note=f"the license metadata of the version uv.lock pins{said}{_DIRECT_ONLY}",
    )


TRANSFORMERS: Final = _pypi("transformers", "5.24.1", "Apache-2.0", "Apache 2.0 License")

RUNTIME: Final[tuple[Evidence, ...]] = (
    TRANSFORMERS,
    _pypi(
        "torch",
        "2.15.0",
        "Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause "
        "AND BSL-1.0 AND ISC AND MIT AND Zlib",
    ),
    _pypi(
        "safetensors",
        "0.8.0",
        "Apache-2.0",
        "License :: OSI Approved :: Apache Software License",
    ),
    _pypi("huggingface-hub", "2.5.0", "Apache-2.0"),
)

TOKENIZERS: Final = _pypi(
    "tokenizers", "0.23.3", "Apache-2.0", "License :: OSI Approved :: Apache Software License"
)

FETCHED_BY_THE_USER: Final = Evidence(
    source="docs/content/architecture/backend/inference.md#four-rules-for-curating-one",
    revision="2026-12-03",
    verified_on=VERIFIED_ON,
    verdict=_PERMITTED,
    note=(
        "VisionSet bundles and redistributes no weights: a user fetches them from the "
        "publisher, at the pinned commit"
    ),
)

HUB_DIGESTS: Final = Evidence(
    source="src/visionset/inference/digests.py",
    revision="2026-12-03",
    verified_on=VERIFIED_ON,
    verdict=_PERMITTED,
    note=(
        "the per-file digests the Hub publishes for the pinned commit are recorded at "
        "download and checked by the integrity check; safetensors weights only"
    ),
)


def apache_card(model_id: str, revision: str) -> Evidence:
    """The model card's ``license: apache-2.0`` metadata, read at the pinned commit."""
    return Evidence(
        source=f"https://huggingface.co/{model_id}/blob/{revision}/README.md",
        revision=revision,
        verified_on=VERIFIED_ON,
        verdict=_PERMITTED,
        license="Apache-2.0",
        note="the model card's license metadata at the pinned commit",
    )


def hub_publisher(model_id: str, revision: str) -> Evidence:
    """That the pinned commit is in the publisher's own repository."""
    return Evidence(
        source=f"https://huggingface.co/{model_id}/tree/{revision}",
        revision=revision,
        verified_on=VERIFIED_ON,
        verdict=_PERMITTED,
        note=f"commit {revision} of {model_id}, read from the Hub",
    )


def _read(
    source: str, revision: str, verdict: EvidenceVerdict, note: str, license: str | None = None
) -> Evidence:
    return Evidence(
        source=source,
        revision=revision,
        verified_on=VERIFIED_ON,
        verdict=verdict,
        license=license,
        note=note,
    )


_SAM2_PAPER: Final = "https://arxiv.org/abs/2408.00714v2"
_SAM2_COMMIT: Final = "393ae336a752d26e68fb9a586e3d4ac14ff1e3c5"
_SAM2_README: Final = (
    f"https://github.com/facebookresearch/sam2/blob/{_SAM2_COMMIT}/README.md#license"
)
_HIERA: Final = "b12b842542ee5c757fcfec8c41f6b56fcbe89b65"


def sam2(model_id: str, revision: str) -> AdmissionEvidence:
    """A SAM 2.1 checkpoint: the publisher's own lineage, released under Apache-2.0."""
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(apache_card(model_id, revision),),
        base_model=(
            _read(
                _SAM2_PAPER,
                "v2",
                _PERMITTED,
                "the image encoder is initialised from MAE pre-trained Hiera, by the same "
                "publisher",
            ),
            Evidence(
                source=f"https://github.com/facebookresearch/hiera/blob/{_HIERA}/README.md#license",
                revision=_HIERA,
                verified_on=VERIFIED_ON,
                verdict=_PERMITTED,
                license="CC-BY-NC-4.0",
                note=(
                    "Hiera's model-zoo weights are CC BY-NC 4.0 (LICENSE.models); Meta, their "
                    "licensor, releases the SAM 2 checkpoints initialised from them under "
                    "Apache-2.0. That the relicensing clears the non-commercial term for SAM 2 "
                    "is a legal judgement: maintainer to confirm"
                ),
                relicensed_by=Relicense(
                    source=_SAM2_README,
                    revision=_SAM2_COMMIT,
                    license="Apache-2.0",
                ),
            ),
        ),
        training_data=(
            _read(
                _SAM2_PAPER,
                "v2",
                _PERMITTED,
                "SA-1B, SA-V and internally licensed video: the publisher's own data or "
                "data licensed to it, and the publisher releases the checkpoints under "
                "Apache-2.0 without attaching dataset terms to them",
            ),
        ),
        runtime_dependencies=RUNTIME,
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision),
            _read(
                _SAM2_README,
                "393ae336a752d26e68fb9a586e3d4ac14ff1e3c5",
                _PERMITTED,
                "the publisher states that the SAM 2 model checkpoints are licensed under "
                "Apache-2.0",
                license="Apache-2.0",
            ),
        ),
        integrity=(HUB_DIGESTS,),
    )


def slimsam(model_id: str, revision: str) -> AdmissionEvidence:
    """SlimSAM: an Apache-2.0 compression of SAM, trained by third parties on SA-1B."""
    readme = (
        "https://github.com/czg1225/SlimSAM/blob/2ddb8f7a8400344b4e64ed32f0197af9007a9aa0/README.md"
    )
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(apache_card(model_id, revision),),
        base_model=(
            _read(
                "https://github.com/facebookresearch/segment-anything/tree/"
                "dca509fe793f601edb92606367a655c15ac00fdf",
                "dca509fe793f601edb92606367a655c15ac00fdf",
                _PERMITTED,
                "pruned and distilled from SAM, whose repository and checkpoints are Apache-2.0",
                license="Apache-2.0",
            ),
        ),
        training_data=(
            _read(
                readme,
                "2ddb8f7a8400344b4e64ed32f0197af9007a9aa0",
                EvidenceVerdict.UNKNOWN,
                "trained on a subset of SA-1B by authors other than its licensor; whether "
                "the SA-1B terms reach weights trained on it has not been resolved",
            ),
        ),
        runtime_dependencies=RUNTIME,
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(hub_publisher(model_id, revision),),
        integrity=(HUB_DIGESTS,),
    )


def sam3(model_id: str, revision: str) -> AdmissionEvidence:
    """SAM 3: weights under the SAM License, which restricts fields of use."""
    license_commit = "a13e358df479a80938c8bfed0e0754bea8fdb277"
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            _read(
                f"https://huggingface.co/api/models/{model_id}/revision/{revision}",
                revision,
                EvidenceVerdict.RESTRICTED,
                "the model card declares license 'other' and access is gated by request; the "
                "LICENSE file at this commit is behind the gate",
                license="SAM License",
            ),
            _read(
                f"https://github.com/facebookresearch/sam3/blob/{license_commit}/LICENSE",
                license_commit,
                EvidenceVerdict.RESTRICTED,
                "the SAM License covers trained model weights and prohibits uses tied to trade "
                "controls, including military, ITAR-regulated and nuclear applications",
                license="SAM License",
            ),
        ),
        base_model=(),
        training_data=(),
        runtime_dependencies=RUNTIME,
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(hub_publisher(model_id, revision),),
        integrity=(HUB_DIGESTS,),
    )


def grounding_dino(model_id: str, revision: str, datasets: str) -> AdmissionEvidence:
    """Grounding DINO: Apache-2.0 weights trained on third-party data of mixed terms."""
    readme = (
        "https://github.com/IDEA-Research/GroundingDINO/blob/"
        "856dde20aee659246248e20734ef9ba5214f5e44/README.md"
    )
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(apache_card(model_id, revision),),
        base_model=(
            _read(
                readme,
                "856dde20aee659246248e20734ef9ba5214f5e44",
                EvidenceVerdict.UNKNOWN,
                "built on a pre-trained Swin image backbone and a BERT text encoder; the "
                "checkpoints and terms those were initialised from have not been reviewed",
            ),
        ),
        training_data=(
            _read(
                readme,
                "856dde20aee659246248e20734ef9ba5214f5e44",
                EvidenceVerdict.UNKNOWN,
                f"trained on {datasets}: third-party datasets under differing terms, one of "
                "them unpublished; not resolved",
            ),
        ),
        runtime_dependencies=(*RUNTIME, TOKENIZERS),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(hub_publisher(model_id, revision),),
        integrity=(HUB_DIGESTS,),
    )
