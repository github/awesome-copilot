// Thin, repo-agnostic wrappers around the `gh` and `git` CLIs.
import { execFile } from "node:child_process";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { parseDispatch } from "./yaml-dispatch.mjs";

const MAX_BUFFER = 32 * 1024 * 1024;

export function run(cmd, args, cwd, { timeout = 60_000 } = {}) {
    return new Promise((resolve, reject) => {
        execFile(cmd, args, { cwd, maxBuffer: MAX_BUFFER, timeout, env: { ...process.env, GH_PROMPT_DISABLED: "1", NO_COLOR: "1" } },
            (err, stdout, stderr) => {
                if (err) {
                    const e = new Error((stderr || err.message || "").trim() || `${cmd} failed`);
                    e.code = err.code;
                    return reject(e);
                }
                resolve(stdout);
            });
    });
}

const json = async (cmd, args, cwd) => JSON.parse((await run(cmd, args, cwd)) || "null");

/** Resolve repo context from a working directory and/or explicit owner/name. */
export async function resolveRepo({ cwd, repo }) {
    let root = null;
    let currentBranch = null;
    if (cwd) {
        try {
            root = (await run("git", ["rev-parse", "--show-toplevel"], cwd)).trim();
            currentBranch = (await run("git", ["rev-parse", "--abbrev-ref", "HEAD"], root)).trim();
        } catch { /* not a git repo */ }
    }
    const target = repo || null;
    const args = ["repo", "view", ...(target ? [target] : []), "--json", "nameWithOwner,defaultBranchRef,url,description,viewerPermission"];
    const info = await json("gh", args, root || cwd || process.cwd());
    // If an explicit repo differs from the local checkout, don't read local files.
    let localMatches = !!root;
    if (root && target) {
        try {
            const local = await json("gh", ["repo", "view", "--json", "nameWithOwner"], root);
            localMatches = local.nameWithOwner.toLowerCase() === info.nameWithOwner.toLowerCase();
        } catch { localMatches = false; }
    }
    return {
        nameWithOwner: info.nameWithOwner,
        url: info.url,
        description: info.description || "",
        permission: info.viewerPermission,
        defaultBranch: info.defaultBranchRef?.name || "main",
        currentBranch: localMatches ? currentBranch : null,
        root: localMatches ? root : null,
    };
}

export async function listWorkflows(ctx) {
    const wfs = await json("gh", ["workflow", "list", "--all", "-R", ctx.nameWithOwner, "--json", "id,name,path,state", "-L", "200"], ctx.root || process.cwd());
    const enriched = await Promise.all(wfs.map(async (wf) => {
        let dispatch = null;
        try { dispatch = parseDispatch(await readWorkflowFile(ctx, wf.path)); } catch { /* unreadable */ }
        return { ...wf, dispatchable: !!dispatch, inputs: dispatch?.inputs || [] };
    }));
    return enriched.sort((a, b) => Number(b.dispatchable) - Number(a.dispatchable) || a.name.localeCompare(b.name));
}

async function readWorkflowFile(ctx, path) {
    if (ctx.root) {
        try { return await readFile(join(ctx.root, path), "utf8"); } catch { /* fall back to API */ }
    }
    const out = await json("gh", ["api", `repos/${ctx.nameWithOwner}/contents/${path}?ref=${encodeURIComponent(ctx.defaultBranch)}`], process.cwd());
    return Buffer.from(out.content, "base64").toString("utf8");
}

export async function listBranches(ctx) {
    const out = await json("gh", ["api", `repos/${ctx.nameWithOwner}/branches?per_page=100`, "--jq", "[.[].name]"], ctx.root || process.cwd())
        .catch(() => []);
    const names = Array.isArray(out) ? out : [];
    const pri = [ctx.currentBranch, ctx.defaultBranch].filter((b) => b && names.includes(b));
    return [...new Set([...pri, ...names])];
}

const RUN_FIELDS = "databaseId,displayTitle,status,conclusion,event,headBranch,headSha,createdAt,startedAt,updatedAt,url,workflowName,workflowDatabaseId,number,attempt";

