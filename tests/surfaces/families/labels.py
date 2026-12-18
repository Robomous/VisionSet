"""Behavioral parity scenarios for the `annotations` operation family (#1627).

Listing, replacing and deleting stored labels, and asking a model for proposals and storing
the ones a person keeps. Every outcome names the labels it touched by the ids the world seeded
(``<ann-0>``) or by their first-seen number, and every write is read back from the kernel, so a
write that landed on the wrong label, or on none, changes the comparison.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import Outcome, Surface, ok, plain
from tests.surfaces._world import PRE_LABELED, World
from tests.surfaces.families.pipelines import pipeline_document

from visionset import wire
from visionset.inference import (
    STUB_MODEL_ID,
    STUB_MULTI_FAMILY,
    STUB_MULTI_REVISION,
    propose,
    propose_pose_pipeline,
)
from visionset.kernel.domain import (
    AcceptIntent,
    Annotation,
    AnnotationReplacement,
    AssetProgress,
    Attribute,
    BboxGeometry,
    ConnectionSetupState,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelOrigin,
    Precision,
    Proposal,
    ProposalOrigin,
    Task,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    JobService,
    ProposalService,
    SchemaService,
    WorkspaceService,
)

REST_AND_AGENTS = ("rest", "cli", "mcp")


def _box(x: float = 1.0, **fields: float) -> dict[str, Any]:
    return {"type": "bbox", "x": x, "y": 2.0, "width": 10.0, "height": 8.0, **fields}


def _edit(annotation: int | None = 0, **overrides: Any) -> dict[str, Any]:
    return {
        "annotation": annotation,
        "label_class": "sign",
        "geometry": _box(30.0),
        "attributes": {"occluded": True},
        "provenance": "human",
        **overrides,
    }


def _seeded(world: World) -> None:
    """Three labels: two on the first asset, one on the second; ``<ann-0>`` .. ``<ann-2>``."""
    assert world.job_id is not None
    drawn = [(0, 1.0), (0, 20.0), (1, 5.0)]
    with WorkspaceService.open(world.root) as workspace:
        written = AnnotationService(workspace).add(
            world.job_id,
            [
                Annotation(
                    asset_id=world.assets[asset],
                    label_class="sign",
                    schema_version=1,
                    geometry=BboxGeometry(x=x, y=2.0, width=10.0, height=8.0),
                    attributes={"occluded": False},
                    provenance="human",
                )
                for asset, x in drawn
            ],
        )
    world.named.update({f"ann-{i}": one.id for i, one in enumerate(written)})


def _known(world: World) -> None:
    """Name the labels a stage already carries: one per asset, in asset order."""
    assert world.job_id is not None
    with WorkspaceService.open(world.root) as workspace:
        found = [
            one
            for asset in world.assets
            for one in AnnotationService(workspace).for_asset(world.job_id, asset)
        ]
    world.named.update({f"ann-{i}": one.id for i, one in enumerate(found)})


def _seeded_then(mark: AssetProgress | None, *, finish: bool = False) -> Callable[[World], None]:
    def prepare(world: World) -> None:
        _seeded(world)
        assert world.job_id is not None
        with WorkspaceService.open(world.root) as workspace:
            jobs = JobService(workspace)
            if mark is not None:
                jobs.mark(world.job_id, world.assets[0], mark)
            if finish:
                jobs.mark(world.job_id, world.assets[2], AssetProgress.SKIPPED)
                jobs.complete(world.job_id)

    return prepare


def _connected(world: World) -> None:
    _detector(world, schema=False)


def _detector(world: World, *, seed: bool = False, schema: bool = True) -> None:
    """A stub multi-task detector connection, and a pinned schema it can write a box into.

    The standard schema's required attribute leaves a box nowhere to go, so a version whose
    attribute is optional is pinned instead; ``<connection>`` names the connection.
    """
    assert world.project_id is not None and world.batch_id is not None
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with WorkspaceService.open(world.root) as workspace:
        if schema:
            SchemaService(workspace).create_version(
                world.project_id,
                [
                    LabelClass(
                        name="sign",
                        geometries=(GeometryType.BBOX,),
                        attributes=(Attribute(name="occluded", kind="boolean"),),
                    )
                ],
            )
            BatchService(workspace).repin(world.batch_id)
        with workspace.unit_of_work() as uow:
            connection = uow.inference_connections.add(
                InferenceConnection(
                    name="multi",
                    connection_type=ConnectionType.LOCAL,
                    model_id=STUB_MODEL_ID,
                    model_revision=STUB_MULTI_REVISION,
                    device="cpu",
                    precision=Precision.FP32,
                    model_family=STUB_MULTI_FAMILY,
                    setup_state=ConnectionSetupState.READY,
                    origin=ModelOrigin.CUSTOM,
                    created_at=now,
                    updated_at=now,
                )
            )
    world.named["connection"] = connection.id
    if seed:
        _seeded(world)


def _detector_seeded(world: World) -> None:
    _detector(world, seed=True)


def _job(world: World, which: str) -> UUID:
    assert world.job_id is not None
    return uuid4() if which == "unknown" else world.job_id


def _asset_of(world: World, index: int | None) -> UUID:
    return uuid4() if index is None else world.assets[index]


def _ref(world: World, annotation: int | None) -> UUID:
    return uuid4() if annotation is None else world.named[f"ann-{annotation}"]


def _state(world: World) -> dict[str, Any]:
    """The job's labels and each asset's progress, read through the kernel for every surface."""
    assert world.job_id is not None
    with WorkspaceService.open(world.root) as workspace:
        labels = [
            plain(wire.annotation(one))
            for asset in world.assets
            for one in AnnotationService(workspace).for_asset(world.job_id, asset)
        ]
        progress = JobService(workspace).get(world.job_id).progress
    return {
        "annotations": labels,
        "progress": [str(progress[asset]) for asset in world.assets],
    }


def _stored(surface: Surface, act: Callable[[], Outcome]) -> Outcome:
    """The surface's answer plus the state it left; a refusal must have left none behind."""
    before = _state(surface.world)
    outcome = act()
    after = _state(surface.world)
    if "refused" in outcome:
        assert after == before, f"{surface.name} changed state while refusing"
        return outcome
    return ok(**outcome["ok"], stored=surface._scrub(after))


