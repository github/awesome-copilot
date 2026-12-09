// Report files: complete sanitized details that do not fit an action response.
//
// Each instance writes into its own fresh directory,
//   <workspace>/.cache/cloud-architecture-designer/reports/<random>/
// so the agent can read the files with its normal file tools. Files hold only
// data that is already sanitized (diagnostics, inspection details), are written
// through a temporary file and an atomic rename, and are deleted, with the
// directory, when the instance closes.
//
// The directory is created one folder at a time, each checked after resolving
// links: if any part of the path is a link that leads outside the workspace,
// nothing is created there and nothing is written. Every later write and the
// final delete check again that the path still leads to that same folder.

import { execFile } from "node:child_process";
import { randomBytes } from "node:crypto";
import { chmodSync, mkdirSync, realpathSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve as resolvePath } from "node:path";
import { CodedError } from "./worker-jobs.mjs";
import { displayPath, ensureDirInside, folderGuard, isInside, realWorkspaceRoot } from "./paths.mjs";
import { EXTENSION_DIR } from "./extension-dir.mjs";

/** The canvas's folder in the workspace: Copilot's render directories and the reports live here. */
export const CACHE_DIR = [".cache", "cloud-architecture-designer"];
export const REPORTS_SUBDIR = [...CACHE_DIR, "reports"];
export const CACHE_GITIGNORE = "# Written by the Cloud Architecture Designer canvas. Rendered manifests here can hold secret values,\n"
    + "# so Git ignores everything in this folder, whatever the repository's own .gitignore says.\n*\n";

/**
 * Makes Git ignore the canvas's folder, as pytest does for its cache: writes
 * .cache/cloud-architecture-designer/.gitignore containing `*`, unless anything
 * already exists at that name (it is never replaced). On macOS and Linux the folder
 * is also made private (0700), so other accounts cannot open the renders in it.
 * Best effort: never throws; cacheIgnoredByGit tells whether it worked.
 * @returns {"written"|"exists"|"skipped"}
 */
export function ensureCacheIgnored(workspaceRoot) {
    if (!workspaceRoot) return "skipped";
    try {
        const root = realWorkspaceRoot(workspaceRoot);
        const refuse = () => new CodedError("WRITE_FAILED", "The canvas folder could not be prepared.");
        const dir = ensureDirInside(root, CACHE_DIR, { outside: refuse, failed: refuse });
        // A link there would lead the permissions and the `*` rule to another folder of the project.
        if (dir !== join(root, ...CACHE_DIR)) return "skipped";
        if (process.platform !== "win32") {
            try {
                chmodSync(dir, 0o700);
            } catch {
                // A folder of another owner keeps its permissions.
            }
        }
        // wx: fails on any existing entry, including a link, so nothing is ever overwritten or followed.
        writeFileSync(join(dir, ".gitignore"), CACHE_GITIGNORE, { flag: "wx" });
        return "written";
    } catch (err) {
        return err?.code === "EEXIST" ? "exists" : "skipped";
    }
}

/**
 * Asks Git whether a render in the canvas's folder would be ignored. Resolves false only when
 * Git answers "not ignored"; true when it is ignored, and also when there is no Git or no
 * repository (nothing can then be committed by accident) or Git fails.
 */
export function cacheIgnoredByGit(workspaceRoot, { timeoutMs = 5000 } = {}) {
    if (!workspaceRoot) return Promise.resolve(true);
    return new Promise((resolve) => {
        // Started from the extension's folder: Windows may run a git.exe found in the working folder.
        execFile("git", ["-C", resolvePath(workspaceRoot), "check-ignore", "-q", "--", [...CACHE_DIR, "render", "manifests.yaml"].join("/")], {
            cwd: EXTENSION_DIR, timeout: timeoutMs, windowsHide: true, maxBuffer: 4096,
            env: { ...process.env, GIT_TERMINAL_PROMPT: "0", GIT_OPTIONAL_LOCKS: "0" },
        }, (err) => resolve(err?.code !== 1));
    });
}
/** Upper bound for one report file. Graph limits keep real reports far below it. */
export const MAX_REPORT_BYTES = 8 * 1024 * 1024;
const REPORT_NAME = /^[a-z0-9][a-z0-9-]{0,120}\.json$/;

export class ReportStore {
    #workspaceRoot;
    #dir = null; // canonical absolute path once created
    #checkDir = null; // throws unless #dir is still the folder created (checked on every use)
    #root = null;
    #written = new Map(); // name -> workspace-relative path
    #disposed = false;

    constructor(workspaceRoot) {
        this.#workspaceRoot = workspaceRoot;
    }

    #ensureDir() {
        if (this.#dir) return this.#dir;
        const root = realWorkspaceRoot(this.#workspaceRoot);
        const parent = ensureDirInside(root, REPORTS_SUBDIR, {
            outside: () => new CodedError("WRITE_FAILED", "The report directory resolves outside the workspace; no report was written."),
            failed: () => new CodedError("WRITE_FAILED", "A report file could not be written to the workspace cache."),
        });
        // A fresh, unpredictable name: mkdir fails rather than reuse anything that already exists.
        const dir = join(parent, randomBytes(6).toString("hex"));
        mkdirSync(dir);
        const real = realpathSync.native(dir);
        if (!isInside(root, real)) {
            rmSync(dir, { recursive: true, force: true });
            throw new CodedError("WRITE_FAILED", "The report directory resolves outside the workspace; no report was written.");
        }
        const checkDir = folderGuard(root, real, () => new CodedError("WRITE_FAILED",
            "The report directory was replaced since the canvas created it; no report was written."));
        this.#root = root;
        this.#dir = real;
        this.#checkDir = checkDir;
        return real;
    }

    /**
     * Writes `data` as JSON under `name` and returns its workspace-relative path.
     * A name is written once per instance; later calls return the same path.
     * @throws {CodedError} WRITE_FAILED
     */
    write(name, data) {
        if (this.#disposed) throw new CodedError("CANCELLED", "The canvas instance was closed.");
        if (!REPORT_NAME.test(name)) throw new CodedError("WRITE_FAILED", "Invalid report name.");
        const existing = this.#written.get(name);
        if (existing) return existing;
        const body = JSON.stringify(data, null, 1) + "\n";
        if (Buffer.byteLength(body) > MAX_REPORT_BYTES) {
            throw new CodedError("WRITE_FAILED", `The report would exceed ${MAX_REPORT_BYTES} bytes; it was not written.`);
        }
        try {
            const dir = this.#ensureDir();
            this.#checkDir();
            const temp = join(dir, `.${randomBytes(6).toString("hex")}.tmp`);
            writeFileSync(temp, body, { flag: "wx" });
            try {
                this.#checkDir();
            } catch (err) {
                rmSync(temp, { force: true });
                throw err;
            }
            renameSync(temp, join(dir, name));
        } catch (err) {
            if (err instanceof CodedError) throw err;
            throw new CodedError("WRITE_FAILED", "A report file could not be written to the workspace cache.");
        }
        const shown = displayPath(this.#root, join(this.#dir, name));
        this.#written.set(name, shown);
        return shown;
    }

    /** Deletes this instance's report directory. */
    dispose() {
        this.#disposed = true;
        if (!this.#dir) return;
        try {
            // Never delete through a folder that was replaced by a link: that could reach outside the workspace.
            this.#checkDir();
            rmSync(this.#dir, { recursive: true, force: true });
        } catch {
            // Best effort: a file held open by another process stays until the next cleanup.
        }
        this.#dir = null;
        this.#checkDir = null;
        this.#written.clear();
    }
}
