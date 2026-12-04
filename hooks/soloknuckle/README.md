---
name: "Soloknuckle"
description: "Run pinned Soloknuckle production hygiene checks at session end."
tags: ["hygiene", "security", "testing"]
---

# Soloknuckle

Runs `npx -y soloknuckle@1.3.6 check` on `sessionEnd` to catch secrets, forbidden patterns, lint/typecheck/test failures, and quick accessibility issues before the agent claims completion.

Requires Node.js/npm. No API key.
