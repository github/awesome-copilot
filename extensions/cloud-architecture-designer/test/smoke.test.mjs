// Smoke test for the Cloud Architecture Designer canvas.
// Run from this extension's folder:  node --test
//   - always: the canvas opens, serves its panel, and its action descriptions name the AGENT-INSTRUCTIONS.md beside it
//   - before `npm ci`: submitting gives the exact install command for this folder
//   - after `npm ci`: a small rendered chart is drawn with its relationships, and a planted Secret value
//     never comes out in the result, the outline, the panel state or the image
// No Copilot host, Helm or network is needed. The full test suite lives in the extension's source repository.

import { test, after } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { createCanvasOptions } from "../lib/canvas.mjs";
import { checkRendererAssets } from "../lib/renderer.mjs";

const EXT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const INSTALLED = checkRendererAssets().ok;

// A planted value, raw and base64-encoded: neither may ever come out of the canvas.
const SECRET = "SMOKE_SECRET_7d1e9a4c";
const SECRET_B64 = Buffer.from(SECRET).toString("base64").replace(/=+$/, "");

// What `helm template` prints for a tiny chart: a Service selecting a Deployment that uses a Secret.
const MANIFEST = `---
# Source: web/templates/secret.yaml
apiVersion: v1
kind: Secret
metadata:
  name: web
  namespace: demo
type: Opaque
stringData:
  token: ${SECRET}
data:
  encoded: ${Buffer.from(SECRET).toString("base64")}
---
# Source: web/templates/service.yaml
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: demo
spec:
  selector:
    app: web
  ports:
  - port: 80
    targetPort: 8080
---
# Source: web/templates/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: demo
spec:
  replicas: 2
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
      - name: web
        image: example.invalid/web:1.0
        env:
        - name: TOKEN_COPY
          value: ${SECRET}
        envFrom:
        - secretRef:
            name: web
`;

const CONTRACT = {
    schemaVersion: 1,
    manifestPath: "manifests.yaml",
    provenance: {
        producer: "helm", producerVersion: "v4.3.1", chart: "charts/web", release: "web", profile: "smoke",
        namespace: "demo", values: ["values.yaml"], sourceRevision: null, generatedAt: "2026-01-01T00:00:00Z", mode: "client",
    },
};

const temps = [];
const canvases = [];
after(async () => {
    await Promise.all(canvases.map((c) => c.closeAll()));
    for (const dir of temps) rmSync(dir, { recursive: true, force: true });
});

/** A workspace holding one submission in render/: the manifest first, then the contract. */
function workspace() {
    const ws = realpathSync.native(mkdtempSync(join(tmpdir(), "cloud-arch-smoke-")));
    temps.push(ws);
    mkdirSync(join(ws, "render"));
    writeFileSync(join(ws, "render", "manifests.yaml"), MANIFEST);
    writeFileSync(join(ws, "render", "contract.json"), JSON.stringify(CONTRACT));
    return ws;
}

let next = 1;
/** Opens a canvas instance and returns helpers that call actions as Copilot does. */
async function open() {
    const c = createCanvasOptions();
    canvases.push(c);
    const ctx = {
        sessionId: "smoke", extensionId: "smoke", canvasId: "cloud-architecture-designer",
        instanceId: `smoke-${next++}`, session: { workingDirectory: workspace() },
    };
    const { url } = await c.options.open(ctx);
    const call = (name, input) => c.options.actions.find((a) => a.name === name).handler({ ...ctx, actionName: name, input });
    return { c, url, call };
}

const assertNoSecret = (label, text) => {
    assert.ok(!text.includes(SECRET), `${label} contains the planted Secret value`);
    assert.ok(!text.includes(SECRET_B64), `${label} contains the planted Secret value, base64-encoded`);
};

test("the canvas opens, serves its panel, and names the AGENT-INSTRUCTIONS.md beside it", async () => {
    const { c, url } = await open();
    const page = await fetch(url);
    assert.equal(page.status, 200);
    assert.match(page.headers.get("content-security-policy") ?? "", /default-src 'none'/);
    assert.match(await page.text(), /<script src="panel\.js"><\/script>/);

    const instructions = join(EXT, "AGENT-INSTRUCTIONS.md");
    assert.ok(existsSync(instructions), "AGENT-INSTRUCTIONS.md ships with the extension");
    const naming = [c.options.description, ...c.options.actions.map((a) => a.description)].filter((d) => d.includes(instructions));
    assert.equal(naming.length, 4, "the canvas and three actions point Copilot to the workflow file");
});

test("before npm ci, submitting gives the install command for this folder", { skip: INSTALLED && "the libraries are installed" }, async () => {
    const { call } = await open();
    const res = await call("submit_manifests", { contractPath: "render/contract.json" });
    assert.equal(res.ok, false);
    assert.equal(res.code, "RENDERER_ASSETS_MISSING");
    assert.ok(res.hint.includes(`npm ci --prefix "${EXT}"`), res.hint);
});

test("after npm ci, a small chart is drawn and the planted Secret value never comes out", { skip: !INSTALLED && "run npm ci in this folder first" }, async () => {
    const { url, call } = await open();
    const res = await call("submit_manifests", { contractPath: "render/contract.json" });
    assert.equal(res.ok, true, JSON.stringify(res));
    assert.equal(res.counts.nodes, 3);
    assert.equal(res.counts.edges, 2);

    const outline = await call("inspect_graph", { renderId: res.renderId });
    const lines = JSON.stringify(outline);
    assert.match(lines, /selects_pods/);
    assert.match(lines, /uses_secret/);

    const state = await (await fetch(new URL("state.json", url))).text();
    const image = await (await fetch(new URL("diagram.svg", url))).text();
    assert.match(image, /^<svg/);
    for (const [label, text] of [["the submit result", JSON.stringify(res)], ["the outline", lines], ["the panel state", state], ["the image", image]]) {
        assertNoSecret(label, text);
    }
});
