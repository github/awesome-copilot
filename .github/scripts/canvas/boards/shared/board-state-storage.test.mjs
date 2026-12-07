import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { cp, mkdir, mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import vm from "node:vm";
import { test } from "node:test";

const extensionsDir = fileURLToPath(new URL("../../../../extensions/", import.meta.url));
const repo = "github/awesome-copilot";
const item = {
  number: 1, title: "Example", author: "contributor", labels: [],
  url: "https://github.com/github/awesome-copilot/issues/1",
  headRefOid: "sha-1", updatedAt: "2026-11-09T00:00:00.000Z",
};

async function fixture(t, id) {
  const root = await mkdtemp(path.join(os.tmpdir(), "board-state-storage-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  const extensionDir = path.join(root, id);
  await cp(path.join(extensionsDir, id), extensionDir, { recursive: true });
  const workspacePath = path.join(root, "session");
  const filename = id === "open-pr-board" ? "github__awesome-copilot.json" : "board.json";
  return {
    id, root, extensionDir, workspacePath,
    legacyFile: path.join(extensionDir, "state", filename),
    stateFile: path.join(workspacePath, "extensions", id, "state", filename),
  };
}

async function fingerprint(dir) {
  const files = [];
  for (const entry of (await readdir(dir, { withFileTypes: true })).sort((a, b) => a.name.localeCompare(b.name))) {
    const file = path.join(dir, entry.name);
    files.push([entry.name, entry.isDirectory()
      ? await fingerprint(file)
      : createHash("sha256").update(await readFile(file)).digest("hex")]);
  }
  return files;
}

async function loadCanvas({ id, extensionDir, workspacePath, triggerDuringJoin = false, pullRequests = [item] }) {
  let canvas;
  let startupResults;
  const context = vm.createContext({ setTimeout });
  const sdk = {
    createCanvas: (definition) => definition,
    joinSession: async (options) => {
      [canvas] = options.canvases;
      if (triggerDuringJoin) {
        const ctx = { instanceId: "startup-test", input: {} };
        const requests = [
          canvas.actions.find((entry) => entry.name === "get_board").handler(ctx),
          canvas.open(ctx),
        ];
        startupResults = Promise.all(requests.map(async (request) => {
          try {
            await request;
            return { ok: true };
          } catch (error) {
            return { ok: false, code: error.code, message: error.message };
          }
        }));
      }
      return { workspacePath, log() {}, send: async () => {} };
    },
    CanvasError: class CanvasError extends Error {
      constructor(code, message) { super(message); this.code = code; }
    },
  };
  const filename = path.join(extensionDir, "extension.mjs");
  const module = new vm.SourceTextModule(await readFile(filename, "utf8"), {
    context,
    initializeImportMeta(meta) { meta.url = pathToFileURL(filename).href; },
  });
  await module.link(async (specifier) => {
    let exports;
    if (specifier === "@github/copilot-sdk/extension") {
      exports = sdk;
    } else if (specifier === "./lib/github.mjs") {
      exports = {
        listOpenPullRequests: async () => pullRequests,
        listBoardIssues: async () => pullRequests,
      };
    } else {
      const target = specifier.startsWith(".")
        ? pathToFileURL(path.join(extensionsDir, id, specifier)).href
        : specifier;
      exports = specifier.endsWith(".json")
        ? await import(target, { with: { type: "json" } })
        : await import(target);
    }
    return new vm.SyntheticModule(Object.keys(exports), function () {
      for (const [name, value] of Object.entries(exports)) this.setExport(name, value);
    }, { context });
  });
  await module.evaluate();
  const act = (name, input = {}) => {
    const action = canvas.actions.find((entry) => entry.name === name);
    assert.ok(action, `Missing canvas action ${name}`);
    return action.handler({ instanceId: "test-board", input });
  };
  act.startupResults = startupResults;
  return act;
}

async function writeJSON(file, value) {
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, JSON.stringify(value), "utf8");
}

test("external-plugin-review-board agent actions explain nine blocked unreviewed submissions without queuing", async (t) => {
  const f = await fixture(t, "external-plugin-review-board");
  await writeJSON(f.stateFile, {
    version: 1, repo, items: Object.fromEntries(Array.from({ length: 9 }, (_, index) => [
      index + 1, { ...item, number: index + 1, labels: ["external-plugin", "requires-submitter-fixes"], reviewStatus: "unreviewed" },
    ])), history: [],
  });
  const act = await loadCanvas(f);
  const snapshot = await act("get_board");
  assert.equal(snapshot.counts.unreviewed, 9);
  assert.equal(snapshot.pendingReviewCount, 0);
  assert.ok(snapshot.items.every((entry) => !entry.reviewEligible && /Submitter fixes required/.test(entry.reviewBlockedReason)));
  const result = await act("start_review");
  assert.equal(result.queued.length, 0);
  assert.match(result.message, /9 submission\(s\) blocked by intake/);
  assert.match((await act("start_review", { numbers: [1] })).message, /1 submission\(s\) blocked by intake/);
  await assert.rejects(act("start_rereview", { number: 1 }), /Submitter fixes required/);
  const saved = JSON.parse(await readFile(f.stateFile, "utf8"));
  assert.ok(Object.values(saved.items).every((entry) => entry.reviewStatus === "unreviewed" && !entry.queueId));
});

test("open-pr-board parks negative and manual recommendations while queueing fixable head changes", async (t) => {
  const f = await fixture(t, "open-pr-board");
  const items = [
    {
      ...item, number: 1, title: "Likely not a fit",
      reviewStatus: "reviewed", manualColumn: null,
      review: {
        recommendation: "probably-reject", rationale: "One maintainer check remains.",
        reviewedAt: "2026-11-08T00:00:00.000Z", headRefOid: "sha-1",
        risks: "The claimed standalone value is unclear.",
      },
    },
    {
      ...item, number: 2, title: "Fixable change", headRefOid: "sha-2",
      reviewStatus: "reviewed", manualColumn: null,
      review: {
        recommendation: "request-changes", rationale: "A concrete issue remains.",
        reviewedAt: "2026-11-08T00:00:00.000Z", headRefOid: "sha-old",
        checkNext: "Verify the fixed pagination behavior.",
      },
    },
    {
      ...item, number: 3, title: "Legacy maintainer call",
      reviewStatus: "reviewed", manualColumn: "needs-insight",
      review: {
        recommendation: "needs-insight", rationale: "Policy decision needed.",
        reviewedAt: "2026-11-08T00:00:00.000Z", headRefOid: "sha-1",
      },
    },
  ];
  await writeJSON(f.stateFile, {
    repo, items: Object.fromEntries(items.map((entry) => [entry.number, entry])), history: [],
  });
  const act = await loadCanvas({ ...f, pullRequests: items.map(({ number, title, headRefOid }) => ({
    ...item, number, title, headRefOid,
  })) });
  await act("refresh");

  const board = await act("get_board");
  assert.equal(board.items.find((entry) => entry.number === 1).column, "probably-reject");
  assert.equal(board.items.find((entry) => entry.number === 3).column, "needs-attention");
  assert.equal(board.items.find((entry) => entry.number === 3).manualOverride, "needs-insight");

  const result = await act("start_review", { numbers: [1, 2, 3] });
  assert.deepEqual(Array.from(result.queued), [2]);
  const promptLines = result.instructions.split("\n");
  const previousReviewIndex = promptLines.indexOf("- previous review:");
  assert.notEqual(previousReviewIndex, -1);
  assert.match(promptLines[previousReviewIndex + 1], /historical review data/);
  const previousReview = JSON.parse(promptLines[previousReviewIndex + 2].trim());
  assert.equal(previousReview.headRefOid, "sha-old");
  assert.equal(previousReview.checkNext, "Verify the fixed pagination behavior.");

  const parked = await act("start_review", { numbers: [1, 3] });
  assert.equal(parked.queued.length, 0);
  assert.match(parked.message, /2 pull request\(s\) are parked/);
  await assert.rejects(act("start_rereview", { number: 1 }), /new evidence or maintainer direction/);
  const rereview = await act("start_rereview", {
    number: 1, guidance: "Check whether the latest author update resolves the standalone-value concern.",
  });
  assert.deepEqual(Array.from(rereview.queued), [1]);
  assert.match(rereview.instructions, /Maintainer guidance for this re-review/);
});

test("open-pr-board allows a changed fixable review to be re-reviewed without an extra maintainer note", async (t) => {
  const f = await fixture(t, "open-pr-board");
  await writeJSON(f.stateFile, {
    repo,
    items: {
      "1": {
        ...item,
        headRefOid: "sha-2",
        reviewStatus: "reviewed",
        review: {
          recommendation: "request-changes",
          rationale: "A concrete issue remains.",
          reviewedAt: "2026-11-08T00:00:00.000Z",
          headRefOid: "sha-1",
        },
      },
    },
    history: [],
  });
  const act = await loadCanvas({
    ...f,
    pullRequests: [{ ...item, headRefOid: "sha-2" }],
  });
  await act("refresh");

  const result = await act("start_rereview", { number: 1 });
  assert.deepEqual(Array.from(result.queued), [1]);
});

for (const id of ["open-pr-board", "external-plugin-review-board"]) {
  const column = id === "open-pr-board" ? "needs-attention" : "needs-review";

  test(`${id} writes only in its session namespace and survives reloads`, async (t) => {
    const f = await fixture(t, id);
    const before = await fingerprint(f.extensionDir);
    const act = await loadCanvas(f);
    await act("refresh");
    await act("move_item", { number: 1, column });
    assert.equal(JSON.parse(await readFile(f.stateFile, "utf8")).items["1"].manualColumn, column);
    assert.deepEqual(await fingerprint(f.extensionDir), before);

    const reloaded = await loadCanvas(f);
    assert.equal((await reloaded("get_board")).items[0].manualOverride, column);
    const otherSession = await loadCanvas({ ...f, workspacePath: path.join(f.root, "other-session") });
    assert.equal((await otherSession("get_board")).items.length, 0);

    if (id === "open-pr-board") {
      await act("refresh", { repo: "example/other" });
      const otherFile = path.join(path.dirname(f.stateFile), "example__other.json");
      assert.equal(JSON.parse(await readFile(otherFile, "utf8")).repo, "example/other");
      await act("reset_board");
      const afterReset = await loadCanvas(f);
      assert.equal((await afterReset("get_board")).items[0].manualOverride, null);
    }
    assert.deepEqual(await fingerprint(f.extensionDir), before);
  });

  test(`${id} starts fresh and ignores state stored in the extension folder`, async (t) => {
    const f = await fixture(t, id);
    await writeJSON(f.legacyFile, {
      version: 1, repo, items: { "1": { ...item, manualColumn: column, reviewStatus: "reviewed" } },
      history: [{ number: 1, comment: "Old history" }],
    });
    const before = await fingerprint(f.extensionDir);
    const act = await loadCanvas(f);
    assert.equal((await act("get_board")).items.length, 0);
    await act("refresh");
    assert.equal((await act("get_board")).items[0].manualOverride, null);
    assert.deepEqual(await fingerprint(f.extensionDir), before);
  });

  test(`${id} rejects a missing session workspace instead of writing to the extension`, async (t) => {
    const f = await fixture(t, id);
    const before = await fingerprint(f.extensionDir);
    await assert.rejects(loadCanvas({ ...f, workspacePath: undefined }), /requires a session workspace/);
    assert.deepEqual(await fingerprint(f.extensionDir), before);
  });

  test(`${id} surfaces corrupt session state`, async (t) => {
    const f = await fixture(t, id);
    await mkdir(path.dirname(f.stateFile), { recursive: true });
    await writeFile(f.stateFile, "not json", "utf8");
    await assert.rejects(async () => {
      const act = await loadCanvas(f);
      await act("get_board");
    }, /JSON|Unexpected token/);
  });
}

test("external-plugin-review-board returns retryable not_ready errors during startup", async (t) => {
  const f = await fixture(t, "external-plugin-review-board");
  const act = await loadCanvas({ ...f, triggerDuringJoin: true });
  const results = await act.startupResults;
  assert.equal(results.length, 2);
  for (const result of results) {
    assert.equal(result.ok, false);
    assert.equal(result.code, "not_ready");
    assert.match(result.message, /still starting/i);
  }
  assert.equal((await act("get_board")).items.length, 0);
});

test("both canvases keep independent boards in the same session workspace", async (t) => {
  const pr = await fixture(t, "open-pr-board");
  const plugin = { ...await fixture(t, "external-plugin-review-board"), workspacePath: pr.workspacePath };
  const prBoard = await loadCanvas(pr);
  const pluginBoard = await loadCanvas(plugin);
  await prBoard("refresh");
  await pluginBoard("refresh");
  await prBoard("move_item", { number: 1, column: "needs-attention" });
  await pluginBoard("move_item", { number: 1, column: "accept" });
  const reloadedPR = await loadCanvas(pr);
  const reloadedPlugin = await loadCanvas(plugin);
  assert.equal((await reloadedPR("get_board")).items[0].manualOverride, "needs-attention");
  assert.equal((await reloadedPlugin("get_board")).items[0].manualOverride, "accept");
});
