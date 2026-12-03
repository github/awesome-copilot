---
name: kling-ai-global-plugin
description: Use the official Kling AI Global MCP server for user-requested Kling image or video creation. Applies to image generation, video generation, motion control, and related Kling workflows on a Global account.
---

# Kling AI Global

Use this plugin when the user asks to create or edit images or videos with Kling AI Global.

- Use only the tools exposed by the `kling-ai-global-plugin` MCP server. Inspect the live tool list and schemas before choosing a tool; do not guess tool names or arguments.
- OAuth uses the user's Global Kling account. Global and China accounts and credit balances are separate; do not switch regions implicitly.
- Image and video generation may consume credits. Before submitting a generation, show the final prompt and selected settings and get the user's confirmation.
- If a request fails or times out, report the result and ask before retrying; a timeout may still have created a task.
- Report task IDs and returned results without claiming an asset was created unless the MCP response confirms it.
