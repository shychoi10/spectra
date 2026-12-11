# RAN2 preliminary corpus survey

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/ran2_pre_research.md)

> This records the document scans and website checks from the start of RAN2 ontology design. Tables and design options reflect the input at that time. Use the guide for each phase to run the current implementation.

---

## 1. Final reports (Phase 2)

### 1-1. Resolution types

A sample of four RAN2 reports contained three resolution types.

| Type | Count per document | Notes |
|------|--------------------|-------|
| Agreement | 4–57 | Most frequent |
| Conclusion | 0–45 | Varied widely (zero in RAN2-128) |
| Working Assumption | 0–6 | Uncommon |

- The scan found a paragraph style named `Agreement`, used 1,110 times in RAN2-128.
- It did not confirm the patterns “Decision:” or “comeback”, or the phrase “changed to an agreement” for promoting a working assumption.

### 1-2. Moderator and FL summaries

- Across 58 reports, the scan found one Moderator entry, zero FL Summary entries, and zero Session Notes entries.
- The “Rapporteur” pattern appeared 26–117 times per document.
- Historical website checks indicated plenary-centered proceedings. For example, no parallel RAN2 sessions were planned for RAN2 #131bis.
- RAN2 also holds email discussions and publishes dedicated post-discussion documents.
- At the time, the team was considering excluding the CQ4 role analysis or using rapporteur data instead.

### 1-3. Embedded content

Initial scan of four reports.

| Report | Paragraphs | Tables | Figure references | Equations |
|--------|------------|--------|-------------------|-----------|
| RAN2-128 | 10,046 | 33 | 5 | 0 |
| RAN2-95 | 6,972 | 25 | 3 | 0 |
| RAN2-103 | 8,411 | 14 | 0 | 0 |
| RAN2-110-e | 13,104 | 14 | 2 | 0 |

- The sample had no equations or charts, zero to five figure references, and 14–33 tables per report.
- That initially suggested omitting OMML, figures, and charts. The later full scan supported the current rules instead.

> **Scope of the initial finding.** Across 61 final reports, a later scan found 28 OMML `m:oMath` elements in six reports, four equation OLE objects with blank ProgIDs in RAN2 #95, two equation instances in decision text, and 14 figures. The current implementation therefore uses the same OMML-to-LaTeX and figure rules as RAN1. See the [Phase 2 parsing guide](../phase-2/step1_parsing.md).

### 1-4. Bis meetings

- The `bis` suffix appears as `BIS`, `Bis`, or `bis`.
- Bis meeting reports use the same Agreement, Conclusion, and Working Assumption patterns.
- Electronic meeting suffixes include `-e`, `_e`, and `bis-e`.
- Normalize case and recognize these suffixes explicitly.

### 1-5. Heading styles

The RAN2 final reports used these Word styles.

- Standard headings: `Heading 1` through `Heading 6`, plus `Heading 9`.
- Additional headings: `MiniHeading`, `SubHeading`, `Agreement`, and `AgreementsBox`.
- Body styles: `Doc-text2` (3,700–4,500 uses per document) and `Doc-title` (1,900–2,400).

---

## 2. TDoc Lists (Phase 1)

### 2-1. Structure

| Item | RAN2 |
|------|------|
| Total TDocs | About 118,996 |
| Meetings | 58 |
| Classes, properties, and CQs | 11 classes, 15 object and 35 data properties, 25 competency questions |

### 2-2. Distributions

| Item | RAN2 |
|------|------|
| CRs | 24.1% |
| Purpose recorded as Agreement | 26.2% |
| `not treated` | 15.9% |
| CR revision | 36.5% |

### 2-3. Enum values

| Enum | Values observed in RAN2 |
|------|-------------------------|
| type | Includes CR pack and TS or TR cover |
| status | Includes reissued and rejected |
| crCategory | 1, 2, and 3, legacy numeric codes whose mapping was unconfirmed |
| releaseName | Includes Rel-5 |

### 2-4. Columns

