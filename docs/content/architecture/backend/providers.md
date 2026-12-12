# Writing a provider

**This is not a public extension API in this release.** The contract described here exists so
that this distribution's own drivers run on it - the point of a plugin architecture is proved by
using it before it is published - and it may change in any release without notice or a migration
path. Nothing here is stable, and nothing here is supported for out-of-tree use yet. It is
written down because somebody working inside this repository, or experimenting alongside it,
needs to be able to read what the contract actually is.

**Installing a provider is trusting its author with code execution in the workers**, exactly as
installing any `pip` package is. Discovery loads the class an entry point names, in the server
process and in every background worker, and calls it. There is no sandbox and there is not going
to be one at this layer: a provider that runs a model has to be able to run arbitrary code by
construction. Install one on the same terms you install anything else from an index.

## Closed capabilities, open providers

A capability is what a connection can be asked for, and the vocabulary is
[`ModelCapability`](../../../../src/visionset/kernel/domain/offers.py) - `point_suggest` and
`text_detect` today. **A provider may serve a capability and can never introduce one.** Each
member exists because a surface renders it, so a capability nothing can draw would be a
connection declaring an ability no caller could use.

What a provider adds is a *driver*: the families it serves, the checkpoints it offers by name,
and the object that answers a request. Which families answer to a capability is therefore a
property of the installation rather than of this release.

## The two protocols

Both live in
[`kernel/ports/provider.py`](../../../../src/visionset/kernel/ports/provider.py) and both are
`@runtime_checkable`, so callers ask with `isinstance` on an *instance* - `issubclass` against a
protocol with data members raises.

**`Provider`** is what every driver satisfies:

| Member | What it is |
| --- | --- |
| `provider_id: str` | What the driver calls itself. Distinct from its entry-point name, which is packaging metadata: two strings, and only this one is the contract |
| `families: Mapping[str, ServedFamily]` | Which `model_type` values this driver serves, and for each the questions it answers, as offers |
| `curated: tuple[CuratedModel, ...]` | Checkpoints offered by name. Empty is legitimate - a driver that runs whatever it is pointed at curates nothing |
| `build(connection, *, family, workspace_root) -> Runner` | The thing that will answer for this connection |

`families` is a mapping and not a set, and that is the whole derivation guarantee: a family
acquires an adapter and its declared offers in one edit. Declaring them separately is how a
family comes to run fine while every client filtering on the declaration stops offering it - or
offers it classes the answer can never be written to.

### Declaring offers

A `ServedFamily` is a non-empty tuple of **offers**, each one indivisible
[`ServedCapability`](../../../../src/visionset/kernel/domain/offers.py):

```text
ServedCapability(task, prompt, produces, modality="image")
```

`task` is a `Task` (`detect`, `segment`, `obb`, `pose`, `classify`, `semantic`, `text_recognize`), `prompt` is a
`ModelCapability`, and `produces` is the non-empty set of `GeometryType` shapes *that* offer
answers in. Sets never cross an offer's boundary: a family answering boxes for words and masks for
a point declares two offers, and nothing ever pairs the words of one with the masks of the other.
The rule is settled in
[a model is offered as tuples, never as sets](../decisions/a-model-is-offered-as-tuples-never-as-sets.md).

An offer exists only where the kernel's task table pairs its task and shapes:

| Task | May answer in |
| --- | --- |
| `detect` | `bbox` |
| `segment` | `polygon`, `mask` |
| `obb` | `obb` |
| `pose` | `keypoints` |
| `classify` | `classification_tag` |
| `semantic` | `mask` |
| `text_recognize` | `bbox`, `obb`, `polygon` |

