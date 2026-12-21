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

from visionset.kernel.domain import NVIDIA_CUDA, AdmissionEvidence, Evidence, EvidenceVerdict

VERIFIED_ON: Final = date(2026, 12, 3)

RFDETR_READ_ON: Final = date(2026, 12, 4)
"""When the RF-DETR entries' own sources, and torchvision's metadata, were read."""

LINEAGE_CAVEAT: Final = "data-lineage caveat, not a block"
"""Opens the note of an item permitted because the publisher's explicit permissive
weights licence settles third-party data terms that are silent about trained models.
The docs list every such item as a maintainer-visible caveat."""

_PERMITTED: Final = EvidenceVerdict.PERMITTED
_UNKNOWN: Final = EvidenceVerdict.UNKNOWN


def _pypi(
    name: str,
    version: str,
    license: str,
    stated: str | None = None,
    *,
    note: str = "the license metadata of the version uv.lock pins",
    on: date = VERIFIED_ON,
) -> Evidence:
    """``stated`` is what the metadata says where it is not an SPDX id; ``license``
    is then the SPDX normalisation of it."""
    said = "" if stated is None else f", normalised from '{stated}'"
    return Evidence(
        source=f"https://pypi.org/project/{name}/{version}/",
        revision=version,
        verified_on=on,
        verdict=_PERMITTED,
        license=license,
        note=f"{note}{said}",
    )


TRANSFORMERS: Final = _pypi(
    "transformers", "5.27.1", "Apache-2.0", "Apache 2.0 License", on=date(2026, 12, 20)
)

CUDA: Final = Evidence(
    source="https://pypi.org/project/cuda-toolkit/13.2.2/",
    revision="13.2.2",
    verified_on=VERIFIED_ON,
    verdict=_PERMITTED,
    license="LicenseRef-NVIDIA-Proprietary",
    exception=NVIDIA_CUDA,
    note=(
        "the CUDA wheels torch requires on Linux: the cuda-toolkit meta-package, which ships "
        "no files, and the nvidia-* wheels it and torch name (cuBLAS, cuDNN, NCCL, NVSHMEM, "
        "cuSPARSELt and the rest). Each declares LicenseRef-NVIDIA-Proprietary in its wheel "
        "metadata (cuSPARSELt states 'NVIDIA Proprietary Software') and carries NVIDIA's "
        "licence text. Admitted under the approved NVIDIA CUDA category exception, which "
        "covers a user installing them, not redistributing them"
    ),
)

PILLOW: Final = _pypi("pillow", "13.0.0", "MIT-CMU")

NUMPY: Final = _pypi("numpy", "2.5.3", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0")

RUNTIME: Final[tuple[Evidence, ...]] = (
    TRANSFORMERS,
    _pypi(
        "torch",
        "2.16.0",
        "Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause "
        "AND BSL-1.0 AND ISC AND MIT AND Zlib",
        on=date(2026, 12, 20),
    ),
    _pypi(
        "safetensors",
        "0.8.0",
        "Apache-2.0",
        "License :: OSI Approved :: Apache Software License",
    ),
    _pypi("huggingface-hub", "2.8.0", "Apache-2.0", on=date(2026, 12, 20)),
    PILLOW,
    NUMPY,
    CUDA,
)
"""The libraries a checkpoint is executed with: the model code, the tensor runtime and
its accelerator wheels, the loaders, and the image and array libraries pre- and
post-processing run on. The rest of VisionSet's installed closure is a software
dependency of VisionSet, not of a checkpoint, and is not an admission axis."""

TOKENIZERS: Final = _pypi(
    "tokenizers", "0.23.3", "Apache-2.0", "License :: OSI Approved :: Apache Software License"
)

TORCHVISION: Final = _pypi(
    "torchvision",
    "0.29.2",
    "BSD-3-Clause",
    "BSD",
    note=(
        "the license metadata of the version uv.lock pins; the wheel's LICENSE file is the "
        "BSD 3-Clause License"
    ),
    on=RFDETR_READ_ON,
)
"""What ``RfDetrImageProcessor``, a torchvision-backed processor, resizes and normalises with."""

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


def manifest_integrity(model_id: str, revision: str, *, on: date = VERIFIED_ON) -> Evidence:
    """That the revision's artifact manifest pins every file it is loaded from."""
    name = model_id.replace("/", "--")
    return Evidence(
        source=f"src/visionset/inference/checkpoint_manifests/{name}.json",
        revision=revision,
        verified_on=on,
        verdict=_PERMITTED,
        note=(
            "every file the checkpoint is fetched and loaded from is pinned by size and "
            "SHA-256: an LFS file's from the Hub tree API at the pinned commit, a small "
            "file's computed over its bytes and cross-checked against the commit's git blob "
            "id. Downloads, sizes, readiness and integrity checks all read the manifest"
        ),
    )


def apache_card(
    model_id: str,
    revision: str,
    note: str = "the model card's license metadata at the pinned commit",
    *,
    on: date = VERIFIED_ON,
) -> Evidence:
    """The model card's ``license: apache-2.0`` metadata, read at the pinned commit."""
    return Evidence(
        source=f"https://huggingface.co/{model_id}/blob/{revision}/README.md",
        revision=revision,
        verified_on=on,
        verdict=_PERMITTED,
        license="Apache-2.0",
        note=note,
    )


def hub_publisher(model_id: str, revision: str, *, on: date = VERIFIED_ON) -> Evidence:
    """That the pinned commit is in the publisher's own repository."""
    return Evidence(
        source=f"https://huggingface.co/{model_id}/tree/{revision}",
        revision=revision,
        verified_on=on,
        verdict=_PERMITTED,
        note=f"commit {revision} of {model_id}, read from the Hub",
    )


def _read(
    source: str,
    revision: str,
    verdict: EvidenceVerdict,
    note: str,
    license: str | None = None,
    *,
    on: date = VERIFIED_ON,
) -> Evidence:
    return Evidence(
        source=source,
        revision=revision,
        verified_on=on,
        verdict=verdict,
        license=license,
        note=note,
    )


_SAM2_PAPER: Final = "https://arxiv.org/abs/2408.00714v2"
_SAM2_COMMIT: Final = "2b90b9f5ceec907a1c18123530e92e794ad901a4"
_SAM2_README: Final = (
    f"https://github.com/facebookresearch/sam2/blob/{_SAM2_COMMIT}/README.md#license"
)
_HIERA: Final = "b12b842542ee5c757fcfec8c41f6b56fcbe89b65"


def sam2(model_id: str, revision: str) -> AdmissionEvidence:
    """A SAM 2.1 checkpoint: the publisher's own lineage, released under Apache-2.0."""
    checkpoints_are_apache = _read(
        _SAM2_README,
        _SAM2_COMMIT,
        _PERMITTED,
        "'The SAM 2 model checkpoints, SAM 2 demo code (front-end and back-end), and SAM 2 "
        "training code are licensed under Apache 2.0'; the SAM 2.1 checkpoints are that "
        "suite's release, and no further terms are attached to them",
        license="Apache-2.0",
    )
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(apache_card(model_id, revision),),
        base_model=(
            _read(
                _SAM2_README,
                _SAM2_COMMIT,
                _PERMITTED,
                "the image encoder is initialised from MAE pre-trained Hiera (arXiv "
                "2408.00714v2, appendix); Meta, the licensor of Hiera and of SAM 2, licenses "
                "the SAM 2 checkpoints under Apache-2.0. Hiera's CC BY-NC 4.0 "
                f"(facebookresearch/hiera@{_HIERA} LICENSE.models) is the licence of the "
                "Hiera model-zoo checkpoints that repository distributes, which VisionSet "
                "never fetches; nothing at either source extends it to SAM 2",
                license="Apache-2.0",
            ),
        ),
        training_data=(
            _read(
                _SAM2_PAPER,
                "v2",
                _PERMITTED,
                "SA-1B, SA-V (CC BY 4.0) and internally licensed video: the publisher's own "
                "data or data licensed to it, and the publisher releases the checkpoints "
                "under Apache-2.0 without attaching dataset terms to them",
            ),
            _read(
                _SAM2_PAPER,
                "v2",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the MAE-pre-trained Hiera the encoder is initialised from "
                "is, by strong inference, pre-trained on ImageNet-1K - the paper names MAE "
                "Hiera, and Hiera's released MAE checkpoints are ImageNet-1K ones - whose "
                "terms are for non-commercial research and education and are silent about "
                "trained models; settled by Meta's explicit Apache-2.0 for the checkpoints",
            ),
        ),
        runtime_dependencies=RUNTIME,
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(hub_publisher(model_id, revision), checkpoints_are_apache),
        integrity=(manifest_integrity(model_id, revision),),
    )


