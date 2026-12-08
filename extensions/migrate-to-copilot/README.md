# Migrate to Copilot

A GitHub Copilot Canvas extension for browsing, filtering, previewing, migrating, and opening local coding-agent sessions from **Codex**, **Claude Code**, **Cursor**, **Gemini CLI**, **Google Antigravity**, **AWS Kiro CLI**, **CodeBuddy / WorkBuddy**, **OpenCode**, **Cline**, **Roo Code**, and **Copilot CLI / ACP / VS Code / SDK** inside GitHub Copilot.

![Migrate to Copilot preview](assets/preview.png)

## Features

- **Unified multi-provider discovery**: Modular per-provider adapters under `lib/providers/` automatically scan local sessions from **Codex**, **Claude Code**, **Cursor** (SQLite read-only), **Gemini CLI**, **Google Antigravity**, **AWS Kiro CLI** (SQLite read-only), **CodeBuddy / WorkBuddy**, **OpenCode** (SQLite + legacy JSON), **Cline**, **Roo Code**, and **Copilot CLI / ACP / VS Code / SDK**, skipping subagent rollouts and deduplicating rolled-over segments.
- **Workspace & Git worktree grouping**: Resolves Git worktrees back to their canonical main repository so all worktrees of a project group and filter cleanly under one workspace (organized into **Projects**, **Other Folders**, and **Temporary & Chats**).
- **Direct Open vs. External Import**:
  - **Copilot CLI / ACP / VS Code / SDK**: Click **Open in App** to open directly in GitHub Copilot App via `ghapp://sessions/<id>` — lossless and zero duplication.
  - **External agents (Codex, Claude Code, Cursor, Gemini CLI, Antigravity, Kiro, CodeBuddy, OpenCode, Cline, Roo Code)**: Click **Import** to convert conversation history (user/assistant messages, paired tool invocations/results, optional inline images) into a brand-new Copilot session via `session.rpc.history.importConversation`, then click **Open in App** (promoted as the rightmost primary button after import).
- **Opt-in multi-select & bulk operations**: Enable **Multi-select mode** from the **View** menu to show row/group checkboxes and click-to-select (with Shift+Click range select) for bulk **Import**, **Copy IDs**, **Copy Paths**, or **Delete** with live progress indicators.
- **Conversation preview & management**: Inspect turns before importing, track compact `✓ Imported` status inline, and right-click any session to **Open in Copilot App**, **Copy Session ID**, **Copy File Path**, **Open in File Explorer**, or **Delete Session** (SQLite-backed stores are read-only and never deleted).
- **Fast lazy loading**: Stat-only reverse-chronological index with paginated hydration and non-blocking background per-provider and workspace counts.

## Requirements

- GitHub Copilot App or Copilot CLI with Canvas and `session.history.importConversation` support
- Zero external npm dependencies (runs on the bundled Node.js runtime in the Copilot extension host, using built-in `node:sqlite` for read-only SQLite providers)

## Usage

Open the Canvas in GitHub Copilot App or Copilot CLI:

```text
open_canvas migrate-to-copilot
```

- Use the **search bar**, **Workspace** dropdown, and **Provider** shortcut pills independently or together (extra providers appear automatically when local sessions are detected).
- Click **View** to switch grouping (`Date` [default: Today / This Week / This Month / Older], `Workspace / Folder`, `Provider`, `None (Flat)`), toggle **Hide Copilot App** / **Hide Imported**, or enter **Multi-select mode**.
- Click **Preview** on any row to inspect the conversation in the right-hand drawer.
- When **Multi-select mode** is enabled from **View**, click rows or group checkboxes to bulk **Import**, **Copy IDs**, **Copy Paths**, or **Delete**, then click **Done** to exit.

## Running Tests

```bash
npm test
```

## License

MIT