def _deleting(surface: Surface, act: Callable[[], Outcome]) -> Outcome:
    """`_stored` for a delete.

    REST answers 204 and the others a count, so the count is checked against what the readback
    lost and dropped from the outcome: the readback is what every surface is compared on.
    """
    before = len(_state(surface.world)["annotations"])

    def counted() -> Outcome:
        outcome = act()
        if "ok" in outcome and "deleted" in outcome["ok"]:
            removed = outcome["ok"].pop("deleted")
            assert removed == before - len(_state(surface.world)["annotations"])
        return outcome

    return _stored(surface, counted)


def _items(surface: Surface, documents: list[dict[str, Any]]) -> Outcome:
    # MCP writes also answer `job_started` (they start a pending job); only the labels are shared.
    return ok(annotations=surface._scrub(plain(documents)))


def _replacement(world: World, edit: dict[str, Any]) -> AnnotationReplacement:
    return AnnotationReplacement(**_document(world, edit))


def _document(world: World, edit: dict[str, Any]) -> dict[str, Any]:
    fields = {k: v for k, v in edit.items() if k != "annotation"}
    return {"id": str(_ref(world, edit["annotation"])), **fields}


def _wire_edits(world: World, edits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_document(world, edit) for edit in edits]


def _proposed(world: World, then: str | None, second: str | None) -> dict[str, Any]:
    """A proposal document for the first asset, then what happens to the world before accepting."""
    assert world.job_id is not None
    connection = world.named["connection"]
    with WorkspaceService.open(world.root) as workspace:
        found = (
            propose(
                workspace,
                job_id=world.job_id,
                asset_id=world.assets[0],
                connection_id=connection,
                task=Task.DETECT,
            )
            if second is None
            else propose_pose_pipeline(
                workspace,
                job_id=world.job_id,
                asset_id=world.assets[0],
                detector_connection_id=connection,
                pose_connection_id=world.named[second],
                task=None,
            )
        )
        document: dict[str, Any] = plain(wire.proposal_set(found))
        if then == "revise":
            with workspace.unit_of_work() as uow:
                stored = uow.inference_connections.get(connection)
                assert stored is not None
                uow.inference_connections.update(stored.model_copy(update={"model_revision": "x"}))
        if then == "finish":
            for asset in world.assets[1:]:
                JobService(workspace).mark(world.job_id, asset, AssetProgress.SKIPPED)
            JobService(workspace).mark(world.job_id, world.assets[0], AssetProgress.SKIPPED)
            JobService(workspace).complete(world.job_id)
        if then in ("stored", "deleted"):
            kept = _accepted(workspace, world, document, AcceptIntent.UNREVIEWED)
            if then == "deleted":
                AnnotationService(workspace).delete(world.job_id, [one.id for one in kept])
    if then == "tamper":
        document["proposals"][0]["geometry"]["x"] += 1.0
    return document


