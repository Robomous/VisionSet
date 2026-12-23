"""``visionset export`` and ``visionset format list``.

The only installed exporter is ``dummy``, and it **writes nothing** — so
``file_count: 0`` here is the honest report of an export that ran, not evidence
of one that failed. The counts are taken by walking the destination afterwards,
which is what makes them checkable at all.

The lossy gate is exercised against an exporter registered for the test through
``importlib.metadata``, because no installed one declares itself lossy — and a
gate nothing ever trips is a gate nobody has tested.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest
from click.testing import Result
from tests.cli._flow import (
    SCHEMA_DOCUMENT,
    jobs_of,
    ok,
    payload,
    published_release,
    run,
    started_batch,
    usage_error,
    workspace,
)
from typer.testing import CliRunner

from visionset import wire
from visionset.cli.export import _report
from visionset.cli.main import app
from visionset.formats import registry
from visionset.formats._targets import self_target
from visionset.formats.matrix import format_matrix
from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    ClassificationGeometry,
    ExportCompatibility,
    ExportFacet,
    GeometryType,
    Manifest,
    PolygonGeometry,
    Release,
)
from visionset.kernel.ports import ContentReader
from visionset.kernel.services import (
    EXPORT_REPORT_FILENAME,
    WORKSPACE_ENV_VAR,
    AnnotationService,
    JobService,
    WorkspaceService,
)


class LossyExporter:
    """A format that cannot carry everything a release holds. Writes one file."""

    format_name = "lossy-sample"
    lossy = True

    #: Everything, so the refusal under test is the *flag's* and not the report's
    #: — consent is required when either says so, and a double declaring a
    #: narrower set would make this test pass for the other reason.
    supported_geometries = frozenset(GeometryType)
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})
    targets = self_target(format_name, supported_geometries)

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
    ) -> None:
        (dest / "labels.txt").write_text(f"{len(manifest.assets)}\n", encoding="utf-8")


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


@pytest.fixture()
def lossy(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Add a lossy exporter to what the registry finds, for one test.

    The registry itself is not stubbed — ``exporters()`` still scans the entry
    point group — so what is being tested is the command's use of it.
    """
    real = registry.exporters

    def with_lossy() -> dict[str, object]:
        return {**real(), LossyExporter.format_name: LossyExporter()}

    monkeypatch.setattr(registry, "exporters", with_lossy)
    yield


def _export_args(name: str, *address: str, out: Path) -> tuple[str, ...]:
    return ("export", "-p", name, "--release", "v1.0", *address, "--out", str(out))


# --- format list -------------------------------------------------------------


def test_format_list_prints_the_installed_exporters_without_a_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["format", "list"])
    assert result.exit_code == 0, result.output
    header, *rows = result.stdout.splitlines()
    assert header.split() == ["NAME", "DIRECTION", "LOSSY"]
    exported, imported = registry.exporters(), registry.importers()
    assert [row.split() for row in rows] == [
        [
            name,
            "both"
            if name in exported and name in imported
            else "export"
            if name in exported
            else "import",
            "-" if name not in exported else "yes" if exported[name].lossy else "no",
        ]
        for name in sorted(exported.keys() | imported.keys())
    ]
    assert ["nuscenes", "import", "-"] in [row.split() for row in rows]
    assert "nuscenes" not in exported

    # test_release_tools.py pins the actual catalog values for the shared projection.
    as_json = CliRunner().invoke(app, ["format", "list", "--json"])
    assert as_json.exit_code == 0, as_json.output
    expected = [wire.export_format(plugin) for _, plugin in sorted(exported.items())]
    assert json.loads(as_json.stdout) == {"items": expected, "total": len(expected)}


# --- format matrix -----------------------------------------------------------


