// Thin, repo-agnostic wrappers around the `gh` and `git` CLIs.
import { execFile, spawn } from "node:child_process";
import { createWriteStream } from "node:fs";
import { join } from "node:path";
import { pipeline } from "node:stream/promises";
import { parseDispatch } from "./yaml-dispatch.mjs";
import { readArtifactReports } from "./artifact-zip.mjs";

const MAX_BUFFER = 32 * 1024 * 1024;
const WORKFLOW_READ_CONCURRENCY = 6;

function repoTarget(ctx) {
    return ctx.hostname ? `${ctx.hostname}/${ctx.nameWithOwner}` : ctx.nameWithOwner;
}

function apiArgs(ctx, endpoint, ...extra) {
    return ctx.hostname
        ? ["api", "--hostname", ctx.hostname, endpoint, ...extra]
        : ["api", endpoint, ...extra];
}

export function run(cmd, args, cwd, { timeout = 60_000, stdin } = {}) {
    return new Promise((resolve, reject) => {
        const child = execFile(cmd, args, { cwd, maxBuffer: MAX_BUFFER, timeout, env: { ...process.env, GH_PROMPT_DISABLED: "1", NO_COLOR: "1" } },
            (err, stdout, stderr) => {
                if (err) {
                    const e = new Error((stderr || err.message || "").trim() || `${cmd} failed`);
                    e.code = err.code;
                    return reject(e);
                }
                resolve(stdout);
            });
        child.stdin?.on("error", () => {
            // The exec callback reports the authoritative process failure.
        });
        if (stdin !== undefined) child.stdin?.end(stdin);
    });
}

export async function runToFile(cmd, args, cwd, destination, { timeout = 120_000 } = {}) {
    const child = spawn(cmd, args, {
        cwd,
        env: { ...process.env, GH_PROMPT_DISABLED: "1", NO_COLOR: "1" },
        stdio: ["ignore", "pipe", "pipe"],
    });
    let stderr = "";
    let timedOut = false;
    child.stderr.on("data", (chunk) => {
        if (stderr.length < 64 * 1024) stderr += chunk.toString("utf8").slice(0, 64 * 1024 - stderr.length);
    });
    const closed = new Promise((resolve, reject) => {
        child.once("error", reject);
        child.once("close", (code, signal) => resolve({ code, signal }));
    });
    const timer = setTimeout(() => {
        timedOut = true;
        child.kill("SIGTERM");
    }, timeout);
    try {
        const [exit] = await Promise.all([
            closed,
            pipeline(child.stdout, createWriteStream(destination)),
        ]);
        if (exit.code !== 0) {
            throw new Error(timedOut
                ? `${cmd} timed out`
                : (stderr.trim() || `${cmd} exited with code ${exit.code ?? exit.signal}`));
        }
    } finally {
        clearTimeout(timer);
    }
}

const json = async (cmd, args, cwd) => JSON.parse((await run(cmd, args, cwd)) || "null");

export function validateRepo(value) {
    if (typeof value !== "string" || !/^[^/\s-][^/\s]*\/[^/\s]+$/.test(value)) {
        throw new Error("Repository must be an owner/repo value that does not begin with '-'");
    }
    return value;
}

export function validateRunId(value) {
    const id = String(value);
    if (!/^[1-9]\d*$/.test(id) || !Number.isSafeInteger(Number(id))) {
        throw new Error("Run ID must be a positive decimal integer");
    }
    return id;
}

export function encodePathSegments(path) {
    return String(path).split("/").map((segment) => encodeURIComponent(segment)).join("/");
}

export async function mapLimit(items, limit, mapper) {
    const results = new Array(items.length);
    let next = 0;
    const workers = Array.from({ length: Math.min(limit, items.length) }, async () => {
        while (true) {
            const index = next++;
            if (index >= items.length) return;
            results[index] = await mapper(items[index], index);
        }
    });
    await Promise.all(workers);
    return results;
}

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
    const target = repo ? validateRepo(repo) : null;
    const args = ["repo", "view", "--json", "nameWithOwner,defaultBranchRef,url,description,viewerPermission",
        ...(target ? ["--", target] : [])];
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
        hostname: new URL(info.url).hostname,
        description: info.description || "",
        permission: info.viewerPermission,
        defaultBranch: info.defaultBranchRef?.name || "main",
        currentBranch: localMatches ? currentBranch : null,
        root: localMatches ? root : null,
    };
}

export async function listWorkflows(ctx, { ref = ctx.currentBranch || ctx.defaultBranch } = {}) {
    const wfs = await json("gh", ["workflow", "list", "--all", "-R", repoTarget(ctx), "--json", "id,name,path,state", "-L", "200"], ctx.root || process.cwd());
    const enriched = await readWorkflowDefinitions(
        wfs,
        ref,
        (workflow) => readWorkflowFile(ctx, workflow.path, ref),
    );
    return enriched.sort((a, b) => Number(b.dispatchable) - Number(a.dispatchable) || a.name.localeCompare(b.name));
}

