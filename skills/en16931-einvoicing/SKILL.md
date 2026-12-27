---
name: en16931-einvoicing
description: 'Generate, validate, audit, and debug European EN 16931 electronic invoices across UN/CEFACT CII D16B, OASIS UBL 2.1, German XRechnung 3.0.2, ZUGFeRD 2.3 / Factur-X PDF/A-3B hybrids, and Peppol BIS Billing 3.0. Use when implementing e-invoice XML generators or parsers, mapping ERP/commerce orders to BT/BG semantic terms, fixing KoSIT Schematron failures (BR-01..BR-65, BR-CO-10..BR-CO-26, BR-S/AE/K/E/G, BR-DE-1..BR-DE-21), enforcing cent-exact integer math, validating KoSIT Leitweg-ID (ISO 7064 Mod 97-10) or IBAN (ISO 13616 Mod-97), issuing credit notes (TypeCode 381), or embedding factur-x.xml into PDF/A-3B with XMP extension schemas. Do not use for generic HTML/CSS invoice layouts or non-EU tax regimes.'
---

# EN 16931 European E-Invoicing

Authoritative engineering workflow for implementing, validating, and debugging **EN 16931-1** structured electronic invoices across **UN/CEFACT CII D16B**, **OASIS UBL 2.1**, **XRechnung 3.0.2**, **ZUGFeRD 2.3 / Factur-X PDF/A-3B**, and **Peppol BIS Billing 3.0**.

> **Scope Note:** This skill enforces technical schema, arithmetic, and Schematron validation rules defined by CEN EN 16931 and national CIUS specifications. It does not provide tax or legal advice; always verify country-specific fiscal treatments and archiving rules with qualified tax counsel.

## When to Use This Skill

Use this skill when the task involves:

- Generating or parsing **UN/CEFACT CrossIndustryInvoice (CII D16B)** or **OASIS UBL 2.1** (`Invoice` / `CreditNote`) XML
- Implementing **XRechnung 3.0.2** (German B2B/B2G CIUS), **ZUGFeRD 2.3 / Factur-X** (Franco-German hybrid PDF/A-3B), or **Peppol BIS Billing 3.0**
- Diagnosing XSD element-ordering errors or Schematron failures (`BR-*`, `BR-CO-*`, `BR-S-*`, `BR-AE-*`, `BR-IC-*`, `BR-DE-*`, `PEPPOL-EN16931-*`)
- Reconciling line amounts, document allowances/charges, multi-rate VAT breakdowns, and totals to **zero-cent tolerance** using integer minor-unit arithmetic
- Validating **KoSIT Leitweg-ID** (`ISO 7064 Mod 97-10`), **IBAN** (`ISO 13616 Mod-97`), **EAS** electronic address schemes (`BT-34`/`BT-49`), or **EU VAT IDs**
- Issuing **Credit Notes (`TypeCode 381`)** or **Corrected Invoices (`TypeCode 384`)** referencing preceding invoices (`BG-3`)
- Embedding `factur-x.xml` into **PDF/A-3B (`ISO 19005-3`)** with compliant `/AF`, `OutputIntent`, embedded fonts, and `pdfaExtension` XMP metadata

Do **not** use this skill for plain visual HTML/PDF invoice styling without structured XML, non-EU tax frameworks (such as US sales tax), or general ERP accounting unrelated to EN 16931.

## Load Only What You Need

Read only the reference file matching the task; each file is self-contained:

| Task involves | Reference |
|---|---|
| Strict CII D16B XSD element sequence, namespaces, BT/BG-to-CII/UBL mapping, minimal valid XML skeletons | [references/cii-d16b-sequence-and-ubl-map.md](references/cii-d16b-sequence-and-ubl-map.md) |
| Minor-unit integer math, `BR-CO-10`..`BR-CO-26` formulas, VAT categories (`S`/`Z`/`E`/`AE`/`K`/`G`/`O`), credit notes (`381`), Leitweg-ID & IBAN checksums | [references/business-rules-and-math.md](references/business-rules-and-math.md) |
| Profile URNs (`BT-23`/`BT-24`), XRechnung 3.0.2 `BR-DE-1`..`BR-DE-21`, Peppol rules, EAS & UN/ECE Rec. 20 codes, offline KoSIT/Schematron validation | [references/xrechnung-and-peppol-profiles.md](references/xrechnung-and-peppol-profiles.md) |
| ZUGFeRD 2.3 / Factur-X PDF/A-3B structure, `factur-x.xml` `/AF` attachment, sRGB `OutputIntent`, embedded fonts, XMP `pdfaExtension` packet | [references/pdfa3-facturx-embedding.md](references/pdfa3-facturx-embedding.md) |

