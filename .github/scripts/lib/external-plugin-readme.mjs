const README_NAMES = ["README.md", "readme.md", "Readme.md"];
const MAX_README_BYTES = 512 * 1024;
const MAX_PLUGIN_JSON_BYTES = 128 * 1024;
const PLUGIN_ICON_NAMES = ["icon.png", "icon.jpg", "icon.jpeg", "icon.webp", "icon.gif"];
const LEGACY_ICON_EXTENSIONS = new Set([".png", ".jpg", ".jpeg", ".webp", ".gif"]);
const LEGACY_PLUGIN_JSON_PATHS = [".github/plugin/plugin.json", ".plugin/plugin.json"];

function externalSourceContext(source, kind) {
  if (source?.source !== "github") return null;
  const { repo, path: pluginPath = "", sha, ref } = source;
  const revision = sha || ref || "HEAD";
  const folder = pluginPath === "/" ? "" : pluginPath;
  if (
    typeof repo !== "string" ||
    !/^[A-Za-z0-9_-][A-Za-z0-9._-]*\/[A-Za-z0-9_-][A-Za-z0-9._-]*$/.test(repo) ||
    typeof revision !== "string" ||
    !revision.trim() ||
    revision.split("/").some((part) => part === "." || part === "..") ||
    /[\x00-\x1f\x7f]/.test(revision) ||
    typeof folder !== "string" ||
    folder.includes("//") ||
    folder.endsWith("/") ||
    folder.split("/").some((part) => part === "." || part === "..") ||
    /[\\?#]/.test(folder) ||
    folder.startsWith("/")
  ) {
    throw new Error(`Invalid GitHub source for external plugin ${kind}`);
  }

  const locator = encodeURIComponent(revision);
  return {
    repo,
    revision,
    folder,
    locator,
    rawUrl(filePath) {
      const file = filePath.split("/").map(encodeURIComponent).join("/");
      return `https://raw.githubusercontent.com/${repo}/${locator}/${file}`;
    },
  };
}

async function readBoundedText(response, maxBytes, label) {
  if (Number(response.headers.get("content-length")) > maxBytes) {
    await response.body?.cancel();
    throw new Error(`${label} exceeds ${maxBytes} bytes`);
  }
  const chunks = [];
  let bytes = 0;
  if (response.body) {
    for await (const chunk of response.body) {
      bytes += chunk.byteLength;
      if (bytes > maxBytes) {
        await response.body.cancel();
        throw new Error(`${label} exceeds ${maxBytes} bytes`);
      }
      chunks.push(chunk);
    }
  }
  return Buffer.concat(chunks).toString("utf8");
}

/**
 * Fetch documentation only from GitHub's raw-content host. Follow the listing's
 * revision rather than silently showing documentation for a different release.
 */
export async function fetchExternalPluginReadme(
  source,
  { fetchImpl = fetch, warn = console.warn } = {},
) {
  if (source?.source !== "github") return null;
  try {
    const context = externalSourceContext(source, "README");
    const { repo, revision, locator, folder } = context;
    const roots = folder ? [folder, ""] : [""];
    for (const root of roots) {
      for (const name of README_NAMES) {
        const file = [...(root ? root.split("/") : []), name]
          .map(encodeURIComponent).join("/");
        const rawUrl = `https://raw.githubusercontent.com/${repo}/${locator}/${file}`;
        const response = await fetchImpl(rawUrl, {
          signal: AbortSignal.timeout(10_000),
          redirect: "error",
        });
        if (response.status === 404) {
          await response.body?.cancel();
          continue;
        }
        if (!response.ok) {
          await response.body?.cancel();
          throw new Error(`HTTP ${response.status} for ${rawUrl}`);
        }
        const markdown = await readBoundedText(response, MAX_README_BYTES, `README ${rawUrl}`);
        if (!markdown.trim()) throw new Error(`Empty README: ${rawUrl}`);
        return {
          markdown,
          sourceUrl: `https://github.com/${repo}/blob/${locator}/${file}`,
          rawUrl,
        };
      }
    }
    const sourceRevision = source.sha || source.ref || "HEAD";
    warn(`[external-plugin-readme] No Markdown README found for ${source.repo} at ${sourceRevision}${source.path ? ` (${source.path})` : ""}`);
  } catch (error) {
    const sourceRevision = source.sha || source.ref || "HEAD";
    warn(`[external-plugin-readme] Could not load ${source.repo} at ${sourceRevision}: ${error.message}`);
  }
  return null;
}

function safeImagePath(value) {
  if (
    typeof value !== "string" ||
    value.startsWith("/") ||
    /[\\?#\x00-\x1f\x7f]/.test(value)
  ) {
    return false;
  }
  const segments = value.split("/");
  return segments.every((segment) => segment && segment !== "." && segment !== "..") &&
    LEGACY_ICON_EXTENSIONS.has(value.slice(value.lastIndexOf(".")).toLowerCase());
}

async function remoteFileExists(context, filePath, fetchImpl) {
  const url = context.rawUrl(filePath);
  const response = await fetchImpl(url, {
    method: "HEAD",
    signal: AbortSignal.timeout(10_000),
    redirect: "error",
  });
  await response.body?.cancel();
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`HTTP ${response.status} for ${url}`);
  return url;
}

/**
 * Load only metadata defined by the manifest's schema version. 1.1 icons are
 * optional root assets; the legacy logo field remains a 1.0-only fallback.
 */
export async function fetchExternalPluginMetadata(
  source,
  { fetchImpl = fetch, warn = console.warn } = {},
) {
  if (source?.source !== "github") return null;
  try {
    const context = externalSourceContext(source, "metadata");
    const manifestPaths = [
      [context.folder, "plugin.json"].filter(Boolean).join("/"),
      ...LEGACY_PLUGIN_JSON_PATHS.map((file) => [context.folder, file].filter(Boolean).join("/")),
    ];
    let manifest;
    for (const manifestPath of manifestPaths) {
      const manifestUrl = context.rawUrl(manifestPath);
      const response = await fetchImpl(manifestUrl, {
        signal: AbortSignal.timeout(10_000),
        redirect: "error",
      });
      if (response.status === 404) {
        await response.body?.cancel();
        continue;
      }
      if (!response.ok) {
        await response.body?.cancel();
        throw new Error(`HTTP ${response.status} for ${manifestUrl}`);
      }
      const text = await readBoundedText(response, MAX_PLUGIN_JSON_BYTES, `plugin.json ${manifestUrl}`);
      manifest = JSON.parse(text);
      if (!manifest || typeof manifest !== "object" || Array.isArray(manifest)) {
        throw new Error(`Invalid plugin.json object at ${manifestUrl}`);
      }
      break;
    }
    if (!manifest) return null;

    const metadata = {};
    if (manifest.$schema === "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json") {
      if (typeof manifest.displayName === "string" && manifest.displayName.trim()) {
        metadata.displayName = manifest.displayName.trim();
      }
      if (typeof manifest.privacyPolicyUrl === "string" && manifest.privacyPolicyUrl.trim()) {
        metadata.privacyPolicyUrl = manifest.privacyPolicyUrl.trim();
      }
      if (typeof manifest.termsOfServiceUrl === "string" && manifest.termsOfServiceUrl.trim()) {
        metadata.termsOfServiceUrl = manifest.termsOfServiceUrl.trim();
      }
      for (const iconName of PLUGIN_ICON_NAMES) {
        try {
          const iconUrl = await remoteFileExists(
            context,
            [context.folder, "assets", iconName].filter(Boolean).join("/"),
            fetchImpl,
          );
          if (iconUrl) {
            metadata.iconUrl = iconUrl;
            break;
          }
        } catch (error) {
          warn(`[external-plugin-metadata] Could not verify optional icon for ${source.repo}: ${error.message}`);
          break;
        }
      }
    } else if (
      !manifest.$schema ||
      manifest.$schema === "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    ) {
      const legacyLogo = manifest.extensions?.["com.github.copilot"]?.logo;
      if (typeof legacyLogo === "string" && /^https?:\/\//i.test(legacyLogo)) {
        try {
          const url = new URL(legacyLogo);
          if (!url.username && !url.password) metadata.iconUrl = url.href;
        } catch {
          // Invalid legacy URLs are ignored.
        }
      } else if (safeImagePath(legacyLogo)) {
        metadata.iconUrl = await remoteFileExists(
          context,
          [context.folder, legacyLogo].filter(Boolean).join("/"),
          fetchImpl,
        );
      }
    }
    return metadata;
  } catch (error) {
    warn(`[external-plugin-metadata] Could not load ${source.repo} metadata: ${error.message}`);
    return null;
  }
}

export async function loadExternalPluginReadmes(plugins) {
  const external = plugins.filter((plugin) => plugin.external);
  let next = 0;
  await Promise.all(Array.from({ length: Math.min(6, external.length) }, async () => {
    while (next < external.length) {
      const plugin = external[next++];
      plugin.readme = await fetchExternalPluginReadme(plugin.source);
      const metadata = await fetchExternalPluginMetadata(plugin.source);
      if (metadata) {
        const { displayName, ...catalogFields } = metadata;
        Object.assign(plugin, catalogFields);
        if (displayName) {
          plugin.name = displayName;
          plugin.searchText = `${plugin.searchText || ""} ${displayName}`.toLowerCase();
        }
      }
    }
  }));
}
