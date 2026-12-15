---
description: 'Multi-agent and cross-tool session handoff protocol for repositories using a docs/brain/ folder.'
applyTo: 'docs/brain/**'
---

# BrainStack Agent Handoff

Apply this protocol only when `docs/brain/` already exists; never create or offer to create `docs/brain/` in repositories that do not use it.

## Handoff Artifacts

- **`docs/brain/NOW.md` (handoff contract):** Read at session start and update at session end with **Done**, **Next**, and **Open questions**.
- **`docs/brain/decisions.md` (append-only):** Record architectural or workflow decisions (`Date`, `Decision`, `Why`, `Alternatives considered`). Never alter prior agents' entries.
- **`docs/brain/gotchas.md` (cost-time-once log):** Append one concise line per environment trap or tool quirk so later agents do not repeat it.

## Continuing Another Agent's Work

- Trust `docs/brain/NOW.md` and current repository state over stale chat history.
- Check `git status` and `git diff` before editing; never overwrite or revert another agent's uncommitted changes without confirmation.
- Log blockers, failing checks, or ambiguous ownership under **Open questions** in `NOW.md` instead of guessing across tool handoffs.
- Keep `NOW.md` concise (under 150 lines) and never store credentials, tokens, or personal data in handoff files.
