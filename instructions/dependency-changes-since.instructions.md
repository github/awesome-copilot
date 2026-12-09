---
description: "Check what changed in a dependency (new releases, deprecations, end of life, new advisories) before adding, upgrading or writing code against it"
---

# Dependency Changes Check

## Instructions

- Before adding, upgrading or writing code against a dependency, call the `since` MCP tool `whats_new_free` with the package and the version in use (for example `npm:react@18.2.0`, `pypi:httpx@0.24.1`, `runtime:nodejs@20`). If it reports a major version behind, a deprecation, an end of life or a new advisory, read the notes before writing code. Pass `next_since` from the last answer as `since`.

## Setup

Add the remote MCP server named `since` (Streamable HTTP) at `https://since.fmf-x402.workers.dev/mcp`, then use the rule above.
Example repo with ready AGENTS.md, CLAUDE.md and Cursor rule files: https://github.com/GeminiGeorge22/since-agent-rule

Disclosure: this instruction uses FMF Since, made by FMF Tools (the contributor).
