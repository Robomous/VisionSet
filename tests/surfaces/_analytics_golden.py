"""Golden analytics answers: a request over a small fixed world, and what the SDK must answer.

``tests/fixtures/analytics_golden.json`` is reviewed by hand. The other parity tests hold the
surfaces to what the SDK answers now, so a change that moves all of them together passes there and
fails here. A case is a request a person writes and an answer this module fills in:

    uv run python -m tests.surfaces._analytics_golden   # rewrite the answers, then review the diff

It never adds or drops a case. Assets are numbered by their place in the world, and a
``selection`` is the assets its token resolves to. Status, unit, denominator and coverage are
always written. Left out are what repeats the request, and any other null or empty field.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from tests.fixtures.media import write_image
from tests.surfaces import _world as world_
from tests.surfaces._drivers import DRIVERS
from tests.surfaces.families._read import lose_blob
from tests.surfaces.families.analytics import (
    _decoded,
    _revision,
    box,
    embed_chosen,
    mix,
    relabel,
    seeded_with_vectors,
    store_review_labels,
)

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    ANALYTICS_SCHEMA_VERSION,
    AnalyticsMetric,
    AnalyticsMetricInfo,
    AnalyticsScopeKind,
    AnalyticsStatus,
    Annotation,
    AssetProgress,
    MaskGeometry,
    SplitRecipe,
)
from visionset.kernel.domain.rle import encode_counts
from visionset.kernel.services import (
    AnalyticsService,
    AnnotationService,
    BatchService,
    DatasetService,
    IngestService,
    JobService,
    ReleaseService,
    SourceService,
    WorkspaceService,
)

PATH: Final = Path(__file__).resolve().parents[1] / "fixtures" / "analytics_golden.json"
COMMAND: Final = "uv run python -m tests.surfaces._analytics_golden"
_COUNTS: Final = {"metric": "class_counts"}

Case = dict[str, Any]


@dataclass
class Built:
    world: world_.World
    #: Tokens and cursors a request names, minted while the world was being built.
    minted: dict[str, str] = field(default_factory=dict)


def _mint(world: world_.World, tmp: Path) -> dict[str, str]:
    sdk = DRIVERS["sdk"](world, tmp)

    def body(scope: str, **knobs: Any) -> Any:
        return sdk._a_query(scope, knobs)["body"]

    vectors = {"metric": "diversity", "embedding_model": "curated"}
    return {
        "selection": body("dataset", **_COUNTS)["selection"]["token"],
        "lane": body("dataset", **_COUNTS)["buckets"][0]["selection"]["token"],
        "cursor": body("dataset", **_COUNTS, limit=1)["next_cursor"],
        "vectors-selection": body("dataset", **vectors)["selection"]["token"],
        "vectors-cursor": body("dataset", **vectors, limit=1)["next_cursor"],
        "release-selection": body("release", **_COUNTS)["selection"]["token"],
    }


def _mixed(root: Path) -> Built:
    """`seeded_with_vectors`, `mix` and `store_review_labels`, and a 4x3 mask on asset 0.

    Asset 0 is 32x24 with two `sign` boxes, a `lane` polygon, the `lane` mask and a `scene` tag;
    asset 1 is 64x48 with a `sign` box and two `lane` polygons; asset 2, of no recorded size, has
    two `sign` boxes. The release froze one `sign` box on each, assets 0 and 2 in train, 1 in test.
    """
    world = world_.build(root, "promoted")
    seeded_with_vectors(world)
    mix(world)
    store_review_labels(world)
    rows = 24
    gap = rows - 3
    runs = [0, 3, gap, 3, gap, 3, gap, 3, gap + rows * (32 - 4)]
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        uow.annotations.add(
            Annotation(
                asset_id=world.assets[0],
                label_class="lane",
                schema_version=1,
                geometry=MaskGeometry(size=(rows, 32), counts=encode_counts(runs)),
                provenance="human",
            )
        )
    return Built(world, _mint(world, root.parent))


def _scored(root: Path) -> Built:
    """Six assets, enough to score a vector: five share one and asset 5's is orthogonal to it.

    Asset 5 was judged to hold nothing; every other has a `sign`. The release has no folds.
    """
    world = world_.build(root, "promoted")
    assert world.project_id is not None and world.dataset_id is not None
    incoming = root.parent / "more"
    for seed in range(3, 6):
        write_image(incoming / f"still-{seed}.png", seed=seed)
    with WorkspaceService.open(world.root) as workspace:
        source = SourceService(workspace).register_images(world.project_id, incoming)
        batch_id = IngestService(workspace).ingest(source.id, batch_name="second").batch_id
        assert batch_id is not None
        batches, jobs = BatchService(workspace), JobService(workspace)
        added = [one.id for one in batches.assets(batch_id)]
        batches.approve(batch_id)
        (job,) = batches.jobs(batch_id)
        batches.start(batch_id)
        jobs.start(job.id)
        boxes = [box(one, attributes={"occluded": False}) for one in added[:2]]
        AnnotationService(workspace).add(job.id, boxes)
        jobs.mark(job.id, added[2], AssetProgress.ANNOTATED)
        jobs.complete(job.id)
        batches.complete(batch_id)
        DatasetService(workspace).promote(batch_id)
        world.release_id = ReleaseService(workspace).publish(world.dataset_id, world_.TAG).id
        model = workspace_embedder(workspace).model
    world.assets += added
    vectors = {one: [1.0, 0.0, 0.0, 0.0] for one in world.assets[:5]}
    embed_chosen(world, {**vectors, world.assets[5]: [0.0, 1.0, 0.0, 0.0]}, model)
    return Built(world)


def _empty(root: Path) -> Built:
    """A project with a schema and no asset. No release: an empty dataset publishes none."""
    return Built(world_.build(root, "schema"))


def _partial(root: Path) -> Built:
    """Evidence missing on purpose, under a release cut train and test.

    Asset 0 holds a current vector, asset 1 one of another model revision and no readable file,
    asset 2 no vector and no recorded size.
    """
    world = world_.build(root, "promoted")
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        release = ReleaseService(workspace).publish(
            world.dataset_id, world_.TAG, split=SplitRecipe(train=0.5, val=0.0, test=0.5)
        )
        world.release_id = release.id
        model = workspace_embedder(workspace).model
    older = model.model_copy(update={"revision": "0" * 40})
    embed_chosen(world, {world.assets[0]: [1.0, 0.0, 0.0, 0.0]}, model)
    embed_chosen(world, {world.assets[1]: [1.0, 0.0, 0.0, 0.0]}, older)
    mix(world)
    lose_blob(world)
    return Built(world)


def _moved(root: Path) -> Built:
    """`seeded_with_vectors`, then one more label after the tokens and cursors were minted."""
    world = world_.build(root, "promoted")
    seeded_with_vectors(world)
    minted = _mint(world, root.parent)
    relabel(world)
    return Built(world, minted)


WORLDS: Final[Mapping[str, Callable[[Path], Built]]] = {
    "mixed": _mixed,
    "scored": _scored,
    "empty": _empty,
    "partial": _partial,
    "moved": _moved,
}
#: The scopes a query answers over; `view` is reserved and refused.
SCOPES: Final = tuple(str(one) for one in AnalyticsScopeKind if one is not AnalyticsScopeKind.VIEW)
#: Declared, and returned by nothing today: `docs/content/architecture/backend/analytics.md`.
UNRETURNED: Final = frozenset({AnalyticsStatus.STALE})


def load() -> list[Case]:
    cases: list[Case] = json.loads(PATH.read_text(encoding="utf-8"))["cases"]
    return cases


def label(case: Case) -> str:
    return json.dumps({k: v for k, v in case.items() if k != "answer"})


def ask(surface: Any, case: Case, built: Built) -> dict[str, Any]:
    """The raw answer: ``{"body": document}`` without its clock, or ``{"refused": code}``."""

    def side(spec: Mapping[str, str]) -> dict[str, str]:
        return {k: built.minted[v] if k == "selection" else v for k, v in spec.items()}

    if "query" in case:
        knobs = dict(case["query"])
        if "cursor" in knobs:
            knobs["cursor"] = built.minted[knobs["cursor"]]
        answer = surface._a_query(case["scope"], knobs)
    elif "compare" in case:
        sides = (side(case[name]) for name in ("baseline", "proposed"))
        answer = surface._a_compare(*sides, case["compare"])
    elif "occurrences" in case:
        token = built.minted[case["occurrences"]]
        answer = surface._a_occurrences(token, case.get("limit"), case.get("offset"))
    else:
        answer = surface._a_metrics(case["catalogue"])
    if "refused" in answer:
        return {"refused": answer["refused"]["code"]}
    body = answer["body"]
    for one in (body, body.get("baseline"), body.get("proposed")):
        if one and "scope" in one:
            one["scope"].pop("computed_at")
    return {"body": body}


def tokens(document: Any) -> list[str]:
    """Every selection token in a raw answer, once each, in document order."""
    found: dict[str, None] = {}

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            if set(value) == {"token", "assets"}:
                found[value["token"]] = None
            for one in value.values():
                walk(one)
        elif isinstance(value, list):
            for one in value:
                walk(one)

    walk(document)
    return list(found)


class Reader:
    """Renders raw SDK answers over one world as the golden file writes them."""

    def __init__(self, built: Built, sdk: Any, workspace: WorkspaceService) -> None:
        self._sdk = sdk
        self._service = AnalyticsService(workspace)
        self._model = workspace_embedder(workspace).model
        self._at = {asset_id: index for index, asset_id in enumerate(built.world.assets)}

    def answer(self, case: Case, raw: Mapping[str, Any]) -> dict[str, Any]:
        if "refused" in raw:
            return dict(raw)
        body = raw["body"]
        if "metric" not in body:
            page: dict[str, Any] = self._sdk._scrub(body)
            if "assets" in page:
                # Assets in no clip come by id, which each world draws afresh.
                page["items"] = sorted(page["items"], key=json.dumps)
            return page
        if "baseline" not in body:
            return self._result(case["query"], body)
        return {
            "compatible": body["compatible"],
            "incompatibilities": body["incompatibilities"],
            "deltas": _rounded(body["deltas"]),
            "overlap": {name: self._members(ref) for name, ref in body["overlap"].items()},
            "baseline": self._result(case["compare"], body["baseline"]),
            "proposed": self._result(case["compare"], body["proposed"]),
        }

    def _members(self, ref: Mapping[str, Any]) -> list[int]:
        page = self._service.resolve_selection(ref["token"], limit=200)
        assert page.total == len(page.items) and page.assets == ref["assets"], ref
        return sorted(self._at[one.asset_id] for one in page.items)

    def _result(self, asked: Mapping[str, Any], body: Mapping[str, Any]) -> dict[str, Any]:
        document = dict(body)
        assert document.pop("schema_version") == ANALYTICS_SCHEMA_VERSION
        assert document.pop("metric") == asked["metric"]
        if document["group_by"] == asked.get("group_by"):
            del document["group_by"]
        if document["quantile_rows"] == len(document["quantiles"]):
            del document["quantile_rows"]
        scope = document.pop("scope")
        always = {k: document.pop(k) for k in ("status", "unit", "denominator", "coverage")}
        document["evidence"] = _revision(scope["kind"], scope["evidence_revision"])
        document["provenance"] = self._provenance(asked["metric"], document["provenance"])
        document["quantiles"] = [_present(one) for one in document["quantiles"]]
        document["buckets"] = [
            _present({**one, "assets": None, "selection": self._members(one["selection"])})
            for one in document["buckets"]
        ]
        if document["selection"] is not None:
            document["selection"] = self._members(document["selection"])
        document["next_cursor"] = _decoded(self._sdk, document["next_cursor"])
        rendered: dict[str, Any] = _rounded(
            self._sdk._scrub(always | {k: v for k, v in _present(document).items() if v != []})
        )
        return rendered

    def _provenance(self, metric: str, found: Mapping[str, Any] | None) -> dict[str, Any] | None:
        if found is None:
            return None
        document = dict(found)
        assert document.pop("algorithm") == metric
        assert re.fullmatch(r"[0-9a-f]{64}", document.pop("params_hash"))
        if document["embedding_model"] is not None:
            assert document["embedding_model"] == self._model.model_dump(mode="json")
            document["embedding_model"] = "curated"
        return _present(document)


def _present(document: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in document.items() if v is not None}


def _rounded(value: Any) -> Any:
    """Six decimals: past them a sum may differ between two machines."""
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v) for v in value]
    return value


def render(cases: Sequence[Case]) -> str:
    return _lines({"cases": list(cases)}, 0) + "\n"


def _lines(value: Any, depth: int) -> str:
    """JSON with whatever fits left on one line, so a bucket reads as a row."""
    flat = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, dict | list) or (depth > 2 and len(flat) + 2 * depth <= 120):
        return flat
    pad = "  " * (depth + 1)
    if isinstance(value, dict):
        rows = [f"{json.dumps(k)}: {_lines(v, depth + 1)}" for k, v in value.items()]
        opened, closed = "{}"
    else:
        rows = [_lines(one, depth + 1) for one in value]
        opened, closed = "[]"
    return f"{opened}\n{pad}" + f",\n{pad}".join(rows) + f"\n{'  ' * depth}{closed}"


def violations(
    cases: Sequence[Case],
    catalogue: Iterable[AnalyticsMetricInfo],
    metrics: Iterable[AnalyticsMetric] = AnalyticsMetric,
    statuses: Iterable[AnalyticsStatus] = AnalyticsStatus,
) -> list[str]:
    """What the kernel's catalogue advertises and the cases do not cover, and the reverse.

    On the `mixed` world every metric has a case per scope and per grouping, naming the grouping,
    and every available one counts something in some world. Every available metric is also asked
    of a dataset with nothing in it.
    """
    out: list[str] = []
    info = {str(one.name): one for one in catalogue}
    out += [f"{m} is not in the catalogue" for m in metrics if str(m) not in info]

    seen: set[str] = set()
    answers: dict[tuple[str, str, str, str | None], list[dict[str, Any]]] = {}
    for case in cases:
        name = label(case)
        if name in seen:
            out.append(f"duplicate case {name}")
        seen.add(name)
        if "answer" not in case:
            out.append(f"no answer for {name}")
            continue
        if case.get("world") not in WORLDS:
            out.append(f"orphan case {name}: no such world")
        knobs = case.get("query") or case.get("compare")
        if knobs is None:
            continue
        metric, group_by = knobs["metric"], knobs.get("group_by")
        found = info.get(metric)
        if found is None or (group_by is not None and group_by not in found.group_by):
            out.append(f"orphan case {name}: the catalogue has no such metric or grouping")
        elif "query" in case and not (knobs.keys() & {"limit", "cursor", *_NARROWS}):
            key = (case["world"], case["scope"], metric, group_by)
            answers.setdefault(key, []).append(case["answer"])

    for metric, one in info.items():
        for group in [str(g) for g in one.group_by] or [None]:
            asked = [a for s in SCOPES for a in answers.get(("mixed", s, metric, group), ())]
            named = metric if group is None else f"{metric} by {group}"
            out += [
                f"no golden case for {named} over a {scope}"
                for scope in SCOPES
                if ("mixed", scope, metric, group) not in answers
            ]
            measured = [
                a for k, found in answers.items() if k[2:] == (metric, group) for a in found
            ]
            if one.available and not any(
                b["value"] for a in measured for b in a.get("buckets", ())
            ):
                out.append(f"no golden case counts anything for {named}")
            if not one.available and any(
                (a["status"], a.get("reason")) != ("unavailable", one.reason) for a in asked
            ):
                out.append(f"{named} is not golden as unavailable with the catalogue's reason")
        if one.available and not any(k[:3] == ("empty", "dataset", metric) for k in answers):
            out.append(f"no golden case for {metric} over an empty dataset")

    flat = [a for case in cases for a in _results(case.get("answer", {}))]
    out += [
        f"no golden case answers {status}"
        for status in statuses
        if status not in UNRETURNED and not any(a["status"] == status for a in flat)
    ]
    for part in ("missing", "stale"):
        if not any((a["coverage"] or {}).get(part) for a in flat if a["status"] == "available"):
            out.append(f"no golden case has coverage.{part}")
    refusals = {
        kind
        for case in cases
        if case.get("answer") == {"refused": "ANALYTICS_SELECTION_STALE"}
        for kind in ("query", "compare", "occurrences")
        if kind in case
    }
    out += [
        f"no golden case refuses a stale {what}"
        for kind, what in (
            ("query", "cursor"),
            ("occurrences", "selection"),
            ("compare", "comparison side"),
        )
        if kind not in refusals
    ]
    return out


_NARROWS: Final = ("classes", "geometry_kinds", "splits")


def _results(answer: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    sides = [answer[side] for side in ("baseline", "proposed") if side in answer]
    return sides or ([answer] if "status" in answer else [])


def answered(cases: Sequence[Case], world: str, scratch: Path) -> tuple[Built, list[Any]]:
    """The world, and the raw SDK answer and its golden form for each of ``world``'s cases."""
    built = WORLDS[world](scratch / "ws")
    sdk = DRIVERS["sdk"](built.world, scratch)
    raw = [ask(sdk, case, built) for case in cases]
    with WorkspaceService.open(built.world.root) as workspace:
        reader = Reader(built, sdk, workspace)
        return built, [
            (one, reader.answer(case, one)) for case, one in zip(cases, raw, strict=True)
        ]


def main() -> None:
    if os.environ.get("CI"):
        sys.exit("the golden answers are rewritten by a person, never in CI")
    cases = load()
    for world in WORLDS:
        mine = [case for case in cases if case["world"] == world]
        with tempfile.TemporaryDirectory() as scratch:
            for case, (_, answer) in zip(
                mine, answered(mine, world, Path(scratch))[1], strict=True
            ):
                case["answer"] = answer
    PATH.write_text(render(cases), encoding="utf-8")


if __name__ == "__main__":
    main()
