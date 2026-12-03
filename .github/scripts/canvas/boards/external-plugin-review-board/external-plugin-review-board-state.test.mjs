import assert from "node:assert/strict";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";

import {
  BoardStore,
  effectiveColumn,
  isReadyForApproval,
  reviewBlockedReason,
} from "../../../../extensions/external-plugin-review-board/lib/state.mjs";

function issue(number, labels = []) {
  return {
    number,
    title: `[External Plugin]: Example ${number}`,
    author: "contributor",
    url: `https://github.com/github/awesome-copilot/issues/${number}`,
    labels: ["external-plugin", "ready-for-review", ...labels],
  };
}

async function createStore(t) {
  const dir = await mkdtemp(path.join(os.tmpdir(), "epr-board-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return new BoardStore(path.join(dir, "board.json"), "github/awesome-copilot");
}

const acceptanceEvidence = {
  repoFacts: "The publisher and exact submitted source revision were inspected.",
  contents: "High uplift: the shipped parser implements the documented domain-specific encoding; its execution boundary was inspected.",
  signals: "Source and published test results were inspected; no contributed code was executed.",
  commercial: "No account, paid service or remote data transfer is required by this fixture.",
};

test("incomplete AI acceptance preserves the review and queue until a complete correction arrives", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1)]);
  store.getItem(1).review = { recommendation: "needs-review", rationale: "Previous assessment." };
  store.getItem(1).manualColumn = "probably-reject";
  await store.markQueued([1], { rereviewGuidance: "Check the actual installed route." });
  const before = structuredClone(store.getItem(1));
  const review = {
    number: 1, queueId: before.queueId, recommendation: "accept",
    rationale: "The source supports the inclusion case.", ...acceptanceEvidence,
  };

  const stale = await store.recordReviews([{ ...review, queueId: "obsolete", contents: "" }]);
  assert.deepEqual(stale.skipped, [{ number: 1, reason: "stale review result" }]);
  for (const field of Object.keys(acceptanceEvidence)) {
    for (const value of [undefined, "", " \n ", 42]) {
      const result = await store.recordReviews([{ ...review, [field]: value }]);
      assert.deepEqual(result.recorded, []);
      assert.equal(result.skipped[0].number, 1);
      assert.ok(result.skipped[0].reason.includes(field));
      assert.match(result.skipped[0].reason, /needs-review/);
      assert.deepEqual(store.getItem(1), before);
    }
  }

  assert.deepEqual(await store.recordReviews([review]), { recorded: [1], skipped: [] });
  const reloaded = await new BoardStore(store.filePath, "github/awesome-copilot").load();
  assert.equal(effectiveColumn(reloaded.getItem(1)), "accept");
  assert.equal(reloaded.getItem(1).review.contents, acceptanceEvidence.contents);
  assert.equal(reloaded.getItem(1).queueId, undefined);
  assert.equal(reloaded.getItem(1).rereviewGuidance, undefined);
});

test("a batch can record an undetermined hold without inventing evidence for an incomplete accept", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1), issue(2)]);
  await store.markQueued([1, 2]);
  const firstToken = store.getItem(1).queueId;
  const result = await store.recordReviews([
    { number: 1, queueId: firstToken, recommendation: "accept", rationale: "Packaging passed." },
    {
      number: 2, queueId: store.getItem(2).queueId, recommendation: "needs-review",
      rationale: "Uplift is undetermined because the pinned source could not be inspected.",
    },
  ]);
  assert.deepEqual(result.recorded, [2]);
  assert.equal(result.skipped.length, 1);
  assert.equal(result.skipped[0].number, 1);
  assert.equal(store.getItem(1).queueId, firstToken);
  assert.equal(effectiveColumn(store.getItem(1)), "reviewing");
  assert.equal(effectiveColumn(store.getItem(2)), "needs-review");
});

