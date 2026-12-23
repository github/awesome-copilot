export const W = 360, H = 680, BALL = 6, PEG = 8, BRICK = 6, BUMPER = 15, BUCKET_Y = 652, BUCKET_HALF = 40;
export const LAUNCH = { x: 180, y: 34 };
export const BLAST = 72;
const STEP = 1 / 600, GRAVITY = 480, SPEED = 500, BOUNCE = 0.72, SHOTS = 10, TAU = Math.PI * 2;

function randomFrom(seed) {
    let s = seed * 7919 + 17;
    return () => (s = (s * 16807) % 2147483647) / 2147483647;
}

const range = (n) => Array.from({ length: n }, (_, i) => i);
const peg = (x, y) => ({ x, y });
const bumper = (x, y) => ({ x, y, kind: "bumper" });
const ring = (cx, cy, r, n) => range(n).map((i) => peg(cx + r * Math.cos((i / n) * TAU), cy + r * Math.sin((i / n) * TAU)));
const row = (x1, x2, y, n) => range(n).map((i) => peg(x1 + ((x2 - x1) * i) / (n - 1), y));
const pegArc = (cx, cy, r, from, to, n) =>
    range(n).map((i) => {
        const a = from + ((to - from) * i) / (n - 1);
        return peg(cx + r * Math.cos(a), cy + r * Math.sin(a));
    });

let group = 0;
function arcBricks(cx, cy, r, from, to) {
    const n = Math.max(1, Math.round((r * (to - from)) / 27)), h = (to - from) / n / 2, g = ++group;
    return range(n).map((i) => {
        const a = from + h * (2 * i + 1);
        return { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a), g, shape: { cx, cy, r, a, h: h - 1 / r } };
    });
}
function lineBricks(x1, y1, x2, y2) {
    const n = Math.max(1, Math.round(Math.hypot(x2 - x1, y2 - y1) / 27)), g = ++group;
    const dx = (x2 - x1) / n / 2, dy = (y2 - y1) / n / 2, scale = 1 - 1 / Math.hypot(dx, dy);
    return range(n).map((i) => ({ x: x1 + dx * (2 * i + 1), y: y1 + dy * (2 * i + 1), g, shape: { dx: dx * scale, dy: dy * scale } }));
}

