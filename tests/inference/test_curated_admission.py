"""Every curated checkpoint, server-side and in the browser, carries a verdict.

An entry cannot land without recorded evidence, pinned to something that cannot
move, and the model a form opens on must be admitted and ungated. The verdicts
are published in docs/content/architecture/backend/model-admission.md, and this
file holds that table to the evidence.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

from visionset.inference import evidence, manifests
from visionset.inference.checkpoints import SAFETENSORS_WEIGHTS, fetched
from visionset.inference.registry import registered
from visionset.kernel.domain import (
    AdmissionState,
    ArtifactKind,
    ArtifactManifest,
    CuratedModel,
    EvidenceVerdict,
    require_distinct_identities,
)
from visionset.kernel.domain.admission import axis_verdicts

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = REPO_ROOT / "frontend/app/src/data/browserInference/manifests"
REGISTRY = REPO_ROOT / "frontend/app/src/data/browserInference/fixtures/registry-v1.json"
ADMISSION_CATALOG = REPO_ROOT / "frontend/app/src/data/browserInference/admissionCatalog.ts"
FORM_CATALOG = REPO_ROOT / "frontend/ui-core/src/screens/inferenceCatalog.ts"
DOCS = REPO_ROOT / "docs/content/architecture/backend/model-admission.md"
LOCK = REPO_ROOT / "uv.lock"
BROWSER_PACKAGE = REPO_ROOT / "frontend/browser-inference/package.json"

SHIPPED = (
    "sam",
    "grounding-dino",
    "rf-detr",
    "dfine",
    "siglip",
    "owl",
    "upernet",
    "rtmpose",
    "tipsv2",
    "stub",
    "http",
)


def shipped_entries() -> list[CuratedModel]:
    providers = registered().providers
    return [entry for provider_id in SHIPPED for entry in providers[provider_id].curated]


def browser_manifests() -> dict[str, ArtifactManifest]:
    return {
        path.stem: ArtifactManifest.model_validate_json(path.read_text())
        for path in sorted(MANIFESTS.glob("*.json"))
    }


ENTRIES = shipped_entries()


def test_the_scan_finds_the_shipped_drivers_and_entries() -> None:
    """Every case below is drawn from these; an empty scan would pass them all."""
    assert set(SHIPPED) <= set(registered().providers)
    assert ENTRIES, "no shipped driver curates anything"
    assert browser_manifests(), f"no manifest under {MANIFESTS}"


@pytest.mark.parametrize("entry", ENTRIES, ids=lambda entry: entry.model_id)
def test_every_shipped_entry_records_evidence(entry: CuratedModel) -> None:
    assert entry.admission.state is not AdmissionState.UNREVIEWED, (
        f"{entry.model_id} is curated without admission evidence; record it in "
        "visionset.inference.evidence before offering it"
    )


def test_the_form_default_is_admitted_and_ungated() -> None:
    """A gated model may be curated, and may never be the default."""
    found = re.search(r'PREFERRED_MODEL_ID = "([^"]+)"', FORM_CATALOG.read_text())
    assert found, f"no PREFERRED_MODEL_ID in {FORM_CATALOG}"
    by_id = {entry.model_id: entry for entry in ENTRIES}
    default = by_id.get(found.group(1))
    assert default is not None, f"the form's default {found.group(1)} is not curated"
    assert default.admission.state is AdmissionState.ADMITTED, default.admission.reason
    assert default.access_note is None, "the form's default must be fetchable by anybody"


def test_every_browser_admission_has_a_manifest_and_matches_the_registry() -> None:
    admitted = set(re.findall(r'^  id: "([^"]+)",$', ADMISSION_CATALOG.read_text(), re.M))
    manifests = browser_manifests()
    assert admitted == set(manifests), (
        "every model in admissionCatalog.ts has exactly one manifest under manifests/"
    )
    registry = {row["id"]: row for row in json.loads(REGISTRY.read_text())["models"]}
    for browser_id, manifest in manifests.items():
        row = registry[browser_id]
        assert row["revision"] == manifest.revision
        assert row["model_ref"] == f"{manifest.model_id}@{manifest.revision}"


_SEVERITY = {"permitted": 0, "unknown": 1, "restricted": 2}


def recorded_verdict(raw: dict[str, list[dict[str, str]]]) -> tuple[str, str | None]:
    """``verdictOf`` in admissionCatalog.ts: the recorded verdicts alone, in file order."""
    axes = {
        axis: max((item["verdict"] for item in items), key=_SEVERITY.__getitem__)
        if items
        else "unknown"
        for axis, items in raw.items()
    }
    restricted = [axis for axis, verdict in axes.items() if verdict == "restricted"]
    if restricted:
        return "denied", f"restricted: {', '.join(restricted)}"
    unknown = [axis for axis, verdict in axes.items() if verdict == "unknown"]
    if unknown:
        return "pending", f"no permissive evidence for: {', '.join(unknown)}"
    return "admitted", None


def test_the_browser_verdict_the_editor_shows_is_the_derived_one() -> None:
    for path in sorted(MANIFESTS.glob("*.json")):
        manifest = ArtifactManifest.model_validate_json(path.read_text())
        shown = recorded_verdict(json.loads(path.read_text())["evidence"])
        assert shown == (manifest.admission.state.value, manifest.admission.reason), path.name


def test_no_model_identity_is_curated_twice() -> None:
    require_distinct_identities(
        [entry.model_id for entry in ENTRIES]
        + [manifest.model_id for manifest in browser_manifests().values()]
    )


def test_the_published_verdicts_are_the_derived_ones() -> None:
    row = re.compile(
        r"^\| `([^`]+)` \| `([0-9a-f-]+)` \| [^|]+ \| (admitted|pending|denied|unreviewed) \|",
        re.M,
    )
    published = {
        (model, revision): state for model, revision, state in row.findall(DOCS.read_text())
    }
    derived = {(e.model_id, e.model_revision): e.admission.state.value for e in ENTRIES}
    derived |= {
        (m.model_id, m.revision): m.admission.state.value for m in browser_manifests().values()
    }
    assert published == derived, f"the verdict table in {DOCS.name} disagrees with the evidence"


def test_the_published_redistribution_evidence_names_exactly_what_is_recorded() -> None:
    """Every other server entry records only that the user fetches the weights, which is
    no reading of the publisher's redistribution terms."""
    read: set[str] = set()
    for entry in ENTRIES:
        if entry.evidence is None or entry.evidence.redistribution == (
            evidence.FETCHED_BY_THE_USER,
        ):
            continue
        assert (
            axis_verdicts(entry.evidence, revision=entry.model_revision)["redistribution"]
            is EvidenceVerdict.PERMITTED
        )
        assert all(one.license for one in entry.evidence.redistribution), entry.model_id
        read.add(entry.model_id)
    browser = {manifest.model_id for manifest in browser_manifests().values()}
    text = DOCS.read_text()
    section = text[text.index("### Redistribution: what the axis records today") :]
    section = section.split("\n## ", 1)[0]
    known = {entry.model_id for entry in ENTRIES} | browser
    named = {one for one in re.findall(r"`([^`]+)`", section) if one in known}
    assert named == read | browser
    assert len(read) == 1, "the section says 'every server-side curated entry but one'"


