---
name: continuous-security-review
description: Review a repository on a recurring basis for dependency, secret, and GitHub Actions workflow exposure. Use when asked for a continuous or periodic security review of a repo you are authorized to assess.
---

# Continuous Security Review

1. Inventory: list dependencies and lockfiles, workflows, and where secrets are referenced (names only, never values).
2. Triage: flag outdated or vulnerable dependencies, overly broad workflow permissions, unpinned actions, and secret-handling risks.
3. Verify sensitive findings against the actual files before reporting; separate confirmed issues from hypotheses.
4. Report findings by severity with file paths and evidence, without printing secret values.
5. Propose minimal patches; do not apply changes without approval.

Safety: only review repositories you are authorized to assess. Never exfiltrate, print, or commit secret values.
