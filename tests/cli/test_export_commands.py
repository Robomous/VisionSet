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


def test_format_list_names_every_format_the_matrix_does() -> None:
    listed = CliRunner().invoke(app, ["format", "list"]).stdout.splitlines()[1:]
    matrix = CliRunner().invoke(app, ["format", "matrix", "--json"])
    assert {row.split()[0] for row in listed} == {
        item["format"] for item in json.loads(matrix.stdout)["items"]
    }


def test_format_list_shows_nuscenes_as_import_only() -> None:
    rows = {
        row.split()[0]: row.split()
        for row in CliRunner().invoke(app, ["format", "list"]).stdout.splitlines()[1:]
    }
    assert rows["nuscenes"][1:] == ["import", "-"]
    assert "nuscenes" not in registry.exporters()


def test_format_list_json_is_the_envelope() -> None:
    result = CliRunner().invoke(app, ["format", "list", "--json"])
    assert result.exit_code == 0, result.output
    # test_release_tools.py pins the actual catalog values for the shared projection.
    expected = [wire.export_format(plugin) for _, plugin in sorted(registry.exporters().items())]
    assert json.loads(result.stdout) == {"items": expected, "total": len(expected)}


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


def test_format_matrix_json_is_the_wire_projection() -> None:
    result = CliRunner().invoke(app, ["format", "matrix", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == wire.format_matrix(format_matrix())


# --- export ------------------------------------------------------------------


def test_export_uses_the_requested_directory_and_reports_no_payload_files(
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


def test_an_unknown_format_exits_one_naming_what_is_installed(root: Path, tmp_path: Path) -> None:
    # ``registry.pick`` refuses with a ``VisionSetError`` listing the installed
    # set; a dict lookup would raise ``KeyError`` and print a traceback.
    name = published_release(root, tmp_path)
    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "not-a-format",
        "--out",
        str(tmp_path),
    )
    assert result.exit_code == 1, result.output
    assert "dummy" in result.stderr


def test_an_unknown_release_tag_exits_one(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    result = run(
        root, "export", "-p", name, "--release", "v9.9", "--format", "dummy", "--out", str(tmp_path)
    )
    assert result.exit_code == 1, result.output


def test_out_pointing_at_a_file_exits_two(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    occupied = tmp_path / "already-a-file"
    occupied.write_text("mine", encoding="utf-8")
    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "dummy",
        "--out",
        str(occupied),
    )
    assert result.exit_code == 2, result.output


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


def test_a_lossless_format_that_would_drop_a_class_is_refused_too(
    root: Path, tmp_path: Path, boxes_only: None
) -> None:
    name, out = _labeled_release(root, tmp_path, lane=True)

    refused = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "boxes-only",
        "--out",
        str(out),
    )

    assert refused.exit_code == 1, refused.output
    assert not out.exists()


def test_the_excluded_classes_are_named_on_stderr_so_stdout_stays_the_path(
    root: Path, tmp_path: Path, boxes_only: None
) -> None:
    """`visionset export ... | xargs` still gets exactly the directory."""
    name, out = _labeled_release(root, tmp_path, lane=True)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "boxes-only",
        "--out",
        str(out),
        "--allow-lossy",
    )

    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == str(out)
    assert "Not carried by boxes-only" in result.stderr
    assert EXPORT_REPORT_FILENAME in result.stderr
    assert (out / EXPORT_REPORT_FILENAME).is_file()


def test_an_export_writing_none_of_the_labels_is_refused_even_with_allow_lossy(
    root: Path, tmp_path: Path
) -> None:
    """A release of boxes holds no tag, so ``classification-dir`` would write none of it."""
    name, out = _labeled_release(root, tmp_path)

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

    assert result.exit_code == 1, result.output
    assert "would write none of the 6 label(s)" in result.stderr
    assert not out.exists()

    check = run(
        root, "export", "-p", name, "--release", "v1.0", "--format", "classification-dir", "--check"
    )
    assert check.exit_code == 1, check.output
    assert "would write none of the 6 label(s)" in check.stderr
    assert "--allow-lossy" not in check.stderr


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
    root: Path, tmp_path: Path, boxes_only: None
) -> None:
    name, out = _labeled_release(root, tmp_path)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "boxes-only",
        "--check",
    )

    # Exit 1 because the answer is no — `release verify`'s precedent, and what
    # makes `visionset export --check ... && visionset export ...` mean anything.
    assert result.exit_code == 1, result.output
    rows = result.stdout.splitlines()
    assert rows[0].split() == ["CLASS", "GEOMETRY", "STATUS", "ANNOTATIONS", "ASSETS", "REASON"]
    # The class, its geometry, what happens to it and how much of it there is —
    # the four things the refusal alone could never say.
    assert any(row.startswith("sign") and "bbox" in row and "dropped" in row for row in rows[1:])
    assert any("6" in row for row in rows[1:]), rows

    # Nothing written, anywhere. `--out` was not even given.
    assert not out.exists()