const UP = [Math.PI, TAU], DOWN = [0, Math.PI];
export const layouts = [
    ["Moon Arches", () => [
        ...arcBricks(180, 330, 122, ...UP), ...arcBricks(180, 330, 68, ...UP),
        ...pegArc(180, 330, 150, Math.PI * 1.05, Math.PI * 1.95, 14), ...pegArc(180, 330, 95, Math.PI * 1.06, Math.PI * 1.94, 9),
        ...ring(180, 322, 28, 6), ...row(40, 320, 400, 8), ...row(60, 300, 450, 7),
        ...arcBricks(100, 540, 45, ...UP), ...arcBricks(260, 540, 45, ...UP), ...row(75, 285, 580, 7),
    ]],
    ["Classic", () => range(9).flatMap((y) => row(y % 2 ? 60 : 40, y % 2 ? 300 : 320, 160 + y * 48, y % 2 ? 7 : 8))],
    ["Switchback", () => [
        ...lineBricks(24, 190, 210, 235), ...lineBricks(336, 300, 150, 345), ...lineBricks(24, 410, 210, 455), ...lineBricks(336, 520, 150, 565),
        ...row(235, 330, 200, 4), ...row(235, 330, 245, 4), ...row(30, 125, 310, 4), ...row(30, 125, 355, 4),
        ...row(235, 330, 420, 4), ...row(235, 330, 465, 4), ...row(30, 125, 530, 4), ...row(30, 125, 575, 4),
        ...row(60, 180, 270, 4), ...row(180, 300, 380, 4), ...row(60, 180, 490, 4),
    ]],
    ["Orbits", () => [...ring(180, 350, 40, 7), ...ring(180, 350, 90, 15), ...ring(180, 350, 145, 24), ...ring(45, 565, 20, 4), ...ring(315, 565, 20, 4)]],
    ["Diamond Mine", () => [
        ...lineBricks(180, 170, 312, 350), ...lineBricks(312, 350, 180, 530), ...lineBricks(180, 530, 48, 350), ...lineBricks(48, 350, 180, 170),
        ...lineBricks(180, 265, 240, 350), ...lineBricks(240, 350, 180, 435), ...lineBricks(180, 435, 120, 350), ...lineBricks(120, 350, 180, 265),
        bumper(180, 350), peg(180, 225), ...row(150, 210, 262, 2), ...row(120, 240, 300, 2), ...row(88, 272, 350, 2),
        ...row(120, 240, 400, 2), ...row(150, 210, 440, 2), peg(180, 480),
        ...row(35, 125, 170, 4), ...row(235, 325, 170, 4), ...row(35, 95, 230, 3), ...row(265, 325, 230, 3),
        ...row(35, 125, 540, 4), ...row(235, 325, 540, 4), ...row(35, 325, 590, 9),
    ]],
    ["Ripples", () => range(6).flatMap((y) => range(11).map((i) => peg(30 + i * 30, 170 + y * 72 + 26 * Math.sin(i * 0.9 + y))))],
    ["Bubble Works", () => [
        ...[[95, 230], [265, 230], [95, 510], [265, 510]].flatMap(([x, y]) =>
            [...arcBricks(x, y, 56, ...UP), ...ring(x, y, 28, 6), ...pegArc(x, y, 56, 0.35, Math.PI - 0.35, 5)]),
        ...arcBricks(180, 370, 56, 0, TAU), ...ring(180, 370, 32, 6), bumper(180, 370),
        ...row(40, 80, 350, 2), ...row(40, 80, 395, 2), ...row(280, 320, 350, 2), ...row(280, 320, 395, 2),
        peg(180, 160), peg(180, 200), peg(180, 480), peg(180, 530), peg(180, 580),
    ]],
    ["Whirlpool", () => range(62).map((i) => {
        const a = Math.sqrt(i + 1) * 2.55, r = 21 * Math.sqrt(i + 1);
        return peg(180 + r * Math.cos(a) * 0.95, 360 + r * Math.sin(a) * 1.25);
    })],
    ["Spiral Galaxy", () => [
        ...arcBricks(180, 350, 48, ...DOWN), ...arcBricks(180, 350, 88, ...UP), ...arcBricks(180, 350, 128, ...DOWN),
        ...pegArc(180, 350, 48, Math.PI * 1.1, Math.PI * 1.9, 5), ...pegArc(180, 350, 88, 0.15, Math.PI - 0.15, 9), ...pegArc(180, 350, 128, Math.PI * 1.04, Math.PI * 1.96, 13),
        bumper(180, 350), bumper(50, 180), bumper(310, 180), ...row(100, 260, 170, 6), ...row(35, 325, 535, 9), ...row(50, 310, 585, 8),
    ]],
    ["Chevrons", () => range(7).flatMap((y) => range(9).map((i) => peg(36 + i * 36, 170 + y * 58 + (y % 2 ? -1 : 1) * Math.abs(i - 4) * 9)))],
    ["Castle", () => [
        ...lineBricks(55, 290, 55, 560), ...lineBricks(125, 340, 125, 560), ...lineBricks(235, 340, 235, 560), ...lineBricks(305, 290, 305, 560),
        ...arcBricks(180, 330, 55, ...UP), ...arcBricks(180, 500, 28, ...UP),
        ...row(35, 145, 255, 4), ...row(215, 325, 255, 4), ...row(35, 110, 215, 3), ...row(250, 325, 215, 3),
        ...range(6).flatMap((i) => row(90, 270, 315 + i * 46, 2)),
        ...row(155, 205, 370, 2), ...row(155, 205, 415, 2), peg(180, 330), peg(180, 170), peg(180, 215), peg(180, 545),
        bumper(180, 450), ...row(70, 290, 595, 7),
    ]],
    ["Constellation", () => [
        ...ring(100, 230, 62, 12), ...ring(260, 230, 62, 12), ...ring(180, 370, 62, 12), ...ring(100, 510, 62, 12), ...ring(260, 510, 62, 12),
        ...ring(100, 230, 22, 4), ...ring(260, 230, 22, 4), ...ring(180, 370, 22, 4),
    ]],
];
export const layoutName = (level) => layouts[(level - 1) % layouts.length][0];

