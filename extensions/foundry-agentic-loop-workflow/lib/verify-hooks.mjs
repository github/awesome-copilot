import { execFile } from "node:child_process";
import { lstat, readFile, readdir, realpath } from "node:fs/promises";
import path from "node:path";
import { MAX_EVIDENCE, MAX_ITEMS, clean, sha256, strings } from "./record.mjs";

export const DEFAULT_TIMEOUT_SECONDS = 300;
export const MAX_TIMEOUT_SECONDS = 3600;
const MAX_OUTPUT_CHARS = 4000;
const MAX_BUFFER_BYTES = 16 * 1024 * 1024;
const MAX_HOLDOUT_FILES = 1000;
const MAX_HOLDOUT_FILE_BYTES = 10 * 1024 * 1024;

function tail(value, max = MAX_OUTPUT_CHARS) {
    const text = String(value ?? "").replace(/\u0000/g, "").replace(/\r\n/g, "\n").trim();
    if (text.length <= max) return text;
    return `…${text.slice(-(max - 1))}`;
}

function isInside(target, root) {
    const a = process.platform === "win32" ? target.toLowerCase() : target;
    const b = process.platform === "win32" ? root.toLowerCase() : root;
    return a === b || a.startsWith(`${b}${path.sep}`);
}

// Executes a caller-supplied verification command directly from the host process via execFile,
// avoiding shell interpolation issues while remaining portable across Windows and POSIX.
export function execHostCommand(command, { cwd, env = process.env, timeoutMs = DEFAULT_TIMEOUT_SECONDS * 1000 } = {}) {
    const isWin = process.platform === "win32";
    const binary = isWin ? (process.env.ComSpec || "cmd.exe") : "sh";
    const args = isWin ? ["/d", "/s", "/c", `"${command}"`] : ["-c", command];
    const started = Date.now();
    const commandSha256 = sha256(command);

    return new Promise(resolve => {
        let timedOut = false;
        let settled = false;
        let timer = null;
        let killEscalation = null;

        const child = execFile(binary, args, {
            cwd,
            env,
            maxBuffer: MAX_BUFFER_BYTES,
            windowsHide: true,
            ...(!isWin && { detached: true }),
            ...(isWin && { windowsVerbatimArguments: true }),
            encoding: "utf8",
        }, (error, stdout = "", stderr = "") => {
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            clearTimeout(killEscalation);
            const durationMs = Math.max(0, Date.now() - started);
            const rawOut = typeof stdout === "string" ? stdout : String(stdout ?? "");
            const rawErr = typeof stderr === "string" ? stderr : String(stderr ?? "");
            const outputSha256 = sha256(`${rawOut}\n---stderr---\n${rawErr}`);
            const exitCode = !error && !timedOut ? 0 : typeof error?.code === "number" ? error.code : null;
            const signal = typeof error?.signal === "string" ? error.signal : null;
            const errorMessage = error && typeof error.code === "string" && !timedOut ? clean(error.message, 300) : null;
            const passed = !error && exitCode === 0 && !timedOut;
            resolve({
                commandSha256,
                passed,
                exitCode,
                timedOut,
                signal,
                durationMs,
                stdoutTail: tail(rawOut),
                stderrTail: tail(rawErr),
                outputSha256,
                ...(errorMessage && { error: errorMessage }),
            });
        });

        const killPosixTree = sig => {
            if (child.pid) {
                try { process.kill(-child.pid, sig); return; } catch {}
            }
            try { child.kill(sig); } catch {}
        };

        timer = setTimeout(() => {
            timedOut = true;
            if (isWin && child.pid) {
                execFile("taskkill", ["/PID", String(child.pid), "/T", "/F"], { windowsHide: true }, () => {
                    try { child.kill("SIGKILL"); } catch {}
                });
            } else {
                killPosixTree("SIGTERM");
                killEscalation = setTimeout(() => killPosixTree("SIGKILL"), 1000);
                killEscalation.unref?.();
            }
        }, timeoutMs);
        timer.unref?.();
    });
}

