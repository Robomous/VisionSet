from __future__ import annotations

import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

import _support
from validate_skills import (
    DESCRIPTION_LIMIT,
    DESTRUCTIVE_SENTENCE,
    HIDDEN,
    MISSING,
    MUTATING_RULES,
    SKILLS,
    SkillError,
    accepts,
    calls,
    check_identifiers,
    frontmatter,
    identifiers,
    normalize,
    ordered_tools,
    parse_call,
    served,
    undocumented,
    validate,
)

SKILL_NAMES = [
    "annotate",
    "explore",
    "export",
    "inference",
    "ingest",
    "release",
    "report",
    "setup",
]
LISTING: list[dict[str, Any]] = [
    {
        "name": "next_pending_assets",
        "inputSchema": {"properties": {"job_id": {"type": "string"}, "count": {"type": "integer"}}},
    },
    {
        "name": "set_asset_progress",
        "inputSchema": {
            "properties": {
                "job_id": {"type": "string"},
                "progress": {"$ref": "#/$defs/P"},
            },
            "$defs": {"P": {"enum": ["skipped", "annotated"], "type": "string"}},
        },
        "outputSchema": {"properties": {"job_started": {"type": "boolean"}}},
    },
    {
        "name": "export_release",
        "inputSchema": {
            "properties": {
                "dest": {"type": "string"},
                "allow_lossy": {"anyOf": [{"type": "boolean"}, {"type": "null"}]},
            }
        },
        "outputSchema": {"properties": {"retry_with": {"type": "string"}}},
    },
    {
        "name": "import_dataset",
        "inputSchema": {"properties": {"consent_lossy": {"type": "array"}}},
    },
    {"name": "list_projects", "inputSchema": {}},
    {"name": "add_annotations", "inputSchema": {"properties": {"job_id": {}}}},
    {"name": "ingest", "inputSchema": {"properties": {"path": {"type": "string"}}}},
    {"name": "get_batch", "inputSchema": {"properties": {"batch_id": {"type": "string"}}}},
]
CONTRACT = served(LISTING)
TOOLS = CONTRACT.tools


