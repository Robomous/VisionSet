"""A small synthetic trunk for saved curation views: placed vectors, labels and a split release.

Seven images ``A`` to ``U`` hold one human box each. Their asset vectors are placed by hand
(``VECTORS``): ``A``~``B`` and ``B``~``C`` clear 0.95, ``D``, ``E`` and ``F`` are a clique, and
``U`` is unrelated and stored only when a test asks (``world.embed("U")``). On top of
the judged boxes, three labels nobody's job holds feed the review queue: a model label on ``A``
scored 0.3 (``low_confidence``), one on ``B`` scored 0.75 (``unreviewed_model``), both clear
of the human box, and on ``C`` a second human box on the first's place (a ``duplicate`` pair).
``release`` is the trunk published under ``v1`` with a 40/30/30 split.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID

from visionset.kernel.domain import (
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Annotation,
    Asset,
    AssetProgress,
    BboxGeometry,
    CurationViewSpec,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingSubject,
    EmbeddingVector,
    GeometryType,
    LabelClass,
    SplitRecipe,
)
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    EmbeddingService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
)

MODEL = EmbeddingModel(model_id="vit-b", revision="a" * 64, preprocessing_hash="p1")
NAMES = ("A", "B", "C", "D", "E", "F", "U")
BOX = {"x": 1.0, "y": 1.0, "width": 4.0, "height": 4.0}


def _at(plane: int, degrees: float) -> tuple[float, ...]:
    values = [0.0] * 5
    values[2 * plane] = math.cos(math.radians(degrees))
    values[2 * plane + 1] = math.sin(math.radians(degrees))
    return tuple(values)


VECTORS: dict[str, tuple[float, ...]] = {
    "A": _at(0, 0),
    "B": _at(0, 8),
    "C": _at(0, 20),
    "D": _at(1, 0),
    "E": _at(1, 5),
    "F": _at(1, -5),
    "U": (0.0, 0.0, 0.0, 0.0, 1.0),
}


class ById:
    """Answers each asset with the vector placed for it."""

    def __init__(self, vectors: Mapping[UUID, Sequence[float]]) -> None:
        self.vectors = vectors

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for target in request.assets:
            if target.asset_key is not None:
                yield EmbeddingResult(
                    target.asset_key, EmbeddingVector.of(self.vectors[target.asset_id])
                )


class CurationWorld:
    def __init__(self, workspace: WorkspaceService, project: str = "curated") -> None:
        self.workspace = workspace
        self.project = ProjectService(workspace).create(project)
        self.dataset_id = ProjectService(workspace).get_dataset(self.project.id).id
        SchemaService(workspace).create_version(
            self.project.id, [LabelClass(name="thing", geometries=(GeometryType.BBOX,))]
        )
        with workspace.unit_of_work() as uow:
            self.assets = {name: self._asset(uow, name) for name in NAMES}
            self.boxes = {
                name: uow.annotations.add(
                    Annotation(
                        asset_id=asset.id,
                        label_class="thing",
                        schema_version=1,
                        geometry=BboxGeometry(**BOX),
                        provenance="human",
                    )
                )
                for name, asset in self.assets.items()
            }
        ids = [asset.id for asset in self.assets.values()]
        batches = BatchService(workspace)
        batch = batches.create(self.project.id, "batch", ids)
        batches.approve(batch.id)
        batches.start(batch.id)
        (self.job,) = batches.jobs(batch.id)
        JobService(workspace).start(self.job.id)
        for asset_id in ids:
            JobService(workspace).mark(self.job.id, asset_id, AssetProgress.ANNOTATED)
        batches.finish(batch.id)
        DatasetService(workspace).promote(batch.id)
        self.batch_id = batch.id
        self.extra = {
            "low": self.label("A", provenance="model", confidence=0.3),
            "unreviewed": self.label("B", provenance="model", confidence=0.75),
            "twin": self.label("C", provenance="human"),
        }
        self.provider = ById({asset.id: VECTORS[name] for name, asset in self.assets.items()})
        self.embed(*(name for name in NAMES if name != "U"))
        self.release = ReleaseService(workspace).publish(
            self.dataset_id,
            "v1",
            split=SplitRecipe(train=0.4, val=0.3, test=0.3),
            allow_unreviewed=True,
        )

    def _asset(self, uow: Any, name: str) -> Asset:
        return uow.assets.add(
            Asset(
                project_id=self.project.id,
                content_hash=self.workspace.blob_store.put(
                    BytesIO(f"{self.project.name}:{name}".encode())
                ),
                uri=f"/data/{name}.png",
                width=20,
                height=20,
            )
        )

    def label(self, name: str, *, provenance: str, confidence: float | None = None) -> Annotation:
        with self.workspace.unit_of_work() as uow:
            return uow.annotations.add(
                Annotation(
                    asset_id=self.assets[name].id,
                    label_class="thing",
                    schema_version=1,
                    geometry=BboxGeometry(**{**BOX, "x": 1.0 if provenance == "human" else 12.0}),
                    provenance=provenance,
                    model_ref="detector@1" if provenance == "model" else None,
                    confidence=confidence,
                )
            )

    def embed(self, *names: str) -> None:
        EmbeddingService(self.workspace).embed(
            self.project.id,
            [EmbeddingSubject.of_asset(self.assets[name].id) for name in names],
            MODEL,
            self.provider,
        )

    def dataset(self) -> AnalyticsScopeRef:
        return AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=self.dataset_id)

    def released(self) -> AnalyticsScopeRef:
        return AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=self.release.id)

    def spec(self, kind: str, *, release: bool = False, **fields: Any) -> CurationViewSpec:
        scope = self.released() if release else self.dataset()
        if kind in ("subset_preview", "near_duplicates") and "embedding_model" not in fields:
            fields["embedding_model"] = MODEL
        return CurationViewSpec.model_validate({"kind": kind, "scope": scope, **fields})

    def name(self, asset_id: UUID) -> str:
        return next(name for name, asset in self.assets.items() if asset.id == asset_id)


def curation_world(root: Path, project: str = "curated") -> CurationWorld:
    return CurationWorld(WorkspaceService.init(root / "ws"), project)
