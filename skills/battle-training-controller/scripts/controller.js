// battle.training Season 3 ("Combined Arms", s3.0.1) reference controller.
// Classic ES2023 script (no import/export) compatible with QuickJS and local-test.mjs.
// Assigns globalThis.controller = { draft(h), hello(h), tick(o) }.

(() => {
  const FP = 65536;
  const FULL = 4096;
  const HALF = FULL / 2;
  const MAX_MAP_CELLS = 65536;
  const UNREACHABLE = 32767;
  const CARDINAL_DIRS = Object.freeze([
    Object.freeze([1, 0]),
    Object.freeze([-1, 0]),
    Object.freeze([0, 1]),
    Object.freeze([0, -1]),
  ]);
  const STEER_OFFSETS = Object.freeze([0, 256, -256, 512, -512, 768, -768, 1024, -1024]);

  const state = {
    rules: null,
    map: null,
    side: 0,
    width: 0,
    height: 0,
    passableGrid: null,
    clearanceGrid: null,
    objectiveFields: [],
    centerPoint: [0, 0],
    blockedTicks: new Map(),
  };

  function clampInt(value, min, max) {
    if (!Number.isFinite(value)) return 0;
    const rounded = Math.round(value);
    if (rounded < min) return min;
    if (rounded > max) return max;
    return rounded;
  }

  function dist(ax, ay, bx, by) {
    return Math.hypot(bx - ax, by - ay);
  }

  function angleTo(ax, ay, bx, by) {
    const raw = Math.round((Math.atan2(by - ay, bx - ax) / (2 * Math.PI)) * FULL);
    return ((raw % FULL) + FULL) & (FULL - 1);
  }

  function angleDiff(from, to) {
    const d = (to - from) & (FULL - 1);
    return d > HALF ? d - FULL : d;
  }

  function tileIndex(tx, ty) {
    if (tx < 0 || ty < 0 || tx >= state.width || ty >= state.height) return -1;
    return ty * state.width + tx;
  }

  function isPassableTile(tx, ty) {
    const idx = tileIndex(tx, ty);
    if (idx < 0 || !state.passableGrid) return false;
    return state.passableGrid[idx] === 1;
  }

  function isPassableCoord(x, y) {
    if (!Number.isFinite(x) || !Number.isFinite(y)) return false;
    return isPassableTile(Math.floor(x / FP), Math.floor(y / FP));
  }

  function buildPassability(rules, map) {
    const width = Number.isInteger(map?.width) && map.width > 0 ? map.width : 0;
    const height = Number.isInteger(map?.height) && map.height > 0 ? map.height : 0;
    const total = width * height;
    if (total === 0 || total > MAX_MAP_CELLS || !Array.isArray(map.terrain) && !ArrayBuffer.isView(map.terrain)) {
      return { width: 0, height: 0, passable: null, clearance: null };
    }
    const speedTable = rules?.terrainSpeed;
    const passable = new Uint8Array(total);
    for (let i = 0; i < total && i < map.terrain.length; i++) {
      const cls = map.terrain[i];
      const spd = speedTable && cls !== undefined ? Number(speedTable[cls] ?? 0) : 0;
      passable[i] = spd > 0 ? 1 : 0;
    }

    // Track 1-tile clearance from impassable obstacles so hulls avoid snagging building corners.
    const clearance = new Uint8Array(total);
    for (let ty = 0; ty < height; ty++) {
      for (let tx = 0; tx < width; tx++) {
        const idx = ty * width + tx;
        if (!passable[idx]) continue;
        let openNeighbors = 0;
        for (let dy = -1; dy <= 1; dy++) {
          for (let dx = -1; dx <= 1; dx++) {
            if (dx === 0 && dy === 0) continue;
            const nx = tx + dx;
            const ny = ty + dy;
            if (nx >= 0 && ny >= 0 && nx < width && ny < height && passable[ny * width + nx]) {
              openNeighbors++;
            }
          }
        }
        clearance[idx] = openNeighbors;
      }
    }
    return { width, height, passable, clearance };
  }

  function buildBfsField(goalX, goalY) {
    const { width, height, passableGrid } = state;
    const total = width * height;
    if (!passableGrid || total === 0 || !Number.isFinite(goalX) || !Number.isFinite(goalY)) {
      return null;
    }
    const gx = clampInt(Math.floor(goalX / FP), 0, width - 1);
    const gy = clampInt(Math.floor(goalY / FP), 0, height - 1);

    // Find nearest passable seed tile within a small bounded spiral if objective center is blocked.
    let startIdx = -1;
    for (let r = 0; r <= 6 && startIdx < 0; r++) {
      for (let dy = -r; dy <= r && startIdx < 0; dy++) {
        for (let dx = -r; dx <= r && startIdx < 0; dx++) {
          const idx = tileIndex(gx + dx, gy + dy);
          if (idx >= 0 && passableGrid[idx]) startIdx = idx;
        }
      }
    }
    if (startIdx < 0) return null;

    const distField = new Int16Array(total);
    distField.fill(UNREACHABLE);
    const queue = new Int32Array(total);
    let head = 0;
    let tail = 0;
    distField[startIdx] = 0;
    queue[tail++] = startIdx;

    while (head < tail) {
      const curr = queue[head++];
      const nextDist = distField[curr] + 1;
      const cx = curr % width;
      const cy = (curr - cx) / width;
      for (let i = 0; i < CARDINAL_DIRS.length; i++) {
        const nx = cx + CARDINAL_DIRS[i][0];
        const ny = cy + CARDINAL_DIRS[i][1];
        if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue;
        const nIdx = ny * width + nx;
        if (passableGrid[nIdx] && distField[nIdx] === UNREACHABLE) {
          distField[nIdx] = nextDist;
          queue[tail++] = nIdx;
        }
      }
    }
    return distField;
  }

  function nextWaypointFromField(field, ux, uy) {
    if (!field || !state.passableGrid) return null;
    const tx = clampInt(Math.floor(ux / FP), 0, state.width - 1);
    const ty = clampInt(Math.floor(uy / FP), 0, state.height - 1);
    const currIdx = tileIndex(tx, ty);
    if (currIdx < 0) return null;

    let bestScore = Infinity;
    let bestTx = tx;
    let bestTy = ty;

    // Look 1-2 tiles ahead along 4-connected steps to smooth movement around city corners.
    for (let i = 0; i < CARDINAL_DIRS.length; i++) {
      const nx = tx + CARDINAL_DIRS[i][0];
      const ny = ty + CARDINAL_DIRS[i][1];
      const nIdx = tileIndex(nx, ny);
      if (nIdx < 0 || !state.passableGrid[nIdx]) continue;
      const d = field[nIdx];
      if (d >= UNREACHABLE) continue;
      // Prefer tiles with higher neighbor clearance to stay off building edges.
      const edgePenalty = state.clearanceGrid ? (8 - state.clearanceGrid[nIdx]) * 0.12 : 0;
      const score = d + edgePenalty;
      if (score < bestScore) {
        bestScore = score;
        bestTx = nx;
        bestTy = ny;
      }
    }

    if (bestTx === tx && bestTy === ty) return null;
    return [bestTx * FP + Math.floor(FP / 2), bestTy * FP + Math.floor(FP / 2)];
  }

  function hasClearDirectLine(u, target, allies, rules) {
    if (!state.map || !state.width || !state.height) return true;
    const terrain = state.map.terrain;
    const d = dist(u.x, u.y, target.x, target.y);
    if (!Number.isFinite(d) || d <= 0) return false;

    // Exact 2D DDA grid traversal visiting every tile crossed by the ray (no missed building corners).
    const x0 = u.x / FP;
    const y0 = u.y / FP;
    const x1 = target.x / FP;
    const y1 = target.y / FP;
    let tx = Math.floor(x0);
    let ty = Math.floor(y0);
    const endTx = Math.floor(x1);
    const endTy = Math.floor(y1);

    const dx = x1 - x0;
    const dy = y1 - y0;
    const stepX = dx > 0 ? 1 : dx < 0 ? -1 : 0;
    const stepY = dy > 0 ? 1 : dy < 0 ? -1 : 0;
    const tDeltaX = stepX !== 0 ? Math.abs(1 / dx) : Infinity;
    const tDeltaY = stepY !== 0 ? Math.abs(1 / dy) : Infinity;
    let tMaxX = stepX > 0 ? ((tx + 1 - x0) * tDeltaX) : stepX < 0 ? ((x0 - tx) * tDeltaX) : Infinity;
    let tMaxY = stepY > 0 ? ((ty + 1 - y0) * tDeltaY) : stepY < 0 ? ((y0 - ty) * tDeltaY) : Infinity;

    const forestStop = Number(rules?.forestStopsShellsAfter ?? 4);
    let forestTiles = 0;
    const speedTable = rules?.terrainSpeed;
    const maxSteps = Math.min(512, Math.abs(endTx - tx) + Math.abs(endTy - ty) + 2);

    for (let step = 0; step < maxSteps; step++) {
      if (tx === endTx && ty === endTy) break;
      if (tMaxX < tMaxY) {
        tx += stepX;
        tMaxX += tDeltaX;
      } else if (tMaxY < tMaxX) {
        ty += stepY;
        tMaxY += tDeltaY;
      } else {
        // Exact corner crossing: check both adjacent tiles along the corner before stepping diagonally.
        const adjA = tileIndex(tx + stepX, ty);
        const adjB = tileIndex(tx, ty + stepY);
        for (const aIdx of [adjA, adjB]) {
          if (aIdx < 0 || aIdx >= terrain.length) return false;
          const aCls = terrain[aIdx];
          if (aCls === 6 || aCls === 8) return false;
          if (speedTable && aCls > 7 && Number(speedTable[aCls] ?? 0) === 0) return false;
        }
        tx += stepX;
        ty += stepY;
        tMaxX += tDeltaX;
        tMaxY += tDeltaY;
      }
      if (tx === endTx && ty === endTy) break;

      const idx = tileIndex(tx, ty);
      if (idx < 0 || idx >= terrain.length) return false;
      const cls = terrain[idx];
      // Ruins (6) and buildings (8, or any non-water/non-rock impassable urban blocker) stop direct shells.
      if (cls === 6 || cls === 8) return false;
      if (cls === 1) {
        forestTiles++;
        if (forestTiles >= forestStop) return false;
      }
      if (speedTable && cls > 7 && Number(speedTable[cls] ?? 0) === 0) return false;
    }

    // Friendly fire check: hold direct fire if any living allied ground hull sits on the firing segment.
    if (rules?.friendlyFire && Array.isArray(allies)) {
      const dx = target.x - u.x;
      const dy = target.y - u.y;
      const lenSq = dx * dx + dy * dy;
      if (lenSq > 0) {
        for (let i = 0; i < allies.length; i++) {
          const ally = allies[i];
          if (!ally || !ally.alive || ally.id === u.id) continue;
          const allySpec = rules.units?.[ally.kind];
          if (allySpec?.air) continue;
          const proj = ((ally.x - u.x) * dx + (ally.y - u.y) * dy) / lenSq;
          if (proj <= 0.02 || proj >= 0.98) continue;
          const closestX = u.x + dx * proj;
          const closestY = u.y + dy * proj;
          const clearance = Number(allySpec?.radius ?? Math.round(FP * 0.45)) + Math.round(FP * 0.55);
          if (dist(ally.x, ally.y, closestX, closestY) < clearance) {
            return false;
          }
        }
      }
    }
    return true;
  }

  function findEvasionGoal(u, incoming, isAir) {
    if (!Array.isArray(incoming) || incoming.length === 0) return null;
    const dangerRadius = FP * 4.5;
    let nearest = null;
    let best = dangerRadius;
    for (let i = 0; i < incoming.length; i++) {
      const shell = incoming[i];
      if (!shell || !Number.isFinite(shell.x) || !Number.isFinite(shell.y)) continue;
      const d = dist(u.x, u.y, shell.x, shell.y);
      if (d < best) {
        best = d;
        nearest = shell;
      }
    }
    if (!nearest) return null;

    const awayAngle = best > 1 ? angleTo(nearest.x, nearest.y, u.x, u.y) : (u.heading + 1024) & (FULL - 1);
    for (let i = 0; i < STEER_OFFSETS.length; i++) {
      const candidate = (awayAngle + STEER_OFFSETS[i]) & (FULL - 1);
      const rad = (candidate / FULL) * 2 * Math.PI;
      const gx = u.x + Math.cos(rad) * FP * 4;
      const gy = u.y + Math.sin(rad) * FP * 4;
      if (isAir || isPassableCoord(gx, gy)) {
        return [gx, gy];
      }
    }
    return null;
  }

  function pickObjectiveIndex(o, u) {
    const objectives = Array.isArray(o.objectives) ? o.objectives : [];
    if (objectives.length === 0) return -1;

    const tick = Number.isFinite(o.tick) ? o.tick : 0;
    const centreOpensAt = Number(state.rules?.hill?.centreOpensAt ?? state.rules?.centreOpensAt ?? 0);
    const ux = clampInt(Math.floor(u.x / FP), 0, Math.max(0, state.width - 1));
    const uy = clampInt(Math.floor(u.y / FP), 0, Math.max(0, state.height - 1));
    const uIdx = tileIndex(ux, uy);

    let bestIdx = -1;
    let bestScore = -1;
    for (let i = 0; i < objectives.length; i++) {
      const obj = objectives[i];
      if (!obj || !Number.isFinite(obj.x) || !Number.isFinite(obj.y)) continue;
      if (obj.owner === state.side && obj.state === "held") continue;

      const isCentre = dist(obj.x, obj.y, state.centerPoint[0], state.centerPoint[1]) < FP * 8;
      // Focus on open flank objectives while the centre point is still locked, unless unlock is imminent.
      const lockDiscount = isCentre && centreOpensAt > 0 && tick + 120 < centreOpensAt ? 0.2 : 1.0;
      const field = state.objectiveFields[i];
      const pathTiles = field && uIdx >= 0 && field[uIdx] < UNREACHABLE
        ? field[uIdx]
        : dist(u.x, u.y, obj.x, obj.y) / FP;
      const weight = Number.isFinite(obj.weight) ? obj.weight : 1;
      const score = (weight * lockDiscount) / (2 + pathTiles);
      if (score > bestScore) {
        bestScore = score;
        bestIdx = i;
      }
    }
    return bestIdx;
  }

  function pickTarget(u, spec, contacts) {
    if (!Array.isArray(contacts) || contacts.length === 0) return null;
    const gun = spec?.gun;
    const sec = spec?.secondary;
    const gunAirRange = gun?.antiAir ? Number(gun.maxRange ?? 0) : 0;
    const secAirRange = sec?.antiAir ? Number(sec.maxRange ?? 0) : 0;
    const canHitAir = gunAirRange > 0 || secAirRange > 0;
    const airRange = Math.max(gunAirRange, secAirRange);
    const groundRange = Math.max(Number(gun?.maxRange ?? 0), Number(sec?.maxRange ?? 0));

    let bestContact = null;
    let bestScore = -Infinity;
    for (let i = 0; i < contacts.length; i++) {
      const c = contacts[i];
      if (!c || !Number.isFinite(c.x) || !Number.isFinite(c.y)) continue;
      const targetIsAir = Boolean(state.rules?.units?.[c.kind]?.air || c.kind === "drone");
      if (targetIsAir && !canHitAir) continue;
      const effectiveRange = targetIsAir ? airRange : groundRange;
      if (effectiveRange <= 0) continue;
      const d = dist(u.x, u.y, c.x, c.y);
      const hpBonus = Number.isFinite(c.hpFrac) ? (1 - c.hpFrac / FP) * 14 : 0;
      const inRangeBonus = d <= effectiveRange ? 14 : 0;
      const threatBonus = c.kind === "mbt" || c.kind === "artillery" ? 3 : 0;
      const score = inRangeBonus + hpBonus + threatBonus - d / (FP * 5);
      if (score > bestScore) {
        bestScore = score;
        bestContact = { contact: c, dist: d, isAir: targetIsAir };
      }
    }
    return bestContact;
  }

  function computeMovement(order, u, spec, goal, field, canMove) {
    if (!canMove || !goal) return;
    const isAir = Boolean(spec?.air);
    const turnRate = Math.max(1, Number(spec?.turnRate ?? 64));

    let waypoint = goal;
    if (!isAir && field) {
      const bfsStep = nextWaypointFromField(field, u.x, u.y);
      if (bfsStep) waypoint = bfsStep;
    }

    let want = angleTo(u.x, u.y, waypoint[0], waypoint[1]);
    if (!isAir) {
      let chosen = want;
      for (let i = 0; i < STEER_OFFSETS.length; i++) {
        const a = (want + STEER_OFFSETS[i]) & (FULL - 1);
        const rad = (a / FULL) * 2 * Math.PI;
        const probeNear = isPassableCoord(u.x + Math.cos(rad) * FP * 0.9, u.y + Math.sin(rad) * FP * 0.9);
        const probeFar = isPassableCoord(u.x + Math.cos(rad) * FP * 1.6, u.y + Math.sin(rad) * FP * 1.6);
        if (probeNear && probeFar) {
          chosen = a;
          break;
        }
      }
      want = chosen;
    }

    const blockedCount = u.blocked ? (state.blockedTicks.get(u.id) ?? 0) + 1 : 0;
    state.blockedTicks.set(u.id, blockedCount);

    if (!isAir && blockedCount > 0) {
      // Back out cleanly and rotate away from a wall/corner rather than oscillating into a building.
      const dir = (u.id + Math.floor(blockedCount / 8)) % 2 === 0 ? 1 : -1;
      order.throttle = clampInt(-Math.round(FP * 0.6), -FP, FP);
      order.steer = clampInt(dir * FP, -FP, FP);
      return;
    }

    const diff = angleDiff(u.heading, want);
    order.steer = clampInt((diff / turnRate) * FP, -FP, FP);
    if (Math.abs(diff) > 768) {
      order.throttle = Math.round(FP * 0.15);
    } else if (Math.abs(diff) > 384) {
      order.throttle = Math.round(FP * 0.55);
    } else {
      order.throttle = FP;
    }
  }

  globalThis.controller = {
    draft(h) {
      const d = h?.draft;
      if (!d || !Array.isArray(d.roster) || !d.costs || !Number.isFinite(d.budget)) {
        return undefined;
      }
      const preferred = h?.map?.family === "city" || h?.map?.family === "bridge"
        ? [
            ["mbt", "apc", "scout", "scout"],
            ["mbt", "mbt", "scout", "scout"],
            ["mbt", "scout", "scout"],
          ]
        : [
            ["mbt", "mbt", "scout", "scout"],
            ["mbt", "apc", "scout", "scout"],
            ["mbt", "scout", "scout"],
          ];
      const minSize = Number.isInteger(d.min) ? d.min : 3;
      const maxSize = Number.isInteger(d.max) ? d.max : 5;
      for (let i = 0; i < preferred.length; i++) {
        const squad = preferred[i];
        if (squad.length < minSize || squad.length > maxSize) continue;
        let cost = 0;
        let valid = true;
        for (let j = 0; j < squad.length; j++) {
          const kind = squad[j];
          if (!d.roster.includes(kind) || !Number.isFinite(d.costs[kind])) {
            valid = false;
            break;
          }
          cost += d.costs[kind];
        }
        if (valid && cost <= d.budget) {
          return squad.slice();
        }
      }
      return Array.isArray(d.default) ? d.default.slice() : undefined;
    },

    hello(h) {
      state.rules = h?.rules ?? null;
      state.map = h?.map ?? null;
      state.side = Number.isInteger(h?.side) ? h.side : 0;
      state.blockedTicks.clear();

      const built = buildPassability(state.rules, state.map);
      state.width = built.width;
      state.height = built.height;
      state.passableGrid = built.passable;
      state.clearanceGrid = built.clearance;
      state.centerPoint = [
        Math.floor(state.width / 2) * FP + Math.floor(FP / 2),
        Math.floor(state.height / 2) * FP + Math.floor(FP / 2),
      ];

      state.objectiveFields = [];
      const objectives = Array.isArray(h?.objectives) ? h.objectives : [];
      for (let i = 0; i < objectives.length && i < 12; i++) {
        const obj = objectives[i];
        state.objectiveFields.push(obj ? buildBfsField(obj.x, obj.y) : null);
      }
    },

    tick(o) {
      if (!o || typeof o !== "object" || !Array.isArray(o.units) || !state.rules || !state.map) {
        return { units: [] };
      }

      const unitsOut = [];
      const canMove = Boolean(o.canMove);
      const contacts = Array.isArray(o.contacts) ? o.contacts : [];
      const objectives = Array.isArray(o.objectives) ? o.objectives : [];

      for (let i = 0; i < o.units.length; i++) {
        const u = o.units[i];
        if (!u || !u.alive || !Number.isInteger(u.id)) continue;
        if (!Number.isFinite(u.x) || !Number.isFinite(u.y)) continue;

        const spec = state.rules.units?.[u.kind];
        if (!spec) continue;

        const order = { id: u.id };
        const isAir = Boolean(spec.air);
        const picked = pickTarget(u, spec, contacts);

        let goal = findEvasionGoal(u, o.incoming, isAir);
        let field = null;
        if (!goal) {
          const objIdx = pickObjectiveIndex(o, u);
          if (objIdx >= 0 && objectives[objIdx]) {
            goal = [objectives[objIdx].x, objectives[objIdx].y];
            field = state.objectiveFields[objIdx] ?? null;
          } else {
            goal = state.centerPoint;
          }
        }

        let haltToShoot = false;
        if (picked) {
          const { contact: target, dist: targetDist, isAir: targetIsAir } = picked;
          const gun = spec.gun ?? { mode: "none" };
          const aimX = Math.round(target.x);
          const aimY = Math.round(target.y);
          const hasAmmo = u.ammo === undefined || u.ammo === -1 || u.ammo > 0;

          if (gun.mode === "direct" && (!targetIsAir || gun.antiAir)) {
            order.aimAt = [aimX, aimY];
            const tol = Number(gun.aimTolerance ?? 102);
            const desiredAngle = angleTo(u.x, u.y, aimX, aimY);
            const aimed = Math.abs(angleDiff(u.turret, desiredAngle)) <= tol;
            const clear = targetIsAir ? Boolean(gun.antiAir) : hasClearDirectLine(u, target, o.units, state.rules);
            if (targetDist <= gun.maxRange && clear && hasAmmo) {
              if (u.kind !== "scout" && (targetDist <= gun.maxRange * 0.85 || (u.reload ?? 0) <= 10)) {
                haltToShoot = true;
              }
              if ((u.reload ?? 1) === 0 && aimed) {
                order.fire = true;
              }
            }
          } else if (gun.mode === "indirect" && !targetIsAir) {
            if (hasAmmo && (u.reload ?? 1) === 0 && targetDist >= gun.minRange && targetDist <= gun.maxRange) {
              order.fire = [aimX, aimY];
            }
          } else if (gun.mode === "lock" || gun.mode === "guided") {
            if (Number.isInteger(target.id) && targetDist <= gun.maxRange) {
              order.target = target.id;
              const lockNeeded = Number(gun.lockTicks ?? 50);
              if (hasAmmo && (u.reload ?? 1) === 0 && u.lockTarget === target.id && (u.lockTicks ?? 0) >= lockNeeded && targetDist >= (gun.minRange ?? 0)) {
                order.fire = true;
              }
            }
          }

          // Evaluate secondary weapon whenever the primary did not emit a fire order (e.g. AA secondary or primary reloading).
          if (order.fire === undefined && spec.secondary && targetDist <= spec.secondary.maxRange) {
            const secAllowed = !targetIsAir || Boolean(spec.secondary.antiAir);
            const secClear = targetIsAir ? secAllowed : hasClearDirectLine(u, target, o.units, state.rules);
            if (secAllowed && secClear) {
              order.aimAt = [aimX, aimY];
              const secTol = Number(spec.secondary.aimTolerance ?? gun.aimTolerance ?? 128);
              const secAimed = Math.abs(angleDiff(u.turret ?? u.heading, angleTo(u.x, u.y, aimX, aimY))) <= secTol;
              if ((u.reload2 ?? 1) === 0 && secAimed) {
                order.fire = true;
              }
            }
          }
        }

        if (haltToShoot && canMove && !findEvasionGoal(u, o.incoming, isAir)) {
          order.throttle = 0;
          order.steer = 0;
        } else {
          computeMovement(order, u, spec, goal, field, canMove);
        }

        unitsOut.push(order);
      }

      return { units: unitsOut };
    },
  };
})();