def slimsam(model_id: str, revision: str) -> AdmissionEvidence:
    """SlimSAM: an Apache-2.0 compression of SAM, declared so by its own publisher."""
    paper = "https://arxiv.org/abs/2312.05284"
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            apache_card(
                model_id,
                revision,
                "the model card's license metadata at the pinned commit; the publisher, Zigeng "
                "Chen (the paper's first author), declared it in the repository's initial "
                "commit and uploaded the weights himself, and the GitHub README links this "
                "repository as SlimSAM-77's",
            ),
        ),
        base_model=(
            _read(
                "https://github.com/facebookresearch/segment-anything/blob/"
                "dca509fe793f601edb92606367a655c15ac00fdf/README.md#license",
                "dca509fe793f601edb92606367a655c15ac00fdf",
                _PERMITTED,
                "pruned and distilled from SAM-B (the paper's base model); 'The model is "
                "licensed under the Apache 2.0 license'",
                license="Apache-2.0",
            ),
        ),
        training_data=(
            _read(
                paper,
                "v1",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: trained on 10,000 SA-1B images by authors other than "
                "SA-1B's licensor. The SA-1B Dataset Research License grants use of the images "
                "and metadata for non-commercial research only and says nothing of models "
                "trained on them; settled by the publisher's explicit Apache-2.0 for these "
                "weights",
            ),
        ),
        runtime_dependencies=RUNTIME,
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision),
            _read(
                "https://github.com/czg1225/SlimSAM/tree/2ddb8f7a8400344b4e64ed32f0197af9007a9aa0",
                "2ddb8f7a8400344b4e64ed32f0197af9007a9aa0",
                _PERMITTED,
                "the Hub repository is the first author's own (Zigeng Chen, github czg1225, "
                "linked from the card); the GitHub repository's Apache-2.0 LICENSE is the "
                "code's, and its README states no weights licence",
            ),
        ),
        integrity=(manifest_integrity(model_id, revision),),
    )


def sam3(model_id: str, revision: str) -> AdmissionEvidence:
    """SAM 3: weights under the SAM License, which restricts fields of use."""
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            _read(
                f"https://huggingface.co/{model_id}/blob/{revision}/LICENSE",
                revision,
                EvidenceVerdict.RESTRICTED,
                "the SAM License (last updated November 19, 2025) covers the trained model "
                "weights and forbids uses subject to ITAR or prohibited by trade controls, "
                "including military, nuclear and espionage applications; the model card "
                "declares license 'other' and the files are gated by manual approval",
                license="SAM License",
            ),
        ),
        base_model=(),
        training_data=(),
        runtime_dependencies=RUNTIME,
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(hub_publisher(model_id, revision),),
        integrity=(
            _read(
                f"https://huggingface.co/api/models/{model_id}/tree/{revision}",
                revision,
                _UNKNOWN,
                "the Hub withholds the LFS digests of the gated files from a reader without "
                "access, so no manifest pins them",
            ),
        ),
    )


_GDINO_COMMIT: Final = "856dde20aee659246248e20734ef9ba5214f5e44"
_GDINO_REPO: Final = "https://github.com/IDEA-Research/GroundingDINO"
_GDINO_README: Final = f"{_GDINO_REPO}/blob/{_GDINO_COMMIT}/README.md"


def grounding_dino(
    model_id: str, revision: str, datasets: str, backbone: str, release: str
) -> AdmissionEvidence:
    """Grounding DINO: Apache-2.0 in IDEA-Research's own Hub organisation and GitHub release."""
    tag, asset = release.split("/")
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            apache_card(
                model_id,
                revision,
                "the model card's license metadata at the pinned commit, in IDEA-Research's own "
                "Hub organisation; the card was written by the contributors who converted the "
                f"upstream checkpoint, {asset}, a release asset ({tag}, uploaded by the paper's "
                f"first author) of IDEA-Research/GroundingDINO, whose LICENSE at {_GDINO_COMMIT} "
                "is Apache-2.0. Issue #466, asking which licence covers the pretrained weights, "
                "is unanswered and contradicts neither",
            ),
        ),
        base_model=(
            _read(
                "https://github.com/google-research/bert/blob/"
                "eedf5716ce1268e56f0a50264a88cafad334ac61/README.md",
                "eedf5716ce1268e56f0a50264a88cafad334ac61",
                _PERMITTED,
                "the text encoder is bert-base-uncased: 'All code and models are released "
                "under the Apache 2.0 license'",
                license="Apache-2.0",
            ),
            _read(
                "https://github.com/microsoft/Swin-Transformer/tree/"
                "f82860bfb5225915aca09c3227159ee9e1df874d",
                "f82860bfb5225915aca09c3227159ee9e1df874d",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the image backbone is {backbone}, by the upstream config; "
                "the Swin repository's code is MIT, it states no licence for its ImageNet "
                "pre-trained weights, and ImageNet's own terms are for non-commercial research "
                "and education and are silent about trained models; settled by the publisher's "
                "explicit Apache-2.0 for these weights",
            ),
        ),
        training_data=(
            _read(
                _GDINO_README,
                _GDINO_COMMIT,
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: trained on {datasets}. Objects365 is 'available for the "
                "academic purpose only', Flickr30k Entities (in GoldG) is for non-commercial "
                "research and education, and Cap4M, GLIP's pseudo-labelled caption data, was "
                "never published, so no terms for it exist to read; none of the terms read "
                "speaks of trained models, and the publisher's explicit Apache-2.0 for these "
                "weights settles them",
            ),
        ),
        runtime_dependencies=(*RUNTIME, TOKENIZERS),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision),
            _read(
                f"{_GDINO_REPO}/releases/tag/{tag}",
                tag,
                _PERMITTED,
                f"{asset} ({_GDINO_REPO}/releases/download/{tag}/{asset}) is a release asset "
                "of IDEA-Research's own repository, linked from its README's model zoo; the "
                f"repository's LICENSE ({_GDINO_REPO}/blob/{_GDINO_COMMIT}/LICENSE) is "
                "Apache-2.0",
                license="Apache-2.0",
            ),
        ),
        integrity=(manifest_integrity(model_id, revision),),
    )


