"""Run with python -m unittest discover -s skills/agent-skill-stack/tests."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from inventory_skills import parse_frontmatter, skill_record
from skill_index import build_record


class FrontmatterTests(unittest.TestCase):
    def test_scalar_styles(self):
        cases = [
            ("Analyze architecture.", "Analyze architecture."),
            ('"Analyze architecture."', "Analyze architecture."),
            ("'Analyze architecture.'", "Analyze architecture."),
            (">\n  Analyze architecture.\n  Inspect dependencies.", "Analyze architecture. Inspect dependencies."),
            (">-\n  Analyze architecture.\n  Inspect dependencies.", "Analyze architecture. Inspect dependencies."),
            (">+2\n  Analyze architecture.\n  Inspect dependencies.", "Analyze architecture. Inspect dependencies."),
            ("|\n  Analyze architecture.\n  Inspect dependencies.", "Analyze architecture.\nInspect dependencies."),
            ("|-\n  Analyze architecture.\n  Inspect dependencies.", "Analyze architecture.\nInspect dependencies."),
            ("|2+\n  Analyze architecture.\n  Inspect dependencies.", "Analyze architecture.\nInspect dependencies."),
            ("\n  Analyze architecture.\n  Inspect dependencies.", "Analyze architecture. Inspect dependencies."),
        ]
        for scalar, expected in cases:
            with self.subTest(scalar=scalar):
                metadata, issues = parse_frontmatter(
                    f"---\nname: example\ndescription: {scalar}\nlicense: MIT\n---\nBody"
                )
                self.assertEqual(metadata, {"name": "example", "description": expected, "license": "MIT"})
                self.assertEqual(issues, [])

    def test_empty_description_stays_invalid(self):
        for scalar in ("", ">", ">-", "|2+"):
            with self.subTest(scalar=scalar):
                metadata, issues = parse_frontmatter(
                    f"---\nname: example\ndescription: {scalar}\nlicense: MIT\n---"
                )
                self.assertEqual(metadata["description"], "")
                self.assertEqual(metadata["license"], "MIT")
                self.assertEqual(issues, ["missing description"])

    def test_plain_continuation_ignores_comment_only_lines(self):
        cases = [
            ("\n  # Analyze dependencies.", "", ["missing description"]),
            ("\n  # Internal comment\n  Analyze architecture.", "Analyze architecture.", []),
            (">-\n  # Literal text.", "# Literal text.", []),
            ("|-\n  # Literal text.", "# Literal text.", []),
        ]
        for scalar, expected, expected_issues in cases:
            with self.subTest(scalar=scalar):
                metadata, issues = parse_frontmatter(
                    f"---\nname: example\ndescription: {scalar}\nlicense: MIT\n---"
                )
                self.assertEqual(metadata["description"], expected)
                self.assertEqual(metadata["license"], "MIT")
                self.assertEqual(issues, expected_issues)

    def test_comment_only_description_is_not_indexed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "example" / "SKILL.md"
            skill.parent.mkdir()
            skill.write_text(
                "---\nname: example\ndescription:\n  # Analyze dependencies.\n---\n",
                encoding="utf-8",
            )
            inventory = skill_record(skill, root)
            index = build_record(skill, root, None)
            self.assertEqual(inventory["description"], "")
            self.assertIn("missing description", inventory["issues"])
            self.assertNotIn("dependencies", inventory["trigger_tokens"])
            self.assertNotIn("dependencies", index["capability_terms"])

    def test_plain_continuation_comment_boundaries(self):
        cases = [
            ("\n# Internal comment\n  Analyze architecture.", "Analyze architecture."),
            ("\n  Analyze architecture. # dependencies", "Analyze architecture."),
            ("\n  Analyze issue#42.", "Analyze issue#42."),
            ('\n  "Analyze # dependencies." # ignored', "Analyze # dependencies."),
            ("\n  'Analyze # dependencies.' # ignored", "Analyze # dependencies."),
            (">-\n  Analyze # dependencies.", "Analyze # dependencies."),
            ("|-\n  Analyze # dependencies.", "Analyze # dependencies."),
        ]
        for scalar, expected in cases:
            with self.subTest(scalar=scalar):
                metadata, issues = parse_frontmatter(
                    f"---\nname: example\ndescription: {scalar}\nlicense: MIT\n---"
                )
                self.assertEqual(metadata["description"], expected)
                self.assertEqual(metadata["license"], "MIT")
                self.assertEqual(issues, [])

    def test_inline_comment_is_not_indexed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "example" / "SKILL.md"
            skill.parent.mkdir()
            skill.write_text(
                "---\nname: example\ndescription:\n# Internal comment\n"
                "  Analyze architecture. # dependencies\n---\n",
                encoding="utf-8",
            )
            inventory = skill_record(skill, root)
            index = build_record(skill, root, None)
            self.assertEqual(inventory["issues"], [])
            self.assertIn("architecture", inventory["trigger_tokens"])
            self.assertNotIn("dependencies", inventory["trigger_tokens"])
            self.assertIn("architecture", index["capability_terms"])
            self.assertNotIn("dependencies", index["capability_terms"])

    def test_quoted_indicator_is_text(self):
        metadata, issues = parse_frontmatter('---\nname: example\ndescription: ">-"\n---')
        self.assertEqual(metadata["description"], ">-")
        self.assertEqual(issues, [])

    def test_inventory_and_index_keep_description_tokens(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            skill = root / "example" / "SKILL.md"
            skill.parent.mkdir()
            for scalar in (">-", ""):
                with self.subTest(scalar=scalar):
                    skill.write_text(
                        f"---\nname: example\ndescription: {scalar}\n  Analyze architecture and dependencies.\n---\n",
                        encoding="utf-8",
                    )
                    inventory = skill_record(skill, root)
                    index = build_record(skill, root, None)
                    self.assertEqual(inventory["description"], "Analyze architecture and dependencies.")
                    self.assertIn("dependencies", inventory["trigger_tokens"])
                    self.assertEqual(inventory["issues"], [])
                    self.assertEqual(index["summary"], "Analyze architecture and dependencies.")
                    self.assertIn("dependencies", index["capability_terms"])


if __name__ == "__main__":
    unittest.main()