def test_check_needs_no_out_at_all(root: Path, tmp_path: Path) -> None:
    # The flag makes `--out` optional rather than ignored: a required option for
    # a command that writes nothing is a path somebody has to invent.
    name = published_release(root, tmp_path)
    result = run(root, "export", "-p", name, "--release", "v1.0", "--format", "dummy", "--check")
    assert result.exit_code == 0, result.output


def test_export_without_check_still_requires_out(root: Path, tmp_path: Path) -> None:
    # Exit 2, Click's own: the mistake is in the command line, and nothing has
    # been resolved or opened yet.
    name = published_release(root, tmp_path)
    result = run(root, "export", "-p", name, "--release", "v1.0", "--format", "dummy")
    assert result.exit_code == 2, result.output


def test_check_exits_zero_when_the_format_carries_everything(root: Path, tmp_path: Path) -> None:
    name, _ = _labeled_release(root, tmp_path)
    result = run(root, "export", "-p", name, "--release", "v1.0", "--format", "dummy", "--check")
    assert result.exit_code == 0, result.output
    assert "carries everything" in result.stderr


def test_check_says_so_when_the_format_declares_itself_lossy(
    root: Path, tmp_path: Path, lossy: None
) -> None:
    """A clean table beside a refusal reads as a bug unless the blanket flag is stated.

    ``lossy-sample`` claims every geometry, so the per-class table has nothing to
    report — and the export still asks for consent, because the format's own
    declaration covers attributes, confidence and provenance, none of which is a
    class.
    """
    name, _ = _labeled_release(root, tmp_path)

    result = run(
        root, "export", "-p", name, "--release", "v1.0", "--format", "lossy-sample", "--check"
    )

    assert result.exit_code == 1, result.output
    assert "declares itself lossy" in result.stderr


def test_check_json_is_the_report_the_other_two_surfaces_publish(
    root: Path, tmp_path: Path, boxes_only: None
) -> None:
    name, _ = _labeled_release(root, tmp_path)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "boxes-only",
        "--check",
        "--json",
    )

    assert result.exit_code == 1, result.output
    document = json.loads(result.stdout)
    # `visionset.wire.export_compatibility`, which `tests/cli/test_json_contract.py`
    # already holds key-for-key against `server.models.ExportCompatibilityOut` —
    # so this asserts the command reached the shared projection rather than
    # spelling a twentieth one of its own.
    assert document["format"] == "boxes-only"
    assert document["compatible"] is False
    assert document["consent_required"] is False
    assert "would write none of the 6 label(s)" in document["refusal"]
    assert document["excluded_annotations"] == 6
    # "gone" and "coarser" stay apart, because they are different decisions.
    assert document["degraded_annotations"] == 0
    assert [one["label_class"] for one in document["classes"]] == ["sign"]
    assert document["classes"][0]["status"] == "dropped"


def test_check_prints_the_table_on_stdout_and_the_prose_on_stderr(
    root: Path, tmp_path: Path, boxes_only: None
) -> None:
    """`visionset export --check ... | cut -f1` gets classes and nothing else."""
    name, _ = _labeled_release(root, tmp_path)

    result = run(
        root, "export", "-p", name, "--release", "v1.0", "--format", "boxes-only", "--check"
    )

    assert "would drop" in result.stderr
    assert "would drop" not in result.stdout
    assert "would write none of the 6 label(s)" in result.stderr
    assert "--allow-lossy" not in result.stderr


def test_check_counts_the_untagged_assets_a_single_tag_format_would_leave_out(
    root: Path, tmp_path: Path
) -> None:
    name, _ = _labeled_release(root, tmp_path)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "classification-dir",
        "--check",
    )

    assert result.exit_code == 1, result.output
    assert "would leave out 6 asset(s) that carry no classification tag" in result.stderr


