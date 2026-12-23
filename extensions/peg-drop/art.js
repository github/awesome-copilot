import { W, H, BALL, PEG, BRICK, BUMPER, BUCKET_Y, BUCKET_HALF, LAUNCH, layoutName } from "./engine.js";

// [dark edge, base, bright]
export const colors = {
    blue: ["#153a94", "#3b7df0", "#b9d8ff"], orange: ["#a03a08", "#ff8425", "#ffe2ae"], green: ["#0c6b3a", "#2cc774", "#c2ffdb"],
    purple: ["#571f96", "#b45cf5", "#f0d6ff"], bomb: ["#12131c", "#3a3d50", "#ff7a5c"], bumper: ["#8c1450", "#ff4f9a", "#ffd3e6"],
};
const themes = [
    { sky: ["#10204f", "#31509a", "#7d7cc0"], hills: ["#28407f", "#1b2d62", "#111d45"], glow: "#fff3cf" },
    { sky: ["#2a1245", "#7a2f6d", "#e0795f"], hills: ["#64295f", "#451d4d", "#2a1236"], glow: "#ffd59a" },
    { sky: ["#06283a", "#10616b", "#5fb59b"], hills: ["#12515a", "#0c3a45", "#07262f"], glow: "#e3fff0" },
    { sky: ["#160f3a", "#43318f", "#a05fc0"], hills: ["#3a2a7a", "#281d5a", "#18123c"], glow: "#f3dcff" },
];
let scene, sceneKey;

function background(level, scale) {
    const key = `${level}:${scale}`;
    if (key === sceneKey) return scene;
    sceneKey = key;
    scene = document.createElement("canvas");
    scene.width = Math.ceil(W * scale);
    scene.height = Math.ceil(H * scale);
    const c = scene.getContext("2d"), t = themes[(level - 1) % themes.length];
    const noise = (i) => { const v = Math.sin(i * 127.1 + level * 311.7) * 43758.5; return v - Math.floor(v); };
    c.scale(scale, scale);
    const sky = c.createLinearGradient(0, 0, 0, H);
    t.sky.forEach((color, i) => sky.addColorStop(i / 2, color));
    c.fillStyle = sky;
    c.fillRect(0, 0, W, H);
    for (let i = 0; i < 70; i++) {
        disc(c, noise(i + 100) * W, noise(i + 200) * 380, 0.5 + noise(i + 300), `rgba(255,255,255,${0.15 + noise(i) * 0.5})`);
    }
    const mx = 60 + noise(5) * 240, my = 110 + noise(6) * 60;
    const halo = c.createRadialGradient(mx, my, 10, mx, my, 120);
    halo.addColorStop(0, `${t.glow}88`);
    halo.addColorStop(1, `${t.glow}00`);
    c.fillStyle = halo;
    c.fillRect(0, 0, W, H);
    disc(c, mx, my, 24, `${t.glow}cc`);
    t.hills.forEach((color, i) => {
        c.fillStyle = color;
        c.beginPath();
        c.moveTo(0, H);
        for (let x = 0; x <= W; x += 6) {
            c.lineTo(x, 400 + i * 85 + Math.sin(x / (55 - i * 9) + noise(i + 20) * 6) * 28 + Math.sin(x / 19 + i * 2) * 7);
        }
        c.lineTo(W, H);
        c.fill();
    });
    c.fillStyle = "rgba(6,10,28,.12)";
    c.fillRect(0, 0, W, H);
    return scene;
}

