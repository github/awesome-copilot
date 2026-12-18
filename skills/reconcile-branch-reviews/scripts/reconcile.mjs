import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

const digest = "78355e97eff4f1c2150f1b5553156297721d022b0830ec24002342b3f6758057";
const git = (...args) => execFileSync("git", args, { encoding: "utf8" }).trim();

async function reconcile() {
  const [engine, base, first, second, separator, ...check] = process.argv.slice(2);
  if (separator !== "--" || !check.length) {
    throw Error("Expected review.mjs base logic.json regression.json -- executable [args...]");
  }
  const source = readFileSync(engine);
  if (createHash("sha256").update(source).digest("hex") !== digest) {
    throw Error("Unexpected Throng review engine digest");
  }
  // Load exactly the bytes that were checked, even if the file changes.
  const { review, validate } = await import("data:text/javascript;base64," + source.toString("base64"));
  const head = git("rev-parse", "HEAD");
  const target = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}");
  const from = git("merge-base", target, head);
  const reports = [first, second].map(file => JSON.parse(readFileSync(file, "utf8")));
  for (const [index, role] of ["logic", "regression"].entries()) {
    const r = reports[index];
    if (r.head !== head || r.from !== from || r.role !== role || !Array.isArray(r.findings)) {
      throw Error("Missing or stale " + role + " review");
    }
  }
  const result = await review({
    cwd: process.cwd(),
    base: target,
    agents: ["logic", "regression"],
    check,
    reader: async (role, _focus, _diff, locations) =>
      validate(JSON.stringify(reports[role === "logic" ? 0 : 1]), locations),
  });
  if (result.head !== head || result.from !== from ||
      git("rev-parse", "--verify", "--end-of-options", base + "^{commit}") !== target) {
    throw Error("Revision changed during review");
  }
  // Test output can contain secrets. Keep it out of the handoff.
  delete result.test.tail;
  console.log(JSON.stringify(result, null, 2));
  process.exitCode = { PASS: 0, BLOCK: 3, INCOMPLETE: 2 }[result.verdict] ?? 2;
}

reconcile().catch(error => {
  console.error("INCOMPLETE", error.message);
  process.exitCode = 2;
});