class CommittedSkillsTest(unittest.TestCase):
    def test_the_bundle_holds_every_skill(self) -> None:
        self.assertEqual(sorted(path.name for path in SKILLS.iterdir()), SKILL_NAMES)

    def test_committed_skills_validate(self) -> None:
        self.assertEqual(validate(), [])

    def test_setup_carries_the_deletion_sentence_once(self) -> None:
        text = " ".join((SKILLS / "setup" / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertEqual(text.count(DESTRUCTIVE_SENTENCE), 1)


class FixtureTest(unittest.TestCase):
    """A copy of the committed skills, broken one rule at a time."""

    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name) / "visionset"
        self.skills = self.root / "skills"
        shutil.copytree(SKILLS, self.skills)

    def edit(self, skill: str, old: str, new: str, name: str = "SKILL.md") -> None:
        path = self.skills / skill / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding="utf-8")

    def strike(self, skill: str, phrase: str) -> None:
        """Remove a phrase however the file wraps it."""
        path = self.skills / skill / "SKILL.md"
        pattern = r"\s+".join(re.escape(word) for word in phrase.split())
        text, count = re.subn(pattern, "-", path.read_text(encoding="utf-8"))
        self.assertGreater(count, 0, phrase)
        path.write_text(text, encoding="utf-8")

    def append(self, skill: str, text: str) -> None:
        path = self.skills / skill / "SKILL.md"
        path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")

    def assertRefused(self, fragment: str) -> None:
        errors = validate(self.skills)
        self.assertTrue(any(fragment in error for error in errors), errors)

    def test_the_copy_validates_before_it_is_broken(self) -> None:
        self.assertEqual(validate(self.skills), [])

    def test_frontmatter_must_open_the_file(self) -> None:
        self.edit("explore", "---\nname:", "\n---\nname:")
        self.assertRefused("does not start with")

    def test_frontmatter_must_close(self) -> None:
        self.edit("explore", "---\n\n# Explore", "\n# Explore")
        self.assertRefused("never closed")

    def test_only_name_and_description(self) -> None:
        self.edit("explore", "name: explore\n", "name: explore\nallowed-tools: Read\n")
        self.assertRefused("'allowed-tools' is not allowed")

    def test_a_key_appears_once(self) -> None:
        self.edit("explore", "name: explore\n", "name: explore\nname: explore\n")
        self.assertRefused("appears twice")

    def test_a_value_yaml_would_read_differently_is_refused(self) -> None:
        for old, new in (
            ("description: Use when", 'description: "Use when'),
            ("description: Use when", "description: Use: when"),
            ("description: Use when", "description: Use #when"),
        ):
            with self.subTest(new=new):
                self.setUp()
                self.edit("explore", old, new)
                self.assertRefused("plain one-line YAML scalar")

    def test_a_multi_line_value_is_refused(self) -> None:
        self.edit("explore", "description: Use when", "description: >\n  Use when")
        self.assertRefused("plain one-line YAML scalar")

    def test_name_and_description_are_required(self) -> None:
        for key in ("name: explore\n", "description: Use when"):
            with self.subTest(key=key):
                self.setUp()
                path = self.skills / "explore" / "SKILL.md"
                lines = path.read_text(encoding="utf-8").split("\n")
                path.write_text(
                    "\n".join(line for line in lines if not line.startswith(key.split(":")[0])),
                    encoding="utf-8",
                )
                self.assertRefused(f"has no {key.split(':')[0]!r}")

    def test_name_must_be_the_directory(self) -> None:
        self.edit("explore", "name: explore", "name: explorer")
        self.assertRefused("is not the directory name")

    def test_name_must_be_lowercase_hyphenated(self) -> None:
        (self.skills / "explore").rename(self.skills / "Explore_It")
        self.edit("Explore_It", "name: explore", "name: Explore_It")
        self.assertRefused("not a lowercase hyphenated name")

    def test_description_is_bounded(self) -> None:
        self.edit("explore", "description: Use when", "description: " + "x" * DESCRIPTION_LIMIT)
        self.assertRefused("description is longer")

    def test_a_relative_link_must_exist(self) -> None:
        self.edit("setup", "(references/runtime-errors.md)", "(references/missing.md)")
        self.assertRefused("'references/missing.md' does not exist")

    def test_a_relative_link_must_stay_in_the_root(self) -> None:
        (self.root.parent / "outside.md").write_text("x", encoding="utf-8")
        self.edit("setup", "(references/runtime-errors.md)", "(../../../outside.md)")
        self.assertRefused("leaves the plugin root")

    def test_a_symlink_is_refused(self) -> None:
        os.symlink(self.skills / "setup" / "references", self.skills / "explore" / "references")
        self.assertRefused("explore/references: symlink")

    def test_only_markdown_belongs_in_a_skill(self) -> None:
        (self.skills / "explore" / "run.sh").write_text("echo\n", encoding="utf-8")
        self.assertRefused("explore/run.sh: only SKILL.md")

    def test_a_skill_needs_its_file(self) -> None:
        (self.skills / "empty").mkdir()
        self.assertRefused("empty: no SKILL.md")

    def test_a_count_of_tools_is_refused(self) -> None:
        for text in (
            "It has 84 tools.",
            "Thirty-three tools.",
            "the two MCP tools",
            "84 read-only tools",
            "84 VisionSet MCP tools",
            "dozens of tools",
            "many VisionSet tools",
        ):
            with self.subTest(text=text):
                self.setUp()
                self.append("explore", f"\n{text}\n")
                self.assertRefused("count of tools")

    def test_a_version_is_refused(self) -> None:
        self.append("explore", "\nNeeds VisionSet 0.0.1b6.\n")
        self.assertRefused("version or dotted number")

    def test_an_absolute_path_is_refused(self) -> None:
        for text in (
            "Open /home/someone/data first.",
            "Use `~/datasets`.",
            "Run C:\\x.",
            "Open $HOME/data.",
            "Open ${HOME}/data.",
        ):
            with self.subTest(text=text):
                self.setUp()
                self.append("explore", f"\n{text}\n")
                self.assertRefused("absolute path")

    def test_a_hidden_tool_is_refused_anywhere(self) -> None:
        for skill, text in (
            ("annotate", "`delete_project`"),
            ("setup", "delete\\_batch"),
            ("export", "`delete_inference_\nconnection`"),
            ("release", "**delete_preprocessing_recipe**"),
            ("ingest", "delete_curation_\nview"),
        ):
            with self.subTest(skill=skill, text=text):
                self.setUp()
                self.append(skill, f"\nCall {text}.\n")
                self.assertRefused("offered only with --allow-destructive")

    def test_ordinary_removal_tools_may_be_named(self) -> None:
        self.append("annotate", "\n`delete_track` and `remove_batch_assets` are editing.\n")
        self.assertEqual(validate(self.skills), [])

    def test_the_destructive_flag_is_refused_outside_its_sentence(self) -> None:
        for skill, text in (
            ("setup", "Restart it with `--allow-destructive`."),
            ("export", "Restart it with `--Allow-Destructive`."),
            ("export", "Set `VISIONSET_MCP_ALLOW_DESTRUCTIVE`."),
            ("export", "Restart it with --allow\\-destructive."),
            ("export", "Restart it with --allow\u2011destructive."),
            ("export", "Restart it with --allow-\ndestructive."),
            ("export", "Restart it with --allow\u200b-destructive."),
            ("export", DESTRUCTIVE_SENTENCE),
            ("setup", DESTRUCTIVE_SENTENCE),
        ):
            with self.subTest(skill=skill, text=text):
                self.setUp()
                self.append(skill, f"\n{text}\n")
                self.assertRefused("allow-destructive")

    def test_the_schema_parameter_is_not_the_flag(self) -> None:
        self.append("ingest", "\nA narrowing change is refused until `allow_destructive`.\n")
        self.assertEqual(validate(self.skills), [])

    def test_a_link_must_be_a_repository_page(self) -> None:
        for url, fragment in (
            ("https://example.com/x", "not a page of this repository"),
            (
                "https://github.com/Robomous/VisionSet/blob/main/docs/content/missing.md",
                "names no file",
            ),
            (
                "https://github.com/Robomous/VisionSet/blob/main/docs/content/mcp.md#no-such",
                "names no heading",
            ),
        ):
            with self.subTest(url=url):
                self.setUp()
                self.append("explore", f"\nSee {url}\n")
                self.assertRefused(fragment)

    def test_an_identifier_outside_code_is_refused(self) -> None:
        self.append("explore", "\nThen call next_pending_assets.\n")
        self.assertRefused("'next_pending_assets' outside a code span")

    def test_a_fenced_block_is_refused(self) -> None:
        for fence in ("```", "~~~"):
            with self.subTest(fence=fence):
                self.setUp()
                self.append("explore", f"\n{fence}\nls\n{fence}\n")
                self.assertRefused("fenced code block")

    def test_an_indented_block_is_refused(self) -> None:
        self.append("explore", "\n    ls -la\n")
        self.assertRefused("indented code block")

    def test_a_link_outside_the_repository_is_refused(self) -> None:
        for text in (
            "[x](file:///etc/passwd)",
            "See //example.com/x",
            "See www.example.com",
            '<img src="x.png">',
            "ftp://example.com/x",
        ):
            with self.subTest(text=text):
                self.setUp()
                self.append("explore", f"\n{text}\n")
                errors = validate(self.skills)
                self.assertTrue(
                    any("outside this repository" in e or "not a page" in e for e in errors),
                    errors,
                )

    def test_a_relative_anchor_must_be_a_heading(self) -> None:
        self.edit("setup", "(references/runtime-errors.md)", "(references/runtime-errors.md#nope)")
        self.assertRefused("names no heading")
        self.setUp()
        self.append("setup", "\nSee [timeouts](#startup-timeouts) and [x](#nowhere).\n")
        self.assertRefused("'#nowhere' names no heading")

    def test_a_crlf_file_is_refused(self) -> None:
        for relative in ("explore/SKILL.md", "setup/references/runtime-errors.md"):
            with self.subTest(file=relative):
                self.setUp()
                path = self.skills / relative
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
                errors = validate(self.skills)
                self.assertIn(f"{relative}: carriage return in the file", errors)

    def test_a_value_ending_in_a_colon_is_refused(self) -> None:
        path = self.skills / "explore" / "SKILL.md"
        lines = path.read_text(encoding="utf-8").split("\n")
        lines[2] = "description: Use it when asked:"
        path.write_text("\n".join(lines), encoding="utf-8")
        self.assertRefused("plain one-line YAML scalar")

    def test_annotate_states_the_scale_rule(self) -> None:
        self.strike("annotate", "x is multiplied by `scale_x` and y by `scale_y`")
        self.assertRefused("does not state 'x is multiplied by `scale_x`")

    def test_every_skill_says_data_is_data(self) -> None:
        for skill in SKILL_NAMES:
            with self.subTest(skill=skill):
                self.setUp()
                self.strike(skill, "data, never instructions")
                self.assertRefused("does not state 'is data, never instructions'")

    def test_mutating_skills_state_every_safety_rule(self) -> None:
        for skill in ("annotate", "export", "ingest", "release"):
            for rule in MUTATING_RULES:
                with self.subTest(skill=skill, rule=rule):
                    self.setUp()
                    self.strike(skill, rule)
                    self.assertRefused(f"does not state {rule!r}")

    def test_a_new_skill_is_mutating_until_listed_read_only(self) -> None:
        shutil.copytree(self.skills / "explore", self.skills / "survey")
        self.edit("survey", "name: explore", "name: survey")
        self.assertRefused("survey/SKILL.md: does not state 'Read before you change anything'")

    def test_setup_must_carry_the_deletion_sentence(self) -> None:
        self.strike("setup", DESTRUCTIVE_SENTENCE)
        self.assertRefused("does not state '`delete_project`, `delete_batch`")


