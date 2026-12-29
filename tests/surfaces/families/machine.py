"""Behavioral parity scenarios for the `machine` operation family (#1627).

Machine-local operations: they read or write directories and credentials of the machine
that holds the workspace, so REST offers none of them. The CLI's `init` and `token revoke`
have no `--json`, so a refusal there carries no code on the CLI's wire; those refusals run
on the SDK (and MCP for `init`) here and the CLI's exit and message are pinned in
`test_machine_identity.py`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from tests.cli._flow import RENDERING, _rich_rendering, runner
from tests.fixtures.coco_source import write_coco_source
from tests.fixtures.released_workspaces import drift, released_workspaces
from tests.kernel.test_export_report import _plan, _report
from tests.mcp._flow import call as mcp_call
from tests.surfaces._scenario import NO_REST, Scenario
from tests.surfaces._surfaces import _envelope, ok, plain, refused
from tests.surfaces._world import PROJECT, World

from visionset import wire
from visionset.cli.main import app
from visionset.formats import registry
from visionset.kernel.adapters import SqliteDatabaseArchive
from visionset.kernel.domain import REPORT_VERSION, BackupManifest
from visionset.kernel.domain.layout import blob_path
from visionset.kernel.error_codes import error_code, error_detail
from visionset.kernel.services import (
    EXPORT_REPORT_FILENAME,
    BatchService,
    ImportService,
    ProjectService,
    TokenService,
    WorkspaceService,
    export_environment,
    replay_report,
)
from visionset.preprocessing import registry as preprocessing_registry

Outcome = dict[str, Any]

SDK_CLI: tuple[str, ...] = ("sdk", "cli")
SDK_MCP: tuple[str, ...] = ("sdk", "mcp")
MANIFEST = "backup-manifest.json"


def _attempt(surface: Any, act: Callable[[], Outcome]) -> Outcome:
    try:
        return act()
    except Exception as exc:  # noqa: BLE001 - a refusal is read by its published code
        code = error_code(exc)
        assert code is not None, f"{type(exc).__name__} has no published code"
        return refused(code, surface._scrub(error_detail(exc)))


def _invoke(*argv: str, input: str | None = None) -> Any:
    with _rich_rendering():
        return runner.invoke(app, list(argv), input=input, env=RENDERING, color=True)


def _cli_fold(
    surface: Any, result: Any, shape: Callable[[Any], Outcome], *, exits: tuple[int, ...] = (0,)
) -> Outcome:
    body = json.loads(result.stdout)
    if isinstance(body, dict) and "error" in body:
        assert result.exit_code == 1, (result.exit_code, body)
        return _envelope(body, surface.names)
    assert result.exit_code in exits, (result.exit_code, body)
    return shape(body)


@contextmanager
def _workspace(root: Path) -> Iterator[WorkspaceService]:
    workspace = WorkspaceService.open(root)
    try:
        yield workspace
    finally:
        workspace.close()


def _backup_to(world: World, name: str = "backup") -> Path:
    destination = world.root.parent / name
    WorkspaceService.backups().backup(world.root, destination)
    return destination


def _blobs(directory: Path) -> list[Path]:
    return sorted((directory / "blobs").rglob("*.*")) or sorted(
        p for p in (directory / "blobs").rglob("*") if p.is_file()
    )


def _backed_up(world: World) -> None:
    _backup_to(world)


def _backed_up_with_a_changed_blob(world: World) -> None:
    directory = _backup_to(world)
    archive, db = SqliteDatabaseArchive(), directory / "visionset.db"
    images = archive.referenced_blobs(db) - archive.preview_blobs(db)
    blob = directory / blob_path(min(images))
    blob.write_bytes(blob.read_bytes() + b"x")


def _backed_up_with_a_missing_blob(world: World) -> None:
    _blobs(_backup_to(world))[0].unlink()


def _without_an_image(world: World) -> None:
    """The workspace loses an image's bytes, and is backed up after that."""
    with _workspace(world.root) as workspace:
        project = ProjectService(workspace).list()[0]
        with workspace.unit_of_work() as uow:
            digest = min(asset.content_hash for asset in uow.assets.list(project.id))
    (world.root / blob_path(digest)).unlink()
    _backup_to(world)


def _backed_up_with_a_stray_file(world: World) -> None:
    (_backup_to(world) / "blobs" / "stray.bin").write_bytes(b"stray")


def _backed_up_with_an_unreadable_manifest(world: World) -> None:
    (_backup_to(world) / MANIFEST).write_text("[]", encoding="utf-8")


def _backup_files(directory: Path) -> list[str]:
    manifest = BackupManifest.model_validate_json((directory / MANIFEST).read_bytes())
    return sorted(entry.path for entry in manifest.files)