def test_format_matrix_needs_no_workspace_and_lists_each_direction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["format", "matrix"])
    assert result.exit_code == 0, result.output
    header, *rows = result.stdout.splitlines()
    assert header.split() == [
        "FORMAT",
        "DIRECTION",
        "GEOMETRIES",
        "DEGRADED",
        "LOSSY",
        "STATUS",
        "EVIDENCE",
    ]
    cells = {tuple(row.split()[:2]): row.split()[2:] for row in rows}
    assert cells[("coco", "export")] == [
        "bbox,keypoints,mask,polygon",
        "-",
        "no",
        "validated",
        "fixture,independent_reader,round_trip",
    ]
    assert cells[("nuscenes", "import")] == ["cuboid_3d", "-", "-", "validated", "fixture"]
    assert cells[("dummy", "export")][-2:] == ["no_recorded_evidence", "-"]
    assert ("tusimple", "import") not in cells

    as_json = CliRunner().invoke(app, ["format", "matrix", "--json"])
    assert as_json.exit_code == 0, as_json.output
    assert json.loads(as_json.stdout) == wire.format_matrix(format_matrix())


# --- export ------------------------------------------------------------------


def test_export_writes_to_the_directory_by_format_target_or_former_name(
    root: Path, tmp_path: Path
) -> None:
    name = published_release(root, tmp_path)
    out = tmp_path / "out"
    document = payload(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "dummy",
        "--out",
        str(out),
    )
    assert document["directory"] == str(out)
    assert out.is_dir()
    # Still zero, and the compatibility report is why that takes work: it is
    # written into the directory too, so it is excluded from the walk on both
    # sides — not counted when it is written, and skipped when an earlier run
    # left one behind.
    assert document["file_count"] == 0
    assert document["total_bytes"] == 0
    assert document["format"] == "dummy"
    assert document["directory"] == str(out)
    # And the report rides on the result, for the caller that never sees the bytes.
    assert document["compatibility"]["compatible"] is True
    assert document["compatibility"]["excluded_annotations"] == 0

    checked = run(root, "export", "-p", name, "--release", "v1.0", "--format", "dummy", "--check")
    assert checked.exit_code == 0, checked.output

    # The self-target of a format is the format, so the run is the same export by another name.
    by_target = tmp_path / "by-target"
    result = run(root, *_export_args(name, "--target", "dummy", out=by_target))
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == str(by_target)
    written = json.loads((by_target / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert (written["format"], written["target"]) == ("dummy", "dummy")
    document = payload(root, *_export_args(name, "--target", "dummy", out=tmp_path / "json"))
    assert (document["format"], document["target"]) == ("dummy", "dummy")
    assert document["compatibility"]["target"] == "dummy"

    former = tmp_path / "former"
    result = run(root, *_export_args(name, "--format", "yolo", "--allow-lossy", out=former))
    assert result.exit_code == 0, result.output
    assert "--format yolo is deprecated" in result.stderr
    assert "--format ultralytics" in result.stderr
    assert "export target" not in result.stderr
    assert result.stdout.strip() == str(former)
    assert (former / "data.yaml").is_file()
    current = tmp_path / "current"
    result = run(root, *_export_args(name, "--format", "ultralytics", "--allow-lossy", out=current))
    assert result.exit_code == 0, result.output
    assert "deprecated" not in result.stderr


def test_a_wrong_address_or_destination_is_refused_with_its_own_exit_code(
    root: Path, tmp_path: Path
) -> None:
    name = published_release(root, tmp_path)
    out = tmp_path / "out"

    # ``registry.pick`` refuses with a ``VisionSetError`` listing the installed
    # set; a dict lookup would raise ``KeyError`` and print a traceback.
    for address, installed in (
        (("--format", "not-a-format"), "dummy"),
        (("--target", "yolo99"), "yolo11"),
    ):
        result = run(root, *_export_args(name, *address, out=out))
        assert result.exit_code == 1, result.output
        assert installed in result.stderr

    for address in ((), ("--target", "dummy", "--format", "dummy")):
        result = run(root, *_export_args(name, *address, out=out))
        assert result.exit_code == 2, result.output
        assert "Give exactly one of --target and --format." in usage_error(result)

    occupied = tmp_path / "already-a-file"
    occupied.write_text("mine", encoding="utf-8")
    result = run(root, *_export_args(name, "--format", "dummy", out=occupied))
    assert result.exit_code == 2, result.output
    no_out = run(root, "export", "-p", name, "--release", "v1.0", "--format", "dummy")
    assert no_out.exit_code == 2, no_out.output


# --- the lossy gate ----------------------------------------------------------


def test_a_lossy_format_exits_one_until_the_flag(root: Path, tmp_path: Path, lossy: None) -> None:
    # A third gate word, never folded into ``--yes``: this guards emitting an
    # incomplete *copy* of something that stays intact.
    name = published_release(root, tmp_path)
    out = tmp_path / "out"
    argv = [
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "lossy-sample",
        "--out",
        str(out),
    ]
    refused = run(root, *argv)
    assert refused.exit_code == 1, refused.output
    assert not out.exists()

    document = payload(root, *argv, "--allow-lossy")
    assert document["file_count"] == 1
    assert (out / "labels.txt").is_file()


class BoxesOnlyExporter:
    """Lossless by its own declaration, and unable to write a box.

    The pair the compatibility report exists for. `lossy` is false, so the refusal
    below is about what the release holds and not about anything the format said
    about itself. It writes a polygon, so a release holding one beside its boxes
    asks for consent, and one of boxes alone writes nothing and is refused.
    """

    format_name = "boxes-only"
    lossy = False

    supported_geometries = frozenset({GeometryType.POLYGON})
    degraded_geometries: frozenset[GeometryType] = frozenset()
    supported_modalities = frozenset({"image"})
    targets = self_target(format_name, supported_geometries)

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
    ) -> None:
        (dest / "tags.txt").write_text("nothing to write\n", encoding="utf-8")


@pytest.fixture()
def boxes_only(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    real = registry.exporters

    def with_it() -> dict[str, object]:
        return {**real(), BoxesOnlyExporter.format_name: BoxesOnlyExporter()}

    monkeypatch.setattr(registry, "exporters", with_it)
    yield


#: A polygon class, applied beside ``sign`` for a release a polygon format writes part of.
LANE = {"name": "lane", "geometries": ["polygon"], "color": "#00ff00"}

#: A tag class, applied beside ``sign`` for a release a tag format writes part of.
WEATHER = {"name": "weather", "geometries": ["classification_tag"], "color": "#0000ff"}


def _labeled_release(
    root: Path, tmp_path: Path, tag: str = "v1.0", *, lane: bool = False, tagged: bool = False
) -> tuple[str, Path]:
    """A release that actually holds labels, written through the kernel.

    ``visionset job mark --progress annotated`` records that somebody labeled an
    asset and writes no label, so a release built only with ``mark`` carries
    ``annotation_count: 0``, and a report over it is compatible with *any* format
    however narrow. Writing one box is what gives the compatibility refusal
    something to exclude.
    """
    classes = [
        *SCHEMA_DOCUMENT["classes"],
        *([LANE] if lane else []),
        *([WEATHER] if tagged else []),
    ]
    with patch.dict(SCHEMA_DOCUMENT, {"classes": classes}):
        name, batch = started_batch(root, tmp_path)
    workspace = WorkspaceService.open(root)
    try:
        jobs = JobService(workspace)
        annotations = AnnotationService(workspace)
        extra = not (lane or tagged)
        for identifier in jobs_of(root, batch):
            job_id = UUID(identifier)
            jobs.start(job_id)
            for asset in jobs.next_pending(job_id, 100):
                labels = [
                    Annotation(
                        asset_id=asset.id,
                        label_class="sign",
                        schema_version=1,
                        geometry=BboxGeometry(x=1.0, y=2.0, width=8.0, height=6.0),
                        provenance="human",
                    )
                ]
                if not extra:
                    extra = True
                    labels.append(
                        Annotation(
                            asset_id=asset.id,
                            label_class="lane" if lane else "weather",
                            schema_version=1,
                            geometry=PolygonGeometry(points=[(0.0, 0.0), (8.0, 0.0), (8.0, 8.0)])
                            if lane
                            else ClassificationGeometry(),
                            provenance="human",
                        )
                    )
                annotations.add(job_id, labels)
            jobs.complete(job_id)
    finally:
        workspace.close()
    ok(root, "batch", "complete", batch)
    ok(root, "batch", "promote", batch)
    ok(root, "release", "publish", "--tag", tag, "--project", name)
    return name, tmp_path / "out"


def test_the_untagged_assets_a_single_tag_format_left_out_are_counted_on_stderr(
    root: Path, tmp_path: Path
) -> None:
    name, out = _labeled_release(root, tmp_path, tagged=True)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "classification-dir",
        "--out",
        str(out),
        "--allow-lossy",
    )

    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == str(out)
    assert "Left out by classification-dir: 5 asset(s)" in result.stderr


# --- export --check ----------------------------------------------------------
#
# Without it, the report `ReleaseService.check_export` computes reaches REST and
# MCP and stops there, so the only way to learn what an export would cost from a
# terminal is to attempt one and read a sentence naming neither the classes nor
# the counts.


def test_check_prints_the_per_class_report_and_writes_nothing(
    root: Path, tmp_path: Path, boxes_only: None, lossy: None
) -> None:
    name, out = _labeled_release(root, tmp_path)

    def check(format_name: str, *flags: str) -> Result:
        argv = ("export", "-p", name, "--release", "v1.0", "--format", format_name, "--check")
        return run(root, *argv, *flags)

    result = check("boxes-only")
    # Exit 1 because the answer is no — `release verify`'s precedent, and what
    # makes `visionset export --check ... && visionset export ...` mean anything.
    assert result.exit_code == 1, result.output
    rows = result.stdout.splitlines()
    assert rows[0].split() == ["CLASS", "GEOMETRY", "STATUS", "ANNOTATIONS", "ASSETS", "REASON"]
    # The class, its geometry, what happens to it and how much of it there is —
    # the four things the refusal alone could never say.
    assert any(row.startswith("sign") and "bbox" in row and "dropped" in row for row in rows[1:])
    assert any("6" in row for row in rows[1:]), rows
    # `visionset export --check ... | cut -f1` gets classes and nothing else.
    assert "would drop" in result.stderr
    assert "would drop" not in result.stdout
    assert "would write none of the 6 label(s)" in result.stderr
    assert "--allow-lossy" not in result.stderr

    as_json = check("boxes-only", "--json")
    assert as_json.exit_code == 1, as_json.output
    document = json.loads(as_json.stdout)
    assert document["format"] == "boxes-only"
    assert document["compatible"] is False
    assert document["consent_required"] is False
    assert "would write none of the 6 label(s)" in document["refusal"]
    assert document["excluded_annotations"] == 6
    # "gone" and "coarser" stay apart, because they are different decisions.
    assert document["degraded_annotations"] == 0
    assert [one["label_class"] for one in document["classes"]] == ["sign"]
    assert document["classes"][0]["status"] == "dropped"

    everything = check("dummy")
    assert everything.exit_code == 0, everything.output
    assert "carries everything" in everything.stderr
    # ``lossy-sample`` claims every geometry, so a clean table beside a refusal
    # reads as a bug unless the format's own declaration is stated.
    declared = check("lossy-sample")
    assert declared.exit_code == 1, declared.output
    assert "declares itself lossy" in declared.stderr

    # A release of boxes holds no tag, so ``classification-dir`` would write none of it.
    tags = check("classification-dir")
    assert tags.exit_code == 1, tags.output
    assert "would write none of the 6 label(s)" in tags.stderr
    assert "would leave out 6 asset(s) that carry no classification tag" in tags.stderr
    assert "--allow-lossy" not in tags.stderr
    assert not out.exists()
    consented = _export_args(name, "--format", "classification-dir", "--allow-lossy", out=out)
    refused = run(root, *consented)
    assert refused.exit_code == 1, refused.output
    assert "would write none of the 6 label(s)" in refused.stderr
    assert not out.exists()


def test_a_partial_export_is_refused_naming_the_typed_flag_then_names_what_it_dropped(
    root: Path, tmp_path: Path, boxes_only: None
) -> None:
    """The kernel says `allow_lossy`; the terminal wants `--allow-lossy`.

    The kernel's sentence is the domain's and stays as it is for REST, MCP and
    ``--json``; the terminal line is spelled with the flag by this surface.
    """
    name, out = _labeled_release(root, tmp_path, lane=True)
    export = _export_args(name, "--format", "boxes-only", out=out)

    result = run(root, *export)
    assert result.exit_code == 1, result.output
    assert "re-run with --allow-lossy to accept the loss" in result.stderr
    assert "allow_lossy" not in result.stderr
    # …and it names the one command that answers the question the refusal raises
    # and cannot itself answer.
    assert "--check" in result.stderr

    as_json = run(root, *export, "--json")
    assert as_json.exit_code == 1, as_json.output
    assert "re-run with allow_lossy" in json.loads(as_json.stdout)["error"]["message"]
    assert not out.exists()

    # `visionset export ... | xargs` still gets exactly the directory.
    consented = run(root, *export, "--allow-lossy")
    assert consented.exit_code == 0, consented.output
    assert consented.stdout.strip() == str(out)
    assert "Not carried by boxes-only" in consented.stderr
    assert EXPORT_REPORT_FILENAME in consented.stderr
    assert (out / EXPORT_REPORT_FILENAME).is_file()


# --- target list ---------------------------------------------------------------


def test_target_list_names_every_target_with_the_format_it_resolves_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["target", "list"])

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines[0].split() == ["NAME", "LABEL", "FAMILY", "FORMAT", "TASKS", "GEOMETRIES"]
    rows = {line.split()[0]: line.split() for line in lines[1:]}
    assert rows["yolo11"][1:4] == ["YOLO11", "ultralytics-yolo", "ultralytics"]
    assert rows["yolov7"][3] == "yolov5-yaml"
    assert rows["coco"][1:4] == ["coco", "other", "coco"]