test("a complete accept can be recorded without an approval rationale", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1)]);
  await store.markQueued([1]);
  const result = await store.recordReviews([{
    number: 1, queueId: store.getItem(1).queueId, recommendation: "accept", ...acceptanceEvidence,
  }]);

  assert.deepEqual(result, { recorded: [1], skipped: [] });
  assert.equal(effectiveColumn(store.getItem(1)), "accept");
  assert.equal(store.getItem(1).review.rationale, undefined);
  assert.equal(store.getItem(1).queueId, undefined);
  const reloaded = await new BoardStore(store.filePath, "github/awesome-copilot").load();
  assert.equal(reloaded.getItem(1).review.recommendation, "accept");
  assert.equal(reloaded.getItem(1).review.rationale, undefined);
  assert.equal(reloaded.getItem(1).queueId, undefined);
});

test("non-accept rationale preserves the prior review and queue until corrected", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1)]);
  store.getItem(1).review = {
    recommendation: "needs-review",
    rationale: "Previous assessment.",
    reviewedAt: "2026-01-01T00:00:00.000Z",
  };
  store.getItem(1).manualColumn = "probably-reject";
  const invalidRationales = [
    ["omitted", {}],
    ["undefined", { rationale: undefined }],
    ["empty", { rationale: "" }],
    ["whitespace", { rationale: " \t\n\r" }],
    ["unicode whitespace", { rationale: "\u00a0\u2003" }],
    ["null", { rationale: null }],
    ["number", { rationale: 42 }],
  ];

  for (const recommendation of ["needs-review", "probably-reject", "straight-reject"]) {
    await store.markQueued([1], { rereviewGuidance: "Recheck the source." });
    const before = structuredClone(store.state);
    const persistedBefore = await readFile(store.filePath, "utf8");
    const queueId = store.getItem(1).queueId;

    for (const [label, fields] of invalidRationales) {
      const result = await store.recordReviews([{
        number: 1, queueId, recommendation, ...fields,
      }]);

      assert.deepEqual(result.recorded, [], `${recommendation}, ${label}`);
      assert.equal(result.skipped.length, 1);
      assert.equal(result.skipped[0].number, 1);
      assert.match(result.skipped[0].reason, /non-empty rationale/);
      assert.deepEqual(store.state, before);
      assert.equal(await readFile(store.filePath, "utf8"), persistedBefore);
      const reloaded = await new BoardStore(store.filePath, "github/awesome-copilot").load();
      assert.deepEqual(reloaded.state, before);
    }

    const rationale = "The inspected source explains this recommendation.";
    assert.deepEqual(await store.recordReviews([{
      number: 1, queueId, recommendation, rationale,
    }]), { recorded: [1], skipped: [] });
    const corrected = await new BoardStore(store.filePath, "github/awesome-copilot").load();
    assert.equal(corrected.getItem(1).review.recommendation, recommendation);
    assert.equal(corrected.getItem(1).review.rationale, rationale);
    assert.equal(corrected.getItem(1).reviewStatus, "reviewed");
    assert.equal(corrected.getItem(1).queueId, undefined);
  }
});

test("non-accept rationale skips only invalid reviews in a mixed batch", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1), issue(2)]);
  store.getItem(1).review = { recommendation: "accept", rationale: "Previous assessment." };
  await store.markQueued([1, 2]);
  const before = structuredClone(store.getItem(1));

  const result = await store.recordReviews([
    { number: 1, queueId: before.queueId, recommendation: "needs-review", rationale: " \t" },
    {
      number: 2, queueId: store.getItem(2).queueId, recommendation: "straight-reject",
      rationale: "The submitted source does not contain the claimed plugin.",
    },
  ]);

  assert.deepEqual(result.recorded, [2]);
  assert.equal(result.skipped.length, 1);
  assert.equal(result.skipped[0].number, 1);
  assert.deepEqual(store.getItem(1), before);
  const reloaded = await new BoardStore(store.filePath, "github/awesome-copilot").load();
  assert.deepEqual(reloaded.getItem(1), before);
  assert.equal(reloaded.getItem(2).review.recommendation, "straight-reject");
  assert.equal(reloaded.getItem(2).queueId, undefined);
});

