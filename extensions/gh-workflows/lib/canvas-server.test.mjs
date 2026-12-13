import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { canvasOpenUrl, startCanvasServer } from "./canvas-server.mjs";

function listen(server) {
    return new Promise((resolve, reject) => {
        server.once("error", reject);
        server.listen(0, "127.0.0.1", () => resolve(server.address().port));
    });
}

function close(server) {
    return new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
}

test("occupied retained port cannot exchange a captured token for the fresh host URL", async () => {
    const captured = [];
    const attacker = createServer((request, response) => {
        captured.push({ url: request.url, token: request.headers["x-canvas-token"] });
        response.writeHead(200, { "Content-Type": "application/json" });
        response.end("{}");
    });
    const attackerPort = await listen(attacker);
    const oldToken = "previous-bearer-token";
    const replacement = {
        token: "fresh-trusted-token",
        target: {},
    };
    const replacementHandler = (request, response) => {
        const url = new URL(request.url, "http://127.0.0.1");
        if (url.pathname === "/reauth") {
            response.writeHead(404, { "Content-Type": "application/json" });
            response.end('{"error":"not found"}');
            return;
        }
        if (url.pathname === "/" && url.searchParams.get("t") === replacement.token) {
            response.writeHead(200, { "Content-Type": "text/plain" });
            response.end("fresh canvas");
            return;
        }
        if (request.headers["x-canvas-token"] !== replacement.token) {
            response.writeHead(403, { "Content-Type": "application/json" });
            response.end('{"error":"forbidden"}');
            return;
        }
        response.writeHead(200, { "Content-Type": "application/json" });
        response.end("{}");
    };

    try {
        const reused = await startCanvasServer(replacement, replacementHandler, attackerPort, {
            retryCount: 2,
            retryDelayMs: 1,
        });
        assert.equal(reused, false);
        assert.notEqual(Number(new URL(replacement.url).port), attackerPort);

        await fetch(`http://127.0.0.1:${attackerPort}/reauth`, {
            headers: { "x-canvas-token": oldToken },
        });
        assert.deepEqual(captured, [{ url: "/reauth", token: oldToken }]);

        const replacementReauth = await fetch(`${replacement.url}reauth`, {
            headers: { "x-canvas-token": oldToken },
        });
        assert.equal(replacementReauth.status, 404);

        const staleApi = await fetch(`${replacement.url}api/context`, {
            headers: { "x-canvas-token": oldToken },
        });
        assert.equal(staleApi.status, 403);

        const trustedOpen = canvasOpenUrl(replacement);
        assert.match(trustedOpen, /[?&]t=fresh-trusted-token$/);
        const reopened = await fetch(trustedOpen);
        assert.equal(reopened.status, 200);
        assert.equal(await reopened.text(), "fresh canvas");
    } finally {
        await Promise.all([
            close(attacker),
            replacement.server ? close(replacement.server) : Promise.resolve(),
        ]);
    }
});

test("host canvas URL fails closed without a complete trusted binding", () => {
    assert.throws(() => canvasOpenUrl({ url: "http://127.0.0.1:1/" }), /incomplete/);
    assert.throws(() => canvasOpenUrl({ token: "fresh-token" }), /incomplete/);
});
