// Publishing: write the exact SVG of one revision below docs/diagrams/, and
// optionally replace one marked section of docs/architecture.md.
//
//   - targets are workspace-relative, below docs/diagrams/, ending in .svg
//   - the destination directory is created if needed, one folder at a time,
//     each checked after resolving links: it must still be below the
//     workspace's docs/diagrams/, and nothing is created outside it
//   - files are written to a temporary file in the same directory, flushed,
//     checked by the caller (beforeCommit) right before each rename attempt,
//     then renamed into place
//   - writers are serialized per canonical output path, across all instances
//     in this process
//   - the docs update replaces only the bytes between one exact, ordered pair
//     of marker lines, re-reads the file just before writing, and never adds
//     markers

import { randomBytes } from "node:crypto";
import {
    closeSync, fchmodSync, fsyncSync, lstatSync, openSync, readFileSync, realpathSync, renameSync, rmSync, writeSync,
} from "node:fs";
import { basename, dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { CodedError } from "./worker-jobs.mjs";
import { diagramName } from "./contract.mjs";
import { ensureDirInside, folderGuard, isInside, isRegularFile, openInside, realWorkspaceRoot } from "./paths.mjs";
import { isPrintable, safeText } from "./diagnostics.mjs";

export const DIAGRAMS_DIR = ["docs", "diagrams"];
export const DOCS_FILE = ["docs", "architecture.md"];
export const MAX_DOCS_BYTES = 1024 * 1024;
const SEGMENT = /^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$/;
const RESERVED = /^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)/i; // Windows device names
const MAX_TARGET_LENGTH = 512;

// --- Paths -----------------------------------------------------------------------

export const defaultTarget = (p) => `docs/diagrams/${diagramName(p)}.svg`;

/**
 * Validates a publish target and returns its segments, e.g. ["docs", "diagrams", "checkout-prod.svg"].
 * @throws {CodedError} INVALID_INPUT
 */