test("legacy Check next text becomes one persistent checklist item without gating moves", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1)]);
  const item = store.getItem(1);
  item.review = { recommendation: "needs-review", checkNext: "Check the source.\nKeep this as one item." };
  item.reviewStatus = "reviewed";
  delete item.checklist;
  await store.commit();

  const loaded = await new BoardStore(store.filePath, "github/awesome-copilot").load();
  const [check] = loaded.getItem(1).checklist;
  assert.equal(loaded.getItem(1).checklist.length, 1);
  assert.equal(check.text, "Check the source.\nKeep this as one item.");
  assert.equal(check.checked, false);
  await loaded.updateChecklist(1, { checkId: check.id, expectedRevision: check.revision, checked: true });

  const reloaded = await new BoardStore(store.filePath, "github/awesome-copilot").load();
  assert.equal(reloaded.getItem(1).checklist[0].checked, true);
  await reloaded.moveItem(1, "accept");
  assert.equal(effectiveColumn(reloaded.getItem(1)), "accept");
  await reloaded.moveItem(1, "unreviewed");
  assert.equal(reloaded.getItem(1).review, null);
  assert.equal(reloaded.getItem(1).checklist[0].checked, true);
});

test("re-review merges new checks without overwriting live completion or accepting stale results", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1)]);
  await store.markQueued([1]);
  await store.recordReviews([{
    number: 1, queueId: store.getItem(1).queueId, recommendation: "needs-review",
    rationale: "The checklist needs maintainer review.",
    checkNext: ["First question", "Second question"],
  }]);
  const [first, second] = structuredClone(store.getItem(1).checklist);
  await store.updateChecklist(1, { checkId: first.id, expectedRevision: first.revision, checked: true });
  await store.markQueued([1]);
  const token = store.getItem(1).queueId;
  await store.updateChecklist(1, { checkId: second.id, expectedRevision: second.revision, checked: true });
  assert.deepEqual(await store.recordReviews([{
    number: 1, queueId: token, recommendation: "accept", ...acceptanceEvidence,
    checkNext: ["First question", "New non-blocking follow-up"],
  }]), { recorded: [1], skipped: [] });
  const checks = store.getItem(1).checklist;
  assert.deepEqual(checks.map(({ id, checked }) => [id, checked]), [
    [first.id, true], [second.id, true], [checks[2].id, false],
  ]);
  assert.equal(effectiveColumn(store.getItem(1)), "accept");
  await assert.rejects(store.updateChecklist(1, {
    checkId: first.id, expectedRevision: first.revision, checked: false,
  }), /changed or no longer exists/);

  await store.markQueued([1]);
  const staleToken = store.getItem(1).queueId;
  await store.moveItem(1, "unreviewed");
  const before = structuredClone(store.getItem(1));
  const stale = await store.recordReviews([{
    number: 1, queueId: staleToken, recommendation: "needs-review", checkNext: ["Stale check"],
  }]);
  assert.match(stale.skipped[0].reason, /stale review result/);
  assert.deepEqual(store.getItem(1), before);
});

