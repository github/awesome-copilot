import {
  CanvasError,
  createCanvas,
  joinSession,
} from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };
import { resolveAccounts, invalidateAccounts } from "./accounts.mjs";
import {
  clearArtifactCache,
  deleteCachedArtifact,
  getCacheSummary,
  jobRegistry,
  startArtifactJob,
} from "./cache.mjs";
import {
  broadcastCache,
  closeAllPreviews,
  getBrowserState,
  getControlledBrowser,
  navigateInstance,
  restartInstance,
  sendBrowserCommand,
  startInstance,
  stopInstance,
} from "./server.mjs";
import { stopStaticPreviewsForArtifact } from "./preview.mjs";
import { LimitError, limitPolicy } from "./limits.mjs";
import { join } from "node:path";
import { CaptureError, captureScreenshot, setScreenshotRoot } from "./capture.mjs";
import { TargetError, describeShare, encodeView, parseTarget, routeFor } from "./targets.mjs";
import { loadPrefs, normalizeRepository, savePrefs } from "./state.mjs";

function positiveInteger(value, label) {
  const number = Number.parseInt(value, 10);
  if (!Number.isSafeInteger(number) || number <= 0) {
    throw new CanvasError("invalid_input", `${label} must be a positive integer.`);
  }
  return number;
}

function wrap(fn) {
  return async (ctx) => {
    try {
      return await fn(ctx);
    } catch (error) {
      if (error instanceof CanvasError) throw error;
      if (error instanceof TargetError || error instanceof CaptureError || error instanceof LimitError) {
        throw new CanvasError(error.code ?? "invalid_input", error.message);
      }
      throw error;
    }
  };
}

async function resolveToken(repository) {
  const prefs = await loadPrefs();
  const auth = await resolveAccounts({ preferredId: prefs.account, repository });
  if (!auth.activeToken) {
    throw new CanvasError("github_auth_required", auth.diagnostic);
  }
  return { token: auth.activeToken, account: auth.active?.id ?? null };
}

async function startJob(ctx, repository, artifactId) {
  const { token, account } = await resolveToken(repository);
  const job = await startArtifactJob(token, repository, artifactId, { account });
  navigateInstance(ctx.instanceId, `#/artifact/${encodeURIComponent(repository)}/0/${artifactId}`);
  return job;
}

// Waits briefly so quick jobs return a result, but never cancels the job.
async function settleWithin(job, ms) {
  let timer;
  const outcome = await Promise.race([
    job.promise.then(() => "done", () => "failed"),
    new Promise((resolve) => {
      timer = setTimeout(() => resolve("running"), ms);
    }),
  ]);
  clearTimeout(timer);
  return outcome;
}

const VIEW_PROPERTIES = {
  preset: { type: "string", enum: ["native", "mobile", "tablet", "desktop", "custom"] },
  zoom: { type: "number", minimum: 0.25, maximum: 3 },
  width: { type: "integer", minimum: 200, maximum: 4000, description: "Custom viewport width in CSS pixels." },
  height: { type: "integer", minimum: 200, maximum: 4000, description: "Custom viewport height in CSS pixels." },
  orientation: { type: "string", enum: ["portrait", "landscape"] },
};

const RUN_FILTER_PROPERTIES = {
  event: { type: "string", description: "Workflow run event filter, e.g. schedule, workflow_dispatch, push or release." },
  status: { type: "string", description: "Run status or conclusion filter, e.g. success, failure or in_progress." },
  branch: { type: "string", description: "Branch name filter." },
  workflow: { type: "string", description: "Workflow file name (e.g. ci.yml) or numeric workflow id." },
  excludePullRequests: { type: "boolean", description: "Hide runs triggered by pull requests. Defaults to true in the canvas; pass false to include them." },
  hasArtifacts: { type: "boolean", description: "Show only runs that produced artifacts. Defaults to true in the canvas; pass false to include runs without artifacts." },
};

function viewFragment(url, input = {}) {
  let { width, height } = input;
  if (width && height && ((input.orientation === "landscape" && height > width) || (input.orientation === "portrait" && width > height))) {
    [width, height] = [height, width];
  }
  return encodeView({ url, preset: input.preset ?? (width || height ? "custom" : undefined), width, height, zoom: input.zoom });
}

const [canvasDeclaration] = manifest.canvases;