export function parseTarget(value) {
    const bad = (why) => new CodedError("INVALID_INPUT", `target ${why}: ${safeText(value, 200)}`, {
        hint: "Use a workspace-relative path below docs/diagrams/ ending in .svg, e.g. docs/diagrams/checkout-prod.svg.",
    });
    if (typeof value !== "string" || !value || value.length > MAX_TARGET_LENGTH || !isPrintable(value)) throw bad("must be a short, printable path");
    if (/^[\\/]/.test(value) || /^[A-Za-z]:/.test(value) || /^[A-Za-z][A-Za-z0-9+.-]*:\/\//.test(value)) throw bad("must be relative");
    const segments = value.split(/[\\/]+/).filter((s) => s !== "" && s !== ".");
    if (segments.some((s) => s === "..")) throw bad("must not contain ..");
    if (segments.length < 3 || segments[0] !== "docs" || segments[1] !== "diagrams") throw bad("must be below docs/diagrams/");
    for (const s of segments) {
        if (!SEGMENT.test(s) || RESERVED.test(s) || s.endsWith(".")) throw bad("has a file or folder name that is not allowed");
    }
    if (!segments.at(-1).endsWith(".svg") || segments.at(-1) === ".svg") throw bad("must name an .svg file");
    return segments;
}

/** Markdown embed relative to docs/architecture.md. Alt text from the release and profile. */
export function markdownEmbed(segments, provenance) {
    const release = provenance.release.charAt(0).toUpperCase() + provenance.release.slice(1);
    return `![${release} ${provenance.profile} architecture](./${segments.slice(1).join("/")})`;
}

export const markers = (p) => ({
    start: `<!-- cloud-architecture-designer:${diagramName(p)}:start -->`,
    end: `<!-- cloud-architecture-designer:${diagramName(p)}:end -->`,
});

// --- Locks -----------------------------------------------------------------------

const locks = new Map(); // canonical path -> tail of its queue

/** Runs fn with exclusive access to `key` among all writers in this process. */
export async function withPathLock(key, fn) {
    const canonical = process.platform === "win32" ? key.toLowerCase() : key;
    const previous = locks.get(canonical) ?? Promise.resolve();
    let release;
    const current = new Promise((r) => { release = r; });
    const tail = previous.then(() => current);
    locks.set(canonical, tail);
    await previous;
    try {
        return await fn();
    } finally {
        release();
        if (locks.get(canonical) === tail) locks.delete(canonical);
    }
}

// --- Atomic file writes ----------------------------------------------------------

/**
 * Writes `bytes` to `dir/name` through a flushed temporary file and a rename.
 * `beforeCommit` runs synchronously right before every rename attempt, including
 * retries after a busy destination, and may throw to abort; the temporary file
 * is then removed and the destination is left as it was. `checkDir` (from
 * folderGuard) throws when `dir` is no longer the folder that was checked; it
 * runs before the temporary file is created and again right before every
 * rename, after `beforeCommit`. `rename` is the filesystem call that commits
 * (injectable for tests).
 */
export async function writeAtomic(dir, name, bytes, { beforeCommit, checkDir, rename = renameSync } = {}) {
    checkDir?.();
    const final = join(dir, name);
    const old = lstatSync(final, { throwIfNoEntry: false });
    if (old?.isDirectory()) {
        throw new CodedError("WRITE_FAILED", `${name} exists and is a folder; nothing was written.`);
    }
    const temp = join(dir, `.${name}.${randomBytes(6).toString("hex")}.tmp`);
    let fd;
    try {
        fd = openSync(temp, "wx");
        // A replaced file keeps its permission bits, so a private (0600) file stays private.
        if (old?.isFile() && process.platform !== "win32") fchmodSync(fd, old.mode & 0o777);
        let offset = 0;
        while (offset < bytes.length) offset += writeSync(fd, bytes, offset, bytes.length - offset);
        fsyncSync(fd);
    } catch {
        if (fd !== undefined) closeSync(fd);
        rmSync(temp, { force: true });
        throw new CodedError("WRITE_FAILED", `${name} could not be written.`);
    }
    closeSync(fd);
    // On Windows a reader (an editor preview, a virus scanner) can hold the old file briefly.
    for (let attempt = 0; ; attempt++) {
        // Checked again on every attempt: the state can change during a retry delay.
        // Nothing awaits between this check and the rename.
        try {
            beforeCommit?.();
            checkDir?.();
        } catch (err) {
            rmSync(temp, { force: true });
            throw err;
        }
        try {
            rename(temp, final);
            return;
        } catch (err) {
            if (attempt < 5 && ["EPERM", "EBUSY", "EACCES"].includes(err?.code)) {
                await sleep(40 * (attempt + 1));
                continue;
            }
            rmSync(temp, { force: true });
            throw new CodedError("WRITE_FAILED", `${name} could not be replaced; another program may have it open.`);
        }
    }
}

/**
 * Creates (if needed) the directory for `segments`, one folder at a time, and
 * checks every folder after resolving links: docs/diagrams/ must be inside the
 * workspace, and every folder below it inside docs/diagrams/. Nothing is created
 * outside. Returns its canonical path, and `checkDir` for writeAtomic: it throws
 * when that path no longer leads to the same folder.
 */
export function prepareDiagramDir(workspaceRoot, segments) {
    const root = realWorkspaceRoot(workspaceRoot);
    const folders = segments.slice(0, -1);
    const errors = {
        outside: () => new CodedError("PATH_OUTSIDE_WORKSPACE", "The target folder resolves outside the workspace's docs/diagrams/; nothing was written."),
        failed: () => new CodedError("WRITE_FAILED", `The folder ${folders.join("/")} could not be created.`),
    };
    const realDiagrams = ensureDirInside(root, DIAGRAMS_DIR, errors);
    const realDir = ensureDirInside(realDiagrams, folders.slice(DIAGRAMS_DIR.length), errors);
    const checkDir = folderGuard(realDiagrams, realDir, () => new CodedError("PATH_OUTSIDE_WORKSPACE",
        `The folder ${folders.join("/")} was replaced while it was being written to; nothing was written there.`));
    return { root, realDir, checkDir };
}

// --- docs/architecture.md ----------------------------------------------------------

function readDocs(root, path) {
    // Checked before opening, and opened without blocking: a FIFO must not stall the extension.
    if (!isRegularFile(path)) return null;
    const opened = openInside(root, path);
    if (opened.problem) return null;
    const { fd } = opened;
    try {
        if (opened.size > MAX_DOCS_BYTES) return null;
        return readFileSync(fd);
    } catch {
        return null;
    } finally {
        closeSync(fd);
    }
}

/** Splits text into lines with their offsets and line endings. */
function lines(text) {
    const out = [];
    const re = /([^\r\n]*)(\r\n|\n|\r|$)/g;
    for (let m; (m = re.exec(text)); ) {
        out.push({ start: m.index, text: m[1], eol: m[2], next: m.index + m[0].length });
        if (m[2] === "") break;
    }
    return out;
}

/**
 * Replaces the section between the release/profile marker lines with `snippet`.
 * `isCancelled` is checked before waiting for the file, again once it is held,
 * and right before every rename attempt: when it returns true, nothing is written.
 * `onBeforeCommit` is a test hook that runs just before the final re-read.
 * @returns {Promise<{ docsStatus: string, docsMessage?: string }>}
 *   updated | unchanged | missing_or_ambiguous | conflict | write_failed | cancelled
 */
export async function updateDocsSection(workspaceRoot, provenance, snippet, { onBeforeCommit, isCancelled = () => false } = {}) {
    const shown = DOCS_FILE.join("/");
    const cancelled = { docsStatus: "cancelled", docsMessage: `The canvas was closed before ${shown} was updated; it was left as it is.` };
    if (isCancelled()) return cancelled;
    const root = realWorkspaceRoot(workspaceRoot);
    const path = join(root, ...DOCS_FILE);
    let realPath;
    try {
        realPath = realpathSync.native(path);
    } catch {
        return { docsStatus: "missing_or_ambiguous", docsMessage: `${shown} does not exist; add the marker lines to it, or paste the snippet yourself.` };
    }
    if (!isInside(root, realPath)) return { docsStatus: "missing_or_ambiguous", docsMessage: `${shown} links outside the workspace.` };
    let checkDir;
    try {
        checkDir = folderGuard(root, dirname(realPath), () => new CodedError("DOCS_MOVED", "moved"));
    } catch {
        return { docsStatus: "write_failed", docsMessage: `${shown} could not be written; it was left as it is.` };
    }

    return withPathLock(realPath, async () => {
        if (isCancelled()) return cancelled; // closed while another writer held the file
        const original = readDocs(root, realPath);
        if (!original) return { docsStatus: "missing_or_ambiguous", docsMessage: `${shown} is not a readable file of at most ${MAX_DOCS_BYTES} bytes.` };
        let text;
        try {
            text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(original);
        } catch {
            return { docsStatus: "missing_or_ambiguous", docsMessage: `${shown} is not valid UTF-8.` };
        }
        const { start, end } = markers(provenance);
        const all = lines(text);
        const starts = all.filter((l) => l.text === start);
        const ends = all.filter((l) => l.text === end);
        if (starts.length !== 1 || ends.length !== 1 || ends[0].start <= starts[0].start || !starts[0].eol) {
            return {
                docsStatus: "missing_or_ambiguous",
                docsMessage: `${shown} needs exactly one line "${start}" followed later by one line "${end}".`,
            };
        }
        const from = starts[0].next;
        const to = ends[0].start;
        const inner = snippet + starts[0].eol; // keep the file's newline convention
        if (text.slice(from, to) === inner) return { docsStatus: "unchanged" };
        const updated = Buffer.from(text.slice(0, from) + inner + text.slice(to), "utf8");

        try {
            await writeAtomic(dirname(realPath), basename(realPath), updated, {
                beforeCommit: () => {
                    onBeforeCommit?.();
                    if (isCancelled()) throw new CodedError("DOCS_CANCELLED", "cancelled");
                    const now = readDocs(root, realPath);
                    if (!now || !now.equals(original)) throw new CodedError("DOCS_CONFLICT", "changed");
                },
                checkDir,
            });
        } catch (err) {
            if (err?.code === "DOCS_CANCELLED") return cancelled;
            if (err?.code === "DOCS_CONFLICT") {
                return { docsStatus: "conflict", docsMessage: `${shown} changed while it was being updated; it was left as it is.` };
            }
            return { docsStatus: "write_failed", docsMessage: `${shown} could not be written; it was left as it is.` };
        }
        return { docsStatus: "updated" };
    });
}
