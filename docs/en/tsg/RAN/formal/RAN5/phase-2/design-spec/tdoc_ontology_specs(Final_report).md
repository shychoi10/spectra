# Phase 2: Final Report Conclusions and Discussion Ontology

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-2/design-spec/tdoc_ontology_specs(Final_report).md)

Examples of body text, context and equations use placeholders or synthetic values to show the field structure. Each user generates the actual source and parsed output locally. Historical build counts refer to the scope recorded in the relevant section.

This design links Final Report conclusions, discussion, tables, and figures to the Phase 1 graph. Follow the [Phase 2 guide](../README.md) for execution. The observations and appendix measurements reflect the inputs used at the time. In a new environment, parse, load, and run the CQs for selected meetings. The CQ design goals and actual validation results are reported separately.

## Step 1: Define the Domain and Scope

> Define the domain, purpose, questions to answer, users, and maintainers before developing the ontology.

Method reference: [Ontology Development 101 (Noy and McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). The design summary below shows how the project applies that method to its data model.

---

## 1. Answers to the Starting Questions

### 1.1 What is the domain?

**Resolution information in 3GPP RAN5 Final Report bodies**

The reviewed RAN5 Final Reports contain both **Resolution text blocks** (`Conclusion:`) and **Decision patterns** (`Decision:\tThe document was agreed.`). Compared with other WGs, they have virtually no `Agreement:` headings and no `Working Assumption:` headings.

- Conclusion: The text of a technical conclusion and the primary extraction target for Phase 2 ([P2-V01]).
- A Decision records how a document was handled. Phase 1 already captures that in status, so it is outside Phase 2 scope.
- Agreement: Virtually absent, so **excluded**.
- Working Assumption: Absent, so **excluded**.
- Discussion: Context for the TDoc discussion, represented by an extended Tdoc property ([P2-V05]).
- Standalone Moderator roles and structured Summary: No applicable extraction targets, so **excluded**.

### 1.2 For what are we going to use the ontology?

**Extend the Phase 1 TDoc ontology** to support:

- Analyze meeting outcomes by identifying agreements and conclusions.
- Review adoption by linking conclusions, contributions, and related specifications and checking the evidence.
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

- Inputs: Final Reports for RAN5#76 through RAN5#112.
- Files: Final Report DOCX.
- Sequential meeting numbers only, with no bis or -e suffix.

### 1.5 Prerequisites

> This ontology extends the Phase 1 TDoc ontology.
>
> It reuses Phase 1 classes and relationships. Step 2 reviews what is reused.
>

### 1.6 RAN5 Final Report Structure (Full Scan)

| Item | **RAN5** | Evidence |
| --- | --- | --- |
| **Resolution structure** | **Conclusion only** (no Agreement or WA) | Full scan |
| **Resolution count** | [P2-V01] | Measured |
| **Decision pattern** | Present | Excluded because it duplicates Phase 1 status |
| **Discussion text** | [P2-V05] (more than 50 characters) | Extended Tdoc property |
| **Moderator** | **Standalone Moderator roles and structured Summary excluded** | None found in the 37-report review. The 516 paragraphs in 22 reports mentioning the word summarized discussion beneath a Tdoc entry |
| **FL Summary** | **Absent** | |
| **SessionNotes** | **Absent (excluded)** | |
| **Embedded Equation** | **Absent** | |
| **Embedded Figure** | Identified as individual figures in the body, outside the cover and annexes | Included ([P2-V07]) |
| **Embedded Table** | Present | Included |
| **Heading styles** | **Heading 1–8 and TOC1–8** | No custom styles observed in a separate 35-report review. The parsing measurements use 37 reports |
| **TDoc reference pattern** | **R5-NNNNNN (six digits)** | |
| **bis meetings** | **None** (no -e suffix) | |
| **Empty files** | **None** | |
| **Final Report count** | 37 in the review, RAN5#76 to #112, by sequential number | |

### 1.7 Discussion and Conclusion in RAN5 Phase 2

RAN5 Final Reports distinguish **discussion context from conclusions**:

```
[TDoc] R5-241234 CB:#6_UEConTest (discussion)
  Decision:	The document was agreed.   ← Document disposition (Phase 1 status)
  (Discussion text block)              ← Context for the discussion ([P2-V05])
  Conclusion: <conclusion text>        ← Technical conclusion ([P2-V01])
```

- **Discussion**: TDoc discussion context greater than 50 characters ([P2-V05]). Extends the Tdoc with `discussionText`.
- **Conclusion**: A technical outcome modeled as a standalone Resolution instance.
- **Decision**: Corresponds one-to-one to Phase 1 status and is not extracted in Phase 2.
- RAN5 Final Reports lack Agreement headings, so Conclusion is the only Resolution subclass.

---

## 2. Competency Questions

This section defines design questions. Query `references` and `aboutTdoc` according to the relationship the question asks for. To determine whether a specification changed, compare the relevant documents.

> Choose the questions that the resulting knowledge should answer to define the scope.

---

### CQ1. Look Up Resolutions

| # | Competency Question |
| --- | --- |
| 1-1 | Which Conclusions came out of the meeting? |
| 1-2 | Which Resolutions (Conclusions) belong to an agenda item? |
| 1-3 | Which Resolutions relate to a release? |
| 1-4 | Which Resolutions change a specification? |
| 1-5 | Which Resolutions relate to a work item? |
| 1-6 | Which N agenda items have the most Resolutions? |

> With zero Agreements and zero Working Assumptions, omit the CQs for those types. CQ numbering starts with Conclusion.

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
| 4-1 | Who moderated the agenda item and which company are they from? | 0 standalone Moderator roles or structured Summary entries |
| 4-2 | Which agenda items did a given company moderate? | 0 standalone Moderator roles or structured Summary entries |
| 4-3 | What share of moderation did a given company perform? | 0 standalone Moderator roles or structured Summary entries |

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

---

### CQ Result Rules

### Default Sort Order

| CQ group | Primary sort | Secondary sort | Implementation field |
| --- | --- | --- | --- |
| CQ1. Look up Resolutions | Meeting number DESC | Agenda number ASC, sequence ASC | `meetingNumberInt DESC` |
| CQ2. Trace TDocs and Resolutions | Meeting number DESC | Sequence ASC | `meetingNumberInt DESC` |
| CQ3. Contributions by company | Count DESC | Company name ASC | `count DESC` |
| CQ6. Trends and comparisons | Meeting number DESC (newest first) | Meeting name DESC | `meetingNumberInt DESC` |

Newest first: sort meeting numbers in descending order, including for CQ6, unless the question asks for oldest first.

### Default Result Limit

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| List lookup | 10 | CQ1-1–1-5, CQ2 |
| Top N lookup | 10 | CQ1-6, CQ3 |
| Trends | All | CQ6 |

---

## 3. Scope

### 3.1 In Scope

| Category | Included material | Notes |
| --- | --- | --- |
| **Resolution** | Conclusion | CQ1~3, CQ6 |
| **Discussion** | TDoc discussion context | Extends Tdoc with `discussionText` |
| **Embedded Content** | Table and Figure | Tables and figures in Resolution bodies. See §4.3 and Appendix A for figure extraction criteria and measured counts |
| **Data source** | Final Report body | Excludes annexes |

### 3.2 Out of Scope

| Excluded material | Reason |
| --- | --- |
| `Agreement:` text block | Virtually absent, so it cannot serve as a Resolution type |
| `Working Assumption:` | No data |
| `Decision:` pattern | Duplicates Phase 1 status. Records document disposition rather than a Resolution |
| Summary (Moderator) | No standalone Moderator role or structured Summary pattern |
| SessionNotes (Chair) | Absent |
| Rapporteur | Difficult to extract as structured data |
| Annexes B, C, D, E, and F | Parser reads the body only |
| Chart/Equation | RAN5 has no chart extractor and retains chart units as Figure. No equations were found |
| contentWithEquations | No equations |
| CQ4 (Roles) | No standalone Moderator role or structured Summary pattern |
| CQ5 (Follow-up actions) | Requires annexes |

### 3.3 Terminology

| Term | Definition | Notes |
| --- | --- | --- |
| **Conclusion** | Text block starting with `Conclusion:` | Extracted for the ontology ([P2-V01]) |
| **Discussion** | TDoc discussion block text | Used to extend Tdoc properties ([P2-V05]) |
| **Decision** | Single line matching `Decision:\tThe document was ...` | Corresponds to Phase 1 status and is not extracted |

---

## 4. CQ Summary

| CQ group | Status |
| --- | --- |
| CQ1. Look up Resolutions | ✅ In scope |
| CQ2. Trace TDocs and Resolutions | ✅ In scope |
| CQ3. Contributions by company | ✅ In scope |
| CQ4. Moderator roles | ❌ Excluded (no standalone Moderator roles or structured Summary entries) |
| CQ5. Follow-up actions | ❌ Excluded (requires annexes) |
| CQ6. Trends and comparisons | ✅ Included |

> See the CQ list in §3 for counts and distribution.

---

## Step 2: Consider reusing existing ontologies

> Review the concepts to reuse from existing ontologies and decide what to extend for this project.

---

## 1. Review Candidates for Reuse

### 1.1 Phase 1 Ontology

| Item | Description |
| --- | --- |
| Domain | 3GPP RAN5 TDoc metadata |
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
| **AgendaItem** | CQ1-2 (Resolutions by agenda item) | ✅ Required |
| **Company** | CQ3 (contributions) | ✅ Required |
| **Release** | CQ1-3 (Resolutions by release) | ✅ Required |
| **Spec** | CQ1-4, CQ3-3 (Resolutions by specification) | ✅ Required |
| **WorkItem** | CQ1-5, CQ3-2 (Resolutions by work item) | ✅ Required |
| CR | Used indirectly in specification links | ⚠️ Indirect |
| LS | — | ❌ Not needed |
| Contact | — | ❌ Not needed |
| WorkingGroup | — | ❌ Not needed |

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
| Inputs | RAN5 Final Reports |
| Format | Word document (.docx) |
| Scope | Body only, excluding annexes |

---

## 3. Terms

### 3.1 Resolutions

| Term | Multiple instances? | Independent object? | Classification | RAN5 count |
| --- | --- | --- | --- | --- |
| **Conclusion** | ✅ | ✅ | ✅ Class | [P2-V01] |

**Excluded based on the full scan:**
- Agreement: Virtually absent, so **excluded**.
- Working Assumption: Absent, so **excluded**.

### 3.2 Roles (Excluded)

> Full scan of the RAN5 Final Reports:
>
> - **Moderator**: The 516 paragraphs in 22 reports mentioning the word summarized discussion beneath a Tdoc entry. No standalone role or structured Summary pattern was found.
> - Rapporteur: Excluded because it lacks a reliable structured pattern.
> - FL Summary and Ad-hoc Chair were absent and are therefore excluded.
>
> Exclude role-related classes and properties given the structured role extraction scope above.

### 3.3 Discussion (Specific to RAN5)

| Term | Multiple instances? | Independent object? | Classification | RAN5 count |
| --- | --- | --- | --- | --- |
| **Discussion** | ✅ | ❌ Tdoc property | ❌ Property | [P2-V05] |

> Discussion text gives context for the TDoc and is modeled as a **Tdoc property (`discussionText`)**, not a standalone object.
> Store only text longer than 50 characters.

### 3.4 Relationships

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **references** | A Resolution cites a Tdoc | CQ2-1, CQ2-2 |
| **madeAt** | A Resolution came out of a Meeting | CQ1-1 |
| **resolutionBelongsTo** | A Resolution belongs to an AgendaItem | CQ1-2 |
| **hasTable** | A Resolution references a Table | — |
| **containedIn** | A Table or Figure is contained in a Meeting | - |
| **hasFigure** | A Figure falls within the Resolution body range | - |

*hasChart is not defined. RAN5 has no chart-specific extractor, so chart units remain Figure instances. Equation is also absent because there were no OMML or OLE equations.*

### 3.5 Attributes

| Term | Meaning | Related CQ |
| --- | --- | --- |
| **content** | Resolution body text | CQ2-3 |
| **resolutionId** | Unique Resolution identifier | All |
| **sequence** | Order within an agenda item | CQ1 |
| **hasConsensus** | Indicates consensus | — |
| **note** | Additional explanation | — |
| **hasFFS** | Whether the text contains "For Further Study" | — |
| **hasTBD** | Whether the text contains "To Be Determined" | — |
| **discussionText** | TDoc discussion context | — |

*`discussionText` extends Tdoc with RAN5 Final Report discussion text longer than 50 characters ([P2-V05]).*

### 3.6 Embedded Content

| Term | Pattern | Notes |
| --- | --- | --- |
| **Table** | Table in the report | [P2-V02] (identify by caption or structure) |
| **Figure** | Figure in the report body, from the caption path or found as an individual uncaptioned figure | [P2-V07] |

*There is no separate Chart or Equation class. RAN5 retains chart units as Figure because it has no chart extractor, and the reviewed input contains no OMML or OLE equations.*

---

## 4. Terms Required by Each CQ

| CQ | Required terms |
| --- | --- |
| CQ1-1 | Conclusion, madeAt |
| CQ1-2 | Resolution, resolutionBelongsTo |
| CQ1-3~1-5 | Resolution, references → Phase-1 Tdoc/Release/Spec/WorkItem |
| CQ1-6 | Resolution, resolutionBelongsTo |
| CQ2-1~2-4 | Resolution, references, content |
| CQ3-1~3-4 | Resolution, references → Phase-1 Tdoc/Company/WorkItem/Spec |
| CQ6-1–6-2 | Terms for CQ1 and CQ3, plus madeAt |

---

## 5. Summary

### 5.1 Term List

| Category | Terms |
| --- | --- |
| **Resolution** | Conclusion |
| **Discussion** | discussionText (Tdoc property) |
| **Relationship** | references, madeAt, resolutionBelongsTo, hasTable, hasFigure, containedIn |
| **Property** | content, resolutionId, sequence, hasConsensus, note, hasFFS, hasTBD, discussionText |
| **Embedded Content** | Table, Figure |

### 5.2 RAN5 Inclusion and Exclusion Decisions

| Category | RAN5 | Reason |
| --- | --- | --- |
| **Agreement** | ❌ **Excluded** | Virtually absent |
| **Working Assumption** | ❌ **Excluded** | Absent |
| **discussionText** | ✅ **Added** | [P2-V05] |
| CQ4 (Roles) | ❌ Excluded | No standalone Moderator role or structured Summary pattern |
| CQ5 (Follow-up actions) | ❌ Excluded | Requires annexes |
| Figure | ✅ Included | Same figure rules as RAN1, RAN2, and RAN4. See the note in Step 4 §4.3 and [P2-V07] |

### 5.3 Validation

| Check | Result |
| --- | --- |
| Are the terms required by the CQs defined? | Checked against the definitions. Test actual queries within the connected input scope |
| Do all terms fall within the Step 1 scope? | ✅ |
| Can the terms be extracted from Final Reports? | ✅ |
| Does the list match the terms defined directly in Step 2? | ✅ |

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
| **Conclusion** | ✅ | ✅ | ✅ Class |

Although only Conclusion is present, it still shares the general concept of a resolution made at a meeting. Retain **Resolution** as the superclass for consistency across WGs.

**Excluded (based on Step 1 §1.6):**
- Agreement: Virtually absent, so **excluded**.
- Working Assumption: Absent, so **excluded**.

### 3.2 Role Terms (Excluded)

> No standalone Moderator role or structured Summary pattern was found, so the Summary class is unnecessary.

### 3.3 Discussion as an Extended Property, Not a Class

> Discussion gives context for a TDoc, so it is modeled as a **Tdoc property (`discussionText`)**, not a standalone object.
> It is a datatype property, defined in Step 5.

### 3.4 Other Terms

| Term | Decision |
| --- | --- |
| references, madeAt, resolutionBelongsTo, hasTable, hasFigure, containedIn | ❌ Relationships (Step 5) |
| content, resolutionId, sequence, sessionContext, note, hasFFS, hasTBD, hasConsensus | ❌ Attribute (Step 5) |

---

## 4. New Classes in Phase 2

### 4.1 Resolution Hierarchy

| Class | Definition | Instance count |
| --- | --- | --- |
| **Resolution** (abstract) | Technical resolution made at a meeting | - |
| **└─ Conclusion** | Conclusion of a discussion | [P2-V01] |

**Why retain Resolution as the superclass:**

- Keeping Resolution supports reuse of the common query pattern for resolutions.
- Retaining the superclass makes cross-WG queries easier even though RAN5 has only Conclusion.

> Agreement was excluded as virtually absent. WorkingAssumption was excluded as absent. Conclusion remains the sole subclass.

### 4.2 Tdoc Extension Classes (Not Applicable)

> No separate Moderator role or structured Summary pattern was found, so Summary is unnecessary.
> Tdoc gains the `discussionText` property defined in Step 5.

### 4.3 Embedded Content Classes

| Class | Definition | Stored in Graph DB | Separate storage |
| --- | --- | --- | --- |
| **Table** | Embedded table | ID, caption, filePath | Original HTML |
| **Figure** | Figure embedded in the document | ID, caption, filePath, moreFilePaths (optional), figureNumber | Extracted media and XML files |

**Why Table and Figure are classes:**

- A Resolution can reference multiple table instances.
- Include technical tables, not tables for formatting. Examples include RF conformance tests and performance verification results ([P2-V02]).
- Extract substantive content within the Resolution body regardless of whether a caption is present. Step 7 defines the identity criteria.

**Figure extraction rules**

- Read figures from captions (a figure immediately before the paragraph defining `Figure X:`) and individual figures without captions from the shared `docx_figures.report_units`. There is no size minimum.
- Exclude the cover region (before `docx_figures.cover_end`, including the 3GPP logo) and everything from the first annex block onward.
- RAN5 has no separate chart extractor, so it preserves chart units as Figure. Each part of a figure is saved to a file. A unit with shapes but no parts is saved as an `.xml` file.
- Keep existing `filePath` and IDs for captioned Figures and retain additional parts in the optional `moreFilePaths` property. For uncaptioned figures, continue to create a Figure for each part. Retention of XML or media files is distinct from standalone rendering.
- Implementation: `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/figure_extractor.py`. See Appendix A [P2-V07] for counts.

**Change and observation history.** The initial rules considered only top-level `w:drawing` and imposed a 50 KB minimum, missing OLE and VML figures. Later runs applied the shared figure identification rules. In the measured RAN5 reports, all figures after the cover were meeting schedules located after the first annex block, so zero figures were extracted. This is a historical observation. Apply the same rules to verify a new report.

> RAN5 retains chart units as Figure without creating a separate Chart class. The design's lack of an Equation class is separate from the historical observation that the input contained no OMML or OLE equations. The [Phase 2 guide](../README.md) describes current equation extraction and display coverage.

---

## 5. Full Class Hierarchy

```mermaid
classDiagram
  Resolution <|-- Conclusion
  Conclusion --> Tdoc : references / aboutTdoc
  Conclusion --> Meeting : madeAt
  Conclusion --> AgendaItem : resolutionBelongsTo
  Conclusion --> Table : hasTable
  Conclusion --> Figure : hasFigure
  Table --> Meeting : containedIn
  Figure --> Meeting : containedIn
  class Tdoc {
    discussionText
  }
```

Phase 2 defines Resolution, Conclusion, Table, Figure, and `Tdoc.discussionText`. It reuses Meeting, AgendaItem, and Tdoc from Phase 1.

**RAN5 specifics:** Agreement and WorkingAssumption are not defined. The discussionText property is added.

---

## 6. Summary

### 6.1 New Classes in Phase 2

| Hierarchy | Classes |
| --- | --- |
| **Resolution hierarchy** | Resolution (abstract), Conclusion |
| **Embedded Content** | Table, Figure |

**New total: 4**

### 6.2 Terms Not Defined as Classes

| Term | Reason | Representation |
| --- | --- | --- |
| references, madeAt, and related terms | Relationship | Step 5 |
| content, note, and related terms | Attribute | Step 5 |
| Discussion | Tdoc property | Step 5 (discussionText datatype property) |

### 6.3 Classes Not Defined for RAN5

| Class | **RAN5** | Reason |
| --- | --- | --- |
| Agreement | **❌** | Virtually absent |
| WorkingAssumption | **❌** | Absent |
| Summary | **❌** | No standalone Moderator role or structured Summary pattern |
| SessionNotes | **❌** | Absent |
| Chart | **❌** | RAN5 has no chart extractor and retains chart units as Figure. See Step 4 §4.3 |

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

These properties are **inherited by the Conclusion subclass**.

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| resolutionId | String | Unique Resolution identifier (e.g., CON-98-8.1-001) |
| content | String | Resolution body text |
| sequence | Integer | Order within an agenda item |
| sessionContext | String | Session details (e.g., "Thursday session", "Online") |
| note | String | Additional explanation (Note: ...) |

> contentWithEquations is not defined. The inputs contained no equations, so use only content (see Step 1 §1.6).

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| references | Tdoc | Tdoc referenced by the Resolution |
| aboutTdoc | Tdoc | The Tdoc entry containing the Conclusion, which is the contribution that the Conclusion concerns. Specific to RAN5 |
| madeAt | Meeting | Meeting where the Resolution was made. Match the Phase 1 Meeting's `canonicalMeetingNumber` |
| resolutionBelongsTo | AgendaItem | Agenda item containing the Resolution |
| hasTable | Table | Table referenced by the Resolution |
| hasFigure | Figure | Figure within the Resolution body range |

> hasChart is not defined because there is no Chart class.

> The current [loader](../../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py) normalizes `madeAt` and uses `MATCH` against `Meeting.canonicalMeetingNumber` to handle different representations produced by the stages, such as Phase 1 `RAN5_86-e` and Phase 2 `RAN5_86`. Phase 1 supplies the meeting node, and this stage links to that existing meeting.

### 3.2 Conclusion

Inherits Resolution properties and adds the following.

**Additional datatype property**

| Property | Type | Description |
| --- | --- | --- |
| hasConsensus | Boolean | Whether consensus was reached |
| hasFFS | Boolean | Whether "For Further Study" appears |
| hasTBD | Boolean | Whether "To Be Determined" appears |

> RAN5 has Conclusion but no Agreement, so it defines **hasConsensus, hasFFS, and hasTBD all on Conclusion**.

---

## 4. Tdoc Property Extension (discussionText)

> RAN5 Final Reports contain Discussion text that provides context per TDoc ([P2-V05]).
> Extend the **Phase 1 Tdoc datatype properties** rather than creating a standalone class.

**Additional datatype property**

| Property | Domain | Type | Description |
| --- | --- | --- | --- |
| discussionText | Tdoc | String | TDoc discussion context longer than 50 characters ([P2-V05]) |

> This extends the datatype properties of the Phase 1 Tdoc class.
> Ignore empty values and text of 50 characters or less.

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

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the Table |

### 5.2 Figure

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| figureId | String | Unique Figure identifier (pattern `FIG-{meeting}-{seq}`) |
| caption | String | Figure caption text |
| filePath | String | Path to the primary extracted media or XML file |
| moreFilePaths | String list (optional) | File paths for additional parts of the same figure |
| figureNumber | String | Original Figure number (e.g., "Figure 1") |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Meeting containing the Figure |

---

## 6. Full List of New Phase 2 Object Properties

| # | Property | Domain | Range | Description |
| --- | --- | --- | --- | --- |
| 1 | references | Resolution | Tdoc | Tdoc referenced by the Resolution |
| 2 | madeAt | Resolution | Meeting | Meeting where the Resolution was made |
| 3 | resolutionBelongsTo | Resolution | AgendaItem | Agenda item containing the Resolution |
| 4 | hasResolutions | AgendaItem | Resolution | Resolutions on the agenda item (inverse relationship) |
| 5 | hasTable | Resolution | Table | Table referenced by the Resolution |
| 6 | containedIn | Table, Figure | Meeting | Meeting containing the Table or Figure |
| 7 | aboutTdoc | Conclusion | Tdoc | The Tdoc entry containing the Conclusion, specific to RAN5 |
| 8 | hasFigure | Resolution | Figure | Figure within the Resolution body range |

**New object properties: 8**

> No moderatedBy (no standalone Moderator role or structured Summary), chairedBy, hasChart, or promotedTo because the relevant classes or data are absent.

---

## 7. Full List of New Phase 2 Datatype Properties

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | resolutionId | Resolution | String | Unique Resolution identifier |
| 2 | content | Resolution | String | Resolution body text |
| 3 | sequence | Resolution | Integer | Order within an agenda item |
| 4 | sessionContext | Resolution | String | Session details |
| 5 | note | Resolution | String | Additional explanation |
| 6 | hasConsensus | Conclusion | Boolean | Whether consensus was reached |
| 7 | hasFFS | Conclusion | Boolean | Whether FFS appears |
| 8 | hasTBD | Conclusion | Boolean | Whether TBD appears |
| 9 | discussionText | Tdoc | String | TDoc discussion context |
| 10 | tableId | Table | String | Unique Table identifier |
| 11 | caption | Table, Figure | String | Caption text |
| 12 | filePath | Table, Figure | String | Original file path |
| 13 | tableNumber | Table | String | Original Table number |
| 14 | figureId | Figure | String | Unique Figure identifier |
| 15 | figureNumber | Figure | String | Original Figure number |

**New datatype properties: 15**

> Conclusion includes hasFFS and hasTBD. Tdoc gains discussionText.
> contentWithEquations, roundNumber, summaryType, and chart or equation properties are not defined because the relevant classes or data are absent.

---

## 8. Check Whether the CQs Can Be Answered

| CQ | Required properties | Defined? |
| --- | --- | --- |
| CQ1-1 | madeAt, Conclusion | ✅ |
| CQ1-2 | resolutionBelongsTo | ✅ |
| CQ1-3 | references → Tdoc → targetRelease (Phase-1) | ✅ |
| CQ1-4 | references → Tdoc → modifies (Phase-1) | ✅ |
| CQ1-5 | references → Tdoc → relatedTo (Phase-1) | ✅ |
| CQ1-6 | resolutionBelongsTo | ✅ |
| CQ2-1~2-2 | references | ✅ |
| CQ2-3 | content | ✅ |
| CQ2-4 | references → Tdoc → modifies (Phase-1) | ✅ |
| CQ3-1~3-4 | references → Tdoc → submittedBy (Phase-1) | ✅ |
| CQ6-1–6-2 | madeAt (time series) and CQ1/CQ3 properties | ✅ |

The design specifies the properties and relationship paths required by 16 CQs. To interpret contributions or whether they were incorporated in a specification, check the source evidence tying the conclusion to the TDoc.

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
| content | String | 1 | ✅ | Resolution body text |
| sequence | Integer | 1 | ✅ | Order within the agenda item. *Note: Can be extracted from resolutionId (e.g., 001 from CON-98-8.1-001)* |
| sessionContext | String | 0..1 | ❌ | Session details (e.g., "Thursday session", "Online") |
| note | String | 0..1 | ❌ | Additional explanation |

### 3.2 Conclusion

Inherits Resolution properties and adds the following.

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| hasConsensus | Boolean | 0..1 | ❌ | Whether consensus was reached |
| hasFFS | Boolean | 0..1 | ❌ | default: false |
| hasTBD | Boolean | 0..1 | ❌ | default: false |

> RAN5 has Conclusion but no Agreement, so it combines **hasConsensus, hasFFS, and hasTBD on Conclusion**.

### 3.3 Tdoc Property Extension

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| discussionText | Tdoc | String | 0..1 | ❌ | TDoc discussion context longer than 50 characters |

> Add this datatype property to the Phase 1 Tdoc class.

### 3.4 Table

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| tableId | String | 1 | ✅ | Primary key, pattern: `TBL-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Table caption, if present |
| filePath | String | 1 | ✅ | Path to the original HTML file |
| tableNumber | String | 0..1 | ❌ | Original table number |

### 3.5 Figure

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| figureId | String | 1 | ✅ | Primary key, pattern `FIG-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Figure caption, from the caption path only |
| filePath | String | 0..1 | ❌ | Original figure file path, absent in runs that do not write files |
| figureNumber | String | 0..1 | ❌ | Original Figure number, from the caption path only |

---

## 4. Object Property Facet

### 4.1 Resolution Relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| references | Resolution | Tdoc | 0..* | ❌ | - |
| aboutTdoc | Conclusion | Tdoc | 0..1 | ✅ | - |
| madeAt | Resolution | Meeting | 1 | ✅ | - |
| resolutionBelongsTo | Resolution | AgendaItem | 1 | ✅ | hasResolutions |
| hasTable | Resolution | Table | 0..* | ❌ | - |
| hasFigure | Resolution | Figure | 0..* | ❌ | - |

> hasChart is not defined.
> madeAt cardinality is 1. Each Conclusion links to a single source meeting.

### 4.2 Inverse AgendaItem Relationship (Phase 1 Extension)

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| hasResolutions | AgendaItem | Resolution | 0..* | ❌ | resolutionBelongsTo |

### 4.3 Summary Relationships (Not Applicable)

> No standalone Moderator role or structured Summary pattern was found, so neither Summary nor moderatedBy is defined.

### 4.4 Embedded Content Relationships

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| containedIn | Table, Figure | Meeting | 1 | ✅ | - |

---

## 5. Required Properties

### 5.1 Required Datatype Properties

| Class | Required Properties |
| --- | --- |
| Resolution | resolutionId, content, sequence |
| Conclusion | (inherited) |
| Table | tableId, filePath |
| Figure | figureId |

### 5.2 Required Object Properties

| Class | Required Properties |
| --- | --- |
| Resolution | madeAt, resolutionBelongsTo |
| Table | containedIn |
| Figure | containedIn |

---

## 6. Functional Properties

Object properties that allow a single value:

| Property | Domain | Range | Description |
| --- | --- | --- | --- |
| madeAt | Resolution | Meeting | A Resolution is made at only one meeting |
| resolutionBelongsTo | Resolution | AgendaItem | A Resolution belongs to only one agenda item |
| containedIn | Table, Figure | Meeting | Each Table or Figure belongs to only one meeting |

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
- **Example instances:** Synthetic examples of the format.

---

## 2. Instance Status

| Phase | Data sources | Historical status |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | ✅ Implemented |
| **Phase-2** | **Final Report (Word)** | ✅ Implemented |

---

## 3. ID Generation

### 3.1 ID Requirements

| Requirement | Description |
| --- | --- |
| Uniqueness | Unique within a class |
| Reproducibility | The same inputs, parser, and extraction rules produce the same ID. When rules change, compare previous IDs and determine the cleanup scope |
| Meaning | Reflects a domain concept |
| Traceability | Can be mapped to the data source |

### 3.2 Resolution Hierarchy IDs

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Conclusion | resolutionId | `CON-{meeting}-{agenda}-{seq}` | CON-98-8.1-001 |

> No Agreement (AGR-) or WorkingAssumption (WA-) ID patterns are defined because the classes are absent. Only Conclusion exists.
> `{meeting}` is the meeting number that matches Phase 1 `canonicalMeetingNumber`.

**ID components:**

- `{meeting}`: Meeting number.
- `{agenda}`: Agenda item number (e.g., 8.1, 9.2.1).
- `{seq}`: Sequence number within the agenda item (001, 002, ...).

> RAN5 has no bis meetings. It uses sequential numbers only.
> Matches Phase 1 canonicalMeetingNumber.

### 3.3 Embedded Content ID

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| Table | tableId | `TBL-{meeting}-{seq}` | TBL-98-001 |
| Figure | figureId | `FIG-{meeting}-{seq}` | Meeting and sequence numbers. See [P2-V07] for the count |

**ID components:**

- `{meeting}`: Meeting number.
- `{seq}`: Sequence number within the meeting (001, 002, ...).

> No Chart ID (CHT-) is defined because the class is absent.

---

## 4. Data Source Mapping

### 4.1 Resolution Mapping

**Source**: Final Report body

| Relationship | Source | Transformation |
| --- | --- | --- |
| references → Tdoc | References in content | Extract six-digit matches to `R5-\\d{6}` |
| aboutTdoc → Tdoc | Tdoc opening paragraph above the Conclusion start | Use the closest earlier line starting with `R5-\\d{6}`. Do not create the relationship if a heading-like paragraph or the preceding Tdoc's `Decision` cell is encountered first. Skip if the target is absent from Phase 1. See [P2-V06] |
| madeAt → Meeting | Document metadata | Extract the meeting number from the filename and match it to Phase 1 Meeting `canonicalMeetingNumber` |
| resolutionBelongsTo → AgendaItem | Section header | Extract the agenda number. **Match an AgendaItem from the same meeting**, identified by madeAt |
| hasTable → Table | Resolution body block range | Link same-meeting TBL instances whose `paragraph_index` falls within the Conclusion's `body_blocks` range from the start line block to just before the final body paragraph block, `[start, end)` |
| hasFigure → Figure | Resolution body block range | Apply the same rule as hasTable. Link same-meeting FIG instances whose `paragraph_index` falls within `body_blocks` |

*Keep `aboutTdoc` separate from `references`. The Tdoc header line and `Conclusion:` and `Decision:` boundaries identify which document a Conclusion concerns. Record TDoc numbers mentioned in the body as citations. In a synthetic example, if a Conclusion within document A's entry mentions document B, `aboutTdoc` points to A and `references` to B.*

*As in RAN1, hasTable does not use `Table N` mentions in the Conclusion text. Those numbers often refer to tables in a TS or another TDoc. Use the hasTable and hasFigure mapping ranges above.*

> RAN5 TDoc reference pattern: `R5-\\d{6}` (six digits)

**Matching references → Tdoc across Tdoc, CR, and LS:**

> Phase 1 loads `R5-\d{6}` TDoc numbers under **three classes: Tdoc, CR, and LS**. A Resolution's references may point to any of the three. The table distinguishes the target class and existence condition.

| Case | Matching target | Condition | Handling |
| --- | --- | --- | --- |
| 1 | Tdoc | `tdocNumber` matches a Phase 1 Tdoc instance | Create a references relationship |
| 2 | CR (subclass of Tdoc) | `tdocNumber` matches a Phase 1 CR instance | Create a references relationship |
| 3 | LS (subclass of Tdoc) | `tdocNumber` matches a Phase 1 LS instance | Create a references relationship |
| 4 | None of the three classes | Absent from Phase 1 | Leave the relationship absent and report an unmatched case in relationship counts |

*Implementation: The [Phase 1 loader](../../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-1/neo4j/01_load_kg.py) creates all relevant nodes with label `Tdoc` and adds the CR or LS label where applicable. The [Phase 2 loader](../../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py) looks them up in one `MATCH (t:Tdoc {tdocNumber: $tdocNum})` query rather than trying classes in a priority order. The range of references is Tdoc and includes CR and LS nodes with that label.*

*A `R5-\d{6}` match in the Resolution body may be absent from all Phase 1 Tdoc, CR, and LS instances. In that case, omit the relationship without dynamically creating a node.*

**Meeting link rules:**

| Final Report filename | Extracted meeting number | Phase 1 match |
| --- | --- | --- |
| Final_Report_RAN5-76.docx | RAN5#76 | canonicalMeetingNumber = "RAN5#76" |
| Final_Report_RAN5-98.docx | RAN5#98 | canonicalMeetingNumber = "RAN5#98" |
| Final_Report_RAN5-110.docx | RAN5#110 | canonicalMeetingNumber = "RAN5#110" |

**Extracting the meeting number:**

> Extract it from the filename. RAN5 uses sequential numbers and has no bis meetings.

### 4.2 Additional Conclusion Mapping

| Property | Source | Conversion rule |
| --- | --- | --- |
| hasConsensus | content | true if no pattern indicating lack of consensus appears |
| hasFFS | content | Boolean indicating whether `FFS` appears |
| hasTBD | content | Boolean indicating whether `TBD` appears |

> RAN5 has Conclusion but no Agreement, so **all three properties are mapped from Conclusion**. `hasConsensus` is a rule-based property determined by the patterns below. Read the Conclusion text to interpret what was agreed.

**Patterns indicating lack of consensus** (set `hasConsensus = false` if content matches any):

| # | Pattern | Example matches |
| --- | --- | --- |
| 1 | `no [0–1 intervening words] consensus` | "no consensus", "no RAN5 consensus" |
| 2 | `not [0–1 intervening words] consensus` | "not consensus", "currently not consensus" |
| 3 | `did not reach consensus` |  |
| 4 | `could not reach consensus` |  |
| 5 | `has not reached consensus` |  |
| 6 | `lack of consensus` |  |

*"Not supported" indicates an outcome of non-support, rather than a lack of consensus, so it does not set hasConsensus to false.*

### 4.3 Discussion Mapping (discussionText)

**Source**: TDoc discussion blocks in the Final Report body

| Property | Domain | Source | Conversion rule |
| --- | --- | --- | --- |
| discussionText | Tdoc | TDoc discussion text block | Store only text longer than 50 characters. Skip empty values and strings of 50 characters or less |

**Mapping rules:**

- Add `discussionText` only if the TDoc number (`R5-\\d{6}`) exists in the Phase 1 instances.
- If the TDoc is absent from Phase 1, log it without adding a property.
- If the same TDoc was discussed at multiple meetings, preserve the single longest text.

> This mapping is specific to RAN5 Final Reports. It is stored as a datatype property of Phase 1 Tdoc.

### 4.4 Summary Mapping (Not Applicable)

> No standalone Moderator role or structured Summary pattern was found, so no Summary class is defined.

### 4.5 Table Mapping

**Source**: Final Report body `<w:tbl>`

**Identification criteria:**

1. Caption-based: Find a `Table {number}` caption paragraph (`caption.TABLE`) within the three paragraphs immediately preceding the table. Use the same number grammar as TDoc captions, including annex letters, number suffixes, placeholders, and Roman numerals (`7.8-1`, `6.1.1-x`, `A.3-1`, `7.3.1.1.2-5E`, `X.12`). For example, the synthetic caption `Table 6.1.1-x: Example test conditions` yields the entire `6.1.1-x` as its number.
2. Structure-based: Keep an uncaptioned `<w:tbl>` only if every condition in the current `table_extractor._is_technical_table` passes.
   - It has at least four rows, at least two columns, and a row × column count greater than four.
   - The text across the cells contains at least one character matching `[\d.+\-*/=<>%]`.
   - TDoc numbers occur less than half as often as there are rows.
   - Fewer than three complete cells match the schedule or agenda patterns (`Monday` through `Friday`, `AI` plus a number, `SWG`, `Chairman`, `Rapporteur`, or `Secretary`).
   - Exclude the report header table whose first cell in each row is `Agenda Item`, `Source`, `Title`, or `Document for`.

Cover, annex, and caption limits follow the shared boundaries in the run guide. The earlier 532 raw `<w:tbl>` elements and 49 intermediate selections are separate from the final count of zero in Appendix A.


**Deterministic tableId `{seq}` rule (audit H-5):**

| Rule | Description |
| --- | --- |
| Order | `{seq}` follows the order of `<w:tbl>` elements in the meeting's Final Report (1, 2, 3, ... from the start), using the order in python-docx `document.tables` |
| Eligibility | Assign `{seq}` only if the Table satisfies identification criterion (1) or (2). A rejected `<w:tbl>` does not advance `{seq}` |
| Reproduction | Parsing the same Final Report DOCX again produces the same `{seq}` when the parser, settings, and full cell text are unchanged |
| Phase 10 rerun | If new criteria change `{seq}` during reparsing, previous TBL nodes may become orphaned. A criteria change requires a minor version increment and cleanup_stale. The Phase 10 stale-cleanup scope includes Table (§3.5) |

| Property | Source | Conversion rule |
| --- | --- | --- |
| tableId | Generated | `TBL-{meeting}-{seq:03d}` (zero-padded to three digits, using the deterministic rule above) |
| caption | Body text pattern | `Table {number}: {title}`, or `Table {number}` if the title is absent |
| filePath | Saved conversion | HTML file path |
| tableNumber | Caption pattern | `Table {number}` (e.g., `Table 6.1.1-x` and `Table A.3-1`) |

| Relationship | Source | Transformation |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |

### 4.6 Heading Style Mapping

> A separate review of 35 reports observed only **standard Heading and TOC styles**, with zero custom styles. The parse measurements cover 37 reports.

| Heading style | Mapping | Notes |
| --- | --- | --- |
| Heading 1 | **Treat as body text, not an agenda item** | E.g., document title |
| Heading 2 | Agenda Level 1 | Standard |
| Heading 3 | Agenda Level 2 | Standard |
| Heading 4 | Agenda Level 3 | Standard |
| Heading 5 | Agenda Level 4 | Standard |
| Heading 6 | Agenda Level 5 | Standard |
| Heading 7 | Agenda Level 6 | Standard |
| Heading 8 | Agenda Level 7 | Standard |
| TOC1–TOC8 | **Map to the same level as Heading N** | One-to-one with Heading |

> The table records the standard Heading and TOC mapping for the 35-report style review. Verify styles when running new inputs.

### 4.7 Figure Mapping

**Source**: Final Report body blocks and their figure parts, excluding headers and footers.

**Identification criteria**, shared with RAN1, RAN2, and RAN4. See the note in Step 4 §4.3.

1. Caption-based: Select a figure from the element immediately preceding a `Figure {number}` defining paragraph (`caption.FIGURE`, not a citation). Check captions in both top-level body paragraphs and table cell paragraphs.
2. Uncaptioned figure units: Include everything the shared `docx_figures.report_units` identifies as a figure, including DrawingML and VML images, non-equation OLE objects, grouped shapes, drawing canvases, SmartArt, and charts. This includes units within cells and text boxes, with no minimum size. Omit any unit containing a figure already handled by the caption path.

*Exclude the cover region (before `docx_figures.cover_end`, including the 3GPP logo) and all blocks from the start of the annex (`annex.block_annex_start`). This uses the same annex boundary as table and decision extraction. Equation images, equation OLE objects, individual shapes, and text boxes are not themselves classified as figures.*

| Property | Source | Conversion rule |
| --- | --- | --- |
| figureId | Generated | `FIG-{meeting}-{seq}` (sequence within a meeting, with uncaptioned units following caption-based figures) |
| caption | Body pattern | `Figure {number}: {title}` or `Figure {number}` if the title is absent. Leave empty for uncaptioned units |
| filePath | Figure part | `ontology/output/tsg/RAN/formal/figures/RAN5/RAN5_{num}/FIG-{num}-{seq}{ext}`. Save each part of a figure unit as a separate Figure. Save the unit XML as `.xml` if it consists only of shapes with no file parts |
| figureNumber | Caption pattern | `Figure {number}` (caption path only) |

| Relationship | Source | Transformation |
| --- | --- | --- |
| containedIn → Meeting | Document metadata | Extract the meeting number from the filename |
| hasFigure (Resolution → Figure) | Resolution body block range | Same as the hasFigure entry in §4.1 |

### 4.8 Null Handling

| Property or relationship | Condition | Handling | Log level |
| --- | --- | --- | --- |
| content | Parsing fails | Do not create a Resolution instance | ERROR |
| references | TDoc number absent from Phase 1 instances | Skip only this reference (see §4.1) | WARNING |
| references | TDoc number parsing fails | Skip only this reference | WARNING |
| discussionText | 50 characters or less | Do not save (expected) | - |
| caption (Table) | No caption | Keep null (expected) | - |
| caption (Figure) | Uncaptioned figure unit | Keep null (expected) | - |

**Rules:**

- `content` is required on a Resolution (cardinality 1). If it cannot be populated, do not create the instance.
- `caption` is optional (cardinality 0..1), so null is expected if no caption is available.
- `discussionText` is optional (cardinality 0..1), so ignoring text of 50 characters or less is expected.

---

## 5. Example Instances

The JSON below uses synthetic examples to show the fields. IDs and relationship notation illustrate the concept. Use parser-generated JSON-LD and its `@context` for actual runs.

### 5.1 Conclusion Example

```json
{
  "@type": "Conclusion",
  "resolutionId": "CON-98-8.1-001",
  "content": "<Conclusion text placeholder>",
  "sequence": 1,
  "hasConsensus": true,
  "hasFFS": false,
  "hasTBD": false,
  "references": [
    { "@id": "tdoc:R5-241234" }
  ],
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN5#98" }
}
```

### 5.2 Table Example

```json
{
  "@type": "Table",
  "tableId": "TBL-98-001",
  "caption": "<Table caption placeholder>",
  "filePath": "...",
  "tableNumber": "Table 7.8-1",
  "containedIn": { "@id": "meeting:RAN5#98" }
}
```

**Example Table without a caption**

```json
{
  "@type": "Table",
  "tableId": "TBL-98-015",
  "filePath": "...",
  "containedIn": { "@id": "meeting:RAN5#98" }
}
```

### 5.3 Tdoc discussionText Example

```json
{
  "@type": "Tdoc",
  "@id": "tdoc:R5-241234",
  "discussionText": "<Placeholder for synthetic discussion text longer than 50 characters. In a real run, record the text extracted from your selected input.>"
}
```

> This adds `discussionText` to a Tdoc instance created in Phase 1.

---

## 6. Summary

### 6.1 Phase 2 Instance Creation Specification

| Class | ID pattern | Data source | Expected count |
| --- | --- | --- | --- |
| Conclusion | CON-{m}-{a}-{s} | Final Report body | [P2-V01] |
| Table | TBL-{m}-{s} | Body `<w:tbl>`, using caption or structure | [P2-V02] |
| Figure | FIG-{m}-{s} | Body figure units (caption path and uncaptioned figure units) | [P2-V07] |


> No Agreement (AGR-) or WorkingAssumption (WA-) instances because these classes are not defined.

### 6.1.1 Total Resolutions and REFERENCES Relationships

| Item | Value | Notes |
| --- | --- | --- |
| Total Resolutions (Conclusion only) | [P2-V04] | No Agreement or WorkingAssumption, so [P2-V01] = [P2-V04] |
| REFERENCES relationship count (Resolution → Tdoc) | [P2-V03] | Created only for a successful Phase 1 tdocNumber match |

> Because Conclusion is the sole Resolution type in RAN5 Phase 2, the Resolution total equals the Conclusion count ([P2-V01] = [P2-V04]).

### 6.2 Mapping Rules

| Class | Identification pattern | Fields extracted |
| --- | --- | --- |
| Conclusion | Text block starting with `Conclusion:` | content, hasConsensus, hasFFS, hasTBD |
| Table | Caption pattern or structure | caption (optional), filePath, tableNumber |
| Figure | Caption path or figure unit | caption (optional), filePath, figureNumber (optional) |

### 6.3 Additional Mapping (discussionText)

| Target | Mapping | Extracted value |
| --- | --- | --- |
| Tdoc.discussionText | Text from a TDoc discussion block | Text longer than 50 characters |

### 6.4 RAN5 Instance Creation Decisions

| Item | **RAN5** |
| --- | --- |
| TDoc reference pattern | **`R5-\\d{6}` (six digits)** |
| Meeting number source | **Filename** |
| bis meetings | **None** |
| Empty files | **None** |
| Additional heading styles | **TOC1–8 (zero custom styles in a separate 35-report style review)** |
| Summary | **❌** No standalone Moderator role or structured Summary pattern |
| SessionNotes | **❌** Absent |
| Figure | **✅** Same figure rules as RAN1, RAN2, and RAN4 |
| Chart/Equation | **❌** Chart units remain Figure. No equations |
| discussionText | **✅** Extends a TDoc property |
| Agreement | **❌** Virtually absent, so excluded |
| WorkingAssumption | **❌** Absent |

---

## 7. Design Complete

The Phase 2 ontology design is complete.

### 7.1 Embedded Content Handling

| Content | Graph DB | Separate storage | Conversion |
| --- | --- | --- | --- |
| **Table** | Metadata (ID, caption, filePath) | Original table as HTML | Parse XML and convert to HTML |
| **Figure** | Metadata (ID, caption, filePath, figureNumber) | Original figure files (`ontology/output/tsg/RAN/formal/figures/RAN5/RAN5_{meeting}/`) | Save figure parts as-is and shape-only units as `.xml` |

> Chart and Equation are not independently defined. RAN5 does not have a chart extractor and preserves chart units as Figure. The inputs contain no OMML or OLE equations.

---

## Appendix A: Baseline measurements

> This table tracks the specification's baseline measurements and observation scope.
>

> When adding meetings, parse the inputs, generate JSON-LD, load it, and validate CQs. Update the table with the input scope and observation date.
>

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P2-V01 | Conclusion count | **87** | Parse results for 37 reports (on-disk JSON-LD) |
| P2-V02 | Table count | **0** | Parse results for 37 reports, using caption- and structure-based identification. Annex tables for attendance, work-item lists, and schedules and Tdoc metadata tables are excluded as nontechnical |
| P2-V03 | REFERENCES relationship count | **4** | Resolution → Tdoc for successful Phase 1 matches. Counts only TDoc numbers mentioned in the Conclusion body |
| P2-V04 | Resolution total | **87** | Conclusion count equals P2-V01 |
| P2-V05 | discussionText count | **11,720** | Text longer than 50 characters, measured in Neo4j. Six of 11,726 JSON-LD entries were not loaded because the TDoc was missing from the Phase 1 KG |
| P2-V06 | ABOUT_TDOC relationship count | **87** | Conclusion → Tdoc for successful Phase 1 matches. Links to the number in the closest TDoc starting paragraph above the Conclusion start line. One link per Conclusion for 87 Conclusions and 86 TDocs (R5-200241 has two Conclusions) |
| P2-V07 | Figure count | **0** | Parse results for 37 reports. On-disk JSON-LD matched the Neo4j observations. Of 96 figure units, 74 were in the cover (before `cover_end`) and 22 were at or after the first annex block, leaving zero in the body. No figure came from the caption path (the five `Figure` caption paragraphs did not have a figure immediately before them), and no charts were found. Zero Resolutions have `hasFigure` |

> **Preliminary scan versus measured results:**
> - Conclusion: roughly 75 in the scan and 87 measured.
> - Table: roughly 532 raw w:tbl in the scan and zero measured after applying caption and structure rules and excluding annex and TDoc metadata tables.
> - discussionText: roughly 23,311 in the scan and 11,720 measured. The `Decision:` cell ends discussion collection.

> Agreement and WorkingAssumption counts are absent because those classes are undefined.
> The measured discussionText count in P2-V05 reflects the extension to the Phase 1 Tdoc property.

### A.2 Implementation CQ validation

> The CQs in Step 1 are the **rationale for the ontology design**.
The **validation CQs** below include that design coverage and extend or reorganize it for implementation checks.
>

| Item | Design CQs (design specification) | Validation CQs (implementation) |
| --- | --- | --- |
| Dataset | 16 (CQ1×6, CQ2×4, CQ3×4, CQ6×2) | Phase 2 CQ dataset |
| Validation result | - | **16/16 PASS** |
| Result file | - | Phase 2 CQ Cypher results |

---
