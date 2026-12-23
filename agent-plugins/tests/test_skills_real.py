"""The skills' workflows, driven against a real server the launcher started.

This checkout's wheel is installed through the launcher's bootstrap, offline, as in
`test_launch_real`, whose runtime is reused when that module already ran. Each phase takes its tool
names, in order, from the numbered steps of the skill that prescribes it, and each call's
parameters from the call the skill writes for that tool: a literal the skill writes is sent as
written, and every other parameter it names must be one the scenario has a value for. A tool, a
parameter or a literal changed in a skill therefore changes what is sent, and every call has to
succeed.
"""

from __future__ import annotations

import base64
import json
import re
import struct
import subprocess
import tempfile
import unittest
import uuid
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import _support
from bootstrap import DATA_ENV
from test_launch_real import (
    LAUNCHER,
    REPO_PYTHON,
    TAG,
    PublishedRuntime,
    Session,
    kill_tagged,
    offline_runtime_env,
    release_sessions,
    repository_site_packages,
)
from validate_skills import (
    DESTRUCTIVE_SENTENCE,
    HIDDEN,
    INFERENCE_TOOLS,
    MISSING,
    READ_ONLY,
    SKILLS,
    calls,
    check_identifiers,
    ordered_tools,
    served,
    undocumented,
)

WIDTH, HEIGHT = 640, 480
SIGN = (200, 120, 160, 100)
# `cvat-images` carries both classes and imports back; `coco` drops the tag.
ROUND_TRIP, DROPS_TAGS = "cvat-images", "coco"
FORMATS = (ROUND_TRIP, DROPS_TAGS)


def png(width: int, height: int, box: tuple[int, int, int, int] | None = None) -> bytes:
    """A black RGB image with an optional white rectangle, rows unfiltered."""
    rows = []
    for y in range(height):
        row = bytearray(width * 3)
        if box is not None and box[1] <= y < box[1] + box[3]:
            row[box[0] * 3 : (box[0] + box[2]) * 3] = b"\xff" * (box[2] * 3)
        rows.append(b"\x00" + bytes(row))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + chunk(b"IEND", b"")
    )


