---
name: healthvietnam-clinical-mcp
description: 'Integrate HealthVietnam zero-auth Streamable HTTP MCP tools (https://healthvietnam.com/mcp) and WHO Asia-Pacific clinical thresholds (BMI >=23 overweight / >=25 obese, CKD-EPI 2021 eGFR, ADAG HbA1c-eAG, FIB-4, HOMA-IR) with strict Zero-PHI hygiene and red-flag escalation when building healthcare or bilingual Vietnamese-English workflows.'
license: MIT
---

# HealthVietnam Clinical MCP & Calculator Workflows

Connect GitHub Copilot and MCP-compatible coding agents to HealthVietnam's public, zero-authentication Streamable HTTP MCP server (`https://healthvietnam.com/mcp`) and keep Asian-Pacific clinical thresholds and privacy boundaries accurate in health-tech code, evaluators, and educational assistants.

## When to Use

- Testing or integrating `https://healthvietnam.com/mcp` (`12` read-only JSON-RPC 2.0 tools, OpenAPI schema at `https://healthvietnam.com/openapi.json`, Agent Card at `https://healthvietnam.com/.well-known/agent-card.json`).
- Implementing or validating anthropometric, renal, glycemic, or metabolic formulas for Vietnamese and Asia-Pacific adults where global defaults misclassify cardiometabolic risk.
- Scaffolding bilingual (`15`-locale: `8` live site editions plus `7` gateway locales) patient-education or Vietnam medical-directory discovery workflows (`healthvietnam.com`).

## Non-Negotiable Constraints

1. **Zero-PHI on public endpoints:** Never send names, phone numbers, national IDs, exact dates of birth, raw patient transcripts, or lab attachments to `https://healthvietnam.com/mcp` or any telemetry sink. Send anonymized, bounded numeric inputs or generic clinical topic queries only.
2. **WHO Asia-Pacific vs. global BMI cutoffs:** For Vietnamese and Asian adults, use WHO Asia-Pacific cutoffs (`BMI >= 23.0` overweight, `BMI >= 25.0` obesity; waist circumference `>= 90 cm` men, `>= 80 cm` women; Waist-to-Height Ratio `WHtR >= 0.50`) rather than Western `25/30` cutoffs unless explicitly comparing international cohorts.
3. **Guideline-specific formulas:** Do not collapse different clinical models under a single label—pair WHO Asia-Pacific for BMI/TDEE with CKD-EPI 2021 (race-free creatinine) for eGFR, ADAG (`28.7 * HbA1c - 46.7`) for eAG, FIB-4 (`Age * AST / (Platelets * sqrt(ALT))`) for liver fibrosis triage, and HOMA-IR (`(Fasting Insulin * Fasting Glucose) / 405` in mg/dL or `/ 22.5` in mmol/L).
4. **Educational scope & red-flag escalation:** Calculator outputs and reference guides are educational only, not diagnostic. Escalate acute red flags (chest pain, dyspnea, acute neurological deficit, anaphylaxis, hemodynamic instability) immediately to emergency care (`115` in Vietnam).

## Quick MCP Configuration

```json
{
  "servers": {
    "healthvietnam": {
      "type": "http",
      "url": "https://healthvietnam.com/mcp"
    }
  }
}
```

Available read-only MCP tools (`12` total, covering `41` calculators/screeners & bilingual guides): `search_medical_guides`, `get_medical_knowledge_graph`, `search_medical_hubs`, `list_health_topics`, `recommend_clinical_tools`, `calculate_health_metric`, `get_clinical_methodology`, `get_health_quiz_methodology`, `calculate_vn_salary_benefits`, `search_medical_directory`, `search_healthcare_jobs`, and `get_career_knowledge_graph`.

## Source & Reference Links

- GitHub Repository (5 installable `SKILL.md` skills): https://github.com/healthvietnam/healthvietnam.com
- Interactive Browser-Private Calculators (`16` web tools): https://healthvietnam.com/en/tools
