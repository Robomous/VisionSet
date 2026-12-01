# usage: from visionset.kernel.domain import ExportResult, ExportPreprocessing, read_export_report
"""What one run of an exporter left on disk, and what pre-processing did to it.

Its own module rather than a tail of ``release.py`` because the report names a
:class:`RecipeSpec`, and the recipe module already reads the manifest's
canonical encoder from ``release.py`` — the two would import each other. This
module sits above both.
"""

from __future__ import annotations

import json
from collections import Counter
from enum import StrEnum
from pathlib import Path
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from visionset.kernel.domain.preprocessing import RecipeSpec, recipe_hash
from visionset.kernel.domain.preprocessing_balance import BalanceReport
from visionset.kernel.domain.preprocessing_plan import StepDraw, sample_plan
from visionset.kernel.domain.release import ExportCompatibility
from visionset.kernel.errors import ExportReportUnreadable, ExportReportVersionUnsupported

#: The ``report_version`` this build writes. A report without the key is version 1.
REPORT_VERSION: Final = 3

#: The first version that records a plan per written variant.
PLANS_VERSION: Final = 2


class ExportFileMapping(BaseModel):
    """One image the export wrote, traced to the manifest asset it came from.

    ``file`` is the path the exporter chose, relative to the export directory.
    ``source_content_hash`` is the manifest asset's hash — the blob the bytes
    were derived from — and ``exported_sha256`` is the digest of what was
    written, which differs from the source for every resized or augmented
    file. ``variant`` 0 is the base image; augmented variants count from 1.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    file: str
    source_content_hash: str
    exported_sha256: str
    variant: int = Field(ge=0)


class ExportPlan(BaseModel):
    """The draws one written variant was transformed by, one per augmentation step.

    A :class:`~visionset.kernel.domain.VariantPlan` without the fields every
    plan of one report shares: the recipe hash is the report's own, and an
    export never samples a showcase plan.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    content_hash: str
    variant: int = Field(ge=1)
    draws: tuple[StepDraw, ...]


class ExportSource(BaseModel):
    """A source image the export read, and the manifest assets that hold those bytes.

    Two assets can hold identical bytes, so one content hash may name several.
    Only ids: the manifest's ``uri`` is a location on the machine that ingested
    it and never reaches the report.

    ``variants`` is how many augmented variants a balance planned for those
    bytes, the most any of its assets got; it is left out of the report when
    the recipe does not balance, because every train image then gets
    ``variants_per_asset``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    content_hash: str
    asset_ids: tuple[UUID, ...]
    variants: int | None = Field(default=None, ge=0, exclude_if=lambda value: value is None)


class ExportDriver(BaseModel):
    """The driver that applied one step kind during the export.

    ``name`` is the driver's class, qualified by its module. ``version`` is the
    driver's own ``version`` attribute when it declares one; the built-in
    drivers declare the distribution's version.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    step_kind: str
    name: str
    version: str | None = None


class StepSkipReason(StrEnum):
    """Why an image was written without a recipe step running over it."""

    #: Augmentation steps run over variants ``1..n``; variant 0 is the base image.
    BASE_IMAGE = "base_image"


class ExportStepSkip(BaseModel):
    """How many written images one step did not run over, for one reason."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason: StepSkipReason
    images: int = Field(ge=1)


class ExportStepOutcome(BaseModel):
    """What one recipe step did over the images the export wrote.

    ``index`` is the step's position in the spec. ``applied`` counts the
    written images the step's driver ran over; ``skipped`` the rest, by reason.
    A step with ``applied`` 0 did not run at all.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    index: int = Field(ge=0)
    kind: str
    name: str
    version: int | None = None
    applied: int = Field(default=0, ge=0)
    skipped: tuple[ExportStepSkip, ...] = ()


