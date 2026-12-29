import test from "node:test";
import assert from "node:assert/strict";
import { PegGame, LAUNCH, H, BALL } from "./engine.js";

const piece = (kind, x, y) => ({ kind, x, y, hp: 1, lit: false });
const target = (kind) => piece(kind, LAUNCH.x, 200); // directly below the launcher
const spare = () => piece("orange", 30, 300); // out of the ball's way

function gameWith(pegs, { level = 1, score = 0 } = {}) {
    const game = new PegGame();
    game.start(level, score);
    game.pegs = pegs;
    game.orangeTotal = game.orangeLeft;
    return game;
}
function fireAndHit(game) {
    const [first] = game.pegs;
    assert.equal(game.fire(), true);
    for (let i = 0; i < 120 && !first.lit; i++) game.update(1 / 60);
    assert.equal(first.lit, true);
}
// Moves a ball past the bucket and off the board, so it is never caught.
function drop(game, ball) {
    ball.y = H + BALL + 1;
    game.update(1 / 60);
}

test("a multiball shot ends only when every ball is gone", () => {
    const game = gameWith([target("green"), spare()]);
    fireAndHit(game);
    assert.equal(game.balls.length, 2);

    drop(game, game.balls[0]);
    assert.equal(game.balls.length, 1);
    assert.equal(game.status, "flying");
    assert.equal(game.fire(), false);

    drop(game, game.balls[0]);
    assert.equal(game.status, "aim");
    assert.equal(game.ballsLeft, 9);
    assert.deepEqual(game.pegs.map((p) => p.kind), ["orange"]);
});

test("clearing the last orange peg wins, pays for spare balls, and carries the score forward", () => {
    const game = gameWith([target("orange")], { score: 500 });
    fireAndHit(game);
    assert.equal(game.status, "flying");
    drop(game, game.balls[0]);
    assert.equal(game.status, "won");
    assert.equal(game.score, 500 + 100 * 10 + 9 * 1000);

    game.advance();
    assert.equal(game.level, 2);
    assert.equal(game.status, "aim");
    assert.equal(game.ballsLeft, 10);
    assert.equal(game.score, 10500);
});

test("clearing the last orange peg with the last ball still wins", () => {
    const game = gameWith([target("orange")]);
    game.ballsLeft = 1;
    fireAndHit(game);
    drop(game, game.balls[0]);
    assert.equal(game.status, "won");
    assert.equal(game.score, 1000);
});

test("running out of balls loses, and retrying restores the level-entry score and board", () => {
    const game = gameWith([target("blue"), spare()], { level: 2, score: 500 });
    game.ballsLeft = 1;
    fireAndHit(game);
    drop(game, game.balls[0]);
    assert.equal(game.status, "lost");
    assert.equal(game.score, 510);
    assert.equal(game.fire(), false);

    game.advance();
    const fresh = new PegGame();
    fresh.start(2, 500);
    assert.equal(game.level, 2);
    assert.equal(game.status, "aim");
    assert.equal(game.score, 500);
    assert.equal(game.ballsLeft, 10);
    assert.deepEqual(game.pegs, fresh.pegs);
});
