// Trusted icon registry. Only this module creates artwork references, and
// only bundled files listed in assets/icons/registry.json are used.

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { assertSafeSvgFragment } from "./svg-safety.mjs";

const ICON_DIR = fileURLToPath(new URL("../assets/icons/", import.meta.url));

function symbolIdFor(key) {
    return "hc-icon-" + key.toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

function parseIconFile(text, file) {
    const match = /^\s*<svg\b([^>]*)>([\s\S]*)<\/svg>\s*$/.exec(text);
    if (!match) throw new Error(`Icon ${file} is not a single <svg> element`);
    const viewBox = /\sviewBox="([0-9.\s-]+)"/.exec(match[1]);
    if (!viewBox) throw new Error(`Icon ${file} has no numeric viewBox`);
    const inner = match[2].trim();
    assertSafeSvgFragment(inner, `icon ${file}`);
    return { viewBox: viewBox[1], inner };
}

export function loadIconRegistry(dir = ICON_DIR) {
    const manifest = JSON.parse(readFileSync(dir + "registry.json", "utf8"));
    const icons = new Map();
    for (const [key, entry] of Object.entries(manifest.icons)) {
        if (!/^[A-Za-z][A-Za-z0-9]*$/.test(key)) throw new Error(`Invalid icon key ${key}`);
        if (!/^[a-z0-9-]+\.svg$/.test(entry.file)) throw new Error(`Invalid icon file name for ${key}`);
        if (!entry.origin || !entry.license) throw new Error(`Icon ${key} must record origin and license`);
        const art = parseIconFile(readFileSync(dir + entry.file, "utf8"), entry.file);
        icons.set(key, { key, symbolId: symbolIdFor(key), ref: `icon:${key}`, ...art, origin: entry.origin, license: entry.license });
    }
    if (!icons.has(manifest.fallback)) throw new Error("Icon registry fallback is missing");
    return { icons, fallback: icons.get(manifest.fallback) };
}

/** Kind names are case-sensitive Kubernetes kinds. Unknown kinds get the fallback. */
export function resolveIcon(registry, kind) {
    return registry.icons.get(kind) ?? registry.fallback;
}

export function resolveIconRef(registry, ref) {
    const key = ref.startsWith("icon:") ? ref.slice(5) : null;
    return (key && registry.icons.get(key)) || null;
}
