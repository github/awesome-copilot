import { PegGame, W, H, LAUNCH, BLAST, layoutName } from "./engine.js";
import { colors, drawBoard } from "./art.js";

const $ = (id) => document.getElementById(id);
const canvas = $("table"), ctx = canvas.getContext("2d");
const game = new PegGame();
// ?preview=N opens any level without loading or saving progress.
const preview = Number(new URLSearchParams(location.search).get("preview"));
const fx = { sparks: [], labels: [], rings: [], trail: [] };
let ready = false, muted = false, audio, running = false, last = 0;
let view = { s: 1, x: 0, y: 0, pixels: 1 }, revision = 0, saving = Promise.resolve();

function tone(from, to, length, type = "triangle", volume = 0.07) {
    if (muted) return;
    audio ??= new AudioContext();
    if (audio.state === "suspended") audio.resume();
    const osc = audio.createOscillator(), gain = audio.createGain(), now = audio.currentTime;
    osc.type = type;
    osc.frequency.setValueAtTime(from, now);
    osc.frequency.exponentialRampToValueAtTime(to, now + length);
    gain.gain.setValueAtTime(volume, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + length);
    osc.connect(gain).connect(audio.destination);
    osc.start(now);
    osc.stop(now + length);
}

function label(text, x, y) {
    fx.labels.push({ text, x: Math.max(80, Math.min(W - 80, x)), y, life: 1.4 });
    wake();
}

function store() {
    if (preview) return;
    const state = game.save();
    saving = saving.then(async () => {
        const res = await fetch("/save", { method: "POST", body: JSON.stringify({ ...state, rev: revision }) });
        const reply = await res.json();
        if (res.ok) revision = reply.rev;
        else if (res.status === 409 && game.load(reply)) {
            revision = reply.rev || 0;
            label("Loaded newer save", W / 2, 300);
        } else throw new Error("Save rejected");
    }).catch(() => label("Couldn't save", W / 2, 300));
}

function burst(e, count, speed) {
    const color = colors[e.kind][2];
    for (let i = 0; i < count; i++) {
        const a = Math.random() * 7, v = speed * (0.3 + Math.random());
        fx.sparks.push({ x: e.x, y: e.y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: 0.45, color });
    }
}
function ringAt(e, size, total, color) { fx.rings.push({ x: e.x, y: e.y, size, total, life: total, color }); }

function handleEvents() {
    for (const e of game.events.splice(0)) {
        if (e.type === "fire") tone(160, 420, 0.15);
        if (e.type === "hit") {
            const pitch = 330 * 2 ** (Math.min(e.hits, 24) / 12);
            tone(pitch, pitch * 1.02, 0.14);
            burst(e, 6, 90);
        }
        if (e.type === "pop") { burst(e, 4, 60); ringAt(e, 16, 0.3, colors[e.kind][2]); }
        if (e.type === "crack") { tone(1500, 700, 0.07, "square", 0.03); burst(e, 4, 70); }
        if (e.type === "bumper") { tone(220, 520, 0.12, "square", 0.04); ringAt(e, 30, 0.3, "#ffd3e6"); }
        if (e.type === "blast") { tone(190, 40, 0.45, "sawtooth"); burst({ ...e, kind: "bomb" }, 22, 220); ringAt(e, BLAST, 0.4, "#ffb13d"); }
        if (["split", "catch", "clear"].includes(e.type)) tone(420, 1300, 0.4);
        if (e.type === "end") {
            if (game.status === "lost") tone(300, 80, 0.6);
            store();
        }
        if (e.text) label(e.text, e.x, e.y);
    }
}

