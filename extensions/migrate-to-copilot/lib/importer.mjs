import { existsSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { homedir } from "node:os";
import { fileURLToPath } from "node:url";
import { CopilotClient, RuntimeConnection } from "@github/copilot-sdk";
import { convertSessionToImportEvents, summarizeEvents } from "./converters.mjs";
import { getCopilotHome, recordImport } from "./state.mjs";

export function sanitizeSessionName(raw, fallback = "Imported session", maxUtf8Bytes = 60) {
    if (typeof raw !== "string") return fallback;
    const cleaned = raw
        .replace(/[\u0000-\u001F\u007F]/g, " ")
        .replace(/"/g, "'")
        .replace(/\s+/g, " ")
        .trim();
    if (!cleaned) return fallback;
    if (Buffer.byteLength(cleaned, "utf8") <= maxUtf8Bytes) return cleaned;
    let out = "";
    const budget = maxUtf8Bytes - 3;
    for (const ch of cleaned) {
        if (Buffer.byteLength(out + ch, "utf8") > budget) break;
        out += ch;
    }
    return (out.trimEnd() || fallback.slice(0, budget)) + "...";
}

function compareSemverDir(a, b) {
    const parse = (s) => s.split(/[^0-9]+/).filter(Boolean).map(Number);
    const pa = parse(a);
    const pb = parse(b);
    const len = Math.max(pa.length, pb.length);
    for (let i = 0; i < len; i += 1) {
        const diff = (pb[i] || 0) - (pa[i] || 0);
        if (diff !== 0) return diff;
    }
    return b.localeCompare(a);
}

function findNewestPkgRuntime() {
    const platArch = `${process.platform}-${process.arch}`;
    const roots = [join(getCopilotHome(), "pkg", platArch)];
    if (process.env.LOCALAPPDATA) {
        roots.push(join(process.env.LOCALAPPDATA, "copilot", "pkg", platArch));
    }
    const exeName = process.platform === "win32" ? "copilot.exe" : "copilot";
    const candidates = [];

    for (const root of roots) {
        if (!existsSync(root)) continue;
        let entries;
        try {
            entries = readdirSync(root, { withFileTypes: true });
        } catch {
            continue;
        }
        for (const entry of entries) {
            if (!entry.isDirectory() || entry.name.startsWith(".")) continue;
            const dir = join(root, entry.name);
            const jsEntry = join(dir, "index.js");
            const binEntry = join(dir, exeName);
            const chosen = existsSync(jsEntry) ? jsEntry : (existsSync(binEntry) ? binEntry : null);
            if (chosen) {
                let mtimeMs = 0;
                try {
                    mtimeMs = statSync(chosen).mtimeMs;
                } catch {
                    // ignore
                }
                candidates.push({ version: entry.name, path: chosen, mtimeMs });
            }
        }
    }
    candidates.sort((a, b) => compareSemverDir(a.version, b.version) || (b.mtimeMs - a.mtimeMs));
    return candidates[0]?.path || null;
}

function isPlainNodeBinary(execPath) {
    const base = (execPath || "").split(/[\\/]/).pop()?.toLowerCase() || "";
    return base === "node" || base === "node.exe" || base === "bun" || base === "bun.exe";
}

function resolveCopilotCliPath() {
    if (process.env.COPILOT_CLI_PATH && existsSync(process.env.COPILOT_CLI_PATH)) {
        return process.env.COPILOT_CLI_PATH;
    }
    if (process.execPath && !isPlainNodeBinary(process.execPath) && existsSync(process.execPath)) {
        return process.execPath;
    }
    const exeName = process.platform === "win32" ? "copilot.exe" : "copilot";
    try {
        const sdkEntry = fileURLToPath(import.meta.resolve("@github/copilot-sdk"));
        const pkgRoot = dirname(dirname(sdkEntry));
        for (const name of ["index.js", exeName]) {
            const candidate = join(pkgRoot, name);
            if (existsSync(candidate)) return candidate;
        }
    } catch {
        // Fall through.
    }
    const fromPkg = findNewestPkgRuntime();
    if (fromPkg) return fromPkg;
    return exeName;
}

function isNetworkPath(p) {
    return typeof p === "string" && (p.startsWith("\\\\") || p.startsWith("//"));
}

function resolveWorkingDirectory(preferredCwd, workspacePath, fallbackCwd) {
    if (preferredCwd && !isNetworkPath(preferredCwd) && existsSync(preferredCwd)) return preferredCwd;
    if (workspacePath && !workspacePath.startsWith("repo:") && !isNetworkPath(workspacePath) && existsSync(workspacePath)) return workspacePath;
    if (fallbackCwd && !isNetworkPath(fallbackCwd) && existsSync(fallbackCwd)) return fallbackCwd;
    return homedir();
}

export async function importIntoNewSession(sessionMeta, options = {}, { fallbackCwd, logSession } = {}) {
    const converted = await convertSessionToImportEvents(sessionMeta, options);
    const events = converted.events;
    if (!events.length) {
        const err = new Error("No importable conversation events found in the selected session.");
        err.statusCode = 400;
        throw err;
    }

    const workingDirectory = resolveWorkingDirectory(sessionMeta.cwd, sessionMeta.workspacePath, fallbackCwd);
    const name = sanitizeSessionName(sessionMeta.title, `Imported ${sessionMeta.sourceLabel} session`);
    const summary = summarizeEvents(events);

    const cliPath = resolveCopilotCliPath();
    const client = new CopilotClient({
        mode: "coding-agent",
        runtime: RuntimeConnection.forSpawnedStdio({ path: cliPath }),
    });

    let createdSession = null;
    let committed = false;
    let importRpcAttempted = false;
    let primaryError = null;
    const warnings = [];
    if (converted.skippedLines > 0) {
        warnings.push(`Skipped ${converted.skippedLines} malformed JSONL line(s).`);
    }
    if (converted.omittedImages > 0) {
        warnings.push(`Omitted ${converted.omittedImages} oversized or unsupported image(s).`);
    }

    try {
        await client.start();
        createdSession = await client.createSession({
            name,
            workingDirectory,
            // Import-only session: never auto-approve tool/shell/MCP permission requests.
            permissions: {
                onRequest: async () => ({ kind: "denied-no-approval-rule-and-could-not-request-from-user" }),
            },
        });
        const newSessionId = createdSession.sessionId;
        importRpcAttempted = true;
        await createdSession.rpc.history.importConversation({ events });
        committed = true;

        try {
            await createdSession.disconnect();
        } catch (err) {
            warnings.push(`Session disconnect warning: ${err?.message || String(err)}`);
        }

        let record = null;
        try {
            record = await recordImport({
                source: sessionMeta.source,
                sessionId: sessionMeta.sessionId,
                title: sessionMeta.title,
                targetSessionId: newSessionId,
                eventCount: summary.totalEvents,
            });
        } catch (err) {
            warnings.push(`Imported session created, but failed to persist badge state: ${err?.message || String(err)}`);
        }

        try {
            await logSession?.log?.(
                `[migrate-to-copilot] Created new Copilot session ${newSessionId} ("${name}") with ${summary.totalEvents} imported events from ${sessionMeta.sourceLabel} (${sessionMeta.sessionId}).`,
                { level: "info", ephemeral: false },
            );
        } catch {
            // Optional timeline logging failure must not fail the import.
        }

        return {
            ok: true,
            newSessionId,
            name,
            workingDirectory,
            deepLink: `ghapp://sessions/${newSessionId}`,
            resumeCommand: `copilot --resume ${newSessionId}`,
            summary,
            record,
            warnings,
        };
    } catch (err) {
        primaryError = err;
        // Only delete an empty orphan session when the import RPC was never attempted.
        // Once importConversation has been invoked, preserve the session because ambiguous
        // RPC/server errors do not guarantee non-commit.
        if (createdSession && !committed && !importRpcAttempted) {
            await createdSession.disconnect().catch(() => {});
            await client.deleteSession(createdSession.sessionId).catch(() => {});
        } else if (createdSession && !committed) {
            err.message = `${err?.message || String(err)} (New session ${createdSession.sessionId} may have been created; check before retrying.)`;
        }
        throw err;
    } finally {
        try {
            await client.stop();
        } catch (stopErr) {
            // Never mask a committed import result or a primary error on client shutdown failure.
            if (!committed && !primaryError) throw stopErr;
        }
    }
}
