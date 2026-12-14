// Submission contract, schema version 1.
//
// The contract is a UTF-8 JSON file written by the agent after Helm succeeds.
// It names the manifest (relative to the contract's directory) and
// producer-supplied provenance. Provenance is stored and displayed only: its
// paths are never opened or executed.

import { CodedError } from "./worker-jobs.mjs";
import { diagnostic, isPrintable } from "./diagnostics.mjs";
import { parseStrictJson, StrictJsonError, pointerToken } from "./strict-json.mjs";

export const CONTRACT_SCHEMA_VERSION = 1;

/** A profile name: the canvas's own idea, so its own rule. */
export const IDENTIFIER = /^[a-z][a-z0-9-]{0,39}$/;
/** A release name: Helm's rule (at most 53 characters; dot-separated parts of a-z, 0-9 and -, each starting and ending with a letter or digit). */
export const RELEASE = /^(?=.{1,53}$)[a-z0-9]([-a-z0-9]*[a-z0-9])?(\.[a-z0-9]([-a-z0-9]*[a-z0-9])?)*$/;

/**
 * The name of a diagram's files and docs markers: <release>.<profile>. A profile never has a dot,
 * so the last dot separates the two and different pairs never share a name (joined with "-",
 * checkout-api/prod and checkout/api-prod would both be checkout-api-prod).
 */
export const diagramName = (p) => `${p.release}.${p.profile}`;
export const NAMESPACE = /^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$/;
const RFC3339 = /^(\d{4})-(\d{2})-(\d{2})[Tt](\d{2}):(\d{2}):(\d{2})(\.\d{1,9})?([Zz]|([+-])(\d{2}):(\d{2}))$/;

const TOP_LEVEL = ["schemaVersion", "manifestPath", "provenance"];
const PROVENANCE_REQUIRED = ["producer", "release", "profile", "namespace", "generatedAt", "mode"];
const PROVENANCE_OPTIONAL = ["producerVersion", "chart", "values", "sourceRevision"];
const MAX_VALUES_FILES = 64;

/** Strict RFC 3339 date-time, including calendar and range checks. */
export function isRfc3339(value) {
    const m = typeof value === "string" ? RFC3339.exec(value) : null;
    if (!m) return false;
    const [year, month, day, hour, minute, second] = m.slice(1, 7).map(Number);
    if (month < 1 || month > 12 || hour > 23 || minute > 59 || second > 60) return false;
    const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
    if (day < 1 || day > daysInMonth) return false;
    if (m[9] && (Number(m[10]) > 23 || Number(m[11]) > 59)) return false;
    return true;
}

const isPlainObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

function boundedString(v, max) {
    return typeof v === "string" && v.length >= 1 && v.length <= max && isPrintable(v);
}

/**
 * Validates a parsed contract value. Returns { contract, problems } where
 * problems are diagnostics with a JSON Pointer into the contract.
 */
