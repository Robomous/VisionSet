# admission record

An admission record states, for one curated checkpoint revision on one runtime, everything already
recorded about it in one place: the verdict, the weights' licence evidence, whether every file is
pinned, the file formats, the bytes the weights weigh, and whether a run on that runtime was
recorded. It is derived, never written down:
[`kernel/domain/admission_record.py`](../../../../src/visionset/kernel/domain/admission_record.py)
reads the curated entry's evidence and its [artifact manifest](model-admission.md#the-artifact-manifest),
and adds no field to either. A manifest whose model id, revision or source revision is not the
entry's is refused, never attached.

**It is an audit and gates nothing.** It does not decide whether a checkpoint is offered or run;
the [admission verdict](model-admission.md#the-policy) still does. It does not cover capability
either: the questions a manifest's `offers` were verified to answer are not in it.
[#1787](https://github.com/Robomous/VisionSet/issues/1787) stays open for that.

## What a record holds

| Field | Derived from |
| --- | --- |
| Model and revision | The curated entry |
| Verdict | The entry's own admission, depth included where it declares one |
| Weights licence | The `weights_license` axis verdict, read at the weights' revision, and the licences its evidence states |
| Manifest | Whether a [backend checkpoint manifest](model-admission.md#backend-checkpoint-manifests) exists for the exact revision |
| All pinned | Every listed file carries a whole SHA-256: 64 lower-case hexadecimal characters, nothing more. A missing manifest, or one listing no files, pins nothing |
| Formats | The lower-case suffixes of the listed files |
| Weight bytes | The sizes the manifest lists for its `.safetensors` and `.onnx` files, summed; a pickle-style file adds nothing. Nothing is measured or downloaded |
| Runtime evidence | `recorded` when the manifest's `runtimes` names the runtime, which says its offers were verified on real weights there; otherwise no evidence |

A record is built for every runtime a form offers a server connection (`cpu`, `cuda`, `mps`) and
for any further runtime a manifest records. **A runtime with nothing recorded is never assumed to
pass**: its runtime verdict is at least pending, with the reason `no evidence for this runtime`,
and a denied checkpoint stays denied. An admitted checkpoint with no recorded run on a runtime is still
offered there, because the curated list reads the checkpoint's verdict; the record only says that
nobody has run it there.

## What an admitted record must show

Every admitted record in the shipped catalog has a manifest, every file pinned by SHA-256, only
trusted formats - weights as `safetensors` or `onnx`, and the `json`, `txt` and `model` data files
beside them - and a non-zero weight footprint. A pickle-style weight file (`.bin`, `.pt`, `.pth`,
`.ckpt`, `.pkl`, `.pickle`) is never trusted. A record that breaks one of these says which, in its
`findings`. `tests/inference/test_admission_records.py` holds every admitted record to them, and
holds the table below to the derived records.

SAM 3 is denied and has no manifest, because the Hub withholds its gated files' digests; its record
says so, and no rule above is relaxed for it.

## The records today

Server-side curated entries only. A browser manifest runs on the browser runtime, and its verdict
is in the [verdict table](model-admission.md#verdicts-recorded-today).

| Model | Revision | Verdict | Weights licence | Manifest | All pinned | Formats | Weight bytes | `cpu` | `cuda` | `mps` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `Zigeng/SlimSAM-uniform-77` | `79c09c1ce6b4ae51f00634ed171d9b8e888f6911` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 38,931,272 | recorded | recorded | no evidence |
| `facebook/sam2.1-hiera-tiny` | `de431c4043854a71d8101e17995dfe596bf101a5` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 155,908,064 | recorded | recorded | no evidence |
| `facebook/sam2.1-hiera-small` | `ee5bba1d82bb8749febdf90f45e84b687142ba03` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 184,305,280 | no evidence | no evidence | no evidence |
| `facebook/sam2.1-hiera-base-plus` | `b7320756a13354e7530a63935656d35b2f91a290` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 323,476,296 | no evidence | no evidence | no evidence |
| `facebook/sam2.1-hiera-large` | `665f8e2ad61cf5f53d65644ff27c8ee525124610` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 897,897,416 | no evidence | no evidence | no evidence |
| `facebook/sam3` | `3c879f39826c281e95690f02c7821c4de09afae7` | denied | restricted (`SAM License`) | no | no | - | - | no evidence | no evidence | no evidence |
| `IDEA-Research/grounding-dino-tiny` | `a2bb814dd30d776dcf7e30523b00659f4f141c71` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors`, `txt` | 689,359,096 | recorded | recorded | no evidence |
| `IDEA-Research/grounding-dino-base` | `12bdfa3120f3e7ec7b434d90674b3396eccf88eb` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors`, `txt` | 933,400,872 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-nano` | `9f201577d9415f0378084748d27e68586e6b3600` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 121,926,336 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-small` | `3bdc465063270f99769da5a1b4c00c68bd2d439d` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 128,504,496 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-medium` | `1b5b672408f86dd38e05dd3cf3f2e0834e545a59` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 134,812,328 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-large` | `f62f7dd5252b61097cbace33886045816dadbde9` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 135,795,376 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-seg-nano` | `472badbc863609789ce1f69311244c670bdfd2b9` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 134,376,252 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-seg-small` | `f4dbd7b1421861b638a68ceb50dbde7d64395307` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 134,910,788 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-seg-medium` | `f9bac6edd3c55fb39f765c3425464dccfde0d503` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 142,846,748 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-seg-large` | `ae012d516cf1fedb21df93fb384debe15df68f29` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 144,917,628 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-seg-xlarge` | `f8279a8b62d262ccea3d901485a71a84235c38ae` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 152,527,660 | no evidence | no evidence | no evidence |
| `Roboflow/rf-detr-seg-xxlarge` | `4a183fe0213deba48a862e16d9e8a69b176cf3df` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 154,665,780 | no evidence | no evidence | no evidence |
| `ustc-community/dfine-small-coco` | `f79e65b5fbb33ceb9d3ebba042955d7410c608f8` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 41,497,620 | no evidence | no evidence | no evidence |
| `ustc-community/dfine-medium-coco` | `4ab9f5e466432f4fcf9a9a023da6aa5ecc9c9829` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 78,699,728 | no evidence | no evidence | no evidence |
| `ustc-community/dfine-large-coco` | `aa8f8211545e4cff5adf52ea512f9ac74a9824ec` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 125,618,504 | no evidence | no evidence | no evidence |
| `ustc-community/dfine-xlarge-coco` | `ea4f6be7350bbe3c199ec6febc74168346cb5a68` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 251,619,400 | no evidence | no evidence | no evidence |
| `google/siglip2-base-patch16-224` | `75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `model`, `safetensors` | 1,500,800,904 | no evidence | no evidence | no evidence |
| `google/owlv2-base-patch16-ensemble` | `cfd3195ba4ea9592eec887ded089f4c08eff231d` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors`, `txt` | 619,918,824 | recorded | recorded | no evidence |
| `google/owlvit-base-patch32` | `cbc355fb364588351c5d51c7f74465e8e7ec6f72` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors`, `txt` | 612,983,940 | recorded | recorded | no evidence |
| `openmmlab/upernet-convnext-tiny` | `876ffc56b819a829448f7e81e9f8606deef6fb65` | admitted | permitted (`MIT`) | yes | yes | `json`, `safetensors` | 241,053,050 | no evidence | no evidence | no evidence |
| `openmmlab/upernet-convnext-base` | `13a9c410ff779f25236a8d24802d2742e4694e9c` | admitted | permitted (`MIT`) | yes | yes | `json`, `safetensors` | 488,514,240 | no evidence | no evidence | no evidence |
| `robomous/rtmpose-m-coco-256x192` | `1a921cb472a6` | admitted | permitted (`Apache-2.0`) | yes | yes | `onnx` | 54,368,104 | no evidence | no evidence | no evidence |
| `google/tipsv2-b14-dpt` | `da81b552538c453432e7a1efea39737c89580424` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 632,066,716 | no evidence | no evidence | no evidence |
