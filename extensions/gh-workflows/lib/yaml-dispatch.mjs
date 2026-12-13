// Minimal, dependency-free extraction of `on.workflow_dispatch.inputs` from a
// GitHub Actions workflow file. Handles the common YAML forms used in workflows.

function stripComment(line) {
    let q = null;
    for (let i = 0; i < line.length; i++) {
        const c = line[i];
        if (q) {
            if (c === "\\" && q === '"') { i++; continue; }
            if (c === q) {
                if (q === "'" && line[i + 1] === "'") { i++; continue; }
                q = null;
            }
            continue;
        }
        if (c === "'" || c === '"') q = c;
        else if (c === "#" && (i === 0 || /\s/.test(line[i - 1]))) return line.slice(0, i).trimEnd();
    }
    return line.trimEnd();
}

function prepareLines(text) {
    let scalarIndent = null;
    return text.split(/\r?\n/).map((raw) => {
        if (scalarIndent !== null) {
            if (!raw.trim() || indentOf(raw) > scalarIndent) return raw.trimEnd();
            scalarIndent = null;
        }
        const cleaned = stripComment(raw);
        if (/:\s*[|>][+-]?\s*$/.test(cleaned)) scalarIndent = indentOf(cleaned);
        return cleaned;
    });
}

const indentOf = (l) => l.match(/^ */)[0].length;

function scalar(raw) {
    let v = (raw ?? "").trim();
    if (v === "") return "";
    if (v.startsWith("'") && v.endsWith("'")) {
        v = v.slice(1, -1);
        return v.replaceAll("''", "'");
    }
    if (v.startsWith('"') && v.endsWith('"')) {
        try { return parseFlowValue(v); }
        catch { return v.slice(1, -1); }
    }
    if (/^true$/i.test(v)) return true;
    if (/^false$/i.test(v)) return false;
    if (/^-?\d+(\.\d+)?$/.test(v)) return Number(v);
    return v;
}

function inlineList(v) {
    try {
        const parsed = parseFlowValue(v);
        return Array.isArray(parsed) ? parsed.filter((item) => item !== "").map(String) : [];
    } catch {
        return [];
    }
}

/** Return the child block (lines) under the key at `idx`. */
function childBlock(lines, idx, { indentlessSequence = false, preserveEmpty = false } = {}) {
    const base = indentOf(lines[idx]);
    const out = [];
    for (let i = idx + 1; i < lines.length; i++) {
        const l = lines[i];
        if (l.trim() === "") {
            if (preserveEmpty) out.push(l);
            continue;
        }
        const indent = indentOf(l);
        if (indent < base || (indent === base && !(indentlessSequence && /^\s*-\s/.test(l)))) break;
        out.push(l);
    }
    return out;
}

