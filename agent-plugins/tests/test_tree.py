from __future__ import annotations

import gzip
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import _support
import bundle
from bootstrap import (
    DATA_ENV,
    INSTALL_TIMEOUT,
    LOCK_TIMEOUT,
    NO_BOOTSTRAP_ENV,
    PIP_ENV_KEEP,
    PROXY_ENV,
    VALIDATION_TIMEOUT,
)
from build_archive import PLATFORMS, asset_name, build, members, verify
from build_archive import main as build_main
from bundle import (
    CLAUDE_MCP,
    CODEX_MANIFEST,
    CODEX_MCP,
    GEMINI_MANIFEST,
    GENERATED,
    MARKETPLACES,
    MCP_REPORTING_POLICY,
    PLUGIN_ROOT,
    REPORTING_POLICY,
    REPORTING_POLICY_SOURCE,
    REPOSITORY_FILES,
    BundleError,
    load_metadata,
    plugin_version,
    project_policy,
    read_version,
    render,
    render_marketplaces,
    render_repository_files,
    stale,
)
from discover import OVERRIDE_ENV, PROBE_TIMEOUT
from launcher import (
    ALLOW_DESTRUCTIVE_ENV,
    LOCK_WAIT,
    SERVER_START,
    WORKSPACE_ENV,
    start_deadline,
)

EXPECTED = (
    ".agents/plugins/marketplace.json",
    ".claude-plugin/marketplace.json",
    "agent-plugins/README.md",
    "agent-plugins/metadata.json",
    "agent-plugins/packages/visionset/.claude-plugin/plugin.json",
    "agent-plugins/packages/visionset/.codex-plugin/plugin.json",
    "agent-plugins/packages/visionset/.mcp.json",
    "agent-plugins/packages/visionset/codex.mcp.json",
    "agent-plugins/packages/visionset/gemini-extension.json",
    "agent-plugins/packages/visionset/reporting/issue.py",
    "agent-plugins/packages/visionset/reporting/policy.md",
    "agent-plugins/packages/visionset/runtime/bundle.json",
    "agent-plugins/packages/visionset/runtime/discover.py",
    "agent-plugins/packages/visionset/runtime/bootstrap.py",
    "agent-plugins/packages/visionset/runtime/launch.py",
    "agent-plugins/packages/visionset/runtime/launcher.py",
    "agent-plugins/packages/visionset/skills/annotate/SKILL.md",
    "agent-plugins/packages/visionset/skills/explore/SKILL.md",
    "agent-plugins/packages/visionset/skills/export/SKILL.md",
    "agent-plugins/packages/visionset/skills/ingest/SKILL.md",
    "agent-plugins/packages/visionset/skills/release/SKILL.md",
    "agent-plugins/packages/visionset/skills/report/SKILL.md",
    "agent-plugins/packages/visionset/skills/setup/SKILL.md",
    "agent-plugins/packages/visionset/skills/setup/references/runtime-errors.md",
    "agent-plugins/schemas/claude-marketplace.schema.json",
    "agent-plugins/schemas/codex-marketplace.schema.json",
    "agent-plugins/schemas/claude-plugin.schema.json",
    "agent-plugins/schemas/codex-plugin.schema.json",
    "agent-plugins/schemas/claude-mcp.schema.json",
    "agent-plugins/schemas/gemini-extension.schema.json",
    "agent-plugins/schemas/codex-mcp.schema.json",
    "agent-plugins/schemas/runtime-bundle.schema.json",
    "agent-plugins/tools/build_archive.py",
    "agent-plugins/tools/bundle.py",
    "agent-plugins/tools/render_manifests.py",
    "agent-plugins/tools/validate_manifests.py",
    "agent-plugins/tools/validate_skills.py",
)


def current() -> dict[str, str]:
    return render(load_metadata(), read_version())


def render_check(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_support.TOOLS / "render_manifests.py"),
            "--check",
            "--root",
            str(root),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


