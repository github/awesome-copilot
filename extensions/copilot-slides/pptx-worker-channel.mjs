import { getLocale, t } from "./i18n.mjs";
import { MAX_PPTX_BYTES } from "./pptx-archive.mjs";

let active = false;
const unavailable = () => new Error(t("The PowerPoint import worker is unavailable."));

export function checkedReply(result, metadataBytes = 1_000_000) {
    // validateDeck already caps the deck at 20 MB UTF-8. Bound the rest of the
    // message before structured cloning without stringifying that deck again.
    const { deck, ...metadata } = result;
    const json = JSON.stringify(metadata);
    if (json.length > metadataBytes || new TextEncoder().encode(json).byteLength > metadataBytes) {
        throw new Error(t("The PowerPoint import result is too large."));
    }
    return result;
}

export async function importInWorker(bytes, timeoutMs = 15_000) {
    if (bytes.byteLength > MAX_PPTX_BYTES) throw new Error(t("The PPTX must be 22 MB or smaller."));
    if (active) throw new Error(t("Another PowerPoint import is already running."));
    let worker;
    try { worker = new Worker(new URL("./pptx-import-worker.mjs", import.meta.url), { type: "module" }); }
    catch { throw unavailable(); }
    active = true;
    let timer;
    try {
        return await new Promise((resolve, reject) => {
            // The watchdog lives outside the parser and can stop synchronous parse
            // or conversion work; a Promise.race inside the worker could not.
            const timeout = () => reject(new Error(t("PowerPoint import timed out.")));
            const deadline = performance.now() + timeoutMs;
            timer = setTimeout(timeout, timeoutMs);
            worker.onerror = worker.onmessageerror = () => reject(unavailable());
            worker.onmessage = ({ data }) => {
                if (performance.now() >= deadline) return timeout();
                if (data.error) reject(new Error(data.error));
                else resolve(data.result);
            };
            // Transfer exactly the view, without detaching the caller's backing buffer.
            const buffer = new Uint8Array(bytes).buffer;
            worker.postMessage({ buffer, locale: getLocale() }, [buffer]);
        });
    } finally { clearTimeout(timer); worker.terminate(); active = false; }
}
