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
- Treat the incoming state as untrusted input. Validate it strictly before
  use: the state and every cell must be plain objects, coordinates and grid
  dimensions must be safe integers inside the grid bounds, optional numbers
  (`value`, `radius`) must be finite and within a sane range, and
  `walls` / `targets` / `threats` must be arrays of bounded length. Reject
  anything else instead of coercing strings or trusting `NaN` / `Infinity`.
- Cap the grid the flowfield will process (the template uses at most
  256 x 256 = 65,536 cells and 4,096 targets/threats). Raise a cap only if
  the official documentation shows larger maps and the per-move time budget
  allows it; never leave the flowfield unbounded, or a malformed huge
  `width` / `height` can hang or exhaust memory.
- Make tie-breaking deterministic (fixed direction order) so replays and
  tests are reproducible. Avoid `Math.random()` unless seeded.
- Always return a legal fallback action (for example, stay in place) for
  empty, malformed, or unreachable states instead of throwing. `decide()`
  must not throw for any input, including `null`, non-objects, wrong types,
  non-finite numbers, or out-of-bounds coordinates.
- Respect the per-move time budget: a breadth-first flowfield over the grid
  is `O(width * height)`; cache static wall data if the map does not change.
- Never embed passwords, tokens, or session cookies in `bot.js`.

### 3. Write `bot.js` (flowfield template)

A ready-to-run copy of this controller is bundled as `scripts/bot.js`, with a simulation test in `scripts/simulate.mjs` (run `node scripts/simulate.mjs` from the skill directory). Start from that file or the template below, and adapt only the adapter functions to the
current battle.training documentation. The strategy builds a flowfield
(distance field) from every target with breadth-first search, then moves to
the neighbouring cell with the lowest combined cost: distance to a target,
plus a penalty for cells near threats, minus the value of a target cell.
`normalizeState` strictly validates types, finite numbers, and bounds and
returns `null` for malformed states; `buildFlowfield` re-checks the grid
caps so it stays bounded even when called directly; and `decide` catches
any unexpected error and returns the `stay` fallback through `toAction` (via `stayAction`), so the platform action shape is applied on every path, including fallbacks.

