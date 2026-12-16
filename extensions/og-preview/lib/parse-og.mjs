// OpenGraph / Twitter / meta-tag parser built on a linear HTML tokenizer. No external deps.
// Produces resolved preview fields, ordered + grouped raw tags, and diagnostics.

import { LEGACY_ENTITIES, NAMED_ENTITIES } from "./html-entities.mjs";

const ENTITY_RE = /&(?:#[xX]([0-9a-fA-F]+);?|#(\d+);?|([A-Za-z][A-Za-z0-9]{0,40})(;?))/g;

const LEGACY_MAX = 6;

/**
 * Decode character references as an HTML parser would. Numeric references may
 * omit the semicolon; so may legacy named ones, except in an attribute value
 * where the next character is alphanumeric or `=`.
 */
export function decodeEntities(input, { attribute = false } = {}) {
    if (!input) return input;
    const text = String(input);
    return text.replace(ENTITY_RE, (match, hex, dec, name, semi, offset) => {
        if (hex) return codePoint(hex, 16);
        if (dec) return codePoint(dec, 10);
        if (semi && NAMED_ENTITIES.has(name)) return NAMED_ENTITIES.get(name);
        for (let len = Math.min(LEGACY_MAX, name.length); len > 1; len -= 1) {
            const legacy = name.slice(0, len);
            if (!LEGACY_ENTITIES.has(legacy)) continue;
            const next = len < name.length ? name[len] : semi || text.charAt(offset + match.length);
            if (attribute && /[A-Za-z0-9=]/.test(next)) return match;
            return NAMED_ENTITIES.get(legacy) + match.slice(1 + len);
        }
        return match;
    });
}

// HTML's numeric character reference rules: C1 controls are read as
// windows-1252, and NUL, surrogates, and out-of-range values become U+FFFD.
// https://html.spec.whatwg.org/multipage/parsing.html#numeric-character-reference-end-state
const C1_REPLACEMENTS = new Map([
    [0x80, 0x20ac], [0x82, 0x201a], [0x83, 0x0192], [0x84, 0x201e], [0x85, 0x2026], [0x86, 0x2020],
    [0x87, 0x2021], [0x88, 0x02c6], [0x89, 0x2030], [0x8a, 0x0160], [0x8b, 0x2039], [0x8c, 0x0152],
    [0x8e, 0x017d], [0x91, 0x2018], [0x92, 0x2019], [0x93, 0x201c], [0x94, 0x201d], [0x95, 0x2022],
    [0x96, 0x2013], [0x97, 0x2014], [0x98, 0x02dc], [0x99, 0x2122], [0x9a, 0x0161], [0x9b, 0x203a],
    [0x9c, 0x0153], [0x9e, 0x017e], [0x9f, 0x0178],
]);

function codePoint(digits, radix) {
    const trimmed = digits.replace(/^0+/, "");
    // Anything longer than 8 significant digits is past U+10FFFF in either radix.
    const cp = trimmed.length > 8 ? Infinity : parseInt(trimmed || "0", radix);
    if (cp === 0 || cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff)) return "\uFFFD";
    return String.fromCodePoint(C1_REPLACEMENTS.get(cp) ?? cp);
}

// Elements whose contents are text, not markup. `noscript` is parsed as markup,
// matching how crawlers without scripting read it.
const RAW_TEXT = new Set(["script", "style", "textarea", "title", "xmp", "iframe", "noembed", "noframes", "plaintext"]);
const NAME_CHAR = /[A-Za-z0-9:_-]/;
const SPACE = /[\s/]/;

