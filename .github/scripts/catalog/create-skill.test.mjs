import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { load } from "js-yaml";
import {
  SKILL_DESCRIPTION_MAX_LENGTH,
  SKILL_NAME_MAX_LENGTH,
} from "../lib/constants.mjs";

const catalogDir = path.dirname(fileURLToPath(import.meta.url));

async function runSkillCreator(t, name, description) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "create-skill-"));
  const modulesLink = path.join(root, "node_modules");
  const scriptDir = path.join(root, ".github", "scripts", "catalog");
  const libDir = path.join(root, ".github", "scripts", "lib");
  fs.mkdirSync(scriptDir, { recursive: true });
  fs.mkdirSync(libDir, { recursive: true });
  fs.copyFileSync(path.join(catalogDir, "create-skill.mjs"), path.join(scriptDir, "create-skill.mjs"));
  fs.copyFileSync(path.join(catalogDir, "..", "lib", "constants.mjs"), path.join(libDir, "constants.mjs"));
  fs.symlinkSync(
    path.join(catalogDir, "..", "..", "..", "node_modules"),
    modulesLink,
    process.platform === "win32" ? "junction" : "dir"
  );

  const child = spawn(
    process.execPath,
    [
      path.join(scriptDir, "create-skill.mjs"),
      "--name",
      name,
      "--description",
      description,
    ],
    { cwd: root, stdio: ["pipe", "pipe", "pipe"] }
  );
  t.after(async () => {
    if (child.exitCode === null && child.signalCode === null) {
      const closed = new Promise((resolve) => child.once("close", resolve));
      child.kill();
      await closed;
    }
    // Unlink the junction before recursively removing only the fixture.
    fs.unlinkSync(modulesLink);
    fs.rmSync(root, { recursive: true, force: true });
  });

  let stdout = "";
  let stderr = "";
  let answeredTitle = false;
  let answeredAssets = false;
  child.stdout.on("data", (chunk) => {
    stdout += chunk;
    if (!answeredTitle && stdout.includes("Skill title (default:")) {
      answeredTitle = true;
      child.stdin.write("\n");
    }
    if (!answeredAssets && stdout.includes("Would you like to add bundled assets?")) {
      answeredAssets = true;
      child.stdin.end("n\n");
    }
  });
  child.stderr.on("data", (chunk) => {
    stderr += chunk;
  });
  const exitCode = await new Promise((resolve, reject) => {
    child.once("error", reject);
    child.once("close", resolve);
  });
  return { exitCode, stdout, stderr, skillFolder: path.join(root, "skills", name) };
}

async function createSkill(t, description) {
  const { exitCode, stdout, stderr, skillFolder } = await runSkillCreator(
    t, "yaml-roundtrip", description
  );
  assert.equal(exitCode, 0, `${stdout}\n${stderr}`);

  const content = fs.readFileSync(
    path.join(skillFolder, "SKILL.md"),
    "utf8"
  );
  const frontmatter = /^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/.exec(content);
  assert.ok(frontmatter, "generated skill must have YAML frontmatter");
  return load(frontmatter[1]);
}

test(
  "creates parseable frontmatter for descriptions containing a colon",
  { timeout: 10000 },
  async (t) => {
    const description = "Review API: protobuf and gRPC contracts";
    const metadata = await createSkill(t, description);

    assert.equal(metadata.name, "yaml-roundtrip");
    assert.equal(metadata.description, description);
  }
);

test(
  "preserves hashes, apostrophes, backslashes, and multiline descriptions",
  { timeout: 10000 },
  async (t) => {
    for (const description of [
      "Review developer's contracts # keep C:\\schemas\\protobuf intact",
      "Review developer's API contracts\nKeep # details and C:\\schemas\\protobuf intact",
    ]) {
      const metadata = await createSkill(t, description);

      assert.equal(metadata.description, description);
    }
  }
);

test("accepts a name and a description at the limit", { timeout: 10000 }, async (t) => {
  const name = "a".repeat(SKILL_NAME_MAX_LENGTH);
  const description = `${"a".repeat(SKILL_DESCRIPTION_MAX_LENGTH)}\n`;
  const { exitCode, stdout, stderr, skillFolder } = await runSkillCreator(
    t, name, description
  );

  assert.equal(exitCode, 0, `${stdout}\n${stderr}`);
  assert.equal(fs.existsSync(path.join(skillFolder, "SKILL.md")), true);
});

test("rejects a name over the limit before creating a folder", { timeout: 10000 }, async (t) => {
  const name = "a".repeat(SKILL_NAME_MAX_LENGTH + 1);
  const { exitCode, stdout, stderr, skillFolder } = await runSkillCreator(
    t, name, "Review API contracts"
  );

  assert.equal(exitCode, 1, `${stdout}\n${stderr}`);
  assert.match(stderr, /Skill name must not exceed/);
  assert.equal(fs.existsSync(skillFolder), false);
});

test("rejects a description over the limit before creating a folder", { timeout: 10000 }, async (t) => {
  const description = "a".repeat(SKILL_DESCRIPTION_MAX_LENGTH + 1);
  const { exitCode, stdout, stderr, skillFolder } = await runSkillCreator(
    t, "yaml-roundtrip", description
  );

  assert.equal(exitCode, 1, `${stdout}\n${stderr}`);
  assert.match(stderr, /Description must not exceed/);
  assert.equal(fs.existsSync(skillFolder), false);
});
