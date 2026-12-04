---
description: "Run Soloknuckle production hygiene checks before claiming code is complete"
applyTo: '**'
---

# Soloknuckle

Use `npx -y soloknuckle@1.3.6 check` before claiming a change is complete. If `soloknuckle` is already a pinned project-local dependency, use `npx soloknuckle check` from the project.

- Treat secret scanning, forbidden-pattern scanning, lint/typecheck/tests, and quick accessibility checks as required pre-ship hygiene when available.
- Review failures instead of disabling checks; fix the underlying issue.
- Do not claim a check passed unless it actually ran.
- Keep secrets out of commits, logs, prompts, and generated output.
- For AI-agent-native workflows, `npx -y soloknuckle-mcp@1.3.6` exposes soloknuckle hygiene checks over MCP.
