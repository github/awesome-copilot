import fs from "node:fs";
import path from "node:path";

export const MAX_EXTENSION_MANIFEST_BYTES = 256 * 1024;

const TOP_LEVEL_KEYS = new Set([
  "$schema",
  "schemaVersion",
  "version",
  "initialization",
  "tools",
  "canvases",
  "commands",
]);
const OPTIONAL_TOP_LEVEL_KEYS = new Set([
  "$schema",
  "schemaVersion",
  "version",
  "tools",
  "canvases",
  "commands",
]);

const CANVAS_KEYS = new Set(["id", "displayName", "description", "icon", "inputSchema", "actions"]);
const OPTIONAL_CANVAS_KEYS = new Set(["icon", "inputSchema", "actions"]);

const ACTION_KEYS = new Set(["name", "description", "inputSchema"]);
const OPTIONAL_ACTION_KEYS = new Set(["description", "inputSchema"]);

const COMMAND_KEYS = new Set(["name", "description"]);
const OPTIONAL_COMMAND_KEYS = new Set(["description"]);

const TOOL_BOOLEAN_KEYS = [
  "overridesBuiltInTool",
  "onlyOverridesBuiltInTool",
  "skipPermission",
  "hasHandler",
  "isTerminal",
  "idempotent",
];
const TOOL_KEYS = new Set([
  "name",
  "description",
  "title",
  "parameters",
  "defer",
  "exposure",
  "metadata",
  "namespace",
  ...TOOL_BOOLEAN_KEYS,
]);
const OPTIONAL_TOOL_KEYS = new Set([
  "title",
  "parameters",
  "defer",
  "exposure",
  "metadata",
  "namespace",
  ...TOOL_BOOLEAN_KEYS,
]);

const NAMESPACE_KEYS = new Set(["name", "description"]);
const OPTIONAL_NAMESPACE_KEYS = new Set(["description"]);

const TOOL_DEFER_VALUES = new Set(["auto", "never"]);
const TOOL_EXPOSURE_VALUES = new Set(["automatic", "explicit"]);

function isPlainObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isNonEmptyString(value) {
  return typeof value === "string" && value.trim().length > 0;
}

function isVersionOne(value) {
  return typeof value === "number" && Number.isInteger(value) && value === 1;
}

function isValidJsonSchema(value) {
  return isPlainObject(value) || typeof value === "boolean";
}

function checkAllowedKeysAndOptionalNulls(obj, allowedKeys, optionalKeys, prefix, errors) {
  for (const key of Object.keys(obj)) {
    if (!allowedKeys.has(key)) {
      errors.push(`${prefix ? `${prefix}: ` : ""}unknown property "${key}"`);
    } else if (optionalKeys.has(key) && obj[key] === null) {
      errors.push(`${prefix ? `${prefix}.` : ""}${key} must not be null (omit absent optional fields instead)`);
    }
  }
}

function validateCanvasAction(action, prefix, seenActionNames, errors) {
  if (!isPlainObject(action)) {
    errors.push(`${prefix} must be an object`);
    return;
  }

  checkAllowedKeysAndOptionalNulls(action, ACTION_KEYS, OPTIONAL_ACTION_KEYS, prefix, errors);

  if (!isNonEmptyString(action.name)) {
    errors.push(`${prefix}.name is required and must be a non-empty string`);
  } else {
    if (action.name.startsWith("canvas.")) {
      errors.push(`${prefix}.name "${action.name}" must not start with reserved prefix "canvas."`);
    }
    if (seenActionNames.has(action.name)) {
      errors.push(`${prefix}.name "${action.name}" is duplicated`);
    } else {
      seenActionNames.add(action.name);
    }
  }

  if (Object.hasOwn(action, "description") && action.description !== null && typeof action.description !== "string") {
    errors.push(`${prefix}.description must be a string`);
  }

  if (Object.hasOwn(action, "inputSchema") && action.inputSchema !== null && !isValidJsonSchema(action.inputSchema)) {
    errors.push(`${prefix}.inputSchema must be a JSON Schema object or boolean`);
  }
}

