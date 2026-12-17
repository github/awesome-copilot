---
name: 'model-handoff'
description: 'Pack a compact (<1,500 est. tokens) HANDOFF.md snapshot when switching between AI models or coding agents (Copilot, Claude, Codex, Gemini, Ollama) so the next session continues immediately with verified facts, constraints, and next steps.'
license: MIT
metadata:
  author: Prefy-ai
  version: "1.0"
  source: "https://github.com/Prefy-ai/portable-agent-memory/tree/304d8abd3603c37a3efa6defa8b7af5f69e80bf2/skills/model-handoff"
---

# Model Handoff

Pack a compact, secret-free `HANDOFF.md` snapshot (under ~1,500 estimated tokens / ~6,000 characters) whenever switching models, hitting a rate limit, or handing off a coding session across tools so the next agent resumes without re-reading raw chat logs.

## When to Use

- You hit a context limit or rate limit mid-task and want to resume in a fresh session.
- You are handing off work between coding agents or models (for example: GitHub Copilot, Claude Code, Codex, Gemini CLI, or local Ollama).
- You want a clean end-of-session checkpoint grounded in verified command outputs rather than unverified summaries.

## Rules

1. **Stay under ~1,500 estimated tokens (~6,000 characters).** Remove conversational fluff, failed tangents, and raw stack traces; retain only state that affects the next step.
2. **Verified facts only.** Distinguish clearly between facts verified by commands/tests in this session and open assumptions or untested areas.
3. **Zero credentials or raw `.env` dumps.** Reference environment variable names or secret-store paths only — never paste keys, tokens, cookies, or passwords.
4. **Actionable exit state.** End with the exact next 1–3 concrete steps and the command to verify each one.

## Required `HANDOFF.md` Structure

```markdown
# Model Handoff Snapshot
- Updated: YYYY-MM-DD HH:MM TZ
- Handoff: <From Model/Tool> -> <To Model/Tool>

## 1. Objective
One sentence describing what "done" looks like.

## 2. Completed & Verified
- Bullet with exact file paths and check/test results (e.g., "8/8 unit tests passing").

## 3. Hard Constraints & Decisions
- Bullet (e.g., "No schema migrations; no destructive deletes").

## 4. Open Risks & Unverified Items
- Bullet (or "None").

## 5. Next 3 Steps
1. Concrete action + verification command.
2. ...
```

## Example

```markdown
# Model Handoff Snapshot
- Updated: 2026-12-17 07:30 UTC
- Handoff: GitHub Copilot -> Claude Code

## 1. Objective
Clamp webhook `Retry-After` delays to 1–300 seconds with unit test coverage.

## 2. Completed & Verified
- Updated `src/webhooks/retry.ts` to enforce numeric bounds.
- Ran `npm test -- retry.test.ts`: 8/8 passing.

## 3. Hard Constraints & Decisions
- Preserve existing `POST /v1/webhooks` response contract.
- Keep zero new runtime dependencies.

## 4. Open Risks & Unverified Items
- HTTP-date format for `Retry-After` is not yet covered by tests.

## 5. Next 3 Steps
1. Add HTTP-date parsing test in `tests/retry.test.ts` and run `npm test -- retry.test.ts`.
2. Run `npm run typecheck && npm run lint`.
3. Open a draft pull request and verify it exists with `gh pr create --draft --fill && gh pr view --json url,isDraft`.
```

## Verification Before Finishing

- Check file size (`wc -c HANDOFF.md` should stay `<= 6000` bytes).
- Scan the snapshot for accidental tokens, credentials, or local machine paths that do not belong in the repo.
- Confirm every item under **Completed & Verified** reflects an actual command or file inspection performed in the session.