_WORDS = {2: "two", 8: "eight"}


def test_the_published_memory_bounds_are_the_constants_in_code() -> None:
    from visionset.inference import cache, rtmpose_provider, siglip_embedder
    from visionset.kernel.domain import export_budget

    section = DOCS.read_text()
    section = section[section.index("**No memory budget per checkpoint.**") :].split("\n## ", 1)[0]
    text = " ".join(section.split())
    stated = [
        f"at most {_WORDS[cache.DEFAULT_PROVIDER_CAPACITY]} loaded models",
        f"keeps {_WORDS[cache.DEFAULT_EMBEDDING_CAPACITY]} image embeddings",
        f"at most {rtmpose_provider.CROPS_PER_RUN} person crops",
        f"once {siglip_embedder.IMAGE_BATCH} images or "
        f"{siglip_embedder.PIXEL_BUDGET:,} decoded pixels",
        f"{export_budget.DEFAULT_EXPORT_MAX_FILES:,} files and "
        f"{export_budget.DEFAULT_EXPORT_MAX_BYTES // 1024**3} GiB",
    ]
    for one in stated:
        assert one in text, f"{DOCS.name} no longer states {one!r}"


def locked_versions(name: str) -> set[str]:
    packages = tomllib.loads(LOCK.read_text())["package"]
    return {package["version"] for package in packages if package["name"] == name}


def test_runtime_licence_evidence_names_the_versions_that_are_locked() -> None:
    """A dependency bump is a licence that has not been read yet."""
    for item in (*evidence.RUNTIME, evidence.TOKENIZERS, evidence.TORCHVISION):
        name = item.source.removeprefix("https://pypi.org/project/").split("/")[0]
        assert item.revision in locked_versions(name), f"re-read {name}'s licence and update"
    web = json.loads(BROWSER_PACKAGE.read_text())["dependencies"]["onnxruntime-web"]
    for manifest in browser_manifests().values():
        for item in manifest.evidence.runtime_dependencies:
            assert item.revision == web, "re-read onnxruntime-web's licence and update"


