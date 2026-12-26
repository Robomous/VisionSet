# admission record

An admission record states, for one curated checkpoint revision on one runtime, everything already
recorded about it in one place: the verdict, the weights' licence evidence, whether every file is
pinned, the file formats, the bytes the weights weigh, the questions the checkpoint was verified to
answer, whether a run on that runtime was recorded, and the peak memory a recorded run measured
there or that none did. It is derived, never written down:
[`kernel/domain/admission_record.py`](../../../../src/visionset/kernel/domain/admission_record.py)
reads the curated entry's evidence and its [artifact manifest](model-admission.md#the-artifact-manifest),
and adds no field to either. A manifest whose model id, revision or source revision is not the
entry's is refused, never attached.

**It is an audit and gates nothing.** It does not decide whether a checkpoint is offered or run;
the [admission verdict](model-admission.md#the-policy) still does. No request is matched against
the manifest's `offers`: a schema-prompted run, a pipeline stage and find-by-phrase are matched
against what the entry's family declares, and suggest, which answers a click, checks no declaration
at all.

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
| Offers | The manifest's `offers`: each `task: prompt` question its weights were verified to answer. Without a manifest, none |
| Declared, not offered | The questions the entry's family declares, less the ones the manifest offers |
| Runtime evidence | `recorded` when the manifest's `runtimes` names the runtime, which says its offers were verified on real weights there; otherwise no evidence |
| Peak memory | The peak a published run measured for this exact revision on this runtime, with what it counts and the table row that states it (`inference/memory_measurements.py`); otherwise `not measured`. Only on a runtime the manifest records a run on, so a denied checkpoint without a manifest has none. `cuda` covers every CUDA device: a figure measured on `cuda` and `cuda:1` is the higher of the two, and the OWL figures do not record which device or phase they were taken on. Never estimated from the weight bytes, which leave out activations and the runtime's own overhead |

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
`.ckpt`, `.pkl`, `.pickle`) is never trusted. Its manifest offers at least one question, its family
declares at least one, and every question the family declares is one the manifest offers: a
declared question nobody verified would be served unverified. A record that breaks one of these
says which, in its `findings`. `tests/inference/test_admission_records.py` holds every admitted
record to them, and holds the table below to the derived records.

A manifest may offer a question the family does not declare. That is not a finding: the weights
were verified to answer it, and nothing that matches the family serves it. A schema-prompted run -
pre-labeling, detection, a pipeline's detector stage - resolves its question against the family in
`resolve_offers`, and the same test holds that for every admitted entry it resolves only questions
the manifest offers, whether the run names a question or leaves the choice to the family, and
refuses each schema-prompted question the manifest does not offer. The pipeline's segmenter and
pose stages, find-by-phrase and suggest are not covered by that test.

