---
name: eval-plan
description: "Write the evaluation plan for an AI feature before building it. Use when an AI feature is proposed or scoped and no one can say how quality will be judged. Derives eval criteria from failure modes, designs offline and online evaluation, sets a north-star metric with guardrails, and ends with pass/fail launch gates. Decides quality before code, so eval-driven development and agent evaluation have a plan to implement."
---

# Eval Plan for AI Features

## What this skill does

Most AI features ship with a demo and a dashboard, but no written answer to the question that matters first: how will we know if this is good enough to launch, and how will we know if it gets worse?

This skill writes that answer before building starts. It turns a feature idea into an evaluation plan: the failure modes that define quality, the offline cases that test them, the launch bar set in advance, the online checks that follow, and the pass/fail gates that decide whether the feature ships, stays, or rolls back. It is a planning skill, not an implementation skill. It produces a decision document; other skills build the harness and run the evals against it.

## When to use it

- An AI feature, agent, or copilot is proposed or scoped, and no one can state how quality will be judged.
- A team is about to build prompts, retrieval, or an agent workflow without agreed success criteria.
- A shipped AI feature is being judged only by usage or vibes, and the team needs a quality bar it can defend.
- A launch review, gate, or go/no-go decision needs written criteria instead of opinions.

## When not to use it

- The eval plan already exists and the work is now building the harness, writing evaluators, or running tests. For a Python application, use `eval-driven-dev` to implement the pipeline. For other stacks, use the harness appropriate to that stack; the plan in this skill (criteria, dataset, gates) still applies, but the `eval-driven-dev` pipeline itself is Python-only.
- The work is improving a single agent output through self-critique or refinement loops. Use `agentic-eval` for evaluation patterns on outputs.
- The feature is deterministic software with no model output to judge. Standard tests and acceptance criteria are enough; an eval plan adds nothing.
- The pain behind the feature is not yet proven. Prove the pain first, then plan the evals. A well-measured feature nobody needed is still a miss.

## How this differs from the existing eval skills

- `eval-driven-dev` builds an evaluation pipeline for a Python application once it exists. This skill plans before an application exists: the criteria, dataset design, and launch bar that pipeline should test against.
That handoff applies to Python applications; it does not send non-Python work to the Python pipeline.
- `agentic-eval` covers patterns for evaluating and refining agent outputs after they exist. This skill decides, before building, which outputs matter, which failures are unacceptable, and what score is good enough to ship.
- `prd` writes product requirements, including an evaluation strategy bullet for AI-powered features. This skill is the full evaluation plan behind that bullet: cases, thresholds, guardrails, and gates.

Use this skill first to decide quality. Use `eval-driven-dev` and `agentic-eval` afterwards to build and run against the plan.

## The rule

No launch bar may be set after seeing results.

The thresholds, the guardrails, and the kill criteria are written before the first eval run, derived from the cost of being wrong and the quality of what the user has today. A bar moved after the numbers come in is not a bar.

## Workflow

Work the steps in order. Do not skip to dataset building before the failure modes are named, and do not set thresholds after results are known.

### Step 1. Name the failure modes

Ask: what does wrong look like for this feature, in the user's world?

List 4 to 8 failure modes, each stated as a concrete user-visible outcome, not a model property. "Hallucination" is a category. "The draft reply quotes a refund amount the policy does not allow" is a failure mode.

Cover at least these angles where they apply:

- Wrongness: false, invented, or unsupported content presented as fact.
- Retrieval: for retrieval-based features, the right source never reached the model, or the answer ignored the source it received.
- Scope: an agent takes an action beyond what the user asked for or approved.
- Tone and trust: output that is technically correct but erodes confidence, or that the user cannot check, correct, or undo.
- Cost and latency: output that is good but too slow or too expensive to serve at the volume expected.

Each failure mode gets one sentence on what the user experiences and one on what it costs if acted on.

### Step 2. Derive criteria from the failure modes

Turn each failure mode into one or two measurable criteria. A criterion names what is judged, how it is judged, and what counts as passing for a single case.