## Quick Decision Matrix: Profile and Syntax

Confirm the target profile and XML syntax before writing any generator or validator code:

| Target Profile | Syntax | Customization ID (`BT-24`) | Business Process (`BT-23`) | Deliverable |
|---|---|---|---|---|
| **XRechnung 3.0.2 (DE B2B/B2G)** | CII D16B or UBL 2.1 | `urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0` | `urn:fdc:peppol.eu:2017:poacc:billing:01:1.0` | Standalone XML |
| **ZUGFeRD 2.3 / Factur-X (EN 16931)** | CII D16B only | `urn:cen.eu:en16931:2017` | Optional (omit unless required by partner) | PDF/A-3B + `factur-x.xml` |
| **Peppol BIS Billing 3.0 (EU-wide)** | UBL 2.1 only | `urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0` | `urn:fdc:peppol.eu:2017:poacc:billing:01:1.0` | Standalone XML |
| **ZUGFeRD 2.3 / Factur-X (EXTENDED)** | CII D16B only | `urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended` | Optional | PDF/A-3B + `factur-x.xml` |

## Core Engineering Workflow

Follow these steps in order when implementing, reviewing, or debugging EN 16931 invoicing code:

### Step 1 — Lock Profile, Syntax, and Document Type
1. Confirm the profile (`XRechnung 3.0.2`, `ZUGFeRD 2.3 / Factur-X EN 16931`, or `Peppol BIS Billing 3.0`) and syntax (`CII D16B` vs `UBL 2.1`).
2. Confirm `BT-3` TypeCode: `380` (Commercial Invoice), `381` (Credit Note), `384` (Corrected Invoice), or `389` (Self-billed Invoice). In UBL 2.1, `381` uses the `<CreditNote>` root element (`CreditNoteLine`, `CreditedQuantity`); in CII D16B, both `380` and `381` share `<rsm:CrossIndustryInvoice>`.
3. Verify required party identifiers up front: Seller VAT ID (`BT-31`) or Tax Registration (`BT-32`), Buyer VAT ID (`BT-48`) for cross-border EU B2B, and Seller/Buyer Electronic Addresses (`BT-34`/`BT-49`) with valid EAS `schemeID` for XRechnung 3.0.2 and Peppol.

### Step 2 — Enforce Integer Minor-Unit Arithmetic
1. Represent all monetary amounts internally as **signed integers in currency minor units** (e.g., euro cents via `BigInt` or exact decimal types — never binary IEEE-754 `float`/`double`).
2. Compute every line net amount (`BT-131`) first, round to 2 decimal places (`EUR`), then aggregate into per-`(CategoryCode, Rate)` VAT buckets (`BG-23`) together with document-level charges (`BG-21`) minus document-level allowances (`BG-20`).
3. Compute each VAT bucket's `CalculatedAmount` (`BT-117`) from the bucket's total taxable basis (`BT-116`), **never** by summing per-line rounded VAT amounts (which breaks `BR-CO-17` by 1–2 cents on multi-line invoices).
4. Reconcile all header totals (`BT-106` through `BT-115`) against the exact equations in [references/business-rules-and-math.md](references/business-rules-and-math.md).

### Step 3 — Classify VAT Categories and Statutory Exemptions
1. Assign every invoice line and document-level allowance/charge an exact UNCL5305 VAT category (`S`, `Z`, `E`, `AE`, `K`, `G`, or `O`).
2. Enforce cross-field tax constraints:
   - **`S` (Standard):** rate must be `> 0`.
   - **`AE` (Reverse Charge)** and **`K` (Intra-Community Supply):** rate must be `0.00`, tax `0.00`, **both** Seller VAT ID (`BT-31`) and Buyer VAT ID (`BT-48`) are mandatory, and an exemption reason (`BT-120`) or code (`BT-121`: `VATEX-EU-AE` / `VATEX-EU-IC`) is required.
   - **`K` (Intra-Community):** Seller and Buyer must be in two **different** EU member states (normalize Greek VAT prefix `GR` -> `EL`; Northern Ireland uses `XI`).
   - **`O` (Not subject to VAT):** omit `<ram:RateApplicablePercent>` / `<cbc:Percent>` entirely (`BR-O-05`).
3. If integrating EU VIES live VAT verification, fail safely when VIES is unavailable: never auto-exempt VAT solely because an upstream VIES call timed out.