- First three files (.xlsm): 32 columns and variants of column names, including `TDoc #` and `CR #`.
- Middle 37 files: Standard 31 columns.
- Most recent 18 files: 36 columns, including the added UICC, ME, RAN, CN, and Clauses Affected.
- Release column values outside the expected pattern were recorded in #93-BIS (12%), #95-BIS (9%), and #96 (100%). Filter values that do not start with `Rel-`.

---

## 3. TS, TR, and CR inputs

### 3-1. Technical Specifications (14)

| Spec | Size | Notes |
|------|------|-------|
| 38.331 | 4.4 MB | RRC, a large specification spanning thousands of pages and containing ASN.1 |
| 38.300 | 8.0 MB | Overall Description Stage-2 |
| 38.321 | 4.0 MB | MAC |
| 38.305 | 4.0 MB | UE Positioning Stage-2 |
| 38.306 | 1.1 MB | UE Radio Access Capabilities |
| 38.323 | 990 KB | PDCP |
| 38.322 | 782 KB | RLC |
| 38.340 | 490 KB | BAP |
| 38.351 | 445 KB | Sidelink Relay Adaptation Protocol (SRAP) |
| 38.355 | 454 KB | Sidelink Positioning Protocol (SLPP) |
| 38.391 | 419 KB | Ambient IoT MAC |
| 37.324 | 410 KB | SDAP |
| 38.314 | 287 KB | Layer 2 Measurements |
| 38.304 | 311 KB | UE procedures in Idle mode |

- Total: 14 specifications.
- **Heading styles.** Custom style codes included `ZA`, `ZB`, `ZT`, and `ZU`.

### 3-2. Technical Reports (8)

| TR | Size | Topic |
|----|------|-------|
| 38.874 | 8.7 MB | Integrated Access and Backhaul (IAB) |
| 38.804 | 2.9 MB | NR radio interface protocol aspects |
| 38.744 | 1.3 MB + 11 MB spreadsheet | AI/ML for mobility in NR |
| 38.832 | 1.2 MB | RAN slicing enhancement |
| 38.822 | 1.1 MB | UE feature list |
| 38.836 | 952 KB | NR sidelink relay |
| 38.835 | 704 KB | XR enhancements for NR |
| 38.825 | 651 KB | NR Industrial IoT |

- Total: eight reports with no separate annex in this scan.
- TR 38.744 included an Excel attachment.

### 3-3. Change Requests (9,065)

| Release | RAN2 |
|---------|------|
| Rel-15 | 2,012 |
| Rel-16 | 2,473 |
| Rel-17 | 2,209 |
| Rel-18 | 1,865 |
| Rel-19 | 506 |

The initial survey proposed these explanations for the share of CRs. They were hypotheses rather than causes measured by the scan.

1. Changes to RRC signaling in a specification as large as 38.331 require CRs.
2. Category A mirror CRs carry applicable corrections forward to later releases.
3. Maintenance spans 3G (25.331), LTE (36.331), and NR (38.331).
4. Implementers work directly from protocol specifications and can report ambiguities or errors.

---

## 4. RAN2 working group overview (historical website review)

### Protocols

| Layer | Protocol | Description |
|------|----------|-------------|
| Layer 3 | RRC | Control protocol between UE and gNB |
| Layer 2 | SDAP | QoS flow-to-DRB mapping introduced for 5G |
| Layer 2 | PDCP | Header compression, ciphering, and integrity protection |
| Layer 2 | RLC | Segmentation and ARQ retransmission |
| Layer 2 | MAC | Scheduling, HARQ, and random access |

RAN2 covers the Layer 2 and Layer 3 protocol stack, including the 38.3xx specifications.

### Meeting practices

| Item | RAN2 |
|------|------|
| Sessions | Primarily plenary |
| Role | Rapporteur |
| Email discussions | Frequent, with formal publication of follow-up documents |
| Conclusions | A separate conclusions document |

### References

- [RAN WG2 - 3GPP](https://www.3gpp.org/3gpp-groups/radio-access-networks-ran/ran-wg2)
- [3GPP R2 Specifications](https://www.3gpp.org/DynaReport/TSG-WG--R2.htm)
- [3GPP R2 Work Items](https://www.3gpp.org/DynaReport/TSG-WG--R2--wis.htm)
