import assert from "node:assert/strict";
import fs from "fs";
import os from "os";
import path from "path";
import { spawnSync } from "child_process";
import { after, test } from "node:test";
import {
  formatQualityGateLog,
  inspectAgentPluginSpecCompliance,
  inspectInstalledPlugin,
  runCanvasStructureGate,
  runRefShaConsistencyGate,
  runVallyLintGate,
  runVersionMatchGate,
  toOverallStatus,
} from "./external-plugin-quality-gates.mjs";
import {
  aggregateResultStatus,
  runExternalPluginPrQualityGates,
} from "./external-plugin-pr-quality-gates.mjs";
import { applyQualityGateResult } from "./external-plugin-intake.mjs";
import { AGENT_PLUGIN_MCP_SCHEMA_URL } from "../lib/agent-plugin-schema.mjs";

const tempDirs = [];

after(() => {
  for (const dir of tempDirs) {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

function runGit(repoDir, ...args) {
  const result = spawnSync("git", args, { cwd: repoDir, encoding: "utf8" });
  if (result.status !== 0) {
    throw new Error(`git ${args.join(" ")} failed: ${result.stdout}\n${result.stderr}`);
  }
  return String(result.stdout ?? "").trim();
}

function createTempRepo() {
  const repoDir = fs.mkdtempSync(path.join(os.tmpdir(), "external-plugin-quality-"));
  tempDirs.push(repoDir);

  runGit(repoDir, "init", "-q");
  runGit(repoDir, "config", "user.name", "Copilot Test");
  runGit(repoDir, "config", "user.email", "copilot@example.com");
  return repoDir;
}

function commitAll(repoDir, message) {
  runGit(repoDir, "add", "-A");
  runGit(repoDir, "commit", "-m", message, "--quiet");
  return runGit(repoDir, "rev-parse", "HEAD");
}

function writePluginFile(root, file, content) {
  const entry = path.join(root, file);
  fs.mkdirSync(path.dirname(entry), { recursive: true });
  fs.writeFileSync(entry, typeof content === "string" ? content : JSON.stringify(content));
}

function createPluginFixture(fields = {}) {
  const pluginRoot = fs.mkdtempSync(path.join(os.tmpdir(), "external-plugin-lint-"));
  tempDirs.push(pluginRoot);
  writePluginFile(pluginRoot, "plugin.json", {
    $schema: "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
    name: "example-plugin",
    version: "1.0.0",
    description: "An example plugin for quality gate tests.",
    ...fields,
  });
  return pluginRoot;
}

function writeSkillFixture(pluginRoot, { name = "example-skill", body = "Follow these instructions.", directory = "skills" } = {}) {
  writePluginFile(pluginRoot, path.join(directory, "example-skill", "SKILL.md"), [
    "---",
    `name: ${name}`,
    "description: 'An example skill for quality gate tests.'",
    "---",
    body,
    "",
  ].join("\n"));
}

test("manifest compliance passes for an Agent Plugins v1.0.0 manifest", () => {
  const result = inspectAgentPluginSpecCompliance(createPluginFixture());
  assert.equal(result.status, "pass", result.output);
});

test("manifest compliance accepts Agent Plugins v1.1 metadata and root hooks.json", () => {
  const pluginRoot = createPluginFixture();
  fs.writeFileSync(path.join(pluginRoot, "plugin.json"), JSON.stringify({
    $schema: "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json",
    name: "example-plugin",
    displayName: "Example Plugin",
    version: "1.0.0",
    description: "An example plugin for quality gate tests.",
    privacyPolicyUrl: "mailto:policy@example.com",
    termsOfServiceUrl: "not constrained by the plugin schema",
  }));
  fs.writeFileSync(path.join(pluginRoot, "hooks.json"), JSON.stringify({
    $schema: "https://agent-plugins.org/schemas/1.1.0/hooks.schema.json",
    hooks: {
      SessionStart: [{ command: "node", args: ["./setup.mjs"] }],
    },
  }));

  const result = inspectAgentPluginSpecCompliance(pluginRoot);
  assert.equal(result.status, "pass", result.output);
  assert.match(result.output, /Agent Plugins v1\.1\.0 manifest checks passed/);
});

test("manifest compliance blocks an invalid Agent Plugins v1.1 hooks.json", () => {
  const pluginRoot = createPluginFixture();
  fs.writeFileSync(path.join(pluginRoot, "plugin.json"), JSON.stringify({
    $schema: "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json",
    name: "example-plugin",
    version: "1.0.0",
    description: "An example plugin for quality gate tests.",
  }));
  fs.writeFileSync(path.join(pluginRoot, "hooks.json"), JSON.stringify({
    $schema: "https://agent-plugins.org/schemas/1.1.0/hooks.schema.json",
    hooks: { SessionStart: [{ command: "" }] },
  }));

  const result = inspectAgentPluginSpecCompliance(pluginRoot);
  assert.equal(result.status, "fail", result.output);
  assert.match(result.output, /Agent Plugins v1\.1\.0 manifest errors/);
  assert.match(result.output, /hooks\.json.*must NOT have fewer than 1 characters/);
});

function writeLegacyManifests(pluginRoot, content) {
  for (const segments of [[".github", "plugin"], [".plugin"]]) {
    const dir = path.join(pluginRoot, ...segments);
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, "plugin.json"), content);
  }
}

for (const [name, content] of [
  ["legacy fields", JSON.stringify({ name: "legacy", version: "0.9.0", skills: "./legacy-skills" })],
  ["invalid JSON", "{"],
]) {
  test(`manifest compliance prefers the root over nested manifests with ${name}`, () => {
    const pluginRoot = createPluginFixture();
    writeLegacyManifests(pluginRoot, content);
    const result = inspectAgentPluginSpecCompliance(pluginRoot);
    assert.equal(result.status, "pass", result.output);
    assert.match(result.output, /passed for plugin\.json/);
  });
}

test("manifest compliance does not fall back from an invalid root to valid nested manifests", () => {
  const pluginRoot = createPluginFixture();
  writeLegacyManifests(pluginRoot, fs.readFileSync(path.join(pluginRoot, "plugin.json"), "utf8"));
  fs.writeFileSync(path.join(pluginRoot, "plugin.json"), "{");
  const result = inspectAgentPluginSpecCompliance(pluginRoot);
  assert.equal(result.status, "fail", result.output);
  assert.match(result.output, /not valid JSON/);
});

for (const [name, update, expectedOutput] of [
  ["missing manifest", (root) => fs.unlinkSync(path.join(root, "plugin.json")), /No plugin.json found/],
  ["legacy manifest location", (root) => {
    fs.mkdirSync(path.join(root, ".github", "plugin"), { recursive: true });
    fs.renameSync(path.join(root, "plugin.json"), path.join(root, ".github", "plugin", "plugin.json"));
  }, /expected "plugin.json" at plugin root/],
  ["invalid JSON", (root) => fs.writeFileSync(path.join(root, "plugin.json"), "{"), /not valid JSON/],
  ["invalid manifest type", (root) => fs.writeFileSync(path.join(root, "plugin.json"), "null"), /must be a JSON object/],
  ["noncompliant fields", (root) => fs.writeFileSync(path.join(root, "plugin.json"), JSON.stringify({
    name: "Invalid Name",
    skills: ["./skills"],
  })), /manifest errors/],
  ["legacy .mcp.json", (root) => fs.writeFileSync(path.join(root, ".mcp.json"), JSON.stringify({ mcpServers: {} })),
    /MCP configuration must live at mcp\.json in the plugin root, not \.mcp\.json/],
  ["invalid mcp.json", (root) => fs.writeFileSync(path.join(root, "mcp.json"), "{"), /failed to parse mcp\.json/],
]) {
  test(`manifest compliance blocks ${name} instead of warning`, () => {
    const pluginRoot = createPluginFixture();
    update(pluginRoot);
    const result = inspectAgentPluginSpecCompliance(pluginRoot);
    assert.equal(result.status, "fail", result.output);
    assert.match(result.output, expectedOutput);
  });
}

test("manifest compliance passes with a .mcp.json beside a valid mcp.json", () => {
  const pluginRoot = createPluginFixture();
  fs.writeFileSync(path.join(pluginRoot, "mcp.json"), JSON.stringify({
    $schema: "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
    mcpServers: { demo: { type: "stdio", command: "docker" } },
  }));
  fs.writeFileSync(path.join(pluginRoot, ".mcp.json"), JSON.stringify({ mcpServers: { demo: { command: "docker" } } }));
  const result = inspectAgentPluginSpecCompliance(pluginRoot);
  assert.equal(result.status, "pass", result.output);
});

test("manifest compliance reports mcp.json errors, not .mcp.json, when both exist", () => {
  const pluginRoot = createPluginFixture();
  fs.writeFileSync(path.join(pluginRoot, "mcp.json"), "{");
  fs.writeFileSync(path.join(pluginRoot, ".mcp.json"), JSON.stringify({ mcpServers: {} }));
  const result = inspectAgentPluginSpecCompliance(pluginRoot);
  assert.equal(result.status, "fail", result.output);
  assert.match(result.output, /failed to parse mcp\.json/);
  assert.doesNotMatch(result.output, /not \.mcp\.json/);
});

const passingQualityResult = {
  spec_compliance_status: "pass",
  vally_lint_status: "pass",
  smoke_status: "pass",
  version_match_status: "pass",
  ref_sha_consistency_status: "not_run",
  canvas_structure_status: "not_run",
};

test("overall quality passes when all applicable gates pass", () => {
  assert.equal(toOverallStatus(passingQualityResult), "pass");
});

for (const gate of Object.keys(passingQualityResult)) {
  for (const status of ["fail", "warning", "infra_error"]) {
    test(`overall quality blocks ${gate}=${status}`, () => {
      assert.equal(
        toOverallStatus({ ...passingQualityResult, [gate]: status }),
        status === "infra_error" ? "infra_error" : "fail",
      );
    });
  }
}

test("overall quality does not pass when every gate was skipped", () => {
  assert.equal(toOverallStatus(Object.fromEntries(
    Object.keys(passingQualityResult).map((gate) => [gate, "not_run"]),
  )), "not_run");
});

test("a valid manifest and flat Codex skills do not expose a Copilot component (#6903)", async () => {
  const root = createPluginFixture({ extensions: { "com.openai": { interface: { displayName: "Example" } } } });
  writePluginFile(root, ".codex-plugin/plugin.json", { skills: "./" });
  writeSkillFixture(root, { directory: "." });

  assert.equal(inspectAgentPluginSpecCompliance(root).status, "pass");
  const smoke = inspectInstalledPlugin(root);
  const lint = await runVallyLintGate(root);
  assert.equal(smoke.status, "fail");
  assert.match(smoke.output, /No loadable Copilot components/);
  assert.match(smoke.output, /skills\/<name>\/SKILL\.md/);
  assert.equal(lint.status, "not_run");
  const quality = {
    ...passingQualityResult,
    smoke_status: smoke.status,
    smoke_output: smoke.output,
    vally_lint_status: lint.status,
  };
  quality.overall_status = toOverallStatus(quality);
  assert.equal(quality.overall_status, "fail");
  const result = aggregateResultStatus([{ quality }]);
  assert.deepEqual(result, { overallStatus: "fail", failureClass: "submitter_fixes" });
  const intake = applyQualityGateResult({
    valid: true,
    plugin: { name: "example-plugin", source: { repo: "example/plugin", ref: "v1.0.0" } },
    warnings: [],
  }, { ...quality, failure_class: result.failureClass });
  assert.equal(intake.intakeState, "requires-submitter-fixes");
  assert.ok(intake.commentBody.includes(smoke.output));
});

test("a bundled skill passes inspection and lint without linting unrelated or deeply nested skills", async () => {
  const pluginRoot = createPluginFixture();
  writeSkillFixture(pluginRoot);
  for (const directory of ["unrelated", ".github/skills/example", "skills/group/nested"]) {
    writePluginFile(pluginRoot, path.join(directory, "SKILL.md"), "Invalid skill without frontmatter.");
  }
  assert.equal(inspectInstalledPlugin(pluginRoot).status, "pass");
  const result = await runVallyLintGate(pluginRoot);
  assert.equal(result.status, "pass", result.output);
});

for (const [component, file, content] of [
  ["MCP server", "mcp.json", { $schema: AGENT_PLUGIN_MCP_SCHEMA_URL, mcpServers: { demo: { type: "stdio", command: "demo" } } }],
  ["agent", "com.github.copilot/agents/demo.agent.md", "---\ndescription: Review a change\n---\nReview the change."],
  ["command", "com.github.copilot/commands/demo.md", "Explain the change."],
  ["rule", "com.github.copilot/rules/demo.md", "Prefer named exports."],
  ["hook", "com.github.copilot/hooks/hooks.json", { version: 1, hooks: { sessionStart: [{ type: "command", bash: "echo demo" }] } }],
  ["LSP server", "com.github.copilot/lsp.json", { lspServers: { demo: { command: "demo", fileExtensions: { ".demo": "demo" } } } }],
  ["extension", "com.github.copilot/extensions/demo/extension.mjs", "export default function activate() {}"],
]) {
  test(`non-skill plugin passes inspection and skips lint: ${component}`, async () => {
    const root = createPluginFixture();
    writePluginFile(root, file, content);
    const smoke = inspectInstalledPlugin(root);
    assert.equal(smoke.status, "pass", smoke.output);
    assert.ok(smoke.output.includes(component));
    const lint = await runVallyLintGate(root);
    assert.equal(lint.status, "not_run");
    assert.match(lint.output, /skipped/);
    assert.equal(toOverallStatus({ ...passingQualityResult, vally_lint_status: lint.status }), "pass");
  });
}

test("empty component directories, metadata and invalid configurations are not entry points", () => {
  const root = createPluginFixture();
  for (const [file, content] of [
    ["SKILL.md", "Top-level skill"],
    ["skills/group/nested/SKILL.md", "Nested skill"],
    ["skills/example/SKILL.md/placeholder", "Wrong file type"],
    ["agents/legacy.agent.md", "---\ndescription: Legacy agent\n---\nLegacy prompt"],
    ["mcp.json", { $schema: AGENT_PLUGIN_MCP_SCHEMA_URL, mcpServers: {} }],
    ["com.github.copilot/agents/README.md", "Not an agent"],
    ["com.github.copilot/hooks/hooks.json", { version: 1, hooks: { sessionStart: [] } }],
    ["com.github.copilot/lsp.json", { lspServers: { demo: {} } }],
    ["com.github.copilot/extensions/demo/extension.json", {}],
    ["com.github.copilot/extensions/extension.mjs", "export default {}"],
  ]) {
    writePluginFile(root, file, content);
  }
  assert.equal(inspectInstalledPlugin(root).status, "fail");
  writePluginFile(root, "com.github.copilot/hooks/hooks.json", "{");
  assert.match(inspectInstalledPlugin(root).output, /hooks\.json is not valid JSON/);
});

test("a subdirectory plugin cannot use its parent's skills through a directory link", async () => {
  const parent = createPluginFixture();
  writeSkillFixture(parent);
  const root = path.join(parent, "subplugin");
  fs.mkdirSync(root);
  fs.copyFileSync(path.join(parent, "plugin.json"), path.join(root, "plugin.json"));
  fs.symlinkSync(path.join(parent, "skills"), path.join(root, "skills"), "junction");
  assert.equal(inspectInstalledPlugin(root).status, "fail");
  assert.equal((await runVallyLintGate(root)).status, "not_run");
});

test("vally lint blocks Agent Skills spec violations", async () => {
  const pluginRoot = createPluginFixture();
  writeSkillFixture(pluginRoot, { name: "Invalid-Name" });
  const result = await runVallyLintGate(pluginRoot);
  assert.equal(result.status, "fail", result.output);
  assert.match(result.logOutput, /spec-compliance/);
});

test("an empty skill is still linted but cannot satisfy the install check", async () => {
  const root = createPluginFixture();
  writePluginFile(root, "skills/example/SKILL.md", "");
  assert.equal(inspectInstalledPlugin(root).status, "fail");
  assert.equal((await runVallyLintGate(root)).status, "fail");
});

test("vally lint uses root skills rather than legacy manifest skill targets", async () => {
  const pluginRoot = createPluginFixture();
  writeSkillFixture(pluginRoot, { name: "Invalid-Name" });
  const legacySkillsRoot = path.join(pluginRoot, "legacy-skills");
  fs.mkdirSync(legacySkillsRoot);
  fs.writeFileSync(path.join(legacySkillsRoot, "SKILL.md"), [
    "---",
    "name: legacy-skills",
    "description: A valid legacy skill for quality gate tests.",
    "---",
    "Follow these instructions.",
  ].join("\n"));
  writeLegacyManifests(pluginRoot, JSON.stringify({ skills: "./legacy-skills" }));
  const result = await runVallyLintGate(pluginRoot);
  assert.equal(result.status, "fail", result.output);
  assert.match(result.logOutput, /spec-compliance/);
});

test("vally lint blocks broken skill file references", async () => {
  const pluginRoot = createPluginFixture();
  writeSkillFixture(pluginRoot, { body: "Read [the reference](references/missing.md)." });
  const result = await runVallyLintGate(pluginRoot);
  assert.equal(result.status, "fail", result.output);
  assert.match(result.logOutput, /missing/);
});

test("a metadata-only install fails even though the manifest is valid", () => {
  const root = createPluginFixture();
  assert.equal(inspectAgentPluginSpecCompliance(root).status, "pass");
  assert.equal(inspectInstalledPlugin(root).status, "fail");
});

test("formatQualityGateLog preserves full vally output for artifacts", () => {
  const fullVallyOutput = `lint failure\n${"x".repeat(13000)}`;
  const log = formatQualityGateLog(
    { name: "example-plugin" },
    {
      summary: "- vally lint: fail",
      spec_compliance_output: "spec output",
      vally_lint_output: "truncated output",
      smoke_output: "smoke output",
      version_match_output: "version output",
      ref_sha_consistency_output: "ref output",
      canvas_structure_output: "canvas output",
    },
    { vallyLintOutput: fullVallyOutput },
  );

  assert.match(log, /External plugin quality gate log: example-plugin/);
  assert.match(log, /lint failure/);
  assert.equal(log.includes("x".repeat(13000)), true);
  assert.equal(log.includes("truncated output"), false);
});

test("runExternalPluginPrQualityGates writes logs for validation failures", async () => {
  const logsDirectory = fs.mkdtempSync(path.join(os.tmpdir(), "external-plugin-pr-logs-"));
  tempDirs.push(logsDirectory);

  const result = await runExternalPluginPrQualityGates(
    [{ name: "Invalid Plugin", source: {} }],
    { logsDirectory },
  );

  assert.equal(result.overall_status, "fail");
  const logFiles = fs.readdirSync(logsDirectory);
  assert.deepEqual(logFiles, ["01-invalid-plugin.log"]);
  assert.match(
    fs.readFileSync(path.join(logsDirectory, logFiles[0]), "utf8"),
    /External plugin entry validation/,
  );
});

test("runCanvasStructureGate passes when a named extension exists", () => {
  const repoDir = createTempRepo();
  fs.mkdirSync(path.join(repoDir, "com.github.copilot", "extensions", "canvas-plugin"), { recursive: true });
  fs.writeFileSync(
    path.join(repoDir, "com.github.copilot", "extensions", "canvas-plugin", "extension.mjs"),
    "export default {};\n",
  );
  const sha = commitAll(repoDir, "Add canvas extension container");

  const plugin = {
    name: "canvas-plugin",
    keywords: ["canvas"],
    source: {
      source: "github",
      repo: "owner/repo",
      sha,
    },
  };

  const result = runCanvasStructureGate(repoDir, plugin, sha);
  assert.equal(result.status, "pass");
  assert.match(result.output, /found "com\.github\.copilot\/extensions"/);
});

test("runCanvasStructureGate fails when extension entrypoint is only at repo root", () => {
  const repoDir = createTempRepo();
  fs.writeFileSync(path.join(repoDir, "extension.mjs"), "export default {};\n");
  const sha = commitAll(repoDir, "Add root extension entrypoint");

  const plugin = {
    name: "canvas-plugin",
    keywords: ["canvas"],
    source: {
      source: "github",
      repo: "owner/repo",
      sha,
    },
  };

  const result = runCanvasStructureGate(repoDir, plugin, sha);
  assert.equal(result.status, "fail");
  assert.match(result.output, /missing required canvas extension directory "com\.github\.copilot\/extensions"/);
});

test("runCanvasStructureGate fails when the named extension entrypoint path is a directory", () => {
  const repoDir = createTempRepo();
  fs.mkdirSync(path.join(repoDir, "com.github.copilot", "extensions", "canvas-plugin", "extension.mjs"), { recursive: true });
  fs.writeFileSync(
    path.join(repoDir, "com.github.copilot", "extensions", "canvas-plugin", "extension.mjs", "placeholder.txt"),
    "not-a-module\n",
  );
  const sha = commitAll(repoDir, "Add invalid extension entrypoint directory");

  const plugin = {
    name: "canvas-plugin",
    keywords: ["canvas"],
    source: {
      source: "github",
      repo: "owner/repo",
      sha,
    },
  };

  const result = runCanvasStructureGate(repoDir, plugin, sha);
  assert.equal(result.status, "fail");
  assert.match(result.output, /"com\.github\.copilot\/extensions\/<extension>\/extension\.mjs" must be a file/);
});

test("runCanvasStructureGate fails when the Copilot namespace is missing", () => {
  const repoDir = createTempRepo();
  fs.mkdirSync(path.join(repoDir, "extensions", "modernize-dashboard"), { recursive: true });
  fs.writeFileSync(path.join(repoDir, "extensions", "modernize-dashboard", "extension.mjs"), "export default {};\n");
  const sha = commitAll(repoDir, "Add extension outside Copilot namespace");

  const plugin = {
    name: "canvas-plugin",
    keywords: ["canvas"],
    source: {
      source: "github",
      repo: "owner/repo",
      sha,
    },
  };

  const result = runCanvasStructureGate(repoDir, plugin, sha);
  assert.equal(result.status, "fail");
  assert.match(result.output, /missing required canvas extension directory "com\.github\.copilot\/extensions"/);
});

test("runCanvasStructureGate fails when no extension.mjs exists in a named directory", () => {
  const repoDir = createTempRepo();
  fs.mkdirSync(path.join(repoDir, "com.github.copilot", "extensions", "modernize-dashboard"), { recursive: true });
  fs.writeFileSync(
    path.join(repoDir, "com.github.copilot", "extensions", "modernize-dashboard", "index.mjs"),
    "export default {};\n",
  );
  const sha = commitAll(repoDir, "Add extensions directory without entry point");

  const plugin = {
    name: "canvas-plugin",
    keywords: ["canvas"],
    source: {
      source: "github",
      repo: "owner/repo",
      sha,
    },
  };

  const result = runCanvasStructureGate(repoDir, plugin, sha);
  assert.equal(result.status, "fail");
  assert.match(result.output, /missing required canvas extension entry point/);
});

test("runCanvasStructureGate finds a nested extension listed past the legacy output cap", () => {
  const repoDir = createTempRepo();
  // Many sibling directories push the real extension past the ~12 KB stdout cap that the
  // previous truncating implementation applied, which would silently drop it from the listing.
  // Long names inflate each git ls-tree record so fewer directories are needed to exceed the cap.
  for (let index = 0; index < 160; index += 1) {
    const filler = path.join(
      repoDir,
      "com.github.copilot",
      "extensions",
      `filler-directory-that-pads-the-tree-listing-${String(index).padStart(4, "0")}`,
    );
    fs.mkdirSync(filler, { recursive: true });
    fs.writeFileSync(path.join(filler, "readme.txt"), "filler\n");
  }
  fs.mkdirSync(path.join(repoDir, "com.github.copilot", "extensions", "zzz-real-extension"), { recursive: true });
  fs.writeFileSync(
    path.join(repoDir, "com.github.copilot", "extensions", "zzz-real-extension", "extension.mjs"),
    "export default {};\n",
  );
  const sha = commitAll(repoDir, "Add nested extension after many siblings");

  const plugin = {
    name: "canvas-plugin",
    keywords: ["canvas"],
    source: {
      source: "github",
      repo: "owner/repo",
      sha,
    },
  };

  const result = runCanvasStructureGate(repoDir, plugin, sha);
  assert.equal(result.status, "pass");
  assert.match(result.output, /entry point "com\.github\.copilot\/extensions\/zzz-real-extension\/extension\.mjs"/);
});

// Regression tests for issue #2397: a tag-name locator (e.g. "v1.0.0") must be
// readable by the version-match and canvas-structure gates. `git fetch origin <tag>`
// only updates FETCH_HEAD and never creates a local `refs/tags/<tag>`, so reading via
// `git show <tag>:...` used to die with "fatal: invalid object name" and roll up to a
// bogus infra_error/fail even though the referenced content was valid.

function initRemoteRepo() {
  const repoDir = fs.mkdtempSync(path.join(os.tmpdir(), "external-plugin-quality-remote-"));
  tempDirs.push(repoDir);
  runGit(repoDir, "init", "-q");
  runGit(repoDir, "config", "user.name", "Copilot Test");
  runGit(repoDir, "config", "user.email", "copilot@example.com");
  // Mirror github.com: allow the submission repo to shallow-fetch an arbitrary SHA.
  runGit(repoDir, "config", "uploadpack.allowAnySHA1InWant", "true");
  return repoDir;
}

function writeValidPluginContent(repoDir) {
  fs.mkdirSync(path.join(repoDir, ".github", "plugin"), { recursive: true });
  fs.writeFileSync(
    path.join(repoDir, ".github", "plugin", "plugin.json"),
    `${JSON.stringify({ name: "tag-plugin", version: "1.0.0" }, null, 2)}\n`,
  );
  fs.mkdirSync(path.join(repoDir, "com.github.copilot", "extensions", "tag-plugin"), { recursive: true });
  fs.writeFileSync(
    path.join(repoDir, "com.github.copilot", "extensions", "tag-plugin", "extension.mjs"),
    "export default {};\n",
  );
}

// Mirrors cloneSubmissionRepository in external-plugin-quality-gates.mjs: fetch only the
// primary locator and detach HEAD onto it. The tag ref is deliberately never created
// locally, reproducing the CI environment where `git show <tag>:...` fails.
function cloneSubmissionRepo(remoteDir, primaryFetchSpec) {
  const repoDir = fs.mkdtempSync(path.join(os.tmpdir(), "external-plugin-quality-sub-"));
  tempDirs.push(repoDir);
  runGit(repoDir, "init", "-q");
  runGit(repoDir, "remote", "add", "origin", remoteDir);
  runGit(repoDir, "fetch", "--depth=1", "origin", primaryFetchSpec);
  runGit(repoDir, "checkout", "--detach", "FETCH_HEAD");
  return repoDir;
}

for (const [version, expectedStatus] of [["1.0.0", "pass"], ["2.0.0", "fail"]]) {
  test(`runVersionMatchGate uses the root version when nested manifests coexist (${expectedStatus})`, () => {
    const repoDir = createTempRepo();
    const pluginPath = path.join(".github", "plugins", "example-plugin");
    const pluginRoot = path.join(repoDir, pluginPath);
    fs.mkdirSync(pluginRoot, { recursive: true });
    fs.writeFileSync(path.join(pluginRoot, "plugin.json"), JSON.stringify({ version }));
    writeLegacyManifests(pluginRoot, JSON.stringify({ version: "1.0.0" }));
    const sha = commitAll(repoDir, "Add modern and legacy manifests");
    const result = runVersionMatchGate(repoDir, {
      version: "1.0.0",
      source: { sha, path: pluginPath.split(path.sep).join("/") },
    }, sha);
    assert.equal(result.status, expectedStatus, result.output);
    assert.match(result.output, /\.github\/plugins\/example-plugin\/plugin\.json/);
  });
}

test("runVersionMatchGate passes for a tag ref alongside a sha", () => {
  const remoteDir = initRemoteRepo();
  writeValidPluginContent(remoteDir);
  const sha = commitAll(remoteDir, "Add plugin manifest");
  runGit(remoteDir, "tag", "-a", "v1.0.0", "-m", "release 1.0.0");

  const repoDir = cloneSubmissionRepo(remoteDir, sha);
  const plugin = {
    name: "tag-plugin",
    version: "1.0.0",
    source: { source: "github", repo: "owner/repo", ref: "v1.0.0", sha },
  };

  const result = runVersionMatchGate(repoDir, plugin, sha);
  assert.equal(result.status, "pass", result.output);
  // Both the tag ref and the sha must be verified.
  assert.match(result.output, /- v1\.0\.0: matched version "1\.0\.0"/);
  assert.match(result.output, new RegExp(`- ${sha}: matched version "1\\.0\\.0"`));
});

test("runCanvasStructureGate passes for a tag ref alongside a sha", () => {
  const remoteDir = initRemoteRepo();
  writeValidPluginContent(remoteDir);
  const sha = commitAll(remoteDir, "Add canvas extension container");
  runGit(remoteDir, "tag", "-a", "v1.0.0", "-m", "release 1.0.0");

  const repoDir = cloneSubmissionRepo(remoteDir, sha);
  const plugin = {
    name: "tag-plugin",
    keywords: ["canvas"],
    source: { source: "github", repo: "owner/repo", ref: "v1.0.0", sha },
  };

  const result = runCanvasStructureGate(repoDir, plugin, sha);
  assert.equal(result.status, "pass", result.output);
  assert.match(result.output, /- v1\.0\.0: found "com\.github\.copilot\/extensions"/);
  assert.match(result.output, new RegExp(`- ${sha}: found "com\\.github\\.copilot/extensions"`));
});

test("runVersionMatchGate passes when the primary locator is a tag ref", () => {
  const remoteDir = initRemoteRepo();
  writeValidPluginContent(remoteDir);
  commitAll(remoteDir, "Add plugin manifest");
  runGit(remoteDir, "tag", "-a", "v1.0.0", "-m", "release 1.0.0");

  const repoDir = cloneSubmissionRepo(remoteDir, "v1.0.0");
  const plugin = {
    name: "tag-plugin",
    version: "1.0.0",
    source: { source: "github", repo: "owner/repo", ref: "v1.0.0" },
  };

  const result = runVersionMatchGate(repoDir, plugin, "v1.0.0");
  assert.equal(result.status, "pass", result.output);
  assert.match(result.output, /- v1\.0\.0: matched version "1\.0\.0"/);
});

test("runCanvasStructureGate passes when the primary locator is a tag ref", () => {
  const remoteDir = initRemoteRepo();
  writeValidPluginContent(remoteDir);
  commitAll(remoteDir, "Add canvas extension container");
  runGit(remoteDir, "tag", "-a", "v1.0.0", "-m", "release 1.0.0");

  const repoDir = cloneSubmissionRepo(remoteDir, "v1.0.0");
  const plugin = {
    name: "tag-plugin",
    keywords: ["canvas"],
    source: { source: "github", repo: "owner/repo", ref: "v1.0.0" },
  };

  const result = runCanvasStructureGate(repoDir, plugin, "v1.0.0");
  assert.equal(result.status, "pass", result.output);
  assert.match(result.output, /- v1\.0\.0: found "com\.github\.copilot\/extensions"/);
});

test("runRefShaConsistencyGate fails when ref and sha point to different commits", () => {
  const remoteDir = initRemoteRepo();
  writeValidPluginContent(remoteDir);
  const firstSha = commitAll(remoteDir, "Add plugin manifest v1");
  runGit(remoteDir, "tag", "-a", "v1.0.0", "-m", "release 1.0.0");
  fs.writeFileSync(path.join(remoteDir, "README.md"), "v2\n");
  const secondSha = commitAll(remoteDir, "Add plugin manifest v2");

  const repoDir = cloneSubmissionRepo(remoteDir, secondSha);
  const plugin = {
    name: "tag-plugin",
    source: { source: "github", repo: "owner/repo", ref: "v1.0.0", sha: secondSha },
  };

  const result = runRefShaConsistencyGate(repoDir, plugin, secondSha);
  assert.equal(result.status, "fail", result.output);
  assert.match(result.output, new RegExp(`resolves to "${firstSha}"`));
});

test("runRefShaConsistencyGate passes when ref and sha point to the same commit", () => {
  const remoteDir = initRemoteRepo();
  writeValidPluginContent(remoteDir);
  const sha = commitAll(remoteDir, "Add plugin manifest");
  runGit(remoteDir, "tag", "-a", "v1.0.0", "-m", "release 1.0.0");

  const repoDir = cloneSubmissionRepo(remoteDir, sha);
  const plugin = {
    name: "tag-plugin",
    source: { source: "github", repo: "owner/repo", ref: "v1.0.0", sha },
  };

  const result = runRefShaConsistencyGate(repoDir, plugin, sha);
  assert.equal(result.status, "pass", result.output);
});

test("aggregateResultStatus requires every changed plugin to pass", () => {
  const entry = (status) => ({ quality: { overall_status: status } });

  assert.deepEqual(aggregateResultStatus([]), { overallStatus: "not_run", failureClass: "none" });
  assert.deepEqual(aggregateResultStatus([entry("pass"), entry("pass")]), {
    overallStatus: "pass",
    failureClass: "none",
  });
  assert.deepEqual(aggregateResultStatus([entry("pass"), entry("fail")]), {
    overallStatus: "fail",
    failureClass: "submitter_fixes",
  });
  assert.deepEqual(aggregateResultStatus([entry("pass"), entry("infra_error")]), {
    overallStatus: "infra_error",
    failureClass: "infra",
  });
  assert.deepEqual(aggregateResultStatus([entry("fail"), entry("infra_error")]), {
    overallStatus: "fail",
    failureClass: "submitter_fixes",
  });
  for (const status of ["warning", "not_run", undefined]) {
    assert.deepEqual(aggregateResultStatus([entry("pass"), entry(status)]), {
      overallStatus: "fail",
      failureClass: "submitter_fixes",
    });
  }
});