### Step 4 — Emit Strictly Ordered, Properly Escaped XML
1. XML-escape all untrusted text fields (`&`, `<`, `>`, `"`, `'`) or use a real DOM/XML serializer — never interpolate raw strings without escaping.
2. In **UN/CEFACT CII D16B**, strictly enforce XSD child element order (details in [references/cii-d16b-sequence-and-ubl-map.md](references/cii-d16b-sequence-and-ubl-map.md)):
   - Inside `<rsm:SupplyChainTradeTransaction>`, emit all `<ram:IncludedSupplyChainTradeLineItem>` elements **before** `<ram:ApplicableHeaderTradeAgreement>`, followed by `<ram:ApplicableHeaderTradeDelivery>`, then `<ram:ApplicableHeaderTradeSettlement>`.
   - Format CII dates as `YYYYMMDD` with `format="102"` using `<udt:DateTimeString format="102">` — except inside `<ram:InvoiceReferencedDocument>/<ram:FormattedIssueDateTime>`, which requires `<qdt:DateTimeString format="102">`.
   - Include `currencyID` on `<ram:TaxTotalAmount currencyID="EUR">`, and include `unitCode` (UN/ECE Rec. 20, e.g., `C62`, `H87`, `HUR`) on `<ram:BilledQuantity>`.
3. For **XRechnung 3.0.2**, enforce all German rules (`BR-DE-1`..`BR-DE-21`), including Seller Contact (`BG-6`: name, phone, email), Buyer Reference / Leitweg-ID (`BT-10`), Electronic Addresses (`BT-34`/`BT-49`), Payment Instructions (`BG-16`), valid ISO 13616 IBAN for SEPA (`30`/`58`), and either Due Date (`BT-9`) or Payment Terms (`BT-20`) when `DuePayableAmount > 0`.

### Step 5 — Package PDF/A-3B Hybrid (ZUGFeRD 2.3 / Factur-X Only)
When generating a visual PDF with embedded XML, read [references/pdfa3-facturx-embedding.md](references/pdfa3-facturx-embedding.md) and ensure:
1. Embed the exact UTF-8 CII XML bytes as `factur-x.xml` with MIME `/Subtype /text#2Fxml`, Catalog `/AF` array, and `/AFRelationship /Alternative` (or `/Data` for `MINIMUM`/`BASIC WL`).
2. Embed all fonts as TrueType/OpenType subsets (unembedded PDF Standard 14 Type 1 fonts fail PDF/A-3B validation).
3. Attach a valid sRGB ICC profile in Catalog `/OutputIntents` (`/S /GTS_PDFA1`).
4. Embed the full XMP metadata packet with `pdfaid:part=3`, `pdfaid:conformance=B`, `fx:*` properties, and the mandatory `pdfaExtension:schemas` block.
5. Verify visual invoice numbers, dates, VAT buckets, and totals match the embedded XML to the exact cent.

### Step 6 — Validate Against Official XSD + Schematron
Never treat well-formed XML alone as valid EN 16931. Validate generated XML against:
1. Official **CII D16B** or **UBL 2.1 XSD** schemas (catches element ordering, datatypes, and namespaces).
2. Official **EN 16931 Schematron** + CIUS Schematron (**KoSIT XRechnung 3.0.2** or **Peppol BIS Billing 3.0**).
3. **veraPDF** (`PDF/A-3B` profile) plus byte-for-byte XML extraction verification for hybrid PDFs.

## Non-Negotiable Invariants (Where Models Usually Fail)

