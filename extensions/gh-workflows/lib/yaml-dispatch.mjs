// Minimal, dependency-free extraction of `on.workflow_dispatch.inputs` from a
// GitHub Actions workflow file. Handles the common YAML forms used in workflows.

function stripComment(line) {
    let q = null;
    for (let i = 0; i < line.length; i++) {
        const c = line[i];
        if (q) { if (c === q) q = null; continue; }
        if (c === "'" || c === '"') q = c;
        else if (c === "#" && (i === 0 || /\s/.test(line[i - 1]))) return line.slice(0, i).trimEnd();
    }
    return line.trimEnd();
}

const indentOf = (l) => l.match(/^ */)[0].length;

function scalar(raw) {
    let v = (raw ?? "").trim();
    if (v === "") return "";
    if ((v.startsWith("'") && v.endsWith("'")) || (v.startsWith('"') && v.endsWith('"'))) {
        v = v.slice(1, -1);
        return v.replace(/''/g, "'");
    }
    if (v === "true") return true;
    if (v === "false") return false;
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
function childBlock(lines, idx, { indentlessSequence = false } = {}) {
    const base = indentOf(lines[idx]);
    const out = [];
    for (let i = idx + 1; i < lines.length; i++) {
        const l = lines[i];
        if (l.trim() === "") continue;
        const indent = indentOf(l);
        if (indent < base || (indent === base && !(indentlessSequence && /^\s*-\s/.test(l)))) break;
        out.push(l);
    }
    return out;
}

/** Iterate direct child keys of a block: [{key, value, index}] */
function childKeys(block) {
    if (!block.length) return [];
    const ind = Math.min(...block.map(indentOf));
    const res = [];
    block.forEach((l, i) => {
        if (indentOf(l) !== ind) return;
        const m = l.trim().match(/^(['"]?)([^'":]+)\1\s*:\s*(.*)$/);
        if (m) res.push({ key: m[2], value: m[3], index: i });
    });
    return res;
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
                const escapes = { n: "\n", r: "\r", t: "\t", '"': '"', "\\": "\\" };
                value += escapes[escape] ?? escape;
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

export function parseDispatch(text) {
    const lines = text.split(/\r?\n/).map(stripComment);
    const onIdx = lines.findIndex((l) => /^(on|"on"|'on'|true)\s*:/.test(l));
    if (onIdx < 0) return null;
    const inline = lines[onIdx].replace(/^[^:]+:\s*/, "");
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

    const onBlock = childBlock(lines, onIdx);
    const wd = childKeys(onBlock).find((k) => k.key === "workflow_dispatch");
    if (!wd) {
        // block list form: `on:\n  - push\n  - workflow_dispatch`
        return onBlock.some((l) => /^\s*-\s*workflow_dispatch\s*$/.test(l)) ? { inputs: [] } : null;
    }
    const wdBlock = childBlock(onBlock, wd.index);
    const inputsKey = childKeys(wdBlock).find((k) => k.key === "inputs");
    if (!inputsKey) return { inputs: [] };
    const inputsBlock = childBlock(wdBlock, inputsKey.index);

    const inputs = childKeys(inputsBlock).map(({ key, index }) => {
        const props = childBlock(inputsBlock, index);
        const input = { name: key, type: "string", required: false, description: "", default: undefined, options: [] };
        for (const p of childKeys(props)) {
            if (p.key === "options") {
                if (p.value.trim().startsWith("[")) input.options = inlineList(p.value);
                else input.options = childBlock(props, p.index, { indentlessSequence: true })
                    .map((l) => l.trim()).filter((l) => l.startsWith("-"))
                    .map((l) => String(scalar(l.slice(1))));
            } else if (p.key === "description") {
                let v = p.value.trim();
                if (v === "|" || v === ">" || /^[|>][-+]?$/.test(v)) {
                    v = childBlock(props, p.index).map((l) => l.trim()).join(v.startsWith(">") ? " " : "\n");
                }
                input.description = String(scalar(v));
            } else {
                input[p.key] = scalar(p.value);
            }
        }
        if (input.type === "choice" && !input.options.length) input.type = "string";
        input.required = input.required === true;
        return input;
    });
    return { inputs };
}