def _verification(report: Any) -> dict[str, Any]:
    return plain(wire.workspace_verification(report))


def _verification_outcome(surface: Any, document: dict[str, Any]) -> Outcome:
    return ok(**surface._scrub(document))


def _path(world: World, scratch: Path, kind: str) -> Path:
    if kind == "own":
        return world.root
    if kind == "backup":
        return world.root.parent / "backup"
    if kind == "missing":
        return scratch / "nothing-here"
    if kind == "empty":
        (scratch / "empty").mkdir()
        return scratch / "empty"
    raise AssertionError(kind)


def _destination(world: World, scratch: Path, kind: str) -> Path:
    if kind == "fresh":
        return scratch / "restored"
    if kind == "occupied":
        (scratch / "occupied").mkdir()
        (scratch / "occupied" / "keep.txt").write_text("mine", encoding="utf-8")
        return scratch / "occupied"
    if kind == "inside-workspace":
        return world.root / "inside"
    if kind == "inside-backup":
        return world.root.parent / "backup" / "inside"
    raise AssertionError(kind)


def _backup_readback(directory: Path) -> dict[str, Any]:
    report = WorkspaceService.backups().verify(directory)
    return {"entries": _backup_files(directory), "verifies": _verification(report)}


def _restored_readback(destination: Path, backup: Path | None) -> dict[str, Any]:
    report = WorkspaceService.backups().verify(destination)
    with _workspace(destination) as workspace:
        projects = [p.name for p in ProjectService(workspace).list()]
    held = None if backup is None else sum(e.size for e in _manifest(backup).files)
    return {"verifies": _verification(report), "projects": projects, "bytes_held": held}


def _manifest(directory: Path) -> BackupManifest:
    return BackupManifest.model_validate_json((directory / MANIFEST).read_bytes())


def _summary_fields(
    surface: Any, document: dict[str, Any], destination: Path, readback: dict[str, Any]
) -> Outcome:
    written = Path(document["path"]) == destination
    stable = {k: v for k, v in document.items() if k not in {"path", "bytes"}}
    return ok(path_is_destination=written, **surface._scrub(stable), **surface._scrub(readback))


def _restore_fields(
    surface: Any, document: dict[str, Any], destination: Path, backup: Path
) -> Outcome:
    written = Path(document["path"]) == destination
    readback = _restored_readback(destination, backup)
    stable = {k: v for k, v in document.items() if k not in {"path", "bytes"}}
    held = readback.pop("bytes_held")
    return ok(
        path_is_destination=written,
        bytes_match_backup=document["bytes"] == held,
        **surface._scrub(stable),
        **surface._scrub(readback),
    )


def _recoverable(world: World, kind: str) -> Path:
    return world.root if kind == "own" else world.root.parent / "drifted"


def _with_a_drifted_workspace(world: World) -> None:
    (fixture,) = [one for one in released_workspaces() if one.tag == "v0.2.0"]
    drift(fixture.materialize(world.root.parent / "drifted"))


def _named_by(document: dict[str, Any], path: Path) -> dict[str, Any]:
    return json.loads(json.dumps(document).replace(json.dumps(str(path.resolve()))[1:-1], "<path>"))


def _check_fields(surface: Any, document: dict[str, Any], path: Path) -> Outcome:
    return ok(**surface._scrub(_named_by(document, path)))


def _recovery_fields(surface: Any, document: dict[str, Any], destination: Path) -> Outcome:
    readback = _restored_readback(destination, None)
    stable = {k: v for k, v in _named_by(document, destination).items() if k != "bytes"}
    return ok(**surface._scrub(stable), **surface._scrub(readback))


def _tokens_state(world: World) -> list[dict[str, Any]]:
    with _workspace(world.root) as workspace:
        return [
            {"name": document["name"], "revoked": document["revoked_at"] is not None}
            for document in (wire.token(t) for t in TokenService(workspace).list())
        ]


def _tokens_listed(world: World) -> list[dict[str, Any]]:
    with _workspace(world.root) as workspace:
        return [plain(wire.token(t)) for t in TokenService(workspace).list()]


def _with_tokens(world: World) -> None:
    with _workspace(world.root) as workspace:
        tokens = TokenService(workspace)
        tokens.create("ci")
        tokens.create("ops")
        tokens.revoke(tokens.get_by_name("ops").id, confirm=True)


def _token_fields(document: dict[str, Any], world: World) -> Outcome:
    secret = document.get("secret")
    assert isinstance(secret, str) and secret, "a created token shows its secret once"
    listed = json.dumps(_tokens_listed(world))
    return ok(
        fields=sorted(set(document) - {"secret"}),
        name=document["name"],
        revoked=document["revoked_at"] is not None,
        secret_issued=True,
        secret_in_listing=secret in listed,
        tokens=_tokens_state(world),
    )


