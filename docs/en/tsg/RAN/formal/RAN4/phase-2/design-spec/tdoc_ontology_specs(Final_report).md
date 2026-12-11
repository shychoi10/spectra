# Phase 2: Extending the Ontology 101 Model for Strategy, Planning, and IP Specialists (Final Reports)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-2/design-spec/tdoc_ontology_specs(Final_report).md)

This document preserves the initial design and historical measurements in Appendix A. For current execution, see the [Phase 2 guide](../README.md). Verify table, figure, and equation extraction against the meetings selected on your computer.

## Step 1: Define the Domain and Scope

> Ontology 101 principle
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

## 1. Answers to the Starting Questions

### 1.1 What is the domain?

**Resolution information recorded in 3GPP RAN4 Final Report bodies**

RAN4 Final Reports contain both **Resolution text blocks** (`Agreement:`, `Conclusion:`, and `Working Assumption:`) and **Decision patterns** (`Decision: The document was agreed.`).

- A Resolution records the actual technical agreement, conclusion, or working assumption.
- A Decision records how a document was handled. Phase 1 already captures that in status, so it is outside Phase 2 scope.
- The scan found no structured Moderator annotation alongside an agenda heading, so the Summary class for that pattern is excluded. Separate Moderator or Topic Summary contributions remain Phase 1 TDocs.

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

