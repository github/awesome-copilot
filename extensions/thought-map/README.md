# Thought Map

A live whiteboard beside the chat. As you talk with Copilot, the canvas maps the conversation's ideas, questions, options, decisions and risks, grouped into topics in the order they came up, and shows how they connect. A background facilitator keeps it up to date after every turn, so Copilot can stay focused on the discussion.

![Thought Map canvas](assets/preview.png)

It's built for working conversations such as strategy, architecture, research and brainstorming, where you want to see the shape of the discussion at a glance, come back later to catch up, or point Copilot at one item and dig into it.

## Getting started

1. Install the plugin:

   ```bash
   copilot plugin install thought-map@awesome-copilot
   ```

2. In any chat, ask Copilot to "open the Thought Map".

The first time you open it in a chat, the facilitator maps the conversation so far. After that it adds each new turn when Copilot finishes replying. In chats where you never open the map, it stays inactive: no files and no extra context.

## Using the map

- **Read the story.** Topics are numbered lanes in the order they came up. Use ← / → (or the story bar) to walk through them, and Home to go back to the start. Zoomed out, the map still shows decisions, open questions and risks.
- **Point Copilot at something.** Select one or more cards, then just ask in the chat: Copilot knows what you selected. The side sheet also has **Go deeper**, **Challenge it** and **Next steps** shortcuts, and shows exactly what Copilot will be told.
- **Edit freely.** Rename or re-describe items, change their status, drag cards, add sticky notes (double-click the canvas or use **Note**), or remove items. The facilitator keeps your edits and Copilot is told what you changed.
- **Stay oriented.** **Follow** keeps the view on what Copilot is discussing. **Tidy** re-arranges everything, including cards you dragged. **Fit** (F) shows the whole map, and `/` searches it.

## Talking to the facilitator

The facilitator has its own private chat that Copilot doesn't see, so map housekeeping never clutters the main conversation. Open it with the **Facilitator** button, or type in the main chat:

```text
/map merge the two sync options and split the "Building it" topic
/facilitator always write labels in plain English
```

It can restructure the map (merge, split, move or re-label items), change the layout (cards per row, collapse or expand topics) and remember standing instructions for this map.

## Settings

Open **Facilitator → Settings**. Settings apply to every chat right away and are saved in `~/.copilot/thought-map/settings.json`.

| Setting | Options | Default |
| --- | --- | --- |
| Model | Any model available to you, with its cost tier | GPT-6.2 Sol |
| Reasoning | The levels the chosen model supports, or the model's default | High |
| Update the map | After every 1, 2, 3 or 5 turns, or only when you ask (**Update now**) | Every turn |
| Detail | Concise, balanced or detailed (up to 2, 4 or 6 new cards per turn) | Balanced |
| Briefing for Copilot | Only when Copilot has lost those turns to compaction, always, or never | After compaction |
| Cards per row | Fit the panel, or a fixed number | Fit the panel |
| Instructions for every map | Free text, one instruction per line | None |

If the chosen model can't run, the facilitator uses the chat's own model and shows a warning.

## How it works

- **Facilitator.** After each turn, a dedicated background subagent (a workflow agent with no tools) reads the new turn and returns structured map operations. The extension checks the result against a set of flow rules (every item belongs to a topic and connects to the story, no duplicate options, a cap on new items per turn) and asks the facilitator for a fix pass when something is off.
- **Minimal context for Copilot.** Copilot already has the conversation, so on most turns it receives nothing from the map. When you select items, it gets a short pointer to them. It gets a fuller briefing only after compaction has removed those turns from its context, or when it asks with the `thought_map_context` tool.
- **Canvas.** A small HTTP server bound to `127.0.0.1` with a random per-session token serves the canvas and pushes live updates. Rendering uses [Cytoscape.js](https://js.cytoscape.org/) (MIT, vendored in `web/vendor`).

## Data and cost

- Each chat's map is stored with that chat's session files (`files/thought-map.json` and `files/thought-map-log.json`). Nothing is sent anywhere except the model calls the facilitator makes through Copilot.
- The facilitator makes one model call per mapped turn (plus a fix pass when needed), which uses your Copilot model quota. Use **Update the map** and **Detail** to reduce it.

## License

MIT
