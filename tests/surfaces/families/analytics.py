"""Behavioral parity scenarios for dataset analytics (#1849): the catalogue, queries, drill-down.

Each surface runs on its own workspace, so what differs by construction is scrubbed: ids are
named, a dataset's evidence revision (a digest over per-workspace ids) becomes `<revision>`, and a
token or cursor is compared by what it decodes to. `tests/surfaces/test_analytics_parity.py`
runs every surface on one workspace and compares the raw documents, revisions and tokens included.

Cursors and tokens are minted through the surface under test, then changed or replayed. A value
the domain refuses is one code everywhere; REST lists the failing fields and the other surfaces
print a sentence, so only the code is compared.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any, Final
from uuid import UUID, uuid4

from pydantic import ValidationError
from tests.cli._flow import run as cli_run
from tests.fixtures.media import write_image
from tests.mcp._flow import call as mcp_call
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces._surfaces import PROJECT, Outcome, _envelope, ok, plain, refused
from tests.surfaces._world import TAG, World

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    ANALYTICS_MAX_FILTER_CLASSES,
    ANALYTICS_MAX_TOKEN_LENGTH,
    AnalyticsComparisonQuery,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Annotation,
    BboxGeometry,
    ClassificationGeometry,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingSubject,
    EmbeddingVector,
    LabelClass,
    PolygonGeometry,
    SelectionPayload,
    SplitRecipe,
    asset_embedding_key,
    decode_token,
    encode_token,
    selection_token,
)
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.services import (
    AnalyticsService,
    AnnotationService,
    BatchService,
    DatasetService,
    EmbeddingService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    WorkspaceService,
)
from visionset.wire import analytics as wire_analytics

OTHER: Final = "other-signs"
_DIGEST = re.compile(r"[0-9a-f]{64}")
_LANE = LabelClass.model_validate({"name": "lane", "geometries": ["polygon"]})
_SIGN = LabelClass.model_validate({"name": "sign", "geometries": ["bbox"]})


def _polygon(asset_id: Any, label_class: str = "lane") -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=PolygonGeometry(points=[(1.0, 1.0), (9.0, 1.0), (5.0, 8.0)]),
        provenance="human",
    )


def _box(asset_id: Any) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class="sign",
        schema_version=1,
        geometry=BboxGeometry(x=1.0, y=2.0, width=10.0, height=8.0),
        provenance="human",
    )


def relabel(world: World) -> None:
    """Move the trunk's evidence: one more `lane` label on the first member."""
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        uow.annotations.add(_polygon(world.assets[0]))


def seeded(world: World) -> None:
    """A release of the three `sign` boxes split all-train, then two `lane` polygons on the trunk.

    The trunk then has two classes and two geometry kinds; the release has one class and folds.
    """
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        release = ReleaseService(workspace).publish(
            world.dataset_id, TAG, split=SplitRecipe(train=1.0, val=0.0, test=0.0)
        )
        world.release_id = release.id
        with workspace.unit_of_work() as uow:
            for asset_id in world.assets[:2]:
                uow.annotations.add(_polygon(asset_id))


def composed(world: World) -> None:
    """`seeded`, then the trunk mixed: sizes 32x24, 64x48 and unknown, a tag, an unlabelled asset.

    The first asset carries a sign, a lane and a whole-image `scene` tag; the second a sign and a
    lane at 64x48; the third, whose size is no longer recorded, nothing. The release is untouched.
    """
    seeded(world)
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        for asset_id, size in zip(world.assets[1:], ((64, 48), (None, None)), strict=True):
            asset = uow.assets.get(asset_id)
            assert asset is not None
            uow.assets.update(asset.model_copy(update={"width": size[0], "height": size[1]}))
        for annotation in uow.annotations.list(world.assets[2]):
            uow.annotations.delete(annotation.id)
        uow.annotations.add(
            Annotation(
                asset_id=world.assets[0],
                label_class="scene",
                schema_version=1,
                geometry=ClassificationGeometry(),
                provenance="human",
            )
        )


class _Chosen:
    """Answers each asset key its chosen vector."""

    def __init__(self, by_key: dict[str, list[float]]) -> None:
        self.by_key = by_key

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for key in request.expected_keys():
            yield EmbeddingResult(key, EmbeddingVector.of(self.by_key[key]))


def seeded_with_vectors(world: World) -> None:
    """`seeded`, but the release is cut train and test, and each asset holds a vector under the
    curated model: one asset in each fold near-duplicates, the third apart from both."""
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        releases = ReleaseService(workspace)
        release = releases.publish(
            world.dataset_id, TAG, split=SplitRecipe(train=0.5, val=0.0, test=0.5)
        )
        world.release_id = release.id
        cut = releases.assignment(release.id)
        assert cut.train and cut.test, cut
        near, near_too = cut.train[0], cut.test[0]
        with workspace.unit_of_work() as uow:
            for asset_id in world.assets[:2]:
                uow.annotations.add(_polygon(asset_id))
            hashes = {asset_id: uow.assets.get(asset_id).content_hash for asset_id in world.assets}
        model = workspace_embedder(workspace).model
        chosen = {near: [1.0, 0.0, 0.0, 0.0], near_too: [0.99, 0.05, 0.0, 0.0]}
        by_key = {
            asset_embedding_key(hashes[asset_id], model): chosen.get(asset_id, [0.0, 1.0, 0.0, 0.0])
            for asset_id in world.assets
        }
        EmbeddingService(workspace).embed(
            world.project_id,
            [EmbeddingSubject.of_asset(asset_id) for asset_id in world.assets],
            model,
            _Chosen(by_key),
        )


#: Fixed ids, so every surface's workspace names the review labels alike.
REVIEW_IDS: Final = {
    "low": UUID(int=1),
    "lane-model": UUID(int=2),
    "unscored": UUID(int=3),
    "imported": UUID(int=4),
}


def _stored(name: str, asset_id: Any, label_class: str, provenance: str, score: Any) -> Annotation:
    geometry: Any = (
        PolygonGeometry(points=[(30.0, 30.0), (40.0, 30.0), (35.0, 38.0)])
        if label_class == "lane"
        else BboxGeometry(x=30.0, y=30.0, width=10.0, height=8.0)
    )
    return Annotation(
        id=REVIEW_IDS[name],
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=geometry,
        provenance=provenance,
        model_ref="detector@1" if provenance == "model" else None,
        confidence=score,
    )