test("AI results require the active queue token and cannot overwrite a cancelled review", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1), issue(2)]);
  const previous = { recommendation: "needs-review", rationale: "Maintainer-held assessment." };
  store.getItem(1).review = previous;
  store.getItem(1).reviewStatus = "reviewed";
  await store.markQueued([1, 2]);
  await store.moveItem(1, "probably-reject");
  const cancelled = structuredClone(store.getItem(1));
  assert.equal(cancelled.queueId, undefined);
  const result = { recommendation: "accept", ...acceptanceEvidence, checkNext: ["Tokenless check"] };

  for (const queueId of [undefined, "", "guessed"]) {
    const outcome = await store.recordReviews([{ number: 1, queueId, ...result }]);
    assert.deepEqual(outcome, { recorded: [], skipped: [{ number: 1, reason: "stale review result" }] });
    assert.deepEqual(store.getItem(1), cancelled);
  }
  const unqueued = structuredClone(store.getItem(2));
  delete store.getItem(2).queueId;
  const missingActive = await store.recordReviews([{ number: 2, ...result }]);
  assert.match(missingActive.skipped[0].reason, /stale review result/);
  Object.assign(store.getItem(2), unqueued);

  const tokenless = await store.recordReviews([{ number: 2, ...result }]);
  assert.match(tokenless.skipped[0].reason, /stale review result/);
  assert.equal(effectiveColumn(store.getItem(2)), "reviewing");
  assert.deepEqual(await store.recordReviews([{ number: 2, queueId: unqueued.queueId, ...result }]), {
    recorded: [2], skipped: [],
  });
  assert.equal(effectiveColumn(store.getItem(2)), "accept");
  assert.equal(effectiveColumn(store.getItem(1)), "probably-reject");
  assert.deepEqual(store.getItem(1).review, previous);
});

test("invalid checklist suggestions leave the queued review and previous checks intact", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1)]);
  await store.markQueued([1]);
  const before = structuredClone(store.getItem(1));
  const result = await store.recordReviews([{
    number: 1, queueId: before.queueId, recommendation: "needs-review",
    rationale: "The checklist needs maintainer review.", checkNext: ["Valid", " "],
  }]);
  assert.match(result.skipped[0].reason, /non-empty checklist items/);
  assert.deepEqual(store.getItem(1), before);
});

test("loading legacy acceptance and explicit manual choices does not apply the new AI evidence gate", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1), issue(2)]);
  const legacy = { recommendation: "accept", rationale: "Previously recorded.", reviewedAt: "earlier" };
  store.getItem(1).review = legacy;
  store.getItem(1).reviewStatus = "reviewed";
  await store.moveItem(2, "accept");

  const reloaded = await new BoardStore(store.filePath, "github/awesome-copilot").load();
  assert.deepEqual(reloaded.getItem(1).review, legacy);
  assert.equal(effectiveColumn(reloaded.getItem(1)), "accept");
  assert.equal(effectiveColumn(reloaded.getItem(2)), "accept");
});

test("first-party submissions are fast-tracked to accept on refresh", async (t) => {
  const store = await createStore(t);
  const result = await store.syncIssues([issue(1, ["first party"]), issue(2, ["third party"]), issue(3)]);

  assert.deepEqual(result.fastTracked, [1]);
  const first = store.getItem(1);
  assert.equal(effectiveColumn(first), "accept");
  assert.equal(first.reviewStatus, "reviewed");
  assert.equal(first.review.fastTracked, true);
  assert.equal(first.review.suggestedComment, "/approve");
  assert.equal(effectiveColumn(store.getItem(2)), "unreviewed");
  assert.equal(effectiveColumn(store.getItem(3)), "unreviewed");
  assert.deepEqual(store.pendingReview().map((item) => item.number).sort(), [2, 3]);
});

test("first-party submissions are not fast-tracked while intake is pending", async (t) => {
  const store = await createStore(t);
  const pendingIssue = issue(1, ["first party", "awaiting-review"]);
  await store.syncIssues([pendingIssue]);

  const item = store.getItem(1);
  assert.equal(item.review, null);
  assert.equal(item.reviewStatus, "unreviewed");
  assert.equal(effectiveColumn(item), "unreviewed");
});

test("first-party submissions are not fast-tracked in other pending intake states", async (t) => {
  const store = await createStore(t);
  const pendingIssue = issue(1, ["first party", "requires-submitter-fixes"]);
  await store.syncIssues([pendingIssue]);

  const item = store.getItem(1);
  assert.equal(item.review, null);
  assert.equal(item.reviewStatus, "unreviewed");
  assert.equal(effectiveColumn(item), "unreviewed");
});

