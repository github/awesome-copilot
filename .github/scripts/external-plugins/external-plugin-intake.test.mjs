import assert from "node:assert/strict";
import http from "node:http";
import { afterEach, test } from "node:test";
import {
  applyQualityGateResult,
  evaluateExternalPluginIssue,
  parseRequestFixesCommand,
  PinnedAddressDispatcher,
  validateCanvasPluginMetadata,
} from "./external-plugin-intake.mjs";

test("parseRequestFixesCommand keeps a multi-line reason", () => {
  assert.deepEqual(parseRequestFixesCommand("/request-fixes Pin a SHA.\n\n- Add a LICENSE"), {
    command: "/request-fixes",
    reason: "Pin a SHA.\n\n- Add a LICENSE",
  });
});

test("parseRequestFixesCommand reports a missing reason", () => {
  assert.deepEqual(parseRequestFixesCommand("  /request-fixes   "), { command: "/request-fixes", reason: undefined });
});

test("parseRequestFixesCommand only matches the command at the start", () => {
  assert.equal(parseRequestFixesCommand("please /request-fixes now"), undefined);
  assert.equal(parseRequestFixesCommand("/request-fixes-later x"), undefined);
  assert.equal(parseRequestFixesCommand("/approve"), undefined);
});

const REPO = "owner/repo";
const SHA = "0123456789abcdef0123456789abcdef01234567";
const PLUGIN_ROOT = "plugins/upgrade-agent";

const TREE_PLUGINS = "tree-plugins";
const TREE_UPGRADE_AGENT = "tree-upgrade-agent";
const TREE_EXTENSIONS = "tree-extensions";

const validBaseEvaluation = {
  valid: true,
  plugin: {
    name: "example-plugin",
    repository: "https://github.com/example/plugin",
    source: { repo: "example/plugin", ref: "v1.0.0" },
  },
  warnings: [],
};

test("applyQualityGateResult blocks spec failures and displays them as failures", () => {
  const result = applyQualityGateResult(validBaseEvaluation, {
    overall_status: "fail",
    failure_class: "submitter_fixes",
    spec_compliance_status: "fail",
    spec_compliance_output: "Agent Plugins v1.0.0 manifest errors",
    vally_lint_status: "pass",
    smoke_status: "pass",
  });

  assert.equal(result.intakeState, "requires-submitter-fixes");
  assert.match(result.commentBody, /intake failed \(submitter fixes required\)/);
  assert.match(result.commentBody, /\| spec compliance \| 🛑 fail \|/);
  assert.doesNotMatch(result.commentBody, /non-blocking|passed with spec warnings/);
});

test("applyQualityGateResult advances successful quality checks", () => {
  const result = applyQualityGateResult(validBaseEvaluation, {
    overall_status: "pass",
    failure_class: "none",
    spec_compliance_status: "pass",
    vally_lint_status: "pass",
    smoke_status: "pass",
  });

  assert.equal(result.intakeState, "ready-for-review");
  assert.match(result.commentBody, /intake passed/);
});

for (const quality of [undefined, {}, { overall_status: "not_run" }, {
  overall_status: "infra_error",
  failure_class: "infra",
  spec_compliance_status: "infra_error",
}]) {
  test(`applyQualityGateResult keeps incomplete checks awaiting review (${JSON.stringify(quality)})`, () => {
    const result = applyQualityGateResult(validBaseEvaluation, quality);
    assert.equal(result.intakeState, "awaiting-review");
    assert.match(result.commentBody, /quality checks could not complete/);
    assert.doesNotMatch(result.commentBody, /intake passed/);
  });
}