function readAttrs(html, i, attrs) {
    // Reads attributes starting at `i` and returns the index just past `>`, or
    // -1 when the tag never closes. Quoted values may contain `>`.
    const n = html.length;
    while (i < n) {
        const ch = html[i];
        if (ch === ">") return i + 1;
        if (SPACE.test(ch)) {
            i += 1;
            continue;
        }
        let nameEnd = i;
        while (nameEnd < n && !/[\s/>=]/.test(html[nameEnd])) nameEnd += 1;
        const name = html.slice(i, nameEnd).toLowerCase();
        i = nameEnd;
        while (i < n && /\s/.test(html[i])) i += 1;
        let value = "";
        if (html[i] === "=") {
            i += 1;
            while (i < n && /\s/.test(html[i])) i += 1;
            const quote = html[i];
            if (quote === '"' || quote === "'") {
                const close = html.indexOf(quote, i + 1);
                if (close === -1) return -1;
                value = html.slice(i + 1, close);
                i = close + 1;
            } else {
                let valueEnd = i;
                while (valueEnd < n && !/[\s>]/.test(html[valueEnd])) valueEnd += 1;
                value = html.slice(i, valueEnd);
                i = valueEnd;
            }
        }
        if (name && !(name in attrs)) attrs[name] = decodeEntities(value, { attribute: true });
    }
    return -1;
}

/**
 * Single forward pass over an HTML document. Every character is examined a
 * bounded number of times, comments and raw-text contents are skipped, and an
 * unterminated construct ends the scan instead of being rescanned.
 * Yields { type: "start", name, attrs, start, end, text?, closed? } and
 * { type: "end", name, start, end }. Raw-text elements carry their `text`.
 */
/**
 * Index just past the comment that starts at `i` (`<!--`), or -1 when it never
 * closes. Matches the HTML parser: `<!-->` and `<!--->` close immediately, and
 * `--!>` closes like `-->`.
 */
export function commentEnd(html, i) {
    const body = i + 4;
    if (html.startsWith(">", body)) return body + 1;
    if (html.startsWith("->", body)) return body + 2;
    // One forward scan for either terminator keeps comment-heavy pages linear.
    for (let j = html.indexOf("--", body); j !== -1; j = html.indexOf("--", j + 1)) {
        if (html.startsWith(">", j + 2)) return j + 3;
        if (html.startsWith("!>", j + 2)) return j + 4;
    }
    return -1;
}

export function* tokenize(html) {
    const n = html.length;
    let i = 0;
    while (i < n) {
        const lt = html.indexOf("<", i);
        if (lt === -1) return;
        i = lt;
        const next = html[i + 1];
        if (html.startsWith("<!--", i)) {
            const close = commentEnd(html, i);
            if (close === -1) return;
            i = close;
        } else if (next === "!" || next === "?") {
            const close = html.indexOf(">", i + 2);
            if (close === -1) return;
            i = close + 1;
        } else if (next === "/" && /[A-Za-z]/.test(html[i + 2] || "")) {
            let nameEnd = i + 2;
            while (nameEnd < n && NAME_CHAR.test(html[nameEnd])) nameEnd += 1;
            const close = html.indexOf(">", nameEnd);
            if (close === -1) return;
            yield { type: "end", name: html.slice(i + 2, nameEnd).toLowerCase(), start: i, end: close + 1 };
            i = close + 1;
        } else if (/[A-Za-z]/.test(next || "")) {
            let nameEnd = i + 1;
            while (nameEnd < n && NAME_CHAR.test(html[nameEnd])) nameEnd += 1;
            const name = html.slice(i + 1, nameEnd).toLowerCase();
            const attrs = {};
            const end = readAttrs(html, nameEnd, attrs);
            if (end === -1) return;
            const token = { type: "start", name, attrs, start: i, end };
            i = end;
            if (RAW_TEXT.has(name)) {
                if (name === "plaintext") {
                    token.text = html.slice(end);
                    yield token;
                    return;
                }
                const closeRe = new RegExp(`</${name}(?=[\\s/>])`, "gi");
                closeRe.lastIndex = end;
                const close = closeRe.exec(html);
                const textEnd = close ? close.index : n;
                token.text = html.slice(end, textEnd);
                token.closed = !!close;
                yield token;
                if (!close) return;
                i = textEnd;
            } else {
                yield token;
            }
        } else {
            i += 1;
        }
    }
}
// Absolute HTTP(S) URL for a page-controlled value, or "" for other schemes.
function httpUrl(value, baseUrl) {
    if (!value) return "";
    try {
        const url = new URL(String(value).trim(), baseUrl);
        return url.protocol === "http:" || url.protocol === "https:" ? url.toString() : "";
    } catch {
        return "";
    }
}

