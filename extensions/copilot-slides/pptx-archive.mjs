import { t } from "./i18n.mjs";

const LIMIT = 60_000_000;
export const MAX_PPTX_BYTES = 22_000_000;
const invalid = () => new Error(t("The ZIP index is invalid."));
const tooLarge = () => new Error(t("PPTX files larger than 60 MB when extracted are not supported."));

// Bound both the destination and the shared import budget before copying each chunk.
export async function collectEntry(stream, size, budget) {
    const reader = stream.getReader();
    try {
        if (size > budget.remaining) throw tooLarge();
        const result = new Uint8Array(size);
        let length = 0;
        for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            if (value.byteLength > budget.remaining) throw tooLarge();
            if (length + value.byteLength > size) throw invalid();
            result.set(value, length);
            length += value.byteLength;
            budget.remaining -= value.byteLength;
        }
        if (length !== size) throw invalid();
        return result;
    } catch (error) {
        await reader.cancel(error).catch(() => { /* An already errored stream is stopped. */ });
        throw error;
    } finally { reader.releaseLock(); }
}

// Only classic single-disk STORE/DEFLATE ZIPs are supported. The same index that
// is validated here supplies the exact compressed ranges used for extraction.
export function openPptxArchive(bytes, { readBytes = LIMIT } = {}) {
    if (bytes.length > MAX_PPTX_BYTES) throw new Error(t("The PPTX must be 22 MB or smaller."));
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const u16 = (at) => view.getUint16(at, true), u32 = (at) => view.getUint32(at, true);
    const decoder = new TextDecoder("utf-8", { fatal: true });
    const lower = Math.max(0, bytes.length - 65557);
    let end = bytes.length - 22;
    for (; end >= lower; end--) {
        if (u32(end) === 0x06054b50 && end + 22 + u16(end + 20) === bytes.length) break;
    }
    if (end < lower) throw new Error(t("Couldn't read the PPTX ZIP structure."));
    const count = u16(end + 10), start = u32(end + 16);
    if (u16(end + 4) || u16(end + 6) || count > 2000) throw new Error(t("Split ZIP archives and archives with many files are not supported."));
    if (u16(end + 8) !== count || start + u32(end + 12) !== end) throw invalid();
    let cursor = start, declared = 0;
    const entries = new Map(), ranges = [];
    while (cursor < end) {
        if (entries.size >= count || cursor + 46 > end || u32(cursor) !== 0x02014b50) throw invalid();
        const flags = u16(cursor + 8), method = u16(cursor + 10);
        const packed = u32(cursor + 20), size = u32(cursor + 24), nameLength = u16(cursor + 28);
        const local = u32(cursor + 42), next = cursor + 46 + nameLength + u16(cursor + 30) + u16(cursor + 32);
        if (flags & 1) throw new Error(t("Encrypted PPTX files are not supported."));
        if (next > end || !nameLength || u16(cursor + 34) || (flags & ~0x080e) || ![0, 8].includes(method)) throw invalid();
        declared += size;
        if (declared > LIMIT) throw tooLarge();
        if (local + 30 > start || u32(local) !== 0x04034b50 || u16(local + 6) !== flags ||
            u16(local + 8) !== method || u16(local + 26) !== nameLength || (!method && packed !== size)) throw invalid();
        const data = local + 30 + nameLength + u16(local + 28);
        if (data + packed > start) throw invalid();
        const nameBytes = bytes.subarray(cursor + 46, cursor + 46 + nameLength);
        if (!nameBytes.every((value, i) => value === bytes[local + 30 + i])) throw invalid();
        if (!(flags & 8) && (u32(local + 18) !== packed || u32(local + 22) !== size)) throw invalid();
        const name = decoder.decode(nameBytes);
        if (!name || entries.has(name)) throw invalid();
        entries.set(name, { data, packed, size, method });
        ranges.push([local, data + packed]);
        cursor = next;
    }
    if (entries.size !== count || cursor !== end) throw invalid();
    ranges.sort((a, b) => a[0] - b[0]);
    if (ranges.some(([from], i) => i && from < ranges[i - 1][1])) throw invalid();
    const budget = { remaining: LIMIT };
    return {
        names: entries.keys(),
        entry: (name) => entries.get(name),
        async read(name) {
            const entry = entries.get(name);
            if (!entry) throw invalid();
            // A cached layout/master can be consumed once per slide. Bound that
            // logical work separately from the once-only decompression budget.
            if (entry.size > readBytes) throw new Error(t("PPTX part reads exceed the cumulative import limit."));
            readBytes -= entry.size;
            if (!entry.content) {
                let offset = entry.data;
                const stop = offset + entry.packed;
                // Small input chunks + backpressure bound native inflater work in flight.
                let stream = new ReadableStream({ pull(controller) {
                    if (offset >= stop) { controller.close(); return; }
                    const next = Math.min(stop, offset + 4096);
                    controller.enqueue(bytes.subarray(offset, next));
                    offset = next;
                } });
                if (entry.method === 8) stream = stream.pipeThrough(new DecompressionStream("deflate-raw"));
                entry.content = collectEntry(stream, entry.size, budget);
            }
            return entry.content;
        },
    };
}
