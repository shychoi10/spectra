# Phase 1: Model TDoc relationships for standards engineers (Tdoc_list)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md)

## Step 1: Define domain and scope

> Method in practice: define the domain, intended use, questions, users and maintainers first.

Method reference: [Ontology Development 101 (Noy and McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). The designs below apply this method to the SPECTRA data model.

---

## 1. Answers to the Starting Questions

### 1.1 What is the domain?

**3GPP RAN1 meeting document (TDoc) metadata and relationships**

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
| **Phase-1** | **Tdoc_list (Excel)** | [P1-V05] |

---

## 2. Scope

### 2.1 Included

| Include | Exclude |
| --- | --- |
| TDoc metadata | TS and TR bodies |
| TDoc relationships (revisions and LSs) | Full text of final minutes (Phase 2) |
| Meeting information | RAN4 and RAN5 data |
| Company information | |
| Work Item / Agenda Item |  |
| Release information | |

---

## 3. Competency Questions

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

*Use the numeric `meetingNumberInt` for descending meeting number order. String sorting incorrectly places #99 before #122.*

### 4.2 Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List lookup | 10 | 1-1 ~ 1-5, 1-9, 2-1 ~ 2-3, 2-6 ~ 2-7, 3-1 ~ 3-2, 3-5, 4-1, 4-3 |
| Single lookup | 1 | 1-6 ~ 1-8, 2-4 ~ 2-5 |
| Aggregation and rankings | 10 | 3-3 ~ 3-4, 3-6, 4-2 |

*The query can override the default limit.*

---

## 5. Validate CQ coverage against TDoc metadata

| # | Competency Question | Required data | Column available | Answerable | How |
| --- | --- | --- | --- | --- | --- |
| **CQ1. TDoc lookup** | | | | | |
| 1-1 | Which TDocs concern a given Work Item at a meeting? | Meeting, Related WIs | ✅ | ✅ | Add Meeting in Step 4 and derive its value from the filename. |
| 1-2 | Which TDocs concern a given agenda item at a meeting? | Meeting, Agenda item | ✅ | ✅ | Add Meeting in Step 4 and derive its value from the filename. |
| 1-3 | Which TDocs did a given company submit at a meeting? | Meeting, Source | ✅ | ✅ | Add Meeting in Step 4 and derive its value from the filename. |
| 1-4 | Which TDocs were discussed for a given release? | Release | ✅ | ✅ | - |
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
| 2-5 | What are the category and affected scope of a given CR? | CR category, Clauses Affected | ✅ | ✅ | - |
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

### 6.2 Conclusion

The input data covers all CQs. CQ 4-1 needs data from multiple meetings, which the ontology is designed to support.

---

## Step 2: Consider reusing existing ontologies

> Method in practice: identify concepts to reuse and decide what this project needs to extend.

---

## 1. Design scope

| Candidate | Result |
| --- | --- |
| 3GPP TDoc model | Define document, meeting, revision and LS relationships from Tdoc_list. |
| General-purpose ontologies | Consider Dublin Core, FOAF and SKOS concepts for reuse. |

**Use established document and organization concepts while modeling the specific fields and relationships in Tdoc_list.**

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
| CR fields | CR, CR category, Clauses Affected |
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
| Files | Tdoc_list Excel (`ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/`; meeting count in [P1-V02]) |
| Scope | [P1-V05] |

---

## 3. Terms

### 3.1 Class candidates

| Term | Data source | Can it be populated? | Notes |
| --- | --- | --- | --- |
| Tdoc | TDoc column | Yes | Superclass |
| CR | Type column (CR, draftCR, pCR) | Yes | Subclass of Tdoc |
| LS | Type column (LS in, LS out) | Yes | Subclass of Tdoc |
| Meeting | Derived from the filename | Yes | See [P1-V02] |
| Company | Source column | Yes | Requires parsing and normalization |
| Contact | Contact column | Yes | |
| WorkItem | Related WIs column | Yes | Requires parsing |
| AgendaItem | Agenda item column | Yes | |
| Release | Release column | Yes | |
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
| crCategory | CR category | CR | ✅ |
| clausesAffected | Clauses Affected | CR | ✅ |
| tsgCRPack | TSG CR Pack | CR | ✅ |
| crRevision | CR revision | CR | ✅ |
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
| meetingNumber | Filename | Meeting | Yes |
| canonicalMeetingNumber | Normalized from meetingNumber | Meeting | Yes |
| meetingNumberInt | Derived from canonicalMeetingNumber | Meeting | Yes |
| workingGroup | Filename | Meeting | Yes |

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

---

## 5. Columns that need parsing

| Column | Reason | Example |
| --- | --- | --- |
| Source | Multiple values | "Example Systems, Demo Networks" yields two Company instances |
| Related WIs | Multiple values | "NR_MIMO_Ph5-Core, NR_duplex" yields two WorkItem instances |
| To | Multiple values | "RAN1, RAN4" yields two WorkingGroup instances |
| Cc | Multiple values | "RAN, RAN1, SA2" yields three WorkingGroup instances |

---

## Step 4: Define classes and hierarchies

> Method in practice: define classes and their hierarchy. Check that every subclass fits its superclass.
> A subclass inherits its superclass's characteristics and may add a property or constrain a value.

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
| Additional properties | Yes | crNumber, crCategory, clausesAffected, tsgCRPack, crRevision, affectsUICC, affectsME, affectsRAN, affectsCN |
| Distinct relationship | Yes | modifies → Spec |
| Applicable Type values | — | 'CR', 'draftCR', 'pCR' |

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
| CR | CR | - |
| draftCR | CR | crNumber is null |
| pCR | CR | crNumber is null |
| LS out | LS | direction = 'out' |
| LS in | LS | direction = 'in' |
| discussion | Tdoc | type = 'discussion' |
| other | Tdoc | type = 'other' |
| report | Tdoc | type = 'report' |
| agenda | Tdoc | type = 'agenda' |
| Work Plan | Tdoc | type = 'Work Plan' |
| draft TR | Tdoc | type = 'draft TR' |
| draft TS | Tdoc | type = 'draft TS' |
| response | Tdoc | type = 'response' |
| WID new | Tdoc | type = 'WID new' |
| SID new | Tdoc | type = 'SID new' |
| WI summary | Tdoc | type = 'WI summary' |

---

## 7. Distribution of instances by class

See [P1-V01] for the total TDoc count.

| Class | Classification criterion |
| --- | --- |
| Tdoc directly | Type is discussion, other or another unclassified value |
| CR | Type is CR, draftCR or pCR |
| LS | Type is LS out or LS in |

---

## 8. Terms represented without classes

| Term | Reason | Representation |
| --- | --- | --- |
| tdocNumber, title, status and similar terms | Attribute values | Data properties in Step 5 |
| submittedBy, relatedTo and similar terms | Relationships | Object properties in Step 5 |
| draftCR, pCR | Same structure as CR | Distinguished by the type property |

---

## Step 5: Define properties (slots)

> Method in practice: define the attributes of each class and its relationships to other entities as properties.
> Attach a property to the most general class whose instances share it.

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
| tdocNumber | String | TDoc | Unique TDoc ID (e.g., R1-2500001), following R1-YYNNNNN |
| title | String | Title | Short title describing the TDoc |
| abstract | String | Abstract | Detailed summary of the TDoc. Often empty. |
| type | String (Enum) | Type | TDoc type |
| status | String (Enum) | TDoc Status | Outcome recorded at the meeting |
| for | String (Enum) | For | Purpose or intended use of the TDoc |
| reservationDate | DateTime | Reservation date | Time when the TDoc number was reserved |
| uploadedDate | DateTime | Uploaded | Time when the TDoc file was uploaded |
| secretaryRemarks | String | Secretary Remarks | Meeting secretary's note (e.g., "Example meeting note") |

---

## 4. CR properties inherited from Tdoc and added here

### 4.1 Additional object property

| Property | Range | Data source | Description |
| --- | --- | --- | --- |
| modifies | Spec | Spec | Specification targeted by the CR (e.g., 38.212) |

### 4.2 Additional data properties

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| crNumber | String | CR | Official CR number (e.g., 0693). A draftCR has no official number. |
| crCategory | String (Enum) | CR category | CR category |
| clausesAffected | String | Clauses Affected | Specification clauses affected by the CR (e.g., "5.3.1, 5.3.2") |
| tsgCRPack | String | TSG CR Pack | CR Pack number submitted to the TSG (e.g., RP-250233) |
| crRevision | String | CR revision | CR revision number (1–9), where available |
| affectsUICC | Boolean | UICC | Whether the CR affects the Universal Integrated Circuit Card (UICC) |
| affectsME | Boolean | ME | Whether the CR affects Mobile Equipment (ME) |
| affectsRAN | Boolean | RAN | Whether the CR affects the Radio Access Network (RAN) |
| affectsCN | Boolean | CN | Whether the CR affects the Core Network (CN) |

---

## 5. LS properties inherited from Tdoc and added here

### 5.1 Additional object properties

| Property | Range | Data source | Description |
| --- | --- | --- | --- |
| sentTo | WorkingGroup | To | Intended LS recipients (e.g., RAN1 and RAN4). Multiple groups are allowed. |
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
| meetingNumber | String | Filename | Meeting number as recorded (e.g., RAN1#120 or RAN1#101-e) |
| canonicalMeetingNumber | String | Normalized from meetingNumber | Canonical meeting number with the `-e` suffix removed |
| meetingNumberInt | Integer | Derived from canonicalMeetingNumber | Numeric key used for CQ result sorting |
| workingGroup | String | Filename | Working group hosting the meeting (e.g., RAN1) |

**Meeting ID normalization**

| Original | canonicalMeetingNumber | meetingNumberInt | Description |
| --- | --- | --- | --- |
| RAN1#101-e | RAN1#101 | 101 | Remove the e-meeting suffix. |
| RAN1#112bis-e | RAN1#112bis | 112 | Remove the e-meeting suffix and keep bis. |
| RAN1#120 | RAN1#120 | 120 | Unchanged |

### 6.2 Company

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| companyName | String | Parsed from Source | Canonical name of a company or organization (e.g., Example Systems) |
| aliases | List<String> | company_aliases.json | Variants found in the normalization dictionary (e.g., ["Example Systems Inc.", "ESI"]) |

### 6.3 Contact

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| contactName | String | Contact | Contact person's name (e.g., Example Contact) |
| contactId | String | Contact ID | Unique contact ID in the 3GPP system (e.g., 99999, illustrative) |

### 6.4 WorkItem

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| workItemCode | String | Parsed from Related WIs | Work item code (e.g., NR_MIMO_Ph5-Core) |

### 6.5 AgendaItem

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| agendaNumber | String | Agenda item | Hierarchical agenda item number (e.g., 9.1 or 9.1.1) |
| agendaDescription | String | Agenda item description | Description of the agenda item (e.g., "Example agenda topic") |

### 6.6 Release

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| releaseName | String | Release | 3GPP release name (e.g., Rel-18 or Rel-19) |

### 6.7 Spec

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| specNumber | String | Spec | Specification number (e.g., 38.212 or 38.214) |
| specVersion | String | Version | Specification version (e.g., 18.5.0) |
| specTitle | String | External data or dynamic generation | Specification title (e.g., "Example specification title") |

### 6.8 WorkingGroup

| Property | Type | Data source | Description |
| --- | --- | --- | --- |
| wgName | String | Parsed from To and Cc | Working group name (e.g., RAN1, RAN2 or SA2) |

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

Required and single-valued entries in this table describe the original Phase 1 observations and generation rules. In the combined ontology, `presentedAt` is a non-functional relationship with cardinality 0..* so it can represent items brought up again. See the functional property summary in Step 6 §10.

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| submittedBy | Tdoc | Company | 0..* | No | Some records across the period had no Source value ([P1-V03]). |
| hasContact | Tdoc | Contact | 1 | Yes | Every TDoc in the original input had one contact. |
| relatedTo | Tdoc | WorkItem | 0..* | No | Some TDocs have no Related WIs, others have several. |
| belongsTo | Tdoc | AgendaItem | 1 | Yes | Every TDoc in the original input had an Agenda item. |
| targetRelease | Tdoc | Release | 0..1 | No | A TDoc may target a single release or leave it unspecified. |
| presentedAt | Tdoc | Meeting | 1 | Yes | The original input assigns each TDoc to one meeting. |
| isRevisionOf | Tdoc | Tdoc | 0..1 | No | The first version has no predecessor. |
| revisedTo | Tdoc | Tdoc | 0..* | No | A TDoc may lead to multiple later revisions. |
| replyTo | Tdoc | Tdoc | 0..* | No | One TDoc can reply to several documents. |
| replyIn | Tdoc | Tdoc | 0..* | No | Multiple working groups can reply. |

---

### 3.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| tdocNumber | Tdoc | String | 1 | Yes | Unique identifier of a TDoc |
| title | Tdoc | String | 1 | Yes | Every TDoc in the original input had a title. |
| abstract | Tdoc | String | 0..1 | No | Empty in most records |
| type | Tdoc | String (Enum) | 1 | Yes | Every TDoc in the original input had a type. |
| status | Tdoc | String (Enum) | 1 | Yes | Every TDoc in the original input had a status. |
| for | Tdoc | String (Enum) | 0..1 | No | The For value is absent on some TDocs, mostly LSs. |
| reservationDate | Tdoc | DateTime | 1 | Yes | Every TDoc in the original input recorded a reservation date. |
| uploadedDate | Tdoc | DateTime | 0..1 | No | Missing for a document that was not uploaded. |
| secretaryRemarks | Tdoc | String | 0..1 | No | Present when the meeting secretary added a note. |

---

## 4. Constraints on additional CR properties

### 4.1 Object Property

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| modifies | CR | Spec | 0..* | No | All observed RAN1 CRs and draftCRs named one Spec. The ontology allows multiple values on tdoc:modifies. |

### 4.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| crNumber | CR | String | 0..1 | No | A draftCR has not been assigned a CR number. |
| crCategory | CR | String (Enum) | 0..1 | No | Some CRs are uncategorized. |
| clausesAffected | CR | String | 0..1 | No | Present when affected clauses are specified. |
| tsgCRPack | CR | String | 0..1 | No | Present on approved CRs. |
| crRevision | CR | String | 0..1 | No | Present when the CR has a revision number. |
| affectsUICC | CR | Boolean | 0..1 | No | Present only when specified. |
| affectsME | CR | Boolean | 0..1 | No | Present only when specified. |
| affectsRAN | CR | Boolean | 0..1 | No | Present only when specified. |
| affectsCN | CR | Boolean | 0..1 | No | Present only when specified. |

---

## 5. Constraints on additional LS properties

### 5.1 Object Property

| Property | Domain | Range | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| sentTo | LS | WorkingGroup | 0..* | No | Some records lacked To in Tdoc_list ([P1-V04]). Check the original LS independently to confirm recipients. |
| ccTo | LS | WorkingGroup | 0..* | No | Copy recipients are optional. |
| originalLS | LS | Tdoc | 0..* | No | An incoming LS may list several originals. An outgoing LS does not have an originalLS value. |
| originatedFrom | LS | WorkingGroup | 0..1 | No | Applies to incoming LSs. Derive the sending group from the original LS number. |

---

### 5.2 Data Property

| Property | Domain | Type | Cardinality | Required | Basis |
| --- | --- | --- | --- | --- | --- |
| direction | LS | String (Enum) | 1 | Yes | Derive direction (in or out) from Type on every LS. |

---

## 6. Constraints for other classes

### 6.1 Meeting

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| meetingNumber | Meeting | String | 1 | Yes | Meeting number as recorded |
| canonicalMeetingNumber | Meeting | String | 1 | Yes | Generated normalized meeting number |
| meetingNumberInt | Meeting | Integer | 1 | Yes | Generated numeric sort key |
| workingGroup | Meeting | String | 1 | Yes | Host working group |

### 6.2 Company

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| companyName | Company | String | 1 | Yes | Unique company or organization name |
| aliases | Company | List<String> | 0..* | No | Alternative names from company_aliases.json |

### 6.3 Contact

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| contactName | Contact | String | 1 | Yes | Contact person's name |
| contactId | Contact | String | 1 | Yes | Unique contact ID in the 3GPP system |

### 6.4 WorkItem

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| workItemCode | WorkItem | String | 1 | Yes | Unique work item code |

### 6.5 AgendaItem

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| agendaNumber | AgendaItem | String | 1 | Yes | Hierarchical agenda item number |
| agendaDescription | AgendaItem | String | 1 | Yes | Agenda item description or title |

### 6.6 Release

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| releaseName | Release | String | 1 | Yes | Release name |

### 6.7 Spec

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| specNumber | Spec | String | 1 | Yes | Specification number (e.g., 38.212 or 38.214) |
| specVersion | Spec | String | 0..1 | No | Representative specification version (e.g., 18.5.0). Individual CRs can refer to other versions. |
| specTitle | Spec | String | 0..1 | No | Specification title (e.g., "Example specification title"), from external data or dynamic generation |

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
| other | Other document |
| draftCR | Draft Change Request |
| LS out | Outgoing Liaison Statement |
| CR | Official Change Request |
| LS in | Incoming Liaison Statement |
| draft TR | Draft Technical Report |
| report | Report |
| agenda | Meeting agenda |
| draft TS | Draft Technical Specification |
| Work Plan | Work plan |
| pCR | Proposed CR |
| response | Response document |
| WID new | New Work Item Description |
| SID new | New Study Item Description |
| WI summary | Work item summary |

### 8.2 status (decision status)

| Value | Meaning |
| --- | --- |
| not treated | Not addressed at the meeting |
| available | Received before the meeting |
| noted | Noted for reference |
| revised | Replaced by a revision |
| agreed | Agreed |
| withdrawn | Withdrawn by the submitter |
| not pursued | No longer being pursued |
| endorsed | Endorsed |
| approved | Formally approved |
| treated | Addressed |
| postponed | Deferred to the next meeting |
| reserved | Number assigned, document not yet submitted |
| merged | Merged with another document |
| not concluded | No conclusion reached |
| conditionally agreed | Agreed subject to conditions |

### 8.3 for (document purpose)

| Value | Meaning |
| --- | --- |
| Decision | Requests a decision |
| Discussion | Requests discussion |
| Agreement | Requests agreement |
| Approval | Requests approval |
| Endorsement | Requests endorsement |
| Information | Shares information |
| Presentation | For presentation |
| Action | Requests action |

### 8.4 direction (LS direction)

| Value | Meaning |
| --- | --- |
| out | Sent from this working group to another group |
| in | Received by this working group from another group |

### 8.5 crCategory (CR category)

| Value | Meaning |
| --- | --- |
| F | Correction |
| B | Addition of a backward-compatible feature |
| A | Mirror CR applying the same change to another release |
| D | Editorial change |
| C | Functional modification of a feature |
| E | Early implementation |

### 8.6 releaseName (release values)

| Value |
| --- |
| Rel-17 |
| Rel-18 |
| Rel-19 |
| Rel-16 |
| Rel-15 |
| Rel-14 |
| Rel-13 |
| Rel-20 |
| Rel-12 |
| Rel-9 |
| Rel-11 |
| Rel-10 |
| Rel-8 |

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
| CR | None. The model allows 0..* values for `modifies`. Validate whether the input supplies a value. |

*Source can be absent ([P1-V03]), so submittedBy is optional (see §3.1). To can be absent ([P1-V04]), so sentTo is optional (see §5.1).*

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

## Step 7: Instance generation specification

> Method in practice: create individual instances from the classes and properties, then verify the results with the questions already defined.

---

## 1. Purpose of Step 7

- Define **instance generation rules** using the classes, properties and constraints in Steps 4–6.
- **ID generation:** Patterns for instance identifiers.
- **Input mapping** shows how Tdoc_list fields become property values.
- **Illustrative instances** show the fields and relationships.

---

## 2. Data Source

| Item | Details |
| --- | --- |
| Files | Tdoc_list Excel (`ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/`; meeting count in [P1-V02]) |
| Scope | [P1-V05] |

---

## 3. Instance sources

| Class | Source |
| --- | --- |
| Meeting | Filename |
| Release | Release column |
| Company | Normalized Source column |
| Contact | Contact and Contact ID columns |
| WorkItem | Related WIs column |
| AgendaItem | Agenda item column |
| Spec | Spec column |
| WorkingGroup | To and Cc columns |
| General Tdoc | Type such as discussion or other |
| CR | Type is CR, draftCR or pCR |
| LS | Type is LS out or LS in |

---

## 4. Generation order

Generate referenced instances before the instances that point to them.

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
| Meeting | meetingNumber | `{WG}#{meeting}[-e]` | RAN1#120, RAN1#101-e |
| Release | releaseName | `Rel-{number}` | Rel-18, Rel-19 |
| Company | companyName | Normalized company name | Example Systems, Demo Networks |
| Contact | contactId | 3GPP system ID | 99999 (illustrative) |
| WorkItem | workItemCode | Work item code | NR_MIMO_Ph5-Core |
| AgendaItem | meetingNumber + agendaNumber | Composite key (current @id in §6.6) | 120-9.1 |
| Spec | specNumber | Specification number | 38.212, 38.214 |
| WorkingGroup | wgName | Working group name | RAN1, SA2 |
| Tdoc, CR, LS | tdocNumber | `R1-{YYNNNNN}` | R1-2500001 |

---

## 6. Instance generation by class

### 6.1 Meeting

| Item | Details |
| --- | --- |
| Source | Filename |
| ID | Original meetingNumber value |

| Property | Source | Transformation | Example |
| --- | --- | --- | --- |
| meetingNumber | Derived from the filename | Keep the source value unchanged | "RAN1#101-e" |
| canonicalMeetingNumber | meetingNumber | Remove the `-e` suffix | "RAN1#101" |
| meetingNumberInt | canonicalMeetingNumber | Extract only the digits after `#` | 101 |
| workingGroup | Derived from the filename | Use the part before `#` | "RAN1" |

### 6.2 Release

| Item | Details |
| --- | --- |
| Source | Distinct values in the Release column |
| ID | releaseName value |

| Property | Source | Example |
| --- | --- | --- |
| releaseName | Release column | "Rel-19" |

**Values observed in the design scope:** Rel-8, Rel-9, Rel-10, Rel-11, Rel-12, Rel-13, Rel-14, Rel-15, Rel-16, Rel-17, Rel-18, Rel-19, Rel-20

### 6.3 Company

| Item | Details |
| --- | --- |
| Source | Distinct values from Source after splitting on commas outside parentheses |
| ID | companyName |

| Property | Source | Example |
| --- | --- | --- |
| companyName | Extracted and normalized from Source | "Example Systems" |

### 6.4 Contact

| Item | Details |
| --- | --- |
| Source | Contact and Contact ID columns |
| ID | contactId value |

| Property | Source | Example |
| --- | --- | --- |
| contactName | Contact column | "Example Contact" |
| contactId | Contact ID column | "99999" |

### 6.5 WorkItem

| Item | Details |
| --- | --- |
| Source | Distinct comma-separated values in Related WIs |
| ID | workItemCode |

| Property | Source | Example |
| --- | --- | --- |
| workItemCode | Derived from Related WIs | "NR_MIMO_Ph5-Core" |

### 6.6 AgendaItem

| Item | Details |
| --- | --- |
| Source | Agenda item and Agenda item description columns |
| ID | Composite key using meetingNumber and agendaNumber |

| Property | Source | Example |
| --- | --- | --- |
| agendaNumber | Agenda item column | "9.1" |
| agendaDescription | Agenda item description column | "Example agenda topic" |

**Composite key:** `{meetingNumber}-{agendaNumber}`. The same agendaNumber may refer to different subjects at different meetings.

The current Phase 1 generator uses `tdoc:agenda/{meetingNumber}-{agendaNumber}` as the Agenda `@id`, removing `RAN1#` and a trailing `-e` or `_e` from the meeting part (e.g., `tdoc:agenda/120-9.1`). Meeting references follow a different `@id` rule.

### 6.7 Spec

| Item | Details |
| --- | --- |
| Source | Spec and Version columns |
| ID | specNumber |

| Property | Source | Example |
| --- | --- | --- |
| specNumber | Spec column | "38.212" |
| specVersion | Version column (optional) | "18.5.0" |

### 6.8 WorkingGroup

| Item | Details |
| --- | --- |
| Source | Distinct comma-separated values from To and Cc |
| ID | wgName |

| Property | Source | Example |
| --- | --- | --- |
| wgName | Derived from To and Cc | "RAN1" |

### 6.9 General Tdoc

| Item | Details |
| --- | --- |
| Condition | Type is discussion, other, report, agenda, Work Plan, draft TR, draft TS, response, WID new, SID new or WI summary |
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

**When submittedBy is missing**

| Condition | Treatment |
| --- | --- |
| Source value is empty | Omit the SUBMITTED_BY relationship |
| Affected scope | See [P1-V03] |
| Cause | The source Tdoc_list.xlsx has no Source value for the row |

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
| clausesAffected | Clauses Affected | ❌ |
| tsgCRPack | TSG CR Pack | ❌ |
| crRevision | CR revision | ❌ |
| affectsUICC | UICC | ❌ |
| affectsME | ME | ❌ |
| affectsRAN | RAN | ❌ |
| affectsCN | CN | ❌ |

**Additional object property mapping**

| Property | Source column | Target class | Required |
| --- | --- | --- | --- |
| modifies | Spec | Spec | ❌ (0..*) |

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

**When sentTo is missing**

| Condition | Treatment |
| --- | --- |
| To value is empty | Omit the SENT_TO relationship |
| Affected scope | See [P1-V04] |
| Meaning | The Tdoc_list row lacks recipient metadata. Confirm the recipient of the original transmission from the LS itself. |

## Naming conventions

| Layer | Rule | Example |
| --- | --- | --- |
| Design specification | camelCase | presentedAt, belongsTo |
| Neo4j property key | camelCase | `tdocNumber`, `reservationDate` |
| Neo4j relationship type | UPPER_SNAKE_CASE | `PRESENTED_AT`, `BELONGS_TO` |

Stored names follow property assignment and relationship creation in the [Phase 1 loader](../../../../../../../../scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/01_load_kg.py).
For example, `presentedAt` maps to the Neo4j relationship type `PRESENTED_AT`, while the property key `tdocNumber` stays in camelCase.

---

## 7. Data transformation rules

### 7.1 Fields with multiple values

| Column | Treatment | Result |
| --- | --- | --- |
| Source | Handle parentheses and roles as in §9.2, then split and trim whitespace. | References to multiple Companies |
| Related WIs | Split on commas and trim whitespace. | References to multiple WorkItems |
| To | Split on commas and trim whitespace. | References to multiple WorkingGroups |
| Cc | Split on commas and trim whitespace. | References to multiple WorkingGroups |

### 7.2 Type conversion

| Column | Input type | Output |
| --- | --- | --- |
| Spec | float (38.212) | String "38.212" |
| CR | float (693.0) | String "693" |
| Reservation date | String "M/D/YYYY H:MM:SS AM/PM" | ISO 8601 |
| Uploaded | Timestamp | ISO 8601 |
| UICC, ME, RAN, CN | Boolean | Unchanged |

### 7.3 Class selection

| Type value | Class |
| --- | --- |
| CR, draftCR, pCR | CR |
| LS out, LS in | LS |
| All others | Tdoc |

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
| Capitalization differences | demo networks, Demo Networks, DEMO NETWORKS |
| Name variants | Example Systems, Example Systems Inc. |
| Abbreviations | Sample Electronics, SE |
| Role prefixes | Moderator (Example Systems), Rapporteur (Demo Networks) |
| Commas inside parentheses | "Moderator (Example Systems, Inc.)" |
| Typos or punctuation | Demo Networks., Example Systems) |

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

### 9.3 Example normalization dictionary

```json
{
  "Example Systems": ["Example Systems", "Example Systems, Inc.", "ESI"],
  "Demo Networks": ["Demo Networks", "demo networks", "DEMO NETWORKS"],
  "Sample Electronics": ["Sample Electronics", "SE"],
  "The Example Lab": ["The Example Lab", "Example Lab"],
  "Example Mobile": ["Example Mobile", "Example Mobile Ltd."],
  "Demo Telecom": ["Demo Telecom", "Demo Telecom Inc."]
}

```

---

## 10. Illustrative instances

The JSON snippets illustrate the structure and use synthetic example values for titles, companies and contacts. Check input data and generated JSON-LD for actual values and the full shape emitted by the current generator.

### 10.1 Meeting example

```json
{
  "@type": "Meeting",
  "meetingNumber": "RAN1#120",
  "canonicalMeetingNumber": "RAN1#120",
  "meetingNumberInt": 120,
  "workingGroup": "RAN1"
}

```

### 10.2 Tdoc example

```json
{
  "@type": "Tdoc",
  "tdocNumber": "R1-2500001",
  "title": "Example technical discussion",
  "type": "discussion",
  "status": "noted",
  "for": "Discussion",
  "reservationDate": "2025-01-15T09:30:00Z",
  "submittedBy": [
    { "@id": "company:Example_Systems" }
  ],
  "hasContact": { "@id": "contact:99999" },
  "belongsTo": { "@id": "tdoc:agenda/120-9.1" },
  "presentedAt": { "@id": "meeting:RAN1#120" },
  "relatedTo": [
    { "@id": "workitem:NR_MIMO_Ph5-Core" }
  ],
  "targetRelease": { "@id": "release:Rel-19" }
}

```

### 10.3 CR example

```json
{
  "@type": "CR",
  "tdocNumber": "R1-2500088",
  "title": "Example change request",
  "type": "CR",
  "status": "agreed",
  "for": "Agreement",
  "crNumber": "0693",
  "crCategory": "F",
  "clausesAffected": "5.3.1, 5.3.2",
  "crRevision": "2",
  "modifies": { "@id": "spec:38.212" },
  "submittedBy": [
    { "@id": "company:Demo_Networks" }
  ],
  "hasContact": { "@id": "contact:99998" },
  "belongsTo": { "@id": "tdoc:agenda/120-8.1" },
  "presentedAt": { "@id": "meeting:RAN1#120" }
}

```

### 10.4 LS example

```json
{
  "@type": "LS",
  "tdocNumber": "R1-2500150",
  "title": "Example liaison statement",
  "type": "LS out",
  "status": "approved",
  "direction": "out",
  "sentTo": [
    { "@id": "wg:RAN2" },
    { "@id": "wg:RAN4" }
  ],
  "ccTo": [
    { "@id": "wg:SA2" }
  ],
  "submittedBy": [
    { "@id": "company:Sample_Electronics" }
  ],
  "hasContact": { "@id": "contact:99997" },
  "belongsTo": { "@id": "tdoc:agenda/120-8.5" },
  "presentedAt": { "@id": "meeting:RAN1#120" }
}

```

---

## 11. Validation rules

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
| Total TDoc count | Tdoc + CR + LS = [P1-V01] |
| Required properties | All present |

---

## 12. Summary

### 12.1 Instance generation

| Class | ID pattern | Data source |
| --- | --- | --- |
| Meeting | `{WG}#{meeting}[-e]` | Filename |
| Release | `Rel-{number}` | Release column |
| Company | Normalized company name | Source column |
| Contact | 3GPP ID | Contact ID column |
| WorkItem | Work item code | Related WIs column |
| AgendaItem | Composite of meeting number and agenda item number | Filename and Agenda item column |
| Spec | Specification number | Spec column |
| WorkingGroup | Working group name | To and Cc columns |
| Tdoc | `R1-{YYNNNNN}` | TDoc column |
| CR | `R1-{YYNNNNN}` | TDoc column (Type=CR/draftCR/pCR) |
| LS | `R1-{YYNNNNN}` | TDoc column (Type=LS in/out) |

### 12.2 Transformation summary

| Item | Rule |
| --- | --- |
| Multiple values | Parse each field into separate relationships. For Source, keep commas inside parentheses as described in §9.2. |
| Type conversion | float to String, DateTime to ISO 8601 |
| Class selection | Based on Type |
| Normalization | Apply the Company normalization dictionary. |

---

## 13. Design record

This document preserves the original Phase 1 design and baseline measurements. For current behavior, check the combined schema, generation and loading code, and validation output for the selected input.

---

## 14. Appendix ID conventions

SPECTRA maintains design specifications for Phases 1–11. Use these conventions to avoid conflicting IDs and duplicate cross-phase measurements.

### 14.1 ID format

`P{n}-V{number}`

| Part | Meaning | Example |
| --- | --- | --- |
| P{n} | Phase number | P1, P2, ... P11 |
| V | Variable | V |
| Number | Sequence from 01 without gaps | 01, 02, ... |

### 14.2 When a measurement gets a V-ID

Assign a V-ID only when a measurement meets all three criteria.

| Condition | Description |
| --- | --- |
| Variable | The value changes as data is added. |
| Essential | It is necessary to compare the design with the implementation. |
| Non-obvious | Its value cannot be counted directly from a list or table in the document. |

When introducing baseline measurements, use a V-ID only when all three criteria are met. For fixed design quantities such as class or object property counts, use the lists, tables or implementation code. Preserve historical measurements and their run conditions. Follow the [numeric update policy in the documentation writing process](../../../../../../common/process/docs_writing_process.md#updating-reported-figures) when updating counts.

### 14.3 Cross-phase references

- Each phase appendix assigns V-IDs only to measurements that phase owns.
- Keep each measurement in its owning phase appendix.
- When a phase needs another phase's measurement, cite its original V-ID directly.
For example, Phase 6 can refer to the Phase 1 TDoc total as [P1-V01].

---

## Appendix A: Baseline measurements

> This table records the measurements used by the specification.
>

> When adding meetings, compare new inputs, generated records, loaded data and validation results. Record the new baseline and run scope. Keep the original values below as history.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P1-V01 | Total TDocs (Tdoc + CR + LS) | 127,149 | Tdoc_list total across the historical scope. Tdoc 109,902 + CR 10,820 + LS 6,427. |
| P1-V02 | Meetings | 62 | Based on filenames |
| P1-V03 | Missing submittedBy | 480 | Source value absent. Denominator is 127,149 TDocs across the three classes. |
| P1-V04 | Missing sentTo | 22 | Denominator is 4,521 outgoing LSs. Report the denominator to distinguish 22 missing values from an empty result. |
| P1-V05 | Input scope | RAN1#84 through RAN1#124bis (62 meetings) | Historical scope shared across phases. bis and e variants account for more meetings than the numeric range alone. |