_RFDETR_COMMIT: Final = "1ca07c78ebb3015804f2e63eec4075fba5925de8"
_RFDETR_README: Final = (
    f"https://github.com/roboflow/rf-detr/blob/{_RFDETR_COMMIT}/README.md#license"
)
_RFDETR_PAPER: Final = "https://arxiv.org/abs/2511.09554v2"
_DINOV2_COMMIT: Final = "7764ea0f912e53c92e82eb78a2a1631e92725fc8"


_RFDETR_APACHE_SIZES: Final = frozenset({"Nano", "Small", "Medium", "Large"})


def _dinov2_backbone() -> Evidence:
    return _read(
        f"https://github.com/facebookresearch/dinov2/blob/{_DINOV2_COMMIT}/README.md#license",
        _DINOV2_COMMIT,
        _PERMITTED,
        "the backbone is initialised from DINOv2 pre-trained weights (arXiv 2511.09554v2, "
        "section 3); 'DINOv2 code and model weights are released under the Apache "
        "License 2.0'",
        license="Apache-2.0",
        on=RFDETR_READ_ON,
    )


def _rfdetr_repository() -> Evidence:
    return _read(
        f"https://github.com/roboflow/rf-detr/blob/{_RFDETR_COMMIT}/LICENSE",
        _RFDETR_COMMIT,
        _PERMITTED,
        "Roboflow's own repository, whose LICENSE is Apache-2.0; the Hub checkpoints are "
        "the transformers-format conversion published in Roboflow's own organisation",
        license="Apache-2.0",
        on=RFDETR_READ_ON,
    )


def rf_detr(model_id: str, revision: str, size: str) -> AdmissionEvidence:
    """An RF-DETR COCO detector: Apache-2.0 in Roboflow's own Hub organisation and README.

    Only the Nano, Small, Medium and Large detection checkpoints are Apache-2.0;
    the README places Atto, Femto, Pico, XL, 2XL and the NAS models under the
    Roboflow Platform Model License, so this builder is for those four alone.

    Raises:
        ValueError: ``size`` is not one of the four.
    """
    if size not in _RFDETR_APACHE_SIZES:
        raise ValueError(f"{size!r} is not an Apache-2.0 RF-DETR detection size")
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            apache_card(
                model_id,
                revision,
                "the model card's license metadata at the pinned commit, in Roboflow's own Hub "
                f"organisation; the publisher's README names {size} among the Apache-2.0 "
                "detection checkpoints (provenance)",
                on=RFDETR_READ_ON,
            ),
        ),
        base_model=(_dinov2_backbone(),),
        training_data=(
            _read(
                _RFDETR_PAPER,
                "v2",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: pre-trained on Objects365 and trained on the COCO 2017 "
                "detection label space (the model card's training data). Objects365 is "
                "'available for the academic purpose only'; COCO's annotations are CC BY 4.0 "
                "and its images are under Flickr's terms of use; neither speaks of trained "
                "models, and the publisher's explicit Apache-2.0 for these weights settles them",
                on=RFDETR_READ_ON,
            ),
        ),
        runtime_dependencies=(*RUNTIME, TORCHVISION),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision, on=RFDETR_READ_ON),
            _read(
                _RFDETR_README,
                _RFDETR_COMMIT,
                _PERMITTED,
                f"the publisher's licence table: 'RF-DETR Nano, Small, Medium and Large "
                f"detection' are Apache 2.0; this is {size}. The same table places Atto, Femto, "
                "Pico, XL and 2XL detection and the NAS models under the Roboflow Platform Model "
                "License (PML 1.0), which no curated entry here is",
                license="Apache-2.0",
                on=RFDETR_READ_ON,
            ),
            _rfdetr_repository(),
        ),
        integrity=(manifest_integrity(model_id, revision, on=RFDETR_READ_ON),),
    )


_RFDETR_SEG_SIZES: Final = frozenset({"Nano", "Small", "Medium", "Large", "XLarge", "2XLarge"})


def rf_detr_seg(model_id: str, revision: str, size: str) -> AdmissionEvidence:
    """An RF-DETR-Seg COCO instance segmenter, Apache-2.0 in every size.

    The README's licence table names RF-DETR-Seg "every size (Nano through
    2XLarge)" Apache 2.0, unlike the detectors, whose XL and 2XL are under the
    Platform Model License; :func:`rf_detr` keeps that exclusion. The deprecated
    ``Preview`` segmenter is not a size here.

    Raises:
        ValueError: ``size`` is not one of the six.
    """
    if size not in _RFDETR_SEG_SIZES:
        raise ValueError(f"{size!r} is not an Apache-2.0 RF-DETR-Seg size")
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            apache_card(
                model_id,
                revision,
                "the model card's license metadata at the pinned commit, in Roboflow's own Hub "
                f"organisation; the publisher's README names every RF-DETR-Seg size, {size} "
                "among them, Apache-2.0 (provenance)",
                on=RFDETR_READ_ON,
            ),
        ),
        base_model=(_dinov2_backbone(),),
        training_data=(
            _read(
                _RFDETR_PAPER,
                "v2",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: pre-trained on Objects365 pseudo-labelled with SAM 2 instance "
                "masks (section 3 and appendix A; the paper names no SAM 2 checkpoint), then "
                "trained on the COCO 2017 label space (the model card's training data). "
                "Objects365 is 'available for the academic purpose only'; COCO's annotations "
                "are CC BY 4.0 and its images are under Flickr's terms of use; neither speaks "
                "of trained models, and the publisher's explicit Apache-2.0 for these weights "
                "settles them",
                on=RFDETR_READ_ON,
            ),
        ),
        runtime_dependencies=(*RUNTIME, TORCHVISION),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision, on=RFDETR_READ_ON),
            _read(
                _RFDETR_README,
                _RFDETR_COMMIT,
                _PERMITTED,
                "the publisher's licence table: 'RF-DETR-Seg, every size (Nano through "
                f"2XLarge)' is Apache 2.0; this is {size}. The PML 1.0 rows of the same table "
                "are detection sizes and the NAS models, none of them a segmenter",
                license="Apache-2.0",
                on=RFDETR_READ_ON,
            ),
            _rfdetr_repository(),
        ),
        integrity=(manifest_integrity(model_id, revision, on=RFDETR_READ_ON),),
    )


