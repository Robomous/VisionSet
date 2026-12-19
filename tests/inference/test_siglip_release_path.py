# usage: uv run pytest tests/inference/test_siglip_release_path.py
"""SigLIP 2 tags from proposal to export: a randomly initialised ``SiglipModel``
run by the real classifier, accepted by a person, released and exported, never
written twice and never in place of somebody's tag."""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.inference.test_siglip_provider import MODEL_ID, REVISION, a_loaded_classifier
from tests.kernel.test_annotation_conformance import Fixture

from visionset.formats.classification import ClassificationExporter
from visionset.formats.classification_dir import ClassificationDirExporter
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.inference import offers_of, pre_label, propose
from visionset.inference.siglip_provider import SIGLIP_FAMILIES, SIGLIP_FAMILY, SiglipClassifier
from visionset.kernel import DuplicateClassificationTag
from visionset.kernel.domain import (
    AcceptIntent,
    Annotation,
    AnnotationJob,
    AssetProgress,
    ClassificationGeometry,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    InferenceProvenance,
    LabelClass,
    LabelPolicy,
    ModelCapability,
    Proposal,
    ServedFamily,
    SuggestionSource,
    Task,
)
from visionset.kernel.services import InferenceConnectionService, ProposalService

CLASSES = ("cat", "dog", "bird")
MODEL_REF = f"{MODEL_ID}@{REVISION}"
SIGLIP_TAG = InferenceProvenance(
    model_id=MODEL_ID,
    model_revision=REVISION,
    task=Task.CLASSIFY,
    prompt=ModelCapability.TEXT_DETECT,
    runtime="siglip",
)
"""How every tag accepted from the SigLIP connection below was made."""


class SiglipPool:
    """Serves the real classifier over a tiny random checkpoint, under SigLIP's own offers."""

    def __init__(self, classifier: SiglipClassifier) -> None:
        self.classifier = classifier

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        return self.classifier

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        return SIGLIP_FAMILIES[SIGLIP_FAMILY]


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.fixture = Fixture(
            tmp_path,
            images=4,
            classes=[
                LabelClass(name=name, geometries=(GeometryType.CLASSIFICATION_TAG,))
                for name in CLASSES
            ],
        )
        self.workspace = self.fixture.workspace
        self.job: AnnotationJob = self.fixture.working()
        self.connection = InferenceConnectionService(self.workspace).create(
            "siglip",
            connection_type=ConnectionType.LOCAL,
            model_id=MODEL_ID,
            model_revision=REVISION,
            device="cpu",
            precision="fp32",
            provider_id="siglip",
        )
        classifier, *_ = a_loaded_classifier()
        self.pool = SiglipPool(classifier)

    def propose(self, asset: UUID, **options: object):  # type: ignore[no-untyped-def]
        return propose(
            self.workspace,
            job_id=self.job.id,
            asset_id=asset,
            connection_id=self.connection.id,
            pool=self.pool,  # type: ignore[arg-type]
            **options,  # type: ignore[arg-type]
        )

    def accept_as_a_person(self, asset: UUID, chosen: list[Proposal], model_ref: str) -> None:
        """What the editor sends: an ordinary write naming the connection behind each tag."""
        self.fixture.annotations.add(
            self.job.id,
            [
                Annotation(
                    asset_id=asset,
                    label_class=one.label_class,
                    schema_version=1,
                    geometry=one.geometry,
                    provenance="model",
                    model_ref=model_ref,
                    confidence=one.confidence,
                )
                for one in chosen
            ],
            suggested_by=[
                SuggestionSource(
                    connection_id=self.connection.id, prompt=ModelCapability.TEXT_DETECT
                )
                for _ in chosen
            ],
            offers_of=lambda _family: offers_of(SIGLIP_FAMILY),
        )

    def tags_on(self, asset: UUID) -> list[Annotation]:
        return self.fixture.annotations.for_asset(self.job.id, asset)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    built = World(tmp_path)
    yield built
    built.fixture.close()


