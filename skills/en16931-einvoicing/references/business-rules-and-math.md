# EN 16931 Business Rules, Integer Math, VAT Categories & Checksums

Use this reference when implementing calculation engines, tax classifiers, credit notes, or checksum validators.

## 1. Exact Minor-Unit Integer Arithmetic

EN 16931 allows at most **2 decimal places** on monetary totals (`EUR`, `USD`, `GBP`, etc.) and enforces strict balance across header totals and VAT breakdowns. Using IEEE-754 floating-point numbers (`number` in JS/TS, `float`/`double` in Python/Java/Go/Rust) introduces rounding drift on quantities, discounts, and multi-rate VAT.

### Recommended Internal Representation
- Store all monetary amounts as integer minor units (`BigInt` cents in TypeScript/JavaScript, `i64`/`i128` cents in Rust, `Decimal` in Python/C#/Java).
- For unit prices (`BT-146`) and quantities (`BT-129`) that allow more than 2 decimal places (e.g., `0.0045 EUR` per API call or `2.5` hours), compute with exact rational / scaled integers (`10^4` or `10^6`) and round **once** to integer cents using symmetric half-away-from-zero when finalizing `BT-131`.

### Mandatory EN 16931 Calculation Equations

| Rule ID | Formula | Notes |
|---|---|---|
| `BT-131` (Line net) | `round2((BT-129 * (BT-146 / BT-149)) + sum(lineCharges) - sum(lineAllowances))` | `BT-149` (base quantity) defaults to `1` when omitted |
| `BR-CO-10` | `BT-106 = sum(BT-131)` | Sum of all invoice line net amounts |
| `BR-CO-11` | `BT-107 = sum(BG-20 document allowances)` | Sum of document-level allowances (`ChargeIndicator = false`) |
| `BR-CO-12` | `BT-108 = sum(BG-21 document charges)` | Sum of document-level charges (`ChargeIndicator = true`) |
| `BR-CO-13` | `BT-109 = BT-106 - BT-107 + BT-108` | Invoice total amount without VAT (`TaxBasisTotalAmount`) |
| `BR-S-08` / `BR-*-08` | For each `(cat, rate)` bucket: `BT-116 = sum(lines) + sum(docCharges) - sum(docAllowances)` | Every line & document allowance/charge must appear in a matching `BG-23` bucket |
| `BR-CO-17` | For each `BG-23` bucket: `BT-117 = round2(BT-116 * BT-119 / 100)` | Calculate VAT **per bucket**, never by summing per-line rounded VAT |
| `BR-CO-14` | `BT-110 = sum(BT-117)` | Invoice total VAT amount (`TaxTotalAmount`) |
| `BR-CO-15` | `BT-112 = BT-109 + BT-110` | Invoice total amount with VAT (`GrandTotalAmount`) |
| `BR-CO-16` | `BT-115 = BT-112 - BT-113 + BT-114` | Amount due for payment (`DuePayableAmount`; `BT-113` prepaid, `BT-114` rounding) |

### Worked Mixed-Rate Example (Zero-Cent Reconciliation)
- Line 1 (`S`, `19%`): `3 * 19.99 = 59.97`
- Line 2 (`S`, `7%`): `2 * 12.50 = 25.00`
- Document Charge (`S`, `19%`): Shipping `5.00`
- Document Allowance (`S`, `19%`): Loyalty Discount `4.97`
- Totals:
  - `BT-106` (Lines) = `59.97 + 25.00 = 84.97`
  - `BT-107` (Allowances) = `4.97`
  - `BT-108` (Charges) = `5.00`
  - `BT-109` (Tax Basis) = `84.97 - 4.97 + 5.00 = 85.00`
  - Bucket `S:19.00`: `BT-116 = 59.97 + 5.00 - 4.97 = 60.00`, `BT-117 = round2(60.00 * 19 / 100) = 11.40`
  - Bucket `S:7.00`: `BT-116 = 25.00`, `BT-117 = round2(25.00 * 7 / 100) = 1.75`
  - `BT-110` (Total VAT) = `11.40 + 1.75 = 13.15`
  - `BT-112` (Grand Total) = `85.00 + 13.15 = 98.15`
  - `BT-115` (Due Payable, `BT-113 = 0`) = `98.15`

### Tax-Inclusive Commerce Orders (e.g., Retail / E-Commerce Carts)
When converting gross (tax-inclusive) order lines into net EN 16931 lines:
1. Back-calculate net cents per line: `netCents = round(grossCents * 10000 / (10000 + rateBps))`.
2. Recompute `BT-117` from each bucket's summed net `BT-116`.
3. If `BT-109 + BT-110` differs from the buyer's paid gross total by `±1` cent due to basket-level rounding, adjust a single net line or emit a documented `BT-114` (`RoundingAmount`) — never emit an invoice where `BT-109 + BT-110 != BT-112`.

## 2. UNCL5305 VAT Category Matrix

| Code | Meaning | Rate (`BT-119`) | Seller / Buyer VAT IDs | Mandatory Exemption (`BT-120` / `BT-121`) | Key Rules |
|---|---|---|---|---|---|
| `S` | Standard rate (incl. reduced rates like 7% / 10%) | `> 0.00` | Seller `BT-31` or `BT-32` | None (must omit exemption reason) | `BR-S-01`..`BR-S-10` |
| `Z` | Zero-rated goods | `0.00` | Seller `BT-31` or `BT-32` | None required | `BR-Z-01`..`BR-Z-10` |
| `E` | Exempt from VAT (e.g., small business / medical / education) | `0.00` | Seller `BT-31` or `BT-32` | **Required** (`BT-120` text and/or `BT-121` code, e.g., `VATEX-EU-O` or national clause) | `BR-E-01`..`BR-E-10` |
| `AE` | VAT Reverse Charge (cross-border EU B2B services / domestic reverse charge) | `0.00` | **Both** Seller (`BT-31`) AND Buyer (`BT-48`) required | **Required** (`BT-121`: `VATEX-EU-AE`, `BT-120`: "Reverse charge") | `BR-AE-01`..`BR-AE-10` |
| `K` | Intra-Community supply of goods (EU B2B) | `0.00` | **Both** Seller (`BT-31`) AND Buyer (`BT-48`) in **two different** EU states | **Required** (`BT-121`: `VATEX-EU-IC`) | `BR-IC-01`..`BR-IC-12` |
| `G` | Free export item (outside EU) | `0.00` | Seller `BT-31` or `BT-32` | **Required** (`BT-121`: `VATEX-EU-G`) | `BR-G-01`..`BR-G-10` |
| `O` | Services outside scope of VAT | **OMIT element** | Not required (`BR-O-02`) | **Required** (`BT-121`: `VATEX-EU-O`) | `BR-O-01`..`BR-O-14` |

> **Critical Trap (`BR-O-05`):** For category `O`, do **not** emit `<ram:RateApplicablePercent>0.00</ram:RateApplicablePercent>` or `<cbc:Percent>0.00</cbc:Percent>`. The rate element must be omitted completely on both lines and `BG-23`.

## 3. Document TypeCodes (`BT-3`) and Credit Notes (`381`)

| TypeCode | Meaning | Typical Usage |
|---|---|---|
| `380` | Commercial invoice | Standard B2B/B2G invoice |
| `381` | Credit note | Full or partial refund / credit referencing an original invoice |
| `384` | Corrected invoice | Replacement invoice correcting errors on an earlier invoice |
| `389` | Self-billed invoice | Buyer-issued invoice on behalf of seller |
| `326` | Partial invoice | Milestone or partial delivery billing |
| `875` / `876` / `877` | Partial/final construction invoices | German construction billing (permitted in XRechnung 3.0) |

### Credit Note (`381`) Engineering Rules
1. Always populate `BG-3` (`Preceding Invoice Reference`): `BT-25` (original invoice number) and `BT-26` (original issue date). In CII, remember `<ram:FormattedIssueDateTime><qdt:DateTimeString format="102">YYYYMMDD</qdt:DateTimeString></ram:FormattedIssueDateTime>`.
2. **Sign convention:** In EN 16931 / Peppol UBL `CreditNote` (`381`), line quantities (`CreditedQuantity`), line totals (`LineExtensionAmount`), tax totals, and `PayableAmount` are expressed as **positive numbers** because the document type `381` carries the credit semantic. Item net price (`BT-146`) must **never** be negative (`BR-27`).
3. If reversing a prior invoice for German GoBD compliance, never overwrite or delete the original invoice record; issue a new immutable `381` document with a fresh gapless sequence number referencing `BT-25`.

## 4. KoSIT Leitweg-ID Validation (ISO 7064 Mod 97-10)

German public-sector (`B2G`) XRechnung invoices route via a **Leitweg-ID** in `BT-10` (`BuyerReference`) and optionally `BT-49` (`schemeID="0204"`).

### Syntax
```text
<gross: 2..12 digits>[-<fine: 1..30 ASCII alphanumeric chars>]-<check: 2 digits>
```
Regex: `^(\d{2,12})(?:-([A-Za-z0-9]{1,30}))?-(\d{2})$`

### Check-Digit Algorithm (`ISO 7064 Mod 97-10`)
1. Concatenate `gross` + `uppercase(fine)` (omit hyphens).
2. Convert every ASCII letter `A`–`Z` to two digits (`A -> 10`, `B -> 11`, ..., `Z -> 35`); keep digits `0`–`9` unchanged.
3. Append `"00"` to the numeric string and compute `expected = 98 - (BigInt(numeric + "00") % 97)`.
4. Zero-pad `expected` to 2 digits (`"01"`–`"98"`). It must equal the trailing 2-digit check field.

### Verified Test Vectors
- `gross="04011000"`, `fine="1234512345"` -> numeric `"04011000123451234500"` -> `mod 97 = 92` -> `98 - 92 = 06` -> **`04011000-1234512345-06`**
- `gross="991"`, `fine="12345AB"` -> numeric `"99112345101100"` -> `mod 97 = 57` -> `98 - 57 = 41` -> **`991-12345AB-41`**

## 5. ISO 13616 IBAN Mod-97 Validation

Required for SEPA credit transfers (`BT-81` = `30` or `58`) in `BT-84`:
1. Strip whitespace and uppercase (`^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$`; verify country-specific length such as `DE = 22`, `FR = 27`, `AT = 20`, `NL = 18`).
2. Move the first 4 characters to the end: `rearranged = iban.slice(4) + iban.slice(0, 4)`.
3. Replace `A`–`Z` with `10`–`35` (`charCode - 55`).
4. Valid if and only if `BigInt(numeric) % 97n === 1n`.
5. Verified test vector: `DE89370400440532013000` -> `370400440532013000131489 % 97 = 1` (valid).

## 6. EU VAT ID Syntax and VIES Fail-Safe Rules

- **Prefix normalization:** Greece uses `EL` in VAT IDs (even though its ISO 3166 country code is `GR`). Northern Ireland uses `XI` for EU goods trade under the Windsor Framework.
- **Format check first:** Validate country prefix + national regex before making network calls (e.g., `DE\d{9}`, `FR[A-HJ-NP-Z0-9]{2}\d{9}`, `ATU\d{8}`, `NL\d{9}B\d{2}`, `BE[01]\d{9}`, `IT\d{11}`, `PL\d{10}`).
- **Fail-safe VIES policy:** Member-state VIES backends experience frequent maintenance windows. Cache verified `(vatId, valid, consultationNumber, checkedAt)` snapshots with bounded TTL, and **never** automatically apply 0% `AE`/`K` tax when VIES returns `MS_UNAVAILABLE` or times out — surface an explicit retry/manual-verification state instead.
