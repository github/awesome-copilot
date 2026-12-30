#!/usr/bin/env node

import fs from "fs";
import path from "path";
import { lookup } from "node:dns/promises";
import http from "node:http";
import https from "node:https";
import { fileURLToPath } from "url";
import { isIP } from "node:net";
import { ROOT_FOLDER } from "../lib/constants.mjs";
import {
  AGENT_PLUGIN_SCHEMA_1_1_URL,
  validateAgentPluginManifest,
} from "../lib/agent-plugin-schema.mjs";
import { isRecognizedOsiSpdxExpression } from "../lib/license.mjs";
import { inlineCode } from "../lib/markdown.mjs";
import { readExternalPlugins, validateExternalPlugin } from "./external-plugin-validation.mjs";
import { evaluateRefShaConsistency, normalizeCommitSha } from "./lib/external-plugin-source-ref-sha.mjs";

export const ISSUE_FORM_MARKER = "<!-- external-plugin-submission -->";
export const EXTERNAL_PLUGIN_INTAKE_COMMENT_MARKER = "<!-- external-plugin-intake -->";
export const RERUN_INTAKE_COMMAND = "/rerun-intake";
export const MARK_READY_FOR_REVIEW_COMMAND = "/mark-ready-for-review";
export const REQUEST_FIXES_COMMAND = "/request-fixes";
export const REQUEST_FIXES_COMMENT_MARKER = "<!-- external-plugin-request-fixes -->";
const RERUN_INTAKE_COMMAND_PATTERN = new RegExp(
  `^\\s*${RERUN_INTAKE_COMMAND.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`,
  "m",
);
const MARK_READY_FOR_REVIEW_COMMAND_PATTERN = new RegExp(
  `^\\s*${MARK_READY_FOR_REVIEW_COMMAND.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`,
  "m",
);
const REQUEST_FIXES_COMMAND_PATTERN = new RegExp(
  `^\\s*${REQUEST_FIXES_COMMAND.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w-])`,
);
const PLUGINS_DIR = path.join(ROOT_FOLDER, "plugins");

// Each entry is a Set of equivalent checklist item texts (new + legacy aliases).
// A submission passes if the checked items contain at least one text from each Set.
const REQUIRED_CHECKLIST_ITEMS = [
  new Set(["The plugin lives in a public GitHub repository."]),
  new Set([
    "The ref and/or sha I provided is immutable (release tag and/or full 40-character commit SHA), not a branch.",
    // Legacy text used in the original issue template
    "The ref I provided is an immutable release tag or full 40-character commit SHA, not a branch.",
  ]),
  new Set(["This submission follows this repository's contribution, security, and responsible AI policies."]),
  new Set(["This plugin is not already listed in the Awesome Copilot marketplace."]),
];

const FIELD_TITLES = Object.freeze({
  pluginName: "Plugin name",
  shortDescription: "Short description",
  githubRepository: "GitHub repository",
  pluginPath: "Plugin path inside the repository",
  immutableRef: "Ref to review",
  immutableSha: "Commit SHA to review",
  version: "Version",
  license: "License identifier",
  authorName: "Author name",
  authorUrl: "Author URL",
  homepageUrl: "Homepage URL",
  keywords: "Keywords",
  additionalNotes: "Additional notes for reviewers",
  submissionChecklist: "Submission checklist",
});

// Legacy field title used in the original issue template (before the ref/sha split)
const LEGACY_FIELD_TITLES = Object.freeze({
  immutableRef: "Immutable ref to review",
});
const EXTERNAL_CANVAS_KEYWORD = "canvas";
const EXTERNAL_CANVAS_PREVIEW_PATH = "assets/preview.png";
// External plugins target the Copilot app client harness directly, so their canvas extension
// files live under the client's own namespace directory rather than the repository-local
// "com.github.awesome-copilot" namespace used to materialize plugins that live in this repo.
const COPILOT_CLIENT_NAMESPACE = "com.github.copilot";
const COPILOT_EXTENSIONS_DIRECTORY = "extensions";
const HOMEPAGE_FETCH_TIMEOUT_MS = 10_000;
const HOMEPAGE_MAX_BYTES = 512_000;
const HOMEPAGE_MAX_REDIRECTS = 5;
const MARKETING_SIGNAL_PATTERNS = Object.freeze([
  ["pricing", /\bpricing\b|\bplans?\b|\bsubscription\b|\bmonthly\b|\bannual\b/i],
  ["sales", /\bbook\s+a\s+demo\b|\bcontact\s+sales\b|\btalk\s+to\s+sales\b|\brequest\s+a\s+demo\b/i],
  ["trial", /\bfree\s+trial\b|\bstart\s+your\s+trial\b|\bget\s+started\s+free\b/i],
  ["checkout", /\bstripe\b|\bcheckout\b|\bsubscribe\s+now\b|\bbuy\s+now\b/i],
]);
const FIRST_PARTY_ORGANIZATIONS = new Set([
  "microsoft",
  "github",
  "azure",
  "dotnet",
  "microsoftdocs",
  "microsoftgraph",
]);
const EXTERNAL_PLUGIN_ROOT_MANIFEST_PATHS = Object.freeze([
  ".github/plugin/plugin.json",
  ".plugin/plugin.json",
  "plugin.json",
]);

function normalizeMultilineText(value) {
  return String(value ?? "").replace(/\r\n/g, "\n");
}

function stripNoResponse(value) {
  if (value === undefined) {
    return undefined;
  }

  const normalized = normalizeMultilineText(value).trim();
  if (!normalized || normalized === "_No response_") {
    return undefined;
  }

  return normalized;
}

