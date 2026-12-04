---
name: soloknuckle
description: Run pinned Soloknuckle production hygiene checks before shipping; use `npx -y soloknuckle@1.3.6 check`.
---

# Soloknuckle

Use `npx -y soloknuckle@1.3.6 check` before claiming code is complete. If `soloknuckle` is already a pinned project-local dependency, use `npx soloknuckle check`.

- Check secrets, forbidden patterns, lint/typecheck/tests, and quick accessibility.
- Do not disable checks; fix underlying issues.
- Do not claim a check passed unless it ran.
- Keep secrets out of commits, logs, prompts, and generated output.
- For MCP, use `npx -y soloknuckle-mcp@1.3.6`.
