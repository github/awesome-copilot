import { open, stat } from "node:fs/promises";
import { posix } from "node:path";
import { inflateRawSync } from "node:zlib";

const EOCD_SIGNATURE = 0x06054b50;
const CENTRAL_SIGNATURE = 0x02014b50;
const LOCAL_SIGNATURE = 0x04034b50;
const ZIP64_U16 = 0xffff;
const ZIP64_U32 = 0xffffffff;

async function readExactly(handle, length, position) {
    const buffer = Buffer.allocUnsafe(length);
    let offset = 0;
    while (offset < length) {
        const result = await handle.read(buffer, offset, length - offset, position + offset);
        if (!result.bytesRead) throw new Error("ZIP archive ended unexpectedly.");
        offset += result.bytesRead;
    }
    return buffer;
}

function safeEntryName(rawName) {
    const slashed = rawName.replaceAll("\\", "/").replace(/^\.\/+/, "");
    const normalized = posix.normalize(slashed);
    if (!normalized || normalized === "." || normalized === ".." ||
        normalized.startsWith("../") || normalized.startsWith("/") ||
        /^[A-Za-z]:\//.test(normalized) || rawName.includes("\0")) {
        throw new Error(`ZIP archive contains an unsafe path: ${rawName}`);
    }
    return normalized;
}

function crc32(buffer) {
    let value = 0xffffffff;
    for (const byte of buffer) {
        value ^= byte;
        for (let bit = 0; bit < 8; bit++) {
            value = (value >>> 1) ^ (value & 1 ? 0xedb88320 : 0);
        }
    }
    return (value ^ 0xffffffff) >>> 0;
}

async function locateDirectory(handle, archiveSize) {
    const tailLength = Math.min(archiveSize, 65_557);
    const tailOffset = archiveSize - tailLength;
    const tail = await readExactly(handle, tailLength, tailOffset);
    let offset = -1;
    for (let i = tail.length - 22; i >= 0; i--) {
        if (tail.readUInt32LE(i) === EOCD_SIGNATURE &&
            i + 22 + tail.readUInt16LE(i + 20) === tail.length) {
            offset = i;
            break;
        }
    }
    if (offset < 0) throw new Error("ZIP end-of-directory record was not found.");
    const disk = tail.readUInt16LE(offset + 4);
    const directoryDisk = tail.readUInt16LE(offset + 6);
    const entriesOnDisk = tail.readUInt16LE(offset + 8);
    const entryCount = tail.readUInt16LE(offset + 10);
    const centralSize = tail.readUInt32LE(offset + 12);
    const centralOffset = tail.readUInt32LE(offset + 16);
    if (disk || directoryDisk || entriesOnDisk !== entryCount) {
        throw new Error("Multi-disk ZIP artifacts are not supported.");
    }
    if (entryCount === ZIP64_U16 || centralSize === ZIP64_U32 || centralOffset === ZIP64_U32) {
        throw new Error("ZIP64 artifacts are not supported at this size.");
    }
    if (centralOffset + centralSize > archiveSize) {
        throw new Error("ZIP central directory points outside the archive.");
    }
    return { entryCount, centralSize, centralOffset };
}

