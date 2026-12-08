import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync, mkdirSync } from "node:fs";
import { mkdtemp, mkdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { paginateEntries, findSessionInEntries, resolveCanonicalWorkspace } from "../lib/discovery.mjs";
import { loadImportState, recordImport, isSafeSessionId } from "../lib/state.mjs";
import { convertSessionToImportEvents, previewSession } from "../lib/converters.mjs";
import { startCanvasServer, deleteSessionFiles } from "../lib/server.mjs";
import { renderUiHtml } from "../lib/ui.mjs";
import { getAllSessionRoots } from "../lib/providers/index.mjs";
import { stripWindowsExtendedPrefix, uriToLocalPath } from "../lib/providers/shared.mjs";
import { classifyCopilotClient, parseSimpleYaml } from "../lib/providers/copilot.mjs";
import * as gemini from "../lib/providers/gemini.mjs";
import * as antigravity from "../lib/providers/antigravity.mjs";
import * as codebuddy from "../lib/providers/codebuddy.mjs";
import * as opencode from "../lib/providers/opencode.mjs";
import * as cline from "../lib/providers/cline.mjs";
import * as cursor from "../lib/providers/cursor.mjs";
import * as kiro from "../lib/providers/kiro.mjs";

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

test("renderUiHtml produces syntactically valid inline JavaScript", () => {
    const html = renderUiHtml("test-token-123");
    const m = html.match(/<script>([\s\S]*?)<\/script>/);
    assert.ok(m, "missing <script> block");
    new Function(m[1]);
});

test("extra provider adapters discover, hydrate, and convert Gemini, Antigravity, CodeBuddy, OpenCode, Cline, Cursor, and Kiro fixtures", async () => {
    const dir = await mkdtemp(join(tmpdir(), "mtc-providers-"));
    try {
        // 1. Gemini CLI fixture
        const gemChats = join(dir, "gemini", "hash1", "chats");
        await mkdir(gemChats, { recursive: true });
        await writeFile(join(gemChats, "session-1.json"), JSON.stringify({
            sessionId: "gem-1",
            startTime: "2026-12-01T10:00:00Z",
            messages: [
                { id: "u1", type: "user", content: "Explain event loop" },
                { id: "a1", type: "gemini", content: "Checking docs", model: "gemini-2.5-pro", toolCalls: [{ id: "tc1", name: "read_file", args: { path: "a.js" }, result: "ok", status: "success" }] },
            ],
        }));
        const gemItems = await gemini.index({ root: join(dir, "gemini") });
        assert.equal(gemItems.length, 1);
        const gemMeta = await gemini.hydrate(gemItems[0]);
        assert.equal(gemMeta.model, "gemini-2.5-pro");
        const gemConv = await convertSessionToImportEvents(gemMeta, { includeTools: true });
        assert.equal(gemConv.events.length, 4);

        // 2. Antigravity fixture
        const agDir = join(dir, "ag", "ag-uuid-1");
        await mkdir(agDir, { recursive: true });
        await writeFile(join(agDir, "transcript_full.jsonl"), [
            JSON.stringify({ role: "user", content: "Build API", cwd: "/proj/api" }),
            JSON.stringify({ role: "assistant", content: "Done!", model: "gemini-3" }),
        ].join("\n"));
        const agItems = await antigravity.index({ root: join(dir, "ag") });
        assert.equal(agItems.length, 1);
        const agMeta = await antigravity.hydrate(agItems[0]);
        assert.equal(agMeta.title, "Build API");
        const agConv = await convertSessionToImportEvents(agMeta, { includeTools: true });
        assert.equal(agConv.events.length, 2);

        // 3. CodeBuddy fixture
        const cbDir = join(dir, "cb", "proj-a");
        await mkdir(cbDir, { recursive: true });
        await writeFile(join(cbDir, "cb-1.jsonl"), [
            JSON.stringify({ type: "user", cwd: "/proj/a", content: "Run tests" }),
            JSON.stringify({ type: "function_call", call_id: "fc1", name: "Bash", arguments: "{\"cmd\":\"npm test\"}" }),
            JSON.stringify({ type: "function_call_result", call_id: "fc1", output: "all pass" }),
        ].join("\n"));
        const cbItems = await codebuddy.index({ root: join(dir, "cb") });
        const cbMeta = await codebuddy.hydrate(cbItems[0]);
        const cbConv = await convertSessionToImportEvents(cbMeta, { includeTools: true });
        assert.equal(cbConv.events.length, 4);

        // 4. OpenCode fixture
        const ocRoot = join(dir, "oc");
        await mkdir(join(ocRoot, "session", "p1"), { recursive: true });
        await mkdir(join(ocRoot, "message", "ses_1"), { recursive: true });
        await mkdir(join(ocRoot, "part", "msg_1"), { recursive: true });
        await mkdir(join(ocRoot, "part", "msg_2"), { recursive: true });
        await writeFile(join(ocRoot, "session", "p1", "ses_1.json"), JSON.stringify({ id: "ses_1", title: "Fix CSS", directory: "/proj/web" }));
        await writeFile(join(ocRoot, "message", "ses_1", "msg_1.json"), JSON.stringify({ id: "msg_1", role: "user" }));
        await writeFile(join(ocRoot, "part", "msg_1", "prt_1.json"), JSON.stringify({ type: "text", text: "Fix button alignment" }));
        await writeFile(join(ocRoot, "message", "ses_1", "msg_2.json"), JSON.stringify({ id: "msg_2", role: "assistant", modelID: "claude-sonnet-4" }));
        await writeFile(join(ocRoot, "part", "msg_2", "prt_2.json"), JSON.stringify({ type: "text", text: "Fixed it." }));
        const ocItems = await opencode.index({ storageRoot: ocRoot, dbPath: join(dir, "nonexistent-opencode.db") });
        const ocMeta = await opencode.hydrate(ocItems[0]);
        assert.equal(ocMeta.deletable, false);
        const ocConv = await convertSessionToImportEvents(ocMeta, { includeTools: true });
        assert.equal(ocConv.events.length, 2);

        // 4b. OpenCode SQLite (opencode.db) fixture
        const { DatabaseSync } = await import("node:sqlite");
        const ocDbPath = join(dir, "opencode.db");
        const ocDb = new DatabaseSync(ocDbPath);
        ocDb.exec("CREATE TABLE session (id TEXT PRIMARY KEY, directory TEXT, title TEXT, time_created INTEGER, time_updated INTEGER, time_archived INTEGER)");
        ocDb.exec("CREATE TABLE message (id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, data TEXT)");
        ocDb.exec("CREATE TABLE part (id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, time_created INTEGER, data TEXT)");
        ocDb.prepare("INSERT INTO session VALUES (?, ?, ?, ?, ?, NULL)").run("ses_sql_1", "/proj/oc", "Refactor auth", 1700000000000, 1700000002000);
        ocDb.prepare("INSERT INTO message VALUES (?, ?, ?, ?)").run("m1", "ses_sql_1", 1700000000100, JSON.stringify({ role: "user" }));
        ocDb.prepare("INSERT INTO part VALUES (?, ?, ?, ?, ?)").run("p1", "m1", "ses_sql_1", 1700000000101, JSON.stringify({ type: "text", text: "Add JWT check" }));
        ocDb.prepare("INSERT INTO message VALUES (?, ?, ?, ?)").run("m2", "ses_sql_1", 1700000000200, JSON.stringify({ role: "assistant", modelID: "gpt-5.4" }));
        ocDb.prepare("INSERT INTO part VALUES (?, ?, ?, ?, ?)").run("p2", "m2", "ses_sql_1", 1700000000201, JSON.stringify({ type: "text", text: "Added JWT middleware." }));
        ocDb.close();
        const ocSqlItems = await opencode.index({ storageRoot: join(dir, "missing-oc"), dbPath: ocDbPath });
        assert.equal(ocSqlItems.length, 1);
        const ocSqlMeta = await opencode.hydrate(ocSqlItems[0]);
        assert.equal(ocSqlMeta.deletable, false);
        const ocSqlConv = await convertSessionToImportEvents(ocSqlMeta, { includeTools: true });
        assert.equal(ocSqlConv.events.length, 2);

        // 5. Cline fixture
        const clineTask = join(dir, "cline", "1700000001");
        await mkdir(clineTask, { recursive: true });
        await writeFile(join(clineTask, "api_conversation_history.json"), JSON.stringify([
            { role: "user", content: [{ type: "text", text: "Add health endpoint" }] },
            { role: "assistant", content: [{ type: "text", text: "Added /healthz" }] },
        ]));
        const clItems = await cline.index({ tasksRoot: join(dir, "cline") });
        const clMeta = await cline.hydrate(clItems[0]);
        const clConv = await convertSessionToImportEvents(clMeta, { includeTools: true });
        assert.equal(clConv.events.length, 2);

        // 6 & 7. Cursor + Kiro SQLite fixtures (via built-in node:sqlite)
        const cursorUser = join(dir, "Cursor", "User");
        await mkdir(join(cursorUser, "globalStorage"), { recursive: true });
        const curDb = new DatabaseSync(join(cursorUser, "globalStorage", "state.vscdb"));
        curDb.exec("CREATE TABLE cursorDiskKV (key TEXT PRIMARY KEY, value TEXT)");
        curDb.prepare("INSERT INTO cursorDiskKV VALUES (?, ?)").run("composerData:comp-1", JSON.stringify({
            composerId: "comp-1",
            name: "Refactor router",
            fullConversationHeadersOnly: [{ bubbleId: "b1", type: 1 }, { bubbleId: "b2", type: 2 }],
        }));
        curDb.prepare("INSERT INTO cursorDiskKV VALUES (?, ?)").run("bubbleId:comp-1:b1", JSON.stringify({ bubbleId: "b1", type: 1, text: "Split routes" }));
        curDb.prepare("INSERT INTO cursorDiskKV VALUES (?, ?)").run("bubbleId:comp-1:b2", JSON.stringify({ bubbleId: "b2", type: 2, text: "Done splitting routes." }));
        curDb.close();
        const curItems = await cursor.index({ cursorUserDir: cursorUser });
        const curMeta = await cursor.hydrate(curItems[0]);
        assert.equal(curMeta.deletable, false);
        const curConv = await convertSessionToImportEvents(curMeta, { includeTools: true });
        assert.equal(curConv.events.length, 2);

        const kiroDbPath = join(dir, "kiro.sqlite3");
        const kiroDb = new DatabaseSync(kiroDbPath);
        kiroDb.exec("CREATE TABLE conversations_v2 (key TEXT, conversation_id TEXT, value TEXT, created_at INTEGER, updated_at INTEGER)");
        kiroDb.prepare("INSERT INTO conversations_v2 VALUES (?, ?, ?, ?, ?)").run("/proj/aws", "kiro-1", JSON.stringify({
            latest_summary: "Deploy Lambda",
            history: [
                { user: { content: { Prompt: { prompt: "Deploy stack" } } }, assistant: { Response: { message_id: "km1", content: "Deployed!" } } },
            ],
        }), 1700000000000, 1700000001000);
        kiroDb.close();
        const kiroItems = await kiro.index({ dbPath: kiroDbPath });
        const kiroMeta = await kiro.hydrate(kiroItems[0]);
        assert.equal(kiroMeta.deletable, false);
        const kiroConv = await convertSessionToImportEvents(kiroMeta, { includeTools: true });
        assert.equal(kiroConv.events.length, 2);
    } finally {
        await rm(dir, { recursive: true, force: true });
    }
});

test("findSessionInEntries resolves non-newest SQLite sessions sharing the same filePath", async () => {
    const sharedDb = "/fake/Cursor/User/globalStorage/state.vscdb";
    const entries = [
        { kind: "cursor", id: "comp-newest", filePath: sharedDb, mtimeMs: 3000, size: 100 },
        { kind: "cursor", id: "comp-older", filePath: sharedDb, mtimeMs: 2000, size: 100 },
        { kind: "cursor", id: "comp-oldest", filePath: sharedDb, mtimeMs: 1000, size: 100 },
    ];
    let hydratedCount = 0;
    const hydrate = async (e) => {
        hydratedCount += 1;
        return { key: `cursor:${e.id}`, source: "cursor", sessionId: e.id, filePath: e.filePath };
    };

    const found = await findSessionInEntries(entries, hydrate, "cursor:comp-oldest", { filePath: sharedDb });
    assert.equal(found?.sessionId, "comp-oldest");
    assert.equal(hydratedCount, 1, "should prioritize matching entry.id in O(1)");
});

test("uriToLocalPath decodes file URIs cleanly on Windows and POSIX", () => {
    if (process.platform === "win32") {
        assert.equal(uriToLocalPath("file:///c%3A/Users/alice/my%20repo"), "c:\\Users\\alice\\my repo");
    } else {
        assert.equal(uriToLocalPath("file:///Users/alice/my%20repo"), "/Users/alice/my repo");
    }
    assert.equal(uriToLocalPath("/plain/path"), "/plain/path");
    assert.equal(uriToLocalPath(""), "");
});

test("OpenCode deduplicates SQLite + legacy JSON and Antigravity deletion removes sibling transcript", async () => {
    const { DatabaseSync } = await import("node:sqlite");
    const { existsSync } = await import("node:fs");
    const dir = await mkdtemp(join(tmpdir(), "mtc-design-"));
    try {
        // OpenCode dual-store dedup: same session ID in both opencode.db and legacy storage/
        const ocStorage = join(dir, "opencode", "storage");
        await mkdir(join(ocStorage, "session", "proj1"), { recursive: true });
        await writeFile(join(ocStorage, "session", "proj1", "oc-dup.json"), JSON.stringify({ id: "oc-dup", title: "Legacy copy" }));
        await writeFile(join(ocStorage, "session", "proj1", "oc-only-json.json"), JSON.stringify({ id: "oc-only-json", title: "JSON only" }));

        const ocDbPath = join(dir, "opencode", "opencode.db");
        const ocDb = new DatabaseSync(ocDbPath);
        ocDb.exec("CREATE TABLE session (id TEXT PRIMARY KEY, directory TEXT, title TEXT, time_created INTEGER, time_updated INTEGER, time_archived INTEGER)");
        ocDb.prepare("INSERT INTO session VALUES (?, ?, ?, ?, ?, NULL)").run("oc-dup", "/repo", "SQLite copy", 1700000000000, 1700000002000);
        ocDb.close();

        const ocItems = await opencode.index({ storageRoot: ocStorage, dbPath: ocDbPath });
        assert.equal(ocItems.length, 2);
        assert.equal(ocItems.filter((i) => i.id === "oc-dup").length, 1);
        assert.equal(ocItems.find((i) => i.id === "oc-dup")?.isSqlite, true);

        // OpenCode rejects path-traversal sessionId / msgId in legacy JSON
        await writeFile(join(ocStorage, "session", "proj1", "oc-escape.json"), JSON.stringify({ id: "../../outside", title: "Escape" }));
        const ocEscItems = await opencode.index({ storageRoot: ocStorage, dbPath: join(dir, "missing.db") });
        const ocEscItem = ocEscItems.find((i) => i.id === "oc-escape");
        const ocEscMeta = await opencode.hydrate(ocEscItem);
        assert.equal(ocEscMeta.sessionId, "oc-escape", "unsafe id in JSON must fall back to safe filename id");

        // Antigravity deletion cleans up both transcript_full.jsonl and transcript.jsonl
        const agRoot = join(dir, "antigravity-brain");
        const agSess = join(agRoot, "uuid-123");
        await mkdir(agSess, { recursive: true });
        const fullPath = join(agSess, "transcript_full.jsonl");
        const compactPath = join(agSess, "transcript.jsonl");
        await writeFile(fullPath, '{"role":"user","content":"hi"}\n');
        await writeFile(compactPath, '{"role":"user","content":"hi"}\n');

        await deleteSessionFiles(
            { source: "antigravity", filePath: fullPath, deletable: true },
            { allowedDeleteRoots: [agRoot] }
        );
        assert.equal(existsSync(fullPath), false);
        assert.equal(existsSync(compactPath), false);

        // Session roots keep SQLite/shared DBs revealable without adding them to deleteRoots
        const roots = getAllSessionRoots();
        assert.ok(roots.revealRoots.some((r) => r.toLowerCase().includes("cursor")));
        assert.equal(roots.deleteRoots.some((r) => r.toLowerCase().includes("cursor")), false);

        // Cline task deletion removes the entire task directory safely
        const clineRoot = join(dir, "cline-tasks");
        const clineTaskDir = join(clineRoot, "task-999");
        await mkdir(clineTaskDir, { recursive: true });
        const clineHist = join(clineTaskDir, "api_conversation_history.json");
        await writeFile(clineHist, "[]");
        await writeFile(join(clineTaskDir, "ui_messages.json"), "[]");
        await deleteSessionFiles(
            { source: "cline", filePath: clineHist, deletable: true },
            { allowedDeleteRoots: [clineRoot] }
        );
        assert.equal(existsSync(clineTaskDir), false);
    } finally {
        await rm(dir, { recursive: true, force: true });
    }
});

test("convertSessionToImportEvents replays multi-segment Codex rollouts preserving repeated prompts and trimming turn-ID boundary overlap", async () => {
    const dir = mkdtempSync(join(tmpdir(), "mtc-codex-multi-"));
    try {
        const seg1 = join(dir, "rollout-1.jsonl");
        const seg2 = join(dir, "rollout-2.jsonl");
        writeFileSync(seg1, [
            JSON.stringify({ type: "turn_context", payload: { turn_id: "turn-1" } }),
            JSON.stringify({ type: "response_item", payload: { id: "u1", type: "message", role: "user", content: [{ type: "input_text", text: "continue" }] } }),
            JSON.stringify({ type: "response_item", payload: { id: "a1", type: "message", role: "assistant", content: [{ type: "output_text", text: "First answer" }] } }),
        ].join("\n") + "\n");
        writeFileSync(seg2, [
            JSON.stringify({ type: "turn_context", payload: { turn_id: "turn-1" } }),
            JSON.stringify({ type: "response_item", payload: { id: "a1", type: "message", role: "assistant", content: [{ type: "output_text", text: "First answer" }] } }),
            JSON.stringify({ type: "turn_context", payload: { turn_id: "turn-2" } }),
            JSON.stringify({ type: "response_item", payload: { id: "u2", type: "message", role: "user", content: [{ type: "input_text", text: "continue" }] } }),
            JSON.stringify({ type: "response_item", payload: { id: "a2", type: "message", role: "assistant", content: [{ type: "output_text", text: "Second answer" }] } }),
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

test("resolveCanonicalWorkspace ignores UNC gitdir pointers without probing network shares", () => {
    const dir = mkdtempSync(join(tmpdir(), "mtc-unc-git-"));
    try {
        writeFileSync(join(dir, ".git"), "gitdir: //nonexistent-smb-host/share/.git/worktrees/wt1\n");
        const ws = resolveCanonicalWorkspace(dir);
        assert.equal(ws.isWorktree, false);
        assert.equal(ws.workspacePath, dir);
    } finally {
        rmSync(dir, { recursive: true, force: true });
    }
});

test("Codex long overlap (>64 stable-ID events) deduplicates cleanly and skips malformed Cursor/OpenCode records", async () => {
    const { DatabaseSync } = await import("node:sqlite");
    const dir = mkdtempSync(join(tmpdir(), "mtc-long-overlap-"));
    try {
        // 65 overlapping stable-ID messages in seg1 + seg2, plus 1 new message in seg2 => 66 total
        const seg1 = join(dir, "rollout-a.jsonl");
        const seg2 = join(dir, "rollout-b.jsonl");
        const sharedLines = Array.from({ length: 65 }, (_, i) => JSON.stringify({
            type: "response_item",
            payload: { id: `m-${i}`, type: "message", role: i % 2 === 0 ? "user" : "assistant", content: [{ type: i % 2 === 0 ? "input_text" : "output_text", text: `msg-${i}` }] },
        }));
        writeFileSync(seg1, sharedLines.join("\n") + "\n");
        writeFileSync(seg2, [
            ...sharedLines,
            JSON.stringify({ type: "response_item", payload: { id: "m-65", type: "message", role: "assistant", content: [{ type: "output_text", text: "msg-65" }] } }),
        ].join("\n") + "\n");

        const conv = await convertSessionToImportEvents({ source: "codex", filePath: seg2, rolloutPaths: [seg1, seg2] });
        assert.equal(conv.events.length, 66);

        // Cursor with one corrupt bubble JSON still converts valid bubbles and reports skippedLines
        const cursorUser = join(dir, "Cursor", "User");
        mkdirSync(join(cursorUser, "globalStorage"), { recursive: true });
        const curDb = new DatabaseSync(join(cursorUser, "globalStorage", "state.vscdb"));
        curDb.exec("CREATE TABLE cursorDiskKV (key TEXT PRIMARY KEY, value TEXT)");
        curDb.prepare("INSERT INTO cursorDiskKV VALUES (?, ?)").run("composerData:c-bad", JSON.stringify({
            composerId: "c-bad",
            name: "Partial corrupt",
            fullConversationHeadersOnly: [{ bubbleId: "b1" }, { bubbleId: "b-bad" }, { bubbleId: "b2" }],
        }));
        curDb.prepare("INSERT INTO cursorDiskKV VALUES (?, ?)").run("bubbleId:c-bad:b1", JSON.stringify({ bubbleId: "b1", type: 1, text: "Hello" }));
        curDb.prepare("INSERT INTO cursorDiskKV VALUES (?, ?)").run("bubbleId:c-bad:b-bad", "{not-json");
        curDb.prepare("INSERT INTO cursorDiskKV VALUES (?, ?)").run("bubbleId:c-bad:b2", JSON.stringify({ bubbleId: "b2", type: 2, text: "World" }));
        curDb.close();
        const curItems = await cursor.index({ cursorUserDir: cursorUser });
        const curMeta = await cursor.hydrate(curItems[0]);
        const curConv = await convertSessionToImportEvents(curMeta);
        assert.equal(curConv.events.length, 2);
        assert.equal(curConv.skippedLines, 1);

        // OpenCode SQLite with a valid JSON null message row skips it cleanly and converts the remaining valid message
        const ocDbPath = join(dir, "oc-null.db");
        const ocDb = new DatabaseSync(ocDbPath);
        ocDb.exec("CREATE TABLE session (id TEXT PRIMARY KEY, directory TEXT, title TEXT, time_created INTEGER, time_updated INTEGER, time_archived INTEGER)");
        ocDb.exec("CREATE TABLE message (id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, data TEXT)");
        ocDb.exec("CREATE TABLE part (id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, time_created INTEGER, data TEXT)");
        ocDb.prepare("INSERT INTO session VALUES (?, ?, ?, ?, ?, NULL)").run("s-null", "/proj", "Null row", 1700000000000, 1700000001000);
        ocDb.prepare("INSERT INTO message VALUES (?, ?, ?, ?)").run("m-null", "s-null", 1700000000001, "null");
        ocDb.prepare("INSERT INTO message VALUES (?, ?, ?, ?)").run("m-ok", "s-null", 1700000000002, JSON.stringify({ role: "user" }));
        ocDb.prepare("INSERT INTO part VALUES (?, ?, ?, ?, ?)").run("p-ok", "m-ok", "s-null", 1700000000003, JSON.stringify({ type: "text", text: "Survived null" }));
        ocDb.close();
        const ocItems = await opencode.index({ storageRoot: join(dir, "missing-oc"), dbPath: ocDbPath });
        const ocMeta = await opencode.hydrate(ocItems[0]);
        const ocConv = await convertSessionToImportEvents(ocMeta);
        assert.equal(ocConv.events.length, 1);
        assert.equal(ocConv.skippedLines, 1);
    } finally {
        rmSync(dir, { recursive: true, force: true });
    }
});

test("renderUiHtml includes accessible modal dialogs, session checkbox labels, and opt-in multi-select mode", () => {
    const html = renderUiHtml("test-token-123");
    assert.ok(html.includes('aria-label="Select session: '));
    assert.ok(html.includes('role="dialog" aria-modal="true"'));
    assert.ok(html.includes('openModalDialog("importModal", "importModalOpenBtn"'));
    assert.ok(html.includes('id="optMultiSelect"'), "View menu should expose opt-in Multi-select mode toggle");
    assert.ok(html.includes('multiSelectMode: false'), "Multi-select mode must be off by default");
    assert.ok(html.includes('if (state.multiSelectMode && row'), "Row click should only select in multi-select mode");
});
