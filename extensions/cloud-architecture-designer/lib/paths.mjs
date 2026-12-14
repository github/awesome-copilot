// Workspace-bound file access for submitted contracts and manifests.
//
// Paths arrive as workspace- or contract-relative strings. They are checked
// lexically, then again after resolving symlinks and junctions, and files are
// read once through a single descriptor with a byte ceiling.
//
// A file is checked to be a regular file before it is opened, and is opened
// without blocking, so a named pipe (FIFO) can never stall the extension.
// Folders are created one level at a time, each inside a folder that has
// already been checked, so nothing is created outside the workspace.
//
// Checks and the file operations they protect are separate calls, so another
// program could swap a file or folder for a link in between. Two things narrow
// that gap: a file is opened without following a final link (where the platform
// has O_NOFOLLOW), and once opened it must be the same file (device and inode)
// that is now at its checked, canonical path inside the workspace; a folder's
// identity is recorded when it is checked and compared again right before each
// write and rename into it. Node.js has no openat(), so a window of microseconds
// between the last check and the operation remains.

import { closeSync, constants as fsConstants, fstatSync, mkdirSync, openSync, readSync, realpathSync, statSync } from "node:fs";
import { isAbsolute, join, relative, resolve, sep } from "node:path";
import { CodedError } from "./worker-jobs.mjs";
import { isPrintable, safeText } from "./diagnostics.mjs";

const MAX_PATH_LENGTH = 1024;

/**
 * Read-only, and non-blocking where the platform has the flag: opening a FIFO
 * then returns at once instead of waiting for a writer. Windows has no
 * O_NONBLOCK, and its named pipes live outside the workspace's file system.
 * The flag has no effect on reading a regular file.
 */
const READ_FLAGS = fsConstants.O_RDONLY | (fsConstants.O_NONBLOCK ?? 0);
/** READ_FLAGS, and a final link is never followed (no O_NOFOLLOW on Windows: the identity check covers it). */
const OPEN_FLAGS = READ_FLAGS | (fsConstants.O_NOFOLLOW ?? 0);

const sameFile = (a, b) => a.dev === b.dev && a.ino === b.ino;

/**
 * Opens the file at the canonical path `realPath` for reading, and proves that the
 * descriptor is the regular file now at that path, still inside `root`.
 * @returns {{ fd: number, size: number } | { problem: "open" | "not_file" | "moved" }}
 *   moved: the path no longer leads to the file that was opened (it was swapped)
 */
export function openInside(root, realPath) {
    let fd;
    try {
        fd = openSync(realPath, OPEN_FLAGS);
    } catch {
        return { problem: "open" };
    }
    let problem = null;
    let stat;
    try {
        stat = fstatSync(fd, { bigint: true });
        if (!stat.isFile()) problem = "not_file";
        else {
            const now = realpathSync.native(realPath);
            if (now !== realPath || !isInside(root, now) || !sameFile(statSync(now, { bigint: true }), stat)) problem = "moved";
        }
    } catch {
        problem = "moved";
    }
    if (problem) {
        closeSync(fd);
        return { problem };
    }
    return { fd, size: Number(stat.size) };
}

/**
 * Records the identity of `realDir`, a canonical folder checked to be inside `root`,
 * and returns a function that throws `error()` unless that same folder is still at
 * that canonical path. Call it right before each write and rename into the folder.
 */
export function folderGuard(root, realDir, error) {
    let id;
    try {
        id = statSync(realDir, { bigint: true });
    } catch {
        throw error();
    }
    return () => {
        let now;
        let stat;
        try {
            now = realpathSync.native(realDir);
            stat = statSync(now, { bigint: true });
        } catch {
            throw error();
        }
        if (now !== realDir || !isInside(root, now) || !stat.isDirectory() || !sameFile(stat, id)) throw error();
    };
}

/** True when `path` is an existing regular file (links followed). Never opens it. */
export function isRegularFile(path) {
    try {
        return statSync(path).isFile();
    } catch {
        return false;
    }
}

/**
 * Creates `segments` below the canonical folder `base`, one folder at a time.
 * Each folder is created only inside a folder already checked, and is checked
 * itself after resolving links: it must still be inside `base`. Returns the
 * canonical path of the last folder.
 * @param {string} base canonical absolute folder
 * @param {string[]} segments folder names below `base`
 * @param {{ outside: () => CodedError, failed: (shown: string) => CodedError }} errors
 */
export function ensureDirInside(base, segments, { outside, failed }) {
    let current = base;
    for (let i = 0; i < segments.length; i++) {
        const next = join(current, segments[i]);
        try {
            mkdirSync(next);
        } catch (err) {
            if (err?.code !== "EEXIST") throw failed(segments.slice(0, i + 1).join("/"));
        }
        let real;
        try {
            real = realpathSync.native(next);
        } catch {
            throw failed(segments.slice(0, i + 1).join("/")); // e.g. a link to nowhere
        }
        if (!isInside(base, real)) throw outside();
        current = real;
    }
    return current;
}

/** True when `target` is `root` itself or below it. Both must be absolute and canonical. */
export function isInside(root, target) {
    const rel = relative(root, target);
    if (rel === "") return true;
    // Only a whole ".." segment leaves root; a child named "..data" stays inside.
    // An absolute result means another drive or UNC share on Windows.
    return rel !== ".." && !rel.startsWith(`..${sep}`) && !isAbsolute(rel);
}

