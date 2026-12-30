"""Behavioral parity scenarios for the `releases` operation family (#1627)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import Any
from uuid import uuid4

from pydantic import ValidationError
from tests.cli._flow import run as cli_run
from tests.cli._flow import runner
from tests.surfaces._scenario import ALL, KERNEL_AND_HTTP, NO_MCP, NO_REST, Scenario
from tests.surfaces._surfaces import (
    Outcome,
    _class_arguments,
    _class_flags,
    _selection,
    ok,
    refused,
)
from tests.surfaces._world import PROJECT, TAG, World
from tests.surfaces.families._read import (
    SPLIT_TAG,
    add_lane_label,
    alter_blob,
    alter_manifest,
    lose_blob,
    publish_all_train,
    publish_split,
    release_id,
    shape,
    two_releases,
)

from visionset import wire
from visionset.cli.main import app
from visionset.formats import registry
from visionset.jobs.settings import export_budget
from visionset.kernel.domain import (
    ANALYTICS_MAX_TOKEN_LENGTH,
    BatchScopeRequest,
    PreviewTokenPayload,
    RecipeSpec,
    SplitRecipe,
    SplitScopeRequest,
    preview_token,
    read_preview_token,
)
from visionset.kernel.ports import Exporter, resolve_target
from visionset.kernel.services import (
    IngestService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)
from visionset.kernel.services.preview_scope_service import PreviewScopeService
from visionset.preprocessing import registry as preprocessing_registry

GHOST = "ghost"
CLI_AND_MCP = ("cli", "mcp")
FOLDS = ("train", "val", "test")
HTTP_AND_OTHERS = ("rest", "cli", "mcp")

LETTERBOX: dict[str, Any] = {
    "target": None,
    "steps": [{"kind": "resize", "strategy": "letterbox", "width": 64, "height": 64}],
    "variants_per_asset": 0,
}
FLIPS: dict[str, Any] = {
    "target": None,
    "steps": [{"kind": "augment", "op": "hflip"}],
    "variants_per_asset": 1,
}
"""Augmented copies need a split to draw them in, which a release without a recipe lacks."""

_RELEASE = {
    "id": "<release>",
    "dataset_id": "<dataset>",
    "tag": TAG,
    "manifest_hash": "<manifest-hash-1>",
    "schema_version": 1,
    "asset_count": 3,
    "annotation_count": 3,
    "split": None,
    "unreviewed_asset_count": 0,
    "excluded_estimated_depth_count": 0,
}


def _recipe_of(**fractions: float) -> dict[str, Any]:
    return {"train": 0.5, "val": 0.25, "test": 0.25, **fractions}


def _lane_release(world: World) -> None:
    """``v2`` freezes a trunk whose first asset also carries a ``lane``."""
    add_lane_label(world)
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        release = ReleaseService(workspace).publish(world.dataset_id, SPLIT_TAG)
    world.named["release-v2"] = release.id


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("releases-one", "released", "releases_read", {"missing": None}, ALL),
    Scenario(
        "releases-in-the-order-published",
        "released",
        "releases_read",
        {"missing": None},
        ALL,
        prepare=publish_split,
    ),
    Scenario(
        "releases-unknown-dataset",
        "project",
        "releases_read",
        {"missing": "dataset"},
        KERNEL_AND_HTTP,
        refusal="DATASET_NOT_FOUND",
    ),
    Scenario(
        "releases-unknown-project",
        "project",
        "releases_read",
        {"missing": "project"},
        CLI_AND_MCP,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "release-read",
        "released",
        "release_read",
        {"tag": TAG},
        NO_MCP,
        expected=_RELEASE,
    ),
    Scenario(
        "release-read-with-a-recipe",
        "released",
        "release_read",
        {"tag": SPLIT_TAG},
        NO_MCP,
        prepare=publish_split,
        expected={
            "tag": SPLIT_TAG,
            "id": "<release-v2>",
            "split": {
                "train": 0.5,
                "val": 0.25,
                "test": 0.25,
                "seed": 0,
                "group_by": None,
                "block_size": None,
            },
        },
    ),
    Scenario(
        "release-read-unknown-tag",
        "released",
        "release_read",
        {"tag": "nope"},
        NO_MCP,
        refusal="RELEASE_NOT_FOUND",
    ),
    Scenario(
        "release-manifest-of-a-recipe-release",
        "released",
        "release_manifest_read",
        {"tag": SPLIT_TAG},
        NO_MCP,
        prepare=publish_split,
        expected={"hash_matches_row": True},
    ),
    Scenario(
        "release-manifest-unknown-tag",
        "released",
        "release_manifest_read",
        {"tag": "nope"},
        NO_MCP,
        refusal="RELEASE_NOT_FOUND",
    ),
    Scenario(
        "release-assignment",
        "released",
        "release_assignment_read",
        {"tag": SPLIT_TAG},
        ALL,
        prepare=publish_split,
    ),
    Scenario(
        "release-assignment-paged-in-mcp",
        "released",
        "release_assignment_read",
        {"tag": SPLIT_TAG},
        ALL,
        prepare=publish_all_train,
        expected={
            "assignment": {"train": ["<asset-0>", "<asset-1>", "<asset-2>"], "val": [], "test": []}
        },
    ),
    Scenario(
        "release-assignment-without-a-recipe",
        "released",
        "release_assignment_read",
        {"tag": TAG},
        ALL,
        refusal="NO_SPLIT_RECIPE",
    ),
    Scenario(
        "release-assignment-unknown-tag",
        "released",
        "release_assignment_read",
        {"tag": "nope"},
        ALL,
        refusal="RELEASE_NOT_FOUND",
    ),
    Scenario(
        "asset-releases-of-a-frozen-asset",
        "promoted",
        "asset_releases_read",
        {"asset": 1},
        NO_REST,
        prepare=two_releases,
    ),
    Scenario(
        "asset-releases-of-an-asset-in-one",
        "promoted",
        "asset_releases_read",
        {"asset": 0},
        NO_REST,
        prepare=two_releases,
    ),
    Scenario(
        "asset-releases-of-an-asset-in-none",
        "promoted",
        "asset_releases_read",
        {"asset": 2},
        NO_REST,
    ),
    Scenario(
        "asset-releases-unknown-asset",
        "released",
        "asset_releases_read",
        {"asset": None},
        NO_REST,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "release-verify-intact",
        "released",
        "release_verify_read",
        {"tag": TAG},
        ALL,
    ),
    Scenario(
        "release-verify-lost-blob",
        "released",
        "release_verify_read",
        {"tag": TAG},
        ALL,
        prepare=lose_blob,
    ),
    Scenario(
        "release-verify-altered-blob",
        "released",
        "release_verify_read",
        {"tag": TAG},
        ALL,
        prepare=alter_blob,
    ),
    Scenario(
        "release-verify-altered-manifest",
        "released",
        "release_verify_read",
        {"tag": TAG},
        ALL,
        prepare=alter_manifest,
    ),
    Scenario(
        "release-verify-unknown-tag",
        "released",
        "release_verify_read",
        {"tag": "nope"},
        ALL,
        refusal="RELEASE_NOT_FOUND",
    ),
    Scenario(
        "release-split-report",
        "released",
        "release_split_report_read",
        {"tag": SPLIT_TAG},
        ALL,
        prepare=publish_split,
    ),
    Scenario(
        "release-split-report-without-a-recipe",
        "released",
        "release_split_report_read",
        {"tag": TAG},
        ALL,
        refusal="NO_SPLIT_RECIPE",
    ),
    Scenario(
        "release-split-report-unknown-tag",
        "released",
        "release_split_report_read",
        {"tag": "nope"},
        ALL,
        refusal="RELEASE_NOT_FOUND",
    ),
    Scenario(
        "release-split-preview",
        "promoted",
        "release_split_preview_read",
        {"split": _recipe_of()},
        ALL,
        expected={"releases_stored": 0},
    ),
    Scenario(
        "release-split-preview-with-another-seed",
        "promoted",
        "release_split_preview_read",
        {"split": _recipe_of(seed=7)},
        ALL,
        expected={"releases_stored": 0},
    ),
    Scenario(
        "release-split-preview-grouped-without-labels",
        "promoted",
        "release_split_preview_read",
        {"split": _recipe_of(group_by="group_label")},
        ALL,
    ),
    Scenario(
        "release-split-preview-refuses-unreviewed-work",
        "messy",
        "release_split_preview_read",
        {"split": _recipe_of()},
        ALL,
        refusal="RELEASE_HAS_UNREVIEWED_WORK",
    ),
    Scenario(
        "release-split-preview-with-consent-to-unreviewed-work",
        "messy",
        "release_split_preview_read",
        {"split": _recipe_of(), "allow_unreviewed": True},
        ALL,
        expected={"releases_stored": 1},
    ),
    Scenario(
        "release-split-preview-of-an-empty-dataset",
        "schema",
        "release_split_preview_read",
        {"split": _recipe_of()},
        ALL,
        refusal="EMPTY_RELEASE",
    ),
    Scenario(
        "release-split-preview-fractions-that-do-not-add-up",
        "promoted",
        "release_split_preview_read",
        {"split": {"train": 0.5, "val": 0.5, "test": 0.5}},
        NO_MCP,
        refusal="VALIDATION_ERROR",
    ),
    *(
        Scenario(
            f"release-split-members-{name}",
            "promoted",
            "release_split_members_read",
            arguments,
            ALL,
            refusal=refusal,
            expected=expected,
        )
        for name, arguments, refusal, expected in (
            ("assets", {}, None, {"unit": "asset", "total": 3}),
            (
                "of-a-cell",
                {"unit": "annotation", "fold": "train", "label_class": "sign"},
                None,
                {"unit": "annotation", "total": 1},
            ),
            ("paged", {"limit": 1, "offset": 1}, None, {"total": 3}),
            ("of-an-absent-class", {"label_class": "lane"}, None, {"total": 0, "items": []}),
            ("occurrences-of-stills", {"unit": "occurrence"}, None, {"total": 0}),
            (
                "occurrences-by-class",
                {"unit": "occurrence", "label_class": "sign"},
                "ANALYTICS_SCOPE_UNSUPPORTED",
                {},
            ),
            ("stale", {"token": "stale"}, "ANALYTICS_SELECTION_STALE", {}),
            ("altered", {"token": "altered"}, "ANALYTICS_TOKEN_INVALID", {}),
            ("too-long", {"token": "long"}, "ANALYTICS_TOKEN_INVALID", {}),
            ("of-a-batch", {"token": "batch"}, "ANALYTICS_TOKEN_INVALID", {}),
            ("of-another-dataset", {"token": "other"}, "ANALYTICS_TOKEN_INVALID", {}),
            ("zero-limit", {"limit": 0}, "VALIDATION_ERROR", {}),
            ("blank-class", {"label_class": ""}, "VALIDATION_ERROR", {}),
        )
    ),
    Scenario(
        "recipe-assess-by-target",
        "released",
        "recipe_assess_read",
        {"tag": TAG, "spec": LETTERBOX, "target": "coco"},
        ALL,
    ),
    Scenario(
        "recipe-assess-refused-for-want-of-a-split",
        "released",
        "recipe_assess_read",
        {"tag": TAG, "spec": FLIPS, "format_name": "coco"},
        ALL,
    ),
    Scenario(
        "recipe-assess-with-variants",
        "released",
        "recipe_assess_read",
        {"tag": SPLIT_TAG, "spec": FLIPS, "format_name": "coco"},
        ALL,
        prepare=publish_split,
    ),
    Scenario(
        "recipe-assess-unknown-format",
        "released",
        "recipe_assess_read",
        {"tag": TAG, "spec": LETTERBOX, "format_name": "no-such-format"},
        ALL,
        refusal="EXPORT_FORMAT_NOT_FOUND",
    ),
    Scenario(
        "recipe-assess-unknown-target",
        "released",
        "recipe_assess_read",
        {"tag": TAG, "spec": LETTERBOX, "target": "no-such-target"},
        ALL,
        refusal="EXPORT_TARGET_NOT_FOUND",
    ),
    Scenario(
        "recipe-assess-unknown-release",
        "released",
        "recipe_assess_read",
        {"tag": "nope", "spec": LETTERBOX, "format_name": "coco"},
        ALL,
        refusal="RELEASE_NOT_FOUND",
    ),
    Scenario(
        "recipe-assess-without-a-class",
        "released",
        "recipe_assess_read",
        {"tag": SPLIT_TAG, "spec": LETTERBOX, "format_name": "coco", "exclude": ["lane"]},
        ALL,
        prepare=_lane_release,
    ),
    Scenario(
        "recipe-assess-only-a-class",
        "released",
        "recipe_assess_read",
        {"tag": SPLIT_TAG, "spec": LETTERBOX, "format_name": "coco", "include": ["lane"]},
        ALL,
        prepare=_lane_release,
    ),
    Scenario(
        "recipe-assess-class-selection-leaves-none",
        "released",
        "recipe_assess_read",
        {"tag": TAG, "spec": LETTERBOX, "format_name": "coco", "exclude": ["sign"]},
        ALL,
        refusal="INVALID_CLASS_SELECTION",
    ),
    Scenario(
        "recipe-assess-invalid-class-selection",
        "released",
        "recipe_assess_read",
        {
            "tag": TAG,
            "spec": LETTERBOX,
            "format_name": "coco",
            "include": ["sign"],
            "exclude": ["sign"],
        },
        ALL,
        refusal="INVALID_CLASS_SELECTION",
    ),
    Scenario("formats-list", "empty", "formats_read", {}, HTTP_AND_OTHERS),
    Scenario("format-matrix", "empty", "format_matrix_read", {}, HTTP_AND_OTHERS),
    Scenario("targets-list", "empty", "targets_read", {}, HTTP_AND_OTHERS),
)


def _address(target: str | None, format_name: str | None) -> tuple[Exporter, Any]:
    installed = registry.exporters()
    if target is not None:
        return resolve_target(installed, target)
    assert format_name is not None
    return registry.pick(installed, format_name), None


def _unknown_dataset(world: World, missing: str | None) -> Any:
    return uuid4() if missing == "dataset" else world.dataset_id


class SdkVerbs:
    def releases_read(self, *, missing: str | None) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI and MCP"

        def act(ws: WorkspaceService) -> Outcome:
            found = ReleaseService(ws).list(_unknown_dataset(self.world, missing))
            return ok(page=shape(wire.page([wire.release(one) for one in found]), self.names))

        return self._try(act)

    def release_read(self, *, tag: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = ReleaseService(ws).get(release_id(self.world, tag))
            return ok(**shape(wire.release(found), self.names))

        return self._try(act)

    def release_manifest_read(self, *, tag: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            releases = ReleaseService(ws)
            with releases.open_manifest(releases.get(release_id(self.world, tag))) as blob:
                body = blob.read()
            return _manifest_fields(body, self.world, tag, self.names)

        return self._try(act)

    def release_assignment_read(self, *, tag: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = ReleaseService(ws).assignment(release_id(self.world, tag))
            return _assignment(wire.split_assignment(found), self.names)

        return self._try(act)

    def asset_releases_read(self, *, asset: int | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            assert self.world.project_id is not None
            found = IngestService(ws).asset(
                self.world.project_id, uuid4() if asset is None else self._asset(asset)
            )
            dataset = ProjectService(ws).get_dataset(self.world.project_id)
            releases = ReleaseService(ws)
            tags = releases.tags_naming(dataset.id, [found.id]).get(found.id, ())
            held = [one for one in releases.list(dataset.id) if one.tag in tags]
            return ok(page=shape(wire.page([wire.release(one) for one in held]), self.names))

        return self._try(act)

    def release_verify_read(self, *, tag: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = ReleaseService(ws).verify(release_id(self.world, tag))
            return ok(report=shape(wire.release_verification(found), self.names))

        return self._try(act)

    def release_split_report_read(self, *, tag: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = ReleaseService(ws).split_report(release_id(self.world, tag))
            return ok(report=shape(wire.split_report(found), self.names))

        return self._try(act)

    def release_split_preview_read(
        self, *, split: dict[str, Any], allow_unreviewed: bool = False
    ) -> Outcome:
        try:
            recipe = SplitRecipe.model_validate(split)
        except ValidationError:
            # An invalid recipe cannot be built in the SDK; REST and the CLI publish that
            # refusal, which is pydantic's, as VALIDATION_ERROR.
            return refused("VALIDATION_ERROR", None)

        def act(ws: WorkspaceService) -> Outcome:
            assert self.world.dataset_id is not None
            found = ReleaseService(ws).preview_split(
                self.world.dataset_id, recipe, allow_unreviewed=allow_unreviewed
            )
            return _preview_fields(wire.split_preview(found), self.world, self.names)

        return self._try(act)

    def release_split_members_read(self, *, token: str = "split", **filters: Any) -> Outcome:
        named = _members_token(self.world, token)
        filters = {"unit": "asset", **filters}

        def act(ws: WorkspaceService) -> Outcome:
            assert self.world.dataset_id is not None
            try:
                page = PreviewScopeService(ws).split_members(
                    self.world.dataset_id, named, **filters
                )
            except ValidationError:
                return refused("VALIDATION_ERROR", None)
            return ok(**shape(wire.split_preview_member_page(page), self.names))

        return self._try(act)

    def recipe_assess_read(
        self,
        *,
        tag: str,
        spec: dict[str, Any],
        format_name: str | None = None,
        target: str | None = None,
        include: Sequence[str] = (),
        exclude: Sequence[str] = (),
    ) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            exporter, addressed = _address(target, format_name)
            found = ReleaseService(ws, export_budget()).assess_recipe(
                release_id(self.world, tag),
                exporter,
                RecipeSpec.model_validate(spec),
                target=addressed,
                drivers=preprocessing_registry.drivers(),
                class_selection=_selection(include, exclude),
            )
            return ok(assessment=shape(wire.recipe_assessment(found), self.names))

        return self._try(act)


def _manifest_fields(body: bytes, world: World, tag: str, names: dict[str, str]) -> Outcome:
    """The manifest as a document, and whether its bytes hash to the row's ``manifest_hash``."""
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as workspace:
        row = ReleaseService(workspace).get_by_tag(world.dataset_id, tag)
    return ok(
        manifest=shape(json.loads(body), names),
        hash_matches_row=hashlib.sha256(body).hexdigest() == row.manifest_hash,
    )


