# Game Feel Anti-Patterns & Verification Gates

Eight recurring bugs produced by naive gameplay code, why players immediately notice them, and how to fix and verify each one.

---

## 1. Raw `if (isGrounded) jump()` Without Grace or Buffer
- **Symptom:** Players swear the Jump key "didn't register" when running off ledges or tapping Jump 2 frames before touchdown.
- **Root Cause:** Human reaction jitter spans `±50–90 ms` around visual contact frames.
- **Fix:** Maintain `coyoteTimer` (`110 ms`) and `jumpBufferTimer` (`120 ms`), trigger when both `> 0`, and zero both immediately on jump.
- **Verification Gate:** Inject synthetic `+65 ms` late ledge jumps and `-75 ms` early landing presses; both must succeed `100%` of trials while never permitting mid-air double jumps.

## 2. Symmetric `1.0×` Newtonian Gravity ("Moon Jumping")
- **Symptom:** Jumps hang endlessly in the air and overshoot narrow platforms.
- **Root Cause:** Equal rise and fall gravity without early-release velocity cut creates sluggish arcs.
- **Fix:** Multiply gravity by `2.0×–2.5×` while falling (`vy` moving downward) and scale upward velocity by `0.4×–0.5×` on early button release.
- **Verification Gate:** A short tap (`8` frames) must reach significantly lower peak height than a full hold (`>= 1.6×` ratio), and descent duration must be shorter than ascent duration.

## 3. Global `Time.timeScale = 0` Hit-Stop Freezing Input Buffers
- **Symptom:** Combat feels stuttery or "eats" dodge/combo presses made during impact freeze frames.
- **Root Cause:** Pausing the global simulation clock stops input sampling, buffer decay, particle bursts, and camera shake.
- **Fix:** Apply hit-stop to local actor animation/physics clocks only (`hitStopTimer > 0 -> localDt = 0`), leaving input buffering, micro-vibration, sparks, and camera shake ticking normally.
- **Verification Gate:** Pressing Dodge or Attack during a `100 ms` hit-stop queues in the buffer and executes cleanly on the first legal frame afterward.

## 4. Dodge Rolls With Vulnerable Startup or Missing Recovery
- **Symptom:** Either players get hit mid-roll animation (startup lag) or they spam roll forever with zero risk (no recovery).
- **Root Cause:** Delaying `hurtboxEnabled = false` by 3–5 frames breaks human reaction timing; omitting post-roll recovery breaks boss roll-catch telegraphs.
- **Fix:** Disable Hurtbox on Frame 1 (`0 ms` startup) for `133–300 ms`, then re-enable Hurtbox for `180–240 ms` before allowing the next roll.
- **Verification Gate:** Rolling 1 frame before contact takes `0` damage; rolling `380 ms` early against a delayed swing registers a clean hit during recovery.

## 5. Lingering Hitboxes Without Per-Swing `swingId` Latches
- **Symptom:** A single slow boss greatsword sweep deals damage 6 times across 6 overlapping frames and one-shots the player.
- **Root Cause:** Overlap checks apply damage every physics tick without tracking whether that attack instance was already resolved.
- **Fix:** Assign each attack activation a unique `swingId` and store resolved IDs on the target (or hit targets on the swing) so each swing resolves at most once.
- **Verification Gate:** Standing inside a 10-frame active hitbox records exactly `1` hit event.

## 6. Frame-Rate-Dependent `lerp(a, b, 0.1)` Smoothing
- **Symptom:** Camera lag, UI bars, or knockback recovery run twice as fast on 120–144 Hz monitors as on 60 Hz monitors.
- **Root Cause:** Linear per-frame fractions compound exponentially with frame rate.
- **Fix:** Use `1 - Math.exp(-lambda * Math.min(dt, 0.05))`.
- **Verification Gate:** Simulate 1.0 second of convergence at `dt = 1/30`, `dt = 1/60`, and `dt = 1/144`; final positions must match within `< 1%`.

## 7. Linear Un-Squared Screen Shake Without Reduced-Motion Support
- **Symptom:** Shake stops abruptly with a harsh mechanical jerk, or causes motion sickness.
- **Root Cause:** Scaling amplitude linearly with remaining time keeps offset too large near the end.
- **Fix:** Track normalized `trauma` (`0..1`), compute `intensity = trauma * trauma`, decay linearly, and respect a reduced-motion toggle.
- **Verification Gate:** At `trauma = 0.25`, effective offset is `6.25%` of max amplitude (not `25%`), and reduced-motion returns `(0, 0)`.

## 8. Uncoordinated Crowd Combat (Zero Attack Tokens)
- **Symptom:** Ten enemies surround the player and strike on the same frame, causing unavoidable instant death.
- **Root Cause:** Independent enemy AI state machines enter `Attack` purely on distance checks.
- **Fix:** Gate enemy attacks through a shared `AttackTokenDirector` (`maxTokens = 1..2`, `staggerSec = 0.34`) while tokenless enemies circle and telegraph at medium range.
- **Verification Gate:** Spawn 8 melee enemies in range simultaneously; at most `maxTokens` may enter active attack windup concurrently, spaced by at least `staggerSec`.
