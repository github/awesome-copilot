# XRechnung 3.0.2, ZUGFeRD 2.3 / Factur-X & Peppol Profiles

Use this reference when configuring CIUS customization identifiers, German `BR-DE-*` rules, EAS endpoint codes, UN/ECE unit codes, or offline KoSIT/Schematron validation.

## 1. Authoritative Profile Identifiers (`BT-24` and `BT-23`)

| Profile | Syntax | `BT-24` Customization / Guideline ID | `BT-23` Business Process ID |
|---|---|---|---|
| **XRechnung 3.0.2** | CII D16B or UBL 2.1 | `urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0` | `urn:fdc:peppol.eu:2017:poacc:billing:01:1.0` |
| **Peppol BIS Billing 3.0** | UBL 2.1 | `urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0` | `urn:fdc:peppol.eu:2017:poacc:billing:01:1.0` |
| **ZUGFeRD 2.3 / Factur-X EN 16931** | CII D16B | `urn:cen.eu:en16931:2017` | Optional |
| **ZUGFeRD 2.3 / Factur-X BASIC** | CII D16B | `urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic` | Optional |
| **ZUGFeRD 2.3 / Factur-X BASIC WL** | CII D16B | `urn:factur-x.eu:1p0:basicwl` | Optional |
| **ZUGFeRD 2.3 / Factur-X MINIMUM** | CII D16B | `urn:factur-x.eu:1p0:minimum` | Optional |
| **ZUGFeRD 2.3 / Factur-X EXTENDED** | CII D16B | `urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended` | Optional |

> **Note:** Under Germany's § 14 UStG B2B e-invoicing mandate (phased 2025–2028), `MINIMUM` and `BASIC WL` profiles do **not** satisfy EN 16931 invoice-line requirements. Use **EN 16931**, **EXTENDED**, or **XRechnung 3.0.2**.

## 2. German XRechnung 3.0.2 Business Rules (`BR-DE-1`..`BR-DE-31`)

XRechnung 3.0.2 (`itplr-kosit/xrechnung-schematron` `v2.5.0`) layers stricter German rules on top of CEN EN 16931-1:

| Rule ID | Mandatory Requirement | Common Fix |
|---|---|---|
| `BR-DE-1` | Payment Instructions (`BG-16`) must be present | Emit `SpecifiedTradeSettlementPaymentMeans` / `cac:PaymentMeans` with a valid `BT-81` code |
| `BR-DE-2` | Seller Contact (`BG-6`) must be present | Populate `DefinedTradeContact` / `cac:Contact` with `BT-41`, `BT-42`, `BT-43` |
| `BR-DE-3` / `BR-DE-4` | Seller city (`BT-37`) and postal code (`BT-38`) required | Do not leave seller address fields blank |
| `BR-DE-5` / `BR-DE-6` / `BR-DE-7` | Seller contact point (`BT-41`), telephone (`BT-42`), and email (`BT-43`) all mandatory | Include a real billing desk name/department, phone number, and email address |
| `BR-DE-8` / `BR-DE-9` | Buyer city (`BT-52`) and postal code (`BT-53`) required | Validate buyer postal address before XML serialization |
| `BR-DE-10` / `BR-DE-11` | Deliver-to city (`BT-77`) and postal code (`BT-78`) required when `BG-15` is present | Only emit `BG-15` if full delivery postal address is known |
| `BR-DE-14` | VAT category rate (`BT-119`) is mandatory on `BG-23` (except where EN 16931 omits it for `O`) | Emit `0.00` for `AE`/`K`/`E`/`G`/`Z`; omit for `O` (`BR-O-05`) |
| `BR-DE-15` | Buyer Reference (`BT-10`) is mandatory | For B2G use a Leitweg-ID (and separately validate its ISO 7064 Mod 97-10 check digits for portal routing); for B2B use buyer's reference, PO, or agreed fallback |
| `BR-DE-16` | When VAT category `S`, `Z`, `E`, `AE`, `K`, `G`, `L`, or `M` is used, at least one of `BT-31`, `BT-32`, or `BG-11` (Seller Tax Representative) must exist | Include `schemeID="VA"` (`USt-IdNr.`), `schemeID="FC"` (`Steuernummer`), or `BG-11` |
| `BR-DE-17` | `BT-3` TypeCode restricted to `326`, `380`, `384`, `389`, `381`, `875`, `876`, `877` | Reject non-compliant TypeCodes before export |
| `BR-DE-18` | Structured Skonto (early-payment discount) syntax in `BT-20` when used | Follow the KoSIT `BR-DE-18` `#SKONTO#` line format (days, percentage, and optional basis amount per the XRechnung 3.0.2 specification) |
| `BR-DE-19` | SEPA credit transfer (`BT-81` = `58`) requires `BT-84` to be a valid IBAN | Validate ISO 13616 national BBAN + Mod-97 for `58`; generic credit transfer (`30`) may use a non-IBAN account identifier |
| `BR-DE-20` | SEPA direct debit (`BT-81` = `59`) requires `BT-91` (Debited account identifier) to be a valid IBAN | Validate ISO 13616 national BBAN + Mod-97 on `BT-91` |
| `BR-DE-21` | `BT-24` must syntactically match the XRechnung specification identifier | Use `urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0` |
| `BR-DE-22` | Embedded binary attachment filenames (`BT-125` `@filename`) must be unique | Deduplicate attachment filenames across `BG-24` entries |
| `BR-DE-23-a/b` | Credit transfers (`BT-81` = `30` or `58`) must include `BG-17` (`CREDIT TRANSFER`) and omit `BG-18`/`BG-19` | Emit `PayeePartyCreditorFinancialAccount` / `cac:PayeeFinancialAccount` without card/direct-debit groups |
| `BR-DE-24-a/b` | Payment cards (`BT-81` = `48`, `54`, `55`) must include `BG-18` (`PAYMENT CARD INFORMATION`) and omit `BG-17`/`BG-19` | Emit only card details when using card payment codes |
| `BR-DE-25-a/b` | SEPA direct debit (`BT-81` = `59` only — XRechnung 3.0.2 / `v2.5.0` does not include non-SEPA code `49` in `BR-DE-25`) must include `BG-19` (`DIRECT DEBIT`) and omit `BG-17`/`BG-18` (while `BG-19` is prohibited for `30`/`58` by `BR-DE-23-b` and `48`/`54`/`55` by `BR-DE-24-b`) | Emit `BG-19` without credit-transfer (`BG-17`, including `BT-86`) or card (`BG-18`) elements |
| `BR-DE-26` | Corrected invoice (`BT-3` = `384`) must include at least one `BG-3` (`PRECEDING INVOICE REFERENCE`) | Populate `BG-3` with `BT-25` referencing the corrected invoice |
| `BR-DE-27` / `BR-DE-28` | Seller contact phone (`BT-42`) must contain at least 3 digits; email (`BT-43`) must have one `@` flanked by >= 2 non-space/non-dot characters | Validate `BT-42` and `BT-43` formats before XML serialization |
| `BR-DE-30` / `BR-DE-31` (+ `PEPPOL-EN16931-R061`) | Whenever `BG-19` (`DIRECT DEBIT`) is present (for `59` or non-SEPA `49`), `BT-89` (mandate reference, `R061`, replacing `BR-DE-29`), `BT-90` (creditor ID, `BR-DE-30`), and `BT-91` (debited account ID, `BR-DE-31`) must be transmitted | Always populate `BT-89`, `BT-90`, and `BT-91` alongside `BG-19` |
| `PEPPOL-EN16931-R010` / `R020` | Buyer (`BT-49`) and Seller (`BT-34`) Electronic Addresses mandatory in XRechnung 3.0 and Peppol | Always supply `URIID[@schemeID]` (CII) or `EndpointID[@schemeID]` (UBL) |

