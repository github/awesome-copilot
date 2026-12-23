import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { joinSession, createCanvas } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };

const assets = {
    "/": ["index.html", "text/html"],
    "/game.js": ["game.js", "text/javascript"],
    "/engine.js": ["engine.js", "text/javascript"],
    "/art.js": ["art.js", "text/javascript"],
};
const servers = new Map(); // instanceId -> promise, so overlapping opens share one server

async function handle(req, res) {
    const asset = assets[req.url.split("?")[0]];
    if (!asset) {
        res.writeHead(404);
        res.end();
        return;
    }
    const content = await readFile(new URL(asset[0], import.meta.url));
    res.writeHead(200, { "Content-Type": `${asset[1]}; charset=utf-8`, "Cache-Control": "no-store" });
    res.end(content);
}

async function startServer() {
    const server = createServer((req, res) => {
        handle(req, res).catch(() => {
            if (!res.headersSent) res.writeHead(500);
            res.end();
        });
    });
    await new Promise((resolve, reject) => {
        server.once("error", reject);
        server.listen(0, "127.0.0.1", resolve);
    });
    return { server, url: `http://127.0.0.1:${server.address().port}/` };
}

const [declaration] = manifest.canvases;

await joinSession({
    canvases: { definitions: [
        createCanvas({
            ...declaration,
            open: async (ctx) => {
                let starting = servers.get(ctx.instanceId);
                if (!starting) {
                    starting = startServer();
                    servers.set(ctx.instanceId, starting);
                    starting.catch(() => {
                        if (servers.get(ctx.instanceId) === starting) servers.delete(ctx.instanceId);
                    });
                }
                return { title: declaration.displayName, url: (await starting).url };
            },
            onClose: async (ctx) => {
                const starting = servers.get(ctx.instanceId);
                if (!starting) return;
                servers.delete(ctx.instanceId);
                const { server } = await starting;
                server.close();
                server.closeAllConnections();
            },
        }),
    ] },
});