class ExportPreprocessing(BaseModel):
    """The recipe an export applied, snapshotted by value, and what it produced.

    ``spec`` is the recipe as it stood at export time and ``recipe_hash`` names
    that value, so editing or deleting the stored recipe afterwards changes
    nothing here. ``recipe_name`` is informational: which stored recipe the
    caller pointed at, or ``None`` for a spec handed over directly.
    ``pillow_version`` says which codecs produced the bytes, because byte
    stability is promised within one environment only.

    ``dropped_annotations`` and ``clipped_annotations`` count the release's own
    labels a cropping resize — ``fill`` or ``center_crop`` — cut away, and cut
    down and kept; each variant of an image loses the same ones. Both are 0
    for every other recipe. ``augment_dropped_annotations`` and
    ``augment_clipped_annotations`` count the variant copies a lossy
    augmentation — ``rotate`` — cut away or cut down, over every variant written.

    The rest arrived with report version 2 and is empty in a version-1 report:
    ``plans`` is the :class:`ExportPlan` each written variant was transformed
    by, ordered by source hash and then numerically by variant; ``sources`` the manifest assets
    behind each source hash read; ``drivers`` which driver applied each step
    kind; ``steps`` what each recipe step ran over and skipped.

    ``balance`` arrived with version 3: the policy and every class's training
    labels before and after, for a recipe that balances, and ``None``
    otherwise. It is left out of the report while ``None``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    recipe_name: str | None
    spec: RecipeSpec
    recipe_hash: str
    pillow_version: str
    mapping: tuple[ExportFileMapping, ...] = ()
    dropped_annotations: int = Field(default=0, ge=0)
    clipped_annotations: int = Field(default=0, ge=0)
    augment_dropped_annotations: int = Field(default=0, ge=0)
    augment_clipped_annotations: int = Field(default=0, ge=0)
    plans: tuple[ExportPlan, ...] = ()
    sources: tuple[ExportSource, ...] = ()
    drivers: tuple[ExportDriver, ...] = ()
    steps: tuple[ExportStepOutcome, ...] = ()
    balance: BalanceReport | None = Field(default=None, exclude_if=lambda value: value is None)


class ExportResult(BaseModel):
    """What one run of an exporter left on disk.

    Small on purpose. The exporter writes a directory and returns nothing, so
    without this a caller has no answer at all — and a caller that reaches an
    export through something other than HTTP (the CLI, an MCP tool) needs one,
    because it never sees the bytes. The REST route hands back the files
    themselves and uses these numbers only to describe what it is sending.

    ``file_count`` and ``total_bytes`` are counted by walking ``directory``
    after the plugin returns rather than reported by the plugin itself: an
    exporter that miscounts its own output would then be trusted about it, and
    the whole point of the number is to be checkable. It also means a plugin
    that writes nothing reports zero rather than lying.

    The four source/augmented counts separate what the release held from what
    a recipe added. ``source_file_count`` and ``augmented_file_count`` count
    the *images* the plugin read through the content reader and wrote — base
    images and augmented variants — so labels and descriptors stay in
    ``file_count`` alone; ``file_count`` is the total of everything written.
    The annotation pair counts the labels handed to the plugin the same way.

    Not frozen for the usual immutability argument but for the same one every
    report here uses: this describes a moment that has already passed.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    release_id: UUID
    format_name: str
    target: str | None = None
    #: What the format would drop, worked out before anything was written.
    #:
    #: Carried on the result as well as written into ``directory`` because a
    #: caller that never sees the bytes — the CLI, an MCP tool, an SDK user —
    #: would otherwise have to open the file to learn what it consented to.
    compatibility: ExportCompatibility
    #: Where the files were written. Absolute, and the caller's own choice —
    #: the kernel never picks a location.
    directory: Path
    file_count: int = Field(default=0, ge=0)
    total_bytes: int = Field(default=0, ge=0)
    source_file_count: int = Field(default=0, ge=0)
    augmented_file_count: int = Field(default=0, ge=0)
    source_annotation_count: int = Field(default=0, ge=0)
    augmented_annotation_count: int = Field(default=0, ge=0)
    #: The recipe applied, or ``None`` for an export that applied no transform.
    preprocessing: ExportPreprocessing | None = None


