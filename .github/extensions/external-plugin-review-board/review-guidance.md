# External plugin review guidance

Guidance used by the External Plugin Review Board canvas when the agent performs an AI review of
`external-plugin` + `ready-for-review` submissions in github/awesome-copilot.

## Read these first

Use the canonical
[Awesome Copilot plugin-review skill](../../skills/awesome-copilot-plugin-review/SKILL.md)
and its [calibration cases](../../skills/awesome-copilot-plugin-review/references/calibration.md).
They own the admission, uplift, execution-boundary and publisher-history criteria.
This file supplies board procedure, result mapping and recommendation labels,
not another acceptance checklist.

## Procedure per issue

1. `gh issue view <N> -R github/awesome-copilot --json title,body,author,comments` — read the submission
   form (repo, path, sha, description, author/homepage URLs, notes) and the automated comments:
   "Reviewer signals" table (repo age, stars/forks), quality gate results and warnings, the AGT
   "Contributor Reputation Check" (HIGH/MEDIUM risk), pricing/checkout homepage heuristics, and any
   "Warnings" section. Note any maintainer comments.
2. Inspect the plugin repo at the submitted SHA (read-only), e.g. `gh api repos/OWNER/REPO`,
   `gh api repos/OWNER/REPO/git/trees/SHA?recursive=1`, `gh api repos/OWNER/REPO/contents/PATH?ref=SHA`,
   `gh api repos/OWNER/REPO/commits?per_page=10`. Apply the dedicated skill to the actual installed route
   and relevant downstream implementation, not just the form or repository description.
3. Retrieve related issues for the actual publisher and source repository, including prior decisions and
   changed evidence. Do not count the catalog automation bot as the publisher.
4. Record the skill's evidence using the fields below and the exact review token supplied by the board.
5. Never comment on, label, or modify issues or repos while reviewing. Do not approve/run workflows,
   install plugins or perform paid operations as part of this evidence gathering.

## Calibrate

Before a large batch, glance at recent maintainer decisions to see if the pattern has shifted:

```
gh issue list -R github/awesome-copilot --label external-plugin --state closed --limit 40 --json number,title,labels
```

and read the `/approve` / `/reject` comments on the most recent ones. Prefer
independent maintainer decisions to the same batch's earlier AI-derived approvals.
Local board history can be incomplete or superseded; check GitHub for the actual
reason and subsequent decisions. A duplicate closure is not a security rejection.
For vendor integrations, compare the pinned contribution with the service's own
tools, schemas and instructions as well as a one-line request. Explain the
outcome-changing delta and strongest counterevidence; tool sequencing, credit
checks and confirmations are not sufficient by themselves. State when the
service baseline is unavailable instead of assuming overlap or novelty.

## Recommendation buckets

- `straight-reject` — the shared rubric establishes that the current offering does not belong.
- `probably-reject` — evidence points toward declining, but one named maintainer check could change the decision.
- `needs-review` — a concrete, decision-changing fit, author-fix or execution/provenance question keeps
  the recommendation on hold; explain the evidence and what answer changes the decision.
  Use this neutral hold for `undetermined` uplift when material evidence is unavailable, not a rejection
  for no value or a request for the author to repair a reviewer access failure.
- `accept` — the shared skill's positive inclusion and trust criteria are satisfied. This is still a local
  recommendation, not a maintainer approval or permission to merge. Non-blocking follow-ups and disclosed
  residual risks can accompany it; a failed required spec or quality gate cannot.

## Recording results

Map the skill's evidence into the existing schema:

| Field | Evidence |
| --- | --- |
| `repoFacts` | Inspected repository, source path/version/pin, publisher provenance and relevant decision history |
| `contents` | Shipped outcome, baselines (including the service's own tools), source-supported uplift, strongest counterevidence and execution/data boundary |
| `commercial` | Service, account, payment and data dependencies |
| `signals` | Observed validation, publisher claims, automated signals, inspection limits and any non-standard license |
| `rationale` | Non-empty deciding evidence and counterevidence for a hold or decline; optional for `accept` if counterevidence is recorded in `contents` |
| `checkNext` | An optional array of new actionable checks and explicitly non-blocking follow-ups, kept separate from public feedback |
| `suggestedComment` | Focused maintainer-voice feedback following the skill's comment rules |

For a `needs-review` check, include the decision question, why it matters,
source evidence, what answers would change the recommendation, and whether the
maintainer or submitter can resolve it. If the submitter must answer, suggest a
concise question rather than a broad repair plan. Label optional follow-ups as
non-blocking. A hypothetical issue that cannot change the recommendation is
not a reason to hold the item.

For re-reviews, inspect the existing checklist and its checked and unchecked
states as evidence. Return only new checklist-item strings; the board preserves
existing items and the maintainer's completion choices. An unchecked item never
gates an approval or a column move.

New AI `accept` results require non-empty `repoFacts`, `contents`, `signals` and
`commercial` fields. Holds and declines require a non-empty `rationale`.
Incomplete accept results are skipped; holds or declines without a non-empty
rationale are rejected or skipped with an explicit reason. The previous review
and queue token remain unchanged for a corrected result.
Do not claim a bucket change until recording succeeds. Use `needs-review` for
material gaps rather than inventing evidence or padding fields. Completeness
does not prove correctness, meaningful uplift or safety; the evidence must
support the recommendation and address counterevidence. This gate does not
reclassify saved reviews, explicit manual choices or synthetic first-party
fast-tracking.

Use a bare `/approve` for `accept` (no approval reason is required),
`/reject <reason>` for a decline, and a plain
clarification for `needs-review`; omit a suggestion when no new comment is needed.
Copy `queueId` exactly. Do not fetch a newer token to force a stale result into a
different assignment. Recording stores a complete local review, not a GitHub
decision or a partial field patch.

## Ownership labels

Intake labels submissions by who owns the plugin repository:

- `first party` — owned by a Microsoft/GitHub organization (Microsoft, GitHub, Azure, dotnet, MicrosoftDocs,
  microsoftgraph). The board fast-tracks these straight to `accept` without an AI review. If a maintainer
  explicitly moves one to `Unreviewed`, that opts it out of the fast-track: review it using the same procedure,
  maintainer decision pattern, and recommendation buckets as any other submission. Assess its repo fit,
  usefulness, duplication, and content quality on their merits; first-party ownership is not a reason to
  recommend `accept`.
- `third party` — owned by another organization. This is a signal only; apply the normal decision pattern.
- No ownership label — owned by a user account (or ownership couldn't be determined).