```js
'use strict';

// Hard caps so a malformed state cannot make the flowfield unbounded.
// Raise them only if the official docs show larger maps and the time
// budget allows it; never remove them.
const MAX_GRID_WIDTH = 256;
const MAX_GRID_HEIGHT = 256;
const MAX_GRID_CELLS = 65536;
const MAX_ENTITIES = 4096;
const MAX_TARGET_VALUE = 1e6;
const STAY = { dx: 0, dy: 0, name: 'stay' };

function isRecord(value) {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isFiniteNumber(value) {
  return typeof value === 'number' && Number.isFinite(value);
}

function isValidGridSize(width, height) {
  return (
    Number.isSafeInteger(width) &&
    Number.isSafeInteger(height) &&
    width >= 1 &&
    height >= 1 &&
    width <= MAX_GRID_WIDTH &&
    height <= MAX_GRID_HEIGHT &&
    width * height <= MAX_GRID_CELLS
  );
}

function normalizeCell(raw, width, height) {
  if (!isRecord(raw)) return null;
  if (!Number.isSafeInteger(raw.x) || !Number.isSafeInteger(raw.y)) return null;
  if (raw.x < 0 || raw.y < 0 || raw.x >= width || raw.y >= height) return null;
  return { x: raw.x, y: raw.y };
}

// --- Adapter: adapt the field names to the current battle.training docs.
// Do not guess API field names; copy them from the official documentation.
// Returns null for any malformed state; never throws for bad input shapes
// (decide() also guards against throwing getters with try/catch).
function normalizeState(raw) {
  if (!isRecord(raw)) return null;
  const { width, height } = raw;
  if (!isValidGridSize(width, height)) return null;

  const self = normalizeCell(raw.self, width, height);
  if (!self) return null;

  const rawWalls = raw.walls === undefined ? [] : raw.walls;
  const rawTargets = raw.targets === undefined ? [] : raw.targets;
  const rawThreats = raw.threats === undefined ? [] : raw.threats;
  if (!Array.isArray(rawWalls) || rawWalls.length > width * height) return null;
  if (!Array.isArray(rawTargets) || rawTargets.length > MAX_ENTITIES) return null;
  if (!Array.isArray(rawThreats) || rawThreats.length > MAX_ENTITIES) return null;

  const walls = new Set();
  for (const rawWall of rawWalls) {
    const wall = normalizeCell(rawWall, width, height);
    if (!wall) return null;
    walls.add(wall.x + ',' + wall.y);
  }
  if (walls.has(self.x + ',' + self.y)) return null;

  const targets = [];
  for (const rawTarget of rawTargets) {
    const target = normalizeCell(rawTarget, width, height);
    if (!target || walls.has(target.x + ',' + target.y)) return null;
    const value = rawTarget.value === undefined ? 0 : rawTarget.value;
    if (!isFiniteNumber(value) || Math.abs(value) > MAX_TARGET_VALUE) return null;
    targets.push({ x: target.x, y: target.y, value });
  }

  const threats = [];
  for (const rawThreat of rawThreats) {
    const threat = normalizeCell(rawThreat, width, height);
    if (!threat) return null;
    const radius = rawThreat.radius === undefined ? 2 : rawThreat.radius;
    if (!isFiniteNumber(radius) || radius < 0 || radius > Math.max(width, height)) {
      return null;
    }
    threats.push({ x: threat.x, y: threat.y, radius });
  }

  return { width, height, walls, self, targets, threats };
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
  // Re-validate even though normalizeState already checked: this function
  // must stay bounded and safe when called directly with anything.
  if (!isRecord(state) || !isValidGridSize(state.width, state.height)) return dist;
  if (!(state.walls instanceof Set)) return dist;
  if (!Array.isArray(state.targets) || state.targets.length > MAX_ENTITIES) return dist;

  const { width, height, walls } = state;
  const queue = [];
  for (const rawTarget of state.targets) {
    const target = normalizeCell(rawTarget, width, height);
    if (!target || walls.has(target.x + ',' + target.y)) return new Map();
    const key = target.x + ',' + target.y;
    if (!dist.has(key)) {
      dist.set(key, 0);
      queue.push(target);
    }
  }
  for (let head = 0; head < queue.length && dist.size < width * height; head++) {
    const cell = queue[head];
    const d = dist.get(cell.x + ',' + cell.y);
    for (const dir of DIRECTIONS) {
      const x = cell.x + dir.dx;
      const y = cell.y + dir.dy;
      const key = x + ',' + y;
      if (x < 0 || y < 0 || x >= width || y >= height) continue;
      if (walls.has(key) || dist.has(key)) continue;
      dist.set(key, d + 1);
      queue.push({ x, y });
    }
  }
  return dist;
}

function threatPenalty(state, x, y) {
  if (!Array.isArray(state.threats)) return 0;
  let penalty = 0;
  for (const threat of state.threats) {
    if (!isRecord(threat) || !isFiniteNumber(threat.radius)) continue;
    if (!Number.isSafeInteger(threat.x) || !Number.isSafeInteger(threat.y)) continue;
    const gap = Math.abs(threat.x - x) + Math.abs(threat.y - y);
    if (gap <= threat.radius) penalty += (threat.radius - gap + 1) * 4;
  }
  return Number.isFinite(penalty) ? penalty : 0;
}

// Every fallback goes through toAction so the platform action shape
// is applied consistently; only if the adapter itself throws do we
// return the raw stay move as a last resort.
function stayAction() {
  try {
    return toAction({ ...STAY });
  } catch {
    return { ...STAY };
  }
}

function decide(rawState) {
  try {
    const state = normalizeState(rawState);
    if (!state || state.targets.length === 0) return stayAction();
    const dist = buildFlowfield(state);
    if (dist.size === 0) return stayAction();
    const valueAt = new Map(
      state.targets.map((t) => [t.x + ',' + t.y, t.value])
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
      if (!Number.isFinite(score)) continue;
      if (best === null || score < best.score) best = { dir, score };
    }
    return best ? toAction(best.dir) : stayAction();
  } catch {
    return stayAction(); // malformed state: never throw, stay in place
  }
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
3. Exercise malformed states and assert `decide()` returns the `stay`
   fallback and never throws, for example: `decide(null)`, `decide('x')`,
   a state with `width: 1e9` or `height: NaN`, string or fractional
   coordinates, out-of-bounds `self` / targets, `walls` that is not an
   array, a target with `value: Infinity`, and a threat with
   `radius: -1`. Also assert `buildFlowfield` returns an empty map for an
   oversized or malformed grid instead of allocating an unbounded field.
4. Simulate many ticks on representative maps and assert the bot never
   returns an out-of-bounds move, a move into a wall, `NaN`, or an
   exception, and that each decision stays within the time budget.
5. Compare versions on the same maps/seeds and report the metric the user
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
- [ ] Malformed states return `stay` and never throw; grid size is capped
- [ ] Same-map/same-seed comparison recorded before and after a change
- [ ] No secrets in `bot.js`; upload confirmed by the user and verified
- [ ] Paid features, if any were recommended, were disclosed as paid
