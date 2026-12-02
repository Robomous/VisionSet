"""`reporting/issue.py` against a stub `gh`: nothing is written without the approved text.

The stub records every argument list it receives, so each test can say exactly which `gh`
calls happened. No test reaches GitHub.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import _support
import issue
from issue import NEW_ISSUE_URL, REPOSITORY, SECURITY_URL, approval_digest, redact

HELPER = _support.REPORTING / "issue.py"
CREATED = f"https://github.com/{REPOSITORY}/issues/4242"

STUB = """\
#!{python}
import json, os, sys, time
command = sys.argv[1:3]
stdin = sys.stdin.read() if command == ["issue", "create"] else ""
record = {{"argv": sys.argv[1:], "stdin": stdin, "host": os.environ.get("GH_HOST")}}
with open(os.environ["STUB_GH_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(record) + "\\n")
if command == ["auth", "status"]:
    sys.exit(0 if os.environ.get("STUB_GH_AUTH", "ok") == "ok" else 1)
if command == ["issue", "list"]:
    print(os.environ.get("STUB_GH_LIST", "[]"))
    sys.exit(0)
if command == ["issue", "create"]:
    behaviour = os.environ.get("STUB_GH_CREATE", "ok")
    if behaviour == "fail":
        print("GraphQL: Could not resolve to a Repository", file=sys.stderr)
        sys.exit(1)
    if behaviour == "slow":
        time.sleep(30)
    print("Creating issue..." if behaviour == "garbled" else "{created}")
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

    def records(self) -> list[dict[str, Any]]:
        lines = self.log.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def calls(self) -> list[list[str]]:
        return [record["argv"] for record in self.records()]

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
                f"github.com/{REPOSITORY}",
                "--title=export_release fails on a jpg",
                "--body-file",
                "-",
            ],
        )

    def test_prepare_search_and_status_never_write(self) -> None:
        gh = StubGh(self.scratch, list="[]")
        self.prepare(gh)
        self.run_helper(gh, "search", "--terms", "export_release jpg")
        self.run_helper(gh, "status")
        self.assertEqual(gh.writes(), [])

    def test_submit_without_the_approval_writes_nothing(self) -> None:
        gh = StubGh(self.scratch)
        document = self.prepare(gh)
        code, _, _ = self.run_helper(
            gh, "submit", "--title", document["title"], "--body-file", str(self.draft)
        )
        self.assertEqual(code, 2)
        code, _, _ = self.submit(gh, dict(document, approval="0" * 16))
        self.assertEqual(code, 2)
        self.assertEqual(gh.calls(), [])

    def test_the_body_gh_receives_is_the_body_that_was_approved(self) -> None:
        gh = StubGh(self.scratch)
        self.submit(gh, self.prepare(gh))
        approved = self.draft.read_text(encoding="utf-8")
        sent = [r["stdin"] for r in gh.records() if r["argv"][:2] == ["issue", "create"]]
        self.assertEqual(sent, [approved])

    def test_gh_is_pinned_to_github_com_whatever_the_environment_says(self) -> None:
        gh = StubGh(self.scratch)
        gh.env.update(GH_HOST="ghe.example.invalid", GH_REPO="someone/else")
        code, _, stderr = self.submit(gh, self.prepare(gh))
        self.assertEqual(code, 0, stderr)
        self.assertEqual({record["host"] for record in gh.records()}, {None})

    def test_an_answer_without_an_address_is_unknown_not_a_failure(self) -> None:
        gh = StubGh(self.scratch, create="garbled")
        code, answer, _ = self.submit(gh, self.prepare(gh))
        self.assertEqual(code, 5)
        self.assertEqual(answer["created"], "unknown")
        self.assertNotIn("url", answer)

    def test_a_timeout_is_unknown_too(self) -> None:
        gh = StubGh(self.scratch, create="slow")
        document = self.prepare(gh)
        environment = {key: value for key, value in os.environ.items() if key != "PATH"}
        environment.update(gh.env)
        out = io.StringIO()
        with (
            mock.patch.dict(os.environ, environment, clear=True),
            mock.patch.object(issue, "GH_TIMEOUT", 2),
            contextlib.redirect_stdout(out),
        ):
            code = issue.main(
                [
                    "submit",
                    f"--title={document['title']}",
                    "--body-file",
                    str(self.draft),
                    "--approval",
                    document["approval"],
                ]
            )
        self.assertEqual(code, 5)
        self.assertEqual(json.loads(out.getvalue())["created"], "unknown")

    def test_agent_attribution_in_the_title_is_refused(self) -> None:
        gh = StubGh(self.scratch)
        code, _, stderr = self.run_helper(
            gh, "prepare", "--title", "Generated with Claude", "--body-file", str(self.draft)
        )
        self.assertEqual(code, 2)
        self.assertIn("credits an agent", stderr)

    def test_a_title_may_start_with_a_dash(self) -> None:
        gh = StubGh(self.scratch)
        code, _, stderr = self.submit(gh, self.prepare(gh, "-v prints nothing"))
        self.assertEqual(code, 0, stderr)
        self.assertIn("--title=-v prints nothing", gh.writes()[0])

    def test_evidence_that_only_looks_private_is_kept(self) -> None:
        for kept in (
            "POST /api/projects/3/batches returned 500",
            "visionset 0.1.0 on Python 3.12.7",
            "token: the run failed",
            "address 999.1.1.1 is not an address",
        ):
            self.assertEqual(redact(kept), (kept, []), kept)

    def test_look_alike_links_and_scp_paths_are_redacted(self) -> None:
        text, kinds = redact(
            "https://github.com/Robomous/VisionSet-private/x and me@box.local:/srv/data/x.jpg"
        )
        self.assertNotIn("VisionSet-private", text)
        self.assertNotIn("/srv/data", text)
        self.assertIn("url", kinds)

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
        self.assertEqual(search[search.index("--repo") + 1], f"github.com/{REPOSITORY}")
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
        self.assertIn(f"--title={title}", gh.writes()[0])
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


if __name__ == "__main__":
    unittest.main()
