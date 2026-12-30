import assert from "node:assert/strict";
import test from "node:test";
import {
  AGENT_PLUGIN_HOOKS_SCHEMA_1_1_URL,
  AGENT_PLUGIN_MCP_SCHEMA_1_1_URL,
  AGENT_PLUGIN_MCP_SCHEMA_URL,
  AGENT_PLUGIN_SCHEMA_1_1_URL,
  AGENT_PLUGIN_SCHEMA_LATEST_URL,
  AGENT_PLUGIN_SCHEMA_1_0_URL,
  validateAgentPluginHooksConfig,
  validateAgentPluginManifest,
  validateAgentPluginMcpConfig,
} from "./agent-plugin-schema.mjs";

test("latest plugin schema alias points to Agent Plugins 1.1", () => {
  assert.equal(AGENT_PLUGIN_SCHEMA_LATEST_URL, AGENT_PLUGIN_SCHEMA_1_1_URL);
});

test("accepts portable metadata only in 1.1 manifests", () => {
  const manifest = {
    $schema: AGENT_PLUGIN_SCHEMA_1_1_URL,
    name: "example-plugin",
    displayName: "Example Plugin",
    privacyPolicyUrl: "https://example.com/privacy",
    termsOfServiceUrl: "https://example.com/terms",
  };
  assert.deepEqual(validateAgentPluginManifest(manifest), []);
  assert.notEqual(validateAgentPluginManifest({ ...manifest, $schema: AGENT_PLUGIN_SCHEMA_1_0_URL }).length, 0);
  assert.match(validateAgentPluginManifest({ ...manifest, extensions: [] })[0], /\/extensions must be object/);
  assert.match(validateAgentPluginManifest({ ...manifest, name: "example\n" })[0], /\/name/);
});

test("accepts namespaced extensions for all 1.1 MCP transports without loosening 1.0", () => {
  const extensions = { "com.example.client": { env_vars: ["EXAMPLE_TOKEN"] } };
  const config = {
    $schema: AGENT_PLUGIN_MCP_SCHEMA_1_1_URL,
    mcpServers: {
      local: { type: "stdio", command: "example", cwd: "${PLUGIN_DATA}", extensions },
      http: { type: "streamable-http", url: "https://example.com/mcp", extensions },
      sse: { type: "sse", url: "https://example.com/sse", extensions },
    },
  };
  assert.deepEqual(validateAgentPluginMcpConfig(config), []);
  assert.equal(validateAgentPluginMcpConfig({ ...config, $schema: AGENT_PLUGIN_MCP_SCHEMA_URL }).length, 3);
  config.mcpServers.http.extensions = { "com.example.client": [] };
  assert.deepEqual(validateAgentPluginMcpConfig(config), [
    "/mcpServers/http/extensions/com.example.client must be object",
  ]);
  config.mcpServers.http.extensions = extensions;
  config.mcpServers.local.cwd = "${PLUGIN_DATA}/../outside";
  assert.deepEqual(validateAgentPluginMcpConfig(config), [
    "/mcpServers/local/cwd must stay within the plugin root or plugin data directory",
  ]);
});

test("validates portable hook configuration without accepting native hook fields", () => {
  const config = {
    $schema: AGENT_PLUGIN_HOOKS_SCHEMA_1_1_URL,
    hooks: { PreToolUse: [{ command: "./check", args: ["--check"] }] },
  };
  assert.deepEqual(validateAgentPluginHooksConfig(config), []);
  assert.match(validateAgentPluginHooksConfig({ ...config, hooks: { PreToolUse: [] } })[0], /\/hooks\/PreToolUse/);
  assert.match(
    validateAgentPluginHooksConfig({ ...config, hooks: { preToolUse: [{ bash: "./check" }] } })[0],
    /\/hooks .*preToolUse/,
  );
});
