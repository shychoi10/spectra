# Final Report ontology design for resolutions and roles

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-2/design-spec/tdoc_ontology_specs(Final_report).md)

Examples of body text, context and equations use placeholders or synthetic values to show the field structure. Each user generates the actual source and parsed output locally. Historical build counts refer to the scope recorded in the relevant section.

This document preserves the initial design and historical build counts. See the [README](../README.md) and [Step-1](../step1_parsing.md) for the current execution order and output contract. To trace a meeting agreement or TDoc reference to a standard, check the specification text and subsequent CRs together.

## Step 1: Define the Domain and Scope

> Define the domain, purpose, questions to answer, users, and maintainers before developing the ontology.

Method reference: [Ontology Development 101 (Noy and McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). The design summary below shows how the project applies that method to its data model.

---

## 1. Answers to the Starting Questions

### 1.1 What is the domain?

**Resolutions and roles recorded in the text of 3GPP RAN1 Final Reports**

### 1.2 For what are we going to use the ontology?

**Extend the Phase 1 TDoc ontology** to support:

- Meeting analysis: what participants agreed on.
- Technology adoption tracking: which technologies made it into the standard.
- Contribution tracking by company: who contributed to standardization.
- Session leadership analysis: who led the discussion.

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

### 1.5 Prerequisites

> This ontology extends the Phase 1 TDoc ontology.
>
>
> It reuses Phase 1 classes and relationships. Step 2 reviews what is reused.
>

---

## 2. Competency Questions

> Choose the questions that the resulting knowledge should answer to define the scope.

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

### CQ4. Roles (Moderator/Chair)

| # | Competency Question |
| --- | --- |
| 4-1 | Who or which company moderated a given agenda item? |
| 4-2 | Which Agenda Items did a given company moderate? |
| 4-3 | What share of Agenda Items did a given company moderate? |
| 4-4 | Who or which company chaired a given ad-hoc agenda item? |
| 4-5 | Which agenda items had an ad-hoc chair from a given company? |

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
| 6-3 | How has a given company's share of moderator assignments changed over time? |

---

### CQ Result Rules

### Default Sort Order

| CQ group | Primary sort | Secondary sort | Implementation field |
| --- | --- | --- | --- |
| CQ1. Resolution lookup | Meeting number DESC (newest first) | Agenda number ASC, Sequence ASC | `meetingNumberInt DESC` |
| CQ2. Trace TDocs and Resolutions | Meeting number DESC | Sequence ASC | `meetingNumberInt DESC` |
| CQ3. Contributions by company | Count DESC | Company name ASC | `count DESC` |
| CQ4. Role lookup | Meeting number DESC | Agenda number ASC | `meetingNumberInt DESC` |
| CQ6. Trends and comparisons | Meeting number DESC (newest first) | Meeting name DESC | `meetingNumberInt DESC` |

*Meeting numbers sort numerically by the `meetingNumberInt` property of the Phase-1 Meeting class.*

### Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List lookup | 10 | CQ1-1–1-7, CQ2, CQ4 |
| Top N lookup | 10 | CQ1-8, CQ3 |
| Trends | All | CQ6 |

*Set the result limit with a query parameter.*

---

## 3. Scope

### 3.1 In Scope

| Category | Included material | Notes |
| --- | --- | --- |
| **Resolution** | Agreement, Conclusion, Working Assumption | CQ1~3, CQ6 |
| **Role** | Moderator, Ad-hoc Chair | CQ4 |
| **Embedded Content** | Figure, Table, Chart, Equation | Included to preserve resolutions in full, outside the CQ scope |
| **Data source** | Final Report body | Excludes annexes |

### 3.2 Out of Scope

| Excluded material | Reason |
| --- | --- |
| `**Decision:**` label in the report body | Distinguish document outcome from a Resolution |
| Annexes B, C, D, E, and F | Parser reads the body only |
| Semantic search on Resolution content | Vector store scope (potential extension) |
| CQ5 (Follow-up actions) | Requires annexes |
| RAN1 Chair | Fixed role |
| Figure media | Keep media in a separate file store and metadata in the graph |
| Table cells | Stored separately. The graph stores metadata and equations |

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
| CQ4. Roles (Moderator/Chair) | ✅ Included |
| CQ5. Follow-up actions | ❌ Excluded |
| CQ6. Trends and comparisons | ✅ Included |

---

## Step 2: Consider reusing existing ontologies

> Review the concepts to reuse from existing ontologies and decide what to extend for this project.

---

## 1. Review Candidates for Reuse

### 1.1 Phase 1 Ontology

| Item | Description |
| --- | --- |
| Domain | 3GPP RAN1 TDoc metadata |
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
| **AgendaItem** | CQ1-4, CQ4 (resolutions and moderator by agenda item) | ✅ Required |
| **Company** | CQ3, CQ4 (contributions and moderators by company) | ✅ Required |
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

The current [meeting identifier parser](../../../../../../../../scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/report_parser.py) uses the Phase-1 identity rules. The [loader](../../../../../../../../scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/01_load_decisions.py) matches JSON-LD `madeAt` exactly against `Meeting.id`. The meeting format suffix remains part of the identity, and Phase-1 supplies the meeting nodes. See the [Phase-2 README](../README.md) for current meeting linkage. For technical changes, follow the implementation and review rules in [AGENTS.md](../../../../../../reference/AGENTS.md) §3.1 and check evidence, impact, execution, counterexamples, and regressions.

**Original canonical matching.** The old RAN1 loader used `MATCH` on `canonicalMeetingNumber` to link resolutions to both RAN1#100 and RAN1#100-e. At the time, there were zero meetings with a NULL ID, zero orphan resolutions, and zero orphan tables. Phase-1 DQ Tier 4 CQ `CQ-RAN1-P1-DQ-T4-05` checked for meetings with a NULL ID. These counts and dual links document the old behavior, distinct from the current exact `Meeting.id` match.

The earlier loaders for RAN2–5 used `MERGE + _normalize_canonical_meeting + ON CREATE SET m.id` to create meetings absent from Phase-1, such as RAN3#103/103bis/97 or RAN2#101bis. Compare current implementation and run results for the exact scope each WG creates and loads.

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

### 5.2 Notes

- Define new classes and relationships in Steps 3–5.
- Define how reused classes and relationships connect to new concepts in Step 5.

---

## Step 3: List important terms

> List the concepts and terms needed to describe them before separating class and property candidates.

---

## 1. Purpose of Step 3

- List the **nouns and verbs** used in the domain.
- Treat them as candidates **without distinguishing classes and properties** yet.
- Check whether they can actually be extracted from the Final Report body.

---

## 2. Data Source

| Item | Description |
| --- | --- |
| Sample | RAN1#112, #120, #122 |
| Format | Word documents (English) |
| Scope | Body only, excluding annexes |

---

## 3. Terms

### 3.1 Resolutions

| Term | Multiple instances? | Independent object? | Classification |
| --- | --- | --- | --- |
| **Agreement** | ✅ (see Step 3 §2 sample) | ✅ | ✅ Class |
| **Conclusion** | ✅ (see Step 3 §2 sample) | ✅ | ✅ Class |
| **Working Assumption** | ✅ (see Step 3 §2 sample) | ✅ | ✅ Class |

### 3.2 Sources for roles

| Term | Final Report Pattern | Related CQ |
| --- | --- | --- |
| **Summary** | `[R1-XXX] Moderator Summary ... Moderator (Company)` | CQ4-1, CQ4-2, CQ4-3 |
|  | `[R1-XXX] FL summary ... Moderator (Company)` |  |
|  | `[R1-XXX] FL Summary #N ... Feature Lead (Company)` |  |
| **Session Notes** | `[R1-XXX] Session notes for X.X Ad-hoc Chair (Company)` | CQ4-4, CQ4-5 |

### 3.3 Roles

| Term | Description | Source | Related CQ |
| --- | --- | --- | --- |
| **Moderator** | Discussion facilitator | Summary | CQ4-1, CQ4-2, CQ4-3 |
| **Ad-hoc Chair** | Session manager | Session Notes | CQ4-4, CQ4-5 |

**Normalize the moderator terminology**

Final Reports use two expressions for the same role:

| Final Report wording | Pattern example |
| --- | --- |
| **Moderator** | `Moderator (Ericsson)`, `Moderator Summary` |
| **Feature Lead (FL)** | `FL summary`, `FL Summary #1`, `Feature Lead (ZTE)` |

Both expressions describe the same role, represented as **Moderator** in the ontology.

### 3.4 Relationships

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **references** | A Resolution cites a Tdoc | CQ2-1, CQ2-2 |
| **madeAt** | Meeting that produced the Resolution | CQ1-1, CQ1-2, CQ1-3 |
| **resolutionBelongsTo** | A Resolution belongs to an AgendaItem | CQ1-4 |
| **promotedTo** | A WorkingAssumption becomes an Agreement | - |
| **moderatedBy** | Company that moderated a Summary | CQ4-1, CQ4-2 |
| **chairedBy** | Company that chaired a Session Notes discussion | CQ4-4, CQ4-5 |
| **hasFigure** | Resolution references a Figure | - |
| **hasTable** | Table associated with the Resolution | - |
| **hasChart** | A Resolution references a Chart | - |
| **containedIn** | Meeting containing the Figure or Table | - |

*The design uses `resolutionBelongsTo` to distinguish it from Phase-1 `belongsTo` (Tdoc → AgendaItem).*

### 3.5 Attributes

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **content** | Resolution body text | CQ2-3 (comeback pattern) |
| **contentWithEquations** | Resolution body with LaTeX equations | - |
| **resolutionId** | Unique Resolution identifier | All |
| **sequence** | Order within an agenda item | CQ1 |
| **sessionContext** | Session information | - |
| **note** | Additional Resolution information | - |
| **hasFFS** | Includes "For Further Study" | - |
| **hasTBD** | Includes "To Be Determined" | - |
| **roundNumber** | Summary round number (#1, #2) | - |

### 3.6 Embedded Content

| Term | Final Report Pattern | Related CQ |
| --- | --- | --- |
| **Figure** | Caption pattern `Figure {number}:` (`caption.FIGURE`) | - |
| **Table** | Caption pattern `Table {number}:` (`caption.TABLE`) | - |
| **Chart** | `<c:chart>` XML object | - |
| **Equation** | OMML (`<m:oMath>`) equation object | - |

**Storage design:**

| Item | Graph | Separate storage |
| --- | --- | --- |
| Figure | ID, caption, filePath | Original image file |
| Table | ID, caption, filePath, embedded equations in LaTeX | Original structure (HTML) |
| Chart | ID, caption, chartPath, chartType | Original XML file |
| Equation | LaTeX text inline in the resolution content | None |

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

### CQ4: Roles

| CQ | Required Terms |
| --- | --- |
| 4-1 ~ 4-3 | Summary, Moderator, moderatedBy |
| 4-4 ~ 4-5 | Session Notes, Ad-hoc Chair, chairedBy |

### CQ6: Trends and comparisons

| CQ | Required Terms |
| --- | --- |
| 6-1–6-3 | CQ1, CQ3, CQ4 terms and madeAt (time series) |

---

## 5. Summary

### 5.1 Term List

| Category | Terms |
| --- | --- |
| **Resolution** | Agreement, Conclusion, Working Assumption |
| **Role Source** | Summary, Session Notes |
| **Role** | Moderator, Ad-hoc Chair |
| **Relationship** | references, madeAt, resolutionBelongsTo, promotedTo, moderatedBy, chairedBy, hasFigure, hasTable, hasChart, containedIn |
| **Property** | content, contentWithEquations, resolutionId, sequence, sessionContext, note, hasFFS, hasTBD, roundNumber  |
| **Embedded Content** | Figure, Table, Chart, Equation |

### 5.2 Validation

| Check | Result |
| --- | --- |
| Do all terms fall within the Step 1 scope? | ✅ |
| Terms needed to answer CQs? | ✅ |
| Can the terms be extracted from Final Reports? | ✅ |

---

## Step 4: Define classes and hierarchies

> Define classes and their hierarchy, then verify that each subtype fits its parent class.

---

## 1. Purpose of Step 4

- **Finalize the classes** among terms listed in Step 3.
- Define the hierarchy using **is-a (inheritance)**.
- Define properties in Step 5.

---

## 2. Class Criteria

> Use classes for independent objects and properties for their characteristics.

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

### 3.2 Terms for role sources

| Term | Multiple instances? | Independent object? | Class? |
| --- | --- | --- | --- |
| **Summary** | ✅ | ✅ (TDoc) | ✅ Class (TDoc subclass) |
| **Session Notes** | ✅ | ✅ (TDoc) | ✅ Class (TDoc subclass) |

Both are TDocs with additional relationships (moderatedBy, chairedBy), so the schema defines them as **TDoc subclasses**.

### 3.3 Role terms

| Term | Multiple instances? | Independent object? | Class? |
| --- | --- | --- | --- |
| Moderator | ? | ? | ❌ No |
| Ad-hoc Chair | ? | ? | ❌ No |

**Rationale**:

- Moderators and ad-hoc chairs are modeled as roles, not independent objects.
- Link a Summary to the company that moderated the discussion using **moderatedBy**.
- Link Session Notes to the company that chaired the session using **chairedBy**.

Step 5 therefore defines roles through relationships rather than classes.

### 3.4 Other Terms

| Term | Decision |
| --- | --- |
| references, madeAt, resolutionBelongsTo, moderatedBy, chairedBy | ❌ Relationships (Step 5) |
| content, resolutionId, sequence, note, hasFFS, hasTBD, roundNumber | ❌ Properties (Step 5) |

---

## 4. New Classes in Phase 2

### 4.1 Resolution Hierarchy

| Class | Definition | Number of instances (sample) |
| --- | --- | --- |
| **Resolution** (abstract) | Technical resolution made at a meeting | - |
| **├─ Agreement** | Technical agreement | See Appendix A [P2-V01] |
| **├─ Conclusion** | Conclusion of a discussion | See Appendix A [P2-V02] |
| **└─ WorkingAssumption** | Provisional assumption that can later become an Agreement | See Appendix A [P2-V03] |

**Why Resolution is a superclass:**

- The three subclasses share properties (such as content and note) and relationships (references, madeAt, and resolutionBelongsTo).
- CQs can query all three types together for Resolutions matching given conditions.

### 4.2 TDoc extensions

| Class | Definition | Superclass | Number of instances (sample) |
| --- | --- | --- | --- |
| **Summary** | Discussion summary (moderator or feature lead) | TDoc | See Appendix A [P2-V04] |
| **SessionNotes** | Discussion record by session | TDoc | See Appendix A [P2-V05] |

**Why they are TDoc subclasses**:

- Phase-1 already defines CR and LS as subclasses of TDoc.
- Summary and SessionNotes inherit common TDoc properties such as tdocNumber and title.
- Their additional relationships (moderatedBy, chairedBy) distinguish them from TDoc.

### 4.3 Embedded Content Classes

| Class | Definition | Stored in Graph DB | Separate storage |
| --- | --- | --- | --- |
| **Figure** | Image embedded in the document | ID, caption, filePath | Original image file |
| **Table** | Table embedded in the document | ID, caption, filePath, equations | Original HTML |
| **Chart** | Chart embedded in the document | ID, caption, chartPath, chartType | Original XML file |

**Why these are separate classes**:

- Figures, tables, and charts can have multiple instances and relationships to resolutions.
- Extraction includes substantive technical figures, tables, and charts inside a resolution, with or without captions. It excludes elements used only for layout. Step 7 defines the identification rules.
- Chart data are stored as XML rather than an image, so charts have a separate class.

**Why Equation is not a class**:

- An equation is part of the resolution content, rather than an independent object.
- LaTeX text appears inline in the content property (`$...$`).

---

## 5. Full Class Hierarchy

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN1 Meeting Ontology                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  Tdoc (Phase 1)                   Resolution (new in Phase 2)   │
│  ├── CR (Phase-1)                 ├── Agreement ⭐              │
│  ├── LS (Phase-1)                 ├── Conclusion ⭐             │
│  ├── Summary ⭐                 └── WorkingAssumption ⭐       │
│  └── SessionNotes ⭐                                            │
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
│  Figure ⭐    Table ⭐    Chart ⭐                             │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

⭐ = New Phase 2 class

*Figure, Table, and Chart are independent classes with no shared superclass. Each defines the shared fields caption and containedIn separately.*

---

## 6. Summary

### 6.1 New Classes in Phase 2

| Hierarchy | Classes |
| --- | --- |
| **Resolution hierarchy** | Resolution (abstract), Agreement, Conclusion, WorkingAssumption |
| **TDoc extensions** | Summary, SessionNotes |
| **Embedded Content** | Figure, Table, Chart |

### 6.2 Terms Not Defined as Classes

| Term | Reason | Representation |
| --- | --- | --- |
| Moderator, Ad-hoc Chair | Role, not an independent object | Defined as a relationship in Step 5 |
| references, madeAt, and related terms | Relationship | Step 5 |
| content, note, and related terms | Attribute | Step 5 |

---

## Step 5: Define properties (slots)

> Define each class's characteristics and relationships to other entities as properties.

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
| resolutionId | String | Unique resolution identifier (e.g., AGR-112-8.1-001) |
| content | String | Resolution body with equations replaced by `[EQUATION]` markers. **Used for text-to-Cypher search**. |
| contentWithEquations | String | Resolution body with inline LaTeX equations. **Used for answer generation and UI rendering**. |
| sequence | Integer | Order within an agenda item |
| sessionContext | String | Session details (e.g., "Thursday session", "Online") |
| note | String | Additional explanation (Note: ...) |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| references | Tdoc | Tdoc referenced by the Resolution |
| madeAt | Meeting | Meeting where the Resolution was made. Match JSON-LD `madeAt` to Phase 1 `Meeting.id` exactly |
| resolutionBelongsTo | AgendaItem | Agenda item containing the Resolution |
| hasFigure | Figure | Figure associated with the Resolution |
| hasTable | Table | Table referenced by the Resolution |
| hasChart | Chart | Chart referenced by the Resolution |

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
| hasConsensus | Boolean | Rule-based result from designated no-consensus patterns in the conclusion text |

### 3.4 WorkingAssumption

Inherits Resolution properties and adds the following.

**Additional object property**

| Property | Range | Description |
| --- | --- | --- |
| promotedTo | Agreement | Links to the resulting Agreement |

---

## 4. Properties of the TDoc extensions

### 4.1 Summary

Inherits Phase-1 TDoc properties and adds the following.

**Additional datatype property**

| Property | Type | Description |
| --- | --- | --- |
| summaryType | Enum (FL, Moderator) | Summary type |
| roundNumber | Integer | Round number (0, 1, 2, ...) |

**Additional object property**

| Property | Range | Description |
| --- | --- | --- |
| moderatedBy | Company | Moderator's company |

### 4.2 SessionNotes

Inherits Phase-1 TDoc properties.

**Additional data properties**: None

**Additional object property**

| Property | Range | Description |
| --- | --- | --- |
| chairedBy | Company | Ad-hoc chair's company |

---

## 5. Properties of Embedded Content Classes

### 5.1 Figure

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| figureId | String | Unique figure identifier (e.g., FIG-112-001) |
| caption | String | Figure caption text |
| filePath | String | Path to the original image file |
| figureNumber | String | Original figure number (e.g., "Figure 1") |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the figure |

### 5.2 Table

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| tableId | String | Unique table identifier (e.g., TBL-112-001) |
| caption | String | Table caption text |
| filePath | String | Path to the original table file (HTML) |
| tableNumber | String | Original table number (e.g., "Table 7.8-1") |
| equations | String (multi-valued) | LaTeX equations in table cells |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the Table |

### 5.3 Chart

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| chartId | String | Unique chart identifier (e.g., CHT-112-001) |
| caption | String | Chart caption text |
| chartPath | String | Path to the chart XML file |
| chartType | String | Chart type (scatterChart, lineChart, barChart, pieChart, etc.) |
| chartNumber | String | Original number (e.g., "6.3.2-1") |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the chart |

### 5.4 Equation handling

| Item | Value |
| --- | --- |
| Source format | OMML (`<m:oMath>`) |
| Stored format | LaTeX (`$...$`) |
| Conversion | Convert OMML to LaTeX with Pandoc through a temporary DOCX |
| Storage | Inline in Resolution `contentWithEquations` and Table `equations` |

---

## 6. Full List of New Phase 2 Object Properties

| # | Property | Domain | Range | Description |
| --- | --- | --- | --- | --- |
| 1 | references | Resolution | Tdoc | Tdoc referenced by the Resolution |
| 2 | madeAt | Resolution | Meeting | Meeting where the Resolution was made |
| 3 | resolutionBelongsTo | Resolution | AgendaItem | Agenda item containing the Resolution |
| 4 | hasResolutions | AgendaItem | Resolution | Resolutions on the agenda item (inverse relationship) |
| 5 | promotedTo | WorkingAssumption | Agreement | Transition from working assumption to agreement |
| 6 | moderatedBy | Summary | Company | Moderator's company |
| 7 | chairedBy | SessionNotes | Company | Ad-hoc chair's company |
| 8 | hasFigure | Resolution | Figure | Figure referenced by the Resolution |
| 9 | hasTable | Resolution | Table | Table referenced by the resolution |
| 10 | hasChart | Resolution | Chart | Chart referenced by the resolution |
| 11 | containedIn | Figure, Table, Chart | Meeting | Meeting containing the figure, table, or chart |

---

## 7. Full List of New Phase 2 Datatype Properties

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | resolutionId | Resolution | String | Unique Resolution identifier |
| 2 | content | Resolution | String | Resolution body with equations replaced by `[EQUATION]` markers. **Used for text-to-Cypher search**. |
| 3 | contentWithEquations | Resolution | String | Resolution body with inline LaTeX equations. **Used for answer generation and UI rendering**. |
| 4 | sequence | Resolution | Integer | Order within the same agenda item |
| 5 | sessionContext | Resolution | String | Session information |
| 6 | note | Resolution | String | Additional explanation |
| 7 | hasFFS | Agreement | Boolean | Whether FFS appears |
| 8 | hasTBD | Agreement | Boolean | Whether TBD appears |
| 9 | hasConsensus | Conclusion | Boolean | Rule-based result from designated no-consensus patterns |
| 10 | summaryType | Summary | Enum | Summary type (FL/Moderator) |
| 11 | roundNumber | Summary | Integer | Round number |
| 12 | figureId | Figure | String | Unique figure identifier |
| 13 | caption | Figure, Table, Chart | String | Caption text |
| 14 | filePath | Figure, Table | String | Path to the original file |
| 15 | figureNumber | Figure | String | Figure number in the source |
| 16 | tableId | Table | String | Unique table identifier |
| 17 | tableNumber | Table | String | Original table number |
| 18 | equations | Table | String (multi-valued) | Equations in the table (LaTeX) |
| 19 | chartId | Chart | String | Unique chart identifier |
| 20 | chartPath | Chart | String | Path to the chart XML file |
| 21 | chartType | Chart | String | Chart type |
| 22 | chartNumber | Chart | String | Original number |

Figure, Table, and Chart already use caption and containedIn, so no further fields are needed.

---

## 8. Using content and contentWithEquations

The two fields serve different purposes in resolution search and answer generation.

### 8.1 Purpose of each field

| Phase | Field | Rationale |
| --- | --- | --- |
| **Search (text-to-Cypher)** | content | Apply text conditions to the body, with equations marked as `[EQUATION]` |
| **Answer generation (LLM context)** | COALESCE(contentWithEquations, content) | Use the LaTeX version when available and the plain body otherwise |
| **UI rendering** | COALESCE(contentWithEquations, content) | Render the body and any LaTeX equations |

### 8.2 Workflow

```
1. Generate a Cypher query from the user's question.
2. Find the resolution by its content field in the Cypher query.
3. Pass contentWithEquations to the model when present and content otherwise.
4. Generate an answer using the selected text and associated evidence.
5. Display the selected text and render any LaTeX equations in the UI.

```

### 8.3 Example

**Search Cypher**:

```
MATCH (r:Agreement)
WHERE r.content CONTAINS 'processing time'
RETURN r.resolutionId, COALESCE(r.contentWithEquations, r.content)
LIMIT 5

```

*The WHERE clause uses `content` and the RETURN clause uses `COALESCE(r.contentWithEquations, r.content)`.*

---

## Step 6: Define constraints (facets)

> Specify the type, range, and count for property values so the input and validation rules agree.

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
| content | String | 1 | ✅ | Resolution body for search and queries, with equations replaced by `[EQUATION]` |
| contentWithEquations | String | 0..1 | ❌ | Resolution body with LaTeX equations for rendering. Null if the resolution has no equations. See Appendix A [P2-V09] for historical coverage |
| sequence | Integer | 1 | ✅ | Order within the same agenda item, derivable from resolutionId (e.g., 001 in AGR-112-8.1-001) |
| sessionContext | String | 0..1 | ❌ | Session details (e.g., "Thursday session", "Online") |
| note | String | 0..1 | ❌ | Additional explanation |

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
| hasConsensus | Boolean | 0..1 | ❌ | Rule-based result from designated no-consensus patterns. See Appendix A [P2-V10] for coverage |

### 3.4 WorkingAssumption

Inherits Resolution properties and adds no datatype properties.

### 3.5 Summary

Inherits Phase-1 TDoc properties and adds the following.

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| summaryType | Enum | 1 | ✅ | FL, Moderator |
| roundNumber | Integer | 0..1 | ❌ | min: 0 |

### 3.6 SessionNotes

Inherits Phase-1 TDoc properties and adds no data properties.

### 3.7 Figure

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| figureId | String | 1 | ✅ | Primary key. Pattern `FIG-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Figure caption if present |
| filePath | String | 0..1 | ❌ | Original image path, when the image is available |
| figureNumber | String | 0..1 | ❌ | Original figure number |

### 3.8 Table

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| tableId | String | 1 | ✅ | Primary key, pattern: `TBL-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Table caption, if present |
| filePath | String | 1 | ✅ | Path to the original HTML file |
| tableNumber | String | 0..1 | ❌ | Original table number |
| equations | String (multi-valued) | 0..* | ❌ | LaTeX equations in table cells |

### 3.9 Chart

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| chartId | String | 1 | ✅ | Primary key. Pattern `CHT-{meeting}-{seq}` |
| caption | String | 1 | ✅ | Chart caption |
| chartPath | String | 1 | ✅ | Chart XML path |
| chartType | String | 1 | ✅ | Chart type |
| chartNumber | String | 0..1 | ❌ | Original number |

---

## 4. Object Property Facet

### 4.1 Resolution Relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| references | Resolution | Tdoc | 0..* | ❌ | - |
| madeAt | Resolution | Meeting | 1..* | ❌ | - |
| resolutionBelongsTo | Resolution | AgendaItem | 1 | ✅ | hasResolutions |
| hasFigure | Resolution | Figure | 0..* | ❌ | - |
| hasTable | Resolution | Table | 0..* | ❌ | - |
| hasChart | Resolution | Chart | 0..* | ❌ | - |

### 4.2 Additional WorkingAssumption relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| promotedTo | WorkingAssumption | Agreement | 0..1 | ✅ | - |

### 4.3 Summary relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| moderatedBy | Summary | Company | 1 | ✅ | - |

### 4.4 SessionNotes relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| chairedBy | SessionNotes | Company | 1 | ✅ | - |

### 4.5 AgendaItem inverse relationships (Phase-1 extension)

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| hasResolutions | AgendaItem | Resolution | 0..* | ❌ | resolutionBelongsTo |

### 4.6 Embedded content relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| containedIn | Figure, Table, Chart | Meeting | 1 | ✅ | - |

---

## 5. Required Properties

### 5.1 Required Datatype Properties

| Class | Required Properties |
| --- | --- |
| Resolution | resolutionId, content, sequence |
| Agreement | (inherited) |
| Conclusion | (inherited) |
| WorkingAssumption | (inherited) |
| Summary | summaryType |
| SessionNotes | - |
| Figure | figureId |
| Table | tableId, filePath |
| Chart | chartId, caption, chartPath, chartType |

### 5.2 Required Object Properties

| Class | Required Properties |
| --- | --- |
| Resolution | madeAt, resolutionBelongsTo |
| Summary | moderatedBy |
| SessionNotes | chairedBy |
| Figure | containedIn |
| Table | containedIn |
| Chart | containedIn |

---

## 6. Functional Properties

Object properties that allow a single value:

| Property | Domain | Range | Description |
| --- | --- | --- | --- |
| resolutionBelongsTo | Resolution | AgendaItem | A Resolution belongs to only one agenda item |
| promotedTo | WorkingAssumption | Agreement | WorkingAssumption to Agreement is one to one |
| moderatedBy | Summary | Company | One company moderates the Summary |
| chairedBy | SessionNotes | Company | One company chairs the SessionNotes session |
| containedIn | Figure, Table, Chart | Meeting | Each figure, table, or chart belongs to one meeting |

---

## 7. Inverse Properties

| Forward | Inverse | Description |
| --- | --- | --- |
| resolutionBelongsTo | hasResolutions | Resolution ↔ AgendaItem |

---

## Step 7: Instance generation specification

> Create individual instances according to the classes and properties, then verify the results with the chosen questions.

---

## 1. Purpose of Step 7

- Define **instance creation rules** for the classes from Step 4.
- **ID generation:** Patterns for instance identifiers.
- **Data source mapping:** How Final Report content becomes property values.
- **Example instances** illustrate the properties from the design. For the actual generated format, see the current generator and Step-1 output contract.

---

## 2. Instance Status

| Phase | Data sources | Historical status |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | ✅ Implemented |
| **Phase-2** | **Final Report (Word)** | ✅ Complete |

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
| Agreement | resolutionId | `AGR-{meeting}-{agenda}-{seq}` | AGR-112-8.1-001 |
| Conclusion | resolutionId | `CON-{meeting}-{agenda}-{seq}` | CON-112-9.2-001 |
| WorkingAssumption | resolutionId | `WA-{meeting}-{agenda}-{seq}` | WA-112-8.1-001 |

**ID components:**

- `{meeting}` is the meeting number (e.g., 112, 120, 122).
- `{agenda}`: Agenda item number (e.g., 8.1, 9.2.1).
- `{seq}`: Sequence number within the agenda item (001, 002, ...).

### 3.3 IDs for the TDoc extensions

| Class | ID property | Pattern | Example | Source |
| --- | --- | --- | --- | --- |
| Summary | tdocNumber | `R1-\d{7}` | R1-2302021 | TDoc reference in the Final Report |
| SessionNotes | tdocNumber | `R1-\d{7}` | R1-2302051 | TDoc reference in the Final Report |

*Summary and SessionNotes are TDoc subclasses, so reuse the existing tdocNumber as their IDs.*

### 3.4 Embedded Content ID

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Figure | figureId | `FIG-{meeting}-{seq}` | FIG-112-001 |
| Table | tableId | `TBL-{meeting}-{seq}` | TBL-112-001 |
| Chart | chartId | `CHT-{meeting}-{seq}` | CHT-114b-001 |

**ID components:**

- `{meeting}` is the meeting number (e.g., 112, 120, 122).
- `{seq}`: Sequence number within the meeting (001, 002, ...).

---

## 4. Data Source Mapping

### 4.1 Resolution Mapping

**Source**: Final Report body

| Relationship | Source | Transformation |
| --- | --- | --- |
| references → TDoc | Reference in content | Normalize and deduplicate numbers read by `decision_marks.tdoc_ids(content, r"\d", "7")` |
| madeAt → Meeting | Document metadata | Store the meeting URI under the Phase 1 identity rules in `madeAt` and match the same `Meeting.id` in the loader |
| resolutionBelongsTo → AgendaItem | Section header | Extract the agenda item number |
| hasFigure → Figure | Range of body blocks in the decision | Link FIG instances in the same meeting whose `paragraph_index` falls within `body_blocks`, the half-open range from the marker block to the end of the decision body |
| hasTable → Table | Range of body blocks in the decision | Link TBL instances in the same meeting whose `paragraph_index` falls within `body_blocks` |
| hasChart → Chart | Resolution body block range | Link same-meeting CHT instances whose `paragraph_index` falls within `body_blocks` |

*hasFigure, hasTable, and hasChart use the decision's body block range rather than comparing identifiers such as `Figure N`, `Table N`, or `Chart N` in the text to captions. Those text references often point to a TS, TR, or another TDoc, and Final Report caption numbers can repeat in a meeting. For RAN1#111, a table reference in a proposal for TR 38.864 would have linked `AGR-111-9.7.1-002` to 19 tables by caption number, though only `TBL-111-013` was in the decision body. Step 1 explains the block range calculation.*

**When a references → Tdoc match fails:**

| Condition | Handling |
| --- | --- |
| Extracted TDoc number exists in Phase 1 | Create a references relationship to the existing instance |
| Extracted TDoc number is absent from Phase 1, e.g., another WG's document | Omit the references relationship and log the case |

*Normalize numbers read from the body to `R{WG}-{seven digits}`. Link only to matching Phase-1 TDoc identities. Check references outside the input scope separately against material from the relevant WG.*

**Historical canonical matching examples:**

| Final Report filename | Extracted meeting number | Match target (Phase-1) | Linked meeting |
| --- | --- | --- | --- |
| Final_Minutes_report_RAN1_112_v100.docx | RAN1#112 | canonicalMeetingNumber = "RAN1#112" | RAN1#112 |
| Final_Minutes_report_RAN1_120_v100.docx | RAN1#120 | canonicalMeetingNumber = "RAN1#120" | RAN1#120 |
| Final_Minutes_report_RAN1_100-e_v100.docx | RAN1#100 | canonicalMeetingNumber = "RAN1#100" | RAN1#100, RAN1#100-e |

*The table shows the historical canonical match to both meetings. A canceled in-person meeting and its replacement electronic meeting have separate identities and TDoc lists. Follow the [Phase-1 meeting identity explanation](../../phase-1/README.md#ran1-data-characteristics) to check the records. The current loader links each report to one exact meeting ID.*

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
| 1 | `no [zero or one word] consensus` | "no consensus", "no RAN1 consensus" |
| 2 | `not [0–1 intervening words] consensus` | "not consensus", "currently not consensus" |
| 3 | `did not reach consensus` |  |
| 4 | `could not reach consensus` |  |
| 5 | `has not reached consensus` |  |
| 6 | `lack of consensus` |  |

*"Not supported" indicates an outcome of non-support, rather than a lack of consensus, so it does not set hasConsensus to false.*

### 4.4 Additional WorkingAssumption Mapping

| Relationship | Source | Mapping rule |
| --- | --- | --- |
| promotedTo → Agreement | content | Link to the Agreement when the `changed to an agreement` pattern matches |

### 4.5 Summary mapping

**Source**: TDoc references in the Final Report body

**Patterns:**

```
Title contains: "FL summary" OR "Moderator summary" OR "Moderator Summary"
Source pattern: "Moderator (Company)" OR "Feature Lead (Company)"

```

| Property | Source | Mapping rule |
| --- | --- | --- |
| tdocNumber | TDoc reference | `R1-\d{7}` pattern |
| summaryType | Title pattern | Map `FL summary` to FL and `Moderator` to Moderator |
| roundNumber | Title pattern | Extract N from `#N` or `Round N` |

| Relationship | Source | Mapping rule |
| --- | --- | --- |
| moderatedBy → Company | Source pattern | Extract company from `Moderator (Company)` |

### 4.6 Mapping for SessionNotes

**Source**: TDoc references in the Final Report body

**Identification pattern**:

```
Title contains: "Session notes"
Source pattern: "Ad-hoc Chair (Company)" OR "Ad-Hoc Chair (Company)"

```

| Property | Source | Mapping rule |
| --- | --- | --- |
| tdocNumber | TDoc reference | `R1-\d{7}` pattern |

| Relationship | Source | Mapping rule |
| --- | --- | --- |
| chairedBy → Company | Source pattern | Extract company from `Ad-hoc Chair (Company)` |

### 4.7 Mapping for figures

**Source**: Final Report word/media/ and report body

**Identification criteria:**

1. Caption-based: a title paragraph (`caption.FIGURE`) with a colon or dash after `Figure {number}`.
2. Structure-based: other figure units in the body (`docx_figures.report_units`). These include DrawingML and VML images, non-equation OLE objects such as Visio, grouped shapes, drawing canvases, SmartArt, and chartex. Units inside table cells or text boxes count. The parser applies no minimum size and checks body blocks, excluding headers and footers.

*The parser excludes the cover (before `docx_figures.cover_end`, including the 3GPP logo) and everything from the start of the annex. Equation images, equation OLE objects, ungrouped shapes, and text boxes do not count as figures on their own. A DrawingML chart without an image is extracted as a Chart. Each component of a multi-component unit produces its own Figure.*

| Property | Source | Mapping rule |
| --- | --- | --- |
| figureId | Generated | `FIG-{meeting}-{seq}` |
| caption | Body pattern | `Figure {number}: {title}` or `Figure {number}` without a title |
| filePath | word/media/ | Saved image path or the unit XML path if it contains only shapes |
| figureNumber | Caption pattern | `Figure {number}` when titled, using the same number syntax as table captions |

| Relationship | Source | Mapping rule |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract meeting number from filename |

### 4.8 Mapping for tables

**Source**: Final Report body `<w:tbl>`

**Identification criteria:**

1. Caption-based: a `Table {number}` title paragraph (`caption.TABLE`) within three paragraphs preceding the table. The number grammar is shared with TDoc captions and accepts annex prefixes, letter suffixes, placeholders, and Roman numerals (`7.8-1`, `6.1.1-x`, `A.3-1`, `7.3.1.1.2-5E`, `X.12`). A grammar accepting only digits, periods, and hyphens split the RAN1#111 caption at `6.1.1`, treating `x: …` as the title.
2. Structure-based: Select an uncaptioned `<w:tbl>` with more than three rows and containing numbers or equations, excluding agenda and schedule patterns.

*Note: Exclude tables used only for formatting, including agendas, schedules, and TDoc lists.*

| Property | Source | Conversion rule |
| --- | --- | --- |
| tableId | Generated | `TBL-{meeting}-{seq}` |
| caption | Body text pattern | `Table {number}: {title}`, or `Table {number}` if the title is absent |
| filePath | Saved conversion | HTML file path |
| tableNumber | Caption pattern | `Table {number}` (e.g., `Table 6.1.1-x` and `Table A.3-1`) |
| equations | OMML within table cells | List after converting to LaTeX |

| Relationship | Source | Transformation |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |

### 4.9 Mapping for charts

**Source**: `<w:drawing>` containing `<c:chart>` in the Final Report body

**Identification rule**: A drawing with `<c:chart>` and no `<a:blip>`

| Property | Source | Conversion rule |
| --- | --- | --- |
| chartId | Generated | `CHT-{meeting}-{seq}` |
| caption | Body pattern | Extract caption from the paragraph after the drawing |
| chartPath | word/charts/ | Chart XML path |
| chartType | Chart XML | Extract from tags such as `<c:scatterChart>` and `<c:lineChart>` |
| chartNumber | Caption pattern | Extract the number pattern (e.g., "6.3.2-1") |

| Relationship | Source | Transformation |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |

### 4.10 Handling equations

| Item | Value |
| --- | --- |
| Source format | OMML (`<m:oMath>`) |
| Stored format | LaTeX (`$...$`) |
| Conversion | Convert OMML to LaTeX with Pandoc through a temporary DOCX |
| Storage | Inline in Resolution `contentWithEquations` and Table `equations` |

### 4.11 Handling null values

| Property or relationship | Condition | Handling | Log level |
| --- | --- | --- | --- |
| content | Parsing fails | Do not create a Resolution instance | ERROR |
| contentWithEquations | No equations | Keep null as expected | - |
| contentWithEquations | Equation conversion fails | Keep null and write a log entry | WARNING |
| references | TDoc number absent from Phase 1 instances | Skip only this reference (see §4.1) | WARNING |
| references | TDoc number parsing fails | Skip only this reference | WARNING |
| caption (Figure/Table) | No caption | Keep null as expected | - |
| moderatedBy | Company match fails | Do not create the Summary instance | ERROR |
| chairedBy | Company match fails | Do not create the SessionNotes instance | ERROR |

**Rules:**

- `content` for Resolution, `moderatedBy` for Summary, and `chairedBy` for SessionNotes are required (cardinality 1). When the value is unavailable, the parser omits the instance.
- `contentWithEquations` and `caption` are optional (cardinality 0..1), so null is valid.
- Each Summary and SessionNotes must match a company because moderatedBy and chairedBy have cardinality 1. A failed match is a parsing error. Use the parsing log for measured counts.

---

## 5. Example Instances

These examples illustrate the original design. The current generator uses URIs with the meeting identity, such as `tdoc:meeting/RAN1_112` and `tdoc:agenda/112-8.1`. For role documents, `belongsTo` follows the registered Phase-1 agenda item and `reportedUnderAgenda` records where the report placed them. The equation field is emitted when it differs from the plain text.

### 5.1 Agreement Example

```json
{
  "@type": "Agreement",
  "resolutionId": "AGR-112-8.1-001",
  "content": "<illustrative content; generated locally from the source>",
  "contentWithEquations": "<illustrative contentWithEquations; generated locally from the source>",
  "sequence": 1,
  "note": "<illustrative note; generated locally from the source>",
  "hasFFS": false,
  "hasTBD": false,
  "references": [
    { "@id": "tdoc:R1-2302088" },
    { "@id": "tdoc:R1-2302089" }
  ],
  "resolutionBelongsTo": { "@id": "tdoc:agenda/112-8.1" },
  "madeAt": { "@id": "meeting:RAN1#112" },
  "hasFigure": [
    { "@id": "figure:FIG-112-001" }
  ],
  "hasTable": [
    { "@id": "table:TBL-112-001" }
  ]
}

```

### 5.2 Conclusion Example

```json
{
  "@type": "Conclusion",
  "resolutionId": "CON-112-9.2-001",
  "content": "<illustrative content; generated locally from the source>",
  "contentWithEquations": "<illustrative contentWithEquations; generated locally from the source>",
  "sequence": 1,
  "hasConsensus": true,
  "resolutionBelongsTo": { "@id": "tdoc:agenda/112-9.2" },
  "madeAt": { "@id": "meeting:RAN1#112" }
}

```

### 5.3 WorkingAssumption Example

```json
{
  "@type": "WorkingAssumption",
  "resolutionId": "WA-112-8.1-001",
  "content": "<illustrative content; generated locally from the source>",
  "contentWithEquations": "<illustrative contentWithEquations; generated locally from the source>",
  "sequence": 1,
  "resolutionBelongsTo": { "@id": "tdoc:agenda/112-8.1" },
  "madeAt": { "@id": "meeting:RAN1#112" },
  "promotedTo": { "@id": "resolution:AGR-113-8.1-005" }
}

```

### 5.4 Summary example

```json
{
  "@type": "Summary",
  "tdocNumber": "R1-2302021",
  "title": "FL summary #2 of SPS PDSCH dropping",
  "summaryType": "FL",
  "roundNumber": 2,
  "moderatedBy": { "@id": "company:ericsson" },
  "belongsTo": { "@id": "agenda:8.1" },
  "presentedAt": { "@id": "meeting:RAN1#112" }
}

```

### 5.5 SessionNotes example

```json
{
  "@type": "SessionNotes",
  "tdocNumber": "R1-2302051",
  "title": "Session notes for AI 6.2.1.1 – AI/ML for CSI",
  "chairedBy": { "@id": "company:qualcomm" },
  "belongsTo": { "@id": "agenda:6.2.1.1" },
  "presentedAt": { "@id": "meeting:RAN1#112" }
}

```

### 5.6 Figure examples

```json
{
  "@type": "Figure",
  "figureId": "FIG-112-001",
  "caption": "<illustrative caption; generated locally from the source>",
  "filePath": "ontology/output/tsg/RAN/formal/figures/RAN1/RAN1_112/image1.png",
  "figureNumber": "Figure 1",
  "containedIn": { "@id": "meeting:RAN1#112" }
}

```

**Example figure without a caption**

```json
{
  "@type": "Figure",
  "figureId": "FIG-100-003",
  "filePath": "ontology/output/tsg/RAN/formal/figures/RAN1/RAN1_100/image5.emf",
  "containedIn": { "@id": "meeting:RAN1#100" }
}

```

### 5.7 Table example

```json
{
  "@type": "Table",
  "tableId": "TBL-112-001",
  "caption": "<illustrative caption; generated locally from the source>",
  "filePath": "ontology/output/tsg/RAN/formal/tables/RAN1/RAN1_112/table_7.8-1.html",
  "tableNumber": "Table 7.8-1",
  "equations": [
    "$T_{proc,2} = \\max(...)$",
    "$N_{2} + d_{2,1}$"
  ],
  "containedIn": { "@id": "meeting:RAN1#112" }
}

```

**Example Table without a caption**

```json
{
  "@type": "Table",
  "tableId": "TBL-112-015",
  "filePath": "ontology/output/tsg/RAN/formal/tables/RAN1/RAN1_112/table_inline_001.html",
  "equations": ["$N_{2} + d_{2,1}$"],
  "containedIn": { "@id": "meeting:RAN1#112" }
}

```

### 5.8 Chart example

```json
{
  "@type": "Chart",
  "chartId": "CHT-114b-001",
  "caption": "<illustrative caption; generated locally from the source>",
  "chartPath": "ontology/output/tsg/RAN/formal/charts/RAN1/RAN1_114b/chart1.xml",
  "chartType": "scatterChart",
  "chartNumber": "6.3.2-1",
  "containedIn": { "@id": "meeting:RAN1#114b" }
}

```

### 5.9 Inline equation example

Resolution contentWithEquations carries equations that the plain content omits:

```json
{
  "@type": "Agreement",
  "resolutionId": "AGR-112-8.1-001",
  "content": "<illustrative content; generated locally from the source>",
  "contentWithEquations": "<illustrative contentWithEquations; generated locally from the source>",
  "sequence": 1,
  "resolutionBelongsTo": { "@id": "tdoc:agenda/112-8.1" },
  "madeAt": { "@id": "meeting:RAN1#112" }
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
| Summary | R1-XXXXXXX | TDoc reference in the Final Report | [P2-V04] |
| SessionNotes | R1-XXXXXXX | TDoc reference in the Final Report | [P2-V05] |
| Figure | FIG-{m}-{s} | word/media/ (caption and structure based) | [P2-V06] |
| Table | TBL-{m}-{s} | `<w:tbl>` in the body (caption and structure based) | [P2-V07] |
| Chart | CHT-{m}-{s} | `<w:drawing>` → `<c:chart>` | [P2-V08] |

### 6.2 Mapping Rules

| Class | Identification pattern | Fields extracted |
| --- | --- | --- |
| Agreement | `[Agreement]` | content + contentWithEquations, references, hasFFS, hasTBD |
| Conclusion | `[Conclusion]` | content + contentWithEquations, hasConsensus |
| WorkingAssumption | `[Working Assumption]` | content + contentWithEquations, promotedTo |
| Summary | `FL summary`, `Moderator summary` | summaryType, roundNumber, moderatedBy |
| SessionNotes | `Session notes` | chairedBy |
| Figure | Caption pattern or structure | caption (optional), filePath, figureNumber |
| Table | Caption pattern or structure | caption (optional), filePath, tableNumber, equations |
| Chart | `<c:chart>` XML | caption, chartPath, chartType, chartNumber |

---

## 7. Design summary

This section summarizes Phase-2 classes, properties, and instance generation rules. Follow the linked Step documents to run and validate the pipeline for a specific input scope.

### 7.1 Embedded Content Handling

| Content | Graph DB | Separate storage | Conversion |
| --- | --- | --- | --- |
| **Figure** | Metadata (ID, caption, filePath) | Original image | Extract from word/media/ |
| **Table** | Metadata and LaTeX equations | Original HTML | Parse XML and convert to HTML |
| **Chart** | Metadata (ID, caption, chartPath, chartType) | Chart XML | Extract from word/charts/ |
| **Equation** | Inline LaTeX in contentWithEquations | None | Convert OMML to LaTeX with Pandoc |

---

## Appendix A: Baseline measurements

> This table preserves counts from earlier build and validation runs.
>

> For new meetings, run parsing, JSON-LD generation, loading, and CQs. Compare the input scope against the results and retain historical counts with the corresponding run.
>

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P2-V01 | Agreement count | 22,094 | After cleanup of stale entries |
| P2-V02 | Conclusion count | 2,824 | After cleanup of stale entries |
| P2-V03 | WorkingAssumption count | 938 | After cleanup of stale entries |
| P2-V04 | Summary count | 3,710 |  |
| P2-V05 | SessionNotes count | 721 |  |
| P2-V06 | Figure count | 1,411 | 15 by caption, 1,396 by structure, across 61 meetings. 1,297 linked to decisions through hasFigure |
| P2-V07 | Table count | 1,518 |  |
| P2-V08 | Chart count | 1 |  |
| P2-V09 | Resolutions with equations | 1,749 (6.8%) | AGR 1,623, CON 62, WA 64 |
| P2-V10 | hasConsensus coverage | 2,824/2,824 (100%) | Fraction of conclusions with a rule-based value. Accuracy at recognizing consensus requires separate comparison against the reports |

### A.2 Implementation CQ validation

> The CQs in Step 1 are the **rationale for the ontology design**.
The **validation CQs** below include that design coverage and extend or reorganize it for implementation checks.
>

| Item | Design CQs (design specification) | Validation CQs (implementation) |
| --- | --- | --- |
| Dataset | - | cq_test_dataset.json v3.0 |
| Validation result | - | PASS |

Mapping between validation and design CQs:

| Implemented category | Corresponding design CQ |
| --- | --- |
| CQ1 (resolution lookup) | CQ1 |
| CQ2 (TDoc to resolution trace) | CQ2 |
| CQ3 (company contribution) | CQ3 |
| CQ4 (technical leadership) | CQ4 (roles) |
| CQ5 (technology trends) | CQ6 (trends and comparison) |

### A.3 Optional property implementation

| Property | Cardinality | Implementation status | Notes |
| --- | --- | --- | --- |
| note | 0..1 | The parser separates Note blocks, and the generator emits the field when populated | Historical coverage was 0%. Inspect current outputs for the active scope |
| sessionContext | 0..1 | The generator emits the field when present in the input | Historical coverage was 0%. Compare parser coverage and input values |
| hasConsensus | 0..1 | ✅ Implemented | Coverage [P2-V10] |
| promotedTo | 0..1 | Not implemented because automatic determination is unavailable | Retained in the design for future implementation |