function validateCanvasContribution(canvas, index, seenCanvasIds, errors) {
  const prefix = `canvases[${index}]`;
  if (!isPlainObject(canvas)) {
    errors.push(`${prefix} must be an object`);
    return;
  }

  checkAllowedKeysAndOptionalNulls(canvas, CANVAS_KEYS, OPTIONAL_CANVAS_KEYS, prefix, errors);

  if (!isNonEmptyString(canvas.id)) {
    errors.push(`${prefix}.id is required and must be a non-empty string`);
  } else if (seenCanvasIds.has(canvas.id)) {
    errors.push(`${prefix}.id "${canvas.id}" is duplicated`);
  } else {
    seenCanvasIds.add(canvas.id);
  }

  if (!isNonEmptyString(canvas.displayName)) {
    errors.push(`${prefix}.displayName is required and must be a non-empty string`);
  }

  if (!isNonEmptyString(canvas.description)) {
    errors.push(`${prefix}.description is required and must be a non-empty string`);
  }

  if (Object.hasOwn(canvas, "icon") && canvas.icon !== null && !isNonEmptyString(canvas.icon)) {
    errors.push(`${prefix}.icon must be a non-empty string`);
  }

  if (Object.hasOwn(canvas, "inputSchema") && canvas.inputSchema !== null && !isValidJsonSchema(canvas.inputSchema)) {
    errors.push(`${prefix}.inputSchema must be a JSON Schema object or boolean`);
  }

  if (Object.hasOwn(canvas, "actions") && canvas.actions !== null) {
    if (!Array.isArray(canvas.actions)) {
      errors.push(`${prefix}.actions must be an array`);
    } else {
      const seenActionNames = new Set();
      canvas.actions.forEach((action, actionIndex) => {
        validateCanvasAction(action, `${prefix}.actions[${actionIndex}]`, seenActionNames, errors);
      });
    }
  }
}

function validateCommandDefinition(command, index, seenCommandNames, errors) {
  const prefix = `commands[${index}]`;
  if (!isPlainObject(command)) {
    errors.push(`${prefix} must be an object`);
    return;
  }

  checkAllowedKeysAndOptionalNulls(command, COMMAND_KEYS, OPTIONAL_COMMAND_KEYS, prefix, errors);

  if (!isNonEmptyString(command.name)) {
    errors.push(`${prefix}.name is required and must be a non-empty string`);
  } else if (seenCommandNames.has(command.name)) {
    errors.push(`${prefix}.name "${command.name}" is duplicated`);
  } else {
    seenCommandNames.add(command.name);
  }

  if (Object.hasOwn(command, "description") && command.description !== null && typeof command.description !== "string") {
    errors.push(`${prefix}.description must be a string`);
  }
}

