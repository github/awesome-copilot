import { chmod, mkdir, readFile, rename, rm, stat, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { randomBytes } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";

const LOCK_RETRY_MS = 10;
const LOCK_TIMEOUT_MS = 10_000;
const MISSING_OWNER_GRACE_MS = 2_000;

function isProcessAlive(pid) {
    if (!Number.isInteger(pid) || pid <= 0) return false;
    try {
        process.kill(pid, 0);
        return true;
    } catch (error) {
        return error.code === "EPERM";
    }
}

async function readLockOwner(lockPath) {
    try {
        return JSON.parse(await readFile(join(lockPath, "owner.json"), "utf8"));
    } catch (error) {
        if (error.code !== "ENOENT" && !(error instanceof SyntaxError)) throw error;
        return null;
    }
}

function sameOwner(left, right) {
    if (left === null && right === null) return true;
    return left && right && left.pid === right.pid && left.token === right.token;
}

async function recoverAbandonedLock(lockPath, expectedOwner) {
    const guardPath = `${lockPath}.recovery`;
    const guard = await acquireRecoveryGuard(guardPath, pathFromLock(lockPath));
    if (!guard) return false;
    try {
        const currentOwner = await readLockOwner(lockPath);
        if (!sameOwner(expectedOwner, currentOwner) || isProcessAlive(currentOwner?.pid)) return false;
        const quarantine = `${lockPath}.stale-${process.pid}-${randomBytes(6).toString("hex")}`;
        try { await rename(lockPath, quarantine); }
        catch (error) {
            if (error.code === "ENOENT" || error.code === "ENOTEMPTY" || error.code === "EEXIST") return false;
            throw error;
        }

        const movedOwner = await readLockOwner(quarantine);
        if (!sameOwner(expectedOwner, movedOwner) || isProcessAlive(movedOwner?.pid)) {
            try { await rename(quarantine, lockPath); }
            catch (error) {
                if (error.code !== "ENOENT" && error.code !== "ENOTEMPTY" && error.code !== "EEXIST") throw error;
            }
            return false;
        }
        await rm(quarantine, { recursive: true, force: true });
        return true;
    } finally {
        await releaseOwnedDirectory(guardPath, guard.owner);
    }
}

function pathFromLock(lockPath) {
    return lockPath.endsWith(".lock") ? lockPath.slice(0, -5) : lockPath;
}

async function acquireRecoveryGuard(guardPath, displayPath) {
    const owner = { pid: process.pid, token: randomBytes(12).toString("hex") };
    const deadline = Date.now() + LOCK_TIMEOUT_MS;
    while (true) {
        try {
            await mkdir(guardPath, { mode: 0o700 });
            await writeFile(join(guardPath, "owner.json"), `${JSON.stringify(owner)}\n`, {
                flag: "wx",
                mode: 0o600,
            });
            return { owner };
        } catch (error) {
            if (error.code !== "EEXIST") throw error;
            const foundOwner = await readLockOwner(guardPath);
            const guardStat = await stat(guardPath).catch((statError) => {
                if (statError.code === "ENOENT") return null;
                throw statError;
            });
            if (!guardStat) continue;
            const abandoned = foundOwner
                ? !isProcessAlive(foundOwner.pid)
                : Date.now() - guardStat.mtimeMs > MISSING_OWNER_GRACE_MS;
            if (abandoned) {
                const quarantine = `${guardPath}.stale-${process.pid}-${randomBytes(6).toString("hex")}`;
                try {
                    await rename(guardPath, quarantine);
                    const movedOwner = await readLockOwner(quarantine);
                    if (sameOwner(foundOwner, movedOwner) && !isProcessAlive(movedOwner?.pid)) {
                        await rm(quarantine, { recursive: true, force: true });
                    } else {
                        try { await rename(quarantine, guardPath); }
                        catch (restoreError) { if (restoreError.code !== "EEXIST") throw restoreError; }
                    }
                    continue;
                } catch (renameError) {
                    if (renameError.code !== "ENOENT" && renameError.code !== "EEXIST") throw renameError;
                }
            }
            if (Date.now() >= deadline) throw new Error(`Timed out waiting for state recovery guard: ${displayPath}`);
            await delay(LOCK_RETRY_MS);
        }
    }
}

async function releaseOwnedDirectory(path, owner) {
    const currentOwner = await readLockOwner(path);
    if (sameOwner(owner, currentOwner)) await rm(path, { recursive: true, force: true });
}

async function acquireLock(path) {
    await mkdir(dirname(path), { recursive: true, mode: 0o700 });
    const lockPath = `${path}.lock`;
    const owner = { pid: process.pid, token: randomBytes(12).toString("hex") };
    const deadline = Date.now() + LOCK_TIMEOUT_MS;
    while (true) {
        try {
            await mkdir(lockPath, { mode: 0o700 });
            await writeFile(join(lockPath, "owner.json"), `${JSON.stringify(owner)}\n`, {
                flag: "wx",
                mode: 0o600,
            });
            return { lockPath, owner };
        } catch (error) {
            if (error.code !== "EEXIST") throw error;
            const foundOwner = await readLockOwner(lockPath);
            const lockStat = await stat(lockPath).catch((statError) => {
                if (statError.code === "ENOENT") return null;
                throw statError;
            });
            if (!lockStat) continue;
            const abandoned = foundOwner
                ? !isProcessAlive(foundOwner.pid)
                : Date.now() - lockStat.mtimeMs > MISSING_OWNER_GRACE_MS;
            if (abandoned && await recoverAbandonedLock(lockPath, foundOwner)) continue;
            if (Date.now() >= deadline) throw new Error(`Timed out waiting for state lock: ${path}`);
            await delay(LOCK_RETRY_MS);
        }
    }
}

export async function readPrivateJson(path) {
    try {
        await chmod(path, 0o600);
        return JSON.parse(await readFile(path, "utf8"));
    } catch (error) {
        if (error.code !== "ENOENT") {
            try { await stat(path); }
            catch (statError) { if (statError.code === "ENOENT") return {}; throw statError; }
        }
        return {};
    }
}

async function replacePrivateJson(path, value) {
    const directory = dirname(path);
    await mkdir(directory, { recursive: true, mode: 0o700 });
    try { await chmod(path, 0o600); }
    catch (error) { if (error.code !== "ENOENT") throw error; }
    const temporary = `${path}.${process.pid}.${randomBytes(6).toString("hex")}.tmp`;
    try {
        await writeFile(temporary, `${JSON.stringify(value, null, 2)}\n`, { mode: 0o600 });
        await chmod(temporary, 0o600);
        await rename(temporary, path);
        await chmod(path, 0o600);
    } finally {
        await rm(temporary, { force: true }).catch((error) => {
            if (error.code !== "ENOENT") throw error;
        });
    }
}

export async function updatePrivateJson(path, update) {
    const { lockPath, owner } = await acquireLock(path);
    try {
        const current = await readPrivateJson(path);
        const next = await update(current);
        await replacePrivateJson(path, next);
        return next;
    } finally {
        await releaseOwnedDirectory(lockPath, owner);
    }
}

