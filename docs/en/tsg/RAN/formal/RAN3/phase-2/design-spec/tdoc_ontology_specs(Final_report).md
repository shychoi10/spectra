# Phase 2: Extending the Ontology 101 Model for Strategy, Planning, and IP Specialists (Final Reports)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-2/design-spec/tdoc_ontology_specs(Final_report).md)

This document records the input scope and implementation choices from the original design. The appendix reports the historical report counts and extraction results. To check current results on your PC, follow this phase's README. Earlier scope figures such as 58 or 51 reports and notes on planned implementation also reflect the original design.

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

**Resolutions and meeting roles recorded in 3GPP RAN3 Final Reports**

> **Terminology:** 3GPP uses the official title **Final Minutes Report**. SPECTRA uses **Final Report** across Phases 1–2 and 6–9, including the competency questions and property definitions here. Phase-6 §2.5.1 and citations of external 3GPP documents may use the official title. Both names refer to the same document.

RAN3 Final Reports contain **resolution blocks** introduced by `Agreement:`, `Conclusion:`, `Working Assumption:`, or `WA:`, and **document disposition lines** such as `Decision: The document was agreed.`.

> **Working Assumption terminology:** The three spellings refer to the same concept at different levels:
> - `WorkingAssumption` is the **OWL class name** in code, TTL, and JSON-LD `@type`.
> - **Working Assumption** is the name used in prose.
> - `WA:` is the abbreviated heading that the parser matches in a Final Report.
>
> In Step 3 §3.1 and Step 7 §6.2, combining `Working Assumption:` and `WA:` means the loader represents either source heading as an instance of `WorkingAssumption`.

- Resolution: the text of an Agreement, Conclusion, or Working Assumption. See Appendix A [P2-V01], [P2-V02], [P2-V03], and [P2-V08] for the measured counts.
- A Decision records how a document was handled. Phase 1 already captures that in status, so it is outside Phase 2 scope.
- Moderator: a structured record of the person or organization overseeing a discussion. See Appendix A [P2-V05].

### 1.2 For what are we going to use the ontology?

**Extend the Phase 1 TDoc ontology** to support:

- Meeting analysis: what participants agreed on.
- Technology adoption tracking: which technologies made it into the standard.
- Contribution tracking by company: who contributed to standardization.
- **Role analysis:** who moderated which agenda item. RAN3 includes it in this design, unlike RAN2.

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

- Scope: RAN3#91 through RAN3#130 (51 Final Reports).
- Format: Final Report DOCX (51 files).

### 1.5 Prerequisites

> This ontology extends the Phase 1 TDoc ontology.
>
> It reuses Phase 1 classes and relationships. Step 2 reviews what is reused.
>

### 1.6 Characteristics of the RAN3 Phase-2 corpus

| Item | RAN3 | Evidence |
| --- | --- | --- |
| **Resolution structure** | **`Agreement:`, `Conclusion:`, or `WA:` alongside `Decision:`** | All 51 reports scanned |
| **Resolution count** | See Appendix A [P2-V01], [P2-V02], [P2-V03], and [P2-V08] | Count of patterns at the start of lines |
| **Decision pattern** | Disposition of an individual document. Phase-1 already retains this status. | Full scan |
| **Moderator** | Many structured entries, **included**. See Appendix A [P2-V05]. | `(COMPANY - moderator)` pattern |
| **Rapporteur** | Frequent keyword, but difficult to structure. Consider whether to include it. | No reliable role-to-company mapping |
| **FL Summary** | None found | |
| **SessionNotes (Chair)** | **No structured pattern**, excluded | Chair is mentioned, but not in SessionNotes form |
| **Embedded equation** | None found | |
| **Embedded figure** | **Rare**, included. See Appendix A [P2-V09]. | Excludes cover logos and annex figures. See Step 4 §4.3. |
| **Embedded table** | **Small number** per report. See Appendix A [P2-V04]. | Included |
| **Report without headings** | **#121-bis** uses only the Normal style | Can be parsed with text patterns |
| **TDoc reference pattern** | **R3-NNNNNN (six digits)** | |
| **bis meetings** | **Three case-insensitive forms** | bis/Bis, bis-e, -bis |

<a id="17-ran3-phase-2-resolution과-decision의-관계-권위-정의"></a>
### 1.7 Resolutions and Decisions in RAN3 Phase-2

> This section defines the distinction between a Resolution and a Decision. Later scope decisions, such as Step 3 §3.2 and Step 5 §6.3, use this definition.

RAN3 Final Reports use **Resolution and Decision for distinct levels of information**:

```
[TDoc] R3-2400001 Example discussion (synthetic)
  Decision: The document was noted.     ← Document disposition (Phase 1 status)
  Agreement: Record the selected option.     ← technical agreement (illustrative)
  Agreement: Use the proposal in the trial.  ← technical agreement (illustrative)
  WA: Keep both choices under review.         ← working assumption (illustrative)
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

### CQ4. Roles (Moderator) — **included for RAN3**

| # | Competency Question |
| --- | --- |
| 4-1 | Who moderated a given Agenda Item, and which company did they represent? |
| 4-2 | Which Agenda Items did a given company moderate? |
| 4-3 | What share of Agenda Items did a given company moderate? |

**Difference from RAN2:** The RAN2 design excludes CQ4 because moderator entries were uncommon. RAN3 includes it because it has many structured moderator entries. See Appendix A [P2-V05].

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

**Difference from RAN2:** RAN2 excludes CQ6-3. RAN3 includes it because moderator data is available.

---

### CQ Result Rules

### Default Sort Order

| CQ group | Primary sort | Secondary sort | Implementation field |
| --- | --- | --- | --- |
| CQ1. Look up Resolutions | Meeting number DESC | Agenda number ASC, sequence ASC | `meetingNumberInt DESC` |
| CQ2. Trace TDocs and Resolutions | Meeting number DESC | Sequence ASC | `meetingNumberInt DESC` |
| CQ3. Contributions by company | Count DESC | Company name ASC | `count DESC` |
| CQ4. Roles | Count DESC | Company name ASC | `count DESC` |
| CQ6. Trends and comparisons | Meeting number DESC (newest first) | Meeting name DESC | `meetingNumberInt DESC` |

// ★ Newest first: use DESC for all groups, including CQ6, unless the question asks for oldest first.

### Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List query | 10 | CQ1-1–1-7, CQ2, CQ4-1–4-2 |
| Top-N query | 10 | CQ1-8, CQ3, CQ4-3 |
| Trends | All | CQ6 |

---

## 3. Scope

### 3.1 In Scope

| Category | Included material | Notes |
| --- | --- | --- |
| **Resolution** | Agreement, Conclusion, Working Assumption | CQ1~3, CQ6 |
| **Roles** | Summary (derived from Moderator records) | CQ4, CQ6-3. **Included for RAN3.** |
| **Embedded content** | Table and Figure | Included to capture the full Resolution |
| **Data source** | Final Report body | Excludes annexes |

### 3.2 Out of Scope

| Excluded material | Reason |
| --- | --- |
| `Decision:` pattern | Duplicates Phase 1 status. Records document disposition rather than a Resolution |
| SessionNotes (Chair) | The text mentions the chair, but has no structured pattern for SessionNotes |
| Rapporteur | Frequent keyword without a reliable role-to-company mapping |
| Annexes B, C, D, E, and F | Parser reads the body only |
| Chart/Equation | Figure handles chart units because there is no dedicated chart extractor. No equations were observed. |
| contentWithEquations | No equations were observed |
| CQ5 (Follow-up actions) | Requires annexes |

### 3.3 Terminology

> Step 1 §1.7 defines both terms and their relationship, with examples. This table summarizes the inclusion choices for Ontology 101 in Step 3.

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
| CQ4. Roles (Moderator) | ✅ **Included** |
| CQ5. Follow-up actions | ❌ Excluded (requires annexes) |
| CQ6. Trends and comparisons | ✅ Included, including CQ6-3 |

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
| Domain | 3GPP RAN3 TDoc metadata |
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
| **AgendaItem** | CQ1-4 and **CQ4** (roles by agenda item) | ✅ Required |
| **Company** | CQ3 (contributions) and **CQ4** (Moderator company) | ✅ Required |
| **Release** | CQ1-5 (Resolutions by release) | ✅ Required |
| **Spec** | CQ1-6, CQ3-3 (Resolutions by specification) | ✅ Required |
| **WorkItem** | CQ1-7, CQ3-2 (Resolutions by WI) | ✅ Required |
| CR | Used indirectly in specification links | ⚠️ Indirect |
| LS | — | ❌ Not needed |
| Contact | — | ❌ Not needed |
| WorkingGroup | — | ❌ Not needed |

**RAN3 decision:** Role analysis in CQ4 also requires Company and AgendaItem.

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
| **Required** | submittedBy, belongsTo, presentedAt, targetRelease, relatedTo, modifies | CQ1–4, CQ6 |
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

**RAN3 decision:** With CQ4 in scope, Company and AgendaItem also support role analysis.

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
| Scope | 51 RAN3 Final Reports |
| Format | Word document (.docx) |
| Scope | Body only, excluding annexes |

---

## 3. Terms

### 3.1 Resolutions

| Term | Multiple instances? | Independent object? | Class? | Measured count |
| --- | --- | --- | --- | --- |
| **Agreement** | ✅ | ✅ | ✅ Class | Appendix A [P2-V01] |
| **Conclusion** | ✅ | ✅ | ✅ Class | Appendix A [P2-V02] |
| **Working Assumption** | ✅ | ✅ | ✅ Class | Appendix A [P2-V03] (combines `Working Assumption:` and `WA:`) |

### 3.2 Role classes — **included for RAN3**

> Scan of all 51 RAN3 Final Reports:
>
> - **Moderator:** Structured as `(COMPANY - moderator)` or `(moderator - COMPANY)` (Appendix A [P2-V05]).
> - Rapporteur: Frequently mentioned, but difficult to structure, so it is excluded.
> - FL Summary was not found. Ad-hoc Chair has no structured pattern. Both are excluded.
>
> **RAN3 decision:** The structured Moderator pattern supports including the **Summary** class.

| Term | Multiple instances? | Independent object? | Class? | Measured count |
| --- | --- | --- | --- | --- |
| **Summary** (derived from Moderator) | ✅ | ✅ | ✅ Class | Appendix A [P2-V05] |

### 3.3 Relationships

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **references** | A Resolution cites a Tdoc | CQ2-1, CQ2-2 |
| **madeAt** | A Resolution came out of a Meeting | CQ1-1–1-3 |
| **resolutionBelongsTo** | A Resolution belongs to an AgendaItem | CQ1-4 |
| **hasTable** | A Resolution references a Table | — |
| **hasFigure** | Resolution references a Figure | - |
| **containedIn** | Table or Figure belongs to a Meeting | - |
| **moderatedBy** | Summary → Company (the moderator's company) | **CQ4** |

*`moderatedBy` is included for CQ4.*
*`hasFigure` links figures within the resolution's own body block range, using the same positional rule as RAN1. The Figure class represents charts as well, so there is no `hasChart`.*
*`promotedTo` (WorkingAssumption → Agreement) was considered and then excluded in Step 5 §3.4. RAN3 Final Reports do not expose a reliable pattern for automated extraction of this transition. The Step 7 mapping table therefore omits it.*

### 3.4 Attributes

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **content** | Resolution body text | CQ2-3 |
| **resolutionId** | Unique Resolution identifier | All |
| **sequence** | Order within an agenda item | CQ1 |
| **hasConsensus** | Indicates consensus | — |
| **note** | Additional explanation | — |
| **hasFFS** | Whether the text contains "For Further Study" | — |
| **hasTBD** | Whether the text contains "To Be Determined" | — |
| **summaryType** | Summary type (Moderator) | CQ4 |

*`summaryType` identifies the Moderator role.*
*The data contains no equations or round identifiers, so the design omits `contentWithEquations` and `roundNumber`.*

### 3.5 Embedded Content

| Term | Pattern | Notes |
| --- | --- | --- |
| **Table** | Table embedded in the report | Small number (0–5 per report) |
| **Figure** | Figure in the report body, with or without a caption | Rare. See Appendix A [P2-V09]. |

*Figure represents chart units. No equation instances were observed, so this design uses neither a Chart nor an Equation class.*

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
| **CQ4-1~4-3** | **Summary, moderatedBy, Company, AgendaItem** |
| CQ6-1–6-2 | Terms for CQ1 and CQ3, plus madeAt |
| **CQ6-3** | **Summary, moderatedBy, madeAt** |

---

## 5. Summary

### 5.1 Term List

| Category | Terms |
| --- | --- |
| **Resolution** | Agreement, Conclusion, Working Assumption |
| **Role source** | Summary (derived from Moderator) |
| **Relationship** | references, madeAt, resolutionBelongsTo, hasTable, hasFigure, containedIn, **moderatedBy** |
| **Property** | content, resolutionId, sequence, hasConsensus, note, hasFFS, hasTBD, **summaryType** |
| **Embedded Content** | Table, Figure |

### 5.2 RAN3 inclusion and exclusion decisions

| Item | RAN3 | Evidence |
| --- | --- | --- |
| **Summary class** | ✅ **Included** | Many structured Moderator entries (Appendix A [P2-V05]) |
| **moderatedBy** | ✅ **Included** | Supports CQ4 |
| **summaryType** | ✅ **Included** | Represents the Moderator type |
| **CQ6-3** | ✅ **Included** | Tracks moderator assignments over time |
| SessionNotes | ❌ Excluded | No structured pattern |
| Figure | ✅ **Included** | Each RAN WG keeps and tracks figures. See Step 4 §4.3. |
| Chart/Equation | ❌ Excluded | Figure retains charts. No equations were observed. |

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

### 3.2 Role terminology — **included**

> Step 3 §3.2 includes the Summary class based on Moderator entries.
> The Summary class supports CQ4 on roles.

| Term | Multiple instances? | Independent object? | Class? |
| --- | --- | --- | --- |
| **Summary** (derived from Moderator) | ✅ | ✅ | ✅ Class |

> **RAN3 decision:** Many structured Moderator entries support **inclusion**.

### 3.3 Other Terms

| Term | Decision |
| --- | --- |
| references, madeAt, resolutionBelongsTo, hasTable, hasFigure, containedIn, moderatedBy | ❌ Relationships (Step 5) |
| content, resolutionId, sequence, sessionContext, note, hasFFS, hasTBD, hasConsensus, summaryType | ❌ Properties (Step 5) |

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

### 4.2 TDoc subclass — Summary

| Class | Definition | Instance count |
| --- | --- | --- |
| **Summary** (subclass of Tdoc) | Record of a Moderator role | See Appendix A [P2-V05] |

**Why Summary is a class:**

- Moderator entries follow a structured `(COMPANY - moderator)` pattern.
- A separate class supports CQ4 on roles and CQ6-3 on moderator trends.
- RAN3 uses one Summary type, Moderator, without a roundNumber property.

> **RAN3 decision:** Many structured Moderator entries support **inclusion**.

### 4.3 Embedded Content Classes

| Class | Definition | Stored in Graph DB | Separate storage |
| --- | --- | --- | --- |
| **Table** | Embedded table | ID, caption, filePath | Original HTML |
| **Figure** | Figure embedded in the document | ID, caption, filePath | Original image file |

**Why Table and Figure are classes:**

- A Resolution can reference multiple table instances.
- Tables are substantive technical content, not layout elements. Extract them from the Resolution body with or without captions. Step 7 defines table identification.

> Figure extraction uses the image immediately before a `Figure X:` caption definition and the uncaptained units identified by the shared `docx_figures.report_units` helper. There is no minimum size. Content before `docx_figures.cover_end` and at or after the first annex block is excluded. RAN3 also stores chart units as figures. An uncaptained unit yields a Figure for each component. If it consists solely of shapes, its drawing XML is retained as an `.xml` file. Additional components of a captioned figure go in `moreFilePaths` without changing the existing ID or primary `filePath`. Retaining XML and media does not imply that every unit can be rendered. See `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/figure_extractor.py` for the implementation and Appendix A [P2-V09] for historical results.

> Figure represents chart units without a separate Chart class. There were no Equation instances (Step 1 §1.6).

---

## 5. Full Class Hierarchy

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN3 Meeting Ontology                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  Tdoc (Phase 1)                   Resolution (new in Phase 2)   │
│  ├── CR (Phase-1)                 ├── Agreement ⭐              │
│  ├── LS (Phase-1)                 ├── Conclusion ⭐             │
│  └── Summary ⭐ (Phase-2 addition) └── WorkingAssumption ⭐      │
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
│  Table ⭐    Figure ⭐                                           │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

⭐ = New Phase 2 class

---

## 6. Summary

### 6.1 New Classes in Phase 2

| Hierarchy | Classes |
| --- | --- |
| **Resolution hierarchy** | Resolution (abstract), Agreement, Conclusion, WorkingAssumption |
| **TDoc subclass** | Summary |
| **Embedded Content** | Table, Figure |

### 6.2 Terms Not Defined as Classes

| Term | Reason | Representation |
| --- | --- | --- |
| references, madeAt, and related terms | Relationship | Step 5 |
| content, note, and related terms | Attribute | Step 5 |

### 6.3 RAN3 class inclusion and exclusion decisions

| Class | RAN3 | Evidence |
| --- | --- | --- |
| Summary | ✅ Included | Many structured Moderator entries |
| SessionNotes | ❌ Excluded | No structured pattern (Step 1 §1.6) |
| Figure | ✅ Included | Figures are rare, but every RAN WG retains and tracks them. See Step 4 §4.3. |
| Chart | ❌ Excluded | Figure retains chart units without a separate chart extractor. See Step 4 §4.3. |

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
| resolutionId | String | Unique Resolution identifier (e.g., AGR-124-8.1-001) |
| content | String | Resolution body text |
| sequence | Integer | Order within an agenda item |
| sessionContext | String | Session details (e.g., "Thursday session", "Online") |
| note | String | Additional explanation (Note: ...) |

> RAN3 had no embedded equations, so this design keeps `content` and omits `contentWithEquations` (Step 1 §1.6).

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| references | Tdoc | Tdoc referenced by the Resolution |
| madeAt | Meeting | Meeting where the Resolution was made. Match JSON-LD `madeAt` to Phase 1 `Meeting.id` exactly |
| resolutionBelongsTo | AgendaItem | Agenda item containing the Resolution |
| hasTable | Table | Table referenced by the Resolution |
| hasFigure | Figure | Figure referenced by the Resolution |

> RAN3 represents charts through Figure and does not define `hasChart`.

> The current [loader](../../../../../../../../scripts/tsg/RAN/formal/RAN3/phase-2/neo4j/01_load_decisions.py) uses `MATCH` on the `Meeting.id` equal to the JSON-LD `madeAt`. Phase-1 provides meeting nodes, and this phase links to those existing nodes. The original canonical MERGE design used the same normalization function as Phase-1 before using the canonical value from `madeAt` or `containedIn` as a `MERGE` key. In that design, Phase-1 removed the `-e` suffix. Skipping that normalization in Phase-2 could create two nodes for one meeting, one with a null ID. The historical design required an explicit `m.id` in `ON CREATE SET`, using the same ID pattern and canonicalization helper as Phase-1.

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

> RAN3 does not define `promotedTo` (WA → Agreement) because automatic extraction of that transition is unreliable.

---

## 4. TDoc subclass properties — Summary

> RAN3 includes Summary because it has many structured Moderator entries (Step 4 §4.2).

### 4.1 Summary

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| summaryType | String (Enum) | Summary type. The sole value is "Moderator". |

> Reports have no structured round field. Moderator is the sole Summary type, so `roundNumber` is not defined.

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| moderatedBy | Company | Moderator's company |

> RAN3 defines `moderatedBy`, without SessionNotes or a Chair relationship.

---

## 5. Properties of Embedded Content Classes

### 5.1 Table

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| tableId | String | Unique Table identifier (e.g., TBL-124-001) |
| caption | String | Table caption text |
| filePath | String | Path to the original table file (HTML) |
| tableNumber | String | Original table number (e.g., "Table 7.8-1") |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the Table |

### 5.2 Figure

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| figureId | String | Unique Figure identifier (e.g., FIG-126-001) |
| caption | String | Figure caption text |
| filePath | String | Source image file path |
| figureNumber | String | Figure number as shown in the source (e.g., "Figure 1") |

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
| 6 | containedIn | Table, Figure | Meeting | Meeting containing the table or figure |
| 7 | moderatedBy | Summary | Company | Moderator's company |
| 8 | hasFigure | Resolution | Figure | Figure referenced by the Resolution |

> `moderatedBy` supports CQ4.
> `chairedBy`, `hasChart`, and `promotedTo` are not defined in this design.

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
| 9 | summaryType | Summary | String (Enum) | Summary type (Moderator) |
| 10 | tableId | Table | String | Unique Table identifier |
| 11 | caption | Table, Figure | String | Caption text |
| 12 | filePath | Table, Figure | String | Source file path |
| 13 | tableNumber | Table | String | Table number in the source |
| 14 | figureId | Figure | String | Unique Figure identifier |
| 15 | figureNumber | Figure | String | Figure number in the source |

> `summaryType` supports CQ4.
> `contentWithEquations`, `roundNumber`, Chart properties, and `equations` are outside this design's classes or observed data.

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
| **CQ4-1~4-3** | **moderatedBy, Summary, Company, AgendaItem** | ✅ |
| CQ6-1–6-2 | madeAt (time series) and CQ1/CQ3 properties | ✅ |
| **CQ6-3** | **moderatedBy, madeAt (time series)** | ✅ |

**All CQs are answerable in this design.** ✅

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
| sequence | Integer | 1 | ✅ | Position within an agenda item. It can be read from the resolutionId, for example 001 in AGR-124-8.1-001. |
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

### 3.5 Summary

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| summaryType | String (Enum) | 1 | ✅ | Currently only "Moderator" |

> RAN3 has one Summary type (Moderator), without a `roundNumber` property.

### 3.6 Table

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| tableId | String | 1 | ✅ | Primary key, pattern: `TBL-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Table caption, if present |
| filePath | String | 1 | ✅ | Path to the original HTML file |
| tableNumber | String | 0..1 | ❌ | Original table number |

