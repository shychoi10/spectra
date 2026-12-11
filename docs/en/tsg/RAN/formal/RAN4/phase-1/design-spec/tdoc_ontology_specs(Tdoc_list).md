# Phase 1: RAN4 TDoc List Ontology Design

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md)

The appendix records counts and the release population for the original local build. On a new PC, generate and load instances from selected inputs and measure counts and CQ results again. The body records the initial design. Also follow the [Phase 1 guide](../README.md) for current execution. File counts, field distributions, and earlier scopes are historical observations. The direct Tdoc count excludes CR and LS instances from the Tdoc family. Meeting coverage is the number of distinct meetings linked to Tdocs divided by the target meeting count. An upper cardinality of one (0..1) allows an absent value.

## Step 1: Define domain and scope

> Ontology 101 principle
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope. That is, answer several basic questions: What is the domain that the ontology will cover? For what we are going to use the ontology? For what types of questions the information in the ontology should provide answers? Who will use and maintain the ontology?"*
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Answers to the Starting Questions

### 1.1 What is the domain?

**3GPP RAN4 meeting document (TDoc) metadata and relationships**

RAN4 (Radio Access Network Working Group 4) defines NR RF performance requirements, electromagnetic compatibility (EMC), and conformance testing.

Main specifications:
- **38.101-1~5**: NR UE radio transmit and receive (Part 1-5)
- **38.104**: NR Base Station radio transmit and receive
- **38.113**: NR Base Station EMC
- **38.141-1/2**: NR Base Station conformance testing
- **38.133**: NR Requirements for support of radio resource management

29 TSs total in the 38.1xx series, covering RF, EMC, and conformance.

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
| **Phase-1** | **Tdoc_list (Excel)** | [P1-V04] meetings and [P1-V01] TDocs after deduplication |

Data location: TDoc List Excel files (one or more `.xlsx` files per meeting).

### 1.5 Prerequisites

- **R-J1:** Phase 1 uses **only TDoc List Excel files**. Phase 0 Step 6 DOC-to-DOCX conversion serves Phase 6 body text and is not a prerequisite for Phase 1. To reproduce Phase 1, verify where the Excel files are placed without waiting for Step 6.
- Required Phase 0 prerequisite: TDoc List Excel collection (Step 2 Excel downloads) completed.
- TDoc List Excel placement completed ([P1-V04] target meetings).
- Final Report placement completed for Phase 2. Phase 1 does not read those files.

### 1.6 Characteristics of RAN4 Data

| Item | **RAN4** |
| --- | --- |
| TDoc prefix | **R4- followed by six to seven digits (six at early meetings)** |
| Meeting folder | **TSGR4_{N}** |
| Meeting scope | **#78 through #119 and bis variants ([P1-V04] TDoc List meetings; see Phase 2 for Final Reports)** |
| bis suffixes | **Six variants: Bis, bis, bis-e, bis_e, -bis-e, _eBis** |
| TDoc List columns | **Vary over time (see [P1-V18] for distribution)** |
| Total TDocs | [P1-V01] (deduplicated) |
| Share of CRs | CR count [P1-V02] divided by TDoc count [P1-V01] |
| Core TSs | **38.1xx (RF, EMC, conformance)** |
| Multiple companies in Source | Common, requiring company normalization |
| CR revision | Present for some CRs |