def test_target_list_json_is_the_catalog_the_other_surfaces_publish() -> None:
    result = CliRunner().invoke(app, ["target", "list", "--json"])

    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["total"] == len(document["items"])
    rows = {row["name"]: row for row in document["items"]}
    assert rows["yolo11"] == {
        "name": "yolo11",
        "label": "YOLO11",
        "family": "ultralytics-yolo",
        "format": "ultralytics",
        "tasks": ["classify", "detect", "pose", "segment"],
        "geometries": ["bbox", "classification_tag", "keypoints", "polygon"],
        "hints": {
            "recommended_size": [640, 640],
            "recommended_strategy": "letterbox",
            "trainer_resizes": True,
            "augmentation_common": True,
        },
        "depth": False,
    }
    assert [row["name"] for row in document["items"]] == sorted(rows)


def test_a_format_name_given_as_a_target_is_told_which_flag_to_use() -> None:
    from visionset.cli._errors import _hint_for
    from visionset.kernel import ExportTargetNotFound

    hint = _hint_for(ExportTargetNotFound("no installed exporter declares target 'yolo'"))
    assert hint is not None and "--format yolo" in hint


# --- the other flag's name -----------------------------------------------------


def test_a_name_given_to_the_other_flag_is_told_which_flag_to_use(
    root: Path, tmp_path: Path
) -> None:
    name = published_release(root, tmp_path)
    out = tmp_path / "out"

    as_format = run(root, *_export_args(name, "--format", "yolo26", out=out))
    assert as_format.exit_code == 1, as_format.output
    assert "'yolo26' is an export target, not a format. Use --target yolo26." in as_format.stderr
    assert "resolves to format 'ultralytics'" in as_format.stderr

    as_json = run(root, *_export_args(name, "--format", "yolo26", out=out), "--json")
    assert as_json.exit_code == 1, as_json.output
    error = json.loads(as_json.stdout)["error"]
    assert error["code"] == "EXPORT_FORMAT_NOT_FOUND"
    assert "Use --target yolo26" in error["message"]
    assert "installed formats:" in error["message"]

    as_target = run(root, *_export_args(name, "--target", "ultralytics", out=out))
    assert as_target.exit_code == 1, as_target.output
    assert "'ultralytics' is an installed format, not a target. Use --format ultralytics." in (
        as_target.stderr
    )
    former = run(root, *_export_args(name, "--target", "yolo", out=out))
    assert former.exit_code == 1, former.output
    assert "Use --format ultralytics." in former.stderr

    for flag in ("--format", "--target"):
        neither = run(root, *_export_args(name, flag, "nothing-here", out=out))
        assert neither.exit_code == 1, neither.output
        assert "Use --" not in neither.stderr.split("A target names")[0]
    assert not out.exists()

    quality = ("release", "quality", "v1.0", "-p", name)
    assess = ("recipe", "assess", "-p", name, "--release", "v1.0", "--resize", "letterbox:64x64")
    for command in (quality, assess):
        for flag, value, advice in (
            ("--format", "yolo26", "Use --target yolo26"),
            ("--target", "ultralytics", "Use --format ultralytics"),
        ):
            result = run(root, *command, flag, value)
            assert result.exit_code == 1, result.output
            assert advice in result.stderr


