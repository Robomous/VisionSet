"""Proposals prompted by a class's reviewed example regions (#1755)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image
from tests.kernel.test_example_bank import Rig, _box

from visionset.inference import (
    STUB_MODEL_ID,
    STUB_TEXT_REVISION,
    STUB_VISUAL_REVISION,
    propose_from_examples,
)
from visionset.inference.providers import ProviderPool
from visionset.inference.weights import fetch_weights
from visionset.kernel import LabelClassNotInSchema, UnsupportedPrompt
from visionset.kernel.domain import (
    AcceptIntent,
    Asset,
    AssetProgress,
    BboxGeometry,
    ConnectionType,
    ModelCapability,
    Task,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    InferenceConnectionService,
    JobService,
    ProposalService,
)


class Visual(Rig):
    """Three confirmed frames to bank examples from, and one target image in an open job."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        buffer = BytesIO()
        Image.new("RGB", (60, 48)).save(buffer, format="PNG")
        with self.workspace.unit_of_work() as uow:
            self.target = uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=self.workspace.blob_store.put(BytesIO(buffer.getvalue())),
                    uri="/tmp/target.png",
                    width=60,
                    height=48,
                )
            )
        batches = BatchService(self.workspace)
        batch = batches.create(self.project.id, "target", [self.target.id])
        batches.approve(batch.id)
        batches.start(batch.id)
        self.job_id = batches.jobs(batch.id)[0].id
        JobService(self.workspace).start(self.job_id)
        self.pool = ProviderPool()

    def connection(self, revision: str = STUB_VISUAL_REVISION):
        connection = InferenceConnectionService(self.workspace).create(
            f"stub-{revision}",
            connection_type=ConnectionType.LOCAL,
            model_id=STUB_MODEL_ID,
            model_revision=revision,
            device="cpu",
            precision="fp32",
        )
        fetch_weights(self.workspace, connection.id)
        return connection

    def propose(self, connection_id, label_classes=("sign",), job_id=None):
        return propose_from_examples(
            self.workspace,
            job_id=job_id or self.job_id,
            asset_id=self.target.id,
            connection_id=connection_id,
            label_classes=label_classes,
            pool=self.pool,
        )


def test_reviewed_examples_prompt_proposals_a_person_then_accepts(tmp_path: Path) -> None:
    rig = Visual(tmp_path)
    try:
        positive = rig.positive(0, geometry=_box(x=4.0, width=6.0))
        rig.service.add(rig.project.id, 1, "sign", positives=[positive])
        connection = rig.connection()

        proposed = rig.propose(connection.id)

        assert [(one.label_class, one.geometry) for one in proposed.proposals] == [
            ("sign", BboxGeometry(x=4.0, y=1.0, width=6.0, height=2.0))
        ]
        assert proposed.exemplars == (positive,)
        assert (proposed.origin.prompt, proposed.origin.task) == (
            ModelCapability.VISUAL_PROMPT,
            Task.DETECT,
        )
        assert not AnnotationService(rig.workspace).for_asset(rig.job_id, rig.target.id)

        ProposalService(rig.workspace).accept(
            rig.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.UNREVIEWED
        )
        (stored,) = AnnotationService(rig.workspace).for_asset(rig.job_id, rig.target.id)
        assert stored.provenance == "model"
        assert stored.inference is not None
        assert stored.inference.prompt is ModelCapability.VISUAL_PROMPT
        progress = JobService(rig.workspace).get(rig.job_id).progress[rig.target.id]
        assert progress is AssetProgress.PRE_LABELED
    finally:
        rig.workspace.close()


def test_a_model_that_takes_no_visual_prompt_is_refused_before_the_job_is_read(
    tmp_path: Path,
) -> None:
    rig = Visual(tmp_path)
    try:
        words = rig.connection(STUB_TEXT_REVISION)
        with pytest.raises(UnsupportedPrompt, match="visual_prompt"):
            rig.propose(words.id, job_id=uuid4())
    finally:
        rig.workspace.close()


def test_an_asset_is_never_prompted_with_its_own_examples(tmp_path: Path) -> None:
    rig = Visual(tmp_path)
    try:
        rig.service.add(rig.project.id, 1, "sign", positives=[rig.positive(0)])
        connection = rig.connection()
        own_job = BatchService(rig.workspace).jobs(rig.batch_id)[0].id
        with pytest.raises(UnsupportedPrompt, match="no reviewed example"):
            propose_from_examples(
                rig.workspace,
                job_id=own_job,
                asset_id=rig.assets[0].id,
                connection_id=connection.id,
                label_classes=("sign",),
                pool=rig.pool,
            )
    finally:
        rig.workspace.close()


def test_a_class_with_an_empty_bank_or_outside_the_schema_is_refused(tmp_path: Path) -> None:
    rig = Visual(tmp_path)
    try:
        connection = rig.connection()
        with pytest.raises(UnsupportedPrompt, match="no reviewed example"):
            rig.propose(connection.id, label_classes=("tree",))
        with pytest.raises(LabelClassNotInSchema):
            rig.propose(connection.id, label_classes=("giraffe",))
        with pytest.raises(UnsupportedPrompt, match="at least one class"):
            rig.propose(connection.id, label_classes=())
    finally:
        rig.workspace.close()
