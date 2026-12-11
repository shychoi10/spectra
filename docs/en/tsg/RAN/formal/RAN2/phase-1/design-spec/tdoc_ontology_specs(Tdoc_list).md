# Phase 1: Model TDoc relationships for standards engineers (Tdoc_list)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md)

Use the appendix baseline for current reference counts and the release population. Treat earlier file counts, field distributions and input scopes in the body as observations from the design period. The direct Tdoc count is the total TDoc family count minus CR and LS instances. Meeting coverage is the number of distinct meetings linked to a TDoc divided by the number selected. A maximum cardinality of one allows a missing value when written as 0..1.

## Step 1: Define domain and scope

> Method in practice
>
>
> Start by specifying what the ontology covers, how it will be used, which questions it must answer, and who will use and maintain it.
>
> Based on Noy and McGuinness, Ontology Development 101.
>

> **Terminology in this design:** The guide below explains how terms such as domain, scope, class, slot and facet are used in this design.
> - Domain and scope: subject area and extent of coverage in §§1.1 and 1.2.
> - Class: a type of entity the ontology represents, covered in Step 4.
> - Slot: a class's attribute or relationship, covered in Step 5.
> - Facet: a constraint on a property, such as its value type or cardinality.

---

## 1. Answers to the Starting Questions

### 1.1 What is the domain?

**3GPP RAN2 meeting document (TDoc) metadata and relationships**

RAN2 covers the NR MAC, RLC, PDCP, SDAP and RRC protocols.
Where RAN1 focuses on the physical layer, RAN2 designs protocols above it.

Main specifications
- **38.321**: MAC (Medium Access Control)
- **38.322**: RLC (Radio Link Control)
- **38.323**: PDCP (Packet Data Convergence Protocol)
- **38.331**: RRC (Radio Resource Control), described in this design as the largest RAN2 specification.
- **38.300**: NR/NG-RAN Overall description
- **38.304**: UE procedures in Idle/Inactive
- **38.306**: UE Radio Access Capabilities
- **37.324**: SDAP (Service Data Adaptation Protocol)
- Others: 38.305, 38.314, 38.340, 38.351, 38.355, 38.391.

### 1.2 For what are we going to use the ontology?

**Support standards engineers in their work.**

- Search and filter TDocs.
- Trace TDoc relationships, including revisions and liaison statements (LSs).
- Analyze contributions by company and technology.
- Summarize meeting outcomes.

### 1.3 Who will use and maintain the ontology?

| User | Main needs |
| --- | --- |
| **Standards engineers** | Search TDocs, trace relationships and analyze contributions from competitors |

### 1.4 Data sources

| Phase | Data source | Scope |
| --- | --- | --- |
| **Phase 1** | **Tdoc_list (Excel)** | [P1-V02] files in scope [P1-V05], with [P1-V01] distinct TDocs |

The input is the TDoc List Excel workbook for each meeting (`.xlsx` in the standard path).

