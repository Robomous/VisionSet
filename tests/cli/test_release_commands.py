"""``visionset release`` — publishing, and the command whose exit code is the answer."""

from __future__ import annotations

import json
import re
from io import BytesIO
from pathlib import Path

import pytest
from tests.cli._flow import (
    ok,
    payload,
    plain,
    promoted_project,
    published_release,
    run,
    schemad_project,
    workspace,
)

from visionset.kernel import WorkspaceCorrupt
from visionset.kernel.domain import (
    Annotation,
    Asset,
    AssetProgress,
    BboxGeometry,
    GeometryType,
    LabelClass,
)
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    AnnotationService,
    BatchService,
    DatasetService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
)


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def _manifest_blob(root: Path, name: str, tag: str) -> Path:
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name(name)
        dataset = ProjectService(service).get_dataset(project.id)
        release = ReleaseService(service).get_by_tag(dataset.id, tag)
        digest = release.manifest_hash
    # The blob store's own sharding, ``<root>/<hash[:2]>/<hash[2:4]>/<hash>``.
    return root / "blobs" / digest[:2] / digest[2:4] / digest


def _schema_incompatible_project(root: Path) -> str:
    with WorkspaceService.open(root) as service:
        projects = ProjectService(service)
        schemas = SchemaService(service)
        batches = BatchService(service)
        jobs = JobService(service)
        annotations = AnnotationService(service)
        datasets = DatasetService(service)
        project = projects.create("schema-incompatible")
        sign = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
        car = LabelClass(name="car", geometries=(GeometryType.BBOX,))
        schemas.create_version(project.id, [sign, car])
        content_hash = service.blob_store.put(BytesIO(b"schema-incompatible"))
        with service.unit_of_work() as uow:
            asset = uow.assets.add(
                Asset(
                    project_id=project.id,
                    content_hash=content_hash,
                    uri="/tmp/schema-incompatible.png",
                    width=640,
                    height=480,
                )
            )
        batch = batches.create(project.id, "v1 work", [asset.id])
        batches.approve(batch.id)
        (job,) = batches.jobs(batch.id)
        batches.start(batch.id)
        jobs.start(job.id)
        schemas.create_version(project.id, [sign], allow_destructive=True)
        annotations.add(
            job.id,
            [
                Annotation(
                    asset_id=asset.id,
                    label_class="car",
                    schema_version=1,
                    geometry=BboxGeometry(x=1, y=2, width=30, height=40),
                    provenance="human",
                )
            ],
        )
        jobs.complete(job.id)
        batches.complete(batch.id)
        datasets.promote(batch.id)
    return project.name


def _unreviewed_correction(root: Path, name: str) -> None:
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name(name)
        batches = BatchService(service)
        parent = next(batch for batch in batches.list(project.id) if batch.parent_batch_id is None)
        correction = batches.create_correction(parent.id, "fixes")
        batches.approve(correction.id)
        batches.start(correction.id)
        (job,) = batches.jobs(correction.id)
        JobService(service).start(job.id)
        JobService(service).mark(job.id, parent.asset_ids[0], AssetProgress.SKIPPED)


def _emptied_correction(root: Path) -> str:
    """A promoted labeled asset whose only label an open correction deleted."""
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).create("emptied")
        SchemaService(service).create_version(
            project.id, [LabelClass(name="sign", geometries=(GeometryType.BBOX,))]
        )
        batches = BatchService(service)
        jobs = JobService(service)
        annotations = AnnotationService(service)
        content_hash = service.blob_store.put(BytesIO(b"emptied"))
        with service.unit_of_work() as uow:
            asset = uow.assets.add(
                Asset(
                    project_id=project.id,
                    content_hash=content_hash,
                    uri="/tmp/emptied.png",
                    width=640,
                    height=480,
                )
            )
        batch = batches.create(project.id, "first", [asset.id])
        batches.approve(batch.id)
        (job,) = batches.jobs(batch.id)
        batches.start(batch.id)
        jobs.start(job.id)
        annotations.add(
            job.id,
            [
                Annotation(
                    asset_id=asset.id,
                    label_class="sign",
                    schema_version=1,
                    geometry=BboxGeometry(x=1, y=2, width=30, height=40),
                    provenance="human",
                )
            ],
        )
        jobs.complete(job.id)
        batches.complete(batch.id)
        DatasetService(service).promote(batch.id)
        correction = batches.create_correction(batch.id, "fixes")
        batches.approve(correction.id)
        batches.start(correction.id)
        (fix,) = batches.jobs(correction.id)
        jobs.start(fix.id)
        (label,) = annotations.for_asset(fix.id, asset.id)
        annotations.delete(fix.id, [label.id])
    return project.name


