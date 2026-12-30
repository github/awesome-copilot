# UN/CEFACT CII D16B Element Sequence & OASIS UBL 2.1 Mapping

Use this reference when building or debugging XML generators, parsers, or format converters for EN 16931.

## 1. UN/CEFACT CII D16B Mandatory Namespaces

Every CII D16B (`SCRDM` / `EN 16931`) invoice root element **must** declare these exact namespace URIs:

```xml
<rsm:CrossIndustryInvoice
  xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
  xmlns:qdt="urn:un:unece:uncefact:data:standard:QualifiedDataType:100"
  xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
  xmlns:xs="http://www.w3.org/2001/XMLSchema"
  xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
```

## 2. Strict CII D16B XSD Child Element Sequence

UN/CEFACT CII uses `xs:sequence` everywhere. Placing any child out of order fails XSD validation even when all semantic business terms are present.

### Top-Level `rsm:CrossIndustryInvoice`
1. `rsm:ExchangedDocumentContext`
   1. `ram:BusinessProcessSpecifiedDocumentContextParameter/ram:ID` (`BT-23`, required in XRechnung 3.0)
   2. `ram:GuidelineSpecifiedDocumentContextParameter/ram:ID` (`BT-24`, mandatory)
2. `rsm:ExchangedDocument`
   1. `ram:ID` (`BT-1`)
   2. `ram:TypeCode` (`BT-3`)
   3. `ram:IssueDateTime/udt:DateTimeString[@format="102"]` (`BT-2`)
   4. `ram:IncludedNote` (`BG-1`: `ram:Content` then optional `ram:SubjectCode`)
3. `rsm:SupplyChainTradeTransaction` — **lines MUST precede header containers!**
   1. `ram:IncludedSupplyChainTradeLineItem` (`BG-25`, 1..N)
   2. `ram:ApplicableHeaderTradeAgreement`
   3. `ram:ApplicableHeaderTradeDelivery`
   4. `ram:ApplicableHeaderTradeSettlement`

### Inside `ram:IncludedSupplyChainTradeLineItem` (`BG-25`)
1. `ram:AssociatedDocumentLineDocument` (`ram:LineID`, optional `ram:IncludedNote/ram:Content`)
2. `ram:SpecifiedTradeProduct` (`ram:GlobalID`, `ram:SellerAssignedID`, `ram:BuyerAssignedID`, `ram:Name`, `ram:Description`, `ram:ApplicableProductCharacteristic`, `ram:DesignatedProductClassification`, `ram:OriginTradeCountry`)
3. `ram:SpecifiedLineTradeAgreement`
   1. `ram:BuyerOrderReferencedDocument` (optional `BT-132`)
   2. `ram:GrossPriceProductTradePrice` (`ram:ChargeAmount`, optional `ram:BasisQuantity`, optional `ram:AppliedTradeAllowanceCharge`)
   3. `ram:NetPriceProductTradePrice` (`ram:ChargeAmount` [`BT-146`], optional `ram:BasisQuantity` [`BT-149`])
4. `ram:SpecifiedLineTradeDelivery` (`ram:BilledQuantity[@unitCode]` [`BT-129`/`BT-130`])
5. `ram:SpecifiedLineTradeSettlement`
   1. `ram:ApplicableTradeTax` (`ram:TypeCode`=`VAT`, `ram:CategoryCode`, `ram:RateApplicablePercent` [omit for `O`])
   2. `ram:BillingSpecifiedPeriod` (optional `ram:StartDateTime`, `ram:EndDateTime`)
   3. `ram:SpecifiedTradeAllowanceCharge` (0..N line allowances/charges)
   4. `ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount` (`BT-131`)
   5. `ram:AdditionalReferencedDocument` (optional `BT-128`)
   6. `ram:ReceivableSpecifiedTradeAccountingAccount` (optional `BT-133`)

