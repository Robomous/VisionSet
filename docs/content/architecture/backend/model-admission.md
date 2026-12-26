# model admission

Whether a checkpoint may be offered in a curated list is decided per exact revision, from
evidence recorded axis by axis, by one kernel function. What a checkpoint is - its files, its
digests, the questions it was verified to answer - is one immutable manifest. Both are kernel
values: [`kernel/domain/admission.py`](../../../../src/visionset/kernel/domain/admission.py) and
[`kernel/domain/artifact.py`](../../../../src/visionset/kernel/domain/artifact.py).

Admission answers one of the four questions
[a model is offered as tuples, never as sets](../decisions/a-model-is-offered-as-tuples-never-as-sets.md)
keeps apart. It is never derived from compatibility, from the runtime or from the weights being
present, and none of those is derived from it.

## The policy

A checkpoint is **admitted** only when every axis below is permitted. One restricted axis
**denies** it. Any axis that is unknown, or that has nothing recorded, leaves it **pending**:
uncertainty is never approval. A checkpoint nobody recorded evidence for - a typed-in model id,
an existing connection, an entry a driver installed from elsewhere declares without evidence -
is **unreviewed**.

| Axis | What is read |
| --- | --- |
| `implementation_license` | The code that runs the checkpoint |
| `weights_license` | The checkpoint's own weights, read at the checkpoint's revision |
| `base_model` | Terms a base model or a distillation teacher passes down |
| `training_data` | The data the weights were trained on: its terms and lineage |
| `runtime_dependencies` | The libraries the checkpoint runs on, at the versions pinned |
| `redistribution` | Whether the artifact may be redistributed in the form it is served |
| `provenance` | Who published the artifact, and that the pinned revision is theirs |
| `integrity` | How the artifact's bytes are checked |

Each piece of evidence states its source, the revision of that source that was read, the date
it was read, a verdict (`permitted`, `restricted` or `unknown`) and, where the source states
one, the licence. Every axis is a required field and none is filled in from another, so **a
repository's code licence is never read as its weights' licence**: a permissive implementation
beside a weights axis with nothing on it is pending.

The recorded verdict is not trusted over the licence it was recorded for. On the three licence
axes, and on any axis where a licence is recorded, the licence is classified as well and the
stricter answer wins:

- **Permitted**: Apache-2.0, MIT, MIT-CMU, BSD-1-Clause, BSD-2-Clause, BSD-3-Clause, 0BSD, ISC,
  BSL-1.0, Zlib, CC0-1.0, and Apache-2.0 WITH LLVM-exception. Before matching, parentheses are dropped, runs of whitespace
  become one space and the result is case-folded; nothing else is normalised, so `Apache 2.0`
  or a full-width spelling stays unknown.
- **Restricted**: strong and weak copyleft (GPL, AGPL, LGPL, EUPL, OSL), business-source and
  SSPL, non-commercial, share-alike and no-derivatives Creative Commons licences, and
  use-restricted model licences (OpenRAIL, Llama, Gemma). A custom licence that restricts use,
  such as the SAM License, is recorded as restricted by the person who read it.
- **Unknown**: everything else, including the Hub's `other`, a name that is not an SPDX
  identifier (`Apache 2.0`), and a missing licence.
- **One category exception**, on the `runtime_dependencies` axis only: an item marked
  `exception: "nvidia-cuda"` whose licence is `LicenseRef-NVIDIA-Proprietary` is permitted, and
  the mark is refused unless the item was read from an `nvidia-*` or `cuda-*` package on PyPI. It
  admits NVIDIA's CUDA wheels as a library a user installs, and nothing else: the same mark on any
  other axis, or beside any other licence, permits nothing.

An SPDX expression is permitted only when every term is, whichever operator joins them.
Weights-licence evidence read at a revision other than the checkpoint's is stale and counts as
unknown, and evidence dated in the future is refused. Dataset terms are not assumed to attach to weights, and are not assumed not to: the
training-data axis records what was actually read, and the next rule says how it is weighed.

```mermaid
flowchart TD
    E["Evidence per axis<br/>source, revision, date, verdict, licence"] --> C{"Licence axis, or a<br/>licence recorded?"}
    C -->|yes| L["Classify the licence;<br/>the stricter answer wins"]
    C -->|no| V["Recorded verdict"]
    L --> A["Axis verdict:<br/>strictest item, unknown if none"]
    V --> A
    A --> R{"Any axis restricted?"}
    R -->|yes| D["denied"]
    R -->|no| U{"Any axis unknown?"}
    U -->|yes| P["pending"]
    U -->|no| AD["admitted"]
    AD --> CU["May appear in a curated offering,<br/>and may be the form's default"]
    P --> RUN["Still runs as a connection<br/>somebody configures"]
    D --> RUN
```

### The publisher's weights licence settles silent data terms