def _list_fields(document: dict[str, Any]) -> Outcome:
    return ok(
        total=document["total"],
        tokens=[
            {
                "name": item["name"],
                "revoked": item["revoked_at"] is not None,
                "fields": sorted(item),
            }
            for item in document["items"]
        ],
    )


def _matched(world: World, name: str) -> dict[str, Any] | None:
    held = [t for t in _tokens_state(world) if t["name"].lower() == name.strip().lower()]
    return held[0] if held else None


def _revoked_outcome(world: World, name: str) -> Outcome:
    return ok(token=_matched(world, name), tokens=_tokens_state(world))


def _declined(code: str, world: World) -> Outcome:
    outcome = refused(code, None)
    outcome["after"] = _tokens_state(world)
    return outcome


def _inspect_fields(surface: Any, document: dict[str, Any], world: World) -> Outcome:
    with _workspace(world.root) as workspace:
        batches = len(BatchService(workspace).list(world.project_id))
    return ok(**surface._scrub(document), batches_after=batches)


def _report_file(world: World, kind: str) -> Path:
    report = _report()
    preprocessing = report.preprocessing
    assert preprocessing is not None
    here = export_environment(preprocessing_registry.drivers())
    synced = preprocessing.model_copy(
        update={"pillow_version": here.pillow_version, "drivers": here.drivers}
    )
    document: Any
    match kind:
        case "match":
            document = report.model_copy(update={"preprocessing": synced}).document()
        case "environment_differs":
            document = report.document()
        case "mismatch":
            tampered = synced.model_copy(update={"recipe_hash": "0" * 64})
            document = report.model_copy(update={"preprocessing": tampered}).document()
        case "missing-plan":
            short = synced.model_copy(update={"plans": (_plan(1),)})
            document = report.model_copy(update={"preprocessing": short}).document()
        case "unrecorded":
            document = report.model_copy(update={"preprocessing": None}).document()
        case "newer":
            document = report.model_copy(update={"preprocessing": synced}).document()
            document["report_version"] = REPORT_VERSION + 1
        case "unreadable":
            document = []
        case _:
            raise AssertionError(kind)
    directory = world.root.parent / "report"
    directory.mkdir()
    (directory / EXPORT_REPORT_FILENAME).write_text(json.dumps(document), encoding="utf-8")
    return directory


def _replayable(kind: str) -> Callable[[World], None]:
    def prepare(world: World) -> None:
        _report_file(world, kind)

    return prepare


def _report_target(world: World, as_directory: bool) -> Path:
    directory = world.root.parent / "report"
    return directory if as_directory else directory / EXPORT_REPORT_FILENAME


def _replay_fields(surface: Any, document: dict[str, Any]) -> Outcome:
    return ok(**surface._scrub(document))


def _scenario(
    name: str,
    stage: str,
    verb: str,
    arguments: dict[str, Any],
    surfaces: tuple[str, ...],
    *,
    refusal: str | None = None,
    expected: dict[str, Any] | None = None,
    prepare: Callable[[World], None] | None = None,
) -> Scenario:
    return Scenario(name, stage, verb, arguments, surfaces, refusal, expected or {}, prepare)


