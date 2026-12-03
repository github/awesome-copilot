// After npm run website:build: node --test website/scripts/catalog-search-browser.test.mjs
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import { extname, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = fileURLToPath(new URL("../dist/", import.meta.url));
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml" };
let server;
let browser;
let base;

const catalogs = {
  agents: {
    route: "agent",
    metadata: (item) => [item.model].flat(Infinity).filter((value) => typeof value === "string").concat(item.tools ?? []),
  },
  instructions: {
    route: "instruction",
    metadata: (item) => [...item.applyToPatterns, ...item.extensions],
  },
  skills: {
    route: "skill",
    metadata: (item) => item.files.map((file) => file.name),
  },
  plugins: {
    route: "plugin",
    metadata: (item) => [...(item.tags ?? []), item.author?.name],
  },
  extensions: {
    route: "extension",
    metadata: (item) => [...(item.keywords ?? []), item.author?.name],
  },
};

function fields(item, metadata) {
  return [item.title ?? item.name, item.id, item.description, ...metadata(item)];
}

function matches(item, metadata, query) {
  const term = query.trim().toLowerCase();
  return !term || fields(item, metadata).some((field) => field?.toLowerCase().includes(term));
}

before(async () => {
  server = createServer(async (request, response) => {
    try {
      let path = resolve(root, `.${decodeURIComponent(new URL(request.url, "http://localhost").pathname)}`);
      if (path !== resolve(root) && !path.startsWith(`${resolve(root)}${sep}`)) {
        response.writeHead(403).end();
        return;
      }
      if ((await stat(path)).isDirectory()) path = resolve(path, "index.html");
      response.setHeader("Content-Type", types[extname(path)] || "application/octet-stream");
      response.end(await readFile(path));
    } catch (error) {
      response.writeHead(error.code === "ENOENT" ? 404 : 500).end(String(error));
    }
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  base = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch({ headless: true });
});

after(async () => {
  await browser?.close();
  if (server) await new Promise((done) => server.close(done));
});

for (const [category, config] of Object.entries(catalogs)) {
  test(`${category} catalog searches the full collection and its metadata`, async () => {
    const data = JSON.parse(await readFile(new URL(`../public/data/${category}.json`, import.meta.url)));
    const items = data.items;
    const sorted = [...items].sort((a, b) => (a.title ?? a.name).localeCompare(b.title ?? b.name));
    const target = sorted.slice(6).find((item) =>
      items.filter((other) => matches(other, config.metadata, item.id)).length <= 6,
    );
    assert.ok(target, `${category} needs a uniquely searchable item beyond page one`);
    const metadataTarget = items.flatMap((item) => config.metadata(item).map((value) => ({ item, value })))
      .find(({ item, value }) =>
        value && ![item.title ?? item.name, item.id, item.description]
          .some((field) => field?.toLowerCase().includes(value.toLowerCase())) &&
        items.filter((other) => matches(other, config.metadata, value)).length <= 6,
      );
    assert.ok(metadataTarget, `${category} needs independently searchable metadata`);

    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    try {
      await page.goto(`${base}/${category}/`);
      const input = page.getByRole("searchbox", { name: `Search ${category} catalog` });
      await input.waitFor();
      await page.waitForFunction(() => [...document.querySelectorAll('astro-island[client="load"]')]
        .every((island) => !island.hasAttribute("ssr")));
      const catalog = page.locator("#catalog");
      const status = catalog.getByRole("status");
      const detail = (item) => catalog.locator(`a[href="/${config.route}/${encodeURIComponent(item.id)}/"]`).first();
      assert.equal(await status.textContent(), `${items.length} ${category} results`);
      assert.equal(await detail(target).count(), 0);

      await input.fill(`  ${target.id.toUpperCase()}  `);
      await detail(target).waitFor();
      assert.equal(await status.textContent(), `${items.filter((item) => matches(item, config.metadata, target.id)).length} ${category} ${items.filter((item) => matches(item, config.metadata, target.id)).length === 1 ? "result" : "results"}`);
      assert.equal(await input.evaluate((element) => element === document.activeElement), true);

      await input.fill(metadataTarget.value);
      await detail(metadataTarget.item).waitFor();
      await input.fill("no-such-catalog-result-938472");
      await catalog.getByText(`No ${category} match your search and filters.`).waitFor();
      assert.equal(await status.textContent(), `0 ${category} results`);
      await catalog.getByRole("button", { name: `Clear ${category} search` }).click();
      assert.equal(await input.inputValue(), "");
      assert.equal(await status.textContent(), `${items.length} ${category} results`);
      assert.equal(await input.evaluate((element) => element === document.activeElement), true);
    } finally {
      await page.close();
    }
  });
}

test("search combines with facets and preserves sort and page size", async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  try {
    await page.goto(`${base}/skills/`);
    const catalog = page.locator("#catalog");
    const input = page.getByRole("searchbox", { name: "Search skills catalog" });
    await page.waitForFunction(() => [...document.querySelectorAll('astro-island[client="load"]')]
      .every((island) => !island.hasAttribute("ssr")));
    await page.getByLabel("Sort skills").click();
    await page.getByRole("menuitemradio", { name: "Recently updated" }).click();
    await page.getByLabel("Resource page size: 6 (Skills per page)").click();
    await page.getByRole("menu", { name: "Skills per page" }).getByRole("menuitemradio", { name: "20" }).click();
    await input.fill("skill");
    const before = Number((await catalog.getByRole("status").textContent()).split(" ")[0]);
    await catalog.getByText("Includes assets", { exact: true }).click();
    const after = Number((await catalog.getByRole("status").textContent()).split(" ")[0]);
    assert.ok(after > 0 && after < before);
    await catalog.getByRole("button", { name: /Clear all/ }).click();
    assert.equal(await input.inputValue(), "skill");
    assert.equal(Number((await catalog.getByRole("status").textContent()).split(" ")[0]), before);
    assert.match(await page.getByLabel("Sort skills").textContent(), /Recently updated/);
    assert.ok(await page.getByLabel("Resource page size: 20 (Skills per page)").isVisible());
  } finally {
    await page.close();
  }
});

test("a new search resets pagination without moving focus", async () => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, reducedMotion: "reduce" });
  try {
    await page.goto(`${base}/agents/`);
    await page.waitForFunction(() => [...document.querySelectorAll('astro-island[client="load"]')]
      .every((island) => !island.hasAttribute("ssr")));
    const pagination = page.getByRole("navigation", { name: "Pagination" });
    await pagination.getByRole("button", { name: "Page 2", exact: true }).click();
    assert.equal(await pagination.getByRole("button", { name: "Page 2", exact: true }).getAttribute("aria-current"), "page");
    const input = page.getByRole("searchbox", { name: "Search agents catalog" });
    await input.fill("agent");
    assert.equal(await pagination.getByRole("button", { name: "Page 1", exact: true }).getAttribute("aria-current"), "page");
    assert.equal(await input.evaluate((element) => element === document.activeElement), true);
  } finally {
    await page.close();
  }
});

for (const colorScheme of ["light", "dark"]) {
  test(`catalog search fits and remains usable on mobile in ${colorScheme} mode`, async () => {
    const page = await browser.newPage({ colorScheme, viewport: { width: 375, height: 812 } });
    try {
      await page.goto(`${base}/extensions/`);
      const input = page.getByRole("searchbox", { name: "Search extensions catalog" });
      await page.waitForFunction(() => [...document.querySelectorAll('astro-island[client="load"]')]
        .every((island) => !island.hasAttribute("ssr")));
      const box = await input.boundingBox();
      assert.ok(box && box.x >= 0 && box.x + box.width <= 375);
      await input.fill("canvas");
      assert.ok(Number((await page.locator("#catalog").getByRole("status").textContent()).split(" ")[0]) > 0);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
    } finally {
      await page.close();
    }
  });
}