### 3.7 Figure

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| figureId | String | 1 | ✅ | Primary key, pattern `FIG-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Figure caption (caption-based extraction only) |
| filePath | String | 0..1 | ❌ | Source image path, present when the run writes the file |
| figureNumber | String | 0..1 | ❌ | Source figure number (caption-based extraction only) |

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

> Figure represents chart units without a `hasChart` relationship.
> madeAt has cardinality 1. RAN3 had no examples of one resolution produced in multiple meetings.

### 4.2 Additional WorkingAssumption Relationships (Not Applicable)

> The design omits `promotedTo` (WA → Agreement). See Step 5 §3.4.

### 4.3 Inverse AgendaItem Relationship (Phase 1 Extension)

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| hasResolutions | AgendaItem | Resolution | 0..* | ❌ | resolutionBelongsTo |

### 4.4 Summary relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| moderatedBy | Summary | Company | 0..1 | ✅ | - |

> Original moderatedBy cardinality: 0..1, allowing null when the company name could not be parsed.
> The single-value constraint reflects the original design. The current JSON-LD and loader also accept a list of company URIs for co-moderators, such as the joint CMCC and Lenovo entry in `summaries.jsonld`. See the [company matching procedure](../step2_neo4j.md#company-matching).
> SessionNotes and its `chairedBy` relationship are outside this design.

### 4.5 Embedded Content Relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| containedIn | Table, Figure | Meeting | 1 | ✅ | - |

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
| Table | tableId, filePath |
| Figure | figureId |

### 5.2 Required Object Properties

| Class | Required Properties |
| --- | --- |
| Resolution | madeAt, resolutionBelongsTo |
| Table | containedIn |
| Figure | containedIn |

> In the original design, Summary.moderatedBy was optional (0..1) and could be null if the company name could not be parsed.

---

## 6. Functional Properties

Object properties that allow a single value:

| Property | Domain | Range | Description |
| --- | --- | --- | --- |
| madeAt | Resolution | Meeting | A Resolution is made at only one meeting |
| resolutionBelongsTo | Resolution | AgendaItem | A Resolution belongs to only one agenda item |
| moderatedBy | Summary | Company | Originally at most one company per Summary |
| containedIn | Table, Figure | Meeting | Each Table or Figure belongs to one Meeting |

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
| Agreement | resolutionId | `AGR-{meeting}-{agenda}-{seq}` | AGR-124-8.1-001 |
| Conclusion | resolutionId | `CON-{meeting}-{agenda}-{seq}` | CON-124-9.2-001 |
| WorkingAssumption | resolutionId | `WA-{meeting}-{agenda}-{seq}` | WA-124-8.1-001 |

**ID components:**

- `{meeting}` is the **original spelling** of the meeting-number token in resolutionId (e.g., 91, 100, 124, or 121-bis). The join uses the distinct meeting identity produced by the Phase-1 parser. Store that URI in `madeAt` and match it against `Meeting.id`.
- `{agenda}`: Agenda item number (e.g., 8.1, 9.2.1).
- `{seq}`: Sequence number within the agenda item (001, 002, ...).

> Includes three case-insensitive bis forms (e.g., AGR-121-bis-8.1-001 and AGR-114bis-e-8.1-001). The `121-bis` and `114bis-e` tokens in resolutionId retain the filename spelling. Meeting matching uses the `madeAt` URI from the Phase-1 meeting identity.

### 3.3 Summary ID

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Summary | (inherited from Tdoc) | `SUM-{meeting}-{agenda}-{seq}` | SUM-124-8.1-001 |

> Summary IDs follow the same structure as Resolution IDs.

### 3.4 Embedded Content ID

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Table | tableId | `TBL-{meeting}-{seq}` | TBL-124-001 |
| Figure | figureId | `FIG-{meeting}-{seq}` | FIG-126-001 |

**ID components:**

- `{meeting}` is the meeting number (e.g., 91, 100, 124, or 121-bis).
- `{seq}`: Sequence number within the meeting (001, 002, ...).

> Figure IDs also cover charts, so there is no separate Chart ID (CHT-).

---

## 4. Data Source Mapping

### 4.1 Resolution Mapping

**Source**: Final Report body

| Relationship | Source | Transformation |
| --- | --- | --- |
| references → Tdoc | Reference in content | Extract six-digit references matching `R3-\\d{6}` |
| madeAt → Meeting | Document metadata | Store the meeting URI under the Phase 1 identity rules in `madeAt` and match the same `Meeting.id` in the loader |
| resolutionBelongsTo → AgendaItem | Section header | Extract the agenda number. **Match an AgendaItem from the same meeting**, identified by madeAt |
| hasTable → Table | Resolution body block range | Link a Table from the same meeting if its `paragraph_index` falls in the half-open `body_blocks` interval `[start, end)`, from the resolution label to just before the end block. |
| hasFigure → Figure | Resolution body block range | Link a Figure from the same meeting if its top-level block number (`paragraph_index`) falls in the same interval as for hasTable. |

*As in RAN1, hasTable and hasFigure do not use `Table N` or `Figure N` mentions in the decision text, which often refer to a TS or another TDoc. See the note in Step 1.*

> TDoc pattern: `R3-\\d{6}` (**six digits for RAN3**).

**When a references → Tdoc match fails:**

| Condition | Handling |
| --- | --- |
| Extracted TDoc number exists in Phase 1 | Create a references relationship to the existing instance |
| The extracted TDoc identifier is absent from Phase-1 | Log the missing target and omit the references relationship |

*If a `R3-\\d{6}` reference in a Resolution has no matching Phase-1 TDoc, omit the link instead of creating a new node.*

The current [meeting identifier parser](../../../../../../../../scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/report_parser.py) calls the Phase-1 rules for meeting identity. The [loader](../../../../../../../../scripts/tsg/RAN/formal/RAN3/phase-2/neo4j/01_load_decisions.py) exactly matches `madeAt` in JSON-LD against `Meeting.id`. The meeting format remains part of the identity, and Phase-1 supplies the meeting node.

**Historical canonical matching and filename normalization examples:**

| Final Report filename | Extracted meeting number | Phase-1 match |
| --- | --- | --- |
| Final_Report_RAN3-124.docx | RAN3#124 | canonicalMeetingNumber = "RAN3#124" |
| Final_Report_RAN3-121-bis.docx | RAN3#121bis (Phase-1 §6.1 normalization: `-bis` → `bis`) | canonicalMeetingNumber = "RAN3#121bis" (observed in Neo4j) |
| Final_Report_RAN3-119bis.docx | RAN3#119bis | canonicalMeetingNumber = "RAN3#119bis" |

**Meeting number extraction:**

> Extract the meeting number from the filename. Match the three bis variants (bis/Bis, bis-e, and -bis) without case sensitivity.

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
| 1 | `no [0–1 words] consensus` | "no consensus", "no RAN3 consensus" |
| 2 | `not [0–1 intervening words] consensus` | "not consensus", "currently not consensus" |
| 3 | `did not reach consensus` |  |
| 4 | `could not reach consensus` |  |
| 5 | `has not reached consensus` |  |
| 6 | `lack of consensus` |  |

*"Not supported" indicates an outcome of non-support, rather than a lack of consensus, so it does not set hasConsensus to false.*

### 4.4 Additional WorkingAssumption Mapping

> The design omits the `promotedTo` mapping. See Step 5 §3.4.

### 4.5 Summary mapping

**Source:** Moderator patterns in the Final Report body

**Patterns:**

- `(COMPANY - moderator)` places the Moderator label after the company's name.
- `(moderator - COMPANY)` places the company's name after the Moderator label.

| Property or relationship | Source | Mapping rule |
| --- | --- | --- |
| summaryType | Fixed value | "Moderator" |
| moderatedBy → Company | Moderator pattern | Extract the company name and match the Phase-1 Company instance |

> The design has no `roundNumber` mapping, because RAN3 does not distinguish rounds.

### 4.6 Table Mapping

**Source**: Final Report body `<w:tbl>`

**Identification criteria:**

1. Caption-based: Look for a `Table {number}` caption paragraph (`caption.TABLE`) in the three paragraphs immediately preceding the table. Use the same identifier grammar as TDoc captions, including annex letters, letter suffixes, placeholders, and Roman numerals (`7.8-1`, `6.1.1-x`, `A.3-1`, `7.3.1.1.2-5E`, `X.12`). A parser accepting only digits, dots, and hyphens would split `Table 6.1.1-x: Example title` into number `6.1.1` and title `x: Example title`.
2. Structure-based: Select an uncaptioned `<w:tbl>` with more than three rows and containing numbers or equations, excluding agenda and schedule patterns.

*Note: Exclude tables used only for formatting, including agendas, schedules, and TDoc lists.*

| Property | Source | Conversion rule |
| --- | --- | --- |
| tableId | Generated | `TBL-{meeting}-{seq}` |
| caption | Body text pattern | `Table {number}: {title}`, or `Table {number}` if the title is absent |
| filePath | Saved conversion | HTML file path |
| tableNumber | Caption pattern | `Table {number}` (e.g., `Table 6.1.1-x` and `Table A.3-1`) |

| Relationship | Source | Transformation |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |

### 4.7 Heading Style Mapping

> RAN3 Final Reports use additional styles for headings.
> Agenda item extraction must account for them.

| Heading style | Mapping | Notes |
| --- | --- | --- |
| Heading 2 | Agenda Level 1 | Standard |
| Heading 3 | Agenda Level 2 | Standard |
| Heading 4 | Agenda level 3 | Standard |
| Heading 5 | Agenda Level 4 | Standard |
| toc 2–5 | **Map to the same levels as Heading N** | RAN3 custom use of toc in place of heading styles |
| **Proposal** | **Treat as body text, not an agenda heading** | RAN3 custom style |
| Normal5 | Treat as body text | Custom style in some reports |
| FP, TH, TT | Treat as body text | Infrequent custom styles |

**Special handling for RAN3#121bis (filename `RAN3-121-bis.docx`):**

> This file has no Heading styles and 5,305 Normal-style blocks.
> **Use text patterns to detect headings:**
> - Detect agenda numbers such as `8.1` or `9.2.1` together with bold text or uppercase lettering.
> - If detection fails, use a flat structure with all Resolutions assigned to the top-level agenda.

### 4.8 Null Handling

| Property or relationship | Condition | Handling | Log level |
| --- | --- | --- | --- |
| content | Parsing fails | Do not create a Resolution instance | ERROR |
| references | TDoc number absent from Phase 1 instances | Skip only this reference (see §4.1) | WARNING |
| references | TDoc number parsing fails | Skip only this reference | WARNING |
| moderatedBy | Company name cannot be parsed | Retain null (expected) | WARNING |
| caption (Table/Figure) | No caption | Retain null (expected) | - |

**Rules:**

- `content` is required on a Resolution (cardinality 1). If it cannot be populated, do not create the instance.
- `moderatedBy` is optional (cardinality 0..1 in this design). Null is expected if the company name cannot be parsed.
- `caption` is optional (cardinality 0..1), so null is expected if no caption is available.

### 4.9 Figure mapping

**Source:** Final Report body blocks and their figure components, excluding headers and footers

**Identification** (same rule as RAN1, RAN2, and RAN4; see the note in Step 4 §4.3):

1. Caption-based: Use the figure in the element immediately preceding a `Figure {number}` caption definition (`caption.FIGURE`, not an in-text reference). Check captions in top-level body paragraphs and in table cells.
2. Uncaptioned units: The shared `docx_figures.report_units` helper recognizes DrawingML and VML images, non-equation OLE objects, grouped shapes, drawing canvases, SmartArt, and charts. Units inside table cells and text boxes qualify, with no minimum size. Skip a unit if the caption-based route already captured an image it contains.

*Exclude the cover, including the 3GPP logo before `docx_figures.cover_end`, and content at or after `annex.block_annex_start`. Use the same annex boundary as table and decision extraction. Equation images, equation OLE, individual shapes, and text boxes are not counted as figure units.*

| Property | Source | Mapping rule |
| --- | --- | --- |
| figureId | Generated | `FIG-{meeting}-{seq}` (sequence within the meeting, with caption-based figures first) |
| caption | Caption pattern | `Figure {number}: {title}`, or `Figure {number}` if there is no title. Leave blank for uncaptained units. |
| filePath | Figure component | `ontology/output/tsg/RAN/formal/figures/RAN3/RAN3_{num}/FIG-{num}-{seq}{ext}`. Write one Figure per component, or retain the unit as `.xml` if drawn entirely with shapes. |
| moreFilePaths | Additional components of a captioned figure | Optional list of relative paths for preserved files besides the primary file |
| figureNumber | Caption pattern | `Figure {number}` (caption-based extraction only) |

| Relationship | Source | Mapping rule |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |
| hasFigure (Resolution → Figure) | Resolution body block range | Same rule as hasFigure in §4.1 |

---

## 5. Example Instances

The following examples use synthetic text and identifiers to show the structure.

### 5.1 Agreement Example

```json
{
  "@type": "Agreement",
  "resolutionId": "AGR-124-8.1-001",
  "content": "Adopt proposal A.",
  "sequence": 1,
  "note": null,
  "hasFFS": false,
  "hasTBD": false,
  "references": [
    { "@id": "tdoc:R3-990001" },
    { "@id": "tdoc:R3-990002" }
  ],
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN3#124" }
}
```

### 5.2 Conclusion Example

```json
{
  "@type": "Conclusion",
  "resolutionId": "CON-124-9.2-001",
  "content": "Confirm when the procedure under review applies.",
  "sequence": 1,
  "hasConsensus": true,
  "resolutionBelongsTo": { "@id": "agenda:9.2" },
  "madeAt": { "@id": "meeting:RAN3#124" }
}
```

### 5.3 WorkingAssumption Example

```json
{
  "@type": "WorkingAssumption",
  "resolutionId": "WA-124-8.1-001",
  "content": "Use proposal B as a working assumption pending further review.",
  "sequence": 1,
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN3#124" }
}
```

### 5.4 Summary example

```json
{
  "@type": "Summary",
  "summaryType": "Moderator",
  "moderatedBy": { "@id": "company:Ericsson" },
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN3#124" }
}
```

### 5.5 Table example

```json
{
  "@type": "Table",
  "tableId": "TBL-124-001",
  "caption": "Simulation assumptions for handover performance evaluation",
  "filePath": "...",
  "tableNumber": "Table 7.8-1",
  "containedIn": { "@id": "meeting:RAN3#124" }
}
```

**Example Table without a caption**

```json
{
  "@type": "Table",
  "tableId": "TBL-124-015",
  "filePath": "...",
  "containedIn": { "@id": "meeting:RAN3#124" }
}
```

### 5.6 Figure example

**Example of an uncaptained Figure**

```json
{
  "@type": "Figure",
  "figureId": "FIG-126-001",
  "filePath": "ontology/output/tsg/RAN/formal/figures/RAN3/RAN3_126/FIG-126-001.emf",
  "containedIn": { "@id": "meeting:RAN3#126" }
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
| Summary | SUM-{m}-{a}-{s} | Moderator pattern | [P2-V05] |
| Table | TBL-{m}-{s} | Body `<w:tbl>`, using the caption or structure | [P2-V04] |
| Figure | FIG-{m}-{s} | Body figure unit, with or without caption | [P2-V09] |

**Number of Phase-2 relationship instances** (for checking the load):

| Relationship | Domain → Range | Observed count | Notes |
| --- | --- | --- | --- |
| moderatedBy (MODERATED_BY) | Summary → Company | [P2-V06] | Summary [P2-V05] less entries for which company parsing failed |
| references (REFERENCES) | Resolution → Tdoc | [P2-V07] | Successfully matched a Phase-1 TDoc |
| hasFigure (HAS_FIGURE) | Resolution → Figure | See notes for [P2-V09] | Figure within the resolution's own body block range |

### 6.2 Mapping Rules

| Class | Identification pattern | Fields extracted |
| --- | --- | --- |
| Agreement | Text block starting with `Agreement:` | content, references, hasFFS, hasTBD |
| Conclusion | Text block starting with `Conclusion:` | content, hasConsensus |
| WorkingAssumption | Text block starting with `Working Assumption:` or `WA:` | content |
| Summary | `(COMPANY - moderator)` pattern | summaryType, moderatedBy |
| Table | Caption pattern or structural extraction | caption (optional), filePath, tableNumber |
| Figure | Caption pattern or uncaptained unit | caption (optional), filePath, figureNumber (optional) |

### 6.3 Summary of RAN3 design decisions

| Item | RAN3 |
| --- | --- |
| TDoc reference pattern | `R3-\\d{6}` (six digits) |
| Meeting number source | Filename |
| bis meetings | **Three forms** (bis/Bis, bis-e, -bis). 14 bis meetings. |
| Report without Heading styles | **#121bis** (filename `RAN3-121-bis.docx`, parsed by text patterns) |
| Additional heading styles | **toc 2–5, Proposal, Normal5, FP/TH/TT** |
| Summary | ✅ Derived from Moderator |
| SessionNotes | ❌ Not defined |
| Figure | ✅ With or without a caption (Step 7 §4.9) |
| Chart/Equation | ❌ Not defined. Figure retains charts. |
| contentWithEquations | ❌ Not defined |
| roundNumber | ❌ Not defined |

---

## 7. Design Complete

The Phase 2 ontology design is complete.

### 7.1 Embedded Content Handling

| Content | Graph DB | Separate storage | Conversion |
| --- | --- | --- | --- |
| **Table** | Metadata (ID, caption, filePath) | Original table as HTML | Parse XML and convert to HTML |
| **Figure** | Metadata (ID, caption, filePath) | Source image file | Extract components, or retain unit XML for a unit drawn entirely with shapes |

> Figure retains charts. There were no equations in the dataset and no separate Chart or Equation handling.

---

## Appendix A: Baseline measurements

> This table records the baseline counts for the design.
>

> Update this table when recording measurements for newly added meetings.
>

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P2-V01 | Agreement count | 2,028 | Parse of 60 reports at the time of measurement (same count on disk and in Neo4j) |
| P2-V02 | Conclusion count | 537 | Parse of 60 reports. #94, #97, and #93bis accounted for 87% (468). |
| P2-V03 | WorkingAssumption count | 357 | Parse of 60 reports |
| P2-V04 | Table count | 24 | Parse of 60 reports across 14 meetings with tables, identified by caption or structure |
| P2-V05 | Summary (Moderator) count | 309 | Parse of 60 reports. 269 have a moderator company (`moderatedBy`). |
| P2-V06 | MODERATED_BY relationship count | 261 | Of 269 Summary records with a moderator company, 261 matched a Phase-1 Company. Of all 309 records, 48 have no relationship. |
| P2-V07 | REFERENCES relationship count | 329 | Resolution → Tdoc. Count only TDoc identifiers written in the decision body. Each target exists in Phase-1, matching the 329 JSON-LD `references`. |
| P2-V08 | Total Resolution count | 2,922 | 2,028 Agreement + 537 Conclusion + 357 WA |
| P2-V09 | Figure count | 2 | Parse of 60 reports, with the same count on disk and in Neo4j. Two meetings: `FIG-126-001` (block 3002, Visio OLE, `.emf`) and `FIG-93-001` (block 1708, image, `.wmf`). The cover accounts for 57 of 59 units (before `cover_end`), leaving two in the body. Zero caption-based results (three `Figure` captions have no preceding figure) and zero charts. One Resolution has `hasFigure` (`AGR-126-12.3-001` → `FIG-126-001`). |

> Summary (P2-V05) and MODERATED_BY (P2-V06) counts include structured RAN3 Moderator entries.
> No separate counts are defined for SessionNotes, Chart, or Resolutions containing equations, because this design defines no corresponding classes.

> **Preliminary scan versus measured counts (compare Step 1 §1.6):**
> - Preliminary scan estimate (~1,200): 395 Agreement + 533 Conclusion + 272 WA.
> - Parsed measurement (2,922): 2,028 Agreement + 537 Conclusion + 357 WA ([P2-V08]).
> - Conclusion counts are close. The measured Agreement and WA counts are about five and 1.3 times the scan estimates, respectively. The preliminary scan counted patterns rather than parsing the reports.

### A.2 Implementation CQ validation

> The CQs in Step 1 are the **rationale for the ontology design**.
The **validation CQs** below include that design coverage and extend or reorganize it for implementation checks.
>

| Item | Design CQs (design specification) | Validation CQs (implementation) |
| --- | --- | --- |
| Dataset | CQ1, CQ2, CQ3, CQ4, and CQ6 (see Step 1) | Phase-2 CQ dataset |
| Result | - | **22/22 PASS** |
| Result file | - | Phase 2 CQ Cypher results |

---
