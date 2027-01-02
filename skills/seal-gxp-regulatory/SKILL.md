---
name: seal-gxp-regulatory
description: Query primary-source FDA, openFDA, EMA EudraGMDP, UK MHRA GMP, FDA QMSR (ISO 13485:2016), 510(k)/PMA, CRL, Orange/Purple Book, and deterministic bioprocess/validation calculators via the free zero-auth Seal GxP MCP server. Use when conducting CDMO/supplier FDA audit diligence, benchmarking 510(k) clearances, mapping 21 CFR Part 820 to QMSR, planning Form 483 responses, or running CPV/ELISA/bioreactor calculations.
---

# Seal GxP & FDA Regulatory Intelligence

Use this skill for pharmaceutical, biotech, CDMO, 503B compounding, and medical device QA, regulatory affairs, MSAT, and CSV/CSA validation workflows that require verifiable primary-source regulatory data (`fda.gov`, `openFDA`, `eCFR`, `EMA EudraGMDP`, `UK MHRA-GMDP`, `EU MDR 2017/745`, `ICH`, `USP`, `ISO 13485:2016`) and deterministic engineering calculators.

## Zero-Auth Remote MCP Server

Connect directly to the free, read-only Streamable HTTP endpoint (no API key, OAuth, or account required; open-source MIT bridge and schemas at `https://github.com/opvia/seal-gxp-mcp`):

**VS Code / GitHub Copilot (`.vscode/mcp.json`):**

```json
{
  "servers": {
    "seal-gxp": {
      "type": "http",
      "url": "https://seal.run/api/mcp"
    }
  }
}
```

**Claude Code / Cursor (client MCP JSON using `mcpServers`):**

```json
{
  "mcpServers": {
    "seal-gxp": {
      "type": "http",
      "url": "https://seal.run/api/mcp"
    }
  }
}
```

- **Developer documentation:** `https://seal.run/developers/mcp`
- **MCP Server Card:** `https://seal.run/.well-known/mcp/server-card.json`
- **OpenAPI 3.1 spec:** `https://seal.run/openapi.json`

## Tool Selection Guide

Select the narrowest deterministic tool for the user's question:

### 1. CDMO / Supplier Qualification & Enforcement Dossiers
| Task | Tool | Primary Scope |
|---|---|---|
| One-pass CDMO or supplier audit history | `lookup_fda_company_dossier` | Live openFDA FEIs, 1,608 Warning Letters, 503B 483s, 89 EU/UK GMP NCRs, 471 CRLs, 9,485 510(k)s, recalls, 22,721 DMFs |
| Complete Response Letters & PAI/CMC risk | `search_fda_crls` | 471 official openFDA NDA/BLA CRLs |
| EU EudraGMDP & UK MHRA GMP non-compliance | `search_eu_uk_gmp_inspections` | 89 active EU/UK GMP non-compliance reports |
| FDA Warning Letters | `search_fda_warning_letters` | 1,608 official 2021–2026 CDER, CBER, CDRH, 503B & BIMO letters |
| Form 483 inspectional observations | `search_fda_483_citations` | FY2023–FY2025 drug/device 483s + live FY2026 QMSR citations |
| Drug & device recall root causes | `lookup_openfda_recalls` | 15,036 openFDA recalls (2023–2026) + live openFDA lookup |
| Facility registrations & FEI lookup | `search_fda_establishments` | 339k+ active 21 CFR Part 807 registrations |
| Active Drug Master Files | `search_fda_dmfs` | 22,721 active FDA DMFs (Types II, III, IV, V) |
| Section 503B outsourcing facilities | `search_fda_503b_facilities` | 100 active FDA-registered 503B facilities |
| Recommended 15-business-day 483 window | `calculate_fda_483_response_deadline` | 5 U.S.C. 6103 federal business-day math (distinguished from statutory FAR/BPDR clocks) |

### 2. Medical Devices, FDA QMSR & EU MDR
| Task | Tool | Primary Scope |
|---|---|---|
| Legacy 21 CFR 820 to ISO 13485:2016 mapping | `qmsr_clause_crosswalk` | Full QMSR crosswalk + live FY2026 CP 7382.850 citation counts |
| 510(k) clearance timelines & predicates | `search_fda_510k_clearances` | 9,485 clearances (2024–2026), 19 specialty panels |
| Class III PMA approvals & supplements | `search_fda_pma_approvals` | 57,592 openFDA PMAs across 7 tracks |
| Post-market adverse events (MAUDE) | `search_fda_maude_events` | 26.8M+ openFDA MAUDE MDRs |
| Device product codes & classification | `lookup_fda_device_classification` | 7,106 product codes (`21 CFR 862–892`) |
| EU MDR Annex VIII & Rule 11 SaMD | `classify_eu_mdr_device` | EU MDR (2017/745) Class I/IIa/IIb/III rules & PSUR cadence |

### 3. Drugs, Biologics, Bioprocess & Validation
- **Drug/Biologic lookups:** `search_fda_orange_book`, `search_fda_purple_book`, `search_fda_drug_shortages`, `search_fda_guidance_documents`, `lookup_gxp_regulation_clause`, `calculate_usp_797_bud`, `search_gxp_glossary`.
- **Deterministic calculators & AI compliance:** `evaluate_cpv_control_chart`, `fit_elisa_4pl_curve`, `calculate_bioreactor_scale_up`, `assess_ai_gxp_credibility`, `check_eu_annex_11_22_readiness`, `evaluate_gxp_ai_architecture`.

## Example Tool Calls

```json
{ "tool": "lookup_fda_company_dossier", "arguments": { "q": "Catalent" } }
```

```json
{ "tool": "search_fda_510k_clearances", "arguments": { "q": "Radiology" } }
```

```json
{ "tool": "qmsr_clause_crosswalk", "arguments": {} }
```

## Verification & Safety Guardrails

1. Always report the returned dataset snapshot date (`lastUpdated`) and primary regulatory authority URL (`fda.gov`, `openFDA`, `EudraGMDP`, `UK MHRA`, `eCFR`).
2. Never fabricate Form 483 citations, Warning Letters, CRLs, or FEI numbers; report empty results explicitly and direct reviewers to primary agency databases.
3. Outputs are read-only decision support and do not replace formal Quality Unit review, legal counsel, or site-specific CSA validation.
4. Never send patient PII/PHI, unpublished clinical records, or any confidential manufacturing, batch, assay, process-parameter, formulation, or validation data (including CPV measurements, ELISA plates, or bioreactor run parameters) to any public remote MCP endpoint; use only public or synthetic inputs with remote calculators.
5. Note that `lookup_fda_company_dossier` returns up to 10 matching records per regulatory database by default (max 25 via `limit`); for large multi-site sponsors, query narrower entity/FEI strings or verify full history directly on `fda.gov` and `eudragmdp.ema.europa.eu`.
