# Phase-2: RAN2 Final Report ontology design

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-2/design-spec/tdoc_ontology_specs(Final_report).md)

This document records the input scope and implementation choices from the original design. The appendix reports the historical report counts and extraction results. To check current results on your PC, follow this phase's README. Earlier scope figures such as 58 or 51 reports and notes on planned implementation also reflect the original design.

## Step 1: Define the Domain and Scope

> Ontology 101 principle
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope. That is, answer several basic questions: What is the domain that the ontology will cover? For what we are going to use the ontology? For what types of questions the information in the ontology should provide answers? Who will use and maintain the ontology?"*
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Answers to the Starting Questions

### 1.0 Terminology used in this design

| Preferred term | Related terms and usage |
| --- | --- |
| **Resolution** | Umbrella term for Agreement, Conclusion, and WorkingAssumption. Distinguish it from the source's Decision label. |
| **Spec** | TS in 3GPP terminology. Use TS when describing or citing the original Technical Specification. |

This RAN2 Phase-2 design uses "Resolution". Korean references to a meeting resolution in other documentation denote the same concept.

### 1.1 What is the domain?

**Resolution information recorded in 3GPP RAN2 Final Reports**

### 1.2 For what are we going to use the ontology?

**Extend the Phase 1 TDoc ontology** to support:

- Meeting analysis: what participants agreed on.
- Technology adoption tracking: which technologies made it into the standard.
- Contribution tracking by company: who contributed to standardization.

### 1.3 Who will use and maintain the ontology?

| User | Main needs |
| --- | --- |
| **Strategy and planning** | Understand meeting outcomes, technical trends, and competitor activity |
| **IP and patent analysis** | Check whether a contribution made it into a standard and identify contribution evidence |

### 1.4 Data sources

| Phase | Data source | Notes |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | Initial build completed |
| **Phase-2** | **Final Report body (Word)** | Excludes annexes |

- Scope: RAN2#93 through RAN2#132 (58 meetings).
- Files: 58 Final Reports in DOCX format.

### 1.5 Prerequisites

> This ontology extends the Phase 1 TDoc ontology.
>
>
> It reuses Phase 1 classes and relationships. Step 2 reviews what is reused.
>

### 1.6 RAN2 corpus characteristics

> This table notes where RAN2 has fewer observations or different data than RAN1. The evidence column reports the scan or measurement, so the table can be read independently. For the RAN1 comparison, see `docs/tsg/RAN/formal/RAN1/phase-2/design-spec/tdoc_ontology_specs(Final_report).md`.

