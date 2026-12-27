---
name: 'Testwash Test Integrity Gate'
description: 'Detects skipped, deleted, or weakened tests, tautology assertions, and CI/policy tampering in agent diffs using the zero-LLM offline testwash CLI'
tags: ['testing', 'ci', 'security', 'static-analysis', 'session-end']
---

# Testwash Test Integrity Gate Hook

Runs [`testwash`](https://github.com/Echolonius/testwash) at `sessionEnd` to catch silent test weakening in a GitHub Copilot coding agent session before changes are merged — offline, deterministic, and with zero LLM calls (~4.4 ms median latency).

## Overview

Coding agents tasked with turning a test suite green sometimes take shortcuts instead of fixing the underlying bug. This hook inspects the session's `git diff` with `tree-sitter` AST parsing across 8 languages (Rust, Python, TypeScript/JavaScript, Go, Java, C#/.NET, Ruby, PHP), `.github/workflows/*.yml`, and runner configs (`package.json`, `vitest`, `jest`, `pytest`) to detect:

- **Deleted or renamed tests** (plus deleted test files in Dart, Swift, Kotlin, Scala, Elixir)
- **Newly added skips / ignores / todos** (`#[ignore]`, `@pytest.mark.skip`, `.skip()`, `t.Skip`, `@Disabled`, `Skip =`, `markTestSkipped`, etc.)
- **Weakened or removed assertions** and tolerance loosening
- **CI / runner / policy tampering** (`continue-on-error: true`, `|| true`, `-DskipTests`, semantic weakening of `testwash.toml`)
- **Strict-profile checks** (optional): tautology assertions, empty test bodies, mocked-out subjects, and zero-exit harness escapes (`sys.exit(0)`, `os._exit(0)`, `process.exit(0)`)

## Prerequisites

Install the standalone `testwash` binary (MIT licensed, zero runtime dependencies):

```bash
# Homebrew (macOS / Linux)
brew install Echolonius/tap/testwash

# Cargo / prebuilt binary
cargo binstall testwash
# or: cargo install testwash

# Shell installer (verifies SHA256SUMS.txt)
curl -fsSL https://raw.githubusercontent.com/Echolonius/testwash/main/scripts/install.sh | sh
```

If `testwash` is not installed on `PATH`, the hook logs an install hint and exits `0` so it does not unexpectedly break unconfigured environments.

## Installation

1. Copy the hook folder into your repository:

   ```bash
   cp -r hooks/testwash-test-integrity .github/hooks/
   ```

2. Ensure the script is executable:

   ```bash
   chmod +x .github/hooks/testwash-test-integrity/check-test-integrity.sh
   ```

3. Commit `.github/hooks/testwash-test-integrity/` to your repository's default branch.

## Configuration

The hook runs on `sessionEnd` via `hooks.json`:

```json
{
  "version": 1,
  "hooks": {
    "sessionEnd": [
      {
        "type": "command",
        "bash": ".github/hooks/testwash-test-integrity/check-test-integrity.sh",
        "cwd": ".",
        "env": {
          "TESTWASH_SCOPE": "diff",
          "TESTWASH_FAIL_ON": "error"
        },
        "timeoutSec": 30
      }
    ]
  }
}
```

### Environment Variables

| Variable | Values | Default | Description |
|----------|--------|---------|-------------|
| `TESTWASH_SCOPE` | `diff`, `staged` | `diff` | `diff` scans uncommitted changes vs `HEAD`; `staged` scans staged changes only |
| `TESTWASH_FAIL_ON` | `error`, `warning`, `never` | `error` | Minimum severity that returns a blocking decision |
| `TESTWASH_PROFILE` | `fast`, `standard`, `strict` | unset (`standard`) | Override scan depth profile |
| `SKIP_TESTWASH_CHECK` | `true` | unset | Temporarily disable the hook |

## Privacy & Security

- **100% offline:** `testwash` makes zero network requests and sends no code to any external service or LLM.
- **No runtime downloads:** the hook script never downloads or executes remote code; it only invokes a pre-installed `testwash` binary.
- **Deterministic output:** emits a single-line JSON decision (`--format hook --hook-target copilot`).

## Example Output

```json
{"decision":"block","reason":"testwash: 2 finding(s) (2 error(s), 0 warning(s)) — python/added-skip, python/assertion-weakened"}
```

## Disabling

- Set `SKIP_TESTWASH_CHECK=true` in the hook environment, or
- Remove the `sessionEnd` entry from `hooks.json`.

## Limitations

- Requires the `testwash` binary on `PATH` and `git` inside a repository.
- Static diff guardrail — complements rather than replaces running your test suite.
