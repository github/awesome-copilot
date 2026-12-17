# Boomer Clanks

A live activity log for GitHub Copilot that looks like an office. When Copilot edits a file, Tom emails it to Gary. When
Copilot edits it again, Gary would like to know which version everybody is in.

Every email has a line called **What really happened**, such as "Copilot edited src/cart.ts for the 4th time." or
"npm failed with exit code 1 in 4.1s." Tick **Plain English** to see only those.

## What it shows

| In the office | In the session |
|---|---|
| Linda logs a work request | You sent Copilot a message |
| Tom is in the filing cabinet | Copilot read or searched files |
| Tom and Gary argue about versions | Copilot edited a file |
| Tyler already did it | Copilot created a file |
| Dale closes a ticket | A shell command finished |
| Gary or Dale sends something back | A step failed |
| Doug gets a quote | Copilot used the web or an MCP server |
| Craig holds a kickoff | A sub-agent started |
| Phyllis files it | Copilot ran git, or used a tool nobody recognizes |
| Linda needs your signature | Copilot is waiting for you in the chat |
| Ron says DONE | Copilot finished, with the totals |

The **S: drive** tab lists every file Copilot changed in the session, with its real path and the number of edits.

## Agent actions

- `get_log`: the plain record behind the emails. Files changed, steps that failed, and whether anything is waiting on you.
- `call_meeting { topic }`: sends everyone to conference room B for 20 seconds. It holds nothing up.

## What it keeps

The panel listens to session events while it's open, and reads the session's earlier events when it opens. It keeps tool
names, program names, file paths, website host names and whether a step worked. It doesn't keep your messages, Copilot's
answers, file contents, command arguments or error text.

All of it stays in memory and goes away with the session. The panel is a read-only page served on `127.0.0.1` at an address
with a random token. It makes no network requests, has no dependencies and writes no files.

## Files

- `extension.mjs` connects the canvas to Copilot.
- `office.mjs` turns session events into email.
- `server.mjs` serves the panel.
- `index.html`, `app.mjs`, `staff.mjs` and `style.css` are the panel.

## Tests

With Node.js 22.15 or later:

```bash
node --test
```
