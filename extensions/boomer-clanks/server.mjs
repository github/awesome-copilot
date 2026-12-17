import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";

const PAGES = new Map([
    ["", ["index.html", "text/html; charset=utf-8"]],
    ["app.mjs", ["app.mjs", "text/javascript; charset=utf-8"]],
    ["staff.mjs", ["staff.mjs", "text/javascript; charset=utf-8"]],
    ["style.css", ["style.css", "text/css; charset=utf-8"]],
]);

const HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'",
};

/** Serves one panel on this computer only. It is read-only, and every address starts with a token other pages can't guess. */
export async function startServer(office) {
    const token = randomUUID();
    const clients = new Set();
    const unsubscribe = office.subscribe(state => {
        for (const client of clients) client.write(`data: ${JSON.stringify(state)}\n\n`);
    });
    let host;

    const server = createServer(async (request, response) => {
        for (const [name, value] of Object.entries(HEADERS)) response.setHeader(name, value);
        const refuse = status => {
            response.writeHead(status, { "Content-Type": "text/plain; charset=utf-8" });
            response.end(status === 404 ? "Not found" : "Not allowed");
        };
        const [path] = request.url.split("?");
        if (request.headers.host !== host || !path.startsWith(`/${token}/`)) return refuse(403);
        if (request.method !== "GET") return refuse(405);
        const name = path.slice(token.length + 2);
        if (name === "events") {
            response.writeHead(200, { "Content-Type": "text/event-stream", Connection: "keep-alive" });
            response.write(`data: ${JSON.stringify(office.snapshot())}\n\n`);
            clients.add(response);
            request.on("close", () => clients.delete(response));
            return;
        }
        const page = PAGES.get(name);
        if (!page) return refuse(404);
        try {
            const body = await readFile(new URL(page[0], import.meta.url));
            response.writeHead(200, { "Content-Type": page[1] });
            response.end(body);
        } catch {
            refuse(404);
        }
    });
    try {
        await new Promise((resolve, reject) => {
            server.once("error", reject);
            server.listen(0, "127.0.0.1", resolve);
        });
    } catch (error) {
        unsubscribe();
        throw error;
    }
    host = `127.0.0.1:${server.address().port}`;
    return {
        url: `http://${host}/${token}/`,
        async close() {
            unsubscribe();
            for (const client of clients) client.end();
            clients.clear();
            const closed = new Promise(resolve => server.close(resolve));
            server.closeAllConnections();
            await closed;
        },
    };
}
