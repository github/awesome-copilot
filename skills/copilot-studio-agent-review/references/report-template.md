# Report template

Write the final report in this structure. Counts are **after triage** (confirmed and adjusted findings only). Keep evidence
redacted, cite `file:line`, and link each rule to its Microsoft Learn reference (the finding's `reference`). Manual findings
link to a page named in this skill or to none; never guess a URL.

```markdown
# AGENT REVIEW — <agent name(s)> (<source: package / unpacked solution / clone>)

**Verdict:** <Ready to publish | Ready with fixes | Not ready | Incomplete review>
<one or two sentences: the main reason for the verdict>

| Category | Count |
|---|---|
| Critical | n |
| Warnings | n |
| Security (Critical + Warning) | n |
| Deployment blockers | n |
| Info | n |

## Critical
For each item: **[RULE-ID] Title** — agent / component
- Where: `file:line` (all locations when grouped)
- Evidence: `<redacted evidence>`
- Impact: <what goes wrong, for whom>
- Fix: <specific change, where to make it in Copilot Studio> ([Docs](<reference>))

## Warnings
Same format as Critical.

## Recommended remediation
Ordered plan: security fixes first, then deployment blockers, then grounding and orchestration quality, then the rest. Group
related fixes (for example "set descriptions on these 6 topics") and say who usually owns each step (maker, admin).

## Info
One line per item, grouped by rule.

## Manual review
Checklist items you could evidence, labeled **(manual review)**, plus open questions for the owner (sharing, data policies,
channels, testing).

## Inventory
Per agent: format and source, solution name and version, authentication and access, orchestration mode, instructions length,
topics (active / turned off), tools by type, child agents, knowledge by type, channels, connectors, content moderation,
ungrounded responses, web search.

## Scope and limitations
What was reviewed, SCN-001 items that were not, findings that could not be verified, dismissed findings with the reason, and
assumptions (audience, channels, environment) the verdict depends on.

## Triage log
| # | Rule | Decision | Reason |
|---|---|---|---|
| <scanner number> | <RULE-ID> | confirmed / adjusted to <severity> / dismissed / not verified | <one line: what you saw, or why> |
One row per Critical and Warning finding of the scanner, so anyone can check how the verdict was reached.
```

## Verdicts

Apply the first verdict whose condition holds, in this order:

| Verdict | Use when |
|---|---|
| **Not ready** | Any confirmed Critical finding (exposed data or credentials, deployment blocker, broken reference), Warnings that together make the agent unsafe for its audience, or a blocker confirmed in the manual review (for example a data policy that blocks a connector the agent needs). |
| **Incomplete review** | `complete` is false (any SCN-001, including "no Copilot Studio agent was found"), the scanner could not run, a Critical or Warning finding could not be verified (for example the file or archive member was over the triage read limits), or an applicable blocking check of the manual checklist (sharing, data policies, channels) is neither confirmed by evidence nor by the owner, however many Warnings remain. |
| **Ready with fixes** | No Critical findings or confirmed manual blockers, `complete` is true, every applicable blocking check of the manual checklist is confirmed by evidence or by the owner, and at least one Warning remains; every Warning is verified and has a clear fix the maker can apply before publishing. |
| **Ready to publish** | No Critical or Warning findings remain after triage, `complete` is true, and every applicable blocking check of the manual checklist is confirmed by evidence or by the owner. |

Info findings never decide the verdict on their own, except SCN-001: it means content was not reviewed in full, so it makes
the review *Incomplete review* (see the table). If context makes another Info finding matter (for example SEC-009 web search
for an agent that must answer only from internal policy), promote it to Warning in the report with a one-line reason; it then
counts as a Warning. A dismissed finding (false positive) never decides the verdict; record it with the reason under
limitations.

Calibrate to the audience: an agent for anonymous public users with no tools may accept SEC-002; an internal HR agent may not
accept RAI-001 or SEC-009. State such judgement calls explicitly.