function validateToolDefinition(tool, index, seenToolNames, errors) {
  const prefix = `tools[${index}]`;
  if (!isPlainObject(tool)) {
    errors.push(`${prefix} must be an object`);
    return;
  }

  checkAllowedKeysAndOptionalNulls(tool, TOOL_KEYS, OPTIONAL_TOOL_KEYS, prefix, errors);

  if (!isNonEmptyString(tool.name)) {
    errors.push(`${prefix}.name is required and must be a non-empty string`);
  } else if (seenToolNames.has(tool.name)) {
    errors.push(`${prefix}.name "${tool.name}" is duplicated`);
  } else {
    seenToolNames.add(tool.name);
  }

  if (!isNonEmptyString(tool.description)) {
    errors.push(`${prefix}.description is required and must be a non-empty string`);
  }

  if (Object.hasOwn(tool, "title") && tool.title !== null && typeof tool.title !== "string") {
    errors.push(`${prefix}.title must be a string`);
  }

  if (Object.hasOwn(tool, "parameters") && tool.parameters !== null && !isPlainObject(tool.parameters)) {
    errors.push(`${prefix}.parameters must be a JSON object`);
  }

  for (const key of TOOL_BOOLEAN_KEYS) {
    if (Object.hasOwn(tool, key) && tool[key] !== null && typeof tool[key] !== "boolean") {
      errors.push(`${prefix}.${key} must be a boolean`);
    }
  }

  if (Object.hasOwn(tool, "defer") && tool.defer !== null && !TOOL_DEFER_VALUES.has(tool.defer)) {
    errors.push(`${prefix}.defer must be "auto" or "never"`);
  }

  if (Object.hasOwn(tool, "exposure") && tool.exposure !== null && !TOOL_EXPOSURE_VALUES.has(tool.exposure)) {
    errors.push(`${prefix}.exposure must be "automatic" or "explicit"`);
  }

  if (Object.hasOwn(tool, "metadata") && tool.metadata !== null) {
    if (!isPlainObject(tool.metadata)) {
      errors.push(`${prefix}.metadata must be a JSON object`);
    } else if (Object.hasOwn(tool.metadata, "copilotLazyExtension")) {
      errors.push(`${prefix}.metadata.copilotLazyExtension is reserved runtime metadata`);
    }
  }

  if (Object.hasOwn(tool, "namespace") && tool.namespace !== null) {
    const nsPrefix = `${prefix}.namespace`;
    if (!isPlainObject(tool.namespace)) {
      errors.push(`${nsPrefix} must be an object`);
    } else {
      checkAllowedKeysAndOptionalNulls(tool.namespace, NAMESPACE_KEYS, OPTIONAL_NAMESPACE_KEYS, nsPrefix, errors);
      if (!isNonEmptyString(tool.namespace.name)) {
        errors.push(`${nsPrefix}.name is required and must be a non-empty string`);
      }
      if (Object.hasOwn(tool.namespace, "description") &&
          tool.namespace.description !== null &&
          typeof tool.namespace.description !== "string") {
        errors.push(`${nsPrefix}.description must be a string`);
      }
    }
  }
}

/**
 * Validate a parsed extension.json value against the ExtensionManifest contract.
 * Returns an array of error messages (empty when valid).
 */
export function validateExtensionManifest(manifest) {
  if (!isPlainObject(manifest)) {
    return ["must be a top-level JSON object"];
  }

  const errors = [];
  checkAllowedKeysAndOptionalNulls(manifest, TOP_LEVEL_KEYS, OPTIONAL_TOP_LEVEL_KEYS, "", errors);

  if (Object.hasOwn(manifest, "$schema") && manifest.$schema !== null && typeof manifest.$schema !== "string") {
    errors.push("$schema must be a string");
  }

  const hasSchemaVersion = Object.hasOwn(manifest, "schemaVersion");
  const hasVersion = Object.hasOwn(manifest, "version");
  if (!hasSchemaVersion && !hasVersion) {
    errors.push('must specify "schemaVersion": 1 (or deprecated "version": 1)');
  }
  if (hasSchemaVersion && manifest.schemaVersion !== null && !isVersionOne(manifest.schemaVersion)) {
    errors.push("schemaVersion must be integer 1");
  }
  if (hasVersion && manifest.version !== null && !isVersionOne(manifest.version)) {
    errors.push("version must be integer 1");
  }
  if (hasSchemaVersion && hasVersion &&
      manifest.schemaVersion !== null && manifest.version !== null &&
      manifest.schemaVersion !== manifest.version) {
    errors.push("schemaVersion and version must match when both are present");
  }

  if (!Object.hasOwn(manifest, "initialization") || manifest.initialization !== "module") {
    errors.push('initialization is required and must be "module"');
  }

  let contributionFieldsValidType = true;
  let totalContributions = 0;
  for (const field of ["tools", "canvases", "commands"]) {
    if (!Object.hasOwn(manifest, field)) continue;
    if (manifest[field] === null) {
      contributionFieldsValidType = false;
      continue;
    }
    if (!Array.isArray(manifest[field])) {
      errors.push(`${field} must be an array`);
      contributionFieldsValidType = false;
      continue;
    }
    totalContributions += manifest[field].length;
  }

  if (contributionFieldsValidType && totalContributions === 0) {
    errors.push('must declare at least one non-empty array among "tools", "canvases", or "commands"');
  }

  if (Array.isArray(manifest.canvases)) {
    const seenCanvasIds = new Set();
    manifest.canvases.forEach((canvas, index) => {
      validateCanvasContribution(canvas, index, seenCanvasIds, errors);
    });
  }

  if (Array.isArray(manifest.commands)) {
    const seenCommandNames = new Set();
    manifest.commands.forEach((command, index) => {
      validateCommandDefinition(command, index, seenCommandNames, errors);
    });
  }

  if (Array.isArray(manifest.tools)) {
    const seenToolNames = new Set();
    manifest.tools.forEach((tool, index) => {
      validateToolDefinition(tool, index, seenToolNames, errors);
    });
  }

  return errors;
}

