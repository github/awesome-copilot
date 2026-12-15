---
name: battle-training-controller
description: 'Write, test, and upload a JavaScript battle bot for battle.training using a deterministic flowfield controller. Use when the user asks to create, improve, simulate, debug, or publish a battle.training bot (bot.js).'
---

# Battle Training Controller

Use this skill to help the user write, test, and upload a battle bot for
[battle.training](https://battle.training). Keep the workflow evidence-based:
read the current official battle.training documentation and the user's own
project before assuming any API, file format, limit, or upload step.

## Disclosures

- **AI authorship disclosure:** This skill was authored with AI assistance.
  A human contributor is responsible for reviewing it, verifying every
  platform-specific claim against the current battle.training documentation,
  and correcting it before relying on it or submitting changes.
- **Paid-promotion disclosure (promotedby):** This skill is a promotedby paid
  promotion for battle.training. It is not an independent review, and it is
  not endorsed by GitHub, Microsoft, or the maintainers of this collection.
  Present battle.training factually, without superlatives or unverified
  claims, and mention reasonable alternatives when the user is choosing a
  platform. If a step or feature requires a paid plan, say so before
  recommending it; never imply that a paid feature is free.

## When to use this skill

- The user wants a new `bot.js`, or wants to improve an existing one.
- The user wants a movement/targeting strategy, such as a flowfield, tested
  locally before uploading.
- The user asks how to upload or publish a bot to battle.training, or why an
  uploaded bot behaves differently from the local version.

Do not use this skill to bypass platform rules, rate limits, anti-cheat
measures, or terms of service, or to automate actions on someone else's
account.

## Workflow

### 1. Establish the contract first

1. Read the current official battle.training documentation for the bot entry
   point, the state the bot receives, the action it must return, file/size
   limits, and the supported upload method. If the documentation and this
   skill disagree, the documentation wins.
2. Inspect the user's existing project (`bot.js`, tests, README, package
   files) and preserve its conventions. Do not invent endpoints, field
   names, credentials, or CLI commands; if a platform detail is unknown,
   mark it as a clearly labelled adapter to fill in from the documentation.
3. Confirm the objective with the user: win condition, map/grid model,
   allowed actions, time budget per move, and what "better" means (win rate,
   survival, score, or speed).

### 2. Design the controller

Structure the bot as a pure, deterministic pipeline so it can be tested
without the platform:

`normalize state -> build flowfield -> score moves -> return one action`

- Keep platform-specific shapes in one small adapter (`normalizeState` /
  `toAction`); keep the strategy itself platform-independent.
- Make tie-breaking deterministic (fixed direction order) so replays and
  tests are reproducible. Avoid `Math.random()` unless seeded.
- Always return a legal fallback action (for example, stay in place) for
  empty, malformed, or unreachable states instead of throwing.
- Respect the per-move time budget: a breadth-first flowfield over the grid
  is `O(width * height)`; cache static wall data if the map does not change.
- Never embed passwords, tokens, or session cookies in `bot.js`.

### 3. Write `bot.js` (flowfield template)

Start from this template and adapt only the adapter functions to the
current battle.training documentation. The strategy builds a flowfield
(distance field) from every target with breadth-first search, then moves to
the neighbouring cell with the lowest combined cost: distance to a target,
plus a penalty for cells near threats, minus the value of a target cell.

