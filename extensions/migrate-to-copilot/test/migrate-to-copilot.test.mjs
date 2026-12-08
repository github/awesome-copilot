import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync, mkdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { paginateEntries, parseSimpleYaml, classifyCopilotClient, stripWindowsExtendedPrefix, resolveCanonicalWorkspace } from "../lib/discovery.mjs";
import { loadImportState, recordImport, isSafeSessionId } from "../lib/state.mjs";
import { convertSessionToImportEvents, previewSession } from "../lib/converters.mjs";
import { startCanvasServer, deleteSessionFiles } from "../lib/server.mjs";
import { renderUiHtml } from "../lib/ui.mjs";

test("paginateEntries does not skip sessions when page fills mid-batch", async () => {
    const total = 56;
    const entries = Array.from({ length: total }, (_, i) => ({
        kind: "codex",
        id: `s-${i}`,
        filePath: `/tmp/s-${i}.jsonl`,
        mtimeMs: 1_000_000 - i * 1000,
    }));
    const hydrate = async (e) => ({
        key: `codex:${e.id}`,
        source: "codex",
        sourceLabel: "Codex",
        sessionId: e.id,
        title: `Session ${e.id}`,
        cwd: "/repo",
        updatedAtMs: e.mtimeMs,
    });

    const p1 = await paginateEntries(entries, hydrate, { cursor: 0, limit: 40, batchSize: 16 });
    assert.equal(p1.sessions.length, 40);
    assert.equal(p1.nextCursor, 40);
    assert.equal(p1.hasMore, true);

    const p2 = await paginateEntries(entries, hydrate, { cursor: p1.nextCursor, limit: 40, batchSize: 16 });
    assert.equal(p2.sessions.length, 16);
    assert.equal(p2.nextCursor, 56);
    assert.equal(p2.hasMore, false);

    const ids = [...p1.sessions, ...p2.sessions].map((s) => s.sessionId);
    assert.equal(ids.length, 56);
    assert.equal(ids[0], "s-0");
    assert.equal(ids[40], "s-40");
    assert.equal(ids[55], "s-55");
});

test("recordImport serializes concurrent writes and refuses to overwrite corrupt state", async () => {
    const dir = mkdtempSync(join(tmpdir(), "si-state-"));
    const statePath = join(dir, "state.json");
    try {
        await Promise.all([
            recordImport({ source: "codex", sessionId: "a1", title: "A1", targetSessionId: "t-a1", eventCount: 3 }, statePath),
            recordImport({ source: "claude", sessionId: "b2", title: "B2", targetSessionId: "t-b2", eventCount: 5 }, statePath),
            recordImport({ source: "codex", sessionId: "c3", title: "C3", targetSessionId: "t-c3", eventCount: 7 }, statePath),
        ]);
        const loaded = await loadImportState(statePath);
        assert.equal(loaded.stateError, undefined);
        assert.equal(Object.keys(loaded.imported).length, 3);
        assert.equal(loaded.imported["codex:a1"].eventCount, 3);
        assert.equal(loaded.imported["claude:b2"].targetSessionId, "t-b2");
        assert.equal(loaded.imported["codex:c3"].eventCount, 7);

        // Corrupt the state file: loadImportState must report stateError and recordImport must refuse to overwrite.
        writeFileSync(statePath, "{not-valid-json", "utf8");
        const bad = await loadImportState(statePath);
        assert.ok(bad.stateError);
        await assert.rejects(
            () => recordImport({ source: "codex", sessionId: "d4", title: "D4", targetSessionId: "t-d4", eventCount: 1 }, statePath),
            /Refusing to overwrite unreadable state file/,
        );
    } finally {
        rmSync(dir, { recursive: true, force: true });
    }
});

