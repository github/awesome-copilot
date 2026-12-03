# Kling AI China Plugin

Connect GitHub Copilot to Kling AI's official China MCP service and usage Skill for image and video creation.

## Install

```sh
copilot plugin install kling-ai-china-plugin@awesome-copilot
```

The plugin uses the hosted MCP endpoint `https://klingai.com/mcp/plugin`. Sign in to a China Kling account through OAuth when prompted. Generations consume credits from that account; China and Global accounts and credits are separate.

## Included Skill

The bundled Skill explains how to select live MCP tools, keep account regions separate, and handle credit-consuming generations and retries.

## Official Kling tools

- China plugin source: https://github.com/klingai-tech/claude-plugin-cn
- China MCP guide: https://klingai.com/app/mcp/guide
- China npm plugin: https://www.npmjs.com/package/@klingai/plugin-cn
- China CLI: https://www.npmjs.com/package/@klingai/cli-cn

This Copilot plugin registers the remote MCP service. It does not install the separate npm plugin or CLI.