def test_a_real_format_is_never_redirected_to_a_target_of_the_same_name(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Yolo26Format(LossyExporter):
        format_name = "yolo26"
        lossy = False
        targets = self_target("yolo26-own", frozenset(GeometryType))

    real = registry.exporters
    monkeypatch.setattr(registry, "exporters", lambda: {**real(), "yolo26": Yolo26Format()})
    name = published_release(root, tmp_path)

    result = run(root, *_export_args(name, "--format", "yolo26", out=tmp_path / "out"))

    assert result.exit_code == 0, result.output
    assert "export target" not in result.stderr
    assert (tmp_path / "out" / "labels.txt").is_file()


def test_the_correction_is_derived_from_whatever_is_installed(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Trainer(LossyExporter):
        format_name = "trainer-layout"
        targets = self_target("trainer-layout", frozenset(GeometryType))

    class Other(LossyExporter):
        format_name = "other-layout"
        targets = self_target("model-x", frozenset(GeometryType)) | self_target(
            "model-y", frozenset(GeometryType)
        )

    monkeypatch.setattr(
        registry, "exporters", lambda: {"trainer-layout": Trainer(), "other-layout": Other()}
    )
    name = published_release(root, tmp_path)

    result = run(root, *_export_args(name, "--format", "model-y", out=tmp_path / "out"))

    assert "Use --target model-y" in result.stderr
    assert "resolves to format 'other-layout'" in result.stderr


def _compat(**fields: object) -> ExportCompatibility:
    base: dict[str, object] = {
        "release_id": uuid4(),
        "format_name": "ultralytics",
        "compatible": True,
        "format_is_lossy": True,
        "consent_required": False,
    }
    return ExportCompatibility(**{**base, **fields})  # type: ignore[arg-type]


def test_report_names_informational_omissions_without_claiming_everything(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _report(_compat(uncarried=(ExportFacet.CONFIDENCE, ExportFacet.GROUPS)), json_out=False)
    err = capsys.readouterr().err
    assert "carries everything" not in err
    assert "confidence, groups" in err and "needs no --allow-lossy" in err


def test_report_asks_for_consent_when_a_task_relevant_facet_is_omitted(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _report(
        _compat(uncarried=(ExportFacet.ATTRIBUTES, ExportFacet.PROVENANCE), consent_required=True),
        json_out=False,
    )
    err = capsys.readouterr().err
    assert "attributes, provenance" in err and "--allow-lossy" in err
    assert "needs no --allow-lossy" not in err