def test_the_refusal_names_the_flag_a_person_types(
    root: Path, tmp_path: Path, boxes_only: None
) -> None:
    """The kernel says `allow_lossy`; the terminal wants `--allow-lossy`.

    The kernel's sentence is the domain's and stays as it is for REST, MCP and
    ``--json``; the terminal line is spelled with the flag by this surface.
    """
    name, out = _labeled_release(root, tmp_path, lane=True)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "boxes-only",
        "--out",
        str(out),
    )

    assert result.exit_code == 1, result.output
    assert "re-run with --allow-lossy to accept the loss" in result.stderr
    assert "allow_lossy" not in result.stderr
    # …and it names the one command that answers the question the refusal raises
    # and cannot itself answer.
    assert "--check" in result.stderr


def test_the_json_refusal_keeps_the_kernels_wording(
    root: Path, tmp_path: Path, boxes_only: None
) -> None:
    name, out = _labeled_release(root, tmp_path, lane=True)
    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "boxes-only",
        "--out",
        str(out),
        "--json",
    )
    assert result.exit_code == 1, result.output
    assert "re-run with allow_lossy" in json.loads(result.stdout)["error"]["message"]


# --- addressing a target -----------------------------------------------------


def test_an_export_can_be_addressed_to_a_target(root: Path, tmp_path: Path) -> None:
    """The self-target of a format is the format, so the run is the same export by another name."""
    name = published_release(root, tmp_path)
    out = tmp_path / "out"

    result = run(
        root, "export", "-p", name, "--release", "v1.0", "--target", "dummy", "--out", str(out)
    )

    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == str(out)
    written = json.loads((out / EXPORT_REPORT_FILENAME).read_text(encoding="utf-8"))
    assert (written["format"], written["target"]) == ("dummy", "dummy")


def test_target_json_carries_the_target_beside_the_format(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--target",
        "dummy",
        "--out",
        str(tmp_path / "out"),
        "--json",
    )

    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert (document["format"], document["target"]) == ("dummy", "dummy")
    assert document["compatibility"]["target"] == "dummy"


@pytest.mark.parametrize(
    "address",
    [(), ("--target", "dummy", "--format", "dummy")],
    ids=["neither", "both"],
)
def test_target_and_format_are_one_choice_at_exit_two(
    root: Path, tmp_path: Path, address: tuple[str, ...]
) -> None:
    name = published_release(root, tmp_path)

    result = run(
        root, "export", "-p", name, "--release", "v1.0", *address, "--out", str(tmp_path / "out")
    )

    assert result.exit_code == 2, result.output
    assert "Give exactly one of --target and --format." in usage_error(result)


def test_an_unknown_target_exits_one_naming_what_is_installed(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--target",
        "yolo99",
        "--out",
        str(tmp_path / "out"),
    )

    assert result.exit_code == 1, result.output
    assert "yolo11" in result.stderr


def test_the_former_format_name_still_works_and_says_it_is_going(
    root: Path, tmp_path: Path
) -> None:
    name = published_release(root, tmp_path)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "yolo",
        "--allow-lossy",
        "--out",
        str(tmp_path / "out"),
    )

    assert result.exit_code == 0, result.output
    assert "--format yolo is deprecated" in result.stderr
    assert "--format ultralytics" in result.stderr
    assert result.stdout.strip() == str(tmp_path / "out")
    assert (tmp_path / "out" / "data.yaml").is_file()


def test_the_current_format_name_prints_no_deprecation(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)

    result = run(
        root,
        "export",
        "-p",
        name,
        "--release",
        "v1.0",
        "--format",
        "ultralytics",
        "--allow-lossy",
        "--out",
        str(tmp_path / "out"),
    )

    assert result.exit_code == 0, result.output
    assert "deprecated" not in result.stderr


# --- target list ---------------------------------------------------------------


def test_target_list_names_every_target_with_the_format_it_resolves_to() -> None:
    result = CliRunner().invoke(app, ["target", "list"])

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert lines[0].split() == ["NAME", "LABEL", "FAMILY", "FORMAT", "TASKS", "GEOMETRIES"]
    rows = {line.split()[0]: line.split() for line in lines[1:]}
    assert rows["yolo11"][1:4] == ["YOLO11", "ultralytics-yolo", "ultralytics"]
    assert rows["yolov7"][3] == "yolov5-yaml"
    assert rows["coco"][1:4] == ["coco", "other", "coco"]