function resolveUrl(value, baseUrl) {
    if (!value) return "";
    try {
        return new URL(value, baseUrl).toString();
    } catch {
        return value;
    }
}

// Caps keep the parse result (and the prompt payload built from it) bounded on
// pathological pages. Whichever list was cut is named in the result's `capped`.
const MAX_ALTERNATES = 50;
const MAX_H1 = 5;
const MAX_H1_SCAN = 50;
const MAX_H1_CHARS = 200;
const MAX_JSON_LD_BLOCKS = 10;
const MAX_JSON_LD_CHARS = 6000;
const MAX_JSON_LD_TOTAL_CHARS = 20000;
const MAX_JSON_LD_DEPTH = 8;
const MAX_JSON_LD_TYPES = 20;
const MAX_META_TAGS = 2000;
const MAX_LINK_TAGS = 1000;
const MAX_MICRODATA = 50;
// Resolved link URLs repeat the page's base, so their length is bounded too.
const MAX_LINK_URL_CHARS = 2048;
const MAX_LINK_URL_TOTAL_CHARS = 256 * 1024;

const hasToken = (value, token) => new RegExp(`(?:^|\\s)${token}(?:\\s|$)`).test(value);

// Plain text of an HTML fragment: tags dropped, entities decoded, whitespace collapsed.
function fragmentText(fragment) {
    return decodeEntities(fragment.replace(/<[^>]*>/g, " ")).replace(/\s+/g, " ").trim();
}

// One pass over the document collects everything the parser needs.
// Template contents are inert, so nothing inside a <template> is page metadata.
// Meta and link entries are capped while collecting so a tag-heavy page can't
// build an unbounded list before the downstream limits apply.
function collect(html, capped) {
    const out = { metas: [], links: [], htmlAttrs: null, baseHref: null, title: null, h1: [], h1Seen: 0, jsonLd: [] };
    let h1Start = -1;
    let templateDepth = 0;
    for (const token of tokenize(html)) {
        if (token.name === "template") {
            if (token.type === "start") templateDepth += 1;
            else if (templateDepth > 0) templateDepth -= 1;
            continue;
        }
        if (templateDepth > 0) continue;
        if (token.type === "end") {
            if (token.name === "h1" && h1Start !== -1) {
                out.h1.push(html.slice(h1Start, Math.min(token.start, h1Start + 4000)));
                h1Start = -1;
            }
            continue;
        }
        switch (token.name) {
            case "meta":
                if (out.metas.length < MAX_META_TAGS) out.metas.push(token.attrs);
                else capped.add("metaTags");
                break;
            case "link":
                if (out.links.length < MAX_LINK_TAGS) out.links.push(token.attrs);
                else capped.add("linkTags");
                break;
            case "base":
                if (out.baseHref === null && token.attrs.href) out.baseHref = token.attrs.href;
                break;
            case "html":
                out.htmlAttrs ??= token.attrs;
                break;
            case "title":
                if (token.closed) out.title ??= token.text;
                break;
            case "h1":
                out.h1Seen += 1;
                if (out.h1Seen <= MAX_H1_SCAN) h1Start = token.end;
                break;
            case "script":
                if (token.closed && /^\s*application\/ld\+json\s*$/i.test(token.attrs.type || "")) out.jsonLd.push(token.text);
                break;
        }
    }
    return out;
}