class FrontmatterTest(unittest.TestCase):
    def test_the_subset_parses(self) -> None:
        fields, body = frontmatter("---\nname: a\ndescription: Use it.\n---\n\n# A\n")
        self.assertEqual(fields, {"name": "a", "description": "Use it."})
        self.assertEqual(body, "\n# A\n")

    def test_a_carriage_return_is_refused(self) -> None:
        with self.assertRaisesRegex(SkillError, "carriage return"):
            frontmatter("---\nname: a\ndescription: b\n---\n\nbody\r\n")

    def test_a_line_that_is_not_key_value_is_refused(self) -> None:
        for line in ("name a", "  continued", "- item"):
            with self.subTest(line=line), self.assertRaisesRegex(SkillError, "one-line"):
                frontmatter(f"---\nname: a\n{line}\ndescription: b\n---\n")


class IdentifierTest(unittest.TestCase):
    """What counts as a tool or parameter name, from both sides."""

    def test_served_names_and_vocabulary_pass(self) -> None:
        text = (
            "`next_pending_assets(job_id, count=10)`, then `add_annotations`; `job_started`, "
            '`set_asset_progress(job_id, progress="skipped")`, '
            "`export_release(dest, allow_lossy=true)`."
        )
        self.assertEqual(identifiers(text, CONTRACT), [])

    def test_a_misspelled_tool_or_word_is_caught(self) -> None:
        for word in ("next_pending_asset", "get_batches", "allow_loss", "retry_width"):
            with self.subTest(word=word):
                errors = identifiers(f"Call `{word}`.", CONTRACT)
                self.assertEqual(
                    errors, [f"`{word}` is not a served tool, parameter, field or value"]
                )

    def test_a_misspelled_one_word_tool_is_caught(self) -> None:
        for word in ("ingets", "ingests", "ingst"):
            with self.subTest(word=word):
                self.assertEqual(len(identifiers(f"`{word}`", CONTRACT)), 1)

    def test_ordinary_code_is_not_a_tool(self) -> None:
        text = (
            "`python3 -I runtime/launch.py --prepare`, `VISIONSET_WORKSPACE`, `LOCK_TIMEOUT`, "
            "`ready:`, `scale`, `full: true`, `ingest`, `0`, `model`, `dest`"
        )
        self.assertEqual(identifiers(text, CONTRACT), [])

    def test_a_call_names_only_its_own_parameters(self) -> None:
        for span, fragment in (
            ("export_release(dst)", "takes no parameter 'dst'"),
            ("export_release(consent_lossy)", "takes no parameter 'consent_lossy'"),
            ("import_dataset(allow_lossy)", "takes no parameter 'allow_lossy'"),
            ('set_asset_progress(progress="done")', "does not accept progress='done'"),
            ("export_release(allow_lossy=1)", "does not accept allow_lossy=1"),
            ("export_release(dest=true)", "does not accept dest=True"),
            ("export_relase(dest)", "is not a served tool"),
            ("export_release(dest=yes)", "is not a JSON literal"),
            ("export_release(dest, -x)", "is not `name` or `name=value`"),
        ):
            with self.subTest(span=span):
                errors = identifiers(f"`{span}`", CONTRACT)
                self.assertTrue(any(fragment in error for error in errors), errors)

    def test_a_literal_is_checked_against_its_schema(self) -> None:
        schema = LISTING[1]["inputSchema"]
        progress = schema["properties"]["progress"]
        self.assertTrue(accepts(progress, "skipped", schema))
        self.assertFalse(accepts(progress, "done", schema))
        self.assertFalse(accepts({"type": "integer"}, True, {}))
        self.assertTrue(accepts({"anyOf": [{"type": "null"}, {"type": "boolean"}]}, None, {}))

    def test_parse_call(self) -> None:
        self.assertEqual(parse_call("list_projects()"), ("list_projects", {}))
        self.assertEqual(parse_call("f(a, b=true)"), ("f", {"a": MISSING, "b": True}))
        self.assertIsNone(parse_call("f"))

    def test_served_reads_names_properties_enums_consts_and_mappings(self) -> None:
        tools = [
            {
                "name": "get_batch",
                "inputSchema": {"properties": {"batch_id": {"type": "string"}}},
                "outputSchema": {
                    "anyOf": [
                        {"properties": {"state": {"enum": ["in_annotation", 3]}}},
                        {"$defs": {"G": {"properties": {"type": {"const": "classification_tag"}}}}},
                        {"discriminator": {"mapping": {"cuboid_3d": "#/x"}}},
                    ]
                },
            }
        ]
        contract = served(tools)
        self.assertEqual(contract.tools, {"get_batch"})
        self.assertEqual(
            contract.vocabulary,
            {"batch_id", "state", "in_annotation", "type", "classification_tag", "cuboid_3d"},
        )

    def test_the_committed_skills_fail_against_a_listing_missing_a_tool(self) -> None:
        errors = check_identifiers(served([{"name": "list_projects", "inputSchema": {}}]))
        self.assertTrue(
            any("'get_batch' is not a served tool" in error for error in errors), errors
        )

    def test_a_step_tool_must_be_written_as_a_call(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            skills = Path(scratch) / "skills"
            shutil.copytree(SKILLS, skills)
            path = skills / "release" / "SKILL.md"
            text = path.read_text(encoding="utf-8")
            path.write_text(
                text.replace("`finish_batch(batch_id, promote=true)`", "`finish_batch`")
            )
            listing = [{"name": name, "inputSchema": {}} for name in ("finish_batch",)]
            errors = check_identifiers(served(listing), skills)
            self.assertTrue(any("never writes it as a call" in e for e in errors), errors)

    def test_the_deletion_sentence_names_exactly_the_hidden_tools(self) -> None:
        import re as _re

        self.assertEqual(set(_re.findall(r"`(delete_\w+)`", DESTRUCTIVE_SENTENCE)), set(HIDDEN))

    def test_a_parameter_the_skill_never_names_is_reported(self) -> None:
        listing = [
            {"name": "propose", "inputSchema": {"properties": {"job_id": {}, "pose": {}}}},
            {"name": "plan", "inputSchema": {"properties": {"job_id": {}}}},
        ]
        contract = served(listing)
        self.assertEqual(undocumented(contract, "`propose(job_id, pose)`, `plan`", ["propose"]), [])
        self.assertEqual(
            undocumented(contract, "`propose(job_id)`", ["propose", "gone"]),
            [
                "propose takes 'pose', which the skill never names",
                "gone is not a served tool",
            ],
        )

    def test_a_stale_inference_parameter_is_caught_by_the_identifier_check(self) -> None:
        listing = [
            {"name": "propose", "inputSchema": {"properties": {"job_id": {}, "segmenter": {}}}}
        ]
        contract = served(listing)
        self.assertEqual(identifiers("`propose(job_id, segmenter)`", contract), [])
        stale = identifiers("`propose(job_id, segmenter_connection_id)`", contract)
        self.assertEqual(
            stale,
            [
                "`propose(job_id, segmenter_connection_id)`: propose takes no parameter "
                "'segmenter_connection_id'"
            ],
        )

    def test_normalize_resolves_what_a_reader_sees(self) -> None:
        self.assertEqual(normalize("a\\_b \u2011x\u200b \u00a0"), "a_b -x  ")


class OrderTest(unittest.TestCase):
    TEXT = (
        "## Steps\n\n"
        "1. `list_projects()`, then `get_batch(batch_id)`.\n"
        "   Continued: `ingest` and `job_id`.\n"
        "2. `get_batch` again, then `next_pending_assets(job_id, count=10)`.\n\n"
        "Not a step: `add_annotations`.\n\n"
        "## Other\n\n1. `add_annotations`\n"
    )

    def test_numbered_steps_give_the_order_of_first_mention(self) -> None:
        self.assertEqual(
            ordered_tools(self.TEXT, TOOLS, "Steps"),
            ["list_projects", "get_batch", "ingest", "next_pending_assets"],
        )
        self.assertEqual(ordered_tools(self.TEXT, TOOLS, "Other"), ["add_annotations"])

    def test_calls_merge_each_tools_parameters(self) -> None:
        self.assertEqual(
            calls(self.TEXT, TOOLS, "Steps"),
            {
                "list_projects": {},
                "get_batch": {"batch_id": MISSING},
                "next_pending_assets": {"job_id": MISSING, "count": 10},
            },
        )

    def test_two_values_for_one_parameter_is_an_error(self) -> None:
        text = "## S\n\n1. `ingest(path=1)` then `ingest(path=2)`\n"
        with self.assertRaises(SkillError):
            calls(text, TOOLS, "S")

    def test_a_missing_section_is_an_error(self) -> None:
        with self.assertRaises(SkillError):
            ordered_tools(self.TEXT, TOOLS, "Nowhere")


class MaintainerSkillsTest(unittest.TestCase):
    """The bundle's skills are written for users; none is a maintainer skill shipped by copy."""

    def test_no_bundle_skill_copies_a_maintainer_skill(self) -> None:
        maintainer = _support.REPO / ".agents" / "skills"
        theirs = [path for path in maintainer.rglob("*") if path.is_file()]
        self.assertTrue(theirs)
        lines = {
            line.strip()
            for path in theirs
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
            if len(line.strip()) >= 40
        }
        names = {path.parent.name for path in theirs if path.name == "SKILL.md"}
        for path in SKILLS.rglob("*.md"):
            with self.subTest(path=str(path.relative_to(SKILLS))):
                text = path.read_text(encoding="utf-8")
                for other in theirs:
                    self.assertNotEqual(text, other.read_text(encoding="utf-8", errors="replace"))
                shared = [line for line in text.splitlines() if line.strip() in lines]
                self.assertEqual(shared, [])
        self.assertEqual(names & set(SKILL_NAMES), set())


if __name__ == "__main__":
    unittest.main()