#: Entries that shipped before the admission policy, kept so no configured
#: connection changes, with the verdict each was reviewed to. Nothing is added
#: here: a new curated entry is admitted, or it is not curated.
NOT_ADMITTED_BEFORE_THE_POLICY: dict[tuple[str, str], AdmissionState] = {
    ("facebook/sam3", "3c879f39826c281e95690f02c7821c4de09afae7"): AdmissionState.DENIED,
}


@pytest.mark.parametrize("entry", ENTRIES, ids=lambda entry: entry.model_id)
def test_an_entry_is_curated_only_once_its_evidence_admits_it(entry: CuratedModel) -> None:
    key = (entry.model_id, entry.model_revision)
    expected = NOT_ADMITTED_BEFORE_THE_POLICY.get(key, AdmissionState.ADMITTED)
    assert entry.admission.state is expected, (
        f"{entry.model_id} at {entry.model_revision} is {entry.admission.state.value} "
        f"({entry.admission.reason}); only an admitted checkpoint is added to a curated list"
    )


def test_the_exception_list_names_only_shipped_entries() -> None:
    shipped = {(entry.model_id, entry.model_revision) for entry in ENTRIES}
    assert NOT_ADMITTED_BEFORE_THE_POLICY.keys() <= shipped


def test_no_browser_manifest_is_denied() -> None:
    for browser_id, manifest in browser_manifests().items():
        assert manifest.admission.state is not AdmissionState.DENIED, (
            f"{browser_id} is denied ({manifest.admission.reason}) and must not be offered"
        )


def backend_manifests() -> dict[tuple[str, str], ArtifactManifest]:
    found = {}
    for path in sorted(manifests.MANIFESTS_DIR.glob("*.json")):
        raw = json.loads(path.read_text())
        manifest = manifests.manifest_for(raw["model_id"], raw["revision"])
        assert manifest is not None, f"{path.name} describes no curated entry"
        assert path.stem == manifest.model_id.replace("/", "--")
        found[(manifest.model_id, manifest.revision)] = manifest
    return found


def test_every_backend_manifest_describes_a_curated_entry_and_claims_its_verdict() -> None:
    found = backend_manifests()
    assert found, f"no manifest under {manifests.MANIFESTS_DIR}"
    for manifest in found.values():
        assert manifest.curated is manifest.admission.curatable, (
            f"{manifest.model_id}: 'curated' is the claim its evidence supports"
        )


@pytest.mark.parametrize("entry", ENTRIES, ids=lambda entry: entry.model_id)
def test_an_admitted_entry_has_a_manifest_and_integrity_rests_on_it(entry: CuratedModel) -> None:
    """Admission is refused where integrity cannot be established."""
    assert entry.evidence is not None
    has_manifest = (entry.model_id, entry.model_revision) in backend_manifests()
    integrity = axis_verdicts(entry.evidence, revision=entry.model_revision)["integrity"]
    assert (integrity is EvidenceVerdict.PERMITTED) is has_manifest
    if entry.admission.curatable:
        assert has_manifest, f"{entry.model_id} is admitted without an artifact manifest"


def test_a_manifest_lists_only_files_the_downloader_fetches() -> None:
    for manifest in backend_manifests().values():
        if manifest.kind is ArtifactKind.ONNX:
            continue
        paths = [one.path for one in manifest.files]
        assert all(fetched(path) for path in paths), manifest.model_id
        assert any(path in SAFETENSORS_WEIGHTS for path in paths), manifest.model_id


def test_a_conversion_names_an_exporter_this_repository_holds() -> None:
    """The conversion is reproducible only if the script that made it is here to run."""
    conversions = [one for one in backend_manifests().values() if one.kind is ArtifactKind.ONNX]
    assert conversions, "no curated ONNX conversion is shipped"
    for manifest in conversions:
        assert manifest.onnx is not None
        exporter = REPO_ROOT / manifest.onnx.conversion.exporter
        assert exporter.is_file(), f"{manifest.model_id}: no {exporter}"


def test_no_model_identity_has_two_manifests() -> None:
    require_distinct_identities(
        [model_id for model_id, _ in backend_manifests()]
        + [manifest.model_id for manifest in browser_manifests().values()]
    )


def test_the_browser_manifest_type_names_the_kernel_fields() -> None:
    """The TypeScript interface and the kernel model share their field names."""
    source = ADMISSION_CATALOG.read_text()
    block = source[source.index("export interface ArtifactManifest {") :]
    block = block[: block.index("\n}\n")]
    declared = set(re.findall(r"^  readonly (\w+):", block, re.M))
    assert declared == set(ArtifactManifest.model_fields)
