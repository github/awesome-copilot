#!/usr/bin/env python3
"""Hooks for the activity-log skill.

- postToolUse: nudge after git commit/push, PR creation, CI workflow runs, or
  markdown edits in optional ACTIVITY_LOG_WATCH_DIRS.
- agentStop (--stop): when ACTIVITY_LOG_ON_STOP=1, optionally prompt the agent
  to log meaningful work if the log was not already updated this turn.
"""

import json
import os
import re
import sys
import tempfile
from pathlib import Path

STATE_DIR = Path(tempfile.gettempdir()) / "copilot-activity-log-state"


def log_file() -> Path:
    raw = os.environ.get("ACTIVITY_LOG_PATH") or "~/.copilot/activity-log.jsonl"
    return Path(os.path.expanduser(raw))


def env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes")


def watch_dirs() -> list[str]:
    raw = os.environ.get("ACTIVITY_LOG_WATCH_DIRS", "")
    dirs = []
    for entry in raw.split(os.pathsep):
        entry = entry.strip()
        if entry:
            dirs.append(os.path.normpath(os.path.abspath(os.path.expanduser(entry))))
    return dirs


def state_file(session_id: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "_", session_id)
    return STATE_DIR / f"{safe}.json"


def load_state(session_id: str) -> dict:
    p = state_file(session_id)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            pass
    return {}


def save_state(session_id: str, state: dict) -> None:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        state_file(session_id).write_text(json.dumps(state))
    except Exception:
        pass


def log_mtime() -> float:
    try:
        return log_file().stat().st_mtime
    except OSError:
        return 0.0


def extract_paths(tool: str, args) -> list[str]:
    paths = []
    if isinstance(args, dict):
        for key in ("path", "file_path", "filePath"):
            val = args.get(key)
            if isinstance(val, str):
                paths.append(val)
        if tool == "apply_patch" and isinstance(args.get("input"), str):
            for match in re.finditer(
                r"^\*\*\* (?:Update|Add|Delete) File:\s*(.+)$", args["input"], re.M
            ):
                paths.append(match.group(1).strip())
    return paths


def is_watched_doc(path: str, watched: list[str]) -> bool:
    if not watched:
        return False
    target = os.path.normpath(os.path.abspath(os.path.expanduser(path)))
    if not target.lower().endswith(".md"):
        return False
    for root in watched:
        try:
            if os.path.commonpath([root, target]) == root:
                return True
        except ValueError:
            continue
    return False


def handle_stop(data: dict) -> None:
    if not env_truthy("ACTIVITY_LOG_ON_STOP"):
        return
    if data.get("stop_hook_active"):
        return
    session_id = data.get("sessionId") or data.get("session_id") or ""
    if not session_id:
        return

    state = load_state(session_id)
    current_mtime = log_mtime()
    last_mtime = state.get("last_stop_log_mtime")

    # Skip if the log was already written since the last check in this session.
    if last_mtime is not None and current_mtime > last_mtime:
        state["last_stop_log_mtime"] = current_mtime
        save_state(session_id, state)
        return

    state["last_stop_log_mtime"] = current_mtime
    save_state(session_id, state)
    print(
        json.dumps(
            {
                "decision": "block",
                "reason": (
                    "Optional check: if something meaningful happened in this turn "
                    "(a key decision, finding, or milestone), run the activity-log "
                    "skill to record it. Logging is optional — if nothing is worth "
                    "logging, do nothing and finish."
                ),
            }
        )
    )


def handle_post_tool(data: dict) -> None:
    session_id = data.get("sessionId") or data.get("session_id") or ""
    tool = data.get("toolName") or data.get("tool_name") or ""
    args = data.get("toolArgs", data.get("tool_input"))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {"command": args}
    cmd = args.get("command", "") if isinstance(args, dict) else ""
    paths = extract_paths(tool, args)

    if session_id and env_truthy("ACTIVITY_LOG_ON_STOP"):
        state = load_state(session_id)
        if "last_stop_log_mtime" not in state:
            state["last_stop_log_mtime"] = log_mtime()
            save_state(session_id, state)

    # 1. Git commit/push, PR creation, or CI workflow run
    shell_hit = tool in ("bash", "powershell", "shell") and bool(
        re.search(
            r"\bgit\b[^;&|]*\b(commit|push)\b|\bgh\s+pr\s+create\b|\bgh\s+workflow\s+run\b",
            cmd,
        )
    )
    tool_hit = bool(re.search(r"(create_pull_request|push_files)", tool))
    if shell_hit or tool_hit:
        print(
            json.dumps(
                {
                    "additionalContext": (
                        "A git commit/push, pull request creation, or CI workflow run "
                        "just happened. Run the activity-log skill to record it."
                    )
                }
            )
        )
        return

    # 2. Optional watched markdown/doc directories
    watched = watch_dirs()
    if (
        watched
        and tool in ("edit", "create", "apply_patch")
        and any(is_watched_doc(p, watched) for p in paths)
    ):
        print(
            json.dumps(
                {
                    "additionalContext": (
                        "A watched documentation file was updated. Run the activity-log "
                        "skill if this change represents meaningful work worth logging."
                    )
                }
            )
        )


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if "--stop" in sys.argv:
        handle_stop(data)
    else:
        handle_post_tool(data)


if __name__ == "__main__":
    main()
