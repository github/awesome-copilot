---
name: 'multi-agent-verification'
description: 'Run work through a team of AI agents where the agent that does the work never certifies it. A separate checker verifies against criteria written before the work starts.'
license: MIT
---

# Multi-Agent Verification

Use this when a job is large enough that one agent pass would leave you with something plausible and no way to know which parts are real.

The canonical skill, templates, and worked example are in Clif Lacata's repository, at `skills/multi-agent-verification`:

https://github.com/cliflacata-svg/multi-agent-verification/tree/v1.0.0/skills/multi-agent-verification

Read that `SKILL.md` and follow it. The notes below are the rule. The linked file is the runbook.

## The rule

The agent that does the work never certifies it. Write the criteria before the work starts. A separate checker then verifies the result against those criteria, starting from the source, not from the worker's own report.

## How to run it

1. Name what done means in a written standard. Each clause needs a check a second agent can re-run.
2. Split the job into tasks. Each task has an objective, inputs, a deliverable path, constraints, and a check.
3. A worker produces the artifact. A checker re-derives the result and returns a pass or located defects.
4. Retry on defects up to a cap, then escalate. A dispute path exists so a checker can be wrong, and so the boss's own output gets checked too.
5. Keep the run state in a `swarm/` directory with a ledger, as the canonical skill specifies.

## Do not

- Let the same agent both produce the artifact and declare it correct.
- Treat a self-report as evidence.
- Check against a stand-in that the worker can satisfy while missing the real intent.