const actionHandlers = {
  open_pull_request: wrap((ctx) => {
    const repository = normalizeRepository(ctx.input?.repository);
    const pullNumber = positiveInteger(ctx.input?.pullNumber, "pullNumber");
    const route = `#/pull/${encodeURIComponent(repository)}/${pullNumber}`;
    return {
      navigated: navigateInstance(ctx.instanceId, route),
      repository,
      pullNumber,
    };
  }),
  open_runs: wrap((ctx) => {
    const repository = normalizeRepository(ctx.input?.repository);
    const target = {
      kind: "runs",
      repository,
      ...Object.fromEntries(
        Object.entries(ctx.input ?? {}).filter(([key, value]) => key in RUN_FILTER_PROPERTIES && value !== undefined && value !== null && value !== ""),
      ),
    };
    const route = routeFor(target);
    return { navigated: navigateInstance(ctx.instanceId, route), repository, route };
  }),
  open_run: wrap((ctx) => {
    const repository = normalizeRepository(ctx.input?.repository);
    const runId = positiveInteger(ctx.input?.runId, "runId");
    const route = routeFor({ kind: "run", repository, runId });
    return { navigated: navigateInstance(ctx.instanceId, route), repository, runId, route };
  }),
  open_target: wrap(async (ctx) => {
    const prefs = await loadPrefs();
    const target = parseTarget(ctx.input?.input, {
      defaultRepository: ctx.input?.repository ?? prefs.repository,
    });
    if (target.kind === "command") {
      const controlled = getControlledBrowser(ctx.instanceId);
      if (controlled?.active && ["back", "forward", "refresh"].includes(target.command)) {
        return { target, controlled: await controlled.history(target.command) };
      }
      throw new CanvasError("invalid_input", `"${target.command}" needs an open browser view; use open_target with a URL first, or the controlled_* actions.`);
    }
    const view = { ...target.view, ...Object.fromEntries(Object.entries(ctx.input ?? {}).filter(([k, v]) => v !== undefined && k in VIEW_PROPERTIES)) };
    const route =
      target.kind === "url"
        ? `#/browser?v=${viewFragment(target.url, view)}`
        : routeFor(target);
    return { navigated: navigateInstance(ctx.instanceId, route), target, route };
  }),
  inspect_artifact: wrap(async (ctx) => {
    const repository = normalizeRepository(ctx.input?.repository);
    const artifactId = positiveInteger(ctx.input?.artifactId, "artifactId");
    const job = await startJob(ctx, repository, artifactId);
    const outcome = await settleWithin(job, (ctx.input?.waitSeconds ?? 20) * 1000);
    await broadcastCache();
    const snapshot = jobRegistry.snapshot(job);
    if (outcome !== "done") return { status: outcome, job: snapshot };
    const metadata = await job.promise;
    const entries = metadata.analysis.entries ?? [];
    return {
      status: "done",
      job: snapshot,
      artifact: metadata.artifact,
      analysis: {
        ...metadata.analysis,
        entries: entries.slice(0, 200),
        entriesTruncated: entries.length > 200,
      },
    };
  }),
  job_status: async () => ({ jobs: jobRegistry.list(), limits: limitPolicy.snapshot() }),
  retry_job: wrap(async (ctx) => {
    const repository = normalizeRepository(ctx.input?.repository);
    const job = await startJob(ctx, repository, positiveInteger(ctx.input?.artifactId, "artifactId"));
    return { job: jobRegistry.snapshot(job) };
  }),
  cancel_job: wrap((ctx) => {
    const job = jobRegistry.get(String(ctx.input?.jobId ?? ""));
    if (!job) throw new CanvasError("job_not_found", "Job was not found.");
    jobRegistry.cancel(job.id);
    return { job: jobRegistry.snapshot(job) };
  }),
  set_limit: wrap((ctx) => {
    const result = limitPolicy.submit(ctx.input?.kind, ctx.input?.value);
    return { ...result, limits: limitPolicy.snapshot() };
  }),
  restart_canvas: wrap(async (ctx) => {
    const active = jobRegistry.activeJobs().length;
    const result = await restartInstance(ctx.instanceId, (message) =>
      session.log(message, { level: "info", ephemeral: true }).catch(() => {}),
    );
    if (!result) throw new CanvasError("not_open", "The canvas is not open.");
    return { restarted: true, samePort: result.samePort, jobsPreserved: active, url: result.entry.url };
  }),
  navigate_browser: wrap((ctx) => {
    const target = parseTarget(ctx.input?.url);
    if (target.kind !== "url") throw new CanvasError("invalid_input", "Provide an http(s) URL.");
    const route = `#/browser?v=${viewFragment(target.url, ctx.input)}`;
    return { navigated: navigateInstance(ctx.instanceId, route), url: target.url };
  }),
  browser_back: wrap((ctx) => ({ sent: sendBrowserCommand(ctx.instanceId, { command: "back" }) })),
  browser_forward: wrap((ctx) => ({ sent: sendBrowserCommand(ctx.instanceId, { command: "forward" }) })),
  browser_refresh: wrap((ctx) => ({ sent: sendBrowserCommand(ctx.instanceId, { command: "refresh" }) })),
  set_viewport: wrap((ctx) => ({
    sent: sendBrowserCommand(ctx.instanceId, { command: "viewport", ...ctx.input }),
  })),
  set_zoom: wrap((ctx) => ({
    sent: sendBrowserCommand(ctx.instanceId, { command: "zoom", ...ctx.input }),
  })),
  screenshot: wrap(async (ctx) => {
    if (ctx.input?.mode === "controlled") {
      return getControlledBrowser(ctx.instanceId).screenshot({ fullPage: ctx.input?.fullPage === true });
    }
    const state = getBrowserState(ctx.instanceId);
    const url = ctx.input?.url ?? state?.url;
    if (!url) throw new CanvasError("invalid_input", "No URL is open; pass url.");
    return captureScreenshot({
      url,
      fullPage: ctx.input?.fullPage === true,
      preset: ctx.input?.preset ?? state?.preset ?? undefined,
      width: ctx.input?.width,
      height: ctx.input?.height,
      orientation: ctx.input?.orientation,
    });
  }),
  controlled_navigate: wrap(async (ctx) => {
    const { url, preset, width, height, orientation } = ctx.input ?? {};
    return { controlled: await getControlledBrowser(ctx.instanceId).navigate(url, { preset, width, height, orientation }) };
  }),
  controlled_back: wrap(async (ctx) => ({ controlled: await getControlledBrowser(ctx.instanceId).history("back") })),
  controlled_forward: wrap(async (ctx) => ({ controlled: await getControlledBrowser(ctx.instanceId).history("forward") })),
  controlled_refresh: wrap(async (ctx) => ({ controlled: await getControlledBrowser(ctx.instanceId).history("refresh") })),
  controlled_close: wrap(async (ctx) => {
    await getControlledBrowser(ctx.instanceId)?.close();
    return { closed: true };
  }),
  share: wrap((ctx) => {
    const target = parseTarget(ctx.input?.input, { defaultRepository: ctx.input?.repository });
    if (target.kind === "command") throw new CanvasError("invalid_input", "Commands cannot be shared; share a URL or artifact target.");
    const picked = Object.fromEntries(Object.entries(ctx.input ?? {}).filter(([k, v]) => v !== undefined && k in VIEW_PROPERTIES));
    const view = { ...target.view, ...picked };
    return { share: describeShare(target, Object.keys(view).length ? view : null) };
  }),
  docs: wrap((ctx) => ({ navigated: navigateInstance(ctx.instanceId, "#/docs") })),
  cache_status: async () => getCacheSummary(),
  clear_cache: async (ctx) => {
    try {
      if (ctx.input?.artifactId != null) {
        const id = positiveInteger(ctx.input.artifactId, "artifactId");
        await stopStaticPreviewsForArtifact(id);
        const result = await deleteCachedArtifact(id);
        navigateInstance(ctx.instanceId, "#/cache");
        await broadcastCache({ refresh: true });
        return result;
      }
      await closeAllPreviews();
      const result = await clearArtifactCache();
      navigateInstance(ctx.instanceId, "#/cache");
      await broadcastCache({ refresh: true });
      return result;
    } catch (error) {
      if (error?.code === "jobs_active") {
        throw new CanvasError("jobs_active", error.message);
      }
      throw error;
    }
  },
  accounts: async () => {
    const prefs = await loadPrefs();
    const auth = await resolveAccounts({
      preferredId: prefs.account,
      repository: prefs.repository,
      force: true,
    });
    return { active: auth.active, accounts: auth.accounts, diagnostic: auth.diagnostic };
  },
  set_account: async (ctx) => {
    if (typeof ctx.input?.id !== "string" || !ctx.input.id) {
      throw new CanvasError("invalid_account", "Account id is required.");
    }
    const prefs = await loadPrefs();
    invalidateAccounts();
    const auth = await resolveAccounts({
      preferredId: ctx.input.id,
      repository: prefs.repository,
      force: true,
    });
    if (!auth.active || auth.active.id !== ctx.input.id) {
      throw new CanvasError(
        "invalid_account",
        `Account "${ctx.input.id}" was not found or is unavailable.`,
      );
    }
    prefs.account = ctx.input.id;
    await savePrefs(prefs);
    return { active: auth.active, accounts: auth.accounts };
  },
};

const session = await joinSession({
  canvases: [
    createCanvas({
      ...canvasDeclaration,
      actions: canvasDeclaration.actions.map((action) => ({
        ...action,
        handler: actionHandlers[action.name],
      })),
      open: async (ctx) => {
        if (session.workspacePath) setScreenshotRoot(join(session.workspacePath, "files", "artifact-explorer-screenshots"));
        const entry = await startInstance(
          ctx.instanceId,
          ctx.input,
          (message) => session.log(message, { level: "info", ephemeral: true }).catch(() => {}),
        );
        return {
          title: "Artifact Explorer",
          status: "GitHub workflow artifacts",
          url: entry.url,
        };
      },
      onClose: async (ctx) => {
        await stopInstance(ctx.instanceId);
      },
    }),
  ],
});