def _accepted(workspace: Any, world: World, document: dict[str, Any], intent: AcceptIntent) -> Any:
    assert world.job_id is not None
    return (
        ProposalService(workspace)
        .accept(
            world.job_id,
            ProposalOrigin.read(document["origin"]),
            [Proposal.model_validate(one) for one in document["proposals"]],
            intent=intent,
        )
        .written
    )


def _acceptance(surface: Surface, body: dict[str, Any]) -> Outcome:
    return ok(
        written=surface._scrub(plain(body["written"])),
        already_accepted=body["already_accepted"],
    )


def _intent(value: str) -> AcceptIntent:
    return AcceptIntent(value)


def _connection_of(world: World, connection: str) -> str:
    """A fresh id for ``unknown``, a connection the world named, else the world's first."""
    if connection == "unknown":
        return str(uuid4())
    return str(world.named.get(connection, world.named["connection"]))


def _second_role(second: str) -> str:
    """The option naming a world's second connection: ``segmenter`` by that name, else ``pose``."""
    return "segmenter" if second == "segmenter" else "pose"


def _proposal_set(surface: Surface, body: dict[str, Any]) -> Outcome:
    return ok(**surface._scrub(plain(body)))


class SdkVerbs:
    def annotation_list(self: Any, *, asset: int | None, job: str = "known") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = AnnotationService(ws).for_asset(
                _job(self.world, job), _asset_of(self.world, asset)
            )
            return _items(self, [wire.annotation(one) for one in found])

        return self._try(act)

    def annotation_update(self: Any, *, edits: list[dict[str, Any]], job: str = "known") -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            written = AnnotationService(ws).update(
                _job(self.world, job), [_replacement(self.world, edit) for edit in edits]
            )
            return _items(self, [wire.annotation(one) for one in written])

        return _stored(self, lambda: self._try(act))

    def annotation_delete(
        self: Any, *, annotations: list[int | None], job: str = "known"
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            removed = AnnotationService(ws).delete(
                _job(self.world, job), [_ref(self.world, one) for one in annotations]
            )
            return ok(deleted=removed)

        return _deleting(self, lambda: self._try(act))

    def proposal_accept(
        self: Any,
        *,
        intent: str = "unreviewed",
        then: str | None = None,
        second: str | None = None,
    ) -> Outcome:
        document = _proposed(self.world, then, second)

        def act(ws: WorkspaceService) -> Outcome:
            accepted = ProposalService(ws).accept(
                self.world.job_id,
                ProposalOrigin.read(document["origin"]),
                [Proposal.model_validate(one) for one in document["proposals"]],
                intent=_intent(intent),
            )
            return _acceptance(self, plain(wire.proposal_acceptance(accepted)))

        return _stored(self, lambda: self._try(act))


class RestVerbs:
    def annotation_list(self: Any, *, asset: int | None, job: str = "known") -> Outcome:
        response = self.client.get(
            f"/jobs/{_job(self.world, job)}/assets/{_asset_of(self.world, asset)}/annotations"
        )
        return self._fold(self._answer(response, 200), lambda body: _items(self, body["items"]))

    def annotation_update(self: Any, *, edits: list[dict[str, Any]], job: str = "known") -> Outcome:
        def act() -> Outcome:
            response = self.client.patch(
                f"/jobs/{_job(self.world, job)}/annotations",
                json=_wire_edits(self.world, edits),
            )
            return self._fold(self._answer(response, 200), lambda body: _items(self, body["items"]))

        return _stored(self, act)

    def annotation_delete(
        self: Any, *, annotations: list[int | None], job: str = "known"
    ) -> Outcome:
        def act() -> Outcome:
            response = self.client.delete(
                f"/jobs/{_job(self.world, job)}/annotations",
                params=[("id", str(_ref(self.world, one))) for one in annotations],
            )
            return self._fold(self._answer(response, 204), lambda _: ok())

        return _deleting(self, act)

    def proposal_propose(
        self: Any,
        *,
        asset: int | None = 0,
        connection: str = "multi",
        task: str | None = None,
        minimum_confidence: float | None = None,
        second: str | None = None,
        pipeline: str | None = None,
    ) -> Outcome:
        body: dict[str, Any] = {"connection_id": _connection_of(self.world, connection)}
        if task is not None:
            body["task"] = task
        if minimum_confidence is not None:
            body["minimum_confidence"] = minimum_confidence
        if second is not None:
            body[f"{_second_role(second)}_connection_id"] = str(self.world.named[second])
        if pipeline is not None:
            body["pipeline"] = pipeline_document(self.world, pipeline)
        response = self.client.post(
            f"/jobs/{self.world.job_id}/assets/{_asset_of(self.world, asset)}/proposals",
            json=body,
        )
        return self._fold(self._answer(response, 200), lambda found: _proposal_set(self, found))

    def proposal_accept(
        self: Any,
        *,
        intent: str = "unreviewed",
        then: str | None = None,
        second: str | None = None,
    ) -> Outcome:
        document = _proposed(self.world, then, second)

        def act() -> Outcome:
            response = self.client.post(
                f"/jobs/{self.world.job_id}/assets/{self.world.assets[0]}/proposals/accept",
                json={
                    "origin": document["origin"],
                    "proposals": document["proposals"],
                    "intent": intent,
                },
            )
            return self._fold(self._answer(response, 200), lambda body: _acceptance(self, body))

        return _stored(self, act)


class CliVerbs:
    def annotation_list(self: Any, *, asset: int | None, job: str = "known") -> Outcome:
        code, body = self._run(
            "annotation", "list", str(_job(self.world, job)), str(_asset_of(self.world, asset))
        )
        return self._fold(code, body, lambda found: _items(self, found["items"]))

    def annotation_update(self: Any, *, edits: list[dict[str, Any]], job: str = "known") -> Outcome:
        def act() -> Outcome:
            payload = self.scratch / "edits.json"
            payload.write_text(json.dumps(_wire_edits(self.world, edits)), encoding="utf-8")
            code, body = self._run("annotation", "update", str(_job(self.world, job)), str(payload))
            return self._fold(code, body, lambda found: _items(self, found["items"]))

        return _stored(self, act)

    def annotation_delete(
        self: Any, *, annotations: list[int | None], job: str = "known"
    ) -> Outcome:
        def act() -> Outcome:
            code, body = self._run(
                "annotation",
                "delete",
                str(_job(self.world, job)),
                *[str(_ref(self.world, one)) for one in annotations],
            )
            return self._fold(code, body, lambda found: ok(deleted=found["deleted"]))

        return _deleting(self, act)

    def proposal_propose(
        self: Any,
        *,
        asset: int | None = 0,
        connection: str = "multi",
        task: str | None = None,
        minimum_confidence: float | None = None,
        second: str | None = None,
        pipeline: str | None = None,
    ) -> Outcome:
        named = _connection_of(self.world, connection)
        if pipeline is not None:
            path = self.scratch / "pipeline.json"
            path.write_text(json.dumps(pipeline_document(self.world, pipeline)), encoding="utf-8")
        flags = [
            *(["--task", task] if task is not None else []),
            *(
                ["--minimum-confidence", str(minimum_confidence)]
                if minimum_confidence is not None
                else []
            ),
            *(
                [f"--{_second_role(second)}", str(self.world.named[second])]
                if second is not None
                else []
            ),
            *(["--pipeline", str(self.scratch / "pipeline.json")] if pipeline is not None else []),
        ]
        code, body = self._run(
            "inference",
            "propose",
            str(self.world.job_id),
            str(_asset_of(self.world, asset)),
            named,
            *flags,
        )
        return self._fold(code, body, lambda found: _proposal_set(self, found))

    def proposal_accept(
        self: Any,
        *,
        intent: str = "unreviewed",
        then: str | None = None,
        second: str | None = None,
    ) -> Outcome:
        document = _proposed(self.world, then, second)

        def act() -> Outcome:
            path = self.scratch / "proposed.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            code, body = self._run(
                "inference", "accept", str(path), *(["--reviewed"] if intent == "reviewed" else [])
            )
            return self._fold(code, body, lambda found: _acceptance(self, found))

        return _stored(self, act)