### Inside `ram:ApplicableHeaderTradeAgreement`
1. `ram:BuyerReference` (`BT-10`, mandatory in XRechnung 3.0)
2. `ram:SellerTradeParty` (`BG-4`)
3. `ram:BuyerTradeParty` (`BG-7`)
4. `ram:SellerTaxRepresentativeTradeParty` (`BG-11`, optional)
5. `ram:SellerOrderReferencedDocument` (`BT-14`, optional)
6. `ram:BuyerOrderReferencedDocument` (`BT-13`, optional)
7. `ram:ContractReferencedDocument` (`BT-12`, optional)
8. `ram:AdditionalReferencedDocument` (`BG-24`, `BT-17`/`BT-18`, optional)
9. `ram:SpecifiedProcuringProject` (`BT-11`, optional)

### Inside `ram:SellerTradeParty` and `ram:BuyerTradeParty`
1. `ram:ID` (`BT-29` / `BT-46`, optional)
2. `ram:GlobalID` (optional, with `@schemeID`)
3. `ram:Name` (`BT-27` / `BT-44`, mandatory)
4. `ram:Description` (`BT-33`, seller legal info, optional)
5. `ram:SpecifiedLegalOrganization` (`ram:ID`, `ram:TradingBusinessName`)
6. `ram:DefinedTradeContact` (`ram:PersonName`, `ram:DepartmentName`, `ram:TelephoneUniversalCommunication/ram:CompleteNumber`, `ram:EmailURIUniversalCommunication/ram:URIID`)
7. `ram:PostalTradeAddress` (`ram:PostcodeCode`, `ram:LineOne`, `ram:LineTwo`, `ram:LineThree`, `ram:CityName`, `ram:CountryID`, `ram:CountrySubDivisionName`)
8. `ram:URIUniversalCommunication/ram:URIID[@schemeID]` (`BT-34` / `BT-49`)
9. `ram:SpecifiedTaxRegistration/ram:ID[@schemeID]` (`VA` for VAT ID, `FC` for fiscal/tax number)

### Inside `ram:ApplicableHeaderTradeSettlement`
1. `ram:CreditorReferenceID` (`BT-90`, optional SEPA direct debit)
2. `ram:PaymentReference` (`BT-83`, optional)
3. `ram:TaxCurrencyCode` (`BT-6`, optional when accounting currency differs from `BT-5`)
4. `ram:InvoiceCurrencyCode` (`BT-5`, mandatory)
5. `ram:PayeeTradeParty` (`BG-10`, optional)
6. `ram:SpecifiedTradeSettlementPaymentMeans` (`BG-16`: `ram:TypeCode`, `ram:Information`, `ram:ApplicableTradeSettlementFinancialCard`, `ram:PayerPartyDebtorFinancialAccount`, `ram:PayeePartyCreditorFinancialAccount`, `ram:PayeeSpecifiedCreditorFinancialInstitution`)
7. `ram:ApplicableTradeTax` (`BG-23`, 1..N):
   - Sequence: `ram:CalculatedAmount`, `ram:TypeCode`, `ram:ExemptionReason`, `ram:BasisAmount`, `ram:CategoryCode`, `ram:ExemptionReasonCode`, `ram:TaxPointDate`, `ram:DueDateTypeCode`, `ram:RateApplicablePercent` (omit when `CategoryCode == O`)
8. `ram:BillingSpecifiedPeriod` (`BG-14`: `ram:StartDateTime`, `ram:EndDateTime`)
9. `ram:SpecifiedTradeAllowanceCharge` (`BG-20`/`BG-21`: `ram:ChargeIndicator/udt:Indicator`, `ram:CalculationPercent`, `ram:BasisAmount`, `ram:ActualAmount`, `ram:ReasonCode`, `ram:Reason`, `ram:CategoryTradeTax`)
10. `ram:SpecifiedTradePaymentTerms` (`ram:Description` [`BT-20`], `ram:DueDateDateTime/udt:DateTimeString[@format="102"]` [`BT-9`], `ram:DirectDebitMandateID` [`BT-89`])
11. `ram:SpecifiedTradeSettlementHeaderMonetarySummation` (`BG-22`):
    - `ram:LineTotalAmount` (`BT-106`)
    - `ram:ChargeTotalAmount` (`BT-108`)
    - `ram:AllowanceTotalAmount` (`BT-107`)
    - `ram:TaxBasisTotalAmount` (`BT-109`)
    - `ram:TaxTotalAmount[@currencyID]` (`BT-110`, optional second for `BT-111`)
    - `ram:RoundingAmount` (`BT-114`, optional)
    - `ram:GrandTotalAmount` (`BT-112`)
    - `ram:TotalPrepaidAmount` (`BT-113`, optional)
    - `ram:DuePayableAmount` (`BT-115`)