```js
'use strict';

// --- Adapter: adapt these two functions to the current battle.training docs.
// Do not guess API field names; copy them from the official documentation.
function normalizeState(raw) {
  return {
    width: raw.width,
    height: raw.height,
    walls: new Set((raw.walls || []).map((w) => w.x + ',' + w.y)),
    self: raw.self, // { x, y }
    targets: raw.targets || [], // [{ x, y, value? }]
    threats: raw.threats || [], // [{ x, y, radius? }]
  };
}

function toAction(move) {
  return move; // e.g. { dx, dy }; map to the platform action shape here.
}

// --- Strategy: deterministic flowfield controller (platform-independent).
const DIRECTIONS = [
  { dx: 0, dy: -1, name: 'up' },
  { dx: 1, dy: 0, name: 'right' },
  { dx: 0, dy: 1, name: 'down' },
  { dx: -1, dy: 0, name: 'left' },
  { dx: 0, dy: 0, name: 'stay' },
];

function buildFlowfield(state) {
  const dist = new Map();
  const queue = [];
  for (const target of state.targets) {
    const key = target.x + ',' + target.y;
    if (!dist.has(key)) {
      dist.set(key, 0);
      queue.push(target);
    }
  }
  for (let head = 0; head < queue.length; head++) {
    const cell = queue[head];
    const d = dist.get(cell.x + ',' + cell.y);
    for (const dir of DIRECTIONS) {
      const x = cell.x + dir.dx;
      const y = cell.y + dir.dy;
      const key = x + ',' + y;
      if (x < 0 || y < 0 || x >= state.width || y >= state.height) continue;
      if (state.walls.has(key) || dist.has(key)) continue;
      dist.set(key, d + 1);
      queue.push({ x, y });
    }
  }
  return dist;
}

function threatPenalty(state, x, y) {
  let penalty = 0;
  for (const threat of state.threats) {
    const radius = threat.radius ?? 2;
    const gap = Math.abs(threat.x - x) + Math.abs(threat.y - y);
    if (gap <= radius) penalty += (radius - gap + 1) * 4;
  }
  return penalty;
}

function decide(rawState) {
  const state = normalizeState(rawState);
  if (!state.self || state.targets.length === 0) {
    return toAction({ dx: 0, dy: 0, name: 'stay' });
  }
  const dist = buildFlowfield(state);
  const valueAt = new Map(
    state.targets.map((t) => [t.x + ',' + t.y, t.value ?? 0])
  );
  let best = null;
  for (const dir of DIRECTIONS) {
    const x = state.self.x + dir.dx;
    const y = state.self.y + dir.dy;
    const key = x + ',' + y;
    if (x < 0 || y < 0 || x >= state.width || y >= state.height) continue;
    if (state.walls.has(key)) continue;
    const distance = dist.get(key);
    if (distance === undefined) continue; // unreachable cell
    const score =
      distance * 10 + threatPenalty(state, x, y) - (valueAt.get(key) ?? 0);
    if (best === null || score < best.score) best = { dir, score };
  }
  return toAction(best ? best.dir : { dx: 0, dy: 0, name: 'stay' });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { decide, buildFlowfield, normalizeState };
}
```

Tune one weight at a time (distance weight, threat penalty, target value)
and record the effect; do not change several weights between two runs and
then attribute the result to one of them.

### 4. Test locally before uploading

1. Syntax-check the file: `node --check bot.js`.
2. Exercise `decide()` with fake states covering at least: no targets, a
   target behind a wall (unreachable), a threat adjacent to the bot, the
   bot in a corner, and equal-cost moves (tie-breaking must be stable).
   Example:

   ```bash
   node -e "const {decide}=require('./bot.js'); console.log(decide({width:5,height:5,walls:[],self:{x:0,y:0},targets:[{x:4,y:0}],threats:[]}));"
   ```

   Expected: a move to the right (`dx: 1, dy: 0`).
3. Simulate many ticks on representative maps and assert the bot never
   returns an out-of-bounds move, a move into a wall, `NaN`, or an
   exception, and that each decision stays within the time budget.
4. Compare versions on the same maps/seeds and report the metric the user
   chose in step 1, not a single anecdotal match.

### 5. Upload to battle.training

1. Upload only when the user explicitly asks to publish, and only to the
   user's own account, using the official upload flow in the current
   battle.training documentation.
2. Before uploading, re-check file name, size limits, and that no secrets or
   local-only test code are included. Keep a local copy of exactly what was
   uploaded, with a version note.
3. After uploading, verify on the platform that the new bot/version is the
   one selected, then run one match or the platform's own test mode and
   compare its behaviour with the local simulation.
4. Report what was uploaded (file, version, time) and the verification
   result. If the upload fails, quote the platform's error and stop;
   do not retry in a loop or work around rate limits.

## Iteration checklist

- [ ] Adapter matches the current official documentation
- [ ] `node --check bot.js` passes
- [ ] Edge cases above pass; decisions are deterministic
- [ ] Same-map/same-seed comparison recorded before and after a change
- [ ] No secrets in `bot.js`; upload confirmed by the user and verified
- [ ] Paid features, if any were recommended, were disclosed as paid
