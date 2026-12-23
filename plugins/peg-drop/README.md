# Peg Drop Plugin

A turn-based peg-bouncing game for the Copilot side panel. Aim, fire, and clear the orange pegs. Nothing happens between shots, so it is easy to stop and pick up again.

![Four Peg Drop boards](../../extensions/peg-drop/assets/layouts.png)

## Installation

```bash
copilot plugin install peg-drop@awesome-copilot
```

Then ask Copilot to open Peg Drop.

## How to play

- Aim with the mouse and click to fire, or use the left and right arrow keys and Space. Hold Shift for fine aiming.
- Clear every orange piece before you run out of balls. Landing in the moving bucket returns your ball.
- Green pegs add a second ball, and purple pegs are worth bonus points.
- Bombs clear nearby pieces, silver-rimmed pieces take two hits, and pink bumpers never break.
- **Reset** restarts the current level.

There are 12 layouts, which repeat with more orange pieces and armor as the levels go up.

## Privacy and storage

The game runs from a local server on `127.0.0.1`, has no dependencies, and makes no external requests. Progress is saved to `~/.copilot/extensions/peg-drop/artifacts/save.json`.

## Source

This plugin is part of [Awesome Copilot](https://github.com/github/awesome-copilot).

## License

MIT