function extractH1(fragments, capped) {
    const out = [];
    for (const fragment of fragments) {
        if (out.length >= MAX_H1) {
            capped.add("h1");
            break;
        }
        const text = fragmentText(fragment);
        if (text.length > MAX_H1_CHARS) capped.add("h1");
        out.push(text.length > MAX_H1_CHARS ? `${text.slice(0, MAX_H1_CHARS)}…` : text);
    }
    return out;
}
function jsonLdTypes(node, depth = 0) {
    if (!node || typeof node !== "object" || depth > 4) return [];
    if (Array.isArray(node)) return node.flatMap((child) => jsonLdTypes(child, depth + 1));
    const own = [].concat(node["@type"] ?? []).filter((t) => typeof t === "string");
    return own.concat(jsonLdTypes(node["@graph"], depth + 1));
}

// True when a parsed value nests deeper than `limit`. An explicit stack that
// stops at the first violation keeps a hostile document from costing more than
// one pass, and pretty-printing nested data grows with the square of its depth,
// so deep blocks must never reach a stringify.
function nestsDeeperThan(value, limit) {
    const stack = [[value, 1]];
    while (stack.length) {
        const [node, depth] = stack.pop();
        if (!node || typeof node !== "object") continue;
        if (depth > limit) return true;
        for (const child of Object.values(node)) stack.push([child, depth + 1]);
    }
    return false;
}

// JSON-LD blocks with their schema.org types. `data` is attached only to valid
// blocks that are small, shallow, and fit the total budget; any other valid block
// is flagged `dataOmitted` and named in `capped`. Invalid JSON never echoes a
// snippet back.
function extractJsonLd(blocks, capped) {
    const out = [];
    let budget = MAX_JSON_LD_TOTAL_CHARS;
    for (const block of blocks) {
        if (out.length >= MAX_JSON_LD_BLOCKS) {
            capped.add("structuredData");
            break;
        }        const text = block.trim();
        let node;
        let valid = true;
        try {
            node = JSON.parse(text);
        } catch {
            valid = false;
        }
        const entry = {
            types: valid ? [...new Set(jsonLdTypes(node))].slice(0, MAX_JSON_LD_TYPES) : [],
            valid,
            size: text.length,
        };
        if (valid) {
            if (text.length <= Math.min(MAX_JSON_LD_CHARS, budget) && !nestsDeeperThan(node, MAX_JSON_LD_DEPTH)) {
                entry.data = node;
                budget -= text.length;
            } else {
                entry.dataOmitted = true;
                capped.add("structuredData");
            }
        }
        out.push(entry);
    }
    return out;
}

// GitHub path segments that are never a real "owner" (site pages, product
// areas, etc.). Used to filter false positives when sniffing a repo link.
const GH_RESERVED_OWNERS = new Set([
    "about", "account", "admin", "apps", "assets", "blog", "business", "careers",
    "cdn", "collections", "contact", "customer-stories", "dashboard", "enterprise",
    "events", "explore", "features", "fluidicon", "home", "join", "login",
    "logout", "marketplace", "mobile", "new", "notifications", "open-source", "orgs",
    "personal", "pricing", "pulls", "readme", "search", "security", "sessions",
    "settings", "showcases", "signup", "site", "sponsors", "stars", "team", "teams",
    "topics", "trending", "user", "users", "watching", "wiki", "codespaces", "copilot",
]);