For each criterion, record:

- The failure mode it covers.
- The judge: human rubric, exact check, retrieval metric, or LLM-as-judge with a rubric. LLM-as-judge is a judge that must itself be validated in Step 5, not ground truth by default.
- The unit: per case, per session, or per user, stated explicitly.

Every failure mode from Step 1 must map to at least one criterion. Any criterion with no failure mode behind it is cut.

### Step 3. Design the offline set before building

Bootstrap a predeclared offline set by hand, before the feature is built. Start from 20 to 50 cases as a working range, then record the final size with a written rationale before building: which failure modes each slice of the set covers, why the size fits the risk and variance of the feature, and how uncertainty will be handled. For stochastic outputs, repeat runs or report confidence bounds; a single run average is not a launch decision on its own. Version the set, so a later change is a new version, not a silent edit. The set is the contract: a release that falls below the baseline beyond the predeclared tolerance does not ship.

Include, in every set:

- Realistic cases. Cases drawn from real user inputs enter the set only after approved de-identification and redaction, and secrets, credentials, and regulated data are never copied into the set. When a real case cannot be de-identified safely, replace it with a synthetic case that preserves the failure mode.
- Adversarial cases: the edge cases the team already fears, ambiguous inputs, and inputs designed to trigger each failure mode from Step 1.
- The cases that must never fail: safety, money, legal, or trust-critical cases, marked as blocking. One blocking failure fails the run, whatever the average score.

Label each case with the expected behaviour or rubric, not just the input. Record the source of each case and the date it was written, so staleness can be checked later.

### Step 4. Set the launch bar before building

Write the thresholds now, while they are still honest.

- The overall bar: a threshold on the offline set, for example a minimum pass rate on the labelled cases.
- The per-criterion bar: a floor for each criterion that matters on its own, so a strong average cannot hide a failing safety or accuracy criterion.
- The guardrails: the metrics that must not get worse even if the main metric improves. Typical guardrails are cost per task, latency, escalation rate, and user correction rate.
- The comparison: the bar is derived from the cost of being wrong and the quality of the alternative the user has today, not from a round number. State that derivation in one sentence per threshold. Also record the baseline: the score of what the user has today (the prior release, or the human alternative) measured on the same offline set, and the predeclared tolerance for regression below it. If no baseline exists, say so; measure the prior release or the human alternative on the same offline set before building, and record that score as the baseline. Until such an independent baseline exists, the non-regression condition is NOT EVALUATED and the bar alone governs Gate 1. A run of the new candidate itself never establishes the baseline.

### Step 5. Design online evaluation and judge validation

Offline scores do not prove the feature works for real users. Plan the online half now.

- Online checks: what will be measured in production, on which slice of traffic, and how often it will be reviewed. Include at least one product-outcome measure and at least one model-quality measure, so the two can be compared. Name the single north-star metric explicitly, distinct from the supporting product-outcome and model-quality measures, so the plan states the one outcome the feature exists to move.
- Silent degradation alarm: the condition that fires when the product outcome and the model-quality metric diverge, for example usage rising while quality falls. Write the alarm condition, not just the metrics.
- Judge validation: if LLM-as-judge is used anywhere, validate it against human labels on a sample of the offline set before trusting it. Set the minimum judge-agreement target before sampling, and record it in the plan. If agreement falls below the target, judge scores are non-gating: do not use them to pass a gate until the judge is fixed, replaced with a validated alternative, or the disputed cases are labelled by humans. Record the agreement rate and the cases where judge and human disagree. A judge that has not been validated is reported as unvalidated wherever its scores appear.

### Step 6. Write the pass/fail launch gates

End with gates, not a recommendation. Each gate is a binary check against the bar from Step 4, plus the autonomy decision.

