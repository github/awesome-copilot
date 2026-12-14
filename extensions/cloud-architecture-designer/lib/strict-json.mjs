// Strict JSON reader for submission contracts.
//
// JSON.parse silently keeps the last of two duplicate keys, so a contract
// could say one thing to a reviewer and another to the extension. This reader
// accepts exactly RFC 8259 JSON, rejects duplicate keys and bounds nesting.
// Objects are created without a prototype, so keys such as "__proto__" are
// ordinary data. Errors report a position or JSON Pointer, never input text.

export class StrictJsonError extends Error {
    constructor(message, { line, column, pointer } = {}) {
        super(message);
        this.line = line;
        this.column = column;
        this.pointer = pointer;
    }
}

const STRING = /"(?:[^"\\\u0000-\u001f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"/y;
const NUMBER = /-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;

export function pointerToken(key) {
    return String(key).replace(/~/g, "~0").replace(/\//g, "~1");
}

export function parseStrictJson(text, { maxDepth = 32 } = {}) {
    let i = 0;

    const position = (at) => {
        let line = 1;
        let lineStart = 0;
        for (let k = 0; k < at && k < text.length; k++) {
            if (text.charCodeAt(k) === 10) {
                line++;
                lineStart = k + 1;
            }
        }
        return { line, column: at - lineStart + 1 };
    };
    const fail = (message, at = i, pointer) => {
        throw new StrictJsonError(message, { ...position(at), pointer });
    };
    const skipWhitespace = () => {
        while (i < text.length) {
            const c = text.charCodeAt(i);
            if (c === 0x20 || c === 0x09 || c === 0x0a || c === 0x0d) i++;
            else break;
        }
    };
    const readString = () => {
        STRING.lastIndex = i;
        const m = STRING.exec(text);
        if (!m) fail("Invalid string.");
        i = STRING.lastIndex;
        return JSON.parse(m[0]);
    };
    const expectLiteral = (word, value) => {
        if (text.startsWith(word, i)) {
            i += word.length;
            return value;
        }
        return fail("Unexpected token.");
    };

    const readValue = (depth, pointer) => {
        skipWhitespace();
        if (depth > maxDepth) fail(`Nesting is deeper than ${maxDepth} levels.`, i, pointer);
        const c = text[i];
        if (c === "{") return readObject(depth, pointer);
        if (c === "[") return readArray(depth, pointer);
        if (c === '"') return readString();
        if (c === "t") return expectLiteral("true", true);
        if (c === "f") return expectLiteral("false", false);
        if (c === "n") return expectLiteral("null", null);
        NUMBER.lastIndex = i;
        const m = NUMBER.exec(text);
        if (m && m[0].length) {
            i = NUMBER.lastIndex;
            return Number(m[0]);
        }
        return fail(i >= text.length ? "Unexpected end of input." : "Unexpected token.");
    };

    const readObject = (depth, pointer) => {
        const out = Object.create(null);
        const seen = new Set();
        i++; // {
        skipWhitespace();
        if (text[i] === "}") {
            i++;
            return out;
        }
        for (;;) {
            skipWhitespace();
            if (text[i] !== '"') fail("Expected a quoted property name.");
            const keyAt = i;
            const key = readString();
            const childPointer = `${pointer}/${pointerToken(key)}`;
            if (seen.has(key)) fail("Duplicate property name.", keyAt, childPointer);
            seen.add(key);
            skipWhitespace();
            if (text[i] !== ":") fail("Expected ':'.");
            i++;
            out[key] = readValue(depth + 1, childPointer);
            skipWhitespace();
            if (text[i] === ",") {
                i++;
                continue;
            }
            if (text[i] === "}") {
                i++;
                return out;
            }
            fail("Expected ',' or '}'.");
        }
    };

    const readArray = (depth, pointer) => {
        const out = [];
        i++; // [
        skipWhitespace();
        if (text[i] === "]") {
            i++;
            return out;
        }
        for (;;) {
            out.push(readValue(depth + 1, `${pointer}/${out.length}`));
            skipWhitespace();
            if (text[i] === ",") {
                i++;
                continue;
            }
            if (text[i] === "]") {
                i++;
                return out;
            }
            fail("Expected ',' or ']'.");
        }
    };

    const value = readValue(0, "");
    skipWhitespace();
    if (i !== text.length) fail("Unexpected content after the JSON value.");
    return value;
}