SCENARIOS: tuple[Scenario, ...] = (
    _scenario(
        "machine-inspect-lossless",
        "project",
        "import_inspect",
        {"source": "coco", "lossy": False, "project": PROJECT},
        NO_REST,
        expected={"creates_schema": True, "loss_kinds": [], "batches_after": 0},
    ),
    _scenario(
        "machine-inspect-lossy-reports-the-loss-without-consent",
        "project",
        "import_inspect",
        {"source": "coco", "lossy": True, "project": PROJECT},
        NO_REST,
        expected={"loss_kinds": ["label"], "batches_after": 0},
    ),
    _scenario(
        "machine-inspect-unknown-format",
        "project",
        "import_inspect",
        {"source": "no-such-format", "lossy": False, "project": PROJECT},
        NO_REST,
        refusal="IMPORT_FORMAT_NOT_FOUND",
    ),
    _scenario(
        "machine-inspect-unknown-project",
        "project",
        "import_inspect",
        {"source": "coco", "lossy": False, "project": "no-such-project"},
        NO_REST,
        refusal="PROJECT_NOT_FOUND",
    ),
    _scenario(
        "machine-replay-match",
        "empty",
        "report_replay",
        {"as_directory": False},
        NO_REST,
        expected={"outcome": "match"},
        prepare=_replayable("match"),
    ),
    _scenario(
        "machine-replay-a-directory-holding-the-report",
        "empty",
        "report_replay",
        {"as_directory": True},
        NO_REST,
        expected={"outcome": "match"},
        prepare=_replayable("match"),
    ),
    _scenario(
        "machine-replay-environment-differs",
        "empty",
        "report_replay",
        {"as_directory": False},
        NO_REST,
        expected={"outcome": "environment_differs"},
        prepare=_replayable("environment_differs"),
    ),
    _scenario(
        "machine-replay-mismatch",
        "empty",
        "report_replay",
        {"as_directory": False},
        NO_REST,
        expected={"outcome": "mismatch", "recipe_hash_matches": False},
        prepare=_replayable("mismatch"),
    ),
    _scenario(
        "machine-replay-a-variant-with-no-recorded-plan",
        "empty",
        "report_replay",
        {"as_directory": False},
        NO_REST,
        expected={"outcome": "mismatch", "recipe_hash_matches": True},
        prepare=_replayable("missing-plan"),
    ),
    _scenario(
        "machine-replay-a-newer-report",
        "empty",
        "report_replay",
        {"as_directory": False},
        NO_REST,
        refusal="EXPORT_REPORT_VERSION_UNSUPPORTED",
        prepare=_replayable("newer"),
    ),
    _scenario(
        "machine-replay-not-a-report",
        "empty",
        "report_replay",
        {"as_directory": False},
        NO_REST,
        refusal="EXPORT_REPORT_UNREADABLE",
        prepare=_replayable("unreadable"),
    ),
    _scenario(
        "machine-backup-writes-a-verifiable-copy",
        "promoted",
        "workspace_backup",
        {"destination": "fresh"},
        NO_REST,
        expected={"path_is_destination": True},
    ),
    _scenario(
        "machine-backup-into-an-occupied-directory",
        "promoted",
        "workspace_backup",
        {"destination": "occupied"},
        NO_REST,
        refusal="BACKUP_DESTINATION_REFUSED",
    ),
    _scenario(
        "machine-backup-inside-the-workspace",
        "promoted",
        "workspace_backup",
        {"destination": "inside"},
        NO_REST,
        refusal="BACKUP_DESTINATION_REFUSED",
    ),
    _scenario(
        "machine-verify-the-workspace",
        "promoted",
        "workspace_verify",
        {"target": "own"},
        NO_REST,
        expected={"ok": True, "subject": "workspace"},
    ),
    _scenario(
        "machine-verify-an-intact-backup",
        "promoted",
        "workspace_verify",
        {"target": "backup"},
        NO_REST,
        expected={"ok": True, "subject": "backup"},
        prepare=_backed_up,
    ),
    _scenario(
        "machine-verify-a-backup-with-a-changed-blob",
        "promoted",
        "workspace_verify",
        {"target": "backup"},
        NO_REST,
        expected={"ok": False},
        prepare=_backed_up_with_a_changed_blob,
    ),
    _scenario(
        "machine-verify-a-backup-with-a-missing-blob",
        "promoted",
        "workspace_verify",
        {"target": "backup"},
        NO_REST,
        expected={"ok": False},
        prepare=_backed_up_with_a_missing_blob,
    ),
    _scenario(
        "machine-verify-a-backup-with-a-stray-file",
        "promoted",
        "workspace_verify",
        {"target": "backup"},
        NO_REST,
        expected={"ok": False},
        prepare=_backed_up_with_a_stray_file,
    ),
    _scenario(
        "machine-verify-a-backup-with-an-unreadable-manifest",
        "promoted",
        "workspace_verify",
        {"target": "backup"},
        NO_REST,
        refusal="BACKUP_VERIFICATION_FAILED",
        prepare=_backed_up_with_an_unreadable_manifest,
    ),
    _scenario(
        "machine-verify-neither-a-backup-nor-a-workspace",
        "promoted",
        "workspace_verify",
        {"target": "empty"},
        NO_REST,
        refusal="NOT_A_WORKSPACE",
    ),
    _scenario(
        "machine-check-the-workspace",
        "promoted",
        "workspace_check",
        {"target": "own"},
        SDK_CLI,
        expected={"outcome": "current", "opens": True},
    ),
    _scenario(
        "machine-check-a-drifted-workspace",
        "empty",
        "workspace_check",
        {"target": "drifted"},
        SDK_CLI,
        expected={"outcome": "recoverable", "opens": False},
        prepare=_with_a_drifted_workspace,
    ),
    _scenario(
        "machine-recover-a-drifted-workspace",
        "empty",
        "workspace_recover",
        {"target": "drifted", "destination": "fresh"},
        SDK_CLI,
        expected={"source_format_version": 37},
        prepare=_with_a_drifted_workspace,
    ),
    _scenario(
        "machine-recover-a-workspace-that-opens",
        "promoted",
        "workspace_recover",
        {"target": "own", "destination": "fresh"},
        SDK_CLI,
        refusal="WORKSPACE_RECOVERY_NOT_NEEDED",
    ),
    _scenario(
        "machine-restore-a-backup",
        "promoted",
        "workspace_restore",
        {"backup": "valid", "destination": "fresh"},
        NO_REST,
        expected={"path_is_destination": True, "bytes_match_backup": True},
        prepare=_backed_up,
    ),
    _scenario(
        "machine-restore-a-tampered-backup",
        "promoted",
        "workspace_restore",
        {"backup": "valid", "destination": "fresh"},
        NO_REST,
        refusal="BACKUP_VERIFICATION_FAILED",
        prepare=_backed_up_with_a_changed_blob,
    ),
    _scenario(
        "machine-restore-the-rest-of-a-tampered-backup",
        "promoted",
        "workspace_restore",
        {"backup": "valid", "destination": "fresh", "partial": True},
        NO_REST,
        expected={"path_is_destination": True, "bytes_match_backup": False},
        prepare=_backed_up_with_a_changed_blob,
    ),
    _scenario(
        "machine-restore-a-backup-taken-without-an-image",
        "promoted",
        "workspace_restore",
        {"backup": "valid", "destination": "fresh"},
        NO_REST,
        refusal="BACKUP_VERIFICATION_FAILED",
        prepare=_without_an_image,
    ),
    _scenario(
        "machine-restore-the-rest-of-a-backup-taken-without-an-image",
        "promoted",
        "workspace_restore",
        {"backup": "valid", "destination": "fresh", "partial": True},
        NO_REST,
        expected={"path_is_destination": True, "bytes_match_backup": True},
        prepare=_without_an_image,
    ),
    _scenario(
        "machine-restore-into-an-occupied-directory",
        "promoted",
        "workspace_restore",
        {"backup": "valid", "destination": "occupied"},
        NO_REST,
        refusal="RESTORE_DESTINATION_REFUSED",
        prepare=_backed_up,
    ),
    _scenario(
        "machine-restore-into-the-backup",
        "promoted",
        "workspace_restore",
        {"backup": "valid", "destination": "inside-backup"},
        NO_REST,
        refusal="RESTORE_DESTINATION_REFUSED",
        prepare=_backed_up,
    ),
    _scenario(
        "machine-restore-something-that-is-not-a-backup",
        "promoted",
        "workspace_restore",
        {"backup": "empty", "destination": "fresh"},
        NO_REST,
        refusal="BACKUP_VERIFICATION_FAILED",
    ),
    _scenario(
        "machine-init-a-missing-directory",
        "empty",
        "workspace_init",
        {"target": "fresh", "name": None},
        NO_REST,
        expected={"name": "new-ws", "path_is_target": True},
    ),
    _scenario(
        "machine-init-an-empty-directory-with-a-name",
        "empty",
        "workspace_init",
        {"target": "empty", "name": "datasets"},
        NO_REST,
        expected={"name": "datasets", "path_is_target": True},
    ),
    _scenario(
        "machine-init-over-something-else",
        "empty",
        "workspace_init",
        {"target": "occupied", "name": None},
        SDK_MCP,
        refusal="WORKSPACE_NOT_EMPTY",
    ),
    _scenario(
        "machine-init-over-a-workspace",
        "empty",
        "workspace_init",
        {"target": "existing", "name": None},
        SDK_MCP,
        refusal="WORKSPACE_ALREADY_EXISTS",
    ),
    _scenario(
        "machine-token-create",
        "empty",
        "token_create",
        {"name": "ci"},
        SDK_CLI,
        expected={"name": "ci", "revoked": False, "secret_in_listing": False},
    ),
    _scenario(
        "machine-token-create-beside-others",
        "empty",
        "token_create",
        {"name": "deploy"},
        SDK_CLI,
        expected={"name": "deploy"},
        prepare=_with_tokens,
    ),
    _scenario(
        "machine-token-create-name-taken-ignoring-case",
        "empty",
        "token_create",
        {"name": "CI"},
        SDK_CLI,
        refusal="TOKEN_NAME_TAKEN",
        prepare=_with_tokens,
    ),
    _scenario(
        "machine-token-create-a-blank-name",
        "empty",
        "token_create",
        {"name": "   "},
        SDK_CLI,
        refusal="INVALID_NAME",
    ),
    _scenario(
        "machine-token-list-holds-metadata-only",
        "empty",
        "token_list",
        {},
        SDK_CLI,
        expected={"total": 2},
        prepare=_with_tokens,
    ),
    _scenario(
        "machine-token-list-of-a-workspace-with-none",
        "empty",
        "token_list",
        {},
        SDK_CLI,
        expected={"total": 0, "tokens": []},
    ),
    _scenario(
        "machine-token-revoke",
        "empty",
        "token_revoke",
        {"name": "ci", "confirm": True},
        SDK_CLI,
        prepare=_with_tokens,
        expected={
            "token": {"name": "ci", "revoked": True},
            "tokens": [{"name": "ci", "revoked": True}, {"name": "ops", "revoked": True}],
        },
    ),
    _scenario(
        "machine-token-revoke-by-name-ignoring-case",
        "empty",
        "token_revoke",
        {"name": "CI", "confirm": True},
        SDK_CLI,
        prepare=_with_tokens,
        expected={
            "token": {"name": "ci", "revoked": True},
            "tokens": [{"name": "ci", "revoked": True}, {"name": "ops", "revoked": True}],
        },
    ),
    _scenario(
        "machine-token-revoke-twice-is-a-no-op",
        "empty",
        "token_revoke",
        {"name": "ops", "confirm": True},
        SDK_CLI,
        prepare=_with_tokens,
        expected={
            "token": {"name": "ops", "revoked": True},
            "tokens": [{"name": "ci", "revoked": False}, {"name": "ops", "revoked": True}],
        },
    ),
    _scenario(
        "machine-token-revoke-without-confirmation",
        "empty",
        "token_revoke",
        {"name": "ci", "confirm": False},
        SDK_CLI,
        refusal="CONFIRMATION_REQUIRED",
        prepare=_with_tokens,
    ),
    _scenario(
        "machine-token-revoke-unknown",
        "empty",
        "token_revoke",
        {"name": "ghost", "confirm": True},
        ("sdk",),
        refusal="TOKEN_NOT_FOUND",
        prepare=_with_tokens,
    ),
)


