# Game Feel & Kinesthetics Reference Implementations

Drop-in, frame-rate-independent reference code for **TypeScript (Web/Canvas/Three.js)**, **Godot 4 (GDScript)**, and **Unity (C#)**. All timers use seconds (`dt`) rather than frame counts so behavior stays identical across 30, 60, 120, and 144 Hz displays.

---

## 1. Platformer Jump Feel (Coyote Time + Jump Buffer + Asymmetric Gravity + Apex Hang)

### Constants
- `COYOTE_TIME = 0.11` (110 ms)
- `JUMP_BUFFER = 0.12` (120 ms)
- `FALL_GRAVITY_MULT = 2.2`
- `JUMP_CUT_MULT = 0.45`
- `APEX_VY_THRESHOLD = 90` (px/s, scale proportionally for meters in 3D/Unity)
- `APEX_GRAVITY_MULT = 0.55`

### TypeScript (Fixed 60 Hz or Clamped `dt`)

```ts
export interface JumpState {
  vy: number;
  isGrounded: boolean;
  coyoteTimer: number;
  jumpBufferTimer: number;
  jumpHeld: boolean;
}

const GRAVITY = 1800; // px/s^2 (Y-down)
const JUMP_VELOCITY = -620;
const COYOTE_TIME = 0.11;
const JUMP_BUFFER = 0.12;
const FALL_GRAVITY_MULT = 2.2;
const JUMP_CUT_MULT = 0.45;
const APEX_THRESHOLD = 90;
const APEX_GRAVITY_MULT = 0.55;

export function stepJumpPhysics(
  s: JumpState,
  dtRaw: number,
  jumpPressedThisFrame: boolean,
  jumpReleasedThisFrame: boolean
): boolean {
  const dt = Math.min(dtRaw, 0.05);

  s.coyoteTimer = s.isGrounded ? COYOTE_TIME : Math.max(0, s.coyoteTimer - dt);
  s.jumpBufferTimer = jumpPressedThisFrame
    ? JUMP_BUFFER
    : Math.max(0, s.jumpBufferTimer - dt);

  let jumped = false;
  if (s.coyoteTimer > 0 && s.jumpBufferTimer > 0) {
    s.vy = JUMP_VELOCITY;
    s.isGrounded = false;
    s.coyoteTimer = 0;
    s.jumpBufferTimer = 0;
    jumped = true;
  }

  // Variable jump height on early button release
  if (jumpReleasedThisFrame && s.vy < 0) {
    s.vy *= JUMP_CUT_MULT;
  }

  // Asymmetric gravity + apex hang
  let gravMult = 1.0;
  if (Math.abs(s.vy) < APEX_THRESHOLD && !s.isGrounded) {
    gravMult = APEX_GRAVITY_MULT;
  } else if (s.vy > 0) {
    gravMult = FALL_GRAVITY_MULT;
  }

  s.vy += GRAVITY * gravMult * dt;
  return jumped;
}
```

### Godot 4 (GDScript)

```gdscript
extends CharacterBody2D

@export var jump_velocity := -620.0
@export var base_gravity := 1800.0
@export var coyote_time := 0.11
@export var jump_buffer_time := 0.12
@export var fall_gravity_mult := 2.2
@export var jump_cut_mult := 0.45
@export var apex_threshold := 90.0
@export var apex_gravity_mult := 0.55

var _coyote_timer := 0.0
var _jump_buffer_timer := 0.0

func _physics_process(delta: float) -> void:
	if is_on_floor():
		_coyote_timer = coyote_time
	else:
		_coyote_timer = maxf(0.0, _coyote_timer - delta)

	if Input.is_action_just_pressed("jump"):
		_jump_buffer_timer = jump_buffer_time
	else:
		_jump_buffer_timer = maxf(0.0, _jump_buffer_timer - delta)

	if _coyote_timer > 0.0 and _jump_buffer_timer > 0.0:
		velocity.y = jump_velocity
		_coyote_timer = 0.0
		_jump_buffer_timer = 0.0

	if Input.is_action_just_released("jump") and velocity.y < 0.0:
		velocity.y *= jump_cut_mult

	if not is_on_floor():
		var mult := 1.0
		if absf(velocity.y) < apex_threshold:
			mult = apex_gravity_mult
		elif velocity.y > 0.0:
			mult = fall_gravity_mult
		velocity.y += base_gravity * mult * delta

	move_and_slide()
```

### Unity (C#)

```csharp
using UnityEngine;

public sealed class CrispJumpController : MonoBehaviour
{
    [SerializeField] private float jumpVelocity = 14f;
    [SerializeField] private float baseGravity = 36f;
    [SerializeField] private float coyoteTime = 0.11f;
    [SerializeField] private float jumpBufferTime = 0.12f;
    [SerializeField] private float fallGravityMult = 2.2f;
    [SerializeField] private float jumpCutMult = 0.45f;
    [SerializeField] private float apexThreshold = 2.0f;
    [SerializeField] private float apexGravityMult = 0.55f;

    private float _coyoteTimer;
    private float _jumpBufferTimer;
    private float _vy;

    public bool StepJump(float dt, bool isGrounded, bool jumpPressed, bool jumpReleased, out float nextVy)
    {
        _coyoteTimer = isGrounded ? coyoteTime : Mathf.Max(0f, _coyoteTimer - dt);
        _jumpBufferTimer = jumpPressed ? jumpBufferTime : Mathf.Max(0f, _jumpBufferTimer - dt);

        bool jumped = false;
        if (_coyoteTimer > 0f && _jumpBufferTimer > 0f)
        {
            _vy = jumpVelocity;
            _coyoteTimer = 0f;
            _jumpBufferTimer = 0f;
            jumped = true;
        }

        if (jumpReleased && _vy > 0f)
        {
            _vy *= jumpCutMult;
        }

        if (!isGrounded)
        {
            float mult = Mathf.Abs(_vy) < apexThreshold
                ? apexGravityMult
                : (_vy < 0f ? fallGravityMult : 1f);
            _vy -= baseGravity * mult * dt;
        }

        nextVy = _vy;
        return jumped;
    }
}
```

---

## 2. Local Hit-Stop & Crisp Hit Flash

Never freeze the entire game loop or set global `Time.timeScale = 0` without protecting input buffering and UI/VFX. Freeze only the hit actors' local simulation clock while allowing sparks, camera shake, target micro-vibration, and follow-up input buffering to keep ticking.

```ts
export interface HitStopActor {
  hitStopTimer: number; // seconds remaining
  flashWhiteTimer: number; // 0.033s (2 frames @ 60fps)
  flashTintTimer: number; // 0.067s (4 frames @ 60fps)
  microShakeOffsetX: number;
}

export function triggerImpact(actor: HitStopActor, weight: 'light' | 'medium' | 'heavy'): void {
  const durations = { light: 0.065, medium: 0.1, heavy: 0.133 };
  actor.hitStopTimer = Math.max(actor.hitStopTimer, durations[weight]);
  actor.flashWhiteTimer = 0.033;
  actor.flashTintTimer = 0.067;
}

export function stepActorClock(actor: HitStopActor, dt: number, nowSec: number): number {
  if (actor.flashWhiteTimer > 0) {
    actor.flashWhiteTimer = Math.max(0, actor.flashWhiteTimer - dt);
  } else if (actor.flashTintTimer > 0) {
    actor.flashTintTimer = Math.max(0, actor.flashTintTimer - dt);
  }

  if (actor.hitStopTimer > 0) {
    actor.hitStopTimer = Math.max(0, actor.hitStopTimer - dt);
    // High-frequency micro-vibration sells physical tension during freeze
    actor.microShakeOffsetX = Math.sin(nowSec * 190) * 2.5;
    return 0; // Local actor animation/physics dt = 0
  }

  actor.microShakeOffsetX = 0;
  return dt;
}
```

---

## 3. Dodge Roll I-Frames + Roll-Catch Recovery + Per-Swing Hit-Once Latch

```ts
export interface DodgeState {
  elapsed: number | null; // null = not rolling
  lastResolvedSwingId: string | null;
}

const IFRAME_SEC = 0.28; // Frame-1 Hurtbox OFF (~17 frames @ 60fps)
const RECOVERY_SEC = 0.22; // Vulnerable stand-up window for boss roll-catches

export function startDodge(state: DodgeState): boolean {
  if (state.elapsed !== null) return false;
  state.elapsed = 0; // Frame-1 instant startup (0ms delay)
  return true;
}

export function stepDodge(state: DodgeState, dt: number): { hurtboxEnabled: boolean; inIframes: boolean } {
  if (state.elapsed === null) {
    return { hurtboxEnabled: true, inIframes: false };
  }
  state.elapsed += dt;
  if (state.elapsed >= IFRAME_SEC + RECOVERY_SEC) {
    state.elapsed = null;
    return { hurtboxEnabled: true, inIframes: false };
  }
  const inIframes = state.elapsed < IFRAME_SEC;
  return { hurtboxEnabled: !inIframes, inIframes };
}

export function resolveEnemySwing(
  state: DodgeState,
  swingId: string,
  overlaps: boolean,
  hurtboxEnabled: boolean
): 'none' | 'evaded' | 'hit' {
  if (!overlaps || state.lastResolvedSwingId === swingId) return 'none';
  state.lastResolvedSwingId = swingId;
  return hurtboxEnabled ? 'hit' : 'evaded';
}
```

---

## 4. Combat Input Buffer (Latest-Wins TTL Queue)

```ts
export interface BufferedAction {
  action: string;
  remainingSec: number;
}

export class CombatInputBuffer {
  private pending: BufferedAction | null = null;
  constructor(private readonly ttlSec = 0.15) {}

  push(action: string): void {
    this.pending = { action, remainingSec: this.ttlSec };
  }

  tick(dt: number): void {
    if (!this.pending) return;
    this.pending.remainingSec -= dt;
    if (this.pending.remainingSec <= 0) {
      this.pending = null;
    }
  }

  consumeIfReady(canAct: boolean): string | null {
    if (!canAct || !this.pending) return null;
    const action = this.pending.action;
    this.pending = null;
    return action;
  }
}
```

---

## 5. Frame-Rate-Independent Camera Damping & Trauma² Screen Shake

```ts
export function damp(current: number, target: number, lambda: number, dt: number): number {
  const clampedDt = Math.min(dt, 0.05);
  return current + (target - current) * (1 - Math.exp(-lambda * clampedDt));
}

export interface TraumaShake {
  trauma: number; // clamped 0..1
  maxOffsetPx: number;
  decayPerSec: number;
}

export function stepTraumaShake(
  s: TraumaShake,
  dt: number,
  reducedMotion = false
): { x: number; y: number } {
  s.trauma = Math.max(0, Math.min(1, s.trauma - s.decayPerSec * dt));
  if (reducedMotion || s.trauma <= 0) return { x: 0, y: 0 };
  const intensity = s.trauma * s.trauma; // Quadratic curve
  const angle = Math.random() * Math.PI * 2;
  return {
    x: Math.cos(angle) * s.maxOffsetPx * intensity,
    y: Math.sin(angle) * s.maxOffsetPx * intensity,
  };
}
```

---

## 6. Attack Token Queue (Crowd Combat Fairness)

Limit concurrent active melee attackers so 10 enemies circle and telegraph instead of hitting on the exact same frame:

```ts
export class AttackTokenDirector {
  private readonly holders = new Set<string>();
  private nextGrantTimeSec = 0;

  constructor(
    private readonly maxTokens = 2,
    private readonly staggerSec = 0.34
  ) {}

  requestToken(enemyId: string, nowSec: number): boolean {
    if (this.holders.has(enemyId)) return true;
    if (this.holders.size >= this.maxTokens || nowSec < this.nextGrantTimeSec) {
      return false;
    }
    this.holders.add(enemyId);
    this.nextGrantTimeSec = nowSec + this.staggerSec;
    return true;
  }

  releaseToken(enemyId: string): void {
    this.holders.delete(enemyId);
  }
}
```

---

## Sources & Interactive References

- Maddy Thorson — *Celeste* movement feel notes (Coyote Time, Jump Buffering, Corner Correction, and Apex Hang windows).
- Steve Swink — *Game Feel: A Game Designer's Guide to Virtual Sensation* (kinesthetics, input responsiveness, and polish loops).
- Jan Willem Nijman (Vlambeer) — *The Art of Screenshake* (hit-stop, knockback, flash, and trauma-driven camera shake).
- Masahiro Sakurai — *Hit-Stop* & frame-data design breakdowns (attacker/target freeze ratios and recovery cancel windows).
- Interactive 60fps reference sandboxes for testing these windows live in the browser: https://gameskill.dev/labs