class ExportReport(BaseModel):
    """``visionset-export-report.json``, read back into one typed value.

    On disk the compatibility document's keys sit at the root beside
    ``preprocessing`` and ``report_version``; :meth:`document` writes that
    shape and :func:`read_export_report` reads it, whichever version wrote it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    report_version: int = Field(default=1, ge=1)
    compatibility: ExportCompatibility
    preprocessing: ExportPreprocessing | None = None

    def document(self) -> dict[str, Any]:
        """The JSON document the export writes."""
        return {
            **self.compatibility.model_dump(mode="json", by_alias=True),
            "preprocessing": None
            if self.preprocessing is None
            else self.preprocessing.model_dump(mode="json"),
            "report_version": self.report_version,
        }


def read_export_report(raw: str | bytes) -> ExportReport:
    """Parse an export report of any version this build knows.

    A report without ``report_version`` is version 1, and every field later
    versions added reads as its default.

    Raises:
        ExportReportVersionUnsupported: the report names a ``report_version``
            newer than :data:`REPORT_VERSION`.
        ExportReportUnreadable: the bytes are not JSON, not an object, or not
            an export report.
    """
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ExportReportUnreadable(
            f"the export report is not JSON ({type(exc).__name__})"
        ) from exc
    if not isinstance(document, dict):
        raise ExportReportUnreadable("the export report is not a JSON object")
    version = document.pop("report_version", 1)
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise ExportReportUnreadable("report_version must be a whole number from 1")
    if version > REPORT_VERSION:
        raise ExportReportVersionUnsupported(
            f"the export report is version {version} and this build reads up to "
            f"version {REPORT_VERSION}; read it with a newer VisionSet",
            report_version=version,
            supported_version=REPORT_VERSION,
        )
    preprocessing = document.pop("preprocessing", None)
    try:
        return ExportReport(
            report_version=version,
            compatibility=ExportCompatibility.model_validate(document),
            preprocessing=None
            if preprocessing is None
            else ExportPreprocessing.model_validate(preprocessing),
        )
    except ValidationError as exc:
        # The summary names a location and a rule, never the offending value:
        # pydantic's own message quotes the input, which may be anything.
        first = exc.errors(include_url=False, include_input=False)[0]
        where = ".".join(str(part) for part in first["loc"]) or "the root"
        raise ExportReportUnreadable(
            f"the export report is not readable: {exc.error_count()} problem(s), "
            f"the first at {where}: {first['msg']}"
        ) from exc


class ExportEnvironment(BaseModel):
    """The codec and drivers a replay would transform with, in the report's terms."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pillow_version: str
    drivers: tuple[ExportDriver, ...] = ()


class ReplayOutcome(StrEnum):
    """What re-deriving a report's plans found."""

    #: Every plan re-derives exactly, under the codec and drivers that wrote it.
    MATCH = "match"
    #: The plans re-derive exactly, but the codec or a driver differs, so the
    #: bytes may not.
    ENVIRONMENT_DIFFERS = "environment_differs"
    #: A recorded plan, or the recipe hash, is not what the spec derives, or the
    #: plans do not name each written variant exactly once.
    MISMATCH = "mismatch"
    #: The report records no plans to check: version 1, or no recipe.
    UNRECORDED = "unrecorded"


class PlanMismatch(BaseModel):
    """One recorded plan and what the spec derives for it instead.

    ``replayed`` is ``None`` when the recorded variant is outside the
    ``1..n`` its source was given - ``variants_per_asset``, or the count a
    balance recorded for the source - so no plan exists for it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    content_hash: str
    variant: int
    recorded: ExportPlan
    replayed: ExportPlan | None


class PlanKey(BaseModel):
    """One variant, by source hash and index."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    content_hash: str
    variant: int


class EnvironmentDifference(BaseModel):
    """One part of the environment the replay runs in that the report did not.

    ``subject`` is ``pillow`` or ``driver:<step kind>``; a driver reads as its
    name, then its version when it has one. ``None`` is absent.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    subject: str
    recorded: str | None
    current: str | None


class ReplayResult(BaseModel):
    """What :func:`replay_export_report` found."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: ReplayOutcome
    recipe_hash_matches: bool = True
    plans_checked: int = Field(default=0, ge=0)
    mismatches: tuple[PlanMismatch, ...] = ()
    #: Variants ``mapping`` says were written that no plan names.
    missing_plans: tuple[PlanKey, ...] = ()
    #: Plans naming a variant ``mapping`` does not hold.
    unexpected_plans: tuple[PlanKey, ...] = ()
    #: Variants more than one plan names.
    duplicate_plans: tuple[PlanKey, ...] = ()
    environment: tuple[EnvironmentDifference, ...] = ()


