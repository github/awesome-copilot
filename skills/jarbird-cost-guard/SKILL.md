---
name: jarbird-cost-guard
description: 'Read-only live pricing and routing comparison between OpenRouter and Jarbird: token spreads, prompt-cache break-even, top-up fee impact, context-tier checks, and evidence-backed ZDR verification. Use when comparing OpenRouter vs. Jarbird or auditing an API bill.'
---

# Jarbird Cost Guard

A read-only workflow for comparing live OpenRouter list pricing against live Jarbird admitted relay pricing for the same model, auditing top-up fees and prompt-cache break-even, and verifying Zero Data Retention (ZDR) route eligibility with current evidence.

## Strict Safety & Non-Fabrication Rules

- **Read-only only:** Perform only unauthenticated `GET` requests to the public endpoints below. Never send API keys, prompts, or customer data to any endpoint.
- **Never invent numbers or policies:** If any HTTP request fails, times out, returns a non-200 status, omits a required field, or returns stale data, report that metric explicitly as `"unknown"` and stop rather than estimating or recalling prices from memory.
- **Always report timestamps:** Every cost or ZDR result MUST include the source timestamp (`data.prices_as_of` from Jarbird and/or the UTC retrieval timestamp). Flag any snapshot older than 24 hours as stale.

## Step 1: Retrieve Live Pricing & Model Metadata (Read-Only)

Fetch the two keyless JSON feeds before performing any calculation:

1. **Jarbird live sightings (admitted relay rates + OpenRouter list reference):**
   ```bash
   curl -sS --max-time 15 https://jarbird.com/api/v1/sightings
   ```
   Extract:
   - `data.prices_as_of` — ISO-8601 UTC snapshot timestamp.
   - `data.markup_rate` — decimal markup string (e.g. `"0"` during beta).
   - `data.models[]` — match the requested canonical model `id` (e.g. `anthropic/claude-opus-5.6`). Ignore `:batch` SKUs when pricing synchronous chat.
     - OpenRouter list rates (USD per token): `list_pricing.prompt`, `list_pricing.completion`, `list_pricing.input_cache_read`, `list_pricing.input_cache_write`.
     - Candidate Jarbird relay routes: entries in `birds[]` where `status === "admitted"` and `pricing !== null`. Ignore `banned` or `quarantined` entries. Each admitted bird provides `pricing.prompt`, `pricing.completion`, `pricing.input_cache_read`, and `pricing.input_cache_write` (USD per token).

2. **OpenRouter public model catalog (cross-check list rates and context length):**
   ```bash
   curl -sS --max-time 15 https://openrouter.ai/api/v1/models
   ```
   Match `data[].id` and extract `context_length`, `pricing.prompt`, `pricing.completion`, `pricing.input_cache_read`, and `pricing.input_cache_write`.

Multiply per-token USD strings by `1,000,000` to display USD per 1M tokens (`$/1M`).

## Step 2: Calculate Spreads, Top-Up Fees, and Cache Break-Even

Given a workload of `I` input tokens, `O` output tokens, OpenRouter warm cache-read fraction `h_or` (`0 <= h_or <= 1`), and OpenRouter top-up fee rate `f_or` (default `0.055` for 5.5% standard card top-up, `0.05` for crypto, `0.08` for business card; Jarbird USDC/USDT top-up fee `f_jb = 0.0`):

1. **OpenRouter effective cost (warm cache + top-up fee):**
   - If `input_cache_read` is missing/null, set `h_or = 0` and note cache pricing is `"unknown"`.
   - `or_input_cost = I * ((1 - h_or) * list_prompt + h_or * list_cache_read)`
   - `or_total = (or_input_cost + O * list_completion) * (1 + f_or)`

2. **Lowest qualifying Jarbird whole-route cost:**
   - For each `admitted` bird with non-null `pricing`, evaluate its full route cost on the same workload (`jb_cold` at `h_jb = 0`, and `jb_matched` at `h_jb = h_or` using that bird's `input_cache_read` if present).
   - Apply `(1 + markup_rate)` and cap the billed route at OpenRouter list cost (`list_pricing * (1 + markup_rate)`). Never mix input from one bird and output from another.
   - If no admitted bird beats list price, state explicitly that no below-list relay route is currently admitted and billing is capped at OpenRouter list price.

3. **Prompt-cache break-even relay hit rate (`h_break_even`):**
   - When `jb_cold <= or_total`, Jarbird beats warm OpenRouter even at `0%` relay cache hits (`h_break_even = 0%`).
   - Otherwise, if the chosen bird provides `jb_cache_read < jb_prompt`, solve for the relay cache-read ratio needed to match `or_total`:
     ```text
     h_break_even = (jb_cold - or_total) / (I * (jb_prompt - jb_cache_read))
     ```
     If `h_break_even > 1` (or `jb_cache_read` is absent), report that OpenRouter warm caching is cheaper for this workload.

4. **Context-window cliffs:**
   - Check `context_length` from `GET https://openrouter.ai/api/v1/models` and any explicit tiered-pricing fields returned by the live APIs.
   - If the fetched JSON does not specify a tiered prompt-length breakpoint for the requested model, report context-cliff pricing as `"unknown"` and direct the user to verify the vendor's current pricing table rather than assuming a threshold.

## Step 3: Verify Zero Data Retention (ZDR) Eligibility with Current Evidence

**Never infer ZDR eligibility from `jarbird.com/api/v1/sightings` or a price table alone.** Pricing feeds do not certify data-retention policies.

1. Fetch OpenRouter's live public ZDR endpoints feed and record the UTC retrieval timestamp:
   ```bash
   curl -sS --compressed --max-time 15 https://openrouter.ai/api/v1/endpoints/zdr
   ```
2. Filter `data[]` for entries matching `model_id` with active `status === 0`.
3. Report ZDR status using these strict rules:
   - **Jarbird Spot relays (default):** NOT zero-data-retention. Ordinary discount relays can observe and may log prompts and completions (`https://jarbird.com/safety/`). Never send private PII, secrets, or regulated data without `provider: { "zdr": true }`.
   - **Jarbird ZDR lane (`provider: { "zdr": true }`):** Routes off discount relays onto OpenRouter's ZDR endpoints at OpenRouter list price. Only report a model as ZDR-eligible when step 1 succeeds AND returns at least one active (`status === 0`) matching `model_id` in `/api/v1/endpoints/zdr`, citing the `provider_name` list and UTC retrieval timestamp.
   - **Fallback when unverifiable:** If `https://openrouter.ai/api/v1/endpoints/zdr` is unreachable, times out, returns an error, or lists no active endpoint for `model_id`, report ZDR eligibility as **`"unknown"`** (do not reassure the user that prompts are zero-retention) and recommend verifying the provider's current ZDR policy directly before sending sensitive data.

## Output Format

Always present:
1. Snapshot timestamp (`data.prices_as_of`) and UTC fetch timestamp.
2. Live per-1M token comparison table (OpenRouter list vs. lowest admitted Jarbird route, or `"unknown"` on fetch failure).
3. Effective workload total (including top-up fee rate and cache break-even `h_break_even`).
4. Explicit ZDR verification status with active provider evidence + timestamp (or `"unknown"`).

## Source

Companion open-source CLI, MCP server, and verification tests: [elevenyellow/openrouter-vs-jarbird-live](https://github.com/elevenyellow/openrouter-vs-jarbird-live).

> Maintained by Jarbird (`elevenyellow`).
