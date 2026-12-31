import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { validateArgs } from "../lib/args.mjs";
import { execHostCommand, inspectHoldoutDir } from "../lib/verify-hooks.mjs";
import { BRIEF, defaultResponder, harness, labels, passed, workspace } from "./helpers.mjs";

const AUTO = { brief: BRIEF, autonomy: "auto", maxFixLoops: 0, skipDeploy: true };
const nodeQuote = process.execPath.includes(" ") ? `"${process.execPath}"` : process.execPath;
const nodeCmd = code => `${nodeQuote} -e ${JSON.stringify(code)}`;

test("validateArgs validates opt-in verifyConfig and keeps it frozen", () => {
    assert.equal(validateArgs({ brief: BRIEF }).verifyConfig, null);
    assert.equal(validateArgs({ brief: BRIEF, verifyConfig: null }).verifyConfig, null);
    assert.equal(validateArgs({ brief: BRIEF, verifyConfig: {} }).verifyConfig, null);
    assert.equal(validateArgs({ brief: BRIEF, verifyConfig: { oracleCmd: "   " } }).verifyConfig, null);

    const cfg = validateArgs({
        brief: BRIEF,
        verifyConfig: { oracleCmd: " npm test ", holdoutDir: "../holdout", mutationCmd: "npm run mutate", timeoutSeconds: 120 },
    }).verifyConfig;
    assert.deepEqual({ ...cfg }, { oracleCmd: "npm test", holdoutDir: "../holdout", mutationCmd: "npm run mutate", timeoutSeconds: 120 });
    assert.ok(Object.isFrozen(cfg));

    const defaults = validateArgs({ brief: BRIEF, verifyConfig: { oracleCmd: "npm test" } }).verifyConfig;
    assert.equal(defaults.timeoutSeconds, 300);
    assert.equal(defaults.holdoutDir, null);
    assert.equal(defaults.mutationCmd, null);

    for (const [bad, message] of [
        [{ brief: BRIEF, verifyConfig: "npm test" }, /verifyConfig must be an object/],
        [{ brief: BRIEF, verifyConfig: [] }, /verifyConfig must be an object/],
        [{ brief: BRIEF, verifyConfig: { oracleCmd: "npm test", extra: true } }, /Unknown args\.verifyConfig keys: extra/],
        [{ brief: BRIEF, verifyConfig: { oracleCmd: 42 } }, /oracleCmd must be a string/],
        [{ brief: BRIEF, verifyConfig: { oracleCmd: "bad\u0000cmd" } }, /must not contain NUL bytes/],
        [{ brief: BRIEF, verifyConfig: { oracleCmd: "x".repeat(2001) } }, /at most 2000 characters/],
        [{ brief: BRIEF, verifyConfig: { holdoutDir: "x".repeat(501) } }, /at most 500 characters/],
        [{ brief: BRIEF, verifyConfig: { oracleCmd: "npm test", timeoutSeconds: 0 } }, /integer from 1 to 3600/],
        [{ brief: BRIEF, verifyConfig: { oracleCmd: "npm test", timeoutSeconds: 3601 } }, /integer from 1 to 3600/],
        [{ brief: BRIEF, verifyConfig: { oracleCmd: "npm test", timeoutSeconds: 1.5 } }, /integer from 1 to 3600/],
        [{ brief: BRIEF, verifyConfig: { timeoutSeconds: 60 } }, /requires at least one of oracleCmd, holdoutDir or mutationCmd/],
    ]) assert.throws(() => validateArgs(bad), message);
});

test("omitting verifyConfig preserves exact existing Verify behavior", async t => {
    const { cwd, home } = await workspace(t);
    const run = harness({ cwd, home, args: AUTO });
    const outcome = await run.attempt();
    assert.equal(outcome.status, "completed");
    assert.equal(outcome.result.status, "verified");

    const reviewCall = run.state.calls.find(call => call.label === "Verify · review");
    assert.ok(reviewCall);
    assert.doesNotMatch(reviewCall.prompt, /Host-executed verification hooks/);

    const record = await run.record();
    assert.deepEqual(record.verifyHooks, []);
    const verifyGate = record.phases.find(entry => entry.phase === "Verify");
    assert.equal(verifyGate.status, "passed");
    assert.equal("hostChecks" in verifyGate, false);
});

