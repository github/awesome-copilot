import assert from "node:assert/strict";
import { test } from "node:test";
import { createOffice, officeName, programName } from "./office.mjs";

const START = Date.parse("2026-12-16T14:00:00Z");

function open() {
    let clock = START, id = 0;
    const timers = [];
    const office = createOffice({ root: "/work/shop", now: () => clock, later: run => timers.push(run) });
    const tell = (type, data = {}, more = {}) => office.handle({
        id: `e${++id}`, type, data, timestamp: new Date(clock += 1000).toISOString(), ...more,
    });
    const call = (toolName, args, done = {}, more = {}) => {
        const toolCallId = `c${++id}`;
        tell("tool.execution_start", { toolCallId, toolName, arguments: args, ...more });
        tell("tool.execution_complete", { toolCallId, success: true, ...done });
    };
    const ask = () => tell("user.message", { content: "SECRET REQUEST", delivery: "idle" });
    return { office, tell, call, ask, wait: ms => { clock += ms; timers.splice(0).forEach(run => run()); }, last: () => office.snapshot().emails.at(-1) };
}

test("a request is opened, worked on and signed off with the real totals", () => {
    const { office, tell, call, ask, last } = open();
    ask();
    assert.equal(last().subject, "New work request [WR-001]");
    call("edit", { path: "/work/shop/src/cart.ts" });
    call("edit", { path: "/work/shop/src/cart.ts" });
    call("create", { path: "/work/shop/README.md" });
    call("bash", { command: "npm test" }, { shellExecution: { exitCode: 1 } });
    call("bash", { command: "npm test" }, { shellExecution: { exitCode: 0 } });
    tell("session.idle");
    assert.equal(last().from, "ron");
    assert.equal(last().fact, "Copilot finished. 2 files changed, 2 commands run, 1 step failed along the way.");
    assert.deepEqual(office.snapshot().request, { id: "WR-001", open: false });
    const sent = office.snapshot().emails.length;
    tell("session.idle");
    assert.equal(office.snapshot().emails.length, sent, "nobody signs off twice");
    ask();
    assert.equal(last().subject, "New work request [WR-002]");
});

test("the log gives Copilot plain facts", () => {
    const { office, call, ask } = open();
    ask();
    call("edit", { path: "/work/shop/a.ts" }, { success: false });
    call("create", { path: "/work/shop/b.ts" });
    call("edit", { path: "/elsewhere/c.ts" });
    const log = office.log();
    assert.equal(log.state, "working");
    assert.deepEqual(log.filesChanged, [{ path: "b.ts", edits: 1, created: true, deleted: false }, { path: "/elsewhere/c.ts", edits: 1, created: false, deleted: false }]);
    assert.deepEqual(log.failedSteps.map(({ what }) => what), ["Copilot couldn't change a.ts."]);
});

test("what people type, and the rest of a command, never reaches the panel", () => {
    const { office, tell, call, ask } = open();
    ask();
    call("bash", { command: "cd /work && TOKEN=SECRET curl -H 'Authorization: SECRET' https://example.com/SECRET" });
    call("web_fetch", { url: "https://example.com/path?key=SECRET" });
    call("edit", { path: "/work/shop/a.ts", old_str: "SECRET", new_str: "SECRET" }, { result: { content: "SECRET" } });
    call("grep", { pattern: "SECRET" });
    call("bash", { command: "SECRET=1" }, { success: false, error: { message: "SECRET" } });
    tell("session.error", { errorType: "query", message: "SECRET" });
    const shown = JSON.stringify([office.snapshot(), office.log()]);
    assert.ok(!shown.includes("SECRET"));
    assert.match(shown, /ran curl/);
    assert.match(shown, /looked something up on example\.com/);
});

test("program names", () => {
    for (const [command, name] of [
        ["npm test -- --token=abc", "npm"], ["cd app && FOO=1 ./node_modules/.bin/tsc -p .", "tsc"], ["sudo rm -rf x", "rm"],
        ["C:\\tools\\dotnet.exe build", "dotnet.exe"], ["echo hi; git push", "git"], ["$(cat key)", "a command"], ["", "a command"], [undefined, "a command"],
        ['cd "my app" && npm test', "npm"], ["npm \\\n  test", "npm"], ["# don't panic\nnpm test", "npm"], ["echo hi >&2; npm test", "npm"],
        ["$env:CI = 'true'; npm test", "npm"], ["cat <<'EOF' > a.txt\nhello\nEOF", "cat"], ["sudo -u pat npm test", "a command"],
    ]) assert.equal(programName(command), name, command);
});

test("text that looks like another command is never mistaken for a program", () => {
    for (const command of [
        'PASSWORD="correct SECRET battery" npm test', "PASSWORD='correct SECRET battery' npm test", "PASSWORD=correct\\ SECRET npm test",
        "PASSWORD=$(vault read SECRET) npm test", "PASSWORD=`vault SECRET` npm test", 'echo "saved; SECRET is the key"', "echo 'saved && SECRET'",
        "echo saved\\; SECRET", "# saved; SECRET", 'echo "a \\"; SECRET"', "export KEY=$(cat <<EOF\nSECRET\nEOF\n)", 'echo "never closed; SECRET',
        "$env:KEY = \"a; SECRET\"; npm test", "echo it's; SECRET",
    ]) assert.ok(!programName(command).includes("SECRET"), command);
});