- Gate 1, offline: the offline set passes at or above the bar, with zero blocking failures, and at or above the baseline minus the predeclared tolerance, except on a first run with no baseline, where the non-regression condition is NOT EVALUATED and the bar alone governs.
- Gate 2, guardrails: no guardrail is breached on the beta or shadow slice.
- Gate 3, online readiness: the online checks, the alarm, and the rollback plan are in place and tested. A feature without a tested rollback does not pass this gate.
- Autonomy rung: the starting rung is stated explicitly: suggest, draft, or act. Irreversible actions start at suggest or draft with explicit confirmation, and earn a higher rung only on gate evidence.
- Kill criteria: the numbers that stop the rollout, written in advance, including one condition under which the feature is killed outright rather than fixed.

If any gate fails, the decision is NO-GO for that scope: narrow the slice, fix the failure, or drop the feature. Record which gate failed and what evidence would change the decision. A gate with no evidence is NOT EVALUATED, not PASS and not FAIL. A plan with any gate NOT EVALUATED is NO-GO until the evidence exists.

## Output template

```markdown
## Eval Plan: [feature]

**Feature and user:** ...
**What the user has today:** ...

### Failure modes
1. [User-visible outcome]. Cost if acted on: ...
2. ...

### Criteria
| Criterion | Covers failure mode | Judge | Unit | Pass per case |
|---|---|---|---|---|
| ... | ... | ... | ... | ... |

### Offline set
- Cases: [count], [count] realistic, [count] adversarial, each labelled with expected behaviour
- Blocking cases: ...
- Count by category: ...
- Set version: ...
- Sample-size rationale: ...
- Uncertainty handling: ...
- Source, date, and de-identification: ...

### Launch bar
- Overall threshold: ...
- Per-criterion floors: ...
- Guardrails: ...
- Derivation: ...
- Baseline and tolerance: ... (independent prior-release or human baseline measured on the same offline set; if none exists, non-regression NOT EVALUATED)

### Online evaluation
- North-star metric: ...
- Product outcome: ...
- Model quality: ...
- Silent degradation alarm: ...
- Judge validation: [judge], [sample size], target agreement: ..., agreement: ..., fallback if below target: ...

### Launch gates
- Gate 1 offline: PASS / FAIL / NOT EVALUATED (bar met, zero blocking failures, no regression beyond tolerance; non-regression NOT EVALUATED on a first run with no baseline)
- Gate 2 guardrails: PASS / FAIL / NOT EVALUATED
- Gate 3 online readiness: PASS / FAIL / NOT EVALUATED
- Autonomy rung: suggest / draft / act
- Kill criteria: ...
- Decision: GO / NO-GO (NO-GO while any gate is NOT EVALUATED)
- If NO-GO, gate that failed and evidence needed: ...
```

## Worked example

Feature: AI draft replies for support tickets. (All values below are illustrative.)

Failure modes: the draft quotes a refund the policy does not allow; the draft cites a policy page that does not support the answer; the draft sends a refund action without confirmation; the draft is polite but omits the one fact the customer asked for. Criteria: refund amounts match policy exactly (exact check, blocking); every factual claim cites a retrieved page that supports it (human rubric on a sample, plus citation check); no irreversible action without confirmation (exact check, blocking); the draft answers the customer's question (human rubric).

Offline set: 30 cases, 18 realistic tickets, 12 adversarial, including 5 blocking refund cases. Launch bar: 90 percent pass on the offline set, 100 percent on blocking cases, escalation rate no higher than the current human baseline, cost per ticket within budget. Gates: the feature starts at draft, with the agent sending nothing without a human approving it.

Derivation, cost limit, alarm, and kill criteria: the 90 percent bar sits below perfection because a human checks each draft before sending, so one imperfect draft costs minutes, not money; the 100 percent blocking bar follows from the cost of a wrong refund, which is money out the door. Cost limit: cost per ticket at or below the current human-handled cost per ticket; that cap is what "within budget" means. Alarm: escalation rate rising for three consecutive review periods while draft acceptance stays flat fires the silent-degradation alarm, because usage is holding while quality slips. Kill criteria: two blocking failures in the shadow slice, or the alarm firing twice, kills the rollout outright; one blocking failure returns the feature to human-only drafting until the failing cases are fixed and the offline set passes again.