function disc(c, x, y, r, fill) {
    c.beginPath();
    c.arc(x, y, r, 0, Math.PI * 2);
    c.fillStyle = fill;
    c.fill();
}
function text(c, value, x, y, size, color) {
    c.font = `700 ${size}px system-ui, sans-serif`;
    c.lineJoin = "round";
    c.lineWidth = size / 5;
    c.strokeStyle = "rgba(6,10,28,.75)";
    c.strokeText(value, x, y);
    c.fillStyle = color;
    c.fillText(value, x, y);
}
function orb(c, x, y, r, [dark, base, bright], lit) {
    const g = c.createRadialGradient(x - r * 0.35, y - r * 0.4, r * 0.1, x, y, r);
    g.addColorStop(0, lit ? "#ffffff" : bright);
    g.addColorStop(0.45, lit ? bright : base);
    g.addColorStop(1, lit ? base : dark);
    disc(c, x, y, r, g);
}
function brickPath(c, p, inset) {
    const s = p.shape, half = BRICK - inset;
    c.beginPath();
    if (s.r) {
        const h = s.h - inset / s.r;
        c.arc(s.cx, s.cy, s.r + half, s.a - h, s.a + h);
        c.arc(s.cx, s.cy, s.r - half, s.a + h, s.a - h, true);
    } else {
        const length = Math.hypot(s.dx, s.dy), k = 1 - inset / length, dx = s.dx * k, dy = s.dy * k;
        const nx = (-s.dy / length) * half, ny = (s.dx / length) * half;
        c.moveTo(p.x - dx + nx, p.y - dy + ny);
        c.lineTo(p.x + dx + nx, p.y + dy + ny);
        c.lineTo(p.x + dx - nx, p.y + dy - ny);
        c.lineTo(p.x - dx - nx, p.y - dy - ny);
    }
    c.closePath();
}
// Symbols identify the special kinds without relying on color. Blue is plain, and bombs have a fuse.
const symbols = {
    orange: Array.from({ length: 10 }, (_, i) => {
        const a = (i * Math.PI) / 5, r = i % 2 ? 2.4 : 5.4;
        return [Math.sin(a) * r, -Math.cos(a) * r];
    }),
    green: [[-1.5, -4.5], [1.5, -4.5], [1.5, -1.5], [4.5, -1.5], [4.5, 1.5], [1.5, 1.5], [1.5, 4.5], [-1.5, 4.5], [-1.5, 1.5], [-4.5, 1.5], [-4.5, -1.5], [-1.5, -1.5]],
    purple: [[0, -5], [4, 0], [0, 5], [-4, 0]],
};
function drawSymbol(c, p) {
    const points = symbols[p.kind];
    if (!points) return;
    c.beginPath();
    const size = p.shape ? 0.68 : 1;
    for (const [x, y] of points) c.lineTo(p.x + x * size, p.y + y * size);
    c.closePath();
    c.lineJoin = "round";
    c.lineWidth = 2 * size;
    c.strokeStyle = colors[p.kind][0];
    c.stroke();
    c.fillStyle = "#ffffff";
    c.fill();
}
function drawPeg(c, p) {
    const tone = colors[p.kind];
    if (p.lit) {
        const halo = c.createRadialGradient(p.x, p.y, 2, p.x, p.y, 22);
        halo.addColorStop(0, `${tone[2]}aa`);
        halo.addColorStop(1, `${tone[2]}00`);
        disc(c, p.x, p.y, 22, halo);
    }
    if (p.kind === "bumper") {
        disc(c, p.x, p.y + 2, BUMPER, "rgba(0,0,0,.35)");
        disc(c, p.x, p.y, BUMPER, "#f4e9ff");
        orb(c, p.x, p.y, BUMPER - 3, tone);
        disc(c, p.x, p.y, 4, "#fff");
        return;
    }
    if (p.shape) {
        brickPath(c, p, 0);
        c.fillStyle = p.hp > 1 ? "#dfe6f2" : p.lit ? "#ffffff" : tone[2];
        c.fill();
        brickPath(c, p, p.hp > 1 ? 2.6 : 1.4);
        const g = c.createLinearGradient(p.x, p.y - 12, p.x, p.y + 12);
        g.addColorStop(0, p.lit ? "#ffffff" : tone[1]);
        g.addColorStop(1, p.lit ? tone[1] : tone[0]);
        c.fillStyle = g;
        c.fill();
    } else {
        disc(c, p.x, p.y + 1.5, PEG + 0.5, "rgba(0,0,0,.35)");
        if (p.hp > 1) disc(c, p.x, p.y, PEG + 2, "#dfe6f2");
        orb(c, p.x, p.y, PEG, tone, p.lit);
    }
    drawSymbol(c, p);
    if (p.kind === "bomb") {
        c.strokeStyle = "#e8c48a";
        c.lineWidth = 1.5;
        c.beginPath();
        c.moveTo(p.x + 4, p.y - 6);
        c.quadraticCurveTo(p.x + 6, p.y - 12, p.x + 10, p.y - 11);
        c.stroke();
        disc(c, p.x + 10, p.y - 11, 2.4, "#ffb13d");
    }
}

