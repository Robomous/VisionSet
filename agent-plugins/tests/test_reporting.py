"""`reporting/issue.py` against a stub `gh`: nothing is written without the approved text.

The stub records every argument list it receives, so each test can say exactly which `gh`
calls happened. No test reaches GitHub.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from typing import Any

import _support
from issue import NEW_ISSUE_URL, REPOSITORY, SECURITY_URL, approval_digest, redact

HELPER = _support.REPORTING / "issue.py"
CREATED = f"https://github.com/{REPOSITORY}/issues/4242"

STUB = """\
#!{python}
import json, os, sys
with open(os.environ["STUB_GH_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
command = sys.argv[1:3]
if command == ["auth", "status"]:
    sys.exit(0 if os.environ.get("STUB_GH_AUTH", "ok") == "ok" else 1)
if command == ["issue", "list"]:
    print(os.environ.get("STUB_GH_LIST", "[]"))
    sys.exit(0)
if command == ["issue", "create"]:
    if os.environ.get("STUB_GH_CREATE", "ok") != "ok":
        print("GraphQL: Could not resolve to a Repository", file=sys.stderr)
        sys.exit(1)
    print("{created}")
    sys.exit(0)
sys.exit(2)
"""

DRAFT = textwrap.dedent(
    """\
    ## Observed

    `export_release` failed with `EXPORT_FAILED` after reading
    /home/alice/projects/secret-site/frames/cam-07.jpg from 10.20.30.40.

    ## Evidence

    The log said token=ghp_abcdefghijklmnopqrstuvwxyz0123456789 and
    Authorization: Bearer abc.def.ghi-jklmnop, reported by alice@example.com,
    fetched from https://intranet.example.com/datasets/7 and C:\\Users\\alice\\data\\x.jpg.
    See https://github.com/Robomous/VisionSet/issues/1 and ~/work/site/notes.txt.
    """
)
PRIVATE = (
    "/home/alice",
    "secret-site",
    "cam-07.jpg",
    "10.20.30.40",
    "ghp_",
    "abc.def.ghi",
    "alice@example.com",
    "intranet.example.com",
    "C:\\Users",
    "~/work",
)


class StubGh:
    def __init__(self, scratch: Path, *, installed: bool = True, **behaviour: str) -> None:
        self.bin = scratch / "bin"
        self.bin.mkdir()
        self.log = scratch / "gh.log"
        self.log.touch()
        if installed:
            gh = self.bin / "gh"
            gh.write_text(STUB.format(python=sys.executable, created=CREATED), encoding="utf-8")
            gh.chmod(0o755)
        self.env = {
            "PATH": str(self.bin),
            "STUB_GH_LOG": str(self.log),
            **{f"STUB_GH_{key.upper()}": value for key, value in behaviour.items()},
        }

    def calls(self) -> list[list[str]]:
        lines = self.log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def writes(self) -> list[list[str]]:
        return [call for call in self.calls() if call[:2] == ["issue", "create"]]


class HelperTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch = tempfile.TemporaryDirectory()
        self.scratch = Path(self._scratch.name)
        self.draft = self.scratch / "draft.md"
        self.draft.write_text(DRAFT, encoding="utf-8")

    def tearDown(self) -> None:
        self._scratch.cleanup()

    def run_helper(self, gh: StubGh, *args: str) -> tuple[int, dict[str, Any], str]:
        result = subprocess.run(
            [sys.executable, "-I", str(HELPER), *args],
            capture_output=True,
            text=True,
            env=gh.env,
            cwd=self.scratch,
            check=False,
            timeout=60,
        )
        document = json.loads(result.stdout) if result.stdout.strip() else {}
        return result.returncode, document, result.stderr

    def prepare(self, gh: StubGh, title: str = "export_release fails on a jpg") -> dict[str, Any]:
        code, document, stderr = self.run_helper(
            gh, "prepare", "--title", title, "--body-file", str(self.draft)
        )
        self.assertEqual(code, 0, stderr)
        return document

    def submit(self, gh: StubGh, document: dict[str, Any]) -> tuple[int, dict[str, Any], str]:
        return self.run_helper(
            gh,
            "submit",
            "--title",
            document["title"],
            "--body-file",
            str(self.draft),
            "--approval",
            document["approval"],
        )

    def test_prepare_redacts_private_material_and_writes_nothing_to_github(self) -> None:
        gh = StubGh(self.scratch)
        document = self.prepare(gh)
        body = self.draft.read_text(encoding="utf-8")
        for private in PRIVATE:
            self.assertNotIn(private, body)
        self.assertIn("https://github.com/Robomous/VisionSet/issues/1", body)
        self.assertIn("`EXPORT_FAILED`", body)
        self.assertEqual(
            document["redacted"], sorted(["address", "email", "path", "secret", "url"])
        )
        self.assertEqual(document["approval"], approval_digest(document["title"], body))
        self.assertEqual(gh.calls(), [])

    def test_an_approved_draft_is_created_once_and_its_address_reported(self) -> None:
        gh = StubGh(self.scratch)
        code, document, stderr = self.submit(gh, self.prepare(gh))
        self.assertEqual(code, 0, stderr)
        self.assertEqual(document, {"created": True, "url": CREATED})
        creates = gh.writes()
        self.assertEqual(len(creates), 1)
        self.assertEqual(
            creates[0],
            [
                "issue",
                "create",
                "--repo",
                REPOSITORY,
                "--title",
                "export_release fails on a jpg",
                "--body-file",
                str(self.draft),
            ],
        )

    def test_a_decline_leaves_github_unchanged(self) -> None:
        gh = StubGh(self.scratch, list="[]")
        self.prepare(gh)
        self.run_helper(gh, "search", "--terms", "export_release jpg")
        self.run_helper(gh, "status")
        self.assertEqual(gh.writes(), [])

    def test_text_changed_after_approval_is_refused(self) -> None:
        gh = StubGh(self.scratch)
        document = self.prepare(gh)
        with self.draft.open("a", encoding="utf-8") as draft:
            draft.write("\nOne more line nobody approved.\n")
        code, _, stderr = self.submit(gh, document)
        self.assertEqual(code, 2)
        self.assertIn("approval does not match", stderr)
        self.assertEqual(gh.calls(), [])

    def test_unredacted_text_is_refused_even_with_a_matching_digest(self) -> None:
        gh = StubGh(self.scratch)
        body = self.draft.read_text(encoding="utf-8")
        document = {"title": "A title", "approval": approval_digest("A title", body)}
        code, _, stderr = self.submit(gh, document)
        self.assertEqual(code, 2)
        self.assertIn("private material", stderr)
        self.assertEqual(gh.writes(), [])

    def test_agent_attribution_is_refused(self) -> None:
        gh = StubGh(self.scratch)
        self.draft.write_text("Observed: it fails.\n\nGenerated with Claude Code\n", "utf-8")
        code, _, stderr = self.run_helper(
            gh, "prepare", "--title", "A title", "--body-file", str(self.draft)
        )
        self.assertEqual(code, 2)
        self.assertIn("credits an agent", stderr)

    def test_a_duplicate_search_is_read_only_and_returns_what_gh_found(self) -> None:
        found = [{"number": 7, "title": "export fails", "state": "OPEN", "url": CREATED}]
        gh = StubGh(self.scratch, list=json.dumps(found))
        code, document, stderr = self.run_helper(gh, "search", "--terms", "export   jpg")
        self.assertEqual(code, 0, stderr)
        self.assertEqual(document, {"query": "export jpg", "issues": found})
        search = gh.calls()[-1]
        self.assertEqual(search[:2], ["issue", "list"])
        self.assertEqual(search[search.index("--repo") + 1], REPOSITORY)
        self.assertEqual(search[search.index("--search") + 1], "export jpg")
        self.assertEqual(gh.writes(), [])

    def test_a_search_with_private_terms_is_refused_before_gh_runs(self) -> None:
        gh = StubGh(self.scratch)
        code, _, stderr = self.run_helper(gh, "search", "--terms", "/home/alice/site fails")
        self.assertEqual(code, 2)
        self.assertIn("generic words only", stderr)
        self.assertEqual(gh.calls(), [])

    def test_missing_gh_falls_back_to_the_issue_form(self) -> None:
        gh = StubGh(self.scratch, installed=False)
        document = self.prepare(gh)
        code, answer, _ = self.submit(gh, document)
        self.assertEqual(code, 3)
        self.assertEqual(
            answer,
            {"gh": "missing", "form": NEW_ISSUE_URL, "security": SECURITY_URL},
        )
        self.assertEqual(self.run_helper(gh, "status")[1]["gh"], "missing")

    def test_unauthenticated_gh_falls_back_and_is_never_logged_in(self) -> None:
        gh = StubGh(self.scratch, auth="no")
        code, answer, _ = self.submit(gh, self.prepare(gh))
        self.assertEqual(code, 3)
        self.assertEqual(answer["gh"], "unauthenticated")
        self.assertEqual(answer["form"], NEW_ISSUE_URL)
        self.assertEqual(gh.calls(), [["auth", "status", "--hostname", "github.com"]])

    def test_a_failed_submission_reports_no_address_and_falls_back(self) -> None:
        gh = StubGh(self.scratch, create="fail")
        code, answer, _ = self.submit(gh, self.prepare(gh))
        self.assertEqual(code, 4)
        self.assertEqual(answer["created"], False)
        self.assertNotIn("url", answer)
        self.assertEqual(answer["form"], NEW_ISSUE_URL)
        self.assertEqual(len(gh.writes()), 1)

    def test_a_title_reaches_gh_as_one_argument_and_is_never_run(self) -> None:
        gh = StubGh(self.scratch)
        title = "export fails $(touch pwned); `touch pwned2` | tee"
        code, _, stderr = self.submit(gh, self.prepare(gh, title))
        self.assertEqual(code, 0, stderr)
        create = gh.writes()[0]
        self.assertEqual(create[create.index("--title") + 1], title)
        self.assertFalse((self.scratch / "pwned").exists())
        self.assertFalse((self.scratch / "pwned2").exists())

    def test_redaction_is_idempotent_so_a_prepared_draft_submits(self) -> None:
        once, kinds = redact(DRAFT)
        self.assertTrue(kinds)
        self.assertEqual(redact(once), (once, []))

    def test_no_call_asks_gh_for_a_token_or_a_login(self) -> None:
        gh = StubGh(self.scratch, list="[]")
        self.submit(gh, self.prepare(gh))
        self.run_helper(gh, "search", "--terms", "export jpg")
        flat = " ".join(" ".join(call) for call in gh.calls())
        for forbidden in ("--show-token", "token", "login", "refresh", "--scopes", "api"):
            self.assertNotIn(forbidden, flat.split())
        self.assertEqual(os.environ.get("STUB_GH_LOG"), None)


if __name__ == "__main__":
    unittest.main()
