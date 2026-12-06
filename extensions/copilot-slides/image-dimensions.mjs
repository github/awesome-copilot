import { t } from "./i18n.mjs";

const MAX_IMAGE_DIMENSION = 8192;
const MAX_IMAGE_PIXELS = 16_000_000;
const MAX_IMAGE_BYTES = 4_000_000;
const invalid = () => Object.assign(new Error(t("Image dimensions exceed the safe decoding limit or could not be read.")),
    { code: "invalid_image_dimensions" });

function bytesOf(source, mediaType) {
    if (typeof source === "string") {
        const match = /^data:image\/(png|jpeg);base64,([A-Za-z0-9+/]+={0,2})$/.exec(source);
        if (!match) throw invalid();
        mediaType = `image/${match[1]}`;
        const encoded = match[2];
        if (encoded.length > 4 * Math.ceil(MAX_IMAGE_BYTES / 3)) throw invalid();
        const binary = atob(encoded);
        if (binary.length > MAX_IMAGE_BYTES) throw invalid();
        return { bytes: Uint8Array.from(binary, (char) => char.charCodeAt(0)), mediaType };
    }
    if (source instanceof ArrayBuffer) source = new Uint8Array(source);
    if (!(source instanceof Uint8Array) || source.length > MAX_IMAGE_BYTES) throw invalid();
    return { bytes: source, mediaType };
}

export function imageDimensions(source, mediaType) {
    const { bytes, mediaType: type } = bytesOf(source, mediaType);
    const ascii = (start, length) => String.fromCharCode(...bytes.subarray(start, start + length));
    const u16 = (at) => at + 2 <= bytes.length ? (bytes[at] << 8) | bytes[at + 1] : 0;
    const u32 = (at) => at + 4 <= bytes.length
        ? bytes[at] * 0x1000000 + (bytes[at + 1] << 16) + (bytes[at + 2] << 8) + bytes[at + 3] : 0;
    let width, height;

    if (type === "image/png" && ascii(0, 8) === "\x89PNG\r\n\x1a\n" && ascii(12, 4) === "IHDR") {
        width = u32(16);
        height = u32(20);
    } else if (type === "image/jpeg" && u16(0) === 0xffd8) {
        for (let at = 2; at + 4 <= bytes.length;) {
            if (bytes[at] !== 0xff) throw invalid();
            let marker = bytes[at + 1];
            while (marker === 0xff && at + 2 < bytes.length) marker = bytes[++at + 1];
            if (marker === 0xda || marker === 0xd9) break;
            if ([0x01, ...Array.from({ length: 8 }, (_, i) => 0xd0 + i)].includes(marker)) { at += 2; continue; }
            const length = u16(at + 2);
            if (length < 2 || at + 2 + length > bytes.length) throw invalid();
            if ([0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf].includes(marker)) {
                height = u16(at + 5);
                width = u16(at + 7);
                break;
            }
            at += 2 + length;
        }
    }
    if (!width || !height || width > MAX_IMAGE_DIMENSION || height > MAX_IMAGE_DIMENSION ||
        width * height > MAX_IMAGE_PIXELS) throw invalid();
    return { width, height };
}
