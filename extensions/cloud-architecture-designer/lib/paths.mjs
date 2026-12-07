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
export const READ_FLAGS = fsConstants.O_RDONLY | (fsConstants.O_NONBLOCK ?? 0);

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
 * inside `root`. Returns the bytes and the canonical path.
 */
export function readWorkspaceFile(root, absolutePath, { maxBytes, field }) {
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
    let fd;
    try {
        fd = openSync(realPath, READ_FLAGS);
    } catch {
        throw new CodedError("FILE_READ_FAILED", `${field} could not be opened: ${safeText(shown)}`);
    }
    try {
        const stat = fstatSync(fd);
        if (!stat.isFile()) {
            throw new CodedError("FILE_READ_FAILED", `${field} is not a regular file: ${safeText(shown)}`);
        }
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
