import { chmod, mkdir, open, readFile, rename, stat, unlink } from "node:fs/promises";
import { randomBytes } from "node:crypto";
import { dirname, join, resolve } from "node:path";
import { homedir } from "node:os";

export function getCopilotHome() {
    const configured = process.env.COPILOT_HOME?.trim();
    return configured ? resolve(configured) : join(homedir(), ".copilot");
}

function getDefaultStatePath() {
    return join(getCopilotHome(), "migrate-to-copilot-state.json");
}

const SAFE_SESSION_ID_RE = /^[0-9a-zA-Z_-]{1,128}$/;
const LOCK_STALE_MS = 10_000;
const LOCK_TIMEOUT_MS = 5_000;

let inProcessQueue = Promise.resolve();

export function isSafeSessionId(id) {
    return typeof id === "string" && SAFE_SESSION_ID_RE.test(id);
}

export function makeSessionKey(source, sessionId) {
    return `${source}:${sessionId}`;
}

function sanitizeRecord(raw) {
    if (!raw || typeof raw !== "object") return null;
    if (typeof raw.source !== "string" || typeof raw.sessionId !== "string") return null;
    const eventCount = Number.isInteger(raw.eventCount) && raw.eventCount >= 0 ? raw.eventCount : 0;
    const targetSessionId = isSafeSessionId(raw.targetSessionId) ? raw.targetSessionId : "";
    return {
        source: raw.source,
        sessionId: raw.sessionId,
        title: typeof raw.title === "string" ? raw.title : raw.sessionId,
        targetSessionId,
        eventCount,
        importedAt: typeof raw.importedAt === "string" ? raw.importedAt : "",
    };
}

function parseStateJson(rawText) {
    const parsed = JSON.parse(rawText);
    if (!parsed || typeof parsed !== "object" || !parsed.imported || typeof parsed.imported !== "object") {
        throw new Error("Invalid migrate-to-copilot state file format.");
    }
    const imported = {};
    for (const [k, v] of Object.entries(parsed.imported)) {
        const clean = sanitizeRecord(v);
        if (clean) imported[k] = clean;
    }
    return { version: 1, imported };
}

export async function loadImportState(statePath = getDefaultStatePath()) {
    try {
        const raw = await readFile(statePath, "utf8");
        return parseStateJson(raw);
    } catch (err) {
        if (err?.code === "ENOENT") {
            return { version: 1, imported: {} };
        }
        return {
            version: 1,
            imported: {},
            stateError: `Could not read import state (${err?.message || String(err)})`,
        };
    }
}

function isPidAlive(pid) {
    if (!Number.isInteger(pid) || pid <= 0) return false;
    try {
        process.kill(pid, 0);
        return true;
    } catch (err) {
        return err?.code === "EPERM";
    }
}

async function tryReclaimStaleLock(lockPath) {
    // Mutually exclusive recovery guard so two processes cannot both observe a dead lock
    // and have the second process unlink the first process's live replacement lock.
    const recoverPath = `${lockPath}.recover`;
    let recoverHandle;
    try {
        recoverHandle = await open(recoverPath, "wx", 0o600);
        await recoverHandle.close();
    } catch (err) {
        if (err?.code === "EEXIST") {
            // Reclaim an abandoned recovery guard only if it is very old.
            try {
                const rst = await stat(recoverPath);
                if (Date.now() - rst.mtimeMs > LOCK_STALE_MS * 2) {
                    await unlink(recoverPath).catch(() => {});
                }
            } catch {
                // ignore
            }
        }
        return false;
    }

    try {
        const [st, content] = await Promise.all([stat(lockPath), readFile(lockPath, "utf8")]);
        const ageMs = Date.now() - st.mtimeMs;
        const trimmed = content.trim();
        // Incomplete/empty lock (process died between wx open and writeFile): reclaim only after full stale threshold.
        if (!trimmed) {
            if (ageMs > LOCK_STALE_MS) {
                await unlink(lockPath).catch(() => {});
                return true;
            }
            return false;
        }
        const holderPid = Number.parseInt(trimmed.split(":")[0], 10);
        if (ageMs > 2_000 && Number.isInteger(holderPid) && !isPidAlive(holderPid)) {
            await unlink(lockPath).catch(() => {});
            return true;
        }
        return false;
    } catch {
        return false;
    } finally {
        await unlink(recoverPath).catch(() => {});
    }
}

async function acquireFileLock(lockPath) {
    const deadline = Date.now() + LOCK_TIMEOUT_MS;
    const ownerToken = `${process.pid}:${randomBytes(8).toString("hex")}`;
    await mkdir(dirname(lockPath), { recursive: true });
    while (true) {
        try {
            const handle = await open(lockPath, "wx", 0o600);
            try {
                await handle.writeFile(ownerToken, "utf8");
            } finally {
                await handle.close();
            }
            return async () => {
                // Ownership-safe release: only unlink if this writer still owns the lock.
                try {
                    const current = (await readFile(lockPath, "utf8")).trim();
                    if (current === ownerToken) {
                        await unlink(lockPath);
                    }
                } catch {
                    // Best-effort unlock.
                }
            };
        } catch (err) {
            if (err?.code !== "EEXIST") throw err;
            if (Date.now() >= deadline) {
                throw new Error(`Timed out waiting for migrate-to-copilot state lock (${lockPath}).`);
            }
            if (await tryReclaimStaleLock(lockPath)) {
                continue;
            }
            await new Promise((r) => setTimeout(r, 25 + Math.floor(Math.random() * 25)));
        }
    }
}

async function atomicWriteJson(filePath, data) {
    const dir = dirname(filePath);
    await mkdir(dir, { recursive: true });
    const tmpPath = `${filePath}.${process.pid}.${randomBytes(6).toString("hex")}.tmp`;
    const body = JSON.stringify(data, null, 2);
    const handle = await open(tmpPath, "wx", 0o600);
    try {
        await handle.writeFile(body, "utf8");
    } finally {
        await handle.close();
    }
    try {
        await chmod(tmpPath, 0o600).catch(() => {});
        await rename(tmpPath, filePath);
    } catch (err) {
        await unlink(tmpPath).catch(() => {});
        throw err;
    }
}

export async function recordImport(
    { source, sessionId, title, targetSessionId, eventCount },
    statePath = getDefaultStatePath(),
) {
    const run = async () => {
        const release = await acquireFileLock(`${statePath}.lock`);
        try {
            let state;
            try {
                const raw = await readFile(statePath, "utf8");
                state = parseStateJson(raw);
            } catch (err) {
                if (err?.code === "ENOENT") {
                    state = { version: 1, imported: {} };
                } else {
                    throw new Error(`Refusing to overwrite unreadable state file: ${err?.message || String(err)}`);
                }
            }
            const key = makeSessionKey(source, sessionId);
            const record = sanitizeRecord({
                source,
                sessionId,
                title: title || sessionId,
                targetSessionId,
                eventCount: Number.isInteger(eventCount) ? eventCount : 0,
                importedAt: new Date().toISOString(),
            });
            state.imported[key] = record;
            await atomicWriteJson(statePath, state);
            return record;
        } finally {
            await release();
        }
    };

    const next = inProcessQueue.then(run, run);
    inProcessQueue = next.catch(() => {});
    return next;
}