12. `ram:InvoiceReferencedDocument` (`BG-3`, 0..N):
    - `ram:IssuerAssignedID` (`BT-25`)
    - `ram:FormattedIssueDateTime/qdt:DateTimeString[@format="102"]` (`BT-26` — note **`qdt:`** prefix, NOT `udt:`!)
13. `ram:ReceivableSpecifiedTradeAccountingAccount` (`BT-19`, optional)

## 3. Semantic Term Mapping: EN 16931 BT/BG to CII D16B and UBL 2.1

| Term | Semantic Name | UN/CEFACT CII D16B Path | OASIS UBL 2.1 (`Invoice`) Path |
|---|---|---|---|
| `BT-1` | Invoice number | `rsm:ExchangedDocument/ram:ID` | `cbc:ID` |
| `BT-2` | Issue date | `rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString[@format="102"]` (`YYYYMMDD`) | `cbc:IssueDate` (`YYYY-MM-DD`) |
| `BT-3` | Invoice type code | `rsm:ExchangedDocument/ram:TypeCode` | `cbc:InvoiceTypeCode` (`cbc:CreditNoteTypeCode` on `CreditNote`) |
| `BT-5` | Invoice currency code | `.../ram:ApplicableHeaderTradeSettlement/ram:InvoiceCurrencyCode` | `cbc:DocumentCurrencyCode` |
| `BT-9` | Payment due date | `.../ram:SpecifiedTradePaymentTerms/ram:DueDateDateTime/udt:DateTimeString[@format="102"]` | `cbc:DueDate` |
| `BT-10` | Buyer reference / Leitweg-ID | `.../ram:ApplicableHeaderTradeAgreement/ram:BuyerReference` | `cbc:BuyerReference` |
| `BT-13` | Purchase order reference | `.../ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID` | `cac:OrderReference/cbc:ID` |
| `BT-20` | Payment terms | `.../ram:SpecifiedTradePaymentTerms/ram:Description` | `cac:PaymentTerms/cbc:Note` |
| `BT-23` | Business process type | `rsm:ExchangedDocumentContext/ram:BusinessProcessSpecifiedDocumentContextParameter/ram:ID` | `cbc:ProfileID` |
| `BT-24` | Specification identifier | `rsm:ExchangedDocumentContext/ram:GuidelineSpecifiedDocumentContextParameter/ram:ID` | `cbc:CustomizationID` |
| `BT-25` | Preceding invoice reference | `.../ram:InvoiceReferencedDocument/ram:IssuerAssignedID` | `cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID` |
| `BT-26` | Preceding invoice issue date | `.../ram:InvoiceReferencedDocument/ram:FormattedIssueDateTime/qdt:DateTimeString[@format="102"]` | `cac:BillingReference/cac:InvoiceDocumentReference/cbc:IssueDate` |
| `BT-27` | Seller name | `.../ram:SellerTradeParty/ram:Name` | `cac:AccountingSupplierParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName` |
| `BT-31` | Seller VAT identifier | `.../ram:SellerTradeParty/ram:SpecifiedTaxRegistration/ram:ID[@schemeID="VA"]` | `cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID="VAT"]/cbc:CompanyID` |
| `BT-34` | Seller electronic address | `.../ram:SellerTradeParty/ram:URIUniversalCommunication/ram:URIID[@schemeID]` | `cac:AccountingSupplierParty/cac:Party/cbc:EndpointID[@schemeID]` |
| `BG-6` | Seller contact (`BT-41`/`42`/`43`) | `.../ram:SellerTradeParty/ram:DefinedTradeContact` | `cac:AccountingSupplierParty/cac:Party/cac:Contact` (`cbc:Name`, `cbc:Telephone`, `cbc:ElectronicMail`) |
| `BT-44` | Buyer name | `.../ram:BuyerTradeParty/ram:Name` | `cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName` |
| `BT-48` | Buyer VAT identifier | `.../ram:BuyerTradeParty/ram:SpecifiedTaxRegistration/ram:ID[@schemeID="VA"]` | `cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme[cac:TaxScheme/cbc:ID="VAT"]/cbc:CompanyID` |
| `BT-49` | Buyer electronic address | `.../ram:BuyerTradeParty/ram:URIUniversalCommunication/ram:URIID[@schemeID]` | `cac:AccountingCustomerParty/cac:Party/cbc:EndpointID[@schemeID]` |
| `BT-72` | Actual delivery date | `.../ram:ApplicableHeaderTradeDelivery/ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime/udt:DateTimeString[@format="102"]` | `cac:Delivery/cbc:ActualDeliveryDate` |
| `BT-81` | Payment means type code | `.../ram:SpecifiedTradeSettlementPaymentMeans/ram:TypeCode` | `cac:PaymentMeans/cbc:PaymentMeansCode` |
| `BT-84` | Payment account IBAN | `.../ram:PayeePartyCreditorFinancialAccount/ram:IBANID` | `cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID` |
| `BT-106` | Sum of invoice line net amounts | `.../ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:LineTotalAmount` | `cac:LegalMonetaryTotal/cbc:LineExtensionAmount[@currencyID]` |
| `BT-107` | Sum of document allowances | `.../ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:AllowanceTotalAmount` | `cac:LegalMonetaryTotal/cbc:AllowanceTotalAmount[@currencyID]` |
| `BT-108` | Sum of document charges | `.../ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:ChargeTotalAmount` | `cac:LegalMonetaryTotal/cbc:ChargeTotalAmount[@currencyID]` |
| `BT-109` | Invoice total without VAT | `.../ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxBasisTotalAmount` | `cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount[@currencyID]` |
| `BT-110` | Invoice total VAT amount | `.../ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:TaxTotalAmount[@currencyID]` | `cac:TaxTotal/cbc:TaxAmount[@currencyID]` |
| `BT-112` | Invoice total with VAT | `.../ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:GrandTotalAmount` | `cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount[@currencyID]` |
| `BT-115` | Amount due for payment | `.../ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:DuePayableAmount` | `cac:LegalMonetaryTotal/cbc:PayableAmount[@currencyID]` |
| `BG-23` | VAT breakdown (`BT-116`..`121`) | `.../ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax` | `cac:TaxTotal/cac:TaxSubtotal` |
| `BT-126` | Invoice line identifier | `.../ram:AssociatedDocumentLineDocument/ram:LineID` | `cac:InvoiceLine/cbc:ID` |
| `BT-129`/`130` | Invoiced quantity & unit | `.../ram:SpecifiedLineTradeDelivery/ram:BilledQuantity[@unitCode]` | `cac:InvoiceLine/cbc:InvoicedQuantity[@unitCode]` |
| `BT-131` | Invoice line net amount | `.../ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount` | `cac:InvoiceLine/cbc:LineExtensionAmount[@currencyID]` |
| `BT-146` | Item net price | `.../ram:SpecifiedLineTradeAgreement/ram:NetPriceProductTradePrice/ram:ChargeAmount` | `cac:InvoiceLine/cac:Price/cbc:PriceAmount[@currencyID]` |
| `BT-153` | Item name | `.../ram:SpecifiedTradeProduct/ram:Name` | `cac:InvoiceLine/cac:Item/cbc:Name` |

