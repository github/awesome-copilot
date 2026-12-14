// Loopback server for one canvas instance.
//   - binds 127.0.0.1 on an ephemeral port
//   - every URL lives under /s/<token>/, so the panel's relative asset, state
//     and action URLs carry the credential without cookies or logging it
//   - checks the Host header on every request (DNS-rebinding defence)
//   - GET and HEAD read panel assets, state.json and diagram.svg
//   - POST /s/<token>/actions/<name> runs a panel action. It also requires the
//     exact panel Origin, a same-origin fetch, a JSON content type and a body of
//     at most 16 KiB, so another web page cannot send one: a cross-origin JSON
//     POST needs a CORS preflight, and OPTIONS is refused.

import { createServer } from "node:http";
import { randomBytes, timingSafeEqual } from "node:crypto";
import { parseStrictJson } from "./strict-json.mjs";

export const PANEL_CSP = [
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self'",
    "connect-src 'self'",
    "base-uri 'none'",
    "form-action 'none'",
].join("; ");

export const MAX_ACTION_BODY_BYTES = 16 * 1024;
const ACTION_NAME = /^[a-z][a-z_]{0,39}$/;
const JSON_TYPE = /^application\/json\s*(;\s*charset=utf-8\s*)?$/i;

const COMMON_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": PANEL_CSP,
};

/** The methods a token-relative path supports: actions take POST, everything else is read-only. */
export function allowedMethods(relative) {
    return relative.startsWith("actions/") ? ["POST"] : ["GET", "HEAD"];
}

function tokenMatches(candidate, token) {
    const a = Buffer.from(candidate ?? "");
    const b = Buffer.from(token);
    return a.length === b.length && timingSafeEqual(a, b);
}

function send(res, status, type, body, method) {
    res.writeHead(status, { ...COMMON_HEADERS, "Content-Type": type });
    res.end(method === "HEAD" ? undefined : body);
}

function readBody(req, limit) {
    return new Promise((resolve, reject) => {
        const chunks = [];
        let size = 0;
        req.on("data", (chunk) => {
            size += chunk.length;
            if (size > limit) {
                reject(Object.assign(new Error("too large"), { status: 413 }));
                req.destroy();
                return;
            }
            chunks.push(chunk);
        });
        req.on("end", () => resolve(Buffer.concat(chunks)));
        req.on("error", reject);
    });
}

/**
 * @param {(path: string) => ({ type: string, body: string|Buffer } | null)} route
 *   Maps a token-relative path such as "state.json" to a response, or null for 404.
 * @param {object} [options]
 * @param {(name: string, input: unknown) => Promise<object|null> | object | null} [options.onAction]
 *   Runs a panel action; null means the action is not available to the panel (404).
 */
export async function startInstanceServer(route, { onAction } = {}) {
    const token = randomBytes(24).toString("base64url");
    let expectedHost = null;
    let expectedOrigin = null;

    async function handlePost(req, res, relative) {
        const sendJson = (status, body) => send(res, status, "application/json", JSON.stringify(body), "POST");
        const reject = (status, error) => sendJson(status, { ok: false, code: "REQUEST_REJECTED", message: error });

        if (!allowedMethods(relative).includes("POST")) {
            res.setHeader("Allow", allowedMethods(relative).join(", "));
            return reject(405, "Method not allowed.");
        }
        const name = relative.slice("actions/".length);
        if (!onAction || !ACTION_NAME.test(name)) return reject(404, "Not found.");
        if (req.headers.origin !== expectedOrigin) return reject(403, "Forbidden origin.");
        const site = req.headers["sec-fetch-site"];
        if (site !== undefined && site !== "same-origin") return reject(403, "Forbidden: not a same-origin request.");
        if (!JSON_TYPE.test(req.headers["content-type"] ?? "")) return reject(415, "Content-Type must be application/json.");
        const declared = Number(req.headers["content-length"] ?? 0);
        if (declared > MAX_ACTION_BODY_BYTES) return reject(413, "Request body is too large.");

        let input;
        try {
            const body = await readBody(req, MAX_ACTION_BODY_BYTES);
            input = parseStrictJson(new TextDecoder("utf-8", { fatal: true }).decode(body));
        } catch (err) {
            return reject(err?.status ?? 400, err?.status === 413 ? "Request body is too large." : "Request body must be one JSON object.");
        }
        let result;
        try {
            result = await onAction(name, input);
        } catch {
            return reject(500, "Internal error.");
        }
        if (!result) return reject(404, "Not found.");
        sendJson(200, result);
    }

    const server = createServer((req, res) => {
        if (req.headers.host !== expectedHost) return send(res, 403, "text/plain", "Forbidden", req.method);
        let pathname;
        try {
            pathname = new URL(req.url, `http://${expectedHost}`).pathname;
        } catch {
            return send(res, 400, "text/plain", "Bad request", req.method);
        }
        const [, scope, candidate, ...rest] = pathname.split("/");
        if (scope !== "s" || !tokenMatches(candidate, token)) return send(res, 404, "text/plain", "Not found", req.method);
        const relative = rest.join("/") || "index.html";

        if (req.method === "POST") {
            handlePost(req, res, relative).catch(() => {
                if (!res.headersSent) send(res, 500, "text/plain", "Internal error", "POST");
            });
            return;
        }
        const allowed = allowedMethods(relative);
        if (!allowed.includes(req.method)) {
            res.setHeader("Allow", allowed.join(", "));
            return send(res, 405, "text/plain", "Method not allowed", req.method);
        }
        let result;
        try {
            result = route(relative);
        } catch {
            return send(res, 500, "text/plain", "Internal error", req.method);
        }
        if (!result) return send(res, 404, "text/plain", "Not found", req.method);
        send(res, 200, result.type, result.body, req.method);
    });

    await new Promise((resolve, reject) => {
        server.once("error", reject);
        server.listen(0, "127.0.0.1", resolve);
    });
    const { port } = server.address();
    expectedHost = `127.0.0.1:${port}`;
    expectedOrigin = `http://${expectedHost}`;

    return {
        port,
        url: `http://${expectedHost}/s/${token}/`,
        async close() {
            if (!server.listening) return;
            const closed = new Promise((resolve) => server.close(() => resolve()));
            // The panel polls with keep-alive connections; close() alone would wait on them.
            server.closeAllConnections();
            await closed;
        },
        get listening() {
            return server.listening;
        },
    };
}