test("manually overridden first-party submissions are never fast-tracked", async (t) => {
  const store = await createStore(t);
  const overriddenIssue = issue(1, ["first party", "intake-manually-overridden"]);
  await store.syncIssues([overriddenIssue]);

  const item = store.getItem(1);
  assert.equal(item.review, null);
  assert.equal(item.reviewStatus, "unreviewed");
  assert.equal(effectiveColumn(item), "unreviewed");

  await store.syncIssues([issue(1, ["first party", "intake-manually-overridden"])]);
  assert.equal(store.getItem(1).review, null);

  const validationPassed = await store.syncIssues([issue(1, ["first party"])]);
  assert.deepEqual(validationPassed.fastTracked, [1]);
  assert.equal(store.getItem(1).review.fastTracked, true);
});

test("a manual override clears an existing synthetic first-party fast-track", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1, ["first party"])]);

  const result = await store.syncIssues([issue(1, ["first party", "intake-manually-overridden"])]);

  assert.deepEqual(result.fastTracked, []);
  assert.equal(store.getItem(1).review, null);
  assert.equal(store.getItem(1).reviewStatus, "unreviewed");
  assert.equal(effectiveColumn(store.getItem(1)), "unreviewed");
});

test("approval requires ready status and no pending intake label", () => {
  assert.equal(isReadyForApproval(["external-plugin", "ready-for-review"]), true);
  assert.equal(isReadyForApproval(["external-plugin", "ready-for-review", "awaiting-review"]), false);
  assert.equal(
    isReadyForApproval(["external-plugin", "ready-for-review", "requires-submitter-fixes"]),
    false,
  );
  assert.equal(isReadyForApproval(["external-plugin", "rejected"]), false);
});

test("blocked reasons match eligibility, including conflicting labels and missing labels", () => {
  for (const [labels, expected] of [
    [[], /Missing ready-for-review/],
    [["awaiting-review"], /Automated intake is pending/],
    [["requires-submitter-fixes"], /Submitter fixes required/],
    [["ready-for-review", "awaiting-review"], /Automated intake is pending/],
    [["ready-for-review", "awaiting-review", "requires-submitter-fixes"], /Submitter fixes required/],
  ]) {
    assert.equal(isReadyForApproval(labels), false);
    assert.match(reviewBlockedReason(labels), expected);
  }
  assert.equal(reviewBlockedReason(["ready-for-review"]), null);
  assert.match(reviewBlockedReason(), /Missing ready-for-review/);
});

test("a fixes request remains separate from close-based decisions until its label appears", async () => {
  const store = new BoardStore("unused", "github/awesome-copilot");
  store.commit = async () => {};
  store.state.items["42"] = {
    number: 42,
    pendingDecision: { kind: "approve", at: "decision-time" },
    pendingFixesRequest: { commentUrl: "https://github.com/example/comment", at: "request-time" },
  };

  assert.deepEqual(await store.pendingFixesRequestNumbers(), [42]);
  assert.equal(await store.resolvePendingFixesRequest(42, { state: "OPEN", labels: ["ready-for-review"] }), null);
  assert.ok(store.getItem(42).pendingFixesRequest);
  assert.ok(store.getItem(42).pendingDecision);
  assert.deepEqual(await store.resolvePendingDecision(42, { state: "OPEN", labels: ["ready-for-review"] }), null);

  const resolved = await store.resolvePendingFixesRequest(42, {
    state: "OPEN",
    labels: ["requires-submitter-fixes"],
  });
  assert.equal(resolved.commentUrl, "https://github.com/example/comment");
  assert.equal(store.getItem(42).pendingFixesRequest, undefined);
  assert.ok(store.getItem(42).pendingDecision);
  assert.deepEqual(await store.pendingFixesRequestNumbers(), []);

  await store.recordPendingFixesRequest(42, { at: "request-time" });
  await store.syncIssues([issue(42, ["requires-submitter-fixes"])]);
  assert.equal(store.getItem(42).pendingFixesRequest, undefined);
});