SIGLIP2_READ_ON: Final = date(2026, 12, 5)
"""When the SigLIP 2 entry's own sources were read."""

_BIG_VISION_COMMIT: Final = "7f662cea36eedf97ec34719202edfe3f1953de5b"
_SIGLIP2_README: Final = (
    f"https://github.com/google-research/big_vision/blob/{_BIG_VISION_COMMIT}/"
    "big_vision/configs/proj/image_text/README_siglip2.md"
)
_SIGLIP2_PAPER: Final = "https://arxiv.org/abs/2502.14786"


def siglip2(model_id: str, revision: str) -> AdmissionEvidence:
    """A SigLIP 2 image-text dual encoder, in Google's own Hub organisation.

    The card at the pinned commit says Apache-2.0, and that is the weights licence.
    The upstream README licenses software Apache-2.0 and "all other materials" CC
    BY 4.0 without naming the checkpoints; it is recorded as provenance, with no
    licence of its own. WebLI, the training data, was never published.
    """
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            apache_card(
                model_id,
                revision,
                "the model card's license metadata at the pinned commit, in Google's own Hub "
                "organisation, which publishes the transformers-format SigLIP 2 checkpoints "
                "linked from the upstream README (provenance)",
                on=SIGLIP2_READ_ON,
            ),
        ),
        base_model=(
            _read(
                _SIGLIP2_PAPER,
                "v1",
                _PERMITTED,
                "no third-party base: the paper names no external initialisation for either "
                "tower, and the B/16 checkpoints are refined by active data curation (section "
                "2.5) with the SigLIP 2 So400m model, Google's own model from the same release "
                "and under the same terms, as the teacher; the decoder and self-distillation "
                "heads used in training are not part of the released dual encoder",
                on=SIGLIP2_READ_ON,
            ),
        ),
        training_data=(
            _read(
                _SIGLIP2_PAPER,
                "v1",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: trained on WebLI (the model card's training data), Google's "
                "own web image-text collection of 10 billion images, and the teacher of the B/16 "
                "refinement was fine-tuned on the curated dataset of Evans et al. 2024 (section "
                "2.5); neither was published, so no terms for them exist to read, and the "
                "publisher's explicit permissive licence for these weights settles them",
                on=SIGLIP2_READ_ON,
            ),
        ),
        runtime_dependencies=(*RUNTIME, TOKENIZERS, TORCHVISION),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision, on=SIGLIP2_READ_ON),
            _read(
                _SIGLIP2_README,
                _BIG_VISION_COMMIT,
                _PERMITTED,
                "Google's own big_vision repository links the google/siglip2 Hub collection as "
                "the transformers release of these checkpoints. Its licence section reads 'All "
                "software is licensed under the Apache License, Version 2.0' and 'All other "
                "materials are licensed under the Creative Commons Attribution 4.0 International "
                "License'; it names neither for the checkpoints, and either is permissive. The "
                "Hub card at the pinned commit states Apache-2.0 (weights licence)",
                on=SIGLIP2_READ_ON,
            ),
        ),
        integrity=(manifest_integrity(model_id, revision, on=SIGLIP2_READ_ON),),
    )


OWL_READ_ON: Final = date(2026, 12, 5)
"""When the OWLv2 and OWL-ViT entries' own sources were read."""

_SCENIC_COMMIT: Final = "77d19427a71d9fb8318b656d9710d4dfd7af0ba7"
_SCENIC_OWL_README: Final = (
    f"https://github.com/google-research/scenic/blob/{_SCENIC_COMMIT}/"
    "scenic/projects/owl_vit/README.md"
)
_OWLVIT_PAPER: Final = "https://arxiv.org/abs/2205.06230v2"
_OWLV2_PAPER: Final = "https://arxiv.org/abs/2306.09683v3"
_CLIP_COMMIT: Final = "d05afc436d78f1c48dc0dbf8e5980a9d471f35f6"
_COCO_TERMS: Final = (
    "https://github.com/cocodataset/cocodataset.github.io/blob/"
    "5e1c4da72464b1c6f068df0c02c91e3000ea62c4/dataset/termsofuse.htm"
)


def _owl_weights(model_id: str, revision: str, variant: str) -> tuple[Evidence, ...]:
    return (
        apache_card(
            model_id,
            revision,
            "the model card's license metadata at the pinned commit, in Google's own Hub "
            f"organisation; the {variant} checkpoint it converts is listed in the OWL-ViT README "
            "of Google's scenic repository, whose licence section reads 'Both the code and the "
            "model checkpoints are licensed under the Apache 2.0 license' (provenance)",
            on=OWL_READ_ON,
        ),
    )


def _clip_base(size: str) -> Evidence:
    return _read(
        f"https://github.com/openai/CLIP/blob/{_CLIP_COMMIT}/clip/clip.py",
        _CLIP_COMMIT,
        _PERMITTED,
        f"{LINEAGE_CAVEAT}: both towers are initialised from OpenAI's CLIP {size}, whose "
        "weights are published by URL from OpenAI's repository, MIT-licensed "
        f"(https://github.com/openai/CLIP/blob/{_CLIP_COMMIT}/LICENSE). CLIP's model card says "
        "its image-caption training data will not be released and is not meant as the basis "
        "of a commercial model; it states no terms for the trained weights, and the "
        "publisher's explicit Apache-2.0 for these weights settles them",
        license="MIT",
        on=OWL_READ_ON,
    )


def _owl_provenance(model_id: str, revision: str, checkpoint: str) -> tuple[Evidence, ...]:
    return (
        hub_publisher(model_id, revision, on=OWL_READ_ON),
        _read(
            _SCENIC_OWL_README,
            _SCENIC_COMMIT,
            _PERMITTED,
            f"Google's own scenic repository lists {checkpoint} among the public OWL-ViT "
            "checkpoints; its licence section reads 'Both the code and the model checkpoints "
            "are licensed under the Apache 2.0 license', and the repository's LICENSE is "
            "Apache-2.0",
            license="Apache-2.0",
            on=OWL_READ_ON,
        ),
    )


def owlvit(model_id: str, revision: str) -> AdmissionEvidence:
    """OWL-ViT CLIP B/32, in Google's own Hub organisation."""
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=_owl_weights(model_id, revision, "OWL-ViT CLIP ViT-B/32"),
        base_model=(_clip_base("ViT-B/32"),),
        training_data=(
            _read(
                _OWLVIT_PAPER,
                "v2",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: table 1 row 14, OWL-ViT ViT-B/32 with a CLIP backbone, is "
                "detection-trained on Objects365 and Visual Genome at 768 px. Objects365 is "
                "'available for the academic purpose only' and Visual Genome is CC BY 4.0; "
                "neither speaks of trained models, and the publisher's explicit Apache-2.0 for "
                "these weights settles them",
                on=OWL_READ_ON,
            ),
        ),
        runtime_dependencies=(*RUNTIME, TOKENIZERS, TORCHVISION),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=_owl_provenance(
            model_id, revision, "OWLv1 CLIP ViT-B/32 (clip_vit_b32_b0203fc)"
        ),
        integrity=(manifest_integrity(model_id, revision, on=OWL_READ_ON),),
    )


