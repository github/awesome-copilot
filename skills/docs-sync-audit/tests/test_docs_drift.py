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


class PythonEnvTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        (self.repo / "README.md").write_text("Set `REPORT_FORMAT` to choose the output format.\n")

    def readers(self, code):
        (self.repo / "main.py").write_text("import os\n" + code)
        return dd.env_names_from_code(self.repo, ["main.py"])

    def test_documented_key_read_via_constant(self):
        self.readers('FORMAT_KEY = "REPORT_FORMAT"\nprint(os.environ.get(FORMAT_KEY))\n')
        report = dd.build(self.repo, ["README.md", "main.py"])
        self.assertEqual(report["totals"]["env_names_in_code"], 1)
        self.assertEqual(report["findings"], [])

    def test_reads_are_attributed_to_lookup_lines(self):
        code = ('KEY: str = "REPORT_FORMAT"\n'
                'def report():\n'
                '    return os.getenv(KEY, "csv"), os.environ[KEY]\n'
                'value = os.environ.get(\n    KEY\n)\n')
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:4", "main.py:4", "main.py:5"]})

    def test_os_submodule_import_preserves_binding(self):
        code = 'import os.path\nKEY = "REPORT_FORMAT"\nos.getenv(KEY)\n'
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:4"]})

    def test_same_line_assignment_precedes_read(self):
        code = 'KEY = "REPORT_FORMAT"; os.getenv(KEY)\n'
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:2"]})

    def test_whitespace_around_attribute_dots(self):
        code = 'KEY = "REPORT_FORMAT"\nos .environ .get(KEY)\n(os\n .getenv(KEY))\n'
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:3", "main.py:4"]})

    def test_import_must_precede_lookup(self):
        for code, expected in [
            ('os.getenv(KEY); import os', {}),
            ('import os; os.getenv(KEY)', {"REPORT_FORMAT": ["main.py:2"]}),
        ]:
            with self.subTest(code=code):
                (self.repo / "main.py").write_text('KEY = "REPORT_FORMAT"\n' + code + '\n')
                self.assertEqual(dd.env_names_from_code(self.repo, ["main.py"]), expected)

    def test_module_annotation_does_not_rebind_key(self):
        code = 'KEY: str\nKEY = "REPORT_FORMAT"\nos.getenv(KEY)\n'
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:4"]})

    def test_function_body_can_read_later_module_constant(self):
        code = ('def report():\n    return os.getenv(KEY)\n'
                'KEY = "REPORT_FORMAT"\nreport()\n')
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:3"]})

    def test_method_can_read_later_module_constant(self):
        code = ('class Report:\n'
                '    def format(self):\n        return os.getenv(KEY)\n'
                'KEY = "REPORT_FORMAT"\nReport().format()\n')
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:4"]})

    def test_class_body_and_method_defaults_are_eager(self):
        code = ('class Report:\n'
                '    fmt = os.getenv(KEY)\n'
                '    def format(self, fmt=os.getenv(KEY)):\n        return fmt\n'
                'KEY = "REPORT_FORMAT"\n')
        self.assertEqual(self.readers(code), {})

    def test_defaults_are_eager_and_local_annotations_shadow(self):
        self.assertEqual(self.readers(
            'def report(fmt=os.getenv(KEY)):\n    pass\nKEY = "REPORT_FORMAT"\n'), {})
        self.assertEqual(self.readers(
            'KEY = "REPORT_FORMAT"\ndef report():\n    KEY: str\n    return os.getenv(KEY)\n'), {})

    def test_uncertain_keys_do_not_count_as_reads(self):
        for code in [
            'KEY = "REPORT_FORMAT"\n# os.environ.get(KEY)\n',
            'KEY = "REPORT_FORMAT"\nprint("os.getenv(KEY)")\n',
            'KEY = "REPORT_FORMAT"\nos.environ[KEY] = "csv"\n',
            'KEY = "REPORT_FORMAT"\nKEY = choice()\nos.getenv(KEY)\n',
            'KEY = "REPORT_FORMAT"\ndef report(KEY):\n    return os.getenv(KEY)\n',
            'KEY = "REPORT_FORMAT"\ndef report(os):\n    return os.getenv(KEY)\n',
            'KEY = "REPORT_FORMAT"\nos = "OTHER"\nos.getenv(KEY)\n',
            'KEY = "REPORT_FORMAT"\nos = other\nos.environ.get(KEY)\n',
            'KEY = "REPORT_FORMAT"\nmatch value:\n    case KEY:\n        os.getenv(KEY)\n',
            'os.getenv(KEY)\nKEY = "REPORT_FORMAT"\n',
            'KEY = choose_key()\nos.getenv(KEY)\n',
        ]:
            with self.subTest(code=code):
                self.assertEqual(self.readers(code), {})

    def test_literal_and_constant_locations_keep_source_order(self):
        # Keep the example literal out of the scanner's own source tree.
        name = "REPORT_FORMAT"
        code = f'KEY = "{name}"\nos.environ.get("{name}")\nos.getenv(KEY)\n'
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:3", "main.py:4"]})

    def test_literal_scan_survives_incomplete_python(self):
        name = "REPORT_FORMAT"
        self.assertEqual(self.readers(f'os.environ["{name}"]\nif (\n'),
                         {"REPORT_FORMAT": ["main.py:2"]})

    def test_keyword_key_is_distinct_from_default(self):
        code = ('KEY = "REPORT_FORMAT"\n'
                'os.getenv(default="csv", key=KEY)\n'
                'os.environ.get(key=KEY)\n'
                'os.getenv(key=other, default=KEY)\n')
        self.assertEqual(self.readers(code), {"REPORT_FORMAT": ["main.py:3", "main.py:4"]})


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


class EnvironmentEntrypointTests(unittest.TestCase):
    def test_python_main_guard_keeps_directly_run_env_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            script_key = "IMAGE_API_KEY"
            unused_key = "UNUSED_SETTING"
            (repo / "README.md").write_text(f"Set `{script_key}` or `{unused_key}`.\n")
            (repo / "generate_image.py").write_text(
                "import os\n"
                "def main():\n"
                f'    return os.environ.get("{script_key}")\n'
                'if __name__ == "__main__":\n'
                "    main()\n"
            )
            (repo / "unused.py").write_text(f'import os\nos.environ.get("{unused_key}")\n')
            files = ["README.md", "generate_image.py", "unused.py"]
            findings = dd.build(repo, files)["findings"]
            self.assertEqual([(f["kind"], f["source"]) for f in findings],
                             [("documented-env-in-unreferenced-module", "unused.py:2")])


if __name__ == "__main__":
    unittest.main()