def _assignment(folds: dict[str, Any], names: dict[str, str]) -> Outcome:
    """Which assets each fold holds, as sets: MCP lists a fold in manifest order, not the cut's."""
    shaped = shape(folds, names)
    return ok(assignment={fold: sorted(shaped[fold]) for fold in FOLDS})


def _without_locations(outcome: Outcome) -> Outcome:
    """A refused request without FastAPI's per-field ``errors``, which only REST can give."""
    if outcome.get("refused", {}).get("code") == "VALIDATION_ERROR":
        return refused("VALIDATION_ERROR", None)
    return outcome


def _preview_fields(document: Any, world: World, names: dict[str, str]) -> Outcome:
    """A preview, and how many releases the dataset holds afterwards, read back from the kernel.

    The token and the revision digest ids every run draws afresh, so they are judged here.
    """
    assert world.dataset_id is not None
    document = dict(document)
    named = read_preview_token(document.pop("token"))
    assert named is not None and isinstance(named.request, SplitScopeRequest)
    assert named.request.dataset_id == world.dataset_id
    assert named.revision == document.pop("evidence_revision")
    with WorkspaceService.open(world.root) as workspace:
        stored = len(ReleaseService(workspace).list(world.dataset_id))
    return ok(preview=shape(document, names), releases_stored=stored)


