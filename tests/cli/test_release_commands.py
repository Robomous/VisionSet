"""``visionset release`` — publishing, and the command whose exit code is the answer."""

from __future__ import annotations

import json
import re
from io import BytesIO
from pathlib import Path
from uuid import UUID

import pytest
from click.testing import Result
from tests.cli._flow import (
    ok,
    payload,
    plain,
    promoted_project,
    published_release,
    run,
    started_batch,
    workspace,
)
from tests.fixtures.samples import SPLIT_REPORT

from visionset.cli.releases import _print_split_balance
from visionset.kernel import WorkspaceCorrupt
from visionset.kernel.domain import (
    Annotation,
    Asset,
    AssetProgress,
    BboxGeometry,
    GeometryType,
    LabelClass,
    SplitBalance,
    SplitClassCell,
    SplitFoldPopulation,
    SplitImbalance,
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


def test_unreviewed_correction_work_stops_a_preview_and_a_publish_until_allowed(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    ok(root, "release", "publish", "--tag", "v0", "-p", name)
    _unreviewed_correction(root, name)
    preview = ("release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")

    refused = run(root, *preview)
    assert refused.exit_code == 1, refused.output
    assert "--allow-unreviewed" in plain(refused.stderr)
    allowed = run(root, *preview, "--allow-unreviewed")
    assert allowed.exit_code == 0, allowed.output
    assert "Consented to unreviewed work on" in plain(allowed.output)
    assert payload(root, *preview, "--allow-unreviewed")["unreviewed_asset_count"] >= 1
    assert payload(root, "release", "list", "-p", name)["total"] == 1

    result = run(root, "release", "publish", "--tag", "v1.0", "-p", name)
    assert result.exit_code == 1, result.output
    assert "unreviewed work" in plain(result.stderr)
    assert "--allow-unreviewed" in plain(result.stderr)
    assert "v1.0" not in ok(root, "release", "list", "-p", name)

    consented = payload(
        root, "release", "publish", "--tag", "v1.0", "-p", name, "--allow-unreviewed"
    )
    assert consented["tag"] == "v1.0"
    assert consented["unreviewed_asset_count"] >= 1
    said = run(root, "release", "publish", "--tag", "v1.1", "-p", name, "--allow-unreviewed")
    assert said.exit_code == 0, said.output
    assert "Consented to unreviewed work on" in plain(said.stderr)


def test_a_member_emptied_in_an_open_batch_stops_preview_and_publish_even_when_allowed(
    root: Path,
) -> None:
    name = _emptied_correction(root)

    said = run(root, "release", "publish", "--tag", "v1", "-p", name, "--allow-unreviewed")
    assert said.exit_code == 1, said.output
    assert "no flag" in plain(said.stderr)

    for command in (("publish", "--tag", "v1"), ("split-preview", "--split", "0.5,0.25,0.25")):
        result = run(root, "release", *command, "-p", name, "--allow-unreviewed", "--json")
        assert result.exit_code == 1, result.output
        refused = json.loads(result.stdout)["error"]
        assert refused["code"] == "RELEASE_HAS_DELETED_LABELS"
        assert refused["detail"]["asset_total"] == 1
    assert "v1" not in ok(root, "release", "list", "-p", name)


def test_publishing_content_outside_the_active_schema_exits_one_with_a_remedy(root: Path) -> None:
    name = _schema_incompatible_project(root)

    result = run(root, "release", "publish", "--tag", "v1.0", "-p", name)

    assert result.exit_code == 1, result.output
    assert "Reconcile the annotations or restore a compatible active schema." in result.stderr


# --- the split ---------------------------------------------------------------


def test_split_seed_and_group_by_are_stored_on_the_release(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    recipe = {"train": 0.7, "val": 0.15, "test": 0.15, "block_size": None}
    # Tags are case-sensitive, so "V1" beside "v1" is a second release.
    for tag, flags, seed, group_by in (
        ("v1", (), 0, None),
        ("V1", ("--seed", "42"), 42, None),
        ("v2", ("--group-by", "group_label"), 0, "group_label"),
    ):
        published = payload(
            root, "release", "publish", "--tag", tag, "-p", name, "--split", "0.7,0.15,0.15", *flags
        )
        assert published["split"] == {**recipe, "seed": seed, "group_by": group_by}


def test_a_malformed_or_missing_split_is_a_usage_error_on_publish_and_preview(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    publish = ("release", "publish", "--tag", "v1.0", "-p", name)
    preview = ("release", "split-preview", "-p", name)
    good = ("--split", "0.7,0.15,0.15")

    for flags in (("--group-by", "group_label"), ("--seed", "0"), ("--seed", "42")):
        result = run(root, *publish, *flags)
        assert result.exit_code == 2, result.output
        assert "hasnoeffectwithoutsplit" in re.sub(r"\x1b\[[0-9;]*m|[^a-z]", "", result.output)
    for command in (
        (*publish, "--block-size", "5"),
        (*publish, *good, "--group-by", "scene"),
        preview,
        (*preview, "--group-by", "group_label"),
        (*preview, *good, "--group-by", "sequence", "--block-size", "0"),
        *(
            (*command, "--split", value)
            for command in (publish, preview)
            for value in ("0.5,0.5", "0.5,0.25,0.15,0.1", "a,b,c")
        ),
    ):
        result = run(root, *command)
        assert result.exit_code == 2, (command, result.output)
    assert payload(root, "release", "list", "-p", name)["total"] == 0


def test_a_split_the_kernel_refuses_exits_one_with_the_same_error_on_both_commands(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    sequence = ("0.7,0.15,0.15", "--group-by", "sequence")
    for cut, code, said in (
        (("0.5,0.5,0.5",), "VALIDATION_ERROR", ""),
        (sequence, "VALIDATION_ERROR", "block_size"),
        ((*sequence, "--block-size", "5"), "SEQUENCE_SPLIT_REFUSED", ""),
    ):
        argv = ("-p", name, "--split", *cut, "--json")
        previewed = run(root, "release", "split-preview", *argv)
        published = run(root, "release", "publish", "--tag", "v1", *argv)
        assert previewed.exit_code == published.exit_code == 1, cut
        refused = json.loads(published.stdout)["error"]
        assert json.loads(previewed.stdout)["error"] == refused
        assert refused["code"] == code
        assert said in refused["message"]


# --- list --------------------------------------------------------------------


def test_list_leads_with_the_id_and_an_intact_release_verifies(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    empty = run(root, "release", "list", "-p", name)
    assert len(empty.stdout.splitlines()) == 1
    assert "published no releases" in empty.stderr

    ok(root, "release", "publish", "--tag", "v1.0", "-p", name)

    rows = ok(root, "release", "list", "-p", name).splitlines()
    assert rows[0].split() == ["ID", "TAG", "ASSETS", "ANNOTATIONS", "SCHEMA", "CREATED"]
    assert rows[1].split()[1] == "v1.0"
    result = run(root, "release", "verify", "v1.0", "-p", name)
    assert result.exit_code == 0, result.output
    assert "verifies" in result.stderr


# --- verify: the exit code is the answer -------------------------------------


def test_verify_exits_one_when_the_manifest_has_been_altered(root: Path, tmp_path: Path) -> None:
    # Not a refusal — the check ran and the answer is no. Exit 1 is what lets
    # ``verify && train.sh`` mean something.
    name = published_release(root, tmp_path)
    _manifest_blob(root, name, "v1.0").write_bytes(b"{}")
    result = run(root, "release", "verify", "v1.0", "-p", name)
    assert result.exit_code == 1, result.output
    assert "does not match its hash" in result.stderr
    printed = run(root, "release", "verify", "v1.0", "-p", name, "--json")
    assert printed.exit_code == 1, printed.output
    assert '"ok": false' in printed.stdout


def test_publish_warns_on_stderr_and_split_report_prints_the_folds(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    cut = ("--split", "0.5,0.25,0.25")
    grouped_cut = (*cut, "--group-by", "group_label")

    def publish(tag: str, *flags: str) -> Result:
        result = run(root, "release", "publish", "--tag", tag, "-p", name, *flags)
        assert result.exit_code == 0, result.output
        return result

    bare, clean, grouped = publish("bare"), publish("clean", *cut), publish("grouped", *grouped_cut)
    for result in (bare, clean, grouped):
        assert re.fullmatch(r"[0-9a-f-]{36}", result.stdout.strip())
    assert "no annotations" in bare.stderr
    assert "split" not in bare.stderr.lower()
    assert "split" not in clean.stderr.lower() and "[" not in clean.stderr
    assert "[no_group_labels]" in grouped.stderr
    assert "no_group_labels" not in publish("json", *grouped_cut, "--json").stderr

    plain_report = ok(root, "release", "split-report", "clean", "-p", name)
    for heading in ("FOLD", "REQUESTED", "train", "val", "test"):
        assert heading in plain_report
    assert "GROUPS" not in plain_report
    assert "GROUPS" in ok(root, "release", "split-report", "grouped", "-p", name)
    document = payload(root, "release", "split-report", "grouped", "-p", name)
    assert [document[fold]["groups"] for fold in ("train", "val", "test")] == [0, 0, 0]

    none = run(root, "release", "split-report", "bare", "-p", name)
    assert none.exit_code == 1, none.output
    assert "split recipe" in none.stderr


def test_a_split_report_failure_is_surfaced_and_the_publish_stays_committed(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = promoted_project(root, tmp_path)
    failure: Exception = WorkspaceCorrupt("manifest blob is gone")

    def broken(self: ReleaseService, release_id: object) -> None:
        raise failure

    def publish(tag: str, *flags: str) -> Result:
        argv = ("release", "publish", "--tag", tag, "-p", name, "--split", "0.5,0.25,0.25", *flags)
        return run(root, *argv)

    monkeypatch.setattr(ReleaseService, "split_report", broken)
    result = publish("late")
    assert result.exit_code == 1, result.output
    assert "[WORKSPACE_CORRUPT]" in result.stderr
    assert "published and immutable" in result.stderr
    assert re.fullmatch(r"[0-9a-f-]{36}", result.stdout.strip())

    as_json = publish("later", "--json")
    assert as_json.exit_code == 1
    assert json.loads(as_json.stdout)["tag"] == "later"
    assert "[WORKSPACE_CORRUPT]" in as_json.stderr

    failure = RuntimeError("report exploded")
    not_a_refusal = publish("crashed")
    assert not_a_refusal.exit_code == 1
    assert "published and immutable" not in not_a_refusal.stderr

    monkeypatch.undo()
    tags = [row["tag"] for row in payload(root, "release", "list", "-p", name)["items"]]
    assert {"late", "later"} <= set(tags)


# --- the split preview --------------------------------------------------------


def _blob_files(root: Path) -> list[str]:
    return sorted(
        str(path.relative_to(root)) for path in (root / "blobs").rglob("*") if path.is_file()
    )


def test_split_preview_stores_nothing_and_matches_the_published_split_report(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    before = _blob_files(root)
    cut = ("--split", "0.5,0.25,0.25", "--seed", "5", "--group-by", "group_label")

    result = run(root, "release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")

    assert result.exit_code == 0, result.output
    said = plain(result.output)
    assert "Preview, not a release" in said
    assert "Nothing was stored" in said
    assert "FOLD" in said and "REQUESTED" in said
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", said)
    assert _blob_files(root) == before
    assert payload(root, "release", "list", "-p", name)["total"] == 0

    previewed = payload(root, "release", "split-preview", "-p", name, *cut)
    ok(root, "release", "publish", "--tag", "cut", "-p", name, *cut)
    assert previewed["report"] == payload(root, "release", "split-report", "cut", "-p", name)
    ok(root, "release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")
    assert payload(root, "release", "list", "-p", name)["total"] == 1


def test_the_balance_tables_tell_an_empty_fold_an_absent_class_and_an_unknown_review_apart(
    capsys: pytest.CaptureFixture[str],
) -> None:
    reason = "the fold holds no asset"
    unmeasured = SplitImbalance(reason=reason)
    unknown = "no asset in the fold has a label or a known review"
    balance = SPLIT_REPORT.balance
    cells = {
        "train": balance.classes[0].train,
        "val": balance.classes[0].val,
        "test": SplitClassCell(annotations=0, assets=0),
    }
    empty = SplitFoldPopulation(
        assets=0,
        labeled=0,
        negatives=0,
        unreviewed=0,
        eligible=0,
        reason=reason,
        annotation_imbalance=unmeasured,
        asset_imbalance=unmeasured,
    )
    unreviewed = empty.model_copy(update={"assets": 2, "unreviewed": 2, "reason": unknown})
    skewed = balance.val.model_copy(
        update={
            "asset_imbalance": SplitImbalance(
                present_ratio=2.5, absent=("car",), reason="a declared class has no label"
            )
        }
    )

    def printed(test: SplitFoldPopulation) -> tuple[list[str], str]:
        _print_split_balance(
            SplitBalance(
                classes=(
                    balance.classes[0].model_copy(update=cells),
                    balance.classes[1].model_copy(update={"test": cells["test"]}),
                ),
                train=balance.train,
                val=skewed,
                test=test,
            )
        )
        said = capsys.readouterr()
        return [re.sub(r"  +", " | ", line) for line in said.out.splitlines()], said.err

    lines, notes = printed(empty)
    assert lines == [
        "",
        "Labels/assets/prevalence:",
        "CLASS | DECLARED | TRAIN | VAL | TEST",
        "car | yes | 4/3/50.0% | 0/0/0.0% | 0/0/-",
        "sign | no | 2/2/33.3% | 1/1/50.0% | 0/0/-",
        "",
        "FOLD | LABELED | NEGATIVE | UNREVIEWED"
        " | LABEL IMBALANCE | ASSET IMBALANCE | ABSENT CLASSES",
        "train | 5 | 1 | 1 | 1.00 | 1.00 | none",
        "val | 1 | 1 | 0 | - | - (2.50 without the absent) | car",
        "test | 0 | 0 | 0 | - | - | -",
    ]
    assert notes.splitlines() == [
        "Imbalance unavailable in val: a declared class has no label",
        "Prevalence and imbalance unavailable in test: the fold holds no asset",
    ]

    lines, notes = printed(unreviewed)
    assert lines[-1] == "test | 0 | 0 | 2 | - | - | -"
    assert notes.splitlines()[-1].endswith(unknown)


def _labeled_project(root: Path, tmp_path: Path) -> str:
    """A dataset of six assets, each with one ``sign`` box."""
    name, batch = started_batch(root, tmp_path)
    with WorkspaceService.open(root) as service:
        batches, jobs = BatchService(service), JobService(service)
        (job,) = batches.jobs(UUID(batch))
        jobs.start(job.id)
        AnnotationService(service).add(
            job.id,
            [
                Annotation(
                    asset_id=asset.id,
                    label_class="sign",
                    schema_version=1,
                    geometry=BboxGeometry(x=1, y=2, width=3, height=4),
                    provenance="human",
                )
                for asset in batches.assets(UUID(batch))
            ],
        )
        jobs.complete(job.id)
        batches.complete(UUID(batch))
        DatasetService(service).promote(UUID(batch))
    return name


def test_split_preview_members_lists_a_cell_and_refuses_a_stale_token(
    root: Path, tmp_path: Path
) -> None:
    name = _labeled_project(root, tmp_path)
    preview = ("release", "split-preview", "-p", name, "--split", "0.5,0.25,0.25")
    previewed = payload(root, *preview)
    token = previewed["token"]
    assert f"token: {token}" in ok(root, *preview).splitlines()
    (row,) = previewed["report"]["balance"]["classes"]
    assert (row["name"], row["declared"]) == ("sign", True)
    members = ("release", "split-preview-members", token, "-p", name)

    for fold in ("train", "val", "test"):
        for unit, counted in (("asset", "assets"), ("annotation", "annotations")):
            page = payload(root, *members, "--unit", unit, "--fold", fold, "--class", "sign")
            assert (page["unit"], page["total"]) == (unit, row[fold][counted])
            assert {one["fold"] for one in page["items"]} <= {fold}
    assert sum(row[fold]["annotations"] for fold in ("train", "val", "test")) == 6

    listed = ok(root, *members, "--unit", "annotation").splitlines()
    assert listed[0].split() == ["ANNOTATION", "ASSET", "CLASS", "FOLD"]
    assert len(listed) == 7
    assert "Showing 1 of 6; --offset 1" in run(root, *members, "--limit", "1").stderr

    asset = payload(root, *members)["items"][0]["asset_id"]
    ok(root, "dataset", "remove-asset", asset, "-p", name)
    stale = run(root, *members)
    assert stale.exit_code == 1, stale.output
    assert "changed since this preview was made" in stale.stderr
