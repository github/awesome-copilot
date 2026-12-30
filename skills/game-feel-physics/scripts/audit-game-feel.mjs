#!/usr/bin/env node
/**
 * Zero-dependency static game-feel auditor for Web/TS, Godot 4 (GDScript), and Unity (C#).
 *
 * Usage:
 *   node scripts/audit-game-feel.mjs [target-dir] [--json]
 */

import fs from "node:fs";
import path from "node:path";

const SOURCE_EXTENSIONS = new Set([".ts", ".tsx", ".js", ".jsx", ".mjs", ".gd", ".cs"]);
const IGNORED_DIRS = new Set([
  ".git",
  "node_modules",
  "dist",
  "build",
  "out",
  ".godot",
  ".import",
  "Library",
  "Temp",
  "Obj",
  "Packages",
  "coverage",
  ".next",
]);

const CHECKS = [
  {
    id: "fixed-dt-clamp",
    label: "Fixed Timestep / Clamped Delta Time",
    weight: 12,
    pattern:
      /\b(?:_physics_process|FixedUpdate|FIXED_DT|fixedDeltaTime|Math\.min\s*\(\s*(?:dt|delta)|Mathf\.Min\s*\(\s*(?:dt|delta))/,
    recommendation:
      "Clamp frame delta (e.g., Math.min(dt, 0.05)) or run physics inside _physics_process / FixedUpdate.",
  },
  {
    id: "coyote-time",
    label: "Coyote Time (Ledge Grace Window)",
    weight: 13,
    pattern: /\b(?:coyote_?time|coyote_?timer|ledge_?grace)/i,
    recommendation:
      "Add a 100-120ms coyoteTimer that resets while grounded and counts down in air.",
  },
  {
    id: "input-buffer",
    label: "Jump / Combat Input Buffering",
    weight: 14,
    pattern:
      /\b(?:jump_?buffer|input_?buffer|CombatInputBuffer|buffer_?timer)/i,
    recommendation:
      "Queue early Jump (120ms) or Attack/Dodge (150ms) presses in a TTL buffer and fire on the first legal frame.",
  },
  {
    id: "asymmetric-gravity",
    label: "Asymmetric Fall Gravity / Variable Jump Cut",
    weight: 13,
    pattern:
      /\b(?:fall_?gravity|jump_?cut|apex_?hang|apex_?gravity)/i,
    recommendation:
      "Apply 2.0x-2.5x fall gravity and a 0.4x-0.5x early-release jump velocity cut to eliminate floaty arcs.",
  },
  {
    id: "hit-stop",
    label: "Local Hit-Stop / Impact Freeze Frames",
    weight: 13,
    pattern: /\b(?:hit_?stop|freeze_?frames|impact_?freeze)/i,
    recommendation:
      "Freeze hit actors locally for 65-133ms on contact while keeping input buffers, sparks, and camera shake active.",
  },
  {
    id: "iframes-hit-latch",
    label: "Dodge I-Frames & Per-Swing Hit-Once Latch",
    weight: 12,
    pattern:
      /\b(?:i_?frames|invincib\w+|hurtbox_?enabled|swing_?id|resolved_?swing|hit_?once)/i,
    recommendation:
      "Disable Hurtbox on Frame 1 of dodge (133-300ms), retain vulnerable recovery (190-240ms), and latch hits per swingId.",
  },
  {
    id: "exp-damping-trauma",
    label: "Exponential Camera Damping / Trauma² Shake",
    weight: 12,
    pattern:
      /(?:1\s*-\s*Math\.exp\s*\(|1\.0?\s*-\s*exp\s*\(|1f?\s*-\s*Mathf\.Exp\s*\(|\btrauma\b\s*\*\s*\btrauma\b|\btrauma_?shake)/i,
    recommendation:
      "Use exponential damping (1 - exp(-lambda * dt)) for camera follow and quadratic trauma*trauma for screen shake.",
  },
  {
    id: "attack-tokens",
    label: "Crowd Combat Fairness (Attack Token Director)",
    weight: 11,
    pattern:
      /\b(?:attack_?token|max_?attackers|concurrent_?attackers)/i,
    recommendation:
      "Gate multi-enemy melee attacks behind a shared AttackTokenDirector (1-2 concurrent tokens + ~340ms stagger).",
  },
];

const ANTI_PATTERNS = [
  {
    id: "frame-dependent-lerp",
    label: "Frame-rate-dependent lerp() with magic constant",
    pattern: /\blerp\s*\([^,\n]+,[^,\n]+,\s*0?\.\d+f?\s*\)/,
    fix: "Replace constant alpha (e.g. 0.1) with 1 - exp(-lambda * dt) so smoothing is identical at 60Hz and 144Hz.",
  },
  {
    id: "global-timescale-zero",
    label: "Global Time.timeScale = 0 / Engine.time_scale = 0 pause for hit-stop",
    pattern: /\b(?:Time\.timeScale|Engine\.time_scale)\s*=\s*0(?:\.0)?f?\b/,
    fix: "Avoid zeroing global time scale for hit-stop; freeze local actor timers so input buffers and VFX remain responsive.",
  },
  {
    id: "unbuffered-grounded-jump",
    label: "Direct grounded boolean check inside jump input branch",
    pattern: /if\s*\(\s*(?:isGrounded|is_on_floor\(\)|grounded)\s*&&\s*(?:jump|input\.jump)/i,
    fix: "Drive jumps from (coyoteTimer > 0 && jumpBufferTimer > 0) rather than raw isGrounded.",
  },
];

function walkFiles(dir, results = []) {
  if (!fs.existsSync(dir)) return results;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      if (!IGNORED_DIRS.has(entry.name)) {
        walkFiles(path.join(dir, entry.name), results);
      }
      continue;
    }
    const ext = path.extname(entry.name).toLowerCase();
    if (SOURCE_EXTENSIONS.has(ext)) {
      results.push(path.join(dir, entry.name));
    }
  }
  return results;
}

export function auditRepository(targetDir) {
  const root = path.resolve(targetDir);
  if (!fs.existsSync(root) || !fs.statSync(root).isDirectory()) {
    throw new Error(`Target directory does not exist: ${root}`);
  }

  const files = walkFiles(root);
  const checkMatches = new Map(CHECKS.map((c) => [c.id, []]));
  const antiMatches = new Map(ANTI_PATTERNS.map((a) => [a.id, []]));

  for (const filePath of files) {
    let content;
    try {
      content = fs.readFileSync(filePath, "utf8");
    } catch {
      continue;
    }
    const rel = path.relative(root, filePath).split(path.sep).join("/");
    for (const check of CHECKS) {
      if (check.pattern.test(content)) {
        checkMatches.get(check.id).push(rel);
      }
    }
    for (const anti of ANTI_PATTERNS) {
      if (anti.pattern.test(content)) {
        antiMatches.get(anti.id).push(rel);
      }
    }
  }

  let rawScore = 0;
  const checks = CHECKS.map((check) => {
    const matchedFiles = checkMatches.get(check.id);
    const passed = matchedFiles.length > 0;
    if (passed) rawScore += check.weight;
    return {
      id: check.id,
      label: check.label,
      weight: check.weight,
      passed,
      matchedFiles: matchedFiles.slice(0, 5),
      recommendation: passed ? null : check.recommendation,
    };
  });

  const antiPatterns = ANTI_PATTERNS.map((anti) => {
    const matchedFiles = antiMatches.get(anti.id);
    return {
      id: anti.id,
      label: anti.label,
      found: matchedFiles.length > 0,
      matchedFiles: matchedFiles.slice(0, 5),
      fix: anti.fix,
    };
  }).filter((a) => a.found);

  const penalty = Math.min(24, antiPatterns.length * 8);
  const score = Math.max(0, Math.min(100, rawScore - penalty));

  return {
    root,
    scannedFiles: files.length,
    score,
    grade: score >= 85 ? "A" : score >= 70 ? "B" : score >= 50 ? "C" : "D",
    checks,
    antiPatterns,
  };
}

function formatTextReport(report) {
  const lines = [
    `Game Feel Physics Audit: ${report.root}`,
    `Scanned source files: ${report.scannedFiles}`,
    `Score: ${report.score}/100 (Grade ${report.grade})`,
    "",
    "Checks:",
  ];

  for (const c of report.checks) {
    const icon = c.passed ? "[PASS]" : "[MISS]";
    const filesNote = c.passed ? ` (${c.matchedFiles.join(", ")})` : "";
    lines.push(`  ${icon} ${c.label} (+${c.weight})${filesNote}`);
    if (c.recommendation) {
      lines.push(`         -> ${c.recommendation}`);
    }
  }

  if (report.antiPatterns.length > 0) {
    lines.push("", "Anti-Patterns Detected (-8 each, max -24):");
    for (const a of report.antiPatterns) {
      lines.push(`  [WARN] ${a.label} (${a.matchedFiles.join(", ")})`);
      lines.push(`         -> ${a.fix}`);
    }
  } else {
    lines.push("", "Anti-Patterns Detected: none");
  }

  return lines.join("\n");
}

function main() {
  const args = process.argv.slice(2);
  const asJson = args.includes("--json");
  const target = args.find((arg) => !arg.startsWith("--")) || ".";

  try {
    const report = auditRepository(target);
    if (asJson) {
      process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
    } else {
      process.stdout.write(`${formatTextReport(report)}\n`);
    }
  } catch (err) {
    process.stderr.write(`Error: ${err instanceof Error ? err.message : String(err)}\n`);
    process.exitCode = 1;
  }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main();
}
