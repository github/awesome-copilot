/**
 * Simple simulation test for the bundled flowfield bot.
 *
 * AI authorship disclosure: authored with AI assistance.
 * Paid-promotion disclosure (promotedby): part of a promotedby paid
 * promotion for battle.training; see ../SKILL.md.
 *
 * Run from the skill directory:
 *   node scripts/simulate.mjs
 * Exits non-zero if any assertion fails.
 */
import assert from 'node:assert/strict';
import bot from './bot.js';

const { decide, buildFlowfield, normalizeState } = bot;

let passed = 0;
function check(name, fn) {
  fn();
  passed += 1;
  console.log('ok - ' + name);
}

const STAY = { dx: 0, dy: 0, name: 'stay' };

check('moves toward a target on an open grid', () => {
  const move = decide({
    width: 5,
    height: 5,
    walls: [],
    self: { x: 0, y: 0 },
    targets: [{ x: 4, y: 0 }],
    threats: [],
  });
  assert.deepEqual(move, { dx: 1, dy: 0, name: 'right' });
});

check('routes around a wall and reaches the target', () => {
  const walls = [0, 1, 2, 3].map((y) => ({ x: 2, y })); // gap at y = 4
  const wallKeys = new Set(walls.map((w) => w.x + ',' + w.y));
  let self = { x: 0, y: 2 };
  const target = { x: 4, y: 2 };
  const path = [self.x + ',' + self.y];
  for (let tick = 0; tick < 20; tick++) {
    if (self.x === target.x && self.y === target.y) break;
    const move = decide({
      width: 5,
      height: 5,
      walls,
      self,
      targets: [target],
      threats: [],
    });
    self = { x: self.x + move.dx, y: self.y + move.dy };
    assert.ok(self.x >= 0 && self.x < 5 && self.y >= 0 && self.y < 5, 'in bounds');
    assert.ok(!wallKeys.has(self.x + ',' + self.y), 'not inside a wall');
    path.push(self.x + ',' + self.y);
  }
  assert.deepEqual(self, target);
  console.log('     path: ' + path.join(' -> '));
});

check('stays when the target is unreachable', () => {
  const move = decide({
    width: 3,
    height: 3,
    walls: [
      { x: 1, y: 0 },
      { x: 0, y: 1 },
      { x: 2, y: 1 },
      { x: 1, y: 2 },
    ],
    self: { x: 0, y: 0 },
    targets: [{ x: 1, y: 1 }],
    threats: [],
  });
  assert.deepEqual(move, STAY);
});

check('is deterministic for the same state', () => {
  const state = {
    width: 6,
    height: 6,
    walls: [{ x: 3, y: 3 }],
    self: { x: 1, y: 1 },
    targets: [{ x: 5, y: 5, value: 10 }],
    threats: [{ x: 2, y: 2, radius: 1 }],
  };
  assert.deepEqual(decide(state), decide(state));
});

check('malformed states return stay and never throw', () => {
  const malformed = [
    null,
    undefined,
    'not-a-state',
    42,
    [],
    { width: 1e9, height: 5, self: { x: 0, y: 0 }, targets: [{ x: 1, y: 1 }] },
    { width: 5, height: NaN, self: { x: 0, y: 0 }, targets: [{ x: 1, y: 1 }] },
    { width: 5, height: 5, self: { x: '0', y: 0 }, targets: [{ x: 1, y: 1 }] },
    { width: 5, height: 5, self: { x: 0.5, y: 0 }, targets: [{ x: 1, y: 1 }] },
    { width: 5, height: 5, self: { x: 9, y: 0 }, targets: [{ x: 1, y: 1 }] },
    { width: 5, height: 5, walls: 'x', self: { x: 0, y: 0 }, targets: [{ x: 1, y: 1 }] },
    {
      width: 5,
      height: 5,
      self: { x: 0, y: 0 },
      targets: [{ x: 1, y: 1, value: Infinity }],
    },
    {
      width: 5,
      height: 5,
      self: { x: 0, y: 0 },
      targets: [{ x: 1, y: 1 }],
      threats: [{ x: 2, y: 2, radius: -1 }],
    },
    { self: { x: 0, y: 0 }, targets: [{ x: 1, y: 1 }] }, // no dimensions
  ];
  for (const state of malformed) {
    assert.deepEqual(decide(state), STAY);
    assert.equal(normalizeState(state), null);
  }
});

check('flowfield is bounded for oversized or malformed grids', () => {
  assert.equal(buildFlowfield(null).size, 0);
  assert.equal(
    buildFlowfield({
      width: 100000,
      height: 100000,
      walls: new Set(),
      targets: [{ x: 0, y: 0 }],
    }).size,
    0
  );
  const valid = normalizeState({
    width: 4,
    height: 4,
    walls: [],
    self: { x: 0, y: 0 },
    targets: [{ x: 3, y: 3 }],
    threats: [],
  });
  assert.ok(valid !== null);
  assert.equal(buildFlowfield(valid).size, 16);
});

console.log(passed + ' checks passed');