function collectFlowValue(lines, index, initial) {
    if (!/^(?:\{|\[)/.test(initial.trim())) return initial;
    let source = "";
    let depth = 0;
    let quote = null;
    for (let lineIndex = index; lineIndex < lines.length; lineIndex++) {
        const piece = lineIndex === index ? initial.trim() : lines[lineIndex].trim();
        if (source) source += "\n";
        source += piece;
        for (let i = 0; i < piece.length; i++) {
            const char = piece[i];
            if (quote) {
                if (quote === '"' && char === "\\") { i++; continue; }
                if (char === quote) {
                    if (quote === "'" && piece[i + 1] === "'") { i++; continue; }
                    quote = null;
                }
                continue;
            }
            if (char === "'" || char === '"') { quote = char; continue; }
            if (char === "{" || char === "[") depth++;
            else if (char === "}" || char === "]") depth--;
        }
        if (depth === 0 && !quote) return source;
    }
    return source;
}

/** Iterate direct child keys of a block: [{key, value, index}] */
function childKeys(block) {
    const nonEmpty = block.filter((line) => line.trim());
    if (!nonEmpty.length) return [];
    const ind = Math.min(...nonEmpty.map(indentOf));
    const res = [];
    block.forEach((l, i) => {
        if (indentOf(l) !== ind) return;
        const trimmed = l.trim();
        const colon = findMappingColon(trimmed);
        if (colon < 1) return;
        let key = trimmed.slice(0, colon).trim();
        if ((key.startsWith("'") && key.endsWith("'")) ||
            (key.startsWith('"') && key.endsWith('"'))) {
            key = String(scalar(key));
        }
        if (key && !/[\s-]/.test(key.charAt(0))) {
            res.push({ key, value: trimmed.slice(colon + 1).trim(), index: i });
        }
    });
    return res;
}

function directSequenceValues(block) {
    const nonEmpty = block.filter((line) => line.trim());
    if (!nonEmpty.length) return [];
    const directIndent = Math.min(...nonEmpty.map(indentOf));
    return block
        .filter((line) => line.trim() && indentOf(line) === directIndent)
        .map((line) => line.trim().match(/^-\s+(.+)$/)?.[1])
        .filter((value) => value !== undefined)
        .map((value) => scalar(value));
}

function findMappingColon(line) {
    let quote = null;
    for (let index = 0; index < line.length; index++) {
        const char = line[index];
        if (quote) {
            if (char === "\\" && quote === '"') { index++; continue; }
            if (char === quote) {
                if (quote === "'" && line[index + 1] === "'") { index++; continue; }
                quote = null;
            }
            continue;
        }
        if (char === "'" || char === '"') { quote = char; continue; }
        if (char === ":") return index;
    }
    return -1;
}

function parseFlowValue(source) {
    let index = 0;
    const skip = () => { while (/\s/.test(source[index] || "")) index++; };
    const quoted = () => {
        const quote = source[index++];
        let value = "";
        while (index < source.length) {
            const char = source[index++];
            if (char === quote) {
                if (quote === "'" && source[index] === "'") {
                    value += "'";
                    index++;
                    continue;
                }
                return value;
            }
            if (quote === '"' && char === "\\") {
                const escape = source[index++];
                const escapes = {
                    "0": "\0", a: "\x07", b: "\b", t: "\t", n: "\n", v: "\v",
                    f: "\f", r: "\r", e: "\x1b", " ": " ", '"': '"', "/": "/",
                    "\\": "\\", N: "\u0085", _: "\u00a0", L: "\u2028", P: "\u2029",
                };
                if (escape === "x" || escape === "u" || escape === "U") {
                    const length = escape === "x" ? 2 : escape === "u" ? 4 : 8;
                    const digits = source.slice(index, index + length);
                    if (!/^[0-9a-fA-F]+$/.test(digits) || digits.length !== length) {
                        throw new Error("Invalid YAML escape sequence.");
                    }
                    index += length;
                    value += String.fromCodePoint(Number.parseInt(digits, 16));
                } else if (Object.hasOwn(escapes, escape)) {
                    value += escapes[escape];
                } else {
                    throw new Error("Invalid YAML escape sequence.");
                }
            } else value += char;
        }
        throw new Error("Unterminated quoted YAML value.");
    };
    const value = () => {
        skip();
        const char = source[index];
        if (char === "{") return object();
        if (char === "[") return array();
        if (char === "'" || char === '"') return quoted();
        const start = index;
        while (index < source.length && !/[,}\]]/.test(source[index])) index++;
        return scalar(source.slice(start, index));
    };
    const key = () => {
        skip();
        if (source[index] === "'" || source[index] === '"') return String(quoted());
        const start = index;
        while (index < source.length && source[index] !== ":") index++;
        return source.slice(start, index).trim();
    };
    const array = () => {
        index++;
        const out = [];
        skip();
        while (source[index] !== "]") {
            out.push(value());
            skip();
            if (source[index] === ",") { index++; skip(); continue; }
            if (source[index] !== "]") throw new Error("Malformed YAML flow sequence.");
        }
        index++;
        return out;
    };
    const object = () => {
        index++;
        const out = {};
        skip();
        while (source[index] !== "}") {
            const name = key();
            skip();
            if (source[index] !== ":") throw new Error("Malformed YAML flow mapping.");
            index++;
            out[name] = value();
            skip();
            if (source[index] === ",") { index++; skip(); continue; }
            if (source[index] !== "}") throw new Error("Malformed YAML flow mapping.");
        }
        index++;
        return out;
    };
    const parsed = value();
    skip();
    if (index !== source.length) throw new Error("Unexpected content after YAML flow value.");
    return parsed;
}

function normalizeInputs(inputMap) {
    if (!inputMap || typeof inputMap !== "object" || Array.isArray(inputMap)) return [];
    return Object.entries(inputMap).map(([name, properties]) => {
        const props = properties && typeof properties === "object" && !Array.isArray(properties) ? properties : {};
        const input = {
            name,
            type: props.type ?? "string",
            required: props.required === true,
            description: String(props.description ?? ""),
            default: props.default,
            options: Array.isArray(props.options) ? props.options.map(String) : [],
        };
        if (input.type === "choice" && !input.options.length) input.type = "string";
        return input;
    });
}

function parseFlowMapping(value) {
    const trimmed = value.trim();
    if (!trimmed.startsWith("{")) return null;
    try {
        const parsed = parseFlowValue(trimmed);
        return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : null;
    } catch {
        return null;
    }
}

function inputFromProperties(name, properties) {
    const props = properties && typeof properties === "object" && !Array.isArray(properties) ? properties : {};
    const input = {
        name,
        type: props.type ?? "string",
        required: props.required === true,
        description: String(props.description ?? ""),
        default: props.default,
        options: Array.isArray(props.options) ? props.options.map(String) : [],
    };
    if (input.type === "choice" && !input.options.length) input.type = "string";
    return input;
}

