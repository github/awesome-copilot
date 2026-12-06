import { DEFAULT_THEME, MAX_DECK_BYTES, validateDeck } from "./model.mjs";
import { imageDimensions } from "./image-dimensions.mjs";
import { t } from "./i18n.mjs";
import { openPptxArchive } from "./pptx-archive.mjs";
import { importInWorker } from "./pptx-worker-channel.mjs";
import { createXmlQueries, createXmlReader } from "./pptx-xml.mjs";

const attr = (node, name) => node?.getAttribute(name);
const relId = (node, local) => node?.getAttributeNS("http://schemas.openxmlformats.org/officeDocument/2006/relationships", local);

function asBase64(bytes) {
    const pieces = [];
    // Non-final chunks must end on a 3-byte boundary for base64 concatenation.
    for (let i = 0; i < bytes.length; i += 24576) pieces.push(btoa(String.fromCharCode(...bytes.subarray(i, i + 24576))));
    return pieces.join("");
}

export async function readPowerPoint(buffer, Parser) {
    const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
    // A Window never parses a presentation, even if passed its native DOMParser.
    // The converter runs only in the dedicated worker or explicitly injected Node tests.
    if (typeof window !== "undefined" || !Parser) return importInWorker(bytes);
    const zip = openPptxArchive(bytes);
    const warnings = new Set();
    const warn = (message) => warnings.add(message);
    const xml = createXmlReader(zip, Parser);
    const { all, first, children, direct, text } = createXmlQueries();
    async function relationships(path) {
        const slash = path.lastIndexOf("/");
        const rel = await xml(`${path.slice(0, slash + 1)}_rels/${path.slice(slash + 1)}.rels`, true);
        const map = new Map();
        for (const node of all(rel, "Relationship")) {
            if (attr(node, "TargetMode") === "External") {
                warn(t("External links and external images were not fetched."));
                continue;
            }
            const target = attr(node, "Target");
            if (!target || target.includes("\\") || /^[a-z]+:/i.test(target)) throw new Error(t("A PPTX internal reference is invalid."));
            const parts = target.startsWith("/") ? [] : path.slice(0, slash).split("/");
            for (const part of target.split("/")) {
                if (part === "..") { if (!parts.length) throw new Error(t("A PPTX internal reference is out of range.")); parts.pop(); }
                else if (part && part !== ".") parts.push(part);
            }
            map.set(attr(node, "Id"), { path: parts.join("/"), type: attr(node, "Type")?.split("/").pop() });
        }
        return map;
    }
    const presentation = await xml("ppt/presentation.xml");
    const rels = await relationships("ppt/presentation.xml");
    const slidePaths = all(first(presentation, "sldIdLst"), "sldId").map((s) => rels.get(relId(s, "id"))?.path);
    if (slidePaths.some((path) => !path) || slidePaths.length > 60) throw new Error(t("A slide reference is invalid, or there are more than 60 slides."));
    const size = first(presentation, "sldSz"), cx = Number(attr(size, "cx")), cy = Number(attr(size, "cy"));
    if (!(cx > 0 && cy > 0)) throw new Error(t("The slide size is invalid."));
    if (Math.abs(cx / cy - 16 / 9) > .01) warn(t("Pages that are not 16:9 were converted to 1280×720. Check the aspect ratio."));
    let themeDoc;
    if (slidePaths[0]) {
        const slideRels = await relationships(slidePaths[0]);
        const layout = [...slideRels.values()].find((r) => r.type === "slideLayout");
        const master = layout && [...(await relationships(layout.path)).values()].find((r) => r.type === "slideMaster");
        const theme = master && [...(await relationships(master.path)).values()].find((r) => r.type === "theme");
        if (theme) themeDoc = await xml(theme.path);
    }
    themeDoc ||= await xml("ppt/theme/theme1.xml", true);
    if (!themeDoc) warn(t("The default colors and fonts were used because there is no theme."));
    if ([...zip.names].filter((path) => /^ppt\/theme\/theme\d+\.xml$/.test(path)).length > 1) warn(t("Multiple master themes were unified to the first slide's theme."));
    const colors = {};
    for (const node of children(first(themeDoc, "clrScheme"))) {
        const color = first(node, "srgbClr") || first(node, "sysClr");
        const hex = attr(color, "val") === "windowText" || attr(color, "lastClr") ? attr(color, "lastClr") : attr(color, "val");
        if (/^[0-9a-f]{6}$/i.test(hex)) colors[node.localName] = `#${hex}`;
    }
    const fontNode = first(themeDoc, "minorFont");
    const japanese = all(fontNode, "font").find((f) => attr(f, "script") === "Jpan");
    const latin = attr(first(fontNode, "latin"), "typeface");
    const eastAsian = attr(first(fontNode, "ea"), "typeface") || attr(japanese, "typeface");
    const faces = [...new Set([latin, eastAsian].map((face) => face?.trim()).filter(Boolean))];
    const font = faces.join(", ").length <= 100 ? faces.join(", ") : faces.find((face) => face.length <= 100);
    if (font !== faces.join(", ")) warn(t("The theme font list was shortened to fit the deck."));
    const theme = { ...DEFAULT_THEME, background: colors.lt1 || DEFAULT_THEME.background,
        foreground: colors.dk1 || DEFAULT_THEME.foreground, accent: colors.accent1 || DEFAULT_THEME.accent,
        fontFamily: font || DEFAULT_THEME.fontFamily };
    const colorOf = (node, fallback) => {
        if (["lumMod", "lumOff", "tint", "shade"].some((name) => all(node, name).length)) {
            warn(t("Color brightness transforms were not reproduced."));
        }
        const rgb = first(node, "srgbClr"), scheme = attr(first(node, "schemeClr"), "val");
        if (rgb && /^[0-9a-f]{6}$/i.test(attr(rgb, "val"))) return `#${attr(rgb, "val")}`;
        return colors[({ tx1: "dk1", bg1: "lt1", tx2: "dk2", bg2: "lt2" })[scheme] || scheme] || fallback;
    };
    const transformOf = (node) => direct(direct(node, "spPr"), "xfrm") || direct(node, "xfrm") || direct(direct(node, "grpSpPr"), "xfrm");
    const geometry = (sources, parent) => {
        const transforms = sources.map(transformOf).filter(Boolean);
        const off = transforms.map((t) => direct(t, "off")).find(Boolean), ext = transforms.map((t) => direct(t, "ext")).find(Boolean);
        const raw = [attr(off, "x"), attr(off, "y"), attr(ext, "cx"), attr(ext, "cy")];
        if (raw.some((v) => v === null || v === undefined || v === "" || !Number.isFinite(Number(v)))) return null;
        const values = raw.map(Number);
        const [x, y, w, h] = [values[0] * parent.sx + parent.tx, values[1] * parent.sy + parent.ty,
            values[2] * parent.sx, values[3] * parent.sy].map((n, i) => n * (i % 2 ? 720 / cy : 1280 / cx));
        if (x < 0 || y < 0 || w < 1 || h < 1 || x + w > 1280.1 || y + h > 720.1) return null;
        if (transforms.some((t) => Number(attr(t, "rot")))) warn(t("Rotated elements were imported without rotation."));
        if (transforms.some((t) => ["1", "true"].includes(attr(t, "flipH")) || ["1", "true"].includes(attr(t, "flipV")))) warn(t("Element flipping was not reproduced."));
        return { x, y, w: Math.min(w, 1280 - x), h: Math.min(h, 720 - y) };
    };
    const slides = [], readImage = createImportImageReader(zip);
    for (const [index, path] of slidePaths.entries()) {
        const doc = await xml(path), relations = await relationships(path), elements = [];
        const note = (message) => warn(t("Slide {n}: {message}", { n: index + 1, message }));
        const layoutRel = [...relations.values()].find((r) => r.type === "slideLayout");
        const layout = layoutRel && await xml(layoutRel.path), layoutRelations = layoutRel ? await relationships(layoutRel.path) : new Map();
        const masterRel = [...layoutRelations.values()].find((r) => r.type === "slideMaster");
        const master = masterRel && await xml(masterRel.path), masterRelations = masterRel ? await relationships(masterRel.path) : new Map();
        const placeholder = (node) => first(direct(node, "nvSpPr"), "ph");
        const matchPlaceholder = (node, source, byIndex) => {
            const ph = placeholder(node); if (!ph) return null;
            const candidates = children(first(source, "spTree")).filter((s) => placeholder(s));
            const type = attr(ph, "type") || "obj", key = attr(ph, "idx") || "0";
            return (byIndex && candidates.find((s) => (attr(placeholder(s), "idx") || "0") === key)) ||
                candidates.find((s) => (attr(placeholder(s), "type") || "obj") === type);
        };
        const inherited = (node) => {
            const layoutShape = matchPlaceholder(node, layout, true);
            return [node, layoutShape, matchPlaceholder(layoutShape || node, master, false)].filter(Boolean);
        };
        const slideTargets = new Map(), identity = { sx: 1, sy: 1, tx: 0, ty: 0 };
        const transition = first(doc, "transition");
        if (transition && !first(transition, "fade")) note(t("Transitions other than fade were not imported."));
        const checkRoom = () => {
            if (elements.length >= 80) throw new Error(t("Slide {n} has more than the limit of 80 elements.", { n: index + 1 }));
        };
        const add = (e) => {
            checkRoom();
            elements.push({ id: `element-${elements.length + 1}`, text: "", fontSize: 32, color: theme.foreground, ...e });
        };
        async function visit(node, sourceRelations, parent = identity, fromSlide = false, depth = 0) {
            if (["nvGrpSpPr", "grpSpPr"].includes(node.localName) || (!fromSlide && placeholder(node))) return;
            if (["1", "true"].includes(attr(first(node, "cNvPr"), "hidden"))) return;
            const start = elements.length;
            if (node.localName === "grpSp") {
                if (depth >= 16) { note(t("Groups nested deeper than 16 levels were skipped.")); return; }
                const transform = transformOf(node), off = direct(transform, "off"), ext = direct(transform, "ext"),
                    childOff = direct(transform, "chOff"), childExt = direct(transform, "chExt");
                const raw = [attr(off, "x"), attr(off, "y"), attr(ext, "cx"), attr(ext, "cy"),
                    attr(childOff, "x"), attr(childOff, "y"), attr(childExt, "cx"), attr(childExt, "cy")];
                if (raw.some((v) => v === null || v === undefined || v === "" || !Number.isFinite(Number(v)))) {
                    note(t("Groups with unreadable coordinates were skipped.")); return;
                }
                const [x, y, w, h, ox, oy, cw, ch] = raw.map(Number);
                if (w <= 0 || h <= 0 || cw <= 0 || ch <= 0) { note(t("Groups with an invalid size were skipped.")); return; }
                const scale = { sx: parent.sx * w / cw, sy: parent.sy * h / ch,
                    tx: parent.tx + parent.sx * (x - ox * w / cw), ty: parent.ty + parent.sy * (y - oy * h / ch) };
                if (Number(attr(transform, "rot")) || ["flipH", "flipV"].some((key) => ["1", "true"].includes(attr(transform, key)))) {
                    note(t("Group rotation and flipping were not reproduced."));
                }
                for (const child of children(node)) await visit(child, sourceRelations, scale, fromSlide, depth + 1);
                note(t("Groups were expanded into individual editable elements that keep their positions."));
                if (fromSlide) slideTargets.set(attr(first(node, "cNvPr"), "id"), elements.slice(start));
                return;
            }
            const sources = fromSlide ? inherited(node) : [node], box = geometry(sources, parent);
            if (!box) { note(t("Elements without coordinates or outside the slide were skipped.")); return; }
            if (node.localName === "sp") {
                const body = first(node, "txBody"), content = body ? text(body) : "";
                const textRuns = all(body, "r"), firstRunStyle = direct(textRuns[0], "rPr");
                const textType = attr(placeholder(sources[1] || node), "type");
                const masterStyle = direct(direct(master?.documentElement, "txStyles"), ["title", "ctrTitle"].includes(textType) ? "titleStyle" : textType === "body" ? "bodyStyle" : "otherStyle");
                const styleSources = [body, ...sources.slice(1).map((s) => first(s, "txBody")), masterStyle].filter(Boolean);
                const styles = [firstRunStyle, ...styleSources.map((s) => first(s, "defRPr"))].filter(Boolean);
                const style = styles[0];
                const markup = (run) => run?.outerHTML ?? run?.toString() ?? "";
                const initial = markup(firstRunStyle);
                if (textRuns.some((r) => markup(direct(r, "rPr")) !== initial)) note(t("Mixed text formatting was unified to the first run's formatting."));
                const sz = Number(styles.map((s) => attr(s, "sz")).find((value) => value)) / 100 / .75 || 32;
                const shape = sources.map((s) => attr(first(direct(s, "spPr"), "prstGeom"), "prst")).find(Boolean);
                const fill = sources.map((s) => children(direct(s, "spPr")).find((n) => ["solidFill", "noFill"].includes(n.localName))).find(Boolean);
                if (fill?.localName === "solidFill" && ["rect", "ellipse"].includes(shape)) add({ ...box, type: "shape", shape, color: colorOf(fill, theme.accent) });
                else if (!content || fill?.localName === "solidFill" || (shape && !["rect", "ellipse"].includes(shape))) note(t("Some shape fills, outlines and special shapes were not reproduced."));
                if (content) {
                    if (content.length > 8000 || sz < 8 || sz > 96) { note(t("Text exceeding the character or font-size limits was skipped.")); return; }
                    const spacing = Number(attr(first(direct(first(body, "pPr"), "lnSpc"), "spcPct"), "val")) / 100000;
                    const boldValue = styles.map((s) => attr(s, "b")).find((value) => value !== null);
                    add({ ...box, type: "text", text: content, fontSize: sz, bold: ["1", "true"].includes(boldValue),
                        align: ({ ctr: "center", r: "right" })[attr(first(body, "pPr"), "algn")] || "left",
                        lineHeight: spacing >= 1 && spacing <= 3 ? spacing : 1.2,
                        color: styles.map((s) => colorOf(direct(s, "solidFill"))).find(Boolean) || theme.foreground });
                    if (first(body, "latin") || first(body, "ea")) note(t("Individual fonts were unified to the deck's theme font."));
                }
            } else if (node.localName === "pic") {
                const relation = sourceRelations.get(relId(first(node, "blip"), "embed"));
                const file = relation && zip.entry(relation.path);
                if (!file || !/\.(png|jpe?g)$/i.test(relation.path)) { note(t("Images other than embedded PNG/JPEG were skipped.")); return; }
                if (file.size > 4_000_000) { note(t("Images larger than 4 MB were skipped.")); return; }
                if (elements.length >= 80) {
                    try {
                        const mediaType = /\.png$/i.test(relation.path) ? "image/png" : "image/jpeg";
                        imageDimensions(await zip.read(relation.path), mediaType);
                    } catch (error) {
                        if (error.code !== "invalid_image_dimensions") throw error;
                        note(t("Images exceeding safe decoding limits were skipped."));
                        return;
                    }
                    checkRoom();
                }
                let src;
                try { src = await readImage(relation.path, file.size); }
                catch (error) {
                    if (error.code !== "invalid_image_dimensions") throw error;
                    note(t("Images exceeding safe decoding limits were skipped."));
                    return;
                }
                checkRoom();
                if (first(node, "srcRect")) note(t("Image cropping was not reproduced."));
                const alt = attr(first(node, "cNvPr"), "descr") || "";
                if (alt.length > 500) note(t("Image descriptions longer than 500 characters were shortened."));
                add({ ...box, type: "image", src, alt: alt.slice(0, 500).replace(/[\uD800-\uDBFF]$/, "") });
            } else if (first(node, "tbl")) {
                const cells = all(first(node, "tbl"), "tr").map((row) => children(row).filter((c) => c.localName === "tc"));
                if (!cells.length || cells.length > 20 || !cells[0].length || cells[0].length > 10 || cells.some((row) =>
                    row.length !== cells[0].length || row.some((cell) => ["rowSpan", "gridSpan"].some((key) => Number(attr(cell, key)) > 1) ||
                        ["hMerge", "vMerge"].some((key) => ["true", "1"].includes(attr(cell, key)))))) {
                    note(t("Tables with merged cells or exceeding the size limits were skipped.")); return;
                }
                const rows = cells.map((row) => row.map(text));
                if (rows.some((row) => row.some((cell) => cell.length > 1000))) { note(t("Tables with merged cells or exceeding the size limits were skipped.")); return; }
                add({ ...box, type: "table", rows, fontSize: 24 });
                note(t("Table cell widths, heights and formatting were converted to even default formatting."));
            } else if (first(node, "chart")) {
                const relation = sourceRelations.get(relId(first(node, "chart"), "id"));
                const chart = relation && await xml(relation.path);
                const plot = first(chart, "plotArea"), kind = children(plot).find((p) => ["barChart", "lineChart", "pieChart"].includes(p.localName));
                const series = all(plot, "ser");
                if (!kind || series.length !== 1 || series[0].parentNode !== kind) { note(t("Charts with multiple series or unsupported types were skipped.")); return; }
                // Reorder complete caches by index. Missing or duplicate positions cannot be
                // represented by the editor's dense arrays without changing the meaning.
                const cache = (node) => {
                    const points = all(node, "pt"), count = Number(attr(first(node, "ptCount"), "val") ?? points.length);
                    if (!points.length || points.length > 12 || count !== points.length) return null;
                    const data = new Map();
                    for (const pt of points) {
                        const raw = attr(pt, "idx"), value = direct(pt, "v");
                        if (!raw || !/^\d+$/.test(raw) || !value || Number(raw) >= count || data.has(Number(raw))) return null;
                        data.set(Number(raw), value.textContent);
                    }
                    return Array.from({ length: count }, (_, i) => data.get(i));
                };
                const labels = cache(first(series[0], "cat")), rawValues = cache(first(series[0], "val"));
                const values = rawValues?.map((v) => v.trim() ? Number(v) : NaN);
                if (!labels || !values || labels.some((label) => label.length > 60) || labels.length !== values.length || values.some((v) => !Number.isFinite(v) || v < 0 || v > 1e12)) {
                    note(t("Charts without cached data or with out-of-range values were skipped.")); return;
                }
                add({ ...box, type: "chart", chartType: kind.localName.replace("Chart", ""), labels, values, color: colorOf(first(series[0], "spPr"), theme.accent) });
                note(t("Chart decoration and axis settings were converted to the default display."));
            } else note(t("Unsupported elements such as SmartArt, video and OLE were skipped."));
            if (fromSlide) slideTargets.set(attr(first(node, "cNvPr"), "id"), elements.slice(start));
        }
        const slideHidesBackground = ["0", "false"].includes(attr(doc.documentElement, "showMasterSp"));
        const layoutHidesMaster = ["0", "false"].includes(attr(layout?.documentElement, "showMasterSp"));
        if (!slideHidesBackground && !layoutHidesMaster) {
            for (const node of children(first(master, "spTree"))) await visit(node, masterRelations);
        }
        if (!slideHidesBackground) {
            for (const node of children(first(layout, "spTree"))) await visit(node, layoutRelations);
        }
        const ownStart = elements.length;
        for (const node of children(first(doc, "spTree"))) await visit(node, relations, identity, true);
        if (elements.slice(0, ownStart).length) note(t("Master and layout decoration was expanded into editable elements on this slide."));
        const timing = first(doc, "timing");
        if (timing) {
            const main = all(timing, "cTn").find((n) => attr(n, "nodeType") === "mainSeq");
            let step = 0, recognized = 0, unsupported = !main;
            for (const group of children(direct(main, "childTnLst"))) {
                const effects = all(group, "cTn").filter((n) => attr(n, "presetClass"));
                if (!effects.length) { unsupported = true; continue; }
                step++;
                for (const effect of effects) {
                    const kind = attr(effect, "presetID"), targets = [...new Set(all(effect, "spTgt").flatMap((t) => slideTargets.get(attr(t, "spid")) || []))];
                    const fade = first(effect, "animEffect"), visibility = all(effect, "attrName").some((n) => n.textContent === "style.visibility");
                    if (step > 80 || attr(effect, "presetClass") !== "entr" || !["1", "10"].includes(kind) ||
                        !["clickEffect", "withEffect"].includes(attr(effect, "nodeType")) || !targets.length ||
                        (kind === "10" && (attr(fade, "filter") !== "fade" || attr(fade, "transition") !== "in")) ||
                        (kind === "1" && !visibility)) {
                        unsupported = true; continue;
                    }
                    if (first(effect, "txEl") || all(effect, "cond").some((c) => attr(c, "delay") && attr(c, "delay") !== "0") ||
                        (fade && attr(first(fade, "cTn"), "dur") !== "300")) note(t("Per-paragraph, delay and duration settings were converted to the standard whole-element display."));
                    for (const target of targets) {
                        if (target.animation) { unsupported = true; continue; }
                        target.animation = { effect: kind === "10" ? "fade" : "appear", step };
                        recognized++;
                    }
                }
            }
            if (unsupported || !recognized) note(t("Unsupported object animations were not imported."));
        }
        const noteRel = [...relations.values()].find((r) => r.type === "notesSlide");
        const notesDoc = noteRel && await xml(noteRel.path);
        let notes = all(notesDoc, "sp").filter((sp) => attr(first(sp, "ph"), "type") === "body").map((sp) => text(first(sp, "txBody"))).join("\n");
        if (notes.length > 20000) {
            note(t("Speaker notes longer than 20,000 characters were shortened."));
            notes = notes.slice(0, 20000).replace(/[\uD800-\uDBFF]$/, "");
        }
        const title = elements.slice(ownStart).find((e) => e.type === "text")?.text.split("\n")[0]?.slice(0, 160).replace(/[\uD800-\uDBFF]$/, "") || t("Slide {n}", { n: index + 1 });
        slides.push({ id: `slide-${index + 1}`, title, notes, elements, skipped: ["0", "false"].includes(attr(doc.documentElement, "show")),
            transition: transition && first(transition, "fade") ? "fade" : "none",
            background: colorOf(first(doc, "bg") || first(layout, "bg") || first(master, "bg"), theme.background) });
    }
    const questions = [...warnings];
    if (questions.length > 100) questions.splice(99, questions.length - 99, t("Many elements are unsupported. Compare every slide with the original PowerPoint."));
    const deck = validateDeck({ id: "imported", title: t("Imported presentation"), version: 0, theme, slides, openQuestions: questions }, "imported");
    return { deck, warnings: [...warnings], brand: theme, brandAvailable: Boolean(themeDoc && Object.keys(colors).length) };
}

export function createImportImageReader(zip, remaining = MAX_DECK_BYTES) {
    const cache = new Map();
    return async (path, size) => {
        const mediaType = /\.png$/i.test(path) ? "image/png" : "image/jpeg";
        const prefix = `data:${mediaType};base64,`;
        // A shared image is encoded once, but its data URL appears at every use in saved JSON.
        const dataLength = prefix.length + 4 * Math.ceil(size / 3);
        if (remaining < dataLength) throw new Error(t("Embedded images exceed the deck's 20 MB limit."));
        if (!cache.has(path)) {
            const bytes = await zip.read(path);
            imageDimensions(bytes, mediaType);
            cache.set(path, prefix + asBase64(bytes));
        }
        remaining -= dataLength;
        return cache.get(path);
    };
}
