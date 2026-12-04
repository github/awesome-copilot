---
description: "Run Soloknuckle production hygiene checks before claiming code is complete"
---

# Soloknuckle

Use `npx soloknuckle check` before claiming a change is complete.

- Treat secret scanning, forbidden-pattern scanning, lint/typecheck/tests, and quick accessibility checks as required pre-ship hygiene when available.
- Review failures instead of disabling checks; fix the underlying issue.
- Do not claim a check passed unless it actually ran.
- Keep secrets out of commits, logs, prompts, and generated output.
- For AI-agent-native workflows, `npx -y soloknuckle-mcp` exposes soloknuckle hygiene checks over MCP.