test("failing host oracleCmd fails Verify even when review subagent reports passed", async t => {
    const { cwd, home } = await workspace(t);
    const oracleCmd = nodeCmd("process.stdout.write('check-out'); process.stderr.write('oracle-boom'); process.exit(3);");
    const run = harness({
        cwd,
        home,
        args: { ...AUTO, verifyConfig: { oracleCmd } },
        responder: who => (who === "Verify · review"
            ? passed(who, { summary: "Reviewer claims everything passed" })
            : defaultResponder(who)),
    });

    const outcome = await run.attempt();
    assert.deepEqual(outcome, { status: "paused", key: "blocked-verify-r1" });

    const reviewCall = run.state.calls.find(call => call.label === "Verify · review");
    assert.ok(reviewCall);
    assert.match(reviewCall.prompt, /Host-executed verification hooks/);
    assert.match(reviewCall.prompt, /oracleCmd: failed \(exit 3/);
    assert.match(reviewCall.prompt, /oracle-boom/);

    const expectedSha = createHash("sha256").update("check-out\n---stderr---\noracle-boom").digest("hex");
    const record = await run.record();
    assert.equal(record.verifyHooks.length, 1);
    const hook = record.verifyHooks[0];
    assert.equal(hook.phase, "Verify");
    assert.equal(hook.round, 1);
    assert.equal(hook.passed, false);
    assert.equal(hook.checks.length, 1);
    assert.equal(hook.checks[0].name, "oracleCmd");
    assert.equal(hook.checks[0].passed, false);
    assert.equal(hook.checks[0].exitCode, 3);
    assert.equal(hook.checks[0].timedOut, false);
    assert.equal(hook.checks[0].outputSha256, expectedSha);
    assert.equal(hook.checks[0].stdoutTail, "check-out");
    assert.equal(hook.checks[0].stderrTail, "oracle-boom");

    const verifyGate = record.phases.find(entry => entry.phase === "Verify");
    assert.equal(verifyGate.status, "failed");
    assert.match(verifyGate.summary, /^Reported passed, but host verification failed:/);
    assert.match(verifyGate.issues[0], /^Host oracleCmd failed with exit code 3/);
    assert.equal(verifyGate.hostChecks.passed, false);
    assert.equal(verifyGate.evidence[0].source, "host:oracleCmd");
    assert.match(verifyGate.evidence[0].result, new RegExp(`exit 3.*sha256 ${expectedSha.slice(0, 12)}`));
});

test("passing oracleCmd, mutationCmd and isolated holdoutDir record digests without leaking holdout details", async t => {
    const { root, cwd, home } = await workspace(t);
    const holdoutDir = path.join(root, "isolated-holdout-secret-path");
    await mkdir(holdoutDir, { recursive: true });
    await writeFile(path.join(holdoutDir, "sealed-case.txt"), "SUPER_SECRET_HOLDOUT_EXPECTATION_42");

    const oracleCmd = nodeCmd(
        "const fs = require('node:fs'); const path = require('node:path'); "
        + "const dir = process.env.AGENTIC_LOOP_HOLDOUT_DIR; "
        + "if (!dir) process.exit(10); "
        + "const data = fs.readFileSync(path.join(dir, 'sealed-case.txt'), 'utf8'); "
        + "if (data !== 'SUPER_SECRET_HOLDOUT_EXPECTATION_42') process.exit(11); "
        + "process.stdout.write('oracle-ok');",
    );
    const mutationCmd = nodeCmd("process.stdout.write('mutation-ok');");

    const run = harness({
        cwd,
        home,
        args: { ...AUTO, verifyConfig: { oracleCmd, holdoutDir, mutationCmd } },
    });

    const outcome = await run.attempt();
    assert.equal(outcome.status, "completed");
    assert.equal(outcome.result.status, "verified");

    const reviewCall = run.state.calls.find(call => call.label === "Verify · review");
    assert.ok(reviewCall);
    assert.match(reviewCall.prompt, /holdoutDir: passed \(1 files, isolated=true/);
    assert.match(reviewCall.prompt, /oracleCmd: passed \(exit 0/);
    assert.match(reviewCall.prompt, /mutationCmd: passed \(exit 0/);
    // Holdout path, file names and file contents must never leak into subagent prompts or flight records.
    for (const secret of ["isolated-holdout-secret-path", "sealed-case.txt", "SUPER_SECRET_HOLDOUT_EXPECTATION_42"]) {
        assert.ok(!reviewCall.prompt.includes(secret), `prompt leaked ${secret}`);
    }

    const record = await run.record();
    const recordText = JSON.stringify(record);
    for (const secret of ["isolated-holdout-secret-path", "sealed-case.txt", "SUPER_SECRET_HOLDOUT_EXPECTATION_42"]) {
        assert.ok(!recordText.includes(secret), `flight record leaked ${secret}`);
    }

    assert.equal(record.verifyHooks.length, 1);
    const [holdoutCheck, oracleCheck, mutationCheck] = record.verifyHooks[0].checks;
    assert.equal(record.verifyHooks[0].passed, true);
    assert.deepEqual([holdoutCheck.name, holdoutCheck.passed, holdoutCheck.fileCount, holdoutCheck.isolated], ["holdoutDir", true, 1, true]);
    assert.match(holdoutCheck.digest, /^[a-f0-9]{64}$/);
    assert.deepEqual([oracleCheck.name, oracleCheck.passed, oracleCheck.exitCode], ["oracleCmd", true, 0]);
    assert.equal(oracleCheck.outputSha256, createHash("sha256").update("oracle-ok\n---stderr---\n").digest("hex"));
    assert.deepEqual([mutationCheck.name, mutationCheck.passed, mutationCheck.exitCode], ["mutationCmd", true, 0]);

    const verifyGate = record.phases.find(entry => entry.phase === "Verify");
    assert.equal(verifyGate.status, "passed");
    assert.equal(verifyGate.hostChecks.passed, true);
    assert.deepEqual(verifyGate.evidence.slice(0, 3).map(row => row.source), ["host:holdoutDir", "host:oracleCmd", "host:mutationCmd"]);
});

test("fix loop re-runs host oracleCmd and passes Verify once the workspace fix succeeds", async t => {
    const { cwd, home } = await workspace(t);
    const oracleCmd = nodeCmd("const fs = require('node:fs'); if (!fs.existsSync('fixed.flag')) { console.error('missing fixed.flag'); process.exit(1); } console.log('fixed');");
    const run = harness({
        cwd,
        home,
        args: { brief: BRIEF, autonomy: "auto", maxFixLoops: 1, skipDeploy: true, verifyConfig: { oracleCmd } },
        responder: async who => {
            if (who === "Verify · fix 1") await writeFile(path.join(cwd, "fixed.flag"), "ok\n");
            return defaultResponder(who);
        },
    });

    const outcome = await run.attempt();
    assert.equal(outcome.status, "completed");
    assert.equal(outcome.result.status, "verified");
    assert.deepEqual(labels(run.state, "Verify"), ["Verify · lead", "Verify · review", "Verify · fix 1", "Verify · review 2"]);

    const record = await run.record();
    assert.equal(record.verifyHooks.length, 2);
    assert.deepEqual(record.verifyHooks.map(row => [row.step, row.passed, row.checks[0].exitCode]), [
        ["review", false, 1],
        ["review-2", true, 0],
    ]);
    assert.equal(record.phases.find(entry => entry.phase === "Verify").status, "passed");
});

test("failing mutationCmd and missing or empty holdoutDir fail Verify without leaking paths or stale env", async t => {
    const { root, cwd, home } = await workspace(t);
    const emptyDir = path.join(root, "empty-holdout");
    const missingDir = path.join(root, "secret-missing-holdout-path");
    await mkdir(emptyDir, { recursive: true });
    assert.equal((await inspectHoldoutDir(emptyDir, cwd)).passed, false);
    const missingResult = await inspectHoldoutDir(missingDir, cwd);
    assert.equal(missingResult.passed, false);
    assert.ok(!missingResult.error.includes("secret-missing-holdout-path"), "fs error must not leak holdout path");
    assert.match(missingResult.error, /ENOENT/);

    const priorEnv = process.env.AGENTIC_LOOP_HOLDOUT_DIR;
    process.env.AGENTIC_LOOP_HOLDOUT_DIR = path.join(root, "stale-host-holdout");
    t.after(() => {
        if (priorEnv === undefined) delete process.env.AGENTIC_LOOP_HOLDOUT_DIR;
        else process.env.AGENTIC_LOOP_HOLDOUT_DIR = priorEnv;
    });

    const run = harness({
        cwd,
        home,
        args: {
            ...AUTO,
            verifyConfig: {
                oracleCmd: nodeCmd("if (process.env.AGENTIC_LOOP_HOLDOUT_DIR) process.exit(9); process.exit(0);"),
                mutationCmd: nodeCmd("console.error('mutant survived'); process.exit(2);"),
                holdoutDir: missingDir,
            },
        },
    });

    const outcome = await run.attempt();
    assert.deepEqual(outcome, { status: "paused", key: "blocked-verify-r1" });
    const reviewCall = run.state.calls.find(call => call.label === "Verify · review");
    assert.ok(reviewCall && !reviewCall.prompt.includes("secret-missing-holdout-path"), "prompt must not leak missing holdout path");
    const record = await run.record();
    assert.ok(!JSON.stringify(record).includes("secret-missing-holdout-path"), "flight record must not leak missing holdout path");
    const [holdoutCheck, oracleCheck] = record.verifyHooks[0].checks;
    assert.equal(holdoutCheck.passed, false);
    assert.equal(oracleCheck.exitCode, 0, "stale AGENTIC_LOOP_HOLDOUT_DIR must be stripped when holdoutDir fails");
    const gate = record.phases.find(entry => entry.phase === "Verify");
    assert.equal(gate.status, "failed");
    assert.ok(gate.issues.some(issue => /holdoutDir check failed: holdoutDir could not be read \(ENOENT\)/.test(issue)));
    assert.ok(gate.issues.some(issue => /Host mutationCmd failed with exit code 2/.test(issue)));
});

test("host command timeout is captured and fails Verify programmatically", async t => {
    const { cwd, home } = await workspace(t);
    const slow = await execHostCommand(nodeCmd("setTimeout(() => {}, 5000);"), { cwd, timeoutMs: 200 });
    assert.equal(slow.passed, false);
    assert.equal(slow.timedOut, true);
    assert.match(slow.outputSha256, /^[a-f0-9]{64}$/);

    const run = harness({
        cwd,
        home,
        args: { ...AUTO, verifyConfig: { oracleCmd: nodeCmd("setTimeout(() => {}, 5000);"), timeoutSeconds: 1 } },
    });
    const outcome = await run.attempt();
    assert.deepEqual(outcome, { status: "paused", key: "blocked-verify-r1" });
    const record = await run.record();
    assert.equal(record.verifyHooks[0].checks[0].timedOut, true);
    assert.match(record.phases.find(entry => entry.phase === "Verify").issues[0], /Host oracleCmd timed out/);
});

test("resuming after a host-oracle block replays round 1 without re-running it and checks round 2 live", async t => {
    const { cwd, home } = await workspace(t);
    const counterFile = path.join(cwd, "oracle-runs.txt");
    const oracleCmd = nodeCmd(
        "const fs = require('node:fs'); "
        + "fs.appendFileSync('oracle-runs.txt', 'x'); "
        + "if (!fs.existsSync('ready.flag')) process.exit(1);",
    );
    const run = harness({ cwd, home, args: { ...AUTO, verifyConfig: { oracleCmd } } });
    assert.deepEqual(await run.attempt(), { status: "paused", key: "blocked-verify-r1" });

    // Human fixes the workspace during the pause, then resumes.
    await writeFile(path.join(cwd, "ready.flag"), "ok\n");
    const resumed = await run.attempt();
    assert.equal(resumed.status, "completed");
    assert.equal(resumed.result.status, "verified");

    const { readFile } = await import("node:fs/promises");
    const count = (await readFile(counterFile, "utf8")).length;
    assert.equal(count, 2, "round 1 host hook replayed from journal; only round 2 ran live");
    const record = await run.record();
    assert.deepEqual(record.verifyHooks.map(row => [row.round, row.passed]), [[1, false], [2, true]]);
});
