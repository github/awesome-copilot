import assert from "node:assert/strict";
import test from "node:test";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { deflateRawSync } from "node:zlib";
import { readArtifactReports } from "./artifact-zip.mjs";

function crc32(buffer) {
    let value = 0xffffffff;
    for (const byte of buffer) {
        value ^= byte;
        for (let bit = 0; bit < 8; bit++) value = (value >>> 1) ^ (value & 1 ? 0xedb88320 : 0);
    }
    return (value ^ 0xffffffff) >>> 0;
}

function zip(entries) {
    const local = [];
    const central = [];
    let offset = 0;
    for (const [name, text] of entries) {
        const nameBytes = Buffer.from(name);
        const source = Buffer.from(text);
        const compressed = deflateRawSync(source);
        const checksum = crc32(source);
        const localHeader = Buffer.alloc(30);
        localHeader.writeUInt32LE(0x04034b50, 0);
        localHeader.writeUInt16LE(20, 4);
        localHeader.writeUInt16LE(0x0800, 6);
        localHeader.writeUInt16LE(8, 8);
        localHeader.writeUInt32LE(checksum, 14);
        localHeader.writeUInt32LE(compressed.length, 18);
        localHeader.writeUInt32LE(source.length, 22);
        localHeader.writeUInt16LE(nameBytes.length, 26);
        local.push(localHeader, nameBytes, compressed);

        const centralHeader = Buffer.alloc(46);
        centralHeader.writeUInt32LE(0x02014b50, 0);
        centralHeader.writeUInt16LE(20, 4);
        centralHeader.writeUInt16LE(20, 6);
        centralHeader.writeUInt16LE(0x0800, 8);
        centralHeader.writeUInt16LE(8, 10);
        centralHeader.writeUInt32LE(checksum, 16);
        centralHeader.writeUInt32LE(compressed.length, 20);
        centralHeader.writeUInt32LE(source.length, 24);
        centralHeader.writeUInt16LE(nameBytes.length, 28);
        centralHeader.writeUInt32LE(offset, 42);
        central.push(centralHeader, nameBytes);
        offset += localHeader.length + nameBytes.length + compressed.length;
    }
    const centralData = Buffer.concat(central);
    const end = Buffer.alloc(22);
    end.writeUInt32LE(0x06054b50, 0);
    end.writeUInt16LE(entries.length, 8);
    end.writeUInt16LE(entries.length, 10);
    end.writeUInt32LE(centralData.length, 12);
    end.writeUInt32LE(offset, 16);
    return Buffer.concat([...local, centralData, end]);
}

async function withZip(entries, fn) {
    const dir = await mkdtemp(join(tmpdir(), "ghwf-zip-test-"));
    try {
        const archive = join(dir, "artifact.zip");
        await writeFile(archive, zip(entries));
        return await fn(archive);
    } finally {
        await rm(dir, { recursive: true, force: true });
    }
}

async function withZipBuffer(entries, fn) {
    const dir = await mkdtemp(join(tmpdir(), "ghwf-zip-test-"));
    try {
        const archive = join(dir, "artifact.zip");
        const buffer = zip(entries);
        await fn(archive, buffer);
    } finally {
        await rm(dir, { recursive: true, force: true });
    }
}

test("reads bounded report entries without extracting the archive", async () => {
    await withZip([
        ["reports/summary.md", "# Result\n\nPassed"],
        ["data/output.txt", "not a report"],
    ], async (archive) => {
        const reports = await readArtifactReports(archive, (name) => /\.(md|html?)$/i.test(name));
        assert.deepEqual(reports, [{ file: "reports/summary.md", content: "# Result\n\nPassed" }]);
    });
});

test("rejects archives beyond the entry or expanded-byte limits", async () => {
    await assert.rejects(withZip([
        ["one.md", "one"],
        ["two.md", "two"],
    ], (archive) => readArtifactReports(archive, () => true, { maxEntries: 1 })), /2 entries/);

    await assert.rejects(withZip([
        ["large.md", "x".repeat(2_000)],
    ], (archive) => readArtifactReports(archive, () => true, { maxExpandedBytes: 1_000 })), /expands past/);
});

test("rejects compressed byte ranges outside the archive before allocation", async () => {
    await withZipBuffer([["report.md", "hello"]], async (archive, buffer) => {
        const eocd = buffer.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
        const central = buffer.readUInt32LE(eocd + 16);
        buffer.writeUInt32LE(0xffff_ffff, central + 20);
        await writeFile(archive, buffer);
        await assert.rejects(
            readArtifactReports(archive, () => true),
            /entry data points outside the archive/,
        );
    });
});

test("rejects local header offsets outside the archive before reading", async () => {
    await withZipBuffer([["report.md", "hello"]], async (archive, buffer) => {
        const eocd = buffer.lastIndexOf(Buffer.from([0x50, 0x4b, 0x05, 0x06]));
        const central = buffer.readUInt32LE(eocd + 16);
        buffer.writeUInt32LE(0xffff_fff0, central + 42);
        await writeFile(archive, buffer);
        await assert.rejects(
            readArtifactReports(archive, () => true),
            /local header points outside the archive/,
        );
    });
});
