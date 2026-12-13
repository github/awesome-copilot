"""Tests for docs_drift.py. Run from the skill folder: python -m unittest discover -s tests"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import docs_drift as dd  # noqa: E402


def missing_script_files(repo: Path) -> list[dict]:
    files = sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*") if p.is_file())
    return [f for f in dd.build(repo, files)["findings"] if f["kind"] == "missing-script-file"]


class SkillRelativeScriptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.skill = self.repo / ".claude" / "skills" / "example"
        (self.skill / "scripts").mkdir(parents=True)
        (self.skill / "SKILL.md").write_text("# Example\n```sh\npython scripts/checks.py\n```\n")

    def test_helper_inside_skill_is_found(self):
        (self.skill / "scripts" / "checks.py").write_text('print("ok")\n')
        self.assertEqual(missing_script_files(self.repo), [])

    def test_dot_slash_helper_inside_skill_is_found(self):
        (self.skill / "SKILL.md").write_text("# Example\n```sh\n./scripts/checks.py\n```\n")
        (self.skill / "scripts" / "checks.py").write_text('print("ok")\n')
        self.assertEqual(missing_script_files(self.repo), [])

    def test_helper_missing_from_skill_is_still_reported(self):
        findings = missing_script_files(self.repo)
        self.assertEqual([(f["doc"], f["line"]) for f in findings],
                         [(".claude/skills/example/SKILL.md", 3)])

    def test_helper_only_in_another_skill_is_still_reported(self):
        other = self.repo / ".claude" / "skills" / "other" / "scripts"
        other.mkdir(parents=True)
        (other / "checks.py").write_text('print("ok")\n')
        findings = missing_script_files(self.repo)
        self.assertEqual([(f["doc"], f["line"]) for f in findings],
                         [(".claude/skills/example/SKILL.md", 3)])

    def test_parent_relative_helper_is_not_resolved_inside_doc_folder(self):
        (self.skill / "SKILL.md").write_text("# Example\n```sh\npython ../scripts/checks.py\n```\n")
        (self.skill / "scripts" / "checks.py").write_text('print("ok")\n')
        findings = missing_script_files(self.repo)
        self.assertEqual([(f["doc"], f["line"]) for f in findings],
                         [(".claude/skills/example/SKILL.md", 3)])


if __name__ == "__main__":
    unittest.main()