**No admitted entries break the capability rule today.** The five SAM checkpoints, SlimSAM and the
four SAM 2.1 sizes, used to: their family declares the box around the outline a click yields and the
outline for a box, and their manifests offered only the outline for a click. Both prompts were then
run on each checkpoint's pinned weights, and the manifests offer what was measured ([recorded
run](#box-and-click-to-box-evidence)). The test names any entry and question that breaks the rule,
and holds this paragraph to them: a closed gap left in the list fails it, and so does a new one.

SAM 3 is denied and has no manifest, because the Hub withholds its gated files' digests; its record
says so, and no rule above is relaxed for it.

## The audit contract

An enabled pair is an admitted server-side curated checkpoint on a runtime a form offers, or a
browser model on a runtime its manifest records. Every one has a record, and these tests hold each
record and each refusal behind it. Each refusal is
also tested with an input that has to be refused.

| What is asserted | Held by |
| --- | --- |
| One record per entry and runtime, and the catalog is not empty | `test_every_entry_has_one_record_per_offered_runtime` |
| The revision cannot move: a whole 40-character commit for a checkpoint; for an ONNX conversion, the content revision of its files, converted from a whole commit | `test_an_admitted_record_is_pinned_to_a_revision_that_cannot_move` |
| The weights licence is declared, every licence the evidence names is permissive, and the axis verdict is permitted | `test_an_admitted_record_names_the_permissive_weights_licence_it_rests_on`, `test_an_admitted_record_rests_on_pinned_trusted_weights` |
| Every file is pinned by SHA-256, and those digests are exactly what the integrity check re-reads, so nothing falls back to a Hub listing | `test_an_admitted_record_rests_on_pinned_trusted_weights`, `test_an_admitted_records_digests_are_the_ones_an_integrity_check_reads` |
| Trusted formats only. The pickle formats the record names are ones a download skips and a manifest refuses, and are on the no-bundled-weights list, as is every weight format a download skips but `.tar` | `test_an_admitted_record_rests_on_pinned_trusted_weights`, `test_no_layer_trusts_a_format_that_can_run_code`, `test_every_format_a_download_skips_as_weights_is_never_bundled` |
| A runtime is `recorded` only where the manifest records a run, and is otherwise at least pending | `test_a_runtime_without_a_recorded_run_is_never_admitted_on_it` |
| Every question the family declares is offered. A schema-prompted run resolves only offered questions and refuses the rest | `test_an_admitted_entry_declares_only_what_its_manifest_offers`, `test_a_schema_prompted_run_resolves_only_what_the_manifest_offers` |
| Every measured peak sits on the record of its revision and a runtime with a recorded run, is stated in the cited section's row for that model, revision and runtime, and every other record says `not measured` | `test_every_measured_figure_is_on_its_record_and_every_other_record_says_not_measured`, `test_every_measured_figure_cites_its_recorded_run` |
| Every browser manifest has one record per runtime it records; each is at its content revision, converted from a whole commit, every file pinned, trusted formats only, and no finding | `test_every_browser_manifest_has_one_record_per_recorded_runtime`, `test_a_browser_record_rests_on_pinned_trusted_weights_at_a_content_revision` |
| A browser model whose weights licence is not permitted is never admitted, and none is denied | `test_unverified_browser_weights_are_never_admitted`, `test_efficient_sam_ti_names_no_weights_licence_and_stays_pending` |

These tests feed in what has to be refused:

- **A restricted or stale licence.** A non-commercial weights licence recorded as `permitted` is
  still denied, on a runtime with a recorded run too
  (`test_a_restricted_weights_licence_is_denied_even_on_a_runtime_with_a_recorded_run`). Licence
  evidence read at another revision leaves the checkpoint pending
  (`test_weights_licence_evidence_read_at_another_revision_leaves_the_record_pending`).
- **Pickle and other untrusted files.** Each one is a finding (`test_a_pickle_format_is_a_finding`,
  `test_an_untrusted_format_that_is_not_pickle_is_a_finding`). The manifest model refuses to list
  one, and a download refuses a revision with no safetensors weights before fetching anything
  (`tests/kernel/test_artifact_manifest.py`, `tests/inference/test_safetensors_only.py`).
- **Unverified weights.** A checkpoint's file whose bytes differ from the manifest's SHA-256 is
  damaged, a config file included, where the Hub gives only a git object id. A listed file that
  is absent is incomplete. A file the manifest does not list is neither read nor counted. The
  manifest wins over a digest record that disagrees (`tests/inference/test_backend_manifests.py`).
  The Hub-listing path a revision without a manifest takes, and a file the Hub will not digest,
  are covered in `tests/inference/test_integrity.py`.
- **An unsupported capability.** A schema-prompted question the manifest does not offer raises
  `UnsupportedTask` or `UnsupportedPrompt`. A browser adapter that answers a question its manifest
  does not offer, or answers none, is a finding
  (`test_a_browser_capability_its_manifest_does_not_offer_is_a_finding`,
  `test_a_browser_adapter_declaring_nothing_is_a_finding`).
- **Unverified browser weights.** A weights licence read at another revision leaves the model
  pending, and a restricted one denies it on its recorded runtime
  (`test_browser_weights_licensed_at_another_revision_stay_pending`,
  `test_a_restricted_browser_weights_licence_is_denied_on_its_recorded_runtime`), and the editor's
  licence label names a weights licence exactly where the record permits one
  (`test_the_browser_licence_label_agrees_with_the_record`). A file without a
  whole SHA-256, or a pickle file, is a finding
  (`test_a_browser_file_without_a_whole_sha256_is_a_finding`, `test_a_browser_pickle_file_is_a_finding`),
  and a manifest recording no runtime is enabled nowhere
  (`test_a_browser_manifest_recording_no_runtime_enables_nothing`).
- **A memory figure that is not this record's.** One for another revision, runtime or model, or
  for a runtime with no recorded run, is refused, and so is a figure that is not positive or that does not say how and where it was
  measured (`test_a_memory_figure_that_names_no_record_with_a_recorded_run_is_refused`,
  `test_a_browser_memory_figure_for_an_unrecorded_runtime_is_refused`,
  `test_a_memory_figure_is_positive_and_says_how_and_where_it_was_measured`).

Refused means what the [policy](model-admission.md#curating-offering-and-running-are-three-things)
says. A checkpoint that is not admitted is never offered as curated, never the form's default,
and is disabled in the New model dialog when denied. A manifest that claims `curated` for one is
refused, and a snapshot with a recorded damage verdict does not load. Damage is found by an
integrity check, not at load: a Hub checkpoint is not re-hashed against its manifest when it is
downloaded or loaded, while a curated ONNX conversion is hashed as it is fetched. A connection
somebody configured still runs.

Run the contract with:

```sh
uv run pytest tests/inference/test_admission_records.py tests/inference/test_curated_admission.py \
  tests/inference/test_backend_manifests.py tests/inference/test_integrity.py \
  tests/inference/test_safetensors_only.py tests/kernel/test_admission.py \
  tests/kernel/test_artifact_manifest.py tests/architecture/test_no_bundled_weights.py
```

To add a model, record its evidence on every axis in `inference/evidence.py`, with the weights
licence read at the pinned commit. Add the curated entry on its driver, pinned to a whole commit,
and its manifest under `inference/checkpoint_manifests/`, with every file's size and SHA-256. Add
`offers` only for questions run on its real weights, and `runtimes` only where that run was
recorded. A peak memory goes in `inference/memory_measurements.py` only when a published run
measured it at that revision and runtime. Then run the tests above. They fail until the entry is admitted and its family declares
only what its manifest offers. They also fail until this page's table and the
[verdict table](model-admission.md#verdicts-recorded-today) carry its row.

## Box and click-to-box evidence

**Recorded run, 2026-12-14.** `segment` from `box_suggest` and `detect` from `point_suggest` were
run on the five admitted SAM checkpoints, offline, from the pinned snapshots already in a Hugging
Face cache, through the provider's own runner in the repository's environment: Python 3.13.12, torch
2.15.0+cu132, transformers 5.27.0, huggingface_hub 2.7.0, Linux x86_64, every connection in fp32.
torch numbered an NVIDIA GeForce RTX 4070 as `cuda` and an NVIDIA GeForce RTX 5070 Ti as `cuda:1`.
The images are the fixture of [real inference, on
demand](../../inference-model-reference.md#real-inference-on-demand) and its transpose. The box prompt asks for both
regions at once, each by its exact extent, and again with each box grown by 12 pixels; each answer
must be one mask per box, in box order, with IoU at least 0.95 against its region. A mask that only
filled its box would score 0.77 on the circle, so the floor separates an outline from the prompt
handed back. The click-to-box prompt is one click on each region's centroid, its mask turned into a
box by the same step suggest uses for a class that admits only boxes; that box must reach IoU 0.95
with the region's extent. `tests/inference/test_sam_prompts_real.py` reruns the exact-extent half
and the clicks on `cpu` and `cuda` where `VISIONSET_REAL_WEIGHTS_CACHE` names a cache holding the
pinned files.

| Model, revision | Device | Result |
| --- | --- | --- |
| `Zigeng/SlimSAM-uniform-77` @ `79c09c1c` | cpu, cuda, cuda:1 | Pass on all three. Box mask IoU 0.992 to 1.000, the circle's mask against its box 0.770; click box IoU 0.978 to 1.000; confidence 0.998 to 1.0. First box request, loading included: cpu 6.7 s, cuda 0.8 s, cuda:1 0.4 s |
| `facebook/sam2.1-hiera-tiny` @ `de431c40` | cpu, cuda, cuda:1 | Pass on all three. Box mask IoU 0.994 to 0.999; click box IoU 0.978 to 1.000; confidence 0.988 to 0.995. cpu 1.0 s, cuda 0.2 s, cuda:1 0.1 s |
| `facebook/sam2.1-hiera-small` @ `ee5bba1d` | cpu, cuda, cuda:1 | Pass on all three. Box mask IoU 0.997 to 1.000; click box IoU 0.978 to 1.000; confidence 0.990 to 0.997. cpu 1.3 s, cuda 0.1 s, cuda:1 0.1 s |
| `facebook/sam2.1-hiera-base-plus` @ `b7320756` | cpu, cuda, cuda:1 | Pass on all three. Box mask IoU 0.994 to 1.000; click box IoU 0.978 to 1.000; confidence 0.990 to 0.998. cpu 3.2 s, cuda 0.2 s, cuda:1 0.2 s |
| `facebook/sam2.1-hiera-large` @ `665f8e2a` | cpu, cuda, cuda:1 | Pass on all three. Box mask IoU 0.995 to 1.000; click box IoU 0.978 to 1.000; confidence 0.992 to 0.997. cpu 7.0 s, cuda 0.5 s, cuda:1 0.4 s |

The three devices agreed to three decimals on every metric. The click box on the circle is at most
one pixel short on each side of the region's extent, which is the 0.978 to 0.984. Each checkpoint's
manifest now offers both questions. This was not run through an installed wheel, a workspace or the
pipeline's detector stage, and fp16, `mps` and photographs are unverified for these prompts.

## The records today

Server-side curated entries, one row each; a runtime column says whether a run was recorded there,
and the last column gives each measured peak by runtime. Browser models are
[below](#browser-models).

| Model | Revision | Verdict | Weights licence | Manifest | All pinned | Formats | Weight bytes | Offers | Declared, not offered | `cpu` | `cuda` | `mps` | Peak memory |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `Zigeng/SlimSAM-uniform-77` | `79c09c1ce6b4ae51f00634ed171d9b8e888f6911` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 38,931,272 | `detect: point_suggest`, `segment: box_suggest`, `segment: point_suggest` | - | recorded | recorded | no evidence | `cuda` 2,566 MiB |
| `facebook/sam2.1-hiera-tiny` | `de431c4043854a71d8101e17995dfe596bf101a5` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 155,908,064 | `detect: point_suggest`, `segment: box_suggest`, `segment: point_suggest` | - | recorded | recorded | no evidence | `cuda` 502 MiB |
| `facebook/sam2.1-hiera-small` | `ee5bba1d82bb8749febdf90f45e84b687142ba03` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 184,305,280 | `detect: point_suggest`, `segment: box_suggest`, `segment: point_suggest` | - | no evidence | no evidence | no evidence | not measured |
| `facebook/sam2.1-hiera-base-plus` | `b7320756a13354e7530a63935656d35b2f91a290` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 323,476,296 | `detect: point_suggest`, `segment: box_suggest`, `segment: point_suggest` | - | no evidence | no evidence | no evidence | not measured |
| `facebook/sam2.1-hiera-large` | `665f8e2ad61cf5f53d65644ff27c8ee525124610` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 897,897,416 | `detect: point_suggest`, `segment: box_suggest`, `segment: point_suggest` | - | no evidence | no evidence | no evidence | not measured |
| `facebook/sam3` | `3c879f39826c281e95690f02c7821c4de09afae7` | denied | restricted (`SAM License`) | no | no | - | - | - | `detect: point_suggest`, `segment: point_suggest` | no evidence | no evidence | no evidence | not measured |
| `IDEA-Research/grounding-dino-tiny` | `a2bb814dd30d776dcf7e30523b00659f4f141c71` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors`, `txt` | 689,359,096 | `detect: text_detect` | - | recorded | recorded | no evidence | `cuda` 1,916 MiB |
| `IDEA-Research/grounding-dino-base` | `12bdfa3120f3e7ec7b434d90674b3396eccf88eb` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors`, `txt` | 933,400,872 | `detect: text_detect` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-nano` | `9f201577d9415f0378084748d27e68586e6b3600` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 121,926,336 | `detect: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-small` | `3bdc465063270f99769da5a1b4c00c68bd2d439d` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 128,504,496 | `detect: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-medium` | `1b5b672408f86dd38e05dd3cf3f2e0834e545a59` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 134,812,328 | `detect: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-large` | `f62f7dd5252b61097cbace33886045816dadbde9` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 135,795,376 | `detect: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-seg-nano` | `472badbc863609789ce1f69311244c670bdfd2b9` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 134,376,252 | `segment: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-seg-small` | `f4dbd7b1421861b638a68ceb50dbde7d64395307` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 134,910,788 | `segment: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-seg-medium` | `f9bac6edd3c55fb39f765c3425464dccfde0d503` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 142,846,748 | `segment: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-seg-large` | `ae012d516cf1fedb21df93fb384debe15df68f29` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 144,917,628 | `segment: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-seg-xlarge` | `f8279a8b62d262ccea3d901485a71a84235c38ae` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 152,527,660 | `segment: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `Roboflow/rf-detr-seg-xxlarge` | `4a183fe0213deba48a862e16d9e8a69b176cf3df` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 154,665,780 | `segment: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `ustc-community/dfine-small-coco` | `f79e65b5fbb33ceb9d3ebba042955d7410c608f8` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 41,497,620 | `detect: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `ustc-community/dfine-medium-coco` | `4ab9f5e466432f4fcf9a9a023da6aa5ecc9c9829` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 78,699,728 | `detect: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `ustc-community/dfine-large-coco` | `aa8f8211545e4cff5adf52ea512f9ac74a9824ec` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 125,618,504 | `detect: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `ustc-community/dfine-xlarge-coco` | `ea4f6be7350bbe3c199ec6febc74168346cb5a68` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 251,619,400 | `detect: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `google/siglip2-base-patch16-224` | `75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `model`, `safetensors` | 1,500,800,904 | `classify: text_detect` | - | no evidence | no evidence | no evidence | not measured |
| `google/owlv2-base-patch16-ensemble` | `cfd3195ba4ea9592eec887ded089f4c08eff231d` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors`, `txt` | 619,918,824 | `detect: text_detect` | - | recorded | recorded | no evidence | `cuda` 771 MiB |
| `google/owlvit-base-patch32` | `cbc355fb364588351c5d51c7f74465e8e7ec6f72` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors`, `txt` | 612,983,940 | `detect: text_detect` | - | recorded | recorded | no evidence | `cuda` 620 MiB |
| `openmmlab/upernet-convnext-tiny` | `876ffc56b819a829448f7e81e9f8606deef6fb65` | admitted | permitted (`MIT`) | yes | yes | `json`, `safetensors` | 241,053,050 | `semantic: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `openmmlab/upernet-convnext-base` | `13a9c410ff779f25236a8d24802d2742e4694e9c` | admitted | permitted (`MIT`) | yes | yes | `json`, `safetensors` | 488,514,240 | `semantic: class_list` | - | no evidence | no evidence | no evidence | not measured |
| `robomous/rtmpose-m-coco-256x192` | `1a921cb472a6` | admitted | permitted (`Apache-2.0`) | yes | yes | `onnx` | 54,368,104 | `pose: box_suggest` | - | no evidence | no evidence | no evidence | not measured |
| `google/tipsv2-b14-dpt` | `da81b552538c453432e7a1efea39737c89580424` | admitted | permitted (`Apache-2.0`) | yes | yes | `json`, `safetensors` | 632,066,716 | `depth: unprompted` | - | no evidence | no evidence | no evidence | not measured |

## Browser models

A browser model has no curated entry: its [manifest](model-admission.md#the-artifact-manifest),
under `frontend/app/src/data/browserInference/manifests/`, is its whole admission.
`manifest_admission_records` builds one record per runtime the manifest records, with the
manifest's own verdict read at its source revision, the same files, formats, digests and weight
bytes as a server record, and the questions the browser adapter answers as the declared ones.
`BrowserModelAdmission` in `admissionCatalog.ts` fixes those to an outline from positive clicks, so a
manifest that does not offer `segment: point_suggest` is a finding. A manifest that records no
runtime yields no record and is enabled nowhere. Its runtime evidence is the manifest's `runtimes`
together with the execution providers its `onnx` block names; each is a run recorded on real graphs
([browser execution evidence](../../inference-model-reference.md#browser-execution-evidence)).

The browser catalog enforces the record at run time: the app refuses a hosted manifest or graph
whose identity, size or SHA-256 differs from the build's, refuses negative points with
`BROWSER_NEGATIVE_POINTS_UNSUPPORTED`, and never offers a manifest whose evidence records a
restriction. The licence the editor shows is derived from the manifest's evidence: it names the
implementation's licence and states that no weights licence is established until the
`weights_license` axis is permitted at the source revision, as the record reads it.

| Model | Revision | Runtime | Verdict | Weights licence | All pinned | Formats | Weight bytes | Offers | Declared, not offered | Runtime evidence | Peak memory |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `robomous/efficient-sam-ti` | `b19782d049c0-843761ca46f4` | `browser` | pending | unknown | yes | `onnx` | 41,301,678 | `segment: point_suggest` | - | recorded | not measured |