| Item | RAN2 | Evidence |
| --- | --- | --- |
| Moderator/Chair data | **No structured instances**, so CQ4 is outside scope (RAN1 includes it) | Scan of the Final Reports |
| Embedded figures | **71 across 19 reports** | Parse of 61 Final Reports, using the RAN1 rule: include caption-defined figures and all qualifying figure units after the cover and outside excluded annexes, with no minimum size. Six caption-based and 65 structure-based. |
| Embedded charts | **Zero** | All 61 Final Reports were scanned and had zero `c:chart` instances. |
| Embedded equations | **Table cells (Table `equations`) and three Resolution bodies** | Six reports had 28 OMML `m:oMath` and seven `m:oMathPara` elements. Eighteen extracted cell equations came from two tables. Five reports contained 20 OLE objects (16 Visio and four equation objects with an empty ProgID in RAN2#95). Equations in the decision body appeared in AGR-109bis-e-6.2.3-003 (two OMML equations) and in WA-95-UNKNOWN-001 and its repeated entry WA-95bis-UNKNOWN-002 (two OLE equations each). |
| contentWithEquations | **Only on the three Resolutions with equations** | `content` keeps `[EQUATION]` placeholders. `contentWithEquations` renders OMML as `$LaTeX$` and retains text for equation OLE objects. |
| TDoc reference pattern | **R2-NNNNNNN** | |
| Meeting numbering | **RAN2#N**, including bis meetings | Extracted from filenames |
| Heading styles | Heading 1–6 plus MiniHeading, SubHeading, and Heading 9 | Three additional styles |

---

## 2. Competency Questions

> Ontology 101 principle
>
>
> *"One of the ways to determine the scope of the ontology is to sketch a list of questions that a knowledge base based on the ontology should be able to answer. These questions will serve as the litmus test later: Does the ontology contain enough information to answer these types of questions?"*
>

---

### CQ1. Look Up Resolutions

| # | Competency Question |
| --- | --- |
| 1-1 | Which Agreements were reached at the meeting? |
| 1-2 | Which Conclusions came out of the meeting? |
| 1-3 | Which Working Assumptions were recorded at the meeting? |
| 1-4 | Which Resolutions belong to an agenda item? |
| 1-5 | Which Resolutions relate to a release? |
| 1-6 | Which Resolutions change a specification? |
| 1-7 | Which Resolutions relate to a work item? |
| 1-8 | Which N agenda items have the most Resolutions? |

---

### CQ2. Trace Links Between TDocs and Resolutions

| # | Competency Question |
| --- | --- |
| 2-1 | Which Resolutions did a given TDoc lead to? |
| 2-2 | Which TDocs does a given Resolution reference? |
| 2-3 | Which TDocs were marked for Comeback? |
| 2-4 | Which specifications incorporated a given TDoc? |

---

### CQ3. Contributions by Company

| # | Competency Question |
| --- | --- |
| 3-1 | What share of a company's TDocs led to Resolutions? |
| 3-2 | How did companies contribute to Resolutions for a work item? |
| 3-3 | Who are the leading contributors to a given specification? |
| 3-4 | How do the contributions of two companies compare? |

---

### CQ4. Roles (Moderator or Chair) — out of scope

| # | Competency Question | Reason for excluding |
| --- | --- | --- |
| 4-1 | Who moderated a given agenda item? | No data |
| 4-2 | Which agenda items did a given company moderate? | No data |
| 4-3 | What share of moderator assignments did a given company hold? | No data |
| 4-4 | Who chaired a given ad-hoc agenda item? | No data |
| 4-5 | Which agenda items did a given company chair on an ad-hoc basis? | No data |

---

### CQ5. Follow-up Actions (Excluded)

| # | Competency Question | Reason for excluding |
| --- | --- | --- |
| 5-1 | Which action items came out of the meeting? | Needs annexes |
| 5-2 | Which CRs were approved at the meeting? | Needs annexes |
| 5-3 | Which LSs were handled at the meeting? | Needs annexes |

---

### CQ6. Trends and Comparisons

| # | Competency Question |
| --- | --- |
| 6-1 | How does the Resolution count for a work item change over time? |
| 6-2 | How does a company's contribution rate change over time? |

> The trend CQ for moderator assignments is outside scope along with CQ4.
>

---

### CQ Result Rules

### Default Sort Order

| CQ group | Primary sort | Secondary sort | Implementation field |
| --- | --- | --- | --- |
| CQ1. Resolution lookup | Meeting number DESC (newest first) | Agenda number ASC, Sequence ASC | `meetingNumberInt DESC` |
| CQ2. Trace TDocs and Resolutions | Meeting number DESC | Sequence ASC | `meetingNumberInt DESC` |
| CQ3. Contributions by company | Count DESC | Company name ASC | `count DESC` |
| CQ6. Trends and comparisons | Meeting number DESC (newest first) | Meeting name DESC | `meetingNumberInt DESC` |

*Meeting numbers sort numerically by the `meetingNumberInt` property of the Phase-1 Meeting class.*

### Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List lookup | 10 | CQ1-1–1-7, CQ2 |
| Top N lookup | 10 | CQ1-8, CQ3 |
| Trends | All | CQ6 |

*Set the result limit with a query parameter.*

---

## 3. Scope

### 3.1 In Scope

| Category | Included material | Notes |
| --- | --- | --- |
| **Resolution** | Agreement, Conclusion, Working Assumption | CQ1~3, CQ6 |
| **Embedded content** | Figure and Table | Included to capture complete Resolutions, even though not directly queried by a CQ |
| **Data source** | Final Report body | Excludes annexes |

### 3.2 Out of Scope

| Excluded material | Reason |
| --- | --- |
| `**Decision:**` label in the report body | Distinguish document outcome from a Resolution |
| Annexes B, C, D, E, and F | Parser reads the body only |
| Semantic search on Resolution content | Vector store scope (potential extension) |
| CQ4 (roles) | No structured Moderator or Chair records |
| CQ5 (Follow-up actions) | Requires annexes |
| Chart class | No instances (zero `c:chart`) |
| Figure media | Keep media in a separate file store and metadata in the graph |
| Table cell data | Keep cells in a separate file store and metadata in the graph |

### 3.3 Terminology

| Term | Definition | Notes |
| --- | --- | --- |
| **Resolution** | Technical outcome of a meeting discussion | Ontology term |
| **Decision** | `**Decision:**` label in the Final Report | Outside extraction scope |

---

## 4. CQ Summary

| CQ group | Status |
| --- | --- |
| CQ1. Look up Resolutions | ✅ In scope |
| CQ2. Trace TDocs and Resolutions | ✅ In scope |
| CQ3. Contributions by company | ✅ In scope |
| CQ4. Roles (Moderator or Chair) | ❌ Excluded (no data) |
| CQ5. Follow-up actions | ❌ Excluded (requires annexes) |
| CQ6. Trends and comparisons | ✅ Included |

---

## Step 2: Consider reusing existing ontologies

> Ontology 101 principle
>
>
> *"It is almost always worth considering what someone else has done and checking if we can refine and extend existing sources for our particular domain and task. Reusing existing ontologies may be a requirement if our system needs to interact with other applications that have already committed to particular ontologies or controlled vocabularies."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Review Candidates for Reuse

### 1.1 Phase 1 Ontology

| Item | Description |
| --- | --- |
| Domain | 3GPP RAN2 TDoc metadata |
| Data source | Tdoc_list (Excel) |

### 1.2 External Standard Ontologies

External ontologies referenced in Phase-1:

| Ontology | Use |
| --- | --- |
| Dublin Core | Document metadata (title, identifier, date) |
| FOAF | Organizations and people (Organization, Person) |

---

## 2. Review Reuse of Phase 1 Classes

### 2.1 Classes Required by the CQs

| Phase 1 class | Related CQ | Need |
| --- | --- | --- |
| **Tdoc** | CQ2 (trace TDocs and Resolutions) | ✅ Required |
| **Meeting** | CQ1 (Resolutions from a meeting) | ✅ Required |
| **AgendaItem** | CQ1-4 (Resolutions by agenda item) | ✅ Required |
| **Company** | CQ3 (contributions by company) | ✅ Required |
| **Release** | CQ1-5 (Resolutions for a specific release) | ✅ Required |
| **Spec** | CQ1-6, CQ3-3 (Resolutions by specification) | ✅ Required |
| **WorkItem** | CQ1-7, CQ3-2 (Resolutions by Work Item) | ✅ Required |
| CR | Used indirectly in specification links | ⚠️ Indirect |
| LS | - | ❌ Not directly used |
| Contact | - | ❌ Not directly used |
| WorkingGroup | - | ❌ Not directly used |

### 2.2 Class Reuse Decision

| Role | Classes | Reuse |
| --- | --- | --- |
| **Required** | Tdoc, Meeting, AgendaItem, Company, Release, Spec, WorkItem | Reuse unchanged |
| **Indirect** | CR | Retain as a Tdoc subclass |
| **Not required** | LS, Contact, WorkingGroup | No direct use in Phase-2 |

*Classes outside the Phase-2 CQs remain available in the ontology.*

### 2.3 Linking to Phase-1 classes

| Class | Join property | Description |
| --- | --- | --- |
| **Meeting** | id | Match the Phase-2 Resolution's `madeAt` exactly against the Phase-1 `Meeting.id` |

*Phase-1 Meeting stores the source number with its `-e` suffix (`meetingNumber`) and the normalized display value (`canonicalMeetingNumber`).*

The current [meeting identifier parser](../../../../../../../../scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/report_parser.py) uses the Phase-1 meeting identity rules. The [loader](../../../../../../../../scripts/tsg/RAN/formal/RAN2/phase-2/neo4j/01_load_decisions.py) matches JSON-LD `madeAt` exactly against `Meeting.id`. Meeting format remains part of the identity. Phase-1 supplies the meeting nodes.

**Original canonical normalization design:** `MERGE` and `ON CREATE` below document the earlier design, not the current identity contract above.
- The Phase-2 loader was to normalize the canonical value extracted from `madeAt` or `containedIn` with the **same function as Phase-1** and then use it as the `MERGE` key.
- The historical Phase-1 helper removed the `-e` suffix. Missing the same normalization in Phase-2 could create two nodes for one meeting and leave one with a null ID.
- `ON CREATE SET` was to set `m.id` explicitly using the Phase-1 pattern `tdoc:meeting/<canonical>.replace('#', '_')`.
- The design called for the canonical normalization helper in the Phase-2 loader.

---

## 3. Review Reuse of Phase 1 Relationships

### 3.1 Relationships required by the CQs

| Phase-1 relationship | Related CQs | Role |
| --- | --- | --- |
| **submittedBy** (Tdoc → Company) | CQ3 (contributions by company) | ✅ Required |
| **belongsTo** (Tdoc → AgendaItem) | CQ1-4 (lookup by agenda item) | ✅ Required |
| **presentedAt** (Tdoc → Meeting) | CQ1 (lookup by meeting) | ✅ Required |
| **targetRelease** (Tdoc → Release) | CQ1-5 (lookup by release) | ✅ Required |
| **relatedTo** (Tdoc → WorkItem) | CQ1-7, CQ3-2 (lookup by Work Item) | ✅ Required |
| **modifies** (CR → Spec) | CQ1-6, CQ3-3 (lookup by specification) | ✅ Required |
| isRevisionOf (Tdoc → Tdoc) | - | ⚠️ Indirect |
| revisedTo (Tdoc → Tdoc) | - | ⚠️ Indirect |
| hasContact (Tdoc → Contact) | - | ❌ Not required |
| sentTo (LS → WorkingGroup) | - | ❌ Not required |
| ccTo (LS → WorkingGroup) | - | ❌ Not required |
| originalLS (LS → Tdoc) | - | ❌ Not required |
| originatedFrom (LS → WorkingGroup) | - | ❌ Not required |
| replyTo (LS → Tdoc) | - | ❌ Not required |
| replyIn (LS → Tdoc) | - | ❌ Not required |

### 3.2 Relationship reuse decisions

| Role | Relationships | Reuse |
| --- | --- | --- |
| **Required** | submittedBy, belongsTo, presentedAt, targetRelease, relatedTo, modifies | Reuse unchanged |
| **Indirect** | isRevisionOf, revisedTo | Retained |
| **Not needed** | hasContact, sentTo, ccTo, originalLS, originatedFrom, replyTo, replyIn | Not used directly in Phase 2 |

---

## 4. Reuse of external ontologies

### 4.1 Existing external ontologies

| Ontology | Phase-1 use | Phase-2 relevance | Decision |
| --- | --- | --- | --- |
| Dublin Core | Tdoc title and identifier | Applicable to Phase-2 concepts | ✅ Retain |
| FOAF | Company, Contact | Reuse for Company | ✅ Retain |

### 4.2 Additional ontologies considered

| Ontology | Consideration | Decision |
| --- | --- | --- |
| PROV-O | Provenance | ❌ Not required |
| SKOS | Hierarchical classifications | ❌ Not required |
| ORG | Organization structure | ❌ Not required |

### 4.3 Conclusion

- Retain Dublin Core and FOAF.
- No additional external ontology is needed for the design.

---

## 5. Summary

### 5.1 Reuse decisions

| Category | Items |
| --- | --- |
| **Phase 1 classes** | Tdoc, Meeting, AgendaItem, Company, Release, Spec, WorkItem |
| **Phase 1 relationships** | submittedBy, belongsTo, presentedAt, targetRelease, relatedTo, modifies |
| **External ontologies** | Dublin Core, FOAF |

### 5.2 Scope of reuse

RAN2 does not define CQ4 (roles). Company is used only in CQ3, and AgendaItem only in CQ1-4.

### 5.3 Notes

- Define new classes and relationships in Steps 3–5.
- Define how reused classes and relationships connect to new concepts in Step 5.

---

## Step 3: List important terms

> Ontology 101 principle
>
>
> *"It is useful to write down a list of all terms we would like either to make statements about or to explain to a user. What are the terms we would like to talk about? What properties do those terms have? What would we like to say about those terms?"*
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Purpose of Step 3

- List the **nouns and verbs** used in the domain.
- Treat them as candidates **without distinguishing classes and properties** yet.
- Check whether they can actually be extracted from the Final Report body.

---

## 2. Data Source

| Item | Description |
| --- | --- |
| Sample | RAN2#130, #131, and #132 (the latest three meetings at the time) |
| Format | Word documents (English) |
| Scope | Body only, excluding annexes |

---

## 3. Terms

### 3.1 Resolutions

| Term | Multiple instances? | Independent object? | Classification |
| --- | --- | --- | --- |
| **Agreement** | ✅ | ✅ | ✅ Class |
| **Conclusion** | ✅ | ✅ | ✅ Class |
| **Working Assumption** | ✅ | ✅ | ✅ Class |

### 3.2 Role concepts — out of scope

> Scan of all RAN2 Final Reports:
>
> - No usable Moderator, FL Summary, Ad-hoc Chair, or Session Notes records were found.
> - The design excludes Summary, Session Notes, Moderator, and Ad-hoc Chair.
> - This is consistent with Step 1 §1.6 and the decision to exclude CQ4.

### 3.3 Relationships

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **references** | A Resolution cites a Tdoc | CQ2-1, CQ2-2 |
| **madeAt** | Meeting that produced the Resolution | CQ1-1, CQ1-2, CQ1-3 |
| **resolutionBelongsTo** | A Resolution belongs to an AgendaItem | CQ1-4 |
| **hasFigure** | Resolution references a Figure | - |
| **hasTable** | Table associated with the Resolution | - |
| **containedIn** | Meeting containing the Figure or Table | - |

*The design uses `resolutionBelongsTo` to distinguish it from Phase-1 `belongsTo` (Tdoc → AgendaItem).*

> RAN2 omits moderatedBy and chairedBy because CQ4 is outside scope, and hasChart because no chart instances were observed.

### 3.4 Attributes

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **content** | Resolution body text | CQ2-3 (comeback pattern) |
| **resolutionId** | Unique Resolution identifier | All |
| **sequence** | Order within an agenda item | CQ1 |
| **sessionContext** | Session information | - |
| **note** | Additional Resolution information | - |
| **hasFFS** | Includes "For Further Study" | - |
| **hasTBD** | Includes "To Be Determined" | - |
| **contentWithEquations** | Resolution text with LaTeX and equation OLE text, for Resolutions containing equations | - |

> The design omits roundNumber because it does not define Summary.

### 3.5 Embedded Content

| Term | Final Report Pattern | Related CQ |
| --- | --- | --- |
| **Figure** | Caption pattern `Figure {number}:` (`caption.FIGURE`) | - |
| **Table** | Caption pattern `Table {number}:` (`caption.TABLE`) | - |

**Storage design:**

| Item | Graph | Separate storage |
| --- | --- | --- |
| Figure | ID, caption, filePath | Original image file |
| Table | ID, caption, filePath | Original table structure (HTML) and cell equations (LaTeX) |

> No Chart instances were found. Table `equations` stores OMML cell equations as LaTeX.

---

## 4. Terms Required by Each CQ

### CQ1: Resolution lookup

| CQ | Required Terms |
| --- | --- |
| 1-1 ~ 1-3 | Agreement, Conclusion, Working Assumption, madeAt |
| 1-4 | Resolution, resolutionBelongsTo |
| 1-5 ~ 1-7 | Resolution, references (→ Phase-1 Tdoc, Release, Spec, WorkItem) |
| 1-8 | Resolution, resolutionBelongsTo |

### CQ2: Trace TDoc ↔ Resolution

| CQ | Required Terms |
| --- | --- |
| 2-1, 2-2 | Resolution, references |
| 2-3 | Resolution, content |
| 2-4 | Resolution, references (→ Phase-1 Tdoc, Spec) |

### CQ3: Contributions by company

| CQ | Required Terms |
| --- | --- |
| 3-1 ~ 3-4 | Resolution, references (→ Phase-1 Tdoc, Company, WorkItem, Spec) |

### CQ6: Trends and comparisons

| CQ | Required Terms |
| --- | --- |
| 6-1 through 6-2 | CQ1 and CQ3 terms, plus madeAt for time series |

---

## 5. Summary

### 5.1 Term List

| Category | Terms |
| --- | --- |
| **Resolution** | Agreement, Conclusion, Working Assumption |
| **Relationship** | references, madeAt, resolutionBelongsTo, hasFigure, hasTable, containedIn |
| **Property** | content, resolutionId, sequence, sessionContext, note, hasFFS, hasTBD |
| **Embedded Content** | Figure, Table |

### 5.2 Terms outside the RAN2 design

| Category | Terms | Reason |
| --- | --- | --- |
| Role source | Summary, Session Notes | No usable data |
| Role | Moderator, Ad-hoc Chair | No usable data |
| Relationship | moderatedBy, chairedBy | CQ4 outside scope |
| Relationship | hasChart | No chart instances |
| Property | roundNumber | No Summary class |
| Embedded content | Chart | No chart instances |

### 5.3 Validation

| Check | Result |
| --- | --- |
| Do all terms fall within the Step 1 scope? | ✅ |
| Terms needed to answer CQs? | ✅ |
| Can the terms be extracted from Final Reports? | ✅ |
| Consistent with the Step 2 list of reused concepts? | ✅ (seven classes and six relationships confirmed in Step 2) |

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

> Ontology 101 criteria
>
>
> *"A class is a concept in the domain. If a concept has individual instances, it should be a class."*
>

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

## 3. Classifying Step 3 Terms

### 3.1 Resolution Terms

| Term | Multiple instances? | Independent object? | Classification |
| --- | --- | --- | --- |
| **Agreement** | ✅ | ✅ | ✅ Class |
| **Conclusion** | ✅ | ✅ | ✅ Class |
| **Working Assumption** | ✅ | ✅ | ✅ Class |

All three types describe a resolution made at a meeting, so they share the **Resolution superclass**.

### 3.2 Role concepts — out of scope

> Step 3 §3.2 excludes role concepts from the design. Summary, Session Notes, Moderator, and Ad-hoc Chair were not considered as classes here.

### 3.3 Other Terms

| Term | Decision |
| --- | --- |
| references, madeAt, resolutionBelongsTo, hasFigure, hasTable, containedIn | ❌ Relationships (Step 5) |
| content, resolutionId, sequence, sessionContext, note, hasFFS, hasTBD | ❌ Properties (Step 5) |

---

## 4. New Classes in Phase 2

### 4.1 Resolution Hierarchy

| Class | Definition | Instance count |
| --- | --- | --- |
| **Resolution** (abstract) | Technical resolution made at a meeting | - |
| **├─ Agreement** | Technical agreement | See Appendix A [P2-V01] |
| **├─ Conclusion** | Conclusion of a discussion | See Appendix A [P2-V02] |
| **└─ WorkingAssumption** | Provisional assumption that can later become an Agreement | See Appendix A [P2-V03] |

**Why Resolution is a superclass:**

- The three subclasses share properties (such as content and note) and relationships (references, madeAt, and resolutionBelongsTo).
- CQs can query all three types together for Resolutions matching given conditions.

### 4.2 Embedded content classes

| Class | Definition | Stored in Graph DB | Separate storage |
| --- | --- | --- | --- |
| **Figure** | Image embedded in the document | ID, caption, filePath | Original image file |
| **Table** | Table embedded in the document | ID, caption, filePath, equations | Original HTML |

**Why Figure and Table are classes:**

- A Resolution can reference multiple table instances.
- Extract substantive technical figures and tables within a Resolution body with or without captions, omitting layout-only elements. Step 7 defines the identification criteria.
- The same figure rules as RAN1 yielded 71 figures across 61 Final Reports (Step 1 §1.6), allowing users to trace figures within the decision body.

> RAN2 does not define Chart because the scan found no instances. See Step 1 §1.6 and Step 3 §3.5.

---

## 5. Full Class Hierarchy

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN2 Meeting Ontology                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  Tdoc (Phase 1)                   Resolution (new in Phase 2)   │
│  ├── CR (Phase-1)                 ├── Agreement ⭐              │
│  └── LS (Phase-1)                 ├── Conclusion ⭐             │
│                                   └── WorkingAssumption ⭐      │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  Standalone classes (reused from Phase 1)                        │
│                                                                 │
│  Meeting    Company    WorkItem    AgendaItem                   │
│  Release    Spec       Contact     WorkingGroup                 │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  Standalone classes (new in Phase 2)                             │
│                                                                 │
│  Figure ⭐    Table ⭐                                          │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

⭐ = New Phase 2 class

*RAN2 does not define the Tdoc subclasses Summary and SessionNotes or the Chart class.*

---

## 6. Summary

### 6.1 New Classes in Phase 2

| Hierarchy | Classes |
| --- | --- |
| **Resolution hierarchy** | Resolution (abstract), Agreement, Conclusion, WorkingAssumption |
| **Embedded Content** | Figure, Table |

(See the table above for the new classes.)

### 6.2 Terms Not Defined as Classes

| Term | Reason | Representation |
| --- | --- | --- |
| references, madeAt, and related terms | Relationship | Step 5 |
| content, note, and related terms | Attribute | Step 5 |

### 6.3 Classes outside the RAN2 design

| Class | Reason |
| --- | --- |
| Summary | No usable Moderator or FL data (Step 1 §1.6) |
| SessionNotes | No usable Ad-hoc Chair data (Step 1 §1.6) |
| Chart | No instances (Step 3 §3.5) |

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
- Step 6 defines cardinality and other constraints.

---

## 2. Types of Properties

| Type | Description | Example |
| --- | --- | --- |
| **Datatype property** | Value on an object | content, hasFFS |
| **Object property** | Relationship to another object | references, madeAt |

---

## 3. Properties of the Resolution Hierarchy

### 3.1 Resolution (Abstract Class)

These properties are **inherited by all subclasses** (Agreement, Conclusion, and WorkingAssumption).

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| resolutionId | String | Unique Resolution identifier (e.g., AGR-100-8.1-001) |
| content | String | Resolution body text |
| sequence | Integer | Order within an agenda item |
| sessionContext | String | Session details (e.g., "Thursday session", "Online") |
| note | String | Additional explanation (Note: ...) |
| contentWithEquations | String | Resolution body, with OMML converted to `$LaTeX$` and equation OLE rendered as text. Only present if the Resolution contains equations. Used to **write answers and render the UI**. |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| references | Tdoc | Tdoc referenced by the Resolution |
| madeAt | Meeting | Meeting where the Resolution was made. Match JSON-LD `madeAt` to Phase 1 `Meeting.id` exactly |
| resolutionBelongsTo | AgendaItem | Agenda item containing the Resolution |
| hasFigure | Figure | Figure associated with the Resolution |
| hasTable | Table | Table referenced by the Resolution |

> RAN2 omits hasChart because the class is outside this design.

### 3.2 Agreement

Inherits Resolution properties and adds the following.

**Additional datatype properties**

| Property | Type | Description |
| --- | --- | --- |
| hasFFS | Boolean | Whether "For Further Study" appears |
| hasTBD | Boolean | Whether "To Be Determined" appears |

### 3.3 Conclusion

Inherits Resolution properties and adds the following.

**Additional datatype property**

| Property | Type | Description |
| --- | --- | --- |
| hasConsensus | Boolean | Whether consensus was reached |

### 3.4 WorkingAssumption

Inherits Resolution properties and adds no properties.

> In RAN2, the "changed to an agreement" pattern appears in general body text rather than Resolution instances. It cannot reliably identify a WorkingAssumption-to-Agreement transition, so `promotedTo` is outside scope.

---

## 4. Properties of Tdoc Extension Classes (Not Applicable)

> Because RAN2 does not have the Summary or SessionNotes classes, it does not define moderatedBy or chairedBy (Step 4 §6.3).

---

## 5. Properties of Embedded Content Classes

### 5.1 Table

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| tableId | String | Unique Table identifier (e.g., TBL-100-001) |
| caption | String | Table caption text |
| filePath | String | Path to the original table file (HTML) |
| tableNumber | String | Original table number (e.g., "Table 7.8-1") |
| equations | String (multi-valued) | LaTeX equations in table cells |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the Table |

### 5.2 Figure

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| figureId | String | Unique Figure identifier (e.g., FIG-123-001) |
| caption | String | Figure caption text |
| filePath | String | Source image file path |
| figureNumber | String | Figure number in the source (e.g., "Figure 2") |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the figure |

---

## 6. Full List of New Phase 2 Object Properties

| # | Property | Domain | Range | Description |
| --- | --- | --- | --- | --- |
| 1 | references | Resolution | Tdoc | Tdoc referenced by the Resolution |
| 2 | madeAt | Resolution | Meeting | Meeting where the Resolution was made |
| 3 | resolutionBelongsTo | Resolution | AgendaItem | Agenda item containing the Resolution |
| 4 | hasResolutions | AgendaItem | Resolution | Resolutions on the agenda item (inverse relationship) |
| 5 | hasTable | Resolution | Table | Table referenced by the Resolution |
| 6 | containedIn | Figure, Table | Meeting | Meeting containing the figure or table |
| 7 | hasFigure | Resolution | Figure | Figure referenced by the Resolution |

(RAN2 omits moderatedBy, chairedBy, hasChart, and promotedTo.)

---

## 7. Full List of New Phase 2 Datatype Properties

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | resolutionId | Resolution | String | Unique Resolution identifier |
| 2 | content | Resolution | String | Resolution body text |
| 3 | sequence | Resolution | Integer | Order within an agenda item |
| 4 | sessionContext | Resolution | String | Session details |
| 5 | note | Resolution | String | Additional explanation |
| 6 | hasFFS | Agreement | Boolean | Whether FFS appears |
| 7 | hasTBD | Agreement | Boolean | Whether TBD appears |
| 8 | hasConsensus | Conclusion | Boolean | Whether consensus was reached |
| 9 | tableId | Table | String | Unique Table identifier |
| 10 | caption | Figure, Table | String | Caption text |
| 11 | filePath | Figure, Table | String | Source file path |
| 12 | tableNumber | Table | String | Original table number |
| 13 | figureId | Figure | String | Unique Figure identifier |
| 14 | figureNumber | Figure | String | Figure number in the source |
| 15 | equations | Table | String (multi-valued) | LaTeX equations in table cells |
| 16 | contentWithEquations | Resolution | String | Resolution body with LaTeX and equation OLE text, for Resolutions containing equations |

(RAN2 omits summaryType, roundNumber, and Chart properties.)

---

## 8. Check Whether the CQs Can Be Answered

| CQ | Required properties | Defined? |
| --- | --- | --- |
| CQ1-1–1-3 | madeAt and Resolution subtypes | ✅ |
| CQ1-4 | resolutionBelongsTo | ✅ |
| CQ1-5 | references → Tdoc → targetRelease (Phase-1) | ✅ |
| CQ1-6 | references → Tdoc → modifies (Phase-1) | ✅ |
| CQ1-7 | references → Tdoc → relatedTo (Phase-1) | ✅ |
| CQ1-8 | resolutionBelongsTo | ✅ |
| CQ2-1~2-2 | references | ✅ |
| CQ2-3 | content | ✅ |
| CQ2-4 | references → Tdoc → modifies (Phase-1) | ✅ |
| CQ3-1~3-4 | references → Tdoc → submittedBy (Phase-1) | ✅ |
| CQ6-1–6-2 | madeAt (time series) and CQ1/CQ3 properties | ✅ |

**All in-scope CQs in §2 are answerable in this design.** ✅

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

---

## 2. Facet Types

| Facet | Meaning | Example |
| --- | --- | --- |
| **Cardinality** | Number of property values | 0..1, 1, 0..*, 1..* |
| **Required** | Whether a value is required | Yes / No |
| **Functional** | Allows only one value | Yes (at most one) |
| **Inverse** | Inverse relationship | resolutionBelongsTo ↔ hasResolutions |

### Cardinality notation

| Notation | Meaning | Required | Functional |
| --- | --- | --- | --- |
| 1 | Exactly one | Yes | Yes |
| 0..1 | Zero or one | No | Yes |
| 1..* | One or more | Yes | No |
| 0..* | Zero or more | No | No |

---

## 3. Data Property Facet

### 3.1 Resolution (Abstract Class)

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| resolutionId | String | 1 | ✅ | Primary key, pattern: `{TYPE}-{meeting}-{agenda}-{seq}` |
| content | String | 1 | ✅ | Resolution body text |
| sequence | Integer | 1 | ✅ | Order within the same agenda item. Read it from resolutionId, for example 001 in AGR-100-8.1-001. |
| sessionContext | String | 0..1 | ❌ | Session details (e.g., "Thursday session", "Online") |
| note | String | 0..1 | ❌ | Additional explanation |
| contentWithEquations | String | 0..1 | ❌ | Resolution body with LaTeX and equation OLE text, only present for a Resolution with equations |

### 3.2 Agreement

Inherits Resolution properties and adds the following.

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| hasFFS | Boolean | 0..1 | ❌ | default: false |
| hasTBD | Boolean | 0..1 | ❌ | default: false |

### 3.3 Conclusion

Inherits Resolution properties and adds the following.

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| hasConsensus | Boolean | 0..1 | ❌ | - |

### 3.4 WorkingAssumption

Inherits Resolution properties and adds no datatype properties.

### 3.5 Table

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| tableId | String | 1 | ✅ | Primary key, pattern: `TBL-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Table caption, if present |
| filePath | String | 1 | ✅ | Path to the original HTML file |
| tableNumber | String | 0..1 | ❌ | Original table number |
| equations | String (multi-valued) | 0..* | ❌ | LaTeX equations in table cells |

### 3.6 Figure

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| figureId | String | 1 | ✅ | Primary key, pattern `FIG-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Figure caption, if present |
| filePath | String | 0..1 | ❌ | Path to the source image, if present |
| figureNumber | String | 0..1 | ❌ | Figure number in the source |

> RAN2 omits Summary (RAN1 §3.5), SessionNotes (RAN1 §3.6), and Chart (RAN1 §3.9).

---

## 4. Object Property Facet

### 4.1 Resolution Relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| references | Resolution | Tdoc | 0..* | ❌ | - |
| madeAt | Resolution | Meeting | 1 | ✅ | - |
| resolutionBelongsTo | Resolution | AgendaItem | 1 | ✅ | hasResolutions |
| hasFigure | Resolution | Figure | 0..* | ❌ | - |
| hasTable | Resolution | Table | 0..* | ❌ | - |

> RAN2 does not define hasChart.
> madeAt has cardinality 1. No RAN2 report was linked to two Meetings.

### 4.2 Additional WorkingAssumption Relationships (Not Applicable)

> RAN2 does not define `promotedTo` (WA → Agreement). See §3.4.

### 4.3 Inverse AgendaItem Relationship (Phase 1 Extension)

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| hasResolutions | AgendaItem | Resolution | 0..* | ❌ | resolutionBelongsTo |

### 4.4 Embedded Content Relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| containedIn | Figure, Table | Meeting | 1 | ✅ | - |

> RAN2 omits moderatedBy (§4.3) and chairedBy (§4.4).

---

## 5. Required Properties

### 5.1 Required Datatype Properties

| Class | Required Properties |
| --- | --- |
| Resolution | resolutionId, content, sequence |
| Agreement | (inherited) |
| Conclusion | (inherited) |
| WorkingAssumption | (inherited) |
| Table | tableId, filePath |
| Figure | figureId |

### 5.2 Required Object Properties

| Class | Required Properties |
| --- | --- |
| Resolution | madeAt, resolutionBelongsTo |
| Figure | containedIn |
| Table | containedIn |

---

## 6. Functional Properties

Object properties that allow a single value:

| Property | Domain | Range | Description |
| --- | --- | --- | --- |
| madeAt | Resolution | Meeting | A Resolution is made at only one meeting |
| resolutionBelongsTo | Resolution | AgendaItem | A Resolution belongs to only one agenda item |
| containedIn | Figure, Table | Meeting | Each Figure or Table belongs to one meeting |

---

## 7. Inverse Properties

| Forward | Inverse | Description |
| --- | --- | --- |
| resolutionBelongsTo | hasResolutions | Resolution ↔ AgendaItem |

---

## Step 7: Instance generation specification

> Ontology 101 principle
>
>
> *"The last step is creating individual instances of classes in the hierarchy. Defining an individual instance of a class requires (1) choosing a class, (2) creating an individual instance of that class, and (3) filling in the slot values."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Purpose of Step 7

- Define **instance creation rules** for the classes from Step 4.
- **ID generation:** Patterns for instance identifiers.
- **Data source mapping:** How Final Report content becomes property values.
- **Example instances:** Examples based on actual data.

---

## 2. Instance Status

| Phase | Data sources | Historical status |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | ✅ Implemented |
| **Phase-2** | **Final Report (Word)** | ✅ Implemented at the time of the design (58 RAN2 Final Reports parsed and loaded) |

---

## 3. ID Generation

### 3.1 ID Requirements

| Requirement | Description |
| --- | --- |
| Uniqueness | Unique within a class |
| Immutability | Unchanged once created |
| Meaning | Reflects a domain concept |
| Traceability | Can be mapped to the data source |

### 3.2 Resolution Hierarchy IDs

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Agreement | resolutionId | `AGR-{meeting}-{agenda}-{seq}` | AGR-132-8.1-001 |
| Conclusion | resolutionId | `CON-{meeting}-{agenda}-{seq}` | CON-132-9.2-001 |
| WorkingAssumption | resolutionId | `WA-{meeting}-{agenda}-{seq}` | WA-132-8.1-001 |

**ID components:**

- `{meeting}` is the meeting number (e.g., 93, 100, 132, or 101bis).
- `{agenda}`: Agenda item number (e.g., 8.1, 9.2.1).
- `{seq}`: Sequence number within the agenda item (001, 002, ...).

> RAN2 includes bis meetings (e.g., AGR-101bis-8.1-001).

### 3.3 Embedded Content ID

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Figure | figureId | `FIG-{meeting}-{seq}` | FIG-123-001 |
| Table | tableId | `TBL-{meeting}-{seq}` | TBL-132-001 |

**ID components:**

- `{meeting}` is the meeting number (e.g., 93, 100, 132, or 101bis).
- `{seq}`: Sequence number within the meeting (001, 002, ...).

> RAN2 does not have a Chart ID (CHT-).

---

## 4. Data Source Mapping

### 4.1 Resolution Mapping

**Source**: Final Report body

| Relationship | Source | Transformation |
| --- | --- | --- |
| references → Tdoc | Reference in content | Extract `R2-\\d{7}` |
| madeAt → Meeting | Document metadata | Store the meeting URI under the Phase 1 identity rules in `madeAt` and match the same `Meeting.id` in the loader |
| resolutionBelongsTo → AgendaItem | Section header | Extract the agenda number. **Match an AgendaItem from the same meeting**, identified by madeAt |
| hasTable → Table | Resolution body block range | Link a Table from the same meeting if its `paragraph_index` falls in the half-open `body_blocks` interval `[start, end)`, from the resolution label to just before the end block. |
| hasFigure → Figure | Resolution body block range | Link same-meeting FIG instances whose `paragraph_index` falls within `body_blocks` |

*As in RAN1, hasTable and hasFigure do not follow `Table N` or `Figure N` mentions in decision text. These often refer to a table or figure in a separate TDoc or TS (e.g., `Figure 2 of R2-2109483`). See the caution in Step 1.*

> TDoc pattern: `R2-\\d{7}`

**When a references → Tdoc match fails:**

| Condition | Handling |
| --- | --- |
| Extracted TDoc number exists in Phase 1 | Create a references relationship to the existing instance |
| Extracted TDoc number is absent from Phase 1, e.g., another WG's document | Omit the references relationship and log the case |

*If a `R2-\\d{7}` reference in a Resolution has no matching Phase-1 TDoc, omit the relationship instead of creating a new node.*

**Historical canonical matching examples:**

| Final Report filename | Extracted meeting number | Phase-1 match |
| --- | --- | --- |
| Final_Report_RAN2-132.docx | RAN2#132 | canonicalMeetingNumber = "RAN2#132" |
| Final_Report_RAN2-101bis.docx | RAN2#101bis | canonicalMeetingNumber = "RAN2#101bis" |
| Final_Report_RAN2-109_e.docx | RAN2#109 | canonicalMeetingNumber = "RAN2#109" |

**Meeting number extraction:**

> Extract the meeting number from the verified filename pattern.

### 4.2 Additional Agreement Mapping

| Property | Source | Conversion rule |
| --- | --- | --- |
| hasFFS | content | Boolean indicating whether `FFS` appears |
| hasTBD | content | Boolean indicating whether `TBD` appears |

### 4.3 Additional Conclusion Mapping

| Property | Source | Conversion rule |
| --- | --- | --- |
| hasConsensus | content | true if no pattern indicating lack of consensus appears |

**Patterns indicating lack of consensus** (if content matches any, use `false`):

| # | Pattern | Example matches |
| --- | --- | --- |
| 1 | `no [0–1 words] consensus` | "no consensus", "no RAN2 consensus" |
| 2 | `not [0–1 intervening words] consensus` | "not consensus", "currently not consensus" |
| 3 | `did not reach consensus` |  |
| 4 | `could not reach consensus` |  |
| 5 | `has not reached consensus` |  |
| 6 | `lack of consensus` |  |

*"Not supported" indicates an outcome of non-support, rather than a lack of consensus, so it does not set hasConsensus to false.*

### 4.4 Additional WorkingAssumption Mapping

> The RAN1 `promotedTo` mapping does not apply. See §3.4.

### 4.5 Table and Figure mapping

**Table**

**Source:** `<w:tbl>` in the Final Report body, up to the annex boundary

**Identification criteria:**

1. Caption-based: Recognize a `Table {number}` caption paragraph (`caption.TABLE`) within the three paragraphs preceding the table. The TDoc caption grammar supports annex letters, letter suffixes, placeholders, and Roman numerals (`7.8-1`, `6.1.1-x`, `A.3-1`, `7.3.1.1.2-5E`, and `X.12`). It prevents the letter `x` in `6.1.1-x` from being misread as part of the title.
2. Structure-based: Select an uncaptioned `<w:tbl>` with more than three rows and containing numbers or equations, excluding agenda and schedule patterns.

*Note: Exclude tables used only for formatting, including agendas, schedules, and TDoc lists.*

| Property | Source | Conversion rule |
| --- | --- | --- |
| tableId | Generated | `TBL-{meeting}-{seq}` |
| caption | Body text pattern | `Table {number}: {title}`, or `Table {number}` if the title is absent |
| filePath | Saved conversion | HTML file path |
| tableNumber | Caption pattern | `Table {number}` (e.g., `Table 6.1.1-x` and `Table A.3-1`) |
| equations | OMML in table cells | List of LaTeX expressions, only for tables containing equations |

| Relationship | Source | Transformation |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |

**Figure**

**Source:** Final Report `word/media/` and body blocks, excluding out-of-scope annexes and treating breakout-session annexes as body content

**Identification:**

1. Caption-based: Use the image in the element immediately before a caption paragraph containing `Figure {number}` followed by a colon or dash (`caption.FIGURE`). Check body paragraphs and table cells.
2. Structure-based: Use body figure units not already handled by the caption route (`docx_figures.report_units`). These include DrawingML images, VML images, non-equation OLE objects such as Visio, grouped shapes, drawing canvases, SmartArt, and chartex, including units in cells and text boxes. No minimum size applies. Exclude headers and footers.

*Exclude the cover before `docx_figures.cover_end`, including the 3GPP logo. Equation images, equation OLE, individual shapes, and text boxes are not figure units. An image-free DrawingML chart is not counted as a figure. For uncaptained units, create one Figure per component. Additional files for a captioned Figure are optionally linked through `moreFilePaths`, retaining the existing ID and primary `filePath`.*

| Property | Source | Conversion rule |
| --- | --- | --- |
| figureId | Generated | `FIG-{meeting}-{seq}` |
| caption | Caption pattern in body | `Figure {number}: {title}` or `Figure {number}` when the title is absent |
| filePath | word/media/ | Path to the saved image relative to the repository root (`ontology/output/tsg/RAN/formal/figures/RAN2/RAN2_{meeting}/`) |
| moreFilePaths | Additional components of the figure unit | Optional list of relative paths for retained files besides the primary file |
| figureNumber | Caption pattern | `Figure {number}` when a caption exists, using the same identifier grammar as a table caption |

| Relationship | Source | Transformation |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |

> RAN2 omits the mappings for Summary (RAN1 §4.5), SessionNotes (RAN1 §4.6), and Chart (RAN1 §4.9).

### 4.6 Heading style mapping

> RAN2 Final Reports use styles in addition to standard Heading 1–6.
> Agenda item extraction must account for them.

| Heading style | Mapping |
| --- | --- |
| Heading 1 | Agenda Level 1 |
| Heading 2 | Agenda Level 2 |
| Heading 3 | Agenda Level 3 |
| Heading 4 | Agenda Level 4 |
| Heading 5 | Agenda Level 5 |
| Heading 6 | Agenda Level 6 |
| Heading 8 | Ignore for structural parsing |
| **Heading 9** | **Map to a subordinate agenda level** |
| **MiniHeading** | **Map to a subordinate agenda level** |
| **SubHeading** | **Treat as body text, not as an agenda heading** |

### 4.7 Handling null values

| Property or relationship | Condition | Handling | Log level |
| --- | --- | --- | --- |
| content | Parsing fails | Do not create a Resolution instance | ERROR |
| references | TDoc number absent from Phase 1 instances | Skip only this reference (see §4.1) | WARNING |
| references | TDoc number parsing fails | Skip only this reference | WARNING |
| caption (Table) | No caption | Keep null (expected) | - |

**Rules:**

- `content` is required on a Resolution (cardinality 1). If it cannot be populated, do not create the instance.
- `caption` is optional (cardinality 0..1), so null is expected if no caption is available.

---

## 5. Example Instances

The following examples use synthetic text and identifiers to show the structure.

### 5.1 Agreement Example

```json
{
  "@type": "Agreement",
  "resolutionId": "AGR-132-8.1-001",
  "content": "Adopt proposal A.",
  "sequence": 1,
  "note": null,
  "hasFFS": false,
  "hasTBD": false,
  "references": [
    { "@id": "tdoc:R2-9900001" },
    { "@id": "tdoc:R2-9900002" }
  ],
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN2#132" }
}

```

### 5.2 Conclusion Example

```json
{
  "@type": "Conclusion",
  "resolutionId": "CON-132-9.2-001",
  "content": "Confirm when the procedure under review applies.",
  "sequence": 1,
  "hasConsensus": true,
  "resolutionBelongsTo": { "@id": "agenda:9.2" },
  "madeAt": { "@id": "meeting:RAN2#132" }
}

```

### 5.3 WorkingAssumption Example

```json
{
  "@type": "WorkingAssumption",
  "resolutionId": "WA-132-8.1-001",
  "content": "Use proposal B as a working assumption pending further review.",
  "sequence": 1,
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN2#132" }
}

```

### 5.4 Table Example

```json
{
  "@type": "Table",
  "tableId": "TBL-132-001",
  "caption": "Simulation assumptions for RLC performance evaluation",
  "filePath": "...",
  "tableNumber": "Table 7.8-1",
  "containedIn": { "@id": "meeting:RAN2#132" }
}

```

**Example Table without a caption**

```json
{
  "@type": "Table",
  "tableId": "TBL-132-015",
  "filePath": "...",
  "containedIn": { "@id": "meeting:RAN2#132" }
}

```

---

## 6. Summary

### 6.1 Phase 2 Instance Creation Specification

| Class | ID pattern | Data source | Expected count |
| --- | --- | --- | --- |
| Agreement | AGR-{m}-{a}-{s} | Final Report body | [P2-V01] |
| Conclusion | CON-{m}-{a}-{s} | Final Report body | [P2-V02] |
| WorkingAssumption | WA-{m}-{a}-{s} | Final Report body | [P2-V03] |
| Table | TBL-{m}-{s} | Body `<w:tbl>`, using the caption or structure | [P2-V04] |
| Figure | FIG-{m}-{s} | Body figure units from captions or structure | [P2-V05] |

### 6.2 Mapping Rules

| Class | Identification pattern | Fields extracted |
| --- | --- | --- |
| Agreement | `[Agreement]` | content, references, hasFFS, hasTBD |
| Conclusion | `[Conclusion]` | content, hasConsensus |
| WorkingAssumption | `[Working Assumption]` | content |
| Table | Caption pattern or structure | caption (optional), filePath, tableNumber, equations |
| Figure | Caption pattern or structural extraction of all qualifying figure units | caption (optional), filePath, figureNumber |

### 6.3 RAN2 implementation summary

| Item | RAN2 |
| --- | --- |
| TDoc reference pattern | `R2-\\d{7}` |
| Meeting number source | Extracted from filename |
| bis meetings | Included (93bis, 95bis, etc.) |
| Additional heading styles | MiniHeading, SubHeading, Heading 9 |
| Summary/SessionNotes | Outside scope |
| Figure | Included (same identification criteria as RAN1) |
| Chart | Outside scope (no data) |
| Equation | Table `equations` and three Resolution bodies |
| contentWithEquations | Only for Resolutions containing equations (three) |

---

## 7. Design Complete

The Phase 2 ontology design is complete.

### 7.1 Embedded Content Handling

| Content | Graph DB | Separate storage | Conversion |
| --- | --- | --- | --- |
| **Figure** | Metadata (ID, caption, filePath) | Source image file | Save the image from `word/media/` |
| **Table** | Metadata (ID, caption, filePath) | Original HTML and cell equations | Parse XML, convert to HTML, convert OMML to LaTeX |

> RAN2 does not implement chart extraction from XML.

---

## Appendix A: Baseline measurements

> This table records the baseline counts for the design.
>

> Update this table when recording measurements for newly added meetings.
>

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P2-V01 | Agreement count | 5,026 | Parse of 61 reports, matching JSON-LD on disk and Neo4j. Breakout-session annexes were treated as body content and other out-of-scope annexes were excluded. |
| P2-V02 | Conclusion count | 23 | Parse of 61 reports. #109bis-e accounts for 11, with the other 12 spread across 10 meetings with one or two each. |
| P2-V03 | WorkingAssumption count | 322 | Parse of 61 reports |
| P2-V04 | Table count | 57 | Parse of 61 reports. Excluded out-of-scope annexes and treated breakout-session annex tables as body content. Two tables contain cell equations (117-e, 18 `equations`, matching `Table.equations` in Neo4j). |
| P2-V05 | Figure count | 71 | Parse of 61 reports, excluding covers and out-of-scope annexes. Six caption-based and 65 structural matches across 19 reports. Fifteen figures have a hasFigure link from a decision. |

> RAN2 does not define counts for Summary, SessionNotes, or Chart, or a coverage figure for hasConsensus. See Step 1 §1.6 for the three Resolutions with equations.

### A.2 Implementation CQ validation

> The CQs in Step 1 are the **rationale for the ontology design**.
The **validation CQs** below include that design coverage and extend or reorganize it for implementation checks.
>

| Item | Design CQs (design specification) | Validation CQs (implementation) |
| --- | --- | --- |
| Dataset | - | `logs/tsg/RAN/formal/RAN2/phase-2/cq_test_dataset.json` (25 CQs covering CQ1 Resolution lookup, CQ2 TDoc-to-Resolution tracing, CQ3 company contributions, and CQ6 trend comparison) |
| Result | - | **25/25 PASS**, with zero NO_DATA or FAIL. This result came from Neo4j after loading the JSON-LD snapshot. See `logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json`. |

### A.3 Optional property implementation

| Property | Cardinality | Implementation status | Notes |
| --- | --- | --- | --- |
| note | 0..1 | **Intentionally not implemented** (no marked source field) | Retained in the design, for implementation if a marked field appears. It does not block Phase-2 completion. |
| sessionContext | 0..1 | **Intentionally not implemented** (no marked source field) | Retained in the design, for implementation if a marked field appears. It does not block Phase-2 completion. |
| hasConsensus | 0..1 | ✅ Implemented | Based on six patterns for absence of consensus |
| ~~promotedTo~~ | — | **Outside scope** | The two "changed to an agreement" phrases in RAN2 occur only in general body text, not in Resolution instances. The corresponding WA and Agreement cannot be linked automatically (§3.4). |