export function validateContract(value) {
    const problems = [];
    const problem = (pointer, message, code = "CONTRACT_FIELD_INVALID") =>
        problems.push(diagnostic({ code, severity: "error", message, pointer }));

    if (!isPlainObject(value)) {
        problem("", "The contract must be a JSON object.");
        return { contract: null, problems };
    }
    for (const key of Object.keys(value)) {
        if (!TOP_LEVEL.includes(key)) {
            problem(`/${pointerToken(key)}`, "Unknown contract field.", "CONTRACT_UNKNOWN_FIELD");
        }
    }
    for (const key of TOP_LEVEL) {
        if (!(key in value)) problem(`/${key}`, `Missing required field ${key}.`, "CONTRACT_MISSING_FIELD");
    }

    if ("schemaVersion" in value && value.schemaVersion !== CONTRACT_SCHEMA_VERSION) {
        problem("/schemaVersion", `Unsupported schemaVersion; this extension reads schemaVersion ${CONTRACT_SCHEMA_VERSION}.`, "CONTRACT_SCHEMA_UNSUPPORTED");
    }
    if ("manifestPath" in value && !boundedString(value.manifestPath, 1024)) {
        problem("/manifestPath", "manifestPath must be a non-empty relative path of printable characters.");
    }

    const p = value.provenance;
    const provenance = {};
    if ("provenance" in value && !isPlainObject(p)) {
        problem("/provenance", "provenance must be an object.");
    } else if (isPlainObject(p)) {
        for (const key of Object.keys(p)) {
            if (!PROVENANCE_REQUIRED.includes(key) && !PROVENANCE_OPTIONAL.includes(key)) {
                problem(`/provenance/${pointerToken(key)}`, "Unknown provenance field.", "CONTRACT_UNKNOWN_FIELD");
            }
        }
        for (const key of PROVENANCE_REQUIRED) {
            if (!(key in p)) problem(`/provenance/${key}`, `Missing required provenance field ${key}.`, "CONTRACT_MISSING_FIELD");
        }
        const check = (key, ok, message) => {
            if (!(key in p)) return;
            if (ok(p[key])) provenance[key] = p[key];
            else problem(`/provenance/${key}`, message);
        };
        check("producer", (v) => v === "helm" || v === "other", 'producer must be "helm" or "other".');
        check("release", (v) => typeof v === "string" && RELEASE.test(v),
            "release must be a valid Helm release name: at most 53 characters, lowercase letters, digits, - and ., starting and ending with a letter or digit.");
        check("profile", (v) => typeof v === "string" && IDENTIFIER.test(v),
            "profile must match ^[a-z][a-z0-9-]{0,39}$ (lowercase letter first; letters, digits, hyphens).");
        check("namespace", (v) => typeof v === "string" && NAMESPACE.test(v),
            "namespace must be a Kubernetes namespace name (lowercase DNS label, at most 63 characters).");
        check("generatedAt", isRfc3339, "generatedAt must be an RFC 3339 date-time such as 2026-11-01T12:00:00Z.");
        check("mode", (v) => v === "client" || v === "unknown", 'mode must be "client" or "unknown".');
        check("producerVersion", (v) => boundedString(v, 100), "producerVersion must be 1-100 printable characters.");
        check("chart", (v) => boundedString(v, 512), "chart must be 1-512 printable characters.");
        check("values", (v) => Array.isArray(v) && v.length <= MAX_VALUES_FILES && v.every((s) => boundedString(s, 512)),
            `values must be an ordered list of at most ${MAX_VALUES_FILES} paths, each 1-512 printable characters.`);
        check("sourceRevision", (v) => v === null || boundedString(v, 128), "sourceRevision must be null or 1-128 printable characters.");
    }

    if (problems.length) return { contract: null, problems };
    return {
        contract: {
            schemaVersion: value.schemaVersion,
            manifestPath: value.manifestPath,
            provenance: {
                producer: provenance.producer,
                producerVersion: provenance.producerVersion ?? null,
                chart: provenance.chart ?? null,
                release: provenance.release,
                profile: provenance.profile,
                namespace: provenance.namespace,
                values: provenance.values ? [...provenance.values] : null,
                sourceRevision: provenance.sourceRevision ?? null,
                generatedAt: provenance.generatedAt,
                mode: provenance.mode,
            },
        },
        problems,
    };
}

/**
 * Decodes, parses and validates contract bytes. Throws CONTRACT_INVALID with diagnostics.
 * @returns {{ schemaVersion: number, manifestPath: string, provenance: object }}
 */
export function parseContract(bytes) {
    let text;
    try {
        // fatal: reject invalid UTF-8; a leading byte-order mark is accepted and dropped.
        text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
        throw new CodedError("CONTRACT_INVALID", "The contract is not valid UTF-8.");
    }
    let value;
    try {
        value = parseStrictJson(text);
    } catch (err) {
        if (!(err instanceof StrictJsonError)) throw err;
        const where = `line ${err.line}, column ${err.column}`;
        throw new CodedError("CONTRACT_INVALID", `The contract is not valid JSON: ${err.message} (${where})`, {
            diagnostics: [diagnostic({
                code: err.message.startsWith("Duplicate") ? "CONTRACT_DUPLICATE_KEY" : "CONTRACT_JSON_SYNTAX",
                severity: "error",
                message: err.message,
                pointer: err.pointer,
                line: err.line,
                column: err.column,
            })],
        });
    }
    const { contract, problems } = validateContract(value);
    if (!contract) {
        throw new CodedError("CONTRACT_INVALID", `The contract has ${problems.length} problem${problems.length === 1 ? "" : "s"}.`, {
            diagnostics: problems,
            hint: "Fix the fields named by each diagnostic's pointer, write a fresh contract and submit again.",
        });
    }
    return contract;
}
