---
name: 'Activity Log'
description: 'Quietly reminds Copilot to log commits, pushes, PR creations, CI runs, and optional doc edits or milestones to a local JSONL activity log'
tags: ['logging', 'git', 'pull-requests', 'automation']
---

# Activity Log Hook

Reminds Copilot through `postToolUse` context to record structured events with the `activity-log` skill whenever git, pull request, or CI actions occur. Bookkeeping stays within the current agent turn without announcements or logging-only replies. This hook does not create user messages, block completion, or launch a separate background agent.

## Overview

This hook pairs with the [`activity-log`](../../skills/activity-log/SKILL.md) skill to keep an append-only local JSONL timeline (`~/.copilot/activity-log.jsonl` by default):

- **`postToolUse` (default on)**: nudges Copilot after `git commit`, `git push`, `gh pr create`, `create_pull_request`, `push_files`, or `gh workflow run`.
- **Watched doc directories (opt-in)**: nudges when `.md` files are edited or created inside directories listed in `ACTIVITY_LOG_WATCH_DIRS`.
- **Milestone guidance (opt-in)**: the legacy `ACTIVITY_LOG_ON_STOP=1` option now adds guidance once per session through `postToolUse` context. It asks Copilot to log meaningful decisions, findings, or milestones before finishing a turn, only when worth recording. It never forces another turn.

When upgrading, replace the installed hook configuration to remove the old `agentStop` registration. Legacy `--stop` invocations are silent no-ops.

## Installation

1. Copy the hook script into `.github/hooks/activity-log/` and place the hook configuration directly in `.github/hooks/` (Copilot discovers repository hook configs at `.github/hooks/*.json`):
   ```bash
   mkdir -p .github/hooks/activity-log
   cp hooks/activity-log/activity-log.py .github/hooks/activity-log/
   cp hooks/activity-log/hooks.json .github/hooks/activity-log.json
   ```

2. Ensure the script is executable:
   ```bash
   chmod +x .github/hooks/activity-log/activity-log.py
   ```

3. Install or enable the [`activity-log`](../../skills/activity-log/SKILL.md) skill so Copilot knows the log schema and append command.

## Configuration

All configuration is controlled through environment variables (can be set in your shell or in `hooks.json` under `env`):

| Variable | Default | Description |
|---|---|---|
| `ACTIVITY_LOG_PATH` | `~/.copilot/activity-log.jsonl` | Path to the JSONL log file; reminder state is stored beside it. |
| `ACTIVITY_LOG_WATCH_DIRS` | *(unset)* | Path-separated list (`:` on macOS/Linux, `;` on Windows) of directories whose `.md` edits/creations trigger a logging nudge (e.g. `~/docs/adr:~/.copilot/notes`). |
| `ACTIVITY_LOG_ON_STOP` | *(unset)* | Legacy option name: set to `1` for one-time, optional milestone guidance in post-tool context. No stop hook or completion blocker. |

## Requirements

- `python3` (standard library only) for the hook script.
- `jq` and Python 3 with POSIX no-follow and directory-descriptor support for the paired `activity-log` skill's safe append commands.

## Files

- `hooks.json`: Registers only the `postToolUse` hook command.
- `activity-log.py`: Python 3 standard-library hook script (no third-party dependencies).

## Privacy & Security

- All data stays local in the JSONL file and a private owner-only state directory (`.activity-log-state` beside the log file).
- The hook only emits short nudge messages; it never transmits data over the network or modifies your repository.
