import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const CONTROLLER_PATH = path.join(__dirname, "controller.js");
const SOURCE = fs.readFileSync(CONTROLLER_PATH, "utf8");
const FP = 65536;

function loadController() {
  const sandbox = { Math, Number, Array, ArrayBuffer, Uint8Array, Int16Array, Int32Array, Map, Object, Boolean };
  sandbox.globalThis = sandbox;
  vm.runInNewContext(SOURCE, sandbox, { filename: "controller.js", timeout: 1000 });
  assert.equal(typeof sandbox.controller, "object", "controller must assign globalThis.controller");
  assert.equal(typeof sandbox.controller.hello, "function", "controller must expose hello(h)");
  assert.equal(typeof sandbox.controller.tick, "function", "controller must expose tick(o)");
  return sandbox.controller;
}

function makeRules(overrides = {}) {
  return {
    season: "s3",
    tickHz: 20,
    maxTicks: 4800,
    friendlyFire: true,
    forestStopsShellsAfter: 4,
    terrainSpeed: [1.0, 0.5, 0, 0.6, 0, 1.6, 0, 1.0, 0],
    hill: { centreOpensAt: 500 },
    units: {
      mbt: {
        air: false,
        radius: Math.round(FP * 0.45),
        turnRate: 48,
        gun: { mode: "direct", maxRange: FP * 30, aimTolerance: 102, antiAir: false },
      },
      apc: {
        air: false,
        radius: Math.round(FP * 0.42),
        turnRate: 64,
        gun: { mode: "direct", maxRange: FP * 14, aimTolerance: 128, antiAir: true },
      },
      scout: {
        air: false,
        radius: Math.round(FP * 0.35),
        turnRate: 85,
        gun: { mode: "direct", maxRange: FP * 18, aimTolerance: 128, antiAir: true },
      },
      drone: {
        air: true,
        radius: Math.round(FP * 0.3),
        turnRate: 128,
        gun: { mode: "none" },
      },
    },
    ...overrides,
  };
}

function makeCityMap(width = 16, height = 16) {
  const terrain = new Array(width * height).fill(0);
  // Place a vertical row of Season 3 buildings (terrain class 8) blocking y=0..11, leaving a gap at y=12..15.
  for (let y = 0; y < 12; y++) {
    terrain[y * width + 8] = 8;
  }
  return { width, height, terrain, heights: new Array(width * height).fill(10) };
}

test("draft returns a legal Season 3 squad within budget and roster", () => {
  const ctrl = loadController();
  const draftSpec = {
    roster: ["scout", "mbt", "artillery", "drone", "missile", "engineer", "apc"],
    costs: { scout: 2, mbt: 4, artillery: 4, drone: 2, missile: 4, engineer: 3, apc: 3 },
    budget: 12,
    min: 3,
    max: 5,
    default: ["scout", "mbt", "artillery"],
  };
  const pick = ctrl.draft({ draft: draftSpec });
  assert.ok(Array.isArray(pick));
  assert.ok(pick.length >= draftSpec.min && pick.length <= draftSpec.max);
  const totalCost = pick.reduce((sum, kind) => sum + draftSpec.costs[kind], 0);
  assert.ok(totalCost <= draftSpec.budget, `draft cost ${totalCost} exceeds budget ${draftSpec.budget}`);
  for (const kind of pick) {
    assert.ok(draftSpec.roster.includes(kind), `unknown kind ${kind}`);
  }
  assert.equal(ctrl.draft({}), undefined);
});

test("navigates around Season 3 class-8 buildings and emits integer orders", () => {
  const ctrl = loadController();
  const map = makeCityMap();
  const objectives = [{ x: 13 * FP + FP / 2, y: 5 * FP + FP / 2, radius: FP * 3, weight: 2, owner: null, state: "empty" }];
  ctrl.hello({ side: 0, rules: makeRules(), map, objectives });

  const res = ctrl.tick({
    tick: 60,
    side: 0,
    canMove: true,
    units: [{ id: 1, kind: "mbt", alive: true, x: 6 * FP + FP / 2, y: 5 * FP + FP / 2, heading: 0, turret: 0, reload: 0, ammo: 18, blocked: false }],
    contacts: [],
    incoming: [],
    objectives,
  });

  assert.equal(res.units.length, 1);
  const ord = res.units[0];
  assert.equal(ord.id, 1);
  assert.ok(Number.isInteger(ord.throttle) && ord.throttle >= -FP && ord.throttle <= FP);
  assert.ok(Number.isInteger(ord.steer) && ord.steer >= -FP && ord.steer <= FP);
  // Facing east (0) toward the class-8 wall at x=8; BFS gap is south (+y), so steer must be positive.
  assert.ok(ord.steer > 0, `expected positive steer south around class-8 building, got ${ord.steer}`);
});