def store_review_labels(world: World) -> None:
    """Four labels no job holds, so a model's are unreviewed and the import's is verified.

    Asset 0: a `sign` the model scored 0.3. Asset 1: a `lane` it scored 0.8. Asset 2: a `sign`
    it wrote with no score, and an imported `sign` on the same box (a duplicate pair).
    """
    a0, a1, a2 = world.assets
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        uow.annotations.add(_stored("low", a0, "sign", "model", 0.3))
        uow.annotations.add(_stored("lane-model", a1, "lane", "model", 0.8))
        uow.annotations.add(_stored("unscored", a2, "sign", "model", None))
        uow.annotations.add(_stored("imported", a2, "sign", "import", None))
    world.named.update({f"label-{k}": v for k, v in REVIEW_IDS.items()})


def reviewed(world: World) -> None:
    """`seeded`, then `store_review_labels`. The trunk holds 9 labels: 6 verified, 3 not."""
    seeded(world)
    store_review_labels(world)


def seeded_with_another_dataset(world: World) -> None:
    """`seeded`, and a second project whose promoted trunk has a `lane` and a `sign`."""
    seeded(world)
    incoming = world.root.parent / "other-incoming"
    incoming.mkdir()
    write_image(incoming / "other.png", seed=42)
    with WorkspaceService.open(world.root) as workspace:
        project = ProjectService(workspace).create(OTHER)
        SchemaService(workspace).create_version(project.id, [_SIGN, _LANE])
        source = SourceService(workspace).register_images(project.id, incoming)
        run = IngestService(workspace).ingest(source.id, batch_name="other")
        assert run.batch_id is not None
        batches = BatchService(workspace)
        (asset,) = [one.id for one in batches.assets(run.batch_id)]
        batches.approve(run.batch_id)
        (job,) = batches.jobs(run.batch_id)
        batches.start(run.batch_id)
        jobs = JobService(workspace)
        jobs.start(job.id)
        AnnotationService(workspace).add(job.id, [_box(asset), _polygon(asset)])
        jobs.complete(job.id)
        batches.complete(run.batch_id)
        DatasetService(workspace).promote(run.batch_id)
        world.named["other"] = ProjectService(workspace).get_dataset(project.id).id
        world.named["other-project"] = project.id
        world.named["other-asset"] = asset


def _revision(kind: str, value: str) -> str:
    value, plus, vectors = value.partition("+")
    if plus:
        assert _DIGEST.fullmatch(vectors), vectors
    if kind == "dataset":
        assert _DIGEST.fullmatch(value), value
        value = "<revision>"
    return f"{value}+<vectors>" if plus else value


def _decoded(surface: Any, token: str | None) -> Any:
    if token is None:
        return None
    document = decode_token(token)
    assert isinstance(document, dict), token
    if "overlap" in document:
        for part in ("side", "other"):
            side = document[part]
            side["revision"] = _revision(side["kind"], side["revision"])
            if "within" in side:
                side["within"] = _decoded(surface, side["within"])
        return surface._scrub(document)
    if "within" in document:
        document["within"] = _decoded(surface, document["within"])
    if "kind" in document:
        document["revision"] = _revision(document["kind"], document["revision"])
        if "vectors" in document:
            # The vectors digest names each asset by its per-workspace id.
            assert _DIGEST.fullmatch(document["vectors"]), document
            document["vectors"] = "<vectors>"
        if "measured" in document:
            # So does the image-measurement digest.
            assert _DIGEST.fullmatch(document["measured"]), document
            document["measured"] = "<measured>"
    else:
        # A cursor's `params` digests its scope's id as well as its knobs.
        document.update(revision="<revision>", params="<params>")
    return surface._scrub(document)


def _result(surface: Any, body: dict[str, Any]) -> Outcome:
    scope = dict(body["scope"])
    scope.pop("computed_at")
    scope["evidence_revision"] = _revision(scope["kind"], scope["evidence_revision"])
    return ok(
        **surface._scrub(
            {
                **body,
                "scope": scope,
                "buckets": [
                    {**one, "selection": {**one["selection"], "token": None}}
                    for one in body["buckets"]
                ],
                "selection": None,
                "next_cursor": None,
            }
        ),
        rows=[[one["key"], one["value"], one["assets"]] for one in body["buckets"]],
        tokens=[_decoded(surface, one["selection"]["token"]) for one in body["buckets"]],
        everything=None
        if body["selection"] is None
        else {
            "assets": body["selection"]["assets"],
            "token": _decoded(surface, body["selection"]["token"]),
        },
        cursor=_decoded(surface, body["next_cursor"]),
    )


def _comparison(surface: Any, body: dict[str, Any]) -> Outcome:
    return ok(
        schema_version=body["schema_version"],
        metric=body["metric"],
        compatible=body["compatible"],
        incompatibilities=body["incompatibilities"],
        deltas=[
            [one["key"], one["facet"], one["baseline"], one["proposed"], one["delta"]]
            for one in body["deltas"]
        ],
        overlap={
            name: {"assets": ref["assets"], "token": _decoded(surface, ref["token"])}
            for name, ref in body["overlap"].items()
        },
        baseline=_result(surface, body["baseline"])["ok"],
        proposed=_result(surface, body["proposed"])["ok"],
    )


def _validation(outcome: Outcome) -> Outcome:
    found = outcome.get("refused")
    if found is not None and found["code"] == "VALIDATION_ERROR":
        return refused("VALIDATION_ERROR", None)
    return outcome


def _view_token() -> str:
    return selection_token(
        SelectionPayload(
            kind=AnalyticsScopeKind.VIEW,
            id=uuid4(),
            revision="r",
            metric=AnalyticsMetric.CLASS_COUNTS,
            group_by=AnalyticsGroupBy.CLASS,
            bucket=None,
            filters=AnalyticsFilters(),
        )
    )


def _retargeted(token: str, dataset_id: Any, *, resigned: bool) -> str:
    """``token`` naming another dataset: with its old digest kept, or signed afresh."""
    document = decode_token(token)
    assert isinstance(document, dict)
    document["id"] = str(dataset_id)
    if resigned:
        return encode_token(document)
    return f"{encode_token(document).partition('.')[0]}.{token.rpartition('.')[2]}"


