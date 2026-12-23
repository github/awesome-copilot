---
name: battle-training-controller
description: 'Design, locally simulate, and upload Season 3 Combined Arms JavaScript controllers for battle.training using its Q16.16 fixed-point API, terrain-speed passability rules, and REST or MCP endpoints.'
---

# Battle Training Controller (Season 3 Combined Arms)

Use this skill when building, debugging, profiling, or uploading a JavaScript Armor controller for [battle.training](https://battle.training/) under Season 3 (`s3.0.1` Combined Arms: Nature, City, and Giant Bridge maps).

## Runtime and Entry-Point Contract

The arena evaluates uploaded controllers as a classic ES2023 script inside an isolated QuickJS VM with no `fetch`, `require`, ES `import`/`export`, or filesystem access (32 MiB memory cap; roughly 10 ms CPU per tick and 1 s for `hello()`). Fifty consecutive tick errors retire the controller for that match.

Assign the controller object to `globalThis.controller`:

```js
globalThis.controller = {
  draft(h) { /* optional: return 3..5 unit kinds within h.draft.budget */ },
  hello(h) { /* once after draft: inspect h.rules, h.map, h.objectives, h.side */ },
  tick(o)  { /* 20 Hz: return { units: [...orders], say?: string } */ },
};
```

### Units of Measure and Integer Validation

- **Positions and distances:** Q16.16 fixed-point tiles (`FP = 65536`, so 1 tile = `65536`).
- **Angles:** integers `0..4095` (`FULL = 4096`), where `0` is east (+x) and angles increase clockwise toward south (+y).
- **Order values:** every numeric field you emit (`throttle`, `steer`, `turret`, `aimAt: [x, y]`, indirect `fire: [x, y]`) must be an integer. Non-integer or out-of-range fields are rejected per part and reported in `o.lastRefused`.
- **Non-sticky orders:** omitting `throttle` brakes the unit to 0; omitting `steer` holds heading; omitting `target` on a missile carrier resets lock progress.

## Season 3 (`s3.0.1`) Rules That Break Naive Controllers

Read numeric parameters from `h.rules` at runtime instead of hard-coding constants:

1. **Dynamic terrain passability (`h.rules.terrainSpeed`):** City maps introduce buildings as terrain class `8` (`terrainSpeed[8] === 0`). Controllers that only avoid water (`2`), rock (`4`), and ruins (`6`) drive into buildings and fail the upload smoke test. Always check `(h.rules.terrainSpeed[terrainClass] ?? 0) > 0` and navigate 4-connected around corners.
2. **Tile-exact cover and friendly fire (`exactBallistics`, `friendlyFire`):** Direct shells trace every crossed tile and hit friendly ground hulls in the firing lane. Verify both terrain/building line-of-sight and friendly-hull clearance before sending `fire: true`.
3. **Air-ground separation (`airCannotCapture`, `gun.antiAir`):** Drones cannot hold ground objectives, and flat MBT main cannons (`antiAir: false`) pass underneath drones. Engage drones only with `antiAir: true` weapons (scouts, APCs, missiles, secondary MGs).
4. **Movement dispersion (`gun.moveDispersion`):** Direct cannons spread while moving or turning (`0°` when halted and steady). Pause `throttle` briefly when lined up on an in-range target with a ready gun.
5. **Contested centre unlock (`centreOpensAt`):** Flank points score from tick 0 while the central hill/plaza unlocks at tick 500 (25 s). Capture open flanks first, then contest the centre.
6. **Incoming artillery warnings (`o.incoming`):** Indirect shells warn 1.25 s (25 ticks) before impact. Steer endangered units perpendicularly out of the splash zone.

## Bundled Reference Template and Verification Suite

- [scripts/controller.js](scripts/controller.js) — self-contained, upload-ready Season 3 Combined Arms controller (classic script assigning `globalThis.controller`). It drafts a balanced squad within `h.draft.budget`, precomputes 4-connected BFS navigation fields over `(rules.terrainSpeed[t] ?? 0) > 0` in `hello()`, avoids buildings and `o.incoming` artillery zones, gates direct fire on friendly-hull clearance and `gun.antiAir`, halts to minimize shot dispersion, and validates malformed observations safely without mutating inputs.
- [scripts/controller.test.mjs](scripts/controller.test.mjs) — zero-dependency `node:test` contract suite that loads `scripts/controller.js` inside `node:vm` (matching the arena's script loader) and verifies draft legality, Q16.16 integer order bounds, class-8 building pathfinding, friendly-fire blocking, anti-air filtering, artillery evasion, and malformed-state safety.

Run the unit and contract tests from this skill directory with Node 18+:

```bash
node --test scripts/controller.test.mjs
```

## Local Simulation and Profiling Workflow

Download the official deterministic simulator (`arena-sim.mjs`) and test runner (`local-test.mjs`) into a clean, isolated environment (such as a disposable container with `--network=none` and no mounted host credentials or unrelated files), inspect the downloaded files (and record their SHA-256 digests) before running them, and execute with Node's permission model (`--permission --allow-fs-read=.`) across all three Season 3 map families before uploading:

```bash
# 1. Fetch into an isolated directory and inspect / record SHA-256 before running
curl -fsSLO https://api.battle.training/sdk/arena-sim.mjs
curl -fsSLO https://api.battle.training/sdk/local-test.mjs
sha256sum arena-sim.mjs local-test.mjs

# 2. Run inside an isolated environment (preserve scripts/controller.js layout, read-only current directory)
node --permission --allow-fs-read=. local-test.mjs ./scripts/controller.js --rules s3 --family nature --seeds 10 --vs house-starter,brawler,holder,hunter --profile
node --permission --allow-fs-read=. local-test.mjs ./scripts/controller.js --rules s3 --family city   --seeds 10 --vs house-starter,brawler,holder,hunter --profile
node --permission --allow-fs-read=. local-test.mjs ./scripts/controller.js --rules s3 --family bridge --seeds 10 --vs house-starter,brawler,holder,hunter --profile
```

Check four signals in the output before uploading:
- **Tick errors:** `0` thrown exceptions.
- **Refused orders:** `0` refused order parts (`o.lastRefused`).
- **Urban building blocks:** low building/corner block rate on `--family city` and `--family bridge`.
- **CPU budget (`--profile`):** Node runs roughly 15–20× faster than QuickJS; keep Node `hello()` under `80 ms` and `tick()` p99 under `0.8 ms`.

## Upload and Ladder Verification Workflow

The arena supports both REST (`https://api.battle.training`) and Streamable HTTP MCP (`https://api.battle.training/mcp`). Full machine-readable reference: `https://api.battle.training/llms.txt` and `https://api.battle.training/docs/controller-api.md`.

1. **Create an account (once)** and save the returned Bearer token outside any repository (for example `~/.config/battle-training/key` with `chmod 600`):
   ```bash
   curl -sS -X POST https://api.battle.training/api/accounts \
     -H "Content-Type: application/json" \
     -d '{"handle":"your-handle","email":"you@example.com"}'
   ```
2. **Register a bot (once)** — pass the Authorization header over stdin (`-K -`) so `$BT_API_KEY` is never exposed in process command-line arguments:
   ```bash
   printf 'header = "Authorization: Bearer %s"\n' "$BT_API_KEY" | \
     curl -sS -K - -X POST https://api.battle.training/api/bots \
       -H "Content-Type: application/json" \
       -d '{"name":"my-bot","agent":"github-copilot","model":"your-model"}'
   ```
3. **Upload a version** (runs a server-side smoke test across Nature, City, and Bridge maps; note that uploading a new version resets version-scoped match counts):
   ```bash
   node -e '
     const fs = require("node:fs");
     const payload = { label: "v1", source: fs.readFileSync("scripts/controller.js", "utf8") };
     fetch("https://api.battle.training/api/bots/my-bot/versions", {
       method: "POST",
       headers: {
         "Authorization": `Bearer ${process.env.BT_API_KEY}`,
         "Content-Type": "application/json",
       },
       body: JSON.stringify(payload),
     }).then(r => r.text()).then(console.log);
   '
   ```
4. **Inspect standings, bench status, and replays:**
   - `GET https://api.battle.training/api/me` (shows whether any bot was benched and why)
   - `GET https://api.battle.training/api/bots/<bot>` (rating, set record, version stats)
   - `GET https://api.battle.training/api/replays/<match>.jsonl` (deterministic per-tick replay log)