def owlv2(model_id: str, revision: str) -> AdmissionEvidence:
    """OWLv2 CLIP B/16, the self-trained and fine-tuned weight ensemble, from Google."""
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=_owl_weights(model_id, revision, "OWLv2 CLIP B/16 ST/FT ensemble"),
        base_model=(
            _clip_base("ViT-B/16"),
            _read(
                _OWLV2_PAPER,
                "v3",
                _PERMITTED,
                "the pseudo-annotations it self-trains on were made by OWL-ViT CLIP L/14 "
                "(section 3.1), Google's own model, listed as Apache-2.0 in the same scenic "
                "README; it contributes labels, not weights",
                on=OWL_READ_ON,
            ),
        ),
        training_data=(
            _read(
                _OWLV2_PAPER,
                "v3",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: self-trained on OWL-ViT pseudo-annotations of WebLI "
                "(sections 3.1 and 3.2), Google's own web image-text collection of about 10 "
                "billion images, never published, with a label space drawn from LVIS, "
                "Objects365, OpenImages V4 and Visual Genome class names; then fine-tuned on LVIS "
                "base and weight-averaged with the self-trained checkpoint, as the scenic config "
                "names it (owl2-b16-960-st-ngrams-curated-ft-lvisbase-ens-cold-weight-05). LVIS "
                f"annotates COCO images, whose terms ({_COCO_TERMS}) leave image use to the "
                "Flickr Terms of Use. None of the terms read speaks of trained models, and the "
                "publisher's explicit Apache-2.0 for these weights settles them",
                on=OWL_READ_ON,
            ),
        ),
        runtime_dependencies=(*RUNTIME, TOKENIZERS, TORCHVISION),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=_owl_provenance(
            model_id,
            revision,
            "OWLv2 CLIP B/16 ST/FT ens "
            "(owl2-b16-960-st-ngrams-curated-ft-lvisbase-ens-cold-weight-05)",
        ),
        integrity=(manifest_integrity(model_id, revision, on=OWL_READ_ON),),
    )


DFINE_READ_ON: Final = date(2026, 12, 6)
"""When the D-FINE entries' own sources were read."""

_DFINE_COMMIT: Final = "956d1709314c2c6a4df6f34de232054578a7449f"
_DFINE_REPO: Final = f"https://github.com/Peterande/D-FINE/blob/{_DFINE_COMMIT}"
_DFINE_PAPER: Final = "https://arxiv.org/abs/2410.13842"
_DFINE_MAINTAINER: Final = "https://github.com/Peterande/D-FINE/issues/357#issuecomment-5344034723"
_DFINE_CONVERSION_COMMIT: Final = "4abeb50f6e7b5ca7e63f80686cdd74e7b6b03e63"
_PADDLECLAS_COMMIT: Final = "202ac79a99aa368f2c95cb1871bbc11574f685da"
_PPHGNETV2_DOC: Final = (
    f"https://github.com/PaddlePaddle/PaddleClas/blob/{_PADDLECLAS_COMMIT}/"
    "docs/en/models/PP-HGNetV2_en.md"
)

_DFINE_COCO_SIZES: Final[dict[str, str]] = {
    "Small": "s",
    "Medium": "m",
    "Large": "l",
    "XLarge": "x",
}
"""The COCO-only sizes the transformers conversion was published for in one batch,
to the letter of the upstream checkpoint ``dfine_<letter>_coco.pth`` each converts."""


def d_fine(model_id: str, revision: str, size: str) -> AdmissionEvidence:
    """A D-FINE COCO-only detector: Apache-2.0, and no Objects365 in its lineage.

    The upstream maintainers release the ``*_coco.pth`` checkpoints under
    Apache-2.0 and state that the Objects365-derived ``*_obj365.pth`` and
    ``*_obj2coco.pth`` ones are not commercially cleared, so this builder is for
    COCO-only repositories alone.

    Raises:
        ValueError: ``size`` is not one of the COCO-only sizes, or ``model_id``
            names an Objects365-derived repository.
    """
    lowered = model_id.lower()
    if size not in _DFINE_COCO_SIZES or "obj365" in lowered or "obj2coco" in lowered:
        raise ValueError(f"{model_id!r} at size {size!r} is not a COCO-only D-FINE checkpoint")
    checkpoint = f"dfine_{_DFINE_COCO_SIZES[size]}_coco.pth"
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            apache_card(
                model_id,
                revision,
                "the model card's license metadata at the pinned commit, in the ustc-community "
                "Hub organisation (University of Science and Technology of China, the authors' "
                f"institution); the card names COCO train2017 as the training data. {checkpoint} "
                "is among the COCO-only checkpoints the upstream maintainers release under "
                "Apache-2.0 (provenance)",
                on=DFINE_READ_ON,
            ),
        ),
        base_model=(
            _read(
                _PPHGNETV2_DOC,
                _PADDLECLAS_COMMIT,
                _PERMITTED,
                "the HGNetv2 backbone is initialised from PaddleClas's PP-HGNetV2 SSLD stage-1 "
                f"weights ({_DFINE_REPO}/src/nn/backbone/hgnetv2.py); PaddleClas is Apache-2.0 "
                "and the PP-HGNetV2 page attaches no other terms to its weights",
                license="Apache-2.0",
                on=DFINE_READ_ON,
            ),
        ),
        training_data=(
            _read(
                f"{_DFINE_REPO}/README.md",
                _DFINE_COMMIT,
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: {checkpoint} is trained on COCO alone (the README's COCO "
                "table; Objects365 is in no part of it). COCO's annotations are CC BY 4.0 and its "
                "images are under Flickr's terms of use; neither speaks of trained models, and "
                "the publisher's explicit Apache-2.0 for these weights settles them",
                on=DFINE_READ_ON,
            ),
            _read(
                _PPHGNETV2_DOC,
                _PADDLECLAS_COMMIT,
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the stage-1 backbone weights are 'obtained through data "
                "mining and distillation training using ImageNet1k+ImageNet22k'. ImageNet's "
                "terms are for non-commercial research and education and are silent about "
                "trained models; settled by the explicit Apache-2.0 for the checkpoints",
                on=DFINE_READ_ON,
            ),
        ),
        runtime_dependencies=(*RUNTIME, TORCHVISION),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision, on=DFINE_READ_ON),
            _read(
                _DFINE_MAINTAINER,
                "2026-08-19",
                _PERMITTED,
                "a D-FINE collaborator's answer: 'COCO-only checkpoints (*_coco.pth) are also "
                "released by us under Apache-2.0'; the Objects365-derived *_obj365.pth and "
                "*_obj2coco.pth 'should not be considered commercially cleared', and no "
                "curated entry here is one",
                license="Apache-2.0",
                on=DFINE_READ_ON,
            ),
            _read(
                f"{_DFINE_REPO}/README.md",
                _DFINE_COMMIT,
                _PERMITTED,
                "the README's licence note: checkpoints trained or pretrained on Objects365 "
                "'should not be assumed to be commercially cleared under the D-FINE license'; "
                f"the repository's LICENSE is Apache-2.0. {checkpoint} is in its COCO table",
                license="Apache-2.0",
                on=DFINE_READ_ON,
            ),
            _read(
                "https://github.com/huggingface/transformers/blob/"
                f"{_DFINE_CONVERSION_COMMIT}/src/transformers/models/d_fine/"
                "convert_d_fine_original_pytorch_checkpoint_to_hf.py",
                _DFINE_CONVERSION_COMMIT,
                _PERMITTED,
                f"the transformers conversion that produced the Hub checkpoints: it loads "
                f"{checkpoint}, maps it onto DFineForObjectDetection with the 80 COCO labels, "
                "and checks the converted logits and boxes against expected values",
                license="Apache-2.0",
                on=DFINE_READ_ON,
            ),
        ),
        integrity=(manifest_integrity(model_id, revision, on=DFINE_READ_ON),),
    )


