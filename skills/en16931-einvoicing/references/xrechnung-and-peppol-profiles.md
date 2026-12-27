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

## 2. German XRechnung 3.0.2 Business Rules (`BR-DE-1`..`BR-DE-21`)

XRechnung 3.0.2 layers stricter German rules on top of CEN EN 16931-1:

| Rule ID | Mandatory Requirement | Common Fix |
|---|---|---|
| `BR-DE-1` | Payment Instructions (`BG-16`) must be present | Emit `SpecifiedTradeSettlementPaymentMeans` / `cac:PaymentMeans` with valid `BT-81` code (`58` SEPA, `30` credit transfer, `59` SEPA direct debit, `48` bank card) |
| `BR-DE-2` | Seller Contact (`BG-6`) must be present | Populate `DefinedTradeContact` / `cac:Contact` with `BT-41`, `BT-42`, `BT-43` |
| `BR-DE-3` / `BR-DE-4` | Seller city (`BT-37`) and postal code (`BT-38`) required | Do not leave seller address fields blank |
| `BR-DE-5` / `BR-DE-6` / `BR-DE-7` | Seller contact name (`BT-41`), phone (`BT-42`), and email (`BT-43`) all mandatory | Include a real billing desk name/department, phone number, and email address |
| `BR-DE-8` / `BR-DE-9` | Buyer city (`BT-52`) and postal code (`BT-53`) required | Validate buyer postal address before XML serialization |
| `BR-DE-10` / `BR-DE-11` | Deliver-to city (`BT-77`) and postal code (`BT-78`) required when `BG-15` is present | Only emit `BG-15` if full delivery postal address is known |
| `BR-DE-13` | Payment means `BT-81` must use XRechnung-permitted UNCL4461 codes | Use `58` (SEPA credit transfer), `30` (credit transfer), `59` (SEPA direct debit), `48` (bank card), `49` (direct debit), `57` (standing agreement), `97` (clearing), or `ZZZ` |
| `BR-DE-14` | VAT rate (`BT-119`) is mandatory on `BG-23` unless category is `O` | Emit `0.00` for `AE`/`K`/`E`/`G`/`Z`; omit for `O` |
| `BR-DE-15` | Buyer Reference (`BT-10`) is mandatory | For B2G use validated KoSIT Leitweg-ID; for B2B use buyer's reference, PO, or agreed fallback string |
| `BR-DE-16` | Seller VAT ID (`BT-31`), Tax Registration (`BT-32`), or Tax Representative VAT ID (`BT-63`) must exist | Always include `schemeID="VA"` (`USt-IdNr.`) or `schemeID="FC"` (`Steuernummer`) |
| `BR-DE-17` | `BT-3` TypeCode restricted to `326`, `380`, `384`, `389`, `381`, `875`, `876`, `877` | Reject non-compliant TypeCodes before export |
| `BR-DE-18` | Structured Skonto (early-payment discount) syntax in `BT-20` when used | Follow the KoSIT `BR-DE-18` `#SKONTO#` line format (days, percentage, and optional basis amount per the XRechnung 3.0.2 specification) |
| `BR-DE-19` | SEPA / credit transfer (`BT-81` = `58` or `30`) requires `BG-17` (`BT-84` IBAN) | Validate ISO 13616 Mod-97 IBAN and strip spaces |
| `BR-DE-20` | SEPA direct debit (`BT-81` = `59`) requires `BT-89` (mandate), `BT-90` (creditor ID), and `BT-91` (debited IBAN) | Validate all 3 SEPA mandate fields together |
| `BR-DE-21` | `BT-24` must match the exact XRechnung 3.0 URN | Use `urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0` |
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
java -jar validationtool-<version>-standalone.jar \
  -s xrechnung-validator-configuration/scenarios.xml \
  -r xrechnung-validator-configuration \
  -h \
  invoice.xml
```
- Exit code `0` indicates full XSD + EN 16931 Schematron + XRechnung CIUS conformance.
- Inspect the generated `*-report.xml` / `*-report.html` for exact rule IDs (`BR-*`, `BR-DE-*`) and XPath locations.

### veraPDF (PDF/A-3B Conformance for ZUGFeRD 2.3 / Factur-X)
```bash
verapdf --flavour 3b --format mrr invoice-zugferd.pdf
```
- Confirm `isCompliant="true"` for ISO 19005-3 (`PDF/A-3B`), then extract `factur-x.xml` from the PDF and run it through the KoSIT / EN 16931 Schematron validator above.