// Hashes an isolated holdout directory without exposing its path, file names or contents in records or prompts.
export async function inspectHoldoutDir(holdoutDir, cwd) {
    const resolvedInput = path.isAbsolute(holdoutDir) ? path.resolve(holdoutDir) : path.resolve(cwd, holdoutDir);
    let root;
    let info;
    try {
        info = await lstat(resolvedInput);
        if (info.isSymbolicLink() || !info.isDirectory()) {
            return { passed: false, fileCount: 0, digest: null, isolated: false, resolvedPath: null, error: "holdoutDir must be a real directory, not a file or symbolic link." };
        }
        root = await realpath(resolvedInput);
    } catch (error) {
        const code = typeof error?.code === "string" ? error.code : "unknown error";
        return { passed: false, fileCount: 0, digest: null, isolated: false, resolvedPath: null, error: `holdoutDir could not be read (${code}).` };
    }

    let isolated = true;
    try {
        const realCwd = await realpath(cwd);
        isolated = !isInside(root, realCwd);
    } catch {
        isolated = !isInside(root, path.resolve(cwd));
    }

    const entries = [];
    async function walk(dir, prefix) {
        const names = (await readdir(dir)).sort();
        for (const name of names) {
            const full = path.join(dir, name);
            const rel = prefix ? `${prefix}/${name}` : name;
            const stat = await lstat(full);
            if (stat.isSymbolicLink()) throw new Error("holdoutDir must not contain symbolic links.");
            if (stat.isDirectory()) {
                await walk(full, rel);
            } else if (stat.isFile()) {
                if (entries.length >= MAX_HOLDOUT_FILES) throw new Error(`holdoutDir exceeds ${MAX_HOLDOUT_FILES} files.`);
                if (stat.size > MAX_HOLDOUT_FILE_BYTES) throw new Error(`holdoutDir contains a file larger than ${MAX_HOLDOUT_FILE_BYTES} bytes.`);
                const hash = sha256(await readFile(full));
                entries.push(`${rel}:${hash}`);
            }
        }
    }

    try {
        await walk(root, "");
    } catch (error) {
        const message = typeof error?.code === "string"
            ? `holdoutDir could not be read (${error.code}).`
            : clean(error?.message ?? error, 300);
        return { passed: false, fileCount: entries.length, digest: null, isolated, resolvedPath: null, error: message };
    }

    if (!entries.length) {
        return { passed: false, fileCount: 0, digest: null, isolated, resolvedPath: null, error: "holdoutDir is empty." };
    }

    return {
        passed: true,
        fileCount: entries.length,
        digest: sha256(entries.join("\n")),
        isolated,
        resolvedPath: root,
    };
}

function summarizeCheckIssue(check) {
    if (check.name === "holdoutDir") return clean(`Host holdoutDir check failed: ${check.error ?? "unavailable"}`, 500);
    const digest = check.outputSha256.slice(0, 12);
    if (check.timedOut) return clean(`Host ${check.name} timed out after ${Math.round(check.durationMs / 1000)}s (sha256 ${digest}).`, 500);
    if (check.error) return clean(`Host ${check.name} could not execute: ${check.error} (sha256 ${digest}).`, 500);
    const tailHint = clean(check.stderrTail || check.stdoutTail, 180);
    return clean(`Host ${check.name} failed with exit code ${check.exitCode ?? "unknown"} (sha256 ${digest})${tailHint ? `: ${tailHint}` : "."}`, 500);
}

function summarizeCheckEvidence(check) {
    if (check.name === "holdoutDir") {
        return {
            claim: "Host holdoutDir integrity check",
            source: "host:holdoutDir",
            result: clean(check.passed ? `ok (${check.fileCount} files, isolated=${check.isolated}, sha256 ${check.digest.slice(0, 12)})` : `failed (${check.error ?? "unavailable"})`, 200),
        };
    }
    const status = check.timedOut ? `timed out (${check.durationMs}ms)` : check.error ? `error (${check.error})` : `exit ${check.exitCode ?? "unknown"} (${check.durationMs}ms)`;
    return {
        claim: `Host ${check.name} deterministic check`,
        source: `host:${check.name}`,
        result: clean(`${status}, sha256 ${check.outputSha256.slice(0, 12)}`, 200),
    };
}

