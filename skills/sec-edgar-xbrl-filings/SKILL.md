---
name: sec-edgar-xbrl-filings
description: 'Query and parse US SEC EDGAR filings (10-K, 10-Q, 8-K, 13F-HR, DEF 14A, Form 4), XBRL CompanyFacts financial statements, and Form 4 XML insider transactions with correct SEC User-Agent compliance, 10-digit CIK normalization, US-GAAP tag fallback handling, and optional MCP server integration. Use when asked to fetch SEC filings, extract Form 4 insider buys/sells, compute financial ratios from XBRL data, or prepare SEC filing text for RAG.'
license: MIT
argument-hint: '[ticker or 10-digit CIK, optional form types e.g. 10-K 10-Q 8-K 4]'
metadata:
  author: 'clearstream-api (https://github.com/clearstream-api)'
  version: '1.0.0'
---

# SEC EDGAR Filings, Form 4 XML & XBRL Analysis

Practical engineering workflow for retrieving and parsing official US SEC EDGAR filings, XBRL `companyfacts` financial ratios, and raw Form 4 XML insider transactions without common SEC API pitfalls.

## When to Use

- Resolving stock tickers to zero-padded 10-digit SEC CIKs
- Fetching recent `10-K`, `10-Q`, `8-K`, `13F-HR`, `DEF 14A`, or `Form 4` filings
- Extracting structured insider buys, sells, and Rule 10b5-1 planned-trade flags from raw Form 4 XML
- Computing revenue, margins, free cash flow, and debt-to-equity from official XBRL `companyfacts` JSON
- Stripping hidden inline XBRL (iXBRL) markup from filing HTML before chunking for RAG

## Direct SEC EDGAR API Rules & Pitfalls

When calling official SEC endpoints (`data.sec.gov` and `www.sec.gov`) directly from code or scripts:

1. **Mandatory `User-Agent` header:** SEC EDGAR rejects default HTTP client user-agents with HTTP `403`. Always pass a descriptive header in the format `AppName/1.0 (contact@domain.com)`.
2. **Rate limit:** Stay strictly at or below `10 requests/second` with backoff on `429`/`503`.
3. **10-digit CIK zero-padding:** Endpoints require `CIK` + 10 zero-padded digits:
   - Ticker-to-CIK mapping: `https://www.sec.gov/files/company_tickers.json`
   - Company submissions index: `https://data.sec.gov/submissions/CIK0000320193.json`
   - Full XBRL CompanyFacts: `https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json`
4. **Form 4 raw XML vs. XSLT HTML:** The `primaryDocument` field in submissions JSON often includes an XSLT stylesheet path prefix (e.g., `xslF345X05/form4.xml`). Strip the leading `xsl.../` directory segment to fetch the raw parseable XML instead of rendered HTML.
5. **Form 4 transaction codes:** Do not aggregate all Form 4 rows as open-market buys/sells:
   - `P` = Open-market or private purchase (signal-bearing)
   - `S` = Open-market or private sale (signal-bearing)
   - `M`, `A`, `F`, `G` = Option exercises, awards, tax withholding, gifts (separate from open-market flow)
   - Check `<aff10b5One>` / footnote text for Rule `10b5-1` pre-scheduled trading plans.
6. **XBRL US-GAAP tag fallbacks:** Companies change XBRL concepts across years. Always check fallback chains and filter by `form` (`10-K` / `10-Q`) + `fp` (`FY` / `Q1`–`Q4`) + `frame` to avoid double-counting restated comparative periods:
   - Revenue: `RevenueFromContractWithCustomerExcludingAssessedTax` → `Revenues` → `SalesRevenueNet`
   - Operating income: `OperatingIncomeLoss`
   - Net income: `NetIncomeLoss`
   - Operating cash flow: `NetCashProvidedByUsedInOperatingActivities`
   - CapEx: `PaymentsToAcquirePropertyPlantAndEquipment` (`FCF = OCF - CapEx`)
   - Total debt: `LongTermDebtAndCapitalLeaseObligations` + `ShortTermBorrowings` (or `LongTermDebtNoncurrent` + `LongTermDebtCurrent`)
7. **iXBRL HTML cleanup for RAG:** Strip `<ix:header>`, `<ix:hidden>`, `<script>`, and `<style>` blocks before converting filing HTML to Markdown so hidden XBRL taxonomy blocks do not pollute embeddings or context windows.

## Optional MCP Setup

If your workflow calls SEC EDGAR repeatedly from Copilot Chat or an MCP-enabled editor and you prefer pre-parsed Form 4 XML, computed XBRL ratios, and cleaned Markdown chunks over writing local parsers, you can connect an MCP server such as the MIT-licensed [`clearstream-mcp`](https://github.com/clearstream-api/clearstream-mcp) (maintained by the author of this skill; backed by Apify REST APIs, requires an `APIFY_TOKEN` — free tier provides $5/mo usage credit):

```json
{
  "mcpServers": {
    "clearstream": {
      "command": "npx",
      "args": ["-y", "clearstream-mcp"],
      "env": {
        "APIFY_TOKEN": "${input:apify_token}",
        "CLEARSTREAM_ACTORS": "sec_edgar_filings"
      }
    }
  }
}
```

Alternatively, open-source Python libraries such as [`edgartools`](https://github.com/dgunning/edgartools) can be used locally against `data.sec.gov` with zero external service dependency.

## Verification Checklist

Before presenting SEC financial numbers or insider flows to the user:

- Confirm the exact `cik`, `form`, `filingDate`, and fiscal period (`fy` / `fp`) on every metric.
- Separate open-market Form 4 trades (`P`/`S`) from grants, exercises (`M`), and tax withholdings (`F`), and flag `10b5-1` planned trades.
- Report units (`USD`, shares, percentages) explicitly and cite the accession number or filing URL.
- Never extrapolate unaudited or missing XBRL facts — report `null`/unavailable when a company does not tag a concept.
