import assert from "node:assert/strict";
import { test } from "node:test";
import { materializePlugins, toServedPluginManifest } from "./materialize-plugins.mjs";
import { generateMarketplace } from "./generate-marketplace.mjs";

test("build scripts expose callable APIs without running on import", () => {
  assert.equal(typeof materializePlugins, "function");
  assert.equal(typeof generateMarketplace, "function");
});

test("materializes 1.1 manifest metadata and preserves non-repository extensions", () => {
  const manifest = toServedPluginManifest({
    $schema: "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json",
    name: "example-plugin",
    displayName: "Example Plugin",
    privacyPolicyUrl: "https://example.com/privacy",
    termsOfServiceUrl: "https://example.com/terms",
    icon: "not-a-spec-field",
    extensions: {
      "com.github.awesome-copilot": { skills: ["./skills/example/"] },
      "com.github.copilot": { enabled: true },
      "com.example.shared": { mode: "portable" },
    },
  });

  assert.deepEqual(manifest, {
    $schema: "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json",
    name: "example-plugin",
    displayName: "Example Plugin",
    privacyPolicyUrl: "https://example.com/privacy",
    termsOfServiceUrl: "https://example.com/terms",
    extensions: {
      "com.github.copilot": { enabled: true },
      "com.example.shared": { mode: "portable" },
    },
  });
});

test("preserves v1.0.0 output behavior and rejects unsupported manifest versions", () => {
  assert.deepEqual(toServedPluginManifest({
    $schema: "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
    name: "legacy-plugin",
    displayName: "Ignored for 1.0",
    privacyPolicyUrl: "https://example.com/privacy",
    extensions: {
      "com.github.awesome-copilot": { skills: ["./skills/example/"] },
      "com.github.copilot": { logo: "assets/preview.png" },
      "com.example.shared": { mode: "portable" },
    },
  }), {
    $schema: "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
    name: "legacy-plugin",
    extensions: { "com.github.copilot": { logo: "assets/preview.png" } },
  });
  assert.throws(
    () => toServedPluginManifest({ $schema: "https://agent-plugins.org/schemas/2.0.0/plugin.schema.json" }),
    /unsupported Agent Plugins schema/,
  );
});
