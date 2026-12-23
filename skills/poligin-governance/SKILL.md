---
name: poligin-governance
description: 'Configure, author, simulate, and troubleshoot Poligin Zero-Trust MCP Gateway policies, Okta OIDC and Microsoft Entra ID group rules, DSL expressions, and GitHub Copilot guardrails. Use when managing MCP security, writing Poligin rules, proxying MCP servers, or debugging denied tool calls.'
---

# Poligin Zero-Trust MCP Governance Skill

**[Poligin](https://www.poligin.com)** ([github.com/poligin](https://github.com/poligin)) is an enterprise **MCP Policy Enforcement Gateway (PEP)** and **AI Agent Policy Decision Point (PDP)** that enforces Zero-Trust authorization across AI agents, GitHub Copilot, and Model Context Protocol (MCP) servers using:
1. **Verified Identity:** Okta OIDC and Microsoft Entra ID Bearer JWT validation (`groups`, `roles`, `preferred_username` / `upn`).
2. **Contextual Intent & Risk:** Real-time prompt intent classification, jailbreak blocking, session taint tracking, and cumulative blast-radius budgets.
3. **Human-in-the-Loop (HITL) Step-Up:** `REQUIRE_APPROVAL` tickets (`appr-*`) before executing high-impact mutations.

- **Official Website:** [https://www.poligin.com](https://www.poligin.com)
- **GitHub Organization:** [https://github.com/poligin](https://github.com/poligin)

---

## 1. Built-In MCP Tools Exposed by Poligin Gateway (`/mcp`)

When GitHub Copilot is connected to `http://localhost:8080/mcp` (Streamable HTTP), Poligin exposes three built-in governance tools alongside any proxied downstream MCP servers:

- **`poligin_check_access`** (`action`, `resource`, `prompt?`): Pre-check if the current Okta/Entra caller is allowed to execute an action before running it.
- **`poligin_explain_denial`** (`action`, `resource`, `prompt?`): Run a non-mutating simulation trace (`/v1/decisions/explain`) showing every container and rule evaluated and exact skip reasons (`group mismatch`, `role mismatch`, `condition false`).
- **`poligin_request_approval`** (`ticket_id?`, `action?`, `resource?`, `prompt?`): Poll an existing `appr-*` approval ticket or trigger step-up evaluation.

---

## 2. Registering Downstream MCP Servers Behind Poligin Gateway

Instead of connecting Copilot directly to unguarded MCP servers, register them behind Poligin Gateway (`:8080`) so every tool call is policy-checked:

```bash
curl -s -X POST http://localhost:8080/api/v1/servers \
  -H "Content-Type: application/json" \
  -d '{
    "id": "fileserver",
    "name": "Filesystem MCP Server",
    "transport": "sse",
    "url": "http://poligin-fileserver:8082/sse",
    "tenant": "*",
    "enabled": true
  }'
```

---

## 3. Configuring Okta OIDC or Microsoft Entra ID Enforcement

### Okta OIDC
```bash
curl -s -X POST http://localhost:8080/api/v1/identity/provider \
  -H "Content-Type: application/json" \
  -d '{
    "enabled": true,
    "provider": "openid",
    "tenant_id": "your-org.okta.com",
    "client_id": "<OKTA_CLIENT_ID>",
    "issuer_url": "https://your-org.okta.com/oauth2/default"
  }'
```

### Microsoft Entra ID
```bash
curl -s -X POST http://localhost:8080/api/v1/identity/provider \
  -H "Content-Type: application/json" \
  -d '{
    "enabled": true,
    "provider": "azure_entra",
    "tenant_id": "<ENTRA_TENANT_UUID>",
    "client_id": "<ENTRA_APP_CLIENT_ID>"
  }'
```

---

## 4. Authoring & Publishing Poligin Rules

Published Poligin policy versions are immutable for audit compliance. Always follow the **Validate DSL → Create Template → Clone Version → Instantiate → Publish** workflow:

### Validate DSL Syntax
Supported identifiers include `user`, `risk`, `roles`, `groups`, `action`, `intent`, `session_blast_radius`, `contains(list, item)`, `startsWith(s, prefix)`, and `has_taint(tag)`:
```bash
curl -s -X POST http://localhost:3000/api/v1/dsl/validate \
  -H "Content-Type: application/json" \
  -d '{"condition": "user == \"alice@acme.com\" && risk < 0.6"}'
```

### Rule Matching Rules to Remember
- When a rule specifies **both** `roles` and `groups`, **both** dimensions must match. For Okta tokens that emit `groups` without a `roles` claim, set `"roles": ["*"]` and list the required Okta groups in `"groups": ["okta-finance"]`.
- Containers using `"strategy": "first_match"` evaluate rules in descending `priority` order (`150` before `100`). Place explicit `deny` rules for restricted mutations at a higher priority than general `allow` rules.
