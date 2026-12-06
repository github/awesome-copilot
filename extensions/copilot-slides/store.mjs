import { createHash } from "node:crypto";
import { mkdir, open, rename, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { DeckError, emptyDeck, isValidDeckId, validateDeck } from "./model.mjs";
export { DeckError, emptyDeck, isValidDeckId } from "./model.mjs";

const refPrefix = "image-ref:";
const imageRef = (id, src) => `${refPrefix}${id}:${createHash("sha256").update(src).digest("hex")}`;
function* images(deck) {
    for (const slide of deck.slides) for (const element of slide.elements) {
        if (element.type === "image") yield element;
    }
}
function imageResolver(current) {
    let sources;
    return (src) => {
        if (typeof src !== "string" || !src.startsWith(refPrefix)) return src;
        sources ??= new Map(Array.from(images(current), (e) => [imageRef(current.id, e.src), e.src]));
        if (!sources.has(src)) throw new DeckError("invalid_deck", "Unknown image reference for this deck. Read get_deck again.");
        return sources.get(src);
    };
}

export function createDeckStore(directory) {
    function deckPath(id) {
        if (!isValidDeckId(id)) throw new DeckError("invalid_deck_id", "deckId must use lowercase letters, numbers, and hyphens.");
        return join(directory, `${id}.json`);
    }

    async function readSnapshot(id, previousStamp) {
        let handle;
        try {
            handle = await open(deckPath(id), "r");
        } catch (error) {
            if (error.code !== "ENOENT") throw error;
            return previousStamp === null ? null : { stamp: null, deck: emptyDeck(id) };
        }
        let stamp;
        try {
            // Stat and read the same open file, even if another process renames a new revision over it.
            const { dev, ino, size, mtimeNs, ctimeNs } = await handle.stat({ bigint: true });
            stamp = `${dev}:${ino}:${size}:${mtimeNs}:${ctimeNs}`;
            if (stamp === previousStamp) return null;
            return { stamp, deck: validateDeck(JSON.parse(await handle.readFile("utf8")), id) };
        } catch (error) {
            if (error instanceof SyntaxError) error = new DeckError("corrupt_deck", `Saved deck ${id} is not valid JSON.`);
            // Report invalid content once per revision. Never cache transient I/O errors.
            if (error instanceof DeckError) error.snapshotStamp = stamp;
            throw error;
        } finally { await handle.close(); }
    }
    const get = async (id) => (await readSnapshot(id)).deck;
    async function getForAction(id) {
        const deck = await get(id);
        for (const image of images(deck)) image.src = imageRef(id, image.src);
        return deck;
    }

    async function change(id, expectedVersion, transform, { allowImageRefs = false } = {}) {
        if (!Number.isInteger(expectedVersion) || expectedVersion < 0) {
            throw new DeckError("invalid_version", "expectedVersion must be a non-negative integer.");
        }
        const file = deckPath(id);
        await mkdir(directory, { recursive: true, mode: 0o700 });
        const lock = `${file}.lock`;
        for (let attempt = 0; ; attempt++) {
            try {
                await mkdir(lock);
                break;
            } catch (error) {
                if (error.code !== "EEXIST") throw error;
                if (attempt === 5) throw new DeckError("busy", `Deck lock ${id}.json.lock is held. Retry shortly. If it persists, verify no writer is active before removing the leftover lock.`);
                await delay(20 * 2 ** attempt);
            }
        }
        try {
            const current = await get(id);
            if (current.version !== expectedVersion) {
                throw new DeckError("conflict", `Deck version changed from ${expectedVersion} to ${current.version}. Read the latest version before updating.`);
            }
            const input = transform(structuredClone(current));
            const next = validateDeck({ ...input, version: expectedVersion + 1, updatedAt: new Date().toISOString() },
                id, allowImageRefs ? imageResolver(current) : undefined);
            const temporary = `${file}.${process.pid}.${Date.now()}.tmp`;
            try {
                await writeFile(temporary, `${JSON.stringify(next, null, 2)}\n`, { flag: "wx", mode: 0o600 });
                await rename(temporary, file);
            } finally {
                await rm(temporary, { force: true });
            }
            return next;
        } finally {
            await rm(lock, { recursive: true, force: true });
        }
    }

    const replace = (id, version, input, options) => change(id, version, (current) => ({
        ...input, theme: input.theme === undefined ? current.theme : input.theme,
        comments: input.comments === undefined ? current.comments : input.comments,
    }), options);
    async function updateSlides(id, version, slides) {
        return change(id, version, (deck) => {
            if (!Array.isArray(slides) || new Set(slides.map((s) => s.id)).size !== slides.length) throw new DeckError("invalid_deck", "Invalid slide updates.");
            for (const slide of slides) {
                const index = deck.slides.findIndex((s) => s.id === slide.id);
                if (index < 0) throw new DeckError("not_found", `Unknown slide: ${slide.id}`);
                if (Array.isArray(slide.elements)) {
                    const remaining = new Set(slide.elements.map((e) => e?.id));
                    for (const comment of deck.comments) {
                        if (comment.slideId === slide.id && comment.elementId && !remaining.has(comment.elementId)) comment.elementId = null;
                    }
                }
                deck.slides[index] = slide;
            }
            return deck;
        }, { allowImageRefs: true });
    }
    async function reorder(id, version, slideIds) {
        return change(id, version, (deck) => {
            if (!Array.isArray(slideIds) || slideIds.length !== deck.slides.length ||
                new Set(slideIds).size !== slideIds.length || slideIds.some((key) => !deck.slides.some((s) => s.id === key))) {
                throw new DeckError("invalid_deck", "Order must include every slide exactly once.");
            }
            deck.slides = slideIds.map((key) => deck.slides.find((s) => s.id === key));
            return deck;
        });
    }
    return { get, readSnapshot, getForAction, replace, change, updateSlides, reorder };
}