const reach = (p) => (p.kind === "bumper" ? BUMPER : p.shape ? BRICK : PEG);

// Nearest point on a piece's centerline; the piece is solid within reach(p) of it.
export function nearest(p, x, y) {
    const s = p.shape;
    if (!s) return [p.x, p.y];
    if (s.r) {
        let turn = Math.atan2(y - s.cy, x - s.cx) - s.a;
        turn -= TAU * Math.round(turn / TAU);
        const limit = Math.max(0, s.h - 3 / s.r), a = s.a + Math.max(-limit, Math.min(limit, turn));
        return [s.cx + s.r * Math.cos(a), s.cy + s.r * Math.sin(a)];
    }
    const squared = s.dx * s.dx + s.dy * s.dy, limit = 1 - 3 / Math.sqrt(squared);
    const t = Math.max(-limit, Math.min(limit, ((x - p.x) * s.dx + (y - p.y) * s.dy) / squared));
    return [p.x + s.dx * t, p.y + s.dy * t];
}

function clear(a, b) {
    if (a.g && a.g === b.g) return true;
    const [ax, ay] = nearest(a, b.x, b.y), [bx, by] = nearest(b, ax, ay);
    return Math.hypot(ax - bx, ay - by) > reach(a) + reach(b) + 5;
}

export function buildLevel(level) {
    const random = randomFrom(level), pegs = [];
    for (const item of layouts[(level - 1) % layouts.length][1]()) {
        const p = { kind: "blue", hp: 1, lit: false, ...item };
        if (p.x < 18 || p.x > W - 18 || p.y < 125 || p.y > 605) continue;
        if (pegs.every((q) => clear(p, q))) pegs.push(p);
    }
    const order = pegs.filter((p) => p.kind !== "bumper");
    for (let i = order.length - 1; i > 0; i--) {
        const j = Math.floor(random() * (i + 1));
        [order[i], order[j]] = [order[j], order[i]];
    }
    const take = (n, change) => order.splice(0, n).forEach(change);
    take(Math.min(25, 15 + level), (p) => { p.kind = "orange"; });
    // Specials go on round pegs, where their markings are readable.
    order.sort((a, b) => !!a.shape - !!b.shape);
    take(2, (p) => { p.kind = "green"; });
    take(1, (p) => { p.kind = "purple"; });
    if (level > 1) take(level < 6 ? 2 : 3, (p) => { p.kind = "bomb"; });
    if (level > 3) {
        pegs.filter((p) => p.kind === "blue" || p.kind === "orange")
            .map((p) => [random() - (p.shape ? 0.5 : 0), p])
            .sort((a, b) => a[0] - b[0])
            .slice(0, Math.min(8, level - 1))
            .forEach(([, p]) => { p.hp = 2; });
    }
    return pegs;
}

export class PegGame {
    constructor() {
        this.best = 0;
        this.angle = 0;
        this.phase = 0;
        this.events = [];
        this.start(1, 0);
    }

    start(level, score) {
        Object.assign(this, {
            level, score, levelScore: score, ballsLeft: SHOTS, pegs: buildLevel(level), balls: [],
            status: "aim", carry: 0, hits: 0, shotScore: 0, bonusBall: false, flight: 0,
        });
        this.orangeTotal = this.orangeLeft;
    }

