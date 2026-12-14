// Cancellable jobs on one worker thread. Shared by the layout renderer and the
// manifest parser, so blocking WASM layout or YAML parsing never runs on the
// extension's main thread and a runaway job can be stopped by terminating the
// worker.
//
// Worker protocol: the worker receives { id, payload } and replies with
// { id, ok: true, result } or { id, ok: false, error: { code, message, diagnostics? } }.

import { Worker } from "node:worker_threads";
import { installHint } from "./extension-dir.mjs";

/** What to do when a bundled dependency is missing: install it into this extension's own folder. */
export const ASSETS_HINT = installHint();

/** An error with a stable, machine-readable code and an optional safe diagnostic list. */
export class CodedError extends Error {
    constructor(code, message, { hint, diagnostics } = {}) {
        super(message);
        this.code = code;
        if (hint) this.hint = hint;
        if (diagnostics) this.diagnostics = diagnostics;
    }
}

/**
 * One worker per owner, running one job at a time. Jobs wait in a queue in the
 * extension thread and are posted to the worker only when the previous job has
 * settled, so a job's timer measures its own work, not time spent waiting.
 *
 * A timeout or crash fails only the running job: the worker is terminated and
 * the next queued job starts a fresh one. Dispose fails the running job and
 * every queued one.
 *
 * The running job remembers the worker it was posted to. A worker's message,
 * error and exit events settle only a job on that worker, so a retired worker
 * that finishes terminating late can never fail a job on its replacement.
 */
export class WorkerJobs {
    #worker = null;
    #running = null; // { id, worker, resolve, reject, timer }
    #queue = []; // { payload, transferList, resolve, reject }
    #nextId = 1;
    #disposed = false;
    #options;

    /**
     * @param {object} options
     * @param {URL} options.workerUrl
     * @param {number} options.timeoutMs
     * @param {string} options.timeoutCode   code for a job that exceeds timeoutMs
     * @param {(ms: number) => string} options.timeoutMessage
     * @param {string} options.crashCode     code when the worker fails or exits unexpectedly
     * @param {string} options.label         used in safe messages, e.g. "render" or "parse"
     * @param {object} [options.resourceLimits] passed to the Worker constructor
     */
    constructor(options) {
        this.#options = options;
    }

    /** The running job plus the queued ones. */
    get activeJobs() {
        return this.#queue.length + (this.#running ? 1 : 0);
    }

    get workerRunning() {
        return this.#worker !== null;
    }

    run(payload, transferList = []) {
        if (this.#disposed) return Promise.reject(new CodedError("CANCELLED", "The canvas instance was closed."));
        return new Promise((resolve, reject) => {
            this.#queue.push({ payload, transferList, resolve, reject });
            this.#startNext();
        });
    }

    async dispose() {
        this.#disposed = true;
        const cancelled = new CodedError("CANCELLED", "The canvas instance was closed.");
        if (this.#running) this.#settle(this.#running, { error: cancelled });
        for (const job of this.#queue.splice(0)) job.reject(cancelled);
        await this.#stopWorker(this.#worker);
    }

    /** Posts the next queued job, unless one is running. */
    #startNext() {
        if (this.#running || this.#disposed || this.#queue.length === 0) return;
        const { payload, transferList, resolve, reject } = this.#queue.shift();
        let worker;
        try {
            worker = this.#ensureWorker();
        } catch {
            reject(new CodedError(this.#options.crashCode, `The ${this.#options.label} worker could not be started.`));
            this.#startNext();
            return;
        }
        const { timeoutMs, timeoutCode, timeoutMessage } = this.#options;
        const job = { id: this.#nextId++, worker, resolve, reject, timer: null };
        job.timer = setTimeout(() => {
            // This job is stuck: it fails alone. Its worker is retired first (synchronously),
            // so the next job, started by #settle, gets a fresh one.
            this.#stopWorker(worker);
            this.#settle(job, { error: new CodedError(timeoutCode, timeoutMessage(timeoutMs)) });
        }, timeoutMs);
        this.#running = job;
        try {
            worker.postMessage({ id: job.id, payload }, transferList);
        } catch {
            this.#settle(job, { error: new CodedError(this.#options.crashCode, `The ${this.#options.label} job could not be sent to its worker.`) });
        }
    }

    /** Settles the running job, if it is still `job`, then starts the next one. */
    #settle(job, { result, error }) {
        if (this.#running !== job) return;
        this.#running = null;
        clearTimeout(job.timer);
        if (error) job.reject(error);
        else job.resolve(result);
        this.#startNext();
    }

    /** The running job, if it was posted to `worker`. */
    #runningOn(worker) {
        return this.#running?.worker === worker ? this.#running : null;
    }

    #ensureWorker() {
        if (this.#worker) return this.#worker;
        const { workerUrl, crashCode, label, resourceLimits } = this.#options;
        const worker = new Worker(workerUrl, resourceLimits ? { resourceLimits } : undefined);
        worker.on("message", ({ id, ok, result, error }) => {
            const job = this.#runningOn(worker);
            if (!job || job.id !== id) return;
            if (ok) this.#settle(job, { result });
            else this.#settle(job, { error: new CodedError(
                error?.code ?? crashCode,
                error?.message ?? `The ${label} worker reported an unknown failure.`,
                { diagnostics: error?.diagnostics },
            ) });
        });
        worker.on("error", (err) => {
            let failure;
            if (err?.code === "ERR_MODULE_NOT_FOUND") {
                failure = new CodedError("RENDERER_ASSETS_MISSING", `A bundled dependency of the ${label} worker could not be loaded.`, { hint: ASSETS_HINT });
            } else if (err?.code === "ERR_WORKER_OUT_OF_MEMORY") {
                failure = new CodedError("LIMIT_EXCEEDED", `The ${label} job ran out of its memory allowance and was stopped.`);
            } else {
                failure = new CodedError(crashCode, `The ${label} worker stopped unexpectedly.`);
            }
            // Cleared first, so the next job starts a fresh worker.
            if (this.#worker === worker) this.#worker = null;
            const job = this.#runningOn(worker);
            if (job) this.#settle(job, { error: failure });
        });
        worker.on("exit", () => {
            if (this.#worker === worker) this.#worker = null;
            const job = this.#runningOn(worker);
            if (job) this.#settle(job, { error: new CodedError(crashCode, `The ${label} worker exited.`) });
        });
        this.#worker = worker;
        return worker;
    }

    /** Terminates `worker`; the next job starts a fresh one if it was the current worker. */
    async #stopWorker(worker) {
        if (!worker) return;
        if (this.#worker === worker) this.#worker = null;
        await worker.terminate();
    }
}
