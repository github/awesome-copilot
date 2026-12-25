---
name: academic-citation-verification
description: 'Verify academic DOIs, detect retracted papers, and audit BibTeX, LaTeX, Markdown, and Quarto citations against live Crossref and OpenAlex registries. Use when checking research drafts, literature reviews, or reference lists for hallucinated DOIs, retractions, or author/year metadata drift, or when wiring citation verification into pre-commit hooks, CI workflows, or MCP servers.'
---

# Academic Citation Verification

Verify scholarly references deterministically against public Crossref and OpenAlex registries so fabricated DOIs, retracted papers, and mismatched author/year metadata never enter a manuscript, documentation site, or repository.

## When to Use This Skill

- Auditing `.bib`, `.tex`, `.md`, `.qmd`, `.rmd`, or `.rst` files for fabricated or malformed DOIs before review or publication.
- Checking whether cited studies have been retracted using Crossref retraction metadata and OpenAlex `is_retracted`.
- Catching BibTeX metadata drift where a real DOI is paired with the wrong authors or publication year.
- Formatting verified DOIs cleanly into APA 7th, IEEE, or BibTeX entries from authoritative registry metadata.
- Adding automated citation checks to GitHub Actions CI, `pre-commit` hooks, Pandoc/Quarto builds, or MCP-enabled agents.

## Verification Workflow

### 1. Extract and Normalize Identifiers

1. Scan target files for DOIs (`10\.\d{4,9}/[-._;()/:A-Za-z0-9]+`) inside BibTeX `doi = {...}` fields, LaTeX `\doi{...}` / `\url{...}` macros, YAML `references`, and Markdown links.
2. Skip fenced code blocks in Markdown unless the user explicitly asks to inspect code examples.
3. Normalize each DOI by removing `https://doi.org/`, `http://dx.doi.org/`, `doi:`, and trailing punctuation (`.,;)]}`).
4. Capture any claimed first-author surname and 4-digit publication year adjacent to the DOI for drift checking.
5. Deduplicate DOIs before making network calls so each identifier is resolved once per run.

### 2. Resolve Against Open Registries

Query public, zero-key REST APIs (sending only the DOI string, never private manuscript prose):

- **Crossref**: `GET https://api.crossref.org/works/{urlencoded_doi}`
  - Check `message.title`, `message.author`, and `message.published` / `message.issued` date parts.
  - Check retraction indicators in `message.update-to` and `message.updated-by` (requiring `type == "retraction"`, so ordinary corrections or addenda are not misclassified), plus `message.relation["is-retracted-by"]`.
- **OpenAlex**: `GET https://api.openalex.org/works/https://doi.org/{urlencoded_doi}`
  - Confirm resolution when Crossref lacks coverage (for example DataCite DOIs) and check `is_retracted` plus `open_access.oa_url`.

### 3. Classify Every Citation Deterministically

Assign one clear status per reference:

| Status | Condition | Recommended Action |
| --- | --- | --- |
| `VERIFIED` | DOI resolves, not retracted, and claimed author/year match within a 1-year print/online-first tolerance | Keep entry |
| `RETRACTED` | Crossref retraction link or OpenAlex `is_retracted: true` | Flag immediately; confirm removal or explicit retraction note with author |
| `MISMATCH` | DOI resolves, but claimed first-author surname is absent or year differs by > 1 year | Show canonical registry title/authors/year and request author confirmation before editing |
| `NOT_FOUND` | HTTP 404 from both Crossref and OpenAlex | Flag as likely hallucinated or typoed DOI; never guess a replacement without verification |
| `LOOKUP_ERROR` | Network timeout, rate limit (HTTP 429), or HTTP 5xx | Report as unverified; never silently pass as `VERIFIED` |

### 4. Report Results and Guard Edits

Present a concise summary table with file path, citation key or line number, normalized DOI, status, and authoritative registry metadata (title, first author, year). Always ask for explicit user confirmation before rewriting `.bib` or manuscript files.

## Automation Options (MIT, Zero API Keys)

When a user wants repeatable local or CI enforcement rather than one-off checks:

- **CLI**: `eye-verify-citations` (`https://github.com/lewis-hue/eye-verify-citations`)
  ```bash
  pip install git+https://github.com/lewis-hue/eye-verify-citations.git@v0.1.0
  verify-citations references.bib paper.md --fail-on-retracted --fail-on-mismatch
  ```
- **Pre-commit hook**: `pre-commit-verify-citations` (`https://github.com/lewis-hue/pre-commit-verify-citations`)
- **GitHub Action**: `verify-citations-action` (`https://github.com/lewis-hue/verify-citations-action`)
- **Pandoc / Quarto Lua filter**: `pandoc-verify-dois` (`https://github.com/lewis-hue/pandoc-verify-dois`)
- **MCP Server (stdio)**: `the-eye-citation-mcp` (`https://github.com/lewis-hue/the-eye-citation-mcp`) exposing `verify_doi`, `audit_citations_text`, and `format_citation_from_doi`.

## Common Pitfalls to Avoid

- **Never fabricate DOIs from memory**: Frontier models frequently generate syntactically valid DOIs that resolve to unrelated papers or HTTP 404. Always resolve live before citing.
- **Do not conflate DOI existence with claim support**: Passing a registry check proves the paper exists and is not retracted; verify separately that the paper's actual findings support the manuscript's claim.
- **Handle newly minted DOIs carefully**: Papers published within the past 24 to 72 hours may not yet be indexed in OpenAlex; check Crossref first and note propagation lag if unresolved.