function parseIssueFormSections(body) {
  const normalized = normalizeMultilineText(body);
  const sections = new Map();
  const matches = [...normalized.matchAll(/^###\s+(.+)$/gm)];

  for (let index = 0; index < matches.length; index += 1) {
    const heading = matches[index][1].trim();
    const start = matches[index].index + matches[index][0].length;
    const end = index + 1 < matches.length ? matches[index + 1].index : normalized.length;
    const content = normalized.slice(start, end).trim();
    sections.set(heading, content);
  }

  return sections;
}

function normalizeGitHubRepo(value) {
  if (!value) {
    return undefined;
  }

  const trimmed = value.trim();
  const urlMatch = trimmed.match(/^https:\/\/github\.com\/([^/]+\/[^/]+?)(?:\.git)?\/?$/i);
  if (urlMatch) {
    return urlMatch[1];
  }

  return trimmed.replace(/^github\.com\//i, "").replace(/\.git$/i, "").replace(/^\/+|\/+$/g, "");
}

function parseKeywords(value) {
  const normalized = stripNoResponse(value);
  if (!normalized) {
    return undefined;
  }

  const keywords = normalized
    .split(/[\n,]/)
    .map((entry) => entry.trim())
    .filter(Boolean);

  return keywords.length > 0 ? keywords : undefined;
}

function hasCanvasKeyword(plugin) {
  return (plugin?.keywords ?? []).some(
    (keyword) => String(keyword).trim().toLowerCase() === EXTERNAL_CANVAS_KEYWORD,
  );
}

function normalizeRepoRelativePath(value) {
  const normalized = stripNoResponse(value);
  if (!normalized || normalized === "/") {
    return "";
  }

  return normalized.replace(/\\/g, "/").replace(/^\/+|\/+$/g, "");
}

function joinRepoPath(...segments) {
  return segments
    .map((segment) => String(segment ?? "").trim())
    .filter(Boolean)
    .join("/")
    .replace(/\/+/g, "/");
}

function parseChecklist(value) {
  const checked = new Set();
  const normalized = normalizeMultilineText(value);

  for (const match of normalized.matchAll(/^- \[(x|X)\] (.+)$/gm)) {
    checked.add(match[2].trim());
  }

  return checked;
}

function readLocalPluginNames() {
  if (!fs.existsSync(PLUGINS_DIR)) {
    return [];
  }

  return fs.readdirSync(PLUGINS_DIR, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name);
}

function toSubmissionError(message) {
  return message.replace(/^external\.json\[0\]:\s*/, "submission: ");
}

function isGitHubRateLimitResponse(response, data) {
  if (response.status === 429 || response.status === 503) {
    return true;
  }

  if (response.status !== 403) {
    return false;
  }

  const message = String(data?.message ?? "").toLowerCase();
  return (
    response.headers.get("retry-after") !== null ||
    response.headers.get("x-ratelimit-remaining") === "0" ||
    message.includes("rate limit") ||
    message.includes("secondary rate limit")
  );
}

function getGitHubApiErrorReason(response, data) {
  const message = String(data?.message ?? "").toLowerCase();

  if (response.status === 429) {
    return "rate limited";
  }

  if (response.status === 503) {
    if (message.includes("secondary rate limit")) {
      return "secondary rate limited";
    }
    return "service unavailable";
  }

  if (response.status === 403 && isGitHubRateLimitResponse(response, data)) {
    if (message.includes("secondary rate limit")) {
      return "secondary rate limited";
    }
    return "rate limited";
  }

  if (response.status === 0) {
    return "network error";
  }

  return response.statusText || `HTTP ${response.status}`;
}

async function fetchGitHubJson(apiPath, token) {
  try {
    const response = await fetch(`https://api.github.com${apiPath}`, {
      headers: {
        Accept: "application/vnd.github+json",
        "User-Agent": "awesome-copilot-external-plugin-intake",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }

    if (response.ok) {
      return { kind: "found", ok: true, status: response.status, data };
    }

    if (response.status === 404) {
      return { kind: "notFound", ok: false, status: 404, data: null };
    }

    return {
      kind: "apiError",
      ok: false,
      status: response.status,
      data,
      reason: getGitHubApiErrorReason(response, data),
    };
  } catch (error) {
    return {
      kind: "apiError",
      ok: false,
      status: 0,
      data: null,
      reason: "network error",
      error,
    };
  }
}

function encodeRepoContentPath(value) {
  return String(value)
    .split("/")
    .filter((segment) => segment.length > 0)
    .map((segment) => encodeURIComponent(segment))
    .join("/");
}

async function fetchGitHubFile(repo, filePath, ref, token) {
  const encodedRepo = encodeRepoPath(repo);
  const encodedPath = encodeRepoContentPath(filePath);
  return fetchGitHubJson(
    `/repos/${encodedRepo}/contents/${encodedPath}?ref=${encodeURIComponent(ref)}`,
    token,
  );
}

function isPublicAddress(address) {
  if (isIP(address) === 4) {
    const octets = address.split(".").map(Number);
    const value = octets.reduce((result, octet) => (result * 256) + octet, 0);
    return !(
      octets[0] === 0 ||
      octets[0] === 10 ||
      octets[0] === 127 ||
      (octets[0] === 100 && octets[1] >= 64 && octets[1] <= 127) ||
      (octets[0] === 169 && octets[1] === 254) ||
      (octets[0] === 172 && octets[1] >= 16 && octets[1] <= 31) ||
      (octets[0] === 192 && octets[1] === 0 && octets[2] === 0) ||
      (octets[0] === 192 && octets[1] === 0 && octets[2] === 2) ||
      (octets[0] === 192 && octets[1] === 168) ||
      (octets[0] === 198 && octets[1] >= 18 && octets[1] <= 19) ||
      (octets[0] === 198 && octets[1] === 51 && octets[2] === 100) ||
      (octets[0] === 203 && octets[1] === 0 && octets[2] === 113) ||
      octets[0] >= 224 ||
      value === 0xffffffff
    );
  }

  if (isIP(address) !== 6) {
    return false;
  }

  const normalized = address.toLowerCase().split("%")[0];
  const embeddedIpv4 = normalized.slice(normalized.lastIndexOf(":") + 1);
  if (isIP(embeddedIpv4) === 4 && !isPublicAddress(embeddedIpv4)) {
    return false;
  }
  const groups = normalized.split("::");
  const left = groups[0] ? groups[0].split(":") : [];
  const right = groups[1] ? groups[1].split(":") : [];
  const expanded = groups.length === 2
    ? [...left, ...Array(8 - left.length - right.length).fill("0"), ...right]
    : left;
  const values = expanded.map((group) => Number.parseInt(group || "0", 16));
  const first = values[0] ?? 0;
  const second = values[1] ?? 0;
  const isMappedIpv4 = values.slice(0, 6).every((value, index) => value === (index === 5 ? 0xffff : 0));
  return !(
    values.every((value) => value === 0) ||
    (values.slice(0, 7).every((value) => value === 0) && values[7] === 1) ||
    (first & 0xfe00) === 0xfc00 ||
    (first & 0xffc0) === 0xfe80 ||
    (first & 0xff00) === 0xff00 ||
    (first === 0x2001 && second === 0x0db8) ||
    isMappedIpv4 && !isPublicAddress(
      `${values[6] >> 8}.${values[6] & 0xff}.${values[7] >> 8}.${values[7] & 0xff}`,
    )
  );
}

async function assertPublicUrl(url) {
  const addresses = await lookup(url.hostname, { all: true, verbatim: true });
  if (!addresses.length || addresses.some(({ address }) => !isPublicAddress(address))) {
    throw new Error("Homepage URL resolves to a non-public address.");
  }
  return addresses[0];
}

// Native fetch does not expose a lookup hook. This dispatcher connects to the
// address checked above while retaining the original hostname for Host/SNI.
export class PinnedAddressDispatcher {
  constructor(url, address) {
    this.url = url;
    this.address = address;
  }

  dispatch(options, handler) {
    const requestHeaders = Array.isArray(options.headers)
      ? Object.fromEntries(
        Array.from({ length: options.headers.length / 2 }, (_, index) => [
          options.headers[index * 2],
          options.headers[index * 2 + 1],
        ]),
      )
      : { ...options.headers };
    const defaultPort = this.url.protocol === "https:" ? "443" : "80";
    if (!Object.keys(requestHeaders).some((name) => name.toLowerCase() === "host")) {
      requestHeaders.Host = this.url.port && this.url.port !== defaultPort
        ? `${this.url.hostname}:${this.url.port}`
        : this.url.hostname;
    }

    const requestOptions = {
      protocol: this.url.protocol,
      hostname: this.address.address,
      port: this.url.port || defaultPort,
      path: `${this.url.pathname}${this.url.search}`,
      method: options.method,
      headers: requestHeaders,
      ...(this.url.protocol === "https:" ? { servername: this.url.hostname } : {}),
    };
    const request = (this.url.protocol === "https:" ? https : http).request(requestOptions);
    handler.onConnect?.(() => request.destroy());
    request.once("response", (response) => {
      const headers = response.rawHeaders;
      if (handler.onHeaders(response.statusCode, headers, () => {}, response.statusMessage) === false) {
        request.destroy();
        return;
      }
      response.on("data", (chunk) => handler.onData(chunk));
      response.once("end", () => handler.onComplete(null));
      response.once("error", (error) => handler.onError(error));
    });
    request.once("error", (error) => handler.onError(error));
    request.end();
    return true;
  }

  close() {}
  destroy() {}
}

async function readHomepageBody(response) {
  if (!response.body?.getReader) {
    throw new Error("Homepage response body was not readable.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const chunks = [];
  let totalBytes = 0;
  try {
    while (totalBytes < HOMEPAGE_MAX_BYTES) {
      const { done, value } = await reader.read();
      if (done) break;
      const remaining = HOMEPAGE_MAX_BYTES - totalBytes;
      const chunk = value.byteLength > remaining ? value.subarray(0, remaining) : value;
      chunks.push(decoder.decode(chunk, { stream: true }));
      totalBytes += chunk.byteLength;
      if (chunk.byteLength < value.byteLength) {
        await reader.cancel();
        break;
      }
    }
    return chunks.join("") + decoder.decode();
  } finally {
    reader.releaseLock();
  }
}

async function inspectHomepage(homepage) {
  const result = {
    status: "not_run",
    url: homepage,
    signals: [],
    output: "",
  };

  if (!homepage) {
    return result;
  }

  let parsedUrl;
  try {
    parsedUrl = new URL(homepage);
  } catch {
    return { ...result, status: "warning", output: "Homepage URL could not be parsed." };
  }

  if (!["http:", "https:"].includes(parsedUrl.protocol)) {
    return { ...result, status: "warning", output: "Homepage URL uses an unsupported protocol." };
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), HOMEPAGE_FETCH_TIMEOUT_MS);
  try {
    let url = parsedUrl;
    let response;
    for (let redirectCount = 0; redirectCount <= HOMEPAGE_MAX_REDIRECTS; redirectCount += 1) {
      const address = await assertPublicUrl(url);
      response = await fetch(url, {
        redirect: "manual",
        headers: { Accept: "text/html,text/plain;q=0.9", "User-Agent": "awesome-copilot-external-plugin-intake" },
        signal: controller.signal,
        dispatcher: new PinnedAddressDispatcher(url, address),
      });
      if (response.status < 300 || response.status >= 400) break;
      const location = response.headers?.get?.("location");
      if (!location) break;
      if (redirectCount === HOMEPAGE_MAX_REDIRECTS) {
        return { ...result, status: "warning", output: "Homepage exceeded the redirect limit." };
      }
      url = new URL(location, url);
      if (!["http:", "https:"].includes(url.protocol)) {
        return { ...result, status: "warning", output: "Homepage URL uses an unsupported protocol." };
      }
    }
    if (!response.ok) {
      return { ...result, status: "warning", output: `Homepage returned HTTP ${response.status}.` };
    }

    const content = await readHomepageBody(response);
    for (const [name, pattern] of MARKETING_SIGNAL_PATTERNS) {
      if (pattern.test(content)) {
        result.signals.push(name);
      }
    }

    result.status = "pass";
    result.output = result.signals.length
      ? `Detected homepage signals: ${result.signals.join(", ")}.`
      : "No configured pricing or sales signals detected in the homepage content.";
    return result;
  } catch (error) {
    return {
      ...result,
      status: "warning",
      output: error?.name === "AbortError" ? "Homepage inspection timed out." : `Homepage inspection failed: ${error.message}`,
    };
  } finally {
    clearTimeout(timeout);
  }
}

function buildRepositorySignals(repository) {
  if (!repository) {
    return { status: "not_run", output: "" };
  }

  const createdAt = repository.created_at ? new Date(repository.created_at) : null;
  const ageDays = createdAt && !Number.isNaN(createdAt.valueOf())
    ? Math.max(0, Math.floor((Date.now() - createdAt.valueOf()) / 86_400_000))
    : undefined;
  const signals = [];
  if (ageDays !== undefined && ageDays <= 14) signals.push(`repository is ${ageDays} day(s) old`);
  if (repository.stargazers_count === 0) signals.push("0 stars");
  if (repository.subscribers_count === 0) signals.push("0 watchers");
  if (repository.forks_count === 0) signals.push("0 forks");

  return {
    status: "pass",
    ownershipLabel: repository.owner?.type === "Organization"
      ? FIRST_PARTY_ORGANIZATIONS.has(repository.owner.login?.toLowerCase())
        ? "first party"
        : "third party"
      : null,
    age_days: ageDays,
    stars: repository.stargazers_count,
    watchers: repository.subscribers_count,
    forks: repository.forks_count,
    open_issues: repository.open_issues_count,
    license: repository.license?.spdx_id === "NOASSERTION"
      ? repository.license.name || "NOASSERTION"
      : repository.license?.spdx_id || repository.license?.name,
    signals,
    output: signals.length ? `Detected repository signals: ${signals.join(", ")}.` : "No configured repository signals detected.",
  };
}

function decodeGitHubFileContent(fileResponse) {
  const encodedContent = fileResponse?.data?.content;
  if (!encodedContent || typeof encodedContent !== "string") {
    return null;
  }

  const normalized = encodedContent.replace(/\n/g, "");
  return Buffer.from(normalized, "base64").toString("utf8");
}

function encodeRepoPath(repo) {
  const [owner, name] = String(repo).split("/");
  return `${encodeURIComponent(owner ?? "")}/${encodeURIComponent(name ?? "")}`;
}

async function resolveCommitSha(repo, locator, token) {
  const encodedRepo = encodeRepoPath(repo);
  const commitResponse = await fetchGitHubJson(`/repos/${encodedRepo}/commits/${encodeURIComponent(locator)}`, token);
  if (commitResponse.kind !== "found") {
    return commitResponse;
  }

  return {
    ...commitResponse,
    commitSha: normalizeCommitSha(commitResponse.data?.sha),
  };
}

async function validateRemoteRepository(repo, { ref, sha }, errors, warnings, token) {
  const encodedRepo = encodeRepoPath(repo);
  const repositoryResponse = await fetchGitHubJson(`/repos/${encodedRepo}`, token);
  const normalizedSha = normalizeCommitSha(sha);

  if (repositoryResponse.kind === "notFound") {
    errors.push(`submission: GitHub repository "${repo}" was not found`);
    return { status: "not_found", output: "" };
  }

  if (repositoryResponse.kind === "apiError") {
    const statusText = repositoryResponse.status ? `HTTP ${repositoryResponse.status}` : "network error";
    warnings.push(
      `submission: could not verify GitHub repository "${repo}" (${statusText}${repositoryResponse.reason ? ` — ${repositoryResponse.reason}` : ""}); a maintainer should re-run intake`,
    );
    return { status: "warning", output: `Repository metadata unavailable (${statusText}).` };
  }

  if (repositoryResponse.data?.private) {
    errors.push(`submission: GitHub repository "${repo}" must be public`);
  }

  if (repositoryResponse.data?.archived) {
    warnings.push(`submission: GitHub repository "${repo}" is archived`);
  }

  if (sha) {
    if (/^[0-9a-f]{40}$/i.test(sha)) {
      const commitResponse = await fetchGitHubJson(`/repos/${encodedRepo}/git/commits/${encodeURIComponent(sha)}`, token);
      if (commitResponse.kind === "notFound") {
        errors.push(`submission: commit "${sha}" was not found in GitHub repository "${repo}"`);
      } else if (commitResponse.kind === "apiError") {
        const statusText = commitResponse.status ? `HTTP ${commitResponse.status}` : "network error";
        warnings.push(
          `submission: could not verify commit "${sha}" in GitHub repository "${repo}" (${statusText}${commitResponse.reason ? ` — ${commitResponse.reason}` : ""}); a maintainer should re-run intake`,
        );
      }
    }

  }

  function validateRefShaConsistency(refCommitSha) {
    if (!normalizedSha || !refCommitSha) {
      return;
    }

    const consistency = evaluateRefShaConsistency({ ref, sha, resolvedRefCommitSha: refCommitSha });
    if (!consistency.matches) {
      errors.push(
        `submission: when both "Ref to review" and "Commit SHA to review" are provided, they must reference the same commit (ref "${ref}" resolves to "${consistency.normalizedRefCommitSha}", sha is "${sha}")`,
      );
    }
  }

  if (!ref) {
    return buildRepositorySignals(repositoryResponse.data);
  }

  if (/^[0-9a-f]{40}$/i.test(ref)) {
    const commitResponse = await fetchGitHubJson(`/repos/${encodedRepo}/git/commits/${encodeURIComponent(ref)}`, token);
    if (commitResponse.kind === "notFound") {
      errors.push(`submission: commit "${ref}" was not found in GitHub repository "${repo}"`);
    } else if (commitResponse.kind === "apiError") {
      const statusText = commitResponse.status ? `HTTP ${commitResponse.status}` : "network error";
      warnings.push(
        `submission: could not verify commit "${ref}" in GitHub repository "${repo}" (${statusText}${commitResponse.reason ? ` — ${commitResponse.reason}` : ""}); a maintainer should re-run intake`,
      );
    }

    validateRefShaConsistency(normalizeCommitSha(ref));
    return buildRepositorySignals(repositoryResponse.data);
  }

  if (ref.startsWith("refs/heads/") || ["main", "master", "develop", "development", "dev", "trunk"].includes(ref)) {
    return buildRepositorySignals(repositoryResponse.data);
  }

  if (ref.startsWith("refs/") && !ref.startsWith("refs/tags/")) {
    return buildRepositorySignals(repositoryResponse.data);
  }

  const tagName = ref.startsWith("refs/tags/") ? ref.slice("refs/tags/".length) : ref;
  const tagResponse = await fetchGitHubJson(`/repos/${encodedRepo}/git/ref/tags/${encodeURIComponent(tagName)}`, token);

  if (tagResponse.kind === "found") {
    if (!normalizedSha) {
      return buildRepositorySignals(repositoryResponse.data);
    }

    const resolvedRefResponse = await resolveCommitSha(repo, ref, token);
    if (resolvedRefResponse.kind === "notFound") {
      errors.push(`submission: ref "${ref}" could not be resolved to a commit in GitHub repository "${repo}"`);
      return buildRepositorySignals(repositoryResponse.data);
    }

    if (resolvedRefResponse.kind === "apiError") {
      if (resolvedRefResponse.status === 422) {
        errors.push(
          `submission: ref "${ref}" does not resolve to a commit in GitHub repository "${repo}" (it may point to a tag object, tree, or blob); only commit-backed refs are supported`,
        );
        return buildRepositorySignals(repositoryResponse.data);
      }
      const statusText = resolvedRefResponse.status ? `HTTP ${resolvedRefResponse.status}` : "network error";
      warnings.push(
        `submission: could not resolve ref "${ref}" to a commit in GitHub repository "${repo}" (${statusText}${resolvedRefResponse.reason ? ` — ${resolvedRefResponse.reason}` : ""}); a maintainer should re-run intake`,
      );
      return buildRepositorySignals(repositoryResponse.data);
    }

    if (!resolvedRefResponse.commitSha) {
      warnings.push(
        `submission: could not determine the commit SHA for ref "${ref}" in GitHub repository "${repo}"; a maintainer should re-run intake`,
      );
      return buildRepositorySignals(repositoryResponse.data);
    }

    validateRefShaConsistency(resolvedRefResponse.commitSha);
    return buildRepositorySignals(repositoryResponse.data);
  }

  if (/^[0-9a-f]+$/i.test(ref) && ref.length !== 40) {
    errors.push('submission: commit SHAs in "Ref to review" must use the full 40-character SHA or be submitted in "Commit SHA to review"');
    return buildRepositorySignals(repositoryResponse.data);
  }

  if (tagResponse.kind === "notFound") {
    errors.push(`submission: tag "${ref}" was not found in GitHub repository "${repo}"`);
  } else if (tagResponse.kind === "apiError") {
    const statusText = tagResponse.status ? `HTTP ${tagResponse.status}` : "network error";
    warnings.push(
      `submission: could not verify tag "${ref}" in GitHub repository "${repo}" (${statusText}${tagResponse.reason ? ` — ${tagResponse.reason}` : ""}); a maintainer should re-run intake`,
    );
  }
  return buildRepositorySignals(repositoryResponse.data);
}

function buildGitTreePath(repo, treeish, { recursive = false } = {}) {
  const encodedRepo = encodeRepoPath(repo);
  const query = recursive ? "?recursive=1" : "";
  return `/repos/${encodedRepo}/git/trees/${encodeURIComponent(treeish)}${query}`;
}

function normalizeTreeish(locator) {
  const value = String(locator ?? "").trim();
  // The Git Trees API takes the tree-ish as a single path segment. A full "refs/tags/<tag>"
  // ref would break that, so reduce it to the bare tag name; commit SHAs and simple tag
  // names pass through unchanged.
  return value.startsWith("refs/tags/") ? value.slice("refs/tags/".length) : value;
}

// Resolve the tree SHA of a directory by walking the path one level at a time. Each hop is a
// non-recursive tree fetch of a single directory, so the work is bounded by the path depth and
// is independent of the overall repository size — unlike a root recursive fetch, which a large
// unrelated monorepo can push over the API's truncation limit and never validate.
async function resolveDirectoryTreeSha(repo, treeish, segments, token) {
  let currentTreeish = treeish;
  for (const segment of segments) {
    const response = await fetchGitHubJson(buildGitTreePath(repo, currentTreeish), token);
    if (response.kind !== "found" || !Array.isArray(response.data?.tree)) {
      return { status: "apiError" };
    }
    if (response.data.truncated) {
      // A single directory level exceeded the response limit; presence is unverifiable.
      return { status: "apiError" };
    }

    const match = response.data.tree.find((entry) => entry?.path === segment);
    if (!match) {
      return { status: "missing" };
    }
    if (match.type !== "tree") {
      return { status: "notDirectory" };
    }
    currentTreeish = match.sha;
  }

  return { status: "found", treeSha: currentTreeish };
}

// Inspect the (recursively fetched) "com.github.copilot" subtree for the plugin's canvas
// extension entry point. Paths are relative to "com.github.copilot/" and must use the
// "extensions/<extension-name>/extension.mjs" layout used by the Copilot app. Scoping the
// recursive fetch to this subtree keeps the lookup complete without depending on the size of
// the rest of the repository.
function analyzeCanvasExtensionSubtree(subtreeEntries) {
  let nestedEntryPath = null;
  let nestedEntryIsNotFile = false;

  for (const entry of subtreeEntries) {
    const entryPath = entry?.path;
    if (typeof entryPath !== "string") {
      continue;
    }

    const segments = entryPath.split("/");
    if (segments.length === 3 && segments[0] === COPILOT_EXTENSIONS_DIRECTORY && segments[2] === "extension.mjs") {
      if (entry.type === "blob") {
        nestedEntryPath = nestedEntryPath ?? `${COPILOT_CLIENT_NAMESPACE}/${entryPath}`;
      } else {
        nestedEntryIsNotFile = true;
      }
    }
  }

  if (nestedEntryPath) {
    return { status: "found", entryPath: nestedEntryPath };
  }
  if (nestedEntryIsNotFile) {
    return { status: "notFile" };
  }
  return { status: "notFound" };
}

export async function validateCanvasPluginMetadata(plugin, errors, warnings, token) {
  const repo = plugin?.source?.repo;
  const sha = plugin?.source?.sha;
  const ref = plugin?.source?.ref;
  const releaseLocator = sha || ref;
  const releaseLocatorDescription = sha ? `commit "${sha}"` : `ref "${ref}"`;
  const pluginRoot = normalizeRepoRelativePath(plugin?.source?.path);

  if (!releaseLocator) {
    errors.push('submission: plugins tagged with "canvas" must provide "Ref to review" and/or "Commit SHA to review"');
    return;
  }

  if (!repo) {
    return;
  }

  let manifest = null;
  let manifestPath = null;
  let sawManifestApiError = false;

  const manifestCandidates = EXTERNAL_PLUGIN_ROOT_MANIFEST_PATHS.map((relativePath) =>
    joinRepoPath(pluginRoot, relativePath),
  );

  for (const candidatePath of manifestCandidates) {
    const response = await fetchGitHubFile(repo, candidatePath, releaseLocator, token);
    if (response.kind === "notFound") {
      continue;
    }

    if (response.kind === "apiError") {
      sawManifestApiError = true;
      continue;
    }

    if (response.data?.type !== "file") {
      continue;
    }

    const decoded = decodeGitHubFileContent(response);
    if (!decoded) {
      errors.push(`submission: could not decode plugin manifest "${candidatePath}" at ${releaseLocatorDescription}`);
      return;
    }

    try {
      manifest = JSON.parse(decoded);
      manifestPath = candidatePath;
      break;
    } catch (error) {
      errors.push(
        `submission: plugin manifest "${candidatePath}" at ${releaseLocatorDescription} is not valid JSON (${error.message})`,
      );
      return;
    }
  }

  if (!manifest) {
    if (sawManifestApiError) {
      warnings.push(
        `submission: could not verify canvas plugin manifest in GitHub repository "${repo}" at ${releaseLocatorDescription}; a maintainer should re-run intake`,
      );
      return;
    }

    const expectedPaths = manifestCandidates.map((candidatePath) => `"${candidatePath}"`).join(", ");
    errors.push(
      `submission: plugins tagged with "canvas" must include a manifest at one of ${expectedPaths} in ${releaseLocatorDescription}`,
    );
    return;
  }

  const isV1_1 = manifest.$schema === AGENT_PLUGIN_SCHEMA_1_1_URL;
  if (isV1_1) {
    errors.push(
      ...validateAgentPluginManifest(manifest).map(
        (error) => `submission: invalid plugin manifest "${manifestPath}" (${error})`,
      ),
    );
  } else {
    const copilotNamespace = manifest.extensions?.[COPILOT_CLIENT_NAMESPACE];
    if (!copilotNamespace || typeof copilotNamespace !== "object" || Array.isArray(copilotNamespace)) {
      errors.push(
        `submission: plugins tagged with "canvas" must set "extensions.${COPILOT_CLIENT_NAMESPACE}.logo" to "${EXTERNAL_CANVAS_PREVIEW_PATH}" in "${manifestPath}"`,
      );
    } else if (copilotNamespace.logo !== EXTERNAL_CANVAS_PREVIEW_PATH) {
      errors.push(
        `submission: plugins tagged with "canvas" must set "logo" to "${EXTERNAL_CANVAS_PREVIEW_PATH}" in "extensions.${COPILOT_CLIENT_NAMESPACE}" of "${manifestPath}"`,
      );
    }
  }

  const unverifiableEntryPointWarning =
    `submission: could not verify the canvas extension entry point in GitHub repository "${repo}" at ${releaseLocatorDescription}; a maintainer should re-run intake`;
  const namespaceSegments = [...(pluginRoot ? pluginRoot.split("/") : []), COPILOT_CLIENT_NAMESPACE];
  const namespaceTree = await resolveDirectoryTreeSha(
    repo,
    normalizeTreeish(releaseLocator),
    namespaceSegments,
    token,
  );
  if (namespaceTree.status === "apiError") {
    warnings.push(unverifiableEntryPointWarning);
  } else if (namespaceTree.status === "missing") {
    errors.push(
      `submission: plugins tagged with "canvas" must include a "${COPILOT_CLIENT_NAMESPACE}" directory at ${releaseLocatorDescription}`,
    );
  } else if (namespaceTree.status === "notDirectory") {
    errors.push(
      `submission: "${COPILOT_CLIENT_NAMESPACE}" must be a directory in ${releaseLocatorDescription}`,
    );
  } else {
    const subtreeResponse = await fetchGitHubJson(
      buildGitTreePath(repo, namespaceTree.treeSha, { recursive: true }),
      token,
    );
    if (subtreeResponse.kind !== "found" || !Array.isArray(subtreeResponse.data?.tree)) {
      warnings.push(unverifiableEntryPointWarning);
    } else {
      const canvasStructure = analyzeCanvasExtensionSubtree(subtreeResponse.data.tree);
      if (canvasStructure.status === "found") {
        // Entry point located in the required named extension directory.
      } else if (subtreeResponse.data.truncated) {
        // Absence is only inconclusive if the (already namespace-scoped) subtree itself is
        // truncated, which would take an implausibly large extension directory; flag it as
        // unverifiable rather than falsely rejecting.
        warnings.push(unverifiableEntryPointWarning);
      } else if (canvasStructure.status === "notFile") {
        errors.push(
          `submission: "${COPILOT_CLIENT_NAMESPACE}/${COPILOT_EXTENSIONS_DIRECTORY}/<extension>/extension.mjs" must be a file in ${releaseLocatorDescription}`,
        );
      } else {
        errors.push(
          `submission: plugins tagged with "canvas" must include a canvas extension entry point at "${COPILOT_CLIENT_NAMESPACE}/${COPILOT_EXTENSIONS_DIRECTORY}/<extension>/extension.mjs" at ${releaseLocatorDescription}`,
        );
      }
    }
  }

  if (!isV1_1) {
    const previewPath = joinRepoPath(pluginRoot, EXTERNAL_CANVAS_PREVIEW_PATH);
    const previewResponse = await fetchGitHubFile(repo, previewPath, releaseLocator, token);
    if (previewResponse.kind === "notFound") {
      errors.push(
        `submission: plugins tagged with "canvas" must include "${EXTERNAL_CANVAS_PREVIEW_PATH}" at ${releaseLocatorDescription}`,
      );
    } else if (previewResponse.kind === "apiError") {
      warnings.push(
        `submission: could not verify "${EXTERNAL_CANVAS_PREVIEW_PATH}" in GitHub repository "${repo}" at ${releaseLocatorDescription}; a maintainer should re-run intake`,
      );
    } else if (previewResponse.data?.type !== "file") {
      errors.push(
        `submission: "${EXTERNAL_CANVAS_PREVIEW_PATH}" must be a file in ${releaseLocatorDescription}`,
      );
    }
  }
}

export function parseExternalPluginIssueBody(body) {
  const sections = parseIssueFormSections(body);
  const errors = [];

  function requiredField(title) {
    const value = stripNoResponse(sections.get(title));
    if (!value) {
      errors.push(`submission: "${title}" is required`);
    }
    return value;
  }

  const pluginName = requiredField(FIELD_TITLES.pluginName);
  const shortDescription = requiredField(FIELD_TITLES.shortDescription);
  const repoInput = normalizeGitHubRepo(requiredField(FIELD_TITLES.githubRepository));
  // Support both the current field title and the legacy title used before the ref/sha split
  const immutableRef = stripNoResponse(
    sections.get(FIELD_TITLES.immutableRef) ?? sections.get(LEGACY_FIELD_TITLES.immutableRef),
  );
  const immutableSha = stripNoResponse(sections.get(FIELD_TITLES.immutableSha));
  const version = requiredField(FIELD_TITLES.version);
  const license = requiredField(FIELD_TITLES.license);
  const authorName = requiredField(FIELD_TITLES.authorName);

  const pluginPath = stripNoResponse(sections.get(FIELD_TITLES.pluginPath));
  const authorUrl = stripNoResponse(sections.get(FIELD_TITLES.authorUrl));
  const homepageUrl = stripNoResponse(sections.get(FIELD_TITLES.homepageUrl));
  const keywords = parseKeywords(sections.get(FIELD_TITLES.keywords));
  const additionalNotes = stripNoResponse(sections.get(FIELD_TITLES.additionalNotes));
  const checkedItems = parseChecklist(sections.get(FIELD_TITLES.submissionChecklist));

  if (!immutableRef && !immutableSha) {
    errors.push(`submission: one of "${FIELD_TITLES.immutableRef}" or "${FIELD_TITLES.immutableSha}" is required`);
  }

  for (const equivalents of REQUIRED_CHECKLIST_ITEMS) {
    let isChecked = false;
    for (const text of equivalents) {
      if (checkedItems.has(text)) {
        isChecked = true;
        break;
      }
    }
    if (!isChecked) {
      // Report using the canonical (first) text in each equivalents Set
      const [canonical] = equivalents;
      errors.push(`submission: checklist item must be checked: "${canonical}"`);
    }
  }

  const plugin = {
    name: pluginName,
    description: shortDescription,
    version,
    author: {
      name: authorName,
      ...(authorUrl ? { url: authorUrl } : {}),
    },
    repository: repoInput ? `https://github.com/${repoInput}` : undefined,
    ...(homepageUrl ? { homepage: homepageUrl } : {}),
    ...(license ? { license } : {}),
    ...(keywords ? { keywords } : {}),
    source: {
      source: "github",
      repo: repoInput,
      ...(pluginPath ? { path: pluginPath } : {}),
      ...(immutableRef ? { ref: immutableRef } : {}),
      ...(immutableSha ? { sha: immutableSha } : {}),
    },
  };

  return {
    markerPresent: normalizeMultilineText(body).includes(ISSUE_FORM_MARKER),
    errors,
    plugin,
    additionalNotes,
  };
}

export function parseRerunIntakeCommand(body) {
  return RERUN_INTAKE_COMMAND_PATTERN.test(String(body ?? ""));
}

export function parseMarkReadyForReviewCommand(body) {
  const text = String(body ?? "");
  if (!MARK_READY_FOR_REVIEW_COMMAND_PATTERN.test(text)) {
    return undefined;
  }

  const commandLine = text.split(/\r?\n/).find((line) => MARK_READY_FOR_REVIEW_COMMAND_PATTERN.test(line));
  const reason = commandLine?.replace(MARK_READY_FOR_REVIEW_COMMAND_PATTERN, "").trim();

  return {
    command: MARK_READY_FOR_REVIEW_COMMAND,
    reason: reason || undefined,
  };
}

// Unlike other commands, the reason is required and may span multiple lines so maintainers can list
// every fix the submitter needs to make.
export function parseRequestFixesCommand(body) {
  const text = String(body ?? "");
  const match = text.match(REQUEST_FIXES_COMMAND_PATTERN);
  if (!match) {
    return undefined;
  }

  return {
    command: REQUEST_FIXES_COMMAND,
    reason: text.slice(match[0].length).trim() || undefined,
  };
}

function normalizeQualityGateResult(rawResult) {
  const defaults = {
    overall_status: "not_run",
    spec_compliance_status: "not_run",
    vally_lint_status: "not_run",
    smoke_status: "not_run",
    version_match_status: "not_run",
    ref_sha_consistency_status: "not_run",
    canvas_structure_status: "not_run",
    failure_class: "none",
    summary: "",
    spec_compliance_output: "",
    vally_lint_output: "",
    smoke_output: "",
    version_match_output: "",
    ref_sha_consistency_output: "",
    canvas_structure_output: "",
  };

  if (!rawResult || typeof rawResult !== "object" || Array.isArray(rawResult)) {
    return defaults;
  }

  return {
    ...defaults,
    ...rawResult,
  };
}

function buildQualityGatesCommentSection(qualityResult) {
  const formatStatus = (rawStatus) => {
    const status = String(rawStatus || "not_run");
    if (status === "pass") {
      return "✅ pass";
    }

    if (status === "warning") {
      return "⚠️ warning";
    }
    if (status === "fail" || status === "infra_error") {
      return "🛑 fail";
    }
    return "⚪ not_run";
  };

  const specState = qualityResult.spec_compliance_status || "not_run";
  const vallyState = qualityResult.vally_lint_status || "not_run";
  const smokeState = qualityResult.smoke_status || "not_run";
  const versionMatchState = qualityResult.version_match_status || "not_run";
  const refShaConsistencyState = qualityResult.ref_sha_consistency_status || "not_run";
  const canvasStructureState = qualityResult.canvas_structure_status || "not_run";
  const summaryText = String(qualityResult.summary || "").trim() || "_No quality gate details were provided._";

  const sections = [
    "### Quality gate summary",
    "",
    "_Legend: ✅ pass · ⚠️ warning · 🛑 fail_",
    "",
    "| Gate | Status |",
    "|---|---|",
    `| spec compliance | ${formatStatus(specState, "spec")} |`,
    `| vally lint | ${formatStatus(vallyState, "vally")} |`,
    `| install smoke test | ${formatStatus(smokeState, "smoke")} |`,
    `| version match | ${formatStatus(versionMatchState, "version match")} |`,
    `| ref/sha consistency | ${formatStatus(refShaConsistencyState, "ref/sha consistency")} |`,
    `| canvas structure | ${formatStatus(canvasStructureState, "canvas structure")} |`,
    "",
    summaryText,
  ];

  const specOutput = String(qualityResult.spec_compliance_output || "").trim();
  if (specOutput) {
    sections.push(
      "",
      "<details>",
      `<summary>spec compliance output (${formatStatus(specState, "spec")})</summary>`,
      "",
      "```text",
      specOutput,
      "```",
      "",
      "</details>",
    );
  }

  const vallyOutput = String(qualityResult.vally_lint_output || "").trim();
  if (vallyOutput) {
    sections.push(
      "",
      "<details>",
      `<summary>vally lint output (${formatStatus(vallyState, "vally")})</summary>`,
      "",
      "```text",
      vallyOutput,
      "```",
      "",
      "</details>",
    );
  }

  const smokeOutput = String(qualityResult.smoke_output || "").trim();
  if (smokeOutput) {
    sections.push(
      "",
      "<details>",
      `<summary>install smoke test output (${formatStatus(smokeState, "smoke")})</summary>`,
      "",
      "```text",
      smokeOutput,
      "```",
      "",
      "</details>",
    );
  }

  const versionMatchOutput = String(qualityResult.version_match_output || "").trim();
  if (versionMatchOutput) {
    sections.push(
      "",
      "<details>",
      "<summary>Version match output</summary>",
      "",
      "```text",
      versionMatchOutput,
      "```",
      "",
      "</details>",
    );
  }

  const refShaConsistencyOutput = String(qualityResult.ref_sha_consistency_output || "").trim();
  if (refShaConsistencyOutput) {
    sections.push(
      "",
      "<details>",
      "<summary>Ref/SHA consistency output</summary>",
      "",
      "```text",
      refShaConsistencyOutput,
      "```",
      "",
      "</details>",
    );
  }

  const canvasStructureOutput = String(qualityResult.canvas_structure_output || "").trim();
  if (canvasStructureOutput) {
    sections.push(
      "",
      "<details>",
      "<summary>Canvas structure output</summary>",
      "",
      "```text",
      canvasStructureOutput,
      "```",
      "",
      "</details>",
    );
  }

  return sections.join("\n");
}

async function inspectPluginLicense(plugin, token) {
  const repo = plugin?.source?.repo;
  const locator = plugin?.source?.sha || plugin?.source?.ref;
  if (!repo || !locator) {
    return { output: "Manifest license unavailable (no release locator)." };
  }

  const pluginRoot = normalizeRepoRelativePath(plugin.source.path);
  const manifestPaths = ["plugin.json", ...EXTERNAL_PLUGIN_ROOT_MANIFEST_PATHS.filter((candidate) => candidate !== "plugin.json")];
  for (const relativePath of manifestPaths) {
    const manifestPath = joinRepoPath(pluginRoot, relativePath);
    const response = await fetchGitHubFile(repo, manifestPath, locator, token);
    if (response.kind === "notFound" || (response.kind === "found" && response.data?.type !== "file")) {
      continue;
    }
    if (response.kind === "apiError") {
      return { output: `Manifest license unavailable (${response.status ? `HTTP ${response.status}` : "network error"}).` };
    }
    const decoded = decodeGitHubFileContent(response);
    if (!decoded) {
      return { output: "Manifest license unavailable (could not decode manifest)." };
    }
    let manifest;
    try {
      manifest = JSON.parse(decoded);
    } catch {
      return { output: "Manifest license unavailable (invalid manifest JSON)." };
    }
    const result = typeof manifest?.license === "string" && manifest.license.trim()
      ? { manifest: manifest.license.trim() }
      : { output: "Manifest license not specified." };
    if (manifest?.$schema === AGENT_PLUGIN_SCHEMA_1_1_URL) {
      for (const field of ["privacyPolicyUrl", "termsOfServiceUrl"]) {
        if (typeof manifest[field] === "string" && manifest[field].trim()) {
          result[field] = manifest[field].trim();
        }
      }
    }
    return result;
  }
  return { output: "Manifest license unavailable (manifest not found)." };
}

function buildLicenseSignal(plugin, reviewSignals) {
  const values = [
    ["Manifest", reviewSignals?.license?.manifest],
    ["Submission", plugin?.license],
    ["GitHub repository", reviewSignals?.repository?.license],
  ].filter(([, value]) => typeof value === "string" && value.trim());
  const notices = [];
  const licenses = values.map(([source, value]) => {
    const formatted = inlineCode(value).replaceAll("|", "&#124;");
    return `${source}: ${formatted}${isRecognizedOsiSpdxExpression(value) ? "" : " **⚠️ Non-OSI or unrecognised SPDX license (non-blocking)**"}`;
  });
  if (new Set(values.map(([, value]) => value.trim())).size > 1) {
    notices.push("**⚠️ License mismatch (non-blocking)**");
  }
  if (reviewSignals?.license?.output) {
    notices.push(reviewSignals.license.output);
  }
  if (!reviewSignals?.repository?.license) {
    notices.push("GitHub repository license not detected or unavailable.");
  }
  return [...licenses, ...notices].join("; ");
}

function formatPolicyReviewLink(label, value) {
  const text = String(value ?? "").trim().replace(/\s+/g, " ");
  if (!text) return null;

  try {
    const url = new URL(text);
    if (url.protocol === "https:" || url.protocol === "http:") {
      return `[${label}](<${url.href}>)`;
    }
  } catch {
    // Keep malformed spec values visible to reviewers without making them links.
  }

  return `${label}: ${inlineCode(text).replaceAll("|", "&#124;")}`;
}

function buildReviewSignalsCommentSection(reviewSignals, plugin) {
  const repository = reviewSignals?.repository;
  const homepage = reviewSignals?.homepage;
  const policyLinks = [
    formatPolicyReviewLink("Privacy policy", reviewSignals?.license?.privacyPolicyUrl),
    formatPolicyReviewLink("Terms of service", reviewSignals?.license?.termsOfServiceUrl),
  ].filter(Boolean);
  if (!repository && !homepage && policyLinks.length === 0) {
    return "";
  }

  const rows = [
    "### Reviewer signals",
    "",
    "_These are non-blocking heuristics for maintainer review; they are not evidence of misconduct or low quality._",
    "",
    "| Signal | Result |",
    "|---|---|",
    `| License | ${buildLicenseSignal(plugin, reviewSignals)} |`,
  ];
  if (policyLinks.length > 0) {
    rows.push(`| Policy links | ${policyLinks.join(" · ")} |`);
  }
  if (repository?.status === "pass") {
    const ownershipNote = {
      "first party": "Organization-owned (first party: Microsoft/GitHub organization)",
      "third party": "Organization-owned (third party)",
    }[repository.ownershipLabel];
    if (ownershipNote) {
      rows.push(`| Repository owner | ${ownershipNote} |`);
    }
    rows.push(
      `| Repository age | ${repository.age_days === undefined ? "unknown" : `${repository.age_days} day(s)`} |`,
      `| Repository activity | ${repository.signals?.length ? repository.signals.join("; ") : "no configured signal"} |`,
      `| Repository counts | ${repository.stars ?? "unknown"} stars · ${repository.watchers ?? "unknown"} watchers · ${repository.forks ?? "unknown"} forks · ${repository.open_issues ?? "unknown"} open issues/PRs |`,
    );
  } else if (repository?.output) {
    rows.push(`| Repository metadata | ${repository.output} |`);
  }

  if (homepage?.status === "pass") {
    rows.push(`| Homepage heuristics | ${homepage.signals?.length ? `⚠️ ${homepage.signals.join(", ")}` : "no configured signal"} |`);
  } else if (homepage?.output) {
    rows.push(`| Homepage inspection | ${homepage.output} |`);
  }

  return rows.join("\n");
}

function getIntakeStateFromQualityResult(baseResult, qualityResult) {
  if (!baseResult.valid) {
    return "requires-submitter-fixes";
  }

  if (qualityResult.failure_class === "submitter_fixes") {
    return "requires-submitter-fixes";
  }

  if (qualityResult.failure_class === "infra") {
    return "awaiting-review";
  }

  return qualityResult.overall_status === "pass" ? "ready-for-review" : "awaiting-review";
}

function buildMergedIntakeComment(baseResult, qualityResult, runId, owner, repo, qualityLogUrl) {
  if (!baseResult.valid) {
    return baseResult.commentBody;
  }

  const marker = baseResult.commentMarker ?? EXTERNAL_PLUGIN_INTAKE_COMMENT_MARKER;
  const qualitySection = buildQualityGatesCommentSection(qualityResult);
  const runLink = runId && owner && repo ? `_[View workflow run](https://github.com/${owner}/${repo}/actions/runs/${runId})_` : "";
  const logLink = /^https:\/\/github\.com\/[^/\s]+\/[^/\s]+\/actions\/runs\/\d+\/artifacts\/\d+$/.test(String(qualityLogUrl || ""))
    ? `_[Download full quality gate logs](${qualityLogUrl})_`
    : "";

  const intro =
    qualityResult.failure_class === "submitter_fixes"
      ? "## 🛑 External plugin intake failed (submitter fixes required)"
      : qualityResult.overall_status !== "pass"
        ? "## 🛑 External plugin intake failed (quality checks could not complete)"
        : "## ✅ External plugin intake passed";

  const statusLine =
    qualityResult.failure_class === "submitter_fixes"
      ? "This submission passed metadata validation, but quality gates found issues that must be fixed before it can move to maintainer review. Update the issue details or source plugin and then comment `/rerun-intake`."
      : qualityResult.overall_status !== "pass"
        ? "This submission passed metadata validation, but the automated quality checks did not complete successfully. A maintainer should rerun intake or use the explicit override command after review."
        : "This submission passed automated intake validation and quality checks and is ready for maintainer review.";

  return [
    marker,
    intro,
    "",
    statusLine,
    "",
    [runLink, logLink].filter(Boolean).join(" · "),
    "",
    `- **Plugin:** ${baseResult.plugin?.name ?? "unknown"}`,
    `- **Repository:** ${baseResult.plugin?.repository ?? "unknown"}`,
    baseResult.plugin?.source?.ref ? `- **Ref:** [\`${baseResult.plugin.source.ref.replaceAll('\`', '\\\`')}\`](https://github.com/${encodeRepoPath(baseResult.plugin.source.repo)}/tree/${encodeURIComponent(baseResult.plugin.source.ref).replaceAll("%2F", "/")})` : undefined,
    baseResult.plugin?.source?.sha ? `- **SHA:** [\`${baseResult.plugin.source.sha.replaceAll('\`', '\\\`')}\`](https://github.com/${encodeRepoPath(baseResult.plugin.source.repo)}/tree/${encodeURIComponent(baseResult.plugin.source.sha).replaceAll("%2F", "/")})` : undefined,
    "",
    buildReviewSignalsCommentSection(baseResult.reviewSignals, baseResult.plugin),
    "",
    qualitySection,
    "",
    "",
    "### Canonical external.json payload",
    "",
    "",
    "```json",
    JSON.stringify(baseResult.plugin ?? {}, null, 2),
    "```",
    baseResult.warnings?.length
      ? ["", "### Warnings", "", ...baseResult.warnings.map((warning) => `- ${warning}`)].join("\n")
      : "",
  ].join("\n");
}

export function applyQualityGateResult(baseEvaluation, qualityGateResult, runId, owner, repo, qualityLogUrl) {
  const baseResult = typeof baseEvaluation === "string" ? JSON.parse(baseEvaluation) : baseEvaluation;
  const qualityResult = normalizeQualityGateResult(
    typeof qualityGateResult === "string" ? JSON.parse(qualityGateResult) : qualityGateResult,
  );
  const intakeState = getIntakeStateFromQualityResult(baseResult, qualityResult);

  return {
    ...baseResult,
    qualityGates: qualityResult,
    intakeState,
    commentBody: buildMergedIntakeComment(baseResult, qualityResult, runId, owner, repo, qualityLogUrl),
  };
}

export async function evaluateExternalPluginIssue({ issue, token, runId, owner, repo } = {}) {
  const issueBody = issue?.body ?? "";
  const parsed = parseExternalPluginIssueBody(issueBody);
  const errors = [...parsed.errors];
  const warnings = [];
  let repositorySignals = { status: "not_run", output: "" };

  const localPluginNames = readLocalPluginNames();
  const { plugins: existingExternalPlugins } = readExternalPlugins({ policy: "marketplace" });
  const duplicateNames = [
    ...localPluginNames,
    ...existingExternalPlugins.map((plugin) => plugin.name).filter(Boolean),
  ];

  const validationResult = validateExternalPlugin(parsed.plugin, 0, { policy: "publicSubmission" });
  errors.push(...validationResult.errors.map(toSubmissionError));
  warnings.push(...validationResult.warnings.map(toSubmissionError));
  const isCanvasPlugin = hasCanvasKeyword(parsed.plugin);

  if (parsed.plugin?.name) {
    const matchingName = duplicateNames.find(
      (name) => String(name).toLowerCase() === String(parsed.plugin.name).toLowerCase(),
    );
    if (matchingName) {
      errors.push(`submission: plugin name "${parsed.plugin.name}" conflicts with existing plugin "${matchingName}"`);
    }
  }

  if (parsed.plugin?.source?.repo) {
    repositorySignals = await validateRemoteRepository(parsed.plugin.source.repo, parsed.plugin.source, errors, warnings, token);
  }
  const homepageSignals = await inspectHomepage(parsed.plugin?.homepage);
  const licenseSignals = errors.length === 0
    ? await inspectPluginLicense(parsed.plugin, token)
    : { output: "Manifest license inspection skipped (submission validation errors)." };
  const reviewSignals = { repository: repositorySignals, homepage: homepageSignals, license: licenseSignals };

  if (isCanvasPlugin) {
    await validateCanvasPluginMetadata(parsed.plugin, errors, warnings, token);
  }

  const dedupedErrors = [...new Set(errors)];
  const dedupedWarnings = [...new Set(warnings)];
  const valid = dedupedErrors.length === 0;
  const marker = EXTERNAL_PLUGIN_INTAKE_COMMENT_MARKER;
  const normalizedKeywords = parsed.plugin?.keywords?.length ? parsed.plugin.keywords.join(", ") : "_None provided_";
  const notes = parsed.additionalNotes ?? "_No additional notes provided._";
  const payload = parsed.plugin
    ? [
        "```json",
        JSON.stringify(parsed.plugin, null, 2),
        "```",
      ].join("\n")
    : "```json\n{}\n```";

  const runLink = runId && owner && repo ? `_[View workflow run](https://github.com/${owner}/${repo}/actions/runs/${runId})_` : "";

  const commentBody = valid
    ? [
        marker,
        "## ✅ External plugin intake passed",
        "",
        `This submission passed automated intake validation and is ready for maintainer review.`,
        "",
        `- **Plugin:** ${parsed.plugin.name}`,
        `- **Repository:** ${parsed.plugin.repository}`,
        parsed.plugin.source.ref ? `- **Ref:** [\`${parsed.plugin.source.ref.replaceAll('\`', '\\\`')}\`](https://github.com/${encodeRepoPath(parsed.plugin.source.repo)}/tree/${encodeURIComponent(parsed.plugin.source.ref).replaceAll("%2F", "/")})` : undefined,
        parsed.plugin.source.sha ? `- **SHA:** [\`${parsed.plugin.source.sha.replaceAll('\`', '\\\`')}\`](https://github.com/${encodeRepoPath(parsed.plugin.source.repo)}/tree/${encodeURIComponent(parsed.plugin.source.sha).replaceAll("%2F", "/")})` : undefined,
        `- **Keywords:** ${normalizedKeywords}`,
        "",
        buildReviewSignalsCommentSection(reviewSignals, parsed.plugin),
        "",
        "",
        "### Canonical external.json payload",
        "",
        "",
        payload,
        "",
        "### Reviewer notes",
        "",
        "",
        notes,
        dedupedWarnings.length > 0
          ? ["", "### Warnings", "", ...dedupedWarnings.map((warning) => `- ${warning}`)].join("\n")
          : "",
        runLink ? `\n${runLink}` : "",
      ].join("\n")
    : [
        marker,
        "## 🛑 External plugin intake failed (submitter fixes required)",
        "",
        "This submission did not pass automated intake validation and cannot move to maintainer review yet.",
        `Edit the issue form to address the fixes below. Intake reruns automatically when the issue is edited, or the issue author/maintainer can comment \`${RERUN_INTAKE_COMMAND}\` to re-run on demand.`,
        "",
        "### Required fixes",
        "",
        ...dedupedErrors.map((error) => `- ${error}`),
        buildReviewSignalsCommentSection(reviewSignals, parsed.plugin),
        dedupedWarnings.length > 0
          ? ["", "### Warnings", "", ...dedupedWarnings.map((warning) => `- ${warning}`)].join("\n")
          : "",
        runLink ? `\n${runLink}` : "",
      ].join("\n");

  return {
    valid,
    intakeState: valid ? "ready-for-review" : "requires-submitter-fixes",
    markerPresent: parsed.markerPresent,
    errors: dedupedErrors,
    warnings: dedupedWarnings,
    plugin: parsed.plugin,
    reviewSignals,
    isCanvasPlugin,
    commentBody,
    commentMarker: marker,
  };
}

const isCli = process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1]);

if (isCli) {
  const eventPath = process.argv[2];
  if (!eventPath) {
    console.error("Usage: node ./.github/scripts/external-plugins/external-plugin-intake.mjs <github-event.json> [runId] [owner] [repo]");
    process.exit(1);
  }

  const event = JSON.parse(fs.readFileSync(eventPath, "utf8"));
  const runId = process.argv[3];
  const owner = process.argv[4];
  const repo = process.argv[5];
  const result = await evaluateExternalPluginIssue({ issue: event.issue, token: process.env.GITHUB_TOKEN, runId, owner, repo });
  process.stdout.write(JSON.stringify(result));
}