export async function readWorkflowDefinitions(workflows, ref, reader) {
    let failures = 0;
    const enriched = await mapLimit(workflows, WORKFLOW_READ_CONCURRENCY, async (workflow) => {
        try {
            const dispatch = parseDispatch(await reader(workflow));
            return { ...workflow, dispatchable: !!dispatch, inputs: dispatch?.inputs || [] };
        } catch {
            failures++;
            return { ...workflow, dispatchable: false, inputs: [] };
        }
    });
    if (workflows.length > 0 && failures === workflows.length) {
        throw new Error(`Could not read workflow definitions for ref ${ref}`);
    }
    return enriched;
}

async function readWorkflowFile(ctx, path, ref) {
    const out = await json("gh", apiArgs(ctx, `repos/${ctx.nameWithOwner}/contents/${encodePathSegments(path)}?ref=${encodeURIComponent(ref)}`), process.cwd());
    return Buffer.from(out.content, "base64").toString("utf8");
}

export async function listBranches(ctx) {
    const out = await json("gh", apiArgs(ctx, `repos/${ctx.nameWithOwner}/branches?per_page=100`, "--jq", "[.[].name]"), ctx.root || process.cwd())
        .catch(() => []);
    const names = Array.isArray(out) ? out : [];
    const pri = [ctx.currentBranch, ctx.defaultBranch].filter((b) => b && names.includes(b));
    return [...new Set([...pri, ...names])];
}

const RUN_FIELDS = "databaseId,displayTitle,status,conclusion,event,headBranch,headSha,createdAt,startedAt,updatedAt,url,workflowName,workflowDatabaseId,number,attempt";

export async function listRuns(ctx, { workflowId, branch, limit = 25 } = {}) {
    const args = ["run", "list", "-R", repoTarget(ctx), "--json", RUN_FIELDS, "-L", String(limit)];
    if (workflowId) args.push("-w", String(workflowId));
    if (branch) args.push("-b", branch);
    return json("gh", args, ctx.root || process.cwd());
}

export function dispatchedRunFromOutput(output) {
    const text = String(output || "").trim();
    if (!text) return null;
    let value = null;
    try {
        value = JSON.parse(text);
    } catch { /* gh may print a human-readable confirmation containing the URL. */ }
    const object = value && typeof value === "object" && !Array.isArray(value) ? value : null;
    const url = String(object?.url || object?.html_url || object?.runUrl || object?.run_url || text.match(/https?:\/\/[^\s)]+\/actions\/runs\/\d+/)?.[0] || "");
    const id = String(object?.databaseId || object?.database_id || object?.id || url.match(/\/actions\/runs\/(\d+)/)?.[1] || "");
    if (!/^\d+$/.test(id)) return null;
    return {
        databaseId: Number(id),
        ...(Number.isSafeInteger(Number(object?.number)) ? { number: Number(object.number) } : {}),
        ...(url ? { url } : {}),
    };
}

export async function getRun(ctx, runId) {
    const id = validateRunId(runId);
    return json("gh", ["run", "view", id, "-R", repoTarget(ctx), "--json", `${RUN_FIELDS},jobs`], ctx.root || process.cwd());
}

export async function dispatch(ctx, { workflowId, ref, inputs = {} }, { execute = run } = {}) {
    const args = ["workflow", "run", String(workflowId), "-R", repoTarget(ctx), "--ref", ref || ctx.defaultBranch, "--json"];
    const payload = {};
    for (const [k, v] of Object.entries(inputs)) {
        if (v === undefined || v === null) continue;
        payload[k] = String(v);
    }
    const output = await execute("gh", args, ctx.root || process.cwd(), { stdin: `${JSON.stringify(payload)}\n` });
    return dispatchedRunFromOutput(output);
}

export async function cancelRun(ctx, runId) {
    const id = validateRunId(runId);
    await run("gh", ["run", "cancel", id, "-R", repoTarget(ctx)], ctx.root || process.cwd());
}

export async function rerun(ctx, runId, failedOnly) {
    const args = ["run", "rerun", validateRunId(runId), "-R", repoTarget(ctx)];
    if (failedOnly) args.push("--failed");
    await run("gh", args, ctx.root || process.cwd());
}

export async function failedLog(ctx, runId, maxChars = 60_000) {
    const id = validateRunId(runId);
    const out = await run("gh", ["run", "view", id, "-R", repoTarget(ctx), "--log-failed"], ctx.root || process.cwd(), { timeout: 120_000 });
    return out.length > maxChars ? `…(truncated)…\n${out.slice(-maxChars)}` : out;
}

