# PDF/A-3B Hybrid Embedding for ZUGFeRD 2.3 and Factur-X 1.0

Use this reference when generating, modifying, or validating hybrid PDF invoices containing embedded EN 16931 CII XML.

## 1. Mandatory Structural Requirements (`ISO 19005-3` + Factur-X / ZUGFeRD 2.3)

Attaching an XML file to an ordinary PDF is **not** a valid ZUGFeRD 2.3 or Factur-X invoice. Every compliant hybrid PDF must satisfy all six structural invariants:

1. **Exact Attachment Filename:**
   - Use **`factur-x.xml`** for ZUGFeRD 2.1+ / 2.3 and Factur-X 1.0 (`MINIMUM`, `BASIC WL`, `BASIC`, `EN 16931`, `EXTENDED`).
   - Use **`xrechnung.xml`** only when explicitly targeting the ZUGFeRD XRechnung-in-PDF profile.
   - Never use deprecated `ZUGFeRD-invoice.xml` (ZUGFeRD 1.0 legacy).
2. **Embedded File Specification & Catalog `/AF` Array:**
   - Embedded stream dictionary must declare `/Type /EmbeddedFile`, `/Subtype /text#2Fxml`, and `/Params << /Size <bytes> /ModDate (D:YYYYMMDDHHmmSSZ) >>`.
   - File specification dictionary must declare `/Type /Filespec`, `/F (factur-x.xml)`, `/UF (factur-x.xml)`, `/AFRelationship /Alternative` (or `/Data` for `MINIMUM`/`BASIC WL`), `/Desc (Factur-X EN 16931 Invoice XML)`, and `/EF << /F <streamRef> /UF <streamRef> >>`.
   - Document Catalog must register the file in both `/Names << /EmbeddedFiles ... >>` AND `/AF [ <filespecRef> ]`.
3. **Full Font Embedding (No Unembedded Standard 14 Fonts):**
   - `ISO 19005-3` requires every font used on every page to be embedded in the PDF (typically TrueType/OpenType subsets such as Liberation Sans, DejaVu Sans, or Noto Sans).
   - Unembedded PDF Standard Type 1 fonts (`Helvetica`, `Times-Roman`, `Courier`) fail `veraPDF --flavour 3b` checks (Clause 6.2.11.4).
4. **Device-Independent Color & sRGB `OutputIntent`:**
   - Include a Catalog `/OutputIntents` array containing a dictionary with `/Type /OutputIntent`, `/S /GTS_PDFA1`, `/OutputConditionIdentifier (sRGB IEC61966-2.1)`, and `/DestOutputProfile <iccStreamRef>` pointing to a valid ICC v2 sRGB profile stream (`/N 3`).
5. **No Disallowed PDF Features:**
   - No encryption, no JavaScript actions, no external content references, no LZW compression, and no transparency without a proper blending color space.
6. **XMP Metadata Packet with `pdfaExtension` Schema:**
   - Register uncompressed XMP metadata (`/Type /Metadata`, `/Subtype /XML`) on the Catalog (`/Metadata <xmpRef>`).
   - Every PDF/A-3B validator rejects custom `fx:*` XMP properties unless the `pdfaExtension:schemas` declaration block is present in the same XMP packet.

## 2. Valid `fx:ConformanceLevel` and `BT-24` Alignment

The XMP metadata inside the PDF must match the `<ram:GuidelineSpecifiedDocumentContextParameter><ram:ID>` inside `factur-x.xml`:

| Profile | `fx:DocumentFileName` | `fx:ConformanceLevel` | `fx:Version` | XML `BT-24` Guideline ID |
|---|---|---|---|---|
| **EN 16931 (Comfort)** | `factur-x.xml` | `EN 16931` | `1.0` | `urn:cen.eu:en16931:2017` |
| **EXTENDED** | `factur-x.xml` | `EXTENDED` | `1.0` | `urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended` |
| **BASIC** | `factur-x.xml` | `BASIC` | `1.0` | `urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic` |
| **BASIC WL** | `factur-x.xml` | `BASIC WL` | `1.0` | `urn:factur-x.eu:1p0:basicwl` |
| **MINIMUM** | `factur-x.xml` | `MINIMUM` | `1.0` | `urn:factur-x.eu:1p0:minimum` |
| **XRECHNUNG (in PDF)** | `xrechnung.xml` | `XRECHNUNG` | `1.0` | `urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0` |

## 3. Complete Compliant XMP Metadata Packet (EN 16931 Profile)

Replace the dynamic title, creator, producer, and UTC timestamps while keeping all namespaces and `pdfaExtension:schemas` definitions verbatim. For UTF-8 XMP packets, `ISO 16684-1` §7.3.2 (and XMP Specification Part 3) permits either an empty `begin=""` (used below so the template stays copy-paste-safe in Markdown without an invisible mid-file BOM) or a programmatically emitted literal `U+FEFF` (`\uFEFF`, UTF-8 bytes `EF BB BF`) — never write an XML numeric character reference inside `<?xpacket ...?>`, because XML parsers do not expand character references inside processing instructions:

```xml
<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
  <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
    <rdf:Description rdf:about=""
        xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/"
        xmlns:dc="http://purl.org/dc/elements/1.1/"
        xmlns:pdf="http://ns.adobe.com/pdf/1.3/"
        xmlns:xmp="http://ns.adobe.com/xap/1.0/"
        xmlns:fx="urn:factur-x:pdfa:CrossIndustryDocument:invoice:1p0#">
      <pdfaid:part>3</pdfaid:part>
      <pdfaid:conformance>B</pdfaid:conformance>
      <dc:title>
        <rdf:Alt>
          <rdf:li xml:lang="x-default">Invoice INV-2026-0001</rdf:li>
        </rdf:Alt>
      </dc:title>
      <dc:creator>
        <rdf:Seq>
          <rdf:li>Example Software GmbH</rdf:li>
        </rdf:Seq>
      </dc:creator>
      <pdf:Producer>Example PDF/A-3 Engine</pdf:Producer>
      <xmp:CreatorTool>Example Invoicing 1.0</xmp:CreatorTool>
      <xmp:CreateDate>2026-12-27T00:00:00Z</xmp:CreateDate>
      <xmp:ModifyDate>2026-12-27T00:00:00Z</xmp:ModifyDate>
      <fx:DocumentType>INVOICE</fx:DocumentType>
      <fx:DocumentFileName>factur-x.xml</fx:DocumentFileName>
      <fx:Version>1.0</fx:Version>
      <fx:ConformanceLevel>EN 16931</fx:ConformanceLevel>
    </rdf:Description>
    <rdf:Description rdf:about=""
        xmlns:pdfaExtension="http://www.aiim.org/pdfa/ns/extension/"
        xmlns:pdfaSchema="http://www.aiim.org/pdfa/ns/schema#"
        xmlns:pdfaProperty="http://www.aiim.org/pdfa/ns/property#">
      <pdfaExtension:schemas>
        <rdf:Bag>
          <rdf:li rdf:parseType="Resource">
            <pdfaSchema:schema>Factur-X PDFA Extension Schema</pdfaSchema:schema>
            <pdfaSchema:namespaceURI>urn:factur-x:pdfa:CrossIndustryDocument:invoice:1p0#</pdfaSchema:namespaceURI>
            <pdfaSchema:prefix>fx</pdfaSchema:prefix>
            <pdfaSchema:property>
              <rdf:Seq>
                <rdf:li rdf:parseType="Resource">
                  <pdfaProperty:name>DocumentFileName</pdfaProperty:name>
                  <pdfaProperty:valueType>Text</pdfaProperty:valueType>
                  <pdfaProperty:category>external</pdfaProperty:category>
                  <pdfaProperty:description>The name of the embedded XML document</pdfaProperty:description>
                </rdf:li>
                <rdf:li rdf:parseType="Resource">
                  <pdfaProperty:name>DocumentType</pdfaProperty:name>
                  <pdfaProperty:valueType>Text</pdfaProperty:valueType>
                  <pdfaProperty:category>external</pdfaProperty:category>
                  <pdfaProperty:description>The type of the hybrid document in capital letters, e.g. INVOICE</pdfaProperty:description>
                </rdf:li>
                <rdf:li rdf:parseType="Resource">
                  <pdfaProperty:name>Version</pdfaProperty:name>
                  <pdfaProperty:valueType>Text</pdfaProperty:valueType>
                  <pdfaProperty:category>external</pdfaProperty:category>
                  <pdfaProperty:description>The actual version of the standard applying to the embedded XML document</pdfaProperty:description>
                </rdf:li>
                <rdf:li rdf:parseType="Resource">
                  <pdfaProperty:name>ConformanceLevel</pdfaProperty:name>
                  <pdfaProperty:valueType>Text</pdfaProperty:valueType>
                  <pdfaProperty:category>external</pdfaProperty:category>
                  <pdfaProperty:description>The conformance level of the embedded XML document</pdfaProperty:description>
                </rdf:li>
              </rdf:Seq>
            </pdfaSchema:property>
          </rdf:li>
        </rdf:Bag>
      </pdfaExtension:schemas>
    </rdf:Description>
  </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>
```

> **Note:** Synchronize PDF `/Info` dictionary fields (`/Title`, `/Author`, `/Creator`, `/Producer`, `/CreationDate`, `/ModDate`) with the XMP `dc:`/`pdf:`/`xmp:` values (or omit `/Info` where permitted) so PDF/A-3 validators do not flag Info-vs-XMP metadata mismatches.

## 4. Round-Trip Verification Checklist

After generating a ZUGFeRD 2.3 / Factur-X PDF/A-3B artifact, test all four guarantees automatically:

1. **Byte-Exact Extraction:** Extract `factur-x.xml` from `/Names/EmbeddedFiles` and `/AF`, verify UTF-8 decoding, and confirm the extracted bytes match the input XML SHA-256 hash.
2. **XML Conformance:** Validate the extracted XML against the CII D16B XSD and the Schematron artifact matching the declared `BT-24` profile (for example, the Factur-X `MINIMUM`, `BASIC WL`, `BASIC`, `EN 16931`, or `EXTENDED` Schematron — do **not** run full EN 16931 or XRechnung CIUS rules against `MINIMUM` or `BASIC WL` payloads).
3. **PDF/A-3B Conformance:** Run `verapdf --flavour 3b` and verify zero failed clauses.
4. **Visual-vs-XML Parity:** Confirm the rendered human-readable invoice number, issue date, line net totals, VAT buckets, grand total, and payment IBAN match the structured XML with zero discrepancy.
