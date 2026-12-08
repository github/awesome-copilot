# Performance Evidence Report

Use only applicable rows and mark omissions. Keep raw artifacts in their
approved storage location; link or identify them without copying sensitive
content into the report.

## Question and metric contract

- Regression or opportunity:
- Primary metric, start and end:
- Custom readiness prerequisites:
- Related FCP/LCP/CLS/TBT/INP definitions:
- Required visible/functional state:
- Success threshold and unacceptable tradeoffs:

## Provenance preflight

- Comparison type: same-build toggle, exact merge base plus candidate, or release/smoke
- Source revisions (including exact merge base and candidate-only diff if applicable):
- Build/run conditions (build mode, render/navigation mode, browser/device, cache/network):
- Candidate scoring status and any mismatch or missing evidence:

| Arm | Requested vs. final route/content | Expected vs. served artifact digest or entry hashes | Requested vs. effective flags (parent and children) | Intended vs. observed code/config path and evidence |
|---|---|---|---|---|
| Control | | | | |
| Treatment | | | | |

## Hypothesis

- Proposed critical prerequisite:
- Single proposed intervention:
- Expected timeline change (earlier gate finish and prerequisite times assumed fixed):
- Falsifying observation:

## Per-run evidence

Keep one row per run. Do not mix summary/footer rows into this table.

| Run ID / time | Candidate | Outcome | Scoring status / reason | Readiness | FCP | LCP + candidate | CLS | TBT/long tasks | INP | Requests/cache | Artifact |
|---|---|---|---|---:|---:|---|---:|---|---:|---|---|
| | | | | | | | | | | | |

Count all outcomes, including failures, retries and missing readiness. Retain
unscored runs with reasons. For matched successful runs report sample count,
median, distribution/range, outliers and predeclared exclusions by candidate.

## Chronological timeline

| Time / range | Thread/resource | Event | Dependency or contention | Evidence |
|---|---|---|---|---|
| | | | | |

Include discovery/download, parse/eval, registration, initialization, data,
construction, readiness, tasks/microtasks/frames, paints and long tasks.

## Critical-path conclusion

Compare typical and slow successful traces within matched cohorts for readiness
and LCP or the target paint. Use finish times at the same dependency join.

| Endpoint / cohort | Run ID (typical or slow) | Last required gate / finish | Next-latest unaffected prerequisite / finish | Slack |
|---|---|---|---|---|
| | | | | |

- Recurring gate(s) and frequency among inspected traces:
- Awaited work:
- Contention evidence versus overlap or unknown:
- Consumer fallback or duplicate work:

## Tradeoffs

| Dimension | Control | Treatment | Interpretation |
|---|---|---|---|
| Readiness and visible primary content | | | |
| LCP candidate/repaint | | | |
| CLS | | | |
| TBT/long tasks/interaction | | | |
| Optional content and navigation | | | |
| Failure/retry behavior | | | |
| Request count/cache identity | | | |

## Scenario matrix

| Scenario/config source | OFF/control | ON/treatment | Ineligible | Coverage / readiness contract evidence |
|---|---|---|---|---|
| Initial client render | | | | |
| Server/prerendered load | | | | |
| Client navigation | | | | |
| Alternate composition/mode | | | | |
| Hidden/restored document | | | | |
| Failure/retry | | | | |
| Rapid/stale navigation | | | | |

## Ranked interventions and ownership

| Rank / intervention | Policy/mechanics owner | Dependency impact | Conditional ceiling (slack, removable delay, assumptions) | Risks |
|---|---|---|---|---|
| | | | | |

## Recommendation, risk and rollback

- Recommended option and why:
- Default/OFF behavior:
- Eligibility boundary:
- Main risks:
- Rollback:
- Blockers attributed elsewhere:

## Exact validation plan

- Focused tests:
- Required visible and functional state at readiness, primary metric, and checks for each:
- OFF/ON/ineligible tests:
- Affected build/lint/type/dependency checks:
- Import/circular edge-set comparison:
- Matched browser or other runtime runs:
- Evidence not run and why:

## Claims and limitations

For each conclusion, state its source, comparison type, scoring status, its
coverage label (`executed`, `analogous/partial`, `rubric-only`, `unexecuted`),
and what remains unverified. Separate unrelated regressions and third-party or
platform blockers from the recommendation.
