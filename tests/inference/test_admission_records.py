"""The admission record of every shipped curated checkpoint on every runtime.

Each record is derived from the curated entry and its manifest. An admitted
entry's files must be pinned, in trusted formats, and weigh something; a
runtime nothing records a run on is stated as such, and every question its
family declares must be one its manifest offers. The records are published in
docs/content/architecture/backend/admission-record.md, and this file holds that
table to them.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from pydantic import ValidationError
from tests.inference.test_curated_admission import (
    ADMISSION_CATALOG,
    ENTRIES,
    REPO_ROOT,
    backend_manifests,
    browser_manifests,
)
from tests.inference.test_curated_admission import MANIFESTS as MANIFESTS_DIR
from tests.packaging._wheel import WEIGHT_SUFFIXES

from visionset.inference.checkpoints import NOT_FETCHED, fetched
from visionset.inference.digests import Digest
from visionset.inference.manifests import manifest_digests, manifest_for
from visionset.inference.memory_measurements import MEASURED_MEMORY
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
    ArtifactKind,
    ArtifactManifest,
    CuratedModel,
    EvidenceVerdict,
    ModelCapability,
    ServedCapability,
    ServedFamily,
    Task,
    VerifiedOffer,
)
from visionset.kernel.domain.admission import license_verdict
from visionset.kernel.domain.admission_record import (
    PICKLE_FORMATS,
    TRUSTED_FORMATS,
    WEIGHT_FORMATS,
    AdmissionRecord,
    MemoryEvidence,
    MemoryMeasurement,
    RuntimeEvidence,
    admission_records,
    manifest_admission_records,
    offer_names,
)
from visionset.kernel.domain.artifact import ARTIFACT_SUFFIXES, content_revision
from visionset.kernel.domain.inference import OFFERED_DEVICES
from visionset.kernel.domain.offers import RASTER_TASKS, TASK_GEOMETRIES, OfferKey

DOCS = REPO_ROOT / "docs/content/architecture/backend/admission-record.md"

MANIFESTS = backend_manifests()
FAMILIES = {
    entry.family: found
    for entry in ENTRIES
    if (found := declared(registered().providers, entry.family)) is not None
}
RECORDS = admission_records(ENTRIES, MANIFESTS, FAMILIES, memory=MEASURED_MEMORY)
ADMITTED = [record for record in RECORDS if record.verdict.state is AdmissionState.ADMITTED]

UNVERIFIED: dict[str, frozenset[OfferKey]] = {}
"""Admitted entries whose family declares a question their manifest does not offer.

Empty since the five SAM checkpoints' box and click-to-box prompts were verified on
their pinned weights (``test_sam_prompts_real.py``). Suggest answers a click and
checks no declaration, and a pipeline's segmenter stage is matched against the
family, not the manifest, so a gap named here is served unverified. Closing a gap
fails the catalog case until the entry is removed here; adding one fails the
ceiling case.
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


@pytest.mark.parametrize("record", CPU_ADMITTED, ids=record_id)
def test_an_admitted_record_is_pinned_to_a_revision_that_cannot_move(
    record: AdmissionRecord,
) -> None:
    manifest = MANIFESTS[(record.model_id, record.revision)]
    assert re.fullmatch(r"[0-9a-f]{40}", manifest.source.revision)
    if manifest.kind is ArtifactKind.CHECKPOINT:
        assert record.revision == manifest.source.revision
    else:
        assert record.revision == content_revision(manifest.files)


@pytest.mark.parametrize("record", CPU_ADMITTED, ids=record_id)
def test_an_admitted_record_names_the_permissive_weights_licence_it_rests_on(
    record: AdmissionRecord,
) -> None:
    assert record.weights_licenses
    for licence in record.weights_licenses:
        assert license_verdict(licence) is EvidenceVerdict.PERMITTED, licence


@pytest.mark.parametrize("record", CPU_ADMITTED, ids=record_id)
def test_an_admitted_records_digests_are_the_ones_an_integrity_check_reads(
    record: AdmissionRecord,
) -> None:
    """``verify_snapshot`` reads ``manifest_for`` first, so every listed file is re-read
    against its pinned SHA-256 and nothing falls back to a Hub listing."""
    manifest = manifest_for(record.model_id, record.revision)
    assert manifest is not None
    checked = [(one.path, one.digest, one.value) for one in manifest_digests(manifest)]
    assert checked == [(one.path, Digest.SHA256, one.sha256) for one in manifest.files]
    assert len(checked) == record.file_count