def bright_box(data: bytes) -> tuple[int, int, int, int] | None:
    """Measure the white rectangle of an image `png` wrote; None when it has none."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    offset, idat, width, height = 8, b"", 0, 0
    while offset < len(data):
        (length,) = struct.unpack(">I", data[offset : offset + 4])
        kind, body = data[offset + 4 : offset + 8], data[offset + 8 : offset + 8 + length]
        if kind == b"IHDR":
            width, height = struct.unpack(">II", body[:8])
        elif kind == b"IDAT":
            idat += body
        offset += 12 + length
    raw = zlib.decompress(idat)
    stride = 1 + width * 3
    xs, ys = [], []
    for y in range(height):
        row = raw[y * stride : (y + 1) * stride]
        assert row[0] == 0, "a filtered row; this decoder reads only what `png` writes"
        for x in range(width):
            if row[1 + x * 3] == 0xFF:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1


def skill(name: str) -> str:
    return (SKILLS / name / "SKILL.md").read_bytes().decode("utf-8")


@unittest.skipIf(not Path("/proc/self/environ").exists(), "needs Linux /proc")
class SkillWorkflowTest(unittest.TestCase):
    _scratch: tempfile.TemporaryDirectory[str]
    root: Path
    workspace: Path
    env: dict[str, str]
    session: Session
    tag: str
    listing: list[dict[str, Any]]
    ident: int

    @classmethod
    def setUpClass(cls) -> None:
        site = repository_site_packages()
        cls._scratch = tempfile.TemporaryDirectory()
        cls.root = Path(cls._scratch.name).resolve()
        cls.env = offline_runtime_env(cls.root, site)
        if PublishedRuntime.data is not None:
            cls.env[DATA_ENV] = PublishedRuntime.data
        cls.workspace = cls.root / "workspace"
        subprocess.run(
            [str(_support.REPO / ".venv" / "bin" / "visionset"), "init", str(cls.workspace)],
            env=cls.env,
            capture_output=True,
            check=True,
            timeout=120,
        )
        images = cls.root / "incoming"
        images.mkdir()
        (images / "a-sign.png").write_bytes(png(WIDTH, HEIGHT, SIGN))
        (images / "b-road.png").write_bytes(png(WIDTH, HEIGHT, (0, 0, 1, 1)))
        (images / "c-blank.png").write_bytes(png(WIDTH, HEIGHT))
        cls.tag = uuid.uuid4().hex
        cls.env[TAG] = cls.tag
        cls.session = Session(str(REPO_PYTHON), LAUNCHER, cls.env, cls.workspace)
        cls.ident = 10
        try:
            cls.session.handshake()
            cls.listing = cls.session.request(2, "tools/list", {})["result"]["tools"]
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        cls.session.close_stdin()
        try:
            cls.session.wait(60)
        finally:
            kill_tagged(cls.tag)
            release_sessions()
            cls._scratch.cleanup()

    def setUp(self) -> None:
        self.contract = served(self.listing)
        self.phase = ("", "")

    def raw(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        type(self).ident += 1
        answer = self.session.request(
            self.ident, "tools/call", {"name": tool, "arguments": arguments}
        )
        result: dict[str, Any] = answer["result"]
        self.assertFalse(result.get("isError"), f"{tool} {arguments}: {result}")
        return result

    def call(self, tool: str, **arguments: Any) -> dict[str, Any]:
        document: dict[str, Any] = self.raw(tool, arguments)["structuredContent"]
        self.assertNotIn("error", document, f"{tool} {arguments}")
        return document

    def arguments(self, tool: str, values: dict[str, Any], omit: tuple[str, ...]) -> dict[str, Any]:
        """What the skill's call for `tool` sends, given the scenario's values."""
        name, section = self.phase
        declared = calls(skill(name), self.contract.tools, section)[tool]
        free = {param for param, literal in declared.items() if literal is MISSING}
        self.assertEqual(set(values) - free, set(), f"{tool}: the skill does not name these")
        self.assertEqual(set(omit) - set(declared), set(), f"{tool}: omitted but not named")
        sent = {}
        for param, literal in declared.items():
            if param in omit:
                continue
            if literal is MISSING:
                self.assertIn(param, values, f"{tool}: the skill names {param}, no value given")
                sent[param] = values[param]
            else:
                sent[param] = literal
        return sent

    def use(self, tool: str, omit: tuple[str, ...] = (), /, **values: Any) -> dict[str, Any]:
        return self.call(tool, **self.arguments(tool, values, omit))

    def use_raw(self, tool: str, omit: tuple[str, ...] = (), /, **values: Any) -> dict[str, Any]:
        return self.raw(tool, self.arguments(tool, values, omit))

    def refused(self, tool: str, omit: tuple[str, ...] = (), /, **values: Any) -> dict[str, Any]:
        document = self.use_raw(tool, omit, **values)["structuredContent"]
        self.assertIn("error", document, f"{tool} {values}")
        error: dict[str, Any] = document["error"]
        return error

    def walk(self, name: str, section: str, steps: dict[str, Callable[[], object]]) -> None:
        """Run `steps` in the order the skill's section names them; each one it names, once."""
        text = skill(name)
        order = ordered_tools(text, self.contract.tools, section)
        self.assertEqual(sorted(order), sorted(steps), f"{name}: {section}")
        self.assertEqual(sorted(calls(text, self.contract.tools, section)), sorted(order))
        self.phase = (name, section)
        for tool in order:
            try:
                steps[tool]()
            except AssertionError as error:
                raise AssertionError(f"{name} ({section}), step `{tool}`: {error}") from error

    def test_every_identifier_in_the_skills_is_served(self) -> None:
        self.assertEqual(check_identifiers(self.contract), [])

    def test_the_inference_skill_names_every_parameter_of_its_tools(self) -> None:
        self.assertEqual(undocumented(self.contract, skill("inference"), INFERENCE_TOOLS), [])

    def test_the_hidden_tools_are_what_the_flag_adds(self) -> None:
        script = next((Path(self.env[DATA_ENV]) / "runtimes").glob("*/venv/bin/visionset"))
        command = [str(script), "mcp", "--allow-destructive", "--workspace", str(self.workspace)]
        session = Session(str(REPO_PYTHON), LAUNCHER, self.env, self.workspace, command=command)
        session.handshake()
        flagged = session.tools()
        session.close_stdin()
        self.assertEqual(session.wait(60), 0)
        self.assertEqual(set(flagged) - self.contract.tools, set(HIDDEN))
        self.assertEqual(set(re.findall(r"`(delete_\w+)`", DESTRUCTIVE_SENTENCE)), set(HIDDEN))

    def test_the_read_only_skills_name_only_read_only_tools(self) -> None:
        hints = {tool["name"]: (tool.get("annotations") or {}) for tool in self.listing}
        for name in sorted(READ_ONLY):
            for tool in ordered_tools(skill(name), self.contract.tools, "Steps"):
                with self.subTest(skill=name, tool=tool):
                    self.assertIs(hints[tool].get("readOnlyHint"), True)

    def test_the_cycle_the_skills_prescribe(self) -> None:
        state: dict[str, Any] = {}
        project = "road-signs"
        classes = [
            {"name": "sign", "geometries": ["bbox"]},
            {"name": "road", "geometries": ["classification_tag"]},
        ]

        def ingest() -> None:
            answer = self.use("ingest", project=project, path=str(self.root / "incoming"))
            self.assertEqual((answer["created"], answer["failed"]), (3, 0))
            state["batch"] = answer["batch_id"]

        self.walk(
            "ingest",
            "Images from a folder",
            {
                "list_projects": lambda: self.assertEqual(self.use("list_projects")["items"], []),
                "create_project": lambda: self.use("create_project", name=project),
                "get_schema": lambda: self.assertEqual(
                    self.refused("get_schema", project=project)["code"], "SCHEMA_NOT_FOUND"
                ),
                "preview_schema_change": lambda: self.assertFalse(
                    self.use("preview_schema_change", project=project, classes=classes)[
                        "is_refused"
                    ]
                ),
                "create_schema_version": lambda: self.use(
                    "create_schema_version", project=project, classes=classes
                ),
                "ingest": ingest,
                "get_batch": lambda: self.assertEqual(
                    self.use("get_batch", batch_id=state["batch"])["state"], "draft"
                ),
            },
        )

        looked: dict[str, bytes] = {}

        def approve() -> None:
            answer = self.use("approve_batch", batch_id=state["batch"])
            self.assertTrue(answer["started"])
            state["job"] = answer["jobs"][0]["id"]
            state["pin"] = answer["schema_version"]

        def start_batch() -> None:
            # Needed only when approval did not start the batch; it did.
            self.assertEqual(
                self.call("get_batch", batch_id=state["batch"])["state"], "in_annotation"
            )

        def pending() -> None:
            items = self.use("next_pending_assets", job_id=state["job"])["items"]
            self.assertEqual(len(items), 3)
            state["pending"] = [item["id"] for item in items]

        def look() -> None:
            for asset in state["pending"]:
                preview = self.use("get_asset_image", ("full",), project=project, asset_id=asset)
                self.assertEqual((preview["width"], preview["height"]), (WIDTH, HEIGHT))
                self.assertLess(preview["image_width"], WIDTH)
                self.assertAlmostEqual(preview["scale_x"], WIDTH / preview["image_width"])
                self.assertAlmostEqual(preview["scale_y"], HEIGHT / preview["image_height"])
                self.assertEqual(preview["scale"], preview["scale_x"])
                result = self.use_raw("get_asset_image", project=project, asset_id=asset)
                self.assertEqual(result["structuredContent"]["scale"], 1)
                image = next(part for part in result["content"] if part["type"] == "image")
                looked[asset] = base64.b64decode(image["data"])

        def existing() -> None:
            for asset in state["pending"]:
                found = self.use("list_asset_annotations", job_id=state["job"], asset_id=asset)
                self.assertEqual(found["items"], [])

        def label(asset: str, label_class: str, geometry: dict[str, Any]) -> dict[str, Any]:
            return {
                "asset_id": asset,
                "label_class": label_class,
                "geometry": geometry,
                "provenance": "model",
                "model_ref": "skills-test@1",
            }

        def add() -> None:
            written = []
            for asset in state["pending"]:
                measured = bright_box(looked[asset])
                if measured is None:
                    state["blank"] = asset
                    continue
                x, y, w, h = measured
                if (w, h) == (1, 1):
                    written.append(label(asset, "road", {"type": "classification_tag"}))
                else:
                    box = {"type": "bbox", "x": x, "y": y, "width": w, "height": h}
                    written.append(label(asset, "sign", box))
                    # A second box, drawn by mistake, for the removal step.
                    stray = {"type": "bbox", "x": 1, "y": 1, "width": 9, "height": 9}
                    written.append(label(asset, "sign", stray))
            answer = self.use("add_annotations", job_id=state["job"], annotations=written)
            self.assertTrue(answer["job_started"])
            items = answer["items"]
            sign, stray = (item for item in items if item["label_class"] == "sign")
            geometry = sign["geometry"]
            self.assertEqual(
                (geometry["x"], geometry["y"], geometry["width"], geometry["height"]), SIGN
            )
            state["sign"], state["stray"] = sign, stray

        def skip() -> None:
            answer = self.use("set_asset_progress", job_id=state["job"], asset_id=state["blank"])
            self.assertFalse(answer["job_started"])

        def correct() -> None:
            sign = state["sign"]
            edit = {key: sign[key] for key in ("id", "label_class", "geometry", "provenance")}
            edit["model_ref"] = sign["model_ref"]
            self.use("update_annotations", job_id=state["job"], annotations=[edit])

        def remove() -> None:
            self.use(
                "delete_annotations", job_id=state["job"], annotation_ids=[state["stray"]["id"]]
            )
            left = self.call(
                "list_asset_annotations", job_id=state["job"], asset_id=state["sign"]["asset_id"]
            )["items"]
            self.assertEqual([item["id"] for item in left], [state["sign"]["id"]])

        def remaining() -> None:
            self.assertEqual(
                self.call("next_pending_assets", job_id=state["job"], count=10)["items"], []
            )
            listed = self.use("list_batch_assets", batch_id=state["batch"])
            self.assertNotIn("pre_labeled", json.dumps(listed))

        self.walk(
            "annotate",
            "Steps",
            {
                "get_batch": lambda: self.assertEqual(
                    self.use("get_batch", batch_id=state["batch"])["state"], "draft"
                ),
                "get_schema": lambda: self.use("get_schema", project=project, version=1),
                "approve_batch": approve,
                "start_batch": start_batch,
                "next_pending_assets": pending,
                "get_asset_image": look,
                "list_asset_annotations": existing,
                "add_annotations": add,
                "set_asset_progress": skip,
                "update_annotations": correct,
                "delete_annotations": remove,
                "list_batch_assets": remaining,
                "confirm_pre_labeled": lambda: self.assertEqual(
                    self.use("confirm_pre_labeled", job_id=state["job"])["confirmed"], []
                ),
            },
        )

        release = "v1"
        split = {"train": 0.5, "val": 0.25, "test": 0.25, "seed": 7}

        def finish() -> None:
            answer = self.use("finish_batch", batch_id=state["batch"])
            self.assertEqual((answer["state"], answer["promoted"]), ("completed", 2))

        self.walk(
            "release",
            "Steps",
            {
                "get_batch": lambda: self.assertIn(
                    "complete", self.use("get_batch", batch_id=state["batch"])["allowed_actions"]
                ),
                "finish_batch": finish,
                "dataset_stats": lambda: self.assertEqual(
                    self.use("dataset_stats", project=project)["asset_count"], 2
                ),
                "list_releases": lambda: self.assertEqual(
                    self.use("list_releases", project=project)["items"], []
                ),
                "publish_release": lambda: self.assertEqual(
                    self.use("publish_release", project=project, tag=release, split=split)[
                        "asset_count"
                    ],
                    2,
                ),
                "verify_release": lambda: self.assertTrue(
                    self.use("verify_release", project=project, tag=release)["ok"]
                ),
            },
        )

        out = self.root / "out"

        def check() -> None:
            for name in FORMATS:
                state[name] = self.use("check_export", project=project, tag=release, format=name)
            self.assertFalse(state[DROPS_TAGS]["compatible"])

        def export(name: str) -> None:
            dest = out / name
            report = state[name]
            values = {"project": project, "tag": release, "format": name, "dest": str(dest)}
            if not report["consent_required"]:
                self.use("export_release", ("allow_lossy",), **values)
                return
            # Without the person's consent what `check_export` showed is refused, nothing is
            # written, and the refusal names the one parameter that would carry the consent.
            refused = self.refused("export_release", ("allow_lossy",), **values)
            self.assertEqual(refused["code"], "LOSSY_EXPORT_NOT_CONSENTED")
            self.assertEqual(refused["retry_with"], "allow_lossy")
            self.assertEqual(refused["detail"]["compatibility"]["format"], name)
            self.assertFalse(dest.exists() and any(dest.iterdir()))
            # Consent given: `retry_with` followed once, with the value the skill writes.
            self.assertIn(
                refused["retry_with"],
                calls(skill("export"), {"export_release"}, "Steps")["export_release"],
            )
            self.use("export_release", **values)

        def exports() -> None:
            for name in FORMATS:
                export(name)
                self.assertTrue((out / name / "visionset-export-report.json").is_file())

        self.walk(
            "export",
            "Steps",
            {
                "list_releases": lambda: self.assertEqual(
                    [item["tag"] for item in self.use("list_releases", project=project)["items"]],
                    [release],
                ),
                "list_export_targets": lambda: self.use("list_export_targets"),
                "list_formats": lambda: self.assertTrue(
                    set(FORMATS) <= {item["name"] for item in self.use("list_formats")["items"]}
                ),
                "check_export": check,
                "export_release": exports,
            },
        )

        imported = "imported"
        source = str(out / ROUND_TRIP)

        def inspect() -> None:
            self.call("create_project", name=imported)
            plan = self.use("inspect_import", project=imported, format=ROUND_TRIP, path=source)
            self.assertEqual(plan["conflicts"], [])
            state["loss_kinds"] = plan["loss_kinds"]

        def import_dataset() -> None:
            values = {"project": imported, "format": ROUND_TRIP, "path": source}
            if state["loss_kinds"]:
                answer = self.use("import_dataset", consent_lossy=state["loss_kinds"], **values)
            else:
                answer = self.use("import_dataset", ("consent_lossy",), **values)
            state["imported_batch"] = answer["batch_id"]

        self.walk(
            "ingest",
            "A labeled dataset",
            {
                "format_matrix": lambda: self.assertIn(
                    (ROUND_TRIP, "import"),
                    {
                        (item["format"], item["direction"])
                        for item in self.use("format_matrix")["items"]
                    },
                ),
                "inspect_import": inspect,
                "import_dataset": import_dataset,
                "get_batch": lambda: self.assertEqual(
                    self.use("get_batch", batch_id=state["imported_batch"])["state"], "approved"
                ),
            },
        )

        before = [
            self.call("get_batch", batch_id=state["batch"]),
            self.call("dataset_stats", project=project),
            self.call("list_releases", project=project),
        ]
        sign = state["sign"]
        self.walk(
            "explore",
            "Steps",
            {
                "list_projects": lambda: self.use("list_projects"),
                "get_project": lambda: self.use("get_project", project=project),
                "get_schema": lambda: self.use("get_schema", project=project),
                "list_batches": lambda: self.use("list_batches", project=project),
                "get_batch": lambda: self.use("get_batch", batch_id=state["batch"]),
                "list_batch_assets": lambda: self.use("list_batch_assets", batch_id=state["batch"]),
                "get_job": lambda: self.use("get_job", job_id=state["job"]),
                "list_project_assets": lambda: self.use("list_project_assets", project=project),
                "get_asset_image": lambda: self.use(
                    "get_asset_image", project=project, asset_id=sign["asset_id"]
                ),
                "list_asset_annotations": lambda: self.use(
                    "list_asset_annotations", job_id=state["job"], asset_id=sign["asset_id"]
                ),
                "get_depth": lambda: self.assertEqual(
                    self.refused("get_depth", project=project, asset_id=sign["asset_id"])["code"],
                    "DEPTH_NOT_FOUND",
                ),
                "dataset_stats": lambda: self.use("dataset_stats", project=project),
                "list_providers": lambda: self.use("list_providers"),
                "list_inference_connections": lambda: self.use("list_inference_connections"),
                "list_releases": lambda: self.use("list_releases", project=project),
                "verify_release": lambda: self.use("verify_release", project=project, tag=release),
                "list_export_targets": lambda: self.use("list_export_targets"),
                "list_formats": lambda: self.use("list_formats"),
                "check_export": lambda: self.use(
                    "check_export", project=project, tag=release, format=DROPS_TAGS
                ),
            },
        )
        after = [
            self.call("get_batch", batch_id=state["batch"]),
            self.call("dataset_stats", project=project),
            self.call("list_releases", project=project),
        ]
        self.assertEqual(before, after)

        self.walk(
            "setup",
            "Steps",
            {
                "get_workspace_settings": lambda: self.use("get_workspace_settings"),
                "list_projects": lambda: self.assertEqual(
                    sorted(item["name"] for item in self.use("list_projects")["items"]),
                    [imported, project],
                ),
            },
        )

        self.model_assisted_labeling()

    def model_assisted_labeling(self) -> None:
        state: dict[str, Any] = {}
        project = "model-demo"
        classes = [
            {"name": "car", "geometries": ["bbox"]},
            {"name": "weather", "geometries": ["classification_tag"]},
        ]
        images = self.root / "model-images"
        images.mkdir()
        (images / "one.png").write_bytes(png(WIDTH, HEIGHT, SIGN))
        self.call("create_project", name=project)
        self.call("create_schema_version", project=project, classes=classes)
        state["batch"] = self.call("ingest", project=project, path=str(images))["batch_id"]
        approved = self.call("approve_batch", batch_id=state["batch"], start=True)
        state["job"] = approved["jobs"][0]["id"]
        state["asset"] = self.call("list_batch_assets", batch_id=state["batch"])["items"][0]["id"]
        connection = self.call(
            "create_inference_connection",
            name="multi",
            connection_type="local",
            model_id="visionset/stub-segmenter",
            model_revision="multitask",
            device="cpu",
            precision="fp32",
        )
        refused = self.raw(
            "get_pre_label_plan", {"batch_id": state["batch"], "connection": connection["id"]}
        )["structuredContent"]
        self.assertEqual(refused["error"]["code"], "INFERENCE_CONNECTION_NOT_SET_UP")
        self.call("download_connection_weights", connection=connection["id"])
        ask = {"connection": connection["id"], "task": "detect", "prompt": "class_list"}

        def plan() -> None:
            answer = self.use(
                "get_pre_label_plan", batch_id=state["batch"], geometries=["bbox"], **ask
            )
            self.assertEqual(answer["asked_classes"], ["car"])
            self.assertEqual(answer["prompt"], "class_list")

        def propose() -> None:
            answer = self.use(
                "propose_annotations",
                job_id=state["job"],
                asset_id=state["asset"],
                geometries=["bbox"],
                class_geometries={"car": ["bbox"]},
                **ask,
            )
            self.assertEqual([one["label_class"] for one in answer["proposals"]], ["car"])
            state["proposed"] = answer
            stored = self.call(
                "list_asset_annotations", job_id=state["job"], asset_id=state["asset"]
            )
            self.assertEqual(stored["items"], [])

        def accept() -> None:
            answer = self.use(
                "accept_proposals",
                job_id=state["job"],
                origin=state["proposed"]["origin"],
                proposals=state["proposed"]["proposals"],
            )
            self.assertEqual(len(answer["written"]), 1)
            self.assertEqual(answer["written"][0]["provenance"], "model")

        def stored() -> None:
            stored = self.use(
                "list_asset_annotations", job_id=state["job"], asset_id=state["asset"]
            )
            self.assertEqual([one["label_class"] for one in stored["items"]], ["car"])
            listed = self.call("list_batch_assets", batch_id=state["batch"])
            self.assertEqual(listed["items"][0]["progress"], "pre_labeled")

        self.walk(
            "inference",
            "Steps",
            {
                "list_providers": lambda: self.use("list_providers"),
                "list_inference_connections": lambda: self.assertEqual(
                    self.use("list_inference_connections")["items"][0]["setup_state"], "ready"
                ),
                "get_batch": lambda: self.use("get_batch", batch_id=state["batch"]),
                "get_schema": lambda: self.use("get_schema", project=project, version=1),
                "get_pre_label_plan": plan,
                "get_asset_image": lambda: self.use(
                    "get_asset_image", project=project, asset_id=state["asset"]
                ),
                "propose_annotations": propose,
                "accept_proposals": accept,
                "list_asset_annotations": stored,
                "pre_label_job": lambda: self.assertEqual(
                    self.use(
                        "pre_label_job",
                        job_id=state["job"],
                        geometries=["bbox"],
                        **ask,
                    )["assets_labeled"],
                    0,
                ),
            },
        )


if __name__ == "__main__":
    unittest.main()
