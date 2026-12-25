---
name: jarbird-cost-guard
description: 'Read-only live pricing and routing comparison between OpenRouter and Jarbird: token spreads, cache-write-aware break-even, optional verified fee totals, context-tier checks, and dual-evidence ZDR verification.'
---

# Jarbird Cost Guard

A read-only workflow for comparing live OpenRouter list pricing against live Jarbird admitted relay pricing, computing cache-aware break-even on a consistent billed basis, and verifying Zero Data Retention (ZDR) eligibility with current evidence.

## Strict Safety & Non-Fabrication Rules

- **Read-only only:** Perform only unauthenticated `GET` requests to the public endpoints below. Never send API keys, prompts, or customer data.
- **Exact HTTP 200 required:** Capture each `curl` HTTP status code into `http_status` before parsing. If any command fails, times out, returns any status other than exact `200`, or omits a required field, abort use of that source and report all dependent metrics as `"unknown"`. Never invent rates or policies from memory.
- **Always report timestamps:** Include the snapshot timestamp (`data.prices_as_of`, when present) and UTC retrieval timestamps for every fetched source. Flag snapshots older than 24 hours as stale.

## Step 1: Retrieve Live Pricing & Model Metadata (HTTP 200 Only)

1. **Jarbird live sightings:**
   ```bash
   http_status=$(curl -sS --max-time 15 -o /tmp/jarbird_sightings.json -w '%{http_code}' https://jarbird.com/api/v1/sightings)
   [ "$http_status" = "200" ] || { echo "jarbird_sightings: unknown (HTTP $http_status)"; exit 1; }
   ```
   Extract `data.prices_as_of`, `data.markup_rate` (decimal string; if missing/non-numeric, report Jarbird billed totals as `"unknown"`), and the matching `data.models[]` entry by canonical `id` (e.g. `anthropic/claude-opus-5.6`; ignore `:batch` SKUs for synchronous chat):
   - OpenRouter list rates (`list_pricing`, USD/token): `prompt`, `completion`, `input_cache_read`, `input_cache_write`.
   - Candidate Jarbird routes: `birds[]` entries where `status === "admitted"` and `pricing !== null` (ignore `banned`/`quarantined`), reading `pricing.{prompt,completion,input_cache_read,input_cache_write}`.

2. **OpenRouter public model catalog:**
   ```bash
   http_status=$(curl -sS --max-time 15 -o /tmp/openrouter_models.json -w '%{http_code}' https://openrouter.ai/api/v1/models)
   [ "$http_status" = "200" ] || { echo "openrouter_models: unknown (HTTP $http_status)"; exit 1; }
   ```
   Match `data[].id` for `context_length` and `pricing.{prompt,completion,input_cache_read,input_cache_write}`. Multiply USD/token values by `1,000,000` for `$/1M`.

## Step 2: Token Cost, Optional Verified Fees, and Piecewise Break-Even

Given `I > 0` input tokens, `O >= 0` output tokens, OpenRouter cache fractions `(h_or, w_or)` (`0 <= h_or, w_or`, `h_or + w_or <= 1`), and Jarbird cache fractions `(h_jb, w_jb)` (`0 <= h_jb, w_jb`, `h_jb + w_jb <= 1`):

1. **Raw token cost per whole route (including cache writes):**
   For any route `r` with per-token rates `(p_r, c_r, cr_r, cw_r)`:
   ```text
   C_r(h, w) = I * ((1 - h - w) * p_r + h * cr_r + w * cw_r) + O * c_r
   ```
   Never assume `w = 0` or `cw_r = 0` silently. If cache-adjusted totals are requested without a user-supplied `w` (or explicit confirmation of `w = 0` steady-state read-only caching), or if `w > 0` with missing `input_cache_write`, or `h > 0` with missing `input_cache_read`, report cache-adjusted totals as **`"unknown"`**.

2. **Top-up / deposit fees (never hardcoded):**
   Report **raw token cost** by default (`F_or = 1`, `F_jb = 1`). Apply fee multipliers (`F_or = 1 + f_or`, `F_jb = 1 + f_jb`) **only** when the user supplies or confirms current fee-schedule evidence for both `f_or` and `f_jb`; otherwise report fee-adjusted totals as **`"unknown"`**.