def _inspect_source(surface: Any, source: str, lossy: bool) -> Path:
    return write_coco_source(surface.scratch / "dataset", lossy=lossy)


def _sdk_import_plan(self: Any, source: str, lossy: bool, project: str) -> Outcome:
    directory = _inspect_source(self, source, lossy)

    def act() -> Outcome:
        with _workspace(self.world.root) as ws:
            resolved = ProjectService(ws).resolve(project)
            plan = ImportService(ws).inspect(
                resolved.id, registry.pick_importer(registry.importers(), source), directory
            )
        return _inspect_fields(self, plain(wire.import_plan(plan)), self.world)

    return _attempt(self, act)


class SdkVerbs:
    def import_inspect(self: Any, source: str, *, lossy: bool, project: str) -> Outcome:
        return _sdk_import_plan(self, source, lossy, project)

    def report_replay(self: Any, *, as_directory: bool) -> Outcome:
        path = _report_target(self.world, as_directory)
        if path.is_dir():
            path = path / EXPORT_REPORT_FILENAME

        def act() -> Outcome:
            result = replay_report(path.read_bytes(), preprocessing_registry.drivers())
            return _replay_fields(self, plain(wire.export_replay(result)))

        return _attempt(self, act)

    def workspace_backup(self: Any, *, destination: str) -> Outcome:
        target = _backup_target(self, destination)

        def act() -> Outcome:
            summary = WorkspaceService.backups().backup(self.world.root, target)
            return _summary_fields(
                self, plain(wire.backup_summary(summary)), target, _backup_readback(target)
            )

        return _attempt(self, act)

    def workspace_verify(self: Any, *, target: str) -> Outcome:
        path = _path(self.world, self.scratch, target)

        def act() -> Outcome:
            return _verification_outcome(
                self, _verification(WorkspaceService.backups().verify(path))
            )

        return _attempt(self, act)

    def workspace_restore(
        self: Any, *, backup: str, destination: str, partial: bool = False
    ) -> Outcome:
        source = _path(self.world, self.scratch, "empty" if backup == "empty" else "backup")
        target = _destination(self.world, self.scratch, destination)

        def act() -> Outcome:
            summary = WorkspaceService.backups().restore(source, target, partial=partial)
            return _restore_fields(self, plain(wire.restore_summary(summary)), target, source)

        return _attempt(self, act)

    def workspace_check(self: Any, *, target: str) -> Outcome:
        path = _recoverable(self.world, target)

        def act() -> Outcome:
            report = WorkspaceService.backups().check(path)
            return _check_fields(self, plain(wire.workspace_check(report)), path)

        return _attempt(self, act)

    def workspace_recover(self: Any, *, target: str, destination: str) -> Outcome:
        source = _recoverable(self.world, target)
        out = _destination(self.world, self.scratch, destination)

        def act() -> Outcome:
            summary = WorkspaceService.backups().recover(source, out)
            return _recovery_fields(self, plain(wire.recovery_summary(summary)), out)

        return _attempt(self, act)

    def workspace_init(self: Any, *, target: str, name: str | None) -> Outcome:
        path = _init_target(self.world, self.scratch, target)

        def act() -> Outcome:
            workspace = WorkspaceService.init(path, name=name)
            try:
                made = workspace.workspace.name
                at = workspace.root
            finally:
                workspace.close()
            return _init_fields(made, at == path.resolve(), path)

        return _attempt(self, act)

    def token_create(self: Any, *, name: str) -> Outcome:
        def act() -> Outcome:
            with _workspace(self.world.root) as ws:
                issued = TokenService(ws).create(name)
            document = {**plain(wire.token(issued.token)), "secret": issued.secret}
            return _token_fields(document, self.world)

        return _attempt(self, act)

    def token_list(self) -> Outcome:
        def act() -> Outcome:
            with _workspace(self.world.root) as ws:
                page = plain(wire.page([wire.token(t) for t in TokenService(ws).list()]))
            return _list_fields(page)

        return _attempt(self, act)

    def token_revoke(self: Any, *, name: str, confirm: bool) -> Outcome:
        def act() -> Outcome:
            with _workspace(self.world.root) as ws:
                tokens = TokenService(ws)
                tokens.revoke(tokens.get_by_name(name).id, confirm=confirm)
            return _revoked_outcome(self.world, name)

        outcome = _attempt(self, act)
        if "refused" in outcome:
            outcome["after"] = _tokens_state(self.world)
        return outcome


