# Phase 1: Model TDoc relationships for standards engineers (Tdoc_list)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md)

Counting convention: Use the appendix for the reported counts and release population. File counts, field distributions, and earlier scope descriptions in the main text are historical design observations. The direct Tdoc count is the number of records in the Tdoc family minus CR and LS. Meeting coverage is the number of distinct Meetings linked to TDocs divided by the number of in-scope Meetings. An upper cardinality of one (0..1) permits a missing value.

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

**3GPP RAN3 meeting document (TDoc) metadata and relationships**

RAN3 (Radio Access Network Working Group 3) covers NR architecture and interfaces.
RAN1 covers the physical layer and RAN2 covers Layer 2 and Layer 3 protocols. RAN3 designs the overall architecture and interfaces between network nodes.

Key interfaces and specifications (using the same `38.4xx~38.4xx` notation as Phase-3 §2.1):
- **38.401**: NG-RAN Architecture description
- **38.410~38.415**: NG interface (gNB ↔ 5GC) — general, layer 1~signalling transport
- **38.420~38.425**: Xn interface (gNB ↔ gNB)
- **38.455**: NRPPa (NR Positioning Protocol A)
- **38.460~38.463**: E1 interface (gNB-CU-CP ↔ gNB-CU-UP)
- **38.470~38.475**: F1 interface (gNB-CU ↔ gNB-DU)

See §1.1 for the 38.4xx Technical Specifications in scope for RAN3.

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
| **Phase-1** | **Tdoc_list (Excel)** | [P1-V04] meetings, [P1-V01] distinct TDocs |

Data location: TDoc List Excel files (one or more `.xlsx` files per meeting).

> **Tdoc and TDoc terminology:** The project uses the spellings in distinct contexts.
> - `Tdoc` is the OWL class name and internal pipeline spelling (e.g., `Tdoc.tdocNumber` and `Tdoc_list`).
> - **TDoc** is the official 3GPP spelling, also used in user interfaces, README files, and external filenames (e.g., “TDoc List Excel” and “TDoc prefix R3-NNNNNN”).
>
> Both refer to the same concept. This distinction applies across phases.

### 1.5 Prerequisites

- Complete Phase-0 collection and DOC-to-DOCX conversion.
- Have the TDoc List Excel files in place (see [P1-V04]).
- Have the Final Reports in place for Phase-2.

### 1.6 RAN3 corpus characteristics

| Item | RAN3 |
| --- | --- |
| TDoc prefix | **R3-NNNNNN (six digits)** |
| Meeting directory | **TSGR3_{N}** |
| Meeting range | **#91–#132 ([P1-V04] TDoc Lists; see Phase-2 for Final Reports)** |
| bis suffix | **Three variants: bis/Bis, bis-e, and -bis** |
| TDoc List columns | **Vary over time (see [P1-V18] for distribution)** |
| Total TDocs | **[P1-V01]**, deduplicated |
| Key TS series | **38.4xx (architecture and interfaces)** |

