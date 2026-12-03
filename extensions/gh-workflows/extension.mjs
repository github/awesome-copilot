// Extension: gh-workflows
// Repo-aware GitHub Actions canvas: browse, dispatch, monitor, cancel and re-run
// workflows for whichever repository the current session is working in.

import { createServer } from "node:http";
import { readFile, writeFile, mkdir, chmod } from "node:fs/promises";
import { randomBytes } from "node:crypto";
import { homedir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { joinSession, createCanvas, CanvasError } from "@github/copilot-sdk/extension";
import * as gh from "./lib/gh.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const COPILOT_HOME = process.env.COPILOT_HOME || join(homedir(), ".copilot");
const PREFS_FILE = join(COPILOT_HOME, "extensions", "gh-workflows", "artifacts", "prefs.json");

const BUILD_ID = `${process.pid}-${Date.now()}`;
const instances = new Map(); // instanceId -> { server, url, token, target, ctx }

// ---------- durable per-user prefs (last-used inputs per repo/workflow) ----------
async function loadPrefs() {
    return loadPrivateJson(PREFS_FILE);
}
async function savePrefs(update) {
    const prefs = { ...(await loadPrefs()), ...update };
    await writePrivateJson(PREFS_FILE, prefs);
    return prefs;
}

async function writePrivateJson(path, value) {
    await mkdir(dirname(path), { recursive: true, mode: 0o700 });
    try { await chmod(path, 0o600); }
    catch (err) { if (err.code !== "ENOENT") throw err; }
    await writeFile(path, JSON.stringify(value, null, 2), { mode: 0o600 });
    await chmod(path, 0o600);
}

async function loadPrivateJson(path) {
    try {
        await chmod(path, 0o600);
        return JSON.parse(await readFile(path, "utf8"));
    } catch {
        return {};
    }
}

// ---------- repo context ----------
async function contextFor(entry, force = false) {
    if (!entry.ctx || force) entry.ctx = await gh.resolveRepo(entry.target);
    return entry.ctx;
}

async function dispatchAndLocate(ctx, { workflowId, ref, inputs }) {
    let before = null;
    try {
        before = new Set((await gh.listRuns(ctx, { workflowId, limit: 20 })).map((run) => String(run.databaseId)));
    } catch { /* Attribution is intentionally unavailable when the snapshot fails. */ }
    const since = Date.now();
    await gh.dispatch(ctx, { workflowId, ref, inputs });
    if (!before) return null;
    for (let i = 0; i < 8; i++) {
        await new Promise((r) => setTimeout(r, 1500));
        const runs = await gh.listRuns(ctx, { workflowId, limit: 20 }).catch(() => []);
        const match = gh.selectDispatchedRun(runs, { before, ref, since });
        if (match.run) return match.run;
        if (match.ambiguous) return null;
    }
    return null;
}

// ---------- HTTP server ----------
function send(res, status, body, type = "application/json") {
    res.writeHead(status, { "Content-Type": type, "Cache-Control": "no-store" });
    res.end(type === "application/json" ? JSON.stringify(body) : body);
}

async function readBody(req) {
    let data = "";
    for await (const chunk of req) data += chunk;
    return data ? JSON.parse(data) : {};
}

function makeHandler(entry, session) {
    return async (req, res) => {
        try {
            const url = new URL(req.url, "http://127.0.0.1");
            if (req.method === "GET" && url.pathname === "/") {
                if (url.searchParams.get("t") !== entry.token) return send(res, 403, "Forbidden", "text/plain");
                const html = await readFile(join(HERE, "ui", "index.html"), "utf8");
                return send(res, 200, html.replace("__TOKEN__", entry.token).replace("__BUILD__", BUILD_ID), "text/html; charset=utf-8");
            }
            if (req.method === "GET" && url.pathname === "/build") return send(res, 200, { build: BUILD_ID });
            if (!url.pathname.startsWith("/api/")) return send(res, 404, { error: "not found" });
            if (req.headers["x-canvas-token"] !== entry.token) return send(res, 403, { error: "forbidden" });

            const p = url.pathname.slice(5).split("/");
            const ctx = await contextFor(entry, url.searchParams.get("refresh") === "1" && p[0] === "context");
            const pk = (wf) => `${ctx.nameWithOwner}#${wf}`;

            if (req.method === "GET" && p[0] === "context") return send(res, 200, ctx);
            if (req.method === "GET" && p[0] === "workflows") {
                return send(res, 200, await gh.listWorkflows(ctx, { ref: url.searchParams.get("ref") || undefined }));
            }
            if (req.method === "GET" && p[0] === "branches") return send(res, 200, await gh.listBranches(ctx));
            if (req.method === "GET" && p[0] === "runs") {
                return send(res, 200, await gh.listRuns(ctx, {
                    workflowId: url.searchParams.get("workflowId") || undefined,
                    branch: url.searchParams.get("branch") || undefined,
                    limit: Number(url.searchParams.get("limit")) || 25,
                }));
            }
            if (req.method === "GET" && p[0] === "prefs") {
                const prefs = await loadPrefs();
                return send(res, 200, prefs[pk(url.searchParams.get("workflowId"))] || null);
            }
            if (req.method === "POST" && p[0] === "dispatch") {
                const body = await readBody(req);
                await savePrefs({ [pk(body.workflowId)]: { ref: body.ref, inputs: body.inputs } });
                const run = await dispatchAndLocate(ctx, body);
                return send(res, 200, { ok: true, run });
            }
            if (p[0] === "run" && p[1]) {
                const id = p[1];
                if (req.method === "GET" && !p[2]) return send(res, 200, await gh.getRun(ctx, id));
                if (req.method === "GET" && p[2] === "summary") return send(res, 200, await gh.runReports(ctx, id));
                if (req.method === "GET" && p[2] === "failed-log") return send(res, 200, { log: await gh.failedLog(ctx, id) });
                if (req.method === "POST" && p[2] === "cancel") { await gh.cancelRun(ctx, id); return send(res, 200, { ok: true }); }
                if (req.method === "POST" && p[2] === "rerun") {
                    await gh.rerun(ctx, id, url.searchParams.get("failed") === "1");
                    return send(res, 200, { ok: true });
                }
                if (req.method === "POST" && p[2] === "diagnose") {
                    await session.send({
                        prompt: `Diagnose the failed GitHub Actions run ${id} in ${ctx.nameWithOwner} (` +
                            `https://github.com/${ctx.nameWithOwner}/actions/runs/${id}). Use \`gh run view ${id} -R ${ctx.nameWithOwner} --log-failed\` ` +
                            `to read the failing steps, identify the root cause, and propose a fix.`,
                    });
                    return send(res, 200, { ok: true });
                }
            }
            return send(res, 404, { error: "not found" });
        } catch (err) {
            return send(res, 500, { error: err.message });
        }
    };
}

// Panels keep the URL they were opened with, so reuse each instance's port and token across extension reloads.
const BINDINGS_FILE = join(dirname(PREFS_FILE), "bindings.json");
async function loadBindings() {
    return loadPrivateJson(BINDINGS_FILE);
}
async function saveBinding(key, value) {
    const all = await loadBindings();
    if (value) all[key] = value; else delete all[key];
    await writePrivateJson(BINDINGS_FILE, all);
}

function listenOn(server, port) {
    return new Promise((resolve, reject) => {
        const onError = (err) => { server.off("listening", onListening); reject(err); };
        const onListening = () => { server.off("error", onError); resolve(); };
        server.once("error", onError).once("listening", onListening).listen(port, "127.0.0.1");
    });
}

async function startServer(entry, session, preferredPort = 0) {
    const server = createServer(makeHandler(entry, session));
    let bound = false;
    // The previous provider process may still be releasing the port during a reload.
    for (let attempt = 0; preferredPort && attempt < 10 && !bound; attempt++) {
        try { await listenOn(server, preferredPort); bound = true; }
        catch (err) { if (err.code !== "EADDRINUSE") break; await new Promise((r) => setTimeout(r, 300)); }
    }
    if (!bound) await listenOn(server, 0);
    const { port } = server.address();
    entry.server = server;
    entry.url = `http://127.0.0.1:${port}/`;
    return !preferredPort || port === preferredPort;
}

function targetFrom(ctx) {
    const input = (ctx.input && typeof ctx.input === "object") ? ctx.input : {};
    return {
        cwd: input.path || ctx.session?.workingDirectory || process.cwd(),
        repo: input.repo || undefined,
    };
}

function entryFor(instanceId) {
    const entry = instances.get(instanceId);
    if (!entry) throw new CanvasError("not_open", `Canvas instance ${instanceId} is not open`);
    return entry;
}

const runIdSchema = { type: "object", properties: { runId: { type: ["integer", "string"] } }, required: ["runId"] };

let session;
session = await joinSession({
    canvases: [
        createCanvas({
            id: "gh-workflows",
            displayName: "GitHub Workflows",
            description: "Browse, run, and monitor the current repository's GitHub Actions workflows with auto-generated dispatch forms.",
            inputSchema: {
                type: "object",
                properties: {
                    repo: { type: "string", pattern: "^[\\w.-]+/[\\w.-]+$", description: "owner/name; defaults to the session's repository" },
                    path: { type: "string", description: "Local checkout path; defaults to the session working directory" },
                },
                additionalProperties: false,
            },
            actions: [
                {
                    name: "list_workflows",
                    description: "List workflows with dispatchability and workflow_dispatch input definitions.",
                    handler: async (ctx) => {
                        const entry = entryFor(ctx.instanceId);
                        const c = await contextFor(entry);
                        const ref = c.currentBranch || c.defaultBranch;
                        return { repo: c.nameWithOwner, defaultBranch: c.defaultBranch, currentBranch: c.currentBranch, workflows: await gh.listWorkflows(c, { ref }) };
                    },
                },
                {
                    name: "list_runs",
                    description: "List recent runs, optionally filtered by workflow id/name/file and branch.",
                    inputSchema: { type: "object", properties: { workflow: { type: ["integer", "string"] }, branch: { type: "string" }, limit: { type: "integer", minimum: 1, maximum: 100 } } },
                    handler: async (ctx) => {
                        const c = await contextFor(entryFor(ctx.instanceId));
                        const { workflow, branch, limit } = ctx.input || {};
                        return gh.listRuns(c, { workflowId: workflow, branch, limit });
                    },
                },
                {
                    name: "run_workflow",
                    description: "Dispatch a workflow_dispatch workflow on a ref with inputs. Returns the created run when found.",
                    inputSchema: {
                        type: "object",
                        properties: {
                            workflow: { type: ["integer", "string"], description: "Workflow id, name, or file name" },
                            ref: { type: "string" },
                            inputs: { type: "object", additionalProperties: { type: ["string", "boolean", "number"] } },
                        },
                        required: ["workflow"],
                    },
                    handler: async (ctx) => {
                        const c = await contextFor(entryFor(ctx.instanceId));
                        const { workflow, ref, inputs } = ctx.input;
                        const targetRef = ref || c.currentBranch || c.defaultBranch;
                        const wfs = await gh.listWorkflows(c, { ref: targetRef });
                        const wf = wfs.find((w) => String(w.id) === String(workflow) || w.name === workflow || w.path.endsWith(`/${workflow}`));
                        if (!wf) throw new CanvasError("workflow_not_found", `No workflow matches ${workflow}`);
                        if (!wf.dispatchable) throw new CanvasError("not_dispatchable", `${wf.name} has no workflow_dispatch trigger`);
                        const missing = wf.inputs.filter((i) => i.required && (inputs?.[i.name] ?? i.default) === undefined).map((i) => i.name);
                        if (missing.length) throw new CanvasError("missing_inputs", `Missing required inputs: ${missing.join(", ")}`);
                        const run = await dispatchAndLocate(c, { workflowId: wf.id, ref: targetRef, inputs: inputs || {} });
                        return { dispatched: true, workflow: wf.name, run };
                    },
                },
                {
                    name: "get_run",
                    description: "Get a run's status, jobs and steps.",
                    inputSchema: runIdSchema,
                    handler: async (ctx) => gh.getRun(await contextFor(entryFor(ctx.instanceId)), ctx.input.runId),
                },
                {
                    name: "get_run_summary",
                    description: "List a run's artifacts and return Markdown reports found inside them (e.g. job summary copies).",
                    inputSchema: runIdSchema,
                    handler: async (ctx) => gh.runReports(await contextFor(entryFor(ctx.instanceId)), ctx.input.runId),
                },
                {
                    name: "get_failed_log",
                    description: "Get logs of failed steps for a run (tail-truncated).",
                    inputSchema: runIdSchema,
                    handler: async (ctx) => ({ log: await gh.failedLog(await contextFor(entryFor(ctx.instanceId)), ctx.input.runId) }),
                },
                {
                    name: "cancel_run",
                    description: "Cancel an in-progress run.",
                    inputSchema: runIdSchema,
                    handler: async (ctx) => { await gh.cancelRun(await contextFor(entryFor(ctx.instanceId)), ctx.input.runId); return { cancelled: true }; },
                },
                {
                    name: "rerun",
                    description: "Re-run a completed run, optionally only failed jobs.",
                    inputSchema: { ...runIdSchema, properties: { ...runIdSchema.properties, failedOnly: { type: "boolean" } } },
                    handler: async (ctx) => {
                        await gh.rerun(await contextFor(entryFor(ctx.instanceId)), ctx.input.runId, !!ctx.input.failedOnly);
                        return { rerun: true };
                    },
                },
            ],
            open: async (ctx) => {
                const target = targetFrom(ctx);
                let entry = instances.get(ctx.instanceId);
                if (entry && (entry.target.cwd !== target.cwd || entry.target.repo !== target.repo)) {
                    entry.target = target;
                    entry.ctx = null;
                }
                if (!entry) {
                    const key = `${ctx.sessionId}:${ctx.instanceId}`;
                    const saved = (await loadBindings())[key];
                    entry = { token: saved?.token || randomBytes(16).toString("hex"), target, ctx: null };
                    const reclaimedPort = await startServer(entry, session, saved?.port || 0);
                    if (saved?.port && !reclaimedPort) entry.token = randomBytes(16).toString("hex");
                    instances.set(ctx.instanceId, entry);
                    await saveBinding(key, { port: Number(new URL(entry.url).port), token: entry.token });
                }
                let title = "Workflows";
                try { title = `Workflows · ${(await contextFor(entry)).nameWithOwner.split("/")[1]}`; } catch { /* UI shows the error */ }
                return { title, url: `${entry.url}?t=${entry.token}` };
            },
            onClose: async (ctx) => {
                const entry = instances.get(ctx.instanceId);
                if (entry) {
                    instances.delete(ctx.instanceId);
                    await saveBinding(`${ctx.sessionId}:${ctx.instanceId}`, null);
                    await new Promise((resolve) => entry.server.close(() => resolve()));
                }
            },
        }),
    ],
});
