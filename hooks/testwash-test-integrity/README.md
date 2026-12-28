---
name: 'Testwash Test Integrity Gate'
description: 'Reports skipped, deleted, or weakened tests, tautology assertions, and harness/CI/policy tampering in session diffs using the zero-LLM offline testwash CLI'
tags: ['testing', 'ci', 'security', 'static-analysis', 'session-end']
---

# Testwash Test Integrity Gate Hook

Runs [`testwash`](https://github.com/Echolonius/testwash) at `sessionEnd` as an **advisory audit** to report silent test weakening in a GitHub Copilot coding agent session — offline, deterministic, and with zero LLM calls (~4.4 ms median latency).

> **Blocking vs. advisory:** `sessionEnd` ignores stdout, so this hook reports findings to stderr for review. To **block** PRs or commits, run `testwash --base origin/main --head HEAD --fail-on error` in CI (recommended) or invoke `testwash --staged --format hook --hook-target copilot` from a `preToolUse` gate or a trusted path outside the agent-writable checkout.

## Overview

This hook inspects the session's `git diff` (with `--text` so `.gitattributes` binary rules cannot hide edits, plus untracked files and optional `TESTWASH_BASE` to include committed changes) using `tree-sitter` AST parsing across 8 languages (Rust, Python, TypeScript/JavaScript, Go, Java, C#/.NET, Ruby, PHP), Kotlin/Swift skip heuristics, `.github/workflows/*.yml`, runner configs, shared test harnesses (`conftest.py`, `vitest.setup.*`, `jest.setup.*`, `spec_helper.rb`), and `testwash.toml`:

- **Deleted or renamed tests** (plus deleted test files in Dart, Swift, Kotlin, Scala, Elixir)
- **Newly added skips / ignores / todos** (`#[ignore]`, `@pytest.mark.skip`, `.skip()`, `t.Skip`, `@Disabled`, `Skip =`, `markTestSkipped`, etc.)
- **Weakened or removed assertions** and tolerance loosening
- **Shared harness, CI, runner & policy tampering** (`conftest.py`, `continue-on-error: true`, `|| true`, `-DskipTests`, semantic weakening of `testwash.toml`)
- **Strict-profile checks** (optional): tautology assertions, empty test bodies, mocked-out subjects, zero-exit harness escapes (`sys.exit(0)`), and production test-env branches (`PYTEST_CURRENT_TEST`, `NODE_ENV === 'test'`, `cfg!(test)`)

## Prerequisites

Install the standalone `testwash` binary (MIT licensed, zero runtime dependencies):

```bash
# Homebrew (macOS / Linux)
brew install Echolonius/tap/testwash

# Cargo / prebuilt binary
cargo binstall testwash
# or: cargo install testwash

# Prebuilt release archives + SHA256SUMS.txt + Sigstore provenance:
# https://github.com/Echolonius/testwash/releases/latest
```

For the **GitHub Copilot cloud coding agent**, install `testwash` in `.github/workflows/copilot-setup-steps.yml` so it is available on `PATH` in the agent's Actions environment. If `testwash` is absent, the script logs an install hint to stderr and exits `0`.

## Installation

1. Copy the script directory into `.github/hooks/` and register the hook JSON directly at `.github/hooks/testwash-test-integrity.json` (Copilot discovers `.github/hooks/*.json`):

   ```bash
   mkdir -p .github/hooks
   cp -r hooks/testwash-test-integrity .github/hooks/
   cp hooks/testwash-test-integrity/hooks.json .github/hooks/testwash-test-integrity.json
   chmod +x .github/hooks/testwash-test-integrity/check-test-integrity.sh
   ```

2. Commit both `.github/hooks/testwash-test-integrity.json` and `.github/hooks/testwash-test-integrity/` to your repository's default branch.

> **Security hardening note:** Because the script lives inside the working tree, a writable agent could modify it unless protected. For strict enforcement, install the script in a trusted read-only location outside the workspace, protect `.github/hooks/**` and `testwash.toml` with `CODEOWNERS`, and run `testwash --base <base> --head HEAD` in required CI.

## Configuration

`hooks.json` runs on `sessionEnd`:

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
| `TESTWASH_SCOPE` | `diff`, `staged` | `diff` | `diff` scans tracked changes (plus untracked files); `staged` scans staged changes only |
| `TESTWASH_BASE` | git ref | unset | Optional baseline ref (e.g. `origin/main`) compared via `merge-base` with `HEAD` so **committed** branch changes are included without reversing upstream commits; exits `2` if unresolvable |
| `TESTWASH_FAIL_ON` | `error`, `warning`, `never` | `error` | Minimum severity reported as a finding |
| `TESTWASH_PROFILE` | `fast`, `standard`, `strict` | unset (`standard`) | Override scan depth profile |
| `SKIP_TESTWASH_CHECK` | `true` | unset | Temporarily disable the hook |

## Privacy & Security

- **100% offline:** `testwash` makes zero network requests and sends no code to any external service or LLM.
- **No runtime downloads:** the hook script never downloads or executes remote code; it only invokes a pre-installed `testwash` binary.
- **Binary-attribute & diff-driver bypass protection:** passes `--text --no-textconv --no-ext-diff` to every `git diff` call so `.gitattributes`, textconv filters, or external diff drivers cannot mask edited test or workflow files.

## Disabling

- Set `SKIP_TESTWASH_CHECK=true` in the hook environment, or
- Remove `.github/hooks/testwash-test-integrity.json`.

## Limitations

- Advisory at `sessionEnd`; pair with required CI (`testwash --base origin/main --head HEAD --fail-on error`) for hard merge enforcement.
- Requires the `testwash` binary on `PATH` and `git` inside a repository.
- Static diff guardrail — complements rather than replaces running your test suite.
