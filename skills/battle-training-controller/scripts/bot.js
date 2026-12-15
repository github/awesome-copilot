'use strict';

/**
 * battle-training-controller: deterministic flowfield battle bot.
 *
 * AI authorship disclosure: authored with AI assistance; a human
 * contributor is responsible for reviewing it before use.
 * Paid-promotion disclosure (promotedby): this skill is a promotedby
 * paid promotion for battle.training, not an independent review.
 *
 * Adapt only the adapter field names (normalizeState / toAction) to the
 * current official battle.training documentation. The strategy itself
 * is platform-independent and treats the incoming state as untrusted:
 * malformed states return the stay fallback instead of throwing, and
 * the flowfield grid size is hard-capped so it cannot grow unbounded.
 *
 * Usage:
 *   const { decide } = require('./bot.js');
 *   const move = decide(state); // { dx, dy, name }
 *
 * Run the bundled simulation test with:
 *   node scripts/simulate.mjs
 */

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

/**
 * Strictly validate and normalize a raw platform state.
 * Returns null for any malformed state: wrong types, non-finite
 * numbers, fractional or out-of-bounds coordinates, non-array
 * walls/targets/threats, oversized grids, or oversized entity lists.
 * Nothing is coerced; strings that look like numbers are rejected.
 */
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

// Fixed direction order makes tie-breaking deterministic.
const DIRECTIONS = [
  { dx: 0, dy: -1, name: 'up' },
  { dx: 1, dy: 0, name: 'right' },
  { dx: 0, dy: 1, name: 'down' },
  { dx: -1, dy: 0, name: 'left' },
  { dx: 0, dy: 0, name: 'stay' },
];

/**
 * Breadth-first distance field (flowfield) seeded from every target.
 * Re-validates its input so it stays bounded and safe even when called
 * directly with a malformed or oversized state; returns an empty Map
 * in that case. The queue can never exceed width * height cells.
 */
function buildFlowfield(state) {
  const dist = new Map();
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

/**
 * Decide one move for a raw platform state.
 * Never throws: malformed states and unexpected errors (including
 * throwing getters on the input) return the stay fallback.
 */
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
    const valueAt = new Map(state.targets.map((t) => [t.x + ',' + t.y, t.value]));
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

module.exports = {
  decide,
  stayAction,
  buildFlowfield,
  normalizeState,
  DIRECTIONS,
  MAX_GRID_WIDTH,
  MAX_GRID_HEIGHT,
  MAX_GRID_CELLS,
  MAX_ENTITIES,
};