**RAN4 characteristics:**
- **Six- to seven-digit TDoc numbers:** Use `R4-\d{6,7}`.
- **High share of discussion documents:** More common than in the other WGs in the review.
- **Varied Status values:** Includes noted, available, revised, agreed, and endorsed.
- **For: Endorsement/Decision:** Distinct enum values meaningful to RAN4.
- **Six bis variants:** Normalize Bis, bis, bis-e, bis_e, -bis-e, and _eBis using lowercase and separator removal.
- **Column counts:** Of 65 TDoc List files, 28 have 31 columns, five have 32 (#78-BIS through #81), five have 34 (agenda-level first-round lists from #98-bis-e through #102-e), and 27 have 36. Files with fewer than 10 columns are skipped as non-TDoc lists. No such file was observed in this baseline.
- **Nodes outside JSON-LD:** Neo4j contains Tdoc nodes absent from Phase 1 JSON-LD [P1-V17] as well as CR nodes created only in Phase 4 [P1-V16]. The latter match Phase 4 [P4-V09].

---

## 2. Scope

### 2.1 Included

| Include | Exclude |
| --- | --- |
| TDoc metadata | TS and TR bodies |
| TDoc relationships (revision and liaison) | Final Report (minutes) body, covered in Phase 2 |
| Meeting information | Other WG data |
| Company information | |
| Work Item / Agenda Item |  |
| Release information | |

### 2.2 Data Quality Issues

| Issue | Impact | Handling |
| --- | --- | --- |
| **Six- to seven-digit TDoc numbers** | Requires `R4-\d{6,7}` | Use `R4-\d{6,7}` |
| **Six bis suffix variants** | Meeting number extraction may fail | Normalize Bis, bis, bis-e, bis_e, -bis-e, and _eBis to standard bis, lowercasing and removing separators and `_e` |
| **Files other than TDoc lists** | Files with fewer than 10 columns are not TDoc lists. None were observed | Skip and record in `skipped_non_tdoc_files.txt` |
| **Column counts change over time** | 31, 32, 34, or 36 columns, with 28, five, five, and 27 files respectively | Normalize column names and extract Clauses Affected from the 36-column files |
| **Common multi-company Source values** | Company normalization required | Split on commas and normalize with the alias dictionary |
| **Numeric crCategory codes** | No values `1`, `2`, or `3` occurred in the original TDoc lists (§8.5) | The enumeration in §8.5 retains 1/2/3 |
| **Mixed electronic-meeting suffixes** | `-e`, `_e`, `bis-e`, and `bis_e` | Normalize suffixes when extracting meeting numbers |
| **Multiple filename formats** | Meeting number extraction may fail | The 65 files include 43 `TDoc_List_Meeting_RAN4#N`, 12 `TDoc_List_TSGR4_N`, nine beginning `R4-NNNNNNN`, and one `TDoc_List_Meeting.xlsx` without a meeting number (skipped). Meeting identity rules live in `meeting_id.py` |
| **Blank Contact values** | Cannot link to Contact | Allow 0..* hasContact links |

---

## 3. Competency Questions

The following CQs are based on the RAN4 TDoc List structure, whose standard format has 31 columns.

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
| 2-5 | What are the category and affected scope of a given CR? |
| 2-6 | Which TDocs were postponed from this meeting to the next? |
| 2-7 | Which LSs came into this meeting, and what agenda items do they concern? |

*CQ2-5: Phase 1 obtains CR category from the TDoc list. Clauses Affected comes from the newer meetings' TDoc lists (22 files with 36 columns in this observation); Phase 4 CR parsing supplies the remaining data.*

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

### 4.1 Default Sort Order

| CQ group | Primary sort | Secondary sort | Implementation field |
| --- | --- | --- | --- |
| CQ1. TDoc lookup | Meeting number DESC | Agenda number ASC, TDoc number ASC | `meetingNumberInt DESC` |
| CQ2. Trace TDoc relationships | TDoc number ASC | — | `tdocNumber ASC` |
| CQ3. Analyze company contributions | Count DESC (highest first) | Company name ASC | `count DESC` |
| CQ4. History and summaries | Meeting number DESC | TDoc number ASC | `meetingNumberInt DESC` |

*Use `meetingNumberInt` for numerical meeting-number order. String sorting could place #99 after #130.*

// ★ Newest first: default to DESC unless the question requests another order.

### 4.2 Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List lookup | 10 | 1-1 ~ 1-5, 1-9, 2-1 ~ 2-3, 2-6 ~ 2-7, 3-1 ~ 3-2, 3-5, 4-1, 4-3 |
| Single lookup | 1 | 1-6 ~ 1-8, 2-4 ~ 2-5 |
| Aggregation and rankings | 10 | 3-3 ~ 3-4, 3-6, 4-2 |

---

## 5. Validate CQ coverage against TDoc metadata

Check the source for each CQ against the RAN4 TDoc List format, which usually has 31 columns.

| # | Competency question | Data needed | Column available | Answerable | Notes |
| --- | --- | --- | --- | --- | --- |
| **CQ1. Basic TDoc search** | | | | | |
| 1-1 | Which TDocs relate to a work item at a given meeting? | Meeting, Related WIs | ✅ | ✅ | Extract meeting from filename |
| 1-2 | Which TDocs relate to an agenda item at a given meeting? | Meeting, Agenda item | ✅ | ✅ | |
| 1-3 | Which TDocs did a given company submit to a meeting? | Meeting, Source | ✅ | ✅ | |
| 1-4 | Which TDocs were discussed for a given release? | Release | ✅ | ✅ | |
| 1-5 | Which TDocs were approved or agreed at a meeting? | Meeting, TDoc Status | ✅ | ✅ | |
| 1-6 | What disposition (Status) did a TDoc receive? | TDoc Status | ✅ | ✅ | |
| 1-7 | What was the purpose (For) of a TDoc? | For | ✅ | ✅ | |
| 1-8 | Who is the contact person for a TDoc? | Contact | ✅ | ✅ | Some values are blank |
| 1-9 | What is the full list of agenda items and descriptions for this meeting? | Agenda item, description | ✅ | ✅ | |
| **CQ2. Trace TDoc relationships** | | | | | |
| 2-1 | What are the earlier and later revisions of a TDoc? | Is revision of, Revised to | ✅ | ✅ | |
| 2-2 | Where did a liaison statement come from and where was it sent? | Original LS, To, Cc | ✅ | ✅ | |
| 2-3 | To which liaison statement does a TDoc reply? | Reply to, Reply in | ✅ | ✅ | |
| 2-4 | Which TS or specification does a TDoc change? | Spec | ✅ | ✅ | |
| 2-5 | What are a CR's category and impact scope? | CR category, Clauses Affected | △ | △ | CR category: TDoc lists. Clauses Affected: 22 files with 36 columns plus Phase 4 |
| 2-6 | Which TDocs were postponed from this meeting to the next? | TDoc Status (postponed) | ✅ | ✅ | |
| 2-7 | Which liaison statements came into this meeting, and what agenda items do they relate to? | Type (LS in), Agenda item | ✅ | ✅ | |
| **CQ3. Company and competitor analysis** | | | | | |
| 3-1 through 3-6 | Company and competitor analysis | Source, Related WIs, Agenda, Status | ✅ | ✅ | Many multi-company Source values require normalization |
| **CQ4. History and summary** | | | | | |
| 4-1 through 4-3 | History and summary | Multiple meetings, Source, Status, Agenda | ✅ | ✅ | |

---

## 6. Validation results

### 6.1 Issues and resolutions

| Issue | Applicable CQ | Resolution | Status |
| --- | --- | --- | --- |
| **Missing Meeting column** | 1-1, 1-2, 1-3, 1-5 | Add a Meeting class in Step 4 and extract meeting information from filenames. | Resolved |
| **Requires multiple meetings** | 4-1 | The ontology supports this query. Load the relevant historical meetings to answer it. | Schema support |
| **Partial availability of Clauses Affected** | 2-5 | Available from 27 files with 36 columns. Complete the remaining coverage in Phase 4 | △ Supplemented by Phase 4 |
| **Six- to seven-digit TDoc numbers** | All | Apply `R4-\d{6,7}`, specified in Step 7 | ✅ Resolved |
| **Files other than TDoc lists** | All | Skip and log files with fewer than 10 columns | ✅ Resolved |

### 6.2 Conclusion

The RAN4 TDoc List structure (31 standard columns) has identified data sources for all CQs.
Parsing (Step 7) handles RAN4's early six-digit and later seven-digit TDoc numbers, six bis variants, filename variations, and multi-company Source values (24.2%).

---

## Step 2: Consider reusing existing ontologies

> Ontology 101 principle
>
>
> *"It is almost always worth considering what someone else has done and checking if we can refine and extend existing sources for our particular domain and task."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Review Results

This design uses established document metadata, organization, and classification concepts and defines project-specific relationships for meetings, agenda items, CRs, and liaison statements in TDoc lists. The following tables record concepts and mappings considered in the original design. See the current `tdoc-ontology.ttl` for actual classes and properties.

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
| CR data | CR and CR category (Clauses Affected handled in Phase 4) |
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

## Step 3: List important terms

> Ontology 101 principle
>
>
> *"It is useful to write down a list of all terms we would like either to make statements about or to explain to a user."*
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
| Files | Tdoc_list Excel ([P1-V04] meetings, excluding some nonstandard files) |
| Path | TDoc List Excel input directory (`.xlsx` files by meeting) |
| Columns | Vary over time (distribution in [P1-V18]) |
| Total TDocs | [P1-V01] (deduplicated) |

---

## 3. Terms

### 3.1 Class candidates

| Term | Data source | Can it be populated? | Notes |
| --- | --- | --- | --- |
| Tdoc | TDoc column | Yes | Superclass |
| CR | Type column (CR, draftCR, pCR) | Yes | Subclass of Tdoc |
| LS | Type column (LS in, LS out) | Yes | Subclass of Tdoc |
| Meeting | Extract from filename | ✅ | RAN4#{N} pattern |
| Company | Source column | ✅ | Needs parsing and normalization, **often contains multiple companies** |
| Contact | Contact column | ✅ | Some values are blank |
| WorkItem | Related WIs column | Yes | Requires parsing |
| AgendaItem | Agenda item column | ✅ | A few values are blank |
| Release | Release column | ✅ | Rel-12–20 |
| Spec | Spec column | ✅ | |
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
| originatedFrom | Extract from Original LS | LS → WorkingGroup | ✅ |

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
| ~~note~~ | ~~Secretary Remarks~~ | ~~Tdoc~~ | Removed from Step 3 candidates (E-1) |
| contactId | Contact ID | Contact | ✅ |
| contactName | Contact | Contact | ✅ |
| agendaNumber | Agenda item | AgendaItem | ✅ |
| agendaDescription | Agenda item description | AgendaItem | ✅ |
| specNumber | Spec | Spec | ✅ |
| specVersion | Version | Spec | ✅ |
| crNumber | CR | CR | ✅ |
| crRevision | CR revision | CR | ✅ Present for some CRs |
| crCategory | CR category | CR | ✅ (F/A/B/C/D and legacy 1/2/3) |
| clausesAffected | 22 files with 36 columns and Phase 4 | CR | △ Partial |
| tsgCRPack | TSG CR Pack | CR | ✅ |
| direction | Derived from Type | LS | Yes |
| specTitle | External data or dynamic generation | Spec | Yes |

### 3.4 CR impact properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| affectsUICC | UICC | CR | ✅ 22 files with 36 columns |
| affectsME | ME | CR | ✅ 22 files with 36 columns |
| affectsRAN | RAN | CR | ✅ 22 files with 36 columns |
| affectsCN | CN | CR | ✅ 22 files with 36 columns |

### 3.5 Meeting properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| meetingNumber | Filename (RAN4#{N}) | Meeting | ✅ |
| canonicalMeetingNumber | Normalized from meetingNumber | Meeting | Yes |
| meetingNumberInt | Derived from canonicalMeetingNumber | Meeting | Yes |
| workingGroup | Constant "RAN4" | Meeting | ✅ |

### 3.6 Other class properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| companyName | Parsed from Source | Company | Yes |
| aliases | Company normalization | Company | ✅ |
| workItemCode | Parsed from Related WIs | WorkItem | Yes |
| releaseName | Release | Release | ✅ |
| wgName | Parsed from To and Cc | WorkingGroup | Yes |

---

## 4. Columns omitted from the ontology

| Column | Reason |
| --- | --- |
| Agenda item sort order | Used for ordering, independent of the ontology |
| TDoc sort order within agenda item | Used for ordering, independent of the ontology |

**CR revision** is populated for a meaningful share of RAN4 CRs. Retain it as `crRevision` in §3.3.

---

## 5. Columns that need parsing

| Column | Reason | Example |
| --- | --- | --- |
| Source | Often contains multiple values | "Huawei, HiSilicon" → two Company instances |
| Related WIs | Multiple values | "NR_RF_FR2_req_Ph3, NR_BS_RF_Part2_EIRP_OTA" → two WorkItem instances |
| To | Multiple values | Comma-separated WorkingGroup values |
| Cc | Multiple values | Comma-separated WorkingGroup values |
| Release | Input filter | Filter out values without a "Rel-" prefix |

### 5.1 RAN4 Type Distribution

| Type | Handling |
| --- | --- |
| discussion | Tdoc (superclass) |
| CR | CR (subclass) |
| other | Tdoc (superclass) |
| draftCR | CR (subclass) |
| pCR | CR (subclass) |
| LS out | LS (subclass) |
| LS in | LS (subclass) |
| response | Tdoc (superclass) |
| Work Plan | Tdoc (superclass) |
| draft TR | Tdoc (superclass) |
| report | Tdoc (superclass) |
| draft TS | Tdoc (superclass) |
| agenda | Tdoc (superclass) |
| WID new | Tdoc (superclass) |

### 5.2 RAN4 Status Distribution

| Status | Handling |
| --- | --- |
| noted | Data Property |
| available | Data Property |
| revised | Data Property |
| agreed | Data Property |
| endorsed | Data Property |
| reserved | Data Property |
| withdrawn | Data Property |
| endorsed (BL) | Data Property |
| not pursued | Data Property |
| approved | Data Property |
| postponed | Data Property |
| not treated | Data Property |
| merged | Data Property |
| not concluded | Data Property |
| treated | Data Property |
| rejected | Data Property |
| replied to | Data Property |
| conditionally approved | Data Property |

### 5.3 RAN4 For Distribution

| For | Handling |
| --- | --- |
| Agreement | Data Property |
| Discussion | Data Property |
| Approval | Data Property |
| **Endorsement** | Datatype property value **meaningful in RAN4** |
| **Decision** | Datatype property value **meaningful in RAN4** |
| Information | Data Property |

---

## Step 4: Define classes and hierarchies

> Ontology 101 principle
>
>
> *"Define the classes and the class hierarchy... A class can have subclasses that represent concepts that are more specific than the superclass."*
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

11 classes in total.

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

### 5.1 CR (Change Request)

| Criterion | Meets criterion | Details |
| --- | --- | --- |
| Additional properties | ✅ | crNumber, crCategory, crRevision, clausesAffected, tsgCRPack, affectsUICC, affectsME, affectsRAN, affectsCN |
| Distinct relationship | Yes | modifies → Spec |
| Applicable Type values | — | 'CR', 'draftCR', 'pCR' |

**RAN4 characteristics**. 11.0% of CRs have crRevision (8,536 of 77,401). CRs account for 44.3% of documents, second to RAN5 at 85.8%. The crCategory counts are F 26,507, B 18,144, A 10,849, D 285, and C 63, with 21,553 blank. Neither the original TDoc lists nor the output contain codes `1`, `2`, or `3`.

### 5.2 LS (Liaison Statement)

| Criterion | Meets criterion | Details |
| --- | --- | --- |
| Additional property | Yes | direction ('in' / 'out') |
| Distinct relationships | Yes | sentTo → WorkingGroup, ccTo → WorkingGroup, originalLS → Tdoc |
| Applicable Type values | — | 'LS out', 'LS in' |

---

## 6. Class mapping by Type

| Type value | Class | Distinguishing property |
| --- | --- | --- |
| discussion | Tdoc | type = 'discussion' |
| **CR** | **CR** | — |
| other | Tdoc | type = 'other' |
| draftCR | CR | crNumber is null |
| pCR | CR | crNumber is null |
| LS out | LS | direction = 'out' |
| LS in | LS | direction = 'in' |
| response | Tdoc | type = 'response' |
| Work Plan | Tdoc | type = 'Work Plan' |
| draft TR | Tdoc | type = 'draft TR' |
| report | Tdoc | type = 'report' |
| draft TS | Tdoc | type = 'draft TS' |
| agenda | Tdoc | type = 'agenda' |
| WID new | Tdoc | type = 'WID new' |

### Summary of instance counts

| Class | Reference count |
| --- | --- |
| Tdoc (direct instances) | See Appendix A (documents in [P1-V01] other than CRs and LSs) |
| CR | [P1-V02] |
| LS | [P1-V03] |

*CR = CR + draftCR + pCR. LS = LS out + LS in. See [P1-V01] for the total.*

---

## Step 5: Define properties (slots)

> Ontology 101 principle
>
>
> *"Define the properties of classes—slots... Properties describe attributes of instances of a class and relations to other instances."*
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
| submittedBy | Company | Source | Organization that submitted the TDoc. Several organizations may submit jointly, and compound values are common. |
| hasContact | Contact | Contact | TDoc contact person. Some entries are blank. |
| relatedTo | WorkItem | Related WIs | Work item associated with the TDoc. This is a many-to-many relationship. |
| belongsTo | AgendaItem | Agenda item | Agenda item under which the TDoc is discussed. A small number of entries are blank. |
| targetRelease | Release | Release | 3GPP release the TDoc targets (Rel-12 through Rel-20). |
| presentedAt | Meeting | Filename | 3GPP meeting where the TDoc was presented or discussed |
| isRevisionOf | Tdoc | Is revision of | Earlier TDoc revised by this document |
| revisedTo | Tdoc | Revised to | Later TDoc that revises this TDoc. Inverse of isRevisionOf. |
| replyTo | Tdoc | Reply to | TDoc to which this document replies. |
| replyIn | Tdoc | Reply in | TDoc that responds to this document, the inverse of replyTo |

### 3.2 Data Property

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| tdocNumber | String | TDoc | Unique TDoc identifier. **Format: R4- followed by six or seven digits.** |
| title | String | Title | TDoc title. |
| abstract | String | Abstract | TDoc abstract. |
| type | String (Enum) | Type | TDoc type (see the distribution in §5.1). |
| status | String (Enum) | TDoc Status | Decision made at the meeting (see the distribution in §5.2). |
| for | String (Enum) | For | TDoc purpose (see the distribution in §5.3). |
| reservationDate | DateTime | Reservation date | Time when the TDoc number was reserved |
| uploadedDate | DateTime | Uploaded | Time when the TDoc file was uploaded |
| secretaryRemarks | String | Secretary Remarks | Notes from the meeting secretary. |

---

## 4. CR properties inherited from Tdoc and added here

### 4.1 Additional object property

| Property | Range | Data source | Description |
| --- | --- | --- | --- |
| modifies | Spec | Spec | Technical specification the CR seeks to change (for example, 38.101-1). |

### 4.2 Additional data properties

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| crNumber | String | CR | Official CR number. draftCR and pCR entries lack this value. |
| crCategory | String (Enum) | CR category | CR category (F/A/B/C/D plus legacy 1/2/3). |
| crRevision | String | CR revision | CR revision number, when present. |
| clausesAffected | String | TDoc lists (22 files with 36 columns) or Phase 4 | Numbers of the affected clauses. |
| tsgCRPack | String | TSG CR Pack | Number of the CR pack submitted to the TSG. |
| affectsUICC | Boolean | UICC | Whether the CR affects UICC (36-column files only). |
| affectsME | Boolean | ME | Whether the CR affects ME (36-column files only). |
| affectsRAN | Boolean | RAN | Whether the CR affects RAN (36-column files only). |
| affectsCN | Boolean | CN | Whether the CR affects CN (36-column files only). |

---

## 5. LS properties inherited from Tdoc and added here

### 5.1 Additional object properties

| Property | Range | Data source | Description |
| --- | --- | --- | --- |
| sentTo | WorkingGroup | To | Working group to which the LS is addressed. There may be more than one. |
| ccTo | WorkingGroup | Cc | Working groups copied on the LS. Multiple groups are allowed. |
| originalLS | Tdoc | Original LS | For an incoming LS, the original LS document from the sending group |
| originatedFrom | WorkingGroup | WG extracted from Original LS | Working group that sent the incoming LS. |

### 5.2 Additional data property

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| direction | String (Enum) | Derived from Type | Direction of the LS, either in (incoming) or out (outgoing) |

---

## 6. Properties of other classes

### 6.1 Meeting

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| meetingNumber | String | File name | Meeting number as recorded (for example, RAN4#120 or RAN4#107Bis-e). |
| canonicalMeetingNumber | String | Normalized from meetingNumber | Meeting number with the `-e` suffix removed and bis lowercased. |
| meetingNumberInt | Integer | Extracted from canonicalMeetingNumber | Numeric value used for sorting. |
| workingGroup | String | Fixed as "RAN4" | Working group that chairs the meeting. |

**Meeting ID normalization rules (six RAN4 bis variants)**:

| Original | canonicalMeetingNumber | meetingNumberInt | Description |
| --- | --- | --- | --- |
| RAN4#78Bis | RAN4#78bis | 78 | Lowercase Bis to bis. |
| RAN4#108bis | RAN4#108bis | 108 | Unchanged. |
| RAN4#104bis-e | RAN4#104bis | 104 | Remove -e. |
| RAN4#98bis_e | RAN4#98bis | 98 | Remove _e. |
| RAN4#101-bis-e | RAN4#101bis | 101 | Normalize -bis-e to bis. |
| RAN4#94_eBis | RAN4#94bis | 94 | Remove _e and lowercase Bis to bis. |
| RAN4#130 | RAN4#130 | 130 | Unchanged. |

### 6.2 Company

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| companyName | String | Parsed from Source | Canonical name of the company or organization. |
| aliases | List<String> | company_aliases.json | Alternative names and name variants for the company. |

### 6.3 Contact

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| contactName | String | Contact | Name of the contact person. |
| contactId | String | Contact ID | Unique contact ID in the 3GPP system. |

### 6.4 WorkItem

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| workItemCode | String | Parsed from Related WIs | Work item code. |

### 6.5 AgendaItem

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| agendaNumber | String | Agenda item | Agenda item number. |
| agendaDescription | String | Agenda item description | Description of the agenda item. |

### 6.6 Release

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| releaseName | String | Release | 3GPP release name (Rel-12 through Rel-20). |

### 6.7 Spec

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| specNumber | String | Spec | Technical specification number (for example, 38.101-1, 38.104, or 38.133). |
| specVersion | String | Version | Specification version. |
| specTitle | String | External data or generated at runtime | Technical specification title. |

### 6.8 WorkingGroup

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| wgName | String | Parsed from To and Cc | Working group name. |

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
| 1 | tdocNumber | Tdoc | String | Unique TDoc identifier (**R4- followed by six or seven digits**). |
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
| 12 | clausesAffected | CR | String | Affected clauses |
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

## Step 6: Define constraints (facets)

> Ontology 101 principle
>
>
> *"Define the facets of the slots... Slots can have different facets describing the value type, allowed values, the number of the values (cardinality), and other features of the values the slot can take."*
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
| submittedBy | Tdoc | Company | 0..* | ❌ | Several companies may submit jointly, and compound values are common. |
| hasContact | Tdoc | Contact | 0..* | ❌ | Blank values are possible, so use 0..*. |
| relatedTo | Tdoc | WorkItem | 0..* | ❌ | Some TDocs have no Related WIs. |
| belongsTo | Tdoc | AgendaItem | 0..1 | ❌ | A small number of entries are blank, so use 0..1. |
| targetRelease | Tdoc | Release | 0..1 | ❌ | Some TDocs have no Release. |
| presentedAt | Tdoc | Meeting | 1 | Yes | The original input assigns each TDoc to one meeting. |
| isRevisionOf | Tdoc | Tdoc | 0..1 | No | The first version has no predecessor. |
| revisedTo | Tdoc | Tdoc | 0..* | ❌ | Revisions can branch. |
| replyTo | Tdoc | Tdoc | 0..* | ❌ | There may be multiple replies. |
| replyIn | Tdoc | Tdoc | 0..* | No | Multiple working groups can reply. |

**RAN4 specifics**. hasContact permits **0..*** because some values are blank. belongsTo permits 0..1 because a small number of values are blank.

### 3.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| tdocNumber | Tdoc | String | 1 | ✅ | Unique identifier. |
| title | Tdoc | String | 1 | Yes | Every TDoc in the original input had a title. |
| abstract | Tdoc | String | 0..1 | No | Empty in most records |
| type | Tdoc | String (Enum) | 1 | Yes | Every TDoc in the original input had a type. |
| status | Tdoc | String (Enum) | 1 | ✅ | Every TDoc has a status except Void rows whose original status cell is blank (see §8.2). |
| for | Tdoc | String (Enum) | 0..1 | ❌ | Some TDocs have no For value. |
| reservationDate | Tdoc | DateTime | 0..1 | ❌ | Absent in some cases. |
| uploadedDate | Tdoc | DateTime | 0..1 | ❌ | Some documents have not been uploaded. |
| secretaryRemarks | Tdoc | String | 0..1 | ❌ | Present only in some rows. |

---

## 4. Constraints on additional CR properties

### 4.1 Object Property

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| modifies | CR | Spec | 0..* | ❌ | Some draftCR and pCR entries have null Spec values, so the minimum is 0. Observed CRs name one specification, but the model supports several through the multivalued tdoc:modifies property. |

### 4.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| crNumber | CR | String | 0..1 | No | A draftCR has not been assigned a CR number. |
| crCategory | CR | String (Enum) | 0..1 | ❌ | Unspecified in some rows (F/A/B/C/D plus legacy 1/2/3). |
| crRevision | CR | String | 0..1 | ❌ | Present only in some rows. |
| clausesAffected | CR | String | 0..1 | ❌ | 22 files with 36 columns plus Phase 4. |
| tsgCRPack | CR | String | 0..1 | ❌ | Approved CRs only. |
| affectsUICC | CR | Boolean | 0..1 | ❌ | 36-column files only. |
| affectsME | CR | Boolean | 0..1 | ❌ | 36-column files only. |
| affectsRAN | CR | Boolean | 0..1 | ❌ | 36-column files only. |
| affectsCN | CR | Boolean | 0..1 | ❌ | 36-column files only. |

---

## 5. Constraints on additional LS properties

### 5.1 Object Property

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| sentTo | LS | WorkingGroup | 0..* | ❌ | Some outgoing LS entries do not name a recipient. |
| ccTo | LS | WorkingGroup | 0..* | No | Copy recipients are optional. |
| originalLS | LS | Tdoc | 0..* | ❌ | LS in only. One incoming LS may list several original LSs. |
| originatedFrom | LS | WorkingGroup | 0..1 | ❌ | LS in only. |

### 5.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| direction | LS | String (Enum) | 1 | ✅ | Every LS has a direction. |

---

## 6. Constraints for other classes

### 6.1 Meeting

| Property | Type | Cardinality | Required |
| --- | --- | --- | --- |
| meetingNumber | String | 1 | ✅ |
| canonicalMeetingNumber | String | 1 | ✅ |
| meetingNumberInt | Integer | 1 | ✅ |
| workingGroup | String | 1 | ✅ |

### 6.2 Company

| Property | Type | Cardinality | Required |
| --- | --- | --- | --- |
| companyName | String | 1 | ✅ |
| aliases | List<String> | 0..* | ❌ |

### 6.3 Contact

| Property | Type | Cardinality | Required |
| --- | --- | --- | --- |
| contactName | String | 1 | ✅ |
| contactId | String | 1 | ✅ |

### 6.4~6.8: WorkItem, AgendaItem, Release, Spec, WorkingGroup

| Class | Property | Type | Cardinality | Required |
| --- | --- | --- | --- | --- |
| WorkItem | workItemCode | String | 1 | ✅ |
| AgendaItem | agendaNumber | String | 1 | ✅ |
| AgendaItem | agendaDescription | String | 1 | ✅ |
| Release | releaseName | String | 1 | ✅ |
| Spec | specNumber | String | 1 | ✅ |
| Spec | specVersion | String | 0..1 | ❌ |
| Spec | specTitle | String | 0..1 | ❌ |
| WorkingGroup | wgName | String | 1 | ✅ |

---

## 7. Inverse properties

| Property | Inverse property | Meaning |
| --- | --- | --- |
| isRevisionOf | revisedTo | Revision relationship. |
| replyTo | replyIn | LS reply relationship. |

---

## 8. Enumerations

### 8.1 type (TDoc type)

| Value | Meaning |
| --- | --- |
| discussion | General technical proposal or discussion document |
| CR | Official change request. |
| other | Other document |
| draftCR | Draft Change Request |
| pCR | Proposed CR |
| LS out | Outgoing Liaison Statement |
| LS in | Incoming Liaison Statement |
| response | Response document. |
| Work Plan | Work plan. |
| draft TR | Draft Technical Report |
| report | Report |
| draft TS | Draft Technical Specification |
| agenda | Meeting agenda. |
| WID new | Proposal for a new work item. |

### 8.2 status (decision status)

| Value | Meaning |
| --- | --- |
| noted | Noted for reference |
| available | Received. |
| revised | Revised. |
| agreed | Agreed |
| endorsed | Endorsed |
| reserved | Reserved. |
| withdrawn | Withdrawn. |
| **endorsed (BL)** | **Baseline endorsed.** |
| **not pursued** | **No longer pursued.** |
| approved | Formally approved |
| postponed | Deferred to the next meeting |
| not treated | Not addressed at the meeting. |
| merged | Merged with another document |
| not concluded | No conclusion reached |
| treated | Addressed. |
| rejected | Rejected. |
| replied to | An outgoing reply was sent to the incoming LS. |
| conditionally approved | Approved with conditions. |

> The validator (`ENUMS["status"]` in `04_validation.py`) uses the 18 values above. Neither the RAN4 inputs nor the output contains `endorsed (BL)`. It entered this table when its rows were first taken from the RAN3 table. The generator (`fold_status_notation` in `03_tdoc_instances.py`) collapses whitespace to a single space and lowercases only the part before a parenthetical suffix such as ` (BL)`. It preserves the parenthetical suffix as written and corrects only the spellings listed in `_STATUS_TYPOS`. In the RAN4 inputs, this normalizes 28 `Endorsed` rows and one misspelled `Endorseed` row to `endorsed`. The seven `replied to` rows (all `LS in` with `Reply in`) and one `conditionally approved` row (`LS out`) are distinct values in the input, so they were added to the table. Three `Return to` rows (normalized to `return to`) and one `??????` row are recorded in the RAN4#79 input. Their meaning could not be determined from the input, so they are omitted from the table and the enum check reports them as WARN.

> **Rows with blank status (Void rows)**. The generator omits status when the original TDoc Status cell is blank. It does not infer status from other cells. The RAN4 input contains 13 such rows, all in RAN4#82bis, with Type `other` and the title `Void` in one of two letter-case variants. `Revised to`, `Reply in`, and Secretary Remarks are also blank. The title indicates that the rows reserve numbers that went unused. The required-property check (§9.1) reports `missing status`. The generator preserves the omission recorded in the input.

**Shared Status values (used in RAN3, RAN4, and others)**. `endorsed (BL)` and `not pursued`.

### 8.3 for (document purpose)

| Value | Meaning |
| --- | --- |
| Agreement | Requests agreement |
| Discussion | Discussion requested. |
| Approval | Requests approval |
| **Endorsement** | **Endorsement requested.** |
| **Decision** | **Decision requested.** |
| Information | Shares information |

**RAN4 specifics**. Endorsement and Decision account for a meaningful share.

### 8.4 direction (LS direction)

| Value | Meaning |
| --- | --- |
| out | Outgoing. |
| in | Incoming. |

### 8.5 crCategory (CR category)

| Value | Meaning |
| --- | --- |
| F | Correction |
| B | Addition of a feature. |
| A | Mirror CR |
| D | Editorial change |
| C | Functional modification |
| 1 | Legacy code. |
| 2 | Legacy code. |
| 3 | Legacy code. |

**Allowed and observed values**. The numeric codes `1`, `2`, and `3` remain here as early design candidates. At the time of the survey, none appeared in the original TDoc lists or the JSON-LD. `04_validation.py` now accepts F, B, A, D, C, and E. Compare category values in new inputs with that set.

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
| Rel-8 |

**RAN4 release range**. Rel-8 through Rel-20. Very few records are from Rel-8 or earlier.

---

## 9. Required property summary for the original Phase 1 input

### 9.1 Required data properties

| Class | Required properties |
| --- | --- |
| Tdoc | tdocNumber, title, type, status |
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
| Tdoc | presentedAt |
| CR | — (modifies is 0..*. Null pCR Spec values set the minimum at 0, and listing several specifications is supported.) |

**RAN4 specifics**. hasContact and belongsTo can be blank. They use cardinalities of 0..* and 0..1 respectively.

---

## 10. Functional property summary

| Property | Domain | Range | Meaning |
| --- | --- | --- | --- |
| targetRelease | Tdoc | Release | One target release |
| isRevisionOf | Tdoc | Tdoc | One preceding version |
| originatedFrom | LS | WorkingGroup | One originating WG |

`presentedAt` is non-functional, with cardinality 0..*. Phase 1 assigns each TDoc to one meeting. A Phase 2 meeting report may take up the same numbered summary again, so the graph can link that TDoc to another meeting.

**RAN4 constraint interpretation**. hasContact allows several values (0..*). belongsTo allows no value or at most one value (0..1). The Functional constraint sets an upper bound and does not make the value required.

---

## Step 7: Instance generation specification

> Ontology 101 principle
>
>
> *"The last step is creating individual instances of classes in the hierarchy."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Purpose of Step 7

- Define **instance generation rules** from the classes, properties, and constraints specified in Steps 4–6.
- Cover **ID generation**, **input mappings**, **transformation rules**, and **example instances**.
- Give developers enough information to implement the parser from this document.

---

## 2. Data Source

| Item | Details |
| --- | --- |
| Files | TDoc_List Excel files ([P1-V04] meetings, excluding some nonstandard files) |
| Path | TDoc list Excel input directory (one `.xlsx` per meeting) |
| Columns | Vary by period (see [P1-V18]). |
| TDoc total | [P1-V01] (deduplicated) |

---

## 3. Instance sources

| Class | Instance count | Notes |
| --- | --- | --- |
| Tdoc (direct instances) | [P1-V01] − [P1-V02] − [P1-V03] | [P1-V01] counts Tdoc, CR, and LS together. |
| CR | [P1-V02] | CR + draftCR + pCR |
| LS | [P1-V03] | LS in + LS out |
| Meeting | [P1-V04] | Counted by file name. |
| Company | [P1-V05] | After normalization. |
| Contact | [P1-V06] | contactId dedup |
| WorkItem | [P1-V07] | Related WIs dedup |
| AgendaItem | [P1-V08] | meeting + agendaNumber dedup |
| Release | [P1-V09] | Rel-N dedup |
| Spec | [P1-V10] | specNumber dedup |
| WorkingGroup | [P1-V11] | wgName dedup |

---

## 4. Generation order

| Order | Classes | Reason |
| --- | --- | --- |
| 1 | Meeting, Release, Company, Contact, WorkItem, AgendaItem, Spec, WorkingGroup | Reference targets with no dependencies here |
| 2 | Tdoc, CR, LS | Depend on the reference classes. |

---

## 5. ID generation rules

### 5.1 ID principles

| Principle | Meaning |
| --- | --- |
| **Uniqueness** | No duplicates are allowed within a class. |
| **Immutability** | An ID cannot change after it is generated. |
| **Meaningful IDs** | The ID makes the entity it represents identifiable. |
| **Traceability** | The ID can be traced back to the input data. |

### 5.2 ID patterns by class

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Tdoc | tdocNumber | `R4-` plus six or seven digits | R4-2520000 |
| CR | tdocNumber | `R4-` plus six or seven digits | R4-2522758 |
| LS | tdocNumber | `R4-` plus six or seven digits | R4-2521699 |
| Meeting | meetingNumber | `RAN4#NNN[bis]` | RAN4#130 |
| Company | companyName | Normalized name | Samsung |
| Contact | contactId | (3GPP ID) | 12345 |
| WorkItem | workItemCode | Code | NR_RF_FR2_req_Ph3 |
| AgendaItem | meetingNumber + agendaNumber | Composite key | 98bis-8.3.3.1.1 |
| Release | releaseName | `Rel-NN` | Rel-19 |
| Spec | specNumber | `NN.NNN` | 38.101-1 |
| WorkingGroup | wgName | Name | RAN4 |

**RAN4 ID format**. A TDoc ID starts with `R4-` followed by six or seven digits. Early lists from meetings #78 through #80bis use six-digit numbers such as `R4-160001`. The regular expression is `R4-\d{6,7}`.

---

## 6. Instance generation by class

### 6.1 Meeting

| Property | Source | Transformation |
| --- | --- | --- |
| meetingNumber | File name | Pattern `RAN4#(\d+)((?:[-_]?(?:bis|Bis)(?:[-_]e)?)|(?:_e[-]?[Bb]is)|(?:[-_]e))?` (captures all six variants and plain `-e` or `_e` suffixes). |
| canonicalMeetingNumber | meetingNumber | Remove `-e` or `_e`, lowercase Bis to bis, and normalize `-bis`, `_eBis`, or `-bis-e` to `bis`. |
| meetingNumberInt | canonicalMeetingNumber | Extract the numeric portion (`\d+`). |
| workingGroup | Constant | "RAN4" |

**Four file-name patterns**:

| Pattern | Frequency | Extraction |
| --- | --- | --- |
| `TDoc_List_Meeting_RAN4#N.xlsx` | Common | `RAN4#(\d+)` |
| `RAN4#N_TDoc_List_...xlsx` | Uncommon | `RAN4#(\d+)` |
| `R4-NNNNNNN_attachment_...xlsx` | Uncommon | The file name lacks a meeting number. Extract it from the directory name or the file contents. |
| `3GPPRAN4#N_...xlsx` | One case | `RAN4#(\d+)` |

**Normalization of six bis variants**:

| Original | Normalized | Rule |
| --- | --- | --- |
| `78Bis` | `78bis` | Lowercase Bis to bis. |
| `108bis` | `108bis` | Unchanged. |
| `104bis-e` | `104bis` | Remove `-e`. |
| `98bis_e` | `98bis` | Remove `_e`. |
| `101-bis-e` | `101bis` | Remove `-` and `-e`. |
| `94_eBis` | `94bis` | Remove `_e` and lowercase Bis to bis. |

### 6.2 Release

| Property | Source | Transformation |
| --- | --- | --- |
| releaseName | Release column | Filter for the "Rel-" prefix. Values range from Rel-8 to Rel-20. |

### 6.3 Company

| Property | Source | Transformation |
| --- | --- | --- |
| companyName | Source | Split on commas, trim each value, and apply the normalization dictionary. |
| aliases | Normalization dictionary | Normalize aliases according to the rules in §9. |

### 6.4 Contact

| Property | Source | Transformation |
| --- | --- | --- |
| contactName | Contact | Use as recorded. |
| contactId | Contact ID | Use as recorded. |

### 6.5 WorkItem

| Property | Source | Transformation |
| --- | --- | --- |
| workItemCode | Related WIs | Split on commas and trim each value. |

### 6.6 AgendaItem

| Property | Source | Transformation |
| --- | --- | --- |
| agendaNumber | Agenda item | Use as recorded. |
| agendaDescription | Agenda item description | Use as recorded. |

**Composite key:** `{meetingNumber}-{agendaNumber}`. The same agendaNumber may refer to different subjects at different meetings.

> **E-2 policy for references with the belongsTo composite key**:
> - **Instance IRI**. `tdoc:agenda/{meeting}-{agendaNumber}` (for example, `tdoc:agenda/98bis-8.3.3.1.1`). For `{meeting}`, strip `RAN4#` and the electronic meeting suffix `-e` from the meeting ID. Replace any characters other than letters, digits, and periods in `agendaNumber` with `_` (`_agenda_meeting_part` in `02_reference_classes.py`).
> - **Tdoc.belongsTo reference value**. Use the complete IRI above. Do not reference `agendaNumber` alone, since two meetings can use the same number for different items.

### 6.7 Spec

| Property | Source | Transformation |
| --- | --- | --- |
| specNumber | Spec column | Use as recorded (for example, 38.101-1, 38.104, or 38.133). |
| specVersion | Version column | Use as recorded. |
| specTitle | External or generated at runtime | Title mapping for the 38.1xx series. |

### 6.8 WorkingGroup

| Property | Source | Transformation |
| --- | --- | --- |
| wgName | To and Cc columns | Split on commas and map to standard WG names. |

### 6.9 General Tdoc

**Generation condition**. Type is neither CR nor LS (for example, discussion, other, report, draft TS/TR, or Work Plan).

| Property | Source | Transformation |
| --- | --- | --- |
| tdocNumber | TDoc | **Validate against `R4-\d{6,7}`.** |
| title | Title | Use as recorded. |
| abstract | Abstract | Use as recorded. Blank is allowed. |
| type | Type | Map to the enum. |
| status | TDoc Status | Map to the enum. |
| for | For | Map to the enum. Blank is allowed. |
| reservationDate | Reservation date | Convert to DateTime. |
| uploadedDate | Uploaded | Convert to DateTime. Blank is allowed. |
| secretaryRemarks | Secretary Remarks | Use as recorded. Blank is allowed. |

> **E-1 policy for removing duplicate properties**. Drop the candidate property `note` from Step 3 during Step 5 normalization. The parser records the same input column (Secretary Remarks) in `secretaryRemarks` only. It does not generate a `note` property. This matches the final list of data properties in §8, which intentionally omits `note`.

**Object Property**:

| Relationship | Source | Target | Transformation |
| --- | --- | --- | --- |
| submittedBy | Source | Company | Split on commas and MERGE each Company. |
| hasContact | Contact | Contact | Match by Contact ID. |
| relatedTo | Related WIs | WorkItem | Split on commas and MERGE each WorkItem. |
| belongsTo | Agenda item | AgendaItem | Match by agendaNumber. |
| targetRelease | Release | Release | Match by releaseName. |
| presentedAt | File name | Meeting | Match by meetingNumber. |
| isRevisionOf | Is revision of | Tdoc | Reference by tdocNumber. |
| revisedTo | Revised to | Tdoc | Reference by tdocNumber. |
| replyTo | Reply to | Tdoc | Reference by tdocNumber. |
| replyIn | Reply in | Tdoc | Reference by tdocNumber. |

### 6.10 CR (subclass of Tdoc)

**Generation condition**. Type is 'CR', 'draftCR', or 'pCR'.

**Additional properties** beyond those inherited from Tdoc:

| Property | Source | Transformation |
| --- | --- | --- |
| crNumber | CR | Use as recorded. Null for draftCR and pCR. |
| crCategory | CR category | Keep F/A/B/C/D or legacy 1/2/3 as recorded. |
| crRevision | CR revision | Use as recorded. Blank is allowed. |
| clausesAffected | Clauses Affected (36 columns) | Use as recorded. Null for 31-column files. |
| tsgCRPack | TSG CR Pack | Use as recorded. |
| affectsUICC | UICC (36 columns) | Convert to Boolean. |
| affectsME | ME (36 columns) | Convert to Boolean. |
| affectsRAN | RAN (36 columns) | Convert to Boolean. |
| affectsCN | CN (36 columns) | Convert to Boolean. |

**Additional object property**:

| Relationship | Source | Target | Transformation |
| --- | --- | --- | --- |
| modifies | Spec | Spec | Match by specNumber. |

### 6.11 LS (subclass of Tdoc)

**Generation condition**. Type is 'LS out' or 'LS in'.

**Additional properties** beyond those inherited from Tdoc:

| Property | Source | Transformation |
| --- | --- | --- |
| direction | Extracted from Type | Map 'LS out' to 'out' and 'LS in' to 'in'. |

**Additional object properties**:

| Relationship | Source | Target | Transformation |
| --- | --- | --- | --- |
| sentTo | To | WorkingGroup | Split on commas and MERGE each working group. |
| ccTo | Cc | WorkingGroup | Split on commas and MERGE each working group. |
| originalLS | Original LS | Tdoc | Reference by tdocNumber. |
| originatedFrom | WG prefix extracted from Original LS | WorkingGroup | Map the TDoc number prefix (`Xn-`) to the 3GPP working group name. |

---

## 7. Data transformation rules

### 7.1 Fields with multiple values

| Column | Delimiter | Handling |
| --- | --- | --- |
| Source | `,` | Separate Company reference for each value. |
| Related WIs | `,` | Separate WorkItem reference for each value. |
| To | `,` | Separate WorkingGroup reference for each value. |
| Cc | `,` | Separate WorkingGroup reference for each value. |

### 7.2 Type conversion

| Column | Input type | Output type | Rule |
| --- | --- | --- | --- |
| Reservation date | String | DateTime | Parse as ISO 8601. |
| Uploaded | String | DateTime | Parse as ISO 8601. |
| UICC/ME/RAN/CN | String | Boolean | "Yes"/"True" → true, else false |
| CR revision | String/Number | String | Convert all values to strings. |

### 7.3 Class selection

| Type value | Class | Selection rule |
| --- | --- | --- |
| CR, draftCR, pCR | CR | `type in ('CR', 'draftCR', 'pCR')` |
| LS out, LS in | LS | `type in ('LS out', 'LS in')` |
| Other | Tdoc | All Type values not covered above. |

---

## 8. Referential integrity

### 8.1 References within the same dataset

| Relationship | Handling |
| --- | --- |
| isRevisionOf/revisedTo | Validate against `R4-\d{6,7}`. If the target is absent from the dataset, omit the relationship. |
| replyTo/replyIn | Apply the same rule. |

### 8.2 External references to documents from other WGs

| Relationship | Handling |
| --- | --- |
| originalLS | Extract only the WorkingGroup prefix from the other WG's document number. Do not create a Tdoc instance. |

---

## 9. Company normalization

### 9.1 Cases to normalize

| Issue | Example | Frequency |
| --- | --- | --- |
| Letter case | samsung / Samsung / SAMSUNG | Frequent |
| Abbreviation or full name | HW / Huawei | Frequent |
| Compound value | "Huawei, HiSilicon" | Common |
| Role mixed with the name | "Moderator (Samsung)" | Observed |
| Secretariat | MCC | Handled by convention |

### 9.2 Normalization pipeline

```
Source column
    │
    ▼
[1. Split on commas]
    │
    ▼
[2. Trim whitespace and normalize letter case]
    │
    ▼
[3. Remove role labels] → "Moderator (Samsung)" → "Samsung"
    │
    ▼
[4. Apply the alias dictionary] → Combine abbreviations and variants (RAN1 dictionary plus rule-based RAN4 variants)
    │
    ▼
[5. Filter by frequency] → Keep companies that meet the threshold
    │
    ▼
[Company instance]
```

This sequence converts values in the Source column to Company instances.

### 9.3 Normalization dictionary format

```json
{
  "Samsung": ["Samsung", "Samsung Electronics", "SEC"],
  "Huawei": ["Huawei", "HW", "Huawei Technologies", "HiSilicon"],
  "ZTE": ["ZTE", "ZTE Corporation"],
  "vivo": ["vivo", "Vivo", "VIVO"],
  "LG": ["LG Electronics", "LGE"],
  "NTT DOCOMO": ["NTT DOCOMO", "NTT DOCOMO, INC."]
}
```

**RAN4 Source column characteristics**:
- Source is blank in a small number of records.
- Compound Source values are common because several companies submit jointly.
- Some Contact values are blank.

---

## 10. Illustrative instances

### 10.1 Meeting example

```json
{
  "@type": "Meeting",
  "meetingNumber": "RAN4#130",
  "canonicalMeetingNumber": "RAN4#130",
  "meetingNumberInt": 130,
  "workingGroup": "RAN4"
}
```

### 10.2 Tdoc example (discussion)

```json
{
  "@type": "Tdoc",
  "tdocNumber": "R4-2520001",
  "title": "Discussion on XYZ feature",
  "type": "discussion",
  "status": "noted",
  "for": "Discussion",
  "presentedAt": "RAN4#130",
  "submittedBy": ["Samsung"],
  "relatedTo": ["NR_RF_FR2_req_Ph3"],
  "belongsTo": "RAN4#130-8.1"
}
```

### 10.3 CR example

```json
{
  "@type": "CR",
  "tdocNumber": "R4-2522758",
  "title": "Correction to NR UE transmitter requirements",
  "type": "CR",
  "status": "agreed",
  "crNumber": "0693",
  "crCategory": "F",
  "modifies": "38.101-1",
  "tsgCRPack": "RP-250401",
  "presentedAt": "RAN4#125bis"
}
```

### 10.4 LS example

```json
{
  "@type": "LS",
  "tdocNumber": "R4-2521699",
  "title": "LS on NR RF conformance testing",
  "type": "LS out",
  "direction": "out",
  "sentTo": ["<WG A>", "<WG B>"],
  "ccTo": ["<WG C>"],
  "presentedAt": "RAN4#120"
}
```

---

## 11. Validation rules

### 11.1 Integrity checks

| Rule | Description |
| --- | --- |
| tdocNumber uniqueness | Each tdocNumber may appear only once. |
| ID pattern | R4-\d{6,7} (six or seven digits). |
| Referential integrity | The target of isRevisionOf or revisedTo must exist. |
| Type consistency | A CR must have type ∈ {CR, draftCR, pCR}. |

### 11.2 Count checks

| Item | Expected | Verification method |
| --- | --- | --- |
| Total TDocs | [P1-V01] | Count after deduplication. |
| Number of CRs | [P1-V02] | Filter by type and count. |
| Number of LSs | [P1-V03] | Filter by type and count. |
| Number of meetings | [P1-V04] | Deduplicate file names and count. |
| Total Neo4j nodes | [P1-V12] | Run `MATCH (n) RETURN count(n)` after loading Phases 1–5. |
| Total Neo4j relationships | [P1-V13] | Run `MATCH ()-[r]->() RETURN count(r)` after loading Phases 1–5. |
| Passing CQs | [P1-V14] | Run `01_validate_cq_cypher.py`. |
| Meetings linked to TDocs | [P1-V15] | Divide the number of distinct meetings linked to Tdocs by `PRESENTED_AT` by the number of target meetings. |

---

## 12. Summary

### 12.1 Instance generation

| Class | ID property | Data source | Main transformation |
| --- | --- | --- | --- |
| Meeting | meetingNumber | File name | Normalize the six bis variants. |
| Company | companyName | Source | Split on commas and normalize with the alias dictionary. |
| Tdoc | tdocNumber | TDoc | Apply the **R4-\d{6,7}** pattern. |
| CR | tdocNumber | TDoc and CR columns | Add CR properties. |
| LS | tdocNumber | TDoc + To/Cc/Original LS | Extract direction and map working groups. |

### 12.2 Key RAN4 characteristics

| Item | RAN4 | Effect |
| --- | --- | --- |
| TDoc ID | **Six or seven digits** (`R4-\d{6,7}`) | Apply the regular expression. |
| bis normalization | **Six variants** (Bis, bis, bis-e, bis_e, -bis-e, _eBis) | Apply the normalization rules. |
| Compound Source values | **Common** | Company normalization has more work to do. |
| hasContact | **Optional (0..*)** | Some values are blank. |
| belongsTo | **Optional (0..1)** | A small number of values are blank. |
| crCategory | **F/B/A/D/C/E** | Values accepted by the current validator. Numeric codes 1/2/3 were early design candidates. |

---

## Phase 1 ontology design completed

| Step | Description | Status |
| --- | --- | --- |
| Step 1 | Domain & Scope | ✅ |
| Step 2 | Ontology reuse | ✅ |
| Step 3 | Key terms | ✅ |
| Step 4 | Classes and hierarchy | ✅ |
| Step 5 | Property definitions | ✅ |
| Step 6 | Constraints | ✅ |
| Step 7 | Instance generation | ✅ |

---

## 13. Appendix ID naming convention

The project keeps design specifications across Phases 0–11. Use the following rules to avoid conflicting figures and duplicate maintenance when one phase cites another.

### 13.1 ID format

`P{n}-V{number}`

| Part | Meaning | Example |
| --- | --- | --- |
| P{n} | Phase number | P1, P2, ... P11 |
| V | Variable | V |
| Number | Sequence from 01 without gaps | 01, 02, ... |

### 13.2 When to assign a V-ID

Assign a V-ID only when a measurement meets all three criteria.

| Condition | Description |
| --- | --- |
| Variable | The value changes as data is added. |
| Essential | It is necessary to compare the design with the implementation. |
| Non-obvious | Its value cannot be counted directly from a list or table in the document. |

Write fixed design values such as the numbers of classes and object properties directly in the text.

### 13.3 Cross-phase reference rules

- Each phase appendix assigns V-IDs only to measurements that phase owns.
- Keep each measurement in its owning phase appendix.
- When a phase needs another phase's measurement, cite its original V-ID directly.
For example, Phase 6 can refer to the Phase 1 TDoc total as [P1-V01].

### 13.4 RAN4 Phase 1 figures tracked by V-ID

Appendix A lists the V-IDs maintained by Phase 1. When another phase needs a RAN4 TDoc figure, cite its ID, for example [P1-V01].

---

## Appendix A: Baseline measurements

> The Neo4j counts came from RAN4 Neo4j (7690), and the file counts came from `ontology/input/tsg/RAN/formal/meetings/RAN4/TDoc_List/`. Neo4j contains nodes added after Phase 1, so its counts can differ from the Phase 1 JSON-LD output. The notes give both values where applicable.

| ID | Item | Value | Notes |
| --- | --- | --- | --- |
| P1-V01 | Total TDocs (deduplicated) | 174,742 | Neo4j Tdoc nodes, all with tdocNumber. Phase 1 JSON-LD contains 174,739 = 92,031 Tdoc + 77,401 CR + 5,307 LS. The difference is three nodes absent from JSON-LD ([P1-V17]). |
| P1-V02 | CR count | 77,902 | Neo4j nodes with both Tdoc and CR labels. Phase 1 JSON-LD contains 77,401 = 36,625 CR + 25,191 draftCR + 15,585 pCR. The 501-node difference comes from TDocs labeled CR in Phase 4 (JSON-LD type `other`). This count excludes the CR nodes created only by Phase 4 ([P1-V16]). |
| P1-V03 | LS count | 5,307 | 3,760 LS out + 1,547 LS in. Neo4j and Phase 1 JSON-LD agree. |
| P1-V04 | Meeting count | 61 | RAN4#78 through #119. Of 65 files, one lacks a meeting number and was skipped; three meetings each have two lists. Neo4j and JSON-LD agree. |
| P1-V05 | Company count | 302 | Neo4j count. Phase 1 JSON-LD contains 301 after normalization and filtering to companies with at least ten contributions. The one node absent from JSON-LD is `UE RF` (`tdoc:company/UE_RF`). |
| P1-V06 | Contact count | 887 | Neo4j and JSON-LD agree. |
| P1-V07 | WorkItem count | 1,284 | Neo4j and JSON-LD agree. |
| P1-V08 | AgendaItem count | 20,693 | Neo4j count. Phase 1 JSON-LD contains 20,680. |
| P1-V09 | Release count | 14 | Neo4j and JSON-LD agree. |
| P1-V10 | Spec count | 501 | Neo4j count. Phase 1 JSON-LD contains 334. |
| P1-V11 | WorkingGroup count | 262 | Neo4j and JSON-LD agree. |
| P1-V12 | Total Neo4j nodes | 507,705 | Measured count including nodes added to the same database after Phase 1. |
| P1-V13 | Total Neo4j relationships | 3,129,918 | Measured count. |
| P1-V14 | Passing CQs | 25/25 | `logs/tsg/RAN/formal/RAN4/phase-1/cq_cypher_results.json`. The dataset's CQs differ from those in Step 1 §3 (`step3_query-interface.md`). |
| P1-V15 | Meetings linked to TDocs | 61/61 | Number of meetings linked to a Tdoc through `PRESENTED_AT` divided by the total number of meetings. |
| P1-V16 | CR nodes created only by Phase 4 | 4 | CR-only nodes without the Tdoc label, with `_createdBy='phase-4-backfill'` (R4-1801044, R4-1801083, R4-1808635, and R4-1809527). These are the same nodes as Phase 4 [P4-V09]. |
| P1-V17 | Tdoc nodes absent from JSON-LD | 3 | These Tdoc nodes have `_createdBy='phase-6-backfill'` and do not exist in Phase 1 JSON-LD. Phase 6 created them for TDocs present in the vector database but missing from the knowledge graph. That script is no longer in the repository (Pattern A in `docs/tsg/build/process/orphan_detection_guide.md`). `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` removed four entries with incorrect numbers (see the Key figures section of the README). |
| P1-V18 | TDoc list column counts | 31–36 columns (65 files: 28 with 31 columns, five with 32, five with 34, and 27 with 36) | These TDoc lists have at least 31 columns, so a filter that skips files with fewer than 10 columns preserves them. |