test("blocks direct fire when a friendly ground hull is in the firing lane", () => {
  const ctrl = loadController();
  const map = { width: 20, height: 20, terrain: new Array(400).fill(0), heights: new Array(400).fill(10) };
  ctrl.hello({ side: 0, rules: makeRules({ friendlyFire: true }), map, objectives: [] });

  const enemy = { id: 99, kind: "mbt", x: 15 * FP, y: 10 * FP, hpFrac: FP };
  const shooter = { id: 1, kind: "mbt", alive: true, x: 5 * FP, y: 10 * FP, heading: 0, turret: 0, reload: 0, ammo: 18, blocked: false };
  const blockingAlly = { id: 2, kind: "apc", alive: true, x: 10 * FP, y: 10 * FP, heading: 0, turret: 0, reload: 10, ammo: -1, blocked: false };

  const blockedRes = ctrl.tick({
    tick: 100,
    side: 0,
    canMove: true,
    units: [shooter, blockingAlly],
    contacts: [enemy],
    incoming: [],
    objectives: [],
  });
  const shooterBlockedOrder = blockedRes.units.find(u => u.id === 1);
  assert.equal(shooterBlockedOrder.fire, undefined, "must not fire through a friendly ground hull");

  const clearAlly = { ...blockingAlly, y: 14 * FP };
  const clearRes = ctrl.tick({
    tick: 101,
    side: 0,
    canMove: true,
    units: [shooter, clearAlly],
    contacts: [enemy],
    incoming: [],
    objectives: [],
  });
  const shooterClearOrder = clearRes.units.find(u => u.id === 1);
  assert.equal(shooterClearOrder.fire, true, "must fire when lane is clear");
});

test("respects Season 3 antiAir separation for drones", () => {
  const ctrl = loadController();
  const map = { width: 20, height: 20, terrain: new Array(400).fill(0), heights: new Array(400).fill(10) };
  ctrl.hello({ side: 0, rules: makeRules(), map, objectives: [] });

  const drone = { id: 77, kind: "drone", x: 12 * FP, y: 10 * FP, hpFrac: FP };
  const res = ctrl.tick({
    tick: 120,
    side: 0,
    canMove: true,
    units: [
      { id: 1, kind: "mbt", alive: true, x: 5 * FP, y: 10 * FP, heading: 0, turret: 0, reload: 0, ammo: 18, blocked: false },
      { id: 2, kind: "scout", alive: true, x: 5 * FP, y: 11 * FP, heading: 0, turret: 0, reload: 0, ammo: -1, blocked: false },
    ],
    contacts: [drone],
    incoming: [],
    objectives: [],
  });

  const mbtOrder = res.units.find(u => u.id === 1);
  const scoutOrder = res.units.find(u => u.id === 2);
  assert.equal(mbtOrder.fire, undefined, "MBT main gun (antiAir: false) should not fire at a drone");
  assert.equal(scoutOrder.fire, true, "scout (antiAir: true) should engage an in-range drone");
});

test("evades incoming artillery impact zones", () => {
  const ctrl = loadController();
  const map = { width: 20, height: 20, terrain: new Array(400).fill(0), heights: new Array(400).fill(10) };
  ctrl.hello({ side: 0, rules: makeRules(), map, objectives: [] });

  const res = ctrl.tick({
    tick: 200,
    side: 0,
    canMove: true,
    units: [{ id: 1, kind: "mbt", alive: true, x: 10 * FP, y: 10 * FP, heading: 0, turret: 0, reload: 0, ammo: 18, blocked: false }],
    contacts: [],
    incoming: [{ x: 10 * FP - FP, y: 10 * FP, ticks: 20 }],
    objectives: [],
  });
  const ord = res.units[0];
  assert.ok(ord.throttle > 0, "unit should move away from incoming artillery splash");
});