test("a file's name gets worse with every edit", () => {
    assert.deepEqual([1, 2, 3, 4, 5, 6].map(version => officeName("src/a.ts", version)),
        ["a.ts", "a_v2.ts", "a_v3_FINAL.ts", "a_v4_FINAL_FINAL.ts", "a_v5_USE_THIS_ONE.ts", "a_v6_USE_THIS_ONE (2).ts"]);
    assert.equal(officeName(".gitignore", 2), ".gitignore_v2");
    assert.equal(officeName("Makefile", 2), "Makefile_v2");
});

test("edits reported by Copilot win over the path it was asked for", () => {
    const { office, call } = open();
    call("apply_patch", "*** Begin Patch", { fileEdits: [{ kind: "create", path: "/work/shop/new.ts" }, { kind: "update", path: "/work/shop/old.ts" }] });
    assert.deepEqual(office.log().filesChanged.map(({ path, created }) => [path, created]), [["new.ts", true], ["old.ts", false]]);
});

test("a long read is one email", () => {
    const { office, call, ask, last } = open();
    ask();
    for (const name of ["a", "b", "c", "a", "d", "e"]) call("view", { path: `/work/shop/${name}.ts` });
    call("grep", { pattern: "x" });
    assert.equal(office.snapshot().emails.length, 2);
    assert.equal(last().fact, "Copilot read b.ts, c.ts, d.ts, e.ts and 1 more, and searched the project.");
    call("bash", { command: "ls" });
    call("view", { path: "/work/shop/a.ts" });
    assert.equal(last().fact, "Copilot read a.ts.");
});

test("only approvals that reach a person ask for a signature", () => {
    const { office, tell, wait, last } = open();
    tell("permission.requested", { requestId: "p1" });
    tell("permission.completed", { requestId: "p1" });
    wait(2000);
    assert.equal(office.snapshot().emails.length, 0);
    tell("permission.requested", { requestId: "p2" });
    wait(2000);
    assert.equal(last().subject, "Needs your signature");
    assert.equal(office.snapshot().status.waiting, true);
    assert.equal(office.log().state, "waiting for the user");
    tell("permission.completed", { requestId: "p2" });
    assert.equal(office.snapshot().status.waiting, undefined);
});

test("three failures in a row mean training, once", () => {
    const { office, call } = open();
    const training = () => office.snapshot().emails.filter(({ from }) => from === "barb").length;
    for (let i = 0; i < 4; i++) call("bash", { command: "make" }, { success: false });
    assert.equal(training(), 1);
    call("bash", { command: "make" });
    for (let i = 0; i < 2; i++) call("bash", { command: "make" }, { success: false });
    assert.equal(training(), 1);
});

test("messages that a person didn't send don't open a request", () => {
    const { office, tell } = open();
    tell("user.message", { source: "skill-x" });
    tell("user.message", { isAutopilotContinuation: true });
    tell("user.message", {}, { agentId: "sub" });
    assert.equal(office.snapshot().request, null);
});

test("the same event counts once, and unknown events are ignored", () => {
    const { office } = open();
    const event = { id: "same", type: "user.message", data: {}, timestamp: new Date(START).toISOString() };
    assert.equal(office.handle(event), true);
    assert.equal(office.handle(event), false);
    assert.equal(office.handle({ id: "x", type: "assistant.message", data: { content: "SECRET" } }), false);
    assert.equal(office.handle(undefined), false);
});

test("a meeting ends by itself", () => {
    const { office, wait } = open();
    assert.deepEqual(office.callMeeting("  "), { topic: "Quick sync", attending: 10 });
    assert.equal(office.snapshot().meeting.topic, "Quick sync");
    wait(21_000);
    assert.equal(office.snapshot().meeting, null);
});

test("a long day stays a reasonable size", () => {
    const { office, call } = open();
    for (let i = 0; i < 300; i++) call("bash", { command: "make" }, { success: i % 2 === 0 });
    assert.equal(office.snapshot().emails.length, 80);
    assert.equal(office.log().failedSteps.length, 50);
});

test("only files that are known to have changed are listed", () => {
    const { office, call, ask, tell, last } = open();
    ask();
    call("apply_patch", "*** Begin Patch");
    assert.equal(last().fact, "Copilot changed a file, but the event didn't say which one.");
    call("bash", { command: "sed -i s/a/b/ z.ts" });
    assert.deepEqual(office.log().filesChanged, []);
    call("apply_patch", "*** Begin Patch", { fileEdits: [{ path: "/work/shop/a.ts", kind: "edit" }, { path: "/work/shop/b.ts", kind: "delete" }] });
    assert.equal(last().fact, "Copilot deleted b.ts.");
    call("apply_patch", "*** Begin Patch", { success: false, fileEdits: [{ path: "/work/shop/c.ts", kind: "create" }] });
    assert.equal(last().fact, "Copilot couldn't change a file.");
    tell("session.idle");
    assert.match(last().fact, /3 files changed/);
    assert.deepEqual(office.log().filesChanged.map(({ path, created, deleted }) => [path, created, deleted]), [["a.ts", false, false], ["b.ts", false, true], ["c.ts", true, false]]);
});

test("a sub-agent going quiet doesn't end the request", () => {
    const { office, ask, tell, last } = open();
    ask();
    tell("tool.execution_start", { toolCallId: "long", toolName: "bash", arguments: { command: "npm test" } });
    tell("session.idle", {}, { agentId: "helper" });
    assert.equal(office.log().state, "working");
    tell("tool.execution_complete", { toolCallId: "long", success: true });
    assert.match(last().fact, /Copilot ran npm/);
});