test("startCanvasServer enforces capability token, Origin, and JSON Content-Type", async () => {
    const started = await startCanvasServer({
        getCounts: async () => ({ counts: {}, workspaces: [], countsReady: true }),
        getSessions: async () => ({ sessions: [], nextCursor: 0, hasMore: false }),
        getPreview: async () => ({ summary: { totalEvents: 0 }, preview: [] }),
        importByKey: async () => ({ ok: true }),
    });
    const origin = new URL(started.url).origin;
    try {
        // HTML without token -> 403
        const noTokHtml = await fetch(`${origin}/`);
        assert.equal(noTokHtml.status, 403);

        // HTML with token -> 200
        const okHtml = await fetch(started.url);
        assert.equal(okHtml.status, 200);

        // API without token header -> 401
        const noTokApi = await fetch(`${origin}/api/counts`);
        assert.equal(noTokApi.status, 401);

        // API with bad Origin -> 403
        const badOrigin = await fetch(`${origin}/api/counts`, {
            headers: {
                "X-Migrate-To-Copilot-Token": started.token,
                Origin: "https://evil.example",
            },
        });
        assert.equal(badOrigin.status, 403);

        // POST without application/json -> 415
        const badCt = await fetch(`${origin}/api/import`, {
            method: "POST",
            headers: {
                "X-Migrate-To-Copilot-Token": started.token,
                "Content-Type": "text/plain",
            },
            body: "{}",
        });
        assert.equal(badCt.status, 415);

        // Valid API call -> 200
        const okApi = await fetch(`${origin}/api/counts`, {
            headers: { "X-Migrate-To-Copilot-Token": started.token },
        });
        assert.equal(okApi.status, 200);
    } finally {
        await new Promise((r) => started.server.close(r));
    }
});

test("parseSimpleYaml prefers last_client_name and stripWindowsExtendedPrefix preserves UNC", () => {
    const yaml = "client_name: github/cli\nlast_client_name: github/acp\n";
    const meta = parseSimpleYaml(yaml);
    const cls = classifyCopilotClient(meta.last_client_name || meta.client_name);
    assert.equal(cls.source, "copilot-acp");

    assert.equal(stripWindowsExtendedPrefix("\\\\?\\C:\\Users\\demo"), "C:\\Users\\demo");
    assert.equal(stripWindowsExtendedPrefix("\\\\?\\UNC\\wsl.localhost\\Ubuntu\\home"), "\\\\wsl.localhost\\Ubuntu\\home");
    assert.equal(isSafeSessionId("abc-123_XYZ"), true);
    assert.equal(isSafeSessionId("abc; calc.exe"), false);
});

test("resolveCanonicalWorkspace resolves linked worktree via Git commondir", () => {
    const dir = mkdtempSync(join(tmpdir(), "si-wt-"));
    try {
        const mainRepo = join(dir, "my-repo");
        const mainGit = join(mainRepo, ".git");
        const wtGitDir = join(mainGit, "worktrees", "wt-feature");
        const wtCheckout = join(dir, "worktrees", "wt-feature", "nested", "deep", "a", "b", "c", "d");
        mkdirSync(wtGitDir, { recursive: true });
        mkdirSync(wtCheckout, { recursive: true });
        writeFileSync(join(wtGitDir, "commondir"), "../..\n", "utf8");
        writeFileSync(join(dir, "worktrees", "wt-feature", ".git"), `gitdir: ${wtGitDir}\n`, "utf8");

        const resolved = resolveCanonicalWorkspace(wtCheckout);
        assert.equal(resolved.isWorktree, true);
        assert.equal(resolved.workspaceLabel, "my-repo");
    } finally {
        rmSync(dir, { recursive: true, force: true });
    }
});