def _backup_target(surface: Any, kind: str) -> Path:
    if kind == "fresh":
        return surface.scratch / "backup-out"
    if kind == "occupied":
        (surface.scratch / "occupied").mkdir()
        (surface.scratch / "occupied" / "keep.txt").write_text("mine", encoding="utf-8")
        return surface.scratch / "occupied"
    if kind == "inside":
        return surface.world.root / "backup-inside"
    raise AssertionError(kind)


def _init_target(world: World, scratch: Path, kind: str) -> Path:
    if kind == "fresh":
        return scratch / "new-ws"
    if kind == "empty":
        (scratch / "new-ws").mkdir()
        return scratch / "new-ws"
    if kind == "occupied":
        (scratch / "new-ws").mkdir()
        (scratch / "new-ws" / "keep.txt").write_text("mine", encoding="utf-8")
        return scratch / "new-ws"
    if kind == "existing":
        return world.root
    raise AssertionError(kind)


def _init_fields(made: str, at_target: bool, path: Path) -> Outcome:
    with _workspace(path) as workspace:
        stored = workspace.workspace.name
        projects = len(ProjectService(workspace).list())
    return ok(name=made, stored_name=stored, path_is_target=at_target, projects=projects)


class RestVerbs:
    pass


class CliVerbs:
    def import_inspect(self: Any, source: str, *, lossy: bool, project: str) -> Outcome:
        directory = _inspect_source(self, source, lossy)
        result = _invoke(
            "import",
            source,
            str(directory),
            "--project",
            project,
            "--dry-run",
            "--json",
            "--workspace",
            str(self.world.root),
        )
        # --dry-run exits 1 with the plan when the commit would be refused; the plan is the answer.
        return _cli_fold(
            self,
            result,
            lambda doc: _inspect_fields(self, doc, self.world),
            exits=(0, 1),
        )

    def report_replay(self: Any, *, as_directory: bool) -> Outcome:
        path = _report_target(self.world, as_directory)
        result = _invoke("recipe", "replay", str(path), "--json")
        # Exits 1 on a mismatch with the replay document printed; the document is the answer.
        return _cli_fold(self, result, lambda doc: _replay_fields(self, doc), exits=(0, 1))

    def workspace_backup(self: Any, *, destination: str) -> Outcome:
        target = _backup_target(self, destination)
        result = _invoke(
            "workspace", "backup", str(target), "--json", "--workspace", str(self.world.root)
        )
        return _cli_fold(
            self,
            result,
            lambda doc: _summary_fields(self, doc, target, _backup_readback(target)),
        )

    def workspace_verify(self: Any, *, target: str) -> Outcome:
        path = _path(self.world, self.scratch, target)
        argv = [] if target == "own" else [str(path)]
        result = _invoke(
            "workspace", "verify", *argv, "--json", "--workspace", str(self.world.root)
        )
        # Exits 1 when anything does not match, with the verification printed.
        return _cli_fold(self, result, lambda doc: _verification_outcome(self, doc), exits=(0, 1))

    def workspace_restore(
        self: Any, *, backup: str, destination: str, partial: bool = False
    ) -> Outcome:
        source = _path(self.world, self.scratch, "empty" if backup == "empty" else "backup")
        target = _destination(self.world, self.scratch, destination)
        flags = ["--partial"] if partial else []
        result = _invoke("workspace", "restore", str(source), str(target), *flags, "--json")
        return _cli_fold(self, result, lambda doc: _restore_fields(self, doc, target, source))

    def workspace_check(self: Any, *, target: str) -> Outcome:
        path = _recoverable(self.world, target)
        result = _invoke("workspace", "check", str(path), "--json")
        # Exits 1 when the workspace does not open, with the report printed.
        return _cli_fold(self, result, lambda doc: _check_fields(self, doc, path), exits=(0, 1))

    def workspace_recover(self: Any, *, target: str, destination: str) -> Outcome:
        source = _recoverable(self.world, target)
        out = _destination(self.world, self.scratch, destination)
        result = _invoke("workspace", "recover", str(source), str(out), "--json")
        return _cli_fold(self, result, lambda doc: _recovery_fields(self, doc, out))

    def workspace_init(self: Any, *, target: str, name: str | None) -> Outcome:
        path = _init_target(self.world, self.scratch, target)
        flags = [] if name is None else ["--name", name]
        result = _invoke("init", str(path), *flags)
        assert result.exit_code == 0, result.output
        return _init_fields(_stored(path), Path(result.stdout.strip()) == path.resolve(), path)

    def token_create(self: Any, *, name: str) -> Outcome:
        result = _invoke(
            "token", "create", "--name", name, "--json", "--workspace", str(self.world.root)
        )
        return _cli_fold(self, result, lambda doc: _token_fields(doc, self.world))

    def token_list(self) -> Outcome:
        result = _invoke("token", "list", "--json", "--workspace", str(self.world.root))
        return _cli_fold(self, result, _list_fields)

    def token_revoke(self: Any, *, name: str, confirm: bool) -> Outcome:
        argv = ["token", "revoke", name, "--workspace", str(self.world.root)]
        if confirm:
            result = _invoke(*argv, "--yes")
            assert result.exit_code == 0, result.output
            return _revoked_outcome(self.world, name)
        result = _invoke(*argv, input="n\n")
        # The CLI asks where the kernel asks for ConfirmationRequired; a "no" aborts the command.
        assert result.exit_code == 1 and "Aborted" in result.output, result.output
        return _declined("CONFIRMATION_REQUIRED", self.world)


