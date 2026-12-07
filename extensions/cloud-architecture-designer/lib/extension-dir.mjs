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

// Characters that mean the same inside double quotes in PowerShell, cmd and POSIX shells.
// Anything else ($, `, %, !, ", ...) could be read as code, so no command is built for it.
const PLAIN_PATH = /^[\p{L}\p{N} ._\-\\/:()]+$/u;

/**
 * The command that installs the extension's pinned dependencies into `dir`, or null
 * when the path has a character some shell could read as code: then the user is told
 * to run `npm ci` in a terminal opened in that folder instead.
 */
export function installCommand(dir = EXTENSION_DIR) {
    return PLAIN_PATH.test(dir) ? `npm ci --prefix "${dir}"` : null;
}

/** What Copilot is told when the dependencies are missing or differ: what to run, and to ask first. */
export function installHint(dir = EXTENSION_DIR) {
    const command = installCommand(dir);
    const how = command
        ? `Show the user this command and run it only if they agree: ${command}`
        : "The extension's folder path has characters a shell could read as code, so do not build a command with it. "
            + `Ask the user to open a terminal in this folder and run npm ci there themselves: ${dir}`;
    return `${how} Then the window must be reloaded (Developer: Reload Window).`;
}
