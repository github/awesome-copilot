import { chmod, mkdir, readFile, rename, rm, stat, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import { randomBytes } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";

const LOCK_RETRY_MS = 10;
const LOCK_TIMEOUT_MS = 10_000;

async function acquireLock(path) {
    const lockPath = `${path}.lock`;
    const deadline = Date.now() + LOCK_TIMEOUT_MS;
    while (true) {
        try {
            await mkdir(lockPath, { mode: 0o700 });
            return lockPath;
        } catch (error) {
            if (error.code !== "EEXIST") throw error;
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
    const lockPath = await acquireLock(path);
    try {
        const current = await readPrivateJson(path);
        const next = await update(current);
        await replacePrivateJson(path, next);
        return next;
    } finally {
        await rm(lockPath, { recursive: true, force: true });
    }
}