class _Analytics:
    """The scenario logic; each driver supplies `_a_metrics`, `_a_query` and `_a_occurrences`.

    Each primitive answers ``{"body": document}`` or a refusal.
    """

    def _an_first(self: Any, scope: str, knobs: dict[str, Any]) -> dict[str, Any]:
        answer = self._a_query(scope, {**knobs, "cursor": None})
        assert "body" in answer, answer
        return answer["body"]

    def _an_cursor(self: Any, scope: str, knobs: dict[str, Any], cursor: str | None) -> str | None:
        if cursor == "garbage":
            return "not-a-cursor"
        if cursor == "long":
            return "a" * (ANALYTICS_MAX_TOKEN_LENGTH + 1)
        if cursor == "next":
            return self._an_first(scope, knobs)["next_cursor"]
        if cursor == "stale":
            minted = self._an_first(scope, knobs)["next_cursor"]
            relabel(self.world)
            return minted
        if cursor == "other":
            return self._an_first("other", knobs)["next_cursor"]
        assert cursor is None, cursor
        return None

    def _an_answer(self: Any, scope: str, knobs: dict[str, Any]) -> Outcome:
        cursor = self._an_cursor(scope, knobs, knobs.get("cursor"))
        answer = self._a_query(scope, {**knobs, "cursor": cursor})
        if "body" in answer:
            return _result(self, answer["body"])
        return _validation(answer)

    def analytics_metrics(self: Any, scope: str = "dataset") -> Outcome:
        answer = self._a_metrics(scope)
        if "body" in answer:
            return ok(page=self._scrub(answer["body"]))
        return _validation(answer)

    def analytics_query(self: Any, **knobs: Any) -> Outcome:
        return self._an_answer("dataset", knobs)

    def analytics_query_release(self: Any, **knobs: Any) -> Outcome:
        return self._an_answer("release", knobs)

    def _an_bucket(self: Any, key: str) -> str:
        body = self._an_first("dataset", _COUNTS)
        (found,) = [one for one in body["buckets"] if one["key"] == key]
        return found["selection"]["token"]

    def _an_side(self: Any, spec: str) -> dict[str, Any]:
        if spec in ("dataset", "release"):
            return {"scope": spec}
        if spec == "garbage":
            return {"selection": "not-a-token"}
        if spec == "other":
            return {"selection": self._an_first("other", _COUNTS)["selection"]["token"]}
        minted = self._an_bucket("sign" if spec == "sign" else "lane")
        if spec == "both":
            return {"scope": "release", "selection": minted}
        assert spec in ("lane", "sign", "stale"), spec
        return {"selection": minted}

    def _an_compared(self: Any, baseline: str, proposed: str, knobs: dict[str, Any]) -> Outcome:
        sides = [self._an_side(spec) for spec in (baseline, proposed)]
        if "stale" in (baseline, proposed):
            relabel(self.world)
        return self._a_compare(sides[0], sides[1], {**_COUNTS, **knobs})

    def analytics_compare(
        self: Any, baseline: str = "dataset", proposed: str = "lane", **knobs: Any
    ) -> Outcome:
        answer = self._an_compared(baseline, proposed, knobs)
        if "body" in answer:
            return _comparison(self, answer["body"])
        return _validation(answer)

    def _an_token(self: Any, token: str, scope: str, knobs: dict[str, Any], bucket: int) -> str:
        if token.startswith("overlap:"):
            answer = self._an_compared("dataset", "lane", {})
            return answer["body"]["overlap"][token.partition(":")[2]]["token"]
        if token == "garbage":
            return "not-a-token"
        if token == "long":
            return "a" * (ANALYTICS_MAX_TOKEN_LENGTH + 1)
        if token == "view":
            return _view_token()
        body = self._an_first(scope, knobs)
        minted = (
            body["selection"]["token"]
            if token != "bucket"
            else body["buckets"][bucket]["selection"]["token"]
        )
        if token == "stale":
            relabel(self.world)
        elif token in ("retargeted", "resigned"):
            return _retargeted(minted, self.world.named["other"], resigned=token == "resigned")
        else:
            assert token in ("all", "bucket"), token
        return minted

    def analytics_occurrences(
        self: Any,
        token: str = "all",
        scope: str = "dataset",
        limit: int | None = None,
        offset: int | None = None,
        bucket: int = -1,
        **knobs: Any,
    ) -> Outcome:
        minted = self._an_token(token, scope, {"metric": "class_counts", **knobs}, bucket)
        answer = self._a_occurrences(minted, limit, offset)
        if "body" not in answer:
            return _validation(answer)
        page = self._scrub(answer["body"])
        # Order is by asset id, which each workspace draws afresh: a page past the first
        # names a different asset per run, so only its shape is comparable here.
        items = sorted(page["items"], key=json.dumps)
        if offset:
            items = [{**one, "asset_id": "<asset>"} for one in items]
        return ok(items=items, total=page["total"])


def _sdk_scope(world: World, scope: str) -> AnalyticsScopeRef:
    if scope == "release":
        return AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=world.release_id)
    found = world.named["other"] if scope == "other" else world.dataset_id
    return AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=found)


def _filters(knobs: dict[str, Any]) -> dict[str, Any]:
    return {k: knobs[k] for k in ("classes", "geometry_kinds", "splits") if k in knobs}


_BODY_KEYS: Final = ("metric", "group_by", "bins", "limit", "mode", "embedding_model")


def _body(knobs: dict[str, Any]) -> dict[str, Any]:
    body = {k: v for k, v in knobs.items() if k in _BODY_KEYS}
    if knobs.get("cursor") is not None:
        body["cursor"] = knobs["cursor"]
    filters = _filters(knobs)
    if filters:
        body["filters"] = filters
    return body


class SdkVerbs(_Analytics):
    def _an_sdk(self: Any, act: Any) -> Outcome:
        def guarded(workspace: WorkspaceService) -> Outcome:
            try:
                return {"body": act(AnalyticsService(workspace))}
            except ValidationError:
                return refused("VALIDATION_ERROR", None)

        return self._try(guarded)

    def _a_metrics(self: Any, scope: str) -> Outcome:
        return self._an_sdk(
            lambda service: plain(
                wire_analytics.metric_page(service.list_metrics(_sdk_scope(self.world, scope)))
            )
        )

    def _a_query(self: Any, scope: str, knobs: dict[str, Any]) -> Outcome:
        def guarded(workspace: WorkspaceService) -> Outcome:
            body = _body(knobs)
            if body.get("embedding_model") == "curated":
                body["embedding_model"] = workspace_embedder(workspace).model
            try:
                query = AnalyticsQuery.model_validate(
                    {"scope": _sdk_scope(self.world, scope), **body}
                )
                found = AnalyticsService(workspace).query(query)
            except ValidationError:
                return refused("VALIDATION_ERROR", None)
            return {"body": plain(wire_analytics.result(found))}

        return self._try(guarded)

    def _a_compare(
        self: Any, baseline: dict[str, Any], proposed: dict[str, Any], knobs: dict[str, Any]
    ) -> Outcome:
        def side(spec: dict[str, Any]) -> dict[str, Any]:
            found = dict(spec)
            if "scope" in found:
                found["scope"] = _sdk_scope(self.world, found["scope"])
            return found

        def guarded(workspace: WorkspaceService) -> Outcome:
            body = _body(knobs)
            if body.get("embedding_model") == "curated":
                body["embedding_model"] = workspace_embedder(workspace).model
            try:
                query = AnalyticsComparisonQuery.model_validate(
                    {"baseline": side(baseline), "proposed": side(proposed), **body}
                )
            except ValidationError:
                return refused("VALIDATION_ERROR", None)
            found = AnalyticsService(workspace).compare(query)
            return {"body": plain(wire_analytics.comparison(found))}

        return self._try(guarded)

    def _a_occurrences(self: Any, token: str, limit: int | None, offset: int | None) -> Outcome:
        window = {k: v for k, v in (("limit", limit), ("offset", offset)) if v is not None}
        return self._an_sdk(
            lambda service: plain(
                wire_analytics.occurrence_page(service.resolve_selection(token, **window))
            )
        )