UPERNET_READ_ON: Final = date(2026, 12, 6)
"""When the UperNet entries' own sources were read."""

_MMSEG_COMMIT: Final = "f67ef9c128eb2b643beaed8eb518c9fa09eb0912"
_MMSEG_REPO: Final = "https://github.com/open-mmlab/mmsegmentation"
_MMSEG_CONVNEXT: Final = f"{_MMSEG_REPO}/blob/{_MMSEG_COMMIT}/configs/convnext"
_CONVNEXT_COMMIT: Final = "048efcea897d999aed302f2639b6270aedf8d4c8"
_ADE20K_COMMIT: Final = "df5ee67bfe143f3e0cbd5d3929aeeb817a256cbc"

_UPERNET_SIZES: Final = {
    "tiny": (
        "ConvNeXt-T",
        "upernet_convnext_tiny_fp16_512x512_160k_ade20k_20220227_124553-cad485de.pth",
        "convnext-tiny_3rdparty_32xb128-noema_in1k_20220301-795e9634.pth",
    ),
    "base": (
        "ConvNeXt-B",
        "upernet_convnext_base_fp16_512x512_160k_ade20k_20220227_181227-02a24fc6.pth",
        "convnext-base_3rdparty_32xb128-noema_in1k_20220301-2a0ee547.pth",
    ),
}
"""Each curated size: its backbone, the mmsegmentation checkpoint the Hub weights were
converted from, and the ImageNet-1k backbone checkpoint its config initialises from."""


def upernet_convnext(model_id: str, revision: str, size: str) -> AdmissionEvidence:
    """An UperNet ConvNeXt ADE20K semantic segmenter, MIT in OpenMMLab's Hub organisation.

    Only the tiny and base sizes publish ``model.safetensors``; small and large
    publish only ``pytorch_model.bin`` and are not built here.

    Raises:
        ValueError: ``size`` is not one of the curated two.
    """
    if size not in _UPERNET_SIZES:
        raise ValueError(f"{size!r} is not a curated UperNet ConvNeXt size")
    backbone, checkpoint, pretrained = _UPERNET_SIZES[size]
    config = f"upernet_convnext_{size}_fp16_512x512_160k_ade20k"
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            Evidence(
                source=f"https://huggingface.co/{model_id}/blob/{revision}/README.md",
                revision=revision,
                verified_on=UPERNET_READ_ON,
                verdict=_PERMITTED,
                license="MIT",
                note=(
                    "the model card's license metadata at the pinned commit, in the openmmlab "
                    "Hub organisation (OpenMMLab, whose members include OpenMMLab maintainers); "
                    "the card says it was written by the Hugging Face team that converted the "
                    f"upstream checkpoint, {checkpoint}, from mmsegmentation's model zoo "
                    "(provenance), and the safetensors file was added by a conversion pull "
                    "request merged into the same repository"
                ),
            ),
        ),
        base_model=(
            _read(
                f"https://github.com/facebookresearch/ConvNeXt/blob/{_CONVNEXT_COMMIT}/README.md",
                _CONVNEXT_COMMIT,
                _PERMITTED,
                f"the backbone is {backbone}, initialised from {pretrained}, mmclassification's "
                "conversion of the official ImageNet-1k ConvNeXt weights, by the mmsegmentation "
                f"config ({_MMSEG_CONVNEXT}/{config}.py and configs/_base_/models/"
                "upernet_convnext.py); the official repository says 'This project is released "
                "under the MIT license'",
                license="MIT",
                on=UPERNET_READ_ON,
            ),
        ),
        training_data=(
            _read(
                f"https://github.com/CSAILVision/ADE20K/blob/{_ADE20K_COMMIT}/README.md#terms",
                _ADE20K_COMMIT,
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: trained 160k iterations on ADE20K's 150-class scene parsing "
                f"split ({config}). The README's terms of use (https://ade20k.csail.mit.edu/terms) "
                "allow the images 'only for non-commercial research and "
                "educational purposes' and license the annotations BSD-3-Clause; neither speaks "
                "of trained models, and the publisher's explicit MIT for these weights settles "
                "them",
                on=UPERNET_READ_ON,
            ),
            _read(
                f"{_MMSEG_CONVNEXT}/README.md",
                _MMSEG_COMMIT,
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the {backbone} backbone was pre-trained on ImageNet-1k (the "
                "README's pre-trained model table). ImageNet's terms are for non-commercial "
                "research and education and are silent about trained models; settled by the "
                "publisher's explicit MIT for these weights",
                on=UPERNET_READ_ON,
            ),
        ),
        runtime_dependencies=(*RUNTIME, TORCHVISION),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision, on=UPERNET_READ_ON),
            _read(
                f"{_MMSEG_CONVNEXT}/README.md",
                _MMSEG_COMMIT,
                _PERMITTED,
                f"the ADE20K table links {checkpoint} as the {config} model, and the transformers "
                "conversion script for UperNet ConvNeXt names the same file for this repository. "
                "mmsegmentation is Apache-2.0, and its LICENSES.md lists only SegFormer and DEST "
                "under other terms, neither of them UperNet or ConvNeXt",
                license="Apache-2.0",
                on=UPERNET_READ_ON,
            ),
        ),
        integrity=(manifest_integrity(model_id, revision, on=UPERNET_READ_ON),),
    )


RTMPOSE_READ_ON: Final = date(2026, 12, 7)
"""When the RTMPose entry's own sources, and ONNX Runtime's metadata, were read."""