Admission is judged on the licence of the weights as their publisher releases them in the
official repository - the publisher's own Hub organisation or account, or its own GitHub
repository's releases. A permissive licence there (Apache-2.0, MIT, the BSD family, CC0-1.0 and
the rest of the list above) that the publisher states for the weights settles the terms of
third-party pre-training and training data **that say nothing about trained models**: ImageNet,
Objects365, Flickr30k, SA-1B and the like, whose terms govern using the images and annotations.
Those items are recorded as `permitted`, and their note opens with `data-lineage caveat, not a
block`, naming the dataset and its terms; each one is listed under
[maintainer-visible caveats](#maintainer-visible-caveats). They are never silently dropped.

The rule does not reach further than that:

- data terms that **do** speak of trained models - a licence that restricts a model's use or
  attaches to its outputs - are recorded as `restricted` or `unknown`, and block as before;
- a licence that governs the weights themselves, as the SAM License does SAM 3's, is the weights
  licence, not data lineage;
- the permissive licence has to be the publisher's, for these weights, at the pinned revision; a
  repository's code licence alone, or a third party's re-upload, is not one.

### A licence of a related artifact is not this artifact's licence

Each axis records the terms that govern the exact artifact. A licence that governs a different
artifact - the same architecture's separately distributed weights, say - is cited in the note
where it explains a lineage, and is never transferred to every model that shares the
architecture or the lineage. Moving it the other way is the same rule: a permissive licence of
a related artifact is not read as this one's.

SAM 2.1 is the case that needed reading. Its image encoder was initialised from MAE pre-trained
Hiera (the SAM 2 paper, arXiv 2408.00714v2, appendix). Hiera's repository licenses its code under
Apache-2.0 and the model-zoo checkpoints it distributes under CC BY-NC 4.0 (`LICENSE.models`), and
says so of "the model weights" of that repository and nothing wider. Meta, the licensor of both,
states in the SAM 2 repository that "the SAM 2 model checkpoints ... are licensed under Apache
2.0", and the Hub repositories of the four SAM 2.1 checkpoints declare `apache-2.0` at their pinned
commits. Nothing at either source attaches further terms to the SAM 2.1 checkpoints, which
VisionSet fetches, and VisionSet never fetches a Hiera model-zoo checkpoint. So the four are
admitted on that evidence, with the Hiera licence cited in the `base_model` note rather than
recorded as the checkpoints' licence. The MAE pre-training of that Hiera encoder was, by strong
inference, on ImageNet-1K: the paper names MAE Hiera, and the MAE checkpoints Hiera releases are
ImageNet-1K ones. That is third-party data lineage like Grounding DINO's, settled the same way, and
listed among the caveats.

### Runtime dependencies: what executes the checkpoint

Model admission is not VisionSet's software-dependency licensing. The `runtime_dependencies` axis
covers the libraries a checkpoint is executed with, at the versions `uv.lock` pins: `transformers`,
`torch`, `safetensors` and `huggingface-hub` (and `tokenizers` for Grounding DINO, `torchvision`
for RF-DETR, D-FINE, UperNet and TIPSv2 DPT), Pillow
(MIT-CMU) and numpy (an expression that includes CC0-1.0) for pre- and post-processing, and the
CUDA wheels `torch` installs on Linux. RTMPose runs on ONNX Runtime instead: `onnxruntime` and
`onnxruntime-gpu` 1.29.0, both MIT on PyPI, plus Pillow, numpy and the CUDA libraries the GPU build
loads. Those wheels (the `cuda-toolkit` meta-package and the
`nvidia-*` packages, cuBLAS, cuDNN, NCCL, NVSHMEM, cuSPARSELt and the rest) declare
`LicenseRef-NVIDIA-Proprietary` in their wheel metadata and are permitted under the approved
category exception. The browser model's axis covers `onnxruntime-web`. Where PyPI states a licence
as prose or a classifier, the recorded SPDX id is a normalisation of it and the note says so.

**Redistributing CUDA is not covered by the exception**, and VisionSet does not do it today:

- the wheel VisionSet publishes contains no CUDA library; a user's installer fetches them from PyPI;
- every image under `docker/` is a development image a person builds on their own machine, and
  CI builds the api image with `load: true` and pushes nothing. `api-gpu.Dockerfile` starts from
  `pytorch/pytorch:2.16.0-cuda13.2-cudnn9-runtime`, which the builder pulls under NVIDIA's terms,
  and strips the lock's own `nvidia-*`, `cuda-*` and `triton` wheels so the base image's copy is
  the only one; `install-runtime.sh cpu` installs CPU torch and leaves those wheels out.

An image or archive VisionSet itself published with CUDA inside would be redistribution, and would
have to meet NVIDIA's conditions, read on 2026-12-03 in the wheels' own licence files and NVIDIA's
published texts: the CUDA Toolkit EULA and the cuDNN licence allow distributing only the files they
list as distributable (Attachment A; cuDNN's runtime libraries), only inside an application with
material additional functionality, accessed only by that application, under terms at least as
protective as NVIDIA's and never under an open-source licence; an image derived from NVIDIA's own
containers falls under the NVIDIA Deep Learning Container License, which treats hosting a container
for third parties as distribution. NCCL's bundled licence text is BSD-3-Clause style although its
metadata says `LicenseRef-NVIDIA-Proprietary`.

The rest of VisionSet's installed closure is its own dependency set, not an axis of any model, and
a maintainer's matter. Read on 2026-12-03 in the installed metadata, it is permissive throughout
except for three licences the policy does not name: `tqdm` (`MPL-2.0 AND MIT`, a file-level
copyleft), `typing-extensions` (`PSF-2.0`) and `regex` (`Apache-2.0 AND CNRI-Python`).

### Redistribution: what the axis records today

For every server-side curated entry but one, the `redistribution` axis records
the same item, `FETCHED_BY_THE_USER` in `inference/evidence.py`. It says that VisionSet bundles and
redistributes no weights, and that a user fetches them from the publisher at the pinned commit. It
is recorded as permitted, with no licence. It describes how VisionSet distributes, and it is not a
reading of whether the publisher's terms let anyone redistribute the weights; nothing records that
per checkpoint. The exception is `robomous/rtmpose-m-coco-256x192`. This project serves that ONNX
conversion from its own model host, so its axis records Apache-2.0 section 4 as read at the mmpose
commit. That Apache-2.0 is the repository's declared licence, taken to cover the checkpoints
OpenMMLab publishes from it; no licence text specific to the checkpoint was found. The browser
model `robomous/efficient-sam-ti` is served from the same host. Its evidence declines the same
inference, and does not read its source repository's Apache-2.0 as the weights' licence, so its
axis is unknown, because redistribution rests on a weights licence the source does not state, and
it is pending. No release artifact carries weights: the no-bundled-weights tests refuse a weight suffix in
the repository, in a wheel and in an npm package. Shipping weights inside one would need each
checkpoint's redistribution terms read first, and these records do not hold them.

## Curating, offering and running are three things

Curated entries are still declared by the driver that runs them, as `CuratedModel` on its
`curated` member; there is no second registry. Each entry now carries its `evidence`, and its
`admission` is derived from it at the entry's own revision.

- **Running is never gated by admission.** A connection somebody configured keeps working
  whatever the verdict on its checkpoint, and a typed-in model id is unreviewed, not refused.
  Admission decides what VisionSet *offers*, not what a person may run.
- **A new entry is admitted or not curated.** The one entry that shipped before this policy
  and is not admitted, SAM 3, is named with its verdict in an exception list in
  `tests/inference/test_curated_admission.py`; every other curated entry must be admitted, and
  nothing is added to that list.
- **An admitted entry has an artifact manifest.** Its `integrity` axis is permitted exactly when
  a [backend manifest](#backend-checkpoint-manifests) pins its files, and a test holds every
  curated entry to that, so a checkpoint whose bytes cannot be pinned is never admitted.
- **The default must be admitted and ungated.** The model the connection form opens on is
  checked by a test against these verdicts.
- **A gated model may be curated and may never be the default**, as
  [the curating rules](inference.md#four-rules-for-curating-one) state. Being gated says how
  weights are fetched, not whether their terms are permissive: the gated SAM 3 entry is listed,
  and its admission is recorded as denied.
- **An entry that is not admitted is listed and flagged.** Each curated entry on the wire
  carries `admission` (`state` and `reason`); the New model dialog badges a pending or
  unreviewed entry, disables a denied one with its reason, and never opens on one that is not
  admitted. A connection already made from a denied entry is untouched.

### Verdicts recorded today

Read on 2026-12-03; the RF-DETR and RF-DETR-Seg entries on 2026-12-04; the SigLIP 2, OWLv2 and
OWL-ViT entries on 2026-12-05; the D-FINE and UperNet entries on 2026-12-06; the RTMPose entry on
2026-12-07; the TIPSv2 DPT entry on 2026-12-10. The evidence itself is in
[`inference/evidence.py`](../../../../src/visionset/inference/evidence.py) for the server-side
drivers and in the browser manifest for EfficientSAM-Ti; a test holds this table to it. The
sources behind each verdict are in the next table.

| Checkpoint | Revision | Runs in | Admission | What decides it |
| --- | --- | --- | --- | --- |
| `facebook/sam2.1-hiera-tiny` | `de431c4043854a71d8101e17995dfe596bf101a5` | server | admitted | Apache-2.0 checkpoints, stated by Meta, the licensor of the base model too; the publisher's own data; every file pinned by a manifest |
| `facebook/sam2.1-hiera-small` | `ee5bba1d82bb8749febdf90f45e84b687142ba03` | server | admitted | as above |
| `facebook/sam2.1-hiera-base-plus` | `b7320756a13354e7530a63935656d35b2f91a290` | server | admitted | as above; the form's default |
| `facebook/sam2.1-hiera-large` | `665f8e2ad61cf5f53d65644ff27c8ee525124610` | server | admitted | as above |
| `Zigeng/SlimSAM-uniform-77` | `79c09c1ce6b4ae51f00634ed171d9b8e888f6911` | server | admitted | Apache-2.0 declared by the publisher, the paper's first author, in the repository's initial commit; base model SAM-B Apache-2.0; SA-1B lineage a caveat; every file pinned by a manifest |
| `facebook/sam3` | `3c879f39826c281e95690f02c7821c4de09afae7` | server | denied | weights under the SAM License, which forbids ITAR, military, nuclear and espionage uses; integrity also unknown, as the Hub withholds the gated files' digests |
| `IDEA-Research/grounding-dino-tiny` | `a2bb814dd30d776dcf7e30523b00659f4f141c71` | server | admitted | Apache-2.0 in IDEA-Research's own Hub organisation, converted from a release asset of its Apache-2.0 GitHub repository; Swin/ImageNet, Objects365, Flickr30k and Cap4M lineage a caveat; every file pinned by a manifest |
| `IDEA-Research/grounding-dino-base` | `12bdfa3120f3e7ec7b434d90674b3396eccf88eb` | server | admitted | as tiny; COCO, OpenImages, ODinW-35 and RefCOCO added to the caveat |
| `Roboflow/rf-detr-nano` | `9f201577d9415f0378084748d27e68586e6b3600` | server | admitted | Apache-2.0 in Roboflow's own Hub organisation, and the README of its Apache-2.0 repository names Nano, Small, Medium and Large as the Apache-2.0 detection sizes; DINOv2 backbone Apache-2.0; Objects365 and COCO lineage a caveat; every file pinned by a manifest |
| `Roboflow/rf-detr-small` | `3bdc465063270f99769da5a1b4c00c68bd2d439d` | server | admitted | as nano |
| `Roboflow/rf-detr-medium` | `1b5b672408f86dd38e05dd3cf3f2e0834e545a59` | server | admitted | as nano |
| `Roboflow/rf-detr-large` | `f62f7dd5252b61097cbace33886045816dadbde9` | server | admitted | as nano |
| `Roboflow/rf-detr-seg-nano` | `472badbc863609789ce1f69311244c670bdfd2b9` | server | admitted | Apache-2.0 in Roboflow's own Hub organisation, and the README of its Apache-2.0 repository names every RF-DETR-Seg size, Nano through 2XLarge, Apache-2.0; DINOv2 backbone Apache-2.0; Objects365 (pseudo-labelled with SAM 2 masks) and COCO lineage a caveat; every file pinned by a manifest |
| `Roboflow/rf-detr-seg-small` | `f4dbd7b1421861b638a68ceb50dbde7d64395307` | server | admitted | as seg nano |
| `Roboflow/rf-detr-seg-medium` | `f9bac6edd3c55fb39f765c3425464dccfde0d503` | server | admitted | as seg nano |
| `Roboflow/rf-detr-seg-large` | `ae012d516cf1fedb21df93fb384debe15df68f29` | server | admitted | as seg nano |
| `Roboflow/rf-detr-seg-xlarge` | `f8279a8b62d262ccea3d901485a71a84235c38ae` | server | admitted | as seg nano |
| `Roboflow/rf-detr-seg-xxlarge` | `4a183fe0213deba48a862e16d9e8a69b176cf3df` | server | admitted | as seg nano |
| `google/siglip2-base-patch16-224` | `75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2` | server | admitted | Apache-2.0 in Google's own Hub organisation, linked from the SigLIP 2 README of Google's Apache-2.0 big_vision repository; no third-party base model; WebLI lineage a caveat; every file pinned by a manifest |
| `google/owlv2-base-patch16-ensemble` | `cfd3195ba4ea9592eec887ded089f4c08eff231d` | server | admitted | Apache-2.0 in Google's own Hub organisation, and the OWL-ViT README of Google's Apache-2.0 scenic repository licenses its checkpoints Apache 2.0; CLIP ViT-B/16 base (MIT) a caveat; WebLI pseudo-annotations, LVIS base and COCO-image lineage a caveat; every file pinned by a manifest |
| `google/owlvit-base-patch32` | `cbc355fb364588351c5d51c7f74465e8e7ec6f72` | server | admitted | as OWLv2 base; CLIP ViT-B/32 base; Objects365 and Visual Genome lineage a caveat |
| `ustc-community/dfine-small-coco` | `f79e65b5fbb33ceb9d3ebba042955d7410c608f8` | server | admitted | Apache-2.0 on the model card in the ustc-community organisation; the upstream maintainers release the COCO-only `*_coco.pth` checkpoints under Apache-2.0 and do not clear the Objects365-derived ones; PP-HGNetV2 backbone Apache-2.0; COCO and ImageNet lineage a caveat; every file pinned by a manifest |
| `ustc-community/dfine-medium-coco` | `4ab9f5e466432f4fcf9a9a023da6aa5ecc9c9829` | server | admitted | as small |
| `ustc-community/dfine-large-coco` | `aa8f8211545e4cff5adf52ea512f9ac74a9824ec` | server | admitted | as small |
| `ustc-community/dfine-xlarge-coco` | `ea4f6be7350bbe3c199ec6febc74168346cb5a68` | server | admitted | as small |
| `openmmlab/upernet-convnext-tiny` | `876ffc56b819a829448f7e81e9f8606deef6fb65` | server | admitted | MIT in the `openmmlab` Hub organisation, converted from the Apache-2.0 mmsegmentation model zoo; ConvNeXt backbone MIT; ADE20K and ImageNet-1k lineage a caveat; every file pinned by a manifest |
| `openmmlab/upernet-convnext-base` | `13a9c410ff779f25236a8d24802d2742e4694e9c` | server | admitted | as tiny |
| `google/tipsv2-b14-dpt` | `da81b552538c453432e7a1efea39737c89580424` | server | admitted | Apache-2.0 in Google's own Hub organisation, listed in the TIPSv2 collection the Apache-2.0 google-deepmind/tips README links; the depth head declared in metres by its config (bins from 0.001 to 10 m) and trained on NYU Depth V2; WebLI with PaliGemma and Gemini captions, NYU Depth V2 and ADE20K lineage a caveat; every file pinned by a manifest; the only checkpoint admitted for `depth` |
| `robomous/rtmpose-m-coco-256x192` | `1a921cb472a6` | server | admitted | this project's ONNX conversion of an `open-mmlab/mmpose@759b39c1` checkpoint; Apache-2.0 for the checkpoint, stated by OpenMMLab in the Apache-2.0 mmpose repository at that commit; the head trained on COCO only; CSPNeXt-m backbone pre-trained on AI Challenger and COCO, a caveat; the ONNX file is this project's conversion, pinned by a manifest with the upstream checkpoint's SHA-256 |
| `google/owlvit-large-patch14` | `faf39bb4c1f3ff75544daacd5fd327e9101ecff7` | server | not curated | Apache-2.0 on its card, but the revision publishes only `pytorch_model.bin` (1,735,754,597 bytes) and no `model.safetensors`; safetensors-only loading refuses it before anything is fetched, and no conversion by the publisher exists to pin |
| `robomous/efficient-sam-ti` | `b19782d049c0-843761ca46f4` | browser | pending | no weights licence at the converted source commit; ImageNet-1K and SA-1B training data, research-only terms; redistribution rests on the weights licence |
| `yunyangx/EfficientSAM` `efficient_sam_vitt.pt` | `1cf49585c39567bfc49e991ab8eb31f491ad4877` | server | not curated | weights permitted by the rule above (the first author's own Hub repository, `apache-2.0` since its initial commit); refused on use instead: a pickled `.pt` only, which safetensors-only loading refuses, no better than `sam2.1-hiera-tiny` on either device, and negative points unsupported ([measured](#lightweight-promptable-alternatives-evaluated)) |
| `yunyangx/EfficientSAM` `efficient_sam_vits.pt` | `1cf49585c39567bfc49e991ab8eb31f491ad4877` | server | not curated | as Ti; 2.7x the size of SlimSAM and 2 to 3x slower than SAM 2.1 tiny |
| `ChaoningZhang/MobileSAM` `weights/mobile_sam.pt` | `f706ad9c4eb7f219c00d9050e46328518ffb65d2` | server | not curated, weights licence unknown | the repository states only its code licence (Apache-2.0); the Hub mirrors tag the same bytes `mit` and `apache-2.0` and none is the revision read; a pickled `.pt` loaded by the `mobile_sam` package and timm, with no `transformers` class. The fastest candidate measured, so this is the one a stated weights licence and a safetensors release would change |

### The sources

Each was read on 2026-12-03, at the revision named; the RF-DETR and RF-DETR-Seg rows on 2026-12-04; the SigLIP 2, OWLv2 and OWL-ViT rows on 2026-12-05; the D-FINE and UperNet rows on 2026-12-06; the RTMPose rows on 2026-12-07; the TIPSv2 DPT rows on 2026-12-10.

| Checkpoint | Axis | Source | What it says |
| --- | --- | --- | --- |
| SAM 2.1 (all four) | weights | Hub model card at each pinned commit | `license: apache-2.0`, in Meta's `facebook` organisation |
| SAM 2.1 | base model, provenance | [`facebookresearch/sam2@2b90b9f5` README](https://github.com/facebookresearch/sam2/blob/2b90b9f5ceec907a1c18123530e92e794ad901a4/README.md#license) | "The SAM 2 model checkpoints ... are licensed under Apache 2.0" |
| SAM 2.1 | base model (context) | [`facebookresearch/hiera@b12b8425` README](https://github.com/facebookresearch/hiera/blob/b12b842542ee5c757fcfec8c41f6b56fcbe89b65/README.md) and `LICENSE.models` | code Apache-2.0; "the model weights are licensed under" CC BY-NC 4.0 - Hiera's own model-zoo checkpoints |
| SAM 2.1 | training data | [arXiv 2408.00714v2](https://arxiv.org/abs/2408.00714v2) | SA-1B, SA-V (CC BY 4.0) and internally licensed video; encoder initialised from MAE pre-trained Hiera, by strong inference on ImageNet-1K |
| SlimSAM | weights | [Hub model card at the pinned commit](https://huggingface.co/Zigeng/SlimSAM-uniform-77/blob/79c09c1ce6b4ae51f00634ed171d9b8e888f6911/README.md); [commit history](https://huggingface.co/Zigeng/SlimSAM-uniform-77/commits/main) | `license: apache-2.0`, present since the initial commit `f686aae1`, by the first author, who uploaded the weights; the [GitHub README](https://github.com/czg1225/SlimSAM/blob/2ddb8f7a8400344b4e64ed32f0197af9007a9aa0/README.md) links this repository as SlimSAM-77's and states no weights licence of its own |
| SlimSAM | base model | [`segment-anything@dca509fe` README](https://github.com/facebookresearch/segment-anything/blob/dca509fe793f601edb92606367a655c15ac00fdf/README.md#license) | "The model is licensed under the Apache 2.0 license"; SlimSAM's base is SAM-B |
| SlimSAM | training data | [arXiv 2312.05284](https://arxiv.org/abs/2312.05284), SA-1B Dataset Research License | 10,000 SA-1B images; the licence grants research use of the images and metadata and says nothing of trained models |
| SAM 3 | weights | `LICENSE` in the Hub repository at the pinned commit | the SAM License (updated November 19, 2025) covers trained weights and forbids ITAR-regulated and trade-control-prohibited uses, including military, nuclear and espionage |
| SAM 3 | integrity | Hub tree API at the pinned commit | LFS digests withheld from a reader without access |
| Grounding DINO | weights | Hub model cards at the pinned commits ([tiny](https://huggingface.co/IDEA-Research/grounding-dino-tiny/blob/a2bb814dd30d776dcf7e30523b00659f4f141c71/README.md), [base](https://huggingface.co/IDEA-Research/grounding-dino-base/blob/12bdfa3120f3e7ec7b434d90674b3396eccf88eb/README.md)) | `license: apache-2.0` in IDEA-Research's own Hub organisation; the cards were written by the contributors who converted the upstream checkpoints |
| Grounding DINO | weights, provenance | [`GroundingDINO@856dde20` LICENSE](https://github.com/IDEA-Research/GroundingDINO/blob/856dde20aee659246248e20734ef9ba5214f5e44/LICENSE); release assets [`v0.1.0-alpha/groundingdino_swint_ogc.pth`](https://github.com/IDEA-Research/GroundingDINO/releases/tag/v0.1.0-alpha) (tiny) and [`v0.1.0-alpha2/groundingdino_swinb_cogcoor.pth`](https://github.com/IDEA-Research/GroundingDINO/releases/tag/v0.1.0-alpha2) (base) | the repository is Apache-2.0; the original weights are its release assets, uploaded by the paper's first author and linked from the README's model zoo. [Issue #466](https://github.com/IDEA-Research/GroundingDINO/issues/466), asking which licence covers them, is open and unanswered, and contradicts neither source |
| Grounding DINO | base model | [`google-research/bert@eedf5716` README](https://github.com/google-research/bert/blob/eedf5716ce1268e56f0a50264a88cafad334ac61/README.md); [`microsoft/Swin-Transformer@f82860bf`](https://github.com/microsoft/Swin-Transformer/tree/f82860bfb5225915aca09c3227159ee9e1df874d) | BERT: "All code and models are released under the Apache 2.0 license"; Swin: MIT code, no licence stated for its ImageNet weights |
| Grounding DINO | training data | the upstream README's model-zoo table; [objects365.org](https://www.objects365.org/download.html); [Flickr30k Entities](https://github.com/BryanPlummer/flickr30k_entities) | tiny: O365, GoldG, Cap4M. Objects365 "available for the academic purpose only"; Flickr30k for non-commercial research and education; Cap4M never published |
| RF-DETR (all four) | weights | Hub model card at each pinned commit | `license: apache-2.0`, in Roboflow's own `Roboflow` organisation; `datasets: coco` |
| RF-DETR | provenance | [`roboflow/rf-detr@1ca07c78` README](https://github.com/roboflow/rf-detr/blob/1ca07c78ebb3015804f2e63eec4075fba5925de8/README.md#license) and [LICENSE](https://github.com/roboflow/rf-detr/blob/1ca07c78ebb3015804f2e63eec4075fba5925de8/LICENSE) | "RF-DETR Nano, Small, Medium and Large detection" are Apache 2.0; Atto, Femto, Pico, XL, 2XL detection and the NAS models are under the Roboflow Platform Model License (PML 1.0), and none of those is curated. The repository is Apache-2.0 |
| RF-DETR | base model | [`facebookresearch/dinov2@7764ea0f` README](https://github.com/facebookresearch/dinov2/blob/7764ea0f912e53c92e82eb78a2a1631e92725fc8/README.md#license) | "DINOv2 code and model weights are released under the Apache License 2.0"; the backbone is initialised from DINOv2 pre-trained weights ([arXiv 2511.09554v2](https://arxiv.org/abs/2511.09554v2), section 3) |
| RF-DETR | training data | [arXiv 2511.09554v2](https://arxiv.org/abs/2511.09554v2); the model card | Objects365 pre-training, then the COCO 2017 detection label space. Objects365 "available for the academic purpose only"; COCO annotations CC BY 4.0, images under Flickr's terms of use |
| RF-DETR-Seg (all six) | weights | Hub model card at each pinned commit | `license: apache-2.0`, in Roboflow's own `Roboflow` organisation; `datasets: coco`; `architectures: [RfDetrForInstanceSegmentation]` |
| RF-DETR-Seg | provenance | the same README and LICENSE at `1ca07c78` | "RF-DETR-Seg, every size (Nano through 2XLarge)" is Apache 2.0. The PML 1.0 rows are detection sizes and the NAS models; none is a segmenter. [`src/rfdetr/__init__.py`](https://github.com/roboflow/rf-detr/blob/1ca07c78ebb3015804f2e63eec4075fba5925de8/src/rfdetr/__init__.py) marks `RFDETRSegPreview` deprecated, so `Roboflow/rf-detr-seg-preview` is not curated, and neither is `Roboflow/rf-detr-segmentation`, whose config and weights are byte-identical to the preview's (SHA-256 `9f70cd41...`) |
| RF-DETR-Seg | training data | [arXiv 2511.09554v2](https://arxiv.org/abs/2511.09554v2), section 3 and appendix A; the model card | Objects365 pseudo-labelled with SAM 2 instance masks (no SAM 2 checkpoint named), then COCO 2017. Same terms as the detectors' |
| RF-DETR | runtime | `uv.lock` and torchvision 0.29.2's wheel metadata | as [above](#runtime-dependencies-what-executes-the-checkpoint), plus torchvision (`BSD`, its LICENSE the BSD 3-Clause License), which `RfDetrImageProcessor` resizes and normalises with |
| SigLIP 2 base | weights | [Hub model card at the pinned commit](https://huggingface.co/google/siglip2-base-patch16-224/blob/75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2/README.md) | `license: apache-2.0`, in Google's own `google` organisation; training data WebLI |
| SigLIP 2 | tokenizer | the pinned snapshot's `README.md`, `tokenizer_config.json` and file list | `tokenizer_config.json` declares `tokenizer_class: GemmaTokenizer`, and the tokenizer ships inside the checkpoint repository (`tokenizer.json`, `tokenizer.model`) under its `license: apache-2.0`. No file of the snapshot carries a licence of its own or mentions the Gemma terms of use, so the recorded licence is Apache-2.0 and the Gemma pattern in the restricted list does not apply. Admission is unchanged: it follows the publisher's recorded licence, and this row records that the tokenizer's lineage was read rather than missed |
| SigLIP 2 | provenance | [`google-research/big_vision@7f662cea` SigLIP 2 README](https://github.com/google-research/big_vision/blob/7f662cea36eedf97ec34719202edfe3f1953de5b/big_vision/configs/proj/image_text/README_siglip2.md) | links the `google/siglip2` Hub collection as the transformers release. Its licence section: "All software is licensed under the Apache License, Version 2.0" and "All other materials are licensed under" CC BY 4.0; it names neither for the checkpoints, and both are permissive. The repository is Apache-2.0 |
| SigLIP 2 | base model, training data | [arXiv 2502.14786](https://arxiv.org/abs/2502.14786), sections 2 and 2.5 | no external initialisation named; B/16 refined by active data curation with Google's own SigLIP 2 So400m as teacher, fine-tuned on the curated dataset of Evans et al. 2024; WebLI (10 billion images) never published |
| SigLIP 2 | runtime | `uv.lock` | as [above](#runtime-dependencies-what-executes-the-checkpoint), plus tokenizers (the Gemma tokenizer loads from `tokenizer.json`; neither sentencepiece nor protobuf is imported) and torchvision, which `SiglipImageProcessor` resizes and normalises with |
| OWLv2 base, OWL-ViT base | weights | Hub model cards at the pinned commits ([OWLv2](https://huggingface.co/google/owlv2-base-patch16-ensemble/blob/cfd3195ba4ea9592eec887ded089f4c08eff231d/README.md), [OWL-ViT](https://huggingface.co/google/owlvit-base-patch32/blob/cbc355fb364588351c5d51c7f74465e8e7ec6f72/README.md)) | `license: apache-2.0`, in Google's own `google` organisation, ungated |
| OWLv2, OWL-ViT | provenance | [`google-research/scenic@77d19427` OWL-ViT README](https://github.com/google-research/scenic/blob/77d19427a71d9fb8318b656d9710d4dfd7af0ba7/scenic/projects/owl_vit/README.md) | lists OWLv1 CLIP ViT-B/32 (`clip_vit_b32_b0203fc`) and OWLv2 CLIP B/16 ST/FT ens (`owl2-b16-960-st-ngrams-curated-ft-lvisbase-ens-cold-weight-05`) among the public checkpoints; "Both the code and the model checkpoints are licensed under the Apache 2.0 license". The repository is Apache-2.0 |
| OWLv2, OWL-ViT | base model | [`openai/CLIP@d05afc43`](https://github.com/openai/CLIP/blob/d05afc436d78f1c48dc0dbf8e5980a9d471f35f6/clip/clip.py), its LICENSE and model card | both towers start from OpenAI's CLIP ViT-B/32 (OWL-ViT) or ViT-B/16 (OWLv2), published by URL from an MIT repository; the model card says the training data will not be released and is not meant as the basis of a commercial model, and states no terms for the weights. OWLv2's pseudo-labels were made by OWL-ViT CLIP L/14, Google's own, listed as Apache-2.0 in the scenic README |
| OWL-ViT base | training data | [arXiv 2205.06230v2](https://arxiv.org/abs/2205.06230v2), table 1 row 14 | ViT-B/32 with a CLIP backbone, detection-trained on Objects365 and Visual Genome at 768 px. Objects365 "available for the academic purpose only"; Visual Genome CC BY 4.0 |
| OWLv2 base | training data | [arXiv 2306.09683v3](https://arxiv.org/abs/2306.09683v3), sections 3.1 and 3.2; the scenic config name | self-trained on OWL-ViT pseudo-annotations of WebLI (about 10 billion images, never published), then fine-tuned on LVIS base and weight-averaged with the self-trained checkpoint. LVIS annotates COCO images, which the [COCO terms](https://github.com/cocodataset/cocodataset.github.io/blob/5e1c4da72464b1c6f068df0c02c91e3000ea62c4/dataset/termsofuse.htm) leave to the Flickr Terms of Use |
| OWLv2, OWL-ViT | runtime | `uv.lock` | as [above](#runtime-dependencies-what-executes-the-checkpoint), plus tokenizers (the CLIP tokenizer loads from `vocab.json` and `merges.txt`) and torchvision, which the OWL image processors resize and normalise with |
| D-FINE (all four) | weights | Hub model card at each pinned commit | `license: apache-2.0`, in the `ustc-community` organisation (University of Science and Technology of China, the authors' institution); `datasets: coco`; "D-FINE is trained on COCO (Lin et al. [2014]) train2017"; `architectures: [DFineForObjectDetection]`, 80 labels |
| D-FINE | provenance | [Peterande/D-FINE issue #357](https://github.com/Peterande/D-FINE/issues/357#issuecomment-5344034723), a collaborator's answer of 2026-08-19; [`Peterande/D-FINE@956d1709` README](https://github.com/Peterande/D-FINE/blob/956d1709314c2c6a4df6f34de232054578a7449f/README.md) and LICENSE | "COCO-only checkpoints (\*_coco.pth) are also released by us under Apache-2.0"; the Objects365-derived `*_obj365.pth` and `*_obj2coco.pth` "should not be considered commercially cleared". The README carries the same licence note and its COCO table links `dfine_{s,m,l,x}_coco.pth`. The repository is Apache-2.0. Not read at the checkpoints' commits, so provenance, not the weights axis |
| D-FINE | provenance | [transformers `4abeb50f` conversion script](https://github.com/huggingface/transformers/blob/4abeb50f6e7b5ca7e63f80686cdd74e7b6b03e63/src/transformers/models/d_fine/convert_d_fine_original_pytorch_checkpoint_to_hf.py) | converts `dfine_{s,m,l,x}_coco.pth` to `DFineForObjectDetection` with the `coco-detection-mmdet-id2label.json` labels, and checks logits and boxes against expected slices |
| D-FINE | base model | [`PaddleClas@202ac79a` PP-HGNetV2 page](https://github.com/PaddlePaddle/PaddleClas/blob/202ac79a99aa368f2c95cb1871bbc11574f685da/docs/en/models/PP-HGNetV2_en.md); D-FINE's `src/nn/backbone/hgnetv2.py` at `956d1709` | the backbone starts from PP-HGNetV2 SSLD stage-1 weights; PaddleClas is Apache-2.0 and the page states no other terms for them |
| D-FINE | training data | the README's COCO table; the PP-HGNetV2 page | COCO train2017 only; the stage-1 backbone was distilled on "ImageNet1k+ImageNet22k". COCO annotations CC BY 4.0, images under Flickr's terms of use; ImageNet non-commercial research and education |
| D-FINE | runtime | `uv.lock` | as [above](#runtime-dependencies-what-executes-the-checkpoint), plus torchvision, which `RTDetrImageProcessor` resizes with |
| D-FINE not curated | weights | the same issue #357 and README; the Hub listing of `ustc-community` | the four `*-obj365` and four `*-obj2coco` repositories have Objects365 in their lineage and are not cleared, so none is curated. `dfine-nano-coco` (`066438d3`) is COCO-only but was published three months after the others with a different `preprocessor_config.json` and a config from a later transformers; it was not reviewed in this change |
| OWL-ViT large | weights format | [Hub tree at `faf39bb4`](https://huggingface.co/google/owlvit-large-patch14/tree/faf39bb4c1f3ff75544daacd5fd327e9101ecff7) | `license: apache-2.0`, but the only weights file is `pytorch_model.bin`, SHA-256 `9be84226...`; no `model.safetensors` at this revision |
| UperNet ConvNeXt (tiny, base) | weights | Hub model cards at the pinned commits ([tiny](https://huggingface.co/openmmlab/upernet-convnext-tiny/blob/876ffc56b819a829448f7e81e9f8606deef6fb65/README.md), [base](https://huggingface.co/openmmlab/upernet-convnext-base/blob/13a9c410ff779f25236a8d24802d2742e4694e9c/README.md)) and commit histories | `license: mit` in the `openmmlab` organisation (OpenMMLab, whose members include OpenMMLab maintainers), ungated. The card says it was written by the Hugging Face team, whose member made every commit; `model.safetensors` arrived through the Hub's safetensors conversion pull request, merged into the same repository |
| UperNet ConvNeXt | provenance | [`open-mmlab/mmsegmentation@f67ef9c1` ConvNeXt README](https://github.com/open-mmlab/mmsegmentation/blob/f67ef9c128eb2b643beaed8eb518c9fa09eb0912/configs/convnext/README.md), its configs and `LICENSES.md`; the transformers conversion script | the ADE20K table links `upernet_convnext_tiny_fp16_512x512_160k_ade20k_20220227_124553-cad485de.pth` and `upernet_convnext_base_fp16_512x512_160k_ade20k_20220227_181227-02a24fc6.pth`, the files the conversion script names for these repositories. The repository is Apache-2.0; `LICENSES.md` lists only SegFormer and DEST under other terms |
| UperNet ConvNeXt | base model | the same configs; [`facebookresearch/ConvNeXt@048efcea` README](https://github.com/facebookresearch/ConvNeXt/blob/048efcea897d999aed302f2639b6270aedf8d4c8/README.md) | the backbones start from mmclassification's conversions of the official ImageNet-1k ConvNeXt-T and ConvNeXt-B weights (`convnext-{tiny,base}_3rdparty_32xb128-noema_in1k`); "This project is released under the MIT license" |
| UperNet ConvNeXt | training data | [`CSAILVision/ADE20K@df5ee67b` README](https://github.com/CSAILVision/ADE20K/blob/df5ee67bfe143f3e0cbd5d3929aeeb817a256cbc/README.md#terms) and the [terms of use](https://ade20k.csail.mit.edu/terms) it links | 160k iterations on ADE20K's 150-class split. The images may be used "only for non-commercial research and educational purposes"; the annotations are BSD-3-Clause. Neither speaks of trained models |
| UperNet ConvNeXt | runtime | `uv.lock` | as [above](#runtime-dependencies-what-executes-the-checkpoint), plus torchvision, which `SegformerImageProcessor` resizes and normalises with |
| RTMPose-m COCO | implementation | [`open-mmlab/mmpose@759b39c1` LICENSE](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/LICENSE) | Apache-2.0 at the tree root; the network the graph encodes and the pre- and post-processing the driver reimplements come from [the rtmpose-m config](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/configs/body_2d_keypoint/rtmpose/coco/rtmpose-m_8xb256-420e_coco-256x192.py) |
| RTMPose-m COCO | weights | [`rtmpose_coco.md` at the same commit](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/configs/body_2d_keypoint/rtmpose/coco/rtmpose_coco.md) and the [README](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/README.md) | the model zoo links `rtmpose-m_simcc-coco_pt-aic-coco_420e-256x192-d8dd5ca4_20230127.pth` (AP 0.746). No licence text for the checkpoint exists in what was read (the model zoo page, the metafile, the config, `projects/rtmpose/README.md`); the Apache-2.0 recorded is the repository's declared licence (the README's "This project is released under the Apache 2.0 license" and the root LICENSE), taken to cover the checkpoints OpenMMLab publishes from it |
| RTMPose-m COCO | base model | [`projects/rtmpose/README.md`](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/projects/rtmpose/README.md) | the CSPNeXt-m backbone starts from OpenMMLab's own `cspnext-m_udp-aic-coco_210e-256x192-f2f7d6f6_20230130.pth`, in the same Apache-2.0 repository |
| RTMPose-m COCO | training data | the config and the same README | the head is trained on COCO `person_keypoints_train2017.json` alone; the backbone's pretraining used AI Challenger and COCO. COCO annotations CC BY 4.0, images under Flickr's terms of use. AI Challenger's terms were not read at all, because the site that published them no longer serves them; its non-commercial reputation is unchecked. The permitted verdict, with that caveat, rests on the repository's declared Apache-2.0 alone |
| RTMPose-m COCO | provenance, integrity | the [metafile](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/configs/body_2d_keypoint/rtmpose/coco/rtmpose_coco.yml) and the checkpoint manifest | the metafile's Weights URL is the file converted; the ONNX file is this project's conversion of it (upstream SHA-256 `929f00f2…7dfd97`), made by [`scripts/pose_models/rtmpose/export.py`](https://github.com/Robomous/VisionSet/blob/main/scripts/pose_models/rtmpose/export.py), which reproduced it byte for byte on 2026-12-07 (Linux x86_64, Python 3.11, torch 2.15.0+cpu, onnx 1.23.2; other environments not checked), and published on `models.robomous.ai` under its content revision |
| RTMPose-m COCO | runtime | PyPI metadata of `onnxruntime` and `onnxruntime-gpu` 1.29.0 | "MIT License" for both; Pillow and numpy as above |
| TIPSv2 B/14 DPT | weights | [Hub model card at the pinned commit](https://huggingface.co/google/tipsv2-b14-dpt/blob/da81b552538c453432e7a1efea39737c89580424/README.md) | `license: apache-2.0` and a License section "Apache 2.0", in Google's own `google` organisation, ungated. One `model.safetensors` holds the B/14 vision backbone and the depth, normals and segmentation heads. The repository also ships remote code (`modeling_dpt.py` and others), which is never fetched: `transformers` 5.26.0 runs `tipsv2_dpt` with its own `Tipsv2DptForDepthEstimation`, the driver passes `trust_remote_code=False`, and the manifest lists no code file |
| TIPSv2 B/14 DPT | depth semantics | the same commit's `config.json` | `min_depth: 0.001`, `max_depth: 10.0`, `num_depth_bins: 256`: the head answers a normalised weighted mean of 256 bin centres spaced linearly between those bounds, so every value lies in [0.001, 10] by construction. That the unit is metres is inferred, not stated by the publisher: the card says the depth head was trained on NYU Depth V2, Kinect z-depth in metres, and the bounds match that range. Recorded as `metric` |
| TIPSv2 B/14 DPT | provenance | [`google-deepmind/tips@bf10a737` README](https://github.com/google-deepmind/tips/blob/bf10a73765b048edfbfcdf1f7e6ca8292542baae/README.md) | links the `google/tipsv2` Hub collection, which lists `google/tipsv2-b14-dpt`, and a notebook running the DPT heads. "All software is licensed under the Apache License, Version 2.0" and "All other materials are licensed under" CC BY 4.0, without naming the checkpoints. Recorded as provenance with no licence of its own: CC BY 4.0 is not on the permitted list, and the weights licence rests on the Hub card alone |
| TIPSv2 B/14 DPT | base model | [`google/tipsv2-b14@ed1e4dc6` card](https://huggingface.co/google/tipsv2-b14/blob/ed1e4dc6b74bf3935ae099e9d5eb30fa96528454/README.md); [arXiv 2604.12012v1](https://arxiv.org/abs/2604.12012v1), appendix A.7 | the heads sit on the frozen TIPSv2 B/14 backbone, `apache-2.0`; B/14 is distilled from TIPSv2 g/14, Google's own and `apache-2.0` on its [card at `3b894860`](https://huggingface.co/google/tipsv2-g14/blob/3b894860ec66202924d6938cfc6c4a7b780e19e1/README.md) |
| TIPSv2 B/14 DPT | training data | the paper, sections 3.5 and 4.1; the model card; [NYU Depth V2](https://cs.nyu.edu/~fergus/datasets/nyu_depth_v2.html); [ADE20K terms](https://github.com/CSAILVision/ADE20K/blob/df5ee67bfe143f3e0cbd5d3929aeeb817a256cbc/README.md#terms) | the backbone on a filtered 116M-image subset of WebLI with alt-text and synthetic captions from PaliGemma and Gemini, all Google's own and never published; the depth and normals heads on NYU Depth V2, whose page states no licence or terms, only a request to cite; the unused segmentation head on ADE20K, images "only for non-commercial research and educational purposes" |
| TIPSv2 B/14 DPT | runtime | `uv.lock` | as [above](#runtime-dependencies-what-executes-the-checkpoint), plus torchvision, which `Tipsv2DptImageProcessor` resizes with |
| EfficientSAM-Ti | weights | [`yformer/EfficientSAM@d525f622`](https://github.com/yformer/EfficientSAM/tree/d525f622e6f640acf5a0fc37c7ca1f243da5bde0); [`yunyangx/EfficientSAM@1cf49585`](https://huggingface.co/yunyangx/EfficientSAM/tree/1cf49585c39567bfc49e991ab8eb31f491ad4877) | no weights licence in the GitHub tree; the same checkpoint bytes (SHA-256 `dff858b1...`) on the Hub under `license: apache-2.0`, another repository and revision than the one converted |
| EfficientSAM-Ti | training data | [arXiv 2312.00863](https://arxiv.org/abs/2312.00863) | SAMI pre-training on ImageNet-1K with SAM ViT-H as the teacher, fine-tuned on SA-1B |
| EfficientSAM-Ti, -S (server) | weights | [`yunyangx/EfficientSAM@1cf49585` card](https://huggingface.co/yunyangx/EfficientSAM/tree/1cf49585c39567bfc49e991ab8eb31f491ad4877) and its commit history | `license: apache-2.0`, declared since the initial commit `57b22ac7` of the first author's own repository; `efficient_sam_vitt.pt` (40,982,470 bytes, SHA-256 `dff858b1...`) and `efficient_sam_vits.pt` (105,742,022 bytes, SHA-256 `33937694...`). Both are pickles: the repository holds no safetensors. The same rule that admits SlimSAM applies; no weights-specific licence text exists, and the SA-1B and SAM-teacher lineage is a caveat |
| EfficientSAM (server) | provenance | [`yformer/EfficientSAM@d525f622`](https://github.com/yformer/EfficientSAM/tree/d525f622e6f640acf5a0fc37c7ca1f243da5bde0) README and LICENSE; [`transformers` PR 28050](https://github.com/huggingface/transformers/pull/28050) | Apache-2.0 code; the README says only that checkpoints are in `weights/`; no `transformers` class (the PR was closed unmerged on 2024-02-28) |
| MobileSAM | weights | [`ChaoningZhang/MobileSAM@f706ad9c`](https://github.com/ChaoningZhang/MobileSAM/tree/f706ad9c4eb7f219c00d9050e46328518ffb65d2) README and LICENSE; Hub tags of `dhkim2810/MobileSAM` (`mit`), `Uminosachi/MobileSAM` and `kornia/mobile_sam` (`apache-2.0`) | the repository's LICENSE is Apache-2.0 and its README has no weights terms; `weights/mobile_sam.pt` is 40,728,226 bytes, SHA-256 `6dbb9052...` on the Hub mirrors (the GitHub copy was not hashed). The mirrors contradict each other, so no declaration by the weights' publisher settles the axis |
| MobileSAM | base model, training data | the README; [`segment-anything@dca509fe`](https://github.com/facebookresearch/segment-anything/blob/dca509fe793f601edb92606367a655c15ac00fdf/README.md#license) | Tiny-ViT encoder distilled from SAM ViT-H on 1% of SA-1B (about 100k images), SAM's mask decoder kept; SAM is Apache-2.0 and SA-1B is research-licensed. Training code was never released |
| all server checkpoints | runtime | `uv.lock` and each package's PyPI or wheel metadata | as [above](#runtime-dependencies-what-executes-the-checkpoint) |

What would move a pending verdict is new evidence on the named axis - for example a weights
licence the publisher states separately from the code - recorded with its source and revision.
EfficientSAM-Ti stays pending: its weights evidence is read at the GitHub commit it was converted
from, where only the repository's code licence stands. The first author, Yunyang Xiong, publishes
the same checkpoint bytes (size and LFS SHA-256 match the conversion record) in his own Hub
repository under `apache-2.0`, declared since its initial commit `57b22ac7`, which would admit the
weights by the rule above. It is another repository and revision than the manifest's `source`,
and moving the source is not a manifest edit alone: the registry manifest served from the model
host names the same GitHub commit, and the app refuses a download whose source differs. The
verdict moves when both are re-pointed together.

Re-pointing is the whole remaining blocker, and it has four parts that move together: the
manifest's `source` and the weights, training-data and redistribution evidence read at
`yunyangx/EfficientSAM@1cf49585` (the training-data items then follow the publisher rule above as
caveats); the registry manifest served from `models.robomous.ai`; the exporter's pinned source in
`scripts/browser_models/efficientsam/`; and a fresh `parity.py` run, because the conversion's
provenance names the source. The checkpoint bytes are already the same (size 40,982,470, SHA-256
`dff858b1...`), so no graph changes. Until then the runtime evidence from
[#1598](https://github.com/Robomous/VisionSet/pull/1598) is a claim about execution, not about
admission, and the model is offered for explicit download with its `pending` verdict shown.

The server side is a separate question and is closed for now ([#1501](https://github.com/Robomous/VisionSet/issues/1501)).
The Hub repository's evidence would admit both EfficientSAM checkpoints as weights, but neither is
curated, because curating is for a model that is useful and that the driver can load: they load only
through a pickle, and they measure no better than the SAM 2.1 tiny rung that already ships. What
would change a verdict: for EfficientSAM, a safetensors or `transformers` release plus a
measurement that beats `sam2.1-hiera-tiny`; for MobileSAM, a weights licence stated by the authors
(not a Hub tag) plus the same safetensors release. Nothing here moves the browser verdict above.

### Maintainer-visible caveats

Each row is an item admitted under [the rule above](#the-publishers-weights-licence-settles-silent-data-terms):
third-party data or pre-training in the lineage, permitted because the publisher's explicit
permissive weights licence settles terms that say nothing about trained models. None blocks
admission; each is a fact a maintainer should know before relying on the checkpoint, and each is
in the item's note in `inference/evidence.py`.

| Checkpoint | Axis | Lineage | Its terms, as read |
| --- | --- | --- | --- |
| SAM 2.1 (all four) | training data | ImageNet-1K, through the MAE pre-trained Hiera the encoder is initialised from (strong inference from [arXiv 2408.00714v2](https://arxiv.org/abs/2408.00714v2)) | non-commercial research and education |
| SlimSAM | training data | 10,000 SA-1B images, used by authors other than SA-1B's licensor | SA-1B Dataset Research License: non-commercial research use of the images and metadata |
| Grounding DINO tiny and base | base model | Swin-T / Swin-B ImageNet pre-trained backbone, no weights licence stated by Swin | ImageNet: non-commercial research and education |
| Grounding DINO tiny and base | training data | Objects365, GoldG (including Flickr30k Entities), Cap4M; base adds COCO, OpenImages, ODinW-35 and RefCOCO | Objects365 "available for the academic purpose only"; Flickr30k non-commercial research and education; Cap4M never published, so there are no terms to read |
| RF-DETR nano, small, medium and large | training data | Objects365 pre-training, COCO 2017 | Objects365 "available for the academic purpose only"; COCO images under Flickr's terms of use |
| RF-DETR-Seg, all six sizes | training data | Objects365 pseudo-labelled with SAM 2 instance masks, then COCO 2017 | as the detectors; the paper does not name the SAM 2 checkpoint that labelled Objects365 |
| D-FINE small, medium, large and xlarge | base model, training data | PP-HGNetV2 stage-1 backbone distilled on ImageNet-1K and ImageNet-22K; COCO train2017 | ImageNet: non-commercial research and education; COCO images under Flickr's terms of use. No Objects365 |
| OWL-ViT base | base model, training data | OpenAI CLIP ViT-B/32 (unreleased image-caption data); Objects365 and Visual Genome | CLIP's model card: the data will not be released and is not meant as the basis of a commercial model; Objects365 "available for the academic purpose only"; Visual Genome CC BY 4.0 |
| OWLv2 base | base model, training data | OpenAI CLIP ViT-B/16; WebLI pseudo-annotations; LVIS base on COCO images | as OWL-ViT for CLIP; WebLI never published, so there are no terms to read; COCO images under Flickr's terms of use |
| UperNet ConvNeXt tiny and base | training data | ADE20K's 150-class scene parsing split; ImageNet-1k, through the ConvNeXt backbone's pre-training | ADE20K images "only for non-commercial research and educational purposes", annotations BSD-3-Clause; ImageNet non-commercial research and education |
| TIPSv2 B/14 DPT | training data | WebLI with PaliGemma and Gemini captions; NYU Depth V2 for the depth head; ADE20K for the segmentation head, which the depth driver never runs | WebLI never published, so there are no terms to read; Google is the licensor of PaliGemma and Gemini, whose terms bind their users, and publishes these weights under Apache-2.0, as Meta does SAM 2.1 over its own Hiera; NYU Depth V2 states no terms; ADE20K images non-commercial research and education |
| RTMPose-m COCO | base model, training data | CSPNeXt-m backbone pre-trained on AI Challenger and COCO; the pose head on COCO train2017 | AI Challenger is understood to be non-commercial research only, its terms not read; COCO images under Flickr's terms of use. A user whose policy excludes AI Challenger lineage should not use this model |

### Semantic segmentation candidates

The semantic segmenters reviewed for the first semantic driver, read on 2026-12-06 at the revisions
named. Only the admitted pair in the table above is curated. Each of the others stays a typed-in,
unreviewed connection at most.

| Candidate | Revision read | What the source says | Outcome |
| --- | --- | --- | --- |
| `nvidia/segformer-b0-finetuned-ade-512-512` | `489d5cd81a0b59fab9b7ea758d3548ebe99677da` | Hub `license: other`, no licence file; the card's licence section links the [NVlabs SegFormer LICENSE](https://github.com/NVlabs/SegFormer/blob/65fa8cfa9b52b6ee7e8897a98705abf8570f9e32/LICENSE), which allows use "non-commercially", meaning "for research or evaluation purposes only" | not curated: weights terms restrict use |
| `nvidia/segformer-b5-finetuned-ade-640-640` | `739f5d4692954e4a185eac280dec1ba5a7d52f1d` | as b0; it also publishes no `model.safetensors` | not curated, as b0 |
| `nvidia/segformer-b0-finetuned-cityscapes-1024-1024` | `21b3847fae21ddee674abd31129307b6a1235bd9` | as b0, trained on Cityscapes; no `model.safetensors` | not curated, as b0. Every `nvidia/segformer-*` repository read declares `license: other` |
| `facebook/mask2former-swin-tiny-ade-semantic` | `c8cf1b5e823aee214d937d0d001c1850ba44ef6a` | Hub `license: other`, no licence file, no `model.safetensors`; the upstream [Mask2Former repository](https://github.com/facebookresearch/Mask2Former/blob/9b0651c6c1d5b3af2e6da0589b719c514ec0d69a/README.md#license) is mostly MIT, but no weights licence is stated at this revision | not curated: weights licence unknown, so pending at best |
| `facebook/mask2former-swin-large-cityscapes-semantic` | `062c2c0cf95dd6080a50b56ffc1fe2ad2d63513e` | as tiny ADE | not curated, as tiny. Every `facebook/mask2former-swin-*-semantic` repository read declares `license: other`; the broader Mask2Former review is [#1504](https://github.com/Robomous/VisionSet/issues/1504)'s |
| `openmmlab/upernet-convnext-small` | `550b68d291f9a7e4874065c6eec0676b2ba821e6` | `license: mit`, but the only weights file is `pytorch_model.bin` | not curated: safetensors-only loading refuses it |
| `openmmlab/upernet-convnext-large` | `b029b4fb01ac63f0f9507b9eb60ac716cfb1f568` | as small; its backbone is ImageNet-22k pre-trained | not curated, as small |
| `tue-mps/ade20k_semantic_eomt_large_512` | `aeb262f5a0bc609236d27f1277c3173ce57aeb27` | `license: mit`, `model.safetensors` 1,264,130,192 bytes; architecture `EomtForUniversalSegmentation` | not curated: a second architecture with its own post-processing, at five times the larger UperNet's size, for a task two checkpoints already answer. Its evidence was not recorded axis by axis |

### Mask2Former candidates

The Mask2Former checkpoints reviewed for [#1504](https://github.com/Robomous/VisionSet/issues/1504),
read on 2026-12-07 at the revisions named. **None is admitted, none is curated and no Mask2Former
provider ships.** This is the recorded outcome the issue allows: two separate things block it, and
they are kept apart.

**Licensing blocks every checkpoint.** All 29 `facebook/mask2former-swin-*` repositories (listed by
the Hub API under the `facebook` organisation) declare `license: other`, carry no licence file and
write no licence into their cards, so `weights_license` reads `unknown` at every revision. The one
authoritative statement about these weights is upstream: the
[Mask2Former Model Zoo](https://github.com/facebookresearch/Mask2Former/blob/9b0651c6c1d5b3af2e6da0589b719c514ec0d69a/MODEL_ZOO.md#license)
says "All models available for download through this document are licensed under the Creative
Commons Attribution-NonCommercial 4.0 International License", while the repository's
[README](https://github.com/facebookresearch/Mask2Former/blob/9b0651c6c1d5b3af2e6da0589b719c514ec0d69a/README.md#license)
licenses the *code* MIT. The Hub repositories are conversions of those zoo checkpoints. The policy's
rule that [a related artifact's licence is not this artifact's](#a-licence-of-a-related-artifact-is-not-this-artifacts-licence)
holds both ways, so the zoo's CC BY-NC is not recorded as the Hub files' licence; but nothing the
publisher states for the Hub files permits commercial use either, and the only licence stated for
the same weights is non-commercial. The code licence (MIT, with Swin and Deformable-DETR parts MIT
and Apache-2.0) is the `implementation_license` axis and settles nothing about weights. Pending at
best, and a revision of upstream that stated Apache-2.0 or MIT for the Hub files would be needed to
change it.

**Representability blocks panoptic on its own, whatever the licence.** Measured on 2026-12-07 with
`transformers` 5.14.1 on CUDA, one 1142 by 806 picture per task:

| Task | Checkpoint read | Revision | Classes | Files | Output measured |
| --- | --- | --- | --- | --- | --- |
| instance | `facebook/mask2former-swin-tiny-coco-instance` | `22c4a2f15dc88149b8b8d9f4d42c54431fbd66f6` | 80 COCO things | `model.safetensors` 189,998,168 bytes | `post_process_instance_segmentation(return_binary_maps=True)`: one binary map per instance, at the picture's size, each `segments_info` entry with `id`, `label_id`, `score`, `was_fused`. Representable as `mask` labels with no new geometry |
| semantic | `facebook/mask2former-swin-small-cityscapes-semantic` | `91281d0492f2175fc409c66a231bc2ff9c4ebaf0` | 19 Cityscapes | `model.safetensors` | `post_process_semantic_segmentation`: one class-index map at the picture's size, no instance ids. Representable exactly as UperNet's output is |
| panoptic | `facebook/mask2former-swin-tiny-coco-panoptic` | `df6b1142ff50c3276559d9d78f35f6a579c75a77` | 133 COCO things and stuff | `model.safetensors` 190,052,872 bytes | `post_process_panoptic_segmentation`: one id map, disjoint, and `segments_info` with `id`, `label_id`, `score`, `was_fused`. **No `is_thing` and no `iscrowd`** |

Findings that hold for every variant read:

- **The task is not in the checkpoint.** All use the one architecture,
  `Mask2FormerForUniversalSegmentation`, and `config.json` carries no task field. Instance, semantic
  and panoptic are told apart only by the repository name and the label set (`id2label` of 80, 133,
  150, 19, 8 or 65 entries), so a task could be offered only from a per-revision entry that states
  it, never from the family.
- **`config.json` and the processor config declare no thing/stuff map** (`id2label` and
  `ignore_value`, no `is_thing` or `stuff` key), and the post-processing's `segments_info` has none
  either. A panoptic provider would have to take thing/stuff from outside the checkpoint, for COCO's
  133 categories from the dataset's own category file.
- **Mask2Former constructs a loss module that requires `scipy`**, even for inference. `scipy` is in
  VisionSet's `mot` extra, not the base install, so a Mask2Former driver adds a runtime dependency
  that this policy would have to admit on `runtime_dependencies`.
- **Six of the 29 omit `model.safetensors`** at their current revision (`large-coco-panoptic`,
  `small-cityscapes-panoptic`, `small-cityscapes-instance`, `base-IN21k-ade-semantic`,
  `tiny-ade-semantic` and `base-IN21k-coco-instance`), and safetensors-only loading refuses `pytorch_model.bin`.
- **The cards' Hub metadata lists `datasets: coco` for every variant**, including the Cityscapes,
  ADE20K and Mapillary Vistas ones, so a card cannot be read as lineage; the checkpoint's name and
  label set are the only record of what it was trained on.
- **The default input is a 384 by 384 resize** in every `preprocessor_config.json`, far from the
  resolutions the published benchmark numbers use, so the Hub conversions are not drop-in
  reproductions of the zoo's accuracy.

**Why panoptic stays unavailable.** The domain can hold the segments, but not the semantics a
panoptic checkpoint answers with. `mask` labels keep disjoint pixels and holes, and `coco-panoptic`
writes them; but [the format](../../import.md#formats) has no thing/stuff distinction (every
category is a thing), no `iscrowd`, keeps no segment ids, reads void as unlabelled, and no external
reader such as `panopticapi` has been run against its output. The checkpoint supplies no
thing/stuff map either. Offering panoptic would therefore mean inventing the one distinction the
task is defined by. The affected contracts are the schema class (a thing/stuff flag), the
`coco-panoptic` importer and exporter, the support matrix row, and `Task`, which has no panoptic member, so `TASK_GEOMETRIES` cannot name one. That is a design of its own, not part of this review, and no panoptic capability is
advertised.

| Candidate | Revision read | What the source says | Outcome |
| --- | --- | --- | --- |
| `facebook/mask2former-swin-tiny-coco-instance` | `22c4a2f15dc88149b8b8d9f4d42c54431fbd66f6` | `license: other`, no licence file; weights of the CC BY-NC 4.0 zoo; COCO lineage | pending at best: weights licence unknown, the only stated terms non-commercial. Instance output would be representable |
| `facebook/mask2former-swin-tiny-cityscapes-instance` | `3b56d06423be6d02bd19cff886eb8ac68b92f5ec` | as above; 8 Cityscapes thing classes | as above |
| `facebook/mask2former-swin-tiny-ade-semantic` | `c8cf1b5e823aee214d937d0d001c1850ba44ef6a` | as above; no `model.safetensors` | not admitted: licence, and no safetensors |
| `facebook/mask2former-swin-large-cityscapes-semantic` | `062c2c0cf95dd6080a50b56ffc1fe2ad2d63513e` | as above; `model.safetensors` 865,916,864 bytes | pending at best: licence. Semantic output would be representable |
| `facebook/mask2former-swin-large-mapillary-vistas-semantic` | `4772b6bf101d91f2534c106dc524d906aeb3c68a` | as above; 65 classes, `ignore_index` 65; `model.safetensors` 865,964,336 bytes | pending at best: licence |
| `facebook/mask2former-swin-tiny-coco-panoptic` | `df6b1142ff50c3276559d9d78f35f6a579c75a77` | as above; 133 classes | not admitted: licence, and panoptic is not representable |
| `facebook/mask2former-swin-tiny-cityscapes-panoptic` | `9118379c4bbadaf4ac7aa3607c897dcb9952c890` | as above; 19 classes | not admitted, as the COCO panoptic one |

The dataset terms of the lineage (COCO, Cityscapes, ADE20K, Mapillary Vistas) were not re-read for
this review: the weights licence already blocks, and no data-lineage caveat is recorded for a
checkpoint that is not admitted.

What would change the decision is the publisher stating a permissive licence for the Hub files at an
immutable revision. The instance and semantic variants would then need only a driver on the existing
`transformers` runtime, `scipy` admitted, and per-revision entries that state the task: instance
through the RF-DETR-Seg path and semantic through UperNet's, whose ownership and ignore-label
behaviour they reuse unchanged. Panoptic additionally needs the thing/stuff design above.

### Lane detection candidates

The 2D lane detectors reviewed for [#1586](https://github.com/Robomous/VisionSet/issues/1586),
read on 2026-12-07 at the revisions named. **None is admitted, none is curated and no lane
provider ships**: the `polyline` geometry, the per-vertex visibility and the five lane exporters
exist, but no reviewed checkpoint answers in lanes. This is the recorded blocker the issue allows,
not unfinished work.

Two things decide it. The well-known lane detectors are trained on lane benchmarks, and the
benchmark's terms are the `training_data` axis. And their checkpoints are a Google Drive link or a
repository with no model card, which the `provenance` and `integrity` axes cannot read.

| Candidate | Revision read | What the source says | Outcome |
| --- | --- | --- | --- |
| `litert-community/Ultra-Fast-Lane-Detection-LiteRT` (UFLD ResNet18, CULane) | `00279fd6c85a654452754f56021ce336fb70e38f` | `license: mit`; `ufld.tflite`, 178 MB; the card names the weights as cfzd's CULane ResNet18 model. CULane's [licence](https://xingangpan.github.io/projects/CULane.html) grants use "for non-commercial purposes" and says "you may not use the dataset or any derivative work for commercial purposes" | denied: training data restricted. The publisher is also a converter, not the weights' author |
| `mlboydaisuke/Ultra-Fast-Lane-Detection-OpenVINO` | `29569eb73c104feb88d202b9f5ce56f7aa0a61f6` | `license: mit`; an ONNX, OpenVINO and NPU conversion of the LiteRT file above, `ufld.onnx` 178,141,391 bytes | denied, as the file it derives from |
| `Aniket200325/ultrafast_lane_detection_culane_res18` | `5bc5c10c68448d0e6338e4824c81b5a77238cfee` | `license: mit`, a bare re-upload of `culane_res18.pth`, a pickle, with no card | denied, as above; safetensors-only loading also refuses a pickle |
| `cfzd/Ultra-Fast-Lane-Detection`, TuSimple ResNet18 | code `353df107756b8c03c22c27201e33fc63d84ecfe6` | MIT code; the weights are a Google Drive and Baidu link in the README, with no revision, no digest and no weights licence. The TuSimple benchmark repository (`d1f5ef1b6fff78c92c61864abcc07a9714900360`) is Apache-2.0 and states no terms for the data | not admitted: weights licence, training-data terms, provenance and integrity are unknown, so pending at best, and no pinned artifact exists to put in a manifest |
| `Turoad/CLRNet` | `7269e9d1c1c650343b6c7febb8e764be538b1aed` | Apache-2.0 code; checkpoints for CULane, TuSimple and LLAMAS reachable only through external links, with no revision, no digest and no weights licence; it builds a CUDA NMS extension from source | not admitted: no pinned artifact, weights terms unstated, and a compiled runtime dependency; its CULane checkpoint is also restricted by lineage |
| `8bits-ai/SegFormer-Lane-Marking` | `99090d96a860bd21a0cc5096c321a039d93b4d7e` | `license: mit`, no card; `config.json` names a publisher-local `_name_or_path`; no training data, base model or label set is recorded | not admitted: lineage unrecorded. It is also a semantic segmenter, so it would need an unspecified mask-to-polyline step |
| `8bits-ai/YoloV8-Seg-Lane-Markings` | `6d1909e02609e71cdcb1dca4906403a5374fec2b` | `license: mit`, no card; named for YOLOv8, whose Ultralytics code and weights are AGPL-3.0; `best.pt` is a pickle | not admitted: base-model terms and lineage unrecorded |
| `kim2548TH/attn-lanenet-lane-segmentation` | `0513e3f384a1f36b5cd681a0be384e094f7851d4` | `license: mit`; a 0.9M-parameter custom network trained from scratch on 650 frames of one reservoir road for a coursework assignment; input 36 by 64; code is a bundled `model.py` | not admitted: a single-class mask at thumbnail resolution, a custom architecture VisionSet does not run, and training data from one site |
| `Tilak1812/lane-detection-unet-tusimple` | `40960af3f68c6402b5bbf874cc5119301846778f` | no licence declared; a Keras U-Net on TuSimple at 224 by 224 | not admitted: no licence |

What would change the decision is a lane checkpoint published at an immutable revision, with a
stated weights licence, trained on data whose terms permit commercial use, as an ONNX or
safetensors file a manifest can pin. Admitting one is then a driver plus a task: `Task` has no
lane member and `TASK_GEOMETRIES` no `polyline` entry today, so a provider adds both. Its output
would be a `polyline` carrying no visibility unless the checkpoint reports it, because none
reviewed does.

### Oriented-box detection candidates

The oriented-box detectors reviewed for [#1500](https://github.com/Robomous/VisionSet/issues/1500),
read on 2026-12-07 at the revisions named. **None is admitted, none is curated and no oriented-box
provider ships**: the `obb` geometry, the `Task.OBB` task, the correction tools and the `dota` and
`yolo-obb` formats exist, but no reviewed checkpoint answers in oriented boxes. This is the recorded
blocker the issue allows, not unfinished work.

Three things decide it. The detectors with real accuracy are trained on DOTA or DIOR-R. DOTA's
terms read "All images and their associated annotations in DOTA can be used for academic purposes
only, but any commercial use is prohibited" and name Google Earth imagery, whose own terms of use
apply ([DOTA, "Image Source and Usage License"](https://captain-whu.github.io/DOTA/dataset.html));
DIOR-R states no licence at all. Under [the publisher's weights licence settles silent data
terms](#the-publishers-weights-licence-settles-silent-data-terms) that alone would be a caveat, not
a block, if the publisher stated a permissive licence for the weights. None did. And the loadable
artifacts fail the `runtime_dependencies`, `provenance` and `integrity` axes: pickles, custom
CUDA operators, or a third party's re-upload.

| Candidate | Revision read | What the source says | Outcome |
| --- | --- | --- | --- |
| MMRotate rotated RTMDet, Oriented R-CNN (`open-mmlab/mmrotate`) | `b030f38909fc431be7ecb90772ac30da9da29bcb`, archived upstream, last push 2024-09-28 | README: "This project is released under the Apache 2.0 license", the code repository's licence; the model-zoo weights are links to `download.openmmlab.com` with no revision, digest or weights licence; trained on DOTA; rotated operators build as custom CUDA extensions through `mmcv` | not admitted: a code licence is not a weights licence, no pinned artifact, DOTA terms restrict commercial use, and a compiled runtime dependency |
| `open-mmlab/mmyolo` rotated RTMDet | read at its default branch | GPL-3.0 code, DOTA-trained | denied: copyleft implementation |
| Ultralytics YOLO-OBB | not read in depth | AGPL-3.0, with a separate enterprise licence; DOTA-trained | denied: copyleft, and DOTA lineage |
| `PaddlePaddle/PaddleDetection` PP-YOLOE-R | `b25522a0` | Apache-2.0 code; `.pdparams` on `paddledet.bj.bcebos.com` with no licence, revision or digest; DOTA-v1.0 only; Paddle runtime | not admitted: weights licence, integrity and training-data terms, and a runtime VisionSet does not carry |
| `dl4eo/oriented-det-pretrained` | `f91f012e404ef862edc2687f7375f455eb27dff7` | Hub `license: apache-2.0`; `.pth` pickles of MMRotate's DOTA and HRSC2016 checkpoints, re-uploaded by a party other than their authors | not admitted: a third party's re-upload states a licence it did not grant, and a pickle is refused |
| `RicePasteM/RT-DETR-OBB` | `d7d4a6b9c29d481814e214d6243236029d742505` | Hub `license: apache-2.0` and nothing else in the card; `.pth` pickles trained on DOTA-v1.0 and DIOR-R; custom model code outside `transformers`; no linked source repository found | not admitted: no recorded lineage or source, a pickle, and a runtime no driver here loads |
| `RicePasteM/RiO-DETRv2` | `5f578f57` | Hub `license: apache-2.0`; the code was later relicensed AGPL-3.0; DOTA and DIOR-R | denied: copyleft implementation |
| `LibreYOLO/LibreRTDETRv2l-obb` | `be3c01be321d9ad9d9d3715ca7b9f78d928c2379` | Hub `license: apache-2.0`, `datasets: DOTA`; the NOTICE says the dataset "carries its own terms"; loads only through `libreyolo` | not admitted: a re-distributor's weights, DOTA lineage, and a runtime outside the repository's driver set |
| `anan19990108/rtdetrv2-obb-s-diorr-htp` | `d0b5a602fa30712a25be649c9a00b02aa55d37c4` | Hub `license: apache-2.0`; ONNX with `SHA256SUMS`; a fine-tune of RT-DETR-OBB on DIOR-R, whose terms are unstated | not admitted: DIOR-R terms unknown, so pending at best; an individual's fine-tune, not the publisher's weights |
| `LibreYOLO/LibreRFDETRn-obb` | `98f79153b6fe4b17d997af88729c6f4113d0afd7` | Hub `license: cc-by-4.0`, whose own card calls the base "Apache-2.0-compatible"; self-described "ultra-experimental", "not production"; 932 images of a Roboflow user's UAV vehicle set, six classes, validation precision 0.066; `.pt` 121,379,158 bytes (sha256 `3d259462916d07ec32c0c777eae8f48986497df625e8830070e80ab4fb1bccf2`), `.onnx` 108,405,888 bytes | not admitted: CC-BY-4.0 is not on the permitted list, so the weights axis is unknown; the dataset's image origin is unverified; the `.pt` is a pickle; the card disclaims use as a detector |

LSKNet, ReDet, S2ANet and PKINet were not read at a revision: their published weights are
DOTA-trained, so they were not recorded as a separate review. FAIR1M, SSDD, HRSC2016 and
UCAS-AOD were checked only for a Hub checkpoint, and none was found.

What would change the decision is an oriented-box checkpoint published by its authors at an
immutable revision, with a stated permissive weights licence, trained on data that records its
terms and permits commercial use or says nothing of trained models, as a safetensors or ONNX
file that runs on a runtime a driver can load without a compiled extension. Admitting one is then
a driver plus a manifest: `Task.OBB` and the `obb` proposal geometry already exist, so no shared
contract changes. The driver would map the checkpoint's angle to the `ObbGeometry` convention
(radians, y down, the width side along (cos a, sin a)) and refuse a checkpoint that reports only
horizontal boxes.

#### ONNX feasibility

Recorded for the browser lane ([#1587](https://github.com/Robomous/VisionSet/issues/1587)); no
browser execution is claimed. Of the candidates, only `LibreRFDETRn-obb` and the DIOR-R RT-DETRv2
fine-tune publish ONNX files, and both are outside admission above. RT-DETR-style detectors export
without deformable or rotated-RoI operators, which makes them the realistic shape for ONNX
Runtime. MMRotate's rotated RoI-align and rotated NMS are custom operators and do not export to
stock ONNX. An admitted checkpoint would need a measured parity run, as EfficientSAM-Ti had, before
any such claim.

### RF-DETR Keypoint Preview candidate

The checkpoint reviewed for [#1507](https://github.com/Robomous/VisionSet/issues/1507), read on
2026-12-07. **It is not admitted, not curated, and no provider ships.** Two things block it, and the
comparison below says what a provider would have been worth.

| Question | Finding |
| --- | --- |
| Artifact | `rf-detr-keypoint-preview-xlarge.pth`, 163,696,618 bytes, sha256 `2b70ddf51d2b9e026b340030c7d9bd2cdca2532d081ec16fce8d1695b0ce6d98`, md5 `6de511943ee85a547d4c5cb527daf0eb` (the md5 `rfdetr` 1.13.0, commit `db547ad8fcd31b8c08e0422ad289b7e008c33da6`, declares for it). Served from `https://repo.roboflow.com/rfdetr/`, a Google Cloud Storage object last modified 2026-05-20 (generation `1779314862769829`) |
| Revision | None. There is no Hugging Face repository: the `Roboflow` organisation lists RF-DETR detection and segmentation repositories and no keypoint one, and the guessed names return 401. The URL serves whatever object is current, so it pins nothing, and the upstream page says "API surface and checkpoint weights may change before the stable release". The third-party Hub copies found (MLX, ExecuTorch) are other people's re-uploads in other runtimes, which the policy does not read as the publisher's |
| Weights licence | Apache-2.0, stated by Roboflow in the keypoint page's checkpoint table; the code repository is Apache-2.0 at the same commit. Neither is the missing piece |
| Lineage | The page says the preview is "pretrained on the Microsoft COCO dataset" on a DINOv2 backbone, 40.7 M parameters, 576 by 576 input, 71.8 keypoint AP on COCO val2017. No dataset or pre-training record beyond that sentence was found |
| Format | A PyTorch pickle. Its opcodes were read without executing it: they reference only `collections.OrderedDict` and torch tensor and storage rebuilders, and `torch.load(weights_only=True)` loads it (740 tensors under one `model` key). It is not safetensors, and the policy loads safetensors only |
| Runtime | `transformers` 5.27.0 (the newest on PyPI; 5.26.0 is locked here) has `RfDetrForObjectDetection` and `RfDetrForInstanceSegmentation` and no keypoint class. The checkpoint's keypoint head, the keypoint query initialisers, the encoder-output keypoint embeddings and the decoder's keypoint position embeddings (for example `transformer.keypoint_query_initializer.*`, `keypoint_head.keypoint_proj.*`, `keypoint_embed.layers.*`) have no counterpart there. The only code that runs it is the `rfdetr` package (1.13.0, released 2026-12-04, depending on `supervision`, `pydantic`, `pyDeprecate` and others beside `torch`), which is not a dependency of VisionSet |

**Why it is not integrated.** Admission is per exact revision, and this artifact has none: a pickle on
a mutable URL with an md5 cannot be pinned by a manifest's sha256 and Hub revision, and re-hosting a
converted copy would make Robomous the publisher of a preview that Roboflow says may change. Running
it would also need either a port of the keypoint decoder into the Transformers drivers or a new
runtime dependency on `rfdetr`, and neither follows from the existing policy. A dependency added only to
make one preview run is what the policy is meant to prevent. Nothing here weakens a gate. What would change the answer is a
publisher-hosted, revisioned safetensors checkpoint with a `transformers` keypoint class, or the
publisher's stable release.

**What is advertised.** Nothing. The catalog offers no RF-DETR keypoint or person-box entry, no
`pose` offer from RF-DETR, and the multi-task catalog is unchanged: RF-DETR detection answers a COCO
class list in boxes, RF-DETR-Seg in masks. The existing detection and segmentation drivers are
untouched.

**What the checkpoint does, measured outside the repository.** Run with `rfdetr` 1.13.0 and
`torch` 2.15.0+cu132 in a throwaway directory, never added to the lockfile, on an i7-12700K and an
RTX 5070 Ti, on two 760 by 428 pictures of people on a bridge (the upstream project's own sample
images, not committed here). Both give the same shape of answer:

- **COCO-17, person only.** `num_keypoints_per_class` is `[0, 17]` and, at a 0.01 threshold, all 94
  and 100 detections are class 1 (person): no other COCO class is ever emitted with joints. Output is
  one `(17, 2)` array of native-pixel points per person, in the COCO joint order, with a per-person
  box and score.
- **Boxes.** Usable. Against `Roboflow/rf-detr-seg-large` (the cached repository's person boxes at
  threshold 0.3), the best IoU of the 13 pose boxes at threshold 0.3 was 0.79 to 0.99 for 12 of them
  and 0.58 for the one scored 0.42.
- **Confidence is not visibility.** Each joint carries a model confidence (`keypoint_confidence`,
  0 to 1) and a covariance; there is no visible, occluded or absent output, so a provider would have
  to leave visibility unset and not derive it from a threshold.
- **Orientation and coordinates.** Points come back in the picture's own pixels, resized internally to
  576 by 576, so no inversion is left to the caller.

**Comparison with RTMPose-m.** RTMPose is [#1602](https://github.com/Robomous/VisionSet/pull/1602), run from its last commit before
the merge, `137fcfdd67a11ffce7ccc65d49019637114ae3e9`, in a separate worktree; its provider, export
script and manifest are unchanged in the merged code. Its ONNX graph was rebuilt with `scripts/pose_models/rtmpose/export.py` from OpenMMLab's
`rtmpose-m_simcc-coco_pt-aic-coco_420e-256x192` checkpoint, reproducing the manifest's sha256
`1a921cb472a657801d8912931b36bf4e4329431e2c04e108d0c045bc323500ab` exactly (the published copy at
`models.robomous.ai` returned 404 that day; on 2026-12-08 it served the file with HTTP 200, 54,368,104 bytes and the same SHA-256, so the hosting gap is closed). It ran through
`RtmPoseEstimator`, with ONNX Runtime 1.29.0 on CPU and 1.32.0 on CUDA, **given RF-DETR's person boxes
as its ROIs**: the same people by construction, and RTMPose's latency excludes a detector.

| | RF-DETR Keypoint Preview | RTMPose-m 256x192 |
| --- | --- | --- |
| Input | 576 by 576, whole picture | 192 by 256 crop per box |
| Weights | 163.7 MB pickle, 40.7 M parameters, no revision | 54.4 MB ONNX, pinned sha256 |
| Needs a detector | no, boxes and joints in one pass | yes |
| CPU, median of 10, two pictures | 414 and 428 ms | 41 and 46 ms |
| CUDA, median of 10 | 21.4 and 21.1 ms (260 MB peak allocated) | 14.0 and 15.7 ms |
| Joint score | model confidence per joint | model score per joint |
| Visibility | none | none |

Pose agreement is the only quality measure here: no ground truth exists for these pictures, so
nothing below is accuracy. The OKS of RTMPose's joints against RF-DETR's, using COCO's sigmas and
the box area, was 0.96 to 0.98 for all six people in the first picture and 0.98, 0.98, 0.91 and 0.86
for four of the seven in the second. The other three (boxes 87 to 156 px high, scored 0.33 to 0.58)
scored 0.44, 0.51 and 0.24, with the largest joint disagreements, 0.29 to 0.30 of the box diagonal,
at an elbow or a wrist. Which of the two is right on those three was not judged.

**Decision.** RF-DETR Keypoint Preview is **unsupported** in this release. COCO-17 pose is served
by RTMPose-m, which is admitted; this checkpoint can be reconsidered under the conditions above, with
its capabilities marked experimental until the stable release.

### Sequence tracking

Tracking for [#1585](https://github.com/Robomous/VisionSet/issues/1585) admits no new checkpoint
and changes no verdict. Detection-based association runs on a detector's existing `detect` offer
in `bbox`, so every admitted detector above can be used, at the revision its manifest pins. The
recorded run used `ustc-community/dfine-small-coco`
([evidence](../../inference-model-reference.md#real-inference-on-demand)).

The tracking mode `mask_propagation` stays refused with `TRACKING_MODE_UNSUPPORTED`: the track
proposal path calls no sequence session ([why](inference.md#video)). Keyframe propagation, which
does, runs on SAM 2.1 under the runtime admission below.

### SAM 2.1 mask propagation

Admission covers a checkpoint on a runtime path, so the point-prompt verdict on the SAM 2.1
checkpoints did not carry over to their video path (`Sam2VideoModel`, a per-sequence inference
session). [#1729](https://github.com/Robomous/VisionSet/issues/1729) measured that path on each
pinned revision and admitted it where it passed. The licence axes are the point-prompt entries'
(Apache-2.0 checkpoints, same revisions, same manifests); this adds the runtime evidence. The pairs
and their runtimes are `SEQUENCE_ADMITTED` in
[`inference/sam_video.py`](../../../../src/visionset/inference/sam_video.py); any other checkpoint
opens no session (`SEQUENCE_SESSION_UNSUPPORTED`), and an admitted checkpoint refuses to open one on a
runtime it was not admitted on.

Each checkpoint at the revision the verdict table above pins:

| Checkpoint | `cuda` | `cuda-fp16` | `cpu` |
| --- | --- | --- | --- |
| `facebook/sam2.1-hiera-tiny` | admitted | refused: parity | admitted |
| `facebook/sam2.1-hiera-small` | admitted | admitted | admitted |
| `facebook/sam2.1-hiera-base-plus` | admitted | admitted | admitted |
| `facebook/sam2.1-hiera-large` | admitted | admitted | admitted |

**How it was measured.** `scripts/verify_real_propagation.py`, on demand, never in CI, on
2026-12-12 with `transformers` 5.26.0 and `torch` 2.15.0 (CUDA on an RTX 5070 Ti, CPU on the same
machine). It runs the shipped driver on a generated 16-frame, 384 by 288 fixture (no media is
committed) in two scenarios: *motion*, a striped ellipse moving and growing beside a look-alike
distractor and a checkered square moving the other way; and *occluder*, the same with a grey pole
the objects pass behind. Three objects are seeded: the ellipse by its box on frame 8 (answered as
boxes, so it runs forward and backward), the square by its mask on frame 8, and the ellipse by its
mask on frame 0. Point seeds are not part of the port. The reference is Meta's own
`SAM2VideoPredictor` at `facebookresearch/sam2@2b90b9f5`, loading the `.pt` the same Hub revision
publishes, fed the same pixels in fp32. A checkpoint passes a runtime when:

- two runs answer identically, in both scenarios;
- in *motion*, every object's IoU against ground truth averages at least 0.85 with no frame below
  0.70;
- the driver agrees with the reference to a mean IoU of at least 0.95 per object, in both
  scenarios, and the video path's seed-frame mask agrees with the admitted single-image path's
  (`Sam2Model`, the same box, loaded at the run's precision) to 0.95;
- a caller stopping one object seeded on the first frame after three answers stops the model too:
  one conditioning forward and three tracked, counted on the model, not on the answers;
- on CUDA, device memory left after each of three sessions is the same and smaller than the weights.

**The gate was revised once, after the first run, and the revision is recorded here.** As first
written, the quality floor covered the *occluder* scenario too, and all four checkpoints failed it:
an object a full-height occluder splits is lost, or followed only on its trailing side, from the
frame it is split until the end of the run. The reference implementation fails identically
(agreement 0.96 to 0.9999 per object in that scenario), so the failure is the model's, not the
integration's. Quality is therefore gated on *motion*, and the occlusion result is published as a
limitation, below, rather than hidden.

| fp32, CUDA | tiny | small | base-plus | large |
| --- | --- | --- | --- | --- |
| Mean IoU, *motion* (box at 8 / mask at 8 / mask at 0) | 0.968 / 0.999 / 0.997 | 0.981 / 0.999 / 0.998 | 0.978 / 1.000 / 0.999 | 0.972 / 1.000 / 0.999 |
| Lowest frame IoU, *motion* | 0.933 | 0.944 | 0.944 | 0.933 |
| Mean agreement with the reference, lowest object, either scenario | 0.993 | 0.994 | 0.996 | 0.989 |
| Seed-frame agreement with `Sam2Model` | 0.9996 | 0.9996 | 1.0 | 0.9996 |
| Peak device memory, 16 frames | 627 MiB | 655 MiB | 840 MiB | 1,487 MiB |
| Seconds per *motion* run (3 objects, 16 frames) | 4.0 | 4.2 | 5.2 | 9.1 |

In fp16 on CUDA, small, base-plus and large passed every check with the same *motion* IoU to the
third decimal (lowest frame 0.933 to 0.944), reference agreement of at least 0.991 per object,
seed-frame agreement with `Sam2Model` in fp16 of 0.9996, 1.0 and 0.9996, and peak device memory of
488, 554 and 871 MiB; a *motion* run took 1.6, 2.0 and 3.1 seconds. The CUDA figures above are from
the second run, after the stop check counted forwards and the seed-frame check ran at the run's
precision; the first run's differed only in timings, by at most 0.1 seconds.

On the CPU, in fp32, all four passed every check with the same *motion* IoU as CUDA to the second
decimal, reference agreement of at least 0.989 per object, and peak host memory of 2.5 to 3.5 GiB;
a *motion* run took about 100 seconds for tiny and small, 125 for base-plus and 250 for large. The
CPU run predates the forward-counting stop check, which is the driver's logic, not the device's;
it then counted answers only.

**Real footage, not gated.** The generated fixture is what reproduces; real road footage was run as
well, by hand, through the same driver and the same reference: 60 frames at 5 fps, 854 by 480, from a
traffic-camera clip that is not in the repository (its frames were extracted to a scratch directory
and deleted afterwards). A truck was seeded by its box on the first frame and a car by its box on the
last, so one runs forward and one backward. There is no ground truth, so this measures agreement, not
accuracy. Every checkpoint answered identically twice; the boxes agreed with the reference's to a mean
IoU of 0.981 (tiny), 0.995 (small), 0.986 (base-plus) and 0.993 (large) for the truck, which every
checkpoint kept on all 60 frames, and 0.983 to 0.9995 for the car, which the checkpoints carry back over its last 8 to
17 frames. Peak device memory in fp32 was 835, 862, 1,047 and 1,698 MiB and a run took 19 to 33
seconds; tiny and small in fp16 gave the same agreement to three decimals at 618 and 628 MiB.

**Memory budget.** The weights and the tracking state are on the device; frames are decoded and
resized on the CPU only when the model reads one, so host memory does not grow with the run. One
box seed over 300 frames, the longest run a request allows, peaked on CUDA at 1,978 MiB for tiny and
2,850 MiB for large in fp32 (1,372 and 1,781 MiB in fp16), with about 2.5 GiB of host memory for the
process; tracking state grows with the frames a session has tracked, and an object is run alone, so
seeds add time, not memory. The budget counts the video model alone: a connection that also answers
point prompts loads `Sam2Model` for those separately, so a process serving both holds two copies
of the weights (149 to 856 MiB each in fp32). After a session the device keeps `transformers`' own position-embedding
cache, about 65 MiB, bounded and not growing.

**Limits recorded, not gated.** In *occluder*, every checkpoint and the reference lose the ellipse
seeded on frame 0 from frame 11 (IoU 0) except small, which keeps it (lowest frame 0.995), and every
checkpoint follows only the trailing sliver of the square from frame 13 (IoU 0.09 on frame 15).
Place a keyframe after an occluder: propagation stops at the next keyframe. Objects run one at a
time, so a run with more than one object, or whose earliest seed is not on the first frame, does
most of its work before its first answer, and a stop asked between answers saves only what is left.

**Blockers for the refused pair.** `sam2.1-hiera-tiny` in fp16 on CUDA passed every check but
parity: in *occluder*, on frame 10, it finds the ellipse seeded on frame 0 again (IoU 0.994 against
ground truth) where the fp32 reference has already lost it, and that one frame takes its mean
agreement to 0.938, under the 0.95 bar. Being right where the reference is wrong is still a
divergence the gate exists to catch, so the runtime is refused until a re-measurement passes; the
same checkpoint in fp32 is admitted. MPS and every other runtime were not measured and are refused.

### Depth candidates

The depth checkpoints reviewed for [#1714](https://github.com/Robomous/VisionSet/issues/1714),
read on 2026-12-10 at the revisions named. **One is admitted and curated:
`google/tipsv2-b14-dpt`**, run by the `tipsv2` driver; every other stays a typed-in model that is
never offered `depth`. A `depth` offer reaches a connection only for a curated entry whose
`CuratedModel.depth` declares the output `metric` on evidence read at its revision, and whose every
licence axis is permitted; `relative` and `inverse` are denied outright
([the decision](../decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)).
A depth entry is otherwise held to the rules above, an integrity manifest included.

| Checkpoint, revision | Output, as read | Weights licence, as read | Verdict |
| --- | --- | --- | --- |
| `google/tipsv2-b14-dpt` `da81b552538c453432e7a1efea39737c89580424` | metric: `config.json` bins from 0.001 to 10, a weighted mean of bin centres; metres inferred from the training data, NYU Depth V2, which the card names | Apache-2.0, the card's metadata and License section, in Google's own organisation | **admitted**, the sources and caveats [above](#the-sources) |
| `vinvino02/glpn-nyu` `cb8ce03174424af9a3315da175ead88667f0578c` | metric: `max_depth: 10`, trained on NYU Depth V2 | `apache-2.0` on the card, which says the Hugging Face team wrote it, and every commit is theirs; the first author's own repository, [`vinvino02/GLPDepth@a0485283`](https://github.com/vinvino02/GLPDepth/blob/a048528313ecc319ed8a93383273681486be7fbd/README.md), has no licence file and states "For non-commercial purpose only (research, evaluation etc)", and its MiT-b4 encoder code is under the NVIDIA Source Code License | denied: the publisher restricts the weights to non-commercial use, which a third party's card tag does not override |
| `facebook/dpt-dinov2-small-nyu` `21a14468819a6aa4a1bbe56d872ba8be23184b0f` | metric NYU heads on DINOv2 | `apache-2.0` on the card, in Meta's organisation | not curated: the revision publishes only `pytorch_model.bin`, which safetensors-only loading refuses; the base size likewise |
| `depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf` `8078d68a9c75a972131914f6afd0c1723be0da7f` | metric: `config.json` declares `depth_estimation_type: "metric"`, `max_depth: 20`; fine-tuned on Hypersim | none: the card has no licence metadata and the repository no licence file; this commit is still the repository's latest, so no later revision states one | pending: the Apache-2.0 the GitHub README states for "Depth-Anything-V2-Small" and the `apache-2.0` of the `.pth` repository `Depth-Anything-V2-Metric-Hypersim-Small` (`3bc65d4e14a6786a61acec16453c50e12bf5f338`) are another artifact's, read at another revision |
| `depth-anything/Depth-Anything-V2-Metric-Outdoor-Small-hf` `fd2c22027eaf20374204f14099b8341e1925ad39` | metric: `max_depth: 80`; fine-tuned on Virtual KITTI 2 | none, as the indoor entry | not admissible: as the indoor entry, and Virtual KITTI 2 is under CC BY-NC-SA 3.0, "non-commercial purposes only" |
| `Intel/zoedepth-nyu` `52ae69caf7896c927909b3ceab4249c235e16dc1` | metric: `config.json` bins from 0.001 to 10 m; the card says it estimates "actual metric values"; fine-tuned on NYU Depth V2 | MIT, the card's metadata | pending a maintainer's ruling: its relative pre-training is MiDaS's mix of up to 12 datasets, which the MiDaS README (`isl-org/MiDaS@454597711a62eabcbf7d1e89f3fb9f569051ac9b`) lists as including "Movies", ApolloScape and KITTI. Film frames are under copyright rather than dataset terms silent about models, so [the rule above](#the-publishers-weights-licence-settles-silent-data-terms) does not settle it as written. The weights are 1.38 GB (`model.safetensors`, sha256 `b616e347efc30e64822be28d2464c2fcd0b665b5fdbc9a135d53d168c31c77ab`) |
| `apple/DepthPro-hf` `de816c8ce7168afcb231f96d501d72b869d0beda` | metric, with a focal-length estimate | `apple-amlr`, Apple's research-only model licence | denied: use-restricted |
| `depth-anything/DA3METRIC-LARGE` `4010e39f3634a45bc60553321fb49fb760bd594e` | metric | `apache-2.0` on the card | not curated: it runs on the `depth-anything-3` package, not `transformers`, and a dependency added for one checkpoint is what the policy is meant to prevent |

**The admitted checkpoint, measured.** On 2026-12-10, on an i7-12700K CPU, with `transformers`
5.26.0 and `torch` 2.15.0: the manifest's three files were downloaded through
`visionset inference download` into an empty cache, `visionset inference check-integrity` matched
all three, and `estimate_depth` attached a map to two photographs that are not committed here
(COCO val2017 `000000039769`, two cats on a sofa, 640 by 480; and the `transformers` documentation's
`room.jpg`, 1500 by 865). Every pixel was valid, on the picture's own grid, from 0.81 to 2.24 m and
from 0.97 to 6.23 m, each with one `model_resampled` conversion from the head's 256 by 256 answer;
the library's own `post_process_depth_estimation` gave the same ranges. 3.4 to 6.3 s per picture on
the CPU, model load included. No ground truth exists for either picture, so these ranges are
plausibility, not accuracy: the paper reports a linear-probe NYU RMSE of 0.374 m for B/14, not
this head's.

**What the admission does not say.** The head was trained indoors on NYU Depth V2, so it answers
within 0.001 to 10 m whatever the scene: an outdoor picture is answered in that range and is wrong.
A map it attaches is the model's estimate, named by its source `google/tipsv2-b14-dpt@da81b552...`,
not a measurement; [the decision](../decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)
says what that means for a release.

### Text recognition candidates

Text recognition for [#1713](https://github.com/Robomous/VisionSet/issues/1713) is a defined task
with **no admitted checkpoint**: no entry is curated for it, no driver ships that serves it, and
every checkpoint stays unavailable for it. Nothing here records a candidate, because nothing has
been read.

`text_recognize` is a task and a prompt kind of its own, offered as the tuple
`(text_recognize, text_recognize, {bbox, obb, polygon})`. `text_detect` is not recognition: it finds
regions named by words and reads no string, so it is never paired with the task. A driver declaring
the offer builds a `TextRecognizer`, which answers regions each carrying a transcription.

A `text_recognize` offer reaches a connection only for a curated entry that matches its exact model,
revision and family, whose every evidence axis above is permitted, and only for a local connection.
An unreviewed, pending or denied checkpoint, a typed-in model id and every `http` endpoint stay
without it, and keep any other offer their family declares. An entry therefore needs, read at its
exact revision and not inferred from another artifact:

- **the weights' licence** permitted, and the licences of its code, base model and training data;
- **the training data's terms**: a recognizer is typically trained on scene-text or document sets
  whose terms are not those of the weights;
- **the integrity of the files**: pinned size and SHA-256 for each, in a checkpoint manifest;
- the libraries it runs on at the versions pinned, its provenance and its redistribution terms.

What a recognizer reports as unreadable, and the confidence floor it is held to, are measured per
checkpoint and recorded with its admission; no default is claimed here.

### Lightweight promptable alternatives, evaluated

[#1501](https://github.com/Robomous/VisionSet/issues/1501) asked whether EfficientSAM-Ti, EfficientSAM-S or
MobileSAM should join SlimSAM and SAM 2.1 tiny as backend point-prompt providers. **None was added.** This is
an evaluation outcome, not new inference support: no provider, manifest or catalog entry changed. The
verdicts are in [model admission](#verdicts-recorded-today).

Measured on 2026-12-07 with `scripts/benchmark_promptable_candidates.py` (the script sets itself up with
pinned clones and SHA-256-checked weights, and reads SlimSAM and SAM 2.1 from the local cache). Python 3.13.12,
torch 2.15.0+cu132, torchvision 0.29.2, timm 1.0.31, an i7-12700K with 12 torch threads, and an RTX 4070 as
`cuda`, all in fp32. One positive point on a 640 x 480 image, 1024 long side for every model, medians of 15
(encode) and 30 (decode) runs after two warm-ups; the host was shared (load average 7 to 11), and CPU encode
medians repeated within about 5%. The candidates were run from the pinned upstream code
(`yformer/EfficientSAM@d525f622`, `ChaoningZhang/MobileSAM@f706ad9c`), the served models through the same
selection rule as `sam_provider` (highest predicted IoU of three).

| | EfficientSAM-Ti | EfficientSAM-S | MobileSAM | SlimSAM-77 | SAM 2.1 tiny |
| --- | --- | --- | --- | --- | --- |
| Weights on disk | 41.0 MB | 105.7 MB | 40.7 MB | 38.9 MB | 155.9 MB |
| Parameters, total / encoder | 10.2 M / 6.2 M | 26.4 M / 22.4 M | 10.1 M / 6.1 M | 9.7 M / 5.7 M | 31.4 M / 27.2 M |
| Cold load, weights to ready | 0.08 s | 0.15 s | 0.13 s | 0.92 s | 0.93 s |
| CPU encode, median | 1141 ms | 2440 ms | **429 ms** | 915 ms | 749 ms |
| CPU decode, median | 20.5 ms | 19.4 ms | 19.7 ms | 20.8 ms | 19.9 ms |
| CPU peak RSS | 1174 MB | 1583 MB | 1195 MB | 2537 MB | 1640 MB |
| CUDA encode, median | 43.7 ms | 86.4 ms | **16.3 ms** | 118.8 ms | 38.2 ms |
| CUDA decode, median | 2.15 ms | 2.16 ms | 2.28 ms | 2.92 ms | 3.17 ms |
| CUDA peak allocated | 469 MB | 931 MB | **297 MB** | 2594 MB | 543 MB |
| Easy set, mean IoU (20 synthetic images) | 0.991 | 0.992 | 0.991 | 0.991 | 0.998 |
| Agreement with SAM 2.1 on the fixture, mean IoU | 0.996 | 0.997 | 0.996 | 0.997 | n/a |

CPU and CUDA masks agreed to within 1e-4 for every model, and masks came back at the native height and width
for 517 x 333, 333 x 517, 512 x 384 and 384 x 512 inputs. A harder synthetic set (clutter, low contrast, a
two-tone object clicked on an inner patch) separates nothing useful: the top-predicted mask is the inner patch
for every model but MobileSAM, while the best of the three masks scores 0.97 to 0.99 for all five, so it
measures each model's IoU ranking rather than its masks. Peak CUDA memory for SlimSAM and SAM 2.1 matches the
[recorded run](../../inference-model-reference.md#real-inference-on-demand) within 9%.

**Prompt constraints, from each model's code.** EfficientSAM takes at most six points and silently drops the
rest. Its label 0 has no learned embedding, so a negative point acts as a positive: in a probe it moved the
mask from the clicked object (IoU 0.99) onto a second one (IoU 0.49 against the clicked object). EfficientSAM
therefore never declares negative prompts, as the browser entry does not, and it accepts no mask prompt.
MobileSAM follows SAM: any number of points, labels 0 and 1, boxes and a mask input. Its predicted IoU can exceed
1 (about 1.02), which the drivers' existing clamp already handles.

**Value over what ships.**
- EfficientSAM-Ti: no. It is slower than SAM 2.1 tiny on both devices (1141 against 749 ms on a CPU, 43.7
  against 38.2 ms on CUDA), no more accurate, and cannot take negative points. Its advantages, a 3.8x smaller file and a lower memory footprint than SAM 2.1 tiny, are small
  next to SlimSAM, which is the same size and already ships.
- EfficientSAM-S: no. 2.7x the size of SlimSAM and 2.3 to 3.3x slower than SAM 2.1 tiny.
- MobileSAM: yes on speed and memory (1.7x faster than SAM 2.1 tiny on a CPU, 2.3x on CUDA, about half the
  GPU memory), but it is not eligible, so it is not offered.

**Why nothing was integrated.** The weights axis decides MobileSAM: its repository states a code licence only,
and the Hub copies of the same bytes carry contradicting tags. EfficientSAM's weights are permitted by the same
publisher rule as SlimSAM's, but both candidates are pickles loaded by their authors' packages, which the
safetensors-only loader refuses, and neither has a `transformers` class (the upstream pull requests were closed
unmerged). Serving them would need a new driver, a new runtime dependency and an exception to the loading
rule, for no gain (EfficientSAM) or for an unlicensed model (MobileSAM). Nothing was weakened to make either pass,
and no CPU or CUDA path was added, so there is no new execution path to evidence beyond the measurements above.

**Not verified.** fp16, `mps`, boxes and mask prompts on the candidates, quality on real photographs beyond the
repository fixture (three prompts), and the SA-1B and SAM-teacher terms themselves (recorded as a caveat, not read
as a grant). The browser EfficientSAM-Ti verdict is unchanged: pending until its manifest source and the hosted
registry manifest are re-pointed together.

## The artifact manifest

`ArtifactManifest` is one shape for a Hugging Face checkpoint and for an ONNX conversion of
one. It is the narrowing source the tuples decision names: the offers it lists are the only
ones verified for that exact artifact.

| Field | What it holds | Refused when |
| --- | --- | --- |
| `model_id`, `revision` | The identity. A checkpoint's revision is its whole commit; an ONNX artifact's is the first twelve hex digits of each file's SHA-256, joined by `-` - a name, while integrity rests on the full digests in `files` | a branch, a tag, an abbreviated or upper-case hash, a trailing newline; an ONNX revision that does not match its files |
| `kind` | `checkpoint` or `onnx` | - |
| `source` | Repository and commit the weights were published at | not a whole commit; for a checkpoint, a commit other than its own |
| `files` | Every file: relative path (kept in NFC), size, SHA-256 | none listed, a digest missing or malformed, a path that is not its own normal form (`./a`, `a//b`, a trailing `/`), absolute, escaping the root, or carrying `\`, `:` or a control character, or a file whose suffix, in any case, is not `.safetensors`, `.onnx`, `.json`, `.txt` or `.model` |
| `adapter` | Adapter name and contract version | - |
| `offers` | The verified `(task, prompt)` pairs, from the kernel's `Task` and `ModelCapability` vocabularies | empty, repeated, outside the vocabularies, or `depth` |
| `runtimes` | Where the offers were verified on real weights. Empty is a statement that no run was recorded, never read as verification | repeated |
| `constraints` | Named limits, such as `max_points` | - |
| `onnx` | Opset, dtype, the execution providers verified, each graph's inputs and outputs (name, dtype, shape), and the conversion: source checkpoint file, tool, tool version and exporter. For EfficientSAM-Ti the tool version comes from the exporter's local build report, which is not committed, so it is recorded but not verifiable from the repository | missing on an ONNX artifact, present on a checkpoint, or a graph for a file that is not listed |
| `evidence` | The admission evidence above | - |
| `curated` | A claim that the artifact may appear in a curated offering. Required, no default | `true` while the derived admission is anything but admitted |

A checkpoint manifest lists safetensors weights; nothing that loads code is ever listed, which
is the same line [the downloader](inference.md#shared-weights-checks-repair-and-coordination)
draws. The file digests are plain SHA-256 over the file's bytes - what
`inference/integrity.py` computes for a Hub snapshot - so a manifest adds no cache and no
second digest scheme. A catalog lists each model identity once, compared without case
(`require_distinct_identities`): a checkpoint answering several questions is one entry with
several offers, never one entry per task list.

The browser's manifests live in
[`frontend/app/src/data/browserInference/manifests/`](../../../../frontend/app/src/data/browserInference/manifests/)
in this shape and these field names. `admissionCatalog.ts` reads each model's identity, digests,
sizes, source and opset from its manifest rather than restating them, and the Python suite
validates every manifest file against the kernel model, refuses one whose derived admission is
denied, and checks that the TypeScript `ArtifactManifest` interface declares exactly the kernel's
field names. The app derives each browser model's verdict from what its manifest records
(`verdictOf`, which the Python suite holds equal to the kernel's), refuses to offer a denied one,
and keeps a pending one offered for an explicit download; the editor's Browser target badges it
*Pending review* as the New model dialog does a server entry, and says why.

### Backend checkpoint manifests

A curated server-side checkpoint's manifest is a data file in
[`src/visionset/inference/checkpoint_manifests/`](../../../../src/visionset/inference/checkpoint_manifests/), named for
the model id with `/` as `--`, in this shape less `evidence`: what was read about the revision is
stated once, on the curated entry, and the file states what the revision is, byte for byte.
`inference/manifests.py` composes the two into the kernel value, and only for a revision an
installed driver curates; it refuses a file whose identity, Hub repository or adapter (the entry's
family) is not its entry's, or whose `curated` claim the entry's evidence does not admit.

Each lists exactly the files a load reads: the safetensors weights, `config.json`, the processor
and preprocessor configs, and the tokenizer files where there are any. An LFS file's SHA-256 and
size were read from the Hub tree API at the pinned commit; a small file's SHA-256 was computed over
its bytes, fetched at the commit, after checking them against the commit's git blob id. Nothing is
inferred: a revision whose digests cannot be read - SAM 3, whose gated files' digests the Hub
withholds - has no manifest, and its `integrity` axis says why. On 2026-12-03 three manifests were
also checked against copies already in a local Hub cache - SlimSAM and Grounding DINO base whole,
Grounding DINO tiny without its weights - and every file matched; the two whole ones loaded
offline from a cache holding nothing but their manifest's files. SAM 2.1 tiny was downloaded from
the Hub through `fetch_weights` into an empty cache: the size was quoted from its manifest, exactly
its five files arrived, the integrity check passed against the manifest and the snapshot read
`available`, and the model loaded offline from it. The small, base-plus and large manifests were
not exercised against real bytes. On 2026-12-04 the four RF-DETR manifests were each downloaded
through `visionset inference download` into an empty cache: exactly their three files arrived,
`check-integrity` matched all three, and each model loaded offline from that cache. The six
RF-DETR-Seg manifests were built the same way and have not yet been exercised against a download.
On 2026-12-06 the four D-FINE manifests were each downloaded through `visionset inference download`
into an empty cache by `scripts/verify_real_inference.py`: exactly their three files arrived,
`check-integrity` matched all three, and each model loaded offline from that cache. On 2026-12-10 the
TIPSv2 DPT manifest was downloaded the same way, by hand, into an empty cache: exactly its three
files arrived, `check-integrity` matched all three, and the model loaded offline from it.

Every consumer of a curated revision's files reads its manifest, through one function,
`manifest_for(model_id, revision)`:

| Consumer | What it reads from the manifest |
| --- | --- |
| Download planning (`weights.download`) | The hub's listing is checked against the manifest first - each file listed, with the manifest's size and an LFS file's SHA-256 - and a contradiction is refused before anything is fetched. Then exactly the manifest's files are fetched (`allow_patterns`), still under the pickle exclusions, and no digest record is written: the manifest is the record |
| Size estimation (`weights.measure`, `download_size`) | The listed sizes, with no network |
| Offline readiness (`availability.snapshot_inventory`, `missing_files`) | The listed files: a cache holding them all is available, whatever else it holds |
| Integrity checking and repair (`integrity.verify_snapshot`) | The listed SHA-256s, before any record or Hub listing |
| Execution (`require_safetensors_snapshot`, called by each driver before it loads) | The listed files, as the safetensors evidence |

A revision with no manifest - a typed-in model, another revision of a curated one - keeps the
Hub-listing path those consumers had before. The manifest adds no cache, no registry and no
download mechanism, and implements no adapter: `adapter` names the curated entry's family, the
driver that already runs it, and a future adapter is named the same way with its own contract
version.

## What enforces it today

Each rule below is held by a test, so a change that weakens one fails a build rather than a review.

| Rule | Held by |
| --- | --- |
| An axis with nothing recorded (`implementation_license`, `weights_license`, `base_model`, `training_data`, `runtime_dependencies`, `redistribution`, `provenance`, `integrity`) leaves the checkpoint pending, and an unknown one is never admitted | `tests/kernel/test_admission.py`, parametrized over every axis |
| One restricted axis denies and outranks an unknown one, whichever axis it is, `redistribution` included | `test_one_restricted_axis_denies_and_outranks_unknown` |
| Weights-licence evidence read at another revision than the weights' own is stale and counts as unknown | `test_weights_evidence_read_at_another_revision_is_stale` |
| A curated server entry is admitted, or it is not curated; the only exception is a named list of pre-policy entries, to which nothing is added. A browser manifest is never denied, and is never admitted while its weights licence is not permitted | `tests/inference/test_curated_admission.py`, `test_unverified_browser_weights_are_never_admitted` |
| Integrity rests on a manifest: an entry whose files have no pinned size and SHA-256 cannot be admitted | `test_an_admitted_entry_has_a_manifest_and_integrity_rests_on_it` |
| A Hub checkpoint is fetched and loaded as safetensors only, and a pickle-only one is refused before anything is downloaded; an ONNX conversion is held by its pinned manifest instead | `tests/inference/test_safetensors_only.py`, `test_curated_admission.py` |
| Runtime licence evidence names the versions that are locked, so a dependency bump forces a re-read | `test_runtime_licence_evidence_names_the_versions_that_are_locked` |
| Every admitted curated entry's [admission record](admission-record.md) has a manifest, every file pinned by SHA-256, only `safetensors` or `onnx` weights beside `json`, `txt` and `model` data files, and a non-zero weight footprint; every question its family declares is one its manifest offers, and the list of named exceptions is empty and may only shrink; a runtime with no recorded run is stated as having no evidence, never assumed to pass. Every browser manifest has a record per runtime it records, held to the same files, formats and declared questions. A peak memory is stated only where a recorded run measured it for that revision and runtime, and every other record says `not measured`. The [audit contract](admission-record.md#the-audit-contract) lists each assertion and the refusal tests behind it | `tests/inference/test_admission_records.py` |
| No model weights are bundled: no tracked file, no file a `frontend/` npm package could pack, and nothing in a wheel has a checkpoint suffix, whatever the case of the name. The suffix list includes every format a download skips as weights except `.tar`. The test runs on every pull request, before anything is built, so there the npm check reads only what a package ships from its source tree; it runs again after the frontend build, where every package's `files` entry must exist, so each `dist/` is read | `tests/architecture/test_no_bundled_weights.py` and `tests/packaging/test_wheel.py` (`WEIGHT_SUFFIXES`) |

The [admission record](admission-record.md) lists, per curated checkpoint or browser model and
runtime, what the evidence and the manifest already state; it is derived, and the evidence is still
stored per checkpoint. A manifest's `runtimes` says where its offers were verified on real weights,
and the record's weight bytes are the manifest's listed sizes, not a measurement. Its peak memory is
the figure a published run measured for that exact revision on a runtime its manifest records a run
on (`inference/memory_measurements.py`, each figure citing the table row that states it), or
`not measured`; a test refuses a figure that names no such record and fails if the cited row no
longer states it. No
latency is recorded on the record.

**No memory budget per checkpoint.** A measured peak describes one recorded run; it is not a
budget, and nothing refuses a load or a run in advance for lack of memory. Most records say
`not measured`, and weight bytes leave out activations, the processor's tensors and the runtime's
own overhead. What exists instead:

- **Allocation failures are translated.** On the torch drivers, a failure while loading or
  running is answered as `InferenceOutOfMemory`, with a remedy that says whether host or device
  memory ran out, and any other failure is raised as it was. This is `inference/_memory.py`: SAM,
  SAM 2.1 propagation, Grounding DINO, RF-DETR and D-FINE, SigLIP 2, OWL, UperNet and TIPSv2 DPT.
  RTMPose runs on ONNX Runtime. Only an allocation failure while running the graph is
  `InferenceOutOfMemory`, recognised from that runtime's messages without telling host memory from
  device memory; a failure while loading the graph is `InferenceConnectionNotRunnable`.
- **Bounds by count, not bytes.** The shared provider pool keeps at most two loaded models
  (`inference/cache.py`), and a SAM model keeps eight image embeddings. The curated SigLIP 2
  embedder behind dataset embeddings and analytics is outside that pool: it keeps one model of its own per
  device, beside the two. RTMPose runs at most 16 person crops per call. The embedder runs a
  forward pass once 16 images or 16,000,000 decoded pixels are held, so a single larger image is
  held whole.
- **The [SAM 2.1 propagation budget](#sam-21-mask-propagation).** It is device and host memory
  measured on recorded runs, not a check made before a run.
- **The export budget** (`ExportBudget`: 100,000 files and 64 GiB per export that runs a recipe).
  It bounds what an export writes to disk, not the memory a model uses.

## Related

- [inference](inference.md) - the curating rules and the shared weights checks.
- [admission record](admission-record.md) - the per-runtime record derived from the evidence and the manifest.
- [Browser model licences](../../inference-model-reference.md#licence-and-integrity-of-the-browser-models).
- [A model is offered as tuples, never as sets](../decisions/a-model-is-offered-as-tuples-never-as-sets.md).
- [The Models page](../../inference-model-reference.md#the-models-page) - where a verdict reaches the New model list: badge, disabled when denied, never the default.
