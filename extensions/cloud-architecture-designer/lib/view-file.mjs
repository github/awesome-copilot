// Saved view files: docs/diagrams/<release>-<profile>.view.yaml.
//
// The format:
//
//   # Cloud Architecture Designer saved view. ...
//   schemaVersion: 1
//   diagram:            release and profile that own the file (optional when reading)
//     release: "checkout"
//     profile: "prod"
//   view:               required; missing settings take the default, not the canvas's value
//     groupBy: namespace
//     direction: LR
//     hiddenKinds:
//       - ConfigMap
//   generator:          optional; recorded for people, never applied
//     extension: "1.0.0"
//
// This module only parses, validates and serializes bytes. Reading and writing
// the file, and choosing when to do so, is the canvas instance's job.
//
// Parsing rejects instead of guessing. Messages are written here and may quote
// only: an unknown key name, the schemaVersion value, one offending groupBy,
// direction or kind value, the diagram release and profile, and generator
// versions, each through safeText and cut to 64 characters.

import { createRequire } from "node:module";
import { CodedError } from "./worker-jobs.mjs";
import { diagnostic, safeText } from "./diagnostics.mjs";
import { DEFAULT_VIEW, VIEW_LIMITS, normalizeView } from "./view.mjs";
import { IDENTIFIER, RELEASE } from "./contract.mjs";

// The YAML parser is loaded the first time a view file is read, not when the
// extension starts, so the canvas can open (and say what to install) before
// `npm ci` has run. require() resolves the same "node" build of the package
// that `import "yaml"` would.
const requireFromHere = createRequire(import.meta.url);
let yamlPackage = null;
const yaml = () => (yamlPackage ??= requireFromHere("yaml"));
const isAlias = (node) => yaml().isAlias(node);
const isMap = (node) => yaml().isMap(node);
const isScalar = (node) => yaml().isScalar(node);
const isSeq = (node) => yaml().isSeq(node);

export const VIEW_FILE_SCHEMA_VERSION = 1;
export const MAX_VIEW_FILE_BYTES = 16 * 1024;
export const VIEW_FILE_COMMENT =
    "# Cloud Architecture Designer saved view. Applied when this release and profile is submitted; written by publish_diagram and save_view.";

/** The rule and its description for each diagram field: the contract's rules. */
const DIAGRAM_RULES = {
    release: { pattern: RELEASE, text: "be a valid Helm release name" },
    profile: { pattern: IDENTIFIER, text: "match ^[a-z][a-z0-9-]{0,39}$" },
};
const KIND = /^[A-Za-z][A-Za-z0-9]{0,62}$/;
const GENERATOR_VALUE = /^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$/;
const GENERATOR_KEYS = ["extension", "viz", "graphviz"];
const GENERATOR_LABEL = { extension: "extension", viz: "Viz.js", graphviz: "Graphviz" };
/** Plain words that some YAML readers take as null or a boolean; such a kind is written double-quoted. */
const NEEDS_QUOTES = /^(null|true|false|yes|no|on|off|y|n|~)$/i;
const QUOTE_MAX = 64;

const TOP_LEVEL = ["schemaVersion", "diagram", "view", "generator"];
const VIEW_KEYS = ["groupBy", "direction", "hiddenKinds"];
const DIAGRAM_KEYS = ["release", "profile"];

/** Path segments of the view file for a release and profile. */
export function viewFileSegments(provenance) {
    return ["docs", "diagrams", `${provenance.release}-${provenance.profile}.view.yaml`];
}

/** Workspace-relative path of the view file for a release and profile. */
export const viewFilePath = (provenance) => viewFileSegments(provenance).join("/");

