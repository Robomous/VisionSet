# usage: from visionset.kernel.services import ExampleSuggestionService
"""Scoring a detector's candidate regions against the reviewed examples of a class.

The detector localizes; the class bank re-ranks and gates (see
``kernel/domain/example_suggestion.py`` for the score). Each candidate crop is embedded
on the fly with the bank's own model and region rule, the vectors are compared in
memory, and the result is values: nothing is written, no embedding is stored, and a
suggestion becomes a label only through :class:`ProposalService`.

A bank is never re-embedded to match the caller. When the model the caller holds, or its
region rule, is not the one that made the bank's positive vectors, the call is refused
before anything is embedded.
"""

from __future__ import annotations

from array import array
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, sqrt
from uuid import UUID, uuid5

from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    MAXIMUM_SUGGESTION_CANDIDATES,
    SCORE_DIGITS,
    SUGGESTION_AGGREGATION,
    Asset,
    AssetTarget,
    EmbeddingKey,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingVector,
    ExampleBank,
    ExampleBankEntry,
    ExampleSuggestion,
    ExampleSuggestions,
    Geometry,
    GeometryType,
    Proposal,
    ProposalOrigin,
    RegionCrop,
    RegionExtraction,
    RegionTarget,
    SimilarityScoring,
    SuggestionCounts,
    SuggestionEvidence,
    example_bank_revision,
    proposal_id,
    region_crop,
    region_embedding_key,
    region_geometry_hash,
    require_image,
)
from visionset.kernel.domain.embedding import THREE_DIMENSIONAL_GEOMETRIES
from visionset.kernel.domain.geometry import geometry_intersects_asset
from visionset.kernel.errors import (
    AssetNotFound,
    EmbeddingInvalid,
    ExampleBankNotEmbedded,
    ExampleBankStale,
    ExampleModelMismatch,
    ProposalMismatch,
    ProposalStale,
    SuggestionCandidatesExceeded,
)
from visionset.kernel.ports import EmbeddingProvider, UnitOfWork
from visionset.kernel.services.embedding_service import EmbeddingService
from visionset.kernel.services.example_bank_service import (
    ExampleBankService,
    _bank,
    _held,
    _schema,
)
from visionset.kernel.services.example_service import _require_declared
from visionset.kernel.services.workspace_service import WorkspaceService

_NAMESPACE = UUID("2d6c1a8e-5f43-5b07-8c19-7e3a94d0b6f2")

_NO_PIXEL_GEOMETRIES = THREE_DIMENSIONAL_GEOMETRIES | {GeometryType.CLASSIFICATION_TAG}


