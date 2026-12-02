---
name: activity-log
description: Append structured events to a local append-only JSONL activity log (~/.copilot/activity-log.jsonl). Use after creating a pull request, committing or pushing code, triggering CI workflows, or when the user asks to log meaningful work, decisions, or findings.
---

# Activity Log

Keep a lightweight, append-only local timeline of git activity, pull requests, CI runs, and notable engineering decisions across sessions.

## Log location

Default path: `~/.copilot/activity-log.jsonl` (override with `ACTIVITY_LOG_PATH`).

- One JSON object per line (JSONL).
- Append to the end only; never rewrite or reorder existing lines.
- Newest entries are at the bottom.
- The bundled writer creates missing parent directories.

## Line schema

```json
{"ts":"2026-12-02T10:45:00+01:00","area":"git","type":"git.push","repo":"owner/repo","pr":123,"branch":"fix-retry","sha":"abc1234","summary":"Fix retry loop backoff"}
```

| Field | Required | Value |
|---|---|---|
| `ts` | yes | ISO 8601 local timestamp with timezone offset (e.g. `2026-12-02T10:45:00+01:00`) |
| `area` | yes | `git`, `pr`, `ci`, or `work` |
| `type` | yes | `git.commit`, `git.push`, `pr.create`, `pr.check`, `ci.run`, `work.decision`, `work.finding`, or `work.milestone` |
| `summary` | yes | One short sentence describing what was done, decided, or found |
| `repo` | optional | Repository in `owner/repo` format |
| `pr` | optional | Pull request number (integer) |
| `branch` | optional | Git branch name |
| `sha` | optional | Short commit SHA |
| `status` | optional | For `pr.check`: `needs_me`, `waiting`, `ready`, `merged`, `closed`, or `unknown` |
| `title` | optional | Pull request or work item title |
| `url` | optional | Related pull request, workflow run, or document URL |
| `workflow` | optional | CI workflow name or file |
| `topic` | optional | Short slug grouping related work (e.g. `auth-migration`, `checkout-latency`) |
| `tags` | optional | Array of short lowercase tags (e.g. `["ci","flaky"]`) |

Omit unknown optional fields — never write `null`.

## Event types

### Git and PR events

- `git.commit`: local commit created. `summary` describes what changed.
- `git.push`: commits pushed to a remote branch. If one command both commits and pushes, log only `git.push`.
- `pr.create`: pull request opened. `summary` states the PR's purpose.
- `pr.check`: pull request status checked. Include `status`, `title`, and `url`; `summary` lists current blockers or state.

### CI events

- `ci.run`: workflow triggered manually or tracked. Include `repo`, `workflow`, and `url` when known.

### Work events

Log meaningful non-code outcomes when they happen (or when asked):

- `work.decision`: key design, architecture, or scope decision.
- `work.finding`: root cause, benchmark result, or investigation takeaway.
- `work.milestone`: notable progress or handoff point without a PR.

Before finishing a turn, logging is **optional** — skip logging if nothing meaningful happened. Do bookkeeping within the current turn without announcing it, reporting skipped checks, or adding logging-only replies. The paired hook supplies post-tool context, not a blocking stop hook or a separate background agent.

## Appending entries

Build entries with `jq -nc` so quotes and special characters in `summary` are safely escaped, then pipe them to the bundled [scripts/append.py](scripts/append.py) writer. Resolve the writer's absolute path from this installed skill's directory and use it in place of `/absolute/path/to/activity-log/scripts/append.py` below. The writer validates the opened directory and file before changing permissions or appending, rejects symlinks and multiply linked files, and enforces owner-only file permissions (`0600`). The log directory must be owned by you and not writable by other users. Safe appends require Python 3 on a POSIX system with no-follow and directory-descriptor support. Omit `--arg` / `--argjson` flags for any optional field you do not have.

```bash
TS="$(date +%Y-%m-%dT%H:%M:%S%z | sed 's/\(..\)$/:\1/')"

jq -nc \
  --arg ts "$TS" \
  --arg area git \
  --arg type git.push \
  --arg repo owner/repo \
  --argjson pr 123 \
  --arg branch fix-retry \
  --arg sha abc1234 \
  --arg summary "Fix retry loop backoff" \
  '$ARGS.named' | python3 /absolute/path/to/activity-log/scripts/append.py
```

Example work event with `topic` and `tags`:

```bash
TS="$(date +%Y-%m-%dT%H:%M:%S%z | sed 's/\(..\)$/:\1/')"

jq -nc \
  --arg ts "$TS" \
  --arg area work \
  --arg type work.decision \
  --arg topic auth-migration \
  --argjson tags '["auth","tokens"]' \
  --arg summary "Chose short-lived tokens with background refresh" \
  '$ARGS.named' | python3 /absolute/path/to/activity-log/scripts/append.py
```

## Reading and filtering the log

```bash
LOG="${ACTIVITY_LOG_PATH:-$HOME/.copilot/activity-log.jsonl}"
LOG="${LOG/#\~/$HOME}"

# Latest 20 entries
tail -n 20 "$LOG"

# Filter by type
grep '"type":"pr.create"' "$LOG" | tail -n 20

# Filter by area with jq
jq -c 'select(.area == "work")' "$LOG" | tail -n 20

# Filter by repo or topic
jq -c 'select(.repo == "owner/repo")' "$LOG" | tail -n 20
jq -c 'select(.topic == "auth-migration")' "$LOG" | tail -n 20
```