export async function listArtifacts(ctx, runId) {
    const id = validateRunId(runId);
    const out = await json("gh", apiArgs(ctx, `repos/${ctx.nameWithOwner}/actions/runs/${id}/artifacts?per_page=100`), ctx.root || process.cwd());
    return (out?.artifacts || []).map((a) => ({ id: a.id, name: a.name, size: a.size_in_bytes, expired: a.expired }));
}

const reportCache = new Map();
const MAX_ARTIFACT_BYTES = 10 * 1024 * 1024;
const MAX_ARTIFACT_EXPANDED_BYTES = 50 * 1024 * 1024;
const MAX_ARTIFACT_DOWNLOAD_BYTES = 50 * 1024 * 1024;
const MAX_REPORT_CHARS = 200_000;
const MAX_REPORT_TOTAL_BYTES = 2 * 1024 * 1024;
const MAX_REPORT_TOTAL_COUNT = 25;
const MAX_REPORT_CACHE_BYTES = 2 * 1024 * 1024;
const MAX_REPORT_CACHE_ENTRIES = 8;
let reportCacheBytes = 0;

/** Download small artifacts and return Markdown reports they contain. */
const MAX_REPORT_FILES = 25;
const NON_REPORT = /(^|[\\/])(readme|changelog|license|contributing|code_of_conduct|security|copilot-instructions)[^\\/]*$|(^|[\\/])(\.github|docs|node_modules)[\\/]/i;
function isReportFile(f) {
    return /\.(md|markdown|html?)$/i.test(f) && !NON_REPORT.test(f);
}

export async function runReports(ctx, runId, {
    getRun: loadRun = getRun,
    listArtifacts: loadArtifacts = listArtifacts,
    download = runToFile,
} = {}) {
    const id = validateRunId(runId);
    const runMetadata = await loadRun(ctx, id);
    const key = `${repoTarget(ctx)}#${id}#${runMetadata.attempt}`;
    if (reportCache.has(key)) {
        const cached = reportCache.get(key);
        reportCache.delete(key);
        reportCache.set(key, cached);
        return cached.result;
    }
    if (runMetadata.status !== "completed") return { artifacts: [], reports: [] };

    const { mkdtemp, rm } = await import("node:fs/promises");
    const { tmpdir } = await import("node:os");
    const artifacts = await loadArtifacts(ctx, id);
    const reports = [];
    let downloadedBytes = 0;
    let reportBytes = 0;
    for (const a of artifacts.filter((x) => !x.expired && x.size <= MAX_ARTIFACT_BYTES)) {
        if (downloadedBytes + a.size > MAX_ARTIFACT_DOWNLOAD_BYTES || reports.length >= MAX_REPORT_TOTAL_COUNT) break;
        downloadedBytes += a.size;
        const dir = await mkdtemp(join(tmpdir(), "ghwf-"));
        try {
            const archive = join(dir, "artifact.zip");
            await download(
                "gh",
                apiArgs(ctx, `repos/${ctx.nameWithOwner}/actions/artifacts/${a.id}/zip`),
                ctx.root || process.cwd(),
                archive,
                { timeout: 120_000 },
            );
            let found;
            try {
                found = await readArtifactReports(archive, isReportFile, {
                    maxEntries: MAX_REPORT_FILES,
                    maxExpandedBytes: MAX_ARTIFACT_EXPANDED_BYTES,
                });
            } catch {
                continue;
            }
            for (const report of found.sort((left, right) => left.file.localeCompare(right.file))) {
                const content = report.content.slice(0, MAX_REPORT_CHARS);
                const contentBytes = Buffer.byteLength(content);
                if (reports.length >= MAX_REPORT_TOTAL_COUNT ||
                    reportBytes + contentBytes > MAX_REPORT_TOTAL_BYTES) break;
                reports.push({
                    artifact: a.name,
                    file: report.file,
                    format: /\.html?$/i.test(report.file) ? "html" : "md",
                    content,
                });
                reportBytes += contentBytes;
            }
        } finally {
            await rm(dir, { recursive: true, force: true });
        }
    }
    const result = { artifacts, reports };
    const bytes = Buffer.byteLength(JSON.stringify(result));
    if (bytes <= MAX_REPORT_CACHE_BYTES) {
        const replaced = reportCache.get(key);
        if (replaced) {
            reportCache.delete(key);
            reportCacheBytes -= replaced.bytes;
        }
        while (reportCache.size && (reportCache.size >= MAX_REPORT_CACHE_ENTRIES || reportCacheBytes + bytes > MAX_REPORT_CACHE_BYTES)) {
            const [oldestKey, oldest] = reportCache.entries().next().value;
            reportCache.delete(oldestKey);
            reportCacheBytes -= oldest.bytes;
        }
        reportCache.set(key, { result, bytes });
        reportCacheBytes += bytes;
    }
    return result;
}
