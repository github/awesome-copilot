import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

const MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json",
};

function readBody(req, limit = 1_000_000) {
    return new Promise((resolve, reject) => {
        let size = 0;
        const chunks = [];
        req.on("data", (c) => {
            size += c.length;
            if (size > limit) {
                reject(new Error("body too large"));
                req.destroy();
            } else chunks.push(c);
        });
        req.on("end", () => {
            try {
                resolve(chunks.length ? JSON.parse(Buffer.concat(chunks).toString("utf8")) : {});
            } catch (e) {
                reject(e);
            }
        });
        req.on("error", reject);
    });
}

export async function startMapServer({ store, webDir, onAsk, onSelect, onMode, onFacChat, onFacNoteRemove, getPreview, getSettings, onSettings, onSyncNow, listModels, log }) {
    const token = crypto.randomBytes(16).toString("hex");
    const clients = new Set();
    const send = (res, msg) => res.write(`data: ${JSON.stringify(msg)}\n\n`);
    const statePayload = (state) => {
        let preview = null;
        let settings = null;
        try {
            preview = getPreview?.() ?? null;
            settings = getSettings?.() ?? null;
        } catch {
            /* optional extras */
        }
        return { type: "state", state, preview, settings };
    };
    const broadcast = () => {
        const msg = statePayload(store.state);
        for (const res of clients) send(res, msg);
    };

    store.onChange(broadcast);

    const json = (res, code, body) => {
        res.writeHead(code, { "Content-Type": "application/json", "Cache-Control": "no-store" });
        res.end(JSON.stringify(body));
    };

    const server = http.createServer(async (req, res) => {
        const url = new URL(req.url, "http://127.0.0.1");
        const p = url.pathname;
        try {
            if (p.startsWith("/api/")) {
                if (url.searchParams.get("t") !== token) return json(res, 403, { error: "bad token" });

                if (p === "/api/events" && req.method === "GET") {
                    res.writeHead(200, {
                        "Content-Type": "text/event-stream",
                        "Cache-Control": "no-cache",
                        Connection: "keep-alive",
                    });
                    clients.add(res);
                    send(res, statePayload(store.state));
                    const hb = setInterval(() => res.write(": ping\n\n"), 20000);
                    req.on("close", () => {
                        clearInterval(hb);
                        clients.delete(res);
                    });
                    return;
                }
                if (req.method !== "POST") return json(res, 405, { error: "POST only" });
                const body = await readBody(req);

                switch (p) {
                    case "/api/select":
                        store.setSelection(Array.isArray(body.ids) ? body.ids.map(String) : []);
                        onSelect?.(store.state.selection.ids);
                        return json(res, 200, { ok: true });
                    case "/api/mode": {
                        const ok = await onMode?.(String(body.mode));
                        return json(res, ok ? 200 : 400, { ok: !!ok });
                    }
                    case "/api/fac-chat": {
                        const text = String(body.text || "").trim();
                        if (!text) return json(res, 400, { error: "empty" });
                        onFacChat?.(text);
                        return json(res, 200, { ok: true });
                    }
                    case "/api/fac-note-remove":
                        onFacNoteRemove?.(String(body.id));
                        return json(res, 200, { ok: true });
                    case "/api/settings": {
                        const next = onSettings?.(body || {});
                        broadcast();
                        return json(res, 200, { ok: true, settings: next });
                    }
                    case "/api/sync-now":
                        onSyncNow?.();
                        return json(res, 200, { ok: true });
                    case "/api/models": {
                        try {
                            return json(res, 200, { models: (await listModels?.()) || [] });
                        } catch (e) {
                            return json(res, 200, { models: [], error: String(e?.message || e).slice(0, 200) });
                        }
                    }
                    case "/api/positions":
                        store.setPositions(body.positions, body.pinned);
                        return json(res, 200, { ok: true });
                    case "/api/pin":
                        store.setPinned(String(body.id), body.pinned);
                        return json(res, 200, { ok: true });
                    case "/api/view":
                        store.setView(body);
                        return json(res, 200, { ok: true });
                    case "/api/edit": {
                        const r = store.applyOps([{ op: "update_node", ...body.patch, id: String(body.id) }], { by: "user" });
                        return json(res, 200, r);
                    }
                    case "/api/note": {
                        const r = store.applyOps(
                            [{ op: "add_node", label: body.label, summary: body.summary, type: body.type || "note", group: body.group || undefined, pos: body.pos }],
                            { by: "user" },
                        );
                        if (r.added[0] && body.linkTo) store.applyOps([{ op: "add_edge", source: r.added[0], target: String(body.linkTo), kind: "relates" }], { by: "user" });
                        return json(res, 200, r);
                    }
                    case "/api/remove": {
                        const r = store.applyOps([{ op: "remove_node", id: String(body.id) }], { by: "user" });
                        return json(res, 200, r);
                    }
                    case "/api/active":
                        store.setActive(body.active);
                        return json(res, 200, { ok: true });
                    case "/api/ask": {
                        const text = String(body.text || "").trim();
                        if (!text) return json(res, 400, { error: "empty" });
                        if (Array.isArray(body.ids)) store.setSelection(body.ids.map(String));
                        await onAsk(text);
                        return json(res, 200, { ok: true });
                    }
                    default:
                        return json(res, 404, { error: "unknown endpoint" });
                }
            }

            // Static files (index.html requires the token so the page can call the API).
            const rel = p === "/" ? "index.html" : p.replace(/^\/+/, "");
            const file = path.normalize(path.join(webDir, rel));
            if (!file.startsWith(webDir)) return json(res, 403, { error: "forbidden" });
            if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) return json(res, 404, { error: "not found" });
            res.writeHead(200, { "Content-Type": MIME[path.extname(file)] || "application/octet-stream", "Cache-Control": "no-cache" });
            fs.createReadStream(file).pipe(res);
        } catch (e) {
            log?.(`thought-map server error: ${e.message}`);
            if (!res.headersSent) json(res, 500, { error: "server error" });
        }
    });

    await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
    const { port } = server.address();
    return {
        url: `http://127.0.0.1:${port}/?t=${token}`,
        close: () =>
            new Promise((resolve) => {
                for (const res of clients) res.end();
                server.close(() => resolve());
            }),
    };
}