test("converters honor untruncated maxToolOutputChars=0, report all malformed lines, and stream preview", async () => {
    const dir = mkdtempSync(join(tmpdir(), "si-conv-"));
    const jsonlPath = join(dir, "session.jsonl");
    const bigOutput = "X".repeat(40_000);
    try {
        const lines = [
            JSON.stringify({ type: "response_item", payload: { type: "message", role: "user", content: [{ type: "input_text", text: "hi" }] } }),
            "{broken-json-line",
            "not-even-starting-with-brace",
            "12345",
            JSON.stringify({ type: "response_item", payload: { type: "function_call", id: "m1", call_id: "c1", name: "read", arguments: "{}" } }),
            JSON.stringify({ type: "response_item", payload: { type: "function_call_output", call_id: "c1", output: bigOutput } }),
        ];
        writeFileSync(jsonlPath, lines.join("\n") + "\n", "utf8");

        const res = await convertSessionToImportEvents(
            { source: "codex", filePath: jsonlPath },
            { includeTools: true, maxToolOutputChars: 0 },
        );
        assert.equal(res.skippedLines, 3);
        const comp = res.events.find((e) => e.type === "tool.execution_complete");
        assert.equal(comp.data.result.content.length, 40_000);

        const prev = await previewSession({ source: "codex", filePath: jsonlPath }, { maxItems: 2 });
        assert.equal(prev.skippedLines, 3);
        assert.equal(prev.preview.length, 2);
        assert.equal(prev.truncated, true);
    } finally {
        rmSync(dir, { recursive: true, force: true });
    }
});

test("deleteSessionFiles rejects missing paths with 404 and outside-root paths with 400", async () => {
    const dir = mkdtempSync(join(tmpdir(), "si-del-"));
    const filePath = join(dir, "outside.jsonl");
    try {
        writeFileSync(filePath, "{}\n", "utf8");
        await assert.rejects(
            () => deleteSessionFiles({ source: "codex", filePath }),
            (err) => err?.statusCode === 400,
        );
        await assert.rejects(
            () => deleteSessionFiles({ source: "codex", filePath: join(dir, "missing.jsonl") }),
            (err) => err?.statusCode === 404,
        );
    } finally {
        rmSync(dir, { recursive: true, force: true });
    }
});

test("renderUiHtml produces syntactically valid inline JavaScript with accessible modal and checkbox labels", () => {
    const html = renderUiHtml("test-token-123");
    const m = html.match(/<script>([\s\S]*?)<\/script>/);
    assert.ok(m, "missing <script> block");
    new Function(m[1]);
    assert.ok(html.includes('aria-label="Select session: '), "row checkbox should include session title in aria-label");
    assert.ok(html.includes('openModalDialog("importModal", "importModalOpenBtn")'), "bulk and single import modals should use openModalDialog");
});

test("convertSessionToImportEvents replays multi-segment Codex rollouts in order without duplicating overlap", async () => {
    const dir = mkdtempSync(join(tmpdir(), "mtc-codex-multi-"));
    try {
        const seg1 = join(dir, "rollout-1.jsonl");
        const seg2 = join(dir, "rollout-2.jsonl");
        writeFileSync(seg1, [
            JSON.stringify({ type: "response_item", payload: { type: "message", role: "user", content: [{ type: "input_text", text: "continue" }] } }),
            JSON.stringify({ type: "response_item", payload: { type: "message", role: "assistant", content: [{ type: "output_text", text: "First answer" }] } }),
        ].join("\n") + "\n");
        writeFileSync(seg2, [
            // True boundary overlap ("First answer") plus a legitimate repeated "continue" prompt in a later turn
            JSON.stringify({ type: "response_item", payload: { type: "message", role: "assistant", content: [{ type: "output_text", text: "First answer" }] } }),
            JSON.stringify({ type: "response_item", payload: { type: "message", role: "user", content: [{ type: "input_text", text: "continue" }] } }),
            JSON.stringify({ type: "response_item", payload: { type: "message", role: "assistant", content: [{ type: "output_text", text: "Second answer" }] } }),
        ].join("\n") + "\n");

        const conv = await convertSessionToImportEvents({
            source: "codex",
            filePath: seg2,
            rolloutPaths: [seg1, seg2],
        });
        assert.deepEqual(
            conv.events.map((e) => e.data.content),
            ["continue", "First answer", "continue", "Second answer"],
        );
    } finally {
        rmSync(dir, { recursive: true, force: true });
    }
});