def test_no_layer_trusts_a_format_that_can_run_code() -> None:
    """The record's untrusted formats are what a download never fetches, what a manifest
    refuses to list, and what the repository, the wheel and the npm packages never carry."""
    assert not PICKLE_FORMATS & TRUSTED_FORMATS
    for suffix in PICKLE_FORMATS:
        assert not fetched(f"weights/model.{suffix}"), suffix
        assert f".{suffix}" not in ARTIFACT_SUFFIXES, suffix
        assert f".{suffix}" in WEIGHT_SUFFIXES, suffix
    for suffix in WEIGHT_FORMATS:
        assert f".{suffix}" in WEIGHT_SUFFIXES, suffix


def test_every_format_a_download_skips_as_weights_is_never_bundled() -> None:
    skipped = {pattern.removeprefix("*") for pattern in NOT_FETCHED}
    assert skipped - set(WEIGHT_SUFFIXES) == {".tar"}, (
        "a weight format the downloader skips is missing from WEIGHT_SUFFIXES"
    )


def _restricted_evidence(entry: CuratedModel) -> CuratedModel:
    assert entry.evidence is not None
    read_as_permitted = entry.evidence.weights_license[0].model_copy(
        update={"license": "CC-BY-NC-4.0", "verdict": EvidenceVerdict.PERMITTED}
    )
    return entry.model_copy(
        update={
            "evidence": entry.evidence.model_copy(update={"weights_license": (read_as_permitted,)})
        }
    )


def test_a_restricted_weights_licence_is_denied_even_on_a_runtime_with_a_recorded_run() -> None:
    """The licence is classified over the verdict recorded beside it, and a recorded run
    never lifts a denial."""
    entry = _restricted_evidence(_entry())
    manifest = _manifest(entry, _file("model.safetensors")).model_copy(
        update={"runtimes": ("cpu",)}
    )
    record = _one(entry, manifest)
    assert record.weights_license is EvidenceVerdict.RESTRICTED
    assert record.weights_licenses == ("CC-BY-NC-4.0",)
    assert record.verdict.state is AdmissionState.DENIED
    assert record.verdict.reason == "restricted: weights_license"
    assert record.runtime_evidence is RuntimeEvidence.RECORDED
    assert record.runtime_verdict.state is AdmissionState.DENIED
    assert record.findings == ()


def test_weights_licence_evidence_read_at_another_revision_leaves_the_record_pending() -> None:
    entry = _entry()
    assert entry.evidence is not None
    stale = tuple(
        one.model_copy(update={"revision": "f" * 40}) for one in entry.evidence.weights_license
    )
    entry = entry.model_copy(
        update={"evidence": entry.evidence.model_copy(update={"weights_license": stale})}
    )
    manifest = _manifest(entry, _file("model.safetensors")).model_copy(
        update={"runtimes": ("cpu",)}
    )
    record = _one(entry, manifest)
    assert record.weights_license is EvidenceVerdict.UNKNOWN
    assert record.verdict.state is AdmissionState.PENDING
    assert record.runtime_verdict.state is AdmissionState.PENDING


def test_a_conversions_weights_licence_read_at_its_own_revision_is_stale() -> None:
    """A conversion's weights were published at its source commit; licence evidence read at
    the conversion's content revision is not evidence about them."""
    conversion = next(one for one in ENTRIES if one.source_revision is not None)
    assert conversion.evidence is not None
    stale = tuple(
        one.model_copy(update={"revision": conversion.model_revision})
        for one in conversion.evidence.weights_license
    )
    entry = conversion.model_copy(
        update={"evidence": conversion.evidence.model_copy(update={"weights_license": stale})}
    )
    record = _one(entry, MANIFESTS[(entry.model_id, entry.model_revision)])
    assert record.weights_license is EvidenceVerdict.UNKNOWN
    assert record.verdict.state is AdmissionState.PENDING


