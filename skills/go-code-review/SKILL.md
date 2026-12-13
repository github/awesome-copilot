---
name: 'go-code-review'
description: 'Findings-first Go code review for diffs, PRs, and tests; reviews correctness, error handling, dependency direction, concurrency, and pattern misuse. Use for Go review requests, not feature implementation.'
---

# Go Code Review

Produce a findings-first review of Go code, diffs, pull requests, and tests. The skill combines deterministic preflight commands with a local, pattern-aware review method distilled from nine Go programming-pattern lessons.

## When to Use This Skill

Use this skill when the user asks to review, critique, audit, or find issues in Go code. It is also appropriate for reviewing a Go pull request or diff.

Do not use it for ordinary Go feature implementation, non-Go-only changes, or requests to rewrite code without a review.

## Prerequisites

- A Git repository when reviewing changed files.
- A Go toolchain when running preflight checks.
- Optional: `golangci-lint` when the target repository already uses it.

## Workflow

1. Establish scope from the user request, `git status --short`, and `git diff -- <paths>`. Do not assume the whole repository is in scope.
2. Read [go-patterns.md](references/go-patterns.md). It maps the nine locally summarized lessons to review questions and pattern-adoption gates.
3. Run or plan the deterministic preflight:

   ```bash
   python3 scripts/go_review_preflight.py --go-dir <go-module-dir> --changed-only
   ```

   Add `--plan-only` for a review plan. Add `--skip-tests` only when tests are intentionally out of scope. Add `--golangci` when the repository uses golangci-lint.

4. For a full review, read [review-checklist.md](references/review-checklist.md) and apply only the sections relevant to the diff.
5. If the diff requires more background on a pattern, read [go-programming-patterns.md](references/go-programming-patterns.md). The local notes are authoritative for this skill; do not fetch the online course.
6. Verify findings against code and tests before reporting them. Do not report style preferences as defects. Performance findings require an existing benchmark, profile, metric, or a concrete complexity problem.
7. Report in this order: Blocking, Required, Suggestions, open questions, and verification.

## Review Priorities

- Correctness and state transitions before style.
- Error paths, wrapped context, root-cause preservation, and user-safe responses.
- Resource cleanup, cancellation, goroutine and channel leaks, and races.
- Dependency direction: business code should depend on small protocols, not platform or framework internals.
- API contract, route, request/response, authorization, and tenant-isolation consistency.
- Negative, unauthorized, invalid-state, concurrency, and failure-recovery tests.
- Pattern restraint: Functional Options, code generation, Visitor, Channel Pipeline, reflection, and generic collection abstractions need real repeated use cases.

## Repository Adaptation

Before applying repository-specific rules, read the repository's `AGENTS.md`, `CONTRIBUTING.md`, top-level `Makefile`, and module docs. Prefer the repository's own stronger validation gate when one exists.

## Limitations

- The preflight script does not replace repository-specific security, integration, or release gates.
- It does not modify code or install dependencies.
- A clean preflight does not prove the absence of business, contract, or authorization defects.

## Output Format

Lead with findings and order them by severity:

```markdown
### Blocking
- path/file.go:42 — impact, evidence, and focused fix

### Required
- ...

### Suggestions
- ...

### Verification
- Commands run and results.
- Checks not run and why.
```

If there are no findings, say so explicitly and list residual risk or missing tests.
