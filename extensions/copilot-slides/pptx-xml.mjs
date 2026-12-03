import { t } from "./i18n.mjs";

const limits = Object.freeze({ partBytes: 2_000_000, depth: 64, attributes: 128, partUnits: 32_000, totalUnits: 200_000 });
const complex = () => new Error(t("The PPTX XML exceeds the import complexity limit."));
const invalid = (path) => new Error(t("Invalid XML: {path}", { path: path.slice(0, 200) }));

// Linear structural preflight without a tree or token list. Count
// element, attribute, text, reference and miscellaneous nodes conservatively;
// leave names, namespaces, well-formedness and entity decoding to the parser.
function measure(source, path, max, available) {
    let units = 0, depth = 0, i = 0;
    const charge = () => { if (++units > available) throw complex(); };
    while (i < source.length) {
        if (source[i] !== "<") {
            charge();
            do { if (source[i++] === "&") charge(); } while (i < source.length && source[i] !== "<");
            continue;
        }
        const terminator = source.startsWith("<!--", i) ? "-->" : source.startsWith("<![CDATA[", i) ? "]]>" :
            source.startsWith("<?", i) ? "?>" : null;
        if (terminator) {
            charge();
            const start = i + (terminator === "-->" ? 4 : terminator === "]]>" ? 9 : 2);
            const end = source.indexOf(terminator, start);
            if (end < 0) throw invalid(path);
            i = end + terminator.length;
            continue;
        }
        // DTDs (and therefore custom entities/default attributes) are never processed.
        if (source.startsWith("<!", i)) throw new Error(t("XML containing a DTD can't be imported."));
        const closing = source[++i] === "/";
        if (!closing) {
            charge();
            if (++depth > max.depth) throw complex();
        }
        let quote = "", attributes = 0;
        for (; i < source.length; i++) {
            const c = source[i];
            if (c === "<") throw invalid(path);
            if (c === "&") charge();
            if (quote) { if (c === quote) quote = ""; continue; }
            if (c === ">") break;
            if (c === "'" || c === '"') quote = c;
            if (c === "=") {
                charge();
                if (++attributes > max.attributes) throw complex();
            }
        }
        if (i === source.length) throw invalid(path);
        if (closing || source[i - 1] === "/") { if (--depth < 0) throw invalid(path); }
        i++;
    }
    if (depth !== 0) throw invalid(path);
    return units;
}

export function createXmlReader(zip, Parser, overrides) {
    const max = { ...limits, ...overrides }, cache = new Map();
    const decoder = new TextDecoder("utf-8", { fatal: true });
    let remaining = max.totalUnits;
    return async (path, optional = false) => {
        const entry = zip.entry(path);
        if (!entry) {
            if (optional) return null;
            throw new Error(t("A required PPTX file is missing: {path}", { path: path.slice(0, 200) }));
        }
        // The archive independently checks real output against this declared size.
        if (entry.size > max.partBytes) throw new Error(t("A PPTX XML part exceeds the size limit."));
        const bytes = await zip.read(path); // charges logical bytes even on cache hits
        let part = cache.get(path);
        if (part) {
            if (part.units > remaining) throw complex();
            remaining -= part.units;
        } else {
            let source;
            try { source = decoder.decode(bytes); } catch { throw invalid(path); }
            const units = measure(source, path, max, Math.min(max.partUnits, remaining));
            remaining -= units;
            let doc;
            try { doc = new Parser().parseFromString(source, "application/xml"); } catch { throw invalid(path); }
            if (!doc?.documentElement || doc.documentElement.localName === "parsererror") throw invalid(path);
            cache.set(path, part = { units, doc });
        }
        return part.doc;
    };
}

// Looking up a placeholder, for example, can revisit the same tree many times
// without rereading its ZIP part. Meter actual visits and short-circuit first().
export function createXmlQueries(visits = 2_000_000, textChars = 20_000_000) {
    function* elements(root, deep) {
        let node = root?.firstChild;
        while (node) {
            if (--visits < 0) throw complex();
            if (node.nodeType === 1) yield node;
            if (deep && node.firstChild) { node = node.firstChild; continue; }
            while (node !== root && !node.nextSibling) node = node.parentNode;
            node = node === root ? null : node.nextSibling;
        }
    }
    const find = (root, name, deep) => {
        for (const node of elements(root, deep)) if (node.localName === name) return node;
    };
    const all = (root, name) => {
        const found = [];
        for (const node of elements(root, true)) if (node.localName === name) found.push(node);
        return found;
    };
    const children = (root) => [...elements(root, false)];
    function text(root) {
        const chunks = [];
        const append = (value) => {
            if (value.length > textChars) throw complex();
            textChars -= value.length;
            chunks.push(value);
        };
        let firstParagraph = true;
        for (const p of all(root, "p")) {
            if (!firstParagraph) append("\n");
            firstParagraph = false;
            for (const part of children(p)) {
                if (part.localName === "br") append("\n");
                else for (const leaf of all(part, "t")) append(leaf.textContent);
            }
        }
        return chunks.join("");
    }
    return { all, children, text, first: (root, name) => find(root, name, true), direct: (root, name) => find(root, name, false) };
}