    get orangeLeft() { return this.pegs.filter((p) => p.kind === "orange" && !p.lit).length; }
    get multiplier() {
        const left = this.orangeLeft / this.orangeTotal;
        return left > 0.6 ? 1 : left > 0.4 ? 2 : left > 0.2 ? 3 : left > 0.1 ? 5 : 10;
    }
    get bucketX() { return W / 2 + (W / 2 - BUCKET_HALF - 4) * Math.sin(this.phase); }

    save() {
        const { level, score, levelScore, ballsLeft, status, phase, orangeTotal, best } = this;
        const pegs = this.pegs.map((p) => [p.x, p.y, p.kind, p.hp, p.shape]);
        return { version: 1, level, score, levelScore, ballsLeft, status, phase, orangeTotal, best, pegs };
    }

    load(s) {
        const numbers = [s?.level, s?.score, s?.levelScore, s?.ballsLeft, s?.phase, s?.orangeTotal, s?.best];
        if (s?.version !== 1 || !numbers.every(Number.isFinite) || !Array.isArray(s.pegs)) return false;
        if (!["aim", "won", "lost"].includes(s.status)) return false;
        this.start(s.level, s.score);
        const { levelScore, ballsLeft, status, phase, orangeTotal, best } = s;
        Object.assign(this, { levelScore, ballsLeft, status, phase, orangeTotal, best });
        this.pegs = s.pegs.map(([x, y, kind, hp, shape]) => ({ x, y, kind, hp: hp || 1, shape: shape || undefined, lit: false }));
        return true;
    }

    aim(angle) { this.angle = Math.max(-1.45, Math.min(1.45, angle)); }

    newBall() {
        const sx = Math.sin(this.angle), sy = Math.cos(this.angle);
        return { x: LAUNCH.x + sx * 24, y: LAUNCH.y + sy * 24, vx: sx * SPEED, vy: sy * SPEED, slow: 0 };
    }

    fire() {
        if (this.status !== "aim") return false;
        this.ballsLeft--;
        Object.assign(this, { status: "flying", hits: 0, shotScore: 0, bonusBall: false, carry: 0, flight: 0 });
        for (const p of this.pegs) p.hitAt = -1;
        this.balls = [this.newBall()];
        this.emit("fire", LAUNCH.x, LAUNCH.y);
        return true;
    }

    advance() {
        if (this.status === "won") this.start(this.level + 1, this.score);
        else if (this.status === "lost") this.start(this.level, this.levelScore);
    }

    emit(type, x, y, text, kind) { this.events.push({ type, x, y, text, kind, hits: this.hits }); }

    touches(b, p) {
        const min = reach(p) + BALL;
        if (Math.abs(b.x - p.x) > min + 16 || Math.abs(b.y - p.y) > min + 16) return null;
        const point = nearest(p, b.x, b.y);
        return Math.hypot(b.x - point[0], b.y - point[1]) < min ? point : null;
    }

    preview() {
        const b = this.newBall(), points = [[b.x, b.y]];
        for (let i = 1; i < 420; i++) {
            this.move(b);
            if (i % 14 === 0) points.push([b.x, b.y]);
            if (this.pegs.some((p) => this.touches(b, p))) break;
        }
        return points;
    }

    move(b) {
        b.vy += GRAVITY * STEP;
        b.x += b.vx * STEP;
        b.y += b.vy * STEP;
        if (b.x < BALL) { b.x = BALL; b.vx = Math.abs(b.vx) * 0.85; }
        if (b.x > W - BALL) { b.x = W - BALL; b.vx = -Math.abs(b.vx) * 0.85; }
        if (b.y < BALL) { b.y = BALL; b.vy = Math.abs(b.vy) * 0.85; }
    }

    update(dt) {
        this.carry += dt;
        while (this.carry >= STEP && this.status === "flying") {
            this.carry -= STEP;
            this.step();
        }
    }