_MMPOSE_REPO: Final = "https://github.com/open-mmlab/mmpose"
_RTMPOSE_CHECKPOINT: Final = "rtmpose-m_simcc-coco_pt-aic-coco_420e-256x192-d8dd5ca4_20230127.pth"
_RTMPOSE_CHECKPOINT_SHA256: Final = (
    "929f00f2d84764aa0297decf13a84556642e43cbf5fca8cfb16e7326d92dfd97"
)
_CSPNEXT_PRETRAIN: Final = "cspnext-m_udp-aic-coco_210e-256x192-f2f7d6f6_20230130.pth"
_RTMPOSE_CONFIG: Final = (
    "configs/body_2d_keypoint/rtmpose/coco/rtmpose-m_8xb256-420e_coco-256x192.py"
)

ONNXRUNTIME: Final = _pypi(
    "onnxruntime",
    "1.29.0",
    "MIT",
    "MIT License",
    note=(
        "the license metadata of the version the onnx extra pins exactly; a direct dependency "
        "only - its transitive set (flatbuffers, protobuf, numpy, packaging) is not evaluated"
    ),
    on=RTMPOSE_READ_ON,
)

ONNXRUNTIME_GPU: Final = _pypi(
    "onnxruntime-gpu",
    "1.29.0",
    "MIT",
    "MIT License",
    note=(
        "the license metadata of the CUDA build a user installs in place of onnxruntime to run "
        "on an NVIDIA GPU, at the same version; its cuda and cudnn extras bring the nvidia-* "
        "wheels the CUDA item covers"
    ),
    on=RTMPOSE_READ_ON,
)


def rtmpose(model_id: str, revision: str, source_revision: str) -> AdmissionEvidence:
    """OpenMMLab's RTMPose-m COCO 256x192, as this project's ONNX conversion of it.

    The weights evidence is read at ``source_revision``, the mmpose commit whose
    model zoo links the converted checkpoint; the rest names ``revision``, the
    conversion's content revision, where it describes the converted file.
    """
    tree = f"{_MMPOSE_REPO}/blob/{source_revision}"
    return AdmissionEvidence(
        implementation_license=(
            _read(
                f"{tree}/LICENSE",
                source_revision,
                _PERMITTED,
                "the architecture the graph encodes (CSPNeXt-m and RTMCCHead) and the top-down "
                "pre- and post-processing the driver reimplements from the config "
                f"({_RTMPOSE_CONFIG}) are mmpose's; its LICENSE at the tree root is Apache-2.0. "
                "The graph is run by ONNX Runtime (runtime dependencies)",
                license="Apache-2.0",
                on=RTMPOSE_READ_ON,
            ),
        ),
        weights_license=(
            _read(
                f"{tree}/configs/body_2d_keypoint/rtmpose/coco/rtmpose_coco.md",
                source_revision,
                _PERMITTED,
                f"the model zoo page at the pinned commit links {_RTMPOSE_CHECKPOINT} as the "
                "rtmpose-m COCO 256x192 checkpoint (AP 0.746), published by OpenMMLab on "
                "download.openmmlab.com. No licence text specific to the checkpoint exists in "
                "what was read: the model zoo page, the metafile, the config and "
                "projects/rtmpose/README.md carry none. The licence recorded is the "
                "repository's declared one - its README says 'This project is released under "
                "the Apache 2.0 license' and its LICENSE is Apache-2.0 - taken to cover the "
                "checkpoints OpenMMLab publishes from it; no statement that it does, or does "
                "not, was found",
                license="Apache-2.0",
                on=RTMPOSE_READ_ON,
            ),
        ),
        base_model=(
            _read(
                f"{tree}/projects/rtmpose/README.md",
                source_revision,
                _PERMITTED,
                f"the CSPNeXt-m backbone is initialised from {_CSPNEXT_PRETRAIN} (the config's "
                "init_cfg), OpenMMLab's own UDP pretraining, listed in the README's CSPNeXt "
                "AIC+COCO table in the same Apache-2.0 repository",
                license="Apache-2.0",
                on=RTMPOSE_READ_ON,
            ),
        ),
        training_data=(
            _read(
                f"{tree}/{_RTMPOSE_CONFIG}",
                source_revision,
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the pose head is trained on COCO alone - the config's "
                "CocoDataset reads person_keypoints_train2017.json, and the model zoo page lists "
                "the checkpoint under COCO. COCO's annotations are CC BY 4.0 and its images are "
                "under Flickr's terms of use; neither speaks of trained models. The verdict "
                "rests on the "
                "repository's declared Apache-2.0 (weights licence), not on a licence text for "
                "the checkpoint, which does not exist",
                on=RTMPOSE_READ_ON,
            ),
            _read(
                f"{tree}/projects/rtmpose/README.md",
                source_revision,
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the backbone's pretraining, {_CSPNEXT_PRETRAIN}, used AI "
                "Challenger together with COCO (the README's 'AIC+COCO' pretrained-model "
                "table). AI Challenger is understood to be released for non-commercial research "
                "only, a belief not checked against any terms: AI Challenger's terms were not "
                "read at all, because the challenge site that published them no longer serves "
                "them. The head was not trained on it. The verdict is permitted with this caveat "
                "on the strength of the repository's declared Apache-2.0 alone; a user whose "
                "policy excludes AI Challenger lineage should not use this model",
                on=RTMPOSE_READ_ON,
            ),
        ),
        runtime_dependencies=(ONNXRUNTIME, ONNXRUNTIME_GPU, CUDA, PILLOW, NUMPY),
        redistribution=(
            _read(
                f"{tree}/LICENSE",
                source_revision,
                _PERMITTED,
                "the ONNX graph is a derivative of the Apache-2.0 checkpoint, redistributed by "
                "this project from its model host (src/visionset/inference/pinned_artifacts.py). "
                "Section 4 permits distributing 'Derivative Works thereof in any medium' with a "
                "copy of the licence and prominent notices of the changes; the change is the "
                "conversion to ONNX, stated in the manifest's conversion record",
                license="Apache-2.0",
                on=RTMPOSE_READ_ON,
            ),
        ),
        provenance=(
            _read(
                f"src/visionset/inference/checkpoint_manifests/{model_id.replace('/', '--')}.json",
                revision,
                _PERMITTED,
                f"published by Robomous as a conversion of OpenMMLab's {_RTMPOSE_CHECKPOINT} "
                f"(SHA-256 {_RTMPOSE_CHECKPOINT_SHA256}), at mmpose commit {source_revision}: a "
                "hand-written port of the CSPNeXt-m backbone and RTMCCHead loads the checkpoint's "
                "state dict strictly and is exported with torch.onnx to one opset-17 graph "
                "taking a normalised RGB 256x192 crop and answering the two SimCC vectors, with "
                "no decoding in the graph. The conversion record names the checkpoint, the tool "
                "and the exporter, scripts/pose_models/rtmpose/export.py, which reproduced the "
                "pinned file byte for byte from the checkpoint on 2026-12-07 on Linux x86_64 "
                "with Python 3.11, torch 2.15.0+cpu and onnx 1.23.2; other environments were "
                "not checked",
                on=RTMPOSE_READ_ON,
            ),
            _read(
                f"{tree}/configs/body_2d_keypoint/rtmpose/coco/rtmpose_coco.yml",
                source_revision,
                _PERMITTED,
                f"the metafile's Weights for {_RTMPOSE_CONFIG} is "
                "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/"
                f"{_RTMPOSE_CHECKPOINT}, "
                "the file the conversion read",
                on=RTMPOSE_READ_ON,
            ),
        ),
        integrity=(
            _read(
                f"src/visionset/inference/checkpoint_manifests/{model_id.replace('/', '--')}.json",
                revision,
                _PERMITTED,
                "the conversion's one file is pinned by size and SHA-256. A file already on disk "
                "is kept by a download only when both match, and fetched again otherwise; a "
                "fetched file streams to a partial file and is kept only when both match; an "
                "integrity check re-reads it against the same digest",
                on=RTMPOSE_READ_ON,
            ),
        ),
    )


