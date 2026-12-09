import fs from "fs";
import path from "path";

export const AGENT_PLUGIN_SCHEMA_1_1_URL =
  "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json";
const ICON_EXTENSIONS = [".png", ".jpg", ".jpeg", ".webp", ".gif"];

export function isAgentPluginV1_1(pluginJson) {
  return pluginJson?.$schema === AGENT_PLUGIN_SCHEMA_1_1_URL;
}

export function getPluginIconPath(pluginJson, pluginDir) {
  if (!isAgentPluginV1_1(pluginJson)) {
    return null;
  }

  const assetDir = path.join(pluginDir, "assets");
  if (!fs.existsSync(assetDir)) {
    return null;
  }

  const files = new Map(
    fs.readdirSync(assetDir, { withFileTypes: true })
      .filter((entry) => entry.isFile())
      .map((entry) => [entry.name.toLowerCase(), entry.name]),
  );
  const icon = ICON_EXTENSIONS
    .map((extension) => `icon${extension}`)
    .map((filename) => files.get(filename))
    .find(Boolean);
  return icon ? `assets/${icon}` : null;
}
