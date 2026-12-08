import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { randomBytes, timingSafeEqual } from "node:crypto";
import { dirname, join, resolve, sep } from "node:path";
import { homedir } from "node:os";
import { lstat, readdir, realpath, rmdir, unlink } from "node:fs/promises";
import { renderUiHtml } from "./ui.mjs";
import { getCopilotHome } from "./state.mjs";

function getAllowedSessionRoots() {
    return [
        resolve(homedir(), ".codex", "sessions"),
        resolve(homedir(), ".claude", "projects"),
        resolve(getCopilotHome(), "session-state"),
    ];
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

async function resolveAllowedRealPath(targetPath) {
    if (typeof targetPath !== "string" || !targetPath) return null;
    let realTarget;
    try {
        // Always validate the fully resolved destination so symlinks cannot escape allowed roots.
        realTarget = await realpath(targetPath);
    } catch {
        return null;
    }
    const normTarget = process.platform === "win32" ? realTarget.toLowerCase() : realTarget;
    for (const root of getAllowedSessionRoots()) {
        let realRoot;
        try {
            realRoot = await realpath(root);
        } catch {
            continue;
        }
        const normRoot = process.platform === "win32" ? realRoot.toLowerCase() : realRoot;
        if (normTarget.startsWith(normRoot + sep)) return realTarget;
    }
    return null;
}

function spawnAndObserve(cmd, args, { label, timeoutMs = 1500, allowedExitCodes = [0] }) {
    return new Promise((resolvePromise, rejectPromise) => {
        let settled = false;
        let timer = null;
        const finish = (err, result) => {
            if (settled) return;
            settled = true;
            if (timer) clearTimeout(timer);
            if (err) rejectPromise(err);
            else resolvePromise(result);
        };

        let child;
        try {
            child = spawn(cmd, args, { stdio: "ignore", windowsHide: true });
        } catch (err) {
            finish(new Error(`Failed to launch ${cmd}: ${err?.message || String(err)}`));
            return;
        }

        timer = setTimeout(() => {
            child.unref?.();
            finish(null, { uncertain: true });
        }, timeoutMs);

        child.on("error", (err) => {
            finish(new Error(`Failed to launch ${cmd}: ${err?.message || String(err)}`));
        });
        child.on("exit", (code, signal) => {
            if (signal) {
                finish(new Error(`${cmd} terminated by signal ${signal} while ${label}.`));
            } else if (allowedExitCodes.includes(code)) {
                finish(null, { uncertain: code !== 0 });
            } else {
                finish(new Error(`${cmd} exited with code ${code} while ${label}.`));
            }
        });
    });
}

export async function revealInFileExplorer(filePath) {
    const abs = await resolveAllowedRealPath(filePath);
    if (!abs) {
        const err = new Error("Path does not exist or is outside allowed session directories.");
        err.statusCode = 400;
        throw err;
    }
    if (process.platform === "win32") {
        // Windows Explorer routinely exits with code 1 after handing off /select to the running shell.
        return spawnAndObserve("explorer.exe", [`/select,${abs}`], {
            label: "opening File Explorer",
            allowedExitCodes: [0, 1],
        });
    }
    if (process.platform === "darwin") {
        return spawnAndObserve("open", ["-R", abs], { label: "opening Finder" });
    }
    return spawnAndObserve("xdg-open", [dirname(abs)], { label: "opening file manager" });
}

async function assertCopilotDirNotInUse(dirPath) {
    let entries;
    try {
        entries = await readdir(dirPath);
    } catch {
        return;
    }
    for (const name of entries) {
        const m = name.match(/^inuse\.(\d+)\.(lock|hold)$/i);
        if (m) {
            const pid = Number.parseInt(m[1], 10);
            if (isPidAlive(pid)) {
                const err = new Error(`Refusing to delete active Copilot session (in use by PID ${pid}).`);
                err.statusCode = 409;
                throw err;
            }
        }
    }
}

async function safeRemoveSingleFile(filePath) {
    const st = await lstat(filePath);
    if (st.isSymbolicLink() || st.isDirectory()) {
        const err = new Error("Refusing to delete symbolic link or directory as a session file.");
        err.statusCode = 400;
        throw err;
    }
    const realFile = await resolveAllowedRealPath(filePath);
    if (!realFile) {
        const err = new Error("Refusing to delete path outside allowed session directories.");
        err.statusCode = 400;
        throw err;
    }
    await unlink(realFile);
    return realFile;
}

async function safeRemoveSessionDir(dirPath) {
    const st = await lstat(dirPath);
    if (st.isSymbolicLink() || !st.isDirectory()) {
        const err = new Error("Refusing to delete non-directory or symbolic link session folder.");
        err.statusCode = 400;
        throw err;
    }
    const realDir = await resolveAllowedRealPath(dirPath);
    if (!realDir) {
        const err = new Error("Refusing to delete path outside allowed session directories.");
        err.statusCode = 400;
        throw err;
    }
    // Walk bottom-up verifying each real directory remains inside allowed roots and never following symlinks.
    const entries = await readdir(realDir, { withFileTypes: true });
    for (const entry of entries) {
        const childPath = join(realDir, entry.name);
        const childSt = await lstat(childPath);
        if (childSt.isSymbolicLink()) {
            // Unlink the symlink itself without traversing into its target.
            await unlink(childPath);
        } else if (childSt.isDirectory()) {
            await safeRemoveSessionDir(childPath);
        } else {
            const verifiedChild = await resolveAllowedRealPath(childPath);
            if (!verifiedChild) {
                const err = new Error("Refusing to delete path outside allowed session directories.");
                err.statusCode = 400;
                throw err;
            }
            await unlink(verifiedChild);
        }
    }
    const verifiedDirAgain = await resolveAllowedRealPath(realDir);
    if (!verifiedDirAgain) {
        const err = new Error("Refusing to delete path outside allowed session directories.");
        err.statusCode = 400;
        throw err;
    }
    await rmdir(verifiedDirAgain);
    return verifiedDirAgain;
}

export async function deleteSessionFiles(sessionMeta) {
    const rawPaths = Array.isArray(sessionMeta?.rolloutPaths) && sessionMeta.rolloutPaths.length > 0
        ? [...new Set(sessionMeta.rolloutPaths.filter((p) => typeof p === "string" && p))]
        : (typeof sessionMeta?.filePath === "string" && sessionMeta.filePath ? [sessionMeta.filePath] : []);

    if (!rawPaths.length) {
        const err = new Error("Missing session file path.");
        err.statusCode = 400;
        throw err;
    }

    const isCopilotDir = typeof sessionMeta.source === "string" && sessionMeta.source.startsWith("copilot-");
    if (isCopilotDir) {
        const target = dirname(resolve(rawPaths[0]));
        let st;
        try {
            st = await lstat(target);
        } catch (err) {
            if (err?.code === "ENOENT") {
                const notFound = new Error("Session directory no longer exists on disk.");
                notFound.statusCode = 404;
                throw notFound;
            }
            throw err;
        }
        if (st.isSymbolicLink()) {
            const err = new Error("Refusing to delete symbolic link target.");
            err.statusCode = 400;
            throw err;
        }
        const realDir = await resolveAllowedRealPath(target);
        if (!realDir) {
            const err = new Error("Refusing to delete path outside allowed session directories.");
            err.statusCode = 400;
            throw err;
        }
        await assertCopilotDirNotInUse(realDir);
        const deletedPath = await safeRemoveSessionDir(realDir);
        return { deletedPath, deletedPaths: [deletedPath] };
    }

    // Validate all rollout paths before removing any of them.
    const verified = [];
    for (const p of rawPaths) {
        let st;
        try {
            st = await lstat(p);
        } catch (err) {
            if (err?.code === "ENOENT") {
                if (rawPaths.length === 1) {
                    const notFound = new Error("Session file no longer exists on disk.");
                    notFound.statusCode = 404;
                    throw notFound;
                }
                continue;
            }
            throw err;
        }
        if (st.isSymbolicLink()) {
            const err = new Error("Refusing to delete symbolic link target.");
            err.statusCode = 400;
            throw err;
        }
        const realFile = await resolveAllowedRealPath(p);
        if (!realFile) {
            const err = new Error("Refusing to delete path outside allowed session directories.");
            err.statusCode = 400;
            throw err;
        }
        verified.push(realFile);
    }

    if (!verified.length) {
        const notFound = new Error("Session file no longer exists on disk.");
        notFound.statusCode = 404;
        throw notFound;
    }

    const deletedPaths = [];
    try {
        for (const realFile of verified) {
            deletedPaths.push(await safeRemoveSingleFile(realFile));
        }
    } catch (err) {
        err.deletedPaths = deletedPaths;
        if (deletedPaths.length > 0) {
            err.message = `Partially deleted ${deletedPaths.length} of ${verified.length} rollout file(s) before failing: ${err.message}`;
        }
        throw err;
    }
    return { deletedPath: deletedPaths[0], deletedPaths };
}

const DEEP_LINK_RE = /^(ghapp|github-app):\/\/sessions\/[0-9a-zA-Z_-]{1,128}$/;

function safeTokenEquals(a, b) {
    if (typeof a !== "string" || typeof b !== "string") return false;
    const ba = Buffer.from(a, "utf8");
    const bb = Buffer.from(b, "utf8");
    if (ba.length !== bb.length) return false;
    return timingSafeEqual(ba, bb);
}

export function openDeepLink(url) {
    if (typeof url !== "string" || !DEEP_LINK_RE.test(url)) {
        const err = new Error("Invalid Copilot App session deep link.");
        err.statusCode = 400;
        return Promise.reject(err);
    }

    let cmd;
    let args;
    if (process.platform === "win32") {
        cmd = "powershell.exe";
        args = ["-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", "Start-Process", "-FilePath", url];
    } else if (process.platform === "darwin") {
        cmd = "open";
        args = [url];
    } else {
        cmd = "xdg-open";
        args = [url];
    }

    return spawnAndObserve(cmd, args, { label: "opening deep link" });
}

function sendJson(res, status, data) {
    const body = JSON.stringify(data);
    res.writeHead(status, {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    });
    res.end(body);
}

async function readJsonBody(req) {
    const ct = String(req.headers["content-type"] || "").toLowerCase();
    if (!ct.startsWith("application/json")) {
        const err = new Error("Content-Type must be application/json");
        err.statusCode = 415;
        throw err;
    }
    const chunks = [];
    let total = 0;
    for await (const chunk of req) {
        total += chunk.length;
        if (total > 1024 * 1024) {
            const err = new Error("Request body too large");
            err.statusCode = 413;
            throw err;
        }
        chunks.push(chunk);
    }
    const text = Buffer.concat(chunks).toString("utf8");
    try {
        return text ? JSON.parse(text) : {};
    } catch {
        const err = new Error("Invalid JSON request body");
        err.statusCode = 400;
        throw err;
    }
}

export async function startCanvasServer({ getSessions, getCounts, getPreview, importByKey, deleteByKey }) {
    const token = randomBytes(32).toString("hex");
    const html = renderUiHtml(token);
    let expectedHost = "";
    let expectedOrigin = "";

    const server = createServer(async (req, res) => {
        try {
            const host = String(req.headers.host || "");
            if (expectedHost && host !== expectedHost) {
                sendJson(res, 403, { error: "Forbidden host" });
                return;
            }
            const origin = req.headers.origin;
            if (origin && expectedOrigin && origin !== expectedOrigin) {
                sendJson(res, 403, { error: "Forbidden origin" });
                return;
            }

            const url = new URL(req.url || "/", `http://${expectedHost || "127.0.0.1"}`);
            if (req.method === "GET" && (url.pathname === "/" || url.pathname === "/index.html")) {
                const reqToken = url.searchParams.get("token") || "";
                if (!safeTokenEquals(reqToken, token)) {
                    res.writeHead(403, { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" });
                    res.end("Forbidden: missing or invalid canvas token.");
                    return;
                }
                res.writeHead(200, {
                    "Content-Type": "text/html; charset=utf-8",
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                });
                res.end(html);
                return;
            }

            // All API routes require the per-instance capability token header.
            const apiToken = String(req.headers["x-migrate-to-copilot-token"] || "");
            if (!safeTokenEquals(apiToken, token)) {
                sendJson(res, 401, { error: "Unauthorized" });
                return;
            }

            if (req.method === "GET" && url.pathname === "/api/counts") {
                const snapshotId = Number(url.searchParams.get("snapshotId")) || 0;
                const payload = await getCounts(snapshotId);
                sendJson(res, 200, payload);
                return;
            }
            if (req.method === "GET" && url.pathname === "/api/sessions") {
                const payload = await getSessions({
                    cursor: Number(url.searchParams.get("cursor")) || 0,
                    snapshotId: Number(url.searchParams.get("snapshotId")) || 0,
                    limit: Number(url.searchParams.get("limit")) || 40,
                    source: url.searchParams.get("source") || "all",
                    cwd: url.searchParams.get("cwd") || "",
                    q: url.searchParams.get("q") || "",
                    hideCopilotApp: url.searchParams.get("hideCopilotApp") !== "0",
                    hideImported: url.searchParams.get("hideImported") === "1",
                    force: url.searchParams.get("refresh") === "1",
                });
                sendJson(res, 200, payload);
                return;
            }
            if (req.method === "GET" && url.pathname === "/api/preview") {
                const key = url.searchParams.get("key") || "";
                const filePath = url.searchParams.get("filePath") || "";
                const controller = new AbortController();
                res.once("close", () => { if (!res.writableEnded) controller.abort(); });
                const payload = await getPreview(key, { filePath, signal: controller.signal });
                if (!controller.signal.aborted) sendJson(res, 200, payload);
                return;
            }
            if (req.method === "POST" && url.pathname === "/api/import") {
                const body = await readJsonBody(req);
                const payload = await importByKey(body.key, body.options || {}, { filePath: body.filePath || "" });
                sendJson(res, 200, payload);
                return;
            }
            if (req.method === "POST" && url.pathname === "/api/open-deeplink") {
                const body = await readJsonBody(req);
                const outcome = await openDeepLink(body.url);
                sendJson(res, 200, { ok: true, url: body.url, uncertain: Boolean(outcome?.uncertain) });
                return;
            }
            if (req.method === "POST" && url.pathname === "/api/reveal-file") {
                const body = await readJsonBody(req);
                await revealInFileExplorer(body.filePath);
                sendJson(res, 200, { ok: true });
                return;
            }
            if (req.method === "POST" && url.pathname === "/api/delete-session") {
                const body = await readJsonBody(req);
                const payload = await deleteByKey(body.key, { filePath: body.filePath || "" });
                sendJson(res, 200, payload);
                return;
            }
            sendJson(res, 404, { error: "Not found" });
        } catch (err) {
            sendJson(res, err?.statusCode || 500, { error: err?.message || String(err) });
        }
    });

    await new Promise((resolve, reject) => {
        server.once("error", reject);
        server.listen(0, "127.0.0.1", () => {
            server.off("error", reject);
            resolve();
        });
    });

    const addr = server.address();
    const port = typeof addr === "object" && addr ? addr.port : 0;
    expectedHost = `127.0.0.1:${port}`;
    expectedOrigin = `http://${expectedHost}`;
    return { server, token, url: `http://${expectedHost}/?token=${token}` };
}
