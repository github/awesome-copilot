import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { auditRepository } from "../scripts/audit-game-feel.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT_PATH = path.resolve(__dirname, "../scripts/audit-game-feel.mjs");

function makeTempRepo(files) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "game-feel-audit-"));
  for (const [rel, content] of Object.entries(files)) {
    const full = path.join(dir, rel);
    fs.mkdirSync(path.dirname(full), { recursive: true });
    fs.writeFileSync(full, content, "utf8");
  }
  return dir;
}

test("flags naive game code with low score and anti-pattern warnings", () => {
  const dir = makeTempRepo({
    "src/player.ts": `
      export function update(dt: number, isGrounded: boolean, jump: boolean) {
        if (isGrounded && jump) {
          vy = -500;
        }
        camX = lerp(camX, playerX, 0.1);
      }
    `,
    "src/combat.cs": `
      void OnHit() {
        Time.timeScale = 0f;
      }
    `,
  });

  try {
    const report = auditRepository(dir);
    assert.equal(report.scannedFiles, 2);
    assert.ok(report.score < 20, `Expected naive repo score < 20, got ${report.score}`);
    assert.equal(report.grade, "D");
    const antiIds = new Set(report.antiPatterns.map((a) => a.id));
    assert.ok(antiIds.has("frame-dependent-lerp"));
    assert.ok(antiIds.has("global-timescale-zero"));
    assert.ok(antiIds.has("unbuffered-grounded-jump"));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("scores a polished multi-engine repo at Grade A with zero anti-patterns", () => {
  const dir = makeTempRepo({
    "src/movement.ts": `
      const dt = Math.min(dtRaw, 0.05);
      let coyoteTimer = 0.11;
      let jumpBufferTimer = 0.12;
      const fallGravityMult = 2.2;
      const jumpCutMult = 0.45;
      const smooth = 1 - Math.exp(-12 * dt);
      const shake = trauma * trauma;
    `,
    "scripts/combat.gd": `
      func _physics_process(delta):
        var hit_stop_timer := 0.1
        var hurtbox_enabled := false
        var swing_id := "slash_01"
        var attack_token := true
    `,
  });

  try {
    const report = auditRepository(dir);
    assert.equal(report.scannedFiles, 2);
    assert.equal(report.score, 100);
    assert.equal(report.grade, "A");
    assert.equal(report.antiPatterns.length, 0);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("CLI supports --json output", () => {
  const dir = makeTempRepo({
    "src/game.js": "export const coyoteTime = 0.11; export const hitStop = 0.08;",
  });

  try {
    const raw = execFileSync(process.execPath, [SCRIPT_PATH, dir, "--json"], {
      encoding: "utf8",
    });
    const parsed = JSON.parse(raw);
    assert.equal(parsed.scannedFiles, 1);
    assert.equal(parsed.score, 26);
    assert.ok(Array.isArray(parsed.checks));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