class RestVerbs(_Analytics):
    def _an_rest(self: Any, response: Any) -> Outcome:
        answer = self._answer(response, 200)
        return answer if "refused" in answer else {"body": answer}

    def _a_metrics(self: Any, scope: str) -> Outcome:
        found = self.world.named["other"] if scope == "other" else self.world.dataset_id
        return self._an_rest(self.client.get(f"/datasets/{found}/analytics/metrics"))

    def _a_query(self: Any, scope: str, knobs: dict[str, Any]) -> Outcome:
        if scope == "release":
            path = f"/releases/{self.world.release_id}/analytics/query"
        else:
            found = self.world.named["other"] if scope == "other" else self.world.dataset_id
            path = f"/datasets/{found}/analytics/query"
        return self._an_rest(self.client.post(path, json=_body(knobs)))

    def _a_compare(
        self: Any, baseline: dict[str, Any], proposed: dict[str, Any], knobs: dict[str, Any]
    ) -> Outcome:
        def side(spec: dict[str, Any]) -> dict[str, Any]:
            found = dict(spec)
            if "scope" in found:
                scope = _sdk_scope(self.world, found["scope"])
                found["scope"] = {"kind": str(scope.kind), "id": str(scope.id)}
            return found

        body = {"baseline": side(baseline), "proposed": side(proposed), **_body(knobs)}
        return self._an_rest(self.client.post("/analytics/compare", json=body))

    def _a_occurrences(self: Any, token: str, limit: int | None, offset: int | None) -> Outcome:
        params = {k: v for k, v in (("limit", limit), ("offset", offset)) if v is not None}
        return self._an_rest(
            self.client.get(f"/analytics/selections/{token}/occurrences", params=params)
        )


def _scope_flags(scope: str) -> list[str]:
    if scope == "release":
        return ["--project", PROJECT, "--release", TAG]
    return ["--project", OTHER if scope == "other" else PROJECT]


class CliVerbs(_Analytics):
    def _an_cli(self: Any, *argv: str) -> Outcome:
        result = cli_run(self.world.root, "analytics", *argv, "--json")
        body = json.loads(result.stdout)
        if result.exit_code == 2:
            # A name outside a closed vocabulary is Click's usage error, before the call:
            # REST's 422 for the same value, spelled USAGE_ERROR at exit 2.
            assert body["error"]["code"] == "USAGE_ERROR", body
            return refused("VALIDATION_ERROR", None)
        if result.exit_code == 0:
            return {"body": body}
        assert result.exit_code == 1 and "error" in body, (result.exit_code, body)
        assert "Error: " in result.stderr, result.stderr
        return _envelope(body, self.names)

    def _a_metrics(self: Any, scope: str) -> Outcome:
        return self._an_cli("metrics", *_scope_flags(scope))

    def _a_query(self: Any, scope: str, knobs: dict[str, Any]) -> Outcome:
        argv = ["query", *_scope_flags(scope), "--metric", knobs["metric"]]
        argv += [f"--class={one}" for one in knobs.get("classes", [])]
        argv += [f"--geometry={one}" for one in knobs.get("geometry_kinds", [])]
        argv += [f"--split={one}" for one in knobs.get("splits", [])]
        for key, flag in (
            ("group_by", "--group-by"),
            ("bins", "--bins"),
            ("limit", "--limit"),
            ("mode", "--mode"),
            ("embedding_model", "--model"),
        ):
            if key in knobs:
                argv += [flag, str(knobs[key])]
        if knobs.get("cursor") is not None:
            argv += ["--cursor", knobs["cursor"]]
        return self._an_cli(*argv)

    def _a_compare(
        self: Any, baseline: dict[str, Any], proposed: dict[str, Any], knobs: dict[str, Any]
    ) -> Outcome:
        argv = ["compare", "--project", PROJECT, "--metric", knobs["metric"]]
        for name, spec in (("baseline", baseline), ("proposed", proposed)):
            if spec.get("scope") == "release":
                argv += [f"--{name}-release", TAG]
            if "selection" in spec:
                argv += [f"--{name}-selection", spec["selection"]]
        argv += [f"--class={one}" for one in knobs.get("classes", [])]
        for key, flag in (
            ("group_by", "--group-by"),
            ("bins", "--bins"),
            ("mode", "--mode"),
            ("embedding_model", "--model"),
        ):
            if key in knobs:
                argv += [flag, str(knobs[key])]
        return self._an_cli(*argv)

    def _a_occurrences(self: Any, token: str, limit: int | None, offset: int | None) -> Outcome:
        argv = ["occurrences", token]
        if limit is not None:
            argv += ["--limit", str(limit)]
        if offset is not None:
            argv += ["--offset", str(offset)]
        return self._an_cli(*argv)


def _mcp_scope(scope: str) -> dict[str, Any]:
    if scope == "release":
        return {"project": PROJECT, "tag": TAG}
    return {"project": OTHER if scope == "other" else PROJECT}


