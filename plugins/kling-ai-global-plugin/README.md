# Kling AI Global Plugin

Connect GitHub Copilot to Kling AI's official Global MCP service and usage Skill for image and video creation.

## Install

```sh
copilot plugin install kling-ai-global-plugin@awesome-copilot
```

The plugin uses the hosted MCP endpoint `https://kling.ai/mcp/plugin`. Sign in to a Global Kling account through OAuth when prompted. Generations consume credits from that account; Global and China accounts and credits are separate.

## Included Skill

The bundled Skill explains how to select live MCP tools, keep account regions separate, and handle credit-consuming generations and retries.

## Official Kling tools

- Global plugin source: https://github.com/klingai-tech/claude-plugin
- Global MCP guide: https://kling.ai/app/mcp/guide
- Global npm plugin: https://www.npmjs.com/package/@klingai/plugin-global
- Global CLI: https://www.npmjs.com/package/@klingai/cli-global

This Copilot plugin registers the remote MCP service. It does not install the separate npm plugin or CLI.