export async function listRuns(ctx, { workflowId, branch, limit = 25 } = {}) {
    const args = ["run", "list", "-R", ctx.nameWithOwner, "--json", RUN_FIELDS, "-L", String(limit)];
    if (workflowId) args.push("-w", String(workflowId));
    if (branch) args.push("-b", branch);
    return json("gh", args, ctx.root || process.cwd());
}

export async function getRun(ctx, runId) {
    return json("gh", ["run", "view", String(runId), "-R", ctx.nameWithOwner, "--json", `${RUN_FIELDS},jobs`], ctx.root || process.cwd());
}

export async function dispatch(ctx, { workflowId, ref, inputs = {} }) {
    const args = ["workflow", "run", String(workflowId), "-R", ctx.nameWithOwner, "--ref", ref || ctx.defaultBranch];
    for (const [k, v] of Object.entries(inputs)) {
        if (v === undefined || v === null || v === "") continue;
        args.push("-f", `${k}=${typeof v === "boolean" ? String(v) : v}`);
    }
    await run("gh", args, ctx.root || process.cwd());
}

export async function cancelRun(ctx, runId) {
    await run("gh", ["run", "cancel", String(runId), "-R", ctx.nameWithOwner], ctx.root || process.cwd());
}

export async function rerun(ctx, runId, failedOnly) {
    const args = ["run", "rerun", String(runId), "-R", ctx.nameWithOwner];
    if (failedOnly) args.push("--failed");
    await run("gh", args, ctx.root || process.cwd());
}

export async function failedLog(ctx, runId, maxChars = 60_000) {
    const out = await run("gh", ["run", "view", String(runId), "-R", ctx.nameWithOwner, "--log-failed"], ctx.root || process.cwd(), { timeout: 120_000 });
    return out.length > maxChars ? `…(truncated)…\n${out.slice(-maxChars)}` : out;
}

export async function listArtifacts(ctx, runId) {
    const out = await json("gh", ["api", `repos/${ctx.nameWithOwner}/actions/runs/${runId}/artifacts?per_page=100`], ctx.root || process.cwd());
    return (out?.artifacts || []).map((a) => ({ id: a.id, name: a.name, size: a.size_in_bytes, expired: a.expired }));
}

const reportCache = new Map();
const MAX_ARTIFACT_BYTES = 10 * 1024 * 1024;
const MAX_REPORT_CHARS = 200_000;

/** Download small artifacts and return Markdown reports they contain. */
const MAX_REPORT_FILES = 25;
const NON_REPORT = /(^|[\\/])(readme|changelog|license|contributing|code_of_conduct|security|copilot-instructions)[^\\/]*$|(^|[\\/])(\.github|docs|node_modules)[\\/]/i;
function isReportFile(f) {
    return /\.(md|markdown|html?)$/i.test(f) && !NON_REPORT.test(f);
}

export async function runReports(ctx, runId) {
    const key = `${ctx.nameWithOwner}#${runId}`;
    if (reportCache.has(key)) return reportCache.get(key);
    const { mkdtemp, readdir, readFile: rf, rm } = await import("node:fs/promises");
    const { tmpdir } = await import("node:os");
    const artifacts = await listArtifacts(ctx, runId);
    const reports = [];
    for (const a of artifacts.filter((x) => !x.expired && x.size <= MAX_ARTIFACT_BYTES)) {
        const dir = await mkdtemp(join(tmpdir(), "ghwf-"));
        try {
            await run("gh", ["run", "download", String(runId), "-R", ctx.nameWithOwner, "-n", a.name, "-D", dir], ctx.root || process.cwd(), { timeout: 120_000 });
            const all = await readdir(dir, { recursive: true });
            // Artifacts with many files are bundles (repo snapshots, build outputs), not reports.
            if (all.length > MAX_REPORT_FILES) continue;
            const files = all.filter(isReportFile).sort();
            for (const f of files) {
                const content = await rf(join(dir, f), "utf8");
                const format = /\.html?$/i.test(f) ? "html" : "md";
                reports.push({ artifact: a.name, file: f, format, content: content.slice(0, MAX_REPORT_CHARS) });
            }
        } catch { /* skip unreadable artifact */ }
        finally { await rm(dir, { recursive: true, force: true }); }
    }
    const result = { artifacts, reports };
    reportCache.set(key, result);
    return result;
}