/** Canonical absolute path of the workspace root. */
export function realWorkspaceRoot(root) {
    if (typeof root !== "string" || !root) {
        throw new CodedError("NO_WORKSPACE", "This canvas instance has no workspace folder.", {
            hint: "Open a folder in VS Code, then reopen the canvas.",
        });
    }
    try {
        return realpathSync.native(resolve(root));
    } catch {
        throw new CodedError("NO_WORKSPACE", "The workspace folder for this canvas instance could not be read.");
    }
}

/**
 * Resolves a relative path below `baseDir` and checks that it stays inside
 * `root` lexically. Accepts "/" and "\" as separators on every platform.
 * Returns an absolute path; the file is not touched.
 */
export function resolveRelative(root, baseDir, value, field) {
    if (typeof value !== "string" || value.length === 0) {
        throw new CodedError("INVALID_INPUT", `${field} must be a non-empty string.`);
    }
    if (value.length > MAX_PATH_LENGTH || !isPrintable(value)) {
        throw new CodedError("INVALID_INPUT", `${field} must be at most ${MAX_PATH_LENGTH} printable characters.`);
    }
    // Absolute POSIX or Windows paths, drive-relative "C:x", UNC and URL-like values.
    if (/^[\\/]/.test(value) || /^[A-Za-z]:/.test(value) || /^[A-Za-z][A-Za-z0-9+.-]*:\/\//.test(value) || isAbsolute(value)) {
        throw new CodedError("INVALID_INPUT", `${field} must be relative, not absolute: ${safeText(value)}`, {
            hint: field === "contractPath"
                ? "Pass the contract path relative to the workspace root, e.g. .cache/cloud-architecture-designer/<run>/contract.json."
                : "Make manifestPath relative to the contract file's directory, e.g. manifests.yaml.",
        });
    }
    const segments = value.split(/[\\/]+/).filter((s) => s !== "" && s !== ".");
    const target = resolve(baseDir, ...segments);
    if (!isInside(root, target)) {
        throw new CodedError("PATH_OUTSIDE_WORKSPACE", `${field} resolves outside the workspace: ${safeText(value)}`, {
            hint: "Write the contract and manifest inside the workspace, e.g. under .cache/cloud-architecture-designer/.",
        });
    }
    return target;
}

/** Workspace-relative display form with forward slashes. */
export function displayPath(root, absolutePath) {
    return relative(root, absolutePath).split(sep).join("/");
}

/**
 * Reads one regular file inside the workspace, at most `maxBytes` bytes.
 * Symlinks and junctions are followed, and the final target must still be
 * inside `root`; the file that is opened must be that target (see openInside).
 * Returns the bytes and the canonical path. `beforeOpen` is a test hook that
 * runs after the checks, right before the file is opened.
 */
export function readWorkspaceFile(root, absolutePath, { maxBytes, field, beforeOpen }) {
    const shown = displayPath(root, absolutePath);
    let realPath;
    try {
        realPath = realpathSync.native(absolutePath);
    } catch (err) {
        throw new CodedError("FILE_READ_FAILED", `${field} could not be found: ${safeText(shown)}`, {
            hint: err?.code === "ENOENT" ? "Check the path, and that the file was written before submitting." : undefined,
        });
    }
    if (!isInside(root, realPath)) {
        throw new CodedError("PATH_OUTSIDE_WORKSPACE", `${field} links to a file outside the workspace: ${safeText(shown)}`);
    }

    // Checked before opening: opening a FIFO for a blocking read waits for a writer forever.
    let before;
    try {
        before = statSync(realPath);
    } catch {
        throw new CodedError("FILE_READ_FAILED", `${field} could not be opened: ${safeText(shown)}`);
    }
    if (!before.isFile()) {
        throw new CodedError("FILE_READ_FAILED", `${field} is not a regular file: ${safeText(shown)}`);
    }
    beforeOpen?.();
    const opened = openInside(root, realPath);
    if (opened.problem === "open") throw new CodedError("FILE_READ_FAILED", `${field} could not be opened: ${safeText(shown)}`);
    if (opened.problem === "not_file") throw new CodedError("FILE_READ_FAILED", `${field} is not a regular file: ${safeText(shown)}`);
    if (opened.problem === "moved") {
        throw new CodedError("FILE_READ_FAILED", `${field} was replaced while it was being opened, so it was not read: ${safeText(shown)}`, {
            hint: "Write each submission to a fresh directory and do not modify it until the action returns.",
        });
    }
    const { fd } = opened;
    try {
        const stat = { size: opened.size };
        if (stat.size > maxBytes) {
            throw new CodedError("LIMIT_EXCEEDED", `${field} is ${stat.size} bytes; the limit is ${maxBytes} bytes.`);
        }
        // Read through the same descriptor, one byte past the limit to catch growth since fstat.
        const buffer = Buffer.alloc(Math.min(stat.size, maxBytes) + 1);
        let length = 0;
        for (;;) {
            const n = readSync(fd, buffer, length, buffer.length - length, null);
            if (n === 0) break;
            length += n;
            if (length === buffer.length) break;
        }
        if (length > maxBytes) {
            throw new CodedError("LIMIT_EXCEEDED", `${field} is larger than the limit of ${maxBytes} bytes.`);
        }
        if (length !== stat.size) {
            throw new CodedError("FILE_READ_FAILED", `${field} changed while it was being read: ${safeText(shown)}`, {
                hint: "Write each submission to a fresh directory and do not modify it until the action returns.",
            });
        }
        return { buffer: buffer.subarray(0, length), realPath };
    } catch (err) {
        if (err instanceof CodedError) throw err;
        throw new CodedError("FILE_READ_FAILED", `${field} could not be read: ${safeText(shown)}`);
    } finally {
        closeSync(fd);
    }
}
