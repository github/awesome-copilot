# Peg Drop Plugin

A turn-based peg-bouncing game for the Copilot side panel. Aim, fire, and clear the orange pegs. Nothing happens between shots, so it is easy to pause while you work.

![Four Peg Drop boards](../../extensions/peg-drop/assets/layouts.png)

## Installation

```bash
copilot plugin install peg-drop@awesome-copilot
```

Then ask Copilot to open Peg Drop.

## How to play

- Aim with the mouse and click to fire, or use the left and right arrow keys and Space. Hold Shift for fine aiming.
- Clear every orange piece, marked with a star, before you run out of balls. Landing in the moving bucket returns your ball.
- Green pieces, marked with a plus, add a second ball. Purple pieces, marked with a diamond, are worth bonus points.
- Bombs clear nearby pieces, silver-rimmed pieces take two hits, and pink bumpers never break.
- **Reset** restarts the current level.

There are 12 layouts, which repeat with more orange pieces and armor as the levels go up.

## Privacy

The game runs from a local server on `127.0.0.1`, has no dependencies, makes no external requests, and stores nothing. Progress is not saved, so closing or reloading the panel starts again at level 1.

## Source

This plugin is part of [Awesome Copilot](https://github.com/github/awesome-copilot).

## License

MIT