| Failure Mode | Why It Breaks Validation | Mandatory Rule |
|---|---|---|
| CII header emitted before line items | Fails CII D16B XSD `xs:sequence` immediately | Emit all `IncludedSupplyChainTradeLineItem` elements **first** inside `SupplyChainTradeTransaction` |
| IEEE-754 float math (`0.1 + 0.2`) | Causes 1-cent drift failing `BR-CO-10`..`BR-CO-17` or `BR-S-08` | Compute all totals in integer minor units (`BigInt`/cents) and round VAT per `BG-23` bucket, not per line |
| Wrong date namespace in `BG-3` | `udt:DateTimeString` fails XSD inside `FormattedIssueDateTime` | Use `qdt:DateTimeString format="102"` inside `InvoiceReferencedDocument/FormattedIssueDateTime`; `udt:` elsewhere |
| Missing `currencyID` on header tax total | Fails CII/EN 16931 `BR-53` / XSD | Always emit `<ram:TaxTotalAmount currencyID="EUR">` matching `BT-5` |
| Invented Leitweg-ID check digits | Fails KoSIT `BR-DE-15` / portal routing | Compute the final 2 check digits via ISO 7064 Mod 97-10 (`98 - (numericPayload * 100 mod 97)`) |
| Missing Seller Contact (`BG-6`) or `BT-34`/`BT-49` | Fails XRechnung 3.0.2 `BR-DE-2` & Peppol `R010`/`R020` | Always populate Seller `DefinedTradeContact` (name, phone, email) and EAS `schemeID` (`EM`, `0204`, etc.) on both parties |
| `RateApplicablePercent` on VAT category `O` | Fails `BR-O-05` (Not subject to VAT must not carry a rate) | Emit `0.00` for `AE`/`K`/`E`/`G`/`Z`, but **omit** the rate element for `O` |
| Credit Note (`381`) missing `BG-3` or using negative header | Fails `BR-55` or ERP reconciliation | Reference original invoice (`BT-25`/`BT-26`) in `BG-3`; follow profile sign conventions consistently |
| Plain PDF attachment labeled "ZUGFeRD" | Fails `veraPDF` PDF/A-3B and Factur-X parsers | Name file `factur-x.xml`, add `/AF` + `/AFRelationship`, embed fonts + sRGB `OutputIntent`, declare `pdfaExtension:schemas` in XMP |
| Silent VAT exemption on VIES outage | Creates tax liability and violates auditability | Return explicit indeterminate status when VIES is unreachable; require manual confirmation or charge domestic VAT |

## Audit and Review Checklist

When reviewing existing e-invoicing code, XML fixtures, or pull requests, verify every item and report exact rule IDs for any violation:

- [ ] **Profile & URN match:** `BT-24` matches the declared target profile and syntax (`CII` vs `UBL`)
- [ ] **XSD sequence intact:** All CII containers follow strict `D16B` element ordering (`lines -> agreement -> delivery -> settlement`)
- [ ] **Zero-cent math balance:** `BT-106 == sum(BT-131)`, `BT-109 == BT-106 - BT-107 + BT-108`, every `BG-23` bucket basis matches its lines/charges/allowances (`BR-S-08`), `BT-117 == round2(BT-116 * rate / 100)` (`BR-CO-17`), `BT-110 == sum(BT-117)`, `BT-112 == BT-109 + BT-110`, `BT-115 == BT-112 - BT-113 + BT-114`
- [ ] **Tax category compliance:** Correct `VATEX-EU-*` codes (`BT-121`), dual VAT IDs for `AE`/`K`, distinct EU countries for `K`, omitted rate for `O`
- [ ] **XRechnung / Peppol CIUS rules:** Valid `BT-10` (Leitweg-ID Mod 97-10 when B2G), Seller `BG-6`, `BT-34`/`BT-49` with valid EAS `schemeID`, `BG-16` payment means, valid ISO 13616 IBAN for SEPA (`30`/`58`), and `BT-9` or `BT-20` when `BT-115 > 0`
- [ ] **PDF/A-3B integrity (if hybrid):** `factur-x.xml` present, `/AF` linked, fonts embedded, sRGB `OutputIntent` present, `pdfaExtension` XMP complete, round-trip extracted XML identical byte-for-byte
- [ ] **XML safety:** All user-supplied values properly XML-escaped; untrusted inbound XML parsed with DTD/external entity expansion disabled (`CWE-611` XXE protection)

## Official Normative References

- **European Commission eInvoicing (EN 16931):** https://ec.europa.eu/digital-building-blocks/sites/display/DIGITAL/eInvoicing
- **CEN EN 16931 Validation Artifacts:** https://github.com/ConnectingEurope/eInvoicing-EN16931
- **KoSIT XRechnung Specification (DE):** https://xeinkauf.de/xrechnung/
- **KoSIT Validator (Open-Source XSD + Schematron):** https://github.com/itplr-kosit/validator
- **FeRD ZUGFeRD Specification (DE):** https://www.ferd-net.de/
- **FNFE-MPE Factur-X Specification (FR):** https://fnfe-mpe.org/factur-x/
- **Peppol BIS Billing 3.0:** https://docs.peppol.eu/poacc/billing/3.0/
- **OASIS UBL 2.1 Standard:** https://docs.oasis-open.org/ubl/os-UBL-2.1/UBL-2.1.html
- **veraPDF (PDF/A-3 Validator):** https://verapdf.org/
