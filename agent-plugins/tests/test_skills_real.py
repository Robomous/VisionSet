"""The skills' workflows, driven against a real server the launcher started.

This checkout's wheel is installed through the launcher's bootstrap, offline, as in
`test_launch_real`. Each phase takes its tool names, in order, from the numbered steps of the
skill that prescribes it, so a skill and the server cannot drift apart without a failure here,
and every call has to succeed with the arguments the scenario sends.
"""

from __future__ import annotations

import base64
import json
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
from test_launch_real import (
    LAUNCHER,
    REPO_PYTHON,
    TAG,
    Session,
    kill_tagged,
    offline_runtime_env,
    release_sessions,
    repository_site_packages,
)
from validate_skills import SKILLS, check_identifiers, ordered_tools, served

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
    return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")


@unittest.skipIf(not Path("/proc/self/environ").exists(), "needs Linux /proc")
class SkillWorkflowTest(unittest.TestCase):
    _scratch: tempfile.TemporaryDirectory[str]
    root: Path
    session: Session
    tag: str
    listing: list[dict[str, Any]]
    names: set[str]
    vocabulary: set[str]
    ident: int

    @classmethod
    def setUpClass(cls) -> None:
        site = repository_site_packages()
        cls._scratch = tempfile.TemporaryDirectory()
        cls.root = Path(cls._scratch.name).resolve()
        env = offline_runtime_env(cls.root, site)
        workspace = cls.root / "workspace"
        subprocess.run(
            [str(_support.REPO / ".venv" / "bin" / "visionset"), "init", str(workspace)],
            env=env,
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
        env[TAG] = cls.tag
        cls.session = Session(str(REPO_PYTHON), LAUNCHER, env, workspace)
        cls.ident = 10
        try:
            cls.session.handshake()
            cls.listing = cls.session.request(2, "tools/list", {})["result"]["tools"]
        except BaseException:
            cls.tearDownClass()
            raise
        cls.names, cls.vocabulary = served(cls.listing)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.session.close_stdin()
        try:
            cls.session.wait(60)
        finally:
            kill_tagged(cls.tag)
            release_sessions()
            cls._scratch.cleanup()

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

    def refusal(self, tool: str, **arguments: Any) -> dict[str, Any]:
        document = self.raw(tool, arguments)["structuredContent"]
        self.assertIn("error", document, f"{tool} {arguments}")
        error: dict[str, Any] = document["error"]
        return error

    def walk(self, name: str, section: str, steps: dict[str, Callable[[], object]]) -> list[str]:
        """Run `steps` in the order the skill's section names them; each one it names, once."""
        order = ordered_tools(skill(name), self.names, section)
        self.assertEqual(sorted(order), sorted(steps), f"{name}: {section}")
        for tool in order:
            try:
                steps[tool]()
            except AssertionError as error:
                raise AssertionError(f"{name} ({section}), step `{tool}`: {error}") from error
        return order

    def test_every_identifier_in_the_skills_is_served(self) -> None:
        self.assertEqual(check_identifiers(self.names, self.vocabulary), [])

    def test_the_read_only_skills_name_only_read_only_tools(self) -> None:
        hints = {tool["name"]: (tool.get("annotations") or {}) for tool in self.listing}
        for name in ("explore", "setup"):
            for tool in ordered_tools(skill(name), self.names, "Steps"):
                with self.subTest(skill=name, tool=tool):
                    self.assertIs(hints[tool].get("readOnlyHint"), True)

    def test_the_cycle_the_skills_prescribe(self) -> None:
        state: dict[str, Any] = {}
        project = "road-signs"
        classes = [
            {"name": "sign", "geometries": ["bbox"]},
            {"name": "road", "geometries": ["classification_tag"]},
        ]

        def create_project() -> None:
            self.call("create_project", name=project)

        def preview() -> None:
            answer = self.call("preview_schema_change", project=project, classes=classes)
            self.assertFalse(answer["is_refused"])

        def ingest() -> None:
            answer = self.call("ingest", project=project, path=str(self.root / "incoming"))
            self.assertEqual((answer["created"], answer["failed"]), (3, 0))
            state["batch"] = answer["batch_id"]

        self.walk(
            "ingest",
            "Images from a folder",
            {
                "list_projects": lambda: self.call("list_projects"),
                "create_project": create_project,
                "get_schema": lambda: self.assertEqual(
                    self.refusal("get_schema", project=project)["code"], "SCHEMA_NOT_FOUND"
                ),
                "preview_schema_change": preview,
                "create_schema_version": lambda: self.call(
                    "create_schema_version", project=project, classes=classes
                ),
                "ingest": ingest,
                "get_batch": lambda: self.assertEqual(
                    self.call("get_batch", batch_id=state["batch"])["state"], "draft"
                ),
            },
        )

        looked: dict[str, bytes] = {}

        def approve() -> None:
            answer = self.call("approve_batch", batch_id=state["batch"], start=True)
            self.assertTrue(answer["started"])
            state["job"] = answer["jobs"][0]["id"]

        def start_batch() -> None:
            self.assertEqual(
                self.call("get_batch", batch_id=state["batch"])["state"],
                "in_annotation",
                "`start_batch` is needed only when not started",
            )

        def pending() -> None:
            items = self.call("next_pending_assets", job_id=state["job"], count=10)["items"]
            self.assertEqual(len(items), 3)
            state["pending"] = [item["id"] for item in items]

        def look() -> None:
            for asset in state["pending"]:
                preview = self.call("get_asset_image", project=project, asset_id=asset)
                self.assertEqual((preview["width"], preview["height"]), (WIDTH, HEIGHT))
                self.assertLess(preview["image_width"], WIDTH)
                self.assertAlmostEqual(preview["scale"], WIDTH / preview["image_width"])
                result = self.raw(
                    "get_asset_image", {"project": project, "asset_id": asset, "full": True}
                )
                self.assertEqual(result["structuredContent"]["scale"], 1)
                image = next(part for part in result["content"] if part["type"] == "image")
                looked[asset] = base64.b64decode(image["data"])

        def existing() -> None:
            for asset in state["pending"]:
                found = self.call("list_asset_annotations", job_id=state["job"], asset_id=asset)
                self.assertEqual(found["items"], [])

        def add() -> None:
            written = []
            for asset in state["pending"]:
                measured = bright_box(looked[asset])
                if measured is None:
                    continue
                x, y, w, h = measured
                if (w, h) == (1, 1):
                    geometry: dict[str, Any] = {"type": "classification_tag"}
                    label = "road"
                else:
                    geometry = {"type": "bbox", "x": x, "y": y, "width": w, "height": h}
                    label = "sign"
                written.append(
                    {
                        "asset_id": asset,
                        "label_class": label,
                        "geometry": geometry,
                        "provenance": "model",
                        "model_ref": "skills-test@1",
                    }
                )
            answer = self.call("add_annotations", job_id=state["job"], annotations=written)
            self.assertTrue(answer["job_started"])
            state["annotations"] = answer["items"]
            box = next(item for item in answer["items"] if item["label_class"] == "sign")
            geometry = box["geometry"]
            self.assertEqual(
                (geometry["x"], geometry["y"], geometry["width"], geometry["height"]), SIGN
            )
            state["blank"] = next(
                asset
                for asset in state["pending"]
                if asset not in {item["asset_id"] for item in answer["items"]}
            )

        def skip() -> None:
            answer = self.call(
                "set_asset_progress",
                job_id=state["job"],
                asset_id=state["blank"],
                progress="skipped",
            )
            self.assertFalse(answer["job_started"])

        def correct() -> None:
            box = next(item for item in state["annotations"] if item["label_class"] == "sign")
            self.call(
                "update_annotations",
                job_id=state["job"],
                annotations=[
                    {
                        "id": box["id"],
                        "label_class": "sign",
                        "geometry": box["geometry"],
                        "provenance": "model",
                        "model_ref": "skills-test@1",
                    }
                ],
            )

        def remaining() -> None:
            self.assertEqual(
                self.call("next_pending_assets", job_id=state["job"], count=10)["items"], []
            )
            listed = self.call("list_batch_assets", batch_id=state["batch"])
            self.assertNotIn("pre_labeled", json.dumps(listed))

        self.walk(
            "annotate",
            "Steps",
            {
                "get_batch": lambda: self.assertEqual(
                    self.call("get_batch", batch_id=state["batch"])["state"], "draft"
                ),
                "get_schema": lambda: self.call("get_schema", project=project),
                "approve_batch": approve,
                "start_batch": start_batch,
                "next_pending_assets": pending,
                "get_asset_image": look,
                "list_asset_annotations": existing,
                "add_annotations": add,
                "set_asset_progress": skip,
                "update_annotations": correct,
                "list_batch_assets": remaining,
            },
        )

        release = "v1"

        def finish() -> None:
            answer = self.call("finish_batch", batch_id=state["batch"], promote=True)
            self.assertEqual((answer["state"], answer["promoted"]), ("completed", 2))

        def publish() -> None:
            split = {"train": 0.5, "val": 0.25, "test": 0.25, "seed": 7}
            answer = self.call("publish_release", project=project, tag=release, split=split)
            self.assertEqual(answer["asset_count"], 2)

        self.walk(
            "release",
            "Steps",
            {
                "get_batch": lambda: self.assertIn(
                    "complete", self.call("get_batch", batch_id=state["batch"])["allowed_actions"]
                ),
                "finish_batch": finish,
                "dataset_stats": lambda: self.assertEqual(
                    self.call("dataset_stats", project=project)["asset_count"], 2
                ),
                "list_releases": lambda: self.assertEqual(
                    self.call("list_releases", project=project)["items"], []
                ),
                "publish_release": publish,
                "verify_release": lambda: self.assertTrue(
                    self.call("verify_release", project=project, tag=release)["ok"]
                ),
            },
        )

        out = self.root / "out"

        def check() -> None:
            for name in FORMATS:
                state[name] = self.call("check_export", project=project, tag=release, format=name)
            self.assertFalse(state[DROPS_TAGS]["compatible"])

        def export(name: str) -> None:
            dest = out / name
            report = state[name]
            if report["compatible"] and not report["format_is_lossy"]:
                self.call(
                    "export_release", project=project, tag=release, format=name, dest=str(dest)
                )
                return
            # Without the person's consent what `check_export` showed is refused, nothing is
            # written, and the refusal names the one parameter that would carry the consent.
            refused = self.refusal(
                "export_release", project=project, tag=release, format=name, dest=str(dest)
            )
            self.assertEqual(refused["code"], "LOSSY_EXPORT_NOT_CONSENTED")
            self.assertEqual(refused["retry_with"], "allow_lossy")
            self.assertEqual(refused["detail"]["compatibility"]["format"], name)
            self.assertFalse(dest.exists() and any(dest.iterdir()))
            # Consent given: `retry_with` followed once.
            self.call(
                "export_release",
                project=project,
                tag=release,
                format=name,
                dest=str(dest),
                **{refused["retry_with"]: True},
            )

        def exports() -> None:
            for name in FORMATS:
                export(name)
                self.assertTrue((out / name / "visionset-export-report.json").is_file())

        self.walk(
            "export",
            "Steps",
            {
                "list_releases": lambda: self.assertEqual(
                    [item["tag"] for item in self.call("list_releases", project=project)["items"]],
                    [release],
                ),
                "list_export_targets": lambda: self.call("list_export_targets"),
                "list_formats": lambda: self.assertTrue(
                    set(FORMATS) <= {item["name"] for item in self.call("list_formats")["items"]}
                ),
                "check_export": check,
                "export_release": exports,
            },
        )

        imported = "imported"

        def inspect() -> None:
            self.call("create_project", name=imported)
            plan = self.call(
                "inspect_import", project=imported, format=ROUND_TRIP, path=str(out / ROUND_TRIP)
            )
            self.assertEqual(plan["conflicts"], [])
            state["loss_kinds"] = plan["loss_kinds"]

        def import_dataset() -> None:
            arguments: dict[str, Any] = {}
            if state["loss_kinds"]:
                arguments["consent_lossy"] = state["loss_kinds"]
            answer = self.call(
                "import_dataset",
                project=imported,
                format=ROUND_TRIP,
                path=str(out / ROUND_TRIP),
                **arguments,
            )
            state["imported_batch"] = answer["batch_id"]

        self.walk(
            "ingest",
            "A labeled dataset",
            {
                "format_matrix": lambda: self.assertIn(
                    (ROUND_TRIP, "import"),
                    {
                        (item["format"], item["direction"])
                        for item in self.call("format_matrix")["items"]
                    },
                ),
                "inspect_import": inspect,
                "import_dataset": import_dataset,
                "get_batch": lambda: self.assertEqual(
                    self.call("get_batch", batch_id=state["imported_batch"])["state"], "approved"
                ),
            },
        )

        before = [
            self.call("get_batch", batch_id=state["batch"]),
            self.call("dataset_stats", project=project),
            self.call("list_releases", project=project),
        ]
        sign = next(item for item in state["annotations"] if item["label_class"] == "sign")
        self.walk(
            "explore",
            "Steps",
            {
                "list_projects": lambda: self.call("list_projects"),
                "get_project": lambda: self.call("get_project", project=project),
                "get_schema": lambda: self.call("get_schema", project=project),
                "list_batches": lambda: self.call("list_batches", project=project),
                "get_batch": lambda: self.call("get_batch", batch_id=state["batch"]),
                "list_batch_assets": lambda: self.call(
                    "list_batch_assets", batch_id=state["batch"]
                ),
                "get_job": lambda: self.call("get_job", job_id=state["job"]),
                "list_project_assets": lambda: self.call("list_project_assets", project=project),
                "get_asset_image": lambda: self.call(
                    "get_asset_image", project=project, asset_id=sign["asset_id"]
                ),
                "list_asset_annotations": lambda: self.call(
                    "list_asset_annotations", job_id=state["job"], asset_id=sign["asset_id"]
                ),
                "dataset_stats": lambda: self.call("dataset_stats", project=project),
                "list_releases": lambda: self.call("list_releases", project=project),
                "verify_release": lambda: self.call("verify_release", project=project, tag=release),
                "list_export_targets": lambda: self.call("list_export_targets"),
                "list_formats": lambda: self.call("list_formats"),
                "check_export": lambda: self.call(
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
                "get_workspace_settings": lambda: self.call("get_workspace_settings"),
                "list_projects": lambda: self.assertEqual(
                    sorted(item["name"] for item in self.call("list_projects")["items"]),
                    [imported, project],
                ),
            },
        )


if __name__ == "__main__":
    unittest.main()
