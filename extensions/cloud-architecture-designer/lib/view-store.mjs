// The saved view file on disk: where it goes, reading it, the overwrite guard, and the write.
//
// Only file operations live here. When to load, save or publish, the pair lock around a
// publish or save, the instance's view-file state and the test hooks stay in instance.mjs,
// which passes what a write needs to check as callbacks (see writeViewFile).
// This module never imports instance.mjs.

import { lstatSync, realpathSync } from "node:fs";
import { join } from "node:path";
import { CodedError } from "./worker-jobs.mjs";
import { DIAGRAMS_DIR, prepareDiagramDir, writeAtomic } from "./publish.mjs";
import { isInside, readWorkspaceFile, realWorkspaceRoot } from "./paths.mjs";
import {
    MAX_VIEW_FILE_BYTES, assertReplaceable, parseViewFile, serializeViewFile, viewFileConflict, viewFileEvidence, viewFileSegments,
} from "./view-file.mjs";

/**
 * Reads the saved view of a release and profile, or returns null when there is none.
 * Only reads: the file is never created, changed or removed here.
 * @throws {CodedError} PATH_OUTSIDE_WORKSPACE, FILE_READ_FAILED, LIMIT_EXCEEDED or a VIEW_FILE_ code
 */
export function readViewFile(workspaceRoot, p, extensionVersion) {
    const root = realWorkspaceRoot(workspaceRoot);
    const segments = viewFileSegments(p);
    const shown = segments.join("/");
    let realDir;
    try {
        realDir = realpathSync.native(join(root, ...DIAGRAMS_DIR));
    } catch (err) {
        if (err?.code === "ENOENT" || err?.code === "ENOTDIR") return null; // no docs/diagrams: nothing saved yet
        throw new CodedError("FILE_READ_FAILED", `The folder ${DIAGRAMS_DIR.join("/")} could not be read, so ${shown} was not loaded.`);
    }
    if (!isInside(root, realDir)) {
        throw new CodedError("PATH_OUTSIDE_WORKSPACE", `${DIAGRAMS_DIR.join("/")} resolves outside the workspace, so ${shown} was not read.`);
    }
    const file = join(realDir, segments.at(-1));
    let entry;
    try {
        entry = lstatSync(file, { throwIfNoEntry: false });
    } catch {
        throw new CodedError("FILE_READ_FAILED", `${shown} could not be read.`);
    }
    if (!entry) return null;
    let buffer;
    try {
        ({ buffer } = readWorkspaceFile(root, file, { maxBytes: MAX_VIEW_FILE_BYTES, field: "The view file" }));
    } catch (err) {
        if (err?.code === "LIMIT_EXCEEDED") {
            throw new CodedError("LIMIT_EXCEEDED", `${shown} is larger than the ${MAX_VIEW_FILE_BYTES}-byte limit for a view file.`);
        }
        throw err;
    }
    return parseViewFile(buffer, { path: shown, extensionVersion, owner: { release: p.release, profile: p.profile } });
}

/** Whether a saved view file exists for a release and profile. Never reads or creates anything. */
export function viewFileExists(workspaceRoot, p) {
    try {
        const root = realWorkspaceRoot(workspaceRoot);
        return Boolean(lstatSync(join(root, ...DIAGRAMS_DIR, viewFileSegments(p).at(-1)), { throwIfNoEntry: false })?.isFile());
    } catch {
        return false;
    }
}

/** Where the view file of a release and profile goes; creates docs/diagrams/ if needed. */
export function viewFileTarget(workspaceRoot, p) {
    const segments = viewFileSegments(p);
    const { realDir, checkDir } = prepareDiagramDir(workspaceRoot, segments);
    const name = segments.at(-1);
    return { path: segments.join("/"), realDir, checkDir, name, key: join(realDir, name) };
}

/**
 * What is at the view path now, for the overwrite guard. Folders and other
 * entries that are not regular files are never opened; they are handled by
 * the write as before (a folder fails it, anything else is replaced by the rename).
 * @returns {{ kind: "none" } | { kind: "other" } | { kind: "file", bytes: Buffer }}
 * @throws {CodedError} FILE_READ_FAILED or LIMIT_EXCEEDED for a regular file that cannot be read whole
 */