class McpVerbs:
    def annotation_list(self: Any, *, asset: int | None, job: str = "known") -> Outcome:
        return self._fold(
            "list_asset_annotations",
            lambda body: _items(self, body["items"]),
            job_id=str(_job(self.world, job)),
            asset_id=str(_asset_of(self.world, asset)),
        )

    def annotation_update(self: Any, *, edits: list[dict[str, Any]], job: str = "known") -> Outcome:
        return _stored(
            self,
            lambda: self._fold(
                "update_annotations",
                lambda body: _items(self, body["items"]),
                job_id=str(_job(self.world, job)),
                annotations=_wire_edits(self.world, edits),
            ),
        )

    def annotation_delete(
        self: Any, *, annotations: list[int | None], job: str = "known"
    ) -> Outcome:
        return _deleting(
            self,
            lambda: self._fold(
                "delete_annotations",
                lambda body: ok(deleted=body["deleted"]),
                job_id=str(_job(self.world, job)),
                annotation_ids=[str(_ref(self.world, one)) for one in annotations],
            ),
        )

    def proposal_propose(
        self: Any,
        *,
        asset: int | None = 0,
        connection: str = "multi",
        task: str | None = None,
        minimum_confidence: float | None = None,
        second: str | None = None,
        pipeline: str | None = None,
    ) -> Outcome:
        named = _connection_of(self.world, connection)
        arguments: dict[str, Any] = {
            "job_id": str(self.world.job_id),
            "asset_id": str(_asset_of(self.world, asset)),
            "connection": named,
        }
        if task is not None:
            arguments["task"] = task
        if minimum_confidence is not None:
            arguments["minimum_confidence"] = minimum_confidence
        if second is not None:
            arguments[_second_role(second)] = str(self.world.named[second])
        if pipeline is not None:
            arguments["pipeline"] = pipeline_document(self.world, pipeline)
        return self._fold(
            "propose_annotations", lambda found: _proposal_set(self, found), **arguments
        )

    def proposal_accept(
        self: Any,
        *,
        intent: str = "unreviewed",
        then: str | None = None,
        second: str | None = None,
    ) -> Outcome:
        document = _proposed(self.world, then, second)
        return _stored(
            self,
            lambda: self._fold(
                "accept_proposals",
                lambda body: _acceptance(self, body),
                job_id=str(self.world.job_id),
                origin=document["origin"],
                proposals=document["proposals"],
                intent=intent,
            ),
        )


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        "label-list-two-on-an-asset", "open", "annotation_list", {"asset": 0}, ALL, prepare=_seeded
    ),
    Scenario(
        "label-list-other-asset", "open", "annotation_list", {"asset": 1}, ALL, prepare=_seeded
    ),
    Scenario(
        "label-list-unlabeled-asset", "open", "annotation_list", {"asset": 2}, ALL, prepare=_seeded
    ),
    Scenario(
        "label-list-after-promotion",
        "promoted",
        "annotation_list",
        {"asset": 0},
        ALL,
        prepare=_known,
    ),
    Scenario("label-list-model-labels", PRE_LABELED, "annotation_list", {"asset": 0}, ALL),
    Scenario(
        "label-list-unknown-job",
        "open",
        "annotation_list",
        {"asset": 0, "job": "unknown"},
        ALL,
        refusal="JOB_NOT_FOUND",
    ),
    Scenario(
        "label-list-unknown-asset",
        "open",
        "annotation_list",
        {"asset": None},
        ALL,
        refusal="ASSET_NOT_IN_JOB",
    ),
    Scenario(
        "label-update-geometry",
        "open",
        "annotation_update",
        {"edits": [_edit(0)]},
        ALL,
        prepare=_seeded,
        expected={"annotations.0.geometry.x": 30.0, "annotations.0.attributes.occluded": True},
    ),
    Scenario(
        "label-update-second-of-two",
        "open",
        "annotation_update",
        {"edits": [_edit(1)]},
        ALL,
        prepare=_seeded,
    ),
    Scenario(
        "label-update-two-assets",
        "open",
        "annotation_update",
        {"edits": [_edit(2), _edit(0)]},
        ALL,
        prepare=_seeded,
    ),
    Scenario(
        "label-update-unknown-annotation",
        "open",
        "annotation_update",
        {"edits": [_edit(None)]},
        ALL,
        prepare=_seeded,
        refusal="ANNOTATION_NOT_FOUND",
    ),
    Scenario(
        "label-update-unknown-class",
        "open",
        "annotation_update",
        {"edits": [_edit(0, label_class="boat")]},
        ALL,
        prepare=_seeded,
        refusal="LABEL_CLASS_NOT_IN_SCHEMA",
    ),
    Scenario(
        "label-update-wrong-geometry",
        "open",
        "annotation_update",
        {
            "edits": [
                _edit(
                    0, geometry={"type": "polygon", "points": [[1.0, 1.0], [9.0, 1.0], [5.0, 8.0]]}
                )
            ]
        },
        ALL,
        prepare=_seeded,
        refusal="DISALLOWED_GEOMETRY",
    ),
    Scenario(
        "label-update-missing-attribute",
        "open",
        "annotation_update",
        {"edits": [_edit(0, attributes={})]},
        ALL,
        prepare=_seeded,
        refusal="MISSING_REQUIRED_ATTRIBUTE",
    ),
    Scenario(
        "label-update-one-bad-refuses-all",
        "open",
        "annotation_update",
        {"edits": [_edit(0), _edit(1, label_class="boat")]},
        ALL,
        prepare=_seeded,
        refusal="LABEL_CLASS_NOT_IN_SCHEMA",
    ),
    Scenario(
        "label-update-cannot-change-provenance",
        "open",
        "annotation_update",
        {"edits": [_edit(0, provenance="model", model_ref="detector@1")]},
        ALL,
        prepare=_seeded,
        refusal="INVALID_ANNOTATION",
    ),
    Scenario(
        "label-update-unknown-job",
        "open",
        "annotation_update",
        {"edits": [_edit(0)], "job": "unknown"},
        ALL,
        prepare=_seeded,
        refusal="JOB_NOT_FOUND",
    ),
    Scenario(
        "label-update-after-promotion",
        "promoted",
        "annotation_update",
        {"edits": [_edit(0)]},
        ALL,
        prepare=_known,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "label-update-submitted-asset",
        "open",
        "annotation_update",
        {"edits": [_edit(0)]},
        ALL,
        prepare=_seeded_then(AssetProgress.REVIEW_PENDING),
        refusal="ASSET_NOT_WRITABLE",
    ),
    Scenario(
        "label-update-finished-job",
        "open",
        "annotation_update",
        {"edits": [_edit(0)]},
        ALL,
        prepare=_seeded_then(None, finish=True),
        refusal="JOB_FINISHED",
    ),
    Scenario(
        "label-delete-one",
        "open",
        "annotation_delete",
        {"annotations": [1]},
        ALL,
        prepare=_seeded,
        expected={"stored.progress": ["annotated", "annotated", "unannotated"]},
    ),
    Scenario(
        "label-delete-last-on-asset",
        "open",
        "annotation_delete",
        {"annotations": [2]},
        ALL,
        prepare=_seeded,
    ),
    Scenario(
        "label-delete-several",
        "open",
        "annotation_delete",
        {"annotations": [0, 2]},
        ALL,
        prepare=_seeded,
        expected={"stored.progress": ["annotated", "unannotated", "unannotated"]},
    ),
    Scenario(
        "label-delete-repeated-id-counts-once",
        "open",
        "annotation_delete",
        {"annotations": [1, 1]},
        ALL,
        prepare=_seeded,
    ),
    Scenario(
        "label-delete-unknown-annotation",
        "open",
        "annotation_delete",
        {"annotations": [None]},
        ALL,
        prepare=_seeded,
        refusal="ANNOTATION_NOT_FOUND",
    ),
    Scenario(
        "label-delete-one-unknown-refuses-all",
        "open",
        "annotation_delete",
        {"annotations": [0, None]},
        ALL,
        prepare=_seeded,
        refusal="ANNOTATION_NOT_FOUND",
    ),
    Scenario(
        "label-delete-unknown-job",
        "open",
        "annotation_delete",
        {"annotations": [0], "job": "unknown"},
        ALL,
        prepare=_seeded,
        refusal="JOB_NOT_FOUND",
    ),
    Scenario(
        "label-delete-after-promotion",
        "promoted",
        "annotation_delete",
        {"annotations": [0]},
        ALL,
        prepare=_known,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "label-delete-submitted-asset",
        "open",
        "annotation_delete",
        {"annotations": [0]},
        ALL,
        prepare=_seeded_then(AssetProgress.REVIEW_PENDING),
        refusal="ASSET_NOT_WRITABLE",
    ),
    Scenario(
        "label-delete-finished-job",
        "open",
        "annotation_delete",
        {"annotations": [0]},
        ALL,
        prepare=_seeded_then(None, finish=True),
        refusal="JOB_FINISHED",
    ),
    Scenario(
        "proposal-propose-detect",
        "open",
        "proposal_propose",
        {},
        REST_AND_AGENTS,
        prepare=_detector,
    ),
    Scenario(
        "proposal-propose-second-asset",
        "open",
        "proposal_propose",
        {"asset": 1},
        REST_AND_AGENTS,
        prepare=_detector,
    ),
    Scenario(
        "proposal-propose-above-every-score",
        "open",
        "proposal_propose",
        {"minimum_confidence": 0.999},
        REST_AND_AGENTS,
        prepare=_detector,
    ),
    Scenario(
        "proposal-propose-unsupported-task",
        "open",
        "proposal_propose",
        {"task": "pose"},
        REST_AND_AGENTS,
        prepare=_detector,
        refusal="UNSUPPORTED_TASK",
    ),
    Scenario(
        "proposal-propose-unknown-connection",
        "open",
        "proposal_propose",
        {"connection": "unknown"},
        REST_AND_AGENTS,
        prepare=_detector,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
    ),
    Scenario(
        "proposal-propose-unknown-asset",
        "open",
        "proposal_propose",
        {"asset": None},
        REST_AND_AGENTS,
        prepare=_detector,
        refusal="ASSET_NOT_IN_JOB",
    ),
    Scenario(
        "proposal-propose-schema-with-no-box",
        "open",
        "proposal_propose",
        {},
        REST_AND_AGENTS,
        prepare=_connected,
        refusal="SCHEMA_HAS_NO_DETECTABLE_CLASS",
    ),
    Scenario(
        "proposal-propose-after-promotion",
        "promoted",
        "proposal_propose",
        {},
        REST_AND_AGENTS,
        prepare=_connected,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "proposal-accept-unreviewed",
        "open",
        "proposal_accept",
        {},
        ALL,
        prepare=_detector,
        expected={
            "already_accepted": 0,
            "written.0.provenance": "model",
            "written.0.label_class": "sign",
        },
    ),
    Scenario(
        "proposal-accept-reviewed",
        "open",
        "proposal_accept",
        {"intent": "reviewed"},
        ALL,
        prepare=_detector,
    ),
    Scenario(
        "proposal-accept-reviewed-on-touched-asset",
        "open",
        "proposal_accept",
        {"intent": "reviewed"},
        ALL,
        prepare=_detector_seeded,
    ),
    Scenario(
        "proposal-accept-unreviewed-on-touched-asset",
        "open",
        "proposal_accept",
        {},
        ALL,
        prepare=_detector_seeded,
        refusal="ASSET_NOT_WRITABLE",
    ),
    Scenario(
        "proposal-accept-already-stored",
        "open",
        "proposal_accept",
        {"then": "stored"},
        ALL,
        prepare=_detector,
    ),
    Scenario(
        "proposal-accept-deleted-is-written-again",
        "open",
        "proposal_accept",
        {"then": "deleted"},
        ALL,
        prepare=_detector,
    ),
    Scenario(
        "proposal-accept-edited",
        "open",
        "proposal_accept",
        {"then": "tamper"},
        ALL,
        prepare=_detector,
        refusal="PROPOSAL_MISMATCH",
    ),
    Scenario(
        "proposal-accept-stale",
        "open",
        "proposal_accept",
        {"then": "revise"},
        ALL,
        prepare=_detector,
        refusal="PROPOSAL_STALE",
    ),
    Scenario(
        "proposal-accept-finished-job",
        "open",
        "proposal_accept",
        {"then": "finish"},
        ALL,
        prepare=_detector,
        refusal="JOB_FINISHED",
    ),
)