def test_the_named_gaps_only_shrink() -> None:
    ceiling: dict[str, frozenset[OfferKey]] = {}
    for model_id, gaps in UNVERIFIED.items():
        assert gaps <= ceiling.get(model_id, frozenset()), (
            f"{model_id}: a named capability gap is only ever removed, never added"
        )


_COUNT = {0: "No", 1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}


def test_the_published_gap_paragraph_names_exactly_the_named_gaps() -> None:
    lead = f"**{_COUNT[len(UNVERIFIED)]} admitted entries break the capability rule today.**"
    text = DOCS.read_text()
    assert lead in text, f"{DOCS.name} must open the gap paragraph with {lead!r}"
    paragraph = text[text.index(lead) :].split("\n\n", 1)[0]
    named = set(re.findall(r"`([^`]+)`", paragraph))
    questions = set(offer_names(frozenset().union(*UNVERIFIED.values())))
    assert {one for one in named if "/" in one} == set(UNVERIFIED)
    assert {one for one in named if ": " in one} == questions


def test_every_test_the_audit_contract_names_exists() -> None:
    text = DOCS.read_text()
    section = text[text.index("## The audit contract") :].split("\n## ", 1)[0]
    files = set(re.findall(r"tests/[\w/]+\.py", section))
    names = set(re.findall(r"`(test_\w+)`", section))
    assert files and names
    assert __file__.removeprefix(f"{REPO_ROOT}/") in files
    defined = set()
    for one in files:
        source = (REPO_ROOT / one).read_text()
        defined |= set(re.findall(r"^def (test_\w+)\(", source, re.M))
    assert names <= defined, sorted(names - defined)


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


def _memory(records: list[AdmissionRecord]) -> str:
    measured = [
        f"`{one.runtime}` {one.memory.peak_mib:,} MiB" for one in records if one.memory is not None
    ]
    return ", ".join(measured) or MemoryEvidence.NOT_MEASURED.value