export async function runVerifyHooks(verifyConfig, { cwd }) {
    if (!verifyConfig) return null;
    const timeoutMs = (verifyConfig.timeoutSeconds ?? DEFAULT_TIMEOUT_SECONDS) * 1000;
    const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^AGENTIC_LOOP_HOLDOUT_DIR$/i.test(key)));
    const checks = [];

    if (verifyConfig.holdoutDir) {
        const holdout = await inspectHoldoutDir(verifyConfig.holdoutDir, cwd);
        checks.push({
            name: "holdoutDir",
            passed: holdout.passed,
            fileCount: holdout.fileCount,
            digest: holdout.digest,
            isolated: holdout.isolated,
            ...(holdout.error && { error: holdout.error }),
        });
        if (holdout.passed && holdout.resolvedPath) env.AGENTIC_LOOP_HOLDOUT_DIR = holdout.resolvedPath;
    }

    if (verifyConfig.oracleCmd) {
        checks.push({ name: "oracleCmd", ...(await execHostCommand(verifyConfig.oracleCmd, { cwd, env, timeoutMs })) });
    }

    if (verifyConfig.mutationCmd) {
        checks.push({ name: "mutationCmd", ...(await execHostCommand(verifyConfig.mutationCmd, { cwd, env, timeoutMs })) });
    }

    const passed = checks.length > 0 && checks.every(check => check.passed);
    const issues = checks.filter(check => !check.passed).map(summarizeCheckIssue).slice(0, MAX_ITEMS);
    const evidence = checks.map(summarizeCheckEvidence).slice(0, MAX_EVIDENCE);
    return { passed, checks, issues, evidence };
}

// Programmatically enforces host verification results: a failing host check always fails the Verify verdict,
// even when a subagent reports passed, and merges host-captured evidence into the gate report.
export function enforceHostChecks(verdict, hostChecks) {
    if (!hostChecks) return verdict;
    const evidence = [...(hostChecks.evidence ?? []), ...(verdict.evidence ?? [])].slice(0, MAX_EVIDENCE);
    if (hostChecks.passed) return { ...verdict, evidence };
    const issues = strings([...(hostChecks.issues ?? []), ...(verdict.issues ?? [])]);
    const status = verdict.status === "blocked" ? "blocked" : "failed";
    const summary = verdict.status === "passed"
        ? clean(`Reported passed, but host verification failed: ${hostChecks.issues[0] ?? "host check returned non-zero"} · ${verdict.summary}`, 300)
        : verdict.summary;
    return { ...verdict, status, summary, issues, evidence };
}

// Formats bounded, host-captured verification evidence for the independent Verify reviewer prompt.
// Never includes holdout directory paths or file contents.
export function formatHostChecksForPrompt(hostChecks) {
    if (!hostChecks?.checks?.length) return "";
    const lines = [
        `Host-executed verification hooks (authoritative — executed directly by the workflow host outside subagent control; any failure fails the Verify gate programmatically):`,
    ];
    for (const check of hostChecks.checks) {
        if (check.name === "holdoutDir") {
            lines.push(`- holdoutDir: ${check.passed ? "passed" : "failed"} (${check.fileCount} files, isolated=${check.isolated}${check.digest ? `, sha256=${check.digest}` : ""}${check.error ? `, error=${check.error}` : ""})`);
            continue;
        }
        const status = check.timedOut ? "timed out" : check.error ? `error: ${check.error}` : `exit ${check.exitCode ?? "unknown"}`;
        lines.push(`- ${check.name}: ${check.passed ? "passed" : "failed"} (${status}, ${check.durationMs}ms, sha256=${check.outputSha256})`);
        if (check.stdoutTail) lines.push(`  stdout tail: ${clean(check.stdoutTail, 500)}`);
        if (check.stderrTail) lines.push(`  stderr tail: ${clean(check.stderrTail, 500)}`);
    }
    return lines.join("\n");
}
