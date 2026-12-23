---
name: 'Poligin Zero-Trust Guardrail'
description: 'Enforces Zero-Trust Okta/Entra RBAC, prompt intent, and blast-radius policies via Poligin MCP Gateway before Copilot executes tools'
tags: ['security', 'zero-trust', 'preToolUse', 'mcp', 'okta', 'entra-id', 'guardrails']
---

# Poligin Zero-Trust PreToolUse Hook for GitHub Copilot

[![Poligin Website](https://img.shields.io/badge/Website-www.poligin.com-0ea5e9?style=flat-square)](https://www.poligin.com)
[![Poligin GitHub](https://img.shields.io/badge/GitHub-github.com%2Fpoligin-181717?style=flat-square&logo=github)](https://github.com/poligin)

GitHub Copilot `preToolUse` governance hook powered by **[Poligin](https://www.poligin.com)** ([https://github.com/poligin](https://github.com/poligin)).

## Overview

Intercepts every GitHub Copilot tool execution (native `bash`, `editFiles`, and third-party MCP servers), evaluates caller identity (Okta OIDC / Microsoft Entra ID), prompt intent, session taints, and blast-radius budgets against the [Poligin Zero-Trust MCP Gateway](https://www.poligin.com), and returns `allow`, `deny`, or `ask` (Human-in-the-Loop step-up approval).

- **Website:** [https://www.poligin.com](https://www.poligin.com)
- **GitHub:** [https://github.com/poligin](https://github.com/poligin)
