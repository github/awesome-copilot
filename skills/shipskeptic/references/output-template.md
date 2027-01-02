# ShipSkeptic report template

Keep the final report focused. Replace instructions in brackets with evidence.

```markdown
# ShipSkeptic review: [repository]

**Review target:** [commit/tag or date]
**Provisional audience:** [narrow audience]
**Outcome being promised:** [concrete result]

**Verdict:** GO | GO WITH FIXES | INCOMPLETE | NO-GO
**Surface score:** N/100 ([verdict phrase])

Choose the verdict from open findings: any open P0 means `NO-GO`; no open
P0 but an open P1 means `GO WITH FIXES`; with no open P0 or P1, use `GO` only
when central claims and first-use evidence are accessible, otherwise use
`INCOMPLETE`. Treat P2 findings as optional polish, and do not automatically
block a safe file-only review that did not execute commands. The surface score
and verdict phrase never override that finding-based verdict. A `95/100`
surface score with an open P0 finding is still `NO-GO`.

## Surface scoring

Use the mechanical score when the bundled scanner runs. When scanning is
unavailable, score only evidence inspected in this review and follow the same
rules as `references/rubric.md`.

| Signal | Points |
| --- | ---: |
| README overview | 10 if README exists with length >= 300 and first paragraph >= 40; 5 if README exists but misses a threshold; 0 if absent |
| Scannable structure | 6 for >= 3 headings; 3 for 2; 0 otherwise |
| Quickstart with command | 8 for matching heading plus runnable command; 4 for heading or shell block only; 0 otherwise |
| Runnable command | 8 in README; 4 for `examples/`, `example/`, or `samples/` file; 0 otherwise |
| Visible proof | 10 for visible visual/demo; 5 for `assets/`, `examples/`, or `docs/` media file only; 0 otherwise |
| Verification path | 10 for executable tests or a visible documented test command; 0 otherwise |
| CI workflow | 8 for runnable workflow; 4 for workflow without an executable step; 0 otherwise |
| License | 10 if recognized; 5 if a project license file exists but is unrecognized; 0 if absent |
| Metadata | 8 for complete name and description; 4 for an incomplete supported manifest; 0 otherwise |
| Contribution path | 6 if present; 0 otherwise |
| Support/security route | 6 for a SECURITY/SUPPORT file, issue template, README heading (`Support`, `Security`, `Help`, `FAQ`/`FAQs`, or `Getting Help`), or supported manifest destination; 0 otherwise |
| Release evidence | 5 for changelog or git tag; 0 otherwise, including unreadable external gitdir |
| Hygiene | 5 if both files exist; 2 if one exists; 0 otherwise |

| Surface score | Verdict phrase |
| ---: | --- |
| 90-100 | Launch-ready surface |
| 75-89 | Close; proof gaps remain visible |
| 55-74 | Useful project, weak launch surface |
| 0-54 | Not ready for a cold visitor |

If a key artifact or behavior cannot be accessed, write `not verified` and
explain what would verify it. Do not invent a score or award `pass` without
evidence. The surface score does not measure product quality or launch safety,
and its verdict phrase cannot override the P0/P1/P2 verdict rule above.

## 30-second replay

| Question | What a stranger sees | Assessment |
| --- | --- | --- |
| What is this? | [evidence or "not answered"] | clear / vague / missing |
| Who is it for? | [evidence] | clear / vague / missing |
| What result do I get? | [evidence] | concrete / generic / missing |
| How do I try it? | [evidence] | immediate / findable / hidden |
| Why believe it? | [evidence] | verified / weak / missing |

## First-win check

**Shortest path inspected:** [commands/sections]
**Execution:** executed in a temporary copy / not executed
**Observed result:** [result or what blocked verification]
**Missing prerequisites:** [list or "none found"]

## Findings

### P0 - blocks trust or first use

1. **[finding]**
   - Evidence: `[path:line]` or [observed behavior]
   - Visitor impact: [specific consequence]
   - Smallest credible fix: [one concrete change]
   - How to verify: [check to run or artifact to inspect]

### P1 - fix before a serious launch

1. **[finding]**
   - Evidence: [...]
   - Visitor impact: [...]
   - Smallest credible fix: [...]
   - How to verify: [...]

### P2 - optional polish

- [only include useful, evidence-backed polish]

## Ethical launch plan

- Audience: [who this is genuinely for]
- Primary channel: [one channel the user chose or proposed for approval]
- Story: [problem -> real demo -> limitation -> lesson]
- Day-by-day actions: [short sequence from references/launch-plan.md]
- Success signals: [meaningful user actions, not vanity engagement]
- Guardrails: no fake accounts, bought engagement, spam, or undisclosed AI

## Fixes that would change the verdict

[List the smallest set of changes that would make the repository ready.]
```

Omit empty sections rather than writing filler. Do not assign a numeric score
to product quality from documentation signals alone.
