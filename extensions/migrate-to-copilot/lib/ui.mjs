export function renderUiHtml(apiToken = "") {
    return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Migrate to Copilot</title>
<style>
  :root {
    --bg: #0d1117;
    --bg-subtle: #161b22;
    --bg-elevated: #1c2128;
    --bg-hover: #21262d;
    --border: #30363d;
    --border-muted: #21262d;
    --fg: #e6edf3;
    --fg-muted: #8b949e;
    --fg-subtle: #6e7681;
    --accent: #2f81f7;
    --accent-hover: #58a6ff;
    --accent-bg: rgba(47, 129, 247, 0.14);
    --green: #3fb950;
    --green-bg: rgba(63, 185, 80, 0.14);
    --amber: #d29922;
    --amber-bg: rgba(210, 153, 34, 0.14);
    --red: #f85149;
    --red-bg: rgba(248, 81, 73, 0.14);
    --purple: #a371f7;
    --purple-bg: rgba(163, 113, 247, 0.14);
    --teal: #2dd4bf;
    --teal-bg: rgba(45, 212, 191, 0.14);
    --orange: #f0883e;
    --orange-bg: rgba(240, 136, 62, 0.14);
    --shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
    --radius: 8px;
    --mono: ui-monospace, SFMono-Regular, SF Mono, Menlo, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif;
  }
  @media (prefers-color-scheme: light) {
    :root {
      --bg: #ffffff;
      --bg-subtle: #f6f8fa;
      --bg-elevated: #ffffff;
      --bg-hover: #f3f4f6;
      --border: #d0d7de;
      --border-muted: #e5e7eb;
      --fg: #1f2328;
      --fg-muted: #656d76;
      --fg-subtle: #8c959f;
      --accent: #0969da;
      --accent-hover: #0550ae;
      --accent-bg: rgba(9, 105, 218, 0.1);
      --green: #1a7f37;
      --green-bg: rgba(26, 127, 55, 0.1);
      --amber: #9a6700;
      --amber-bg: rgba(154, 103, 0, 0.1);
      --red: #cf222e;
      --red-bg: rgba(207, 34, 46, 0.1);
      --purple: #8250df;
      --purple-bg: rgba(130, 80, 223, 0.1);
      --teal: #0f766e;
      --teal-bg: rgba(15, 118, 110, 0.1);
      --orange: #bc4c00;
      --orange-bg: rgba(188, 76, 0, 0.1);
      --shadow: 0 8px 24px rgba(31, 35, 40, 0.15);
    }
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; height: 100%; background: var(--bg); color: var(--fg); font-family: var(--sans); font-size: 13px; line-height: 1.45; }
  button, input, select { font-family: inherit; font-size: inherit; color: inherit; }

  .app { display: flex; flex-direction: column; height: 100vh; overflow: hidden; border: 1px solid var(--border); }

  /* Header */
  .header {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    padding: 12px 16px; border-bottom: 1px solid var(--border); background: var(--bg-subtle);
    flex-shrink: 0;
  }
  .header-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
  .header-logo {
    width: 28px; height: 28px; border-radius: 7px; background: var(--accent-bg); color: var(--accent);
    display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }
  .header-title { font-size: 15px; font-weight: 600; margin: 0; }
  .header-sub { font-size: 11.5px; color: var(--fg-muted); }
  .header-right { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }

  .target-pill {
    display: inline-flex; align-items: center; gap: 6px; padding: 4px 9px;
    border-radius: 999px; border: 1px solid var(--border); background: var(--bg);
    font-size: 11.5px; color: var(--fg-muted);
  }
  .target-pill code { font-family: var(--mono); color: var(--fg); font-size: 11px; }

  .btn {
    display: inline-flex; align-items: center; gap: 5px; padding: 5px 10px;
    border-radius: 6px; border: 1px solid var(--border); background: var(--bg-elevated);
    color: var(--fg); cursor: pointer; font-weight: 500; font-size: 12px; white-space: nowrap;
    transition: background 0.12s, border-color 0.12s;
  }
  .btn:hover:not(:disabled) { background: var(--bg-hover); border-color: var(--fg-subtle); }
  .btn:disabled { opacity: 0.5; cursor: not-allowed; }
  .btn-primary {
    background: var(--accent); border-color: var(--accent); color: #ffffff;
  }
  .btn-primary:hover:not(:disabled) { background: var(--accent-hover); border-color: var(--accent-hover); }
  .btn-sm { padding: 3px 8px; font-size: 11.5px; }
  .btn-icon { padding: 3px 6px; background: transparent; border-color: transparent; color: var(--fg-muted); }
  .btn-icon:hover:not(:disabled) { background: var(--bg-hover); color: var(--fg); border-color: var(--border); }

  /* Toolbar */
  .toolbar {
    display: flex; flex-direction: column; gap: 8px; padding: 10px 16px;
    border-bottom: 1px solid var(--border); background: var(--bg); flex-shrink: 0;
  }
  .toolbar-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .search-box {
    flex: 1; min-width: 220px; position: relative; display: flex; align-items: center;
  }
  .search-box svg { position: absolute; left: 9px; color: var(--fg-muted); pointer-events: none; }
  .search-input {
    width: 100%; padding: 6px 10px 6px 30px; border-radius: 6px;
    border: 1px solid var(--border); background: var(--bg-subtle); color: var(--fg);
    outline: none; font-size: 12.5px;
  }
  .search-input:focus { border-color: var(--accent); background: var(--bg); }
  .select-wrap { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--fg-muted); }
  .select {
    padding: 5px 8px; border-radius: 6px; border: 1px solid var(--border);
    background: var(--bg-subtle); color: var(--fg); outline: none; font-size: 12px;
  }
  .checkbox-label {
    display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--fg-muted);
    cursor: pointer; user-select: none; padding: 3px 6px; border-radius: 6px;
  }
  .checkbox-label:hover { background: var(--bg-hover); color: var(--fg); }

  /* Source filter pills */
  .pills { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .pill {
    display: inline-flex; align-items: center; gap: 5px; padding: 4px 9px;
    border-radius: 999px; border: 1px solid var(--border); background: var(--bg-subtle);
    color: var(--fg-muted); cursor: pointer; font-size: 11.5px; font-weight: 500;
    transition: all 0.12s;
  }
  .pill:hover { background: var(--bg-hover); color: var(--fg); }
  .pill.active { background: var(--accent-bg); border-color: var(--accent); color: var(--accent); }
  .pill-count {
    font-family: var(--mono); font-size: 10.5px; padding: 0 5px; border-radius: 999px;
    background: var(--bg); color: var(--fg-muted);
  }
  .pill.active .pill-count { background: var(--accent); color: #fff; }

  /* Main layout */
  .main { display: flex; flex: 1; min-height: 0; overflow: hidden; }
  .list-pane { flex: 1; overflow-y: auto; padding: 12px 16px 32px; }
  .detail-pane {
    width: 440px; max-width: 48vw; border-left: 1px solid var(--border); background: var(--bg-subtle);
    display: none; flex-direction: column; min-height: 0;
  }
  .detail-pane.open { display: flex; }

  /* Groups */
  .group { margin-bottom: 14px; border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; background: var(--bg); }
  .group-header {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 8px 12px; background: var(--bg-subtle); border-bottom: 1px solid var(--border-muted);
    cursor: pointer; user-select: none;
  }
  .group-header:hover { background: var(--bg-hover); }
  .group-title { display: flex; align-items: center; gap: 7px; font-weight: 600; font-size: 12.5px; min-width: 0; }
  .group-title span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .group-badge {
    font-family: var(--mono); font-size: 11px; padding: 1px 6px; border-radius: 999px;
    background: var(--bg); border: 1px solid var(--border); color: var(--fg-muted);
  }
  .group.collapsed .group-body { display: none; }
  .group.collapsed .group-header { border-bottom: none; }
  .chev { transition: transform 0.15s; color: var(--fg-muted); flex-shrink: 0; }
  .group.collapsed .chev { transform: rotate(-90deg); }

  /* Session Row */
  .row {
    display: flex; align-items: flex-start; gap: 10px; padding: 10px 12px;
    border-bottom: 1px solid var(--border-muted); cursor: default;
    transition: background 0.1s, opacity 0.12s;
  }
  .app.multi-select-mode .row { cursor: pointer; }
  .row-check, .group-check { display: none; }
  .app.multi-select-mode .row-check, .app.multi-select-mode .group-check { display: inline-block; }
  .row:last-child { border-bottom: none; }
  .row:hover { background: var(--bg-hover); }
  .row.selected { background: var(--accent-bg); }
  .row.deleting { opacity: 0.45; pointer-events: none; }

  .app-icon {
    width: 28px; height: 28px; border-radius: 7px; display: flex; align-items: center; justify-content: center;
    flex-shrink: 0; margin-top: 1px;
  }
  .src-codex { background: var(--teal-bg); color: var(--teal); }
  .src-claude { background: var(--orange-bg); color: var(--orange); }
  .src-cursor { background: var(--purple-bg); color: var(--purple); }
  .src-gemini { background: var(--accent-bg); color: var(--accent); }
  .src-antigravity { background: var(--teal-bg); color: var(--teal); }
  .src-kiro { background: var(--purple-bg); color: var(--purple); }
  .src-codebuddy { background: var(--green-bg); color: var(--green); }
  .src-opencode { background: var(--amber-bg); color: var(--amber); }
  .src-cline { background: var(--teal-bg); color: var(--teal); }
  .src-roo-code { background: var(--orange-bg); color: var(--orange); }
  .src-copilot-cli { background: var(--accent-bg); color: var(--accent); }
  .src-copilot-acp { background: var(--purple-bg); color: var(--purple); }
  .src-copilot-vscode { background: var(--accent-bg); color: var(--accent); }
  .src-copilot-sdk { background: var(--amber-bg); color: var(--amber); }
  .src-copilot-app { background: var(--green-bg); color: var(--green); }

  .row-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
  .row-top { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-width: 0; }
  .row-title {
    flex: 1; min-width: 0; font-weight: 600; font-size: 13px; color: var(--fg);
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .tag {
    display: inline-flex; align-items: center; gap: 2px; padding: 0 5px; border-radius: 999px;
    font-size: 10px; font-weight: 600; line-height: 15px; white-space: nowrap; flex-shrink: 0;
  }
  .tag-imported { background: var(--green-bg); color: var(--green); border: 1px solid rgba(63,185,80,0.35); }
  .tag-current { background: var(--accent-bg); color: var(--accent); border: 1px solid rgba(47,129,247,0.35); }
  .tag-source { background: var(--bg-subtle); color: var(--fg-muted); border: 1px solid var(--border); font-weight: 500; }

  .row-meta {
    display: flex; align-items: center; gap: 8px;
    font-size: 11.5px; color: var(--fg-muted); min-width: 0; flex-wrap: nowrap;
  }
  .row-meta-items {
    display: flex; align-items: center; gap: 8px; flex: 1; min-width: 0;
    overflow: hidden; white-space: nowrap;
  }
  .meta-item { display: inline-flex; align-items: center; gap: 3px; max-width: 240px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex-shrink: 1; min-width: 0; }
  .meta-item-fixed { flex-shrink: 0; }

  .row-actions { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
  .row-check {
    width: 15px; height: 15px; margin: 7px 0 0; cursor: pointer; flex-shrink: 0; accent-color: var(--accent);
  }
  .row.checked { background: var(--accent-bg); }

  /* Bulk Action Bar */
  .bulk-bar {
    display: none; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    padding: 8px 16px; border-bottom: 1px solid var(--accent); background: var(--accent-bg);
    flex-shrink: 0;
  }
  .bulk-bar.open { display: flex; }
  .bulk-left { display: flex; align-items: center; gap: 10px; font-size: 12.5px; font-weight: 500; }
  .bulk-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

  /* Detail Drawer */
  .detail-header {
    padding: 12px 14px; border-bottom: 1px solid var(--border);
    display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; background: var(--bg);
  }
  .detail-title { font-size: 14px; font-weight: 600; margin: 0 0 4px; word-break: break-word; }
  .import-banner {
    margin: 10px 14px 0; padding: 10px 12px; border-radius: var(--radius);
    border: 1px solid var(--accent); background: var(--accent-bg);
    display: flex; flex-direction: column; gap: 8px;
  }
  .import-banner-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .import-options { display: flex; flex-wrap: wrap; gap: 10px; font-size: 11.5px; color: var(--fg); }
  .detail-meta {
    padding: 10px 14px; border-bottom: 1px solid var(--border);
    display: grid; grid-template-columns: auto 1fr; gap: 4px 10px; font-size: 11.5px;
  }
  .detail-meta dt { color: var(--fg-muted); }
  .detail-meta dd { margin: 0; font-family: var(--mono); word-break: break-all; color: var(--fg); }
  .preview-body { flex: 1; overflow-y: auto; padding: 12px 14px; display: flex; flex-direction: column; gap: 8px; }
  .msg {
    padding: 8px 10px; border-radius: 7px; border: 1px solid var(--border);
    background: var(--bg); font-size: 12px; white-space: pre-wrap; word-break: break-word;
  }
  .msg-user { border-left: 3px solid var(--accent); }
  .msg-assistant { border-left: 3px solid var(--green); }
  .msg-tool { border-left: 3px solid var(--purple); background: var(--bg-subtle); font-family: var(--mono); font-size: 11px; }
  .msg-role { font-size: 10.5px; font-weight: 600; text-transform: uppercase; color: var(--fg-muted); margin-bottom: 4px; }

  /* Context Menu */
  .ctx-menu {
    position: fixed; z-index: 9999; min-width: 210px; background: var(--bg-elevated);
    border: 1px solid var(--border); border-radius: 8px; box-shadow: var(--shadow);
    padding: 4px; display: none;
  }
  .ctx-menu.open { display: block; }
  .ctx-item {
    width: 100%; text-align: left; padding: 6px 10px; border: none; background: transparent;
    border-radius: 5px; cursor: pointer; display: flex; align-items: center; gap: 8px;
    font-size: 12px; color: var(--fg);
  }
  .ctx-item:hover { background: var(--accent); color: #fff; }
  .ctx-item.danger { color: var(--red); }
  .ctx-item.danger:hover { background: var(--red); color: #fff; }
  .ctx-sep { height: 1px; background: var(--border-muted); margin: 4px 0; }

  /* Filter Popover Menu */
  .filter-menu-wrap { position: relative; }
  .filter-popover {
    position: absolute; top: calc(100% + 6px); right: 0; z-index: 9000; width: 250px;
    background: var(--bg-elevated); border: 1px solid var(--border); border-radius: 8px;
    box-shadow: var(--shadow); padding: 10px 12px; display: none; flex-direction: column; gap: 10px;
  }
  .filter-popover.open { display: flex; }
  .filter-section { display: flex; flex-direction: column; gap: 5px; }
  .filter-label { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.03em; color: var(--fg-muted); }
  .btn-danger { background: var(--red); border-color: var(--red); color: #fff; }
  .btn-danger:hover:not(:disabled) { opacity: 0.9; background: var(--red); border-color: var(--red); }

  /* Toast */
  .toast-wrap { position: fixed; bottom: 16px; right: 16px; z-index: 9999; display: flex; flex-direction: column; gap: 8px; max-width: 380px; }
  .toast {
    padding: 10px 14px; border-radius: 8px; border: 1px solid var(--border);
    background: var(--bg-elevated); box-shadow: var(--shadow); font-size: 12.5px;
    display: flex; align-items: flex-start; gap: 8px;
  }
  .toast.ok { border-color: var(--green); }
  .toast.err { border-color: var(--red); }

  .empty { text-align: center; padding: 48px 20px; color: var(--fg-muted); }
  .spinner { display: inline-block; width: 12px; height: 12px; border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; animation: spin 0.7s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }

  /* Import Success Modal */
  .modal-backdrop {
    position: fixed; inset: 0; z-index: 10000; background: rgba(0, 0, 0, 0.55);
    display: none; align-items: center; justify-content: center; padding: 16px;
  }
  .modal-backdrop.open { display: flex; }
  .modal {
    width: 440px; max-width: 100%; background: var(--bg-elevated);
    border: 1px solid var(--border); border-radius: 10px; box-shadow: var(--shadow);
    padding: 18px 20px; display: flex; flex-direction: column; gap: 12px;
  }
  .modal h3 { margin: 0; font-size: 15px; display: flex; align-items: center; gap: 8px; }
  .modal-meta { font-size: 12px; color: var(--fg-muted); background: var(--bg-subtle); border: 1px solid var(--border-muted); border-radius: 6px; padding: 8px 10px; font-family: var(--mono); word-break: break-all; }
  .modal-actions { display: flex; align-items: center; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }
</style>
</head>
<body>
<div class="app">
  <section class="toolbar">
    <div class="toolbar-row">
      <div class="search-box">
        <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor"><path d="M10.68 11.74a6 6 0 0 1-7.922-8.982 6 6 0 0 1 8.982 7.922l3.04 3.04a.749.749 0 0 1-.326 1.275.749.749 0 0 1-.734-.215ZM11.5 7a4.499 4.499 0 1 0-8.997 0A4.499 4.499 0 0 0 11.5 7Z"/></svg>
        <input id="searchInput" class="search-input" type="search" placeholder="Search sessions by title, folder, repo, branch, or model..." />
      </div>
      <label class="select-wrap" title="Filter by workspace">
        <select id="workspaceFilter" class="select" style="max-width:220px">
          <option value="">All Workspaces</option>
        </select>
      </label>
      <div class="filter-menu-wrap" id="filterMenuWrap">
        <button class="btn" id="filterMenuBtn" title="Grouping and visibility options">
          <svg width="13" height="13" viewBox="0 0 16 16" fill="currentColor"><path d="M.75 3h14.5a.75.75 0 0 1 0 1.5H.75a.75.75 0 0 1 0-1.5ZM3 7.75A.75.75 0 0 1 3.75 7h8.5a.75.75 0 0 1 0 1.5h-8.5A.75.75 0 0 1 3 7.75Zm3 4a.75.75 0 0 1 .75-.75h2.5a.75.75 0 0 1 0 1.5h-2.5a.75.75 0 0 1-.75-.75Z"/></svg>
          <span>View</span>
        </button>
        <div class="filter-popover" id="filterPopover">
          <div class="filter-section">
            <span class="filter-label">Group by</span>
            <select id="groupBy" class="select" style="width:100%">
              <option value="date" selected>Date</option>
              <option value="project">Workspace / Folder</option>
              <option value="source">Provider</option>
              <option value="none">None (Flat)</option>
            </select>
          </div>
          <div class="ctx-sep" style="margin:0"></div>
          <div class="filter-section">
            <span class="filter-label">Visibility</span>
            <label class="checkbox-label" style="padding:2px 0" title="Hide sessions already created in GitHub Copilot App">
              <input type="checkbox" id="hideCopilotApp" checked />
              <span>Hide Copilot App</span>
            </label>
            <label class="checkbox-label" style="padding:2px 0">
              <input type="checkbox" id="hideImported" />
              <span>Hide Imported</span>
            </label>
          </div>
          <div class="ctx-sep" style="margin:0"></div>
          <div class="filter-section">
            <span class="filter-label">Selection</span>
            <label class="checkbox-label" style="padding:2px 0" title="Show checkboxes and click rows to select multiple sessions">
              <input type="checkbox" id="optMultiSelect" />
              <span>Multi-select mode</span>
            </label>
          </div>
        </div>
      </div>
      <button class="btn" id="refreshBtn" title="Refresh local sessions">
        <svg width="13" height="13" viewBox="0 0 16 16" fill="currentColor"><path d="M1.705 8.005a.75.75 0 0 1 .834.656 5.5 5.5 0 0 0 9.592 2.97l-1.204-1.204a.25.25 0 0 1 .177-.427h3.646a.25.25 0 0 1 .25.25v3.646a.25.25 0 0 1-.427.177l-1.38-1.38A7.002 7.002 0 0 1 1.05 8.84a.75.75 0 0 1 .656-.834ZM8 2.5a5.487 5.487 0 0 0-4.131 1.869l1.204 1.204A.25.25 0 0 1 4.896 6H1.25A.25.25 0 0 1 1 5.75V2.104a.25.25 0 0 1 .427-.177l1.38 1.38A7.002 7.002 0 0 1 14.95 7.16a.75.75 0 0 1-1.49.178A5.5 5.5 0 0 0 8 2.5Z"/></svg>
      </button>
    </div>
    <div class="pills" id="sourcePills"></div>
  </section>

  <section class="bulk-bar" id="bulkBar">
    <div class="bulk-left">
      <label class="checkbox-label" style="padding:0;color:var(--fg)">
        <input type="checkbox" id="bulkSelectAll" />
        <span id="bulkCount">0 selected</span>
      </label>
      <button class="btn-icon" id="bulkClearBtn" style="font-size:11.5px">Clear</button>
      <button class="btn-icon" id="bulkExitBtn" style="font-size:11.5px">Done</button>
    </div>
    <div class="bulk-actions">
      <button class="btn btn-primary btn-sm" id="bulkImportBtn">Import</button>
      <button class="btn btn-sm" id="bulkCopyIdsBtn">Copy IDs</button>
      <button class="btn btn-sm" id="bulkCopyPathsBtn">Copy Paths</button>
      <button class="btn btn-danger btn-sm" id="bulkDeleteBtn">Delete</button>
    </div>
  </section>

  <main class="main">
    <div class="list-pane" id="listPane">
      <div class="empty">Scanning local sessions...</div>
    </div>
    <aside class="detail-pane" id="detailPane">
      <div class="detail-header">
        <div style="min-width:0">
          <h2 class="detail-title" id="detailTitle">Session Preview</h2>
          <div style="display:flex;gap:6px;flex-wrap:wrap" id="detailBadges"></div>
        </div>
        <button class="btn-icon" id="closeDetailBtn" title="Close preview">✕</button>
      </div>
      <div class="import-banner">
        <div class="import-banner-top">
          <strong style="font-size:12.5px">Import into a new Copilot session</strong>
          <button class="btn btn-primary btn-sm" id="detailImportBtn">Import to New Session</button>
        </div>
        <div class="import-options">
          <label class="checkbox-label" style="padding:0"><input type="checkbox" id="optTools" checked /> Include tool calls</label>
          <label class="checkbox-label" style="padding:0"><input type="checkbox" id="optTruncate" checked /> Truncate long outputs</label>
          <label class="checkbox-label" style="padding:0"><input type="checkbox" id="optImages" /> Inline images</label>
        </div>
        <div id="detailImportedResult" style="display:none;font-size:11.5px;border-top:1px solid var(--border);padding-top:6px"></div>
      </div>
      <dl class="detail-meta" id="detailMeta"></dl>
      <div class="preview-body" id="previewBody"></div>
    </aside>
  </main>
</div>

<div class="ctx-menu" id="ctxMenu">
  <button class="ctx-item" data-act="open-app" id="ctxOpenApp" style="display:none">Open in Copilot App</button>
  <button class="ctx-item" data-act="import">Import into New Session</button>
  <button class="ctx-item" data-act="import-text">Import Text Only (New Session)</button>
  <button class="ctx-item" data-act="preview">Preview Conversation</button>
  <div class="ctx-sep"></div>
  <button class="ctx-item" data-act="copy-id">Copy Session ID</button>
  <button class="ctx-item" data-act="copy-path">Copy File Path</button>
  <button class="ctx-item" data-act="reveal-file">Open in File Explorer</button>
  <div class="ctx-sep"></div>
  <button class="ctx-item danger" data-act="delete" id="ctxDelete">Delete Session…</button>
</div>

<div class="modal-backdrop" id="deleteModal" role="dialog" aria-modal="true" aria-labelledby="deleteModalTitle" aria-hidden="true">
  <div class="modal">
    <h3 id="deleteModalTitle" style="color:var(--red)">Delete Session?</h3>
    <div id="deleteModalDesc" style="font-size:12.5px;color:var(--fg)"></div>
    <div id="deleteModalMeta" class="modal-meta"></div>
    <div class="modal-actions">
      <button class="btn" id="deleteModalCancelBtn" type="button">Cancel</button>
      <button class="btn btn-danger" id="deleteModalConfirmBtn" type="button">Delete Permanently</button>
    </div>
  </div>
</div>

<div class="toast-wrap" id="toastWrap"></div>

<div class="modal-backdrop" id="importModal" role="dialog" aria-modal="true" aria-labelledby="importModalTitle" aria-hidden="true">
  <div class="modal">
    <h3 id="importModalTitle"><span style="color:var(--green)">✓</span> Session Imported</h3>
    <div id="importModalDesc" style="font-size:12.5px;color:var(--fg)"></div>
    <div id="importModalMeta" class="modal-meta"></div>
    <div class="modal-actions">
      <button class="btn" id="importModalCopyBtn" type="button">Copy CLI Cmd</button>
      <button class="btn" id="importModalCloseBtn" type="button">Close</button>
      <button class="btn btn-primary" id="importModalOpenBtn" type="button">Open in Copilot App</button>
    </div>
  </div>
</div>

<script>
const SOURCE_META = {
  codex: { label: "Codex", cls: "src-codex", svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M22.2819 9.8211a5.9847 5.9847 0 0 0-.5157-4.9108 6.0462 6.0462 0 0 0-6.5098-2.9A6.0651 6.0651 0 0 0 4.9807 4.1818a5.9847 5.9847 0 0 0-3.9977 2.9 6.0462 6.0462 0 0 0 .7427 7.0966 5.98 5.98 0 0 0 .511 4.9107 6.051 6.051 0 0 0 6.5146 2.9001A5.9847 5.9847 0 0 0 13.2599 24a6.0557 6.0557 0 0 0 5.7718-4.2058 5.9894 5.9894 0 0 0 3.9977-2.9001 6.0557 6.0557 0 0 0-.7475-7.0729zm-9.022 12.6081a4.4755 4.4755 0 0 1-2.8764-1.0408l.1419-.0804 4.7783-2.7582a.7948.7948 0 0 0 .3927-.6813v-6.7369l2.02 1.1686a.071.071 0 0 1 .038.052v5.5826a4.504 4.504 0 0 1-4.4945 4.4944zm-9.6607-4.1254a4.4708 4.4708 0 0 1-.5346-3.0137l.142.0852 4.783 2.7582a.7712.7712 0 0 0 .7806 0l5.8428-3.3685v2.3324a.0804.0804 0 0 1-.0332.0615L9.74 19.9502a4.4992 4.4992 0 0 1-6.1408-1.6464zM2.3408 7.8956a4.485 4.485 0 0 1 2.3655-1.9728V11.6a.7664.7664 0 0 0 .3879.6765l5.8144 3.3543-2.0201 1.1685a.0757.0757 0 0 1-.071 0l-4.8303-2.7865A4.504 4.504 0 0 1 2.3408 7.872zm16.5963 3.8558L13.1038 8.364 15.1192 7.2a.0757.0757 0 0 1 .071 0l4.8303 2.7913a4.4944 4.4944 0 0 1-.6765 8.1042v-5.6772a.79.79 0 0 0-.407-.667zm2.0107-3.0231l-.142-.0852-4.7735-2.7818a.7759.7759 0 0 0-.7854 0L9.409 9.2297V6.8974a.0662.0662 0 0 1 .0284-.0615l4.8303-2.7866a4.4992 4.4992 0 0 1 6.6802 4.66zM8.3065 12.863l-2.02-1.1638a.0804.0804 0 0 1-.038-.0567V6.0742a4.4992 4.4992 0 0 1 7.3757-3.4537l-.142.0805L8.704 5.459a.7948.7948 0 0 0-.3927.6813zm1.0976-2.3654l2.602-1.4998 2.6069 1.4998v2.9994l-2.5974 1.4997-2.6067-1.4997z"/></svg>' },
  claude: { label: "Claude Code", cls: "src-claude", svg: '<svg width="15" height="15" viewBox="0 0 12 12" fill="currentColor"><path d="M2.3545 7.9775L4.7145 6.654L4.7545 6.539L4.7145 6.475H4.6L4.205 6.451L2.856 6.4145L1.6865 6.366L0.5535 6.305L0.268 6.2445L0 5.892L0.0275 5.716L0.2675 5.5555L0.6105 5.5855L1.3705 5.637L2.5095 5.716L3.3355 5.7645L4.56 5.892H4.7545L4.782 5.8135L4.715 5.7645L4.6635 5.716L3.4845 4.918L2.2085 4.074L1.5405 3.588L1.1785 3.3425L0.9965 3.1115L0.9175 2.6075L1.2455 2.2465L1.686 2.2765L1.7985 2.307L2.245 2.65L3.199 3.388L4.4445 4.3045L4.627 4.4565L4.6995 4.405L4.709 4.3685L4.627 4.2315L3.9495 3.0085L3.2265 1.7635L2.9045 1.2475L2.8195 0.938C2.78711 0.819128 2.76965 0.696687 2.7675 0.5735L3.1415 0.067L3.348 0L3.846 0.067L4.056 0.249L4.366 0.956L4.867 2.0705L5.6445 3.5855L5.8725 4.0345L5.994 4.4505L6.0395 4.578H6.1185V4.505L6.1825 3.652L6.301 2.6045L6.416 1.257L6.456 0.877L6.644 0.422L7.0175 0.176L7.3095 0.316L7.5495 0.6585L7.516 0.8805L7.373 1.806L7.0935 3.2575L6.9115 4.2285H7.0175L7.139 4.1075L7.6315 3.4545L8.4575 2.4225L8.8225 2.0125L9.2475 1.5605L9.521 1.345H10.0375L10.4175 1.9095L10.2475 2.4925L9.7155 3.166L9.275 3.737L8.643 4.587L8.248 5.267L8.2845 5.322L8.3785 5.312L9.8065 5.009L10.578 4.869L11.4985 4.7115L11.915 4.9055L11.9605 5.103L11.7965 5.5065L10.812 5.7495L9.6575 5.9805L7.938 6.387L7.917 6.402L7.9415 6.4325L8.716 6.5055L9.047 6.5235H9.858L11.368 6.636L11.763 6.897L12 7.216L11.9605 7.4585L11.353 7.7685L10.533 7.574L8.6185 7.119L7.9625 6.9545H7.8715V7.0095L8.418 7.5435L9.421 8.4485L10.6755 9.6135L10.739 9.9025L10.578 10.13L10.408 10.1055L9.3055 9.277L8.88 8.9035L7.917 8.0935H7.853V8.1785L8.075 8.503L9.2475 10.2635L9.3085 10.8035L9.2235 10.98L8.9195 11.0865L8.5855 11.0255L7.8985 10.063L7.191 8.9795L6.6195 8.008L6.5495 8.048L6.2125 11.675L6.0545 11.86L5.69 12L5.3865 11.7695L5.2255 11.396L5.3865 10.658L5.581 9.696L5.7385 8.931L5.8815 7.981L5.9665 7.665L5.9605 7.644L5.8905 7.653L5.1735 8.6365L4.0835 10.109L3.2205 11.0315L3.0135 11.1135L2.655 10.9285L2.6885 10.5975L2.889 10.303L4.083 8.785L4.803 7.844L5.268 7.301L5.265 7.222H5.2375L2.066 9.28L1.501 9.353L1.2575 9.125L1.288 8.752L1.4035 8.6305L2.3575 7.9745L2.3545 7.9775Z"/></svg>' },
  cursor: { label: "Cursor", cls: "src-cursor", extra: true, svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2L3 7v10l9 5 9-5V7l-9-5zm0 2.3L18.7 8 12 11.7 5.3 8 12 4.3zM5 9.7l6 3.3v6.6L5 16.3V9.7zm14 6.6l-6 3.3V13l6-3.3v6.6z"/></svg>' },
  gemini: { label: "Gemini CLI", cls: "src-gemini", extra: true, svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2c.6 5.2 4.8 9.4 10 10-5.2.6-9.4 4.8-10 10-.6-5.2-4.8-9.4-10-10 5.2-.6 9.4-4.8 10-10z"/></svg>' },
  antigravity: { label: "Antigravity", cls: "src-antigravity", extra: true, svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2L3 20h4.2l4.8-10.2L16.8 20H21L12 2zm0 11.5L9.4 19h5.2L12 13.5z"/></svg>' },
  kiro: { label: "Kiro", cls: "src-kiro", extra: true, svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2C7.6 2 4 5.6 4 10v9.5c0 .9 1 1.4 1.7.9L8.5 18l2.8 2.4c.4.3 1 .3 1.4 0L15.5 18l2.8 2.4c.7.5 1.7 0 1.7-.9V10c0-4.4-3.6-8-8-8zm-2.5 9a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3zm5 0a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3z"/></svg>' },
  codebuddy: { label: "CodeBuddy", cls: "src-codebuddy", extra: true, svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2a9 9 0 0 0-9 9v3a4 4 0 0 0 4 4h1v-7H6v-.2A6 6 0 0 1 18 10.8V11h-2v7h1a4 4 0 0 0 4-4v-3a9 9 0 0 0-9-9zm-2 10h4v2h-4v-2z"/></svg>' },
  opencode: { label: "OpenCode", cls: "src-opencode", extra: true, svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M4 4h16v16H4V4zm3 3v10h10V7H7zm3 3h4v4h-4v-4z"/></svg>' },
  cline: { label: "Cline", cls: "src-cline", extra: true, svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M12 3a9 9 0 1 0 7.7 13.6l-2.6-1.5A6 6 0 1 1 17.1 9l2.6-1.5A9 9 0 0 0 12 3z"/></svg>' },
  "roo-code": { label: "Roo Code", cls: "src-roo-code", extra: true, svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3zm0 3.2L7 9v6l5 2.8 5-2.8V9l-5-2.8z"/></svg>' },
  "copilot-cli": { label: "Copilot CLI", cls: "src-copilot-cli", svg: '<svg width="15" height="15" viewBox="0 0 16 16" fill="currentColor"><path d="M0 2.75C0 1.784.784 1 1.75 1h12.5c.966 0 1.75.784 1.75 1.75v10.5A1.75 1.75 0 0 1 14.25 15H1.75A1.75 1.75 0 0 1 0 13.25Zm1.75-.25a.25.25 0 0 0-.25.25v10.5c0 .138.112.25.25.25h12.5a.25.25 0 0 0 .25-.25V2.75a.25.25 0 0 0-.25-.25ZM7.25 8a.749.749 0 0 1-.22.53l-2.25 2.25a.749.749 0 0 1-1.275-.326.749.749 0 0 1 .215-.734L5.44 8 3.72 6.28a.749.749 0 0 1 .326-1.275.749.749 0 0 1 .734.215l2.25 2.25c.141.14.22.331.22.53Zm1.5 1.5h3a.75.75 0 0 1 0 1.5h-3a.75.75 0 0 1 0-1.5Z"/></svg>' },
  "copilot-acp": { label: "Copilot ACP", cls: "src-copilot-acp", svg: '<svg width="18" height="12" viewBox="0 0 160 61" fill="currentColor"><path d="M130.75 0c5.428 0 10.297 2.81 13.011 7.512l14.214 24.618-.013-.006c2.599 4.504 2.707 9.933.28 14.514-2.618 4.944-7.862 8.014-13.679 8.014h-31.811c-.452 0-.873-.242-1.103-.636a1.268 1.268 0 0 1 0-1.275l3.919-6.78c.223-.394.65-.636 1.102-.636h28.288a5.622 5.622 0 0 0 4.925-2.848 5.615 5.615 0 0 0 0-5.69L135.669 12.17a5.621 5.621 0 0 0-4.925-2.848 5.621 5.621 0 0 0-4.925 2.848l-14.214 24.618a6.269 6.269 0 0 0-.319.644c-.019.05-.044.096-.069.14l-9.493 16.445-.823 1.312-2.529 4.39a1.27 1.27 0 0 1-1.103.636h-7.83c-.452 0-.873-.241-1.102-.636-.23-.395-.23-.88 0-1.275l2.188-3.79H66.803c-3.32 0-6.454-1.122-8.818-3.168a17.141 17.141 0 0 1-3.394-3.96 1.261 1.261 0 0 1-.091-.136L34.2 12.189a5.622 5.622 0 0 0-4.925-2.85 5.621 5.621 0 0 0-4.924 2.85L10.137 36.806a5.615 5.615 0 0 0 0 5.69 5.63 5.63 0 0 0 4.925 2.84h29.862a1.276 1.276 0 0 1 1.102 1.912l-3.912 6.778a1.27 1.27 0 0 1-1.102.638H14.495c-3.32 0-6.454-1.128-8.817-3.173-5.906-5.103-7.36-12.883-3.62-19.362L16.267 7.505C18.872 3 23.517.198 28.697.007 28.88 0 29.052 0 29.23 0c5.378 0 10.45 3.007 13.246 7.85l12.986 22.373L68.58 7.506C71.186 3 75.83.198 81.01.006 81.196 0 81.369 0 81.547 0c4.453 0 8.71 2.04 11.672 5.588.337.408.388.981.127 1.446l-3.765 6.6a1.268 1.268 0 0 1-2.205.007l-.847-1.465a5.623 5.623 0 0 0-4.926-2.849 5.622 5.622 0 0 0-4.924 2.849L62.464 36.794a5.614 5.614 0 0 0 0 5.69 5.628 5.628 0 0 0 4.925 2.841H95.91L117.76 7.486C120.474 2.804 125.335 0 130.75 0Z"/></svg>' },
  "copilot-vscode": { label: "VS Code Copilot", cls: "src-copilot-vscode", svg: '<svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><path d="M23.15 2.587L18.21.21a1.494 1.494 0 0 0-1.705.29l-9.46 8.63-4.12-3.128a.999.999 0 0 0-1.276.057L.327 7.261A1 1 0 0 0 .326 8.74L3.899 12 .326 15.26a1 1 0 0 0 .001 1.479L1.65 17.94a.999.999 0 0 0 1.276.057l4.12-3.128 9.46 8.63a1.492 1.492 0 0 0 1.704.29l4.942-2.377A1.5 1.5 0 0 0 24 20.06V3.939a1.5 1.5 0 0 0-.85-1.352zm-5.146 14.861L10.826 12l7.178-5.448v10.896z"/></svg>' },
  "copilot-sdk": { label: "Copilot SDK", cls: "src-copilot-sdk", svg: '<svg width="15" height="15" viewBox="0 0 16 16" fill="currentColor"><path d="m8.878.392 5.25 3.045c.54.314.872.89.872 1.514v6.098a1.75 1.75 0 0 1-.872 1.514l-5.25 3.045a1.75 1.75 0 0 1-1.756 0l-5.25-3.045A1.75 1.75 0 0 1 1 11.049V4.951c0-.624.332-1.201.872-1.514L7.122.392a1.75 1.75 0 0 1 1.756 0ZM7.875 1.69l-4.63 2.685L8 7.133l4.755-2.758-4.63-2.685a.248.248 0 0 0-.25 0ZM2.5 5.677v5.372c0 .09.047.171.125.216l4.625 2.683V8.432Zm6.25 8.271 4.625-2.683a.25.25 0 0 0 .125-.216V5.677L8.75 8.432Z"/></svg>' },
  "copilot-app": { label: "Copilot App", cls: "src-copilot-app", svg: '<svg width="16" height="16" viewBox="4 4 16 16" fill="currentColor"><path d="M10.25 13C10.6642 13 11 13.3358 11 13.75V15.25C11 15.6642 10.6642 16 10.25 16C9.83579 16 9.5 15.6642 9.5 15.25V13.75C9.5 13.3358 9.83579 13 10.25 13Z"/><path d="M14.5 13.75C14.5 13.3358 14.1642 13 13.75 13C13.3358 13 13 13.3358 13 13.75V15.25C13 15.6642 13.3358 16 13.75 16C14.1642 16 14.5 15.6642 14.5 15.25V13.75Z"/><path fill-rule="evenodd" clip-rule="evenodd" d="M11.8608 5.76951C11.9103 5.82253 11.9566 5.8773 12 5.93369C12.0434 5.8773 12.0897 5.82253 12.1392 5.76951C12.8212 5.03885 13.877 4.87061 15.0828 5.00459C16.3131 5.14128 17.2283 5.53235 17.8072 6.26517C18.3725 6.98069 18.5 7.87928 18.5 8.75C18.5 9.32203 18.447 9.89713 18.2459 10.4051L18.4135 11.2432L18.4798 11.2764C19.4115 11.7422 20 12.6944 20 13.7361L20 15C20 15.2396 19.9143 15.4383 19.844 15.5671C19.7691 15.7043 19.6751 15.8284 19.5851 15.9334C19.4049 16.1436 19.181 16.3463 18.9801 16.5137C18.7751 16.6845 18.5728 16.8361 18.4235 16.9439C18.1842 17.1168 17.9389 17.2761 17.6826 17.4235C17.3756 17.6001 16.9344 17.8331 16.3867 18.0654C15.2956 18.5283 13.756 19 12 19C10.244 19 8.70442 18.5283 7.61334 18.0654C7.06559 17.8331 6.62435 17.6001 6.31739 17.4235C6.06112 17.2761 5.8158 17.1168 5.57651 16.9439C5.42716 16.8361 5.2249 16.6845 5.01986 16.5137C4.819 16.3463 4.59511 16.1436 4.41493 15.9334C4.3249 15.8284 4.23085 15.7043 4.15603 15.5671C4.08575 15.4383 4 15.2396 4 15L4 13.7361C4 12.6944 4.58851 11.7422 5.52017 11.2764L5.5865 11.2432L5.75413 10.4051C5.55295 9.89712 5.5 9.32203 5.5 8.75C5.5 7.87928 5.62745 6.98069 6.19275 6.26517C6.77172 5.53235 7.68694 5.14128 8.91718 5.00459C10.123 4.87061 11.1788 5.03885 11.8608 5.76951ZM7.0231 11.7088L7 11.8243V16.0853C7.02086 16.0976 7.04268 16.1103 7.06543 16.1234C7.32878 16.2749 7.71567 16.4794 8.19916 16.6846C9.17058 17.0967 10.506 17.5 12 17.5C13.494 17.5 14.8294 17.0967 15.8008 16.6846C16.2843 16.4794 16.6712 16.2749 16.9346 16.1234C16.9573 16.1103 16.9791 16.0976 17 16.0853V11.8243L16.9769 11.7088C16.4867 11.9184 15.9022 12 15.25 12C14.1037 12 13.1905 11.6725 12.5403 11.0087C12.3213 10.7851 12.1435 10.5348 12 10.2659C11.8565 10.5348 11.6787 10.7851 11.4597 11.0087C10.8095 11.6725 9.89633 12 8.75 12C8.09776 12 7.51325 11.9184 7.0231 11.7088ZM10.7642 6.79299C10.5712 6.58615 10.127 6.37939 9.08282 6.49541C8.06306 6.60872 7.60328 6.89947 7.36975 7.19506C7.12255 7.50794 7 7.98435 7 8.75C7 9.54231 7.12905 9.92077 7.3082 10.1204C7.47045 10.3012 7.82768 10.5 8.75 10.5C9.60367 10.5 10.089 10.2644 10.3881 9.95907C10.7035 9.63711 10.9151 9.13277 11.0058 8.40697C11.1227 7.47136 10.9681 7.01139 10.7642 6.79299ZM13.2358 6.79299C13.4288 6.58615 13.873 6.37939 14.9172 6.49541C15.9369 6.60872 16.3967 6.89947 16.6303 7.19506C16.8775 7.50794 17 7.98435 17 8.75C17 9.54231 16.871 9.92077 16.6918 10.1204C16.5295 10.3012 16.1723 10.5 15.25 10.5C14.3963 10.5 13.911 10.2644 13.6119 9.95907C13.2965 9.63711 13.0849 9.13277 12.9942 8.40697C12.8773 7.47136 13.0319 7.01139 13.2358 6.79299Z"/></svg>' },
};

const API_TOKEN = ${JSON.stringify(apiToken)};
const SAFE_SESSION_ID_RE = /^[0-9a-zA-Z_-]{1,128}$/;

function isSafeSessionId(id) {
  return typeof id === "string" && SAFE_SESSION_ID_RE.test(id);
}

function apiFetch(url, opts = {}) {
  const headers = Object.assign({ "X-Migrate-To-Copilot-Token": API_TOKEN }, opts.headers || {});
  return fetch(url, Object.assign({}, opts, { headers }));
}

const state = {
  sessions: [],
  imported: {},
  sourceFilter: "all",
  workspaceFilter: "",
  workspaces: [],
  groupBy: "date",
  search: "",
  hideCopilotApp: true,
  hideImported: false,
  multiSelectMode: false,
  selectedKey: null,
  checkedKeys: new Set(),
  lastCheckedKey: null,
  collapsedGroups: new Set(),
  ctxSession: null,
  importingKeys: new Set(),
  deletingKeys: new Set(),
  bulkBusy: false,
  bulkProgressText: "",
  nextCursor: 0,
  snapshotId: 0,
  hasMore: false,
  loadError: null,
  sourceCounts: {
    codex: 0,
    claude: 0,
    "copilot-cli": 0,
    "copilot-acp": 0,
    "copilot-vscode": 0,
    "copilot-sdk": 0,
    "copilot-app": 0,
  },
  countsReady: false,
  countsError: null,
  countsPollFailures: 0,
  loading: false,
  loadingMore: false,
  requestSeq: 0,
  previewSeq: 0,
  suppressScrollUntil: 0,
};

const $ = (id) => document.getElementById(id);

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function formatBytes(n) {
  if (!n) return "0 B";
  const u = ["B", "KB", "MB", "GB"];
  let i = 0, v = n;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return (v >= 10 || i === 0 ? Math.round(v) : v.toFixed(1)) + " " + u[i];
}

function relTime(ms) {
  const diff = Math.max(0, Date.now() - ms);
  const m = Math.floor(diff / 60000);
  if (m < 1) return "just now";
  if (m < 60) return m + "m ago";
  const h = Math.floor(m / 60);
  if (h < 24) return h + "h ago";
  const d = Math.floor(h / 24);
  if (d < 30) return d + "d ago";
  return new Date(ms).toLocaleDateString();
}

const DATE_BUCKET_ORDER = { "Today": 0, "This Week": 1, "This Month": 2, "Older": 3 };

function dateBucket(ms) {
  const now = new Date();
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const day = 86400000;
  if (ms >= startToday) return "Today";
  if (ms >= startToday - 7 * day) return "This Week";
  if (ms >= startToday - 30 * day) return "This Month";
  return "Older";
}

function shortPath(p) {
  if (!p) return "";
  const parts = p.replace(/[\\\\/]+$/, "").split(/[\\\\/]/);
  return parts.length >= 2 ? parts.slice(-2).join("/") : p;
}

function toast(msg, kind = "ok", { copyValue = "" } = {}) {
  const el = document.createElement("div");
  el.className = "toast " + kind;
  el.style.justifyContent = "space-between";
  const text = document.createElement("span");
  text.style.flex = "1";
  text.style.wordBreak = "break-word";
  text.textContent = msg;
  el.appendChild(text);

  const actions = document.createElement("span");
  actions.style.display = "inline-flex";
  actions.style.gap = "4px";
  actions.style.flexShrink = "0";

  if (copyValue || kind === "err") {
    const copyBtn = document.createElement("button");
    copyBtn.className = "btn btn-sm";
    copyBtn.textContent = copyValue ? "Copy Cmd" : "Copy";
    copyBtn.onclick = () => navigator.clipboard?.writeText(copyValue || msg);
    actions.appendChild(copyBtn);
  }
  const closeBtn = document.createElement("button");
  closeBtn.className = "btn-icon";
  closeBtn.textContent = "✕";
  closeBtn.title = "Dismiss";
  closeBtn.onclick = () => el.remove();
  actions.appendChild(closeBtn);
  el.appendChild(actions);

  $("toastWrap").appendChild(el);
  // Errors stay on screen until dismissed; success toasts stay 8s.
  if (kind !== "err") {
    setTimeout(() => el.remove(), 8000);
  }
}

async function copyText(text, label = "Copied", { showValue = true } = {}) {
  const msg = showValue ? (label + ": " + text) : label;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      toast(msg);
      return;
    }
    throw new Error("Clipboard API unavailable");
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    } finally {
      ta.remove();
    }
    if (ok) toast(msg);
    else toast("Failed to copy to clipboard. Please copy manually.", "err");
  }
}

function visibleSessions() {
  if (!state.hideImported) return state.sessions;
  return state.sessions.filter((s) => !state.imported[s.key]);
}

function mergeImportedState(incoming) {
  if (!incoming || typeof incoming !== "object") return;
  const merged = Object.assign({}, state.imported);
  for (const [k, rec] of Object.entries(incoming)) {
    const prev = merged[k];
    if (!prev || String(rec?.importedAt || "") >= String(prev?.importedAt || "")) {
      merged[k] = rec;
    }
  }
  state.imported = merged;
}

let countsPollTimer = null;
let countsPollSeq = 0;

function scheduleCountsPoll() {
  if (state.countsReady || countsPollTimer || state.countsPollFailures >= 5) return;
  const delay = Math.min(600 * Math.pow(2, state.countsPollFailures), 8000);
  countsPollTimer = setTimeout(async () => {
    countsPollTimer = null;
    const pollSeq = ++countsPollSeq;
    const requestedSnapshotId = state.snapshotId;
    try {
      const qs = requestedSnapshotId ? ("?snapshotId=" + encodeURIComponent(String(requestedSnapshotId))) : "";
      const res = await apiFetch("/api/counts" + qs);
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      // Discard stale poll responses if a newer poll or catalog reload occurred while awaiting.
      if (pollSeq !== countsPollSeq || (requestedSnapshotId && state.snapshotId !== requestedSnapshotId)) return;
      state.countsPollFailures = 0;
      if (data.superseded) {
        if (!state.bulkBusy && !state.loading && !state.loadingMore && state.sessions.length <= PAGE_SIZE) {
          loadSessions({ force: false, append: false });
          return;
        }
        // If our snapshot was evicted from the server, do not mix the replacement snapshot's counts into this old list.
        if (data.evicted) {
          if (state.bulkBusy) state.needsReloadAfterBusy = true;
          return;
        }
      }
      if (data.counts) state.sourceCounts = data.counts;
      if (Array.isArray(data.workspaces)) { state.workspaces = data.workspaces; renderWorkspaceOptions(); }
      state.countsReady = Boolean(data.countsReady);
      state.countsError = data.countsError || null;
      if (state.countsError) toast("Background count scan error: " + state.countsError, "err");
      renderPills();
      if (!state.countsReady && !state.countsError) scheduleCountsPoll();
    } catch (err) {
      if (pollSeq !== countsPollSeq) return;
      state.countsPollFailures += 1;
      if (state.countsPollFailures >= 5) {
        state.countsError = err?.message || "Background count scan failed";
        toast("Background count scan failed: " + state.countsError, "err");
        renderPills();
      } else {
        scheduleCountsPoll();
      }
    }
  }, delay);
}

function renderWorkspaceOptions() {
  const sel = $("workspaceFilter");
  if (!sel) return;
  const cur = state.workspaceFilter;
  const groups = {
    project: { label: "Projects", items: [] },
    other: { label: "Other Folders", items: [] },
    temp: { label: "Temporary & Chats", items: [] },
  };
  for (const ws of state.workspaces) {
    (groups[ws.category] || groups.other).items.push(ws);
  }
  const parts = ['<option value="">All Workspaces (' + state.workspaces.length + ')</option>'];
  for (const g of Object.values(groups)) {
    if (!g.items.length) continue;
    parts.push('<optgroup label="' + esc(g.label) + ' (' + g.items.length + ')">');
    for (const ws of g.items) {
      const selected = ws.key === cur ? " selected" : "";
      const when = ws.latestMs ? " · " + relTime(ws.latestMs) : "";
      parts.push('<option value="' + esc(ws.key) + '"' + selected + ' title="' + esc(ws.path) + '">' + esc(ws.label) + ' (' + ws.count + ')' + esc(when) + '</option>');
    }
    parts.push('</optgroup>');
  }
  sel.innerHTML = parts.join("");
}

function renderPills() {
  const c = state.sourceCounts || {};
  const allKeys = Object.keys(SOURCE_META);
  const coreSources = allKeys.filter((k) => !SOURCE_META[k].extra && k !== "copilot-app");
  const extraSources = allKeys.filter((k) => SOURCE_META[k].extra && ((c[k] || 0) > 0 || state.sourceFilter === k));
  const visibleSources = state.hideCopilotApp
    ? [...coreSources, ...extraSources]
    : [...coreSources, ...extraSources, "copilot-app"];

  const totalVisible = visibleSources.reduce((sum, k) => sum + (c[k] || 0), 0);
  const order = ["all", ...visibleSources];

  const html = order
    .map((k) => {
      const meta = SOURCE_META[k];
      const label = k === "all" ? "All" : meta.label;
      const icon = meta ? meta.svg : "";
      const active = state.sourceFilter === k ? "active" : "";
      const isExact = state.countsReady;
      const rawCount = k === "all" ? totalVisible : (c[k] || 0);
      const countText = isExact ? String(rawCount) : (rawCount + "+");
      return '<button class="pill ' + active + '" data-src="' + k + '">' + icon + '<span>' + esc(label) + '</span>'
        + '<span class="pill-count">' + countText + '</span>'
        + '</button>';
    })
    .join("");
  $("sourcePills").innerHTML = html;
}

function groupSessions(list) {
  const map = new Map();
  for (const s of list) {
    let id, label, icon = "";
    if (state.groupBy === "source") {
      id = s.source;
      label = s.sourceLabel;
      icon = SOURCE_META[s.source]?.svg || "";
    } else if (state.groupBy === "project") {
      id = s.workspaceKey || (s.cwd || "").replace(/[\\\\/]+$/, "").toLowerCase() || s.repository || "(No workspace)";
      label = s.workspaceLabel || shortPath(s.cwd) || s.repository || "(No workspace)";
    } else if (state.groupBy === "date") {
      id = dateBucket(s.updatedAtMs);
      label = id;
    }
    if (!map.has(id)) map.set(id, { id, label, icon, items: [], latestMs: s.updatedAtMs });
    const g = map.get(id);
    g.items.push(s);
    if (s.updatedAtMs > g.latestMs) g.latestMs = s.updatedAtMs;
  }
  const groups = Array.from(map.values());
  if (state.groupBy === "date") {
    groups.sort((a, b) => (DATE_BUCKET_ORDER[a.id] ?? 99) - (DATE_BUCKET_ORDER[b.id] ?? 99));
  } else {
    groups.sort((a, b) => b.latestMs - a.latestMs);
  }
  return groups;
}

function isNativeCopilotSource(source) {
  return typeof source === "string" && source.startsWith("copilot-");
}

function renderRow(s) {
  const meta = SOURCE_META[s.source] || SOURCE_META["copilot-sdk"];
  const imp = state.imported[s.key];
  const isNative = isNativeCopilotSource(s.source);
  const isBusy = state.importingKeys.has(s.key);
  const isDeleting = state.deletingKeys.has(s.key);
  const selected = state.selectedKey === s.key ? "selected" : "";
  const checked = state.checkedKeys.has(s.key);

  const safeNativeId = isNative && isSafeSessionId(s.sessionId) ? s.sessionId : "";
  const safeImportedId = imp && isSafeSessionId(imp.targetSessionId) ? imp.targetSessionId : "";

  const actionsHtml = isNative
    ? '<button class="btn btn-sm" data-preview="' + esc(s.key) + '">Preview</button>'
      + (safeNativeId ? '<button class="btn btn-primary btn-sm" data-open-deeplink="ghapp://sessions/' + esc(safeNativeId) + '" title="Open native Copilot session directly in GitHub Copilot App">Open in App</button>' : '')
    : (safeImportedId
      ? '<button class="btn btn-sm" data-preview="' + esc(s.key) + '">Preview</button>'
        + '<button class="btn btn-sm" data-import="' + esc(s.key) + '"' + (isBusy ? ' disabled' : '') + '>'
          + (isBusy ? '<span class="spinner"></span> Importing' : 'Re-import')
        + '</button>'
        + '<button class="btn btn-primary btn-sm" data-open-deeplink="ghapp://sessions/' + esc(safeImportedId) + '" title="Open imported session in GitHub Copilot App">Open in App</button>'
      : '<button class="btn btn-sm" data-preview="' + esc(s.key) + '">Preview</button>'
        + '<button class="btn btn-primary btn-sm" data-import="' + esc(s.key) + '"' + (isBusy ? ' disabled' : '') + '>'
          + (isBusy ? '<span class="spinner"></span> Importing' : (imp ? 'Re-import' : 'Import'))
        + '</button>');

  return '<div class="row ' + selected + (checked ? ' checked' : '') + (isDeleting ? ' deleting' : '') + '" data-key="' + esc(s.key) + '">'
    + '<input type="checkbox" class="row-check" data-check-key="' + esc(s.key) + '"' + (checked ? ' checked' : '') + (isBusy || isDeleting ? ' disabled' : '') + ' aria-label="Select session: ' + esc(s.title) + '" title="Select session" />'
    + '<div class="app-icon ' + meta.cls + '" title="' + esc(s.sourceLabel) + '">' + meta.svg + '</div>'
    + '<div class="row-main">'
      + '<div class="row-top">'
        + '<span class="row-title" title="' + esc(s.title) + '">' + esc(s.title) + '</span>'
        + '<div class="row-actions">' + actionsHtml + '</div>'
      + '</div>'
      + '<div class="row-meta">'
        + '<div class="row-meta-items">'
          + (s.workspaceLabel || s.cwd ? '<span class="meta-item" title="' + esc(s.cwd || s.workspacePath) + '">📁 ' + esc(s.workspaceLabel || shortPath(s.cwd)) + (s.isWorktree ? ' (worktree)' : '') + '</span>' : '')
          + (s.branch ? '<span class="meta-item" title="Branch: ' + esc(s.branch) + '">⎇ ' + esc(s.branch) + '</span>' : '')
          + (s.model ? '<span class="meta-item">⚡ ' + esc(s.model) + '</span>' : '')
          + '<span class="meta-item meta-item-fixed" title="' + esc(s.updatedAt) + '">' + esc(relTime(s.updatedAtMs)) + '</span>'
          + '<span class="meta-item meta-item-fixed">' + esc(formatBytes(s.fileSize)) + '</span>'
          + (imp ? '<span class="tag tag-imported" title="Imported ' + esc(imp.importedAt) + ' (' + esc(imp.eventCount) + ' events)">✓ Imported</span>' : '')
          + (s.isCurrent ? '<span class="tag tag-current">Current</span>' : '')
        + '</div>'
      + '</div>'
    + '</div>'
  + '</div>';
}

function maybeAutoLoadMore() {
  if (!state.hasMore || state.loadingMore || state.loading) return;
  if (Date.now() < state.suppressScrollUntil) return;
  const el = $("listPane");
  if (!el) return;
  if (el.scrollHeight <= el.clientHeight + 40) return;
  if (el.scrollTop <= 0) return;
  if (el.scrollTop + el.clientHeight >= el.scrollHeight - 220) {
    loadSessions({ append: true });
  }
}

function getCheckedSessions() {
  return visibleSessions().filter((s) => state.checkedKeys.has(s.key));
}

function setMultiSelectMode(enabled) {
  state.multiSelectMode = Boolean(enabled);
  const appEl = document.querySelector(".app");
  if (appEl) appEl.classList.toggle("multi-select-mode", state.multiSelectMode);
  const toggle = $("optMultiSelect");
  if (toggle && toggle.checked !== state.multiSelectMode) toggle.checked = state.multiSelectMode;
  if (!state.multiSelectMode) {
    state.checkedKeys.clear();
    state.lastCheckedKey = null;
  }
  syncCheckedDom();
}

function renderBulkBar() {
  const bar = $("bulkBar");
  const checked = getCheckedSessions();
  if (!state.multiSelectMode && !checked.length && !state.bulkProgressText) {
    bar.classList.remove("open");
    return;
  }
  bar.classList.add("open");
  const visible = visibleSessions();
  const allVisibleChecked = visible.length > 0 && visible.every((s) => state.checkedKeys.has(s.key));
  $("bulkSelectAll").checked = allVisibleChecked;
  $("bulkSelectAll").indeterminate = !allVisibleChecked && checked.length > 0;
  $("bulkSelectAll").disabled = state.bulkBusy;
  $("bulkCount").innerHTML = state.bulkProgressText
    ? '<span class="spinner" style="margin-right:6px"></span>' + esc(state.bulkProgressText)
    : esc(checked.length + " selected");

  const importable = checked.filter((s) => !isNativeCopilotSource(s.source));
  const deletable = checked.filter(canDeleteSession);
  $("bulkImportBtn").textContent = importable.length ? ("Import (" + importable.length + ")") : "Import";
  $("bulkImportBtn").disabled = state.bulkBusy || importable.length === 0;
  $("bulkCopyIdsBtn").disabled = state.bulkBusy || checked.length === 0;
  $("bulkCopyPathsBtn").disabled = state.bulkBusy || checked.length === 0;
  $("bulkDeleteBtn").textContent = "Delete (" + deletable.length + ")";
  $("bulkDeleteBtn").disabled = state.bulkBusy || deletable.length === 0;
  $("bulkClearBtn").disabled = state.bulkBusy || checked.length === 0;
  $("bulkExitBtn").disabled = state.bulkBusy;
}

function renderList() {
  renderPills();
  renderBulkBar();
  const list = visibleSessions();
  if (state.loadError && !list.length) {
    $("listPane").innerHTML = '<div class="empty" style="color:var(--red)">' + esc(state.loadError) + '</div>';
    return;
  }
  if (!list.length) {
    if (state.loading) {
      $("listPane").innerHTML = '<div class="empty"><span class="spinner"></span> Loading sessions...</div>';
    } else if (state.hasMore) {
      $("listPane").innerHTML = '<div class="empty">All loaded sessions on this page are hidden by current filters.<div style="margin-top:10px"><button class="btn btn-sm" id="loadMoreBtn">Load more</button></div></div>';
    } else {
      $("listPane").innerHTML = '<div class="empty">No matching sessions found. Try clearing filters or unchecking "Hide Copilot App".</div>';
    }
    return;
  }
  const footerHtml = state.hasMore
    ? '<div id="loadMoreSentinel" style="display:flex;align-items:center;justify-content:center;gap:10px;padding:14px 0;color:var(--fg-muted);font-size:12px">'
        + (state.loadingMore
          ? '<span class="spinner"></span> Loading more sessions...'
          : '<span>Loaded ' + list.length + ' sessions (newest first)</span><button class="btn btn-sm" id="loadMoreBtn">Load more</button>')
      + '</div>'
    : '<div style="text-align:center;padding:12px 0;color:var(--fg-subtle);font-size:11.5px">All ' + list.length + ' matching sessions loaded</div>';

  if (state.groupBy === "none") {
    $("listPane").innerHTML = '<div class="group">'
      + '<div class="group-body">' + list.map(renderRow).join("") + '</div>'
      + '</div>' + footerHtml;
    return;
  }

  const groups = groupSessions(list);
  $("listPane").innerHTML = groups.map((g) => {
    const collapsed = state.collapsedGroups.has(g.id) ? "collapsed" : "";
    const allInGroupChecked = g.items.length > 0 && g.items.every((s) => state.checkedKeys.has(s.key));
    return '<div class="group ' + collapsed + '" data-group="' + esc(g.id) + '">'
      + '<div class="group-header">'
        + '<div class="group-title">'
          + '<input type="checkbox" class="group-check" data-group-check="' + esc(g.id) + '"' + (allInGroupChecked ? ' checked' : '') + ' title="Select all sessions in this group" style="margin:0;cursor:pointer;accent-color:var(--accent);flex-shrink:0" />'
          + '<svg class="chev" width="12" height="12" viewBox="0 0 16 16" fill="currentColor"><path d="M12.78 5.22a.749.749 0 0 1 0 1.06l-4.25 4.25a.749.749 0 0 1-1.06 0L3.22 6.28a.749.749 0 1 1 1.06-1.06L8 8.939l3.72-3.719a.749.749 0 0 1 1.06 0Z"/></svg>'
          + g.icon + '<span title="' + esc(g.id) + '">' + esc(g.label) + '</span>'
        + '</div>'
        + '<span class="group-badge">' + g.items.length + '</span>'
      + '</div>'
      + '<div class="group-body">' + g.items.map(renderRow).join("") + '</div>'
    + '</div>';
  }).join("") + footerHtml;
  syncGroupCheckboxes();
}

function syncSelectedDom() {
  for (const row of $("listPane").querySelectorAll(".row[data-key]")) {
    row.classList.toggle("selected", row.dataset.key === state.selectedKey);
  }
}

function patchRowDom(key) {
  const s = state.sessions.find((x) => x.key === key);
  const el = $("listPane").querySelector('.row[data-key="' + CSS.escape(key) + '"]');
  if (el && s) {
    el.outerHTML = renderRow(s);
  }
  renderBulkBar();
}

function removeRowDom(key) {
  const el = $("listPane").querySelector('.row[data-key="' + CSS.escape(key) + '"]');
  if (el) {
    const group = el.closest(".group");
    el.remove();
    if (group) {
      const remaining = group.querySelectorAll(".row").length;
      if (remaining === 0) group.remove();
      else {
        const badge = group.querySelector(".group-badge");
        if (badge) badge.textContent = String(remaining);
      }
    }
  }
  renderPills();
  renderBulkBar();
}

let previewAbort = null;

async function openPreview(key) {
  const s = state.sessions.find((x) => x.key === key);
  if (!s) return;
  if (previewAbort) { previewAbort.abort(); previewAbort = null; }
  const seq = ++state.previewSeq;
  const controller = new AbortController();
  previewAbort = controller;

  state.selectedKey = key;
  syncSelectedDom();
  $("detailPane").classList.add("open");
  $("detailTitle").textContent = s.title;
  const imp = state.imported[s.key];
  $("detailBadges").innerHTML =
    '<span class="tag tag-source">' + esc(s.sourceLabel) + '</span>'
    + (imp ? '<span class="tag tag-imported">✓ Imported (' + esc(imp.eventCount) + ' events)</span>' : '')
    + (s.isCurrent ? '<span class="tag tag-current">Current Session</span>' : '');
  const isNative = isNativeCopilotSource(s.source);
  $("detailImportBtn").disabled = state.importingKeys.has(s.key);
  $("detailImportBtn").textContent = isNative ? "Clone as New Session" : (imp ? "Import Again (New Session)" : "Import to New Session");
  const impResEl = $("detailImportedResult");
  const candidateId = isNative ? s.sessionId : (imp?.targetSessionId || "");
  const openSessionId = isSafeSessionId(candidateId) ? candidateId : "";
  if (openSessionId) {
    const deepLink = "ghapp://sessions/" + openSessionId;
    impResEl.style.display = "flex";
    impResEl.style.alignItems = "center";
    impResEl.style.justifyContent = "space-between";
    impResEl.style.gap = "6px";
    impResEl.style.flexWrap = "wrap";
    impResEl.innerHTML = '<span>' + (isNative ? 'Native Copilot session' : 'Imported') + ': <code style="font-family:var(--mono)">' + esc(openSessionId.slice(0, 12)) + '…</code></span>'
      + '<span style="display:flex;gap:4px;flex-wrap:wrap">'
      + '<button class="btn btn-primary btn-sm" data-open-deeplink="' + esc(deepLink) + '">Open in App</button>'
      + '<button class="btn btn-sm" data-copy-text="' + esc(openSessionId) + '">Copy ID</button>'
      + '<button class="btn btn-sm" data-copy-text="copilot --resume ' + esc(openSessionId) + '">Copy Cmd</button>'
      + '</span>';
  } else {
    impResEl.style.display = "none";
    impResEl.innerHTML = "";
  }
  $("detailMeta").innerHTML =
    '<dt>Session ID</dt><dd>' + esc(s.sessionId) + ' <button class="btn-icon" data-copy-id="' + esc(s.sessionId) + '">Copy</button></dd>'
    + (s.cwd ? '<dt>Workspace</dt><dd>' + esc(s.cwd) + '</dd>' : '')
    + (s.repository ? '<dt>Repository</dt><dd>' + esc(s.repository) + (s.branch ? ' (' + esc(s.branch) + ')' : '') + '</dd>' : (s.branch ? '<dt>Branch</dt><dd>' + esc(s.branch) + '</dd>' : ''))
    + (s.model ? '<dt>Model</dt><dd>' + esc(s.model) + '</dd>' : '')
    + '<dt>Updated</dt><dd>' + esc(new Date(s.updatedAtMs).toLocaleString()) + ' (' + esc(formatBytes(s.fileSize)) + ')</dd>'
    + '<dt>File</dt><dd>' + esc(s.filePath) + '</dd>';
  $("previewBody").innerHTML = '<div class="empty"><span class="spinner"></span> Loading conversation preview...</div>';

  try {
    const previewUrl = "/api/preview?key=" + encodeURIComponent(key) + (s.filePath ? "&filePath=" + encodeURIComponent(s.filePath) : "");
    const res = await apiFetch(previewUrl, { signal: controller.signal });
    const data = await res.json();
    if (seq !== state.previewSeq || state.selectedKey !== key) return;
    if (!res.ok) throw new Error(data.error || "Failed to load preview");
    const sum = data.summary;
    const skippedNote = data.skippedLines > 0 ? ' · ' + esc(data.skippedLines) + ' malformed line(s) skipped' : '';
    const summaryHtml = '<div style="font-size:11.5px;color:var(--fg-muted);margin-bottom:4px">'
      + 'Source preview: <strong>' + esc(sum.totalEvents) + '</strong> raw events ('
      + esc(sum.userMessages) + ' user, ' + esc(sum.assistantMessages) + ' assistant, ' + esc(sum.toolCalls) + ' tool calls)'
      + (data.truncated ? ' — showing first ' + esc(data.preview.length) + ' items' : '')
      + skippedNote
      + '</div>';
    if (!data.preview.length) {
      $("previewBody").innerHTML = summaryHtml + '<div class="empty">No importable conversation messages found in this session.</div>';
      return;
    }
    $("previewBody").innerHTML = summaryHtml + data.preview.map((ev) => {
      if (ev.type === "user.message") {
        return '<div class="msg msg-user"><div class="msg-role">User</div>' + esc(ev.text) + '</div>';
      }
      if (ev.type === "assistant.message") {
        return '<div class="msg msg-assistant"><div class="msg-role">Assistant' + (ev.model ? ' · ' + esc(ev.model) : '') + '</div>' + esc(ev.text) + '</div>';
      }
      return '<div class="msg msg-tool"><div class="msg-role">' + esc(ev.type) + ' · ' + esc(ev.toolName || ev.toolCallId) + '</div>' + esc(ev.text) + '</div>';
    }).join("");
  } catch (err) {
    if (err?.name === "AbortError" || seq !== state.previewSeq || state.selectedKey !== key) return;
    $("previewBody").innerHTML = '<div class="empty" style="color:var(--red)">' + esc(err.message) + '</div>';
  }
}

let lastImportResult = null;

async function openInCopilotApp(deepLink) {
  try {
    const res = await apiFetch("/api/open-deeplink", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: deepLink }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Failed to launch Copilot App link");
    toast(
      data.uncertain
        ? "Requested GitHub Copilot App to open session (launcher handoff unconfirmed)."
        : "Handed off session link to GitHub Copilot App.",
      "ok",
    );
  } catch (err) {
    toast("Could not open deep link: " + err.message, "err");
  }
}

const openModalStack = []; // Array<{ modalId, openerElement, openerKey }>
const importResultQueue = []; // Array<{ sourceSession, data, focusMeta }>

function resolveModalFocusTarget(entry) {
  if (entry?.openerElement && entry.openerElement.isConnected) return entry.openerElement;
  if (entry?.openerKey) {
    const row = $("listPane").querySelector('.row[data-key="' + CSS.escape(entry.openerKey) + '"]');
    const btn = row?.querySelector("button:not([disabled])");
    if (btn) return btn;
  }
  return $("searchInput");
}

function syncModalAriaStack() {
  for (let i = 0; i < openModalStack.length; i += 1) {
    const el = $(openModalStack[i].modalId);
    if (!el) continue;
    const isTop = i === openModalStack.length - 1;
    el.setAttribute("aria-hidden", isTop ? "false" : "true");
    el.inert = !isTop;
  }
}

function openModalDialog(modalId, initialFocusId, { openerElement = null, openerKey = "" } = {}) {
  const existingIdx = openModalStack.findIndex((m) => m.modalId === modalId);
  const capturedEl = openerElement || (document.activeElement instanceof HTMLElement ? document.activeElement : null);
  if (existingIdx >= 0) {
    openModalStack.splice(existingIdx, 1);
  }
  openModalStack.push({ modalId, openerElement: capturedEl, openerKey });
  const appEl = document.querySelector(".app");
  if (appEl) appEl.inert = true;
  const modal = $(modalId);
  modal.classList.add("open");
  syncModalAriaStack();
  $(initialFocusId)?.focus();
}

function closeModalDialog(modalId) {
  const modal = $(modalId);
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
  modal.inert = false;
  const idx = openModalStack.findIndex((m) => m.modalId === modalId);
  const removed = idx >= 0 ? openModalStack.splice(idx, 1)[0] : null;
  if (modalId === "importModal" && importResultQueue.length > 0) {
    const next = importResultQueue.shift();
    renderImportPayloadNow(next);
    return;
  }
  if (openModalStack.length > 0) {
    syncModalAriaStack();
    const top = openModalStack[openModalStack.length - 1];
    $(top.modalId)?.querySelector("button:not([disabled])")?.focus();
  } else {
    const appEl = document.querySelector(".app");
    if (appEl) appEl.inert = false;
    resolveModalFocusTarget(removed)?.focus?.();
  }
}

function renderImportPayloadNow({ desc, meta, data, focusMeta = {} }) {
  lastImportResult = data;
  $("importModalDesc").textContent = desc;
  $("importModalMeta").textContent = meta;
  openModalDialog("importModal", "importModalOpenBtn", focusMeta);
}

function enqueueImportModal(payload) {
  if ($("importModal").classList.contains("open")) {
    importResultQueue.push(payload);
    return;
  }
  renderImportPayloadNow(payload);
}

function showImportModal(sourceSession, data, focusMeta = {}) {
  const warnText = Array.isArray(data.warnings) && data.warnings.length
    ? " Note: " + data.warnings.join(" ")
    : "";
  enqueueImportModal({
    desc: "Imported " + data.summary.totalEvents + " events (" + data.summary.userMessages + " user, " + data.summary.assistantMessages + " assistant, " + data.summary.toolCalls + " tool calls) from " + sourceSession.sourceLabel + "." + warnText,
    meta: "Session ID: " + data.newSessionId + "\\nDeep Link: " + data.deepLink,
    data,
    focusMeta,
  });
}

async function runImport(key, overrideOpts = null) {
  const s = state.sessions.find((x) => x.key === key);
  if (!s || state.importingKeys.has(key)) return;

  // Capture logical opener before patchRowDom replaces the clicked row button.
  const openerElement = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  state.importingKeys.add(key);
  patchRowDom(key);
  if (state.selectedKey === key) $("detailImportBtn").disabled = true;

  const options = overrideOpts || {
    includeTools: $("optTools").checked,
    maxToolOutputChars: $("optTruncate").checked ? 4000 : 0,
    includeImages: $("optImages").checked,
  };

  try {
    const res = await apiFetch("/api/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key, filePath: s.filePath, options }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Import failed");
    if (data.record) state.imported[key] = data.record;
    if (state.hideImported && data.record) state.checkedKeys.delete(key);
    showImportModal(s, data, { openerElement, openerKey: key });
  } catch (err) {
    toast("Import failed: " + err.message, "err");
  } finally {
    state.importingKeys.delete(key);
    if (state.hideImported && state.imported[key]) renderList();
    else patchRowDom(key);
    if (state.selectedKey === key) openPreview(key);
  }
}

const PAGE_SIZE = 40;

async function loadSessions({ force = false, append = false } = {}) {
  if (append && (!state.hasMore || state.loadingMore || state.loading)) return;
  const seq = ++state.requestSeq;
  if (append) {
    state.loadingMore = true;
    const sentinel = document.getElementById("loadMoreSentinel");
    if (sentinel) sentinel.innerHTML = '<span class="spinner"></span> Loading more sessions...';
  } else {
    countsPollSeq += 1;
    state.loading = true;
    state.loadError = null;
    state.nextCursor = 0;
    state.snapshotId = 0;
    state.hasMore = false;
    state.sessions = [];
    if (force) { state.countsPollFailures = 0; state.countsError = null; }
    $("refreshBtn").disabled = true;
    renderList();
  }

  try {
    const params = new URLSearchParams({
      cursor: String(append ? state.nextCursor : 0),
      limit: String(PAGE_SIZE),
      source: state.sourceFilter,
      cwd: state.workspaceFilter,
      q: state.search.trim(),
      hideCopilotApp: state.hideCopilotApp ? "1" : "0",
      hideImported: state.hideImported ? "1" : "0",
    });
    if (append && state.snapshotId) params.set("snapshotId", String(state.snapshotId));
    if (force) params.set("refresh", "1");

    const res = await apiFetch("/api/sessions?" + params.toString());
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Failed to load sessions");
    if (seq !== state.requestSeq) return;

    if (data.snapshotExpired && append) {
      state.loadingMore = false;
      loadSessions({ force: false, append: false });
      return;
    }

    const incoming = data.sessions || [];
    if (append) {
      const seen = new Set(state.sessions.map((s) => s.key));
      for (const s of incoming) {
        if (!seen.has(s.key)) {
          seen.add(s.key);
          state.sessions.push(s);
        }
      }
    } else {
      state.sessions = incoming;
    }
    mergeImportedState(data.imported);
    if (data.stateError) toast(data.stateError, "err");
    if (!append && Array.isArray(data.warnings) && data.warnings.length) {
      toast("Discovery warning: " + data.warnings.join("; "), "err");
    }
    state.nextCursor = data.nextCursor || 0;
    state.snapshotId = data.snapshotId || state.snapshotId;
    state.hasMore = Boolean(data.hasMore);
    if (data.sourceCounts) state.sourceCounts = data.sourceCounts;
    if (Array.isArray(data.workspaces)) { state.workspaces = data.workspaces; renderWorkspaceOptions(); }
    state.countsReady = Boolean(data.countsReady);
    state.countsError = data.countsError || null;
    if (state.countsError) toast("Background count scan error: " + state.countsError, "err");
    if (!state.countsReady && !state.countsError) scheduleCountsPoll();
  } catch (err) {
    if (seq === state.requestSeq) {
      const msg = err?.message || "Failed to load sessions";
      if (!append) state.loadError = msg;
      toast((append ? "Failed to load more sessions: " : "Failed to load sessions: ") + msg, "err");
    }
  } finally {
    if (seq === state.requestSeq) {
      state.loading = false;
      state.loadingMore = false;
      $("refreshBtn").disabled = false;
      renderList();
    }
  }
}

// Event delegation
$("sourcePills").addEventListener("click", (e) => {
  const btn = e.target.closest(".pill");
  if (!btn) return;
  state.sourceFilter = btn.dataset.src;
  loadSessions({ append: false });
});

let searchTimer = null;
$("searchInput").addEventListener("input", (e) => {
  state.search = e.target.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => loadSessions({ append: false }), 220);
});
$("workspaceFilter").addEventListener("change", (e) => {
  state.workspaceFilter = e.target.value;
  loadSessions({ append: false });
});
$("groupBy").addEventListener("change", (e) => { state.groupBy = e.target.value; renderList(); });
$("hideCopilotApp").addEventListener("change", (e) => {
  state.hideCopilotApp = e.target.checked;
  if (state.hideCopilotApp && state.sourceFilter === "copilot-app") state.sourceFilter = "all";
  loadSessions({ append: false });
});
$("hideImported").addEventListener("change", (e) => {
  state.hideImported = e.target.checked;
  loadSessions({ append: false });
});
$("refreshBtn").addEventListener("click", () => loadSessions({ force: true, append: false }));
$("closeDetailBtn").addEventListener("click", () => {
  if (previewAbort) { previewAbort.abort(); previewAbort = null; }
  state.previewSeq += 1;
  $("detailPane").classList.remove("open");
  state.selectedKey = null;
  syncSelectedDom();
});
$("detailImportBtn").addEventListener("click", () => state.selectedKey && runImport(state.selectedKey));
$("detailImportedResult").addEventListener("click", (e) => {
  const openBtn = e.target.closest("[data-open-deeplink]");
  if (openBtn) { openInCopilotApp(openBtn.dataset.openDeeplink); return; }
  const btn = e.target.closest("[data-copy-text]");
  if (btn) copyText(btn.dataset.copyText, "Copied");
});
$("importModalCloseBtn").addEventListener("click", () => closeModalDialog("importModal"));
$("importModal").addEventListener("click", (e) => { if (e.target === $("importModal")) closeModalDialog("importModal"); });
$("importModalCopyBtn").addEventListener("click", () => lastImportResult && copyText(lastImportResult.resumeCommand, "Copied CLI Cmd"));
$("importModalOpenBtn").addEventListener("click", () => {
  const deepLink = lastImportResult?.deepLink;
  if (!deepLink) return;
  closeModalDialog("importModal");
  openInCopilotApp(deepLink);
});
$("detailMeta").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-copy-id]");
  if (btn) copyText(btn.dataset.copyId, "Copied Session ID");
});

function toggleRowSelection(key, targetChecked, shiftKey) {
  if (!state.multiSelectMode) return;
  if (state.importingKeys.has(key) || state.deletingKeys.has(key)) return;
  if (shiftKey && state.lastCheckedKey) {
    // Follow actual rendered DOM order (respecting active grouping and excluding collapsed groups).
    const visible = Array.from($("listPane").querySelectorAll(".row[data-key]"))
      .filter((el) => !el.closest(".group.collapsed"))
      .map((el) => el.dataset.key);
    const a = visible.indexOf(state.lastCheckedKey);
    const b = visible.indexOf(key);
    if (a >= 0 && b >= 0) {
      const [lo, hi] = a < b ? [a, b] : [b, a];
      for (let i = lo; i <= hi; i++) {
        if (state.importingKeys.has(visible[i]) || state.deletingKeys.has(visible[i])) continue;
        if (targetChecked) state.checkedKeys.add(visible[i]);
        else state.checkedKeys.delete(visible[i]);
      }
      state.lastCheckedKey = key;
      syncCheckedDom();
      return;
    }
  }
  if (targetChecked) state.checkedKeys.add(key);
  else state.checkedKeys.delete(key);
  state.lastCheckedKey = key;
  syncCheckedDom();
}

$("listPane").addEventListener("scroll", maybeAutoLoadMore, { passive: true });
$("listPane").addEventListener("click", (e) => {
  const groupCheck = e.target.closest("[data-group-check]");
  if (groupCheck) {
    e.stopPropagation();
    const groupEl = groupCheck.closest(".group");
    if (groupEl) {
      for (const row of groupEl.querySelectorAll(".row[data-key]")) {
        const k = row.dataset.key;
        if (state.importingKeys.has(k) || state.deletingKeys.has(k)) continue;
        if (groupCheck.checked) state.checkedKeys.add(k);
        else state.checkedKeys.delete(k);
      }
      syncCheckedDom();
    }
    return;
  }

  const checkBox = e.target.closest("[data-check-key]");
  if (checkBox) {
    e.stopPropagation();
    toggleRowSelection(checkBox.dataset.checkKey, checkBox.checked, e.shiftKey);
    return;
  }

  const loadMoreBtn = e.target.closest("#loadMoreBtn");
  if (loadMoreBtn) { e.stopPropagation(); loadSessions({ append: true }); return; }

  const openBtn = e.target.closest("[data-open-deeplink]");
  if (openBtn) { e.stopPropagation(); openInCopilotApp(openBtn.dataset.openDeeplink); return; }

  const impBtn = e.target.closest("[data-import]");
  if (impBtn) { e.stopPropagation(); runImport(impBtn.dataset.import); return; }

  const prevBtn = e.target.closest("[data-preview]");
  if (prevBtn) { e.stopPropagation(); openPreview(prevBtn.dataset.preview); return; }

  const gh = e.target.closest(".group-header");
  if (gh) {
    const gid = gh.parentElement.dataset.group;
    const isCollapsed = state.collapsedGroups.has(gid);
    if (isCollapsed) state.collapsedGroups.delete(gid);
    else state.collapsedGroups.add(gid);
    gh.parentElement.classList.toggle("collapsed", !isCollapsed);
    state.suppressScrollUntil = Date.now() + 250;
    return;
  }

  // Only select rows on click when Multi-select mode is explicitly enabled from the View menu.
  const row = e.target.closest(".row");
  if (state.multiSelectMode && row && !e.target.closest("button") && !window.getSelection?.()?.toString()) {
    const key = row.dataset.key;
    toggleRowSelection(key, !state.checkedKeys.has(key), e.shiftKey);
  }
});

// Filter Popover toggle
const filterPopover = $("filterPopover");
$("filterMenuBtn").addEventListener("click", (e) => {
  e.stopPropagation();
  filterPopover.classList.toggle("open");
});
filterPopover.addEventListener("click", (e) => e.stopPropagation());
$("optMultiSelect").addEventListener("change", (e) => {
  setMultiSelectMode(e.target.checked);
  filterPopover.classList.remove("open");
});

// Reveal in File Explorer & Delete Session helpers
async function revealFile(filePath) {
  try {
    const res = await apiFetch("/api/reveal-file", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filePath }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Failed to open File Explorer");
  } catch (err) {
    toast("Could not open File Explorer: " + err.message, "err");
  }
}

function canDeleteSession(s) {
  return Boolean(s && !s.isCurrent && s.deletable !== false && !state.importingKeys.has(s.key) && !state.deletingKeys.has(s.key));
}

let pendingDeleteSessions = [];
async function promptDeleteSessions(list) {
  const deletable = list.filter(canDeleteSession);
  if (!deletable.length) {
    const isBusy = list.some((s) => s && (state.importingKeys.has(s.key) || state.deletingKeys.has(s.key)));
    const hasNonDeletable = list.some((s) => s && s.deletable === false);
    toast(
      isBusy
        ? "Cannot delete a session while an import or delete is already in progress."
        : (hasNonDeletable ? "Selected sessions cannot be deleted from disk." : "Cannot delete the currently active session."),
      "err"
    );
    return;
  }

  // Resolve the complete deletion plan from the backend before confirmation so multi-segment Codex rollouts are always listed accurately.
  const planned = [];
  for (const s of deletable) {
    let paths = Array.isArray(s.rolloutPaths) && s.rolloutPaths.length > 0 ? s.rolloutPaths : [s.filePath];
    try {
      const url = "/api/delete-plan?key=" + encodeURIComponent(s.key) + (s.filePath ? "&filePath=" + encodeURIComponent(s.filePath) : "");
      const res = await apiFetch(url);
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.paths) && data.paths.length > 0) paths = data.paths;
      }
    } catch {
      // Fall back to known paths if plan fetch fails.
    }
    planned.push({ ...s, confirmedPaths: paths });
  }

  pendingDeleteSessions = planned;
  if (planned.length === 1) {
    const paths = planned[0].confirmedPaths;
    $("deleteModalDesc").textContent = 'Permanently delete "' + planned[0].title + '" (' + (paths.length > 1 ? paths.length + ' rollout files' : 'from local disk') + ')? This cannot be undone.';
    $("deleteModalMeta").textContent = paths.join("\\n");
  } else {
    const totalFiles = planned.reduce((n, s) => n + s.confirmedPaths.length, 0);
    $("deleteModalDesc").textContent = "Permanently delete " + planned.length + " selected sessions (" + totalFiles + " file" + (totalFiles === 1 ? "" : "s") + ") from local disk? This cannot be undone.";
    $("deleteModalMeta").textContent = planned.slice(0, 6).map((s) => {
      const n = s.confirmedPaths.length > 1 ? (" (" + s.confirmedPaths.length + " files)") : "";
      return s.title + n;
    }).join("\\n") + (planned.length > 6 ? "\\n...and " + (planned.length - 6) + " more" : "");
  }
  $("deleteModalConfirmBtn").disabled = false;
  $("deleteModalConfirmBtn").textContent = planned.length === 1 ? "Delete Permanently" : ("Delete " + planned.length + " Sessions");
  openModalDialog("deleteModal", "deleteModalCancelBtn");
}

function promptDeleteSession(s) {
  promptDeleteSessions([s]);
}

$("deleteModalCancelBtn").addEventListener("click", () => { pendingDeleteSessions = []; closeModalDialog("deleteModal"); });
$("deleteModal").addEventListener("click", (e) => { if (e.target === $("deleteModal")) { pendingDeleteSessions = []; closeModalDialog("deleteModal"); } });
$("deleteModalConfirmBtn").addEventListener("click", async () => {
  const targets = pendingDeleteSessions.slice();
  if (!targets.length) return;
  pendingDeleteSessions = [];
  // Close the dialog immediately and show live progress in the bulk bar + dimmed rows.
  closeModalDialog("deleteModal");
  state.bulkBusy = true;
  for (const s of targets) {
    state.deletingKeys.add(s.key);
    const el = $("listPane").querySelector('.row[data-key="' + CSS.escape(s.key) + '"]');
    if (el) el.classList.add("deleting");
  }
  let deleted = 0;
  let hadPartialFailure = false;
  const failed = [];
  const total = targets.length;
  state.bulkProgressText = "Deleting 0 / " + total + "…";
  renderBulkBar();

  for (let i = 0; i < total; i += 1) {
    const s = targets[i];
    state.bulkProgressText = "Deleting " + (i + 1) + " / " + total + "…";
    renderBulkBar();
    let removed = false;
    try {
      const res = await apiFetch("/api/delete-session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: s.key, filePath: s.filePath, expectedPaths: s.confirmedPaths }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Delete failed");
      deleted += 1;
      removed = true;
      state.sessions = state.sessions.filter((x) => x.key !== s.key);
      state.checkedKeys.delete(s.key);
      if (state.sourceCounts && state.sourceCounts[s.source] > 0) state.sourceCounts[s.source] -= 1;
      if (state.selectedKey === s.key) {
        $("detailPane").classList.remove("open");
        state.selectedKey = null;
      }
    } catch (err) {
      const msg = err?.message || "Delete failed";
      if (/partially deleted/i.test(msg)) hadPartialFailure = true;
      failed.push(s.title.slice(0, 30) + ": " + msg);
    } finally {
      state.deletingKeys.delete(s.key);
      if (removed) removeRowDom(s.key);
      else patchRowDom(s.key);
    }
  }
  state.bulkBusy = false;
  state.bulkProgressText = "";
  if (hadPartialFailure || state.needsReloadAfterBusy) {
    state.needsReloadAfterBusy = false;
    loadSessions({ force: hadPartialFailure, append: false });
  } else if (!visibleSessions().length) {
    renderList();
  } else {
    renderBulkBar();
  }
  if (deleted > 0) toast("Deleted " + deleted + " session" + (deleted > 1 ? "s" : "") + " from disk.", "ok");
  if (failed.length) toast("Failed to delete " + failed.length + " session(s): " + failed.join("; "), "err");
});

function syncGroupCheckboxes() {
  for (const groupEl of $("listPane").querySelectorAll(".group[data-group]")) {
    const gcb = groupEl.querySelector("[data-group-check]");
    if (!gcb) continue;
    const rows = Array.from(groupEl.querySelectorAll(".row[data-key]"));
    const checkedCount = rows.filter((r) => state.checkedKeys.has(r.dataset.key)).length;
    gcb.checked = rows.length > 0 && checkedCount === rows.length;
    gcb.indeterminate = checkedCount > 0 && checkedCount < rows.length;
  }
}

function syncCheckedDom() {
  for (const row of $("listPane").querySelectorAll(".row[data-key]")) {
    const k = row.dataset.key;
    const isChecked = state.checkedKeys.has(k);
    row.classList.toggle("checked", isChecked);
    const cb = row.querySelector("[data-check-key]");
    if (cb && cb.checked !== isChecked) cb.checked = isChecked;
  }
  syncGroupCheckboxes();
  renderBulkBar();
}

// Bulk Action Bar handlers
$("bulkSelectAll").addEventListener("change", (e) => {
  const visible = visibleSessions();
  if (e.target.checked) {
    for (const s of visible) state.checkedKeys.add(s.key);
  } else {
    for (const s of visible) state.checkedKeys.delete(s.key);
  }
  syncCheckedDom();
});
$("bulkClearBtn").addEventListener("click", () => {
  state.checkedKeys.clear();
  state.lastCheckedKey = null;
  syncCheckedDom();
});
$("bulkExitBtn").addEventListener("click", () => {
  setMultiSelectMode(false);
});
$("bulkCopyIdsBtn").addEventListener("click", () => {
  const checked = getCheckedSessions();
  if (!checked.length) return;
  copyText(checked.map((s) => s.sessionId).join("\\n"), "Copied " + checked.length + " session ID" + (checked.length > 1 ? "s" : ""), { showValue: false });
});
$("bulkCopyPathsBtn").addEventListener("click", () => {
  const checked = getCheckedSessions();
  if (!checked.length) return;
  copyText(checked.map((s) => s.filePath).join("\\n"), "Copied " + checked.length + " file path" + (checked.length > 1 ? "s" : ""), { showValue: false });
});
$("bulkDeleteBtn").addEventListener("click", () => {
  const checked = getCheckedSessions();
  if (checked.length) promptDeleteSessions(checked);
});
$("bulkImportBtn").addEventListener("click", async () => {
  const targets = getCheckedSessions().filter((s) => !isNativeCopilotSource(s.source) && !state.importingKeys.has(s.key));
  if (!targets.length || state.bulkBusy) return;
  state.bulkBusy = true;
  const total = targets.length;
  state.bulkProgressText = "Importing 0 / " + total + "…";
  for (const s of targets) {
    state.importingKeys.add(s.key);
    patchRowDom(s.key);
  }

  const options = {
    includeTools: $("optTools").checked,
    maxToolOutputChars: $("optTruncate").checked ? 4000 : 0,
    includeImages: $("optImages").checked,
  };
  const succeededItems = [];
  const warningsAll = [];
  const failed = [];
  for (let i = 0; i < total; i += 1) {
    const s = targets[i];
    state.bulkProgressText = "Importing " + (i + 1) + " / " + total + "…";
    renderBulkBar();
    try {
      const res = await apiFetch("/api/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: s.key, filePath: s.filePath, options }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Import failed");
      if (data.record) state.imported[s.key] = data.record;
      state.checkedKeys.delete(s.key);
      succeededItems.push({ source: s, data });
      if (Array.isArray(data.warnings) && data.warnings.length) {
        warningsAll.push(s.title.slice(0, 30) + ": " + data.warnings.join(" "));
      }
    } catch (err) {
      failed.push(s.title.slice(0, 30) + ": " + (err?.message || "Import failed"));
    } finally {
      state.importingKeys.delete(s.key);
      if (!state.hideImported) patchRowDom(s.key);
    }
  }
  state.bulkBusy = false;
  state.bulkProgressText = "";
  if (state.needsReloadAfterBusy) {
    state.needsReloadAfterBusy = false;
    loadSessions({ force: false, append: false });
  } else if (state.hideImported) {
    renderList();
  } else {
    renderBulkBar();
  }
  if (succeededItems.length === 1) {
    showImportModal(succeededItems[0].source, succeededItems[0].data);
  } else if (succeededItems.length > 1) {
    const last = succeededItems[succeededItems.length - 1];
    enqueueImportModal({
      desc: "Imported " + succeededItems.length + " sessions into new Copilot sessions."
        + (warningsAll.length ? " Warnings: " + warningsAll.join(" | ") : ""),
      meta: succeededItems
        .map((item) => item.source.title.slice(0, 40) + " -> " + item.data.newSessionId + " (" + item.data.resumeCommand + ")")
        .join("\\n"),
      data: last.data,
    });
  }
  if (warningsAll.length && succeededItems.length <= 1) {
    toast("Import warnings: " + warningsAll.join("; "), "err");
  }
  if (failed.length) toast("Failed to import " + failed.length + " session(s): " + failed.join("; "), "err");
});

// Right-click context menu
const ctxMenu = $("ctxMenu");
$("listPane").addEventListener("contextmenu", (e) => {
  const row = e.target.closest(".row");
  if (!row) return;
  e.preventDefault();
  state.ctxSession = state.sessions.find((s) => s.key === row.dataset.key) || null;
  if (!state.ctxSession) return;
  const s = state.ctxSession;
  const imp = state.imported[s.key];
  const openId = isNativeCopilotSource(s.source) ? s.sessionId : (imp?.targetSessionId || "");
  $("ctxOpenApp").style.display = openId && isSafeSessionId(openId) ? "flex" : "none";
  $("ctxDelete").style.display = canDeleteSession(s) ? "flex" : "none";
  ctxMenu.style.left = Math.min(e.clientX, window.innerWidth - 220) + "px";
  ctxMenu.style.top = Math.min(e.clientY, window.innerHeight - 260) + "px";
  ctxMenu.classList.add("open");
});
window.addEventListener("click", () => { ctxMenu.classList.remove("open"); filterPopover.classList.remove("open"); });
window.addEventListener("keydown", (e) => {
  const topModalEntry = openModalStack.length ? openModalStack[openModalStack.length - 1] : null;
  const openModal = topModalEntry ? $(topModalEntry.modalId) : null;
  if (e.key === "Tab" && openModal) {
    const focusables = Array.from(openModal.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'));
    if (focusables.length) {
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
    return;
  }
  if (e.key === "Escape") {
    ctxMenu.classList.remove("open");
    filterPopover.classList.remove("open");
    if (topModalEntry) {
      if (topModalEntry.modalId === "deleteModal") pendingDeleteSessions = [];
      closeModalDialog(topModalEntry.modalId);
    }
  }
});

ctxMenu.addEventListener("click", (e) => {
  const item = e.target.closest(".ctx-item");
  const s = state.ctxSession;
  ctxMenu.classList.remove("open");
  if (!item || !s) return;
  const act = item.dataset.act;
  if (act === "open-app") {
    const imp = state.imported[s.key];
    const openId = isNativeCopilotSource(s.source) ? s.sessionId : (imp?.targetSessionId || "");
    if (openId && isSafeSessionId(openId)) openInCopilotApp("ghapp://sessions/" + openId);
  } else if (act === "import") runImport(s.key);
  else if (act === "import-text") runImport(s.key, { includeTools: false, includeImages: false });
  else if (act === "preview") openPreview(s.key);
  else if (act === "copy-id") copyText(s.sessionId, "Copied Session ID");
  else if (act === "copy-path") copyText(s.filePath, "Copied File Path");
  else if (act === "reveal-file") revealFile(s.filePath);
  else if (act === "delete") promptDeleteSession(s);
});

loadSessions({ force: false, append: false });
</script>
</body>
</html>`;
}