## 3. Common Electronic Address Schemes (EAS for `BT-34` / `BT-49`)

| `schemeID` | Scheme Description | Example Value |
|---|---|---|
| `EM` | Electronic mail (SMTP) — most common for B2B XRechnung | `billing@example.com` |
| `0204` | German Leitweg-ID (B2G routing) | `04011000-1234512345-06` |
| `9930` | Germany VAT Number (`USt-IdNr.`) | `DE123456789` |
| `0088` | GS1 Global Location Number (GLN / EAN) | `4012345000009` |
| `0009` | France SIRET | `73282932000074` |
| `0106` | Netherlands Chamber of Commerce (KVK) | `12345678` |
| `0208` | Belgium Crossroads Bank for Enterprises (CBE) | `0123456789` |
| `0190` | Netherlands OIN | `00000001003214345000` |
| `0184` | Denmark DIGSTORG (CVR) | `12345678` |
| `0007` | Sweden Organizationsnummer | `5560123456` |

## 4. Common UN/ECE Recommendation 20 Unit Codes (`BT-130`)

Never pass free-text units such as `"pcs"`, `"hours"`, or `"kg"` in `unitCode`. Always emit official UN/ECE Rec. 20 / Rec. 21 codes:

| Code | Meaning |
|---|---|
| `C62` | One / unit (generic countable unit, safest default for SaaS/items) |
| `H87` | Piece (physical goods) |
| `HUR` | Hour |
| `DAY` | Day |
| `MON` | Month |
| `ANN` | Year |
| `LS` | Lump sum / fixed fee |
| `KGM` | Kilogram |
| `LTR` | Liter |
| `MTR` | Meter |
| `MTK` | Square meter |
| `KWH` | Kilowatt-hour |

## 5. Offline Validation Pipeline (XSD + Schematron + PDF/A-3B)

Download pinned release archives from official repositories and verify checksums before running in CI:

### KoSIT Validator (Official German XRechnung & EN 16931 Validator)
```bash
java -jar validator-<version>-standalone.jar \
  -s xrechnung-validator-configuration/scenarios.xml \
  -r xrechnung-validator-configuration \
  -h \
  invoice.xml
```
- Note: KoSIT renamed the standalone artifact from `validationtool-*` to `validator-*` in `v1.5.1`.
- Do **not** rely on a zero exit code alone as proof of XRechnung conformance: depending on validator version, flags, or fallback scenario matching, report generation can complete with exit code `0` even when the intended XRechnung 3.0.2 scenario did not accept the document. In CI, verify **both** an acceptance-enforcing exit status (in `validator >= 1.5.1`, positive exit codes report rejected file counts) **and** inspect the generated `*-report.xml` (or use `-c <assertions-file>`) to confirm an `accepted` assessment under the exact intended XRechnung / EN 16931 scenario, along with any `BR-*`/`BR-DE-*` diagnostics.

### veraPDF (PDF/A-3B Conformance for ZUGFeRD 2.3 / Factur-X)
```bash
verapdf --flavour 3b --format mrr invoice-zugferd.pdf
```
- Confirm `isCompliant="true"` for ISO 19005-3 (`PDF/A-3B`), then extract `factur-x.xml` from the PDF and validate it with the XSD + Schematron artifact matching its declared `BT-24` profile (Factur-X `MINIMUM`, `BASIC WL`, `BASIC`, `EN 16931`, or `EXTENDED` — apply XRechnung CIUS rules only when `BT-24` declares the XRechnung profile).