def _members_token(world: World, kind: str) -> str:
    """A token for the members scenarios: a split preview's, or one that must be refused."""
    assert world.project_id is not None and world.dataset_id is not None
    assert world.batch_id is not None
    if kind == "long":
        return "a" * (ANALYTICS_MAX_TOKEN_LENGTH + 1)
    recipe = SplitRecipe.model_validate(_recipe_of())
    with WorkspaceService.open(world.root) as workspace:
        if kind == "batch":
            scope = PreviewScopeService(workspace).open(
                world.project_id, BatchScopeRequest(batch_id=world.batch_id)
            )
            assert scope.token is not None
            return scope.token
        preview = ReleaseService(workspace).preview_split(world.dataset_id, recipe)
    assert preview.token is not None
    if kind == "other":
        request = SplitScopeRequest(dataset_id=uuid4(), recipe=recipe)
        return preview_token(
            PreviewTokenPayload(revision=preview.evidence_revision, request=request)
        )
    if kind == "altered":
        return preview.token[:-1] + ("0" if preview.token[-1] != "0" else "1")
    if kind == "stale":
        add_lane_label(world)
    else:
        assert kind == "split", kind
    return preview.token


class RestVerbs:
    def _rlread(self, path: str, key: str, **params: Any) -> Outcome:
        response = self.client.get(path, params=params)
        if response.status_code == 200:
            return ok(**{key: shape(response.json(), self.names)})
        return self._answer(response, 200)

    def releases_read(self, *, missing: str | None) -> Outcome:
        assert missing != "project", "a dataset is addressed by its project only on the CLI and MCP"
        dataset = _unknown_dataset(self.world, missing)
        return self._rlread(f"/datasets/{dataset}/releases", "page")

    def release_read(self, *, tag: str) -> Outcome:
        response = self.client.get(f"/releases/{release_id(self.world, tag)}")
        return self._fold(self._answer(response, 200), lambda body: ok(**shape(body, self.names)))

    def release_manifest_read(self, *, tag: str) -> Outcome:
        response = self.client.get(f"/releases/{release_id(self.world, tag)}/manifest")
        if response.status_code == 200:
            return _manifest_fields(response.content, self.world, tag, self.names)
        return self._answer(response, 200)

    def release_assignment_read(self, *, tag: str) -> Outcome:
        response = self.client.get(f"/releases/{release_id(self.world, tag)}/assignment")
        if response.status_code == 200:
            return _assignment(response.json(), self.names)
        return self._answer(response, 200)

    def release_verify_read(self, *, tag: str) -> Outcome:
        return self._rlread(f"/releases/{release_id(self.world, tag)}/verify", "report")

    def release_split_report_read(self, *, tag: str) -> Outcome:
        return self._rlread(f"/releases/{release_id(self.world, tag)}/split-report", "report")

    def release_split_preview_read(
        self, *, split: dict[str, Any], allow_unreviewed: bool = False
    ) -> Outcome:
        response = self.client.post(
            f"/datasets/{self.world.dataset_id}/split-preview",
            json={"split": split, "allow_unreviewed": allow_unreviewed},
        )
        if response.status_code == 200:
            return _preview_fields(response.json(), self.world, self.names)
        return _without_locations(self._answer(response, 200))

    def release_split_members_read(self, *, token: str = "split", **filters: Any) -> Outcome:
        named = _members_token(self.world, token)
        response = self.client.get(
            f"/datasets/{self.world.dataset_id}/split-preview/{named}/members", params=filters
        )
        return _without_locations(
            self._fold(self._answer(response, 200), lambda body: ok(**shape(body, self.names)))
        )

    def recipe_assess_read(
        self,
        *,
        tag: str,
        spec: dict[str, Any],
        format_name: str | None = None,
        target: str | None = None,
        include: Sequence[str] = (),
        exclude: Sequence[str] = (),
    ) -> Outcome:
        chosen = {
            "format": format_name,
            "target": target,
            "include_class": list(include),
            "exclude_class": list(exclude),
        }
        response = self.client.post(
            f"/releases/{release_id(self.world, tag)}/recipe-assessment",
            params={k: v for k, v in chosen.items() if v not in (None, [])},
            json=spec,
        )
        return self._fold(
            self._answer(response, 200), lambda body: ok(assessment=shape(body, self.names))
        )

    def formats_read(self) -> Outcome:
        return self._rlread("/formats", "formats")

    def format_matrix_read(self) -> Outcome:
        return self._rlread("/formats/matrix", "matrix")

    def targets_read(self) -> Outcome:
        return self._rlread("/export-targets", "targets")


