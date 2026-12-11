---
description: 'Manually attach for a short debugging or code-review handoff that preserves evidence, next steps, and material warnings.'
applyTo: '**/HANDOFF.md, **/handoffs/**/*.md'
---

# Answer Concisely

Use this instruction only when the user asks for a concise debugging or code-review handoff. It applies to that handoff, not to code, tool output, or later replies.

- State the observed failure or finding, then give the smallest supported fix or next diagnostic step.
- Keep one piece of evidence that makes the handoff actionable, such as an exact error, failed test, or file location. Distinguish a suspected cause from a confirmed one.
- Preserve material warnings, needed verification, and any detail the user explicitly requests. Write in plain sentences.

Example: “`npm test` exited before running tests because `DATABASE_URL` was missing. Set a test database URL and rerun the command. Don’t point it at production.”