class McpVerbs(_Analytics):
    def _an_mcp(self: Any, tool: str, **arguments: Any) -> Outcome:
        result = mcp_call(tool, **arguments)
        if result.is_error:
            # The same vocabulary, refused by the tool's argument schema before the body runs.
            assert "validation error" in result.content[0].text, result.content
            return refused("VALIDATION_ERROR", None)
        body = result.structured_content
        assert body is not None
        return _envelope(body, self.names) if "error" in body else {"body": body}

    def _a_metrics(self: Any, scope: str) -> Outcome:
        return self._an_mcp("list_analytics_metrics", **_mcp_scope(scope))

    def _a_query(self: Any, scope: str, knobs: dict[str, Any]) -> Outcome:
        arguments = {k: v for k, v in knobs.items() if v is not None}
        return self._an_mcp("query_analytics", **_mcp_scope(scope), **arguments)

    def _a_compare(
        self: Any, baseline: dict[str, Any], proposed: dict[str, Any], knobs: dict[str, Any]
    ) -> Outcome:
        arguments = {k: v for k, v in knobs.items() if v is not None}
        for name, spec in (("baseline", baseline), ("proposed", proposed)):
            if spec.get("scope") == "release":
                arguments[f"{name}_tag"] = TAG
            if "selection" in spec:
                arguments[f"{name}_selection"] = spec["selection"]
        return self._an_mcp("compare_analytics", project=PROJECT, **arguments)

    def _a_occurrences(self: Any, token: str, limit: int | None, offset: int | None) -> Outcome:
        window = {k: v for k, v in (("limit", limit), ("offset", offset)) if v is not None}
        return self._an_mcp("list_selection_occurrences", token=token, **window)


_COUNTS: Final = {"metric": "class_counts"}
_TOO_MANY = [f"c{i}" for i in range(ANALYTICS_MAX_FILTER_CLASSES + 1)]


def _query(name: str, refusal: str | None = None, **knobs: Any) -> Scenario:
    expected = knobs.pop("expected", {})
    return Scenario(
        name,
        "promoted",
        "analytics_query",
        {**_COUNTS, **knobs},
        ALL,
        refusal=refusal,
        expected=expected,
        prepare=seeded_with_another_dataset if knobs.get("cursor") == "other" else seeded,
    )


#: `seeded` by hand: a `sign` box on each of the three assets, a `lane` polygon on the first two.
_SEEDED_COUNTS: Final = {
    "status": "available",
    "rows": [["lane", 2, 2], ["sign", 3, 3]],
    "denominator": {"name": "annotations", "value": 5},
    "coverage": {"total": 3, "measured": 3, "missing": 0, "stale": 0},
    "everything.assets": 3,
    "cursor": None,
}
#: `seeded_with_vectors` by hand: one asset per fold holds a near-duplicate vector (cosine
#: 0.99 / sqrt(0.99**2 + 0.05**2) > 0.95), the third an orthogonal one.
_ONE_PAIR_AND_A_SINGLETON: Final = {
    "rows": [["near_duplicate", 1, 2], ["singleton", 1, 1]],
    "denominator.value": 3,
    "coverage": {"total": 3, "measured": 3, "missing": 0, "stale": 0},
}

#: The three stored vectors are fewer than the six uniqueness needs (k=5, min_group_size=5).
_TOO_FEW_TO_SCORE: Final = {
    "status": "available",
    "group_by": "uniqueness",
    "rows": [],
    "histogram": None,
    "coverage": {"total": 3, "measured": 0, "missing": 0, "stale": 0},
    "reason": "3 comparable vector(s) cannot be judged with k=5 and min_group_size=5: at least 6 "
    "are needed, so nothing is scored",
}
#: Every image of the world is 32x24, so all three fall in the first of the two bins.
_SHORT_EDGES: Final = {
    "status": "available",
    "group_by": "short_edge",
    "rows": [["0", 3, 3], ["1", 0, 0]],
    "histogram": {"edges": [24.0, 24.5, 25.0], "counts": [3, 0]},
    "coverage": {"total": 3, "measured": 3, "missing": 0, "stale": 0},
    "provenance.thresholds.min_short_edge": 64.0,
    "reason": None,
}


def _composed(name: str, refusal: str | None = None, **knobs: Any) -> Scenario:
    expected = knobs.pop("expected", {})
    verb = "analytics_query_release" if knobs.pop("release", False) else "analytics_query"
    return Scenario(
        name, "promoted", verb, knobs, ALL, refusal=refusal, expected=expected, prepare=composed
    )


_NO_SPLITS: Final = "the scope has no split folds; query a release published with a split recipe"
_SIZES_MISSING: Final = "1 image(s) with no recorded width and height"
_UNAVAILABLE: Final = {"status": "unavailable", "rows": [], "selection": None}