function scoreRepoPath(rest) {
    // "Edit this page" links are the strongest signal that a repo builds THIS
    // page; blob/tree/raw and commit links are next; issue/release links weakest.
    if (/^\/edit\//i.test(rest)) return 100;
    if (/^\/(?:blob|tree|raw|blame)\//i.test(rest)) return 60;
    if (/^\/(?:commit|commits)\b/i.test(rest)) return 40;
    if (/^\/(?:releases|tags|issues|pull|pulls|wiki|actions|discussions|graphs|network)\b/i.test(rest)) return 8;
    return 4; // bare repo link
}

// A backward scan instead of an end-anchored regex, which rescans long
// punctuation runs from every starting position.
function trimTrailingPunctuation(value) {
    let end = value.length;
    while (end > 0 && (value[end - 1] === "." || value[end - 1] === "-" || value[end - 1] === "_")) end -= 1;
    return value.slice(0, end);
}

function addRepoCandidate(scores, owner, repo, score) {
    if (!owner || !repo) return;
    owner = owner.trim();
    repo = trimTrailingPunctuation(repo.replace(/\.git$/i, "")).trim();
    if (!owner || !repo) return;
    if (GH_RESERVED_OWNERS.has(owner.toLowerCase())) return;
    if (/^(?:sponsors|apps|orgs|followers|following)$/i.test(repo)) return;
    const key = `${owner}/${repo}`;
    const cur = scores.get(key) || { owner, repo, score: 0, hits: 0 };
    cur.score += score;
    cur.hits += 1;
    scores.set(key, cur);
}

/**
 * Best-effort detection of the GitHub source repository for a page by scanning
 * its full HTML for repo links (not just OpenGraph tags). "Edit this page",
 * blob/tree, and commit links are the strongest signals for the repo that
 * actually builds the page.
 * @param {string} html
 * @returns {{ owner: string, repo: string, slug: string, url: string } | null}
 */
export function detectRepository(html) {
    if (!html) return null;
    const scores = new Map();
    const ghRe = /(?<![\w.-])(?:www\.)?github\.com\/([A-Za-z0-9][A-Za-z0-9-]{0,38})\/([A-Za-z0-9._-]+)((?:\/[^\s"'<>)]*)?)/gi;
    let m;
    while ((m = ghRe.exec(html)) !== null) {
        addRepoCandidate(scores, m[1], m[2], scoreRepoPath(m[3] || ""));
    }
    // raw.githubusercontent.com/<owner>/<repo>/<ref>/... — treat like a blob link.
    const rawRe = /(?<![\w.-])raw\.githubusercontent\.com\/([A-Za-z0-9][A-Za-z0-9-]{0,38})\/([A-Za-z0-9._-]+)\//gi;
    while ((m = rawRe.exec(html)) !== null) {
        addRepoCandidate(scores, m[1], m[2], 60);
    }
    if (scores.size === 0) return null;
    let best = null;
    for (const v of scores.values()) {
        if (!best || v.score > best.score || (v.score === best.score && v.hits > best.hits)) {
            best = v;
        }
    }
    if (!best) return null;
    const slug = `${best.owner}/${best.repo}`;
    return { owner: best.owner, repo: best.repo, slug, url: `https://github.com/${slug}` };
}

/**
 * Parse OpenGraph and related metadata out of an HTML document.
 * @param {string} html
 * @param {string} baseUrl - the (final) URL the HTML was fetched from
 */
export function parseMetadata(html, baseUrl) {
    const all = []; // ordered { key, value }
    const microdata = []; // item-level itemprop values, kept apart from page metadata
    const capped = new Set();
    const doc = collect(html, capped);
    // Relative declared URLs resolve against the document's first <base href>;
    // requestedUrl and hostname still describe the fetched URL.
    const docBase = httpUrl(doc.baseHref, baseUrl) || baseUrl;

    for (const a of doc.metas) {
        if (a.charset) {
            all.push({ key: "charset", value: a.charset });
            continue;
        }
        if (typeof a.content !== "string") continue;
        const key = a.property || a.name;
        if (key) {
            all.push({ key: key.toLowerCase().trim(), value: a.content });
        } else if (a.itemprop) {
            if (microdata.length < MAX_MICRODATA) microdata.push({ key: a.itemprop.toLowerCase().trim(), value: a.content });
            else capped.add("microdata");
        }
    }

    // <title>
    const htmlTitle = doc.title ? decodeEntities(doc.title).replace(/\s+/g, " ").trim() : "";

    // <link> tags: icons, canonical + alternates (hreflang, feeds)
    let canonical = "";
    const icons = [];
    const alternates = [];
    let linkUrlChars = 0;
    // A resolved URL kept for icons/alternates, or null once a limit is hit.
    const keepUrl = (href, list) => {
        const url = resolveUrl(href, docBase);
        if (url.length > MAX_LINK_URL_CHARS || linkUrlChars + url.length > MAX_LINK_URL_TOTAL_CHARS) {
            capped.add(list);
            return null;
        }
        linkUrlChars += url.length;
        return url;
    };
    for (const a of doc.links) {
        const rel = (a.rel || "").toLowerCase();
        if (!rel || !a.href) continue;
        if (hasToken(rel, "canonical") && !canonical) canonical = httpUrl(a.href, docBase);
        if (rel.includes("icon")) {
            const href = keepUrl(a.href, "icons");
            if (href !== null) icons.push({ rel, href, sizes: a.sizes || "" });
        }
        if (hasToken(rel, "alternate") && !hasToken(rel, "stylesheet")) {
            if (alternates.length < MAX_ALTERNATES) {
                const href = keepUrl(a.href, "alternates");
                if (href !== null) alternates.push({ hreflang: a.hreflang || "", type: a.type || "", href });
            } else {
                capped.add("alternates");
            }
        }
    }

    const htmlAttrs = doc.htmlAttrs || {};
    const lang = (htmlAttrs.lang || htmlAttrs["xml:lang"] || "").trim();
    const h1 = extractH1(doc.h1, capped);
    const structuredData = extractJsonLd(doc.jsonLd, capped);

    const first = (k) => {
        const f = all.find((x) => x.key === k.toLowerCase());
        return f ? f.value : "";
    };

    const ogImage = selectOgImage(all);
    const ogImageRaw = ogImage.secure_url || ogImage.url || ogImage.image;
    const twImageRaw = first("twitter:image") || first("twitter:image:src");

    let hostname = "";
    try {
        hostname = new URL(baseUrl).hostname;
    } catch {
        hostname = baseUrl;
    }

    const image = resolveUrl(ogImageRaw || twImageRaw, docBase);
    const favicon =
        icons.find((i) => i.rel.includes("apple-touch"))?.href ||
        icons.find((i) => i.rel === "icon" || i.rel.includes("shortcut"))?.href ||
        icons[0]?.href ||
        resolveUrl("/favicon.ico", baseUrl);

    const resolved = {
        title: first("og:title") || first("twitter:title") || htmlTitle,
        description:
            first("og:description") ||
            first("twitter:description") ||
            first("description"),
        image,
        imageAlt: ogImage.alt || first("twitter:image:alt"),
        siteName: first("og:site_name"),
        hostname,
        url: httpUrl(first("og:url"), docBase) || canonical || baseUrl,
        type: first("og:type"),
        locale: first("og:locale"),
        themeColor: first("theme-color"),
        favicon,
        twitterCard: first("twitter:card"),
        twitterSite: first("twitter:site"),
        twitterCreator: first("twitter:creator"),
    };
    // X/Twitter reads its own tags first and falls back to OpenGraph.
    resolved.twitter = {
        title: first("twitter:title") || first("og:title") || htmlTitle,
        description:
            first("twitter:description") ||
            first("og:description") ||
            first("description"),
        image: resolveUrl(twImageRaw || ogImageRaw, docBase),
        imageAlt: first("twitter:image:alt") || ogImage.alt,
    };

    // Grouped raw view
    const groups = { openGraph: [], twitter: [], other: [] };
    for (const item of all) {
        if (item.key.startsWith("og:")) groups.openGraph.push(item);
        else if (item.key.startsWith("twitter:")) groups.twitter.push(item);
        else groups.other.push(item);
    }

    const hasImage = !!ogImageRaw;
    const imgAlt = ogImage.alt;
    const imgWidth = ogImage.width;
    const imgHeight = ogImage.height;
    const imgType = ogImage.type;
    const imgSecure = ogImage.secure_url;
    const isHttpsImage = /^https:\/\//i.test(image);

    const diagnostics = [
        check("og:title", !!first("og:title"), "required", "Primary title shown in shares."),
        check("og:type", !!first("og:type"), "required", "e.g. website, article, video."),
        check("og:image", !!ogImageRaw, "required", "The preview image. ~1200×630 recommended."),
        check("og:url", !!first("og:url"), "required", "Canonical URL of the object."),
        check("og:description", !!first("og:description"), "recommended", "Short summary (<200 chars)."),
        check("og:site_name", !!resolved.siteName, "optional", "Human-readable site name."),
        check("og:locale", !!resolved.locale, "optional", "Content locale, e.g. en_US (defaults to en_US)."),
        check("twitter:card", !!resolved.twitterCard, "recommended", "Controls X/Twitter card layout."),
        check(
            "Absolute og:image URL",
            // The root declaration, not a secure_url alternative that may hide a relative one.
            /^\s*https?:\/\//i.test(ogImage.url || ogImage.image || ogImageRaw),
            "recommended",
            "Crawlers require absolute image URLs.",
        ),
    ];

    // Structured og:image sub-properties only matter when an og:image exists —
    // otherwise the required og:image failure already covers it.
    if (hasImage) {
        diagnostics.push(
            check(
                "og:image:alt",
                !!imgAlt,
                "recommended",
                "Alt text describing the image — ogp.me recommends it whenever og:image is set.",
            ),
            check(
                "og:image dimensions",
                !!imgWidth && !!imgHeight,
                "recommended",
                imgWidth && imgHeight
                    ? `Declared ${imgWidth}×${imgHeight} — lets platforms render the card before fetching the image.`
                    : "Add og:image:width and og:image:height so platforms size the card instantly.",
            ),
            check(
                "og:image:type",
                !!imgType,
                "optional",
                imgType ? `MIME type ${imgType}.` : "MIME type of the image, e.g. image/png.",
            ),
            check(
                "og:image:secure_url",
                isHttpsImage || !!imgSecure,
                "optional",
                isHttpsImage
                    ? "Preview image is served over HTTPS."
                    : "og:image is HTTP — add an HTTPS og:image:secure_url.",
            ),
        );
    }

    diagnostics.push(
        check(
            "Description length OK",
            !resolved.description || resolved.description.length <= 300,
            "optional",
            `Description is ${resolved.description.length} chars.`,
        ),
    );

    return {
        requestedUrl: baseUrl,
        resolved,
        raw: all,
        groups,
        icons,
        diagnostics,
        htmlTitle,
        tagCount: all.length,
        repository: detectRepository(html),
        canonical,
        lang,
        h1,
        alternates,
        structuredData,
        microdata,
        capped: [...capped],
    };
}

const OG_IMAGE_PROPS = new Set(["secure_url", "alt", "width", "height", "type"]);

// Open Graph structured properties belong to the preceding root tag
// (https://ogp.me/#array), so image tags are grouped in document order and the
// first group is used as a whole. og:image and og:image:url are equivalent
// roots: a second root opens a new group unless it repeats the current URL.
function selectOgImage(tags) {
    let group = null;
    const rootTaken = (value) =>
        group && [group.image, group.url].some((root) => root !== undefined && root !== value);
    for (const { key, value } of tags) {
        if (key === "og:image") {
            if (rootTaken(value) || group?.image !== undefined) break;
            group ??= {};
            group.image = value;
        } else if (key === "og:image:url") {
            if (rootTaken(value) || group?.url !== undefined) break;
            group ??= {};
            group.url = value;
        } else if (key.startsWith("og:image:")) {
            const prop = key.slice("og:image:".length);
            // Structured properties belong to a root tag; before one they are ignored.
            if (!OG_IMAGE_PROPS.has(prop) || !group) continue;
            group[prop] ??= value;
        }
    }
    const g = group ?? {};
    return {
        image: g.image ?? "",
        url: g.url ?? "",
        secure_url: g.secure_url ?? "",
        alt: g.alt ?? "",
        width: g.width ?? "",
        height: g.height ?? "",
        type: g.type ?? "",
    };
}

function check(id, ok, level, note) {
    return { id, ok, level, note };
}