class TreeTest(unittest.TestCase):
    def test_expected_paths_exist(self) -> None:
        missing = [path for path in EXPECTED if not (_support.REPO / path).exists()]
        self.assertEqual(missing, [])

    def test_committed_files_are_what_the_generator_writes(self) -> None:
        files = current()
        self.assertEqual(sorted(files), sorted(GENERATED))
        self.assertEqual(stale(PLUGIN_ROOT, files), [])

    def test_committed_marketplaces_are_what_the_generator_writes(self) -> None:
        files = render_marketplaces(load_metadata(), read_version())
        self.assertEqual(sorted(files), sorted(MARKETPLACES))
        self.assertEqual(stale(_support.REPO, files, MARKETPLACES), [])

    def test_a_version_change_is_drift(self) -> None:
        drift = stale(PLUGIN_ROOT, render(load_metadata(), "9.9.9"))
        for relative in (".claude-plugin/plugin.json", CODEX_MANIFEST, "runtime/bundle.json"):
            self.assertIn(relative, drift)

    def test_a_hand_edit_is_drift(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            copy = Path(scratch) / "visionset"
            shutil.copytree(PLUGIN_ROOT, copy)
            manifest = copy / ".mcp.json"
            manifest.write_text(manifest.read_text(encoding="utf-8").replace("python3", "python"))
            self.assertEqual(stale(copy, current()), [".mcp.json"])

    def test_a_file_the_generator_no_longer_writes_is_drift(self) -> None:
        files = {key: value for key, value in current().items() if key != CODEX_MCP}
        self.assertEqual(stale(PLUGIN_ROOT, files), [CODEX_MCP])

    def test_check_mode_passes_on_the_committed_tree(self) -> None:
        result = render_check(PLUGIN_ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_check_mode_fails_on_drift_and_names_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            copy = Path(scratch) / "visionset"
            shutil.copytree(PLUGIN_ROOT, copy)
            (copy / CODEX_MANIFEST).write_text("{}\n", encoding="utf-8")
            result = render_check(copy)
            self.assertEqual(result.returncode, 1)
            self.assertIn(CODEX_MANIFEST, result.stderr)
            self.assertEqual((copy / CODEX_MANIFEST).read_text(encoding="utf-8"), "{}\n")

    def test_the_reporting_policy_is_the_documentation_page_with_absolute_links(self) -> None:
        source = (_support.REPO / REPORTING_POLICY_SOURCE).read_text(encoding="utf-8")
        projected = current()[REPORTING_POLICY]
        self.assertIn(REPORTING_POLICY_SOURCE, projected.splitlines()[0])
        relink = re.compile(r"\]\([^)]*\)")
        body = projected.split("\n", 2)[2]
        self.assertEqual(relink.sub("]()", body), relink.sub("]()", source))
        for target in re.findall(r"\]\(([^)\s]+)\)", projected):
            self.assertTrue(target.startswith(("https://", "#")), target)

    def test_the_mcp_server_serves_the_same_policy_the_plugin_ships(self) -> None:
        files = render_repository_files(load_metadata(), read_version())
        self.assertEqual(sorted(files), sorted(REPOSITORY_FILES))
        self.assertEqual(stale(_support.REPO, files, REPOSITORY_FILES), [])
        self.assertEqual(files[MCP_REPORTING_POLICY], current()[REPORTING_POLICY])

    def test_an_edit_to_the_policy_source_is_drift_until_rendered(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            source = Path(scratch) / REPORTING_POLICY_SOURCE
            source.parent.mkdir(parents=True)
            original = (_support.REPO / REPORTING_POLICY_SOURCE).read_text(encoding="utf-8")
            source.write_text(original + "\nA rule added to the page.\n", encoding="utf-8")
            with mock.patch.object(bundle, "REPO", Path(scratch)):
                files = current()
        self.assertIn("A rule added to the page.", files[REPORTING_POLICY])
        self.assertEqual(stale(PLUGIN_ROOT, files), [REPORTING_POLICY])

    def test_a_policy_link_resolves_against_its_source_and_stays_in_the_repository(self) -> None:
        base = "https://github.com/o/r"
        text = (
            "[a](../../SECURITY.md) [b](install.md#check-it) [c](#authorship) [d](https://x.test/)"
        )
        self.assertIn(
            "[a](https://github.com/o/r/blob/main/SECURITY.md) "
            "[b](https://github.com/o/r/blob/main/docs/content/install.md#check-it) "
            "[c](#authorship) [d](https://x.test/)",
            project_policy(text, "docs/content/reporting.md", base),
        )
        with self.assertRaises(BundleError):
            project_policy("[x](../../../outside.md)", "docs/content/reporting.md", base)

    def test_no_generated_declaration_allows_destructive_tools(self) -> None:
        for relative, text in current().items():
            with self.subTest(file=relative):
                self.assertNotIn("allow-destructive", text)
                committed = (PLUGIN_ROOT / relative).read_text(encoding="utf-8")
                self.assertNotIn("allow-destructive", committed)


class DeclarationTest(unittest.TestCase):
    """What each client is told to run, and what Codex is told to pass through."""

    def server(self, relative: str) -> dict[str, Any]:
        document: dict[str, Any] = json.loads(current()[relative])
        server: dict[str, Any] = document["mcpServers"]["visionset"]
        return server

    def test_both_clients_run_the_launcher_isolated(self) -> None:
        for relative in (CLAUDE_MCP, CODEX_MCP):
            with self.subTest(file=relative):
                server = self.server(relative)
                self.assertEqual(server["command"], "python3")
                self.assertEqual(server["args"][0], "-I")
                self.assertTrue(server["args"][1].endswith("runtime/launch.py"))

    def test_codex_passes_every_variable_the_runtime_reads(self) -> None:
        forwarded = set(self.server(CODEX_MCP)["env_vars"])
        needed = {WORKSPACE_ENV, OVERRIDE_ENV, DATA_ENV, NO_BOOTSTRAP_ENV, *PIP_ENV_KEEP}
        needed |= set(PROXY_ENV) | {"NO_PROXY", "no_proxy"}
        self.assertEqual(sorted(needed - forwarded), [])
        self.assertNotIn(ALLOW_DESTRUCTIVE_ENV, forwarded)
        self.assertNotIn("PYTHONPATH", forwarded)

    def test_codex_waits_longer_than_the_launcher_ever_takes_to_give_up(self) -> None:
        # Four candidates probed twice; seven interpreters (the running one, python3.14 down to
        # python3.11, python3, python); one runtime re-validated (two checks, two tries) before
        # and after the lock; pip --version and config (2); validation (2); launcher checks (4).
        phases = (
            4 * 2 * PROBE_TIMEOUT
            + 7 * PROBE_TIMEOUT
            + 2 * (2 * 2 * VALIDATION_TIMEOUT)
            + LOCK_WAIT
            + INSTALL_TIMEOUT
            + 2 * PROBE_TIMEOUT
            + 2 * VALIDATION_TIMEOUT
            + 4 * PROBE_TIMEOUT
        )
        deadline = start_deadline()
        self.assertGreaterEqual(deadline, phases)
        timeout = self.server(CODEX_MCP)["startup_timeout_sec"]
        self.assertGreater(timeout, deadline + SERVER_START)
        self.assertLess(LOCK_WAIT, LOCK_TIMEOUT)

    def test_gemini_runs_the_launcher_isolated_from_its_extension_path(self) -> None:
        server = json.loads(current()[GEMINI_MANIFEST])["mcpServers"]["visionset"]
        self.assertEqual(server["command"], "python3")
        self.assertEqual(server["args"], ["-I", "${extensionPath}${/}runtime${/}launch.py"])
        self.assertEqual(sorted(server), ["args", "command"])

    def test_claude_code_declares_no_timeout_key(self) -> None:
        self.assertEqual(sorted(self.server(CLAUDE_MCP)), ["args", "command"])


def archive_with(entries: dict[str, bytes], links: tuple[str, ...] = ()) -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for name, data in entries.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name in links:
            link = tarfile.TarInfo(name)
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            tar.addfile(link)
    return gzip.compress(raw.getvalue(), mtime=0)


def unpack(archive: bytes) -> dict[str, bytes]:
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        return {
            member.name: tar.extractfile(member).read()  # type: ignore[union-attr]
            for member in tar.getmembers()
        }


def tracked_copy(scratch: str) -> Path:
    copy = Path(scratch) / "visionset"
    shutil.copytree(PLUGIN_ROOT, copy, ignore=shutil.ignore_patterns("__pycache__"))
    subprocess.run(["git", "init", "-q", str(copy)], check=True)
    subprocess.run(["git", "-C", str(copy), "add", "-A"], check=True)
    return copy


class ArchiveTest(unittest.TestCase):
    def test_the_archive_verifies_and_is_the_same_bytes_every_time(self) -> None:
        first = build()
        self.assertEqual(verify(first, read_version()), [])
        with tempfile.TemporaryDirectory() as scratch:
            copy = tracked_copy(scratch)
            for path in copy.rglob("*"):
                os.utime(path, (1_000_000, 1_000_000))
            self.assertEqual(build(copy), first)

    def test_an_untracked_file_is_refused_not_packed(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            copy = tracked_copy(scratch)
            (copy / "skills" / "stray.md").write_text("x", encoding="utf-8")
            with self.assertRaises(BundleError):
                members(copy)

    def test_a_symlink_is_refused_not_followed(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            copy = tracked_copy(scratch)
            link = copy / "runtime" / "launch.py"
            link.unlink()
            link.symlink_to("/etc/passwd")
            subprocess.run(["git", "-C", str(copy), "add", "-A"], check=True)
            with self.assertRaises(BundleError):
                members(copy)

    def test_a_non_empty_out_dir_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            (Path(scratch) / "old.tar.gz").write_bytes(b"")
            self.assertEqual(build_main(["--out-dir", scratch]), 2)

    def test_the_archive_holds_the_manifest_at_its_root_and_nothing_cached(self) -> None:
        names = list(unpack(build()))
        self.assertEqual(names, sorted(names))
        self.assertIn(GEMINI_MANIFEST, names)
        self.assertFalse([name for name in names if "__pycache__" in name or name.startswith(".")])

    def test_one_asset_per_platform_carries_the_platform_prefix_gemini_selects_on(self) -> None:
        names = [asset_name(platform, "0.0.1b6") for platform in PLATFORMS]
        self.assertEqual(
            names,
            [
                "linux.visionset-gemini-extension-0.0.1-beta.6.tar.gz",
                "darwin.visionset-gemini-extension-0.0.1-beta.6.tar.gz",
            ],
        )

    def test_a_bad_archive_is_named(self) -> None:
        good = unpack(build())
        pinned = plugin_version(read_version()).encode()
        stale = dict(
            good, **{GEMINI_MANIFEST: good[GEMINI_MANIFEST].replace(pinned, b"0.0.0-stale")}
        )
        cases = {
            "missing": {k: v for k, v in good.items() if k != "runtime/launch.py"},
            "version": stale,
            "escape": dict(good, **{"../outside.py": b""}),
            "no skills": {k: v for k, v in good.items() if not k.startswith("skills/")},
        }
        for case, entries in cases.items():
            with self.subTest(case=case):
                self.assertNotEqual(verify(archive_with(entries), read_version()), [])
        self.assertNotEqual(verify(archive_with(good, ("runtime/link",)), read_version()), [])


if __name__ == "__main__":
    unittest.main()
