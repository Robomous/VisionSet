"""The admission record of every shipped curated checkpoint on every runtime.

Each record is derived from the curated entry and its manifest. An admitted
entry's files must be pinned, in trusted formats, and weigh something; a
runtime nothing records a run on is stated as such, and every question its
family declares must be one its manifest offers. The records are published in
docs/content/architecture/backend/admission-record.md, and this file holds that
table to them.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from tests.inference.test_curated_admission import ENTRIES, REPO_ROOT, backend_manifests

from visionset.inference.prelabel import (
    RECOGNITION_PROMPT,
    SCHEMA_PROMPTS,
    OutputSelection,
    resolve_offers,
)
from visionset.inference.registry import declared, registered
from visionset.kernel import UnsupportedPrompt, UnsupportedTask
from visionset.kernel.domain import (
    AdmissionState,
    ArtifactFile,
    ArtifactManifest,
    CuratedModel,
    EvidenceVerdict,
    ModelCapability,
    ServedCapability,
    ServedFamily,
    Task,
    VerifiedOffer,
)
from visionset.kernel.domain.admission_record import (
    PICKLE_FORMATS,
    TRUSTED_FORMATS,
    AdmissionRecord,
    RuntimeEvidence,
    admission_records,
    offer_names,
)
from visionset.kernel.domain.inference import OFFERED_DEVICES
from visionset.kernel.domain.offers import RASTER_TASKS, TASK_GEOMETRIES, OfferKey

DOCS = REPO_ROOT / "docs/content/architecture/backend/admission-record.md"

MANIFESTS = backend_manifests()
FAMILIES = {
    entry.family: found
    for entry in ENTRIES
    if (found := declared(registered().providers, entry.family)) is not None
}
RECORDS = admission_records(ENTRIES, MANIFESTS, FAMILIES)
ADMITTED = [record for record in RECORDS if record.verdict.state is AdmissionState.ADMITTED]

SAM_UNVERIFIED: frozenset[OfferKey] = frozenset(
    {(Task.DETECT, ModelCapability.POINT_SUGGEST), (Task.SEGMENT, ModelCapability.BOX_SUGGEST)}
)
UNVERIFIED = {
    model_id: SAM_UNVERIFIED
    for model_id in (
        "Zigeng/SlimSAM-uniform-77",
        "facebook/sam2.1-hiera-tiny",
        "facebook/sam2.1-hiera-small",
        "facebook/sam2.1-hiera-base-plus",
        "facebook/sam2.1-hiera-large",
    )
}
"""Admitted entries whose family declares a question their manifest does not offer.