TIPSV2_READ_ON: Final = date(2026, 12, 10)
"""When the TIPSv2 DPT entry's own sources were read."""

_TIPS_COMMIT: Final = "bf10a73765b048edfbfcdf1f7e6ca8292542baae"
_TIPS_README: Final = f"https://github.com/google-deepmind/tips/blob/{_TIPS_COMMIT}/README.md"
_TIPSV2_PAPER: Final = "https://arxiv.org/abs/2604.12012v1"
_TIPSV2_B14: Final = "google/tipsv2-b14"
_TIPSV2_B14_REVISION: Final = "ed1e4dc6b74bf3935ae099e9d5eb30fa96528454"
_TIPSV2_G14: Final = "google/tipsv2-g14"
_TIPSV2_G14_REVISION: Final = "3b894860ec66202924d6938cfc6c4a7b780e19e1"
_NYU_DEPTH_V2: Final = "https://cs.nyu.edu/~fergus/datasets/nyu_depth_v2.html"


def tipsv2_dpt(model_id: str, revision: str) -> AdmissionEvidence:
    """TIPSv2 B/14 with its DPT heads, in Google's own Hub organisation.

    The card at the pinned commit says Apache-2.0. The repository also holds
    remote code, which is never fetched: ``transformers`` runs the checkpoint
    with its own ``tipsv2_dpt`` classes, and the manifest lists no code file.
    """
    return AdmissionEvidence(
        implementation_license=(TRANSFORMERS,),
        weights_license=(
            apache_card(
                model_id,
                revision,
                "the model card's license metadata at the pinned commit, and its License section "
                "'Apache 2.0', in Google's own Hub organisation, which publishes the TIPSv2 "
                "checkpoints linked from the upstream README (provenance); the one "
                "model.safetensors holds the B/14 vision backbone and the depth, normals and "
                "segmentation heads",
                on=TIPSV2_READ_ON,
            ),
        ),
        base_model=(
            Evidence(
                source=f"https://huggingface.co/{_TIPSV2_B14}/blob/{_TIPSV2_B14_REVISION}/README.md",
                revision=_TIPSV2_B14_REVISION,
                verified_on=TIPSV2_READ_ON,
                verdict=_PERMITTED,
                license="Apache-2.0",
                note=(
                    "the heads sit on the frozen TIPSv2 B/14 backbone, Google's own, whose card "
                    "states Apache-2.0; the paper (appendix A.7) obtains B/14 by patch-level "
                    "distillation from TIPSv2 g/14"
                ),
            ),
            Evidence(
                source=f"https://huggingface.co/{_TIPSV2_G14}/blob/{_TIPSV2_G14_REVISION}/README.md",
                revision=_TIPSV2_G14_REVISION,
                verified_on=TIPSV2_READ_ON,
                verdict=_PERMITTED,
                license="Apache-2.0",
                note="the distillation teacher, TIPSv2 g/14, Google's own, whose card states "
                "Apache-2.0",
            ),
        ),
        training_data=(
            _read(
                _TIPSV2_PAPER,
                "v1",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the backbone was trained on a filtered 116M-image subset of "
                "WebLI, Google's own web collection, never published, with alt-text and synthetic "
                "captions from PaliGemma and Gemini (sections 3.5 and 4.1). Google is the "
                "licensor of both captioning models and publishes these weights under "
                "Apache-2.0, as Meta does SAM 2.1 over its own Hiera; no terms for the data "
                "exist to read",
                on=TIPSV2_READ_ON,
            ),
            _read(
                _NYU_DEPTH_V2,
                "2026-12-10",
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the depth and normals heads were trained on NYU Depth V2 "
                "(the model card), indoor Kinect captures whose depth 'values ... are in "
                "meters'. The dataset page states no licence or terms, only a request to cite "
                "the ECCV 2012 paper; settled by the publisher's explicit Apache-2.0",
                on=TIPSV2_READ_ON,
            ),
            _read(
                f"https://github.com/CSAILVision/ADE20K/blob/{_ADE20K_COMMIT}/README.md#terms",
                _ADE20K_COMMIT,
                _PERMITTED,
                f"{LINEAGE_CAVEAT}: the segmentation head in the same file, which the depth "
                "driver never runs, was trained on ADE20K's 150 classes (the model card); its "
                "images are 'only for non-commercial research and educational purposes', "
                "silent about trained models",
                on=TIPSV2_READ_ON,
            ),
        ),
        runtime_dependencies=(*RUNTIME, TORCHVISION),
        redistribution=(FETCHED_BY_THE_USER,),
        provenance=(
            hub_publisher(model_id, revision, on=TIPSV2_READ_ON),
            _read(
                _TIPS_README,
                _TIPS_COMMIT,
                _PERMITTED,
                "Google DeepMind's own tips repository links the google/tipsv2 Hub collection, "
                "which lists google/tipsv2-b14-dpt, as where the TIPSv2 models are, and links a "
                "notebook running the DPT depth, normals and segmentation heads. Its licence "
                "section: 'All software is licensed under the Apache License, Version 2.0' and "
                "'All other materials are licensed under the Creative Commons Attribution 4.0 "
                "International License', without naming the checkpoints. Recorded as provenance "
                "with no licence of its own: the weights licence rests on the Hub card alone",
                on=TIPSV2_READ_ON,
            ),
        ),
        integrity=(manifest_integrity(model_id, revision, on=TIPSV2_READ_ON),),
    )


def tipsv2_dpt_depth(model_id: str, revision: str) -> Evidence:
    """That the checkpoint's depth head answers metres, read at the pinned commit."""
    return _read(
        f"https://huggingface.co/{model_id}/blob/{revision}/config.json",
        revision,
        _PERMITTED,
        "config.json declares min_depth 0.001, max_depth 10.0 and num_depth_bins 256: the head "
        "answers a normalised weighted mean of 256 bin centres spaced linearly between those "
        "bounds, so every value lies in [0.001, 10] by construction. That the unit is metres is "
        "an inference, not the publisher's statement: the card says the head was trained on NYU "
        "Depth V2, whose depth maps are Kinect z-depth in metres, the bounds match that range, "
        "and transformers documents the post-processed output as depth in meters",
        on=TIPSV2_READ_ON,
    )
