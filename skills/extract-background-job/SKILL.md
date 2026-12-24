---
name: 'extract-background-job'
description: 'Move a slow, deterministic TypeScript calculation out of a web request into a first background job. Use when a route times out and the team has no worker yet. Check replay, bounded input, cancellation and recovery from a lost submission receipt.'
---

# Extract a first background job

Use this when a server route spends most of its time calculating a result and a client can come back for it later. Start by tracing one request from authentication to the response. Show the developer which lines can move, which must stay and where the result will be read.

## Find a safe boundary

1. Measure the calculation separately from database reads and response delivery. If the wait is a slow query or an upstream API, address that bottleneck first.
2. Leave authorization, secrets, database access and external writes in the app. Pass a small, bounded snapshot into a function that returns JSON. Freeze the seed, time and input revision if they affect the result. If the input cannot leave the app, keep the worker in its trust boundary.
3. Check the team's existing platform for durable jobs, execution limits and result retention. A detached promise can disappear on restart. A worker thread can free the event loop but shares the process lifetime.

## Prove the calculation locally

Review [the TypeScript calculation](assets/jobs/simulate.ts), [synthetic input](assets/input.json) and [test](scripts/check.mjs). The [local module setting](package.json) lets the test run inside a CommonJS project without changing the app or installing dependencies.

Run the test from this skill directory with a current Node.js 24.x release.

```sh
node scripts/check.mjs
```

The fixture simulates 20 sequential steps of 1–100 ms each. With seed 7, exactly 2,373 of 10,000 trials exceed 1,100 ms. It illustrates repeatable CPU work and makes no prediction about real latency. The test replays the same input, rejects excess work and checks a pre-aborted signal. A synchronous loop cannot receive timer-driven cancellation on the same thread while busy. Use a supervisor deadline or yield between chunks if cancellation must interrupt work.

Replace the simulation with the extracted function. Compare its output with the old route on a fixed fixture. Report input bytes, elapsed time and result bytes before selecting a runner.

## Survive a lost response

- Save an owner-scoped request ID, immutable input and job version in durable storage before submission. Use a unique constraint and reject conflicting input for the same request. Pass the same stable ID as the runner's idempotency key where supported.
- Persist the returned run ID and return HTTP 202 with an app-owned status URL. If the receipt is lost, look up the original submission. Repeat it only within the runner's deduplication window, with identical parameters, and only if a first launch now would be acceptable. Otherwise keep the request unresolved.
- Check ownership on every read. Distinguish a pending run, a failed run and a completed run whose result is unavailable. Save the verified result before marking the app request delivered. Keep any one-time write behind a unique request key.
- Test by dropping the acknowledgement after acceptance, restarting the app and reopening the request. Verify one logical submission and one delivered result even if attempts repeat. Confirm another user cannot read either the status or result.

## Optional managed example

For a project already choosing Primitive Systems, [the adapter](assets/jobs/latency.ts) and [manifest](assets/jobs/latency.json) wrap the same calculation with a 120-second timeout and up to two attempts. The contributor is affiliated with Primitive Systems. Hosted execution can cost money and the job has no outbound network access.

In a separate test project with the [signed SDK and CLI 0.2.0](https://primitivesystems.dev/docs/install), Zod 4 and esbuild 0.28.2, copy the contents of `assets/` into the project without overwriting files. Validate locally:

```sh
./node_modules/.bin/primitivectl validate jobs/latency.ts --json
```

Expect an offline preview. Stop there unless the developer authorizes deployment and a potentially billable run. For an authorized development project, follow the [CLI guide](https://primitivesystems.dev/docs/cli) to deploy `jobs/latency.ts`. Use the saved request ID and the returned run ID in these commands:

```sh
./node_modules/.bin/primitivectl run latency --input-file input.json --idempotency-key "${REQUEST_ID:?}" --json
./node_modules/.bin/primitivectl status "${RUN_ID:?}" --json
```

The status command can succeed while the job is still pending. It omits the output. On the server, use a read-scoped SDK client for the saved run ID after verifying the owner:

```ts
const run = await jobs.runs.get(runId);
if (run.status === 'succeeded' && run.output != null) {
  // Compare with the local fixture before wiring the result into the route.
  assert.deepEqual(run.output, { trials: 10000, overBudget: 2373 });
}
```

Use Node's `node:assert/strict` for this fixture check. If a successful run has no retained output, report it as unavailable. Do not automatically submit a replacement.