const quote = (value) => safeText(value, QUOTE_MAX);
const pointerToken = (key) => quote(key).replace(/~/g, "~0").replace(/\//g, "~1");

/** The running versions that may be written as `generator`: unknown or unsafe ones are dropped. */
export function generatorFields(running = {}) {
    const out = {};
    for (const key of GENERATOR_KEYS) {
        const value = running[key];
        if (typeof value === "string" && GENERATOR_VALUE.test(value)) out[key] = value;
    }
    return out;
}

/**
 * The exact bytes of a view file. A fixed layout written by hand, so the bytes
 * never depend on a YAML library version.
 * @param {{ release: string, profile: string, view: typeof DEFAULT_VIEW, generator?: object }} input
 */
export function serializeViewFile({ release, profile, view, generator = {} }) {
    const { view: v, error } = normalizeView(view);
    if (error) throw new CodedError("INVALID_INPUT", error);
    if (!RELEASE.test(release) || !IDENTIFIER.test(profile)) throw new CodedError("INVALID_INPUT", "release and profile must be valid names.");
    const lines = [
        VIEW_FILE_COMMENT,
        `schemaVersion: ${VIEW_FILE_SCHEMA_VERSION}`,
        // Always quoted: a release named true, null or 123 must read back as that text.
        "diagram:",
        `  release: "${release}"`,
        `  profile: "${profile}"`,
        "view:",
        `  groupBy: ${v.groupBy}`,
        `  direction: ${v.direction}`,
    ];
    if (v.hiddenKinds.length) {
        lines.push("  hiddenKinds:", ...v.hiddenKinds.map((k) => `    - ${NEEDS_QUOTES.test(k) ? `"${k}"` : k}`));
    } else {
        lines.push("  hiddenKinds: []");
    }
    const g = generatorFields(generator);
    const keys = GENERATOR_KEYS.filter((k) => k in g);
    if (keys.length) lines.push("generator:", ...keys.map((k) => `  ${k}: "${g[k]}"`));
    return Buffer.from(lines.join("\n") + "\n", "utf8");
}

// --- Parsing -----------------------------------------------------------------------

/**
 * Parses and validates view file bytes.
 * @param {Uint8Array} bytes
 * @param {object} options
 * @param {string} options.path              workspace-relative path, for messages
 * @param {string|null} [options.extensionVersion]  for the unsupported-version message
 * @param {{release: string, profile: string}} [options.owner]  the pair loading the file
 * @returns {{ view: typeof DEFAULT_VIEW, diagram: {release: string, profile: string}|null, generator: object|null }}
 * @throws {CodedError} VIEW_FILE_INVALID, VIEW_FILE_SCHEMA_UNSUPPORTED or VIEW_FILE_OWNER_MISMATCH
 */
export function parseViewFile(bytes, { path, extensionVersion = null, owner } = {}) {
    const { root, at } = parseSyntax(bytes, path);
    const position = (node) => (node?.range ? at(node.range[0]) : {});
    const fields = mapEntries(root);

    // schemaVersion first: a newer format may have fields this version does not know.
    if (!fields.has("schemaVersion")) invalid(path, [missing("/schemaVersion")]);
    const version = fields.get("schemaVersion").value;
    if (!(isScalar(version) && version.value === VIEW_FILE_SCHEMA_VERSION && /^\+?[0-9]+$/.test(String(version.source)))) {
        throw unsupported(path, describeScalar(version), extensionVersion);
    }

    // Unknown fields at every level, one diagnostic each.
    const unknown = [];
    const collectUnknown = (map, allowed, base) => {
        for (const [key, entry] of map) {
            if (!allowed.includes(key)) unknown.push(diagnostic({
                code: "VIEW_FILE_UNKNOWN_FIELD", severity: "error",
                message: `Unknown field "${quote(key)}". A view file may contain only ${allowed.join(", ")} here.`,
                pointer: `${base}/${pointerToken(key)}`, ...position(entry.key),
            }));
        }
    };
    collectUnknown(fields, TOP_LEVEL, "");
    const nested = {};
    for (const [name, allowed] of [["diagram", DIAGRAM_KEYS], ["view", VIEW_KEYS], ["generator", GENERATOR_KEYS]]) {
        const node = fields.get(name)?.value;
        if (isMap(node)) {
            nested[name] = mapEntries(node);
            collectUnknown(nested[name], allowed, `/${name}`);
        }
    }
    if (unknown.length) invalid(path, unknown);
    if (!fields.has("view")) invalid(path, [missing("/view")]);

    const problems = [];
    const bad = (pointer, message, node) => problems.push(diagnostic({
        code: "VIEW_FILE_FIELD_INVALID", severity: "error", message, pointer, ...position(node),
    }));

    // diagram: the pair that owns the file.
    let diagram = null;
    if (fields.has("diagram")) {
        const node = fields.get("diagram").value;
        if (!isMap(node)) {
            bad("/diagram", "diagram must be a mapping with release and profile.", node);
        } else {
            const d = {};
            for (const key of DIAGRAM_KEYS) {
                const value = nested.diagram.get(key)?.value;
                if (!nested.diagram.has(key)) problems.push(missing(`/diagram/${key}`));
                else if (!isScalar(value) || typeof value.value !== "string" || !DIAGRAM_RULES[key].pattern.test(value.value)) {
                    bad(`/diagram/${key}`, `diagram.${key} must ${DIAGRAM_RULES[key].text}.`, value);
                } else d[key] = value.value;
            }
            if (d.release && d.profile) diagram = { release: d.release, profile: d.profile };
        }
    }
    if (diagram && owner && (diagram.release !== owner.release || diagram.profile !== owner.profile)) {
        throw ownerMismatch(path, diagram, owner);
    }

    // view: missing settings take the default.
    const view = { ...DEFAULT_VIEW, hiddenKinds: [] };
    const viewNode = fields.get("view").value;
    if (!isMap(viewNode)) {
        bad("/view", "view must be a mapping; use {} for the default view.", viewNode);
    } else {
        const v = nested.view;
        const choice = (key, allowed) => {
            if (!v.has(key)) return;
            const node = v.get(key).value;
            if (isScalar(node) && allowed.includes(node.value)) view[key] = node.value;
            else bad(`/view/${key}`, `${key} must be ${allowed.map((a) => `"${a}"`).join(" or ")}, not ${describeScalar(node)}.`, node);
        };
        choice("groupBy", ["namespace", "none"]);
        choice("direction", ["TB", "LR"]);
        if (v.has("hiddenKinds")) {
            const node = v.get("hiddenKinds").value;
            if (!isSeq(node)) {
                bad("/view/hiddenKinds", "hiddenKinds must be a list of Kubernetes kind names, for example [Secret, ConfigMap].", node);
            } else if (node.items.length > VIEW_LIMITS.maxHiddenKinds) {
                bad("/view/hiddenKinds", `hiddenKinds lists ${node.items.length} kinds; the limit is ${VIEW_LIMITS.maxHiddenKinds}.`, node);
            } else {
                node.items.forEach((item, i) => {
                    if (isScalar(item) && typeof item.value === "string" && KIND.test(item.value)) view.hiddenKinds.push(item.value);
                    else if (isScalar(item) && typeof item.value !== "string" && KIND.test(String(item.source))) {
                        bad(`/view/hiddenKinds/${i}`, `YAML reads ${quote(item.source)} as ${item.value === null ? "null" : typeof item.value}, not a kind name; quote it: "${quote(item.source)}".`, item);
                    } else {
                        bad(`/view/hiddenKinds/${i}`, `${describeScalar(item)} is not a Kubernetes kind name (a letter, then letters and digits, at most 63).`, item);
                    }
                });
            }
        }
    }

    // generator: recorded for people, never applied.
    let generator = null;
    if (fields.has("generator")) {
        const node = fields.get("generator").value;
        if (!isMap(node)) {
            bad("/generator", "generator must be a mapping of extension, viz and graphviz versions.", node);
        } else {
            generator = {};
            for (const [key, entry] of nested.generator) {
                const value = entry.value;
                if (isScalar(value) && typeof value.value === "string" && GENERATOR_VALUE.test(value.value)) generator[key] = value.value;
                else bad(`/generator/${key}`, `generator.${key} must be a quoted version such as "1.0.0" (letters, digits and . _ + -).`, value);
            }
        }
    }

    if (problems.length) invalid(path, problems);
    const { view: normalized, error } = normalizeView(view);
    if (error) invalid(path, [diagnostic({ code: "VIEW_FILE_FIELD_INVALID", severity: "error", message: error, pointer: "/view" })]);
    return { view: normalized, diagram, generator };
}

// --- Overwrite guard -----------------------------------------------------------------
//
// Before an existing view file is replaced, its version and owner are found
// without the strict parser, which rejects anchors, aliases, tags and duplicate
// keys and so could not see the version of a newer file that uses them:
//
//   1. a permissive parse of the first YAML document, when it succeeds and its
//      root is a mapping; otherwise
//   2. a line scan for "schemaVersion:" and a "diagram:" block at column 0.
//
// The file is protected when any version found is not exactly the integer 1, or
// when a diagram block names another release or profile, or names none that can
// be read. Anything else, including a damaged file with no such evidence, may
// be replaced.

/**
 * The versions and owner an existing file shows, from the permissive parse or the line scan.
 * @returns {{ versions: {isOne: boolean, text: string}[], diagram: {releases: (string|null)[], profiles: (string|null)[]}|null }}
 */
export function viewFileEvidence(bytes) {
    let text = Buffer.from(bytes).toString("utf8"); // lossy on purpose: a damaged file is still scanned
    if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
    return looseEvidence(text) ?? scannedEvidence(text);
}

/**
 * Refuses to replace a file from another format version or owned by another pair.
 * @param {Uint8Array} bytes the existing file
 * @param {{ path: string, owner: {release: string, profile: string}, extensionVersion?: string|null }} options
 * @throws {CodedError} VIEW_FILE_SCHEMA_UNSUPPORTED or VIEW_FILE_OWNER_MISMATCH
 */
export function assertReplaceable(bytes, { path, owner, extensionVersion = null }) {
    const { versions, diagram } = viewFileEvidence(bytes);
    const other = versions.find((v) => !v.isOne);
    if (other) throw unsupported(path, other.text, extensionVersion, true);
    if (!diagram) return;
    const { releases, profiles } = diagram;
    if (!releases.length || !profiles.length || releases.includes(null) || profiles.includes(null)) {
        throw new CodedError("VIEW_FILE_OWNER_MISMATCH",
            `${path} has a diagram block that does not name its release and profile, so it may belong to another diagram. It was left as it is.`, {
                hint: "Correct the diagram block, or move the file yourself, then save again.",
            });
    }
    const release = releases.find((r) => r !== owner.release) ?? owner.release;
    const profile = profiles.find((p) => p !== owner.profile) ?? owner.profile;
    if (release !== owner.release || profile !== owner.profile) throw ownerMismatch(path, { release, profile }, owner, true);
}

/** The error for a view file that changed between the guard and the rename. */
export function viewFileConflict(path) {
    return new CodedError("VIEW_FILE_CONFLICT", `${path} changed while it was being saved; nothing was written.`, {
        hint: "Check the file, then save again.",
    });
}

/** Step 1: a permissive parse. Returns null when it fails or the root is not a mapping. */
function looseEvidence(text) {
    let doc;
    // Outside the try: a missing parser must not look like an unreadable file.
    const { Composer, Parser } = yaml();
    try {
        // Aliases are never resolved here (no toJS), so they cannot expand.
        const composer = new Composer({ version: "1.2", schema: "core", uniqueKeys: false, strict: false, prettyErrors: false });
        doc = [...composer.compose(new Parser().parse(text), true)][0];
    } catch {
        return null;
    }
    if (!doc || doc.errors.length || !isMap(doc.contents)) return null;
    const versions = [];
    let diagram = null;
    for (const pair of doc.contents.items) {
        const key = isScalar(pair.key) ? String(pair.key.value) : null;
        if (key === "schemaVersion") {
            const v = pair.value;
            const isOne = isScalar(v) && !v.tag && v.value === VIEW_FILE_SCHEMA_VERSION && /^\+?[0-9]+$/.test(String(v.source));
            versions.push({ isOne, text: isScalar(v) ? String(v.source ?? v.value) : describeScalar(v) });
        } else if (key === "diagram") {
            diagram ??= { releases: [], profiles: [] };
            if (!isMap(pair.value)) {
                diagram.releases.push(null);
                continue;
            }
            for (const item of pair.value.items) {
                const name = isScalar(item.key) ? String(item.key.value) : null;
                const value = isScalar(item.value) && !item.value.tag && typeof item.value.value === "string" ? item.value.value : null;
                if (name === "release") diagram.releases.push(value);
                if (name === "profile") diagram.profiles.push(value);
            }
        }
    }
    return { versions, diagram };
}

/** Step 2: a line scan, for a file the permissive parse cannot read. */
function scannedEvidence(text) {
    const stripComment = (s) => s.replace(/(^|\s)#.*$/, "").trim();
    const unquote = (s) => s.replace(/^(["'])(.*)\1$/, "$2");
    const versions = [];
    let diagram = null;
    let inDiagram = false;
    for (const line of text.split(/\r\n|\n|\r/)) {
        // Any key at column 0 ends a diagram block; blank lines and comments do not.
        if (/^[^\s#]/.test(line)) inDiagram = false;
        let m;
        if ((m = /^schemaVersion\s*:(.*)$/.exec(line))) {
            const value = stripComment(m[1]);
            versions.push({ isOne: value === "1", text: value || "empty" });
        } else if ((m = /^diagram\s*:(.*)$/.exec(line))) {
            diagram ??= { releases: [], profiles: [] };
            const rest = stripComment(m[1]);
            if (!rest) {
                inDiagram = true;
            } else {
                // Flow form: diagram: {release: x, profile: y}. Anything else names no owner.
                const release = /[{,]\s*release\s*:\s*([^,}]*)/.exec(rest);
                const profile = /[{,]\s*profile\s*:\s*([^,}]*)/.exec(rest);
                diagram.releases.push(release ? unquote(release[1].trim()) || null : null);
                diagram.profiles.push(profile ? unquote(profile[1].trim()) || null : null);
            }
        } else if (inDiagram && (m = /^\s+(release|profile)\s*:(.*)$/.exec(line))) {
            const value = unquote(stripComment(m[2])) || null;
            (m[1] === "release" ? diagram.releases : diagram.profiles).push(value);
        }
    }
    return { versions, diagram };
}

/**
 * Compares the recorded generator with the running versions. A key counts only
 * when the file records it and the running version is known.
 * @returns {{ matches: true|false|null, differs: {key: string, recorded: string, running: string}[] }}
 */
export function compareGenerator(recorded, running = {}) {
    const compared = GENERATOR_KEYS.filter((k) => recorded && typeof recorded[k] === "string" && typeof running[k] === "string" && running[k]);
    if (!compared.length) return { matches: null, differs: [] };
    const differs = compared.filter((k) => recorded[k] !== running[k]).map((k) => ({ key: k, recorded: recorded[k], running: running[k] }));
    return { matches: differs.length === 0, differs };
}

/** The informational diagnostic for a generator that differs from the running versions. */
export function generatorDiffersDiagnostic(path, differs) {
    const what = differs.map((d) => `${GENERATOR_LABEL[d.key]} ${quote(d.recorded)} (running ${quote(d.running)})`).join(", ");
    return diagnostic({
        code: "VIEW_FILE_GENERATOR_DIFFERS", severity: "info",
        message: `${path} was saved with ${what}. The view is applied; the layout may differ from the image published then.`,
        pointer: "/generator",
    });
}

// --- Helpers -------------------------------------------------------------------------

function parseSyntax(bytes, path) {
    const syntax = (message, at = {}) => invalid(path, [diagnostic({ code: "VIEW_FILE_SYNTAX", severity: "error", message, ...at })]);
    let text;
    try {
        // A leading UTF-8 byte-order mark is accepted and dropped.
        text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
        const utf16 = bytes.length >= 2 && ((bytes[0] === 0xff && bytes[1] === 0xfe) || (bytes[0] === 0xfe && bytes[1] === 0xff));
        syntax(utf16 ? "The file is UTF-16; a view file must be UTF-8." : "The file is not valid UTF-8.");
    }
    const { Composer, LineCounter, Parser } = yaml();
    const lines = new LineCounter();
    const composer = new Composer({ version: "1.2", schema: "core", uniqueKeys: true, strict: true, prettyErrors: false });
    const docs = [...composer.compose(new Parser(lines.addNewLine).parse(text), true)];
    const at = (offset) => {
        if (!Number.isInteger(offset)) return {};
        const p = lines.linePos(offset);
        return { line: p.line, column: p.col };
    };
    if (docs.length > 1) syntax("The file has more than one YAML document; a view file has exactly one.", at(docs[1].range?.[0]));
    const doc = docs[0];
    if (doc?.errors.length) {
        const e = doc.errors[0];
        const message = e.code === "DUPLICATE_KEY" ? "A mapping repeats the same key." : "The YAML is not valid here.";
        syntax(message, at(Array.isArray(e.pos) ? e.pos[0] : undefined));
    }
    const root = doc?.contents ?? null;
    if (!isMap(root)) syntax("The file must be one YAML mapping with schemaVersion and view.", at(root?.range?.[0]));
    // Anchors, aliases and tags are not part of the format.
    const walk = (node) => {
        if (!node) return;
        if (isAlias(node)) syntax("Aliases (*name) are not allowed in a view file.", at(node.range?.[0]));
        if (node.anchor) syntax("Anchors (&name) are not allowed in a view file.", at(node.range?.[0]));
        if (node.tag) syntax("Tags (!name) are not allowed in a view file.", at(node.range?.[0]));
        if (isMap(node)) {
            for (const pair of node.items) {
                if (!isScalar(pair.key)) syntax("Every key must be a plain name.", at(pair.key?.range?.[0]));
                walk(pair.key);
                walk(pair.value);
            }
        } else if (isSeq(node)) {
            for (const item of node.items) walk(item);
        }
    };
    walk(root);
    return { root, at };
}

/** Key name -> { key, value } for a mapping node. Keys are compared as strings. */
function mapEntries(node) {
    const out = new Map();
    for (const pair of node.items) out.set(String(pair.key.value), { key: pair.key, value: pair.value });
    return out;
}

function describeScalar(node) {
    if (node === null || node === undefined) return "empty";
    if (isMap(node)) return "a mapping";
    if (isSeq(node)) return "a list";
    if (!isScalar(node)) return "not a value";
    return typeof node.value === "string" ? `"${quote(node.value)}"` : quote(node.source ?? String(node.value));
}

const missing = (pointer) => diagnostic({
    code: "VIEW_FILE_MISSING_FIELD", severity: "error", message: `The required field ${pointer.slice(1).replace(/\//g, ".")} is missing.`, pointer,
});

function invalid(path, diagnostics) {
    const first = diagnostics[0];
    throw new CodedError("VIEW_FILE_INVALID", `${path} is not a valid view file: ${first.message}${first.pointer ? ` (${first.pointer})` : ""}`, {
        hint: "Correct the file and submit again. To start again from the default view instead, delete or rename the file yourself.",
        diagnostics,
    });
}

function unsupported(path, value, extensionVersion, onWrite = false) {
    return new CodedError("VIEW_FILE_SCHEMA_UNSUPPORTED",
        `${path} has schemaVersion ${quote(value)}; this extension (${extensionVersion ?? "unknown version"}) reads view files with schemaVersion 1.`
        + (onWrite ? " It was left as it is." : ""), {
            hint: "Update the extension. Or, to start again from the default view, delete or rename that file yourself and submit again.",
        });
}

function ownerMismatch(path, diagram, owner, onWrite = false) {
    return new CodedError("VIEW_FILE_OWNER_MISMATCH",
        `${path} belongs to release ${quote(diagram.release)}, profile ${quote(diagram.profile)}, not release ${owner.release}, profile ${owner.profile}. `
        + "The two names produce the same file name." + (onWrite ? " It was left as it is." : ""), {
            hint: "Rename one release or profile so the file names differ.",
        });
}
