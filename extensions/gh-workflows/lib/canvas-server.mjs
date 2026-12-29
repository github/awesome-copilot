import { createServer } from "node:http";

function listenOn(server, port) {
    return new Promise((resolve, reject) => {
        const onError = (error) => {
            server.off("listening", onListening);
            reject(error);
        };
        const onListening = () => {
            server.off("error", onError);
            resolve();
        };
        server.once("error", onError).once("listening", onListening).listen(port, "127.0.0.1");
    });
}

export async function startCanvasServer(entry, handler, preferredPort = 0, {
    retryCount = 10,
    retryDelayMs = 300,
} = {}) {
    const server = createServer(handler);
    let bound = false;
    for (let attempt = 0; preferredPort && attempt < retryCount && !bound; attempt++) {
        try {
            await listenOn(server, preferredPort);
            bound = true;
        } catch (error) {
            if (error.code !== "EADDRINUSE") throw error;
            await new Promise((resolve) => setTimeout(resolve, retryDelayMs));
        }
    }
    if (!bound) await listenOn(server, 0);
    const { port } = server.address();
    entry.server = server;
    entry.url = `http://127.0.0.1:${port}/`;
    return !preferredPort || port === preferredPort;
}

export function canvasOpenUrl(entry) {
    if (!entry.url || !entry.token) throw new Error("Canvas server binding is incomplete");
    return `${entry.url}?t=${entry.token}`;
}