    step() {
        this.phase += STEP * 1.3;
        this.flight += STEP;
        for (const b of [...this.balls]) {
            const oldY = b.y;
            this.move(b);
            for (const p of this.pegs) {
                const point = this.touches(b, p);
                if (!point) continue;
                this.bounce(b, point[0], point[1], reach(p), p.kind === "bumper" ? 360 : 0);
                if (!p.lit) this.strike(p);
            }
            const bx = this.bucketX;
            for (const side of [-1, 1]) this.bounce(b, bx + side * BUCKET_HALF, BUCKET_Y, 3);
            if (oldY < BUCKET_Y && b.y >= BUCKET_Y && Math.abs(b.x - bx) < BUCKET_HALF) {
                b.gone = true;
                this.ballsLeft++;
                this.emit("catch", b.x, BUCKET_Y - 20, "FREE BALL");
            }
            b.slow = Math.hypot(b.vx, b.vy) < 45 ? b.slow + STEP : Math.max(0, b.slow - STEP * 0.3);
            if (b.slow > 0.8) {
                b.slow = 0;
                this.clearLit((p) => Math.hypot(p.x - b.x, p.y - b.y) < 45);
            }
        }
        this.balls = this.balls.filter((b) => !b.gone && b.y < H + BALL && this.flight < 40);
        if (!this.balls.length) this.finish();
    }

    bounce(b, x, y, r, kick = 0) {
        let nx = b.x - x, ny = b.y - y;
        const d = Math.hypot(nx, ny), min = r + BALL;
        if (!d || d >= min) return;
        nx /= d; ny /= d;
        b.x = x + nx * min;
        b.y = y + ny * min;
        const v = b.vx * nx + b.vy * ny;
        if (v >= 0) return;
        const out = Math.max(kick, -v * BOUNCE);
        b.vx += (out - v) * nx;
        b.vy += (out - v) * ny;
    }

    strike(p, blast = false) {
        if (p.kind === "bumper") {
            this.score += 10;
            this.emit("bumper", p.x, p.y, undefined, p.kind);
            return;
        }
        if (!blast && this.flight - (p.hitAt ?? -1) < 0.12) return;
        p.hitAt = this.flight;
        if (p.hp > 1 && !blast) {
            p.hp--;
            this.emit("crack", p.x, p.y, undefined, p.kind);
            return;
        }
        p.lit = true;
        this.hits++;
        const points = { blue: 10, green: 10, bomb: 50, orange: 100, purple: 500 }[p.kind] * this.multiplier;
        this.score += points;
        this.shotScore += points;
        this.emit("hit", p.x, p.y, p.kind === "purple" ? `+${points}` : undefined, p.kind);
        if (p.kind === "green") {
            this.balls.push({ x: p.x, y: p.y - PEG - BALL - 1, vx: this.hits % 2 ? 160 : -160, vy: -260, slow: 0 });
            this.emit("split", p.x, p.y - 20, "MULTIBALL");
        }
        if (p.kind === "bomb") {
            this.emit("blast", p.x, p.y);
            for (const q of this.pegs) {
                if (!q.lit && q.kind !== "bumper" && Math.hypot(q.x - p.x, q.y - p.y) < BLAST) this.strike(q, true);
            }
        }
        if (!this.bonusBall && this.shotScore >= 2500) {
            this.bonusBall = true;
            this.ballsLeft++;
            this.emit("catch", W / 2, 300, "BIG SHOT! +1 BALL");
        }
        if (p.kind === "orange" && this.orangeLeft === 0) this.emit("clear", W / 2, 340, "ALL CLEAR!");
    }

    clearLit(match = () => true) {
        this.pegs = this.pegs.filter((p) => {
            if (!p.lit || !match(p)) return true;
            this.emit("pop", p.x, p.y, undefined, p.kind);
            return false;
        });
    }

    finish() {
        this.clearLit();
        if (this.orangeLeft === 0) {
            this.score += this.ballsLeft * 1000;
            this.status = "won";
        } else this.status = this.ballsLeft > 0 ? "aim" : "lost";
        this.best = Math.max(this.best, this.score);
        this.emit("end", 0, 0);
    }
}