3. **Consistent billed basis with markup and list-price cap:**
   Let `M = 1 + markup_rate`. Using the same fee basis on both sides:
   - OpenRouter billed cost: `B_or = F_or * C_list(h_or, w_or)`.
   - Admitted Jarbird bird `b` billed cost (whole route, capped at OpenRouter list cost with markup):
     ```text
     B_jb,b(h) = F_jb * min(M * C_list(h, w_jb), M * C_b(h, w_jb))
     ```
   - Best admitted route at `h`: `B_jb(h) = min_b B_jb,b(h)` (never mix input/output rates across birds). If no admitted bird beats list cost, state that no below-list route is admitted and billing caps at `M * C_list`.

4. **Piecewise prompt-cache break-even (`h` in `[0, 1 - w_jb]`):**
   For a selected bird `b`, `B_jb,b(h)` is piecewise linear across any cap crossover `h_cap` where `C_b(h_cap, w_jb) = C_list(h_cap, w_jb)`:
   - Split `[0, 1 - w_jb]` at `h_cap` (when `0 < h_cap < 1 - w_jb`) into linear segments `[h_lo, h_hi]` with active slope `S = F_jb * M * I * (cr_active - p_active)`.
   - On each segment with `S != 0`, solve `h* = h_lo + (B_or - B_jb,b(h_lo)) / S` and keep `h*` only if `h_lo <= h* <= h_hi`.
   - Boundary and degenerate cases:
     - `B_jb(h) <= B_or` for all `h in [0, 1 - w_jb]` (and `<` at `h = 0`): Jarbird is cheaper at all valid hit rates.
     - `B_jb(h) > B_or` for all `h in [0, 1 - w_jb]`: OpenRouter is cheaper at all valid hit rates (unattainable).
     - Flat/capped equality (`B_jb,b(h) == B_or` over an interval), ambiguous multiple roots, or missing fields: report `h_break_even` as **`"unknown"`**.

5. **Context-window cliffs:**
   Read `context_length` and any explicit tiered-pricing fields from `/tmp/openrouter_models.json`. If no prompt-length price tier is present in the fetched JSON, report context-cliff pricing as **`"unknown"`**.

## Step 3: Verify ZDR Eligibility with Dual Live Evidence (HTTP 200 Only)

**Never infer ZDR eligibility from `/api/v1/sightings`, and never infer Jarbird's ZDR routing solely from OpenRouter's ZDR list.** Both fetches below MUST return exact `HTTP 200`:

1. **OpenRouter live ZDR endpoints:**
   ```bash
   http_status=$(curl -sS --compressed --max-time 15 -o /tmp/openrouter_zdr.json -w '%{http_code}' https://openrouter.ai/api/v1/endpoints/zdr)
   [ "$http_status" = "200" ] || { echo "openrouter_zdr: unknown (HTTP $http_status)"; exit 1; }
   ```
   Match `data[]` by `model_id` with `status === 0`; record `provider_name` and UTC retrieval timestamp.

2. **Jarbird current routing & ZDR safety policy:**
   ```bash
   http_status=$(curl -sS --max-time 15 -o /tmp/jarbird_safety.html -w '%{http_code}' https://jarbird.com/safety/)
   [ "$http_status" = "200" ] || { echo "jarbird_safety: unknown (HTTP $http_status)"; exit 1; }
   ```
   Confirm the fetched policy states ordinary discount relays may observe/log prompts and `"provider": { "zdr": true }` pins requests off discount relays onto OpenRouter's ZDR lane; record the UTC retrieval timestamp.

3. **Reporting rules:**
   - **Jarbird Spot relays (default):** NOT ZDR (prompts/completions may be observed or logged).
   - **Jarbird ZDR lane (`provider: { "zdr": true }`):** Report ZDR-eligible **only** when BOTH Step 3.1 (active `status === 0` match) AND Step 3.2 (live Jarbird policy confirmation) succeed, citing `provider_name` and both UTC timestamps. Otherwise report Jarbird ZDR eligibility as **`"unknown"`**.

## Output Format

Report: (1) `data.prices_as_of` + UTC retrieval timestamps; (2) live `$/1M` table (`prompt`, `completion`, `input_cache_read`, `input_cache_write`, or `"unknown"`); (3) raw token total, fee-adjusted total (only if user-verified, else `"unknown"`), and piecewise `h_break_even` (or `"unknown"`); (4) dual-evidence ZDR status with timestamps (or `"unknown"`).

## Source

Companion CLI, MCP server, and tests: [elevenyellow/openrouter-vs-jarbird-live](https://github.com/elevenyellow/openrouter-vs-jarbird-live).

> Maintained by Jarbird (`elevenyellow`).
