---
name: game-feel-physics
description: 'Implement and tune responsive 2D/3D game feel, platformer movement physics, combat kinesthetics, and frame-rate-independent camera systems across Web/TypeScript, Godot 4, and Unity C#. Use when asked to fix floaty or stiff movement, add coyote time, jump or combat input buffering, asymmetric jump gravity, variable jump height, apex hang, hit-stop freeze frames, dodge-roll i-frames with roll-catch recovery, trauma-squared camera shake, exponential camera damping, or attack-token crowd combat fairness. Includes concrete numeric constant tables, multi-engine reference implementations, anti-pattern checks, and a zero-dependency static repo auditor CLI.'
license: MIT
---

# Game Feel & Kinesthetics Physics

Give 2D and 3D games crisp, responsive controls and tactile combat impact by replacing naive boolean physics (`if (isGrounded) jump()`, symmetric `1.0x` gravity, frame-rate-dependent `lerp`) with proven numeric windows, local actor hit-stop, and frame-rate-independent math.

## When to Use This Skill

- Platformer movement feels floaty ("moon gravity") or drops jump inputs near ledge edges or just before landing.
- Melee or ranged combat feels hollow ("hitting air") because attacks lack hit-stop, crisp hit-flash, knockback, or input buffering.
- Dodge rolls feel unresponsive (startup lag), allow infinite mash-rolling (no recovery vulnerability), or get shredded by lingering hitboxes (missing per-swing hit-once latches).
- Camera follow speed changes between 60 Hz and 144 Hz monitors, or screen shake feels janky and linear.
- Multiple enemies attack simultaneously and delete the player in under 2 seconds.
- Auditing an existing Web/TypeScript, Godot 4 (GDScript), or Unity (C#) game codebase for missing game-feel fundamentals.

## Workflow

1. **Identify the genre and target engine.** Determine whether the task is platformer movement, action combat, camera/juice, or crowd AI, and whether the codebase targets Web/TS, Godot 4, or Unity C#.
2. **Audit existing code first (for existing repos).** Run the bundled zero-dependency static auditor to establish a baseline score and locate anti-patterns:

   ```bash
   node scripts/audit-game-feel.mjs /path/to/game-repo
   ```

   Pass `--json` for machine-readable output.
3. **Apply concrete numeric constants.** Start from the proven default windows in the Master Constants Table below before inventing arbitrary numbers.
4. **Implement frame-rate-independent math.** Use fixed physics steps (or clamped `dt`) and exponential damping `1 - Math.exp(-lambda * dt)` instead of raw `lerp(a, b, 0.1)`. Read [kinesthetics-constants.md](references/kinesthetics-constants.md) for drop-in TypeScript, GDScript, and C# implementations.
5. **Check against common failure modes.** Review [anti-patterns.md](references/anti-patterns.md) so you do not freeze the input buffer during hit-stop, forget per-swing `swingId` latches, or apply symmetric fall gravity.
6. **Re-run the auditor and verify behavior.** Confirm all relevant verification checklist gates pass at both 60 Hz and 144 Hz.

## Master Constants Table

Use these battle-tested starting values (assuming 60 Hz frame equivalents where frames are shown; always store timers in seconds or milliseconds in code):

| Mechanic | Parameter | Safe Range | Proven Default | Why It Matters |
| --- | --- | --- | --- | --- |
| **Coyote Time** | Ledge grace window | `80–130 ms` | **`110 ms`** | Forgives pressing Jump a split second after running off a ledge. |
| **Jump Input Buffer** | Pre-landing queue | `100–150 ms` | **`120 ms`** | Fires Jump on Frame 1 of touchdown when pressed slightly early. |
| **Asymmetric Gravity** | Fall gravity multiplier | `1.8×–2.6×` | **`2.2×`** | Eliminates floaty moon arcs and makes landings snappy. |
| **Variable Jump Cut** | Early-release `vy` scale | `0.35×–0.55×` | **`0.45×`** | Gives crisp short hops on tap vs full arcs on hold (`>= 1.6×` height ratio). |
| **Apex Hang** | Near-zero `|vy|` gravity | `0.45×–0.65×` | **`0.55×`** | Adds micro air-control right at peak jump (`|vy| < apexThreshold`). |
| **Hit-Stop (Impact Freeze)** | Light / Med / Heavy | `50–150 ms` | **`65 / 100 / 133 ms`** | Sells weight on contact; must freeze local actors only, never input buffers. |
| **Hit Flash** | White silhouette + tint | `33 ms + 67 ms` | **`2f white + 4f tint`** | Crisp contact confirmation without muddy pale ghosts. |
| **Dodge Roll I-Frames** | Frame-1 Hurtbox OFF | `133–300 ms` | **`250–300 ms`** (`0 ms` startup) | Disables Hurtbox on Frame 1 so rolls phase cleanly through wide cleaves. |
| **Dodge Recovery** | Post-roll Hurtbox ON | `180–240 ms` | **`220 ms`** | Preserves boss roll-catching and prevents mash-roll invulnerability. |
| **Combat Input Buffer** | Early-press TTL queue | `100–180 ms` | **`150 ms`** (latest-wins) | Chains combos seamlessly on Frame 1 of recovery end; never drops early presses. |
| **Trauma² Screen Shake** | Offset curve | `shake = trauma²` | Decay `1.6–2.4 / s` | Quadratic decay feels punchy at peak and settles smoothly to zero. |
| **Exponential Damping** | Frame-rate-safe follow | `lambda = 8–18` | `1 - exp(-12 * dt)` | Identical camera lag at 30, 60, 120, and 144 FPS. |
| **Attack Token Queue** | Concurrent attackers | `1–2` melee tokens | **`2` tokens + `340 ms` stagger** | Keeps crowd fights readable instead of instant overlapping frame-1 wipes. |

## Core Engineering Rules

- **Never use raw `if (isGrounded) jump()`.** Always drive jumps from `coyoteTimer > 0 && jumpBufferTimer > 0`, and zero both timers immediately upon jump execution to prevent double-triggering.
- **Keep Hit-Stop local to hit actors.** Pause attacker and target animation/physics timers during hit-stop, while keeping sparks, camera shake, target micro-vibration (`±2–3 px`), and player input buffering alive. Always restore state cleanly on cancel or scene change.
- **Latch multi-frame hitboxes by `swingId`.** Record each enemy swing's unique ID once resolved (whether dealt or phased through i-frames) so a lingering melee sweep hits at most once.
- **Never tie damping to frame count.** Replace `pos += (target - pos) * 0.1` with `pos += (target - pos) * (1 - Math.exp(-lambda * dt))` and clamp `dt` (e.g., `Math.min(dt, 0.05)`) to survive tab switches.
- **Respect accessibility settings.** Expose a reduced-motion flag that disables or attenuates screen shake and full-screen hit flashes while preserving gameplay timing windows.

## Verification Checklist

Before considering a movement or combat polish pass done, verify every applicable gate:

- [ ] **Coyote + Buffer test:** Pressing Jump `+65 ms` after leaving a ledge and `-75 ms` before landing both succeed reliably without enabling mid-air double jumps.
- [ ] **Tap vs Hold height ratio:** A short tap (`~8` frames) reaches visibly lower height than a full hold (`>= 1.6×` height difference), and falling feels faster than rising.
- [ ] **Hit-Stop responsiveness:** Pressing Dodge or Follow-Up Attack during a `100 ms` hit-stop queues in the input buffer and fires immediately when recovery allows.
- [ ] **Single-hit latch & roll-catch:** A 10-frame lingering sword swing hits at most once per `swingId`; panic-rolling too early is caught during the vulnerable recovery window.
- [ ] **Frame-rate parity:** Running the same jump and camera pan at 30 FPS, 60 FPS, and 144 FPS produces identical jump height, airtime, and camera settling time.

## Bundled Scripts & Tests

- [audit-game-feel.mjs](scripts/audit-game-feel.mjs): Zero-dependency Node.js static auditor that scans a Web/TS, Godot 4, or Unity C# repository for the 8 core game-feel systems and flags common anti-patterns (such as frame-rate-dependent `lerp` and unbuffered `isGrounded` jumps).
- [audit-game-feel.test.mjs](tests/audit-game-feel.test.mjs): Built-in `node:test` verification suite covering naive repos, polished multi-engine repos, and `--json` CLI output. Run with `node --test skills/game-feel-physics/tests/audit-game-feel.test.mjs`.

## References

- [kinesthetics-constants.md](references/kinesthetics-constants.md): Copy-ready TypeScript, Godot 4 GDScript, and Unity C# reference implementations for jump physics, hit-stop, dodge i-frames, combat input buffering, camera damping, trauma shake, and attack tokens.
- [anti-patterns.md](references/anti-patterns.md): Eight classic stiff-game failure modes with exact failure symptoms, fixes, and verification criteria.
