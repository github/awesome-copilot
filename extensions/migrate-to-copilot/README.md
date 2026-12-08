# Migrate to Copilot

A GitHub Copilot Canvas extension for browsing, filtering, previewing, migrating, and opening local coding-agent sessions from **Codex**, **Claude Code**, **Copilot CLI**, **Copilot ACP**, **VS Code Copilot**, and **Copilot SDK** inside GitHub Copilot.

![Migrate to Copilot preview](assets/preview.png)

## Features

- **Unified multi-provider discovery**: Automatically scans `~/.codex/sessions/`, `~/.claude/projects/`, and `~/.copilot/session-state/`, skipping subagent rollouts and deduplicating rolled-over segments.
- **Workspace & Git worktree grouping**: Resolves Git worktrees back to their canonical main repository so all worktrees of a project group and filter cleanly under one workspace (organized into **Projects**, **Other Folders**, and **Temporary & Chats**).
- **Direct Open vs. External Import**:
  - **Copilot CLI / ACP / VS Code / SDK**: Click **Open in App** to open directly in GitHub Copilot App via `ghapp://sessions/<id>` — lossless and zero duplication.
  - **Codex / Claude Code**: Click **Import** to convert conversation history (user/assistant messages, paired tool invocations/results, optional inline images) into a brand-new Copilot session via `session.rpc.history.importConversation`, then click **Open in Copilot App**.
- **Multi-select & bulk operations**: Click rows (with Shift+Click range select) or tri-state group checkboxes to bulk **Import**, **Copy IDs**, **Copy Paths**, or **Delete** with live progress indicators.
- **Conversation preview & management**: Inspect turns before importing, track `✓ Imported` status persistently, and right-click any session to **Open in Copilot App**, **Copy Session ID**, **Copy File Path**, **Open in File Explorer**, or **Delete Session**.
- **Fast lazy loading**: Stat-only reverse-chronological index with paginated hydration and non-blocking background per-provider and workspace counts.

## Requirements

- GitHub Copilot App or Copilot CLI with Canvas and `session.history.importConversation` support
- Zero external npm dependencies (runs on the bundled Node.js runtime in the Copilot extension host)

## Usage

Open the Canvas in GitHub Copilot App or Copilot CLI:

```text
open_canvas migrate-to-copilot
```

- Use the **search bar**, **Workspace** dropdown, and **Provider** shortcut pills independently or together.
- Click **View** to switch grouping (`Date` [default: Today / This Week / This Month / Older], `Workspace / Folder`, `Provider`, `None (Flat)`) or toggle **Hide Copilot App** / **Hide Imported**.
- Click **Preview** on any row to inspect the conversation in the right-hand drawer.
- Click rows or group checkboxes to multi-select and bulk **Import**, **Copy IDs**, **Copy Paths**, or **Delete**.

## Running Tests

```bash
npm test
```

## License

MIT