test("pending intake cards stay visible but become review-eligible only when ready", () => {
  const store = new BoardStore("unused", "github/awesome-copilot");
  const existingReview = { recommendation: "needs-review", rationale: "Keep this review." };
  const queuedReview = { recommendation: "accept", rationale: "Keep the queued card's prior review." };
  store.state.items = {
    1: { number: 1, labels: ["external-plugin", "awaiting-review"], reviewStatus: "unreviewed" },
    2: {
      number: 2,
      labels: ["external-plugin", "requires-submitter-fixes"],
      reviewStatus: "reviewed",
      review: existingReview,
    },
    3: { number: 3, labels: ["external-plugin", "ready-for-review"], reviewStatus: "unreviewed" },
    4: {
      number: 4,
      labels: ["external-plugin", "awaiting-review"],
      reviewStatus: "queued",
      review: queuedReview,
      queueId: "queued-review",
    },
  };

  const pendingSnapshot = store.snapshot();
  assert.deepEqual(pendingSnapshot.items.map((item) => item.number), [4, 3, 2, 1]);
  assert.deepEqual(
    pendingSnapshot.items.filter((item) => item.reviewEligible).map((item) => item.number),
    [3],
  );
  assert.deepEqual(store.pendingReview().map((item) => item.number), [3]);
  assert.deepEqual(store.pendingReview([1, 2, 3, 4]).map((item) => item.number), [3]);
  assert.match(pendingSnapshot.items.find((item) => item.number === 2).reviewBlockedReason, /Submitter fixes required/);
  assert.equal(pendingSnapshot.items.find((item) => item.number === 3).reviewBlockedReason, null);

  store.getItem(1).labels = ["external-plugin", "ready-for-review"];
  store.getItem(2).labels = ["external-plugin", "ready-for-review"];
  store.getItem(4).labels = ["external-plugin", "ready-for-review"];

  assert.deepEqual(store.pendingReview().map((item) => item.number), [1, 3]);
  assert.equal(store.getItem(2).review, existingReview);
  assert.equal(store.getItem(2).reviewStatus, "reviewed");
  assert.equal(store.getItem(4).review, queuedReview);
  assert.equal(store.getItem(4).reviewStatus, "queued");
  assert.equal(store.getItem(4).queueId, "queued-review");
  assert.ok(store.snapshot().items.every((item) => item.reviewBlockedReason === null));
});

test("first-party submissions are not fast-tracked without a ready-for-review label", async (t) => {
  const store = await createStore(t);
  const pendingIssue = issue(1, ["first party"]);
  pendingIssue.labels = pendingIssue.labels.filter((label) => label !== "ready-for-review");

  await store.syncIssues([pendingIssue]);

  const item = store.getItem(1);
  assert.equal(item.review, null);
  assert.equal(item.reviewStatus, "unreviewed");
});

test("an existing first-party fast-track is cleared while intake is pending", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1, ["first party"])]);
  const pendingIssue = issue(1, ["first party", "awaiting-review"]);
  pendingIssue.labels = pendingIssue.labels.filter((label) => label !== "ready-for-review");

  await store.syncIssues([pendingIssue]);

  const item = store.getItem(1);
  assert.equal(item.review, null);
  assert.equal(item.reviewStatus, "unreviewed");
  assert.equal(effectiveColumn(item), "unreviewed");
});

test("fast-track applies when an existing card gains the first party label", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1)]);
  const result = await store.syncIssues([issue(1, ["first party"])]);

  assert.deepEqual(result.fastTracked, [1]);
  assert.equal(effectiveColumn(store.getItem(1)), "accept");
});

test("removing the first-party label clears the synthetic fast-track", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1, ["first party"])]);

  await store.syncIssues([issue(1, ["third party"])]);

  const item = store.getItem(1);
  assert.equal(item.review, null);
  assert.equal(item.reviewStatus, "unreviewed");
  assert.equal(effectiveColumn(item), "unreviewed");
  assert.deepEqual(store.pendingReview().map((pending) => pending.number), [1]);
});