test("handles malformed observations safely without throwing or mutating inputs", () => {
  const ctrl = loadController();
  assert.deepEqual(JSON.parse(JSON.stringify(ctrl.tick(null))), { units: [] });
  assert.deepEqual(JSON.parse(JSON.stringify(ctrl.tick({}))), { units: [] });

  // Oversized / malformed map must not trigger unbounded BFS allocation.
  ctrl.hello({ side: 0, rules: makeRules(), map: { width: 10000, height: 10000, terrain: [] }, objectives: [{ x: 0, y: 0 }] });
  const frozenObs = Object.freeze({
    tick: 1,
    side: 0,
    canMove: true,
    units: Object.freeze([Object.freeze({ id: 1, kind: "mbt", alive: true, x: Number.NaN, y: 0, heading: 0, turret: 0 })]),
    contacts: Object.freeze([Object.freeze({ id: 2, kind: "mbt", x: Number.POSITIVE_INFINITY, y: 0 })]),
    incoming: Object.freeze([]),
    objectives: Object.freeze([]),
  });
  const res = ctrl.tick(frozenObs);
  assert.deepEqual(JSON.parse(JSON.stringify(res)), { units: [] });
});

test("exact DDA grid traversal blocks direct shots clipping a building corner", () => {
  const ctrl = loadController();
  const terrain = new Array(20 * 20).fill(0);
  // Building at tile (6, 5) clipped by diagonal ray from (5.5, 5.45) to (10.5, 10.45)
  terrain[5 * 20 + 6] = 8;
  const map = { width: 20, height: 20, terrain, heights: new Array(400).fill(10) };
  ctrl.hello({ side: 0, rules: makeRules(), map, objectives: [] });

  const shooter = { id: 1, kind: "mbt", alive: true, x: Math.round(5.5 * FP), y: Math.round(5.45 * FP), heading: 512, turret: 512, reload: 0, ammo: 18, blocked: false };
  const enemy = { id: 2, kind: "mbt", x: Math.round(10.5 * FP), y: Math.round(10.45 * FP), hpFrac: FP };
  const res = ctrl.tick({ tick: 130, side: 0, canMove: true, units: [shooter], contacts: [enemy], incoming: [], objectives: [] });
  assert.equal(res.units[0].fire, undefined, "must not fire when a building tile is clipped near its corner");
});

test("evaluates AA secondary weapon independently when primary direct gun is non-AA", () => {
  const ctrl = loadController();
  const map = { width: 20, height: 20, terrain: new Array(400).fill(0), heights: new Array(400).fill(10) };
  const rules = makeRules();
  rules.units.mbt.secondary = { maxRange: FP * 12, antiAir: true, aimTolerance: 128 };
  ctrl.hello({ side: 0, rules, map, objectives: [] });

  const drone = { id: 77, kind: "drone", x: 12 * FP, y: 10 * FP, hpFrac: FP };
  const mbt = { id: 1, kind: "mbt", alive: true, x: 5 * FP, y: 10 * FP, heading: 0, turret: 0, reload: 0, reload2: 0, ammo: 18, blocked: false };
  const res = ctrl.tick({ tick: 140, side: 0, canMove: true, units: [mbt], contacts: [drone], incoming: [], objectives: [] });
  assert.equal(res.units[0].fire, true, "unit with AA secondary must fire at an in-range drone even if primary is non-AA direct");

  // Ready secondary must also fire on a ground target while primary is reloading, and out-of-range drone must not outrank in-range ground scout.
  const farDrone = { id: 78, kind: "drone", x: 18 * FP, y: 10 * FP, hpFrac: FP };
  const groundScout = { id: 79, kind: "scout", x: 14 * FP, y: 10 * FP, hpFrac: FP };
  const reloadingMbt = { ...mbt, reload: 10, reload2: 0 };
  const res2 = ctrl.tick({ tick: 141, side: 0, canMove: true, units: [reloadingMbt], contacts: [farDrone, groundScout], incoming: [], objectives: [] });
  assert.equal(res2.units[0].fire, true, "ready secondary must fire at in-range ground contact while primary reloads");
});