Their family declares a box for a click and an outline for a box; their manifests
offer only an outline for a click. Suggest answers the click and checks no
declaration, and a pipeline's segmenter stage is matched against the family, not
the manifest, so both are served unverified. Closing a gap fails the catalog case
until the entry is removed here; adding one fails the ceiling case.
"""


def record_id(record: AdmissionRecord) -> str:
    return f"{record.model_id}@{record.runtime}"


def test_every_entry_has_one_record_per_offered_runtime() -> None:
    assert ADMITTED, "no admitted record; an empty catalog would pass every case below"
    keys = [(record.model_id, record.runtime) for record in RECORDS]
    assert len(keys) == len(set(keys))
    for entry in ENTRIES:
        runtimes = {record.runtime for record in RECORDS if record.model_id == entry.model_id}
        assert set(OFFERED_DEVICES) <= runtimes, entry.model_id


@pytest.mark.parametrize("record", ADMITTED, ids=record_id)
def test_an_admitted_record_rests_on_pinned_trusted_weights(record: AdmissionRecord) -> None:
    assert record.has_manifest
    assert record.all_files_pinned
    assert record.formats <= TRUSTED_FORMATS
    assert not record.formats & PICKLE_FORMATS
    assert record.weight_bytes > 0
    assert record.weights_license is EvidenceVerdict.PERMITTED
    assert record.offered
    assert record.declared
    expected = UNVERIFIED.get(record.model_id, frozenset())
    assert record.findings == (
        (f"declared but not offered: {', '.join(offer_names(expected))}",) if expected else ()
    )


def test_every_named_gap_is_an_admitted_entry_of_the_catalog() -> None:
    admitted = {record.model_id for record in ADMITTED}
    assert set(UNVERIFIED) <= admitted


@pytest.mark.parametrize("record", ADMITTED, ids=record_id)
def test_an_admitted_entry_declares_only_what_its_manifest_offers(record: AdmissionRecord) -> None:
    assert record.unverified == UNVERIFIED.get(record.model_id, frozenset()), offer_names(
        record.unverified
    )


def _family_of(record: AdmissionRecord) -> ServedFamily:
    entry = next(one for one in ENTRIES if one.model_id == record.model_id)
    return FAMILIES[entry.family]


ASKED_BY_SCHEMA = (*SCHEMA_PROMPTS, RECOGNITION_PROMPT)
QUESTIONS = [
    (task, prompt)
    for task in sorted({*TASK_GEOMETRIES, *RASTER_TASKS}, key=lambda one: one.value)
    for prompt in ModelCapability
]


SCHEMA_QUESTIONS = [
    (task, prompt)
    for task, prompt in QUESTIONS
    if task not in RASTER_TASKS and prompt in ASKED_BY_SCHEMA
]
"""The questions ``resolve_offers`` reads the family for: a raster task or a click or
box prompt is refused before the family is read, whatever it declares."""

CPU_ADMITTED = [one for one in ADMITTED if one.runtime == "cpu"]


def _resolved_keys(record: AdmissionRecord, selection: OutputSelection) -> set[OfferKey]:
    resolved = resolve_offers(_family_of(record), selection, connection_name="audited")
    return {(offer.task, resolved.prompt) for offer in resolved.offers}


@pytest.mark.parametrize("record", CPU_ADMITTED, ids=record_id)
def test_a_schema_prompted_run_resolves_only_what_the_manifest_offers(
    record: AdmissionRecord,
) -> None:
    """At ``resolve_offers``, the boundary of pre-labeling and detection runs and of a
    pipeline's detector stage. The pipeline's segmenter and pose stages and find-by-phrase
    match the family themselves, and suggest matches nothing; none is covered here."""
    for task, prompt in SCHEMA_QUESTIONS:
        selection = OutputSelection(task=task, prompt=prompt)
        if (task, prompt) in record.offered & record.declared:
            assert _resolved_keys(record, selection) <= record.offered
        elif (task, prompt) not in record.offered:
            with pytest.raises((UnsupportedTask, UnsupportedPrompt)):
                resolve_offers(_family_of(record), selection, connection_name="audited")


@pytest.mark.parametrize("record", CPU_ADMITTED, ids=record_id)
def test_a_run_asking_for_nothing_in_particular_resolves_only_what_the_manifest_offers(
    record: AdmissionRecord,
) -> None:
    answerable = {key for key in record.declared if key in SCHEMA_QUESTIONS}
    if answerable:
        assert _resolved_keys(record, OutputSelection()) <= record.offered
    else:
        with pytest.raises((UnsupportedTask, UnsupportedPrompt)):
            resolve_offers(_family_of(record), OutputSelection(), connection_name="audited")


def test_the_named_gaps_only_shrink() -> None:
    ceiling = {
        "Zigeng/SlimSAM-uniform-77": SAM_UNVERIFIED,
        "facebook/sam2.1-hiera-tiny": SAM_UNVERIFIED,
        "facebook/sam2.1-hiera-small": SAM_UNVERIFIED,
        "facebook/sam2.1-hiera-base-plus": SAM_UNVERIFIED,
        "facebook/sam2.1-hiera-large": SAM_UNVERIFIED,
    }
    assert {
        (Task.DETECT, ModelCapability.POINT_SUGGEST),
        (Task.SEGMENT, ModelCapability.BOX_SUGGEST),
    } == SAM_UNVERIFIED
    for model_id, gaps in UNVERIFIED.items():
        assert gaps <= ceiling.get(model_id, frozenset()), (
            f"{model_id}: a named capability gap is only ever removed, never added"
        )


_COUNT = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}


def test_the_published_gap_paragraph_names_exactly_the_named_gaps() -> None:
    lead = f"**{_COUNT[len(UNVERIFIED)]} admitted entries break the capability rule today.**"
    text = DOCS.read_text()
    assert lead in text, f"{DOCS.name} must open the gap paragraph with {lead!r}"
    paragraph = text[text.index(lead) :].split("\n\n", 1)[0]
    named = set(re.findall(r"`([^`]+)`", paragraph))
    questions = set(offer_names(frozenset().union(*UNVERIFIED.values())))
    assert {one for one in named if "/" in one} == set(UNVERIFIED)
    assert {one for one in named if ": " in one} == questions


@pytest.mark.parametrize("record", RECORDS, ids=record_id)
def test_a_runtime_without_a_recorded_run_is_never_admitted_on_it(record: AdmissionRecord) -> None:
    manifest = MANIFESTS.get((record.model_id, record.revision))
    recorded = manifest is not None and record.runtime in manifest.runtimes
    assert (record.runtime_evidence is RuntimeEvidence.RECORDED) is recorded
    if not recorded:
        assert record.runtime_verdict.state is not AdmissionState.ADMITTED


def test_a_record_states_the_manifest_bytes_and_measures_nothing() -> None:
    for record in RECORDS:
        manifest = MANIFESTS.get((record.model_id, record.revision))
        listed = manifest.files if manifest is not None else ()
        weights = sum(one.size for one in listed if one.path.endswith((".safetensors", ".onnx")))
        assert record.weight_bytes == weights, record.model_id


def _entry(**overrides: Any) -> CuratedModel:
    admitted = next(
        entry for entry in ENTRIES if entry.admission.curatable and entry.model_id not in UNVERIFIED
    )
    return admitted.model_copy(update=overrides)


def _manifest(entry: CuratedModel, *files: ArtifactFile) -> ArtifactManifest:
    return MANIFESTS[(entry.model_id, entry.model_revision)].model_copy(
        update={"files": files, "runtimes": ()}
    )


def _family(*keys: OfferKey) -> ServedFamily:
    """Built without validation: only the questions are read."""
    return ServedFamily.model_construct(
        offers=tuple(ServedCapability.model_construct(task=t, prompt=p) for t, p in keys)
    )


def _file(path: str, *, size: int = 10, sha256: str = "a" * 64) -> ArtifactFile:
    """Built without validation: the record re-derives what a manifest would refuse."""
    return ArtifactFile.model_construct(path=path, size=size, sha256=sha256)


def _one(
    entry: CuratedModel,
    manifest: ArtifactManifest | None,
    family: ServedFamily | None = None,
) -> AdmissionRecord:
    manifests = {} if manifest is None else {(entry.model_id, entry.model_revision): manifest}
    families = {entry.family: family or FAMILIES[entry.family]}
    (record,) = admission_records([entry], manifests, families, runtimes=["cpu"])
    return record


def _offering(entry: CuratedModel, *keys: OfferKey) -> ArtifactManifest:
    """Built without validation, so an empty ``offers`` the manifest refuses reaches the record."""
    return _manifest(entry, _file("model.safetensors")).model_copy(
        update={"offers": tuple(VerifiedOffer.model_construct(task=t, prompt=p) for t, p in keys)}
    )


CLICK_OUTLINE: OfferKey = (Task.SEGMENT, ModelCapability.POINT_SUGGEST)
CLICK_BOX: OfferKey = (Task.DETECT, ModelCapability.POINT_SUGGEST)


def test_a_declared_question_the_manifest_offers_is_no_finding() -> None:
    entry = _entry()
    record = _one(entry, _offering(entry, CLICK_OUTLINE), _family(CLICK_OUTLINE))
    assert record.offered == record.declared == {CLICK_OUTLINE}
    assert record.findings == ()


def test_a_declared_question_the_manifest_does_not_offer_is_a_finding() -> None:
    entry = _entry()
    record = _one(entry, _offering(entry, CLICK_OUTLINE), _family(CLICK_OUTLINE, CLICK_BOX))
    assert record.unverified == {CLICK_BOX}
    assert record.findings == ("declared but not offered: detect: point_suggest",)


def test_empty_offers_verify_nothing_declared() -> None:
    entry = _entry()
    record = _one(entry, _offering(entry), _family(CLICK_OUTLINE))
    assert record.offered == frozenset()
    assert record.findings == (
        "the manifest offers no verified question",
        "declared but not offered: segment: point_suggest",
    )


def test_a_family_declaring_nothing_is_a_finding() -> None:
    entry = _entry()
    record = _one(entry, _offering(entry, CLICK_OUTLINE), _family())
    assert record.findings == ("its family declares no question",)


def test_an_entry_whose_family_is_not_given_declares_nothing() -> None:
    entry = _entry()
    manifest = _offering(entry, CLICK_OUTLINE)
    (record,) = admission_records(
        [entry], {(entry.model_id, entry.model_revision): manifest}, {}, runtimes=["cpu"]
    )
    assert record.declared == frozenset()
    assert record.findings == ("its family declares no question",)


def test_an_offered_question_the_family_does_not_declare_is_no_finding() -> None:
    """Verified and not served: a request for it is refused by the family's declaration,
    so nothing unsupported is offered. The record still states it."""
    entry = _entry()
    record = _one(entry, _offering(entry, CLICK_OUTLINE, CLICK_BOX), _family(CLICK_OUTLINE))
    assert record.offered == {CLICK_OUTLINE, CLICK_BOX}
    assert record.unverified == frozenset()
    assert record.findings == ()


def test_a_missing_manifest_offers_nothing() -> None:
    record = _one(_entry(), None, _family(CLICK_OUTLINE))
    assert record.offered == frozenset()
    assert record.findings == ("no artifact manifest pins its files",)


def test_a_valid_manifest_yields_no_finding() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file("config.json")))
    assert record.findings == ()
    assert record.formats == {"safetensors", "json"}
    assert record.weight_bytes == 10


def test_an_unpinned_file_is_a_finding() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file("c.json", sha256="")))
    assert not record.all_files_pinned
    assert record.findings == ("a listed file has no whole SHA-256",)


@pytest.mark.parametrize("suffix", sorted(PICKLE_FORMATS))
def test_a_pickle_format_is_a_finding(suffix: str) -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file(f"model.{suffix}")))
    assert record.findings == (f"untrusted file formats: {suffix}",)


def test_pickle_weights_alone_are_not_trusted_weights() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("pytorch_model.BIN")))
    assert record.weight_bytes == 0
    assert record.findings == (
        "untrusted file formats: bin",
        "no weights in a trusted format",
        "no pinned weight bytes",
    )


@pytest.mark.parametrize(
    "digest",
    [
        "a" * 64 + "\n",
        "a" * 64 + "b",
        "A" * 64,
        "a" * 63,
        "g" * 64,
    ],
    ids=["trailing-newline", "extra-character", "upper-case", "63-characters", "not-hex"],
)
def test_a_digest_that_is_not_whole_lower_case_hex_is_not_pinned(digest: str) -> None:
    """The manifest refuses each of these, upper case included, so the record never
    normalises one: a file that reaches it with such a digest is unpinned."""
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors", sha256=digest)))
    assert not record.all_files_pinned
    assert record.findings == ("a listed file has no whole SHA-256",)


@pytest.mark.parametrize("suffix", ["py", "so", "gguf"])
def test_an_untrusted_format_that_is_not_pickle_is_a_finding(suffix: str) -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file(f"x.{suffix}")))
    assert record.findings == (f"untrusted file formats: {suffix}",)


def test_a_file_with_no_suffix_is_named_as_such() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors"), _file("LICENSE")))
    assert "" in record.formats
    assert record.findings == ("untrusted file formats: (no suffix)",)


def test_a_manifest_listing_no_files_pins_nothing() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry))
    assert record.has_manifest
    assert record.file_count == 0
    assert not record.all_files_pinned
    assert record.weight_bytes == 0
    assert record.findings == ("the manifest lists no files",)


@pytest.mark.parametrize(
    "update",
    [
        {"model_id": "someone/else"},
        {"revision": "f" * 40},
        {"source": "source-revision"},
    ],
    ids=["model-id", "revision", "source-revision"],
)
def test_a_manifest_for_another_artifact_is_refused(update: dict[str, Any]) -> None:
    entry = _entry()
    manifest = _manifest(entry, _file("model.safetensors"))
    if "source" in update:
        update = {"source": manifest.source.model_copy(update={"revision": "f" * 40})}
    with pytest.raises(ValueError, match="describes"):
        _one(entry, manifest.model_copy(update=update))


def test_a_missing_manifest_is_a_finding_and_pins_nothing() -> None:
    record = _one(_entry(), None)
    assert not record.has_manifest
    assert not record.all_files_pinned
    assert record.formats == frozenset()
    assert record.weight_bytes == 0
    assert record.findings == ("no artifact manifest pins its files",)


def test_zero_weight_bytes_is_a_finding() -> None:
    entry = _entry()
    record = _one(entry, _manifest(entry, _file("model.safetensors", size=0)))
    assert record.findings == ("no pinned weight bytes",)


def test_a_runtime_with_no_recorded_run_says_so_and_stays_pending() -> None:
    entry = _entry()
    manifest = _manifest(entry, _file("model.safetensors")).model_copy(
        update={"runtimes": ("cpu",)}
    )
    cpu, cuda, browser = admission_records(
        [entry],
        {(entry.model_id, entry.model_revision): manifest},
        FAMILIES,
        runtimes=["cpu", "cuda", "browser"],
    )
    assert cpu.runtime_evidence is RuntimeEvidence.RECORDED
    assert cpu.runtime_verdict.state is AdmissionState.ADMITTED
    assert cuda.runtime_evidence is RuntimeEvidence.NONE
    assert cuda.runtime_verdict.state is AdmissionState.PENDING
    assert cuda.runtime_verdict.reason == "no evidence for this runtime: cuda"
    assert browser.runtime == "browser"
    assert browser.runtime_verdict.state is AdmissionState.PENDING


def test_a_recorded_runtime_outside_the_requested_ones_is_not_dropped() -> None:
    entry = _entry()
    manifest = _manifest(entry, _file("model.safetensors")).model_copy(
        update={"runtimes": ("browser",)}
    )
    records = admission_records(
        [entry], {(entry.model_id, entry.model_revision): manifest}, FAMILIES, runtimes=["cpu"]
    )
    assert [(one.runtime, one.runtime_evidence) for one in records] == [
        ("cpu", RuntimeEvidence.NONE),
        ("browser", RuntimeEvidence.RECORDED),
    ]


def test_a_recorded_run_never_admits_an_unreviewed_checkpoint() -> None:
    entry = _entry(evidence=None)
    manifest = _manifest(entry, _file("model.safetensors")).model_copy(
        update={"runtimes": ("cpu",)}
    )
    record = _one(entry, manifest)
    assert record.verdict.state is AdmissionState.UNREVIEWED
    assert record.weights_license is EvidenceVerdict.UNKNOWN
    assert record.weights_licenses == ()
    assert record.runtime_verdict.state is AdmissionState.UNREVIEWED


def test_a_denied_checkpoint_stays_denied_on_a_runtime_with_no_evidence() -> None:
    sam3 = [one for one in RECORDS if one.model_id == "facebook/sam3"]
    assert len(sam3) == len(OFFERED_DEVICES)
    for record in sam3:
        assert record.verdict.state is AdmissionState.DENIED
        assert record.runtime_evidence is RuntimeEvidence.NONE
        assert record.runtime_verdict.state is AdmissionState.DENIED, record.runtime


def test_an_unreviewed_checkpoint_with_no_evidence_for_a_runtime_is_pending() -> None:
    entry = _entry(evidence=None)
    record = _one(entry, _manifest(entry, _file("model.safetensors")))
    assert record.runtime_evidence is RuntimeEvidence.NONE
    assert record.runtime_verdict.state is AdmissionState.PENDING
    assert record.runtime_verdict.reason == "no evidence for this runtime: cpu"


def _bytes(value: int) -> str:
    return f"{value:,}" if value else "-"


def _offers(offers: frozenset[OfferKey]) -> str:
    return ", ".join(f"`{one}`" for one in offer_names(offers)) or "-"


def _runtime(record: AdmissionRecord) -> str:
    return "recorded" if record.runtime_evidence is RuntimeEvidence.RECORDED else "no evidence"


def rendered_table() -> list[str]:
    runtimes = list(OFFERED_DEVICES)
    lines = [
        "| Model | Revision | Verdict | Weights licence | Manifest | All pinned | Formats "
        "| Weight bytes | Offers | Declared, not offered | "
        + " | ".join(f"`{one}`" for one in runtimes)
        + " |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | "
        + " | ".join("---" for _ in runtimes)
        + " |",
    ]
    for entry in ENTRIES:
        mine = {one.runtime: one for one in RECORDS if one.model_id == entry.model_id}
        first = mine[runtimes[0]]
        licence = first.weights_license.value
        if first.weights_licenses:
            licence += " (" + ", ".join(f"`{one}`" for one in first.weights_licenses) + ")"
        cells = [
            f"`{first.model_id}`",
            f"`{first.revision}`",
            first.verdict.state.value,
            licence,
            "yes" if first.has_manifest else "no",
            "yes" if first.all_files_pinned else "no",
            ", ".join(f"`{one}`" for one in sorted(first.formats)) or "-",
            _bytes(first.weight_bytes),
            _offers(first.offered),
            _offers(first.unverified),
            *(_runtime(mine[one]) for one in runtimes),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def test_every_runtime_a_manifest_records_is_a_column() -> None:
    assert all(record.runtime in OFFERED_DEVICES for record in RECORDS)


def test_the_published_records_are_the_derived_ones() -> None:
    expected = rendered_table()
    text = DOCS.read_text().splitlines()
    start = text.index(expected[0])
    published = text[start : start + len(expected) + 1]
    assert published[: len(expected)] == expected, f"regenerate the table in {DOCS.name}"
    assert len(published) == len(expected) or not published[-1].startswith("|"), (
        f"{DOCS.name} lists a row no record backs"
    )