class ExampleSuggestionService:
    """Score candidate regions of one asset against a class example bank; read-only."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._banks = ExampleBankService(workspace)
        self._embeddings = EmbeddingService(workspace)

    def suggest(
        self,
        origin: ProposalOrigin,
        bank: ExampleBank,
        candidates: Sequence[Geometry],
        *,
        min_score: float,
        model: EmbeddingModel,
        provider: EmbeddingProvider,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> ExampleSuggestions:
        """Rank the candidates that are at least ``min_score`` similar to the bank's positives.

        ``origin`` is the one the detector's candidates were made against; it names the
        asset and the schema version, and suggested proposals take their ids from it, so
        they are accepted with :meth:`ProposalService.accept` unchanged; the origin's
        floors cut the detector's scores and are not applied to a similarity. ``bank`` is a
        snapshot of the class; ``model`` and ``extraction`` are the ones its positives were
        embedded with. Candidates a class does not admit, that lie outside the asset, or
        that have no pixels to crop are discarded and counted, as are repeats of one
        geometry. Negatives that carry a region are embedded the same way, so they
        lower the score of a candidate they resemble; a whole-frame negative is counted
        and unused. Entries on the origin's own asset, or whose asset has the origin's
        content hash, are held out of the comparison and counted: an asset is never
        scored against its own examples. Candidates are filtered by shape only; keypoint
        count, skeleton and attributes are not checked, so accepting one may still be
        refused.

        ``bank`` is checked, not trusted: its revision must be that of its own contents,
        and the bank is read again and must still be that revision; the stored bank is
        what is scored and recorded. A positive's stored vector is read after that read
        ends, so a vector removed in between surfaces as ``EmbeddingNotFound``.

        Raises:
            SuggestionCandidatesExceeded: more than ``MAXIMUM_SUGGESTION_CANDIDATES``.
            EmbeddingInvalid: ``min_score`` is not in ``[0, 1]``, or a vector is invalid.
            ProjectNotFound: the bank's project is not in this workspace.
            SchemaNotFound: the bank's schema version is gone.
            LabelClassNotInSchema: that version no longer declares the class.
            ExampleBankStale: an entry's evidence moved, or the bank is not the current one.
            ExampleBankNotEmbedded: no positive holds an embedding, or every one that does
                is held out because it is on the asset being scored.
            ExampleModelMismatch: a positive was embedded by another model revision,
                preprocessing or region rule than ``model`` and ``extraction``, or a
                vector's dimension is not the bank's.
            EmbeddingNotFound: a positive's stored vector is gone.
            WorkspaceCorrupt: a positive's stored vector is not in the blob store, no
                longer matches its hash, or does not decode.
            ProposalMismatch: ``origin`` names another schema version than the bank's.
            ProposalStale: the asset is not the content ``origin`` names.
            AssetNotFound: the origin's asset is not in the bank's project.
            UnsupportedMedia: the asset is not an image.
            VisionSetError: the provider refused the request.
        """
        if len(candidates) > MAXIMUM_SUGGESTION_CANDIDATES:
            raise SuggestionCandidatesExceeded(
                f"a suggestion request carries at most {MAXIMUM_SUGGESTION_CANDIDATES} "
                f"candidates; got {len(candidates)}"
            )
        if not 0.0 <= min_score <= 1.0:
            raise EmbeddingInvalid(f"min_score is a number from 0 to 1, not {min_score!r}")
        if origin.schema_version != bank.schema_version:
            raise ProposalMismatch(
                f"the origin was made against schema version {origin.schema_version}, "
                f"and the bank is of version {bank.schema_version}"
            )
        if bank.revision != example_bank_revision(
            bank.project_id, bank.schema_version, bank.label_class, bank.positives, bank.negatives
        ):
            raise ExampleBankStale("the bank's revision is not that of the entries it holds")

        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            bank = self._current(uow, bank)
            positives, without_embedding, held_out = _comparable_positives(
                bank, origin, model, extraction
            )
            declared = _require_declared(
                _schema(uow, bank.project_id, bank.schema_version), bank.label_class
            )
            asset = uow.assets.get(origin.asset_id)
            if asset is None or asset.project_id != bank.project_id:
                raise AssetNotFound(f"no asset {origin.asset_id} in project {bank.project_id}")
            require_image(asset)
            negatives = [one for one in bank.negatives if not _on_asset(one, origin)]
            held_out += len(bank.negatives) - len(negatives)
            negative_regions = _negative_regions(uow, negatives, extraction)
        if asset.content_hash != origin.content_hash:
            raise ProposalStale(
                f"asset {asset.id} is not the image these candidates were made for any more"
            )

        discards = dict.fromkeys(
            ("duplicate", "shape_not_admitted", "out_of_bounds", "no_pixels"), 0
        )
        seen: set[str] = set()
        usable: list[_Candidate] = []
        for geometry in candidates:
            digest = region_geometry_hash(geometry)
            if digest in seen:
                discards["duplicate"] += 1
                continue
            seen.add(digest)
            if geometry.type not in declared.geometries:
                discards["shape_not_admitted"] += 1
            elif not geometry_intersects_asset(geometry, width=asset.width, height=asset.height):
                discards["out_of_bounds"] += 1
            elif (crop := _crop(geometry, asset, extraction)) is None:
                discards["no_pixels"] += 1
            else:
                usable.append(_Candidate(geometry, crop, digest))

        positive_vectors = [
            (entry, _Unit.of(self._embeddings.read(bank.project_id, entry.example.asset_id, key)))
            for entry, key in positives
        ]
        candidate_vectors, negative_vectors = self._embed(
            asset, usable, negative_regions, model, provider, extraction
        )
        _require_one_dimension(
            positive_vectors[0][1].dimension,
            [one for _, one in positive_vectors],
            list(candidate_vectors.values()),
            negative_vectors,
        )

        ranked: list[tuple[float, _Candidate, ExampleSuggestion]] = []
        below = 0
        scoring = SimilarityScoring(algorithm=SUGGESTION_AGGREGATION, min_score=min_score)
        for candidate in usable:
            score, best, positive_similarity, negative_similarity = _score(
                candidate_vectors[candidate.digest], positive_vectors, negative_vectors
            )
            if score < min_score:
                below += 1
                continue
            proposal = Proposal(
                id=proposal_id(
                    origin,
                    label_class=bank.label_class,
                    confidence=score,
                    geometry=candidate.geometry,
                    scoring=scoring,
                ),
                label_class=bank.label_class,
                confidence=score,
                geometry=candidate.geometry,
                scoring=scoring,
            )
            evidence = SuggestionEvidence(
                proposal_id=proposal.id,
                positive_occurrence_id=best.example.occurrence_id,
                positive_annotation_id=_annotation_id(best),
                positive_asset_content_hash=best.asset_content_hash,
                positive_similarity=positive_similarity,
                negative_similarity=negative_similarity,
            )
            ranked.append(
                (score, candidate, ExampleSuggestion(proposal=proposal, evidence=evidence))
            )
        ranked.sort(key=lambda item: (-item[0], item[1].crop.y, item[1].crop.x, item[1].digest))
        suggestions = tuple(item[2] for item in ranked)
        return ExampleSuggestions(
            aggregation=SUGGESTION_AGGREGATION,
            min_score=min_score,
            bank_revision=bank.revision,
            model=model,
            extraction_hash=extraction.canonical_hash(),
            counts=SuggestionCounts(
                candidates=len(candidates),
                duplicate=discards["duplicate"],
                shape_not_admitted=discards["shape_not_admitted"],
                out_of_bounds=discards["out_of_bounds"],
                no_pixels=discards["no_pixels"],
                embedded=len(usable),
                below_min_score=below,
                kept=len(suggestions),
                positives_compared=len(positive_vectors),
                negatives_compared=len(negative_vectors),
                negatives_without_region=len(negatives) - len(negative_vectors),
                entries_excluded_same_asset=held_out,
                positives_without_embedding=without_embedding,
            ),
            suggestions=suggestions,
        )

    def _current(self, uow: UnitOfWork, bank: ExampleBank) -> ExampleBank:
        scope = (bank.project_id, bank.schema_version, bank.label_class)
        self._banks._require_bank(uow, *scope)
        held = _held(uow, *scope)
        changes = self._banks._changes(uow, *scope, held)
        if changes:
            raise ExampleBankStale(
                f"the bank of {bank.label_class!r} holds {len(changes)} stale entr"
                f"{'y' if len(changes) == 1 else 'ies'}; check it, remove them and add the "
                "current evidence"
            )
        current = _bank(*scope, held)
        if current.revision != bank.revision:
            raise ExampleBankStale(
                f"the bank of {bank.label_class!r} changed since this snapshot "
                f"({bank.revision[:12]} is now {current.revision[:12]}); take a new snapshot"
            )
        return current

    def _embed(
        self,
        asset: Asset,
        candidates: list[_Candidate],
        negatives: list[_NegativeRegion],
        model: EmbeddingModel,
        provider: EmbeddingProvider,
        extraction: RegionExtraction,
    ) -> tuple[dict[str, _Unit], list[_Unit]]:
        if not candidates:
            return {}, []
        wanted: dict[UUID, tuple[Asset, dict[EmbeddingKey, RegionTarget]]] = {asset.id: (asset, {})}
        candidate_keys: dict[str, EmbeddingKey] = {}
        for item in candidates:
            key, target = _target(asset, item.geometry, item.crop, model, extraction)
            candidate_keys[item.digest] = key
            wanted[asset.id][1][key] = target
        negative_keys: list[EmbeddingKey] = []
        for region in negatives:
            key, target = _target(region.asset, region.geometry, region.crop, model, extraction)
            negative_keys.append(key)
            wanted.setdefault(region.asset.id, (region.asset, {}))[1][key] = target
        request = EmbeddingRequest(
            model=model,
            assets=tuple(
                AssetTarget(
                    asset_id=held.id,
                    content_hash=held.content_hash,
                    asset_key=None,
                    regions=tuple(regions.values()),
                )
                for held, regions in wanted.values()
            ),
        )
        answered = self._embeddings._ask(provider, request)
        return (
            {digest: _Unit.of(answered[key]) for digest, key in candidate_keys.items()},
            [_Unit.of(answered[key]) for key in negative_keys],
        )


@dataclass(frozen=True, slots=True)
class _Candidate:
    geometry: Geometry
    crop: RegionCrop
    digest: str


@dataclass(frozen=True, slots=True)
class _NegativeRegion:
    asset: Asset
    geometry: Geometry
    crop: RegionCrop


def _crop(geometry: Geometry, asset: Asset, extraction: RegionExtraction) -> RegionCrop | None:
    if geometry.type in _NO_PIXEL_GEOMETRIES or asset.width is None or asset.height is None:
        return None
    try:
        return region_crop(geometry, width=asset.width, height=asset.height, extraction=extraction)
    except EmbeddingInvalid:
        return None


def _target(
    asset: Asset,
    geometry: Geometry,
    crop: RegionCrop,
    model: EmbeddingModel,
    extraction: RegionExtraction,
) -> tuple[EmbeddingKey, RegionTarget]:
    annotation_id = uuid5(_NAMESPACE, region_geometry_hash(geometry))
    key = region_embedding_key(asset.content_hash, annotation_id, None, geometry, model, extraction)
    return key, RegionTarget(key, annotation_id, None, geometry, crop)


def _on_asset(entry: ExampleBankEntry, origin: ProposalOrigin) -> bool:
    return (
        entry.example.asset_id == origin.asset_id or entry.asset_content_hash == origin.content_hash
    )


def _negative_regions(
    uow: UnitOfWork, negatives: list[ExampleBankEntry], extraction: RegionExtraction
) -> list[_NegativeRegion]:
    found: list[_NegativeRegion] = []
    for entry in negatives:
        geometry = entry.example.geometry
        held = uow.assets.get(entry.example.asset_id)
        if geometry is None or held is None:
            continue
        crop = _crop(geometry, held, extraction)
        if crop is not None:
            found.append(_NegativeRegion(held, geometry, crop))
    return found


def _annotation_id(entry: ExampleBankEntry) -> UUID:
    assert entry.example.annotation_id is not None
    return entry.example.annotation_id


def _comparable_positives(
    bank: ExampleBank, origin: ProposalOrigin, model: EmbeddingModel, extraction: RegionExtraction
) -> tuple[list[tuple[ExampleBankEntry, str]], int, int]:
    embedded = [one for one in bank.positives if one.embedding is not None]
    if not embedded:
        raise ExampleBankNotEmbedded(
            f"no positive of the bank of {bank.label_class!r} holds an embedding to compare against"
        )
    held: list[tuple[ExampleBankEntry, str]] = []
    for entry in embedded:
        ref = entry.embedding
        assert ref is not None
        if (ref.model_id, ref.revision, ref.preprocessing_hash) != (
            model.model_id,
            model.revision,
            model.preprocessing_hash,
        ):
            raise ExampleModelMismatch(
                f"the bank's positives were embedded by {ref.model_id}@{ref.revision} "
                f"(preprocessing {ref.preprocessing_hash}), not {model.model_id}@{model.revision} "
                f"(preprocessing {model.preprocessing_hash}); nothing is re-embedded"
            )
        example = entry.example
        assert example.annotation_id is not None and example.geometry is not None
        keys = {
            region_embedding_key(
                entry.asset_content_hash,
                example.annotation_id,
                occurrence,
                example.geometry,
                model,
                extraction,
            )
            for occurrence in (None, example.occurrence_id)
        }
        if ref.key not in keys:
            raise ExampleModelMismatch(
                f"the bank's positive {example.annotation_id} was not embedded under this "
                "region extraction rule; ask with the rule the bank was built with"
            )
        if not _on_asset(entry, origin):
            held.append((entry, ref.key))
    if not held:
        raise ExampleBankNotEmbedded(
            f"every embedded positive of the bank of {bank.label_class!r} is on the asset "
            "being scored, and an asset is never compared with its own examples"
        )
    excluded = sum(1 for one in bank.positives if _on_asset(one, origin))
    return held, len(bank.positives) - len(embedded), excluded


@dataclass(frozen=True, slots=True)
class _Unit:
    values: array[float]
    norm: float

    @property
    def dimension(self) -> int:
        return len(self.values)

    @classmethod
    def of(cls, vector: EmbeddingVector) -> _Unit:
        return cls(vector.values, sqrt(fsum(a * a for a in vector.values)))


def _require_one_dimension(expected: int, *groups: list[_Unit]) -> None:
    for group in groups:
        for unit in group:
            if unit.dimension != expected:
                raise ExampleModelMismatch(
                    f"a vector of dimension {unit.dimension} was compared with the bank's "
                    f"{expected}; they are not from one model"
                )


def _cosine(left: _Unit, right: _Unit) -> float:
    norms = left.norm * right.norm
    if norms == 0.0:
        return 0.0
    dot = fsum(a * b for a, b in zip(left.values, right.values, strict=True))
    return max(-1.0, min(1.0, dot / norms))


def _score(
    vector: _Unit,
    positives: list[tuple[ExampleBankEntry, _Unit]],
    negatives: list[_Unit],
) -> tuple[float, ExampleBankEntry, float, float | None]:
    best, nearest = positives[0][0], -2.0
    for entry, held in positives:
        similarity = _cosine(vector, held)
        if similarity > nearest:
            best, nearest = entry, similarity
    farthest = max((_cosine(vector, held) for held in negatives), default=None)
    raw = nearest if farthest is None else nearest - max(0.0, farthest - nearest)
    score = round(max(0.0, min(1.0, raw)), SCORE_DIGITS)
    return (
        score,
        best,
        round(nearest, SCORE_DIGITS),
        None if farthest is None else round(farthest, SCORE_DIGITS),
    )
