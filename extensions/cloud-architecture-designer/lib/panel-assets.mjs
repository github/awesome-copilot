// Panel assets: the static files the loopback server serves beside state.json.
//
// Nothing is read at import. A provider loads the files on its first use (when
// a canvas instance starts) and caches them, so importing the canvas
// definition never touches the filesystem, and a missing or unreadable file
// becomes one actionable startup error instead of an import failure.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { CodedError } from "./worker-jobs.mjs";
import { EXTENSION_DIR } from "./extension-dir.mjs";

const PANEL_DIR = fileURLToPath(new URL("../panel/", import.meta.url));

export const PANEL_FILES = Object.freeze({
    "index.html": "text/html; charset=utf-8",
    "panel.css": "text/css; charset=utf-8",
    "panel.js": "text/javascript; charset=utf-8",
});

/**
 * Reads every panel file.
 * @param {string} [dir] the panel folder
 * @returns {Map<string, { type: string, body: Buffer }>}
 * @throws {CodedError} PANEL_ASSETS_MISSING naming each file that could not be read
 */
export function loadPanelAssets(dir = PANEL_DIR) {
    const assets = new Map();
    const missing = [];
    for (const [name, type] of Object.entries(PANEL_FILES)) {
        try {
            assets.set(name, { type, body: readFileSync(join(dir, name)) });
        } catch {
            missing.push(`panel/${name}`);
        }
    }
    if (missing.length) {
        throw new CodedError("PANEL_ASSETS_MISSING",
            `The Cloud Architecture Designer canvas cannot open: ${missing.join(", ")} could not be read. `
            + `Reinstall the extension so that panel/ sits next to lib/ in ${EXTENSION_DIR}, then reload extensions.`);
    }
    return assets;
}

/**
 * A shared, lazily loaded set of panel assets. A successful load is cached;
 * a failed one is retried on the next call, so fixing the install and
 * reopening the canvas works without restarting the extension.
 */
export function panelAssetProvider(dir = PANEL_DIR) {
    let cached = null;
    return {
        load() {
            cached ??= loadPanelAssets(dir);
            return cached;
        },
    };
}
