# Open PR Board

Handled errors also offer an optional **Send to agent** action. It requests a child
session to investigate the error; retry and recovery controls stay unchanged.
Creation is only confirmed after the parent agent reports the actual child ID.
See [canvas error handoff](../../../docs/maintainers/canvas-evidence-and-metrics.md#optional-error-handoff)
for privacy, pending-state and failure behavior.

A canvas for triaging the repository's open pull requests, modelled on the
External Plugin Review Board. It pulls open PRs with the `gh` CLI, lets the agent
review them against this repo's own review rules, sorts them into recommendation
buckets, and applies confirmed review, close, and merge actions through the
authenticated `gh` CLI.

## What it does

- **Automatic refresh** — fetches open PRs every 15 minutes while the canvas is open,
  using the same read-only path as manual Refresh. Concurrent fetches are shared;
  closing the canvas stops its timer. Existing reviews, queue tokens, manual buckets,
  decisions, selection, and staged feedback are retained for PRs still on the board.
  Refresh does not start AI reviews or write to GitHub. Failures show an error without
  clearing the board, and the next scheduled or manual refresh can retry.
- **Buckets** — `Unreviewed`, `Reviewing`, `Close`, `Probably reject`,
  `Needs attention`, `Approve`, `Actioned`. `Request changes` and `Needs insight`
  remain distinct AI recommendations, shown together in `Needs attention` with
  their reason visible on each card. `Probably reject` parks a likely-negative
  contribution for a specific maintainer check; it does not close the PR or post
  feedback. Dragging a card overrides the AI recommendation. Cards are sorted
  oldest to newest by creation date.
- **AI reviews** — "Review pending" queues eligible PRs that have never been
  reviewed or whose review is stale; parked recommendations and manual holds are
  excluded. The prompt tells the session to fan the work out to background agents
  (one per PR, or small batches) so the main conversation stays free. The agents record structured results
  (rationale, repo fit, compliance, differentiation, risks, validation, confidence,
  suggested comment) through a canvas action.
- **State tracking** — each PR remembers whether it has been reviewed, when, what the
  agent concluded, any manual move, and any decision you recorded. A PR whose reviewed
  head commit changes is flagged `PR changed` and may be picked up by the next review
  pass; metadata-only updates do not make a review stale. Close, Probably reject,
  Needs insight, and manually moved cards are parked from automatic rereview; a head
  change flags them but does not silently queue another review. PRs with submitted
  feedback or requested changes return to Unreviewed after new commits; the previous
  action remains in history.
- **Re-review** — request a guided pass on one PR. Parked or unchanged PRs require
  new evidence or maintainer direction. Follow-up instructions carry the prior
  recommendation and findings so the agent reports resolved, unresolved, and new
  concerns instead of repeating resolved feedback.
- **Column actions** — approve + merge when ready, request changes for `request-changes`
  recommendations in Needs attention, or close items in Close. Parked and neutral
  maintainer-judgement cards are not automatically re-reviewed; bulk request-changes
  applies only to cards whose recommendation is `request-changes`.
  **Re-review all** explicitly queues each eligible card in a column, including
  cards hidden by search; one shared guidance prompt is required if any card is
  parked or has an unchanged review. Queued and actioned cards are excluded.
  Each PR uses the guided review workflow and reports individual failures.
  Confirmation previews the exact staged comments; requests for changes and bulk
  closes require feedback on every PR.
  Drawer edits remain staged when switching cards in the current browser session. Queued and
  actioned PRs are excluded; individual errors and partial-success warnings are surfaced without
  automatic retries.
- **Labels** — GitHub labels render on every card in their own colours, blended toward
  the app theme so they stay readable in both light and dark mode.
- **Detail drawer** — AI review, description, conversation, changed files, and checks.
  AI review fields render Markdown, including links, lists, tables and code. Raw HTML is
  displayed as text, and images are not loaded.
  Keyboard focus stays inside the modal drawer and returns to its card on close.
  Use Left/Right arrows or Home/End to switch detail tabs.
  Clicking outside the drawer or successfully submitting an item action closes it;
  failed actions leave it open so you can correct or retry them.
- **Approve and run checks** — cards identify workflow runs awaiting execution
  approval. Open **Checks**, inspect the linked workflow and contributor code, then
  explicitly confirm **Approve and run checks** for a specific run, attempt, and
  commit. This uses GitHub's workflow approval endpoint via `gh api`, not a PR approving
  review, re-run, auto-merge, or required-check bypass. The board refreshes after
  success and records workflow execution approval in history without changing the
  PR's triage bucket, review queue, or staged feedback. Execution events do not
  calibrate AI review strictness.
  `ACTION_REQUIRED` checks are shown as needing attention, not test failures:
  submission gates can require PR reviews rather than execution approval.
  Queued/running checks, actual failures, deployment/environment approvals, private
  forks are not eligible. Public same-repository PRs (including bot-created external
  plugin PRs) and public forks are supported. Only `pull_request` runs with no jobs
  and an `action_required` conclusion are offered, so executed submission gates
  are not mistaken for execution approvals. Only the latest run for each workflow
  associated with this PR at the current head is offered; runs associated only
  with another PR do not displace it. Discovery errors remain visible as a fixed
  failure indicator, without retaining raw tool errors; refresh to retry.
  Unassociated runs are matched by repository IDs, branch, and exact SHA.
  The authenticated `gh` account needs repository write access and token access to
  Actions; GitHub enforces final eligibility and permissions. Errors are surfaced,
  never automatically retried. After an unconfirmed write, inspect the run on GitHub
  before retrying. Run state and PR head are checked again immediately before the
  write, but GitHub's approval API provides no atomic SHA/attempt precondition.
- **GitHub actions** — submit feedback, request changes, close a PR, or approve it and
  merge immediately when eligible, otherwise enable auto-merge with a merge commit.
  **Approve + merge when ready**, individually or
  in bulk, also discovers and authorizes workflows explicitly associated with the PR
  and awaiting execution approval at the reviewed commit before requesting a merge.
  Unassociated runs remain available for individual confirmation in Checks. Confirming
  this action authorizes running contributor code; required checks are not bypassed.
  Discovery failure stops before submitting a review. A workflow approval failure leaves the PR review
  submitted, reports the error, and does not request a merge. Successful workflow
  approvals are recorded separately in history, including partial successes.
  Each action needs two clicks to confirm and
  is also recorded in local board history. Approval is pinned to the board's commit
  SHA displayed by the client, and merging requires that same head commit.
  A changed head automatically reloads an open preview; approval is unavailable until
  that preview has loaded. Bulk approval skips stale AI reviews. If the head changes,
  review the new commit before approving again.
  Queued reviews and manual approval moves retain their original commit SHA, so a
  refresh cannot carry those approval choices onto newer commits. Legacy reviews or
  approval moves without a recorded SHA must be reviewed or explicitly moved again.
  Moves carry the client's displayed SHA even if polling updates the board before the
  request arrives. Delayed feedback actions retain their original SHA so new commits
  still return to Unreviewed. A successful refresh retries a failed open preview.
  Feedback completed for an older head is recorded only in history, preserving any
  review queue, completed review, or manual bucket already created for the newer head.
  Any retained review, queue, or manual bucket belonging to the older head is cleared.
  Feedback requests also carry the displayed SHA and are rejected if polling has
  already discovered a newer head before dispatch.
  Only one GitHub action can run per PR at a time.
- **Reset board** — after a second click to confirm, clear every local AI review,
  queued review, manual move, recorded action, and history entry, then reload open PRs.
  Reset never undoes or changes anything on GitHub.

## Requirements

The [`gh` CLI](https://cli.github.com) must be installed and authenticated with access
to the repository. Everything the board reads — listing, detail, checks — goes through
`gh`; the bulk PR list uses paginated REST, while per-PR checks and review metadata are
fetched separately. Confirmed drawer actions use the same authenticated account to
submit reviews, close pull requests, and merge or enable auto-merge. Your GitHub permissions and
repository branch-protection rules still apply.

## State

Board state lives in
`<session.workspacePath>/extensions/open-pr-board/state/<owner>__<repo>.json`, one
file per repository. This is Copilot's session-state workspace, not the repository
checkout. State survives extension reloads and resuming the same session; a new
session has its own board. Infinite sessions must be enabled to provide the workspace.
Keeping writes outside the extension folder avoids invalidating its safety fingerprint.
State previously stored in the extension folder is not imported; boards start fresh.
Use **Reset board** (or the `reset_board` action) to clear reviews and history without
touching GitHub.

## Agent actions

| Action           | Purpose                                                                 |
| ---------------- | ----------------------------------------------------------------------- |
| `get_board`      | Current buckets, counts, per-PR commit SHA, and approval staleness.     |
| `refresh`        | Re-fetch open pull requests from GitHub.                                |
| `start_review`   | Queue eligible unreviewed or head-changed PRs; skip parked recommendations and manual holds. |
| `start_rereview` | Queue a guided re-review; new evidence or direction is required for parked or unchanged PRs. |
| `record_review`  | Record structured review results (used by the agent, not by hand).      |
| `move_item`      | Move a PR to a different bucket.                                        |
| `reset_board`    | Clear local reviews, actions, and history, then reload open PRs.        |
| `get_pr`         | Full detail for one PR: body, comments, reviews, files.                 |
| `close_pr`       | Close explicitly selected PRs and optionally post supplied closing comments. |
| `submit_feedback` | Publish COMMENT reviews with the supplied feedback.                   |
| `request_changes` | Publish REQUEST_CHANGES reviews with the supplied feedback.            |
| `approve_and_auto_merge` | Approve selected commits and eligible associated workflows, then merge when eligible or enable auto-merge. The action name is retained for compatibility. |

The four GitHub decision actions accept `{repo, confirmed: true, items:
[{number, headRefOid, comment}]}`. Use one item for an individual action or up to
100 unique PRs for a scoped batch. Supply the exact displayed commit and authorized
public text for every target; no AI suggestion or browser-staged draft is inserted
automatically. Feedback and requested changes require non-empty comments; close
and approval permit an explicitly empty comment.

Invoke these actions only after explicit user authorization of the action, target
scope, and public text. An explicit scoped bulk request can authorize the whole
batch without repeated per-PR prompts. If scope or text remains undecided, confirm
the batch once in the conversation. Approval authorization includes the button's
execution of eligible PR-associated workflows and immediate merging when eligible; unassociated runs still
need separate confirmation in Checks. An AI recommendation, an Approve bucket,
or `move_item` alone never authorizes a GitHub write. The SDK does not authenticate
human versus agent callers: `confirmed` records the caller's confirmation protocol,
not an independent credential or proof of human approval. Existing UI two-click
and bulk-preview confirmations remain unchanged.

The repository must match the open canvas. Batches snapshot their supplied targets
and comments, run sequentially, and return `results` for every PR. Missing,
queued, already-actioned, or changed targets fail individually; other selected
targets continue. Remote helpers check that the PR is still open at the selected
head and pin reviews to that commit. GitHub closing and workflow approval APIs
have no atomic head precondition, so a concurrent change after the final read
cannot be prevented. Merge requests use
`gh pr merge --auto --merge --match-head-commit <reviewed-sha>` without `--admin`.
GitHub CLI selects a normal immediate merge when eligible, auto-merge when blocked,
or the repository's required merge queue. An `UNSTABLE` status alone is not used
to authorize a merge, and no retry or error-triggered merge fallback is performed.
GitHub still enforces required checks and branch rules. The board confirms the
result with a read-only query and reports `merged`, `merge-queued`, or
`auto-merge-enabled` only for the reviewed head. An unconfirmed result is a warning,
not proof that no merge occurred.
Partial successes, including a posted review followed by workflow or merge
failure, retain their successful writes and report warnings. No action retries
automatically; inspect GitHub before retrying an uncertain write.

## Review rules

The agent reads [`review-guidance.md`](./review-guidance.md), which layers PR-specific
procedure on top of `.github/skills/code-review/SKILL.md` and
`.github/copilot-instructions.md`. Awesome Copilot plugin additions and updates also
use the [dedicated plugin-review skill](../../skills/awesome-copilot-plugin-review/SKILL.md)
and its calibration cases; its admission assessment does not replace ordinary PR checks.
AI evidence gathering is read-only: the agent never
edits files or runs write commands against the PR. Only an explicitly authorized
GitHub decision action (drawer, column, or agent-callable) writes to GitHub.

Review results require the exact queue token from the current review request.
Results arriving after a manual move, reset, or replacement review are rejected.

`suggestedComment` is public feedback ready to post verbatim as the maintainer
addressing the PR author, with concrete evidence and actionable changes or a clear
decision. Maintainer-only advice stays in internal fields such as `rationale`,
`risks`, and `checkNext`; board terminology and claims of completed GitHub actions
do not belong in the comment. Uncertainty must remain explicit. Every AI review
must include a non-empty `suggestedComment` in every bucket; `record_review` skips
results without one. When there is no corrective feedback, the comment is a brief,
courteous message limited to what the evidence supports. Existing stored reviews
are not rewritten; re-review a PR to generate a new suggestion.

For an empty draft in the **Approve** bucket (for example a legacy review, a
manually moved card, or a cleared draft),
**Add suggested comment** offers an optional, explicitly labelled generic thank-you
template. It does not claim individualized feedback, completed validation, approval,
or merging. Nothing is inserted automatically, and existing non-empty suggestions
or edited drafts are never replaced. Queued, actioned, and busy items cannot use
the helper.

Adding the template only stages text in the existing editable Draft comment box;
it makes no GitHub request and does not change the stored AI review. Edit it or
clear it to approve without a comment. Clearing does not reinsert the template.
Drafts, including explicit empty drafts, survive card switches and board refreshes
in the current browser session, not page reloads. Individual and column actions
continue to use the staged draft and require their existing explicit confirmation.

## Regression tests

Run `node --experimental-vm-modules --test .github/scripts/canvas/boards/open-pr-board/open-pr-board-actions.test.mjs`
to check registered agent actions, individual/bulk execution, scoped confirmation,
stale and denied targets, shared locks, exact public text, and partial auto-merge outcomes.

Run `node --experimental-vm-modules --test .github/scripts/canvas/boards/shared/board-periodic-refresh.test.mjs` to check
automatic refresh cadence, concurrent/manual refreshes, state preservation, errors, and disposal.
Run `node --test .github/scripts/canvas/boards/shared/board-column-order.test.mjs` to check oldest-first column ordering.
Run `node --test .github/scripts/canvas/boards/open-pr-board/open-pr-board.test.mjs` from the repository root. GitHub writes
are tested with injected in-process fakes, never the authenticated CLI.
Run `node --test .github/scripts/canvas/boards/open-pr-board/open-pr-board-workflow-approval.test.mjs` to check fork and
same-repository workflow discovery, combined approval and auto-merge, explicit
confirmation, stale state and permission guards, shared action
locking, success, and errors without remote mutations.
Run `node --test .github/scripts/canvas/boards/open-pr-board/open-pr-board-prompt-security.test.mjs` to check bounded,
untrusted prompt metadata, safe discovery-error persistence, and calibration that
excludes workflow execution events.
Run `node --test .github/scripts/canvas/boards/shared/board-bulk-actions.test.mjs` to check column confirmation, staged feedback,
queue exclusions, and partial failures using in-process fakes.
Run `node --test .github/scripts/canvas/boards/shared/board-preview.test.mjs` to check preview dismissal and in-flight actions.
Run `node --test .github/scripts/canvas/boards/open-pr-board/open-pr-board-drag.test.mjs` to check native card dragging and transfer data.
Run `node --experimental-vm-modules --test .github/scripts/canvas/boards/shared/board-state-storage.test.mjs` to check
both canvases' session-scoped persistence without accessing GitHub.
