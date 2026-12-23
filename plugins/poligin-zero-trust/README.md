# Poligin — Zero-Trust MCP Gateway & AI Agent Governance for GitHub Copilot

[![Poligin Website](https://img.shields.io/badge/Website-www.poligin.com-0ea5e9?style=flat-square)](https://www.poligin.com)
[![Poligin GitHub](https://img.shields.io/badge/GitHub-github.com%2Fpoligin-181717?style=flat-square&logo=github)](https://github.com/poligin)
[![MCP Protocol](https://img.shields.io/badge/MCP-Streamable%20HTTP%20%26%20SSE-10b981?style=flat-square)](https://www.poligin.com)

**[Poligin](https://www.poligin.com)** ([github.com/poligin](https://github.com/poligin)) is an enterprise **Zero-Trust MCP Gateway (Policy Enforcement Point)** and **AI Agent Policy Decision Point (PDP)** for GitHub Copilot (VS Code, Copilot CLI, and GitHub Coding Agent).

Instead of trusting an LLM or AI coding agent to police itself, the [Poligin Zero-Trust MCP Gateway](https://www.poligin.com) enforces deterministic **RBAC / ABAC authorization**, **Okta OIDC & Microsoft Entra ID group verification**, **contextual prompt-intent & blast-radius guardrails**, and **Human-in-the-Loop (HITL) step-up approvals** before any tool or MCP server action executes.

- **Official Website:** [https://www.poligin.com](https://www.poligin.com)
- **GitHub Organization:** [https://github.com/poligin](https://github.com/poligin)

---

## Why Use Poligin with GitHub Copilot?

- **Identity-Aware MCP Security (Okta & Microsoft Entra ID):** Cryptographically validates OAuth 2.0 / OIDC Bearer tokens and enforces real-time directory `groups` and `roles` across every MCP tool call.
- **Universal `preToolUse` Copilot Guardrails:** Intercepts *both* native Copilot tools (`bash`, `editFiles`) and third-party MCP servers before execution, blocking unauthorized writes, secret exfiltration, and OWASP LLM06 Excessive Agency.
- **Toxic-Flow & Blast-Radius Containment:** Tracks multi-turn session taints (PII, financial data, credentials) and cumulative blast-radius budgets across agent turns.
- **Human-in-the-Loop Step-Up Approvals:** Pauses high-risk operations with real-time approval tickets (`REQUIRE_APPROVAL`) instead of blind allow/deny.

---

## Included Components

| Path | Component Type | Purpose |
| :--- | :--- | :--- |
| `plugin.json` | **Plugin Manifest** | Agent Plugins 1.0 / Copilot CLI manifest (`copilot plugin install`) |
| `hooks/hooks.json` + `hooks/scripts/poligin-guard.{sh,ps1}` | **`preToolUse` Hook** | Intercepts **every** Copilot tool call (built-in `bash`/file edits + all MCP tools) and enforces [Poligin](https://www.poligin.com) Okta / Microsoft Entra ID policies, intent checks, and step-up approvals |
| `mcp.json` | **MCP Gateway Config** | Connects Copilot via Streamable HTTP (`/mcp`) to Poligin Gateway, exposing downstream proxied tools + 3 built-in Poligin governance tools (`poligin_check_access`, `poligin_explain_denial`, `poligin_request_approval`) |
| `skills/poligin-governance/SKILL.md` | **Agent Skill** | Teaches Copilot how to register downstream MCP servers, configure Okta/Entra ID, validate Poligin DSL, and publish immutable policy versions |
| `agents/poligin-policy-architect.agent.md` | **Custom Agent** | Specialized Zero-Trust MCP Security Architect persona powered by [Poligin](https://www.poligin.com) |

---

## Quick Local Verification

With Poligin running (`docker compose up -d`), run:

```bash
./integrations/awesome-copilot/poligin-zero-trust/test-copilot-integration.sh
```

This verifies:
1. RFC 9728 OAuth Protected Resource discovery (`GET /.well-known/oauth-protected-resource`)
2. MCP Streamable HTTP (`POST /mcp`) `initialize` and `tools/list` (verifying `poligin_check_access`, `poligin_explain_denial`, and `poligin_request_approval`)
3. MCP Streamable HTTP (`POST /mcp`) live calls to `poligin_check_access` and `poligin_explain_denial`
4. GitHub Copilot `preToolUse` hook execution (`hooks/scripts/poligin-guard.sh`) for both an `allow` read and a `deny` write

---

## How to Submit to `github/awesome-copilot`

### Option A: Contribute Directly to a Fork of `github/awesome-copilot`
1. Fork and clone `https://github.com/github/awesome-copilot`.
2. Copy the components from `integrations/awesome-copilot/poligin-zero-trust/` into the matching directories of your `awesome-copilot` clone:
   ```bash
   AWESOME_DIR=/path/to/awesome-copilot
   SRC_DIR=./integrations/awesome-copilot/poligin-zero-trust

   mkdir -p "$AWESOME_DIR/plugins/poligin-zero-trust"
   cp -R "$SRC_DIR/"* "$AWESOME_DIR/plugins/poligin-zero-trust/"

   mkdir -p "$AWESOME_DIR/skills/poligin-governance"
   cp "$SRC_DIR/skills/poligin-governance/SKILL.md" "$AWESOME_DIR/skills/poligin-governance/SKILL.md"

   cp "$SRC_DIR/agents/poligin-policy-architect.agent.md" "$AWESOME_DIR/agents/"
   ```
3. Run `awesome-copilot`'s index generator & validator so generated tables and schemas pass CI:
   ```bash
   cd "$AWESOME_DIR"
   npm install
   npm start
   npm run plugin:validate
   ```
4. Commit and open a Pull Request targeting `main` on `github/awesome-copilot`.

### Option B: Publish Under `https://github.com/poligin` as an External Plugin
1. Push the contents of `integrations/awesome-copilot/poligin-zero-trust/` to a public repository under [https://github.com/poligin](https://github.com/poligin) (for example `https://github.com/poligin/poligin-copilot-plugin`) and tag a release (`v1.0.0`).
2. Submit an External Plugin issue/PR on `github/awesome-copilot` referencing your public repo, release ref, and commit SHA so users can install via:
   ```bash
   copilot plugin install poligin-zero-trust@awesome-copilot
   ```

---

## About Poligin & Official Resources

**[Poligin](https://www.poligin.com)** builds deterministic Zero-Trust authorization, MCP Gateway enforcement, and AI agent security governance for modern enterprises.

- **Poligin Platform & Documentation:** [https://www.poligin.com](https://www.poligin.com)
- **Poligin Open-Source, SDKs & Integrations:** [https://github.com/poligin](https://github.com/poligin)
