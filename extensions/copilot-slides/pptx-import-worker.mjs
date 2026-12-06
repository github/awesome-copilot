import { DOMParser } from "./vendor/slimdom.esm.js";
import { readPowerPoint } from "./import.mjs";
import { setLocale } from "./i18n.mjs";
import { checkedReply } from "./pptx-worker-channel.mjs";

self.onmessage = async ({ data: { buffer, locale } }) => {
    setLocale(locale);
    try {
        const result = await readPowerPoint(buffer, DOMParser);
        self.postMessage({ result: checkedReply(result) });
    } catch (error) {
        self.postMessage({ error: String(error.message || error).slice(0, 1000) });
    }
};
