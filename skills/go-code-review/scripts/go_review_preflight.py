#!/usr/bin/env python3
"""Run deterministic Go review preflight checks."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def run(command: list[str], cwd: Path) -> tuple[int, str]:
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return completed.returncode, completed.stdout.strip()


def repo_root(go_dir: Path) -> Path | None:
    code, output = run(["git", "rev-parse", "--show-toplevel"], go_dir)
    if code != 0:
        return None
    return Path(output).resolve()


def changed_files(root: Path | None) -> set[Path]:
    if root is None:
        return set()

    diff_commands = [
        ["git", "diff", "--name-only", "--diff-filter=ACMRTUXB"],
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMRTUXB"],
    ]
    names: set[str] = set()
    for command in diff_commands:
        code, output = run(command, root)
        if code != 0:
            return set()
        names.update(output.splitlines())

    code, untracked = run(["git", "ls-files", "--others", "--exclude-standard"], root)
    if code != 0:
        return set()
    names.update(untracked.splitlines())

    return {(root / name).resolve() for name in names if name.endswith(".go")}


def discover_files(go_dir: Path, changed_only: bool) -> list[Path]:
    if not changed_only:
        return sorted(path for path in go_dir.rglob("*.go") if "vendor" not in path.parts)

    root = repo_root(go_dir)
    files = changed_files(root)
    return sorted(path for path in files if go_dir == path or go_dir in path.parents)


def package_dirs(files: list[Path]) -> list[Path]:
    return sorted({path.parent.resolve() for path in files})


def chunk(items: list[str], size: int = 80) -> list[list[str]]:
    return [items[index : index + size] for index in range(0, len(items), size)]


def print_commands(go_dir: Path, files: list[Path], skip_tests: bool) -> None:
    print("Go review preflight plan")
    if files:
        for group in chunk([str(path) for path in files]):
            print(f"  gofmt -l {' '.join(group)}")
    else:
        print("  gofmt -l (no Go files in selected scope)")
    print(f"  cd {go_dir} && go vet ./...")
    if not skip_tests:
        print(f"  cd {go_dir} && go test ./...")
    if shutil.which("golangci-lint"):
        print(f"  cd {go_dir} && golangci-lint run ./...")
    print("Focused packages:")
    for directory in package_dirs(files):
        print(f"  {directory}")


def check_format(files: list[Path]) -> list[str]:
    if not files:
        return []

    unformatted: list[str] = []
    for group in chunk([str(path) for path in files]):
        code, output = run(["gofmt", "-l", *group], Path.cwd())
        if code != 0:
            return [f"gofmt failed: {output}"]
        unformatted.extend(output.splitlines())
    return unformatted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--go-dir", default=".", help="Go module directory")
    parser.add_argument("--changed-only", action="store_true", help="Use changed Go files")
    parser.add_argument("--skip-tests", action="store_true", help="Run gofmt and vet only")
    parser.add_argument(
        "--golangci", action="store_true", help="Also run golangci-lint when installed"
    )
    parser.add_argument("--plan-only", action="store_true", help="Print commands only")
    args = parser.parse_args()

    go_dir = Path(args.go_dir).resolve()
    if not go_dir.is_dir():
        print(f"Go directory does not exist: {go_dir}", file=sys.stderr)
        return 2

    files = discover_files(go_dir, args.changed_only)
    if args.plan_only:
        print_commands(go_dir, files, args.skip_tests)
        return 0

    failures: list[str] = []
    unformatted = check_format(files)
    if unformatted:
        failures.append("gofmt would change:\n  " + "\n  ".join(unformatted))

    vet_code, vet_output = run(["go", "vet", "./..."], go_dir)
    if vet_code != 0:
        failures.append(f"go vet failed:\n{vet_output}")

    if not args.skip_tests:
        test_code, test_output = run(["go", "test", "./..."], go_dir)
        if test_code != 0:
            failures.append(f"go test failed:\n{test_output}")

    if args.golangci and shutil.which("golangci-lint"):
        lint_code, lint_output = run(["golangci-lint", "run", "./..."], go_dir)
        if lint_code != 0:
            failures.append(f"golangci-lint failed:\n{lint_output}")

    print(f"Go files in scope: {len(files)}")
    if not failures:
        checks = "gofmt, go vet"
        if not args.skip_tests:
            checks += ", go test"
        if args.golangci and shutil.which("golangci-lint"):
            checks += ", golangci-lint"
        print(f"Preflight passed: {checks}")
        return 0

    print("Preflight failed:")
    for failure in failures:
        print(f"\n{failure}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
