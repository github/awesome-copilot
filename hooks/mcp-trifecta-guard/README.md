---
name: 'MCP Trifecta Guard'
description: 'Refuses the MCP tool call that would let a prompt injection leak data: once a session has read private data and taken in untrusted input, calls that can send data out are blocked'
tags: ['security', 'mcp', 'preToolUse', 'prompt-injection', 'guardrails']
---

# MCP Trifecta Guard

An agent that can read private data, take in content an outsider wrote, and send data out can be steered by one
prompt injection into leaking that data. Simon Willison calls this the
[lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/). With several MCP servers loaded,
the three legs often come from different servers: a filesystem or database server, a web fetch or issue tracker,
and anything that can make a request.

This hook tracks, per session, which legs the MCP calls so far have used. Once private data and untrusted input are
both in the session, it refuses the next call that can send data out, and tells the agent why.

## How it works

- Runs on `preToolUse`. Calls that aren't MCP tools pass through untouched.
- Finds the server behind each MCP tool call: from `mcp__server__tool` and `mcp_server_tool` names, or
  `server-tool` names matched against the servers in Copilot's own configs: `~/.copilot/mcp-config.json`,
  `.github/mcp-config.json`, `.github/mcp.json` and VS Code's `mcp.json`. Other clients' configs are not read. It
  identifies the server by the package, image or URL that is launched, so a renamed server is still recognized. A
  server defined in more than one of these configs gets every capability any definition gives it. Servers the host
  provides, such as Copilot's GitHub server, are recognized by name.
- Uses capability manifests for 30 common servers, among them filesystem, fetch, git, GitHub, GitLab, Azure DevOps,
  Atlassian, Notion, Google Workspace, Slack, Supabase, Postgres, Kubernetes, Playwright and Chrome DevTools. The
  manifests say which tools read private data, which bring in outside content, and which can send data out. Other
  servers pass.
- Denies with `permissionDecision: deny` and a reason naming the earlier calls. On its own errors it denies (fail
  closed).
- Keeps session state and a hash-chained decision log in `~/.raivana/state`, readable only by you. They hold tool
  names and decisions only, never arguments or results. The log rotates at 5 MB. Session records are not dropped
  for age. If that folder cannot be written, MCP calls are refused; set `RAIVANA_HOOK_STATE_DIR` to a folder only
  you can write to.
- Copilot does not send a session id, so the record covers the folder Copilot runs in, across chats. After a denial,
  run `python3 .github/hooks/mcp-trifecta-guard/raivana_guard.py --reset` in that folder to start over. The denial
  message prints this command with the script's full path.

The script is one standard-library Python file (Python 3.10+), with no network access and no dependencies. It is
generated from [raivana](https://github.com/michaelcgood/raivana) (Apache-2.0; see `LICENSE`, `NOTICE` and
`PATENTS.md` in this folder), where the same check also runs as a config scanner and for other coding clients.
Nothing in this hook installs or runs a package.

## Installation

1. Copy the script into `.github/hooks/mcp-trifecta-guard/` and the hook configuration directly into `.github/hooks/`
   (Copilot reads repository hook configs from `.github/hooks/*.json`):

   ```bash
   mkdir -p .github/hooks/mcp-trifecta-guard
   cp hooks/mcp-trifecta-guard/raivana_guard.py .github/hooks/mcp-trifecta-guard/
   cp hooks/mcp-trifecta-guard/hooks.json .github/hooks/mcp-trifecta-guard.json
   ```

2. Commit to the default branch. The hook runs from the repository root, so the paths in `hooks.json` start with
   `.github/hooks/`.

Requires `python3` on the `PATH` (`python` on Windows).

## Checking or refreshing the script

`raivana_guard.py` is generated, not hand-edited. This copy is the output of `raivana guard print` at raivana commit
[`e3e5ecac4f95`](https://github.com/michaelcgood/raivana/tree/e3e5ecac4f95be92865a6fa675de80b54b62a62f) on `main` (the file is also committed there as
`integrations/guard/raivana_guard.py`). Its SHA-256 is `8c0d1ff3ae0618ac821d0b689b97cda6490c53c2736655f6fd884d8f9494ab46`.

To regenerate it and compare, in a throwaway virtual environment:

```bash
python3 -m venv /tmp/raivana-check
/tmp/raivana-check/bin/pip install "git+https://github.com/michaelcgood/raivana@e3e5ecac4f95be92865a6fa675de80b54b62a62f"
/tmp/raivana-check/bin/raivana guard print | diff - hooks/mcp-trifecta-guard/raivana_guard.py && echo identical
```

To refresh it, run the same `guard print` from a newer raivana release and replace the file.

## Limits

- **Sessions where the agent can run shell commands are not protected.** The hook enforces only what the agent does
  through MCP tools; shell commands and built-in tools aren't tracked. An agent with a shell can send data out
  directly, delete the state folder, or run `raivana_guard.py --reset` itself and then make the refused MCP call. The
  reset is not authenticated. Use this hook where the agent's shell is disabled or every shell command needs your
  approval.
- Copilot runs a hook that times out as if it allowed the call. The guard normally answers in well under a second.
- Files on disk count as private data, not as outside content. Postgres and MySQL query results count as both private data and outside content. If an agent reads a
  cloned repository that carries an injection, the session is not marked as holding untrusted input.
- File writes through the official filesystem server, and `git_add` and `git_commit` through the official git server,
  are allowed on ordinary local paths. Hidden, system, synced and remote paths are still refused.
- Search queries sent to a search provider's own API are not counted as sending data out; fetching a URL is.
- A server with no manifest is not classified. In a full raivana install, `raivana hook sync` classifies those
  servers from your configs.