function act() {
    if (!ready || game.status === "flying") return;
    if (game.status === "aim") game.fire();
    else {
        game.advance();
        label(layoutName(game.level).toUpperCase(), W / 2, 110);
        store();
    }
    wake();
}
function aimAt(e) {
    game.aim(Math.atan2((e.offsetX - view.x) / view.s - LAUNCH.x, (e.offsetY - view.y) / view.s - LAUNCH.y));
    wake();
}
canvas.addEventListener("pointermove", aimAt);
canvas.addEventListener("pointerdown", (e) => { canvas.setPointerCapture(e.pointerId); aimAt(e); });
canvas.addEventListener("pointerup", (e) => { if (e.button === 0) { aimAt(e); act(); } });
addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.code === "ArrowLeft" || e.code === "ArrowRight") {
        game.aim(game.angle + (e.code === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 0.005 : 0.025));
        wake();
    } else if (e.code === "Space" && !(e.target instanceof HTMLButtonElement)) {
        if (!e.repeat) act();
    } else return;
    e.preventDefault();
});
$("mute").onclick = (e) => {
    muted = !muted;
    e.currentTarget.textContent = muted ? "Unmute" : "Mute";
    e.currentTarget.setAttribute("aria-pressed", muted);
    e.currentTarget.blur();
};

let resetTimer;
function disarmReset() {
    clearTimeout(resetTimer);
    resetTimer = undefined;
    $("reset").textContent = "Reset";
    $("reset").classList.remove("confirm");
}
$("reset").onclick = (e) => {
    if (!ready) return;
    if (!resetTimer) {
        $("reset").textContent = "Sure?";
        $("reset").classList.add("confirm");
        resetTimer = setTimeout(disarmReset, 3000);
        return;
    }
    disarmReset();
    e.currentTarget.blur();
    game.events = [];
    game.start(game.level, game.levelScore);
    for (const key of Object.keys(fx)) fx[key] = [];
    label("BOARD RESET", W / 2, 110);
    store();
};

function draw() {
    const dpr = devicePixelRatio || 1, cw = canvas.clientWidth, ch = canvas.clientHeight;
    const pw = Math.round(cw * dpr), ph = Math.round(ch * dpr);
    if (!pw || !ph) return;
    if (canvas.width !== pw || canvas.height !== ph) { canvas.width = pw; canvas.height = ph; }
    const s = Math.min(cw / W, ch / H);
    view = { s, x: (cw - W * s) / 2, y: (ch - H * s) / 2, pixels: s * dpr };
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, pw, ph);
    ctx.setTransform(s * dpr, 0, 0, s * dpr, view.x * dpr, view.y * dpr);
    ctx.save();
    ctx.beginPath();
    ctx.roundRect(0, 0, W, H, 10);
    ctx.clip();
    drawBoard(ctx, game, view, fx);
    ctx.restore();
    $("score").textContent = game.score.toLocaleString();
    $("meta").textContent = `Level ${game.level} \u00b7 ${game.orangeLeft} orange left \u00b7 ${game.multiplier}x \u00b7 Best ${Math.max(game.best, game.score).toLocaleString()}`;
    const tips = [];
    if (game.pegs.some((p) => p.kind === "bomb")) tips.push("Bombs clear nearby pegs");
    if (game.pegs.some((p) => p.hp > 1)) tips.push("Silver takes 2 hits");
    $("tips").textContent = tips.join(" \u00b7 ") || "Clear all the orange pegs";
}

// Frames are only drawn while something is moving, so an idle game uses no CPU.
function wake() {
    if (running) return;
    running = true;
    last = performance.now();
    requestAnimationFrame(frame);
}
function frame(now) {
    const dt = Math.max(0, Math.min(1 / 30, (now - last) / 1000));
    last = now;
    if (game.status === "flying") {
        const target = game.orangeLeft === 1 && game.pegs.find((p) => p.kind === "orange" && !p.lit);
        const close = target && game.balls.some((b) => Math.hypot(b.x - target.x, b.y - target.y) < 60);
        for (const b of game.balls) fx.trail.push({ x: b.x, y: b.y, life: 0.3 });
        game.update(close ? dt * 0.3 : dt);
    }
    handleEvents();
    for (const p of fx.sparks) { p.x += p.vx * dt; p.y += p.vy * dt; }
    for (const key of Object.keys(fx)) {
        for (const item of fx[key]) item.life -= dt;
        fx[key] = fx[key].filter((item) => item.life > 0);
    }
    draw();
    running = game.status === "flying" || Object.values(fx).some((list) => list.length);
    if (running) requestAnimationFrame(frame);
}
new ResizeObserver(wake).observe(canvas);

try {
    if (preview) game.start(preview, 0);
    else {
        const saved = await (await fetch("/save")).json();
        if (game.load(saved)) revision = saved.rev || 0;
    }
} catch {}
ready = true;
wake();
