"""Tests for docs_drift.py. Run from the skill folder: python -m unittest discover -s tests"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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


class RelativeLinkTests(unittest.TestCase):
    def test_non_relative_links_are_skipped_before_filesystem_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text(
                "[Network](%5C%5Cdocs.invalid%5Cshare%5Cguide.md)\n"
                "![Image](//docs.invalid/share/image.png)\n"
                "[Drive](C%3A%5Cdocs%5Cguide.md)\n"
                "[Root](%2Fdocs%2Fguide.md)\n"
            )
            with patch.object(Path, "exists", autospec=True) as exists:
                dd.build(repo, ["README.md"])
                exists.assert_not_called()

    def test_percent_encoded_paths_are_decoded_after_removing_the_fragment(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "docs").mkdir()
            (repo / "docs/Getting Started.md").write_text("# Install\n")
            (repo / "docs/C++#1.png").touch()
            (repo / "docs/Literal%20name.md").touch()
            (repo / "README.md").write_text(
                "[Install](docs/Getting%20Started.md#install)\n"
                "![Example](docs/C++%231.png)\n"
                "[Literal](docs/Literal%2520name.md)\n"
                "[Missing](docs/No%20Such.md)\n"
            )
            files = sorted(p.relative_to(repo).as_posix() for p in repo.rglob("*") if p.is_file())
            findings = dd.build(repo, files)["findings"]
            links = [f for f in findings if f["kind"] == "broken-link"]
            self.assertEqual([f["line"] for f in links], [4])
            self.assertIn("docs/No%20Such.md", links[0]["detail"])


class ShellCommentTests(unittest.TestCase):
    def test_ignore_comments_but_keep_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "package.json").write_text('{"scripts":{"ci:logs":"echo ok"}}')
            (repo / "README.md").write_text(
                "```sh\n"
                "bun run ci:logs  # write failed-job logs to ./tmp/ci-<build>/\n"
                "# npm run obsolete\n"
                "./missing.sh # see ./notes.sh\n"
                "```\n"
            )
            findings = dd.build(repo, ["README.md", "package.json"])["findings"]
            self.assertEqual([(f["kind"], f["line"]) for f in findings],
                             [("missing-script-file", 4)])
            self.assertIn("missing.sh", findings[0]["detail"])

    def test_hashes_in_shell_arguments_do_not_hide_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "README.md").write_text(
                "```bash\n"
                "echo 'a # b' && ./one.sh\n"
                'echo "a # b" && ./two.sh\n'
                "echo a#b && ./three.sh\n"
                "echo \\# && ./four.sh\n"
                "echo a\\ #b && ./five.sh\n"
                "```\n"
                "```console\n"
                "# ./six.sh\n"
                "```\n"
            )
            self.assertEqual([f["line"] for f in missing_script_files(repo)], [2, 3, 4, 5, 6, 9])


if __name__ == "__main__":
    unittest.main()