- Inputs: the 61 Final Reports selected for the Appendix A baseline (#78 to #119). A local build processes its selected meetings.
- Files: Final Report DOCX.
- RAN4#99-e also has a Final Report to parse. Follow the [parsing guide](../step1_parsing.md) for input selection.

### 1.5 Prerequisites

> This ontology extends the Phase 1 TDoc ontology.
>
> It reuses Phase 1 classes and relationships. Step 2 reviews what is reused.
>

**R-J2 scope of the Phase 1 dependency:**

- **JSON-LD generation:** Phase 1 JSON-LD outputs containing Tdoc instances are sufficient. Phase 1 Neo4j loading need not be complete. Phase 2 matches tdocNumber at the JSON-LD level. If it cannot match, it omits the relationship and logs a warning as specified in §4.
- **Neo4j merge (JSON-LD → Neo4j):** Creating a `references` relationship from a Resolution to a Tdoc requires the Phase 1 instances in Neo4j. Only the Neo4j integration step actually depends on that load, not JSON-LD generation.
- To reproduce: Run Phase 2 parsing with only Phase 1 JSON-LD available. Run Phase 2 Neo4j integration after loading Phase 1 into Neo4j.

### 1.6 Characteristics of RAN4 Data

| Item | RAN4 | Basis |
| --- | --- | --- |
| **Resolution structure** | `Agreement:`, `Conclusion:`, and `WA:` coexist with `Decision:` | Full scan |
| **Resolution count** | See Appendix A [P2-V01], [P2-V02], and [P2-V03] for Agreement, Conclusion, and WA | Parser measurements |
| **Decision pattern** | Excluded because it duplicates Phase 1 status | Full scan |
| **Moderator** | 0 (excluded) | Full scan |
| **FL Summary** | 0 | |
| **SessionNotes (Chair)** | 0 (excluded) | |
| **Embedded Equation** | OMML to LaTeX conversion, mainly in RAN4-78–96 | Parser measurements v2 |
| **Embedded Figure** | Captions and individual uncaptioned figures, excluding the cover and annexes. See Appendix A [P2-V05] | Parser measurements v2 |
| **Embedded Chart** | c:chart XML. See Appendix A [P2-V06] | Parser measurements v2 |
| **Embedded Table** | Technical tables, including RF measurements. See Appendix A [P2-V04] | Parser measurements v2 |
| **Heading styles** | Heading 1–7, toc 1–7, and uppercase TOC 1–3 | Full scan |
| **TDoc reference pattern** | R4-NNNNNNN (seven digits) | |
| **bis meetings** | Six variants: Bis, bis, bis-e, bis_e, -bis-e, and _eBis | Matches Phase 1 canonical identifiers |
| **#99-e input** | Final Report | Parsed with the other selected meetings |

### 1.7 Resolution and Decision in RAN4 Phase 2

RAN4 Final Reports distinguish **technical resolutions from document-level decisions**:

```
[TDoc] R4-2401234 CB:#6_RRM (discussion)
  Decision: The document was noted.     ← Document disposition (Phase 1 status)
  Agreement: The test tolerance...      ← Technical agreement (Resolution text)
  Agreement: For band n104, the...      ← Technical agreement (Resolution text)
```

- One discussion of a **single TDoc can produce multiple Resolutions**.
- A document recorded as `noted` can still lead to a technical Agreement.
- Phase 2 extracts **only Resolution text blocks**. Phase 1 status covers Decisions.

---

## 2. Competency Questions

> Ontology 101 principle
>
> *"One of the ways to determine the scope of the ontology is to sketch a list of questions that a knowledge base based on the ontology should be able to answer."*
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

### CQ4. Moderator Roles (Excluded)

| # | Competency Question | Reason for excluding |
| --- | --- | --- |
| 4-1 | Who moderated the agenda item and which company are they from? | 0 Moderator entries |
| 4-2 | Which agenda items did a given company moderate? | 0 Moderator entries |
| 4-3 | What share of moderation did a given company perform? | 0 Moderator entries |

**RAN4 design:** Exclude all of CQ4 because structured Moderator entries were absent.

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

**RAN4 design:** Exclude CQ6-3 (Moderator history) because structured Moderator entries were absent.

---

### CQ Result Rules

### Default Sort Order

| CQ group | Primary sort | Secondary sort | Implementation field |
| --- | --- | --- | --- |
| CQ1. Look up Resolutions | Meeting number DESC | Agenda number ASC, sequence ASC | `meetingNumberInt DESC` |
| CQ2. Trace TDocs and Resolutions | Meeting number DESC | Sequence ASC | `meetingNumberInt DESC` |
| CQ3. Contributions by company | Count DESC | Company name ASC | `count DESC` |
| CQ6. Trends and comparisons | Meeting number DESC (newest first) | Meeting name DESC | `meetingNumberInt DESC` |

// ★ Newest first: use DESC for all groups, including CQ6, unless the question asks for oldest first.

### Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List lookup | 10 | CQ1-1–1-7, CQ2 |
| Top N lookup | 10 | CQ1-8, CQ3 |
| Trends | All | CQ6 |

---

## 3. Scope

### 3.1 In Scope

| Category | Included material | Notes |
| --- | --- | --- |
| **Resolution** | Agreement, Conclusion, Working Assumption | CQ1~3, CQ6 |
| **Embedded Content** | Table, Figure, Chart | Retains complete Resolution context. Includes many RF measurement tables |
| **Data source** | Final Report body | Excludes annexes |

### 3.2 Out of Scope

| Excluded material | Reason |
| --- | --- |
| `Decision:` pattern | Duplicates Phase 1 status. Records document disposition rather than a Resolution |
| Summary (Moderator) | No structured Moderator pattern observed |
| SessionNotes (Chair) | 0 occurrences |
| Rapporteur | Difficult to extract as structured data |
| Annexes B, C, D, E, and F | Parser reads the body only |
| ~~Figure~~ | **v2**: Figures now included by caption or as individual uncaptioned figures, excluding the cover and annexes. See Appendix A [P2-V05] |
| ~~Chart/Equation~~ | **v2**: Charts and OMML equations now included. See Appendix A [P2-V06] for the chart count |
| ~~contentWithEquations~~ | **v2**: Generated only for a Resolution containing equations |
| CQ4 (Roles) | No Moderator entries |
| CQ5 (Follow-up actions) | Requires annexes |

### 3.3 Terminology

| Term | Definition | Notes |
| --- | --- | --- |
| **Resolution** | Text block starting with `Agreement:`, `Conclusion:`, or `WA:` | Extracted for the ontology |
| **Decision** | Single line matching `Decision: The document was ...` | Corresponds to Phase 1 status and is not extracted |

---

## 4. CQ Summary

| CQ group | Status |
| --- | --- |
| CQ1. Look up Resolutions | ✅ In scope |
| CQ2. Trace TDocs and Resolutions | ✅ In scope |
| CQ3. Contributions by company | ✅ In scope |
| CQ4. Moderator roles | ❌ Excluded (no Moderator entries) |
| CQ5. Follow-up actions | ❌ Excluded (requires annexes) |
| CQ6. Trends and comparisons | ✅ In scope except for CQ6-3 |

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

## 1. Review Candidates for Reuse

### 1.1 Phase 1 Ontology

| Item | Description |
| --- | --- |
| Domain | 3GPP RAN4 TDoc metadata |
| Data source | Tdoc_list (Excel) |

### 1.2 External Standard Ontologies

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
| **Company** | CQ3 (contributions) | ✅ Required |
| **Release** | CQ1-5 (Resolutions by release) | ✅ Required |
| **Spec** | CQ1-6, CQ3-3 (Resolutions by specification) | ✅ Required |
| **WorkItem** | CQ1-7, CQ3-2 (Resolutions by WI) | ✅ Required |
| CR | Used indirectly in specification links | ⚠️ Indirect |
| LS | — | ❌ Not needed |
| Contact | — | ❌ Not needed |
| WorkingGroup | — | ❌ Not needed |

**Use of Company:** RAN4 excludes CQ4, so it uses Company only for CQ3 (contributions by company).

### 2.2 Class Reuse Decision

| Category | Classes |
| --- | --- |
| **Required** | Tdoc, Meeting, AgendaItem, Company, Release, Spec, WorkItem |
| **Indirect** | CR (retained as a subclass of Tdoc) |
| **Not needed** | LS, Contact, WorkingGroup |

---

## 3. Review Reuse of Phase 1 Relationships

| Category | Relationships | Related CQ |
| --- | --- | --- |
| **Required** | submittedBy, belongsTo, presentedAt, targetRelease, relatedTo, modifies | CQ1–3, CQ6 |
| **Indirect** | isRevisionOf, revisedTo | Retained |
| **Not needed** | hasContact, sentTo, ccTo, originalLS, originatedFrom, replyTo, replyIn | Not used directly in Phase 2 |

---

## 4. External Ontology Reuse

| Ontology | Phase 1 use | Phase 2 decision |
| --- | --- | --- |
| Dublin Core | Tdoc title and identifier | ✅ Retain |
| FOAF | Company and Contact | ✅ Retain |
| Additional ontologies | — | ❌ Not needed |

---

## 5. Summary

| Category | Items |
| --- | --- |
| **Phase 1 classes** | Tdoc, Meeting, AgendaItem, Company, Release, Spec, WorkItem |
| **Phase 1 relationships** | submittedBy, belongsTo, presentedAt, targetRelease, relatedTo, modifies |
| **External ontologies** | Dublin Core, FOAF |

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

- List the **nouns and verbs** used in the domain.
- Treat them as candidates **without distinguishing classes and properties** yet.
- Check whether they can actually be extracted from the Final Report body.

---

## 2. Data Source

| Item | Description |
| --- | --- |
| Input | All selected RAN4 Final Reports, including #99-e |
| Format | Word document (.docx) |
| Scope | Body only, excluding annexes |

---

## 3. Terms

### 3.1 Resolutions

| Term | Multiple instances? | Independent object? | Classification |
| --- | --- | --- | --- |
| **Agreement** | ✅ | ✅ | ✅ Class |
| **Conclusion** | ✅ | ✅ | ✅ Class |
| **Working Assumption** | ✅ | ✅ | ✅ Class |

### 3.2 Roles (Excluded)

> Findings from a full scan of 56 RAN4 Final Reports:
>
> - **Moderator: 0.** No structured pattern.
> - Rapporteur: Excluded because it lacks a reliable structured pattern.
> - FL Summary and Ad-hoc Chair: Excluded because both had zero occurrences.
>
> **RAN4 design:** With no Moderator entries, the Summary class and all related CQs are excluded.

### 3.3 Relationships

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **references** | A Resolution cites a Tdoc | CQ2-1, CQ2-2 |
| **madeAt** | A Resolution came out of a Meeting | CQ1-1–1-3 |
| **resolutionBelongsTo** | A Resolution belongs to an AgendaItem | CQ1-4 |
| **hasTable** | A Resolution references a Table | — |
| **containedIn** | A Table is contained in a Meeting | — |

*Excluded: `moderatedBy` (no Moderator entries). Included: `hasFigure` and `hasChart`. See Appendix A [P2-V05] and [P2-V06] for counts.*

### 3.4 Attributes

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **content** | Resolution body text | CQ2-3 |
| **contentWithEquations** (v2) | Resolution body with equations replaced by LaTeX | — |
| **resolutionId** | Unique Resolution identifier | All |
| **sequence** | Order within an agenda item | CQ1 |
| **hasConsensus** | Indicates consensus | — |
| **note** | Additional explanation | — |
| **hasFFS** | Whether the text contains "For Further Study" | — |
| **hasTBD** | Whether the text contains "To Be Determined" | — |

*Excluded: `summaryType` (no Summary class) and `roundNumber` (no Summary). **v2** includes `contentWithEquations`, converting OMML equations to LaTeX.*

### 3.5 Embedded Content

| Term | Pattern | Notes |
| --- | --- | --- |
| **Table** | Table in a report | Includes many technical tables such as RF measurements. See Appendix A [P2-V04] |
| **Figure** (v2) | Image in a report | Captioned and individual uncaptioned figures, excluding the cover and annexes. See Appendix A [P2-V05] |
| **Chart** (v2) | Chart in a report (c:chart XML) | See Appendix A [P2-V06] |
| **Equation** (v2) | Convert OMML equations to LaTeX | Mainly in RAN4-78–96 |

---

## 4. Terms Required by Each CQ

| CQ | Required terms |
| --- | --- |
| CQ1-1~1-3 | Agreement, Conclusion, WA, madeAt |
| CQ1-4 | Resolution, resolutionBelongsTo |
| CQ1-5~1-7 | Resolution, references → Phase-1 Tdoc/Release/Spec/WorkItem |
| CQ1-8 | Resolution, resolutionBelongsTo |
| CQ2-1~2-4 | Resolution, references, content |
| CQ3-1~3-4 | Resolution, references → Phase-1 Tdoc/Company/WorkItem/Spec |
| CQ6-1–6-2 | Terms for CQ1 and CQ3, plus madeAt |

---

## 5. Summary

### 5.1 Term List

| Category | Terms |
| --- | --- |
| **Resolution** | Agreement, Conclusion, Working Assumption |
| **Relationship** | references, madeAt, resolutionBelongsTo, hasTable, containedIn |
| **Property** | content, resolutionId, sequence, hasConsensus, note, hasFFS, hasTBD |
| **Embedded Content** | Table, Figure, Chart |

### 5.2 RAN4 Exclusions

| Category | RAN4 | Reason |
| --- | --- | --- |
| **Summary class** | ❌ **Excluded** | No Moderator entries |
| **moderatedBy** | ❌ **Excluded** | No Moderator entries |
| **summaryType** | ❌ **Excluded** | No Summary |
| **CQ4 (Roles)** | ❌ **Excluded** | No Moderator entries |
| **CQ6-3** | ❌ **Excluded** | No Moderator entries |
| SessionNotes | ❌ Excluded | 0 occurrences |
| ~~Figure/Chart/Equation~~ | **✅ Included (v2)** | Enabled the Figure and Chart classes and contentWithEquations. See Appendix A [P2-V05] and [P2-V06] |

### 5.3 Validation

| Check | Result |
| --- | --- |
| Can the listed terms answer every CQ? | ✅ |
| Do all terms fall within the Step 1 scope? | ✅ |
| Can the terms be extracted from Final Reports? | ✅ |
| Does the list match the terms defined directly in Step 2? | ✅ |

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

### 3.2 Role Terms (Excluded)

> No Moderator entries were found, so the Summary class is not needed.

### 3.3 Other Terms

| Term | Decision |
| --- | --- |
| references, madeAt, resolutionBelongsTo, hasTable, containedIn | ❌ Relationship (Step 5) |
| content, resolutionId, sequence, sessionContext, note, hasFFS, hasTBD, hasConsensus | ❌ Attribute (Step 5) |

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

### 4.2 Tdoc Extension Classes (Not Applicable)

> RAN4 has no structured Moderator entries, so the Moderator-based Summary class does not apply.

### 4.3 Embedded Content Classes

| Class | Definition | Stored in Graph DB | Separate storage |
| --- | --- | --- | --- |
| **Table** | Embedded table | ID, caption, filePath | Original HTML |
| **Figure** (v2) | Embedded figure, either captioned or an individual uncaptioned figure outside the cover and annexes | ID, caption, filePath, figureNumber | Original image |
| **Chart** (v2) | Embedded chart (c:chart XML) | ID, caption, filePath, chartNumber | Original XML |

**Why Table is a class:**

- A Resolution can reference multiple table instances.
- Include technical tables, not tables used only for layout. Many contain RF measurements and EMC test results. See Appendix A [P2-V04] for counts.
- Extract substantive content within the Resolution body regardless of whether a caption is present. Step 7 defines the identity criteria.

**Reintroducing Figure and Chart in v2:**

- The initial specification excluded figures, charts, and equations. The full scan confirmed they are present. See Appendix A [P2-V05] and [P2-V06] for the counts.
- Extract figures without captions at the figure-unit level selected by `docx_figures.report_units`: DrawingML, VML, and non-equation OLE objects. There is no minimum size. Read OLE equations as equations rather than figures.
- Keep existing `filePath` and IDs for captioned Figures and retain additional paths for the same figure in the optional `moreFilePaths` property. For uncaptioned figures, continue to create a Figure for each part. Retention of XML or media files is distinct from standalone rendering.
- Identify charts directly from c:chart XML.
- Convert OMML equations to LaTeX with Pandoc and store them in `contentWithEquations`. Most occur in RAN4-78–96.
- Figure, Chart, and contentWithEquations are **now included**. Any markings in later sections of this specification that exclude them describe v1 (see the v2 override in Appendix A).

---

## 5. Full Class Hierarchy

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN4 Meeting Ontology                        │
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
│  Table ⭐       Figure ⭐ (v2)       Chart ⭐ (v2)              │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

⭐ = New Phase 2 class

**RAN4 design:** No Summary class because no Moderator entries were found.

---

## 6. Summary

### 6.1 New Classes in Phase 2

| Hierarchy | Classes |
| --- | --- |
| **Resolution hierarchy** | Resolution (abstract), Agreement, Conclusion, WorkingAssumption |
| **Embedded Content** | Table, Figure, Chart |

**New total: 7** (including the Resolution superclass)

### 6.2 Terms Not Defined as Classes

| Term | Reason | Representation |
| --- | --- | --- |
| references, madeAt, and related terms | Relationship | Step 5 |
| content, note, and related terms | Attribute | Step 5 |

### 6.3 RAN4 Class Exclusions

| Class | RAN4 | Reason |
| --- | --- | --- |
| Summary | **❌** | No Moderator entries |
| SessionNotes | **❌** | 0 occurrences |
| ~~Figure~~ | **✅ Included (v2)** | Captioned figures and individual uncaptioned figures, excluding the cover and annexes. See Appendix A [P2-V05] |
| ~~Chart~~ | **✅ Included (v2)** | c:chart XML. See Appendix A [P2-V06] |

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
| resolutionId | String | Unique Resolution identifier (e.g., AGR-98-8.1-001) |
| content | String | Resolution body text |
| sequence | Integer | Order within an agenda item |
| sessionContext | String | Session details (e.g., "Thursday session", "Online") |
| note | String | Additional explanation (Note: ...) |

> ~~Excluded: contentWithEquations (no equations; use content only, based on Step 1 §1.6)~~ → **v2**: contentWithEquations is included for OMML equations, mainly in RAN4-78–96.

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| references | Tdoc | Tdoc referenced by the Resolution |
| madeAt | Meeting | Meeting where the Resolution was made. Match JSON-LD `madeAt` to Phase 1 `Meeting.id` exactly |
| resolutionBelongsTo | AgendaItem | Agenda item containing the Resolution |
| hasTable | Table | Table referenced by the Resolution |
| hasFigure | Figure | Figure referenced by the Resolution |
| hasChart | Chart | Chart referenced by the Resolution |

> `hasTable`, `hasFigure`, and `hasChart` link to tables, figures, and charts in the same meeting that fall within the Resolution's content blocks (`body_blocks`). Linked objects retain document block order (§4.1). Relying on numbers mentioned in the text could confuse a figure in a contribution with a figure bearing the same number in the meeting report, so matching instead uses block position.

> The current [loader](../../../../../../../../scripts/tsg/RAN/formal/RAN4/phase-2/neo4j/01_load_decisions.py) uses `MATCH` to find the `Meeting.id` corresponding to JSON-LD `madeAt`. Phase 1 supplies the meeting node. This phase creates relationships to that existing meeting.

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

> RAN4 had three Working Assumptions in this observation, so `promotedTo` (WA → Agreement) is excluded because it could not be reliably extracted automatically.

---

## 4. Properties of Tdoc Extension Classes (Not Applicable)

> RAN4 has no Moderator entries or Summary class. This section does not apply.

---

## 5. Properties of Embedded Content Classes

### 5.1 Table

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| tableId | String | Unique Table identifier (e.g., TBL-98-001) |
| caption | String | Table caption text |
| filePath | String | Path to the original table file (HTML) |
| tableNumber | String | Original table number (e.g., "Table 7.8-1") |
| equations | String (multi-valued) | Equations within table cells (LaTeX) |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the Table |

---

## 6. Full List of New Phase 2 Object Properties

| # | Property | Domain | Range | Description |
| --- | --- | --- | --- | --- |
| 1 | references | Resolution | Tdoc | Tdoc referenced by the Resolution |
| 2 | madeAt | Resolution | Meeting | Meeting where the Resolution was made |
| 3 | resolutionBelongsTo | Resolution | AgendaItem | Agenda item containing the Resolution |
| 4 | hasResolutions | AgendaItem | Resolution | Resolutions on the agenda item (inverse relationship) |
| 5 | hasTable | Resolution | Table | Table referenced by the Resolution |
| 6 | containedIn | Table, Figure, Chart | Meeting | Meeting containing the Table, Figure, or Chart |
| 7 | hasFigure | Resolution | Figure | Figure referenced by the Resolution |
| 8 | hasChart | Resolution | Chart | Chart referenced by the Resolution |

**New object properties: 8**

> Excluded: moderatedBy (no Moderator entries), chairedBy, and promotedTo.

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
| 10 | caption | Table | String | Caption text |
| 11 | filePath | Table | String | Original file path |
| 12 | tableNumber | Table | String | Original table number |
| 13 | equations | Table | String (multi-valued) | Equations in table cells (LaTeX) |

**New datatype properties: 13**

> Excluded: summaryType (no Summary) and roundNumber. **v2** restores contentWithEquations and Figure and Chart properties.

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

**All CQs are answerable** ✅ (see the Step 1 CQ design)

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
| sequence | Integer | 1 | ✅ | Order within the agenda item. *Note: Can be extracted from resolutionId (e.g., 001 from AGR-98-8.1-001)* |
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
| equations | String (multi-valued) | 0..* | ❌ | Equations in table cells (LaTeX) |

---

## 4. Object Property Facet

### 4.1 Resolution Relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| references | Resolution | Tdoc | 0..* | ❌ | - |
| madeAt | Resolution | Meeting | 1 | ✅ | - |
| resolutionBelongsTo | Resolution | AgendaItem | 1 | ✅ | hasResolutions |
| hasTable | Resolution | Table | 0..* | ❌ | - |
| hasFigure | Resolution | Figure | 0..* | ❌ | - |
| hasChart | Resolution | Chart | 0..* | ❌ | - |

> See Appendix A [P2-V05] and [P2-V06] for Figure and Chart counts.
> madeAt cardinality: 1. In RAN4, a Resolution belongs to one meeting.

### 4.2 Additional WorkingAssumption Relationships (Not Applicable)

> `promotedTo` (WA → Agreement) is excluded. The original observation of three RAN4 Working Assumptions did not support reliable automatic extraction.

### 4.3 Inverse AgendaItem Relationship (Phase 1 Extension)

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| hasResolutions | AgendaItem | Resolution | 0..* | ❌ | resolutionBelongsTo |

### 4.4 Summary Relationships (Not Applicable)

> No Moderator entries were found, so there is no Summary class or moderatedBy relationship.

### 4.5 Embedded Content Relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| containedIn | Table | Meeting | 1 | ✅ | - |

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

### 5.2 Required Object Properties

| Class | Required Properties |
| --- | --- |
| Resolution | madeAt, resolutionBelongsTo |
| Table | containedIn |

---

## 6. Functional Properties

Object properties that allow a single value:

| Property | Domain | Range | Description |
| --- | --- | --- | --- |
| madeAt | Resolution | Meeting | A Resolution is made at only one meeting |
| resolutionBelongsTo | Resolution | AgendaItem | A Resolution belongs to only one agenda item |
| containedIn | Table | Meeting | A Table is contained in only one meeting |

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
| **Phase-2** | **Final Report (Word)** | 🔲 Planned at this design step |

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
| Agreement | resolutionId | `AGR-{meeting}-{agenda}-{seq}` | AGR-98-8.1-001 |
| Conclusion | resolutionId | `CON-{meeting}-{agenda}-{seq}` | CON-98-9.2-001 |
| WorkingAssumption | resolutionId | `WA-{meeting}-{agenda}-{seq}` | WA-98-8.1-001 |

**ID components:**

- `{meeting}`: The meeting identity under the Phase 1 rules, with `RAN4#` removed. The token retains the meeting-format suffix. `madeAt` carries the URI of that same meeting identity.
- `{agenda}`: Agenda item number (e.g., 8.1, 9.2.1).
- `{seq}`: Sequence number within the agenda item (001, 002, ...).

> The current [decision extractor](../../../../../../../../scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/decision_extractor.py) uses the resulting meeting token unchanged in the Resolution ID.

### 3.3 Embedded Content ID

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Table | tableId | `TBL-{meeting}-{seq}` | TBL-98-001 |

**ID components:**

- `{meeting}`: Meeting number (e.g., 78, 98, 117, 101-bis).
- `{seq}`: Sequence number within the meeting (001, 002, ...).

> ~~Excluded: Figure IDs (FIG-) and Chart IDs (CHT-)~~ → **v2**: Included as FIG-{meeting}-{seq:03d} and CHT-{meeting}-{seq:03d}.

---

## 4. Data Source Mapping

### 4.1 Resolution Mapping

**Source**: Final Report body

| Relationship | Source | Transformation |
| --- | --- | --- |
| references → Tdoc | References in content | Extract seven-digit matches to `R4-\\d{7}`. See [P2-V07] for measured matches |
| madeAt → Meeting | Document metadata | Store the meeting URI under the Phase 1 identity rules in `madeAt` and match the same `Meeting.id` in the loader |
| resolutionBelongsTo → AgendaItem | Section header | Extract the agenda number. **Match an AgendaItem from the same meeting**, identified by madeAt |
| hasTable → Table | Resolution body block range | Link same-meeting TBL instances whose `paragraph_index` falls within the decision's `body_blocks` range, from the marker line block to just before the final body paragraph block, `[start, end)`. See [P2-V08] for counts |
| hasFigure → Figure | Resolution body block range | Link same-meeting FIG instances whose `paragraph_index` falls within `body_blocks` |
| hasChart → Chart | Resolution body block range | Link same-meeting CHT instances whose `paragraph_index` falls within `body_blocks` |

> RAN4 TDoc pattern: `R4-\\d{7}` (seven digits)

**When a references → Tdoc match fails:**

| Condition | Handling |
| --- | --- |
| Extracted TDoc number exists in Phase 1 | Create a references relationship to the existing instance |
| Extracted TDoc number is absent from Phase 1, e.g., another WG's document | Omit the references relationship and log the case |

*A `R4-\\d{7}` match in the Resolution body may be absent from the Phase 1 Tdoc instances. In that case, omit the relationship without dynamically creating an instance.*

The current [meeting identity reader](../../../../../../../../scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/report_parser.py) calls the Phase 1 identity rules. The [loader](../../../../../../../../scripts/tsg/RAN/formal/RAN4/phase-2/neo4j/01_load_decisions.py) compares JSON-LD `madeAt` to `Meeting.id` exactly. The meeting-format suffix remains part of the identity, and Phase 1 supplies the meeting nodes.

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
| 1 | `no [0–1 intervening words] consensus` | "no consensus", "no RAN4 consensus" |
| 2 | `not [0–1 intervening words] consensus` | "not consensus", "currently not consensus" |
| 3 | `did not reach consensus` |  |
| 4 | `could not reach consensus` |  |
| 5 | `has not reached consensus` |  |
| 6 | `lack of consensus` |  |

*"Not supported" indicates an outcome of non-support, rather than a lack of consensus, so it does not set hasConsensus to false.*

### 4.4 Additional WorkingAssumption Mapping

> The `promotedTo` mapping is excluded. RAN4's three initial Working Assumptions did not support reliable automatic extraction.

### 4.5 Summary Mapping (Not Applicable)

> There were no structured Moderator entries in RAN4, so there is no Summary class.

### 4.6 Table Mapping

**Source**: Final Report body `<w:tbl>`

**Identification criteria:**

1. Caption-based: Find a `Table {number}` caption paragraph (`caption.TABLE`) within the three paragraphs immediately preceding the table. Use the same number grammar as TDoc captions, including annex letters, number suffixes, placeholders, and Roman numerals (`7.8-1`, `6.1.1-x`, `A.3-1`, `7.3.1.1.2-5E`, `X.12`). For example, the synthetic caption `Table 6.1.1-x: Example test conditions` yields the entire `6.1.1-x` as its number.
2. Structure-based: Select an uncaptioned `<w:tbl>` with more than three rows and containing numbers or equations, excluding agenda and schedule patterns.

*Note: Exclude tables used only for formatting, including agendas, schedules, and TDoc lists.*

| Property | Source | Conversion rule |
| --- | --- | --- |
| tableId | Generated | `TBL-{meeting}-{seq}` |
| caption | Body text pattern | `Table {number}: {title}`, or `Table {number}` if the title is absent |
| filePath | Saved conversion | HTML file path |
| tableNumber | Caption pattern | `Table {number}` (e.g., `Table 6.1.1-x` and `Table A.3-1`) |
| equations | OMML in table cells | List after LaTeX conversion for tables with equations. See [P2-V10] for measurements |

| Relationship | Source | Transformation |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |

### 4.7 Heading Style Mapping

> RAN4 Final Reports use several heading styles.
> Agenda item extraction must account for them.

| Heading style | Mapping | Notes |
| --- | --- | --- |
| Heading 2 | Agenda Level 1 | Standard |
| Heading 3 | Agenda Level 2 | Standard |
| Heading 4 | Agenda Level 3 | Standard (most frequent) |
| Heading 5 | Agenda Level 4 | Standard |
| Heading 6 | Agenda Level 5 | Standard |
| Heading 7 | Agenda Level 6 | Standard |
| toc 1–7 | **Map to the same level as Heading N** | RAN4-specific use of toc in place of Heading |
| TOC 1–3 (uppercase) | **Map to the same level as toc N** | RAN4-specific uppercase TOC variants |
| **R4_Topic** | **Treat as body text, not an agenda item** | Custom RAN4 style |
| **FP** | Treat as body text | Less common custom style |
| **TH** | Treat as body text | Less common custom style |

### 4.8 Null Handling

| Property or relationship | Condition | Handling | Log level |
| --- | --- | --- | --- |
| content | Parsing fails | Do not create a Resolution instance | ERROR |
| references | TDoc number absent from Phase 1 instances | Skip only this reference (see §4.1) | WARNING |
| references | TDoc number parsing fails | Skip only this reference | WARNING |
| caption (Table) | No caption | Keep null (expected) | - |

**Rules:**

- `content` is required on a Resolution (cardinality 1). If it cannot be populated, do not create the instance.
- `caption` is optional (cardinality 0..1), so null is expected if no caption is available.

### 4.9 Handling RAN4#99-e

The selected document is the #99-e Final Report. `get_all_reports()` returns all selected reports, so it parses #99-e as well. See the [parsing guide](../step1_parsing.md) for input identification and the 46 decisions measured in that run.

---

## 5. Example Instances

The values below are synthetic examples of the fields and relationships.

### 5.1 Agreement Example

```json
{
  "@type": "Agreement",
  "resolutionId": "AGR-999-8.1-001",
  "content": "Participants agreed to reflect the reviewed test condition in the requirements.",
  "sequence": 1,
  "note": null,
  "hasFFS": false,
  "hasTBD": false,
  "references": [
    { "@id": "tdoc:R4-9900001" },
    { "@id": "tdoc:R4-9900002" }
  ],
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN4#999" }
}
```

### 5.2 Conclusion Example

```json
{
  "@type": "Conclusion",
  "resolutionId": "CON-999-9.2-001",
  "content": "Participants concluded that the current requirements should remain in place for the frequency range reviewed.",
  "sequence": 1,
  "hasConsensus": true,
  "resolutionBelongsTo": { "@id": "agenda:9.2" },
  "madeAt": { "@id": "meeting:RAN4#999" }
}
```

### 5.3 WorkingAssumption Example

```json
{
  "@type": "WorkingAssumption",
  "resolutionId": "WA-999-8.1-001",
  "content": "Use the proposed test condition as a working assumption until the follow-up review is complete.",
  "sequence": 1,
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN4#999" }
}
```

### 5.4 Table Example

```json
{
  "@type": "Table",
  "tableId": "TBL-999-001",
  "caption": "Example radiated test conditions",
  "filePath": "...",
  "tableNumber": "Table 7.8-1",
  "containedIn": { "@id": "meeting:RAN4#999" }
}
```

**Example Table without a caption**

```json
{
  "@type": "Table",
  "tableId": "TBL-999-015",
  "filePath": "...",
  "containedIn": { "@id": "meeting:RAN4#999" }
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

### 6.2 Mapping Rules

| Class | Identification pattern | Fields extracted |
| --- | --- | --- |
| Agreement | Text block starting with `Agreement:` | content, references, hasFFS, hasTBD |
| Conclusion | Text block starting with `Conclusion:` | content, hasConsensus |
| WorkingAssumption | Text block starting with `Working Assumption:` or `WA:` | content |
| Table | Caption pattern or structure | caption (optional), filePath, tableNumber, equations |

### 6.3 RAN4 Parsing and Design Characteristics

| Item | RAN4 |
| --- | --- |
| TDoc reference pattern | **`R4-\\d{7}` (seven digits)** |
| Meeting number source | **Filename** |
| bis meetings | **Same meeting identity rules as Phase 1**, retaining the meeting-format suffix |
| #99-e input | **Parse the selected Final Report** |
| Additional heading styles | **toc 1–7, TOC 1–3, R4_Topic, FP, TH** |
| Summary | **❌** No Moderator entries |
| SessionNotes | **❌** 0 occurrences |
| ~~Figure/Chart/Equation~~ | **✅ Included (v2)**. See Appendix A [P2-V05], [P2-V06], and [P2-V09] for counts |
| ~~contentWithEquations~~ | **✅ Included (v2)**. See Appendix A [P2-V09] for the OMML tag count |
| roundNumber | **❌** No Summary |

---

## 7. Design Complete

The Phase 2 ontology design is complete.

### 7.1 Embedded Content Handling

| Content | Graph DB | Separate storage | Conversion |
| --- | --- | --- | --- |
| **Table** | Metadata (ID, caption, filePath) | Original table as HTML | Parse XML and convert to HTML |
| **Figure** (v2) | Metadata (ID, caption, filePath) | Original image | By caption or by individual uncaptioned figure, excluding the cover and annexes |
| **Chart** (v2) | Metadata (ID, caption, filePath) | Original XML | Identify directly from c:chart XML |

> **v2** includes figures, charts, and equations. Equations are converted to LaTeX in contentWithEquations.

---

## Appendix A: Baseline measurements

> This table preserves baseline measurements from the development inputs. Figure counts combine caption entries and entries for individual parts of uncaptioned figures. `moreFilePaths` saves additional paths for an existing caption entry without increasing the entry count.
>

> When processing new meetings, check the parse, load, and validation results for your selected scope in your machine's run records.
>

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P2-V01 | Agreement count | 4,361 | Parse results for 61 reports, checked between on-disk JSON-LD and Neo4j. 49 meetings had decisions |
| P2-V02 | Conclusion count | 98 | Parse results for 61 reports (`hasConsensus` true: 86, false: 12) |
| P2-V03 | WorkingAssumption count | 4 | Parse results for 61 reports |
| P2-V04 | Table count | 1,487 | Parse results for 61 reports and 45 meetings. Caption- and structure-based identification (856 uncaptioned) |
| P2-V05 | Figure count | 403 | Six caption entries plus 397 individual parts from uncaptioned figure units (`docx_figures.report_units`, no size minimum), in 35 meetings. There were 401 non-chart figure units in the body with 403 parts, of which 397 were outside the six already handled by the caption path. Excludes cover content before `cover_end` and everything from the first annex block onward. File types: 319 PNG, 40 EMF, 30 WMF, 11 JPEG, and 3 XML (shape-only figures). The 73 `hasFigure` pairs (63 figures, 24 decisions) match between on-disk JSON-LD and Neo4j |
| P2-V06 | Chart count | 16 | Identified directly from c:chart XML in 14 meetings. Thirteen charts have titles about contribution or CR distribution. Three without titles (102-e, 109, 110) used `Chart N` captions in meeting order in the measured run |
| P2-V07 | REFERENCES relationship count | 139 | Resolution → Tdoc. Counts only TDoc numbers mentioned in the resolution text. Of 140 JSON-LD `references` pairs, R4-1801202 was missing from Phase 1 and therefore did not produce a relationship |
| P2-V08 | HAS_TABLE relationship count | 180 | Resolution → Table within the resolution body block range (§4.1). 159 decisions. JSON-LD `hasTable` and Neo4j both report 180 |
| P2-V09 | OMML equation tag count | 618 | Measured in DOCX bodies (`word/document.xml`) across 61 Final Reports: 540 m:oMath and 78 m:oMathPara tags in 25 reports. Nine reports separately contain 131 OLE equation objects (ProgID `Equation*` or `*MathType*`), included as linear equation text. Only unreadable objects retain an `[EQUATION]` marker. Pandoc converts OMML to LaTeX in contentWithEquations. 33 Resolutions have contentWithEquations in Neo4j and output, none with a remaining `[EQUATION]` marker |
| P2-V10 | Equations in table cells | 60 | `equations` on Table instances (OMML to LaTeX). 15 tables across eight meetings. Neo4j `Table.equations` matches |

> **Preliminary scan versus measured results** (compare Step 1 §1.6):
> - Preliminary estimate (~1,566): 1,488 Agreements, 75 Conclusions, and 3 WAs.
> - Recorded parse run (4,463): 4,361 Agreements, 98 Conclusions, and 4 WAs.
> - The agreement count is about 2.9 times greater and the conclusion count about 1.3 times greater. The WA count is close. The preliminary scan counted patterns only, so the measurements are based on different methods.
> - Table count: approximately 1,113 in the scan and 1,487 in the recorded parse run ([P2-V04]), with structure-based identification contributing to the difference.
> - Figures and charts were reinstated. The preliminary spec listed "21/0 excluded", but the 56-report run measured 28 figures and 13 charts. See [P2-V05] and [P2-V06] for later measurements. Most of the 592 raw media files were equation PNGs. The earlier 50 KB minimum filter extracted 28 figures.
> - **v2 addition:** Correct the equation counts. The initial "22" did not specify units and understated the count. The 56-report run measured 580 original DOCX OMML tags: 510 m:oMath and 70 m:oMathPara. See [P2-V09] for the later result. The earlier run found equation tags in 374 paragraphs across 19 RAN4-78–96 meetings. Thirty RAN4-97–117 meetings in the set of 56 had none. 190/374 paragraphs (50.8%) were near decision context, defined as up to three paragraphs before a Proposal or Agreement.

> Excluded: Summary and MODERATED_BY counts (no Moderator entries) and SessionNotes (no Chair entries).

### A.1.1 Changes from v1 to v2 (Reference Table)

> This specification was revised from v1 to v2. The body still has struck-through v1 text (`~~…~~`) and v2 notes. **Use this table for current design decisions.**

| Item | v1 (original) | v2 | Earlier references |
| --- | --- | --- | --- |
| Embedded Equation (OMML→LaTeX) | Excluded | **Included** (body [P2-V09], table cells [P2-V10]) | §3.2, §3.5, §6.3, §10.1 |
| Embedded Figure | Excluded | **Included** ([P2-V05]) | §3.2 |
| Embedded Chart | Excluded | **Included** ([P2-V06]) | §3.2 |
| contentWithEquations property | Absent | **Added** for Resolutions with equations | §4 Resolution |
| Summary / SessionNotes / Moderator | Candidates | **Ultimately excluded**. No structured notation beside agenda headings. Separate Summary contributions are retained in Phase 1 | §1.6, §3.2, §6.2 |
| roundNumber property | Included | **Excluded** | §4 |

**Reading rule:** Where the body still describes a v1 exclusion, the v2 value in the table is the final design decision. The implementation CQs passed 18/18 under v2 in the recorded build.

### A.2 Implementation CQ validation

> The CQs in Step 1 are the **rationale for the ontology design**.
The **validation CQs** below include that design coverage and extend or reorganize it for implementation checks.
>

| Item | Design CQs (design specification) | Validation CQs (implementation) |
| --- | --- | --- |
| Dataset | 18 (CQ1×8, CQ2×4, CQ3×4, CQ6×2) | Phase 2 CQ dataset |
| Validation result | - | **18/18 PASS** |
| Result file | - | Phase 2 CQ Cypher results |

---
