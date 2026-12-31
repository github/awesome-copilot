# ShipSkeptic report template

Keep the final report focused. Replace instructions in brackets with evidence.

```markdown
# ShipSkeptic review: [repository]

**Review target:** [commit/tag or date]
**Provisional audience:** [narrow audience]
**Outcome being promised:** [concrete result]

**Verdict:** GO | GO WITH FIXES | NO-GO
**Surface score:** N/100 ([verdict phrase])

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