Set version, source, and uncertainty: offline set version 1, drawn from the support ticket archive for the last 90 days and labelled when the set is frozen. The 30 cases cover all four failure modes, with blocking refund cases over-represented at 5 of 30 because a wrong refund costs money directly. 30 cases fit because only four failure modes are in scope and a human checks every draft before sending. The set is run three times and the reported pass rate is the lowest of the three runs, so a single lucky run cannot pass the gate.

North-star and supporting measures, and judge validation: north-star metric: first-contact resolution rate on tickets the draft touches. Product-outcome measure: share of drafts the agent sends without edits. Model-quality measure: citation check pass rate on factual claims. Judge validation: a senior support lead re-labels a 10-case sample; agreement target 90 percent; below target, a third judge re-labels the sample and the gate stays NOT EVALUATED until agreement is met. Agreement result: the citation check agreed with the lead on 9 of 10 sampled cases, meeting the 90 percent target; the one disagreement, a citation to a related page that did not support the answer, was labelled by the human and counted against the citation criterion.

Baseline, tolerance, and gate results: baseline: current human-handled drafts score 86 percent on the same 30 cases; tolerance: 2 percentage points, so the feature must score at or above 84 percent. Offline run result: 93 percent pass, 100 percent on blocking cases. Per-criterion floors, judged per criterion and never averaged: refund exactness, floor 100 percent: human baseline 100 percent, feature result 100 percent, PASS. Citation support, floor 90 percent: human baseline 87 percent, feature result 93 percent, PASS. No irreversible action without confirmation, floor 100 percent: human baseline 100 percent, feature result 100 percent, PASS. Answers the question, floor 85 percent: human baseline 83 percent, feature result 90 percent, PASS. No criterion regressed beyond tolerance. Rollback evidence: a shadow drill reverted the feature to human-only drafting in under five minutes, and every draft in flight was completed under human review with no ticket left without a draft. Beta slice of 50 tickets at the draft rung, with the alarm and rollback tested in shadow: Gate 2 and Gate 3 PASS. Decision: GO, draft rung only.

## What changes in a Copilot session

The pre-build behavior this skill adds, shown on the same support-ticket feature. The transcript below is illustrative, not a record of a real session: it shows the difference the plan makes to what Copilot does next.

Without the skill, the same request goes straight to implementation. Asked to "add AI draft replies," Copilot writes the reply generator and a test asserting a 95 percent pass rate on ten hand-picked tickets, then reports the demo working. No failure mode was named, the bar was chosen after the score was seen, and nothing in the output says when the feature must stop. Asked "is it ready to ship?", there is no gate to answer from, so the answer is an opinion about the demo.

With the skill loaded, the same request starts with the plan, not the code. Copilot asks for the failure modes first, writes the eval plan using the template above, and sets the launch bar before building: 90 percent overall, 100 percent on blocking refund cases, escalation no higher than the human baseline. The implementation that follows is checked against that plan. When the offline run comes back at 93 percent with one blocking failure, Copilot does not round it up to a pass: Gate 1 requires zero blocking failures, so the answer is NO-GO for that scope, with the failing refund case named and the fix stated.

Three behaviors in that contrast are the skill's contribution, and none of them is ordinary prompting or self-review after the fact:

- The decision document exists before the code, so the implementation has a written bar to meet instead of a demo to admire.
- The bar is fixed before results exist, so a good score cannot move the goalposts after the fact.
- The gate decides, so a failing result produces a named NO-GO and the evidence that would change it, not a softer summary.

## Common mistakes

- Setting the bar after seeing the first results, then calling the result a pass.
- Judging only the average, so one failing safety criterion hides inside a good overall score.
- Building the offline set from easy cases the team already knows the model handles.
- Using LLM-as-judge scores as ground truth without validating the judge against human labels.
- Launching on usage alone, with no quality measure to catch silent degradation.