class CliVerbs:
    def _clread(self, key: str, *argv: str) -> Outcome:
        code, body = self._run(*argv)
        if code == 1 and "error" not in body:
            return ok(**{key: shape(body, self.names)})
        return self._fold(code, body, lambda document: ok(**{key: shape(document, self.names)}))

    def _clproject(self, missing: str | None) -> str:
        return GHOST if missing == "project" else PROJECT

    def releases_read(self, *, missing: str | None) -> Outcome:
        assert missing != "dataset", "the CLI addresses the dataset through its project"
        return self._clread("page", "release", "list", "--project", self._clproject(missing))

    def release_read(self, *, tag: str) -> Outcome:
        code, body = self._run("release", "show", tag, "--project", PROJECT)
        return self._fold(code, body, lambda document: ok(**shape(document, self.names)))

    def release_manifest_read(self, *, tag: str) -> Outcome:
        done = cli_run(self.world.root, "release", "manifest", tag, "--project", PROJECT, "--json")
        if done.exit_code == 0:
            return _manifest_fields(done.stdout_bytes, self.world, tag, self.names)
        return self._fold(done.exit_code, json.loads(done.stdout), lambda _: {})

    def release_assignment_read(self, *, tag: str) -> Outcome:
        code, body = self._run("release", "assignment", tag, "--project", PROJECT)
        return self._fold(code, body, lambda document: _assignment(document, self.names))

    def asset_releases_read(self, *, asset: int | None) -> Outcome:
        asset_id = uuid4() if asset is None else self._asset(asset)
        return self._clread("page", "asset", "releases", PROJECT, str(asset_id))

    def release_verify_read(self, *, tag: str) -> Outcome:
        return self._clread("report", "release", "verify", tag, "--project", PROJECT)

    def release_split_report_read(self, *, tag: str) -> Outcome:
        return self._clread("report", "release", "split-report", tag, "--project", PROJECT)

    def release_split_preview_read(
        self, *, split: dict[str, Any], allow_unreviewed: bool = False
    ) -> Outcome:
        fractions = ",".join(str(split[fold]) for fold in FOLDS)
        flags = [
            *(["--seed", str(split["seed"])] if "seed" in split else []),
            *(["--group-by", split["group_by"]] if "group_by" in split else []),
            *(["--block-size", str(split["block_size"])] if "block_size" in split else []),
            *(["--allow-unreviewed"] if allow_unreviewed else []),
        ]
        code, body = self._run(
            "release", "split-preview", "--project", PROJECT, "--split", fractions, *flags
        )
        return self._fold(
            code, body, lambda document: _preview_fields(document, self.world, self.names)
        )

    def release_split_members_read(self, *, token: str = "split", **filters: Any) -> Outcome:
        named = _members_token(self.world, token)
        flags = [
            f"--{'class' if name == 'label_class' else name}={value}"
            for name, value in filters.items()
        ]
        code, body = self._run(
            "release", "split-preview-members", named, "--project", PROJECT, *flags
        )
        return self._fold(code, body, lambda document: ok(**shape(document, self.names)))

    def recipe_assess_read(
        self,
        *,
        tag: str,
        spec: dict[str, Any],
        format_name: str | None = None,
        target: str | None = None,
        include: Sequence[str] = (),
        exclude: Sequence[str] = (),
    ) -> Outcome:
        path = self.scratch / f"spec-{uuid4().hex[:6]}.json"
        path.write_text(json.dumps(spec))
        address = ["--format", format_name] if format_name is not None else ["--target", target]
        return self._clread(
            "assessment",
            "recipe",
            "assess",
            "--project",
            PROJECT,
            "--release",
            tag,
            *address,
            "--spec",
            str(path),
            *_class_flags(include, exclude),
        )

    def _clcatalog(self, key: str, *argv: str) -> Outcome:
        done = runner.invoke(app, [*argv, "--json"])
        assert done.exit_code == 0, done.output
        return ok(**{key: shape(json.loads(done.stdout), self.names)})

    def formats_read(self) -> Outcome:
        return self._clcatalog("formats", "format", "list")

    def format_matrix_read(self) -> Outcome:
        return self._clcatalog("matrix", "format", "matrix")

    def targets_read(self) -> Outcome:
        return self._clcatalog("targets", "target", "list")