test("removing the first-party label preserves decisions, manual buckets, and queued re-reviews", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([
    issue(1, ["first party"]),
    issue(2, ["first party"]),
    issue(3, ["first party"]),
  ]);
  await store.recordDecision(1, { kind: "approve", at: new Date().toISOString() });
  await store.moveItem(2, "probably-reject");
  await store.markQueued([3], { rereviewGuidance: "Re-check the submission." });
  const queued = store.getItem(3);
  const queueId = queued.queueId;
  const queuedReview = queued.review;

  await store.syncIssues([issue(1, ["third party"]), issue(2, ["third party"]), issue(3, ["third party"])]);

  assert.equal(store.getItem(1).review, null);
  assert.equal(store.getItem(1).decision.kind, "approve");
  assert.equal(effectiveColumn(store.getItem(1)), "actioned");
  assert.equal(store.getItem(2).review, null);
  assert.equal(store.getItem(2).manualColumn, "probably-reject");
  assert.equal(effectiveColumn(store.getItem(2)), "probably-reject");
  assert.equal(store.getItem(3).reviewStatus, "queued");
  assert.equal(store.getItem(3).queueId, queueId);
  assert.equal(store.getItem(3).rereviewGuidance, "Re-check the submission.");
  assert.deepEqual(store.getItem(3).review, queuedReview);
});

test("pending intake refreshes preserve review, manual, queued, and fast-track dismissal state", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([
    issue(1),
    issue(2),
    issue(3),
    issue(4, ["first party"]),
  ]);

  const aiReview = { recommendation: "needs-review", rationale: "Keep this review." };
  store.getItem(1).review = aiReview;
  store.getItem(1).reviewStatus = "reviewed";
  await store.moveItem(2, "probably-reject");
  await store.markQueued([3], { rereviewGuidance: "Re-check this submission." });
  await store.moveItem(4, "unreviewed");

  await store.syncIssues([
    issue(1, ["awaiting-review"]),
    issue(2, ["requires-submitter-fixes"]),
    issue(3, ["awaiting-review"]),
    issue(4, ["first party", "requires-submitter-fixes"]),
  ]);

  assert.deepEqual(store.getItem(1).review, aiReview);
  assert.equal(store.getItem(2).manualColumn, "probably-reject");
  assert.equal(store.getItem(3).reviewStatus, "queued");
  assert.equal(store.getItem(3).rereviewGuidance, "Re-check this submission.");
  assert.equal(store.getItem(4).fastTrackDismissed, true);

  const result = await store.syncIssues([
    issue(1),
    issue(2),
    issue(3),
    issue(4, ["first party"]),
  ]);

  assert.deepEqual(result.fastTracked, []);
  assert.deepEqual(store.getItem(1).review, aiReview);
  assert.equal(store.getItem(2).manualColumn, "probably-reject");
  assert.equal(store.getItem(3).reviewStatus, "queued");
  assert.equal(store.getItem(4).fastTrackDismissed, true);
  assert.equal(store.getItem(4).review, null);
});

test("fast-track does not override an existing review or manual bucket", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1), issue(2)]);
  store.getItem(1).review = { recommendation: "needs-review", reviewedAt: new Date().toISOString() };
  store.getItem(1).reviewStatus = "reviewed";
  await store.moveItem(2, "probably-reject");

  const result = await store.syncIssues([issue(1, ["first party"]), issue(2, ["first party"])]);

  assert.deepEqual(result.fastTracked, []);
  assert.equal(effectiveColumn(store.getItem(1)), "needs-review");
  assert.equal(effectiveColumn(store.getItem(2)), "probably-reject");
});

test("moving a fast-tracked card to unreviewed opts it out of fast-track", async (t) => {
  const store = await createStore(t);
  await store.syncIssues([issue(1, ["first party"])]);
  await store.moveItem(1, "unreviewed");

  const result = await store.syncIssues([issue(1, ["first party"])]);

  assert.deepEqual(result.fastTracked, []);
  assert.equal(effectiveColumn(store.getItem(1)), "unreviewed");
  assert.deepEqual(store.pendingReview().map((item) => item.number), [1]);
});