# --- publish -----------------------------------------------------------------


def test_publish_freezes_the_trunk(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    document = payload(root, "release", "publish", "--tag", "v1.0", "-p", name)
    assert document["tag"] == "v1.0"
    assert document["asset_count"] == 6
    assert document["schema_version"] == 1


def test_a_release_of_a_cli_driven_batch_carries_no_annotations(root: Path, tmp_path: Path) -> None:
    # Said out loud rather than hidden: ``job mark --progress annotated`` records
    # that somebody labeled an asset and writes no label. The manifest
    # is honest about it.
    name = promoted_project(root, tmp_path)
    assert payload(root, "release", "publish", "--tag", "v1.0", "-p", name)["annotation_count"] == 0


def test_publishing_over_unreviewed_correction_work_exits_one_until_allowed(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    ok(root, "release", "publish", "--tag", "v0", "-p", name)
    _unreviewed_correction(root, name)

    result = run(root, "release", "publish", "--tag", "v1.0", "-p", name)

    assert result.exit_code == 1, result.output
    assert "unreviewed work" in plain(result.stderr)
    assert "--allow-unreviewed" in plain(result.stderr)
    listing = ok(root, "release", "list", "-p", name)
    assert "v1.0" not in listing

    consented = payload(
        root, "release", "publish", "--tag", "v1.0", "-p", name, "--allow-unreviewed"
    )
    assert consented["tag"] == "v1.0"
    assert consented["unreviewed_asset_count"] >= 1
    said = run(root, "release", "publish", "--tag", "v1.1", "-p", name, "--allow-unreviewed")
    assert said.exit_code == 0, said.output
    assert "Consented to unreviewed work on" in plain(said.stderr)


def test_publishing_over_a_member_emptied_in_an_open_batch_exits_one_even_when_allowed(
    root: Path,
) -> None:
    name = _emptied_correction(root)

    said = run(root, "release", "publish", "--tag", "v1", "-p", name, "--allow-unreviewed")
    assert said.exit_code == 1, said.output
    assert "no flag" in plain(said.stderr)

    result = run(
        root, "release", "publish", "--tag", "v1", "-p", name, "--allow-unreviewed", "--json"
    )
    assert result.exit_code == 1, result.output
    refused = json.loads(result.stdout)["error"]
    assert refused["code"] == "RELEASE_HAS_DELETED_LABELS"
    assert refused["detail"]["asset_total"] == 1
    assert "v1" not in ok(root, "release", "list", "-p", name)


def test_publishing_an_empty_trunk_exits_one(root: Path, tmp_path: Path) -> None:
    name = schemad_project(root, tmp_path)
    result = run(root, "release", "publish", "--tag", "v1.0", "-p", name)
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


def test_publishing_content_outside_the_active_schema_exits_one_with_a_remedy(root: Path) -> None:
    name = _schema_incompatible_project(root)

    result = run(root, "release", "publish", "--tag", "v1.0", "-p", name)

    assert result.exit_code == 1, result.output
    assert "Reconcile the annotations or restore a compatible active schema." in result.stderr


def test_a_repeated_tag_exits_one(root: Path, tmp_path: Path) -> None:
    # A release is never edited, so the remedy named in the refusal is a new tag.
    name = published_release(root, tmp_path)
    assert run(root, "release", "publish", "--tag", "v1.0", "-p", name).exit_code == 1


def test_a_tag_is_case_sensitive(root: Path, tmp_path: Path) -> None:
    # The opposite rule to a project name, which is why both live in the kernel.
    name = published_release(root, tmp_path)
    assert run(root, "release", "publish", "--tag", "V1.0", "-p", name).exit_code == 0


# --- the split ---------------------------------------------------------------


def test_split_is_stored_on_the_release(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    document = payload(
        root, "release", "publish", "--tag", "v1.0", "-p", name, "--split", "0.5,0.25,0.25"
    )
    assert document["split"] == {
        "train": 0.5,
        "val": 0.25,
        "test": 0.25,
        "seed": 0,
        "group_by": None,
        "block_size": None,
    }


def test_group_by_reaches_the_recipe(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    document = payload(
        root,
        "release",
        "publish",
        "--tag",
        "v1.0",
        "-p",
        name,
        "--split",
        "0.7,0.15,0.15",
        "--group-by",
        "group_label",
    )
    assert document["split"]["group_by"] == "group_label"


def test_a_group_by_without_a_split_exits_two_naming_split(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root, "release", "publish", "--tag", "v1.0", "-p", name, "--group-by", "group_label"
    )
    assert result.exit_code == 2, result.output
    assert "hasnoeffectwithoutsplit" in re.sub(r"\x1b\[[0-9;]*m|[^a-z]", "", result.output)


def test_an_unknown_group_by_exits_two(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root,
        "release",
        "publish",
        "--tag",
        "v1.0",
        "-p",
        name,
        "--split",
        "0.7,0.15,0.15",
        "--group-by",
        "scene",
    )
    assert result.exit_code == 2, result.output


def test_a_sequence_split_needs_a_block_size(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    publish = ("release", "publish", "--tag", "v1.0", "-p", name, "--split", "0.7,0.15,0.15")
    result = run(root, *publish, "--group-by", "sequence", "--json")
    assert result.exit_code == 1, result.output
    refused = json.loads(result.stdout)["error"]
    assert refused["code"] == "VALIDATION_ERROR"
    assert "block_size" in refused["message"]


def test_a_block_size_without_a_split_exits_two(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "publish", "--tag", "v1.0", "-p", name, "--block-size", "5")
    assert result.exit_code == 2, result.output


def test_a_sequence_split_over_stills_is_refused_with_its_code(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root,
        "release",
        "publish",
        "--tag",
        "v1.0",
        "-p",
        name,
        "--split",
        "0.7,0.15,0.15",
        "--group-by",
        "sequence",
        "--block-size",
        "5",
        "--json",
    )
    assert result.exit_code != 0
    assert "SEQUENCE_SPLIT_REFUSED" in result.output


def test_seed_reaches_the_recipe(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    document = payload(
        root,
        "release",
        "publish",
        "--tag",
        "v1.0",
        "-p",
        name,
        "--split",
        "0.7,0.15,0.15",
        "--seed",
        "42",
    )
    assert document["split"]["seed"] == 42


@pytest.mark.parametrize("seed", ["0", "42"])
def test_a_seed_without_a_split_exits_two_naming_split(
    root: Path, tmp_path: Path, seed: str
) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "publish", "--tag", "v1.0", "-p", name, "--seed", seed)
    assert result.exit_code == 2, result.output
    assert "hasnoeffectwithoutsplit" in re.sub(r"\x1b\[[0-9;]*m|[^a-z]", "", result.output)


def test_no_split_leaves_it_null(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    assert payload(root, "release", "publish", "--tag", "v1.0", "-p", name)["split"] is None


@pytest.mark.parametrize(
    ("value", "why"),
    [
        ("0.5,0.5", "too few"),
        ("0.5,0.25,0.15,0.1", "too many"),
        ("a,b,c", "not numbers"),
    ],
)
def test_a_malformed_split_exits_two(root: Path, tmp_path: Path, value: str, why: str) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "publish", "--tag", "v1.0", "-p", name, "--split", value)
    assert result.exit_code == 2, f"{why}: {result.output}"


def test_a_split_that_does_not_add_up_is_the_validation_error_rest_answers(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root, "release", "publish", "--tag", "v1.0", "-p", name, "--split", "0.5,0.5,0.5", "--json"
    )
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "VALIDATION_ERROR"


# --- list --------------------------------------------------------------------


def test_list_leads_with_the_id(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    rows = ok(root, "release", "list", "-p", name).splitlines()
    assert rows[0].split() == ["ID", "TAG", "ASSETS", "ANNOTATIONS", "SCHEMA", "CREATED"]
    assert rows[1].split()[1] == "v1.0"


def test_an_empty_listing_still_prints_its_header(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "list", "-p", name)
    assert len(result.stdout.splitlines()) == 1
    assert "published no releases" in result.stderr


def test_list_json_is_the_envelope(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    document = payload(root, "release", "list", "-p", name)
    assert document["total"] == 1
    assert document["items"][0]["tag"] == "v1.0"


# --- verify: the exit code is the answer -------------------------------------


def test_verify_exits_zero_when_the_release_is_intact(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    result = run(root, "release", "verify", "v1.0", "-p", name)
    assert result.exit_code == 0, result.output
    assert "verifies" in result.stderr


def test_verify_json_carries_the_derived_ok(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    document = payload(root, "release", "verify", "v1.0", "-p", name)
    assert document["ok"] is True
    assert document["checked"] == 6


def test_verify_exits_one_when_the_manifest_has_been_altered(root: Path, tmp_path: Path) -> None:
    # Not a refusal — the check ran and the answer is no. Exit 1 is what lets
    # ``verify && train.sh`` mean something.
    name = published_release(root, tmp_path)
    _manifest_blob(root, name, "v1.0").write_bytes(b"{}")
    result = run(root, "release", "verify", "v1.0", "-p", name)
    assert result.exit_code == 1, result.output
    assert "does not match its hash" in result.stderr


def test_verify_json_still_prints_when_the_answer_is_no(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    _manifest_blob(root, name, "v1.0").write_bytes(b"{}")
    result = run(root, "release", "verify", "v1.0", "-p", name, "--json")
    assert result.exit_code == 1, result.output
    assert '"ok": false' in result.stdout


def test_an_unknown_tag_exits_one(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    result = run(root, "release", "verify", "v9.9", "-p", name)
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


def test_publishing_a_dataset_with_no_annotations_warns_on_stderr_and_still_prints_the_id(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)

    result = run(root, "release", "publish", "--tag", "bare", "--project", name)

    assert result.exit_code == 0, result.output
    assert "no annotations" in result.stderr
    assert re.fullmatch(r"[0-9a-f-]{36}", result.stdout.strip())


def test_split_report_prints_the_folds_and_their_classes(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    ok(root, "release", "publish", "--tag", "cut", "-p", name, "--split", "0.5,0.25,0.25")
    result = run(root, "release", "split-report", "cut", "-p", name)
    assert result.exit_code == 0, result.output
    assert "FOLD" in result.stdout and "REQUESTED" in result.stdout
    for fold in ("train", "val", "test"):
        assert fold in result.stdout


def test_split_report_json_is_the_wire_shape(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    ok(root, "release", "publish", "--tag", "cut", "-p", name, "--split", "0.5,0.25,0.25")
    document = payload(root, "release", "split-report", "cut", "-p", name)
    assert document["recipe"]["train"] == 0.5
    assert document["assets"] == 6
    assert sum(document[fold]["assets"] for fold in ("train", "val", "test")) == 6
    assert document["warnings"] == []


def test_split_report_shows_a_groups_column_only_for_a_grouped_recipe(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    ok(root, "release", "publish", "--tag", "plain", "-p", name, "--split", "0.5,0.25,0.25")
    grouping = ("--split", "0.5,0.25,0.25", "--group-by", "group_label")
    ok(root, "release", "publish", "--tag", "grouped", "-p", name, *grouping)
    assert "GROUPS" not in run(root, "release", "split-report", "plain", "-p", name).stdout
    assert "GROUPS" in run(root, "release", "split-report", "grouped", "-p", name).stdout
    document = payload(root, "release", "split-report", "grouped", "-p", name)
    assert [document[fold]["groups"] for fold in ("train", "val", "test")] == [0, 0, 0]


def test_split_report_of_a_release_without_a_recipe_exits_one(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    result = run(root, "release", "split-report", "v1.0", "-p", name)
    assert result.exit_code == 1, result.output
    assert "split recipe" in result.stderr


def test_publishing_a_cut_with_a_warning_prints_it_on_stderr_and_still_publishes(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root,
        "release",
        "publish",
        "--tag",
        "grouped",
        "-p",
        name,
        "--split",
        "0.5,0.25,0.25",
        "--group-by",
        "group_label",
    )
    assert result.exit_code == 0, result.output
    assert "[no_group_labels]" in result.stderr
    assert re.fullmatch(r"[0-9a-f-]{36}", result.stdout.strip())


def test_publishing_a_clean_cut_prints_no_split_warning(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root, "release", "publish", "--tag", "clean", "-p", name, "--split", "0.5,0.25,0.25"
    )
    assert result.exit_code == 0, result.output
    assert "split" not in result.stderr.lower() and "[" not in result.stderr


def test_a_split_report_refusal_is_surfaced_and_the_publish_stays_committed(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = promoted_project(root, tmp_path)

    def broken(self: ReleaseService, release_id: object) -> None:
        raise WorkspaceCorrupt("manifest blob is gone")

    monkeypatch.setattr(ReleaseService, "split_report", broken)
    result = run(
        root, "release", "publish", "--tag", "late", "-p", name, "--split", "0.5,0.25,0.25"
    )

    assert result.exit_code == 1, result.output
    assert "[WORKSPACE_CORRUPT]" in result.stderr
    assert "published and immutable" in result.stderr
    assert re.fullmatch(r"[0-9a-f-]{36}", result.stdout.strip())
    monkeypatch.undo()
    assert payload(root, "release", "list", "-p", name)["items"][0]["tag"] == "late"


def test_a_split_report_refusal_under_json_keeps_the_release_on_stdout(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = promoted_project(root, tmp_path)

    def broken(self: ReleaseService, release_id: object) -> None:
        raise WorkspaceCorrupt("manifest blob is gone")

    monkeypatch.setattr(ReleaseService, "split_report", broken)
    result = run(
        root,
        "release",
        "publish",
        "--tag",
        "late",
        "-p",
        name,
        "--split",
        "0.5,0.25,0.25",
        "--json",
    )

    assert result.exit_code == 1
    assert json.loads(result.stdout)["tag"] == "late"
    assert "[WORKSPACE_CORRUPT]" in result.stderr


def test_a_failure_that_is_not_a_refusal_is_not_swallowed(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = promoted_project(root, tmp_path)

    def broken(self: ReleaseService, release_id: object) -> None:
        raise RuntimeError("report exploded")

    monkeypatch.setattr(ReleaseService, "split_report", broken)
    result = run(
        root, "release", "publish", "--tag", "late", "-p", name, "--split", "0.5,0.25,0.25"
    )

    assert result.exit_code == 1
    assert "published and immutable" not in result.stderr


def test_a_release_without_a_split_recipe_publishes_silently(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "publish", "--tag", "plain", "-p", name)
    assert result.exit_code == 0, result.output
    assert "split" not in result.stderr.lower()


def test_publishing_with_json_prints_no_split_warning(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root,
        "release",
        "publish",
        "--tag",
        "j",
        "-p",
        name,
        "--split",
        "0.5,0.25,0.25",
        "--group-by",
        "group_label",
        "--json",
    )
    assert result.exit_code == 0, result.output
    assert "no_group_labels" not in result.stderr


# --- the split preview --------------------------------------------------------


def _blob_files(root: Path) -> list[str]:
    return sorted(
        str(path.relative_to(root)) for path in (root / "blobs").rglob("*") if path.is_file()
    )


def test_split_preview_prints_a_preview_and_no_release(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)

    result = run(root, "release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")

    assert result.exit_code == 0, result.output
    said = plain(result.output)
    assert "Preview, not a release" in said
    assert "Nothing was stored" in said
    assert "FOLD" in said and "REQUESTED" in said
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", said)


def test_split_preview_json_is_the_wire_shape(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)

    document = payload(
        root, "release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25", "--seed", "3"
    )

    assert set(document) == {
        "dataset_id",
        "project_id",
        "schema_version",
        "asset_count",
        "annotation_count",
        "unreviewed_asset_count",
        "report",
    }
    assert document["asset_count"] == 6
    assert document["unreviewed_asset_count"] == 0
    assert document["report"]["recipe"]["seed"] == 3
    assert not {"id", "tag", "manifest_hash"} & set(document)


def test_split_preview_json_is_what_the_published_split_report_says(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    cut = ("--split", "0.5,0.25,0.25", "--seed", "5", "--group-by", "group_label")
    previewed = payload(root, "release", "split-preview", "-p", name, *cut)

    ok(root, "release", "publish", "--tag", "cut", "-p", name, *cut)

    assert previewed["report"] == payload(root, "release", "split-report", "cut", "-p", name)


def test_split_preview_stores_nothing_and_needs_no_tag(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    before = _blob_files(root)

    ok(root, "release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")

    assert _blob_files(root) == before
    assert payload(root, "release", "list", "-p", name)["total"] == 0
    ok(root, "release", "publish", "--tag", "v1.0", "-p", name)
    ok(root, "release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")
    assert payload(root, "release", "list", "-p", name)["total"] == 1


def test_split_preview_without_a_split_exits_two(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "split-preview", "-p", name)
    assert result.exit_code == 2, result.output


def test_a_group_by_without_a_split_exits_two_on_a_preview(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "split-preview", "-p", name, "--group-by", "group_label")
    assert result.exit_code == 2, result.output


@pytest.mark.parametrize("value", ["0.5,0.5", "0.5,0.25,0.15,0.1", "a,b,c"])
def test_a_malformed_split_exits_two_on_a_preview(root: Path, tmp_path: Path, value: str) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "split-preview", "-p", name, "--split", value)
    assert result.exit_code == 2, result.output


def test_a_preview_whose_fractions_do_not_add_up_is_a_validation_error(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    result = run(root, "release", "split-preview", "-p", name, "--split", "0.5,0.5,0.5", "--json")
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "VALIDATION_ERROR"


def test_a_sequence_preview_needs_a_block_size(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root,
        "release",
        "split-preview",
        "-p",
        name,
        "--split",
        "0.7,0.15,0.15",
        "--group-by",
        "sequence",
        "--json",
    )
    assert result.exit_code == 1, result.output
    refused = json.loads(result.stdout)["error"]
    assert refused["code"] == "VALIDATION_ERROR"
    assert "block_size" in refused["message"]


def test_a_block_size_of_zero_exits_two_on_a_preview(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    result = run(
        root,
        "release",
        "split-preview",
        "-p",
        name,
        "--split",
        "0.7,0.15,0.15",
        "--group-by",
        "sequence",
        "--block-size",
        "0",
    )
    assert result.exit_code == 2, result.output


def test_a_sequence_preview_over_stills_is_refused_with_the_publish_code(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    cut = (
        "--split",
        "0.7,0.15,0.15",
        "--group-by",
        "sequence",
        "--block-size",
        "5",
        "--json",
    )
    previewed = run(root, "release", "split-preview", "-p", name, *cut)
    published = run(root, "release", "publish", "--tag", "v1", "-p", name, *cut)

    assert previewed.exit_code == published.exit_code == 1
    assert json.loads(previewed.stdout)["error"] == json.loads(published.stdout)["error"]
    assert json.loads(previewed.stdout)["error"]["code"] == "SEQUENCE_SPLIT_REFUSED"


def test_a_preview_of_an_empty_dataset_exits_one(root: Path, tmp_path: Path) -> None:
    name = schemad_project(root, tmp_path)
    result = run(root, "release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


def test_a_preview_over_unreviewed_work_exits_one_until_allowed(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    _unreviewed_correction(root, name)
    cut = ("release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")

    refused = run(root, *cut)

    assert refused.exit_code == 1, refused.output
    assert "--allow-unreviewed" in plain(refused.stderr)
    allowed = run(root, *cut, "--allow-unreviewed")
    assert allowed.exit_code == 0, allowed.output
    assert "Consented to unreviewed work on" in plain(allowed.output)
    assert payload(root, *cut, "--allow-unreviewed")["unreviewed_asset_count"] >= 1
    assert payload(root, "release", "list", "-p", name)["total"] == 0


def test_consent_does_not_lift_a_deleted_label_refusal_on_a_preview(root: Path) -> None:
    name = _emptied_correction(root)
    result = run(
        root,
        "release",
        "split-preview",
        "-p",
        name,
        "--split",
        "0.5,0.25,0.25",
        "--allow-unreviewed",
        "--json",
    )
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "RELEASE_HAS_DELETED_LABELS"
