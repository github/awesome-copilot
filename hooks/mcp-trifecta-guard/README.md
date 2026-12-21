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
  `server-tool` names matched against the servers in `.vscode/mcp.json` and `~/.copilot/mcp-config.json`. It
  identifies the server by the package, image or URL that is launched, so a renamed server is still recognized.
  Servers the host provides, such as Copilot's GitHub server, are recognized by name.
- Uses capability manifests for 30 common servers, among them filesystem, fetch, git, GitHub, GitLab, Azure DevOps,
  Atlassian, Notion, Google Workspace, Slack, Supabase, Postgres, Kubernetes, Playwright and Chrome DevTools. The
  manifests say which tools read private data, which bring in outside content, and which can send data out. Other
  servers pass.
- Denies with `permissionDecision: deny` and a reason naming the earlier calls. On its own errors it denies (fail
  closed).
- Keeps session state and a hash-chained decision log in `~/.raivana/state`, readable only by you. They hold tool
  names and decisions only, never arguments or results. The log rotates at 5 MB.

The script is one standard-library Python file (Python 3.10+), with no network access and no dependencies. It is
generated from [raivana](https://github.com/michaelcgood/raivana) 0.3.6 (Apache-2.0; see `LICENSE` and `NOTICE` in
this folder), where the same check also runs as a config scanner and for other coding clients. Nothing in this hook installs or runs a package.

## Installation

1. Copy the hook folder to your repository:

   ```bash
   mkdir -p your-repo/hooks
   cp -r hooks/mcp-trifecta-guard your-repo/hooks/
   ```

2. Register it in `.github/hooks/mcp-trifecta-guard.json` (the contents of `hooks.json`).
3. Commit to the default branch.

Requires `python3` on the `PATH` (`python` on Windows).

## Limits

- It enforces only what the agent does through MCP tools. Shell commands and built-in tools aren't tracked.
- Copilot runs a hook that times out as if it allowed the call. The guard normally answers in well under a second.
- Files on disk count as private data, not as outside content. If an agent reads a cloned repository that carries an
  injection, the session is not marked as holding untrusted input.
- Search queries sent to a search provider's own API are not counted as sending data out; fetching a URL is.
- A server with no manifest is not classified. In a full raivana install, `raivana hook sync` classifies those
  servers from your configs.