async function readZipIndex(zipPath, { maxEntries, maxExpandedBytes }) {
    const archive = await stat(zipPath);
    if (!archive.isFile() || archive.size < 22) throw new Error("Artifact is not a valid ZIP archive.");
    const handle = await open(zipPath, "r");
    try {
        const directory = await locateDirectory(handle, archive.size);
        if (directory.entryCount > maxEntries) {
            throw new Error(`ZIP archive contains ${directory.entryCount} entries; the limit is ${maxEntries}.`);
        }
        const data = await readExactly(handle, directory.centralSize, directory.centralOffset);
        const entries = [];
        let offset = 0;
        let expandedBytes = 0;
        while (entries.length < directory.entryCount) {
            if (offset + 46 > data.length || data.readUInt32LE(offset) !== CENTRAL_SIGNATURE) {
                throw new Error("ZIP central directory is malformed.");
            }
            const flags = data.readUInt16LE(offset + 8);
            const method = data.readUInt16LE(offset + 10);
            const checksum = data.readUInt32LE(offset + 16);
            const compressedSize = data.readUInt32LE(offset + 20);
            const uncompressedSize = data.readUInt32LE(offset + 24);
            const nameLength = data.readUInt16LE(offset + 28);
            const extraLength = data.readUInt16LE(offset + 30);
            const commentLength = data.readUInt16LE(offset + 32);
            const localHeaderOffset = data.readUInt32LE(offset + 42);
            const unixMode = data.readUInt32LE(offset + 38) >>> 16;
            const recordLength = 46 + nameLength + extraLength + commentLength;
            if (offset + recordLength > data.length) throw new Error("ZIP central directory is truncated.");
            const name = safeEntryName(data.toString("utf8", offset + 46, offset + 46 + nameLength));
            const directoryEntry = name.endsWith("/");
            if (!directoryEntry) expandedBytes += uncompressedSize;
            if (expandedBytes > maxExpandedBytes) {
                throw new Error(`ZIP archive expands past the ${maxExpandedBytes} byte limit.`);
            }
            if (flags & 0x0001) throw new Error(`ZIP entry is encrypted: ${name}`);
            entries.push({
                name,
                directory: directoryEntry,
                symlink: (unixMode & 0o170000) === 0o120000,
                method,
                checksum,
                compressedSize,
                uncompressedSize,
                localHeaderOffset,
            });
            offset += recordLength;
        }
        if (offset !== data.length) throw new Error("ZIP central directory has trailing data.");
        return entries;
    } finally {
        await handle.close();
    }
}

async function readZipEntry(zipPath, entry, maxEntryBytes) {
    if (entry.directory || entry.symlink) return null;
    if (entry.method !== 0 && entry.method !== 8) return null;
    if (entry.uncompressedSize > maxEntryBytes) return null;
    const archive = await stat(zipPath);
    if (!Number.isSafeInteger(entry.localHeaderOffset) ||
        entry.localHeaderOffset < 0 ||
        entry.localHeaderOffset + 30 > archive.size) {
        throw new Error(`ZIP local header points outside the archive: ${entry.name}`);
    }
    const handle = await open(zipPath, "r");
    try {
        const header = await readExactly(handle, 30, entry.localHeaderOffset);
        if (header.readUInt32LE(0) !== LOCAL_SIGNATURE) {
            throw new Error(`ZIP local header is missing for ${entry.name}.`);
        }
        const nameLength = header.readUInt16LE(26);
        const extraLength = header.readUInt16LE(28);
        const start = entry.localHeaderOffset + 30 + nameLength + extraLength;
        const end = start + entry.compressedSize;
        if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) ||
            start < 0 || end < start || end > archive.size) {
            throw new Error(`ZIP entry data points outside the archive: ${entry.name}`);
        }
        const compressed = await readExactly(handle, entry.compressedSize, start);
        const output = entry.method === 0
            ? compressed
            : inflateRawSync(compressed, { maxOutputLength: maxEntryBytes });
        if (output.length !== entry.uncompressedSize || output.length > maxEntryBytes) {
            throw new Error(`ZIP entry size check failed: ${entry.name}`);
        }
        if (crc32(output) !== entry.checksum) {
            throw new Error(`ZIP entry checksum failed: ${entry.name}`);
        }
        return output;
    } finally {
        await handle.close();
    }
}

export async function readArtifactReports(zipPath, predicate, {
    maxEntries = 25,
    maxExpandedBytes = 50 * 1024 * 1024,
    maxEntryBytes = 800_000,
} = {}) {
    const entries = await readZipIndex(zipPath, { maxEntries, maxExpandedBytes });
    const reports = [];
    for (const entry of entries.filter((candidate) => !candidate.directory && predicate(candidate.name))) {
        const data = await readZipEntry(zipPath, entry, maxEntryBytes);
        if (data) reports.push({ file: entry.name, content: data.toString("utf8") });
    }
    return reports;
}