def test_target_list_needs_no_workspace_at_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(app, ["target", "list"])
    assert result.exit_code == 0, result.output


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


def _export_args(name: str, *address: str, out: Path) -> tuple[str, ...]:
    return ("export", "-p", name, "--release", "v1.0", *address, "--out", str(out))


def test_a_target_given_as_a_format_is_told_to_use_target(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    out = tmp_path / "out"

    result = run(root, *_export_args(name, "--format", "yolo26", out=out))

    assert result.exit_code == 1, result.output
    assert "'yolo26' is an export target, not a format. Use --target yolo26." in result.stderr
    assert "resolves to format 'ultralytics'" in result.stderr
    assert not out.exists()


def test_the_target_correction_survives_json_under_the_same_code(
    root: Path, tmp_path: Path
) -> None:
    name = published_release(root, tmp_path)

    result = run(root, *_export_args(name, "--format", "yolo26", out=tmp_path / "o"), "--json")

    assert result.exit_code == 1, result.output
    error = json.loads(result.stdout)["error"]
    assert error["code"] == "EXPORT_FORMAT_NOT_FOUND"
    assert "Use --target yolo26" in error["message"]
    assert "installed formats:" in error["message"]


def test_a_format_given_as_a_target_is_told_to_use_format(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)

    result = run(root, *_export_args(name, "--target", "ultralytics", out=tmp_path / "out"))

    assert result.exit_code == 1, result.output
    assert "'ultralytics' is an installed format, not a target. Use --format ultralytics." in (
        result.stderr
    )
    assert not (tmp_path / "out").exists()


def test_the_format_correction_names_the_current_format_when_a_former_name_was_typed(
    root: Path, tmp_path: Path
) -> None:
    name = published_release(root, tmp_path)

    result = run(root, *_export_args(name, "--target", "yolo", out=tmp_path / "out"))

    assert result.exit_code == 1, result.output
    assert "Use --format ultralytics." in result.stderr


def test_a_name_that_is_neither_gets_no_recommendation(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)

    for flag in ("--format", "--target"):
        result = run(root, *_export_args(name, flag, "nothing-here", out=tmp_path / "out"))
        assert result.exit_code == 1, result.output
        assert "Use --" not in result.stderr.split("A target names")[0]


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


def test_a_deprecated_alias_still_resolves_beside_a_target_of_that_name(
    root: Path, tmp_path: Path
) -> None:
    name = published_release(root, tmp_path)
    run(root, *_export_args(name, "--format", "yolo", "--allow-lossy", out=tmp_path / "out"))

    result = run(
        root, *_export_args(name, "--format", "yolo", "--allow-lossy", out=tmp_path / "out2")
    )

    assert result.exit_code == 0, result.output
    assert "--format yolo is deprecated" in result.stderr
    assert "export target" not in result.stderr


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


@pytest.mark.parametrize(
    ("command", "flag", "value", "advice"),
    [
        ("quality", "--format", "yolo26", "Use --target yolo26"),
        ("quality", "--target", "ultralytics", "Use --format ultralytics"),
    ],
)
def test_release_quality_gives_the_same_correction(
    root: Path, tmp_path: Path, command: str, flag: str, value: str, advice: str
) -> None:
    name = published_release(root, tmp_path)

    result = run(root, "release", command, "v1.0", "-p", name, flag, value)

    assert result.exit_code == 1, result.output
    assert advice in result.stderr


@pytest.mark.parametrize(
    ("flag", "value", "advice"),
    [("--format", "yolo26", "Use --target yolo26"), ("--target", "ultralytics", "Use --format")],
)
def test_recipe_assess_gives_the_same_correction(
    root: Path, tmp_path: Path, flag: str, value: str, advice: str
) -> None:
    name = published_release(root, tmp_path)

    result = run(
        root, "recipe", "assess", "-p", name, "--release", "v1.0", flag, value,
        "--resize", "letterbox:64x64",
    )  # fmt: skip

    assert result.exit_code == 1, result.output
    assert advice in result.stderr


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