## 4. Minimal Valid XRechnung 3.0.2 Skeleton (CII D16B)

All amounts below reconcile exactly (`10 * 100.00 = 1000.00`, `19% VAT = 190.00`, `GrandTotal = 1190.00`), the Leitweg-ID `04011000-1234512345-06` passes ISO 7064 Mod 97-10, and `DE89370400440532013000` passes ISO 13616 Mod-97:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice
  xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
  xmlns:qdt="urn:un:unece:uncefact:data:standard:QualifiedDataType:100"
  xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
  xmlns:xs="http://www.w3.org/2001/XMLSchema"
  xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
  <rsm:ExchangedDocumentContext>
    <ram:BusinessProcessSpecifiedDocumentContextParameter>
      <ram:ID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</ram:ID>
    </ram:BusinessProcessSpecifiedDocumentContextParameter>
    <ram:GuidelineSpecifiedDocumentContextParameter>
      <ram:ID>urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0</ram:ID>
    </ram:GuidelineSpecifiedDocumentContextParameter>
  </rsm:ExchangedDocumentContext>
  <rsm:ExchangedDocument>
    <ram:ID>INV-2026-0001</ram:ID>
    <ram:TypeCode>380</ram:TypeCode>
    <ram:IssueDateTime>
      <udt:DateTimeString format="102">20261227</udt:DateTimeString>
    </ram:IssueDateTime>
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
    <ram:IncludedSupplyChainTradeLineItem>
      <ram:AssociatedDocumentLineDocument>
        <ram:LineID>1</ram:LineID>
      </ram:AssociatedDocumentLineDocument>
      <ram:SpecifiedTradeProduct>
        <ram:Name>Enterprise Engineering Consulting</ram:Name>
      </ram:SpecifiedTradeProduct>
      <ram:SpecifiedLineTradeAgreement>
        <ram:NetPriceProductTradePrice>
          <ram:ChargeAmount>100.00</ram:ChargeAmount>
        </ram:NetPriceProductTradePrice>
      </ram:SpecifiedLineTradeAgreement>
      <ram:SpecifiedLineTradeDelivery>
        <ram:BilledQuantity unitCode="HUR">10</ram:BilledQuantity>
      </ram:SpecifiedLineTradeDelivery>
      <ram:SpecifiedLineTradeSettlement>
        <ram:ApplicableTradeTax>
          <ram:TypeCode>VAT</ram:TypeCode>
          <ram:CategoryCode>S</ram:CategoryCode>
          <ram:RateApplicablePercent>19.00</ram:RateApplicablePercent>
        </ram:ApplicableTradeTax>
        <ram:SpecifiedTradeSettlementLineMonetarySummation>
          <ram:LineTotalAmount>1000.00</ram:LineTotalAmount>
        </ram:SpecifiedTradeSettlementLineMonetarySummation>
      </ram:SpecifiedLineTradeSettlement>
    </ram:IncludedSupplyChainTradeLineItem>
    <ram:ApplicableHeaderTradeAgreement>
      <ram:BuyerReference>04011000-1234512345-06</ram:BuyerReference>
      <ram:SellerTradeParty>
        <ram:Name>Example Software GmbH</ram:Name>
        <ram:DefinedTradeContact>
          <ram:PersonName>Billing Desk</ram:PersonName>
          <ram:TelephoneUniversalCommunication>
            <ram:CompleteNumber>+49 30 5550100</ram:CompleteNumber>
          </ram:TelephoneUniversalCommunication>
          <ram:EmailURIUniversalCommunication>
            <ram:URIID>billing@example.com</ram:URIID>
          </ram:EmailURIUniversalCommunication>
        </ram:DefinedTradeContact>
        <ram:PostalTradeAddress>
          <ram:PostcodeCode>10115</ram:PostcodeCode>
          <ram:LineOne>Musterstrasse 1</ram:LineOne>
          <ram:CityName>Berlin</ram:CityName>
          <ram:CountryID>DE</ram:CountryID>
        </ram:PostalTradeAddress>
        <ram:URIUniversalCommunication>
          <ram:URIID schemeID="EM">billing@example.com</ram:URIID>
        </ram:URIUniversalCommunication>
        <ram:SpecifiedTaxRegistration>
          <ram:ID schemeID="VA">DE123456789</ram:ID>
        </ram:SpecifiedTaxRegistration>
      </ram:SellerTradeParty>
      <ram:BuyerTradeParty>
        <ram:Name>Public Agency Sample</ram:Name>
        <ram:PostalTradeAddress>
          <ram:PostcodeCode>10117</ram:PostcodeCode>
          <ram:LineOne>Behoerdenweg 2</ram:LineOne>
          <ram:CityName>Berlin</ram:CityName>
          <ram:CountryID>DE</ram:CountryID>
        </ram:PostalTradeAddress>
        <ram:URIUniversalCommunication>
          <ram:URIID schemeID="0204">04011000-1234512345-06</ram:URIID>
        </ram:URIUniversalCommunication>
      </ram:BuyerTradeParty>
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeDelivery>
      <ram:ActualDeliverySupplyChainEvent>
        <ram:OccurrenceDateTime>
          <udt:DateTimeString format="102">20261227</udt:DateTimeString>
        </ram:OccurrenceDateTime>
      </ram:ActualDeliverySupplyChainEvent>
    </ram:ApplicableHeaderTradeDelivery>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:PaymentReference>INV-2026-0001</ram:PaymentReference>
      <ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>
      <ram:SpecifiedTradeSettlementPaymentMeans>
        <ram:TypeCode>58</ram:TypeCode>
        <ram:PayeePartyCreditorFinancialAccount>
          <ram:IBANID>DE89370400440532013000</ram:IBANID>
        </ram:PayeePartyCreditorFinancialAccount>
      </ram:SpecifiedTradeSettlementPaymentMeans>
      <ram:ApplicableTradeTax>
        <ram:CalculatedAmount>190.00</ram:CalculatedAmount>
        <ram:TypeCode>VAT</ram:TypeCode>
        <ram:BasisAmount>1000.00</ram:BasisAmount>
        <ram:CategoryCode>S</ram:CategoryCode>
        <ram:RateApplicablePercent>19.00</ram:RateApplicablePercent>
      </ram:ApplicableTradeTax>
      <ram:SpecifiedTradePaymentTerms>
        <ram:Description>Payable within 30 days net</ram:Description>
        <ram:DueDateDateTime>
          <udt:DateTimeString format="102">20270126</udt:DateTimeString>
        </ram:DueDateDateTime>
      </ram:SpecifiedTradePaymentTerms>
      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:LineTotalAmount>1000.00</ram:LineTotalAmount>
        <ram:ChargeTotalAmount>0.00</ram:ChargeTotalAmount>
        <ram:AllowanceTotalAmount>0.00</ram:AllowanceTotalAmount>
        <ram:TaxBasisTotalAmount>1000.00</ram:TaxBasisTotalAmount>
        <ram:TaxTotalAmount currencyID="EUR">190.00</ram:TaxTotalAmount>
        <ram:GrandTotalAmount>1190.00</ram:GrandTotalAmount>
        <ram:DuePayableAmount>1190.00</ram:DuePayableAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>
