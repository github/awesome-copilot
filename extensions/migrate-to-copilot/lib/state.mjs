import { mkdir, open, readFile, rename, stat, unlink, writeFile } from "node:fs/promises";
import { randomBytes } from "node:crypto";
import { dirname, join } from "node:path";
import { homedir } from "node:os";

const DEFAULT_STATE_PATH = join(homedir(), ".copilot", "migrate-to-copilot-state.json");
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

export async function loadImportState(statePath = DEFAULT_STATE_PATH) {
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

async function acquireFileLock(lockPath) {
    const deadline = Date.now() + LOCK_TIMEOUT_MS;
    const ownerToken = `${process.pid}:${randomBytes(8).toString("hex")}`;
    await mkdir(dirname(lockPath), { recursive: true });
    while (true) {
        try {
            const handle = await open(lockPath, "wx");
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
                throw new Error("Timed out waiting for migrate-to-copilot state lock.");
            }
            // Only reclaim a lock if the owning PID is provably dead and the lock is past grace period.
            try {
                const [st, content] = await Promise.all([stat(lockPath), readFile(lockPath, "utf8")]);
                const holderPid = Number.parseInt(content.split(":")[0], 10);
                if (Date.now() - st.mtimeMs > 2_000 && Number.isInteger(holderPid) && !isPidAlive(holderPid)) {
                    await unlink(lockPath).catch(() => {});
                    continue;
                }
            } catch {
                // Lock disappeared or unreadable; fall through to bounded backoff.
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
    await writeFile(tmpPath, body, "utf8");
    try {
        await rename(tmpPath, filePath);
    } catch (err) {
        await unlink(tmpPath).catch(() => {});
        throw err;
    }
}

export async function recordImport(
    { source, sessionId, title, targetSessionId, eventCount },
    statePath = DEFAULT_STATE_PATH,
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
