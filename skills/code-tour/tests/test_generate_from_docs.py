import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


GENERATOR = Path(__file__).resolve().parents[1] / "scripts" / "generate_from_docs.py"


class GenerateFromDocsTests(unittest.TestCase):
    def generate_steps(self, paths, references, links=()):
        with tempfile.TemporaryDirectory() as temp_dir:
            repo = Path(temp_dir) / "repo"
            for name in paths:
                file_path = repo / name
                file_path.parent.mkdir(parents=True, exist_ok=True)
                file_path.touch()
            for name, target in links:
                (repo / name).symlink_to(target)

            (repo / "README.md").write_text(
                f"# Project structure\n{references}\n",
                encoding="utf-8",
            )
            output = repo / ".tours" / "skeleton.tour"
            subprocess.run(
                [sys.executable, str(GENERATOR), "--persona", "new-joiner",
                 "--output", str(output)],
                cwd=repo,
                check=True,
                capture_output=True,
            )

            return json.loads(output.read_text(encoding="utf-8"))["steps"]

    def test_preserves_documented_dot_paths(self):
        steps = self.generate_steps(
            (".gitignore", "gitignore", ".github/workflows/check.yml",
             "src/main.py", "src/legacy.py", "src/root.py"),
            "See `.gitignore`, `./.github/workflows/check.yml`, "
            "`.github/workflows/check.yml`, `././src/main.py`, "
            "`../src/legacy.py` and `/src/root.py`.",
        )
        self.assertEqual(
            [step["file"] for step in steps if "file" in step],
            [".gitignore", ".github/workflows/check.yml", "src/main.py",
             "src/legacy.py", "src/root.py"],
        )

    def test_dot_paths_do_not_suppress_top_level_scan(self):
        dot_files = [".env.example", ".github/workflows/check.yml", ".gitignore"]
        steps = self.generate_steps(
            [*dot_files, "src/main.py"],
            "See `.env.example`, `.github/workflows/check.yml` and `.gitignore`.",
        )
        self.assertIn("src", [step["directory"] for step in steps if "directory" in step])
        self.assertEqual([step["file"] for step in steps if "file" in step], dot_files)

    def test_strips_three_dot_prefix(self):
        steps = self.generate_steps(["src/legacy.py"], "See `.../src/legacy.py`.")
        self.assertIn("src/legacy.py", [step["file"] for step in steps if "file" in step])

    def test_skips_documented_env_files(self):
        steps = self.generate_steps(
            (".env", ".env.local", "env.local", "config/.env.local"),
            "See `.env`, `.env.local` and `config/.env.local`.",
        )
        self.assertEqual([step["file"] for step in steps if "file" in step], [])

    def test_skips_documented_git_paths(self):
        steps = self.generate_steps(
            (".git/config", "git/config", "vendor/.git/config"),
            "See `.git/config` and `vendor/.git/config`.",
        )
        self.assertEqual([step["file"] for step in steps if "file" in step], [])

    @unittest.skipIf(sys.platform == "win32", "symlinks need POSIX")
    def test_skips_dot_links_to_private_paths(self):
        steps = self.generate_steps(
            (".env", ".git/config", ".config/settings.yml"),
            "See `.env.example`, `.metadata`, `.metadata/config` and `.settings.yml`.",
            links=((".env.example", ".env"), (".metadata", ".git"),
                   (".settings.yml", ".config/settings.yml")),
        )
        self.assertEqual(
            [path for step in steps if (path := step.get("file") or step.get("directory"))],
            [".settings.yml"],
        )

    def test_skips_dot_path_outside_repository(self):
        steps = self.generate_steps(
            (".github/workflows/check.yml", "../outside.txt"),
            "See `.github/../../outside.txt`.",
        )
        self.assertEqual([step["file"] for step in steps if "file" in step], [])
