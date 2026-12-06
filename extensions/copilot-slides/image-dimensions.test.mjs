import test from "node:test";
import assert from "node:assert/strict";
import { imageDimensions } from "./image-dimensions.mjs";
import { emptyDeck, validateDeck } from "./model.mjs";

function png(width, height) {
    const bytes = new Uint8Array(24);
    bytes.set([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a], 0);
    bytes.set([0x49, 0x48, 0x44, 0x52], 12);
    new DataView(bytes.buffer).setUint32(16, width);
    new DataView(bytes.buffer).setUint32(20, height);
    return `data:image/png;base64,${Buffer.from(bytes).toString("base64")}`;
}

function jpeg(width, height) {
    return Uint8Array.from([
        0xff, 0xd8, 0xff, 0xc0, 0x00, 0x11, 0x08, height >> 8, height & 0xff,
        width >> 8, width & 0xff, 0x03, 0x01, 0x11, 0x00, 0x02, 0x11, 0x00, 0x03, 0x11, 0x00,
    ]);
}

function jpegWithLargeMetadata(width, height) {
    const app1 = new Uint8Array(65_537);
    app1.set([0xff, 0xe1, 0xff, 0xff]);
    const frame = jpeg(width, height), bytes = new Uint8Array(2 + app1.length * 2 + frame.length - 2);
    bytes.set([0xff, 0xd8]);
    bytes.set(app1, 2);
    bytes.set(app1, 2 + app1.length);
    bytes.set(frame.subarray(2), 2 + app1.length * 2);
    return bytes;
}

test("reads PNG and JPEG headers without decoding image pixels", () => {
    assert.deepEqual(imageDimensions(png(4000, 4000)), { width: 4000, height: 4000 });
    assert.deepEqual(imageDimensions(jpeg(1280, 720), "image/jpeg"), { width: 1280, height: 720 });
});

test("finds JPEG dimensions after large metadata segments in bytes and data URLs", () => {
    const bytes = jpegWithLargeMetadata(1280, 720);
    assert.ok(bytes.length > 48_000);
    assert.deepEqual(imageDimensions(bytes, "image/jpeg"), { width: 1280, height: 720 });
    assert.deepEqual(imageDimensions(`data:image/jpeg;base64,${Buffer.from(bytes).toString("base64")}`), { width: 1280, height: 720 });
});

test("rejects images exceeding side or total-pixel limits and malformed headers", () => {
    for (const source of [png(8193, 1), png(8192, 2000), jpeg(1, 8193)]) {
        assert.throws(() => imageDimensions(source, "image/jpeg"), /safe decoding limit/);
    }
    assert.throws(() => imageDimensions("data:image/png;base64,AAAA"), /safe decoding limit/);
    assert.throws(() => imageDimensions(jpeg(1, 1).subarray(0, 8), "image/jpeg"), /safe decoding limit/);
});

test("deck timestamps are bounded strings or null", () => {
    const deck = emptyDeck("timestamp-model");
    assert.equal(validateDeck({ ...deck, updatedAt: null }, deck.id).updatedAt, null);
    assert.equal(validateDeck({ ...deck, updatedAt: "2026-12-07T00:00:00.000Z" }, deck.id).updatedAt,
        "2026-12-07T00:00:00.000Z");
    assert.throws(() => validateDeck({ ...deck, updatedAt: { nested: { unbounded: true } } }, deck.id), /40 characters or is not text/);
    assert.throws(() => validateDeck({ ...deck, updatedAt: "x".repeat(41) }, deck.id), /40 characters or is not text/);
});

test("deck validation rejects XML 1.0-invalid text and oversized image headers", () => {
    const deck = emptyDeck("image-model");
    deck.slides.push({ id: "slide", title: "Title", elements: [] });
    deck.slides[0].elements.push({
        id: "image", type: "image", x: 0, y: 0, w: 1, h: 1, src: png(1, 1),
    });
    assert.equal(validateDeck(deck, deck.id).slides[0].elements[0].src, png(1, 1));
    deck.slides[0].title = "bad\u0000text";
    assert.throws(() => validateDeck(deck, deck.id), /XML 1.0/);
    deck.slides[0].title = "Title";
    deck.slides[0].elements[0].src = png(8193, 1);
    assert.throws(() => validateDeck(deck, deck.id), /safe decoding limit/);
});