export function drawBoard(c, game, view, fx) {
    c.drawImage(background(game.level, view.pixels), 0, 0, W, H);
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.lineCap = "round";
    if (game.status === "aim") {
        game.preview().forEach(([x, y], i) => disc(c, x, y, 2.2, `rgba(255,244,200,${Math.max(0.25, 0.95 - i * 0.03)})`));
    }
    for (const p of game.pegs) drawPeg(c, p);

    const bx = game.bucketX, metal = c.createLinearGradient(bx - BUCKET_HALF, 0, bx + BUCKET_HALF, 0);
    metal.addColorStop(0, "#b57a1e");
    metal.addColorStop(0.35, "#ffe9a3");
    metal.addColorStop(1, "#a86a14");
    c.beginPath();
    c.moveTo(bx - BUCKET_HALF, BUCKET_Y);
    c.lineTo(bx - BUCKET_HALF + 8, H + 4);
    c.lineTo(bx + BUCKET_HALF - 8, H + 4);
    c.lineTo(bx + BUCKET_HALF, BUCKET_Y);
    c.fillStyle = "#1a1230";
    c.fill();
    c.strokeStyle = metal;
    c.lineWidth = 6;
    c.stroke();
    text(c, "FREE BALL", bx, BUCKET_Y + 14, 10, "#ffe9a3");

    c.save();
    c.translate(LAUNCH.x, LAUNCH.y);
    c.rotate(-game.angle);
    const barrel = c.createLinearGradient(-9, 0, 9, 0);
    barrel.addColorStop(0, "#8d5a12");
    barrel.addColorStop(0.4, "#ffe9a3");
    barrel.addColorStop(1, "#8d5a12");
    c.fillStyle = barrel;
    c.fillRect(-8, 0, 16, 30);
    c.fillRect(-10, 26, 20, 6);
    c.restore();
    orb(c, LAUNCH.x, LAUNCH.y, 19, ["#8d5a12", "#e8b23e", "#fff3c4"]);
    disc(c, LAUNCH.x, LAUNCH.y, 13, "#1a1230");
    text(c, game.ballsLeft, LAUNCH.x, LAUNCH.y + 1, 15, "#ffe9a3");

    for (const t of fx.trail) {
        c.globalAlpha = t.life * 1.6;
        disc(c, t.x, t.y, BALL * (0.3 + t.life * 2), "#bfe3ff");
    }
    c.globalAlpha = 1;
    for (const b of game.balls) orb(c, b.x, b.y, BALL, ["#7d8bad", "#dfe8fb", "#ffffff"]);
    for (const r of fx.rings) {
        c.globalAlpha = r.life / r.total;
        c.strokeStyle = r.color;
        c.lineWidth = 3;
        c.beginPath();
        c.arc(r.x, r.y, r.size * (1 - r.life / r.total), 0, Math.PI * 2);
        c.stroke();
    }
    for (const p of fx.sparks) {
        c.globalAlpha = Math.min(1, p.life * 2.5);
        disc(c, p.x, p.y, 1.9, p.color);
    }
    for (const l of fx.labels) {
        c.globalAlpha = Math.min(1, l.life * 2);
        text(c, l.text, l.x, l.y - (1.4 - l.life) * 25, 18, "#ffffff");
    }
    c.globalAlpha = 1;

    if (game.status === "won" || game.status === "lost") {
        const won = game.status === "won";
        c.fillStyle = "rgba(12,14,40,.92)";
        c.strokeStyle = won ? "#7dffb0" : "#ff9d5c";
        c.lineWidth = 2;
        c.beginPath();
        c.rect(24, 265, W - 48, 140);
        c.fill();
        c.stroke();
        text(c, won ? `Level ${game.level} clear!` : "Out of balls", W / 2, 302, 26, won ? "#7dffb0" : "#ff9d5c");
        text(c, won ? `Includes ${(game.ballsLeft * 1000).toLocaleString()} for spare balls` : `${game.orangeLeft} orange left`, W / 2, 337, 14, "#eaf1ff");
        text(c, won ? `Click for ${layoutName(game.level + 1)}` : "Click to retry this level", W / 2, 373, 15, "#ffe9a3");
    }
}