`depth` is in `RASTER_TASKS` instead: its offer produces no shape and is asked with
`unprompted`, and a driver building one returns a `DepthEstimator`. Declaring it is not enough to
be offered it; a connection gets the `depth` offer only for a curated checkpoint admitted as metric
([`offers_for`](../decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)).
`text_recognize` is the one task asked with the `text_recognize` prompt, and that prompt is asked for
no other task: `text_detect` finds regions and reads no string, so it never answers recognition. A
driver building one returns a `TextRecognizer`, and a connection gets the offer only for a curated
checkpoint admitted on evidence ([`recognition_admission_of`](model-admission.md#text-recognition-candidates));
no driver ships one.
Any task in neither table is refused at construction, as are a shape outside the task's row, an
empty `produces` for any other task, any modality but `image`, and two offers of one family
sharing a `(task, prompt)` pair - merge their shapes instead. Offers are kept in one canonical order, so two
drivers declaring the same offers in a different order declare the same family.

`ServedFamily` keeps two read-only **legacy accessors** for code written before offers:
`capability` is the prompt of a single-prompt family and raises `ValueError` for a family asked
with several, and `produces` is the union of every offer's shapes. Neither may be paired with the
other or with `prompts` - that is the cross product offers exist to refuse. Read `offers` and
`prompts`.

**The single-prompt declaration stays valid.** `ServedFamily(capability=..., produces=...)` is
what every driver wrote before offers existed, and it is adapted on construction rather than
migrated: `produces` is partitioned by task - `bbox` to `detect`; `polygon` and `mask` to
`segment`; `obb`, `keypoints` and `classification_tag` to their own task - all under the one
prompt. Nothing is added and nothing lost, so `{bbox, polygon}` becomes one `detect` and one
`segment` offer. A shape no task answers in (`polyline`, `cuboid_3d`, `polyline_3d`) fails the
declaration rather than being dropped, so the adapter is lossless only for the shapes some task
answers in. A plugin whose declaration fails while it loads is skipped by discovery with the
reason, like a plugin pinned to another VisionSet; every other driver still loads. There is no contract version bump: the change is additive
and your `visionset` requirement pin remains the compatibility mechanism.

What ships today, as offers:

| Driver | Families | Offers |
| --- | --- | --- |
| `sam` | `sam`, `sam2`, `sam2_video` | `(segment, point_suggest, {polygon})`, `(segment, box_suggest, {polygon})`, `(detect, point_suggest, {bbox})` |
| `sam` | `sam3_video` | `(segment, point_suggest, {polygon})`, `(detect, point_suggest, {bbox})` |
| `grounding-dino` | `grounding-dino`, `mm-grounding-dino` | `(detect, text_detect, {bbox})` |
| `rf-detr` | `rf_detr` | `(detect, class_list, {bbox})` |
| `rf-detr` | `rf_detr.RfDetrForInstanceSegmentation` | `(segment, class_list, {mask})` |
| `dfine` | `d_fine` | `(detect, class_list, {bbox})` |
| `siglip` | `siglip` | `(classify, text_detect, {classification_tag})` |
| `owl` | `owlv2`, `owlvit` | `(detect, text_detect, {bbox})` |
| `upernet` | `upernet.UperNetForSemanticSegmentation` | `(semantic, class_list, {mask})` |
| `rtmpose` | `rtmpose` | `(pose, box_suggest, {keypoints})` |
| `tipsv2` | `tipsv2_dpt` | `(depth, unprompted)`, no shape; offered only to the admitted checkpoint |
| `stub` | `visionset_stub` | `(segment, point_suggest, {polygon})`, `(segment, box_suggest, {polygon})`, `(detect, point_suggest, {bbox})` |
| `stub` | `visionset_stub_multi` | `(classify, unprompted, {classification_tag})`, `(detect, class_list, {bbox})`, `(segment, point_suggest, {polygon})` |
| `stub` | `visionset_stub_text` | `(detect, text_detect, {bbox})` |
| `http` | `point_suggest` | `(detect, point_suggest, {bbox})`, `(segment, point_suggest, {polygon})` |
| `http` | `text_detect` | `(detect, text_detect, {bbox})`, `(segment, text_detect, {polygon})` |
| `http` | a negotiated offer set | whatever the endpoint declared under one prompt, within what that prompt can deliver |

A point-prompted `detect` offer is the box around the mask the click selected - the same answer
`masks.py` has always turned into either shape.

Which offers answer a question is
[`compatible_offers`](../../../../src/visionset/kernel/domain/compatibility.py) and nothing else:
an offer matches when every axis the question names matches *it*, and it shares a shape with the
question's geometries. Every task list, prompt list and shape list a surface shows is a projection
of that relation - `capabilities_of`, `produces_of` and the wire's `offers` read it, they never
rebuild it from two sets.

`build` is told which family it resolved to rather than working it out. More than one
architecture can answer the same prompt kind while loading through different classes, and a
connection does not always carry the family - it is declared by the snapshot on disk. **`build`
loads nothing**: weights load lazily inside what it returns, so a caller may build one to find
out whether a connection *could* run. What comes back satisfies the port each offer's prompt
implies - `point_suggest` a
[`PointSegmenter`](../../../../src/visionset/kernel/ports/point_segmenter.py), `text_detect` a
[`ModelProvider`](../../../../src/visionset/kernel/ports/model_provider.py), a `pose` offer a
[`KeypointEstimator`](../../../../src/visionset/kernel/ports/keypoint_estimator.py) - so a family offering
both prompts builds one runner satisfying both ports, and answers each prompt only in the shapes
of the offers asked that way.

A runner may also satisfy
[`SequenceSegmenter`](../../../../src/visionset/kernel/ports/sequence_segmenter.py): it opens a
bounded session over one source's frame occurrences, carries box or mask seeds from reviewed
frames through them, and yields one `OccurrencePrediction` per frame in position order. No offer
declares it; a caller negotiates it with `isinstance` through `require_sequence_segmenter`, and a
runner without it is refused with `SEQUENCE_SESSION_UNSUPPORTED`. A session holds nothing until
entered, releases everything when its `with` block ends on any path, takes a thread-safe
cooperative `cancel()` and a `reset()`, and writes nothing. The full contract is in
[A sequence session carries reviewed seeds through frames](inference.md#a-sequence-session-carries-reviewed-seeds-through-frames);
satisfying the port does not admit a model to the path.

**`WeightsSource`** is optional, and a driver whose model runs somewhere else simply is not one:

| Method | What it is |
| --- | --- |
| `price(model_id, model_revision) -> DownloadSize` | What fetching that snapshot would cost, before anybody fetches it. Downloads nothing |
| `family_of(connection) -> str` | The family the downloaded snapshot declares, or `""` if it cannot say. Read from the source's own local cache, never from a network |
| `fetch(connection, *, on_bytes=None) -> Path \| None` | Put the weights in the source's own cache and say where they landed; `None` for a source that keeps nothing on this disk. The source owns where its weights live, never a workspace: the shipped Hugging Face source uses the user's Hub cache, and a pinned ONNX conversion (`rtmpose`) is kept beside it, under `artifacts/<model>/<revision>/` of the per-user metadata directory |

Three methods on a second protocol rather than three more on the first, because a hosted driver
has nothing to fetch, price or read a family from, and three methods whose only implementation is
a refusal is a shape this repository has already paid for twice.

**It reports and does not record.** Moving a connection to `ready`, storing the observed family
and counting what arrived all stay above this line: a number reported by the thing it describes
is not checkable.

**The shipped hosted driver is `http`**
([`inference/http_provider.py`](../../../../src/visionset/inference/http_provider.py)). It serves
`point_suggest` and `text_detect` - its single-capability family names *are* the capability
names, because the family an `http` connection records is what its endpoint declared. An endpoint
answering
`{"model_ref", "capability"}` records that name and is adapted like any single-prompt declaration;
one answering `{"model_ref", "offers": [{"task", "prompt", "produces"}, ...]}` records the offers
in one canonical spelling (`detect/text_detect:bbox;segment/text_detect:mask`), which the
driver's `families` mapping reads back without listing it. Two further limits apply to an
endpoint, and to no other driver:

- **One prompt per endpoint, until clients read offers.** A connection still publishes
  `capabilities` and `produces` beside `offers`, and those are unions: for one prompt they mean
  exactly what they always meant, and across two they would read as pairs nobody declared. So an
  endpoint may declare several offers under one prompt - differing in task or shape - and is
  refused if its offers span two. The rule lifts when clients read `offers`; a driver's own
  families are unaffected.
- **Only what an answer can become here.** A point is answered with a mask this build turns into
  an outline or its box, so a `point_suggest` offer is `(detect, {bbox})` or
  `(segment, {polygon})`. Words are answered in the domain's geometry JSON, so a `text_detect`
  offer is `(detect, {bbox})`, `(segment, {polygon, mask})` or `(obb, {obb})`. Anything else -
  keypoints and tags need schema structure an endpoint cannot see - is refused.

An unknown task, prompt, shape, pairing, duplicate pair, offers across two prompts, an offer
outside those, or a `capability` sent beside offers that do not include it **fails closed**: the
endpoint is refused with `InferenceEndpointUnavailable` naming what was wrong, and nothing is
recorded. Offers identical to a single-capability family record that family's name.

**Strictness follows the declaration.** A runner for an endpoint that declared offers refuses an
answer in a shape its `text_detect` offers did not name. A single-`capability` endpoint's regions
pass through as they always did, and one whose shape the run cannot write is dropped and counted
(`incompatible_geometry`) by the pre-label run, never failing the call. It declares no
`WeightsSource`, and builds a runner that speaks the endpoint contract in
[`docs/content/inference.md`](../../inference.md#serving-a-model-over-http-the-endpoint-contract).
The driver checks the endpoint's host against the host policy in
[`docs/content/security.md`](../../security.md) when the endpoint is stored and again before each
request, through `endpoint_host_problem`.
Resolution for an `http` connection reads the row and nothing else: the driver it recorded (this
one, unless it names another) and the family `test_endpoint` wrote.

## Refusals come from one tree

Every refusal a driver raises - from `build`, from a runner, from a `WeightsSource` - must derive
from `VisionSetError` in
[`kernel/errors.py`](../../../../src/visionset/kernel/errors.py). An implementation library's
exception reaching a surface is a stack trace where a sentence belongs, on every one of the four
surfaces at once.

A runner handed a prompt kind it does not take raises `UnsupportedPrompt` **naming what it does
support**, and never approximates. A resolver that guesses is wrong invisibly: a point-prompt
model read as a detector refuses a click by saying the model "answers text prompts", which is a
confident sentence about some other model.

## Registering it

A provider is discovered through the `visionset.providers` entry-point group, as an exporter is
through `visionset.formats`. The entry point names a **class**, which discovery calls with no
arguments:

```toml
[project.entry-points."visionset.providers"]
my-driver = "my_package.provider:MyProvider"

[project]
dependencies = ["visionset>=0.0.1b1"]
```

Everything a provider says about itself is read straight after that call, so it must be
answerable before any connection exists and without the inference runtime installed. Import your
model library inside a function, never at module scope.

**The prerelease floor is mandatory while VisionSet is pre-1.0, and getting it wrong looks like a
bug in discovery.** Compatibility is your own `dependencies` pin and nothing else - there is no
version member on the contract - and it is checked *before* the entry point is loaded, so a
driver built against a contract this build no longer speaks refuses at discovery instead of
inside a forward pass. The specifier decides exactly as `pip`'s resolver would, which is the
point: a backstop disagreeing with the thing it backs up would be a second gate. The consequence
is that a prerelease sorts **before** its release, so an ordinary-looking `visionset>=0.0.1`
excludes `0.0.1b2` - the very build you are targeting - and your driver is skipped with a
sentence naming both versions. Write `>=0.0.1b1`.

A distribution that pins nothing is compatible: silence is not a refusal, and the in-tree drivers
ship *as* this distribution and so require nothing of it.

Two more facts about discovery worth knowing before you debug one:

- **The scan is kept for the life of the process.** A driver installed while a server is running
  is not seen until it restarts. That is a deliberate trade - a scan costs about 1.3 ms and a scan
  with `load()` about 11 ms, and a driver's declaration is read per connection row.
- **A family two installed drivers both claim is refused, not arbitrated.** There is no honest
  answer where the build cannot say which one would run it, so the connection needing it refuses
  with a sentence naming both drivers and telling you to uninstall one.

## The smallest driver that works

```python
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from visionset.kernel.domain import (
    AssetSegmentation,
    CuratedModel,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    PointPrompt,
    PredictionRequest,
    ServedCapability,
    ServedFamily,
    Task,
)
from visionset.kernel.errors import UnsupportedPrompt


class MySegmenter:
    """Satisfies `PointSegmenter` structurally."""

    @property
    def model_ref(self) -> str:
        return "my-org/my-model@abc123"

    def segment(self, request: PredictionRequest) -> Iterator[AssetSegmentation]:
        if not isinstance(request.prompt, PointPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} answers point prompts; it was asked with "
                f"{request.prompt.kind!r}, which it has no way to interpret"
            )
        ...


class MyProvider:
    provider_id: Final = "my-driver"
    families: Final = {
        "my_model_type": ServedFamily(
            offers=(
                ServedCapability(
                    task=Task.SEGMENT,
                    prompt=ModelCapability.POINT_SUGGEST,
                    produces=frozenset({GeometryType.POLYGON}),
                ),
            )
        )
    }
    curated: Final[tuple[CuratedModel, ...]] = ()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> MySegmenter:
        return MySegmenter()
```

`my_model_type` is the string the checkpoint's own `config.json` declares under `model_type`, read
literally out of the snapshot on disk and never resolved through `transformers` - which can only
name a type it registers itself, and would read a third-party family back as `""`. That literal
read is exactly what lets a driver from outside this distribution serve a family nothing here has
heard of.

Where one `model_type` ships several heads that answer different questions, a driver may serve a
single head as `<model_type>.<Architecture>`, joining the type to one of the names the config lists
under `architectures`. A config resolves to that qualified family when an installed driver serves
it for exactly one of its listed architectures, and to the bare `model_type` otherwise. RF-DETR is
the case today: its detector and instance segmenter both declare `rf_detr`, so `rf_detr` is the
detector and `rf_detr.RfDetrForInstanceSegmentation` the segmenter, and a detection request
against a segmenter is refused before anything loads. The `.` is chosen because an `http`
offer-set family is spelled with `:`, `/` and `;`.

A curated entry pins a **40-character commit**, never a branch or a tag: an immutable snapshot has
one config, one family and one size, and an entry pinned to a moving pointer would describe
whatever it pointed at last. It carries no size of its own - what a download costs is read live
for the exact pair, ahead of the confirmation.

## Conformance

[`tests/inference/test_provider_conformance.py`](../../../../tests/inference/test_provider_conformance.py)
is one parametrised suite over **whatever is installed**, never over a list of drivers. The ten
drivers this distribution ships are its first subjects and are not its subject: a promise made in
a port docstring binds nobody until something checks it on every implementation present.

What it holds a driver to: that it satisfies `Provider` under `isinstance`; that its
`provider_id` is non-blank and unique across the installed set; that `families` is non-empty and
every value is a `ServedFamily` whose every offer declares at least one shape; that every curated entry names a
family its own driver
serves and is pinned to a commit; that declaring `WeightsSource` is all-or-nothing and a driver
that declares it can price a checkpoint it offers; that what `build` returns satisfies the port
each of its offers' prompts implies; that a runner refuses a prompt kind none of its offers takes with a
sentence naming what it does support; that every answer carries the `model_ref` that produced it;
that there is exactly one answer per target, in the order asked, for every prompt the family is
offered with; that a text-prompted runner answers only in a shape its text offers declare - never
in a shape only its other offers produce; and that a driver declaring no `WeightsSource` is built
against a hosted connection and still answers once per target, in order - the suite runs its own
contract-speaking endpoint for that.

The suite also carries a multi-task double, `TwoTask` - boxes for words, masks for a point - as
the proof that disjoint offers never combine: no cross-product question is answered, and its one
checkpoint appears exactly once in each task list it is offered for.

The wire's `offers` field is **optional in the published schema on purpose**: a client built
before it existed, and every hand-built test stub, keeps validating. The server always sends it.

**Run it against your own driver by installing your driver, not by injecting a fake.** The suite
derives its subjects from the entry-point group, so a real distribution is picked up
automatically and a test double is not - and a fake is the difference between a suite that is
green and a suite that means something. From a checkout of this repository:

```bash
uv pip install --python .venv -e /path/to/your-driver
uv run --no-sync python -c "from visionset.inference.registry import registered; print(sorted(registered().providers))"
uv run --no-sync pytest tests/inference/test_provider_conformance.py -v
```

The middle line is not optional. Entry-point metadata is recorded at install time, so if your
driver is absent from that list the suite will collect fewer subjects and pass while covering
nothing you wrote.

To get back to a clean environment:

```bash
uv pip uninstall your-driver
uv sync --locked
```

Note the same trap in reverse: after any pull that changes `[project.entry-points]`, the metadata
in `.venv` is stale, `registered().providers` is `{}`, every connection refuses, and nothing in
the source looks wrong. `uv sync` fixes it and `uv run --no-sync` never will.

## Related

[`inference.md`](inference.md) is the package that discovers these and turns a connection into a
running model. [`formats.md`](formats.md) is the same mechanism for exporters, and the precedent
this one follows. [`docs/content/inference.md`](../../inference.md) is the surface a user meets:
connections, why nothing is downloaded on your behalf, and where weights land.
