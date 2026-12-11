# Phase 1: RAN5 TDoc list ontology design

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md)

The appendix records counts and the release population for the original local build. On a new PC, generate and load instances from selected inputs and measure counts and CQ results again. The body records the initial design. Also follow the [Phase 1 guide](../README.md) for current execution. File counts, field distributions, and earlier scopes are historical observations. The direct Tdoc count excludes CR and LS instances from the Tdoc family. Meeting coverage is the number of distinct meetings linked to Tdocs divided by the target meeting count. An upper cardinality of one (0..1) allows an absent value.

## Step 1: Define domain and scope

> Method in practice: define the domain, intended use, questions, users and maintainers first.

Method reference: [Ontology Development 101 (Noy and McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). The designs below apply this method to the SPECTRA data model.

---

## 1. Answers to the Starting Questions

### 1.1 What is the domain?

**Metadata and relationships for 3GPP RAN5 meeting documents (Tdocs)**

This design focuses on NR conformance testing for user equipment (UE), including the documents and test specifications handled by RAN5 (Radio Access Network Working Group 5).

Main specifications:
- **38.508-1/2**: NR; UE conformance specification; Common test environments
- **38.521-1~5**: NR; UE conformance specification; Radio transmit and receive (Part 1-5)
- **38.522**: NR; UE conformance specification; Applicability of conformance tests
- **38.523-1~3**: NR; UE conformance specification; Protocol (Part 1-3)
- **38.533**: NR; UE conformance specification; Radio Resource Management (RRM)

In total, 15 TSs in the 38.5xx series, represented by 55 DOCX files including subparts. The WG specializes in conformance testing.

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
| **Phase 1** | **Tdoc_list (Excel)** | 37 meetings, [P1-V01] TDocs after deduplication |

Data location: TDoc List Excel files (one or more `.xlsx` files per meeting).

### 1.5 Prerequisites

- Collect and place the TDoc list Excel files for the selected meetings. Phase 1 uses these files as input.
- The original design used 38 Excel files because meeting #98 had two lists. On a new PC, check the files for the scope you selected.
- DOC-to-DOCX conversion serves TDoc body processing and is separate from Phase 1 prerequisites. Prepare final meeting reports as Phase 2 input.

### 1.6 Key RAN5 characteristics

| Item | Value |
| --- | --- |
| TDoc prefix | R5-NNNNNN (six digits) |
| Meeting directory | TSGR5__{N} (double underscore starting at #100) |
| Meeting range | #76 through #112 (37 meetings) |
| bis suffix | None |
| TDoc list schemas | 31, 36, or 41 columns. The 41-column schema uses different column names. |
| Total TDocs | [P1-V01] |
| CR share | Most documents are CRs, reflecting conformance testing work. |
| Main TS series | 38.5xx (conformance testing) |
| Compound Source values | Several companies can submit jointly. |
| CR revision | Present for some CRs. |

**RAN5-specific characteristics**:
- **Six-digit TDoc numbers**. Apply the `R5-\d{6}` regular expression.
- **High proportion of CRs**. RAN5's conformance testing work produces mostly CRs. The Type distribution also includes WI status report, WID new, WID revised, WI summary, ToR, and SID new/revised.
- **Eight 41-column files**. Their column names differ entirely (for example, CRnbr, Doc-type, and Decision), so a mapping is required to normalize them.
- **Two files in 3GU format**. The file names omit the meeting number. Explicit mappings identify meetings #108 and #110.
- **Different 3GU column names**. `Tdoc` (lowercase d), `Rel`, `Specification`, `LS_To`, and `LS_Cc`.
- **No bis meetings**. No bis normalization is required.
- **CR category F predominates**. Almost all CRs use F (Correction).
- **agreed is the most frequent Status value**.
- **Agreement is the most frequent For value**. This is a label in the TDoc list metadata field `For`. It differs from the `Agreement:` heading in the body of a final report. Phase 2 §1.6 excludes that report heading because it is practically absent.
- **Electronic meeting suffix `-e`**. Meetings #86 through #96 (eleven meetings).
- **Nodes outside JSON-LD**. Neo4j contains CR nodes created only by Phase 4, [P1-V16]. They have the CR label but not Tdoc, so they are excluded from [P1-V01] and [P1-V02].

---

## 2. Scope

### 2.1 Included

| Include | Exclude |
| --- | --- |
| TDoc metadata | TS and TR bodies |
| TDoc relationships (revision and liaison) | Final Report (minutes) body, covered in Phase 2 |
| Meeting information | Data from WGs other than RAN5 |
| Company information | |
| Work Item / Agenda Item |  |
| Release information | |

### 2.2 Data Quality Issues

| Issue | Impact | Handling |
| --- | --- | --- |
| **Six-digit TDoc numbers** | Do not match a seven-digit regular expression. | Use the RAN5-specific pattern `R5-\d{6}`. |
| **Eight 41-column files** | Column names differ entirely (Tdoc, CRnbr, Decision, and others). | Apply the mapping from the 41-column schema to the 31-column naming convention. |
| **Two 3GU files** | Meeting numbers are absent from the file names. | Use the explicit mappings for #108 and #110. |
| **3GU column names differ** | Tdoc, Rel, Specification, LS_To, and LS_Cc. | Apply the mapping from 3GU to 31-column names. |
| **Column count changes over time** | The 31-, 36-, and 41-column schemas coexist. | Normalize column names before combining the data. |
| **Compound Source values** | Company names need normalization. | Split on commas and normalize with the alias dictionary. |
| **Blank Contact values** | No Contact can be linked in these cases. | Allow 0..* hasContact relationships. |
| **Invalid Release values** | Nonstandard values such as "-" and "R1997". | Filter for the Rel- prefix. |
| **Letter-case variation in For** | Both "discussion" and "Discussion" appear. | Normalize letter case. |

---

## 3. Competency Questions

The RAN5 TDoc list uses a base schema of 31 columns to support the competency questions below.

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

*CQ2-5. CR category is available from the Phase 1 TDoc list. Clauses Affected is partially available in ten 36-column files. Phase 4 parses the remaining affected clauses from the CR documents.*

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
| CQ1. Basic Tdoc search | Meeting number DESC | Agenda number ASC, TDoc number DESC | `meetingNumberInt DESC` |
| CQ2. Trace Tdoc relationships | TDoc number DESC | — | `tdocNumber DESC` |
| CQ3. Analyze company contributions | Count DESC (highest first) | Company name ASC | `count DESC` |
| CQ4. History and summaries | Meeting number DESC | TDoc number DESC | `meetingNumberInt DESC` |

*For "Meeting number DESC", use the `meetingNumberInt` property to guarantee numeric order. String sorting puts #99 ahead of #100.*

The default is newest first (DESC). Use ASC if the user asks for oldest first or for the sequence from its beginning.

### 4.2 Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List lookup | 10 | 1-1 ~ 1-5, 1-9, 2-1 ~ 2-3, 2-6 ~ 2-7, 3-1 ~ 3-2, 3-5, 4-1, 4-3 |
| Single lookup | 1 | 1-6 ~ 1-8, 2-4 ~ 2-5 |
| Aggregation and rankings | 10 | 3-3 ~ 3-4, 3-6, 4-2 |

---

## 5. Validate CQ coverage against TDoc metadata

Verify which competency questions the RAN5 TDoc list can answer using its 31-column base schema.

| # | Competency question | Data needed | Column available | Answerable | Notes |
| --- | --- | --- | --- | --- | --- |
| **CQ1. Basic TDoc search** | | | | | |
| 1-1 | Which TDocs relate to a work item at a given meeting? | Meeting, Related WIs | ✅ | ✅ | Extract meeting from filename |
| 1-2 | Which TDocs relate to an agenda item in a given meeting? | Meeting, Agenda item | ✅ | ✅ | The 41-column schema has Agenda numbers but no descriptions. |
| 1-3 | Which TDocs did a given company submit to a meeting? | Meeting, Source | ✅ | ✅ | |
| 1-4 | Which TDocs were discussed for a given release? | Release | ✅ | ✅ | |
| 1-5 | Which TDocs were approved or agreed at a meeting? | Meeting, TDoc Status | ✅ | ✅ | |
| 1-6 | What disposition (Status) did a TDoc receive? | TDoc Status | ✅ | ✅ | |
| 1-7 | What was the purpose (For) of a TDoc? | For | ✅ | ✅ | |
| 1-8 | Who is the contact for the given TDoc? | Contact | ✅ | ✅ | Some values are blank. |
| 1-9 | What are the agenda items and their descriptions for the entire meeting? | Agenda item, description | ✅ | △ | 41-column files do not contain descriptions. |
| **CQ2. Trace TDoc relationships** | | | | | |
| 2-1 | What are the earlier and later revisions of a TDoc? | Is revision of, Revised to | ✅ | ✅ | The 41-column schema names these Replaces and Replaced-by. |
| 2-2 | Where did a liaison statement come from and where was it sent? | Original LS, To, Cc | ✅ | ✅ | |
| 2-3 | To which liaison statement does a TDoc reply? | Reply to, Reply in | ✅ | ✅ | |
| 2-4 | Which TS or specification does a TDoc change? | Spec | ✅ | ✅ | |
| 2-5 | What category does a CR belong to, and which clauses does it affect? | CR category, Clauses Affected | △ | △ | Clauses Affected appears only in ten 36-column files. |
| 2-6 | Which TDocs were postponed from this meeting to the next? | TDoc Status (postponed) | ✅ | ✅ | |
| 2-7 | Which liaison statements came into this meeting, and what agenda items do they relate to? | Type (LS in), Agenda item | ✅ | ✅ | |
| **CQ3. Company and competitor analysis** | | | | | |
| 3-1 through 3-6 | Company and competitor analysis | Source, Related WIs, Agenda, Status | ✅ | ✅ | Compound Source values require normalization. |
| **CQ4. History and summary** | | | | | |
| 4-1 through 4-3 | History and summary | Multiple meetings, Source, Status, Agenda | ✅ | ✅ | |

---

## 6. Validation results

### 6.1 Issues and resolutions

| Issue | Applicable CQ | Resolution | Status |
| --- | --- | --- | --- |
| **No Meeting column** | 1-1, 1-2, 1-3, 1-5 | Add a Meeting class and extract meeting information from the file name. | ✅ Resolved |
| **Requires multiple meetings** | 4-1 | The ontology supports this query. Load the relevant historical meetings to answer it. | Schema support |
| **Clauses Affected is partial** | 2-5 | Use available values from ten 36-column files. Phase 4 supplies the rest. | △ Supplemented in Phase 4 |
| **Six-digit TDoc numbers** | All | Apply the `R5-\d{6}` regular expression, defined in detail in Step 7. | ✅ Resolved |
| **Column names in 41-column files** | All | Use the column-name mapping in Step 7 §§2.1–2.2, which defines the mapping in detail. | ✅ Resolved |
| **3GU file-to-meeting mapping** | All | Derive #108 and #110 from the TDoc number ranges and map them explicitly. | ✅ Resolved |
| **Missing agenda descriptions in the 41-column schema** | 1-9 | Allow null agendaDescription (cardinality 0..1). | ✅ Resolved |

### 6.2 Conclusion

Although the TDoc lists use three schemas (31, 36, and 41 columns), all have the core columns. Map the names in 41-column files to query the common fields. Answers about agenda descriptions and affected CR clauses depend on whether those fields appear in the input. Appendix A.2 maps the design CQs to the implementation validation dataset.
RAN5-specific handling in Step 7 covers six-digit TDoc numbers, the 41-column mapping, 3GU files, and the high CR share.

---

## Step 2: Consider reusing existing ontologies

> Method in practice: identify concepts to reuse and decide what this project needs to extend.

---

## 1. Review Results

This design reuses general document and organization concepts and defines TDoc-specific fields and relationships directly.

| Design area | Approach |
| --- | --- |
| TDoc-specific metadata, revisions, and LS relationships | Define the classes and relationships in this specification. |
| General concepts for documents, organizations, and classification | Refer to Dublin Core, FOAF, and SKOS below. |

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

> Method in practice: collect the terms needed to represent and explain the domain, then distinguish class and property candidates.

---

## 1. Purpose of Step 3

- List the nouns and verbs used in the domain.
- Treat them as candidates **without distinguishing classes and properties** yet.
- Check that Tdoc_list supplies the values.

---

## 2. Data Source

| Item | Details |
| --- | --- |
| Files | Tdoc_list Excel (37 meetings, 38 files) |
| Path | TDoc List Excel input directory (`.xlsx` files by meeting) |
| Schemas | 31 columns (20 files including two 3GU files), 36 columns (ten files), and 41 columns (eight files). |
| Total TDocs | [P1-V01] (deduplicated) |

---

## 3. Terms

### 3.1 Class candidates

| Term | Data source | Can it be populated? | Notes |
| --- | --- | --- | --- |
| Tdoc | TDoc column | Yes | Superclass |
| CR | Type column (CR, draftCR, pCR) | ✅ | Subclass of Tdoc. A large share of the records. |
| LS | Type column (LS in, LS out) | ✅ | Subclass of Tdoc. A small share of the records. |
| Meeting | Extracted from file name | ✅ | RAN5#{N} pattern. |
| Company | Source column | ✅ | Parse and normalize, including compound values. |
| Contact | Contact column | ✅ | Some values are blank. |
| WorkItem | Related WIs column | Yes | Requires parsing |
| AgendaItem | Agenda item column | ✅ | In 41-column files, Agenda contains numbers only. |
| Release | Release column | ✅ | Rel-8 through Rel-19, excluding invalid values. |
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
| contactId | Contact ID | Contact | ✅ |
| contactName | Contact | Contact | ✅ |
| agendaNumber | Agenda item | AgendaItem | ✅ |
| agendaDescription | Agenda item description | AgendaItem | ✅ (absent in the 41-column schema) |
| specNumber | Spec | Spec | ✅ |
| specVersion | Version | Spec | ✅ |
| crNumber | CR | CR | ✅ |
| crRevision | CR revision | CR | ✅ Present for some CRs |
| crCategory | CR category | CR | ✅ (mostly F) |
| clausesAffected | Ten 36-column files | CR | △ Partial |
| tsgCRPack | TSG CR Pack | CR | ✅ |
| direction | Derived from Type | LS | Yes |
| specTitle | External data or dynamic generation | Spec | Yes |

### 3.4 CR impact properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| affectsUICC | UICC | CR | ✅ (ten 36-column files only) |
| affectsME | ME | CR | ✅ (ten 36-column files only) |
| affectsRAN | RAN | CR | ✅ (ten 36-column files only) |
| affectsCN | CN | CR | ✅ (ten 36-column files only) |

### 3.5 Meeting properties

| Term | Data source | Target class | Can it be populated? |
| --- | --- | --- | --- |
| meetingNumber | File name (RAN5#{N}) | Meeting | ✅ |
| canonicalMeetingNumber | Normalized from meetingNumber | Meeting | Yes |
| meetingNumberInt | Derived from canonicalMeetingNumber | Meeting | Yes |
| workingGroup | Fixed as "RAN5" | Meeting | ✅ |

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
| Flag1 through Flag4 in the 41-column schema | Internal flags of undetermined meaning. |
| IsCurrent in the 41-column schema | All values are null. |
| Available in the 41-column schema | Boolean for availability. Not needed in the ontology. |
| Done in the 41-column schema | Internal management field. Not needed in the ontology. |
| Withdrawn in the 41-column schema | Duplicates status=withdrawn. |
| headerForInfo/footerForInfo in the 41-column schema | Display fields. |
| ogLSattachments in the 41-column schema | Attachment information, outside Phase 1 scope. |

---

## 5. Columns that need parsing

| Column | Reason | Example |
| --- | --- | --- |
| Source | Compound value | "Huawei, HiSilicon" gives two Company instances. |
| Related WIs | Compound value | "NR_UEConTest_Perf-Core" gives one WorkItem instance. |
| To | Compound value | "SA2, CT1" gives two WorkingGroup instances. |
| Cc | Compound value | "RAN, SA2" gives two WorkingGroup instances. |
| Release | Input filter | Filter out values without the "Rel-" prefix, such as "-" and "R1997". |

### 5.1 Distribution of RAN5 Type values

| Type | Handling |
| --- | --- |
| **CR** | **CR (subclass)** |
| discussion | Tdoc (superclass) |
| pCR | CR (subclass) |
| Work Plan | Tdoc (superclass) |
| WI status report | Tdoc (parent class) |
| other | Tdoc (superclass) |
| WID new | Tdoc (superclass) |
| report | Tdoc (superclass) |
| LS in | LS (subclass) |
| WID revised | Tdoc (parent class) |
| LS out | LS (subclass) |
| agenda | Tdoc (superclass) |
| draft TS | Tdoc (superclass) |
| WI summary | Tdoc (parent class) |
| draftCR | CR (subclass) |
| draft TR | Tdoc (superclass) |
| ToR | Tdoc (parent class) |
| SID revised | Tdoc (parent class) |
| SID new | Tdoc (parent class) |
| TS or TR cover | Tdoc (parent class) |

[P1-V01] gives the total. See [P1-V02] for the total CR count including CR, pCR, and draftCR, and [P1-V03] for the total LS count including LS in and LS out.

**RAN5-specific Type values**. WI status report, WID new, WID revised, WI summary, ToR, SID new, and SID revised are all assigned to the parent class Tdoc. Their properties do not require separate subclasses.

### 5.2 Distribution of RAN5 Status values

| Status | Handling |
| --- | --- |
| **agreed** | Data Property |
| revised | Data Property |
| withdrawn | Data Property |
| noted | Data Property |
| approved | Data Property |
| available | Data Property |
| reserved | Data Property |
| endorsed | Data Property |
| postponed | Data Property |
| not pursued | Data Property |
| for email approval | Data Property |
| not concluded | Data Property |
| not treated | Data Property |
| for email agreement | Data Property |
| rejected | Data Property |

**RAN5-specific Status values**. Email workflow statuses and related values include `for email approval`, `for email agreement`, and `rejected`.

### 5.3 Distribution of RAN5 For values

| For | Handling |
| --- | --- |
| **Agreement** | Data Property |
| Information | Data Property |
| Endorsement | Data Property |
| Approval | Data Property |
| Discussion | Data Property |
| Action | Data Property |
| Decision | Data Property |
| Presentation | Data Property |
| discussion | Data property (**normalize the letter-case variation**) |

**RAN5-specific For values**. Action and Presentation. Normalize lowercase "discussion" to "Discussion".

---

---

## Step 4: Define classes and their hierarchy

> Design the hierarchy top-down from broader concepts, bottom-up by grouping concrete items, or by combining the two approaches.

---

## 1. Purpose of Step 4

- Organize the terms identified in Step 3 into **classes**.
- Define the **class hierarchy** using inheritance (is-a relationships).
- Define **instance selection rules** that determine which Tdocs belong to each class.

---

## 2. Class hierarchy

```
owl:Thing
├── Tdoc                          # General Tdoc metadata
│   ├── CR                        # Change Request (type ∈ {CR, draftCR, pCR})
│   └── LS                        # Liaison Statement (type ∈ {LS out, LS in})
├── Meeting                       # 3GPP meeting
├── Company                       # Participating company or organization
├── Contact                       # Document contact person
├── WorkItem                      # Work item (WI)
├── AgendaItem                    # Meeting agenda item
├── Release                       # 3GPP Release
├── Spec                          # Technical specification (TS/TR)
└── WorkingGroup                  # 3GPP working group sending or receiving an LS
```

### 2.1 Class descriptions

| Class | Description | Instance source |
| --- | --- | --- |
| **Tdoc** | General 3GPP RAN5 meeting document outside the CR and LS subclasses. | Type ∉ {CR, draftCR, pCR, LS out, LS in} |
| **CR** | Change request, a subclass of Tdoc. | Type ∈ {CR, draftCR, pCR} |
| **LS** | Liaison statement, a subclass of Tdoc. | Type ∈ {LS out, LS in} |
| **Meeting** | RAN5 meeting instance. | Extracted from file names (37 meetings). |
| **Company** | Company or organization that submitted the TDoc. | Normalized Source column. |
| **Contact** | TDoc contact person. | Contact and Contact ID. |
| **WorkItem** | 3GPP work item. | Related WIs column. |
| **AgendaItem** | Meeting agenda item. | Agenda item and its description. |
| **Release** | 3GPP release. | Release column. |
| **Spec** | Technical specification (TS/TR). | Spec column, the target of the CR's modifies relationship. |
| **WorkingGroup** | 3GPP working group. | To and Cc columns for LS senders or recipients. |

### 2.2 Class assignment

| Condition | Property | Value | Class |
| --- | --- | --- | --- |
| **Property** | type | Property | Description |
| Data Property | type | CR, draftCR, pCR | **CR** |
| Data Property | type | LS out, LS in | **LS** |
| Data property | type | All other values | **Tdoc** |

---

## Step 5: Define class properties

> Define each class's characteristics and relationships to other entities as properties.

---

## 1. Property types

| Type | Description | Example |
| --- | --- | --- |
| **Data property** | Value on an object | tdocNumber, title, status |
| **Object property** | Relationship to another object | submittedBy, relatedTo |

---

## 3. Tdoc properties

### 3.1 Object Property

| Property | Range | Data source | Description |
| --- | --- | --- | --- |
| submittedBy | Company | Source | Company or organization that submitted the TDoc. Several companies may submit jointly, producing a compound value. |
| hasContact | Contact | Contact | TDoc contact person. Blank values are allowed. |
| relatedTo | WorkItem | Related WIs | Work item associated with the TDoc. This is a many-to-many relationship. |
| belongsTo | AgendaItem | Agenda item | Agenda item under which the TDoc is discussed |
| targetRelease | Release | Release | 3GPP release that the TDoc targets (Rel-8 through Rel-19). |
| presentedAt | Meeting | Filename | 3GPP meeting where the TDoc was presented or discussed |
| isRevisionOf | Tdoc | Is revision of | Earlier TDoc revised by this document |
| revisedTo | Tdoc | Revised to | Later TDoc that revises this TDoc. Inverse of isRevisionOf. |
| replyTo | Tdoc | Reply to | TDoc to which this document replies. |
| replyIn | Tdoc | Reply in | TDoc that responds to this document, the inverse of replyTo |

### 3.2 Data Property

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| tdocNumber | String | TDoc | Unique TDoc identifier. **Format: R5-NNNNNN (six digits).** |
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
| modifies | Spec | Spec | Technical specification the CR seeks to change (for example, 38.521-1). |

### 4.2 Additional data properties

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| crNumber | String | CR | Official CR number. draftCR and pCR entries lack this value. |
| crCategory | String (Enum) | CR category | CR category (mostly F, with very few A, B, or D records). |
| crRevision | String | CR revision | CR revision number, present only for some CRs. |
| clausesAffected | String | Clauses Affected (ten 36-column files) | Numbers of the affected clauses. |
| tsgCRPack | String | TSG CR Pack | Number of the CR pack submitted to the TSG. |
| affectsUICC | Boolean | UICC (36 columns) | Whether the CR affects UICC. |
| affectsME | Boolean | ME (36 columns) | Whether the CR affects ME. |
| affectsRAN | Boolean | RAN (36 columns) | Whether the CR affects RAN. |
| affectsCN | Boolean | CN (36 columns) | Whether the CR affects CN. |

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
| meetingNumber | String | File name | Meeting number as recorded (for example, RAN5#109 or RAN5#86-e). |
| canonicalMeetingNumber | String | Normalized from meetingNumber | Canonical meeting number with the `-e` suffix removed |
| meetingNumberInt | Integer | Extracted from canonicalMeetingNumber | Numeric value used for sorting. |
| workingGroup | String | Fixed as "RAN5" | Working group that chairs the meeting. |

**Meeting ID normalization for RAN5**. No bis variants are present. Only handle the `-e` suffix.

| Original | canonicalMeetingNumber | meetingNumberInt | Description |
| --- | --- | --- | --- |
| RAN5#86-e | RAN5#86 | 86 | Remove `-e`. |
| RAN5#109 | RAN5#109 | 109 | Unchanged. |
| RAN5#76 | RAN5#76 | 76 | Unchanged. |

**RAN5 normalization**. There are no bis variants, so removing `-e` is sufficient.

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
| releaseName | String | Release | 3GPP release name (Rel-8 through Rel-19). |

### 6.7 Spec

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| specNumber | String | Spec | Technical specification number (for example, 38.521-1 or 38.533). |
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
| 1 | tdocNumber | Tdoc | String | Unique TDoc identifier (**R5-NNNNNN**). |
| 2 | title | Tdoc | String | TDoc title |
| 3 | abstract | Tdoc | String | TDoc abstract |
| 4 | type | Tdoc | String (Enum) | TDoc type |
| 5 | status | Tdoc | String (Enum) | Decision status |
| 6 | for | Tdoc | String (Enum) | Purpose |
| 7 | reservationDate | Tdoc | DateTime | Reservation time |
| 8 | uploadedDate | Tdoc | DateTime | Upload time |
| 9 | secretaryRemarks | Tdoc | String | Notes from the meeting secretary. |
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

> Method in practice: specify formats, allowable values and cardinalities so the input and validation rules agree.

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
| submittedBy | Tdoc | Company | 0..* | ❌ | Several companies may submit jointly. |
| hasContact | Tdoc | Contact | 0..* | ❌ | Blank values are possible, so use 0..*. |
| relatedTo | Tdoc | WorkItem | 0..* | ❌ | Some TDocs have no Related WIs. |
| belongsTo | Tdoc | AgendaItem | 0..1 | ❌ | Some values are blank. |
| targetRelease | Tdoc | Release | 0..1 | ❌ | Invalid values such as "-" can leave a TDoc with no Release value. |
| presentedAt | Tdoc | Meeting | 1 | Yes | The original input assigns each TDoc to one meeting. |
| isRevisionOf | Tdoc | Tdoc | 0..1 | No | The first version has no predecessor. |
| revisedTo | Tdoc | Tdoc | 0..* | ❌ | Revisions can branch. |
| replyTo | Tdoc | Tdoc | 0..* | ❌ | There may be multiple replies. |
| replyIn | Tdoc | Tdoc | 0..* | No | Multiple working groups can reply. |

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
| modifies | CR | Spec | 0..* | ❌ | Some draftCR and pCR entries have null Spec values, so the minimum is 0. Observed CRs name one specification, but the model supports several through the multivalued tdoc:modifies property. |

### 4.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| crNumber | CR | String | 0..1 | No | A draftCR has not been assigned a CR number. |
| crCategory | CR | String (Enum) | 0..1 | ❌ | Some values are unspecified (F/A/B/D). |
| crRevision | CR | String | 0..1 | ❌ | Present only for some CRs. |
| clausesAffected | CR | String | 0..1 | ❌ | Only in the ten 36-column files. |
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
| sentTo | LS | WorkingGroup | 0..* | ❌ | To can be blank in the TDoc list. Verify original recipients against the LS itself when needed. |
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
| AgendaItem | agendaDescription | String | 0..1 | ❌ |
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
| CR | Official change request. |
| discussion | General technical proposal or discussion document |
| pCR | Proposed CR |
| Work Plan | Work plan. |
| WI status report | Work item status report. |
| other | Other document |
| WID new | Proposal for a new work item. |
| report | Report |
| LS in | Incoming Liaison Statement |
| WID revised | Revised work item. |
| LS out | Outgoing Liaison Statement |
| agenda | Meeting agenda |
| draft TS | Draft Technical Specification |
| WI summary | Work item summary |
| draftCR | Draft Change Request |
| draft TR | Draft Technical Report |
| ToR | Terms of Reference |
| SID revised | Revised study item. |
| SID new | New study item proposal. |
| TS or TR cover | TS or TR cover sheet. |

**RAN5 characteristics**. The CR label (CR, pCR, and draftCR) covers the overwhelming majority of documents. Work-item-related types include WI status report, WID new/revised, WI summary, ToR, and SID new/revised. See [P1-V01] for the total.

### 8.2 status (decision status)

| Value | Meaning |
| --- | --- |
| agreed | Agreed |
| revised | Revised. |
| withdrawn | Withdrawn. |
| noted | Noted for reference |
| approved | Formally approved |
| available | Received. |
| reserved | Reserved. |
| endorsed | Endorsed |
| postponed | Postponed. |
| not pursued | No longer pursued. |
| for email approval | Awaiting approval by email. |
| not concluded | No conclusion reached |
| not treated | Not addressed. |
| for email agreement | Awaiting agreement by email. |
| rejected | Rejected. |

**RAN5 characteristics**. agreed is the most frequent value. The list also includes email workflow statuses and related values such as for email approval, for email agreement, and rejected.

### 8.3 for (document purpose)

| Value | Meaning |
| --- | --- |
| Agreement | Requests agreement |
| Information | Shares information |
| Endorsement | Endorsement requested. |
| Approval | Requests approval |
| Discussion | Discussion requested. |
| Action | Requests action |
| Decision | Decision requested. |
| Presentation | Presentation. |

**Normalization**. Map lowercase "discussion" to "Discussion".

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

**RAN5 characteristics**. F is the most common category by far. Most CRs correct errors in test specifications, reflecting the WG's conformance testing role.

### 8.6 releaseName (release values)

| Value |
| --- |
| Rel-16 |
| Rel-17 |
| Rel-18 |
| Rel-15 |
| Rel-14 |
| Rel-19 |
| Rel-13 |
| Rel-12 |
| Rel-11 |
| Rel-10 |
| Rel-8 |

**Release range**. Rel-8 through Rel-19. Filter out nonstandard values such as "-" and "R1997".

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
| AgendaItem | agendaNumber |
| Release | releaseName |
| Spec | specNumber |
| WorkingGroup | wgName |

### 9.2 Required object properties

| Class | Required properties |
| --- | --- |
| Tdoc | presentedAt |
| CR | — (modifies is 0..*. Null pCR Spec values set the minimum at 0, and listing several specifications is supported.) |

---

## 10. Functional property summary

| Property | Domain | Range | Meaning |
| --- | --- | --- | --- |
| targetRelease | Tdoc | Release | One target release |
| isRevisionOf | Tdoc | Tdoc | One preceding version |
| originatedFrom | LS | WorkingGroup | One originating WG |

`presentedAt` is non-functional, with cardinality 0..*. Phase 1 assigns each TDoc to one meeting. A Phase 2 meeting report may take up the same numbered summary again, so the graph can link that TDoc to another meeting.

---

## Step 7: Instance generation specification

> Method in practice: create individual instances from the classes and properties, then verify the results with the questions already defined.

---

## 1. Purpose of Step 7

- Define **instance generation rules** from the classes, properties, and constraints specified in Steps 4–6.
- Cover **ID generation**, **input mappings**, **transformation rules**, and **example instances**.
- Give developers enough information to implement the parser from this document.

---

## 2. Data Source

| Item | Details |
| --- | --- |
| Files | TDoc_List Excel (38 files across three schemas) |
| Path | TDoc list Excel input directory (one `.xlsx` per meeting) |
| Schemas | 31 columns (20 files including two 3GU files), 36 columns (ten files), and 41 columns (eight files). |
| TDoc total | [P1-V01] (deduplicated) |

### 2.1 Normalize column names from the 41-column schema to the 31-column schema

The 41-column (local master) files use different column names. Apply this mapping before processing:

| Original 41-column name | Standard 31-column name | Notes |
| --- | --- | --- |
| Tdoc | TDoc | Difference in letter case. |
| Doc-type | Type | |
| Decision | TDoc Status | |
| Doc-for | For | |
| Replaces | Is revision of | Same meaning (earlier version). |
| Replaced-by | Revised to | Same meaning (later version). |
| CRnbr | CR | |
| CRrev | CR revision | |
| CRcat | CR category | |
| CRpack | TSG CR Pack | |
| WorkItem | Related WIs | |
| ReplyTo | Reply to | |
| ReplyIn | Reply in | |
| ContactID | Contact ID | |
| ReservationDate | Reservation date | |
| Available | Uploaded | Boolean to DateTime. Available=True supplies no date, so record null. |
| Agenda | Agenda item | Numeric, for example 5.2. |
| originalLS | Original LS | |
| Version-Current | Version | |

**Columns unique to the 41-column files (ignored)**:
- Done, Flag1~4, IsCurrent, Order-within-agenda-item, Report, Withdrawn, headerForInfo, footerForInfo, ogLSattachments, AvailabilityDate

**31-column fields absent from the 41-column schema**:
- Use null for Agenda item description, Agenda item sort order, and TDoc sort order within agenda item.

### 2.2 Normalize column names from 3GU format to the 31-column schema

The two 3GU-format files also use different names for some columns:

| Original 3GU name | Standard 31-column name | Notes |
| --- | --- | --- |
| Tdoc | TDoc | Difference in letter case. |
| Rel | Release | |
| Specification | Spec | |
| LS_To | To | |
| LS_Cc | Cc | |

### 2.3 Meeting mapping for 3GU files

| File name | TDoc range | Mapped meeting | Evidence |
| --- | --- | --- | --- |
| tdocList_3GU_format_MMexport_2025-09-05_15h05.xlsx | R5-253700~255421 | **RAN5#108** | Between #107 (through 253653) and #109 (starting at 255500). |
| tdocList_3GU_format_MMexport_2026-02-23_13h40.xlsx | R5-260001~261681 | **RAN5#110** | Between #109 (through 256994) and #111 (starting at 261700). |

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
| Tdoc | tdocNumber | `R5-NNNNNN` | R5-253700 |
| CR | tdocNumber | `R5-NNNNNN` | R5-240523 |
| LS | tdocNumber | `R5-NNNNNN` | R5-230015 |
| Meeting | meetingNumber | `RAN5#NNN` | RAN5#109 |
| Company | companyName | Normalized name | Samsung |
| Contact | contactId | (3GPP ID) | 12345 |
| WorkItem | workItemCode | Code | NR_UEConTest-Perf |
| AgendaItem | meetingNumber + agendaNumber | Composite key | RAN5#109-5.2 |
| Release | releaseName | `Rel-NN` | Rel-19 |
| Spec | specNumber | `NN.NNN[-N]` | 38.521-1 |
| WorkingGroup | wgName | Name | SA2 |

**RAN5 ID format**. TDoc IDs use **R5-NNNNNN (six digits)** and match `R5-\d{6}`.

---

## 6. Instance generation by class

### 6.1 Meeting

| Property | Source | Transformation |
| --- | --- | --- |
| meetingNumber | File name | Pattern `(?:RAN5\|R5)#(\d+)[-_]?(e)?` plus the explicit 3GU mappings. |
| canonicalMeetingNumber | meetingNumber | Remove `-e`. |
| meetingNumberInt | canonicalMeetingNumber | Extract the numeric portion (`\d+`). |
| workingGroup | Constant | "RAN5" |

**Four file-name patterns**:

| Pattern | Type | Files | Extraction method |
| --- | --- | --- | --- |
| `TDoc_List_Meeting_RAN5#N.xlsx` | Standard | 25 | `RAN5#(\d+)` |
| `TdocList_master_local_R5#N[-_]...xlsx` | Local master | 8 | `R5#(\d+)` |
| `TDoc_List_TSGR5_N_{venue}.xlsx` | FTP directory name | 3 | `TSGR5_+(\d+)`. Some names contain more than one underscore, for example `TSGR5__111_Dalian`. |
| `tdocList_3GU_format_MMexport_*.xlsx` | 3GU | 2 | Map the export date: 2025-09-05 to #108 and 2026-02-23 to #110. |

**Normalization**. There are no bis variants, so remove only the `-e` suffix.

### 6.2 Release

| Property | Source | Transformation |
| --- | --- | --- |
| releaseName | Release column | Filter for the "Rel-" prefix. Exclude invalid values such as "-" and "R1997". |

### 6.3 Company

| Property | Source | Transformation |
| --- | --- | --- |
| companyName | Source | Split on commas, trim each value, and apply the normalization dictionary. |
| aliases | Normalization dictionary | Normalize aliases according to the rules in §9. |

### 6.4 Contact

| Property | Source | Transformation |
| --- | --- | --- |
| contactName | Contact | Use as recorded. |
| contactId | Contact ID (or ContactID in the 41-column schema) | Use as recorded. |

### 6.5 WorkItem

| Property | Source | Transformation |
| --- | --- | --- |
| workItemCode | Related WIs (or WorkItem in the 41-column schema) | Split on commas and trim each value. |

### 6.6 AgendaItem

| Property | Source | Transformation |
| --- | --- | --- |
| agendaNumber | Agenda item (or Agenda in the 41-column schema) | Use as recorded. |
| agendaDescription | Agenda item description | Use as recorded, or null for the 41-column schema. |

**Composite key**. `{meetingNumber}-{agendaNumber}`

### 6.7 Spec

| Property | Source | Transformation |
| --- | --- | --- |
| specNumber | Spec column (or 3GU Specification) | Use as recorded (for example, 38.521-1 or 38.533). |
| specVersion | Version column (or Version-Current in the 41-column schema) | Use as recorded. |
| specTitle | External or generated at runtime | Title mapping for the 38.5xx series. |

### 6.8 WorkingGroup

| Property | Source | Transformation |
| --- | --- | --- |
| wgName | To and Cc columns (or 3GU LS_To and LS_Cc) | Split on commas and map to standard WG names. |

### 6.9 General Tdoc

**Generation condition**. Type is neither CR nor LS.

| Property | Source | Transformation |
| --- | --- | --- |
| tdocNumber | TDoc (or Tdoc in the 41-column and 3GU formats) | **Validate against `R5-\d{6}`.** |
| title | Title | Use as recorded. |
| abstract | Abstract | Use as recorded. Blank is allowed. |
| type | Type (or Doc-type in the 41-column schema) | Map to the enum. |
| status | TDoc Status (or Decision in the 41-column schema) | Map to the enum. |
| for | For (or Doc-for in the 41-column schema) | Map to the enum. Normalize "discussion" to "Discussion". |
| reservationDate | Reservation date (or ReservationDate in the 41-column schema) | Convert to DateTime. |
| uploadedDate | Uploaded | Convert to DateTime. Use null for the Boolean Available field in the 41-column schema. |
| secretaryRemarks | Secretary Remarks | Use as recorded. Blank is allowed. |

**Object Property**:

| Relationship | Source | Target | Transformation |
| --- | --- | --- | --- |
| submittedBy | Source | Company | Split on commas and MERGE each Company. |
| hasContact | Contact | Contact | Match by Contact ID. |
| relatedTo | Related WIs | WorkItem | Split on commas and MERGE each WorkItem. |
| belongsTo | Agenda item | AgendaItem | Match by agendaNumber. |
| targetRelease | Release | Release | Match by releaseName, excluding "-" and null. |
| presentedAt | File name | Meeting | Match by meetingNumber. |
| isRevisionOf | Is revision of (or Replaces in the 41-column schema) | Tdoc | Reference by tdocNumber. |
| revisedTo | Revised to (or Replaced-by in the 41-column schema) | Tdoc | Reference by tdocNumber. |
| replyTo | Reply to (or ReplyTo in the 41-column schema) | Tdoc | Reference by tdocNumber. |
| replyIn | Reply in (or ReplyIn in the 41-column schema) | Tdoc | Reference by tdocNumber. |

### 6.10 CR (subclass of Tdoc)

**Generation condition**. Type is 'CR', 'draftCR', or 'pCR'.

**Additional properties** beyond those inherited from Tdoc:

| Property | Source | Transformation |
| --- | --- | --- |
| crNumber | CR (or CRnbr in the 41-column schema) | Use as recorded. Null for draftCR and pCR. |
| crCategory | CR category (or CRcat in the 41-column schema) | Keep F/A/B/D as recorded. |
| crRevision | CR revision (or CRrev in the 41-column schema) | Convert to a string. Blank is allowed. |
| clausesAffected | Clauses Affected (36 columns only) | Use as recorded. Null for the 31- and 41-column schemas. |
| tsgCRPack | TSG CR Pack (or CRpack in the 41-column schema) | Use as recorded. |
| affectsUICC | UICC (36 columns only) | Convert to Boolean. |
| affectsME | ME (36 columns only) | Convert to Boolean. |
| affectsRAN | RAN (36 columns only) | Convert to Boolean. |
| affectsCN | CN (36 columns only) | Convert to Boolean. |

**Additional object property**:

| Relationship | Source | Target | Transformation |
| --- | --- | --- | --- |
| modifies | Spec (or 3GU Specification) | Spec | Match by specNumber. |

### 6.11 LS (subclass of Tdoc)

**Generation condition**. Type is 'LS out' or 'LS in'.

**Additional properties** beyond those inherited from Tdoc:

| Property | Source | Transformation |
| --- | --- | --- |
| direction | Extracted from Type | Map 'LS out' to 'out' and 'LS in' to 'in'. |

**Additional object properties**:

| Relationship | Source | Target | Transformation |
| --- | --- | --- | --- |
| sentTo | To (or 3GU LS_To) | WorkingGroup | Split on commas and MERGE each working group. |
| ccTo | Cc (or 3GU LS_Cc) | WorkingGroup | Split on commas and MERGE each working group. |
| originalLS | Original LS (or originalLS in the 41-column schema) | Tdoc | Reference by tdocNumber. |
| originatedFrom | WG prefix extracted from Original LS | WorkingGroup | Map the prefix to the WG name (for example, S2- to SA2 or C1- to CT1). |

---

## 7. Data transformation rules

### 7.1 Fields with multiple values

| Column | Delimiter | Handling |
| --- | --- | --- |
| Source | `,` | Separate Company reference for each value. |
| Related WIs | `,` | Separate WorkItem reference for each value. |
| To / LS_To | `,` | Separate WorkingGroup reference for each value. |
| Cc / LS_Cc | `,` | Separate WorkingGroup reference for each value. |

### 7.2 Type conversion

| Column | Input type | Output type | Rule |
| --- | --- | --- | --- |
| Reservation date | String | DateTime | Parse as ISO 8601. |
| Uploaded | String | DateTime | Parse as ISO 8601. |
| UICC/ME/RAN/CN | String/Boolean | Boolean or absent | Map Yes/True/1/y to true and No/False/0/n to false, ignoring letter case. Blank and unrecognized values are omitted. |
| CR revision | String/Number | String | Convert all values to strings. |
| Available in the 41-column schema | Boolean | — | No equivalent DateTime, so uploadedDate is null. |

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
| isRevisionOf/revisedTo | Validate against `R5-\d{6}`. If the target is absent from the dataset, omit the relationship. |
| replyTo/replyIn | Apply the same rule. |

### 8.2 External references to documents from other WGs

| Relationship | Handling |
| --- | --- |
| originalLS | Extract only the WorkingGroup prefix from other WGs' document numbers (for example, S2- and C1-). Do not create a Tdoc instance. |

---

## 9. Company normalization

### 9.1 Cases to normalize

| Issue | Example | Frequency |
| --- | --- | --- |
| Letter case | samsung / Samsung / SAMSUNG | Frequent |
| Abbreviation or full name | HW / Huawei | Frequent |
| Compound value | "Huawei, HiSilicon" | Observed |
| Role mixed with the name | "Moderator (Samsung)" | Possible |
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
[4. Apply the alias dictionary] → Combine abbreviations and variants (built-in aliases plus an optional supplementary RAN1 map, as explained below)
    │
    ▼
[5. Filter by contribution count] → Keep Company instances that meet the configured threshold
    │
    ▼
[Company instance]
```

**Reproducibility of step [4]**. This step uses regular expressions, built-in aliases, an optional RAN1 alias map (`company_aliases_significant.json`) when that file is available, and
the normalization rules in `01_company_normalization.py`. The same Source values, optional alias input, and normalization rules produce the same
companyName and aliases values. Keep these inputs and rules unchanged when rerunning Phase 10 idempotently (scenario A-2 in `phase-10/design-spec/new_meeting_update.md`). Changes to aliases change the output,
so version the alias rules with the code in Git.

Set the minimum contribution count with `01_company_normalization.py --min-company-tdocs`. The default is 10; use 1 for a small verification run. Use the resulting company dictionary for both node and relationship generation.

### 9.3 Normalization dictionary format

```json
{
  "Samsung": ["Samsung", "Samsung Electronics", "SEC"],
  "Huawei": ["Huawei", "HW", "Huawei Technologies", "HiSilicon"],
  "ZTE": ["ZTE", "ZTE Corporation"],
  "Rohde & Schwarz": ["Rohde & Schwarz", "R&S"],
  "Keysight Technologies": ["Keysight Technologies", "Keysight"]
}
```

**RAN5 Source column characteristics**:
- Compound Source values occur when companies submit jointly.
- Some Contact values are blank.

---

## 10. Illustrative instances

The values below are illustrative and show the field structure. To verify a real document's submitter, meeting outcome, or CR Pack, check the corresponding row in the downloaded original.

### 10.1 Meeting example

```json
{
  "@type": "Meeting",
  "meetingNumber": "RAN5#109",
  "canonicalMeetingNumber": "RAN5#109",
  "meetingNumberInt": 109,
  "workingGroup": "RAN5"
}
```

### 10.2 Tdoc example (discussion)

```json
{
  "@type": "Tdoc",
  "tdocNumber": "R5-253700",
  "title": "Discussion on UE conformance test case",
  "type": "discussion",
  "status": "noted",
  "for": "Discussion",
  "presentedAt": "RAN5#108",
  "submittedBy": ["Samsung"],
  "relatedTo": ["NR_UEConTest-Perf"],
  "belongsTo": "RAN5#108-5.2"
}
```

### 10.3 CR example

```json
{
  "@type": "CR",
  "tdocNumber": "R5-240523",
  "title": "Correction to NR RRM test case 8.1.4.1",
  "type": "CR",
  "status": "agreed",
  "crNumber": "0693",
  "crCategory": "F",
  "modifies": "38.533",
  "tsgCRPack": "RP-250401",
  "presentedAt": "RAN5#109"
}
```

### 10.4 LS example

```json
{
  "@type": "LS",
  "tdocNumber": "R5-230015",
  "title": "LS on NR conformance testing scope",
  "type": "LS out",
  "direction": "out",
  "sentTo": ["SA2", "CT1"],
  "ccTo": ["RAN"],
  "presentedAt": "RAN5#100"
}
```

---

## 11. Validation rules

### 11.1 Integrity checks

| Rule | Description |
| --- | --- |
| tdocNumber uniqueness | Each tdocNumber may appear only once. |
| ID pattern | R5-\d{6} (six digits). |
| Referential integrity | The target of isRevisionOf or revisedTo must exist. |
| Type consistency | A CR must have type ∈ {CR, draftCR, pCR}. |

### 11.2 Count checks

| Item | Expected | Verification method |
| --- | --- | --- |
| Total TDocs | [P1-V01] | Count after deduplication. |
| Number of CRs | [P1-V02] | Filter by type and count. |
| Number of LSs | [P1-V03] | Filter by type and count. |
| Number of meetings | [P1-V04] | Deduplicate file names and count. |
| Total Neo4j nodes | [P1-V12] | Run `MATCH (n) RETURN count(n)` after loading. |
| Total Neo4j relationships | [P1-V13] | Run `MATCH ()-[r]->() RETURN count(r)` after loading. |
| CQ passes | [P1-V14] | Run the entire CQ dataset and count the passes. |
| Meetings linked to TDocs | [P1-V15] | Divide the number of meetings linked to a Tdoc by `PRESENTED_AT` by the total number of meetings. |

---

## 12. Summary

### 12.1 Instance generation

| Class | ID property | Data source | Main transformation |
| --- | --- | --- | --- |
| Meeting | meetingNumber | File name (four patterns in Step 7 §6.1) | Remove `-e` and apply the explicit 3GU mappings. |
| Company | companyName | Source | Split on commas and normalize with the alias dictionary. |
| Tdoc | tdocNumber | TDoc | Apply the **R5-\d{6}** pattern. |
| CR | tdocNumber | TDoc and CR columns | Add CR properties. |
| LS | tdocNumber | TDoc + To/Cc/Original LS | Extract direction and map working groups. |

### 12.2 Key RAN5 characteristics

| Item | Value | Effect |
| --- | --- | --- |
| TDoc ID | Six digits | Regular expression `R5-\d{6}`. |
| Schemas | 31, 36, and 41 columns | Column names must be normalized for 41-column files. |
| 3GU files | Two (#108 and #110) | Explicit meeting number mapping. |
| bis normalization | None | Simpler normalization. |
| CR share | Most records | CR processing performance matters. |
| Compound Source values | Present | Split on commas and normalize with the alias dictionary. |
| Blank Contact values | Some | hasContact accepts 0..*. |
| For normalization | discussion to Discussion | Normalize letter case. |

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

## Appendix A: Observations from the local build

> Neo4j counts came from RAN5 Neo4j (7691), and file counts came from `ontology/input/tsg/RAN/formal/meetings/RAN5/TDoc_List/`. Neo4j contains nodes added after Phase 1, so the counts can differ from the Phase 1 JSON-LD output. The notes give both values where applicable.

| ID | Item | Value | Notes |
| --- | --- | --- | --- |
| P1-V01 | Total TDocs (deduplicated) | 65,375 | Neo4j Tdoc nodes, all with tdocNumber. This matches 8,750 Tdoc + 56,087 CR + 538 LS in Phase 1 JSON-LD. |
| P1-V02 | CR count | 56,087 | Neo4j nodes with both Tdoc and CR labels. This matches 54,094 CR + 1,959 pCR + 34 draftCR in Phase 1 JSON-LD. Excludes CR nodes created only by Phase 4 ([P1-V16]). |
| P1-V03 | LS count | 538 | 354 LS in + 184 LS out. Neo4j and Phase 1 JSON-LD agree. |
| P1-V04 | Meeting count | 37 | RAN5#76 through #112. There are 38 files because #98 has two lists. Neo4j and JSON-LD agree. |
| P1-V05 | Company count | 188 | At least ten contributions after normalization. Neo4j and JSON-LD agree. |
| P1-V06 | Contact count | 327 | Neo4j and JSON-LD agree. |
| P1-V07 | WorkItem count | 407 | Neo4j and JSON-LD agree. |
| P1-V08 | AgendaItem count | 9,248 | Neo4j count. Phase 1 JSON-LD has 9,246 (grouped by meeting and agendaNumber), and the difference is two `phase-2-backfill` nodes. There are 1,774 distinct agendaNumber values irrespective of meeting. |
| P1-V09 | Release count | 13 | Rel-8 and Rel-10 through Rel-21 (no Rel-9). Neo4j and JSON-LD agree. |
| P1-V10 | Spec count | 169 | Neo4j count. Phase 1 JSON-LD has 77. Neo4j has 93 Spec hubs (`specRelease IS NULL`), consisting of 77 from JSON-LD and 16 dynamically added in Phase 4 ([P4-V04]). The remaining 76 are release-key variants. |
| P1-V11 | WorkingGroup count | 152 | Neo4j and JSON-LD agree. |
| P1-V12 | Total Neo4j nodes | 247,121 | Measured count including nodes added to the same DB after Phase 1. |
| P1-V13 | Total Neo4j relationships | 1,488,988 | Measured count. |
| P1-V14 | Passing CQs | 25/25 | `logs/tsg/RAN/formal/RAN5/phase-1/cq_cypher_results.json`. The dataset CQs differ from those in Step 1 §3 (see A.2). |
| P1-V15 | Meetings linked to TDocs | 37/37 | Divide the number of meetings linked to a Tdoc through `PRESENTED_AT` by the total number of meetings. |
| P1-V16 | CR nodes created only by Phase 4 | 3,585 | CR-only nodes without the Tdoc label, with `_createdBy='phase-4-backfill'`. These CRs do not appear in the Phase 1 TDoc list. See the Phase 4 README. |

### A.2 Validation dataset CQs and design CQs

The 25 CQs in Step 1 §3 inform the ontology design. The validation dataset (`logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json`) contains 25 CQs with different numbers and questions. The table shows what the dataset queries test and the closest design CQs.

| Dataset group | Questions | Queries | Closest design CQs |
| --- | --- | --- | --- |
| CQ1 | 5 | List TDocs for one meeting, show one TDoc or CR in detail, find meetings with many TDocs, and list one company's TDocs. | 1-3 (without a meeting filter) and 2-4 |
| CQ2 | 3 | Count Rel-18 TDocs, find CRs that modify 38.533, and rank the top five WorkItems by TDoc count. | 1-4 and 2-4 |
| CQ3 | 3 | Count TDocs by agenda and type and rank the top ten companies by CR count. | Closest to 3-3, but without a WorkItem filter |
| CQ4 | 2 | Trace the revision chain and find SENT_TO links for LSs. | 2-1 and 2-2 |
| CQ5 | 5 | Count nodes by label and TDocs by meeting, measure SUBMITTED_BY coverage, and count by Release and Spec. | None (load checks) |
| CQ6 | 5 | Count TDocs in one meeting, count Meeting, LS, and Contact instances, and count Tdocs and CRs. | None (count checks) |
| CQ7 | 2 | Count AgendaItem and WorkItem instances. | None (count checks) |

The dataset has no queries corresponding to design CQs 1-1, 1-2, 1-5 through 1-9, 2-3, 2-5 through 2-7, 3-1, 3-2, 3-4 through 3-6, or 4-1 through 4-3. A 25/25 PASS means the dataset queries met their row-count thresholds in the knowledge graph at the time. It does not establish that the graph can answer all design CQs. For decision criteria and query limits, see CQ validation in `step2_database.md`.