/**
 * Validate an optional extension.json file inside `extensionDir`.
 * Missing files are accepted ({ exists: false, errors: [], value: null }) so
 * eager extensions remain valid.
 */
export function validateExtensionManifestFile(extensionDir) {
  const manifestPath = path.join(extensionDir, "extension.json");
  let stat;
  try {
    stat = fs.lstatSync(manifestPath);
  } catch (error) {
    if (error.code === "ENOENT") {
      return { exists: false, errors: [], value: null };
    }
    return {
      exists: true,
      errors: [`extension.json: cannot be read (${error.code ?? error.message})`],
      value: null,
    };
  }

  if (stat.isSymbolicLink()) {
    return {
      exists: true,
      errors: ["extension.json: must be a regular file (not a symbolic link)"],
      value: null,
    };
  }
  if (!stat.isFile()) {
    return {
      exists: true,
      errors: ["extension.json: must be a regular file"],
      value: null,
    };
  }

  let realDir;
  let realFile;
  try {
    realDir = fs.realpathSync(extensionDir);
    realFile = fs.realpathSync(manifestPath);
  } catch (error) {
    return {
      exists: true,
      errors: [`extension.json: cannot be resolved (${error.code ?? error.message})`],
      value: null,
    };
  }

  const relative = path.relative(realDir, realFile);
  if (relative === "" || relative.startsWith("..") || path.isAbsolute(relative)) {
    return {
      exists: true,
      errors: ["extension.json: resolves outside the extension directory"],
      value: null,
    };
  }

  if (stat.size > MAX_EXTENSION_MANIFEST_BYTES) {
    return {
      exists: true,
      errors: [`extension.json: exceeds maximum size of 256 KiB (${stat.size} bytes)`],
      value: null,
    };
  }

  let raw;
  let fd;
  try {
    fd = fs.openSync(manifestPath, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW ?? 0));
    const buffer = Buffer.alloc(MAX_EXTENSION_MANIFEST_BYTES + 1);
    let offset = 0;
    while (offset < buffer.length) {
      const bytesRead = fs.readSync(fd, buffer, offset, buffer.length - offset, offset);
      if (bytesRead === 0) break;
      offset += bytesRead;
    }
    if (offset > MAX_EXTENSION_MANIFEST_BYTES) {
      return {
        exists: true,
        errors: ["extension.json: exceeds maximum size of 256 KiB"],
        value: null,
      };
    }
    raw = buffer.subarray(0, offset).toString("utf8");
  } catch (error) {
    return {
      exists: true,
      errors: [`extension.json: cannot be read (${error.code ?? error.message})`],
      value: null,
    };
  } finally {
    if (fd !== undefined) fs.closeSync(fd);
  }

  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch (error) {
    return {
      exists: true,
      errors: [`extension.json: invalid JSON (${error.message})`],
      value: null,
    };
  }

  const errors = validateExtensionManifest(parsed).map((message) => `extension.json: ${message}`);
  return { exists: true, errors, value: parsed };
}
