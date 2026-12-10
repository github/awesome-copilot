// Canvas definition, kept free of SDK imports so tests can drive it directly.
//
// Every action is bound to the instance named by the host context
// (ctx.instanceId); inputs never name an instance. Handlers call
// CanvasInstance.handleAction, the same entry point the panel uses.

import { readFileSync } from "node:fs";
import { CanvasInstance } from "./instance.mjs";
import { panelAssetProvider } from "./panel-assets.mjs";
import { checkRendererAssets, DEFAULT_RENDER_TIMEOUT_MS } from "./renderer.mjs";
import { loadIconRegistry } from "./icons.mjs";
import { DEFAULT_LIMITS } from "./ingest.mjs";
import { DEFAULT_SEND_TIMEOUT_MS, DirectSender } from "./session-adapter.mjs";
import { AGENT_INSTRUCTIONS_PATH } from "./extension-dir.mjs";
// The canvas, its actions, their descriptions and inputs: declared once in extension.json, which
// Copilot reads without starting the extension. Only the handlers are attached here.
import manifest from "../extension.json" with { type: "json" };

const [DECLARATION] = manifest.canvases;
export const CANVAS_ID = DECLARATION.id;

/** The release version from the extension's package.json, or null if it cannot be read. */
export function readExtensionVersion(packageUrl = new URL("../package.json", import.meta.url)) {
    try {
        const { version } = JSON.parse(readFileSync(packageUrl, "utf8"));
        return typeof version === "string" ? version : null;
    } catch {
        return null;
    }
}

export function createCanvasOptions({
    rendererCheck = checkRendererAssets(),
    timeoutMs = DEFAULT_RENDER_TIMEOUT_MS,
    limits = DEFAULT_LIMITS,
    now,
    version = readExtensionVersion(),
    panelAssets = panelAssetProvider(),
    // The Copilot session for direct send. Only extension.mjs (attachSession) and tests pass one.
    session = null,
    sendClock = Date.now,
    sendTimeoutMs = DEFAULT_SEND_TIMEOUT_MS,
} = {}) {
    const registry = loadIconRegistry();
    // One sender for every panel of this extension process, so the send limit is shared.
    const sender = new DirectSender({ clock: sendClock, timeoutMs: sendTimeoutMs });
    if (session) sender.attach(session);
    const instances = new Map(); // instanceId -> Promise<CanvasInstance>

    const getInstance = (ctx) => instances.get(ctx.instanceId) ?? null;

    const handler = (name) => async (ctx) => {
        const pending = getInstance(ctx);
        if (!pending) {
            return {
                ok: false, state: "idle", renderId: null, revision: 0, code: "NO_INSTANCE",
                message: "The Cloud Architecture Designer canvas is not open.", hint: "Open the Cloud Architecture Designer canvas, then retry.",
                diagnostics: [], diagnosticCount: 0, diagnosticsTruncated: false, workflowPath: AGENT_INSTRUCTIONS_PATH,
            };
        }
        const instance = await pending;
        return instance.handleAction(name, ctx.input);
    };

    const options = {
        ...DECLARATION,
        // Every agent action runs through the instance's action table (actions.mjs).
        actions: DECLARATION.actions.map((action) => ({ ...action, handler: handler(action.name) })),
        open: async (ctx) => {
            let pending = getInstance(ctx);
            if (!pending) {
                // Store the promise first so a second open of the same instance reuses it.
                pending = new CanvasInstance({
                    instanceId: ctx.instanceId,
                    registry,
                    rendererCheck,
                    timeoutMs,
                    limits,
                    now,
                    version,
                    panelAssets,
                    sender,
                    // One workspace root per instance: the session's working directory. The host does not
                    // list workspace folders, so a multi-root workspace uses the folder the session started in.
                    workspaceRoot: ctx.session?.workingDirectory ?? null,
                }).start();
                instances.set(ctx.instanceId, pending);
                pending.catch(() => instances.delete(ctx.instanceId));
            }
            const instance = await pending;
            return {
                title: "Cloud Architecture Designer",
                url: instance.url,
                status: !rendererCheck.ok ? "Renderer assets missing"
                    : instance.status === "ready" ? `Revision ${instance.revision}` : "Waiting for a render",
            };
        },
        onClose: async (ctx) => {
            const pending = getInstance(ctx);
            if (!pending) return;
            instances.delete(ctx.instanceId);
            const instance = await pending.catch(() => null);
            await instance?.dispose();
        },
    };

    async function closeAll() {
        const all = [...instances.values()];
        instances.clear();
        await Promise.all(all.map((p) => p.then((i) => i.dispose()).catch(() => {})));
    }

    /** Connects the joined Copilot session for direct send. Returns whether sending is available. */
    const attachSession = (joined) => sender.attach(joined);

    return { options, closeAll, instances, attachSession };
}