def rendered_table() -> list[str]:
    runtimes = list(OFFERED_DEVICES)
    lines = [
        "| Model | Revision | Verdict | Weights licence | Manifest | All pinned | Formats "
        "| Weight bytes | Offers | Declared, not offered | "
        + " | ".join(f"`{one}`" for one in runtimes)
        + " | Peak memory |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | "
        + " | ".join("---" for _ in runtimes)
        + " | --- |",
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
            _memory([mine[one] for one in runtimes]),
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


def test_every_measured_figure_is_on_its_record_and_every_other_record_says_not_measured() -> None:
    assert MEASURED_MEMORY, "no figure is placed; an empty list would pass this case"
    for record in RECORDS:
        figure = MEASURED_MEMORY.get((record.model_id, record.revision, record.runtime))
        assert record.memory == figure, record_id(record)
        expected = MemoryEvidence.NOT_MEASURED if figure is None else MemoryEvidence.MEASURED
        assert record.memory_evidence is expected


CITED_ROWS: dict[str, str] = {
    "Zigeng/SlimSAM-uniform-77": "| `Zigeng/SlimSAM-uniform-77` @ `79c09c1c` |",
    "facebook/sam2.1-hiera-tiny": "| `facebook/sam2.1-hiera-tiny` @ `de431c40` |",
    "IDEA-Research/grounding-dino-tiny": "| `IDEA-Research/grounding-dino-tiny` @ `a2bb814d` |",
    "google/owlv2-base-patch16-ensemble": "| OWLv2 base |",
    "google/owlvit-base-patch32": "| OWL-ViT base |",
}
"""The table row that states each figure. A row that names no revision is read with the
paragraph that leads its table, which must name the model at its whole revision."""


def _section(page: str, anchor: str) -> str:
    lines = (REPO_ROOT / page).read_text().splitlines(keepends=True)
    for at, line in enumerate(lines):
        found = re.match(r"(#+) (.+)", line)
        if found and re.sub(r"[^\w\s-]", "", found[2].lower()).strip().replace(" ", "-") == anchor:
            level = len(found[1])
            end = next(
                (
                    i
                    for i in range(at + 1, len(lines))
                    if (h := re.match(r"(#+) ", lines[i])) and len(h[1]) <= level
                ),
                len(lines),
            )
            return "".join(lines[at:end])
    raise AssertionError(f"{page} has no heading #{anchor}")


def test_every_measured_figure_cites_its_recorded_run() -> None:
    assert set(CITED_ROWS) == {model_id for model_id, _, _ in MEASURED_MEMORY}
    for (model_id, revision, runtime), figure in MEASURED_MEMORY.items():
        page, _, anchor = figure.source.partition("#")
        section = _section(page, anchor)
        rows = [line for line in section.splitlines() if line.startswith(CITED_ROWS[model_id])]
        assert len(rows) == 1, f"{model_id}: {page}#{anchor} has no single row for it"
        (row,) = rows
        assert re.search(rf"(?<![\d,.]){figure.peak_mib:,} MiB", row), (
            f"{model_id}: its row states no peak of {figure.peak_mib:,} MiB"
        )
        lead = section[: section.index(row)].rsplit("\n\n**", 1)[-1]
        named = f"@ `{revision[:8]}`" in row or f"`{model_id}` @ `{revision}`" in lead
        assert named, f"{model_id}: neither its row nor its table's lead names {revision}"
        assert re.search(rf"\b{runtime}\b", row + lead), f"{model_id}: no run on {runtime}"


@pytest.mark.parametrize(
    "key",
    [
        ("Zigeng/SlimSAM-uniform-77", "f" * 40, "cuda"),
        ("Zigeng/SlimSAM-uniform-77", "79c09c1ce6b4ae51f00634ed171d9b8e888f6911", "tpu"),
        ("someone/else", "f" * 40, "cuda"),
        ("Zigeng/SlimSAM-uniform-77", "79c09c1ce6b4ae51f00634ed171d9b8e888f6911", "mps"),
        ("facebook/sam3", "3c879f39826c281e95690f02c7821c4de09afae7", "cuda"),
    ],
    ids=["another-revision", "another-runtime", "another-model", "no-run-on-it", "no-manifest"],
)
def test_a_memory_figure_that_names_no_record_with_a_recorded_run_is_refused(
    key: tuple[str, str, str],
) -> None:
    figure = MemoryMeasurement(peak_mib=1, measured="fp32", source="docs/x.md#y")
    with pytest.raises(ValueError, match="names no record"):
        admission_records(ENTRIES, MANIFESTS, FAMILIES, memory={key: figure})


@pytest.mark.parametrize(
    "fields",
    [
        {"peak_mib": 0, "measured": "fp32", "source": "docs/x.md#y"},
        {"peak_mib": -1, "measured": "fp32", "source": "docs/x.md#y"},
        {"peak_mib": 1, "measured": "", "source": "docs/x.md#y"},
        {"peak_mib": 1, "measured": "fp32", "source": ""},
    ],
    ids=["zero", "negative", "no-method", "no-source"],
)
def test_a_memory_figure_is_positive_and_says_how_and_where_it_was_measured(
    fields: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        MemoryMeasurement(**fields)


BROWSER_MANIFESTS = browser_manifests()


def browser_declared() -> dict[str, frozenset[OfferKey]]:
    """What the browser adapters answer: ``BrowserModelAdmission`` fixes every browser model's
    capabilities to a click outlined from positive points, and nothing else."""
    source = ADMISSION_CATALOG.read_text()
    block = source[source.index("  readonly capabilities: {") :].split("};", 1)[0]
    assert "readonly pointSuggest: true;" in block
    assert "readonly negativePoints: false;" in block
    return {
        manifest.model_id: frozenset({CLICK_OUTLINE}) for manifest in BROWSER_MANIFESTS.values()
    }


BROWSER_RECORDS = manifest_admission_records(BROWSER_MANIFESTS.values(), browser_declared())


def _browser(**overrides: Any) -> ArtifactManifest:
    """The shipped browser manifest, with fields replaced without validation."""
    manifest = BROWSER_MANIFESTS["efficient-sam-ti"]
    return manifest.model_copy(update=overrides)


def _browser_one(
    manifest: ArtifactManifest, declared: frozenset[OfferKey] = frozenset({CLICK_OUTLINE})
) -> AdmissionRecord:
    (record,) = manifest_admission_records([manifest], {manifest.model_id: declared})
    return record


def test_every_browser_manifest_has_one_record_per_recorded_runtime() -> None:
    assert BROWSER_RECORDS, "no browser record; an empty catalog would pass every case below"
    for manifest in BROWSER_MANIFESTS.values():
        mine = [one.runtime for one in BROWSER_RECORDS if one.model_id == manifest.model_id]
        assert manifest.runtimes, f"{manifest.model_id} records no runtime and runs nowhere"
        assert mine == list(manifest.runtimes)
        assert "browser" in mine


@pytest.mark.parametrize("record", BROWSER_RECORDS, ids=record_id)
def test_a_browser_record_rests_on_pinned_trusted_weights_at_a_content_revision(
    record: AdmissionRecord,
) -> None:
    manifest = next(one for one in BROWSER_MANIFESTS.values() if one.model_id == record.model_id)
    assert record.revision == content_revision(manifest.files)
    assert re.fullmatch(r"[0-9a-f]{40}", manifest.source.revision)
    assert record.all_files_pinned
    assert record.formats <= TRUSTED_FORMATS
    assert record.formats & WEIGHT_FORMATS
    assert record.weight_bytes == sum(one.size for one in manifest.files)
    assert record.runtime_evidence is RuntimeEvidence.RECORDED
    assert record.verdict == manifest.admission
    assert record.findings == ()


@pytest.mark.parametrize("record", BROWSER_RECORDS, ids=record_id)
def test_unverified_browser_weights_are_never_admitted(record: AdmissionRecord) -> None:
    if record.weights_license is not EvidenceVerdict.PERMITTED:
        assert record.runtime_verdict.state is not AdmissionState.ADMITTED
    assert record.runtime_verdict.state is not AdmissionState.DENIED, record.verdict.reason


def test_efficient_sam_ti_names_no_weights_licence_and_stays_pending() -> None:
    """Its implementation is Apache-2.0; nothing at the converted source commit licenses
    the weights, so no licence is named for them."""
    (record,) = (one for one in BROWSER_RECORDS if one.model_id == "robomous/efficient-sam-ti")
    assert record.weights_license is EvidenceVerdict.UNKNOWN
    assert record.weights_licenses == ()
    assert record.runtime_verdict.state is AdmissionState.PENDING
    assert "weights_license" in (record.runtime_verdict.reason or "")
    assert record.memory_evidence is MemoryEvidence.NOT_MEASURED


def test_browser_weights_licensed_at_another_revision_stay_pending() -> None:
    manifest = _browser()
    read_elsewhere = tuple(
        one.model_copy(
            update={
                "revision": "f" * 40,
                "license": "Apache-2.0",
                "verdict": EvidenceVerdict.PERMITTED,
            }
        )
        for one in manifest.evidence.weights_license
    )
    record = _browser_one(
        _browser(evidence=manifest.evidence.model_copy(update={"weights_license": read_elsewhere}))
    )
    assert record.weights_license is EvidenceVerdict.UNKNOWN
    assert record.runtime_verdict.state is AdmissionState.PENDING


def test_a_restricted_browser_weights_licence_is_denied_on_its_recorded_runtime() -> None:
    manifest = _browser()
    restricted = tuple(
        one.model_copy(update={"license": "CC-BY-NC-4.0", "verdict": EvidenceVerdict.PERMITTED})
        for one in manifest.evidence.weights_license
    )
    record = _browser_one(
        _browser(evidence=manifest.evidence.model_copy(update={"weights_license": restricted}))
    )
    assert record.runtime_evidence is RuntimeEvidence.RECORDED
    assert record.runtime_verdict.state is AdmissionState.DENIED


@pytest.mark.parametrize("digest", ["", "a" * 63, "A" * 64], ids=["missing", "short", "upper-case"])
def test_a_browser_file_without_a_whole_sha256_is_a_finding(digest: str) -> None:
    manifest = _browser()
    first, *rest = manifest.files
    files = (_file(first.path, size=first.size, sha256=digest), *rest)
    record = _browser_one(_browser(files=files))
    assert not record.all_files_pinned
    assert record.findings == ("a listed file has no whole SHA-256",)


def test_a_browser_pickle_file_is_a_finding() -> None:
    manifest = _browser()
    record = _browser_one(_browser(files=(*manifest.files, _file("weights.pt"))))
    assert record.findings == ("untrusted file formats: pt",)


def test_a_browser_capability_its_manifest_does_not_offer_is_a_finding() -> None:
    record = _browser_one(_browser(), frozenset({CLICK_OUTLINE, CLICK_BOX}))
    assert record.unverified == {CLICK_BOX}
    assert record.findings == ("declared but not offered: detect: point_suggest",)


def test_a_browser_adapter_declaring_nothing_is_a_finding() -> None:
    record = _browser_one(_browser(), frozenset())
    assert record.findings == ("its family declares no question",)


def test_a_browser_manifest_recording_no_runtime_enables_nothing() -> None:
    assert manifest_admission_records([_browser(runtimes=())], browser_declared()) == ()


def test_a_browser_memory_figure_for_an_unrecorded_runtime_is_refused() -> None:
    manifest = _browser()
    figure = MemoryMeasurement(peak_mib=1, measured="wasm", source="docs/x.md#y")
    with pytest.raises(ValueError, match="names no record"):
        manifest_admission_records(
            [manifest],
            browser_declared(),
            memory={(manifest.model_id, manifest.revision, "cuda"): figure},
        )


def rendered_browser_table() -> list[str]:
    lines = [
        "| Model | Revision | Runtime | Verdict | Weights licence | All pinned | Formats "
        "| Weight bytes | Offers | Declared, not offered | Runtime evidence | Peak memory |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for record in BROWSER_RECORDS:
        licence = record.weights_license.value
        if record.weights_licenses:
            licence += " (" + ", ".join(f"`{one}`" for one in record.weights_licenses) + ")"
        cells = [
            f"`{record.model_id}`",
            f"`{record.revision}`",
            f"`{record.runtime}`",
            record.runtime_verdict.state.value,
            licence,
            "yes" if record.all_files_pinned else "no",
            ", ".join(f"`{one}`" for one in sorted(record.formats)) or "-",
            _bytes(record.weight_bytes),
            _offers(record.offered),
            _offers(record.unverified),
            _runtime(record),
            _memory([record]),
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def test_the_published_browser_records_are_the_derived_ones() -> None:
    expected = rendered_browser_table()
    text = DOCS.read_text().splitlines()
    start = text.index(expected[0])
    published = text[start : start + len(expected) + 1]
    assert published[: len(expected)] == expected, f"regenerate the browser table in {DOCS.name}"
    assert len(published) == len(expected) or not published[-1].startswith("|"), (
        f"{DOCS.name} lists a browser row no record backs"
    )


def label_names_weights(raw: dict[str, Any]) -> bool:
    """``licenseLabelOf`` in admissionCatalog.ts: whether it names a weights licence."""
    items = raw["evidence"]["weights_license"]
    return bool(items) and all(
        item["verdict"] == "permitted"
        and item["revision"] == raw["source"]["revision"]
        and item.get("license") is not None
        for item in items
    )


def _relicensed(raw: dict[str, Any], **item: str) -> dict[str, Any]:
    (first,) = raw["evidence"]["weights_license"]
    evidence = {**raw["evidence"], "weights_license": [{**first, **item}]}
    return {**raw, "evidence": evidence}


def test_the_browser_licence_label_agrees_with_the_record() -> None:
    """The editor names a weights licence exactly where the record's verdict permits one,
    stale evidence included. A restricted licence denies the model, which is never shipped."""
    for path in sorted(MANIFESTS_DIR.glob("*.json")):
        raw = json.loads(path.read_text())
        at = raw["source"]["revision"]
        cases = [
            raw,
            _relicensed(raw, verdict="permitted", license="Apache-2.0", revision=at),
            _relicensed(raw, verdict="permitted", license="Apache-2.0", revision="f" * 40),
            _relicensed(raw, verdict="unknown", license="Apache-2.0", revision=at),
        ]
        for case in cases:
            manifest = ArtifactManifest.model_validate(case)
            record = _browser_one(manifest)
            permitted = record.weights_license is EvidenceVerdict.PERMITTED
            assert label_names_weights(case) is permitted, (path.name, case["evidence"])