class McpVerbs:
    def releases_read(self, *, missing: str | None) -> Outcome:
        assert missing != "dataset", "MCP addresses the dataset through its project"
        return self._fold(
            "list_releases",
            lambda body: ok(page=shape(body, self.names)),
            project=GHOST if missing == "project" else PROJECT,
        )

    def release_assignment_read(self, *, tag: str) -> Outcome:
        """The folds as `list_release_assets` pages them, two at a time, one fold at a time.

        MCP's documented difference: release membership is paged and each row carries its fold,
        so the assignment is read fold by fold and folded back into the REST shape.
        """
        folds: dict[str, list[str]] = {}
        for fold in FOLDS:
            rows: list[dict[str, Any]] = []
            while True:
                answer = self._fold(
                    "list_release_assets",
                    lambda body: ok(**body),
                    project=PROJECT,
                    tag=tag,
                    split=fold,
                    limit=2,
                    offset=len(rows),
                )
                if "refused" in answer:
                    return answer
                found = answer["ok"]
                rows += found["items"]
                if not found["items"] or len(rows) >= found["total"]:
                    break
            folds[fold] = [one["asset_id"] for one in rows]
        return _assignment(folds, self.names)

    def asset_releases_read(self, *, asset: int | None) -> Outcome:
        asset_id = uuid4() if asset is None else self._asset(asset)
        return self._fold(
            "list_asset_releases",
            lambda body: ok(page=shape(body, self.names)),
            project=PROJECT,
            asset_id=str(asset_id),
        )

    def release_verify_read(self, *, tag: str) -> Outcome:
        return self._fold(
            "verify_release",
            lambda body: ok(report=shape(body, self.names)),
            project=PROJECT,
            tag=tag,
        )

    def release_split_report_read(self, *, tag: str) -> Outcome:
        return self._fold(
            "get_split_report",
            lambda body: ok(report=shape(body, self.names)),
            project=PROJECT,
            tag=tag,
        )

    def release_split_preview_read(
        self, *, split: dict[str, Any], allow_unreviewed: bool = False
    ) -> Outcome:
        return self._fold(
            "preview_split",
            lambda body: _preview_fields(body, self.world, self.names),
            project=PROJECT,
            split=split,
            allow_unreviewed=allow_unreviewed,
        )

    def release_split_members_read(self, *, token: str = "split", **filters: Any) -> Outcome:
        return self._fold(
            "list_split_preview_members",
            lambda body: ok(**shape(body, self.names)),
            project=PROJECT,
            token=_members_token(self.world, token),
            **filters,
        )

    def recipe_assess_read(
        self,
        *,
        tag: str,
        spec: dict[str, Any],
        format_name: str | None = None,
        target: str | None = None,
        include: Sequence[str] = (),
        exclude: Sequence[str] = (),
    ) -> Outcome:
        address = {"format": format_name} if format_name is not None else {"target": target}
        return self._fold(
            "assess_recipe",
            lambda body: ok(assessment=shape(body, self.names)),
            project=PROJECT,
            tag=tag,
            spec=spec,
            **address,
            **_class_arguments(include, exclude),
        )

    def formats_read(self) -> Outcome:
        return self._fold("list_formats", lambda body: ok(formats=shape(body, self.names)))

    def format_matrix_read(self) -> Outcome:
        return self._fold("format_matrix", lambda body: ok(matrix=shape(body, self.names)))

    def targets_read(self) -> Outcome:
        return self._fold("list_export_targets", lambda body: ok(targets=shape(body, self.names)))