def replay_export_report(report: ExportReport, environment: ExportEnvironment) -> ReplayResult:
    """Re-derive every recorded plan from the report's own spec, and compare.

    A plan is a function of the spec, the source hash and the variant alone, so
    a differing plan is a mismatch wherever it is replayed. The codec and the
    drivers decide the bytes, never the plan: when they differ and every plan
    matches, the outcome is ``environment_differs``, not a mismatch.

    The plans must name every variant row of ``mapping`` exactly once: a
    version-2 report promises a plan per written variant, so one missing,
    repeated or naming a file the export did not write is a mismatch too —
    including an empty ``plans`` beside variant rows, which is a report
    contradicting itself rather than one that recorded nothing. A balanced
    export gave each source its own count, recorded on its ``sources`` entry,
    and a plan past that count - or for a source that records none - is a
    mismatch as one past ``variants_per_asset`` is.
    """
    preprocessing = report.preprocessing
    if preprocessing is None or report.report_version < PLANS_VERSION:
        return ReplayResult(outcome=ReplayOutcome.UNRECORDED)
    spec = preprocessing.spec
    spec_hash = recipe_hash(spec)
    given = {
        source.content_hash: source.variants
        for source in preprocessing.sources
        if source.variants is not None
    }
    mismatches: list[PlanMismatch] = []
    for recorded in preprocessing.plans:
        replayed = (
            ExportPlan(
                content_hash=recorded.content_hash,
                variant=recorded.variant,
                draws=sample_plan(
                    spec,
                    content_hash=recorded.content_hash,
                    variant=recorded.variant,
                    spec_hash=spec_hash,
                ).draws,
            )
            if recorded.variant <= _bound(spec, given, recorded.content_hash)
            else None
        )
        if replayed != recorded:
            mismatches.append(
                PlanMismatch(
                    content_hash=recorded.content_hash,
                    variant=recorded.variant,
                    recorded=recorded,
                    replayed=replayed,
                )
            )
    written = {
        (row.source_content_hash, row.variant) for row in preprocessing.mapping if row.variant >= 1
    }
    named = Counter((plan.content_hash, plan.variant) for plan in preprocessing.plans)
    missing = _keys(written - set(named))
    unexpected = _keys(set(named) - written)
    duplicates = _keys({key for key, count in named.items() if count > 1})
    hash_matches = spec_hash == preprocessing.recipe_hash
    differences = _environment_differences(preprocessing, environment)
    if mismatches or missing or unexpected or duplicates or not hash_matches:
        outcome = ReplayOutcome.MISMATCH
    elif differences:
        outcome = ReplayOutcome.ENVIRONMENT_DIFFERS
    else:
        outcome = ReplayOutcome.MATCH
    return ReplayResult(
        outcome=outcome,
        recipe_hash_matches=hash_matches,
        plans_checked=len(preprocessing.plans),
        mismatches=tuple(mismatches),
        missing_plans=missing,
        unexpected_plans=unexpected,
        duplicate_plans=duplicates,
        environment=differences,
    )


def _bound(spec: RecipeSpec, given: dict[str, int], content_hash: str) -> int:
    if spec.balance is None:
        return spec.variants_per_asset
    return min(spec.variants_per_asset, given.get(content_hash, 0))


def _keys(keys: set[tuple[str, int]]) -> tuple[PlanKey, ...]:
    return tuple(PlanKey(content_hash=hash_, variant=k) for hash_, k in sorted(keys))


def _environment_differences(
    preprocessing: ExportPreprocessing, environment: ExportEnvironment
) -> tuple[EnvironmentDifference, ...]:
    differences: list[EnvironmentDifference] = []
    if preprocessing.pillow_version != environment.pillow_version:
        differences.append(
            EnvironmentDifference(
                subject="pillow",
                recorded=preprocessing.pillow_version,
                current=environment.pillow_version,
            )
        )
    current = {one.step_kind: one for one in environment.drivers}
    for recorded in preprocessing.drivers:
        now = current.get(recorded.step_kind)
        if now is None or (now.name, now.version) != (recorded.name, recorded.version):
            differences.append(
                EnvironmentDifference(
                    subject=f"driver:{recorded.step_kind}",
                    recorded=_driver_label(recorded),
                    current=None if now is None else _driver_label(now),
                )
            )
    return tuple(differences)


def _driver_label(driver: ExportDriver) -> str:
    return driver.name if driver.version is None else f"{driver.name} {driver.version}"