COMPOSED: tuple[Scenario, ...] = (
    _composed(
        "analytics-class-distribution",
        metric="class_distribution",
        expected={
            "rows": [["lane", 2, 2], ["scene", 1, 1], ["sign", 2, 2]],
            "denominator": {"name": "annotations", "value": 5},
            "denominators": [
                {"name": "annotations", "value": 5},
                {"name": "assets", "value": 3},
            ],
            "buckets.0.per_asset": 2 / 3,
        },
    ),
    _composed(
        "analytics-image-widths",
        metric="image_dimensions",
        bins=2,
        expected={
            "group_by": "width",
            "rows": [["0", 1, 1], ["1", 1, 1]],
            "histogram": {"edges": [32.0, 48.0, 64.0], "counts": [1, 1]},
            "coverage": {"total": 3, "measured": 2, "missing": 1, "stale": 0},
            "reason": _SIZES_MISSING,
        },
    ),
    _composed(
        "analytics-image-aspect-ratios",
        metric="image_dimensions",
        group_by="aspect_ratio",
        bins=2,
        expected={"rows": [["0", 2, 2], ["1", 0, 0]], "histogram.edges.0": 32 / 24},
    ),
    _composed(
        "analytics-object-counts",
        metric="object_count_histogram",
        expected={"group_by": None, "rows": [["0", 1, 1], ["2", 1, 1], ["3", 1, 1]]},
    ),
    _composed(
        "analytics-object-counts-next-page",
        metric="object_count_histogram",
        limit=2,
        cursor="next",
        expected={"rows": [["3", 1, 1]], "cursor": None},
    ),
    _composed(
        "analytics-object-counts-stale-cursor",
        "ANALYTICS_SELECTION_STALE",
        metric="object_count_histogram",
        limit=1,
        cursor="stale",
    ),
    _composed(
        "analytics-spatial-grid",
        metric="spatial_distribution",
        bins=8,
        expected={
            "rows": [["0,0", 1, 1], ["0,1", 1, 1], ["1,1", 1, 1], ["1,2", 1, 1]],
            "coverage": {"total": 5, "measured": 4, "missing": 1, "stale": 0},
            "reason": "1 classification_tag annotation(s) with no image-plane extent",
        },
    ),
    _composed(
        "analytics-split-breakdown",
        metric="split_breakdown",
        release=True,
        expected={
            "rows": [["train", 3, 3], ["val", 0, 0], ["test", 0, 0]],
            "denominators": [
                {"name": "annotations", "value": 3},
                {"name": "assets", "value": 3},
            ],
        },
    ),
    _composed(
        "analytics-release-image-widths",
        metric="image_dimensions",
        release=True,
        bins=2,
        expected={"rows": [["0", 3, 3], ["1", 0, 0]], "coverage.missing": 0},
    ),
    _composed(
        "analytics-split-breakdown-of-a-trunk",
        metric="split_breakdown",
        expected={**_UNAVAILABLE, "reason": _NO_SPLITS},
    ),
    _composed(
        "analytics-object-counts-by-class",
        metric="object_count_histogram",
        group_by="class",
        expected=_UNAVAILABLE,
    ),
    _composed(
        "analytics-review-status",
        metric="review_status_breakdown",
        expected={
            "rows": [["labeled", 2, 2], ["reviewed_empty", 1, 1], ["unreviewed", 0, 0]],
            "denominator": {"name": "assets", "value": 3},
        },
    ),
    _composed(
        "analytics-reviewed-negatives",
        metric="reviewed_negatives",
        expected={
            "rows": [["reviewed_empty", 1, 1], ["unreviewed_empty", 0, 0]],
            "denominators": [
                {"name": "assets without labels", "value": 1},
                {"name": "assets", "value": 3},
            ],
        },
    ),
    *(
        _composed(f"analytics-release-{metric}", metric=metric, release=True, expected=_UNAVAILABLE)
        for metric in ("review_status_breakdown", "reviewed_negatives")
    ),
    *(
        Scenario(
            f"analytics-occurrences-{name}",
            "promoted",
            "analytics_occurrences",
            arguments,
            ALL,
            refusal=code,
            expected=expected,
            prepare=composed,
        )
        for name, arguments, code, expected in (
            (
                "of-a-grid-cell",
                {"token": "bucket", "bucket": 3, "metric": "spatial_distribution", "bins": 8},
                None,
                {"total": 1, "items": [{"asset_id": "<asset-0>", "occurrence_id": None}]},
            ),
            (
                "of-the-unannotated",
                {"token": "bucket", "bucket": 0, "metric": "object_count_histogram"},
                None,
                {"total": 1, "items": [{"asset_id": "<asset-2>", "occurrence_id": None}]},
            ),
            (
                "of-a-fold",
                {"token": "bucket", "bucket": 0, "metric": "split_breakdown", "scope": "release"},
                None,
                {"total": 3},
            ),
            (
                "of-a-stale-size-bin",
                {"token": "stale", "metric": "image_dimensions"},
                "ANALYTICS_SELECTION_STALE",
                {},
            ),
        )
    ),
)


def _rows(*rows: tuple[str, str | None, Any, int]) -> dict[str, Any]:
    """The `expected` paths of each bucket's key, facet, value and asset count, and how many."""
    found: dict[str, Any] = {}
    for index, (key, facet, value, assets) in enumerate(rows):
        found |= {
            f"buckets.{index}.key": key,
            f"buckets.{index}.facet": facet,
            f"buckets.{index}.value": value,
            f"buckets.{index}.assets": assets,
        }
    return found


def _review(name: str, verb: str = "analytics_query", **arguments: Any) -> Scenario:
    expected = arguments.pop("expected", {})
    return Scenario(name, "promoted", verb, arguments, ALL, expected=expected, prepare=reviewed)


_PREDICTIONS: Final = (
    "needs predictions supplied by an explicit evaluation (job and predictions); none are stored"
)

REVIEW_SCENARIOS: tuple[Scenario, ...] = (
    _review(
        "analytics-label-verification-by-class",
        metric="label_verification",
        expected={
            **_rows(
                ("lane", "unreviewed", 1, 1),
                ("lane", "verified", 2, 2),
                ("sign", "unreviewed", 2, 2),
                ("sign", "verified", 4, 3),
            ),
            "denominator.value": 9,
            "everything.assets": 3,
            "unit": "labels",
        },
    ),
    _review(
        "analytics-label-verification-by-provenance",
        metric="label_verification",
        group_by="provenance",
        expected=_rows(
            ("human", "verified", 5, 3),
            ("import", "verified", 1, 1),
            ("model", "unreviewed", 3, 3),
        ),
    ),
    _review(
        "analytics-confidence-distribution",
        metric="confidence_distribution",
        bins=4,
        expected={
            **_rows(("0", None, 0, 0), ("1", None, 1, 1), ("2", None, 0, 0), ("3", None, 1, 1)),
            "histogram.counts": [0, 1, 0, 1],
            "coverage.total": 3,
            "coverage.measured": 2,
            "coverage.missing": 1,
            "denominator.value": 2,
            "unit": "model labels by reported confidence, not a calibrated probability",
        },
    ),
    _review(
        "analytics-review-queue",
        metric="review_queue",
        expected={
            **_rows(
                ("<label-unscored>", "duplicate", 3.0, 1),
                ("<label-imported>", "duplicate", 3.0, 1),
                ("<label-low>", "low_confidence", 1.7, 1),
                ("<label-unscored>", "unreviewed_model", 1.0, 1),
                ("<label-lane-model>", "unreviewed_model", 0.2, 1),
            ),
            "denominator.value": 5,
            "everything.assets": 3,
        },
    ),
    _review(
        "analytics-review-queue-first-page",
        metric="review_queue",
        limit=2,
        expected=_rows(
            ("<label-unscored>", "duplicate", 3.0, 1), ("<label-imported>", "duplicate", 3.0, 1)
        ),
    ),
    _review(
        "analytics-review-queue-next-page",
        metric="review_queue",
        limit=2,
        cursor="next",
        expected={
            **_rows(
                ("<label-low>", "low_confidence", 1.7, 1),
                ("<label-unscored>", "unreviewed_model", 1.0, 1),
            ),
            "cursor.after": "unreviewed_model/<label-unscored>",
        },
    ),
    Scenario(
        "analytics-review-queue-stale-cursor",
        "promoted",
        "analytics_query",
        {"metric": "review_queue", "limit": 2, "cursor": "stale"},
        ALL,
        refusal="ANALYTICS_SELECTION_STALE",
        prepare=reviewed,
    ),
    _review(
        "analytics-confidence-of-a-release",
        "analytics_query_release",
        metric="confidence_distribution",
        expected={
            "denominator.value": 0,
            "coverage.total": 0,
            "histogram.counts": [0] * 20,
            "rows": [[str(index), 0, 0] for index in range(20)],
        },
    ),
    *(
        _review(
            f"analytics-{metric.replace('_', '-')}-of-a-release-is-unavailable",
            "analytics_query_release",
            metric=metric,
            expected={"status": "unavailable", "buckets": []},
        )
        for metric in ("label_verification", "review_queue")
    ),
    *(
        _review(
            f"analytics-{metric.replace('_', '-')}-needs-predictions",
            metric=metric,
            expected={"status": "unavailable", "reason": _PREDICTIONS, "buckets": []},
        )
        for metric in ("disagreement", "class_confusion", "precision_recall")
    ),
)


