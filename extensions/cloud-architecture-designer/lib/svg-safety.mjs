// Checks for SVG we serve and publish, and for bundled icon artwork.
//
//   1. fast rejection of dangerous constructs (script, foreignObject, events, url(), remote refs)
//   2. an element and attribute allowlist over every tag
//   3. fragment IDs: unique, and every href="#x" resolves to an element in the same file
//   4. numbers: no NaN or Infinity in geometry
//
// The renderer's own output and the curated icons both pass these checks; any
// failure stops the render instead of serving a questionable file.

const FORBIDDEN = [
    [/<script\b/i, "script element"],
    [/<foreignObject\b/i, "foreignObject element"],
    [/<!DOCTYPE/i, "DOCTYPE"],
    [/<!--/, "comment"],
    [/<\?/, "processing instruction"],
    [/<!\[CDATA\[/i, "CDATA section"],
    [/\son[a-z]+\s*=/i, "event handler attribute"],
    [/<style\b/i, "style element"],
    [/<image\b/i, "image element"],
    [/url\(/i, "url() reference"],
    [/javascript:/i, "javascript: URL"],
];

const ELEMENTS = new Set([
    "svg", "defs", "symbol", "g", "title", "use",
    "path", "polygon", "polyline", "line", "rect", "circle", "ellipse", "text",
]);

const PRESENTATION = [
    "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray",
    "stroke-dashoffset", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "opacity", "transform",
];
const ATTRIBUTES = {
    svg: ["width", "height", "viewBox", "xmlns", "xmlns:xlink", "role", "aria-label"],
    symbol: ["id", "viewBox"],
    g: ["id", "class", "font-family", "font-size", "font-weight", "text-anchor", ...PRESENTATION],
    use: ["href", "xlink:href", "x", "y", "width", "height"],
    path: ["d", ...PRESENTATION],
    polygon: ["points", ...PRESENTATION],
    polyline: ["points", ...PRESENTATION],
    line: ["x1", "y1", "x2", "y2", ...PRESENTATION],
    rect: ["x", "y", "width", "height", "rx", "ry", ...PRESENTATION],
    circle: ["cx", "cy", "r", ...PRESENTATION],
    ellipse: ["cx", "cy", "rx", "ry", ...PRESENTATION],
    text: ["x", "y", "text-anchor", "font-family", "font-size", "font-weight", "font-style", "xml:space", ...PRESENTATION],
    title: [],
    defs: [],
};
const ALLOWED = Object.fromEntries(Object.entries(ATTRIBUTES).map(([el, attrs]) => [el, new Set(attrs)]));
const NUMERIC = new Set(["x", "y", "x1", "y1", "x2", "y2", "width", "height", "rx", "ry", "cx", "cy", "r",
    "points", "d", "viewBox", "transform", "font-size", "stroke-width", "stroke-miterlimit", "opacity"]);
const ALLOWED_NAMESPACES = new Set(["http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"]);

function quoted(text) {
    return JSON.stringify(text.length > 40 ? text.slice(0, 40) + "…" : text);
}

/** Tag-by-tag allowlist check. Returns a list of problems. */
function structureProblems(text) {
    const problems = new Set();
    const ids = new Map();
    const refs = [];
    const tagRe = /<(\/?)([A-Za-z][\w:.-]*)([^<>]*?)(\/?)>/g;
    let last = 0;
    for (const m of text.matchAll(tagRe)) {
        if (text.slice(last, m.index).includes("<")) problems.add("unparsed markup");
        last = m.index + m[0].length;
        const [, closing, name, attrText] = m;
        if (!ELEMENTS.has(name)) {
            problems.add(`element <${name}> not allowed`);
            continue;
        }
        if (closing) continue;
        const allowed = ALLOWED[name];
        const attrRe = /\s+([A-Za-z_:][\w:.-]*)="([^"]*)"/y;
        let i = 0;
        for (;;) {
            attrRe.lastIndex = i;
            const a = attrRe.exec(attrText);
            if (!a) break;
            i = attrRe.lastIndex;
            const [, attr, value] = a;
            if (!allowed.has(attr)) {
                problems.add(`attribute ${attr} not allowed on <${name}>`);
                continue;
            }
            if ((attr === "xmlns" || attr === "xmlns:xlink") && !ALLOWED_NAMESPACES.has(value)) problems.add(`namespace ${quoted(value)}`);
            if (NUMERIC.has(attr) && /nan|infinity/i.test(value)) problems.add(`non-finite ${attr} on <${name}>`);
            if (attr === "id") {
                if (!/^[A-Za-z][A-Za-z0-9_-]*$/.test(value)) problems.add(`invalid id ${quoted(value)}`);
                else if (ids.has(value)) problems.add(`duplicate id ${quoted(value)}`);
                ids.set(value, name);
            }
            if (attr === "href" || attr === "xlink:href") refs.push(value);
        }
        if (attrText.slice(i).replace(/\s*\/?\s*$/, "").length) problems.add(`unparsed attributes on <${name}>`);
    }
    if (text.slice(last).includes("<")) problems.add("unparsed markup");
    for (const ref of refs) {
        if (!/^#[A-Za-z][A-Za-z0-9_-]*$/.test(ref)) problems.add(`non-local reference ${quoted(ref)}`);
        else if (!ids.has(ref.slice(1))) problems.add(`unresolved reference ${quoted(ref)}`);
    }
    return [...problems];
}

/**
 * @param {string} text  a complete SVG document, or an icon's inner fragment
 * @param {{ fragment?: boolean }} [options]  fragment: skip reference resolution (icons have no ids)
 */
export function findSvgProblems(text, { fragment = false } = {}) {
    const problems = FORBIDDEN.filter(([re]) => re.test(text)).map(([, what]) => what);
    // Namespace declarations are the only place an absolute URL may appear.
    const withoutXmlns = text.replace(/\sxmlns(?::[a-z]+)?="[^"]*"/g, "");
    if (/https?:\/\//i.test(withoutXmlns)) problems.push("absolute URL");
    const structural = structureProblems(text);
    problems.push(...(fragment ? structural.filter((p) => !p.startsWith("unresolved reference")) : structural));
    return problems;
}

export function assertSafeSvgFragment(text, where) {
    const problems = findSvgProblems(text, { fragment: true });
    if (problems.length) throw new Error(`Unsafe SVG in ${where}: ${problems.join(", ")}`);
}
