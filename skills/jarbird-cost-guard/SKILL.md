---
name: jarbird-cost-guard
description: 'Compare live OpenRouter vs. JarBird model pricing: token spreads, context-window cliffs, prompt-cache break-even, top-up fees, and ZDR routing safety. Use when choosing between OpenRouter and JarBird for a Claude Code, Cursor, or Codex project, or when a cost anomaly appears in billing.'
---

# JarBird Cost Guard

A read-only comparison skill for evaluating live pricing differences between OpenRouter and JarBird for the same underlying models. Use it when deciding which gateway to route a project through, or when investigating a billing anomaly.

## When to Use

- Compare per-token costs for a specific model across OpenRouter and JarBird
- Check whether a context-window cliff will trigger a price jump at your expected prompt length
- Evaluate prompt-cache break-even for a long-system-prompt workload
- Inspect top-up fee structures or ZDR routing surcharges before committing to a gateway
- Identify whether a model tier or routing change caused a cost spike in billing

## What This Skill Does

Reads live pricing data from the [openrouter-vs-jarbird-live](https://github.com/elevenyellow/openrouter-vs-jarbird-live) source and surfaces:

- **Token spreads**: input and output cost per million tokens on each gateway for the same model
- **Context-window cliffs**: price breakpoints triggered by prompt length
- **Prompt-cache break-even**: minimum repeated tokens at which caching saves money versus full input rate
- **Top-up fees**: per-credit or per-top-up surcharges on each gateway
- **ZDR routing safety**: whether a model route qualifies for zero-data-retention handling

## Usage

After installing, ask Copilot:

- "Compare OpenRouter vs. JarBird pricing for this model"
- "At what context length does the price cliff hit for this model on JarBird?"
- "Is ZDR routing available for this model on OpenRouter?"

## Source

[elevenyellow/openrouter-vs-jarbird-live](https://github.com/elevenyellow/openrouter-vs-jarbird-live)

> Maintained by JarBird (elevenyellow).
