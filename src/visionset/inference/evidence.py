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
    "transformers", "5.26.0", "Apache-2.0", "Apache 2.0 License", on=date(2026, 12, 6)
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
    _pypi("pillow", "13.0.0", "MIT-CMU"),
    _pypi("numpy", "2.5.3", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"),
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
