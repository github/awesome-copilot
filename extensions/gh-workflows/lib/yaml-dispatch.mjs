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
    const inner = v.trim().replace(/^\[/, "").replace(/\]$/, "");
    return inner.split(",").map((s) => scalar(s)).filter((s) => s !== "").map(String);
}

/** Return the child block (lines) under the key at `idx`. */
function childBlock(lines, idx) {
    const base = indentOf(lines[idx]);
    const out = [];
    for (let i = idx + 1; i < lines.length; i++) {
        const l = lines[i];
        if (l.trim() === "") continue;
        if (indentOf(l) <= base) break;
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

export function parseDispatch(text) {
    const lines = text.split(/\r?\n/).map(stripComment);
    const onIdx = lines.findIndex((l) => /^(on|"on"|'on'|true)\s*:/.test(l));
    if (onIdx < 0) return null;
    const inline = lines[onIdx].replace(/^[^:]+:\s*/, "");
    if (inline) return /\bworkflow_dispatch\b/.test(inline) ? { inputs: [] } : null;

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
                else input.options = childBlock(props, p.index)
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
