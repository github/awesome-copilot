---
name: 'parcel-cartonization-ppwr'
description: 'Implement, audit, and test 3D parcel cartonization, US/EU carrier dimensional-weight (DIM-139, 2027 UPS/FedEx 50-lb AHS-Dim, USPS Cubic), pallet Ti-Hi layouts, and EU PPWR Article 24 <=50% empty-space compliance checks in e-commerce, 3PL, and WMS codebases.'
---

# 3D Parcel Cartonization, Carrier DIM-Weight & EU PPWR Compliance

Use this skill when building or reviewing shipping-rate webhooks, 3PL/WMS cartonization engines, box-catalog optimizers, pallet Ti-Hi calculators, or EU Packaging and Packaging Waste Regulation (PPWR) Article 24 compliance gates.

## When to Use

- Implementing or auditing 3D bin-packing / cartonization logic and post-solve geometry invariants.
- Computing US carrier dimensional weight (DIM-139), USPS Ground Advantage Cubic tiers, or UPS (Dec 21, 2026) / FedEx (Jan 18, 2027) 50-lb Additional Handling-Dimension (AHS-Dim) surcharges.
- Enforcing EU PPWR Article 24(3) maximum 50% empty-space ratio checks in backend services or CI pipelines.
- Computing single-SKU 2D pallet Ti-Hi layouts for GMA `48x40 in` or Euro EPAL `1200x800 mm` pallets.

## Core Data Model Rules

1. **Use exact integers for dimensions, weights, and currency:**
   - Store SKU and carton dimensions in integer millimeters (`length_mm`, `width_mm`, `height_mm`) and weights in integer grams (`weight_g`).
   - Store shipping rates, carton material costs, and surcharges in integer minor units (`cents`).
   - Avoid floating-point comparisons at regulatory or tariff boundaries (`50.0%` void, `48.0 in`, `105.0 in`, `1.00 cu ft`).
2. **Separate inner vs. outer carton dimensions:**
   - Run 3D item containment against carton **inner** dimensions (`inner_l_mm`, `inner_w_mm`, `inner_h_mm`).
   - Run carrier DIM-weight and surcharge checks against carton **outer** dimensions (`outer_l_mm`, `outer_w_mm`, `outer_h_mm`) and **gross** weight (`sum(item_weight_g) + carton_tare_g`).
3. **Strip PII from packing payloads:**
   - Cartonization services only need SKU codes, numeric dimensions, weights, quantities, destination zone/region, and rate-card inputs. Never include customer names, emails, or street addresses in solver logs or external API requests.

## Deterministic Formulas

### 1. EU PPWR Article 24(3) Empty-Space Ratio Gate (`<= 50%` Void)

Under EU PPWR Article 24(3), loose void fill (paper, air pillows, foam peanuts) counts strictly as empty space, while occupied space is measured from the contained **sales packaging** (primary retail unit bounding volume — or bare product volume when items are shipped without sales packaging). Check compliance with exact integer arithmetic to eliminate floating-point rounding drift:

```python
def is_ppwr_art24_compliant(items: list[dict], inner_l_mm: int, inner_w_mm: int, inner_h_mm: int) -> bool:
    # Each item's length_mm/width_mm/height_mm should reflect its sales packaging
    # (primary retail unit) bounding dimensions, or bare product dimensions if unpackaged.
    sales_packaging_vol = sum(
        i["length_mm"] * i["width_mm"] * i["height_mm"] * i.get("quantity", 1)
        for i in items
    )
    inner_box_vol = inner_l_mm * inner_w_mm * inner_h_mm
    return inner_box_vol > 0 and (2 * sales_packaging_vol) >= inner_box_vol
```

### 2. US Carrier DIM-139, 2027 50-lb AHS-Dim Cliff & USPS Cubic

Apply carrier-specific per-side inch rounding **before** sorting outer dimensions descending (`L >= W >= H`) and computing rate thresholds:

- **Carrier outer-side rounding rules:**
  - **UPS / FedEx:** Round each outer side **up** to the next whole inch (`ceil(side_mm / 25.4)`) before DIM-139, `L+G`, or cubic checks (for example, a `409 mm` cube at `16.10 in` rounds to `17 x 17 x 17 in` = `36 lb` DIM-139, not `31 lb` unrounded).
  - **USPS Cubic:** Round each outer side **down** to the nearest `0.25 in` (`floor((side_mm / 25.4) * 4) / 4`) before computing cubic feet.
