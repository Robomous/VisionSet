"""Behavioral parity scenarios for pipeline specifications (#1754).

Checking a specification and proposing through one, on the stub text detector and the stub
segmenter, which run a detector-and-segmenter pipeline end to end. A pipeline id is derived
from connection ids, which differ per surface's workspace, so an outcome shows ``<pipeline>``
where the id equals the one derived from that workspace's own connections.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from tests.surfaces._scenario import Scenario
from tests.surfaces._surfaces import Outcome, ok, plain
from tests.surfaces._world import World

from visionset.inference import STUB_FAMILY, STUB_MODEL_ID, STUB_TEXT_FAMILY, STUB_TEXT_REVISION
from visionset.kernel.domain import (
    ConnectionSetupState,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelOrigin,
    PipelineSpec,
    Precision,
)
from visionset.kernel.services import BatchService, SchemaService, WorkspaceService

REST_AND_AGENTS = ("rest", "cli", "mcp")


def text_pair(world: World) -> None:
    """A stub text detector, a stub segmenter, and a pinned class written as a polygon."""
    assert world.project_id is not None and world.batch_id is not None
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with WorkspaceService.open(world.root) as workspace:
        SchemaService(workspace).create_version(
            world.project_id,
            [LabelClass(name="sign", geometries=(GeometryType.POLYGON,))],
            allow_destructive=True,
        )
        BatchService(workspace).repin(world.batch_id, allow_destructive=True)
        with workspace.unit_of_work() as uow:
            for key, name, revision, family in (
                ("connection", "words", STUB_TEXT_REVISION, STUB_TEXT_FAMILY),
                ("segmenter", "outlines", "stub", STUB_FAMILY),
            ):
                added = uow.inference_connections.add(
                    InferenceConnection(
                        name=name,
                        connection_type=ConnectionType.LOCAL,
                        model_id=STUB_MODEL_ID,
                        model_revision=revision,
                        device="cpu",
                        precision=Precision.FP32,
                        model_family=family,
                        setup_state=ConnectionSetupState.READY,
                        origin=ModelOrigin.CUSTOM,
                        created_at=now,
                        updated_at=now,
                    )
                )
                world.named[key] = added.id


def pipeline_document(world: World, kind: str) -> Any:
    """The specification a scenario sends, built from the world's own connection ids."""
    detector, segmenter = str(world.named["connection"]), str(world.named["segmenter"])
    first = {"id": "detector", "role": "detector", "connection_id": detector}
    second = {
        "id": "segmenter",
        "role": "segmenter",
        "connection_id": segmenter,
        "input": "detector",
    }
    if kind == "segment":
        return {"stages": [first, second]}
    if kind == "floors":
        return {
            "stages": [
                {**first, "parameters": {"minimum_confidence": 0.25}},
                {**second, "parameters": {"minimum_confidence": 0.0}},
            ]
        }
    if kind == "pinned":
        return {"stages": [first, {**second, "model_revision": "not-the-stub"}]}
    if kind == "cycle":
        return {"stages": [{**first, "input": "segmenter"}, second]}
    if kind == "alone":
        return {"stages": [first]}
    if kind == "secret":
        return {"stages": [{**first, "parameters": {"api_key": "abc"}}, second]}
    if kind == "list":
        return [first, second]
    if kind == "unparsable":
        return {"stages": [{**first, "role": "tracker"}, second]}
    raise AssertionError(kind)


def _validation(surface: Any, body: dict[str, Any], kind: str) -> Outcome:
    expected = PipelineSpec.read(pipeline_document(surface.world, kind)).pipeline_id
    found = plain(body)
    found["pipeline_id"] = (
        "<pipeline>" if found["pipeline_id"] == expected else found["pipeline_id"]
    )
    return ok(**surface._scrub(found))


class SdkVerbs:
    pass


class RestVerbs:
    def pipeline_validate(self: Any, *, pipeline: str = "segment") -> Outcome:
        response = self.client.post(
            "/inference/pipelines/validate",
            json={"pipeline": pipeline_document(self.world, pipeline)},
        )
        return self._fold(
            self._answer(response, 200), lambda body: _validation(self, body, pipeline)
        )


class CliVerbs:
    def pipeline_validate(self: Any, *, pipeline: str = "segment") -> Outcome:
        path = self.scratch / "pipeline.json"
        path.write_text(json.dumps(pipeline_document(self.world, pipeline)), encoding="utf-8")
        code, body = self._run("inference", "pipeline", "validate", str(path))
        return self._fold(code, body, lambda found: _validation(self, found, pipeline))


class McpVerbs:
    def pipeline_validate(self: Any, *, pipeline: str = "segment") -> Outcome:
        return self._fold(
            "validate_pipeline",
            lambda body: _validation(self, body, pipeline),
            pipeline=pipeline_document(self.world, pipeline),
        )


def _validate(name: str, kind: str, refusal: str | None = None) -> Scenario:
    return Scenario(
        name,
        "open",
        "pipeline_validate",
        {"pipeline": kind},
        REST_AND_AGENTS,
        refusal=refusal,
        prepare=text_pair,
    )


def _propose(name: str, arguments: dict[str, Any], refusal: str | None = None) -> Scenario:
    return Scenario(
        name,
        "open",
        "proposal_propose",
        arguments,
        REST_AND_AGENTS,
        refusal=refusal,
        prepare=text_pair,
    )


VALIDATE_SEGMENT = _validate("pipeline-validate-detector-and-segmenter", "segment")
PROPOSE_SPEC = _propose("pipeline-propose-written-out", {"pipeline": "segment"})
PROPOSE_SUGAR = _propose("pipeline-propose-built-in", {"second": "segmenter"})

SCENARIOS: tuple[Scenario, ...] = (
    VALIDATE_SEGMENT,
    _validate("pipeline-validate-unparsable", "unparsable", "INVALID_PIPELINE"),
    _validate("pipeline-validate-cycle", "cycle", "INVALID_PIPELINE"),
    _validate("pipeline-validate-secret-parameter", "secret", "INVALID_PIPELINE"),
    _validate("pipeline-validate-detector-alone", "alone", "PIPELINE_STAGE_UNSUPPORTED"),
    _validate("pipeline-validate-pinned-elsewhere", "pinned", "PIPELINE_REVISION_MISMATCH"),
    PROPOSE_SPEC,
    PROPOSE_SUGAR,
    _propose("pipeline-propose-stage-floors", {"pipeline": "floors"}),
    _propose(
        "pipeline-propose-beside-a-segmenter",
        {"pipeline": "segment", "second": "segmenter"},
        "INVALID_PIPELINE",
    ),
    _propose(
        "pipeline-propose-pinned-elsewhere", {"pipeline": "pinned"}, "PIPELINE_REVISION_MISMATCH"
    ),
    _propose(
        "pipeline-propose-unknown-connection",
        {"pipeline": "segment", "connection": "unknown"},
        "INFERENCE_CONNECTION_NOT_FOUND",
    ),
    _propose(
        "pipeline-propose-another-first-connection",
        {"pipeline": "segment", "connection": "segmenter"},
        "INVALID_PIPELINE",
    ),
    _validate("pipeline-validate-not-an-object", "list", "INVALID_PIPELINE"),
)
