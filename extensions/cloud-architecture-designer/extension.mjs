// Extension: cloud-architecture-designer
// Render-only Copilot canvas for agent-rendered Kubernetes manifests.
//
// stdout carries the JSON-RPC connection to Copilot: never write to it.

import { joinSession, createCanvas } from "@github/copilot-sdk/extension";
import { createCanvasOptions } from "./lib/canvas.mjs";

const { options, closeAll, attachSession } = createCanvasOptions();

const session = await joinSession({ canvases: [createCanvas(options)] });
// The only place the real Copilot session reaches the canvas: direct send.
attachSession(session);

// Copilot sends SIGTERM and follows with SIGKILL after 5 s, so teardown must be quick.
for (const signal of ["SIGTERM", "SIGINT"]) {
    process.once(signal, () => {
        closeAll().finally(() => process.exit(0));
    });
}