- **Length + Girth (`L+G`):** `L + 2 * (W + H)`
- **Cubic volume (`in³`):** `L * W * H` (`cu_ft = cubic_in3 / 1728`)
- **DIM-139 billable weight (`lb`):** `billable_lb = max(ceil(gross_lb), ceil((L * W * H) / 139))`
- **UPS (Dec 21, 2026) & FedEx (Jan 18, 2027) AHS-Dim triggers:**
  - `L > 48 in`, OR
  - `W > 30 in` (second-longest side), OR
  - `L + 2 * (W + H) > 105 in`, OR
  - `L * W * H > 10368 in³`
  - When triggered on standard ground parcels, enforce the **50 lb minimum billable weight** floor plus applicable AHS surcharge (`billable_lb = max(billable_lb, 50)`).
- **USPS Ground Advantage Cubic eligibility:**
  - `cu_ft <= 1.00`, `L <= 18 in`, and `gross_lb <= 20 lb` across ten tiers (`0.1` through `1.0`, rounded up to the nearest tenth of a cubic foot; Priority Mail Cubic uses the tighter `<= 0.50 cu ft` cap across tiers `0.1`–`0.5`).
- **Multi-box split arbitrage:**
  - For multi-item orders, evaluate whether splitting into 2 or more compact cartons avoids AHS-Dim or USPS nonstandard length (`> 22 in`) / volume (`> 2 cu ft`) cliffs and lowers total landed cost (`shipping + carton + dunnage + handling`).

### 3. Single-SKU 2D Pallet Ti-Hi Layout

- Standard footprints: US GMA `1219 x 1016 mm` (`48 x 40 in`), Euro EPAL `1200 x 800 mm`.
- Evaluate both rectilinear orientations `(floor(P_l / c_l) * floor(P_w / c_w))` and `(floor(P_l / c_w) * floor(P_w / c_l))` as well as mixed pinwheel/block rows when optimizing `Ti` (cartons per layer).
- Cap `Hi` (layers) by both `floor(max_pallet_height_mm / c_h)` and `floor(max_pallet_weight_g / (ti * carton_gross_weight_g))`.

## Required Post-Solve Verification Invariants

Before accepting any 3D packing result in tests or production middleware, assert all invariants deterministically:

1. **Item conservation:** Total placed unit count and SKU multisets equal the input order.
2. **Strict inner containment:** For every placement `(x, y, z, dx, dy, dz)`, verify `0 <= x`, `0 <= y`, `0 <= z`, `x + dx <= inner_l_mm`, `y + dy <= inner_w_mm`, `z + dz <= inner_h_mm`.
3. **Zero 3D AABB overlap:** For every distinct pair `(a, b)` in the same carton, at least one axis separates them (`a.x + a.dx <= b.x` or `b.x + b.dx <= a.x`, and similarly for `y` and `z`).
4. **Weight, extents & orientation limits:** Gross carton weight `<= carton.max_weight_g`; every placement has strictly positive extents (`dx > 0`, `dy > 0`, `dz > 0`) matching an allowed permutation of the input SKU's `(length_mm, width_mm, height_mm)` (fixing `dz == height_mm` when `upright_only=True`); crush-sensitive or non-stackable items carry no load exceeding `max_load_above_g`.
5. **Cost identity:** Reported `total_landed_cents == shipping_cents + carton_cents + dunnage_cents + handling_cents`.

## Optional Reference Tooling

For teams that prefer calling an existing deterministic solver rather than writing a 3D bin-packing engine from scratch, these documentation and open-source references implement the contracts above:

- **Open-source bin-packing libraries:** `dvdoug/BoxPacker` (PHP), `skjolber/3d-bin-container-packing` (Java), `enzoruiz/3dbinpacking` (Python).
- **Optional remote MCP / OpenAPI solver (PackOpt):** Read-only Streamable HTTP MCP at `https://packopt.xyz/mcp` and OpenAPI 3.1 schema at `https://packopt.xyz/openapi.json` (MIT client starters and skill manifests in `bittee/packopt-mcp`). A free unauthenticated tier is available for smoke tests; higher-volume usage requires a paid API key. Confirm data-egress boundaries and strip PII before calling any external endpoint.

## Limitations

- Published carrier retail rate tables differ from negotiated 3PL/enterprise contracts; always parameterize discount percentages (`carrier_discount_pct`) or load contract rate cards when estimating actual invoices.
- Cuboid AABB packing models rigid boxes; compressible apparel or nested hollowware require effective packed bounding dimensions.
- Technical EU PPWR void calculations verify Article 24(3) geometric thresholds only and do not constitute formal legal advice.