function blockScalar(block, index, marker) {
    const match = marker.trim().match(/^([|>])([+-]?)$/);
    if (!match) return null;
    const parentIndent = indentOf(block[index]);
    const raw = [];
    for (let i = index + 1; i < block.length; i++) {
        const line = block[i];
        if (line.trim() && indentOf(line) <= parentIndent) break;
        raw.push(line);
    }
    const contentLines = raw.map((line) => ({
        text: line.trim() ? line : "",
        indent: line.trim() ? indentOf(line) : 0,
        blank: !line.trim(),
    }));
    const contentIndent = Math.min(
        ...contentLines.filter((line) => !line.blank).map((line) => line.indent),
        Infinity,
    );
    if (!Number.isFinite(contentIndent)) return "";
    const normalized = contentLines.map((line) => ({
        text: line.blank ? "" : line.text.slice(contentIndent),
        moreIndented: !line.blank && line.indent > contentIndent,
    }));
    let value;
    if (match[1] === "|") {
        value = normalized.map((line) => line.text).join("\n");
    } else {
        value = "";
        let index = 0;
        while (index < normalized.length && normalized[index].text === "") {
            value += "\n";
            index++;
        }
        if (index < normalized.length) {
            value += normalized[index].text;
            index++;
        }
        while (index < normalized.length) {
            let blankLines = 0;
            while (index < normalized.length && normalized[index].text === "") {
                blankLines++;
                index++;
            }
            if (blankLines) {
                value += "\n".repeat(blankLines);
                if (index < normalized.length) value += normalized[index].text;
                index++;
                continue;
            }
            const previous = normalized[index - 1];
            const line = normalized[index];
            value += previous.moreIndented || line.moreIndented || previous.text === "" || line.text === ""
                ? "\n"
                : " ";
            value += line.text;
            index++;
        }
    }
    const chomping = match[2];
    if (chomping === "-") return value.replace(/\n+$/, "");
    if (chomping === "+") {
        const scalarEnd = index + 1 + raw.length;
        return value + (scalarEnd < block.length ? "\n" : "");
    }
    return value.replace(/\n+$/, "") + "\n";
}

export function parseDispatch(text) {
    const lines = prepareLines(text);
    const onIdx = lines.findIndex((l) => /^(on|"on"|'on'|true)\s*:/.test(l));
    if (onIdx < 0) return null;
    const inline = collectFlowValue(lines, onIdx, lines[onIdx].replace(/^[^:]+:\s*/, ""));
    if (inline) {
        try {
            const trigger = parseFlowValue(inline);
            if (Array.isArray(trigger)) return trigger.includes("workflow_dispatch") ? { inputs: [] } : null;
            if (trigger && typeof trigger === "object" && !Array.isArray(trigger)) {
                if (!Object.hasOwn(trigger, "workflow_dispatch")) return null;
                const dispatch = trigger.workflow_dispatch;
                return { inputs: normalizeInputs(dispatch?.inputs) };
            }
            return String(trigger) === "workflow_dispatch" ? { inputs: [] } : null;
        } catch {
            return /\bworkflow_dispatch\b/.test(inline) ? { inputs: [] } : null;
        }
    }

    const onBlock = childBlock(lines, onIdx, { indentlessSequence: true, preserveEmpty: true });
    const wd = childKeys(onBlock).find((k) => k.key === "workflow_dispatch");
    if (!wd) {
        return directSequenceValues(onBlock).includes("workflow_dispatch") ? { inputs: [] } : null;
    }
    const inlineDispatch = parseFlowMapping(collectFlowValue(onBlock, wd.index, wd.value));
    if (inlineDispatch) return { inputs: normalizeInputs(inlineDispatch.inputs) };
    const wdBlock = childBlock(onBlock, wd.index, { preserveEmpty: true });
    const inputsKey = childKeys(wdBlock).find((k) => k.key === "inputs");
    if (!inputsKey) return { inputs: [] };
    const inlineInputs = parseFlowMapping(collectFlowValue(wdBlock, inputsKey.index, inputsKey.value));
    if (inlineInputs) return { inputs: normalizeInputs(inlineInputs) };
    const inputsBlock = childBlock(wdBlock, inputsKey.index, { preserveEmpty: true });

    const inputs = childKeys(inputsBlock).map(({ key, value, index }) => {
        const inlineInput = parseFlowMapping(collectFlowValue(inputsBlock, index, value));
        const props = childBlock(inputsBlock, index, { preserveEmpty: true });
        const input = inlineInput
            ? inputFromProperties(key, inlineInput)
            : { name: key, type: "string", required: false, description: "", default: undefined, options: [] };
        for (const p of inlineInput ? [] : childKeys(props)) {
            if (p.key === "options") {
                if (p.value.trim().startsWith("[")) input.options = inlineList(collectFlowValue(props, p.index, p.value));
                else input.options = childBlock(props, p.index, { indentlessSequence: true })
                    .map((l) => l.trim()).filter((l) => l.startsWith("-"))
                    .map((l) => String(scalar(l.slice(1))));
            } else if (p.key === "description") {
                let v = p.value.trim();
                const decoded = blockScalar(props, p.index, v);
                if (decoded !== null) v = decoded;
                input.description = String(scalar(v));
            } else {
                const decoded = blockScalar(props, p.index, p.value);
                input[p.key] = decoded === null ? scalar(p.value) : decoded;
            }
        }
        if (input.type === "choice" && !input.options.length) input.type = "string";
        input.required = input.required === true;
        return input;
    });
    return { inputs };
}