```

## 5. Minimal Valid Peppol BIS Billing 3.0 Skeleton (UBL 2.1)

Note that UBL 2.1 uses `YYYY-MM-DD` dates, requires `currencyID` on **every** monetary element, and puts `cac:InvoiceLine` at the **end** of `<Invoice>` (opposite of CII D16B):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Invoice
  xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
  xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
  xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
  <cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>
  <cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>
  <cbc:ID>INV-2026-0001</cbc:ID>
  <cbc:IssueDate>2026-12-27</cbc:IssueDate>
  <cbc:DueDate>2027-01-26</cbc:DueDate>
  <cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>
  <cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>
  <cbc:BuyerReference>PO-2026-441</cbc:BuyerReference>
  <cac:AccountingSupplierParty>
    <cac:Party>
      <cbc:EndpointID schemeID="EM">billing@example.com</cbc:EndpointID>
      <cac:PostalAddress>
        <cbc:StreetName>Musterstrasse 1</cbc:StreetName>
        <cbc:CityName>Berlin</cbc:CityName>
        <cbc:PostalZone>10115</cbc:PostalZone>
        <cac:Country><cbc:IdentificationCode>DE</cbc:IdentificationCode></cac:Country>
      </cac:PostalAddress>
      <cac:PartyTaxScheme>
        <cbc:CompanyID>DE123456789</cbc:CompanyID>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
      </cac:PartyTaxScheme>
      <cac:PartyLegalEntity>
        <cbc:RegistrationName>Example Software GmbH</cbc:RegistrationName>
      </cac:PartyLegalEntity>
    </cac:Party>
  </cac:AccountingSupplierParty>
  <cac:AccountingCustomerParty>
    <cac:Party>
      <cbc:EndpointID schemeID="EM">ap@buyer.example.com</cbc:EndpointID>
      <cac:PostalAddress>
        <cbc:StreetName>Rue de Rivoli 10</cbc:StreetName>
        <cbc:CityName>Paris</cbc:CityName>
        <cbc:PostalZone>75001</cbc:PostalZone>
        <cac:Country><cbc:IdentificationCode>FR</cbc:IdentificationCode></cac:Country>
      </cac:PostalAddress>
      <cac:PartyTaxScheme>
        <cbc:CompanyID>FR40303265045</cbc:CompanyID>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
      </cac:PartyTaxScheme>
      <cac:PartyLegalEntity>
        <cbc:RegistrationName>Buyer Example SAS</cbc:RegistrationName>
      </cac:PartyLegalEntity>
    </cac:Party>
  </cac:AccountingCustomerParty>
  <cac:PaymentMeans>
    <cbc:PaymentMeansCode>58</cbc:PaymentMeansCode>
    <cac:PayeeFinancialAccount>
      <cbc:ID>DE89370400440532013000</cbc:ID>
    </cac:PayeeFinancialAccount>
  </cac:PaymentMeans>
  <cac:TaxTotal>
    <cbc:TaxAmount currencyID="EUR">0.00</cbc:TaxAmount>
    <cac:TaxSubtotal>
      <cbc:TaxableAmount currencyID="EUR">1000.00</cbc:TaxableAmount>
      <cbc:TaxAmount currencyID="EUR">0.00</cbc:TaxAmount>
      <cac:TaxCategory>
        <cbc:ID>AE</cbc:ID>
        <cbc:Percent>0.00</cbc:Percent>
        <cbc:TaxExemptionReasonCode>VATEX-EU-AE</cbc:TaxExemptionReasonCode>
        <cbc:TaxExemptionReason>Reverse charge</cbc:TaxExemptionReason>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
      </cac:TaxCategory>
    </cac:TaxSubtotal>
  </cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:LineExtensionAmount currencyID="EUR">1000.00</cbc:LineExtensionAmount>
    <cbc:TaxExclusiveAmount currencyID="EUR">1000.00</cbc:TaxExclusiveAmount>
    <cbc:TaxInclusiveAmount currencyID="EUR">1000.00</cbc:TaxInclusiveAmount>
    <cbc:PayableAmount currencyID="EUR">1000.00</cbc:PayableAmount>
  </cac:LegalMonetaryTotal>
  <cac:InvoiceLine>
    <cbc:ID>1</cbc:ID>
    <cbc:InvoicedQuantity unitCode="HUR">10</cbc:InvoicedQuantity>
    <cbc:LineExtensionAmount currencyID="EUR">1000.00</cbc:LineExtensionAmount>
    <cac:Item>
      <cbc:Name>Cross-Border Software Engineering</cbc:Name>
      <cac:ClassifiedTaxCategory>
        <cbc:ID>AE</cbc:ID>
        <cbc:Percent>0.00</cbc:Percent>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
      </cac:ClassifiedTaxCategory>
    </cac:Item>
    <cac:Price>
      <cbc:PriceAmount currencyID="EUR">100.00</cbc:PriceAmount>
    </cac:Price>
  </cac:InvoiceLine>
</Invoice>
```