function existingViewFile(workspaceRoot, target) {
    const final = join(target.realDir, target.name);
    const stat = lstatSync(final, { throwIfNoEntry: false });
    if (!stat) return { kind: "none" };
    if (!stat.isFile()) return { kind: "other" };
    try {
        const { buffer } = readWorkspaceFile(realWorkspaceRoot(workspaceRoot), final, { maxBytes: MAX_VIEW_FILE_BYTES, field: "The view file" });
        return { kind: "file", bytes: buffer };
    } catch (err) {
        if (err?.code === "LIMIT_EXCEEDED") {
            throw new CodedError("LIMIT_EXCEEDED", `${target.path} is larger than the ${MAX_VIEW_FILE_BYTES}-byte limit for a view file. It was left as it is.`, {
                hint: "Move or shorten the file yourself, then save again.",
            });
        }
        throw new CodedError("FILE_READ_FAILED", `${target.path} could not be read. It was left as it is.`, {
            hint: "Fix the file's permissions, or move it yourself, then save again.",
        });
    }
}

/**
 * The overwrite guard: refuses when the existing view file cannot be read, is
 * too large, declares another format version or belongs to another release and
 * profile. Returns what it found, for the recheck before the rename.
 */
export function guardViewFile(workspaceRoot, target, p, extensionVersion) {
    const existing = existingViewFile(workspaceRoot, target);
    if (existing.kind === "file") {
        assertReplaceable(existing.bytes, { path: target.path, owner: { release: p.release, profile: p.profile }, extensionVersion });
    }
    return existing;
}

/**
 * Refuses when a file exists at `imageFile` that this pair's view file does not vouch
 * for: an image other than the pair's default image `ownImagePath`, or the default image
 * when the view file (what guardViewFile returned) does not name a release and profile.
 * guardViewFile already refused a view file naming another pair.
 * @throws {CodedError} VIEW_FILE_OWNER_MISMATCH
 */
export function assertImageOwned(existing, imageFile, imagePath, ownImagePath) {
    const stat = lstatSync(imageFile, { throwIfNoEntry: false });
    if (!stat || stat.isDirectory()) return; // nothing to replace; a folder still fails the write as before
    if (imagePath !== ownImagePath) {
        throw new CodedError("VIEW_FILE_OWNER_MISMATCH",
            `${imagePath} already exists and may belong to another diagram: this diagram's view file vouches only for ${ownImagePath}. It was left as it is.`, {
                hint: "Ask the user whether to replace it. Only if they agree, publish again with overwrite: true; otherwise publish to a file name that does not exist yet.",
            });
    }
    if (existing.kind === "file" && viewFileEvidence(existing.bytes).diagram) return;
    throw new CodedError("VIEW_FILE_OWNER_MISMATCH",
        `${imagePath} already exists and no view file names its release and profile, so it may belong to another diagram. It was left as it is.`, {
            hint: "Ask the user whether the image belongs to this diagram. Only if they agree, call publish_diagram with overwrite: true to replace it.",
        });
}

/**
 * Writes the view file for `view`, for publish_diagram and save_view. The
 * caller holds the pair lock. The overwrite guard runs first; right before the
 * rename the file is read again, and if it changed in between nothing is written.
 *
 * The three functions are called in this fixed order:
 *   1. await beforeWrite()  before anything is read or built
 *   2. generator()          the running versions, read after step 1
 *   3. (the bytes are built and the guard runs; identical bytes return "unchanged")
 *   4. beforeCommit()       synchronous, right before the rename, then the file is read again
 * @returns {Promise<"written"|"unchanged">}
 */
export async function writeViewFile(target, { workspaceRoot, provenance: p, view, generator, extensionVersion, beforeWrite, beforeCommit }) {
    await beforeWrite();
    const bytes = serializeViewFile({ release: p.release, profile: p.profile, view, generator: generator() });
    const existing = guardViewFile(workspaceRoot, target, p, extensionVersion);
    if (existing.kind === "file" && existing.bytes.equals(bytes)) return "unchanged";
    await writeAtomic(target.realDir, target.name, bytes, {
        beforeCommit: () => {
            beforeCommit();
            let now;
            try {
                now = existingViewFile(workspaceRoot, target);
            } catch {
                throw viewFileConflict(target.path); // it became unreadable since the guard read it
            }
            const same = now.kind === existing.kind && (now.kind !== "file" || now.bytes.equals(existing.bytes));
            if (!same) throw viewFileConflict(target.path);
        },
        checkDir: target.checkDir,
    });
    return "written";
}