def test_siglip_tags_flow_from_proposal_to_every_classification_export(
    world: World, tmp_path: Path
) -> None:
    multi, single, human, unattended = world.fixture.assets

    every = world.propose(multi, minimum_confidence=0.0)
    assert every.origin.model_ref == MODEL_REF
    assert sorted(one.label_class for one in every.proposals) == sorted(CLASSES)
    assert {one.task for one in every.proposals} == {Task.CLASSIFY}
    kept = list(every.proposals[:2])
    world.accept_as_a_person(multi, kept, every.origin.model_ref)
    accepted = world.tags_on(multi)
    assert sorted(one.label_class for one in accepted) == sorted(one.label_class for one in kept)
    assert {(one.model_ref, one.inference) for one in accepted} == {(MODEL_REF, SIGLIP_TAG)}

    again = world.propose(multi, minimum_confidence=0.0)
    assert [one.label_class for one in again.proposals] == [every.proposals[2].label_class]
    assert again.regions_already_tagged == 2
    with pytest.raises(DuplicateClassificationTag):
        world.accept_as_a_person(multi, kept[:1], every.origin.model_ref)
    assert len(world.tags_on(multi)) == 2

    ranked = world.propose(single, minimum_confidence=0.0)
    top = world.propose(single, minimum_confidence=0.0, label_policy=LabelPolicy.SINGLE_LABEL)
    assert [one.label_class for one in top.proposals] == [
        max(ranked.proposals, key=lambda one: one.confidence).label_class
    ]
    ProposalService(world.workspace).accept(
        world.job.id, top.origin, top.proposals, intent=AcceptIntent.REVIEWED
    )
    (single_tag,) = world.tags_on(single)
    assert (single_tag.model_ref, single_tag.inference) == (
        MODEL_REF,
        SIGLIP_TAG.model_copy(update={"minimum_confidence": 0.0}),
    )
    competing = world.propose(single, minimum_confidence=0.0, label_policy=LabelPolicy.SINGLE_LABEL)
    assert (competing.proposals, competing.regions_already_tagged) == ((), 1)

    world.fixture.annotations.add(
        world.job.id,
        [
            Annotation(
                asset_id=human,
                label_class="dog",
                schema_version=1,
                geometry=ClassificationGeometry(),
                provenance="human",
            )
        ],
    )
    assert (
        world.propose(
            human, minimum_confidence=0.0, label_policy=LabelPolicy.SINGLE_LABEL
        ).proposals
        == ()
    )

    outcome = pre_label(
        world.workspace,
        job_id=world.job.id,
        connection_id=world.connection.id,
        minimum_confidence=0.0,
        label_policy=LabelPolicy.SINGLE_LABEL,
        pool=world.pool,  # type: ignore[arg-type]
    )
    assert (outcome.assets_labeled, outcome.annotations_written) == (1, 1)
    assert [(one.label_class, one.provenance) for one in world.tags_on(human)] == [("dog", "human")]
    (unattended_tag,) = world.tags_on(unattended)
    assert unattended_tag.inference == SIGLIP_TAG.model_copy(update={"minimum_confidence": 0.0})
    assert world.fixture.progress_of(world.job, unattended) is AssetProgress.PRE_LABELED
    world.fixture.jobs.mark(world.job.id, unattended, AssetProgress.ANNOTATED)

    world.fixture.close_out(world.job)
    release = world.fixture.releases.publish(world.fixture.dataset_id, "v1")
    frozen = {
        asset.asset_id: [
            (one.label_class, one.provenance, one.model_ref) for one in asset.annotations
        ]
        for asset in world.fixture.releases.manifest(release.id).assets
    }
    expected = {
        asset: [(one.label_class, one.provenance, one.model_ref) for one in world.tags_on(asset)]
        for asset in world.fixture.assets
    }
    assert {asset: sorted(tags) for asset, tags in frozen.items()} == {
        asset: sorted(tags) for asset, tags in expected.items()
    }
    pairs = [(asset, tag[0]) for asset, tags in frozen.items() for tag in tags]
    assert len(pairs) == len(set(pairs)) == 5
    assert world.fixture.releases.verify(release.id).ok

    table = tmp_path / "classification"
    world.fixture.releases.export(release.id, ClassificationExporter(), table, allow_lossy=True)
    with (table / "labels.csv").open(newline="") as handle:
        rows = [tuple(row) for row in csv.reader(handle)][1:]
    assert len(rows) == len(set(rows)) == 5
    assert Counter(row[-1] for row in rows) == Counter(tag for _, tag in pairs)

    tree = tmp_path / "classification_dir"
    world.fixture.releases.export(release.id, ClassificationDirExporter(), tree, allow_lossy=True)
    pictures = [path for path in tree.rglob("*") if path.is_file() and path.suffix == ".png"]
    assert len(pictures) == len({path.name for path in pictures}) == 4

    trainer = tmp_path / "ultralytics"
    world.fixture.releases.export(release.id, UltralyticsExporter(), trainer, allow_lossy=True)
    copies = Counter(
        path.parent.name for path in trainer.rglob("*.png") if path.parent.name in CLASSES
    )
    assert copies == Counter(tag for _, tag in pairs)
