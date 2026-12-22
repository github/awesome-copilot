---
name: nstdata-docs-export
description: Export documentation sites and help centers to Markdown using Nstdata Crawl MCP, with an offline index and source manifest.
license: MIT
---

# Nstdata Docs Export

Deliver one readable Markdown file per retrieved article, an offline index, and a manifest connecting every export decision to its source. Preserve the article language and formatting. A request such as “Export the refunds section of this help center for our support team” should produce files.

## Select the pages

Use the connected Nstdata Crawl MCP for live retrieval. If the connection is unavailable, follow the [Copilot setup guide](https://github.com/nstdata-ai/nstdata-mcp-server/blob/main/docs/vscode-crawl.md#github-copilot) and resume when connected. Crawl requests use credits from the authorized workspace. The bundled Python writer only formats data already retrieved through MCP.

Infer the seed URL, allowed hosts, section, language/version, destination and any page limit from the request. Use the given list if the user names individual articles. For a section, choose an explicit page bound consistent with the requested scope; if an entire site's size or cost is unclear, establish the budget before starting it. Use a fresh export folder.

Find the connected [Nstdata Crawl MCP tools](https://docs.nstdata.io/docs/mcp-server/tools) by their registered names (prefixes vary). For a section, submit one `nstdata_crawl_start` with the seed, `formats: ["markdown"]`, `maxPages`, and supported URL filters for the requested section. Filters apply to discovered links. For a known set of individual URLs, use `nstdata_crawl_scrape` once per distinct URL. Choose main-content extraction for article bodies. When discovery depends on sidebar or pagination links, include full-page navigation and remove repeated navigation from the exported article. If scope cannot be expressed by the crawler, use a verified in-scope article list and single-page reads within the same overall budget.

## Collect and check the articles

- Save the returned job ID. For a site crawl, pass it as `crawlId` to `nstdata_crawl_status` and `nstdata_crawl_pages`. For an async single page, pass its ID as `taskId` to `nstdata_crawl_scrape_result`. Resume the existing job after interruption; an uncertain submission outcome can represent an already-created task.
- Read available rows and continue with the returned `nextCursor` as `afterCursor`. On an output-limit error, retry the same position with a smaller limit. If a single row still exceeds the limit, process the returned recovery page and its references before using a recovery continuation. Record an unresolved row or cursor in the handoff.
- Inspect per-page success, returned URL, HTTP metadata and article content. Keep language/version and path boundaries even if the seed redirects. Deduplicate repeated URLs after dropping fragments; retain meaningful query strings. Exclude links outside scope and avoid writing duplicate articles. Preserve failures separately from successful rows.
- Use the returned Markdown. For deferred content, call `nstdata_crawl_read_result` with the actual `markdownRef` as `ref` and `format: "markdown"`. Concatenate chunks in order using each returned `nextOffset`; never estimate offsets or duplicate an inline preview. Stop on a repeated cursor/offset or the user's limit. Keep continuation details locally for resumption.
- Check headings, code blocks, tables and lists against the retrieved Markdown. Keep the observed page title in the source label and manifest even when main-content extraction starts at a subheading. Remove repeated site chrome only when the article boundary is clear. A login screen, error document, empty body or navigation-only response goes in the manifest with a reason. Keep readable but truncated or interrupted articles marked partial. A finished crawl alone says nothing about whether each article was retrieved.

## Write and deliver

Use the bundled [offline writer](scripts/write_export.py) when Python 3 is available. Give it a temporary UTF-8 JSON file with this shape; populate the values from the actual run. Use one row per distinct article or recorded exception.

```json
{
  "seed": "https://example.org/docs/",
  "max_pages": 10,
  "coverage": "Page limit reached; additional chapters are linked from the index.",
  "pages": [
    {
      "url": "https://example.org/docs/setup",
      "title": "Setup",
      "status": "saved",
      "markdown": "# Setup\n..."
    },
    {
      "url": "https://example.org/docs/api",
      "title": "API",
      "status": "partial",
      "markdown": "# API\n...",
      "reason": "Service reported truncation"
    },
    {
      "url": "https://example.org/docs/faq",
      "status": "failed",
      "reason": "HTTP 404"
    }
  ]
}
```

Run `python3 <skill-dir>/scripts/write_export.py <input.json> <new-export-folder>`. Allowed page states are `saved`, `partial`, `failed`, and `skipped`. Keep credentials and opaque storage references out of shared files. Without Python, write the same layout directly: `articles/*.md`, `index.md`, and `manifest.json`. Each article links its source and partial articles carry a visible note. The index links local files; original article links and remote assets may still need Internet access.

Open the index and verify its local links, spot-check a representative article and reconcile the manifest counts. Report how many articles were saved, partial, failed or skipped, the scope and page limit, and any unvisited pages or incomplete pagination. Claim full section coverage only if it was reconciled against an independent inventory such as a table of contents.
