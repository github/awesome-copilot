import assert from "node:assert/strict";
import { request } from "node:http";
import { setTimeout as sleep } from "node:timers/promises";
import { test } from "node:test";
import { createOffice } from "./office.mjs";
import { startServer } from "./server.mjs";

function get(url, { headers = {}, method = "GET" } = {}) {
    return new Promise((resolve, reject) => {
        request(url, { headers, method }, response => {
            let body = "";
            response.on("data", chunk => { body += chunk; });
            response.on("end", () => resolve({ status: response.statusCode, headers: response.headers, body }));
        }).on("error", reject).end();
    });
}

test("serves the panel, and nothing to anybody else", async t => {
    const server = await startServer(createOffice());
    t.after(() => server.close());
    const home = await get(server.url);
    assert.equal(home.status, 200);
    assert.match(home.headers["content-security-policy"], /default-src 'none'/);
    for (const name of ["app.mjs", "staff.mjs", "style.css"]) assert.equal((await get(server.url + name)).status, 200, name);
    for (const name of ["office.mjs", "extension.json", "../server.mjs", "%2e%2e/package.json"]) assert.equal((await get(`${server.url}${name}`)).status === 200, false, name);
    assert.equal((await get(new URL("/", server.url))).status, 403);
    assert.equal((await get(server.url, { headers: { host: "evil.example" } })).status, 403);
    assert.equal((await get(server.url, { method: "POST" })).status, 405);
});

test("sends the office as it is, then every change, and lets go when it closes", async t => {
    const office = createOffice();
    const server = await startServer(office);
    const stop = new AbortController();
    t.after(() => stop.abort());
    const stream = await fetch(`${server.url}events`, { signal: stop.signal });
    const reader = stream.body.pipeThrough(new TextDecoderStream()).getReader();
    const next = async () => JSON.parse((await reader.read()).value.replace(/^data: /, ""));
    assert.equal((await next()).emails.length, 0);
    office.callMeeting("Budget");
    assert.equal((await next()).meeting.topic, "Budget");
    await server.close();
    assert.equal((await reader.read()).done, true);
    await assert.rejects(get(server.url));
});

test("a panel that stops reading gets the latest state, not a backlog", async t => {
    let publish;
    const state = number => ({ number, padding: "x".repeat(500_000) });
    const server = await startServer({ snapshot: () => state(0), subscribe: listener => { publish = listener; return () => {}; } });
    t.after(() => server.close());
    const response = await new Promise((resolve, reject) => request(`${server.url}events`, resolve).on("error", reject).end());
    response.pause();
    for (let number = 1; number <= 200; number++) {
        publish(state(number));
        if (number % 20 === 0) await sleep(1);
    }
    const numbers = [];
    let text = "";
    response.setEncoding("utf8").on("data", chunk => {
        text += chunk;
        for (let end; (end = text.indexOf("\n\n")) >= 0; text = text.slice(end + 2)) numbers.push(JSON.parse(text.slice(6, end)).number);
    });
    response.resume();
    while (numbers.at(-1) !== 200) await sleep(5);
    assert.ok(numbers.length < 50, `${numbers.length} states were queued`);
});