> **What does [P1-V01] refer to?** A token of the form `[P{n}-V{number}]` points to a versioned measurement. See [Appendix A: Baseline measurements](#appendix-a-baseline-measurements) for values such as file and TDoc counts, and §14 for the ID convention. Update the corresponding Appendix A row when refreshing the baseline.

---

## 2. Scope

### 2.1 Included

| Include | Exclude |
| --- | --- |
| TDoc metadata | TS and TR bodies |
| TDoc relationships (revision and LS) | Full text of the final meeting report or minutes (Phase 2) |
| Meeting information | Input from other working groups |
| Company information | |
| Work Item / Agenda Item |  |
| Release information | |

### 2.2 Characteristics of RAN2 data

| Item | RAN2 |
| --- | --- |
| TDoc number pattern | R2-NNNNNNN |
| Meeting folder | TSGR2_{N} |
| Meeting scope | [P1-V05] ([P1-V02] files, including bis meetings) |
| bis suffix | bis (e.g., 93bis) |
| TDoc List columns | Vary by period, see [P1-V06] for the distribution |
| Total TDocs | [P1-V01] after deduplication |
| Key specifications | 38.3xx (L2/L3 protocols) and 37.324 |

### 2.3 Data quality handling

| Issue | Effect | Treatment |
| --- | --- | --- |
| Defensive Release filter | The design scan found no malformed values, but malformed values are possible. | Exclude values that do not start with "Rel-" when parsing. |
| Electronic meeting suffixes | `-e`, `_e` and `bis-e` | Normalize meeting numbers consistently with the Meeting class's `canonicalMeetingNumber` rule. Phases 6 and 10 refer back to the same rule (B-04). |
| Column count changes over time | 38 files with 31 columns (#93–#119bis-e, standard form), 3 with 32 columns (#93-BIS, #95-BIS and #96 .xlsm, with a `#` column name suffix and `Type supplement`), and 23 with 36 columns (#120–#134, adding `Clauses Affected`, `UICC`, `ME`, `RAN`, `CN`). | Normalize column names during parsing. Later meeting workbooks can provide affected clauses and impact flags. |
| Duplicate TDoc List files | #93-BIS and #95-BIS each have an .xlsm (32 columns) and an .xlsx (31 columns) with the same number of rows. #131bis has both `TDoc_List_Meeting_RAN2#131bis.xlsx` and `TDoc_List_TSGR2_131bis.xlsx`. | Preserve the file count [P1-V02]. During parsing, deduplicate records from the same meeting by tdocNumber. |

---

## 3. Competency Questions

The CQ set below is tailored to RAN2 data.

### CQ1. TDoc lookup

| # | Competency Question |
| --- | --- |
| 1-1 | Which TDocs concern a given Work Item at a meeting? |
| 1-2 | Which TDocs concern a given agenda item at a meeting? |
| 1-3 | Which TDocs did a given company submit at a meeting? |
| 1-4 | Which TDocs were discussed for a given release? |
| 1-5 | Which TDocs were approved or agreed at a meeting? |
| 1-6 | What decision status was recorded for a given TDoc? |
| 1-7 | What is the purpose (For) of a given TDoc? |
| 1-8 | Who is the contact for a given TDoc? |
| 1-9 | What are the agenda items and their descriptions for this meeting? |

### CQ2. Trace TDoc relationships

| # | Competency Question |
| --- | --- |
| 2-1 | What are the preceding and subsequent revisions of a given TDoc? |
| 2-2 | Who sent a given LS and who received it? |
| 2-3 | Which LS is a given TDoc a reply to? |
| 2-4 | Which TS or Spec does a given TDoc modify? |
| 2-5 | What are the category and affected scope of a given CR? | *CR category comes from the Phase 1 TDoc List. Clauses Affected comes from the TDoc List from meeting #120 onward, or from CR document parsing in Phase 4 for older meetings.* |
| 2-6 | Which TDocs were postponed from this meeting to the next? |
| 2-7 | Which LSs came into this meeting, and what agenda items do they concern? |

### CQ3. Analyze company contributions

| # | Competency Question |
| --- | --- |
| 3-1 | What did a given company contribute to a Work Item? |
| 3-2 | What are other companies' contributions for a given agenda item? |
| 3-3 | How many contributions did each company submit for a given Work Item? |
| 3-4 | What share of a company's TDocs was adopted? |
| 3-5 | Which TDocs did other companies submit under the same agenda item as a given TDoc? |
| 3-6 | What are a company's main technology areas, based on its contributions by Work Item? |

### CQ4. History and summaries

| # | Competency Question |
| --- | --- |
| 4-1 | What did our company contribute in a technology area at previous meetings? |
| 4-2 | What were the outcomes of our company's contributions at this meeting? |
| 4-3 | Which TDocs are still marked not treated under a given agenda item? |

---

## 4. CQ result rules

### 4.1 CQ sort order in the original design

This table records the original CQ sort order. The saved fixed validation queries are in `logs/tsg/RAN/formal/RAN2/phase-1/cq_test_dataset.json`. Current answer generation follows the [shared query standards](../../../../../../capability/answer/standards/query_standards.md).

| CQ group | Primary sort | Secondary sort | Implementation field |
| --- | --- | --- | --- |
| CQ1. TDoc lookup | Meeting number DESC | Agenda number ASC, TDoc number ASC | `meetingNumberInt DESC` |
| CQ2. Trace TDoc relationships | TDoc number ASC | — | `tdocNumber ASC` |
| CQ3. Analyze company contributions | Count DESC (highest first) | Company name ASC | `count DESC` |
| CQ4. History and summaries | Meeting number DESC | TDoc number ASC | `meetingNumberInt DESC` |

*Use the numeric `meetingNumberInt` for descending meeting number order. String sorting incorrectly places #99 before #132.*

### 4.2 Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List lookup | 10 | 1-1 ~ 1-5, 1-9, 2-1 ~ 2-3, 2-6 ~ 2-7, 3-1 ~ 3-2, 3-5, 4-1, 4-3 |
| Single lookup | 1 | 1-6 ~ 1-8, 2-4 ~ 2-5 |
| Aggregation and rankings | 10 | 3-3 ~ 3-4, 3-6, 4-2 |

*The query can override the default limit.*

---

## 5. Validate CQ coverage against TDoc metadata

The TDoc List shares the same overall column structure across RAN1 and RAN2, so the same CQs are answerable given the needed files. The columns changed over time as described in §§1.4 and 2.3 and [P1-V06].

| # | Competency Question | Required data | Column available | Answerable | How |
| --- | --- | --- | --- | --- | --- |
| **CQ1. TDoc lookup** | | | | | |
| 1-1 | Which TDocs concern a given Work Item at a meeting? | Meeting, Related WIs | ✅ | ✅ | Add Meeting in Step 4 and derive its value from the filename. |
| 1-2 | Which TDocs concern a given agenda item at a meeting? | Meeting, Agenda item | ✅ | ✅ | Add Meeting in Step 4 and derive its value from the filename. |
| 1-3 | Which TDocs did a given company submit at a meeting? | Meeting, Source | ✅ | ✅ | Add Meeting in Step 4 and derive its value from the filename. |
| 1-4 | Which TDocs were discussed for a given release? | Release | ✅ | ✅ | Apply the defensive Release filter to early meetings. |
| 1-5 | Which TDocs were approved or agreed at a meeting? | Meeting, TDoc Status | ✅ | ✅ | Add Meeting in Step 4 and derive its value from the filename. |
| 1-6 | What decision status was recorded for a given TDoc? | TDoc Status | ✅ | ✅ | - |
| 1-7 | What is the purpose (For) of a given TDoc? | For | ✅ | ✅ | - |
| 1-8 | Who is the contact for a given TDoc? | Contact | ✅ | ✅ | - |
| 1-9 | What are the agenda items and their descriptions for this meeting? | Agenda item, description | ✅ | ✅ | - |
| **CQ2. Trace TDoc relationships** | | | | | |
| 2-1 | What are the preceding and subsequent revisions of a given TDoc? | Is revision of, Revised to | ✅ | ✅ | - |
| 2-2 | Who sent a given LS and who received it? | Original LS, To, Cc | ✅ | ✅ | - |
| 2-3 | Which LS is a given TDoc a reply to? | Reply to, Reply in | ✅ | ✅ | - |
| 2-4 | Which TS or Spec does a given TDoc modify? | Spec | ✅ | ✅ | - |
| 2-5 | What are the category and affected scope of a given CR? | CR category, Clauses Affected | △ | △ | CR category is in the TDoc List [24]. Affected clauses are available in later TDoc Lists from #120. For early and intermediate meetings, use Phase 4. The original row counted 18 lists in its scope. |
| 2-6 | Which TDocs were postponed from this meeting to the next? | TDoc Status (postponed) | ✅ | ✅ | - |
| 2-7 | Which LSs came into this meeting, and what agenda items do they concern? | Type (LS in), Agenda item | ✅ | ✅ | - |
| **CQ3. Analyze company contributions** | | | | | |
| 3-1 | What did a given company contribute to a Work Item? | Source, Related WIs | ✅ | ✅ | - |
| 3-2 | What are other companies' contributions for a given agenda item? | Agenda item, Source | ✅ | ✅ | - |
| 3-3 | How many contributions did each company submit for a given Work Item? | Related WIs, Source | ✅ | ✅ | - |
| 3-4 | What share of a company's TDocs was adopted? | Source, TDoc Status | ✅ | ✅ | - |
| 3-5 | Which TDocs did other companies submit under the same agenda item as a given TDoc? | Agenda item, Source | ✅ | ✅ | - |
| 3-6 | What are a company's main technology areas, based on its contributions by Work Item? | Source, Related WIs | ✅ | ✅ | - |
| **CQ4. History and summaries** | | | | | |
| 4-1 | What did our company contribute in a technology area at previous meetings? | Data from multiple meetings | Schema supports it | Conditional | Load the relevant historical meetings. |
| 4-2 | What were the outcomes of our company's contributions at this meeting? | Source, TDoc Status | ✅ | ✅ | - |
| 4-3 | Which TDocs are still marked not treated under a given agenda item? | Agenda item, TDoc Status | ✅ | ✅ | - |

---

## 6. Validation results

### 6.1 Issues and resolutions

| Issue | Applicable CQ | Resolution | Status |
| --- | --- | --- | --- |
| **Missing Meeting column** | 1-1, 1-2, 1-3, 1-5 | Add a Meeting class in Step 4 and extract meeting information from filenames. | Resolved |
| **Requires multiple meetings** | 4-1 | The ontology supports this query. Load the relevant historical meetings to answer it. | Schema support |
| **Defensive Release filter** | 1-4 | Keep values beginning with "Rel-" to prevent malformed Release values from entering. The scan for this design found zero malformed values. | Resolved |

### 6.2 Conclusion

The TDoc List identifies the sources for all CQs, with earlier CR affected-clause data supplemented in Phase 4 as noted above.
Release filtering and bis meeting formats are handled by the parser.

---

## Step 2: Consider reusing existing ontologies

> Method in practice
>
>
> Review existing ontologies and vocabularies to see which ones can be reused or extended. Reuse matters especially when the system exchanges data with applications that already rely on those terms.
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Review result

Use document, organization and classification concepts from Dublin Core, FOAF and SKOS. Define classes and relationships that correspond to TDoc List fields and CQs. See §3 for reuse mappings and §4 for concepts by input source.

---

## 2. Existing ontologies considered for reuse

| Ontology | Definition | Use in this model |
| --- | --- | --- |
| **Dublin Core (DC)** | Document metadata standard with 15 elements, including title, creator and date | Basic TDoc attributes |
| **FOAF** | Vocabulary for representing people and organizations | Company, Contact |
| **SKOS** | Vocabulary for classification hierarchies with broader and narrower terms | Reference for the agenda item hierarchy |

---

## 3. Reuse mapping

| SPECTRA concept | Existing ontology | Mapping |
| --- | --- | --- |
| TDoc title | Dublin Core | dc:title |
| TDoc number | Dublin Core | dc:identifier |
| TDoc type | Dublin Core | dc:type |
| TDoc date | Dublin Core | dc:date |
| Company | FOAF | foaf:Organization |
| Contact | FOAF | foaf:Person |
| Agenda hierarchy | SKOS | skos:broader, skos:narrower (reference) |

---

## 4. 3GPP-specific concepts to define

| Concept | Data source (Tdoc_list columns) |
| --- | --- |
| Tdoc | TDoc, Title, Abstract |
| Meeting | Derived from the filename or TDoc number |
| Work Item | Related WIs |
| Agenda Item | Agenda item, Agenda item description |
| Release | Release |
| Spec (TS/TR) | Spec, Version |
| Company | Source |
| Contact | Contact, Contact ID |
| LS relationships | Reply to, To, Cc, Original LS, Reply in |
| Revision relationships | Is revision of, Revised to |
| CR fields | CR and CR category (Phase 4 provides Clauses Affected for earlier meetings) |
| TDoc Status | TDoc Status |
| For (purpose) | For |
| Type | Type |

---

## 5. Conclusion

| Area | Result |
| --- | --- |
| **Reuse** | Refer to Dublin Core, FOAF and SKOS concepts |
| **Define** | Classes and relationships specific to 3GPP |
| **Data source** | Tdoc_list metadata supplies the values |

---

---

## Step 3: List important terms

> Method in practice
>
>
> List the concepts you need to describe or explain, along with the properties and statements the ontology must support.
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Purpose of Step 3

- List the nouns and verbs used in the domain.
- Treat them as candidates **without distinguishing classes and properties** yet.
- Check that Tdoc_list supplies the values.

---

## 2. Data Source

| Item | Details |
| --- | --- |
| Files | Tdoc_list Excel (64 files across 61 meetings in the recorded scope) |
| Path | TDoc List Excel input directory, one .xlsx or .xlsm workbook per meeting version |
| Columns | Vary by period. See [P1-V06] and Step 1 §2.3. |
| Total TDocs | [P1-V01] after deduplication |

---

## 3. Terms

### 3.1 Class candidates

| Term | Data source | Can it be populated? | Notes |
| --- | --- | --- | --- |
| Tdoc | TDoc column | Yes | Superclass |
| CR | Type column (CR, draftCR, pCR) | Yes | Subclass of Tdoc |
| LS | Type column (LS in, LS out) | Yes | Subclass of Tdoc |
| Meeting | Derived from the filename | Yes | TSGR2_{N} pattern |
| Company | Source column | Yes | Requires parser normalization, with multiple values on 31.4% of rows in the design scope |
| Contact | Contact column | Yes | |
| WorkItem | Related WIs column | Yes | Requires parsing |
| AgendaItem | Agenda item column | Yes | |
| Release | Release column | Yes | Validate early records using the filter in Step 1 §2.3 |
| Spec | Spec column | Yes | |
| WorkingGroup | Derived from To and Cc | Yes | Requires parsing |

### 3.2 Object property candidates

| Term | Data source | Meaning | Can it be populated? |
| --- | --- | --- | --- |
| submittedBy | Source | Tdoc → Company | ✅ |
| hasContact | Contact | Tdoc → Contact | ✅ |
| relatedTo | Related WIs | Tdoc → WorkItem (many-to-many) | Yes |
| belongsTo | Agenda item | Tdoc → AgendaItem | ✅ |
| targetRelease | Release | Tdoc → Release | ✅ |
| modifies | Spec | CR → Spec | ✅ |
| presentedAt | Filename | Tdoc → Meeting | Yes |
| isRevisionOf | Is revision of | Tdoc → Tdoc | ✅ |
| revisedTo | Revised to | Tdoc → Tdoc | ✅ |
| replyTo | Reply to | Tdoc → Tdoc | ✅ |
| originalLS | Original LS | LS → Tdoc | ✅ |
| replyIn | Reply in | Tdoc → Tdoc | ✅ |
| sentTo | To | LS → WorkingGroup (many-to-many) | Yes |
| ccTo | Cc | LS → WorkingGroup (many-to-many) | Yes |
| originatedFrom | Derived from Original LS | Identifies the originating group | Yes |

### 3.3 Data property candidates

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| tdocNumber | TDoc | Tdoc | ✅ |
| title | Title | Tdoc | ✅ |
| abstract | Abstract | Tdoc | ✅ |
| type | Type | Tdoc | ✅ |
| status | TDoc Status | Tdoc | ✅ |
| for | For | Tdoc | ✅ |
| reservationDate | Reservation date | Tdoc | ✅ |
| uploadedDate | Uploaded | Tdoc | ✅ |
| secretaryRemarks | Secretary Remarks | Tdoc | ✅ |
| contactId | Contact ID | Contact | ✅ |
| contactName | Contact | Contact | ✅ |
| agendaNumber | Agenda item | AgendaItem | ✅ |
| agendaDescription | Agenda item description | AgendaItem | ✅ |
| specNumber | Spec | Spec | ✅ |
| specVersion | Version | Spec | ✅ |
| crNumber | CR | CR | ✅ |
| crRevision | CR revision | CR | ✅ |
| crCategory | CR category | CR | ✅ |
| clausesAffected | CR document parsing in Phase 4 | CR | From Phase 4 when missing in the TDoc List |
| tsgCRPack | TSG CR Pack | CR | ✅ |
| direction | Derived from Type | LS | Yes |
| specTitle | External data or dynamic generation | Spec | Yes |

### 3.4 CR impact properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| affectsUICC | UICC | CR | ✅ |
| affectsME | ME | CR | ✅ |
| affectsRAN | RAN | CR | ✅ |
| affectsCN | CN | CR | ✅ |

### 3.5 Meeting properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| meetingNumber | Filename (TSGR2_{N}) | Meeting | Yes |
| canonicalMeetingNumber | Normalized from meetingNumber | Meeting | Yes |
| meetingNumberInt | Derived from canonicalMeetingNumber | Meeting | Yes |
| workingGroup | Fixed to "RAN2" | Meeting | Yes |

### 3.6 Other class properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| companyName | Parsed from Source | Company | Yes |
| workItemCode | Parsed from Related WIs | WorkItem | Yes |
| releaseName | Release | Release | ✅ |
| wgName | Parsed from To and Cc | WorkingGroup | Yes |

---

## 4. Columns omitted from the ontology

| Column | Reason |
| --- | --- |
| Agenda item sort order | Used for ordering, independent of the ontology |
| TDoc sort order within agenda item | Used for ordering, independent of the ontology |

**RAN2 treatment:** Include `crRevision` in §3.3 because the original design recorded 11,213 CR revisions (32.7% of CRs). Other sections report a different recorded count or denominator, so use a single verified scope when comparing.

---

## 5. Columns that need parsing

| Column | Reason | Example |
| --- | --- | --- |
| Source | Multiple values (31.4% in the original design) | "Example Systems, Demo Networks" yields two Company instances |
| Related WIs | Multiple values | "NR_MIMO_Ph5-Core, NR_duplex" yields two WorkItem instances |
| To | Multiple values | Two or more working group names yield multiple WorkingGroup instances |
| Cc | Multiple values | Two or more working group names yield multiple WorkingGroup instances |
| Release | Defensive filter | Retain values beginning with "Rel-". The design scan found no malformed values. |

### 5.1 RAN2 Type values

These observed RAN2 Type values use the base Tdoc class.

| Type | Treatment |
| --- | --- |
| draft TS | Tdoc (base class) |
| draft TR | Tdoc (base class) |
| response | Tdoc (base class) |

### 5.2 RAN2 Status values

These RAN2 Status values are recorded as data properties.

| Status | Treatment |
| --- | --- |
| merged | Store as a data property |
| reserved | Store as a data property |
| treated | Store as a data property |

---

---

## Step 4: Define classes and hierarchies

> Method in practice
>
>
> Identify the classes, then organize them from broader to more specific concepts.
>
> A subclass can introduce properties, narrow value constraints, or take part in relationships that do not apply to its superclass.
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Purpose of Step 4

- **Finalize the classes** among terms listed in Step 3.
- Define the hierarchy using **is-a (inheritance)**.
- Define properties in Step 5.

---

## 2. Class Criteria

| Question | Classification |
| --- | --- |
| Can it have multiple instances? | ✅ Class |
| Does it exist independently? | ✅ Class |
| Is it an attribute or value of another object? | ❌ Property |

### Subclass Criteria

| Condition | Description |
| --- | --- |
| Additional properties | Has properties that the superclass lacks |
| Different relationships | Participates in distinct relationships |
| Different constraints | Applies different property constraints |

---

## 3. Selected classes

| Class | Description |
| --- | --- |
| **Tdoc** | 3GPP meeting document |
| **CR** | Change Request, a subclass of Tdoc |
| **LS** | Liaison Statement, a subclass of Tdoc |
| **Meeting** | 3GPP meeting |
| **Company** | Contributing company or organization |
| **Contact** | Contact person |
| **WorkItem** | Work item |
| **AgendaItem** | Meeting agenda item |
| **Release** | 3GPP release |
| **Spec** | Technical specification or report (TS/TR) in this design |
| **WorkingGroup** | 3GPP working group |

The design uses 11 classes, as in RAN1, because the working groups share the base TDoc List structure.

---

## 4. Class hierarchy

```
Tdoc
├── CR
└── LS

Meeting
Company
Contact
WorkItem
AgendaItem
Release
Spec
WorkingGroup
```

---

## 5. Why CR and LS are subclasses

> Sections 5 and 6 describe the design. See Appendix A for measurements recorded under V-IDs.

### 5.1 CR (Change Request)


| Criterion | Meets criterion | Details |
| --- | --- | --- |
| Additional properties | Yes | crNumber, crCategory, crRevision, clausesAffected, tsgCRPack, affectsUICC, affectsME, affectsRAN, affectsCN |
| Distinct relationship | Yes | modifies → Spec |
| Applicable Type values | — | 'CR', 'draftCR', 'pCR' |

**Compared with RAN1:** A larger share of RAN2 records in this design specified crRevision. See Appendix A for the baseline and the scope of recorded counts.

### 5.2 LS (Liaison Statement)

| Criterion | Meets criterion | Details |
| --- | --- | --- |
| Additional property | Yes | direction ('in' / 'out') |
| Distinct relationships | Yes | sentTo → WorkingGroup, ccTo → WorkingGroup, originalLS → Tdoc |
| Applicable Type values | — | 'LS out', 'LS in' |

---

## 6. Class mapping by Type
| Type value | Count | Class | Distinguishing property |
| --- | --- | --- | --- |
| discussion | 70,223 | Tdoc | type = 'discussion' |
| CR | 28,688 | CR | - |
| draftCR | 5,179 | CR | crNumber is null |
| pCR | 380 | CR | crNumber is null |
| LS out | 4,728 | LS | direction = 'out' |
| LS in | 4,565 | LS | direction = 'in' |
| other | 1,229 | Tdoc | type = 'other' |
| report | 1,114 | Tdoc | type = 'report' |
| Work Plan | 192 | Tdoc | type = 'Work Plan' |
| draft TS | 117 | Tdoc | type = 'draft TS' |
| draft TR | 114 | Tdoc | type = 'draft TR' |
| agenda | 71 | Tdoc | type = 'agenda' |
| WI summary | 7 | Tdoc | type = 'WI summary' |
| response | 5 | Tdoc | type = 'response' |
| CR pack | 1 | Tdoc | type = 'CR pack' |
| TS or TR cover | 1 | Tdoc | type = 'TS or TR cover' |

*Counts follow deduplication by tdocNumber. The observation recorded two duplicate-file cases in a 58-file snapshot.*

**Additional RAN2 types:** The original scope contained one `CR pack` and one `TS or TR cover`; both use the base Tdoc class.

### Instance distribution summary

See §7 for the distribution by class and [P1-V01] for the total.

*In the 58-file snapshot, #93-BIS and #95-BIS had both .xlsm and .xlsx files. Counts are after deduplication by tdocNumber.*

---

## 7. Distribution of instances by class

| Class | Classification criterion |
| --- | --- |
| Direct Tdoc instance | Type is discussion, other, report, agenda, Work Plan, draft TS, draft TR, response, WI summary, CR pack or TS or TR cover |
| CR | Type is CR, draftCR or pCR |
| LS | Type is LS out or LS in |

---

## 8. Terms represented without classes

| Term | Reason | Representation |
| --- | --- | --- |
| tdocNumber, title, status and similar terms | Attribute values | Data properties in Step 5 |
| submittedBy, relatedTo and similar terms | Relationships | Object properties in Step 5 |
| draftCR, pCR | Same structure as CR | Distinguished by the type property |
| CR pack, TS or TR cover | Rare (one each in the recorded scope) | Distinguished by the type property |

---

---

## Step 5: Define properties (slots)

> Method in practice
>
>
> Define the properties that describe instances and link them to other instances.
>
> Place each property on the broadest class for which it is valid.
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Purpose of Step 5

- Define **properties (slots)** for the classes from Step 4.
- **Datatype property**: Value on a class instance (String, Integer, Boolean, and so on).
- **Object property**: Relationship between class instances.
- Explain what each property means and how it is used.
- Step 6 defines cardinality and other constraints.

---

## 2. Types of Properties

| Type | Description | Example |
| --- | --- | --- |
| **Data property** | Value on an object | tdocNumber, title, status |
| **Object property** | Relationship to another object | submittedBy, relatedTo |

---

## 3. Tdoc properties

### 3.1 Object Property

| Property | Range | Data source | Description |
| --- | --- | --- | --- |
| submittedBy | Company | Source | Company or organization that submitted the TDoc. Multiple companies may submit it jointly. |
| hasContact | Contact | Contact | Person to contact about the TDoc |
| relatedTo | WorkItem | Related WIs | WorkItem associated with a TDoc. One TDoc may concern several WorkItems. |
| belongsTo | AgendaItem | Agenda item | Agenda item under which the TDoc is discussed |
| targetRelease | Release | Release | 3GPP release targeted by the TDoc |
| presentedAt | Meeting | Filename | 3GPP meeting where the TDoc was presented or discussed |
| isRevisionOf | Tdoc | Is revision of | Earlier TDoc revised by this document |
| revisedTo | Tdoc | Revised to | Later TDoc that revises this document. Several branches may exist. Inverse of isRevisionOf. |
| replyTo | Tdoc | Reply to | TDoc this document responds to, usually an LS. More than one target is possible. |
| replyIn | Tdoc | Reply in | TDoc that responds to this document, the inverse of replyTo |

### 3.2 Data Property

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| tdocNumber | String | TDoc | Unique TDoc ID (e.g., R2-2500001), following R2-YYNNNNN |
| title | String | Title | Short title describing the TDoc |
| abstract | String | Abstract | Detailed summary of the TDoc. Often empty. |
| type | String (Enum) | Type | TDoc type |
| status | String (Enum) | TDoc Status | Outcome recorded at the meeting |
| for | String (Enum) | For | Purpose or intended use of the TDoc |
| reservationDate | DateTime | Reservation date | Time when the TDoc number was reserved |
| uploadedDate | DateTime | Uploaded | Time when the TDoc file was uploaded |
| secretaryRemarks | String | Secretary Remarks | Meeting secretary's note (e.g., "Example meeting note") |

**RAN2 uses R2-YYNNNNN**, while RAN1 uses R1-YYNNNNN.

---

## 4. CR properties inherited from Tdoc and added here
### 4.1 Additional object property

| Property | Range | Data source | Description |
| --- | --- | --- | --- |
| modifies | Spec | Spec | Specification targeted by the CR (e.g., 38.331) |

### 4.2 Additional data properties

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| crNumber | String | CR | Official CR number (e.g., 0693). A draftCR has no official number. |
| crCategory | String (Enum) | CR category | CR category |
| crRevision | String | CR revision | CR revision number (1–9); the original observation records 11,213 (32.7% of CRs). |
| clausesAffected | String | TDoc List from #120 onward, or Phase 4 | Clause numbers affected by the CR. The survey here counted 18 later meetings with this column. |
| tsgCRPack | String | TSG CR Pack | CR Pack number submitted to the TSG (e.g., RP-250233) |
| affectsUICC | Boolean | UICC | Whether the CR affects UICC |
| affectsME | Boolean | ME | Whether the CR affects ME |
| affectsRAN | Boolean | RAN | Whether the CR affects RAN |
| affectsCN | Boolean | CN | Whether the CR affects CN |

**RAN2 observations:** This section records 11,214 CR revisions (32.2%). The figures above and here differ, and the recording scope and denominator have not been reconciled. Affected clauses are available in TDoc Lists from #120. Phase 4 is the path for extracting affected clauses.

---

## 5. LS properties inherited from Tdoc and added here

### 5.1 Additional object properties

| Property | Range | Data source | Description |
| --- | --- | --- | --- |
| sentTo | WorkingGroup | To | LS recipient group or groups |
| ccTo | WorkingGroup | Cc | Working groups copied on the LS. Multiple groups are allowed. |
| originalLS | Tdoc | Original LS | For an incoming LS, the original LS document from the sending group |
| originatedFrom | WorkingGroup | WG derived from Original LS | Sending group for an incoming LS, inferred from the Original LS number prefix (e.g., S2-xxx → SA2) |

### 5.2 Additional data property

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| direction | String (Enum) | Derived from Type | Direction of the LS, either in (incoming) or out (outgoing) |

---

## 6. Properties of other classes

### 6.1 Meeting

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| meetingNumber | String | Filename | Meeting number as recorded (e.g., RAN2#120 or RAN2#101bis-e) |
| canonicalMeetingNumber | String | Normalized from meetingNumber | Canonical meeting number with the `-e` suffix removed |
| meetingNumberInt | Integer | Derived from canonicalMeetingNumber | Numeric key used for CQ result sorting |
| workingGroup | String | Fixed to "RAN2" | Working group hosting the meeting |

**Meeting ID normalization**

| Original | canonicalMeetingNumber | meetingNumberInt | Description |
| --- | --- | --- | --- |
| RAN2#101bis-e | RAN2#101bis | 101 | Remove the e-meeting suffix. |
| RAN2#113bis-e | RAN2#113bis | 113 | Remove the e-meeting suffix and keep bis. |
| RAN2#120 | RAN2#120 | 120 | Unchanged |

**Meeting suffixes:** RAN1 can use `b` (e.g., 84b), while RAN2 uses `bis` (e.g., 93bis). Preserve bis when normalizing the meeting identifier.

### 6.2 Company

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| companyName | String | Parsed from Source | Canonical company or organization name (e.g., Example Systems) |
| aliases | List<String> | company_aliases.json | Alternative names found in the normalization dictionary |

### 6.3 Contact

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| contactName | String | Contact | Contact person's name |
| contactId | String | Contact ID | Unique contact ID in the 3GPP system |

### 6.4 WorkItem

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| workItemCode | String | Parsed from Related WIs | Work item code (e.g., NR_RRC_inactive-Core) |

### 6.5 AgendaItem

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| agendaNumber | String | Agenda item | Hierarchical agenda item number (e.g., 9.1 or 9.1.1) |
| agendaDescription | String | Agenda item description | Agenda item description |

### 6.6 Release

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| releaseName | String | Release | 3GPP release name (e.g., Rel-18 or Rel-19). See Step 1 §2.3 for the defensive filter. |

### 6.7 Spec

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| specNumber | String | Spec | Specification number (e.g., 38.331 or 38.321) |
| specVersion | String | Version | Specification version (e.g., 18.5.0) |
| specTitle | String | External data or dynamic generation | Specification title (e.g., "Example specification title") |

### 6.8 WorkingGroup

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| wgName | String | Parsed from To and Cc | Working group name (e.g., RAN2 or SA2) |

---

## 7. All object properties

| # | Property | Domain | Range | Description |
| --- | --- | --- | --- | --- |
| 1 | submittedBy | Tdoc | Company | Company that submitted the TDoc |
| 2 | hasContact | Tdoc | Contact | Contact for the TDoc |
| 3 | relatedTo | Tdoc | WorkItem | Work item associated with the TDoc |
| 4 | belongsTo | Tdoc | AgendaItem | Agenda item for the TDoc |
| 5 | targetRelease | Tdoc | Release | Release targeted by the TDoc |
| 6 | presentedAt | Tdoc | Meeting | Meeting where the TDoc was presented |
| 7 | isRevisionOf | Tdoc | Tdoc | Earlier version of the TDoc |
| 8 | revisedTo | Tdoc | Tdoc | Later version of the TDoc |
| 9 | replyTo | Tdoc | Tdoc | TDoc addressed by the reply |
| 10 | replyIn | Tdoc | Tdoc | TDoc containing the reply |
| 11 | modifies | CR | Spec | Spec modified by the CR |
| 12 | sentTo | LS | WorkingGroup | LS recipient |
| 13 | ccTo | LS | WorkingGroup | Working group copied on the LS |
| 14 | originalLS | LS | Tdoc | Original LS |
| 15 | originatedFrom | LS | WorkingGroup | Working group that sent the LS |

---

## 8. All data properties

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | tdocNumber | Tdoc | String | Unique TDoc identifier |
| 2 | title | Tdoc | String | TDoc title |
| 3 | abstract | Tdoc | String | TDoc abstract |
| 4 | type | Tdoc | String (Enum) | TDoc type |
| 5 | status | Tdoc | String (Enum) | Decision status |
| 6 | for | Tdoc | String (Enum) | Purpose |
| 7 | reservationDate | Tdoc | DateTime | Reservation time |
| 8 | uploadedDate | Tdoc | DateTime | Upload time |
| 9 | secretaryRemarks | Tdoc | String | Meeting secretary's note |
| 10 | crNumber | CR | String | CR number |
| 11 | crCategory | CR | String (Enum) | CR category |
| 12 | clausesAffected | CR | String | Affected clauses from #120 onward in TDoc Lists, or from Phase 4 |
| 13 | tsgCRPack | CR | String | TSG CR Pack |
| 14 | crRevision | CR | String | CR revision number |
| 15 | affectsUICC | CR | Boolean | Whether UICC is affected |
| 16 | affectsME | CR | Boolean | Whether ME is affected |
| 17 | affectsRAN | CR | Boolean | Whether RAN is affected |
| 18 | affectsCN | CR | Boolean | Whether CN is affected |
| 19 | direction | LS | String (Enum) | LS direction |
| 20 | meetingNumber | Meeting | String | Meeting number as recorded |
| 21 | canonicalMeetingNumber | Meeting | String | Normalized meeting number |
| 22 | meetingNumberInt | Meeting | Integer | Numeric sort key |
| 23 | workingGroup | Meeting | String | Host working group |
| 24 | companyName | Company | String | Company name |
| 25 | contactName | Contact | String | Contact name |
| 26 | contactId | Contact | String | Contact ID |
| 27 | workItemCode | WorkItem | String | Work item code |
| 28 | agendaNumber | AgendaItem | String | Agenda item number |
| 29 | agendaDescription | AgendaItem | String | Agenda item description |
| 30 | releaseName | Release | String | Release version name |
| 31 | specNumber | Spec | String | Specification number |
| 32 | specVersion | Spec | String | Specification version |
| 33 | specTitle | Spec | String | Specification title |
| 34 | wgName | WorkingGroup | String | Working group name |
| 35 | aliases | Company | List<String> | Company aliases |

---

## 9. Inverse properties

| Property | Inverse property | Meaning |
| --- | --- | --- |
| isRevisionOf | revisedTo | If A is a revision of B, B is revised to A. |
| replyTo | replyIn | If A replies to B, B has a reply in A. |

---

---

## Step 6: Define constraints (facets)

> Method in practice
>
>
> For each property, specify its value type, allowed values, how many values it can take, and any additional constraints.
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Purpose of Step 6

- Define **constraints (facets)** on the properties from Step 5.
- **Cardinality**: Number of values (0..1, 1, 0..*, 1..*).
- **Required**: Whether an instance must have a value at creation.
- **Functional**: Whether at most one value is allowed.
- **Inverse**: Whether an inverse relationship is defined.
- **Enumeration** defines the list of allowed values.

---

## 2. Facet Types

| Facet | Meaning | Example |
| --- | --- | --- |
| **Cardinality** | Number of property values | 0..1, 1, 0..*, 1..* |
| **Required** | Whether a value is required | Yes / No |
| **Functional** | Allows a single value | Yes (at most one) |
| **Inverse** | Relationship in the opposite direction | isRevisionOf ↔ revisedTo |

### Cardinality notation

| Notation | Meaning | Required | Functional |
| --- | --- | --- | --- |
| 1 | Exactly one | Yes | Yes |
| 0..1 | Zero or one | No | Yes |
| 1..* | One or more | Yes | No |
| 0..* | Zero or more | No | No |

---

## 3. Constraints on Tdoc properties

### 3.1 Object Property

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| submittedBy | Tdoc | Company | 0..* | No | Multiple companies can submit jointly. See [P1-V03] for missing Source values. |
| hasContact | Tdoc | Contact | 1 | Yes | Every TDoc in the design scope had a Contact. |
| relatedTo | Tdoc | WorkItem | 0..* | No | Some TDocs have no Related WIs. |
| belongsTo | Tdoc | AgendaItem | 1 | Yes | Every TDoc in the original input had an Agenda item. |
| targetRelease | Tdoc | Release | 0..1 | No | Some TDocs have no Release value. The parser filters malformed values. |
| presentedAt | Tdoc | Meeting | 1 | Yes | The original input assigns each TDoc to one meeting. |
| isRevisionOf | Tdoc | Tdoc | 0..1 | No | The first version has no predecessor. |
| revisedTo | Tdoc | Tdoc | 0..* | No | A TDoc may lead to multiple later revisions. |
| replyTo | Tdoc | Tdoc | 0..* | No | One TDoc can reply to several documents. |
| replyIn | Tdoc | Tdoc | 0..* | No | Multiple working groups can reply. |

### 3.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| tdocNumber | Tdoc | String | 1 | Yes | Unique identifier of a TDoc |
| title | Tdoc | String | 1 | Yes | Every TDoc in the original input had a title. |
| abstract | Tdoc | String | 0..1 | No | Empty in most records |
| type | Tdoc | String (Enum) | 1 | Yes | Every TDoc in the original input had a type. |
| status | Tdoc | String (Enum) | 1 | Yes | Every TDoc in the original input had a status. |
| for | Tdoc | String (Enum) | 0..1 | No | Some TDocs have no For value. |
| reservationDate | Tdoc | DateTime | 1 | Yes | Every TDoc in the original input recorded a reservation date. |
| uploadedDate | Tdoc | DateTime | 0..1 | No | A reserved TDoc may not have been uploaded. |
| secretaryRemarks | Tdoc | String | 0..1 | No | Present when the meeting secretary added a note. |

---

## 4. Constraints on additional CR properties
### 4.1 Object Property

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| modifies | CR | Spec | 0..* | No | 34,852 of 34,853 observed CRs named a Spec. One early pCR (R2-161663, #93) had null. The model allows multiple values on tdoc:modifies. |

### 4.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| crNumber | CR | String | 0..1 | No | A draftCR has not been assigned a CR number. |
| crCategory | CR | String (Enum) | 0..1 | No | Some CRs are uncategorized. |
| crRevision | CR | String | 0..1 | No | Present on some CRs (11,214, or 32.2%, in this historical breakdown). |
| clausesAffected | CR | String | 0..1 | No | From the TDoc List for later meetings (#120 onward), otherwise from Phase 4. |
| tsgCRPack | CR | String | 0..1 | No | Present on approved CRs. |
| affectsUICC | CR | Boolean | 0..1 | No | Present only when specified. |
| affectsME | CR | Boolean | 0..1 | No | Present only when specified. |
| affectsRAN | CR | Boolean | 0..1 | No | Present only when specified. |
| affectsCN | CR | Boolean | 0..1 | No | Present only when specified. |

---

## 5. Constraints on additional LS properties

### 5.1 Object Property

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| sentTo | LS | WorkingGroup | 0..* | No | Some outgoing LS rows in Tdoc_list lack recipient metadata. See [P1-V04] and consult the original LS for recipients. |
| ccTo | LS | WorkingGroup | 0..* | No | Copy recipients are optional. |
| originalLS | LS | Tdoc | 0..* | No | Applies to incoming LSs. One incoming LS may name multiple originals. |
| originatedFrom | LS | WorkingGroup | 0..1 | No | Applies to incoming LSs. |

### 5.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| direction | LS | String (Enum) | 1 | Yes | Every LS has a direction (in or out). |

---

## 6. Constraints for other classes

### 6.1 Meeting

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| meetingNumber | Meeting | String | 1 | Yes | Meeting number as recorded |
| canonicalMeetingNumber | Meeting | String | 1 | Yes | Normalized meeting number |
| meetingNumberInt | Meeting | Integer | 1 | Yes | Numeric sort key |
| workingGroup | Meeting | String | 1 | Yes | Host working group |

### 6.2 Company

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| companyName | Company | String | 1 | Yes | Unique company or organization name |
| aliases | Company | List<String> | 0..* | No | Alternative company names |

### 6.3 Contact

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| contactName | Contact | String | 1 | Yes | Contact person's name |
| contactId | Contact | String | 1 | Yes | Unique contact ID |

### 6.4 WorkItem

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| workItemCode | WorkItem | String | 1 | Yes | Unique work item code |

### 6.5 AgendaItem

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| agendaNumber | AgendaItem | String | 1 | Yes | Agenda item number |
| agendaDescription | AgendaItem | String | 1 | Yes | Agenda item description |

### 6.6 Release

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| releaseName | Release | String | 1 | Yes | Release name |

### 6.7 Spec

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| specNumber | Spec | String | 1 | Yes | Specification number |
| specVersion | Spec | String | 0..1 | No | Specification version |
| specTitle | Spec | String | 0..1 | No | Specification title |

### 6.8 WorkingGroup

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| wgName | WorkingGroup | String | 1 | Yes | Unique working group name |

---

## 7. Inverse properties

| Property | Inverse property | Meaning |
| --- | --- | --- |
| isRevisionOf | revisedTo | If A is a revision of B, B is revised to A. |
| replyTo | replyIn | If A replies to B, B has a reply in A. |

---

## 8. Enumerations

### 8.1 type (TDoc type)

| Value | Meaning |
| --- | --- |
| discussion | General technical proposal or discussion document |
| CR | Official Change Request |
| draftCR | Draft Change Request |
| pCR | Proposed CR |
| LS out | Outgoing Liaison Statement |
| LS in | Incoming Liaison Statement |
| other | Other document |
| report | Report |
| Work Plan | Work plan |
| draft TR | Draft Technical Report |
| draft TS | Draft Technical Specification |
| agenda | Meeting agenda |
| WI summary | Work item summary |
| response | Response document |
| CR pack | CR bundle |
| TS or TR cover | TS or TR cover sheet |

**RAN2 observations:** The recorded scope included rare types such as `CR pack` and `TS or TR cover` (one each). The scan found no `WID new` or `SID new` in this scope, so they are not listed as RAN2 types here.

### 8.2 status (decision status)

| Value | Meaning |
| --- | --- |
| available | Received before the meeting |
| noted | Noted for reference |
| not treated | Not addressed at the meeting |
| revised | Replaced by a revision |
| agreed | Agreed |
| endorsed | Endorsed |
| postponed | Deferred to the next meeting |
| withdrawn | Withdrawn by the submitter |
| reserved | Number assigned, document not yet submitted |
| not pursued | No longer being pursued |
| approved | Formally approved |
| merged | Merged with another document |
| treated | Addressed |
| not concluded | No conclusion reached |
| conditionally agreed | Agreed subject to conditions |
| reissued | Reissued (additional RAN2 value) |
| rejected | Rejected (additional RAN2 value) |

**Additional RAN2 status values:** `reissued` and `rejected`

### 8.3 for (document purpose)

| Value | Meaning |
| --- | --- |
| Decision | Requests a decision |
| Agreement | Requests agreement |
| Discussion | Requests discussion |
| Approval | Requests approval |
| Action | Requests action |
| Endorsement | Requests endorsement |
| Information | Shares information |
| Presentation | For presentation |

Uses the same in and out values as RAN1.

### 8.4 direction (LS direction)

| Value | Meaning |
| --- | --- |
| out | Sent from this working group to another group |
| in | Received by this working group from another group |

### 8.5 crCategory (CR category)

| Value | Meaning |
| --- | --- |
| F | Correction |
| B | Addition of a feature |
| A | Mirror CR applying the same change to another release |
| D | Editorial change |
| C | Functional modification of a feature |
| E | Early implementation |

RAN2 uses the same six values as RAN1. An initial draft included numeric legacy codes 1, 2 and 3. The scan found none, so they were removed from the design.

### 8.6 releaseName (release values)

| Value |
| --- |
| Rel-20 |
| Rel-19 |
| Rel-18 |
| Rel-17 |
| Rel-16 |
| Rel-15 |
| Rel-14 |
| Rel-13 |
| Rel-12 |
| Rel-11 |
| Rel-10 |
| Rel-9 |
| Rel-8 |
| Rel-5 |

**RAN2 observation:** Early meetings included legacy references to `Rel-5`.

---

## 9. Required property summary for the original Phase 1 input

### 9.1 Required data properties

| Class | Required properties |
| --- | --- |
| Tdoc | tdocNumber, title, type, status, reservationDate |
| CR | Inherited |
| LS | direction |
| Meeting | meetingNumber, canonicalMeetingNumber, meetingNumberInt, workingGroup |
| Company | companyName |
| Contact | contactName, contactId |
| WorkItem | workItemCode |
| AgendaItem | agendaNumber, agendaDescription |
| Release | releaseName |
| Spec | specNumber |
| WorkingGroup | wgName |

### 9.2 Required object properties

| Class | Required properties |
| --- | --- |
| Tdoc | hasContact, belongsTo, presentedAt |
| CR | modifies allows 0..*. A pCR may lack Spec, and the model can represent multiple specifications. |

---

## 10. Functional property summary

Object properties that allow a single value:

| Property | Domain | Range | Meaning |
| --- | --- | --- | --- |
| hasContact | Tdoc | Contact | One contact |
| belongsTo | Tdoc | AgendaItem | One agenda item |
| targetRelease | Tdoc | Release | One target release |
| isRevisionOf | Tdoc | Tdoc | One preceding version |
| originatedFrom | LS | WorkingGroup | One originating WG |

`presentedAt` is non-functional, with cardinality 0..*. Phase 1 assigns each TDoc to one meeting. A Phase 2 meeting report may take up the same numbered summary again, so the graph can link that TDoc to another meeting.

---

---

## Step 7: Instance generation specification

> Method in practice
>
>
> Create each instance by choosing its class, assigning an identity, and recording its property values.
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Purpose of Step 7

- Define **instance generation rules** using the classes, properties and constraints in Steps 4–6.
- **ID generation:** Patterns for instance identifiers.
- **Input mapping** shows how Tdoc_list fields become property values.
- **Illustrative instances** show the structure using synthetic titles, company names and contacts.

---

## 2. Data Source

| Item | Details |
| --- | --- |
| Files | TDoc_List Excel (64 files across 61 meetings in the recorded scope) |
| Path | TDoc List Excel input directory (meeting .xlsx and .xlsm files) |
| Total TDocs | [P1-V01] after deduplication |

---

## 3. Instance sources

| Class | Source |
| --- | --- |
| Meeting | Filename (RAN2#{N} pattern) |
| Release | Release column after the defensive filter |
| Company | Normalized Source column |
| Contact | Contact and Contact ID columns |
| WorkItem | Related WIs column |
| AgendaItem | Agenda item column |
| Spec | Spec column |
| WorkingGroup | To and Cc columns |
| General Tdoc | Type such as discussion, other or report |
| CR | Type is CR, draftCR or pCR |
| LS | Type is LS out or LS in |

---

## 4. Generation order

| Order | Classes | Reason |
| --- | --- | --- |
| 1 | Meeting, Release, Company, Contact, WorkItem, AgendaItem, Spec, WorkingGroup | Reference targets with no dependencies here |
| 2 | Tdoc, CR, LS | Reference the preceding classes |

---

## 5. ID generation rules

### 5.1 ID principles

| Principle | Meaning |
| --- | --- |
| Uniqueness | Unique within a class |
| Immutability | Unchanged once created |
| Meaning | Reflects a domain concept |
| Traceability | Can be mapped to the data source |

### 5.2 ID patterns by class

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Meeting | meetingNumber | `{WG}#{meeting}[-e]` | RAN2#120, RAN2#101bis-e |
| Release | releaseName | `Rel-{number}` | Rel-18, Rel-19 |
| Company | companyName | Normalized company name | Example Systems, Demo Networks |
| Contact | contactId | 3GPP system ID | 99999 (illustrative) |
| WorkItem | workItemCode | Work item code | NR_RRC_inactive-Core |
| AgendaItem | meetingNumber + agendaNumber | Composite key | RAN2#120-9.1 |
| Spec | specNumber | Specification number | 38.331, 38.321 |
| WorkingGroup | wgName | Working group name | SA2 |
| Tdoc, CR, LS | tdocNumber | `R2-{YYNNNNN}` | R2-2500001 |

**RAN2 identifiers** use `R2-` for TDocs, `RAN2#` for meeting numbers and lowercase `bis` for the meeting suffix.

---

## 6. Instance generation by class

The generator checks source workbooks, the Company catalog, specification titles and each JSON-LD context
before publishing the eight reference classes as a result set. On failure or interruption, it restores
the previous files. It replaces files one at a time and rolls back those replacements on an error.

### 6.1 Meeting

| Item | Details |
| --- | --- |
| Source | Filename (TDoc_List_Meeting_RAN2#{N}.xlsx) |
| ID | Original meetingNumber value |

| Property | Source | Transformation | Example |
| --- | --- | --- | --- |
| meetingNumber | Derived from the filename | Keep the source value | "RAN2#101bis-e" |
| canonicalMeetingNumber | meetingNumber | Remove the `-e` suffix | "RAN2#101bis" |
| meetingNumberInt | canonicalMeetingNumber | Extract digits after `#`, omitting bis | 101 |
| workingGroup | Fixed to "RAN2" | — | "RAN2" |

**RAN2 filename patterns**
- `TDoc_List_Meeting_RAN2#100.xlsx` → RAN2#100
- `TDoc_List_Meeting_RAN2#101-Bis.xlsx` becomes RAN2#101bis (lowercase bis).
- `TDoc_List_Meeting_RAN2#113-bis-e.xlsx` → RAN2#113bis-e → canonical: RAN2#113bis
- `TDoc_List_RAN2#96_110217.xlsm` becomes RAN2#96 (ignore the date suffix).
- `TDoc_List_Meeting_ RAN2#132.xlsx` becomes RAN2#132 (trim whitespace).

**Case normalization for bis:** Normalize BIS, Bis and bis in filenames to lowercase `bis`.

| Original | Normalized |
| --- | --- |
| `-BIS` | `bis` |
| `-Bis` | `bis` |
| `-bis` | `bis` |

### 6.2 Release

| Property | Source | Example |
| --- | --- | --- |
| releaseName | Release column | "Rel-19" |

**Defensive Release filter:** Ignore a value if it does not start with "Rel-" (see Step 1 §2.3).
**Observed values:** Rel-5, Rel-8, Rel-9, Rel-10, Rel-11, Rel-12, Rel-13, Rel-14, Rel-15, Rel-16, Rel-17, Rel-18, Rel-19, Rel-20

### 6.3 Company

| Property | Source | Example |
| --- | --- | --- |
| companyName | Extracted and normalized from Source | "Example Systems" |

**Special cases in Source**

| Source value | Treatment | Basis |
| --- | --- | --- |
| "Chairman" | Role only. Skip it as a company or separate it as a role. | Three observed rows |
| "MCC" | Treat ETSI's Mobile Competence Centre (secretariat) as a Company. | Existing convention |
| "Moderator (Example Systems)" | Separate role and company, retaining Example Systems as the Company. | Pipeline in §9.2 |
| "Rapporteur (Demo Networks, Sample Electronics)" | Separate role and retain the company values. | Parse the comma within parentheses in the role context. |

### 6.4 Contact

| Property | Source | Example |
| --- | --- | --- |
| contactName | Contact column | "Example Contact" |
| contactId | Contact ID column | "99999" |

### 6.5 WorkItem

| Property | Source | Example |
| --- | --- | --- |
| workItemCode | Derived from Related WIs | "NR_RRC_inactive-Core" |

### 6.6 AgendaItem

| Property | Source | Example |
| --- | --- | --- |
| agendaNumber | Agenda item column | "9.1" |
| agendaDescription | Agenda item description column | "Example agenda topic" |

**Composite key:** `{meetingNumber}-{agendaNumber}`. The same agendaNumber may refer to different subjects at different meetings.

### 6.7 Spec

| Property | Source | Example |
| --- | --- | --- |
| specNumber | Spec column | "38.331" |
| specVersion | Version column (optional) | "18.5.0" |

### 6.8 WorkingGroup

| Property | Source | Example |
| --- | --- | --- |
| wgName | Derived from To and Cc | "SA2" |

### 6.9 General Tdoc

Tdoc generation validates company alias format and sets up separate deduplication state for each run.
It prepares Tdoc, Contact scope adjustments, revision evidence and diagnostics before replacing outputs
in sequence through the shared publish helper. A preparation failure, or an error or interruption during replacement, preserves or restores the prior result set.
When comparing duplicate rows, keep the original representation of numeric-looking text that cannot be represented as an integer.

| Item | Details |
| --- | --- |
| Condition | Type is discussion, other, report, agenda, Work Plan, draft TR, draft TS, response, WI summary, CR pack or TS or TR cover |
| ID | tdocNumber |

**Data property mappings**

| Property | Source column | Required |
| --- | --- | --- |
| tdocNumber | TDoc | ✅ |
| title | Title | ✅ |
| abstract | Abstract | ❌ |
| type | Type | ✅ |
| status | TDoc Status | ✅ |
| for | For | ❌ |
| reservationDate | Reservation date | ✅ |
| uploadedDate | Uploaded | ❌ |
| secretaryRemarks | Secretary Remarks | ❌ |

**Object property mappings**

| Property | Source column | Target class | Required |
| --- | --- | --- | --- |
| submittedBy | Source | Company | ❌ |
| hasContact | Contact ID | Contact | ✅ |
| relatedTo | Related WIs | WorkItem | ❌ |
| belongsTo | Agenda item | AgendaItem | ✅ |
| targetRelease | Release | Release | ❌ |
| presentedAt | Filename | Meeting | Yes |
| isRevisionOf | Is revision of | Tdoc | ❌ |
| revisedTo | Revised to | Tdoc | ❌ |
| replyTo | Reply to | Tdoc | ❌ |
| replyIn | Reply in | Tdoc | ❌ |

### 6.10 CR (subclass of Tdoc)

| Item | Details |
| --- | --- |
| Condition | Type is CR, draftCR or pCR |
| ID | tdocNumber |
| Inheritance | All Tdoc properties and relationships |

**Additional data property mappings**

| Property | Source column | Required |
| --- | --- | --- |
| crNumber | CR | ❌ |
| crCategory | CR category | ❌ |
| crRevision | CR revision | ❌ |
| clausesAffected | Clauses Affected (#120 onward) or Phase 4 | No |
| tsgCRPack | TSG CR Pack | ❌ |
| affectsUICC | UICC | ❌ |
| affectsME | ME | ❌ |
| affectsRAN | RAN | ❌ |
| affectsCN | CN | ❌ |

**Additional object property mapping**

| Property | Source column | Target class | Required |
| --- | --- | --- | --- |
| modifies | Spec | Spec | Optional (0..*, link when the row names a Spec) |

### 6.11 LS (subclass of Tdoc)

| Item | Details |
| --- | --- |
| Condition | Type is LS out or LS in |
| ID | tdocNumber |
| Inheritance | All Tdoc properties and relationships |

**Additional data property mapping**

| Property | Source column | Required |
| --- | --- | --- |
| direction | Derived from Type ("in" or "out") | Yes |

**Additional object property mappings**

| Property | Source column | Target class | Required |
| --- | --- | --- | --- |
| sentTo | To | WorkingGroup | ❌ |
| ccTo | Cc | WorkingGroup | ❌ |
| originalLS | Original LS | Tdoc (external) | No |
| originatedFrom | Derived from Original LS | WorkingGroup | No |

## Naming conventions across RAN2 Phases 1–11

| Layer | Rule | Example |
| --- | --- | --- |
| Design specification (ontology property) | camelCase | `tdocNumber`, `crNumber`, `presentedAt`, `belongsTo`, `clausesAffected` |
| Neo4j property key | camelCase | `tdocNumber`, `reservationDate` (current Phase 1 loader) |
| Neo4j relationship type | UPPER_SNAKE_CASE | `PRESENTED_AT`, `BELONGS_TO` |
| Intermediate JSON parser output | snake_case | `cr_number`, `reason_for_change`, `clauses_affected` (raw Phase 4 and Phase 8 parser output) |
| Qdrant payload | camelCase | `tdocNumber`, `sectionId`, `specNumber` (Phase-6~9) |
| Source columns and quotations | Keep the source spelling | "Clauses Affected" (TDoc_list column), "Source" (CR form) |

Each parser or loader maps camelCase ontology names to the format used by its JSON or database output. The current [Phase 1 loader](../../../../../../../../scripts/tsg/RAN/formal/RAN2/phase-1/neo4j/01_load_kg.py) uses camelCase property keys and UPPER_SNAKE_CASE relationship types.

### Shared identifier conventions (F-04, F-05 and F-10)

| Concept | Official term in design specifications | Related forms in documentation |
| --- | --- | --- |
| TDoc number | `tdocNumber` (property) | TDoc number in prose. Use Tdoc only for the class identifier. |
| CR number | `crNumber` (property) | CR number in prose, `cr_number` in intermediate JSON |
| Meeting identifier | `canonicalMeetingNumber` (normalized value, e.g., RAN2#131bis) | `meetingNumber` (recorded value), `meetingId` (normalized Qdrant payload value) |
| Clauses Affected | `clausesAffected` (ontology property) | "Clauses Affected" when referring to the source column, `clauses_affected` in JSON |

---

## 7. Data transformation rules

### 7.1 Fields with multiple values

| Column | Treatment | Result |
| --- | --- | --- |
| Source | Split on commas outside parentheses, trim whitespace and remove role markers. | Multiple Company references |
| Related WIs | Split on commas and trim whitespace. | References to multiple WorkItems |
| To | Split on commas and trim whitespace. | References to multiple WorkingGroups |
| Cc | Split on commas and trim whitespace. | References to multiple WorkingGroups |

The Company dictionary and Tdoc submitter references use the same Source parser. It preserves commas inside
nested parentheses and characters within company names so both outputs use consistent company identifiers.

### 7.2 Type conversion

| Column | Input type | Output |
| --- | --- | --- |
| Spec | float (38.331) | String "38.331" |
| CR | float (693.0) | String "693" |
| Reservation date | String | ISO 8601 |
| Uploaded | Timestamp | ISO 8601 |
| CR revision | float (1.0) or String ("2") | String "1" or "2", with decimal part removed |
| UICC, ME, RAN, CN | Boolean | Unchanged |

### 7.3 Class selection

| Type value | Class |
| --- | --- |
| CR, draftCR, pCR | CR |
| LS out, LS in | LS |
| All others | Tdoc |

### 7.4 Defensive Release filter for RAN2

| Condition | Treatment |
| --- | --- |
| Release value starts with "Rel-" | Process normally |
| Release value starts with "R2-" | Ignore the misplaced TDoc number |
| Release value is empty | Omit the targetRelease relationship |

The design scan found zero malformed values. Keep the filter for future inputs.

---

## 8. Referential integrity

### 8.1 References within the same dataset

| Property | Meaning |
| --- | --- |
| isRevisionOf | Usually points within the dataset |
| revisedTo | Usually points within the dataset |
| replyIn | Some references point within the dataset |

### 8.2 References to other meetings or working groups

| Property | Meaning | Treatment |
| --- | --- | --- |
| replyTo | Can refer to a TDoc from an earlier meeting | Store the identifier as text until its target can be linked. |
| originalLS | Refers to a TDoc from another working group | Store the identifier as text until its target can be linked. |

---

## 9. Company normalization

### 9.1 Cases to normalize

| Case | Example |
| --- | --- |
| Case differences | example mobile, Example Mobile, EXAMPLE MOBILE |
| Variants of company names | Demo Networks, Demo Networks Ltd. |
| Abbreviations | Sample Electronics, SE |
| Role prefixes | Moderator (Example Systems), Rapporteur (Demo Telecom) |
| Commas within parentheses | "Moderator (The Example Lab, Inc.)" |

### 9.2 Normalization pipeline

```
[Step 1] Handle commas inside parentheses (regex)
           │
           ▼
[Step 2] Separate the role from the company name (regex)
        "Moderator (Example Systems)" → Company: Example Systems
           │
           ▼
[Step 3] Extract unique company names
           │
           ▼
[Step 4] Apply the normalization dictionary
           │
           ▼
[Step 5] Write company_aliases.json
```

RAN2 uses the same normalization pipeline as RAN1. Most dictionary entries can be shared because the same companies participate in 3GPP.

Before writing its three output files, the company catalog generator checks that each input workbook has exactly one `Source` column and that
extraction and normalization produce valid company aliases. If the input fails validation,
it reports the cause and preserves the existing catalog. The minimum contribution count applies to the complete company dictionary
after validation. Set it with `01_company_normalization.py --min-company-tdocs` (default: 10).

### 9.3 Normalization dictionary format

```json
{
  "Example Systems": {
    "aliases": [
      "Example Systems",
      "Example Systems, Inc.",
      "ESI"
    ]
  },
  "Demo Networks": {
    "aliases": [
      "Demo Networks",
      "DN",
      "Demo Networks Ltd.",
      "Demo Network Group"
    ]
  },
  "Sample Electronics": {
    "aliases": [
      "SE",
      "Sample Electronics"
    ]
  },
  "The Example Lab": {
    "aliases": [
      "The Example Lab",
      "Example Lab",
      "EXAMPLE LAB"
    ]
  },
  "Example Mobile": {
    "aliases": [
      "Example Mobile",
      "Example Mobile Ltd."
    ]
  },
  "Demo Telecom": {
    "aliases": [
      "Demo Telecom",
      "Demo Telecom Inc."
    ]
  }
}
```

**RAN2 Source field observations**:

> The figures here (37,383 records, 31.4%) describe the data examined during design and are not updated when inputs change.
> See the parsing logs for current measurements.

- Missing Source: the historical scan recorded none. Appendix A [P1-V03] records missing source relations in a later validation run.
- Multiple names in Source: 37,383 records (31.4%) were joint contributions.
- The `submittedBy` cardinality of 0..* supports both missing values and contributions from multiple companies.

---

## 10. Illustrative instances
These schematic JSON examples show the graph structure. They are not complete examples of the current JSON-LD serialization.
### 10.1 Meeting example

```json
{
  "@type": "Meeting",
  "meetingNumber": "RAN2#120",
  "canonicalMeetingNumber": "RAN2#120",
  "meetingNumberInt": 120,
  "workingGroup": "RAN2"
}
```

### 10.2 Tdoc example

```json
{
  "@type": "Tdoc",
  "tdocNumber": "R2-2300001",
  "title": "Example technical discussion",
  "type": "discussion",
  "status": "noted",
  "for": "Discussion",
  "submittedBy": [{ "@id": "company:ExampleSystems" }],
  "hasContact": { "@id": "contact:99999" },
  "belongsTo": { "@id": "agenda:9.1" },
  "presentedAt": { "@id": "meeting:RAN2#120" },
  "relatedTo": [{ "@id": "workitem:NR_RRC_inactive-Core" }],
  "targetRelease": { "@id": "release:Rel-19" }
}
```

### 10.3 CR example

```json
{
  "@type": "CR",
  "tdocNumber": "R2-2300088",
  "title": "Example change request",
  "type": "CR",
  "status": "agreed",
  "for": "Agreement",
  "crNumber": "0693",
  "crCategory": "F",
  "crRevision": "2",
  "modifies": { "@id": "spec:38.331" },
  "submittedBy": [{ "@id": "company:DemoNetworks" }],
  "hasContact": { "@id": "contact:99998" },
  "belongsTo": { "@id": "agenda:8.1" },
  "presentedAt": { "@id": "meeting:RAN2#120" }
}
```

### 10.4 LS example

```json
{
  "@type": "LS",
  "tdocNumber": "R2-2300150",
  "title": "Example liaison statement",
  "type": "LS out",
  "status": "approved",
  "direction": "out",
  "sentTo": [{ "@id": "wg:SA2" }, { "@id": "wg:CT1" }],
  "ccTo": [{ "@id": "wg:SA2" }],
  "submittedBy": [{ "@id": "company:SampleElectronics" }],
  "hasContact": { "@id": "contact:99997" },
  "belongsTo": { "@id": "agenda:8.5" },
  "presentedAt": { "@id": "meeting:RAN2#120" }
}
```

---

## 11. Validation rules

The validator verifies the input contract, the check dimensions and the identities of inputs throughout validation, then replaces the report atomically using a temporary file.
It preserves the previous report if validation is interrupted, an error occurs, or writing fails before publication.
If the report path is a symbolic link, the validator exits with an error and preserves its target.

### 11.1 Integrity checks

| Check | Rule |
| --- | --- |
| Duplicate IDs | IDs are unique within each class. |
| Required properties | Every required property has a value. |
| Referential integrity | Reference targets exist. |
| Enum validity | Only declared values are allowed. |

### 11.2 Count checks

| Check | Expected result |
| --- | --- |
| Total TDoc count | See Appendix A [P1-V01] (deduplicated total of TDoc, CR and LS) |

---

## 12. Summary

### 12.1 Instance generation

| Class | ID pattern | Data source |
| --- | --- | --- |
| Meeting | `RAN2#{number}[-e]` | File name |
| Release | `Rel-{number}` | Release column (after filtering invalid values) |
| Company | Normalized company name | Source column |
| Contact | 3GPP ID | Contact ID column |
| WorkItem | Work item code | Related WIs column |
| AgendaItem | Agenda number | Agenda item column |
| Spec | Specification number | Spec column |
| WorkingGroup | Working group name | To and Cc columns |
| Tdoc | `R2-{YYNNNNN}` | TDoc column |
| CR | `R2-{YYNNNNN}` | TDoc column (Type=CR/draftCR/pCR) |
| LS | `R2-{YYNNNNN}` | TDoc column (Type=LS in/out) |

### 12.2 Transformation summary

| Item | Rule |
| --- | --- |
| Multiple values | Split on commas to create separate relationships |
| Type conversion | float to String, DateTime to ISO 8601 |
| Class assignment | Based on Type (CR/LS/Tdoc) |
| Normalization | Apply the Company normalization dictionary. |
| Release filtering | Ignore values without the "Rel-" prefix (invalid values in early meetings) |
| Column normalization | Map `TDoc #` in early meetings to `TDoc` |

---

## 13. Completion

The Phase 1 ontology design is complete.
The figures in Appendix A were measured for the full Phase G regression check. Each V-ID note describes how its figure was obtained.

---

## 14. Appendix ID conventions

Use `P{n}-V{number}`. When citing a measurement from a different phase, cite the original phase's V-ID directly.

**When to assign a V-ID** (all three conditions must be met):
- **Variable**: The measurement can change when records are added or removed.
- **Necessary**: The specification or its validation refers to the result.
- **Not directly derivable**: The result is not immediately apparent from the code and needs to be recorded explicitly.

**V-ID policy across phases** (F-12 consistency):
- Apply these three criteria consistently to Phases 1–11.
- Record straightforward metrics such as 100% parsing coverage (for example, P4-V09 for `tsgMeeting` extraction) when they help detect implementation regressions or reproduce automated checks against the documentation. Mark them "for regression detection" in the notes.
- Mark performance and duration measurements (for example, P10-V07 for end-to-end runtime) as applying to the measured environment and requiring remeasurement if it changes.
- If a phase uses only V-IDs from other phases (for example, Phase 11 references P4-V04), add an "External references only" heading in Appendix A.

---

## Appendix A: Baseline measurements

> Neo4j counts come from RAN2 Neo4j. File counts come from `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/`. Neo4j includes nodes added after Phase 1, so its counts can differ slightly from the Phase 1 JSON-LD totals (`EXPECTED_COUNTS` in `jsonld/04_validation.py`). The notes give both figures where applicable.

| ID | Metric | Measured value | Notes |
| --- | --- | --- | --- |
| P1-V01 | Total TDocs (deduplicated) | 124,292 | Neo4j Tdoc nodes deduplicated by tdocNumber. Phase 1 JSON-LD: 124,271 = Tdoc 78,518 + CR 35,953 + LS 9,800 |
| P1-V02 | TDoc List files | 64 | 58 xlsx + 6 xlsm. #93-BIS and #95-BIS each have an xlsm and an xlsx, while #131bis has two xlsx files with different names, for 61 meetings |
| P1-V03 | Missing Source (no submittedBy) | 7,882 | 6.34% of 124,292. Tdoc nodes without a SUBMITTED_BY relationship in Neo4j. 6,714 TDocs have no submittedBy in Phase 1 JSON-LD |
| P1-V04 | Missing sentTo (LS out) | 365 | 7.32% of 4,989 outbound LS records. The counts match in Neo4j and Phase 1 JSON-LD |
| P1-V05 | Meeting scope | RAN2#93–RAN2#134 | 61 meetings, including bis meetings |
| P1-V06 | TDoc List column distribution | 31–36 columns (64 files: 38 with 31 columns, 3 with 32, and 23 with 36) | Basis for the parser's column indexing |