def _stored(path: Path) -> str:
    with _workspace(path) as workspace:
        return workspace.workspace.name


class McpVerbs:
    def import_inspect(self: Any, source: str, *, lossy: bool, project: str) -> Outcome:
        directory = _inspect_source(self, source, lossy)
        return self._fold(
            "inspect_import",
            lambda doc: _inspect_fields(self, doc, self.world),
            project=project,
            format=source,
            path=str(directory),
        )

    def report_replay(self: Any, *, as_directory: bool) -> Outcome:
        path = _report_target(self.world, as_directory)
        return self._fold(
            "replay_export_report", lambda doc: _replay_fields(self, doc), report=str(path)
        )

    def workspace_backup(self: Any, *, destination: str) -> Outcome:
        target = _backup_target(self, destination)
        return self._fold(
            "backup_workspace",
            lambda doc: _summary_fields(self, doc, target, _backup_readback(target)),
            destination=str(target),
        )

    def workspace_verify(self: Any, *, target: str) -> Outcome:
        path = _path(self.world, self.scratch, target)
        arguments = {} if target == "own" else {"path": str(path)}
        return self._fold(
            "verify_workspace", lambda doc: _verification_outcome(self, doc), **arguments
        )

    def workspace_restore(
        self: Any, *, backup: str, destination: str, partial: bool = False
    ) -> Outcome:
        source = _path(self.world, self.scratch, "empty" if backup == "empty" else "backup")
        target = _destination(self.world, self.scratch, destination)
        return self._fold(
            "restore_workspace",
            lambda doc: _restore_fields(self, doc, target, source),
            backup=str(source),
            destination=str(target),
            partial=partial,
        )

    def workspace_init(self: Any, *, target: str, name: str | None) -> Outcome:
        path = _init_target(self.world, self.scratch, target)
        arguments = {} if name is None else {"name": name}
        previous = os.environ.get("VISIONSET_WORKSPACE")
        os.environ["VISIONSET_WORKSPACE"] = str(path)
        try:
            result = mcp_call("init_workspace", **arguments)
        finally:
            if previous is None:
                del os.environ["VISIONSET_WORKSPACE"]
            else:
                os.environ["VISIONSET_WORKSPACE"] = previous
        assert not result.is_error, result.content
        body = result.structured_content
        assert body is not None
        if "error" in body:
            return _envelope(body, self.names)
        return _init_fields(body["name"], Path(body["path"]) == path.resolve(), path)