def _compare(name: str, refusal: str | None = None, **arguments: Any) -> Scenario:
    expected = arguments.pop("expected", {})
    prepare = arguments.pop("prepare", None) or (
        seeded_with_another_dataset if "other" in arguments.values() else seeded
    )
    return Scenario(
        f"analytics-compare-{name}",
        "promoted",
        "analytics_compare",
        arguments,
        ALL,
        refusal=refusal,
        expected=expected,
        prepare=prepare,
    )


COMPARED: tuple[Scenario, ...] = (
    _compare(
        "trunk-with-a-selection",
        expected={
            "compatible": True,
            "incompatibilities": [],
            "deltas": [["lane", None, 2, 2, 0], ["sign", None, 3, 2, -1]],
            "overlap.shared.assets": 2,
            "overlap.only_baseline.assets": 1,
            "overlap.only_proposed.assets": 0,
            "proposed.coverage.total": 2,
        },
    ),
    _compare(
        "two-selections",
        baseline="sign",
        proposed="lane",
        expected={
            "compatible": True,
            "deltas": [["lane", None, 2, 2, 0], ["sign", None, 3, 2, -1]],
        },
    ),
    _compare(
        "release-with-the-trunk",
        baseline="release",
        proposed="dataset",
        expected={
            "compatible": False,
            "incompatibilities": [{"field": "folds", "baseline": "true", "proposed": "false"}],
            "deltas": [["lane", None, None, 2, None], ["sign", None, 3, 3, None]],
        },
    ),
    _compare(
        "an-unavailable-side",
        baseline="release",
        proposed="dataset",
        metric="split_breakdown",
        expected={"compatible": False, "proposed.status": "unavailable"},
    ),
    _compare(
        "review-states-by-key-and-facet",
        metric="label_verification",
        prepare=reviewed,
        expected={
            "compatible": True,
            "deltas": [
                ["lane", "unreviewed", 1, 1, 0],
                ["lane", "verified", 2, 2, 0],
                ["sign", "unreviewed", 2, 1, -1],
                ["sign", "verified", 4, 2, -2],
            ],
        },
    ),
    _compare(
        "a-review-queue-is-incomparable",
        metric="review_queue",
        prepare=reviewed,
        expected={
            "compatible": False,
            "incompatibilities.0": {
                "field": "metric",
                "baseline": "review_queue",
                "proposed": "review_queue",
            },
        },
    ),
    _compare("a-stale-selection", "ANALYTICS_SELECTION_STALE", proposed="stale"),
    _compare("a-garbage-selection", "ANALYTICS_TOKEN_INVALID", proposed="garbage"),
    _compare("another-project", "ANALYTICS_COMPARISON_REFUSED", proposed="other"),
    _compare("a-side-named-twice", "VALIDATION_ERROR", proposed="both"),
    _compare("unknown-metric", "VALIDATION_ERROR", metric="entropy"),
    _compare("too-many-bins", "VALIDATION_ERROR", bins=65),
    *(
        Scenario(
            f"analytics-compare-occurrences-{part}",
            "promoted",
            "analytics_occurrences",
            {"token": f"overlap:{part}"},
            ALL,
            expected={"total": total},
            prepare=seeded,
        )
        for part, total in (("shared", 2), ("only_baseline", 1), ("only_proposed", 0))
    ),
)


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("analytics-catalogue", "promoted", "analytics_metrics", {}, ALL, prepare=seeded),
    Scenario(
        "analytics-catalogue-of-a-release",
        "promoted",
        "analytics_metrics",
        {"scope": "release"},
        ("cli", "mcp"),
        prepare=seeded,
    ),
    _query("analytics-class-counts", expected=_SEEDED_COUNTS),
    _query(
        "analytics-by-geometry-kind",
        group_by="geometry_kind",
        expected={"rows": [["bbox", 3, 3], ["polygon", 2, 2]], "denominator.value": 5},
    ),
    _query(
        "analytics-filtered",
        classes=["lane"],
        geometry_kinds=["polygon"],
        expected={"rows": [["lane", 2, 2]], "denominator.value": 2, "everything.assets": 2},
    ),
    _query("analytics-first-page", limit=1, expected={"rows": [["lane", 2, 2]]}),
    _query(
        "analytics-next-page",
        limit=1,
        cursor="next",
        expected={"rows": [["sign", 3, 3]], "cursor": None},
    ),
    _query("analytics-unavailable-metric", metric="disagreement"),
    _query("analytics-diversity-needs-a-model", metric="diversity"),
    _query(
        "analytics-diversity-of-the-curated-model", metric="diversity", embedding_model="curated"
    ),
    _query("analytics-unknown-embedding-model", "VALIDATION_ERROR", embedding_model="mine"),
    _query("analytics-split-over-a-trunk-is-unavailable", group_by="split"),
    _query("analytics-quality-issues", metric="quality_issue_counts", mode="compute"),
    _query("analytics-quality-issues-need-compute", metric="quality_issue_counts"),
    _query("analytics-leakage-over-a-trunk-is-unavailable", metric="split_leakage"),
    _query(
        "analytics-image-quality-needs-compute",
        metric="image_quality_distribution",
        expected=_UNAVAILABLE,
    ),
    _query(
        "analytics-image-short-edges",
        metric="image_quality_distribution",
        mode="compute",
        group_by="short_edge",
        bins=2,
        expected=_SHORT_EDGES,
    ),
    _query(
        "analytics-image-sharpness-of-signs",
        metric="image_quality_distribution",
        mode="compute",
        classes=["lane"],
        expected={"group_by": "sharpness", "coverage.measured": 2, "everything.assets": 2},
    ),
    _query(
        "analytics-embedding-scores-need-a-model",
        metric="embedding_score_distribution",
        expected=_UNAVAILABLE,
    ),
    _query("analytics-stale-cursor", "ANALYTICS_SELECTION_STALE", limit=1, cursor="stale"),
    _query("analytics-garbage-cursor", "ANALYTICS_TOKEN_INVALID", cursor="garbage"),
    _query("analytics-overlong-cursor", "ANALYTICS_TOKEN_INVALID", cursor="long"),
    _query(
        "analytics-cursor-of-another-dataset", "ANALYTICS_TOKEN_INVALID", limit=1, cursor="other"
    ),
    _query("analytics-unknown-grouping", "VALIDATION_ERROR", group_by="colour"),
    _query("analytics-unknown-split", "VALIDATION_ERROR", splits=["holdout"]),
    _query("analytics-unknown-geometry", "VALIDATION_ERROR", geometry_kinds=["blob"]),
    _query("analytics-unknown-metric", "VALIDATION_ERROR", metric="entropy"),
    _query("analytics-unknown-mode", "VALIDATION_ERROR", mode="guess"),
    _query("analytics-too-few-bins", "VALIDATION_ERROR", bins=1),
    _query("analytics-too-many-bins", "VALIDATION_ERROR", bins=65),
    _query("analytics-most-bins", bins=64, expected=_SEEDED_COUNTS),
    _query("analytics-zero-limit", "VALIDATION_ERROR", limit=0),
    _query("analytics-limit-over-the-cap", "VALIDATION_ERROR", limit=201),
    _query("analytics-limit-at-the-cap", limit=200, expected=_SEEDED_COUNTS),
    _query("analytics-too-many-classes", "VALIDATION_ERROR", classes=_TOO_MANY),
    _query("analytics-overlong-class", "VALIDATION_ERROR", classes=["x" * (NAME_MAX_LENGTH + 1)]),
    Scenario(
        "analytics-release-by-split",
        "promoted",
        "analytics_query_release",
        {**_COUNTS, "group_by": "split"},
        ALL,
        expected={"rows": [["train", 3, 3]], "denominator.value": 3, "everything.assets": 3},
        prepare=seeded,
    ),
    Scenario(
        "analytics-release-split-leakage",
        "promoted",
        "analytics_query_release",
        {"metric": "split_leakage"},
        ALL,
        expected={"status": "available", "rows": [], "denominator.value": 3},
        prepare=seeded,
    ),
    Scenario(
        "analytics-release-leakage-with-the-curated-model",
        "promoted",
        "analytics_query_release",
        {"metric": "split_leakage", "embedding_model": "curated"},
        ALL,
        prepare=seeded,
    ),
    Scenario(
        "analytics-diversity-over-stored-vectors",
        "promoted",
        "analytics_query",
        {"metric": "diversity", "embedding_model": "curated"},
        ALL,
        expected=_ONE_PAIR_AND_A_SINGLETON,
        prepare=seeded_with_vectors,
    ),
    Scenario(
        "analytics-release-diversity-over-stored-vectors",
        "promoted",
        "analytics_query_release",
        {"metric": "diversity", "embedding_model": "curated"},
        ALL,
        expected=_ONE_PAIR_AND_A_SINGLETON,
        prepare=seeded_with_vectors,
    ),
    Scenario(
        "analytics-release-leakage-over-stored-vectors",
        "promoted",
        "analytics_query_release",
        {"metric": "split_leakage", "embedding_model": "curated"},
        ALL,
        expected={"rows": [["similar:train:test", 1, 2]], "denominator.value": 3},
        prepare=seeded_with_vectors,
    ),
    Scenario(
        "analytics-uniqueness-of-too-few-vectors",
        "promoted",
        "analytics_query",
        {"metric": "embedding_score_distribution", "embedding_model": "curated"},
        ALL,
        expected=_TOO_FEW_TO_SCORE,
        prepare=seeded_with_vectors,
    ),
    Scenario(
        "analytics-release-outlier-scores-of-too-few-vectors",
        "promoted",
        "analytics_query_release",
        {
            "metric": "embedding_score_distribution",
            "group_by": "outlier_score",
            "embedding_model": "curated",
        },
        ALL,
        expected={
            **_TOO_FEW_TO_SCORE,
            "group_by": "outlier_score",
            "reason": "3 comparable vector(s) cannot be judged with k=5: at least 6 are needed, "
            "so nothing is scored",
        },
        prepare=seeded_with_vectors,
    ),
    Scenario(
        "analytics-release-unavailable-metric",
        "promoted",
        "analytics_query_release",
        {"metric": "comparison"},
        ALL,
        prepare=seeded,
    ),
    Scenario(
        "analytics-occurrences-of-everything",
        "promoted",
        "analytics_occurrences",
        {},
        ALL,
        expected={
            "total": 3,
            "items": [{"asset_id": f"<asset-{i}>", "occurrence_id": None} for i in range(3)],
        },
        prepare=seeded,
    ),
    Scenario(
        "analytics-occurrences-of-a-bucket-paged",
        "promoted",
        "analytics_occurrences",
        {"token": "bucket", "limit": 1, "offset": 1},
        ALL,
        expected={"total": 3, "items": [{"asset_id": "<asset>", "occurrence_id": None}]},
        prepare=seeded,
    ),
    Scenario(
        "analytics-occurrences-of-a-release",
        "promoted",
        "analytics_occurrences",
        {"scope": "release"},
        ALL,
        expected={"total": 3},
        prepare=seeded,
    ),
    *(
        Scenario(
            f"analytics-occurrences-{name}",
            "promoted",
            "analytics_occurrences",
            arguments,
            ALL,
            refusal=code,
            prepare=seeded_with_another_dataset if "other" in name else seeded,
        )
        for name, arguments, code in (
            ("stale", {"token": "stale"}, "ANALYTICS_SELECTION_STALE"),
            ("garbage", {"token": "garbage"}, "ANALYTICS_TOKEN_INVALID"),
            ("overlong", {"token": "long"}, "ANALYTICS_TOKEN_INVALID"),
            ("view-scope", {"token": "view"}, "ANALYTICS_SCOPE_UNSUPPORTED"),
            ("other-retargeted", {"token": "retargeted"}, "ANALYTICS_TOKEN_INVALID"),
            ("other-resigned", {"token": "resigned"}, "ANALYTICS_SELECTION_STALE"),
            ("zero-limit", {"limit": 0}, "VALIDATION_ERROR"),
            ("limit-over-the-cap", {"limit": 201}, "VALIDATION_ERROR"),
            ("negative-offset", {"offset": -1}, "VALIDATION_ERROR"),
        )
    ),
    *COMPOSED,
    *REVIEW_SCENARIOS,
    *COMPARED,
)