**RAN3 characteristics:**
- **Six-digit TDoc number:** Use the dedicated `R3-\d{6}` pattern.
- **Discussion-oriented WG:** Discussion TDocs account for a large share.
- **Multiple status values:** Values include noted, available, revised, agreed, and endorsed.
- **For: Endorsement, Decision:** These enum values are meaningful in RAN3.
- **Three observed bis variants:** Normalize bis/Bis, bis-e, and -bis. The snapshot contained no bis_e files.
- **Column counts:** Of 63 TDoc List files, 36 have 31 columns, one (#94) has 32, and 26 have 36. The parser skips files with fewer than ten columns as something other than a TDoc List. None matched that condition in this sample.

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
| **Six-digit TDoc numbers** | A seven-digit assumption would fail | Use the dedicated `R3-\d{6}` pattern |
| **Three bis suffix variants** | Risk of failed meeting number extraction | The original design normalized bis/Bis, bis-e, and -bis to the standard bis spelling |
| **Files other than TDoc lists** | Files with fewer than 10 columns are not TDoc lists. None were observed | Skip and record in `skipped_non_tdoc_files.txt` |
| **Column count varies over time** | 31, 32, and 36 columns appear in different periods | Normalize column names and read Clauses Affected from 36-column files |
| **Multiple values in Source** | Company names require normalization | Split comma-separated names and normalize via the alias dictionary |
| **Numeric crCategory codes** | An uncorrected read shows 26 rows with `1`, `2`, or `3`, all in the `#95Bis` file with a one-column shift. Correcting the shift leaves zero such rows (§8.5). | The design enum in §8.5 includes 1/2/3 |
| **Mixed electronic-meeting suffixes** | `-e`, `_e`, `bis-e`, and `bis_e` | Normalize suffixes when extracting meeting numbers |
| **Eight nonstandard filenames** | Risk of failed meeting number extraction | Handle filename patterns separately (TDoc_List_Meeting_RAN3#N / RAN3#N_TDoc / R3-NNNNNN / 3GPPRAN3#N) |
| **Blank Contact values** | Cannot link to Contact | Allow 0..* hasContact links |

---

## 3. Competency Questions

The standard CQs apply to the baseline 31-column structure of the TDoc List.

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

*CQ2-5: Phase-1 obtains CR category from the TDoc List and Clauses Affected from the newer 36-column lists. Phase-4 CR parsing supplies Clauses Affected for the remaining documents.*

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

The standard CQ results apply to the baseline 31-column TDoc List structure.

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
| 2-5 | What are the category and affected scope of a given CR? | CR category, Clauses Affected | △ | △ | Category from TDoc List. Clauses Affected from 36-column lists and Phase-4. |
| 2-6 | Which TDocs were postponed from this meeting to the next? | TDoc Status (postponed) | ✅ | ✅ | |
| 2-7 | Which liaison statements came into this meeting, and what agenda items do they relate to? | Type (LS in), Agenda item | ✅ | ✅ | |
| **CQ3. Company and competitor analysis** | | | | | |
| 3-1–3-6 | (Standard CQ set) | Source, Related WIs, Agenda, Status | ✅ | ✅ | Normalize multivalued Source fields |
| **CQ4. History and summary** | | | | | |
| 4-1–4-3 | (Standard CQ set) | Multiple meetings, Source, Status, Agenda | ✅ | ✅ | |

---

## 6. Validation results

### 6.1 Issues and resolutions

| Issue | Applicable CQ | Resolution | Status |
| --- | --- | --- | --- |
| **Missing Meeting column** | 1-1, 1-2, 1-3, 1-5 | Add a Meeting class in Step 4 and extract meeting information from filenames. | Resolved |
| **Requires multiple meetings** | 4-1 | The ontology supports this query. Load the relevant historical meetings to answer it. | Schema support |
| **Partial coverage of Clauses Affected** | 2-5 | Available in 36-column files and supplemented by Phase-4 | △ Completed with Phase-4 |
| **Six-digit TDoc numbers** | All | Use the `R3-\d{6}` regex, defined in Step 7 | ✅ Resolved |
| **Files other than TDoc lists** | All | Skip and log files with fewer than 10 columns | ✅ Resolved |

### 6.2 Conclusion

The standard 31-column TDoc List provides identified data sources for all CQs.
The parser in Step 7 handles RAN3's six-digit TDoc identifiers, three bis variants, nonstandard filenames, and multivalued Source fields.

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

This section records the ontology reuse choices made for 3GPP TDocs at design time.

| Candidate | Result |
| --- | --- |
| Ontology specific to 3GPP TDocs | None selected for reuse |
| Telecommunications specification ontology | None selected for reuse |

The project consequently defined its own TDoc ontology.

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
| **Mapping strategy** | Map from the standard TDoc List columns |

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
| Files | Tdoc_list Excel files ([P1-V04] meetings, with fewer if nonstandard files are excluded) |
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
| Meeting | Extracted from the filename | ✅ | RAN3#{N} pattern |
| Company | Source column | ✅ | Parse and normalize multiple values (see §9.3) |
| Contact | Contact column | ✅ | Some values are missing (see §9.3) |
| WorkItem | Related WIs column | Yes | Requires parsing |
| AgendaItem | Agenda item column | ✅ | Some values are missing (see §9.3) |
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
| note | Secretary Remarks | Tdoc | ✅ |
| contactId | Contact ID | Contact | ✅ |
| contactName | Contact | Contact | ✅ |
| agendaNumber | Agenda item | AgendaItem | ✅ |
| agendaDescription | Agenda item description | AgendaItem | ✅ |
| specNumber | Spec | Spec | ✅ |
| specVersion | Version | Spec | ✅ |
| crNumber | CR | CR | ✅ |
| crRevision | CR revision | CR | ✅ (see Appendix A for the frequency in §4) |
| crCategory | CR category | CR | ✅ (F/A/B/C/D and legacy 1/2/3) |
| clausesAffected | (36-column files and Phase-4) | CR | △ Partial coverage |
| tsgCRPack | TSG CR Pack | CR | ✅ |
| direction | Derived from Type | LS | Yes |
| specTitle | External data or dynamic generation | Spec | Yes |

### 3.4 CR impact properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| affectsUICC | UICC | CR | ✅ (36-column files) |
| affectsME | ME | CR | ✅ (36-column files) |
| affectsRAN | RAN | CR | ✅ (36-column files) |
| affectsCN | CN | CR | ✅ (36-column files) |

### 3.5 Meeting properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| meetingNumber | Filename (RAN3#{N}) | Meeting | ✅ |
| canonicalMeetingNumber | Normalized from meetingNumber | Meeting | Yes |
| meetingNumberInt | Derived from canonicalMeetingNumber | Meeting | Yes |
| workingGroup | Fixed value "RAN3" | Meeting | ✅ |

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

**CR revision:** The design recorded 7,665 instances (13.5% of CRs) in RAN3. The share justified retaining `crRevision` as a property in §3.3.

> The figures (7,665 and 13.5%) are retained as design-time observations.
Consult the current parser logs and Neo4j for observations on a new build.
>

---

## 5. Columns that need parsing

| Column | Reason | Example |
| --- | --- | --- |
| Source | Multiple values (see §9.3) | "Example Systems, Demo Networks" → two Companies |
| Related WIs | Multiple values | "NR_IAB-Core, NR_newRAT-Core" → two WorkItems |
| To | Multiple values | Split the comma-separated recipient WGs |
| Cc | Multiple values | "RAN, SA2, SA5" → three WorkingGroups |
| Release | Input filter | Filter out values without a "Rel-" prefix |

### 5.1 RAN3 Type distribution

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

### 5.2 RAN3 Status distribution

| Status | Handling |
| --- | --- |
| noted | Data Property |
| available | Data Property |
| revised | Data Property |
| agreed | Data Property |
| endorsed | Data Property |
| reserved | Data Property |
| withdrawn | Data Property |
| endorsed (BL) | Data property (a separate enum value to distinguish baseline endorsement from `endorsed`) |
| not pursued | Data Property |
| approved | Data Property |
| not treated | Data Property |
| merged | Data Property |
| postponed | Data Property |
| rejected | Data Property |
| not concluded | Data Property |
| conditionally agreed | Data Property |
| treated | Data Property |
| replied to | Data Property |
| partially approved | Data Property |
| technically endorsed | Data Property |
| endorsed (IL) | Data property (kept distinct from `endorsed`) |
| email approval | Data Property |

> **Normalization:** Retain `endorsed (BL)` separately from `endorsed`. The parser preserves the parenthetical suffix as written, standardizing case and spacing in the rest of the label (§8.2). The distinction preserves baseline endorsement as a separate outcome.

### 5.3 RAN3 For distribution

| For | Handling |
| --- | --- |
| Agreement | Data Property |
| Discussion | Data Property |
| Approval | Data Property |
| **Endorsement** | Data property **(meaningful in RAN3)** |
| **Decision** | Data property **(meaningful in RAN3)** |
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

The design follows the TDoc List column structure described above.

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

**RAN3 snapshot:** crRevision appears in 33.7% of CRs (8,085 of 24,004). CRs account for 39.6% of TDocs (after RAN4 at 44.3% and RAN5 at 85.8%). crCategory counts were F 10,833, B 6,533, A 2,030, D 241, and C 135. Reading `TDoc_List_Meeting_RAN3#95Bis_05-05-2017.xlsm` without correcting a shifted column makes 26 rows look like `1`, `2`, or `3`. The actual categories in those rows are F and B.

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

| Class | Validation item ID |
| --- | --- |
| CR | [P1-V02] |
| LS | [P1-V03] |
| Total Tdoc (deduplicated) | [P1-V01] |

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
| submittedBy | Company | Source | Company or organization that submitted the TDoc. Multiple companies may submit it jointly. |
| hasContact | Contact | Contact | TDoc contact person. Some entries are blank. |
| relatedTo | WorkItem | Related WIs | Work item associated with the TDoc. This is a many-to-many relationship. |
| belongsTo | AgendaItem | Agenda item | Agenda Item under which the Tdoc was discussed (some values are missing) |
| targetRelease | Release | Release | 3GPP release the TDoc targets (Rel-12 through Rel-20). |
| presentedAt | Meeting | Filename | 3GPP meeting where the TDoc was presented or discussed |
| isRevisionOf | Tdoc | Is revision of | Earlier TDoc revised by this document |
| revisedTo | Tdoc | Revised to | Later TDoc that revises this TDoc. Inverse of isRevisionOf. |
| replyTo | Tdoc | Reply to | TDoc to which this document replies. |
| replyIn | Tdoc | Reply in | TDoc that responds to this document, the inverse of replyTo |

### 3.2 Data Property

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| tdocNumber | String | TDoc | Unique Tdoc identifier. **Format: R3-NNNNNN (six digits)** |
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
| modifies | Spec | Spec | Technical Specification the CR proposes to modify (e.g., 38.401) |

### 4.2 Additional data properties

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| crNumber | String | CR | Official CR number. draftCR and pCR entries lack this value. |
| crCategory | String (Enum) | CR category | CR category (F/A/B/C/D plus legacy 1/2/3). |
| crRevision | String | CR revision | Revision number of the CR (more common in RAN3 than RAN1; see Appendix A) |
| clausesAffected | String | TDoc List (36-column files) or Phase-4 | Affected clause numbers |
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
| meetingNumber | String | Filename | Meeting number as written (e.g., RAN3#120 or RAN3#107Bis-e) |
| canonicalMeetingNumber | String | Normalized from meetingNumber | Meeting number with the `-e` suffix removed and bis lowercased. |
| meetingNumberInt | Integer | Extracted from canonicalMeetingNumber | Numeric value used for sorting. |
| workingGroup | String | Fixed value "RAN3" | Working Group that runs the meeting |

**Historical meeting ID normalization (RAN3 bis variants):**

| Original | canonicalMeetingNumber | meetingNumberInt | Description |
| --- | --- | --- | --- |
| RAN3#107Bis-e | RAN3#107bis | 107 | Normalize Bis to bis and remove -e |
| RAN3#119bis | RAN3#119bis | 119 | Unchanged |
| RAN3#123-bis | RAN3#123bis | 123 | Remove hyphen |
| RAN3#125bis_e | RAN3#125bis | 125 | Remove _e |
| RAN3#130 | RAN3#130 | 130 | Unchanged |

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
| specNumber | String | Spec | Technical Specification number (e.g., 38.401 or 38.473) |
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
| 1 | tdocNumber | Tdoc | String | Unique Tdoc identifier (**R3-NNNNNN**) |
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
| submittedBy | Tdoc | Company | 0..* | ❌ | Multiple companies can make a joint submission (see §9.3) |
| hasContact | Tdoc | Contact | 0..* | ❌ | Missing values allowed (see §9.3) |
| relatedTo | Tdoc | WorkItem | 0..* | ❌ | Some TDocs have no Related WIs. |
| belongsTo | Tdoc | AgendaItem | 0..1 | ❌ | Missing values allowed (see §9.3) |
| targetRelease | Tdoc | Release | 0..1 | ❌ | Some TDocs have no Release. |
| presentedAt | Tdoc | Meeting | 1 | Yes | The original input assigns each TDoc to one meeting. |
| isRevisionOf | Tdoc | Tdoc | 0..1 | No | The first version has no predecessor. |
| revisedTo | Tdoc | Tdoc | 0..* | ❌ | Revisions can branch. |
| replyTo | Tdoc | Tdoc | 0..* | ❌ | There may be multiple replies. |
| replyIn | Tdoc | Tdoc | 0..* | No | Multiple working groups can reply. |

**RAN3 considerations:** Missing values are observed, so hasContact is **0..*** and belongsTo is 0..1 (see §9.3).

### 3.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| tdocNumber | Tdoc | String | 1 | ✅ | Unique identifier. |
| title | Tdoc | String | 1 | Yes | Every TDoc in the original input had a title. |
| abstract | Tdoc | String | 0..1 | No | Empty in most records |
| type | Tdoc | String (Enum) | 1 | Yes | Every TDoc in the original input had a type. |
| status | Tdoc | String (Enum) | 1 | Yes | Every TDoc in the original input had a status. |
| for | Tdoc | String (Enum) | 0..1 | ❌ | Some TDocs have no For value. |
| reservationDate | Tdoc | DateTime | 0..1 | ❌ | Absent in some cases. |
| uploadedDate | Tdoc | DateTime | 0..1 | ❌ | Some documents have not been uploaded. |
| secretaryRemarks | Tdoc | String | 0..1 | ❌ | Present only in some rows. |

---

## 4. Constraints on additional CR properties

### 4.1 Object Property

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| modifies | CR | Spec | 0..* | ❌ | Some draftCR or pCR records omit Spec. A CR can name multiple Specs in the TDoc List. `tdoc:modifies` supports these values. |

### 4.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| crNumber | CR | String | 0..1 | No | A draftCR has not been assigned a CR number. |
| crCategory | CR | String (Enum) | 0..1 | ❌ | Unspecified in some rows (F/A/B/C/D plus legacy 1/2/3). |
| crRevision | CR | String | 0..1 | ❌ | Present in 33.7% (8,085 of 24,004 CRs) |
| clausesAffected | CR | String | 0..1 | ❌ | 36-column files and Phase-4 |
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
| agenda | Meeting agenda |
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
| not treated | Not addressed at the meeting |
| merged | Merged with another document |
| postponed | Deferred to the next meeting |
| rejected | Rejected |
| not concluded | No conclusion reached |
| conditionally agreed | Agreed subject to conditions |
| treated | Addressed. |
| replied to | An outgoing reply was sent to the incoming LS. |
| partially approved | Approved in part |
| technically endorsed | Technical content endorsed |
| endorsed (IL) | Distinct from `endorsed`, with the suffix `(IL)`. Its meaning was not confirmed from the source. |
| email approval | Routed to the email approval process |

> The validator (`ENUMS["status"]` in `04_validation.py`) uses these 22 values. `fold_status_notation` in `03_tdoc_instances.py` reduces spaces to one and lowercases only the leading part before the parenthetical suffix (such as ` (BL)`). It preserves the suffix and corrects only typos in `_STATUS_TYPOS`. Variants that normalize to table entries were `Noted` 18, `Endorsed` 17, `Agreed` 5, `Endorsed (BL)` 2, `Technically endorsed` 2, and `Email Approval` 1. Five distinct values were added: `replied to` 35 (all `LS in`, 34 with `Reply in`), `partially approved` 4, `technically endorsed` 4 (including two spelling variants), `endorsed (IL)` 2, and `email approval` 1.

**RAN3-specific statuses:** `endorsed (BL)`, `not pursued`, `endorsed (IL)`, `partially approved`, `technically endorsed`, and `email approval`.

> **Normalization (same as Step 5 §6.3):** Keep `endorsed (BL)` as a distinct enum from `endorsed`. Preserve the source suffix so queries can distinguish baseline endorsement from general endorsement.

### 8.3 for (document purpose)

| Value | Meaning |
| --- | --- |
| Agreement | Requests agreement |
| Discussion | Requests discussion |
| Approval | Requests approval |
| **Endorsement** | **Endorsement requested.** |
| **Decision** | **Decision requested.** |
| Information | Shares information |

**RAN3 characteristics:** Endorsement and Decision account for meaningful shares.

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

**Codes 1/2/3:** The original enum lists them, but they have zero actual instances. The 26 design-time observations came from a shifted column in `TDoc_List_Meeting_RAN3#95Bis_05-05-2017.xlsm` and resolve to F and B when the shift is corrected. `04_validation.py` accepts F, B, A, D, C, and E for crCategory.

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

**RAN3 release range:** Rel-8 through Rel-20. Very few legacy records designate Rel-8 or earlier.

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

**RAN3 decision:** hasContact and belongsTo are optional (0..*/0..1) because values may be missing.

---

## 10. Functional property summary

| Property | Domain | Range | Meaning |
| --- | --- | --- | --- |
| targetRelease | Tdoc | Release | One target release |
| isRevisionOf | Tdoc | Tdoc | One preceding version |
| originatedFrom | LS | WorkingGroup | One originating WG |

`presentedAt` is non-functional, with cardinality 0..*. Phase 1 assigns each TDoc to one meeting. A Phase 2 meeting report may take up the same numbered summary again, so the graph can link that TDoc to another meeting.

**RAN3 constraints:** hasContact (0..*) is multivalued. belongsTo (0..1) permits zero or one value. A functional property has an upper bound and need not be required.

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
| Files | 63 TDoc List Excel files. See [P1-V04] for the count of distinct Meetings. |
| Path | TDoc list Excel input directory (one `.xlsx` per meeting) |
| Columns | Vary by period (see [P1-V18]). |
| TDoc total | [P1-V01] (deduplicated) |

---

## 3. Instance sources

| Class | Estimated instance count | Notes |
| --- | --- | --- |
| Tdoc (direct) | 31,399 | Phase-1 JSON-LD total 60,566 minus 24,004 CR and 5,163 LS |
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
| Tdoc | tdocNumber | `R3-NNNNNN` | R3-230001 |
| CR | tdocNumber | `R3-NNNNNN` | R3-240523 |
| LS | tdocNumber | `R3-NNNNNN` | R3-230015 |
| Meeting | meetingNumber | `RAN3#NNN[bis]` | RAN3#130 |
| Company | companyName | Normalized name | Samsung |
| Contact | contactId | (3GPP ID) | 12345 |
| WorkItem | workItemCode | (code) | NR_IAB-Core |
| AgendaItem | meetingNumber + agendaNumber | (composite key) | RAN3#130-8.1 |
| Release | releaseName | `Rel-NN` | Rel-19 |
| Spec | specNumber | `NN.NNN` | 38.401 |
| WorkingGroup | wgName | (name) | RAN3 |

**RAN3 TDoc identifiers** use **R3-NNNNNN (six digits)** and are checked against `R3-\d{6}`.

---

## 6. Instance generation by class

### 6.1 Meeting

| Property | Source | Transformation |
| --- | --- | --- |
| meetingNumber | Filename | Pattern `RAN3#(\d+)([-_]?[Bb]is)?[-_]?e?` |
| canonicalMeetingNumber | meetingNumber | Historical rule: remove `-e` or `_e`, normalize Bis to bis, and normalize `-bis` to `bis` |
| meetingNumberInt | canonicalMeetingNumber | Extract the numeric portion (`\d+`). |
| workingGroup | Fixed value | "RAN3" |

**Four file-name patterns**:

| Pattern | Frequency | Extraction |
| --- | --- | --- |
| `TDoc_List_Meeting_RAN3#N.xlsx` | (common) | `RAN3#(\d+)` |
| `RAN3#N_TDoc_List_...xlsx` | (uncommon) | `RAN3#(\d+)` |
| `R3-NNNNNN_attachment_...xlsx` | (uncommon) | Extract the meeting number from the directory or file contents instead |
| `3GPPRAN3#N_...xlsx` | (uncommon) | `RAN3#(\d+)` |

**Historical normalization of bis suffixes:**

| Original | Normalized | Rule |
| --- | --- | --- |
| `107Bis-e` | `107bis` | Normalize Bis to bis and remove -e |
| `119bis` | `119bis` | Unchanged |
| `123-bis` | `123bis` | Remove `-` |
| `125bis_e` | `125bis` | Remove `_e` |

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

### 6.7 Spec

| Property | Source | Transformation |
| --- | --- | --- |
| specNumber | Spec column | Use as written (e.g., 38.401 or 38.473) |
| specVersion | Version column | Use as recorded. |
| specTitle | External or dynamic | Map titles of the 38.4xx series |

### 6.8 WorkingGroup

| Property | Source | Transformation |
| --- | --- | --- |
| wgName | To and Cc columns | Split on commas and map to standard WG names. |

### 6.9 General Tdoc

**Generation condition**. Type is neither CR nor LS (for example, discussion, other, report, draft TS/TR, or Work Plan).

| Property | Source | Transformation |
| --- | --- | --- |
| tdocNumber | TDoc | **Validate against `R3-\d{6}`** |
| title | Title | Use as recorded. |
| abstract | Abstract | Use as recorded. Blank is allowed. |
| type | Type | Map to the enum. |
| status | TDoc Status | Map to the enum. |
| for | For | Map to the enum. Blank is allowed. |
| reservationDate | Reservation date | Convert to DateTime. `date_swap.py` corrects columns with swapped day and month. |
| uploadedDate | Uploaded | Convert to DateTime. Blank is allowed. |
| secretaryRemarks | Secretary Remarks | Use as recorded. Blank is allowed. |

**Object Property**:

| Relationship | Source | Target | Transformation |
| --- | --- | --- | --- |
| submittedBy | Source | Company | Normalize the name and reference the selected Company ID. The loader uses MATCH on the existing Company and MERGE on the relationship. |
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
| crCategory | CR category | Store the source value. The current validator accepts F/B/A/D/C/E. See §8.5 for the original interpretation of 1/2/3. |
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
| originatedFrom | Extract the WG prefix from Original LS | WorkingGroup | Map prefix to WG (e.g., S2-→SA2, R3-→RAN3) |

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
| isRevisionOf/revisedTo | Validate against `R3-\d{6}`. Omit the relationship if the target is absent from the same dataset. |
| replyTo/replyIn | Apply the same rule. |

### 8.2 External references to documents from other WGs

| Relationship | Handling |
| --- | --- |
| originalLS | Extract only the WorkingGroup prefix from another WG's document identifier (e.g., S2- or R1-). Do not create a Tdoc instance. |

---

## 9. Company normalization

### 9.1 Cases to normalize

| Issue | Example | Frequency |
| --- | --- | --- |
| Letter case | samsung / Samsung / SAMSUNG | Frequent |
| Abbreviation or full name | HW / Huawei | Frequent |
| Multiple values | "Example Systems, Demo Networks" | See §9.3 |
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
[4. Apply the alias dictionary] → Merge aliases and spelling variants (rules based on the RAN1 alias dictionary and RAN3 variants)
    │
    ▼
[5. Filter by frequency] → Keep companies that meet the threshold
    │
    ▼
[Company instance]
```

Use the shared 3GPP Company normalization pipeline.

### 9.3 Normalization dictionary format

```json
{
  "Samsung": {"aliases": ["Samsung", "Samsung Electronics", "SEC"]},
  "Huawei": {"aliases": ["Huawei", "HW", "Huawei Technologies", "HiSilicon"]},
  "ZTE": {"aliases": ["ZTE", "ZTE Corporation"]},
  "vivo": {"aliases": ["vivo", "Vivo", "VIVO"]},
  "LG": {"aliases": ["LG Electronics", "LGE"]},
  "NTT DOCOMO": {"aliases": ["NTT DOCOMO", "NTT DOCOMO, INC."]}
}
```

**RAN3 Source characteristics** (see Appendix A for counts):
- A small number of Source values remain empty after normalization.
- Many Source values represent joint submissions by multiple companies.
- Some Contact values are missing.

---

## 10. Illustrative instances

### 10.1 Meeting example

```json
{
  "@type": "Meeting",
  "meetingNumber": "RAN3#130",
  "canonicalMeetingNumber": "RAN3#130",
  "meetingNumberInt": 130,
  "workingGroup": "RAN3"
}
```

### 10.2 Tdoc example (discussion)

```json
{
  "@type": "Tdoc",
  "tdocNumber": "R3-250001",
  "title": "Discussion on XYZ feature",
  "type": "discussion",
  "status": "noted",
  "for": "Discussion",
  "presentedAt": "RAN3#130",
  "submittedBy": ["Samsung"],
  "relatedTo": ["NR_IAB-Core"],
  "belongsTo": "RAN3#130-8.1"
}
```

### 10.3 CR example

```json
{
  "@type": "CR",
  "tdocNumber": "R3-240523",
  "title": "Correction to F1 interface procedures",
  "type": "CR",
  "status": "agreed",
  "crNumber": "0693",
  "crCategory": "F",
  "modifies": "38.473",
  "tsgCRPack": "RP-250401",
  "presentedAt": "RAN3#125bis"
}
```

### 10.4 LS example

```json
{
  "@type": "LS",
  "tdocNumber": "R3-230015",
  "title": "LS on NG-RAN architecture",
  "type": "LS out",
  "direction": "out",
  "sentTo": ["SA2"],
  "ccTo": ["RAN"],
  "presentedAt": "RAN3#120"
}
```

---

## 11. Validation rules

### 11.1 Integrity checks

| Rule | Description |
| --- | --- |
| tdocNumber uniqueness | Each tdocNumber may appear only once. |
| ID pattern match | R3-\d{6} (six digits) |
| Referential integrity | The target of isRevisionOf or revisedTo must exist. |
| Type consistency | A CR must have type ∈ {CR, draftCR, pCR}. |

### 11.2 Count checks

| Item | Expected | Verification method |
| --- | --- | --- |
| Total TDocs | [P1-V01] | Count after deduplication. |
| Number of CRs | [P1-V02] | Filter by type and count. |
| Number of LSs | [P1-V03] | Filter by type and count. |
| Number of meetings | [P1-V04] | Deduplicate file names and count. |
| Total Neo4j nodes | [P1-V12] | `MATCH (n) RETURN count(n)` |
| Total Neo4j relationships | [P1-V13] | `MATCH ()-[r]->() RETURN count(r)` |
| CQs passed | [P1-V14] | Run all Phase-1 CQs and count passes |

---

## 12. Summary

### 12.1 Instance generation

| Class | ID property | Data source | Main transformation |
| --- | --- | --- | --- |
| Meeting | meetingNumber | Filename | Normalize the bis spelling variants |
| Company | companyName | Source | Split on commas and normalize with the alias dictionary. |
| Tdoc | tdocNumber | TDoc | **R3-\d{6}** pattern |
| CR | tdocNumber | TDoc and CR columns | Add CR properties. |
| LS | tdocNumber | TDoc + To/Cc/Original LS | Extract direction and map working groups. |

### 12.2 Summary of RAN3 characteristics

| Item | RAN3 | Implication |
| --- | --- | --- |
| TDoc ID | **Six digits (R3-\d{6})** | Dedicated regex |
| bis normalization | **Three observed variants** | Dedicated normalization logic |
| Multiple Source values | See §9.3 | Requires Company normalization |
| hasContact | **Optional (0..*)** | Allows missing values (see §9.3) |
| belongsTo | **Optional (0..1)** | Allows missing values (see §9.3) |
| crCategory | **F/A/B/C/D (historical enum includes 1/2/3)** | 1/2/3 are absent from the actual data (§8.5) |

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

## Appendix A: Baseline measurements

> The counts were measured in the RAN3 Neo4j database and in `ontology/input/tsg/RAN/formal/meetings/RAN3/TDoc_List/` for input files. Neo4j includes nodes added after Phase-1, so its counts may differ from the Phase-1 JSON-LD. The notes distinguish the two.

| ID | Item | Value | Notes |
| --- | --- | --- | --- |
| P1-V01 | Total TDocs (deduplicated) | 60,568 | Neo4j Tdoc nodes with tdocNumber. Phase-1 JSON-LD has 60,566 = 31,399 Tdoc + 24,004 CR + 5,163 LS. Phase-6 recovered and added two nodes from meeting documents. The full Tdoc label count is 60,877, including 309 unnumbered Summary nodes from Phase-2. |
| P1-V02 | CR count | 24,004 | Neo4j nodes with both Tdoc and CR labels, matching Phase-1 JSON-LD: 16,937 CR + 3,802 pCR + 3,265 draftCR. This excludes 24 CR nodes added solely by Phase-4. |
| P1-V03 | LS count | 5,163 | 2,160 LS in + 3,003 LS out, matching between Neo4j and Phase-1 JSON-LD |
| P1-V04 | Meeting count | 60 | RAN3#91–#132. There are 63 files, with three meetings each having two lists. Neo4j and JSON-LD match. |
| P1-V05 | Company count | 188 | Output with the default `--min-company-tdocs 10`. Neo4j and JSON-LD match. |
| P1-V06 | Contact count | 425 | Deduplicated by contactId. Neo4j and JSON-LD match. |
| P1-V07 | WorkItem count | 570 | Neo4j and JSON-LD match. |
| P1-V08 | AgendaItem count | 4,223 | In Neo4j. The Phase-1 JSON-LD count is 4,200. |
| P1-V09 | Release count | 14 | In Neo4j. The Phase-1 JSON-LD count is 13 after defensive filtering. |
| P1-V10 | Spec count | 255 | In Neo4j. The Phase-1 JSON-LD count is 129. |
| P1-V11 | WorkingGroup count | 242 | Neo4j and JSON-LD match. |
| P1-V12 | Total Neo4j nodes | 152,221 | Measured count, including nodes added to the same database after Phase-1. |
| P1-V13 | Total Neo4j relationships | 791,453 | Measured count. |
| P1-V14 | CQs passed | 25/25 | `logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json` |
| P1-V18 | TDoc List column distribution | 31–36 columns (of 63 files, 36 have 31 columns, one has 32, and 26 have 36) | All TDoc Lists have at least 31 columns, so the fewer-than-10-columns rule excludes none of them. |
