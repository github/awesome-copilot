import { createServer } from "node:http";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { join } from "node:path";
import { joinSession, createCanvas } from "@github/copilot-sdk/extension";
import manifest from "./extension.json" with { type: "json" };

const dataDir = join(process.env.COPILOT_HOME || join(homedir(), ".copilot"), "extensions", "peg-drop", "artifacts");
const saveFile = join(dataDir, "save.json");
const assets = {
    "/": ["index.html", "text/html"],
    "/game.js": ["game.js", "text/javascript"],
    "/engine.js": ["engine.js", "text/javascript"],
    "/art.js": ["art.js", "text/javascript"],
};
const servers = new Map();

async function readSave() {
    try {
        return JSON.parse(await readFile(saveFile, "utf8"));
    } catch {
        return null;
    }
}

let pendingWrite = Promise.resolve();
function writeSave(state) {
    const result = pendingWrite.then(async () => {
        const current = await readSave();
        if ((current?.rev || 0) !== (state.rev || 0)) return { conflict: current };
        state.rev = (state.rev || 0) + 1;
        await mkdir(dataDir, { recursive: true });
        await writeFile(`${saveFile}.tmp`, JSON.stringify(state));
        await rename(`${saveFile}.tmp`, saveFile);
        return { rev: state.rev };
    });
    pendingWrite = result.catch(() => {});
    return result;
}

function sendJson(res, status, body) {
    res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
    res.end(JSON.stringify(body));
}

async function handle(req, res) {
    if (req.url === "/save" && req.method === "GET") return sendJson(res, 200, await readSave());
    if (req.url === "/save" && req.method === "POST") {
        if (req.headers.origin !== `http://${req.headers.host}`) return sendJson(res, 403, {});
        let body = "";
        for await (const chunk of req) {
            body += chunk;
            if (body.length > 60000) return sendJson(res, 413, {});
        }
        let state;
        try {
            state = JSON.parse(body);
        } catch {
            return sendJson(res, 400, {});
        }
        if (state?.version !== 1) return sendJson(res, 400, {});
        const result = await writeSave(state);
        return "conflict" in result ? sendJson(res, 409, result.conflict) : sendJson(res, 200, result);
    }
    const asset = assets[req.url.split("?")[0]];
    if (!asset) return sendJson(res, 404, {});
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
    await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
    return { server, url: `http://127.0.0.1:${server.address().port}/` };
}

const actionHandlers = {
    get_progress: async () => {
        const save = await readSave();
        return save ? { level: save.level, score: save.score, ballsLeft: save.ballsLeft, best: save.best } : { started: false };
    },
};
const [declaration] = manifest.canvases;

await joinSession({
    canvases: { definitions: [
        createCanvas({
            ...declaration,
            actions: declaration.actions.map((action) => ({ ...action, handler: actionHandlers[action.name] })),
            open: async (ctx) => {
                let entry = servers.get(ctx.instanceId);
                if (!entry) {
                    entry = await startServer();
                    servers.set(ctx.instanceId, entry);
                }
                return { title: declaration.displayName, url: entry.url };
            },
            onClose: async (ctx) => {
                const entry = servers.get(ctx.instanceId);
                if (!entry) return;
                servers.delete(ctx.instanceId);
                entry.server.close();
                entry.server.closeAllConnections();
            },
        }),
    ] },
});
