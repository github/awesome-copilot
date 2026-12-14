// Manifest parsing: manifest bytes in, sanitized resources out.
// Runs inside parse-worker.mjs, so the raw YAML text and objects exist only in
// the worker and are released when the job returns.
//
// YAML 1.2 core schema: "y", "yes", "on" and dates stay strings, and there are
// no merge keys. Duplicate mapping keys are errors. Alias expansion is bounded.
// Parser messages can quote the input, so only error codes and positions are
// kept and every message is written here.

import { Composer, LineCounter, Parser } from "yaml";
import { diagnostic, isPrintable, MAX_RETAINED_DIAGNOSTICS } from "./diagnostics.mjs";
import { projectManifests } from "./kubernetes.mjs";
import { DEFAULT_PARSE_LIMITS } from "./parse-limits.mjs";

export { DEFAULT_PARSE_LIMITS };

const YAML_MESSAGES = {
    BAD_INDENT: "Indentation is not consistent here.",
    DUPLICATE_KEY: "A mapping repeats the same key.",
    MISSING_CHAR: "A closing bracket, brace or quote is missing.",
    TAB_AS_INDENT: "A tab is used for indentation; YAML requires spaces.",
    MULTILINE_IMPLICIT_KEY: "A key spans more than one line.",
    BLOCK_AS_IMPLICIT_KEY: "A block value is used as a key.",
    BLOCK_IN_FLOW: "A block value appears inside a flow collection.",
    UNEXPECTED_TOKEN: "Unexpected content here.",
    BAD_SCALAR_START: "A plain value starts with a reserved character.",
    BAD_DQ_ESCAPE: "A double-quoted string has an invalid escape.",
    BAD_ALIAS: "An alias is not valid here.",
    ALIAS_PROPS: "An alias cannot have a tag or anchor.",
    BAD_DIRECTIVE: "A YAML directive is not valid.",
    KEY_OVER_1024_CHARS: "A key is longer than 1024 characters.",
    TAG_RESOLVE_FAILED: "A tagged value could not be resolved.",
    BAD_COLLECTION_TYPE: "A collection has an unexpected type.",
};

class ParseFailure extends Error {
    constructor(code, message, diagnostics = []) {
        super(message);
        this.code = code;
        this.diagnostics = diagnostics;
    }
}

/** Helm writes "# Source: <chart>/templates/<file>" before each rendered object. */
function templateOf(doc) {
    const comment = doc.contents?.commentBefore ?? doc.commentBefore;
    if (typeof comment !== "string") return null;
    const m = /^\s*Source:\s*(\S[^\r\n]*?)\s*$/m.exec(comment);
    if (!m || m[1].length > 512 || !isPrintable(m[1])) return null;
    return m[1];
}

/**
 * @param {Uint8Array} bytes  manifest bytes
 * @param {{ defaultNamespace: string, maxDocuments?: number, maxAliasCount?: number, maxResources?: number }} options
 * @returns {{ resources: object[], diagnostics: object[], documents: number }}
 * @throws {ParseFailure} with code YAML_PARSE_FAILED, LIMIT_EXCEEDED or DUPLICATE_OBJECT
 */
export function parseManifest(bytes, options) {
    const { defaultNamespace, maxDocuments, maxAliasCount, maxResources } = { ...DEFAULT_PARSE_LIMITS, ...options };

    let text;
    try {
        text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
        // Windows PowerShell 5.1 writes UTF-16 when redirecting with `>`; say so, since that is the usual cause.
        const utf16 = bytes.length >= 2 && ((bytes[0] === 0xff && bytes[1] === 0xfe) || (bytes[0] === 0xfe && bytes[1] === 0xff));
        const message = utf16
            ? "The manifest is UTF-16, not UTF-8. Windows PowerShell 5.1 writes UTF-16 when redirecting with >; "
                + "run the redirect through cmd instead: cmd /c \"helm template ... > manifests.yaml\"."
            : "The manifest is not valid UTF-8.";
        throw new ParseFailure("YAML_PARSE_FAILED", message, [
            diagnostic({ code: "MANIFEST_ENCODING", severity: "error", message }),
        ]);
    }

    const lines = new LineCounter();
    // merge: Kubernetes reads `<<: *anchor` merge keys, so the canvas must see the same fields.
    // Every merged alias still counts toward maxAliasCount.
    const composer = new Composer({ version: "1.2", schema: "core", uniqueKeys: true, strict: true, prettyErrors: false, merge: true });
    const errors = [];
    const documents = [];
    let count = 0;

    for (const doc of composer.compose(new Parser(lines.addNewLine).parse(text), true)) {
        count++;
        if (count > maxDocuments) {
            throw new ParseFailure("LIMIT_EXCEEDED", `The manifest has more than ${maxDocuments} YAML documents.`);
        }
        if (doc.errors.length) {
            for (const e of doc.errors) {
                if (errors.length >= MAX_RETAINED_DIAGNOSTICS) break;
                const pos = Array.isArray(e.pos) ? lines.linePos(e.pos[0]) : null;
                errors.push(diagnostic({
                    code: `YAML_${e.code ?? "SYNTAX"}`,
                    severity: "error",
                    message: YAML_MESSAGES[e.code] ?? "The YAML is not valid here.",
                    document: count,
                    line: pos?.line,
                    column: pos?.col,
                }));
            }
            continue;
        }
        if (errors.length) continue; // keep scanning for more syntax errors only
        let value;
        try {
            value = doc.toJS({ maxAliasCount });
        } catch (err) {
            if (/excessive alias count/i.test(String(err?.message))) {
                throw new ParseFailure("LIMIT_EXCEEDED",
                    `YAML document ${count} expands aliases more than ${maxAliasCount} times; it was rejected to bound memory use.`);
            }
            errors.push(diagnostic({
                code: /unresolved alias/i.test(String(err?.message)) ? "YAML_UNRESOLVED_ALIAS" : "YAML_SYNTAX",
                severity: "error",
                message: /unresolved alias/i.test(String(err?.message))
                    ? "An alias refers to an anchor that is not defined before it."
                    : "The YAML document could not be converted to data.",
                document: count,
            }));
            continue;
        }
        if (value !== null && value !== undefined) documents.push({ document: count, value, template: templateOf(doc) });
    }

    if (errors.length) {
        const first = errors[0];
        const where = first.line ? ` (document ${first.document}, line ${first.line}, column ${first.column})` : ` (document ${first.document})`;
        throw new ParseFailure("YAML_PARSE_FAILED", `The manifest is not valid YAML: ${first.message}${where}`, errors);
    }

    const result = projectManifests(documents, { defaultNamespace, maxResources });
    if (result.fatal) throw new ParseFailure(result.fatal.code, result.fatal.message, result.fatal.diagnostics);
    return { resources: result.resources, diagnostics: result.diagnostics, documents: count };
}
