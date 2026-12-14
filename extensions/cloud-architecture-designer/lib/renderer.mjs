// Renderer: bundled-asset check, cancellable layout jobs and SVG assembly.

import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { resolveIconRef } from "./icons.mjs";
import { findSvgProblems } from "./svg-safety.mjs";
import { WorkerJobs, CodedError } from "./worker-jobs.mjs";
import { EXTENSION_DIR, installCommand, installHint } from "./extension-dir.mjs";

export const DEFAULT_RENDER_TIMEOUT_MS = 15_000;
const WORKER_URL = new URL("./render-worker.mjs", import.meta.url);

/** Bundled runtime packages the extension needs next to it (installed by `npm ci`). */
const BUNDLED_PACKAGES = [
    { name: "@viz-js/viz", key: "vizVersion" },
    { name: "yaml", key: "yamlVersion" },
];

/** The exact versions package.json pins, by package name, or {} if it cannot be read. */
export function pinnedVersions(packageUrl = new URL("../package.json", import.meta.url)) {
    try {
        const deps = JSON.parse(readFileSync(packageUrl, "utf8")).dependencies;
        return deps && typeof deps === "object" ? deps : {};
    } catch {
        return {};
    }
}

/**
 * Confirms the bundled Viz.js renderer and YAML parser are installed next to the extension.
 * Missing packages fail the check; installed versions that differ from the pinned ones pass
 * it with a warning, because diagrams may then differ from images published before.
 */
export function checkRendererAssets({ resolveFrom = import.meta.url, pinned = pinnedVersions(), dir = EXTENSION_DIR } = {}) {
    const require = createRequire(resolveFrom);
    const found = { ok: true };
    const missing = [];
    for (const { name, key } of BUNDLED_PACKAGES) {
        try {
            // Resolve the package entry, then walk up to the package.json that names it.
            let dir = dirname(require.resolve(name));
            let pkg = null;
            for (let i = 0; i < 4 && !pkg; i++, dir = dirname(dir)) {
                try {
                    const candidate = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
                    if (candidate.name === name) pkg = candidate;
                } catch { /* keep walking */ }
            }
            if (!pkg) throw new Error("package.json not found");
            found[key] = pkg.version;
        } catch {
            missing.push(name);
        }
    }
    const hint = installHint(dir);
    if (missing.length) {
        return {
            ok: false,
            code: "RENDERER_ASSETS_MISSING",
            message: `Bundled dependencies were not found: ${missing.join(", ")}.`,
            hint,
            command: installCommand(dir),
            folder: dir,
        };
    }
    const differ = BUNDLED_PACKAGES
        .filter(({ name, key }) => typeof pinned[name] === "string" && pinned[name] !== found[key])
        .map(({ name, key }) => `${name} ${found[key]} (expected ${pinned[name]})`);
    if (differ.length) {
        found.warning = {
            code: "RENDERER_VERSION_DIFFERS",
            message: `Installed versions differ from the pinned ones: ${differ.join(", ")}. Diagrams may differ from images published before.`,
            hint,
            command: installCommand(dir),
            folder: dir,
        };
    }
    return found;
}

/** Graphviz layout jobs on one worker per canvas instance. */
export class RenderJobs extends WorkerJobs {
    graphvizVersion = null;

    constructor({ timeoutMs = DEFAULT_RENDER_TIMEOUT_MS, workerUrl = WORKER_URL } = {}) {
        super({
            workerUrl,
            timeoutMs,
            timeoutCode: "RENDER_LIMIT",
            timeoutMessage: (ms) => `Layout exceeded ${ms} ms and was stopped.`,
            crashCode: "LAYOUT_FAILED",
            label: "render",
        });
    }

    async render(dot, images = []) {
        const { output, graphvizVersion } = await this.run({ dot, images });
        this.graphvizVersion = graphvizVersion;
        return output;
    }
}

/**
 * Turns raw Graphviz SVG into the finished, self-contained file: strips the
 * prolog and comments, replaces image placeholders with bundled artwork
 * symbols, scopes every fragment ID with `idPrefix`, then rejects anything
 * unsafe. Output is deterministic for the same input.
 *
 * @param {string} raw        Graphviz SVG output
 * @param {object} registry   icon registry
 * @param {object} [options]
 * @param {string} [options.idPrefix]  prefix for every id, e.g. "hc-1a2b3c4d-", so two diagrams inlined in one page cannot collide
 * @param {string} [options.title]     accessible title replacing Graphviz's graph name
 */
export function assembleSvg(raw, registry, { idPrefix = "hc-", title } = {}) {
    if (!/^[A-Za-z][A-Za-z0-9-]*$/.test(idPrefix)) throw new CodedError("LAYOUT_FAILED", "Invalid SVG id prefix");
    let svg = raw
        .replace(/<\?xml[^>]*\?>\s*/g, "")
        .replace(/<!DOCTYPE[^>]*>\s*/gi, "")
        .replace(/<!--[\s\S]*?-->\s*/g, "");

    // Graphviz ids (graph0, node1, edge1, clust1) get the prefix.
    svg = svg.replace(/\sid="([^"]*)"/g, (_, id) => ` id="${idPrefix}${id}"`);
    if (title !== undefined) {
        const escaped = String(title).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
        svg = svg.replace(/(<g\b[^>]*class="graph"[^>]*>\s*<title>)[^<]*(<\/title>)/, `$1${escaped}$2`);
        svg = svg.replace(/<svg\b/, `<svg role="img" aria-label="${escaped.replace(/"/g, "&quot;")}"`);
    }

    const used = new Map();
    const symbolIdOf = (icon) => `${idPrefix}${icon.symbolId.replace(/^hc-/, "")}`;
    svg = svg.replace(/<image\b([^>]*)\/>/g, (_, attrs) => {
        const attr = (name) => new RegExp(`\\s${name}="([^"]*)"`).exec(attrs)?.[1];
        const icon = resolveIconRef(registry, attr("xlink:href") ?? attr("href") ?? "") ?? registry.fallback;
        used.set(symbolIdOf(icon), icon);
        const num = (name) => {
            const value = Number.parseFloat(attr(name));
            if (!Number.isFinite(value)) throw new CodedError("LAYOUT_FAILED", `Icon placement has a non-finite ${name}`);
            return value;
        };
        const ref = `#${symbolIdOf(icon)}`;
        return `<use href="${ref}" xlink:href="${ref}" x="${num("x")}" y="${num("y")}" width="${num("width")}" height="${num("height")}"/>`;
    });

    const defs = [...used.entries()]
        .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
        .map(([id, icon]) => `<symbol id="${id}" viewBox="${icon.viewBox}">${icon.inner}</symbol>`)
        .join("\n");
    svg = svg.replace(/<svg\b[^>]*>/, (open) => `${open}\n<defs>\n${defs}\n</defs>`);

    const problems = findSvgProblems(svg);
    if (problems.length) throw new CodedError("LAYOUT_FAILED", `Rendered SVG failed safety checks: ${problems.join(", ")}`);
    return svg.trim() + "\n";
}
