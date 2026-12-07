// Where this extension is installed, worked out when it starts: a copy in a
// repository's .github/extensions folder, or a plugin folder installed by the
// Copilot host. Nothing here may import a third-party package: these paths are
// needed to explain what to do when those packages are missing.

import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

/** The extension's own folder (the one holding package.json), without a trailing separator. */
export const EXTENSION_DIR = dirname(fileURLToPath(new URL("../package.json", import.meta.url)));

/** The agent workflow that ships with the extension. */
export const AGENT_INSTRUCTIONS_PATH = join(EXTENSION_DIR, "AGENT-INSTRUCTIONS.md");

/** The command that installs the extension's pinned dependencies into `dir`. */
export function installCommand(dir = EXTENSION_DIR) {
    return `npm ci --prefix "${dir}"`;
}

/** What Copilot is told when the dependencies are missing or differ: the command, and to ask first. */
export function installHint(dir = EXTENSION_DIR) {
    return `Show the user this command and run it only if they agree: ${installCommand(dir)} `
        + "Then the window must be reloaded (Developer: Reload Window).";
}
