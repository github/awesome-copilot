---
name: computer-use-mini
description: 'Use when setting up or using computer-use-mini (mini-mcpd) as a local MCP server in GitHub Copilot / VS Code for signed-in Chrome automation, non-focus-stealing desktop control, persistent PTYs, and rollback-safe file editing on Linux, Windows, or macOS.'
license: MIT
---

# Computer Use Mini (`mini-mcpd`)

Use this skill when configuring or operating [computer-use-mini](https://github.com/joenayer/computer-use-mini) (`mini-mcpd`), a single-binary Rust MCP server that gives GitHub Copilot local browser, desktop, terminal, and file tools without launching logged-out headless browsers or stealing desktop focus.

> **Trust boundary & permissions:** Connecting Copilot to `mini-mcpd` grants access to your local machine, including signed-in browser cookies, desktop input, persistent shells, and local file writes. Start with `RO` or `Scoped` tool permissions in the localhost Control Center (`http://127.0.0.1:8787/ui`), review `audit.jsonl` periodically, and require explicit user confirmation before sensitive browser, desktop, shell, or file actions.

## When to Use

- The user wants GitHub Copilot (VS Code or Copilot CLI) to inspect or automate pages inside their already signed-in Chrome session without hitting 2FA or login walls.
- The user wants a single local MCP server combining browser control, desktop accessibility inspection, persistent PTY sessions, and atomic file editing with rollback support.
- The user wants to run multiple AI clients against one workstation with per-agent permission matrices (`Off`, `RO`, `Scoped`, `Full`) and audit logging.

## Quick Setup for VS Code & GitHub Copilot

1. Install the `mini-mcpd` binary:

```bash
# macOS / Linux (Homebrew)
brew install joenayer/tap/computer-use-mini

# Rust / Cargo
cargo binstall computer-use-mini
# or: cargo install computer-use-mini
```

2. Generate and write the VS Code MCP configuration automatically:

```bash
mini-mcpd --mcp-config --client vscode --write
```

3. Start the server (with optional TUI or localhost control panel):

```bash
mini-mcpd --tui
# or headless with localhost UI at http://127.0.0.1:8787/ui
mini-mcpd
```

4. Optional (signed-in browser workflow): installing this skill only adds `SKILL.md`, so clone the upstream repository to obtain the companion MV3 extension and load it into Chrome:

```bash
git clone https://github.com/joenayer/computer-use-mini.git
```

   Then open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, and select the cloned `computer-use-mini/extension/` directory. This lets Copilot operate inside an isolated, color-coded Chrome Tab Group (`Agent`) using your existing cookies and logins.

## Core Tool Groups & Safe Usage Patterns

### 1. Signed-In Browser Automation (`browser_*`)
- Start with `browser_tabs` to list or open a tab inside the agent tab group.
- Prefer `browser_snapshot` (semantic ARIA + DOM refs like `[12]` or `[f1:4]`) over raw screenshots for clicking and filling forms.
- Use `browser_snapshot(since="latest")` for compact incremental diffs after each action.
- Use `browser_inspect` for page text, console/network errors, or PDF extraction without scrolling manually.
- If a clean, logged-out session is needed instead of the signed-in profile, request `profile="agent"`.

### 2. Persistent Terminals & Shell (`pty_*`, `shell_exec`)
- Use `shell_exec` for short, one-off commands with explicit `cwd` and `timeout_ms`.
- Use `pty_start` + `pty_io` for long-running dev servers, REPLs, SSH sessions, or interactive CLIs, and clean them up with `pty_manage`.
- Never pass `confirm_destructive=true` without explicit user approval.

### 3. Rollback-Safe File Operations (`fs_*`)
- Use `fs_search` (ripgrep-backed) and `fs_read` (with `offset`/`limit` or `mode="outline"`) before editing.
- Use `fs_edit` for atomic surgical search/replace; every edit returns a unified diff and a `rollback_id` that can undo the change if verification fails.

### 4. Background Desktop Control (`desktop_*`)
- Start with `desktop_observe` to inspect windows and accessibility trees before sending clicks or keystrokes via `desktop_act`.
- Background desktop actions avoid stealing window focus during automated runs.

## Verification Checklist

Before telling the user setup is complete:
- Confirm `mini-mcpd --version` exits 0.
- Confirm the VS Code MCP config file contains the `computer-use-mini` server entry.
- Confirm `about_this_machine` or `system_info` returns a valid response from the running server.