test("applyQualityGateResult links the full quality log artifact", () => {
  const artifactUrl = "https://github.com/github/awesome-copilot/actions/runs/123/artifacts/456";
  const result = applyQualityGateResult(
    {
      valid: true,
      plugin: {
        name: "example-plugin",
        repository: "https://github.com/example/plugin",
        source: { repo: "example/plugin", ref: "v1.0.0" },
      },
      warnings: [],
    },
    {
      overall_status: "fail",
      failure_class: "submitter_fixes",
      vally_lint_status: "fail",
      vally_lint_output: "...output truncated...",
    },
    123,
    "github",
    "awesome-copilot",
    artifactUrl,
  );

  assert.match(result.commentBody, /Download full quality gate logs/);
  assert.match(result.commentBody, new RegExp(artifactUrl.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
});

function fileNode(content) {
  return { type: "file", content: Buffer.from(content, "utf8").toString("base64") };
}

function treeEntry(path, type, sha) {
  return { path, type, mode: type === "tree" ? "040000" : "100644", sha: sha ?? "deadbeef" };
}

function treeResponse(entries, { truncated = false } = {}) {
  return { status: 200, data: { sha: "resolved", truncated, tree: entries } };
}

function decodeContentsPath(url) {
  const { pathname } = new URL(url);
  const afterContents = pathname.split("/contents/")[1] ?? "";
  return afterContents
    .split("/")
    .filter(Boolean)
    .map((segment) => decodeURIComponent(segment))
    .join("/");
}

function decodeTreeish(url) {
  const match = String(url).match(/\/git\/trees\/([^/?]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

async function withMockedFetch({ contents = {}, trees = {} }, run) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url) => {
    const requestUrl = String(url);
    let route;
    if (requestUrl.includes("/git/trees/")) {
      route = trees[decodeTreeish(requestUrl)] ?? { status: 404, data: {} };
    } else {
      route = contents[decodeContentsPath(requestUrl)] ?? { status: 404, data: {} };
    }
    return {
      ok: route.status >= 200 && route.status < 300,
      status: route.status,
      json: async () => route.data ?? {},
    };
  };

  try {
    return await run();
  } finally {
    globalThis.fetch = originalFetch;
  }
}

const canvasManifest = fileNode(
  JSON.stringify({
    name: "upgrade-agent",
    version: "1.0.0",
    description: "Canvas plugin",
    extensions: {
      "com.github.copilot": {
        logo: "assets/preview.png",
      },
    },
  }),
);

function baseContents(extra) {
  return {
    [`${PLUGIN_ROOT}/.github/plugin/plugin.json`]: { status: 200, data: canvasManifest },
    [`${PLUGIN_ROOT}/assets/preview.png`]: { status: 200, data: fileNode("binary") },
    ...extra,
  };
}

function manifestWithExtensions(extensions) {
  return fileNode(
    JSON.stringify({
      name: "upgrade-agent",
      version: "1.0.0",
      description: "Canvas plugin",
      extensions,
    }),
  );
}

// Wires up the directory-walk that resolves plugins/upgrade-agent/com.github.copilot to a tree
// SHA. `namespaceEntry` controls what the walk finds at the final ".../com.github.copilot" step,
// and `namespaceSubtree` is the recursive listing returned for that resolved tree SHA.
function buildTrees({ namespaceEntry, namespaceSubtree, overrides } = {}) {
  const trees = {
    [SHA]: treeResponse([treeEntry("plugins", "tree", TREE_PLUGINS)]),
    [TREE_PLUGINS]: treeResponse([treeEntry("upgrade-agent", "tree", TREE_UPGRADE_AGENT)]),
    [TREE_UPGRADE_AGENT]: treeResponse([
      namespaceEntry ?? treeEntry("com.github.copilot", "tree", TREE_EXTENSIONS),
    ]),
  };
  if (namespaceSubtree) {
    trees[TREE_EXTENSIONS] = namespaceSubtree;
  }
  return { ...trees, ...overrides };
}

function makePlugin() {
  return {
    name: "upgrade-agent",
    keywords: ["canvas"],
    source: { source: "github", repo: REPO, sha: SHA, path: PLUGIN_ROOT },
  };
}

async function runValidation({ contents, trees }) {
  const errors = [];
  const warnings = [];
  await withMockedFetch({ contents: baseContents(contents), trees }, () =>
    validateCanvasPluginMetadata(makePlugin(), errors, warnings, null),
  );
  return { errors, warnings };
}

test("validateCanvasPluginMetadata accepts a nested extension entry point", async () => {
  const { errors, warnings } = await runValidation({
    trees: buildTrees({
      namespaceSubtree: treeResponse([
        treeEntry("extensions", "tree"),
        treeEntry("extensions/modernize-dashboard", "tree"),
        treeEntry("extensions/modernize-dashboard/extension.mjs", "blob"),
      ]),
    }),
  });

  assert.deepEqual(errors, []);
  assert.deepEqual(warnings, []);
});

test("validateCanvasPluginMetadata accepts a 1.1 canvas manifest without legacy logo assets", async () => {
  const { errors, warnings } = await runValidation({
    contents: {
      [`${PLUGIN_ROOT}/.github/plugin/plugin.json`]: {
        status: 200,
        data: fileNode(JSON.stringify({
          $schema: "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json",
          name: "upgrade-agent",
          version: "1.0.0",
          description: "Canvas plugin",
          extensions: { "com.github.copilot": {} },
        })),
      },
      [`${PLUGIN_ROOT}/assets/preview.png`]: { status: 404 },
    },
    trees: buildTrees({
      namespaceSubtree: treeResponse([
        treeEntry("extensions", "tree"),
        treeEntry("extensions/modernize-dashboard", "tree"),
        treeEntry("extensions/modernize-dashboard/extension.mjs", "blob"),
      ]),
    }),
  });

  assert.deepEqual(errors, []);
  assert.deepEqual(warnings, []);
});

test("validateCanvasPluginMetadata rejects a manifest missing the com.github.copilot namespace", async () => {
  const { errors } = await runValidation({
    contents: {
      [`${PLUGIN_ROOT}/.github/plugin/plugin.json`]: {
        status: 200,
        data: manifestWithExtensions({}),
      },
    },
    trees: buildTrees({
      namespaceSubtree: treeResponse([
        treeEntry("extensions", "tree"),
        treeEntry("extensions/modernize-dashboard", "tree"),
        treeEntry("extensions/modernize-dashboard/extension.mjs", "blob"),
      ]),
    }),
  });

  assert.equal(
    errors.some((message) =>
      /must set "extensions\.com\.github\.copilot\.logo" to "assets\/preview\.png"/.test(message),
    ),
    true,
  );
});

test("validateCanvasPluginMetadata rejects a manifest with the wrong logo path", async () => {
  const { errors } = await runValidation({
    contents: {
      [`${PLUGIN_ROOT}/.github/plugin/plugin.json`]: {
        status: 200,
        data: manifestWithExtensions({ "com.github.copilot": { logo: "logo.png" } }),
      },
    },
    trees: buildTrees({
      namespaceSubtree: treeResponse([
        treeEntry("extensions", "tree"),
        treeEntry("extensions/modernize-dashboard", "tree"),
        treeEntry("extensions/modernize-dashboard/extension.mjs", "blob"),
      ]),
    }),
  });

  assert.equal(
    errors.some((message) =>
      /must set "logo" to "assets\/preview\.png" in "extensions\.com\.github\.copilot"/.test(message),
    ),
    true,
  );
});

test("validateCanvasPluginMetadata rejects an extension entry point outside the extensions directory", async () => {
  const { errors, warnings } = await runValidation({
    trees: buildTrees({
      namespaceSubtree: treeResponse([
        treeEntry("radius", "tree"),
        treeEntry("radius/extension.mjs", "blob"),
      ]),
    }),
  });

  assert.equal(
    errors.some((message) => /must include a canvas extension entry point/.test(message)),
    true,
  );
  assert.deepEqual(warnings, []);
});

test("validateCanvasPluginMetadata rejects a flat extension entry point", async () => {
  const { errors, warnings } = await runValidation({
    trees: buildTrees({
      namespaceSubtree: treeResponse([treeEntry("extension.mjs", "blob")]),
    }),
  });

  assert.equal(
    errors.some((message) => /must include a canvas extension entry point/.test(message)),
    true,
  );
  assert.deepEqual(warnings, []);
});

test("validateCanvasPluginMetadata rejects when no named extension entry point exists", async () => {
  const { errors } = await runValidation({
    trees: buildTrees({
      namespaceSubtree: treeResponse([
        treeEntry("modernize-dashboard", "tree"),
        treeEntry("modernize-dashboard/index.mjs", "blob"),
      ]),
    }),
  });

  assert.equal(
    errors.some((message) => /must include a canvas extension entry point/.test(message)),
    true,
  );
});

test("validateCanvasPluginMetadata rejects when the com.github.copilot directory is missing", async () => {
  const { errors } = await runValidation({
    trees: buildTrees({
      namespaceEntry: treeEntry("other-dir", "tree", "tree-other"),
    }),
  });

  assert.equal(
    errors.some((message) => /must include a "com\.github\.copilot" directory/.test(message)),
    true,
  );
});

test("validateCanvasPluginMetadata rejects when com.github.copilot is a file rather than a directory", async () => {
  const { errors } = await runValidation({
    trees: buildTrees({
      namespaceEntry: treeEntry("com.github.copilot", "blob", "blob-extensions"),
    }),
  });

  assert.equal(
    errors.some((message) => /"com\.github\.copilot" must be a directory/.test(message)),
    true,
  );
});

test("validateCanvasPluginMetadata rejects when a named extension.mjs is a directory", async () => {
  const { errors } = await runValidation({
    trees: buildTrees({
      namespaceSubtree: treeResponse([
        treeEntry("extensions", "tree"),
        treeEntry("extensions/modernize-dashboard", "tree"),
        treeEntry("extensions/modernize-dashboard/extension.mjs", "tree"),
        treeEntry("extensions/modernize-dashboard/extension.mjs/placeholder.txt", "blob"),
      ]),
    }),
  });

  assert.equal(
    errors.some((message) => /"com\.github\.copilot\/extensions\/<extension>\/extension\.mjs" must be a file/.test(message)),
    true,
  );
});

test("validateCanvasPluginMetadata surfaces an unverifiable result when the tree walk errors", async () => {
  const { errors, warnings } = await runValidation({
    trees: buildTrees({
      overrides: { [SHA]: { status: 500, data: {} } },
    }),
  });

  assert.deepEqual(errors, []);
  assert.equal(
    warnings.some((message) => /could not verify the canvas extension entry point/.test(message)),
    true,
  );
});

test("validateCanvasPluginMetadata treats a truncated walk level as unverifiable", async () => {
  const { errors, warnings } = await runValidation({
    trees: buildTrees({
      overrides: {
        [TREE_UPGRADE_AGENT]: treeResponse(
          [treeEntry("com.github.copilot", "tree", TREE_EXTENSIONS)],
          { truncated: true },
        ),
      },
    }),
  });

  assert.deepEqual(errors, []);
  assert.equal(
    warnings.some((message) => /could not verify the canvas extension entry point/.test(message)),
    true,
  );
});

test("validateCanvasPluginMetadata treats a truncated com.github.copilot subtree without an entry point as unverifiable", async () => {
  const { errors, warnings } = await runValidation({
    trees: buildTrees({
      namespaceSubtree: treeResponse([treeEntry("extensions", "tree")], { truncated: true }),
    }),
  });

  assert.deepEqual(errors, []);
  assert.equal(
    warnings.some((message) => /could not verify the canvas extension entry point/.test(message)),
    true,
  );
});

test("validateCanvasPluginMetadata accepts an entry point found within a truncated subtree", async () => {
  const { errors, warnings } = await runValidation({
    trees: buildTrees({
      namespaceSubtree: treeResponse(
        [
          treeEntry("extensions/modernize-dashboard", "tree"),
          treeEntry("extensions/modernize-dashboard/extension.mjs", "blob"),
        ],
        { truncated: true },
      ),
    }),
  });

  assert.deepEqual(errors, []);
  assert.deepEqual(warnings, []);
});

// ---------------------------------------------------------------------------
// ref/sha consistency tests (evaluateExternalPluginIssue)
// ---------------------------------------------------------------------------

const ORIGINAL_FETCH = global.fetch;
const INTAKE_REPO = "octo/example";
const RESOLVED_REF_SHA = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const PROVIDED_SHA = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";

afterEach(() => {
  global.fetch = ORIGINAL_FETCH;
});

function buildIssueBody({ ref, sha }) {
  return [
    "<!-- external-plugin-submission -->",
    "### Plugin name",
    "",
    "intake-ref-sha-consistency-test-plugin",
    "",
    "### Short description",
    "",
    "Test plugin for external intake validation.",
    "",
    "### GitHub repository",
    "",
    INTAKE_REPO,
    "",
    "### Plugin path inside the repository",
    "",
    "_No response_",
    "",
    "### Ref to review",
    "",
    ref,
    "",
    "### Commit SHA to review",
    "",
    sha,
    "",
    "### Version",
    "",
    "1.2.3",
    "",
    "### License identifier",
    "",
    "MIT",
    "",
    "### Author name",
    "",
    "Copilot Test",
    "",
    "### Author URL",
    "",
    "_No response_",
    "",
    "### Homepage URL",
    "",
    "_No response_",
    "",
    "### Keywords",
    "",
    "testing",
    "",
    "### Additional notes for reviewers",
    "",
    "_No response_",
    "",
    "### Submission checklist",
    "",
    "- [x] The plugin lives in a public GitHub repository.",
    "- [x] The ref and/or sha I provided is immutable (release tag and/or full 40-character commit SHA), not a branch.",
    "- [x] This submission follows this repository's contribution, security, and responsible AI policies.",
    "- [x] This plugin is not already listed in the Awesome Copilot marketplace.",
    "",
  ].join("\n");
}

function jsonResponse(payload, { status = 200, text } = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 404 ? "Not Found" : "OK",
    headers: new Map(),
    async json() {
      return payload;
    },
    async text() {
      return text ?? "";
    },
    body: text === undefined
      ? null
      : new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode(text));
          controller.close();
        },
      }),
  };
}

test("evaluateExternalPluginIssue surfaces repository and homepage review signals", async () => {
  installMockFetch();
  const githubFetch = global.fetch;
  global.fetch = async (url, options) => {
    if (String(url) === "https://example.com/pricing") {
      return jsonResponse({}, { text: "<html><body>Pricing · Book a demo · Start your free trial</body></html>" });
    }
    return githubFetch(url, options);
  };

  const issue = {
    body: buildIssueBody({ ref: "v1.2.3", sha: RESOLVED_REF_SHA }).replace(
      "### Homepage URL\n\n_No response_",
      "### Homepage URL\n\nhttps://example.com/pricing",
    ),
  };
  const result = await evaluateExternalPluginIssue({ issue });

  assert.equal(result.valid, true);
  assert.deepEqual(result.reviewSignals.homepage.signals, ["pricing", "sales", "trial"]);
  assert.match(result.commentBody, /3 watchers · 0 forks · 4 open issues\/PRs/);
  assert.match(result.commentBody, /### Reviewer signals/);
  assert.match(result.commentBody, /Homepage heuristics.*pricing, sales, trial/);
});

test("evaluateExternalPluginIssue rejects homepage URLs resolving to loopback", async () => {
  installMockFetch();
  const issue = {
    body: buildIssueBody({ ref: "v1.2.3", sha: RESOLVED_REF_SHA }).replace(
      "### Homepage URL\n\n_No response_",
      "### Homepage URL\n\nhttps://127.0.0.1/",
    ),
  };

  const result = await evaluateExternalPluginIssue({ issue });

  assert.equal(result.valid, true);
  assert.match(result.reviewSignals.homepage.output, /non-public address/);
});

test("homepage inspection limits streamed content to 512 KB", async () => {
  installMockFetch();
  const homepage = `${"a".repeat(512_000)} pricing`;
  const githubFetch = global.fetch;
  global.fetch = async (url, options) => {
    if (String(url) === "https://example.com/large") {
      return jsonResponse({}, { text: homepage });
    }
    return githubFetch(url, options);
  };
  const issue = {
    body: buildIssueBody({ ref: "v1.2.3", sha: RESOLVED_REF_SHA }).replace(
      "### Homepage URL\n\n_No response_",
      "### Homepage URL\n\nhttps://example.com/large",
    ),
  };

  const result = await evaluateExternalPluginIssue({ issue });

  assert.equal(result.valid, true);
  assert.deepEqual(result.reviewSignals.homepage.signals, []);
});

test("pinned homepage dispatcher connects to the validated address and preserves Host", async () => {
  let receivedHost;
  const server = http.createServer((request, response) => {
    receivedHost = request.headers.host;
    response.end("pinned");
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const port = server.address().port;
  const url = new URL(`http://example.com:${port}/homepage`);

  try {
    const response = await fetch(url, {
      dispatcher: new PinnedAddressDispatcher(url, { address: "127.0.0.1", family: 4 }),
    });
    assert.equal(response.status, 200);
    assert.equal(await response.text(), "pinned");
    assert.equal(receivedHost, `example.com:${port}`);
  } finally {
    server.close();
  }
});

function installMockFetch({
  repositoryOwner = { type: "User", login: "octo" },
  repositoryStatus = 200,
  repositoryLicense = { spdx_id: "MIT", name: "MIT License" },
  manifestLicense = "MIT",
  manifestStatus = 200,
  manifestContent,
  manifestPath = "plugin.json",
} = {}) {
  global.fetch = async (url) => {
    const requestUrl = String(url);
    if (requestUrl === `https://api.github.com/repos/${INTAKE_REPO}`) {
      return jsonResponse({
        owner: repositoryOwner,
        private: false,
        archived: false,
        created_at: new Date().toISOString(),
        stargazers_count: 0,
        subscribers_count: 3,
        forks_count: 0,
        open_issues_count: 4,
        license: repositoryLicense,
      }, { status: repositoryStatus });
    }

    if (new URL(requestUrl).pathname.endsWith(`/contents/${manifestPath}`)) {
      return jsonResponse(fileNode(manifestContent ?? JSON.stringify({ license: manifestLicense })), { status: manifestStatus });
    }

    if (
      requestUrl === `https://api.github.com/repos/${INTAKE_REPO}/git/commits/${PROVIDED_SHA}` ||
      requestUrl === `https://api.github.com/repos/${INTAKE_REPO}/git/commits/${RESOLVED_REF_SHA}`
    ) {
      const sha = requestUrl.endsWith(RESOLVED_REF_SHA) ? RESOLVED_REF_SHA : PROVIDED_SHA;
      return jsonResponse({ sha });
    }

    if (requestUrl === `https://api.github.com/repos/${INTAKE_REPO}/git/ref/tags/v1.2.3`) {
      return jsonResponse({ object: { type: "tag", sha: "cccccccccccccccccccccccccccccccccccccccc" } });
    }

    if (requestUrl === `https://api.github.com/repos/${INTAKE_REPO}/commits/v1.2.3`) {
      return jsonResponse({ sha: RESOLVED_REF_SHA });
    }

    return jsonResponse({}, { status: 404 });
  };
}

for (const [license, notice] of [
  ["MIT", false],
  ["MIT OR Apache-2.0", false],
  ["GPL-2.0-only WITH Classpath-exception-2.0", false],
  ["FSL-1.1-MIT", true],
  ["Custom commercial restrictions", true],
  ["LicenseRef-Commercial", true],
  ["CC-BY-4.0", true],
  ["MIT OR CC-BY-4.0", true],
  ["WTFPL", true],
]) {
  test(`license reviewer signal is non-blocking for ${license}`, async () => {
    installMockFetch({ manifestLicense: license, repositoryLicense: { spdx_id: license } });
    const result = await evaluateExternalPluginIssue({
      issue: { body: buildIssueBody({ sha: PROVIDED_SHA }).replace("### License identifier\n\nMIT", `### License identifier\n\n${license}`) },
    });
    assert.equal(result.valid, true);
    assert.deepEqual(result.errors, []);
    assert.equal(result.reviewSignals.license.manifest, license);
    const merged = applyQualityGateResult(result, { overall_status: "pass", failure_class: "none" });
    assert.equal(merged.intakeState, "ready-for-review");
    for (const body of [result.commentBody, merged.commentBody]) {
      const row = body.split("\n").find((line) => line.startsWith("| License |"));
      assert.ok(row.includes(`Manifest: \`${license}\``));
      assert.ok(row.includes(`GitHub repository: \`${license}\``));
      assert.equal(row.includes("Non-OSI or unrecognised SPDX"), notice);
      assert.doesNotMatch(row, /License mismatch/);
    }
  });
}

test("license signal shows manifest, submission and repository mismatches", async () => {
  installMockFetch({ manifestLicense: "FSL-1.1-MIT", repositoryLicense: { spdx_id: "Apache-2.0" } });
  const result = await evaluateExternalPluginIssue({ issue: { body: buildIssueBody({ sha: PROVIDED_SHA }) } });
  const merged = applyQualityGateResult(result, { overall_status: "pass" });
  assert.equal(merged.intakeState, "ready-for-review");
  for (const body of [result.commentBody, merged.commentBody]) {
    assert.match(body, /\| License \| Manifest: `FSL-1.1-MIT`.*Submission: `MIT`.*GitHub repository: `Apache-2.0`.*License mismatch \(non-blocking\)/);
  }
});

test("license inspection prefers the root manifest over legacy manifests", async () => {
  installMockFetch({ manifestLicense: "FSL-1.1-MIT" });
  const githubFetch = global.fetch;
  global.fetch = async (url) => {
    if (String(url).includes("/contents/.github/plugin/plugin.json")) {
      return jsonResponse(fileNode(JSON.stringify({ license: "MIT" })));
    }
    return githubFetch(url);
  };
  const result = await evaluateExternalPluginIssue({ issue: { body: buildIssueBody({ sha: PROVIDED_SHA }) } });
  assert.equal(result.reviewSignals.license.manifest, "FSL-1.1-MIT");
});

test("reviewer signals show policy links from an Agent Plugins 1.1 manifest", async () => {
  installMockFetch({
    manifestContent: JSON.stringify({
      $schema: "https://agent-plugins.org/schemas/1.1.0/plugin.schema.json",
      name: "example",
      license: "MIT",
      privacyPolicyUrl: "https://example.com/privacy?from=plugin",
      termsOfServiceUrl: "javascript:alert(1)",
    }),
  });
  const result = await evaluateExternalPluginIssue({
    issue: { body: buildIssueBody({ sha: PROVIDED_SHA }) },
  });

  assert.equal(result.valid, true);
  assert.equal(
    result.reviewSignals.license.privacyPolicyUrl,
    "https://example.com/privacy?from=plugin",
  );
  assert.equal(result.reviewSignals.license.termsOfServiceUrl, "javascript:alert(1)");
  assert.match(result.commentBody, /\[Privacy policy\]\(<https:\/\/example\.com\/privacy\?from=plugin>\)/);
  assert.match(result.commentBody, /Terms of service: `javascript:alert\(1\)`/);
});

test("license inspection supports legacy manifests and the submitted plugin path at its pinned SHA", async () => {
  installMockFetch();
  const githubFetch = global.fetch;
  const requests = [];
  global.fetch = async (url) => {
    requests.push(String(url));
    if (new URL(url).pathname.endsWith("/contents/plugins/example/.plugin/plugin.json")) {
      return jsonResponse(fileNode(JSON.stringify({ license: "Apache-2.0" })));
    }
    return githubFetch(url);
  };
  const result = await evaluateExternalPluginIssue({
    issue: { body: buildIssueBody({ sha: PROVIDED_SHA }).replace("### Plugin path inside the repository\n\n_No response_", "### Plugin path inside the repository\n\nplugins/example") },
  });
  assert.equal(result.reviewSignals.license.manifest, "Apache-2.0");
  assert.ok(requests.includes(`https://api.github.com/repos/${INTAKE_REPO}/contents/plugins/example/.plugin/plugin.json?ref=${PROVIDED_SHA}`));
});

test("GitHub NOASSERTION license uses its detected name and flags it", async () => {
  installMockFetch({ repositoryLicense: { spdx_id: "NOASSERTION", name: "Other" } });
  const result = await evaluateExternalPluginIssue({ issue: { body: buildIssueBody({ sha: PROVIDED_SHA }) } });
  assert.equal(result.valid, true);
  assert.match(result.commentBody, /GitHub repository: `Other` \*\*⚠️ Non-OSI or unrecognised SPDX/);
});

for (const [options, expected] of [
  [{ manifestLicense: null, repositoryLicense: null }, /Manifest license not specified.*GitHub repository license not detected/],
  [{ manifestStatus: 404 }, /Manifest license unavailable \(manifest not found\)/],
  [{ manifestStatus: 503 }, /Manifest license unavailable \(HTTP 503\)/],
  [{ manifestContent: "not JSON" }, /Manifest license unavailable \(invalid manifest JSON\)/],
]) {
  test(`license inspection failures remain informational (${JSON.stringify(options)})`, async () => {
    installMockFetch(options);
    const result = await evaluateExternalPluginIssue({ issue: { body: buildIssueBody({ sha: PROVIDED_SHA }) } });
    assert.equal(result.valid, true);
    const merged = applyQualityGateResult(result, { overall_status: "pass" });
    assert.equal(merged.intakeState, "ready-for-review");
    assert.match(merged.commentBody, expected);
    assert.match(merged.commentBody, /Submission: `MIT`/);
  });
}

test("license signal keeps untrusted pipes, newlines and backticks inside the table cell", async () => {
  const license = "Custom` |\ncommercial";
  installMockFetch({ manifestLicense: license });
  const result = await evaluateExternalPluginIssue({ issue: { body: buildIssueBody({ sha: PROVIDED_SHA }) } });
  const row = result.commentBody.split("\n").find((line) => line.startsWith("| License |"));
  assert.match(row, /Manifest: ``Custom` &#124; commercial``/);
  assert.equal(row.split("|").length, 4);
  assert.equal(result.valid, true);
});

for (const [type, login, expectedLabel] of [
  ["Organization", "github", "first party"],
  ["Organization", "Microsoft", "first party"],
  ["Organization", "MICROSOFT", "first party"],
  ["Organization", "GitHub", "first party"],
  ["Organization", "Azure", "first party"],
  ["Organization", "azure", "first party"],
  ["Organization", "dotnet", "first party"],
  ["Organization", "DotNet", "first party"],
  ["Organization", "MicrosoftDocs", "first party"],
  ["Organization", "microsoftdocs", "first party"],
  ["Organization", "microsoftgraph", "first party"],
  ["Organization", "MicrosoftGraph", "first party"],
  ["Organization", "vendor", "third party"],
  ["Organization", "github-vendor", "third party"],
  ["User", "microsoft", null],
  ["User", "octo", null],
]) {
  test(`evaluateExternalPluginIssue classifies ${type} owner ${login}`, async () => {
    installMockFetch({ repositoryOwner: { type, login } });
    const result = await evaluateExternalPluginIssue({
      issue: { body: buildIssueBody({ sha: PROVIDED_SHA }) },
    });

    assert.equal(result.valid, true);
    assert.equal(result.reviewSignals.repository.ownershipLabel, expectedLabel);
    const mergedResult = applyQualityGateResult(result, { overall_status: "pass" });
    assert.equal(mergedResult.reviewSignals.repository.ownershipLabel, expectedLabel);
    const expectedNote = {
      "first party": "| Repository owner | Organization-owned (first party: Microsoft/GitHub organization) |",
      "third party": "| Repository owner | Organization-owned (third party) |",
    }[expectedLabel];
    for (const body of [result.commentBody, mergedResult.commentBody]) {
      if (expectedNote) {
        assert.ok(body.includes(expectedNote), `expected ownership note in:\n${body}`);
      } else {
        assert.doesNotMatch(body, /Repository owner/);
      }
    }
  });
}

for (const status of [404, 503]) {
  test(`evaluateExternalPluginIssue does not classify unavailable repository metadata (${status})`, async () => {
    installMockFetch({ repositoryStatus: status });
    const result = await evaluateExternalPluginIssue({
      issue: { body: buildIssueBody({ sha: PROVIDED_SHA }) },
    });

    assert.equal(result.reviewSignals.repository.ownershipLabel, undefined);
    if (status === 404) {
      assert.match(result.errors.join("\n"), /was not found/);
    } else {
      assert.match(result.warnings.join("\n"), /could not verify GitHub repository/);
    }
  });
}

test("evaluateExternalPluginIssue classifies ownership even when the submission has no release locator", async () => {
  installMockFetch({ repositoryOwner: { type: "Organization", login: "github" } });
  const result = await evaluateExternalPluginIssue({
    issue: { body: buildIssueBody({}) },
  });

  assert.equal(result.valid, false);
  assert.equal(result.reviewSignals.repository.ownershipLabel, "first party");
  assert.match(result.commentBody, /\| Repository owner \| Organization-owned \(first party/);
});

test("evaluateExternalPluginIssue fails when ref and sha resolve to different commits", async () => {
  installMockFetch();
  const issue = { body: buildIssueBody({ ref: "v1.2.3", sha: PROVIDED_SHA }) };

  const result = await evaluateExternalPluginIssue({ issue });

  assert.equal(result.valid, false);
  assert.match(
    result.commentBody,
    /must reference the same commit \(ref "v1\.2\.3" resolves to "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", sha is "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"\)/,
  );
});

test("evaluateExternalPluginIssue passes when ref and sha resolve to the same commit", async () => {
  installMockFetch();
  const issue = { body: buildIssueBody({ ref: "v1.2.3", sha: RESOLVED_REF_SHA }) };

  const result = await evaluateExternalPluginIssue({ issue });

  assert.equal(result.valid, true);
  assert.equal(
    result.errors.some((error) => error.includes("must reference the same commit")),
    false,
  );
});
