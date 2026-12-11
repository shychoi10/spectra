# Phase 4: Extending the Ontology 101 Model for Hardware and Software Engineers, Part 2 (CR)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-4/design-spec/tdoc_ontology_specs(CR).md)

> This document preserves the original design and the historical measurements in Appendix A. For current inputs and extraction, see [Step 1](../step1_cr_parsing.md). For loading, see [Step 2](../step2_neo4j_loading.md). The current parser reads labels from the CR form table and links sections using the parsed `clauses_affected`, `spec_number` and `release`. The loader backfills CRs missing from Phase 1 with `MERGE`.

Measurement unit: P4-V08 reports 18,334 distinct linked Section instances. For CR coverage, divide the separate count of 10,789 matched CRs by the number of CRs with a non-null clausesAffected.

## Step 1: Define domain and scope

> Ontology 101 principle
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope."*
>

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**Body content of 3GPP RAN4 Change Requests (CRs) and their effects across specifications**

### 1.2 For what are we going to use the ontology?

- Trace the rationale for a CR: why was the change needed?
- Analyze cross-specification impact: which other specifications are affected?
- Analyze CRs grouped by the packs submitted to TSG.
- Link Phases 1–3 to trace the entire path from a Resolution through a CR to the affected TS Section.

### 1.3 Who will use and maintain the ontology?

| User | Main needs |
| --- | --- |
| Standards engineer | Consult the basis of similar changes and anticipate their effects |
| Hardware or software engineer | Understand why a particular section changed and what led to it |
| Strategy and planning | Analyze technology trends from the reasons for frequent changes |
| IP and patents | Trace technical contributions using the reasons and summaries in CRs |

### 1.4 Data sources

| Item | Details |
| --- | --- |
| CR documents | Word files (.docx/.doc). See [P4-V01] for total counts and release distribution |
| Cover Sheets | Word files. See [P4-V02] for counts |
| Pack directory | RP folder under TSG |

### 1.5 Prerequisites

> This ontology extends Phases 1–3.
>
> - Preserve all Phase 1–3 classes, relationships and instances.
> - Add CR body information and link it to existing data.
> - Ensure all existing CQs remain answerable.

### 1.6 Characteristics of RAN4 CR Data

| Item | RAN4 | Basis |
| --- | --- | --- |
| CR documents parsed | See [P4-V01] | Preliminary scan |
| Total CRs in Neo4j | Reuses CR instances from Phase 1 (see RAN4 Phase 1) | Neo4j port 7690 |
| **clausesAffected coverage** | 13,743/13,952 (98.5%) in the saved parse data. 10,789 CRs link to at least one section | Parse and load records. [P4-V08] counts distinct sections |
| Specification with the most CRs | Concentrated in 38.133 (RRM) | See implementation result logs |
| Share of .doc files | Some files use this format | Uses converted files in `derived` |
| Cover Sheets | See [P4-V02] | Preliminary scan |
| Resolution count | See RAN4 Phase 2 | Neo4j query |
| TDoc prefix | **R4-NNNNNNN (seven digits)** | |
| CR Pack ID | **RP-\d{6}** | |
| Domain | **RF and EMC test specifications** | 38.133 (RRM), 38.101 series |

> **Processing**: The RAN4 CR parser uses a process pool for each batch. A positive integer in `SPECTRA_PARSE_WORKERS` lowers the caller's worker limit. See [P4-V08] for clausesAffected coverage and MODIFIES_SECTION measurements for the original inputs.

---

### 2. Scope

### 2.1 Included

| Category | Included | Compared to Phase 1 |
| --- | --- | --- |
| Change rationale | Reason for change | **New** |
| Change summary | Summary of change | **New** |
| Impact if the change is rejected | Consequences if not approved | **New** |
| Cross-specification relationships | Other Specs Affected (Core/Test/O&M) | **New** |
| CR pack structure | Groups CRs using Cover Sheets | **Detailed representation** |
| Clauses Affected | CR → Section links | **Extended** |

### 2.2 Excluded

| Excluded | Handled by |
| --- | --- |
| Tracked changes | Vector database |
| Technical table cell data | Vector database |
| Numerical RF measurement parameters | Vector database |

### 2.3 Graph database and vector database responsibilities

| Graph DB (Phase-4) | Vector DB |
| --- | --- |
| CR metadata (reasonForChange, summaryOfChange, consequencesIfNotApproved) | Tracked changes |
| CRPack structure (ID, TSG meeting and CR list) | Technical table cell data |
| Effects across specifications | Numerical RF measurement parameters |
| CR → Section links | |

**Join key**: tdocNumber (e.g., `R4-2502652`)

**Why these values belong in the graph database:**

- reasonForChange, summaryOfChange, and consequencesIfNotApproved are short metadata fields of one to five sentences.
- CQ answers use these properties directly through Text-to-Cypher queries.
- They serve the same role as sectionTitle in Phase 3.

---

### 3. Competency Questions

### CQ1: Analyze CR rationale

| # | Competency Question |
| --- | --- |
| 1-1 | What is the reasonForChange for a given CR? |
| 1-2 | What is the summaryOfChange for a given CR? |
| 1-3 | What are the consequencesIfNotApproved for a given CR? |

### CQ2: Analyze cross-specification effects

| # | Competency Question |
| --- | --- |
| 2-1 | Which other specifications (Core/Test/O&M) does a given CR affect? |
| 2-2 | Among CRs modifying a given specification, which affect another specification too? |
| 2-3 | Which CRs identify a given specification as affected? |
| 2-4 | Which N CRs affect the most other specifications? |

### CQ3: Analyze CR packs

| # | Competency Question |
| --- | --- |
| 3-1 | Which CRs are in a given CR pack and what changes do they summarize? |
| 3-2 | Which packs contain CRs for a given WorkItem? |
| 3-3 | Which CR packs were submitted to a given TSG meeting? |

### CQ4: Trace links across Phases 1–3

| # | Competency Question |
| --- | --- |
| 4-1 | Why did the CRs that affect a given Section make those changes? |
| 4-2 | What are the reasons and summaries for CRs approved in a given Resolution? |
| 4-3 | Which Sections do CRs for a given WorkItem modify? |
| 4-4 | Which other specifications are affected by a company's CRs? |
| 4-5 | What changes are summarized in the CRs approved at a given meeting? |

---

### 4. CQ result rules

### 4.1 Default Sort Order

| CQ group | Primary sort | Secondary sort |
| --- | --- | --- |
| CQ1 | tdocNumber DESC | - |
| CQ2 | Count DESC | Spec ASC |
| CQ3 | tsgMeeting DESC | crPackId ASC |
| CQ4 | meetingNumberInt DESC | tdocNumber ASC |

### 4.2 Default Result Limit

| CQ type | Default |
| --- | --- |
| Single CR lookup | 1 |
| List lookup | 10 |
| Top N lookup | 10 |

---

### 5. CQ summary

| CQ group | CQ count |
| --- | --- |
| CQ1 (Basis for a change) | 3 |
| CQ2 (Cross-Spec) | 4 |
| CQ3 (CR Pack) | 3 |
| CQ4 (Links across Phases 1–3) | 5 |

---

## Step 2: Consider reusing existing ontologies

> Ontology 101 principle
>
>
> *"It is almost always worth considering what someone else has done and checking if we can refine and extend existing sources."*
>

---

### 1. Review Candidates for Reuse

### 1.1 Premise

Phase 4 extends Phases 1–3 and uses all their existing classes, relationships, and instances as-is.

### 1.2 Ontology from Phases 1–3

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table, Figure, Chart |
| Phase-3 | Section, TSTable, TSFigure |

> RAN4 Phase 2 does not instantiate the Summary class using the Heading-and-Moderator pattern. The initial observation was three WorkingAssumption instances. Later measurements are listed separately in the [Phase 2 baseline](../../phase-2/design-spec/tdoc_ontology_specs(Final_report).md#appendix-a-baseline-measurements).

### 1.3 External Standard Ontologies

| Ontology | Need in Phase 4 | Decision |
| --- | --- | --- |
| Dublin Core | Retain existing use | ✅ |
| FOAF | Retain existing use | ✅ |
| Additional ontologies | Not needed | ❌ |

---

### 2. Class Use by CQ

| Phase 1 class | CQ | Role |
| --- | --- | --- |
| CR | All CQs | Core class to extend |
| Spec | CQ2, CQ4 | ✅ Required |
| Meeting | CQ4-5 | ✅ |
| Company | CQ4-4 | ✅ |
| WorkItem | CQ3-2, CQ4-3 | ✅ |

| Phase 2 class | CQ | Role |
| --- | --- | --- |
| Resolution | CQ4-2, CQ4-5 | ✅ |

| Phase 3 class | CQ | Role |
| --- | --- | --- |
| Section | CQ4-1, CQ4-3 | ✅ |

---

### 3. Relationship Use by CQ

### 3.1 Phase 1 Relationships

| Relationship | CQ | Needed |
| --- | --- | --- |
| submittedBy (Tdoc→Company) | CQ4-4 | ✅ |
| relatedTo (Tdoc→WorkItem) | CQ3-2, CQ4-3 | ✅ |
| modifies (CR→Spec) | CQ4-1, CQ4-3 | ✅ |

### 3.2 Phase 2 Relationships

| Relationship | CQ | Needed |
| --- | --- | --- |
| references (Resolution→Tdoc) | CQ4-2 | ✅ |
| madeAt (Resolution→Meeting) | CQ4-5 | ✅ |

### 3.3 Phase 3 Relationships

| Relationship | CQ | Needed |
| --- | --- | --- |
| belongsToSpec (Section→Spec) | CQ4-1, CQ4-3 | ✅ |

---

### 4. CR Class Extensions

### 4.1 Phase 1 CR Definition

**Existing datatype properties:**

| Property | Type | Description |
| --- | --- | --- |
| crNumber | String | CR number |
| crCategory | Enum | Category (F/B/A/C/D/…) |
| clausesAffected | String | Affected section (see [P4-V08] for coverage) |
| tsgCRPack | String | TSG CR pack number |
| crRevision | String | CR revision number |
| affectsUICC~affectsCN | Boolean | Affected areas |
| abstract | String | Abstract |

**Existing object properties:**

| Property | Range | Description |
| --- | --- | --- |
| modifies | Spec | TS modified by the CR |

### 4.2 Properties Added in Phase 4

**New datatype properties:**

| Property | Type | CQ |
| --- | --- | --- |
| reasonForChange | String | CQ1-1, CQ4-1, CQ4-2, CQ4-3 |
| summaryOfChange | String | CQ1-2, CQ3-1, CQ4-2, CQ4-5 |
| consequencesIfNotApproved | String | CQ1-3 |

**New object properties:**

| Property | Range | CQ | Description |
| --- | --- | --- | --- |
| belongsToCRPack | CRPack | All CQ3 questions | CR pack to which the CR belongs |
| affectsCoreSpec | Spec | CQ2, CQ4-4 | Affected core specification |
| affectsTestSpec | Spec | CQ2, CQ4-4 | Affected test specification |
| affectsOMSpec | Spec | CQ2, CQ4-4 | Affected O&M specification |
| modifiesSection | Section | CQ4-1, CQ4-3 | Section modified by the CR |

---

### 5. New Class in Phase 4

### 5.1 CRPack

| Item | Description |
| --- | --- |
| Definition | Group of CRs submitted to a TSG meeting |
| Superclass | None (standalone) |
| Data source | Cover Sheets and Phase 1 CR.tsgCRPack |

---

### 6. Summary

| Category | Items |
| --- | --- |
| **Reused from Phase 1** | CR, Spec, Meeting, Company, WorkItem |
| **Reused from Phase 2** | Resolution |
| **Reused from Phase 3** | Section |
| **New in Phase 4** | CRPack |
| **Extended in Phase 4** | CR (datatype and object properties, see Step 5 §6 and §7), Section (modifiedByCR object property) |

---

## Step 3: List important terms

> Ontology 101 principle
>
>
> *"It is useful to write down a list of all terms we would like either to make statements about or to explain to a user."*
>

---

### 1. Terms

### 1.1 CR Body Fields

| Term | Description | Data source | Related CQ |
| --- | --- | --- | --- |
| **reasonForChange** | Why the change is needed | CR document field "Reason for change" | CQ1-1, CQ4 |
| **summaryOfChange** | Summary of the change | CR document field "Summary of change" | CQ1-2, CQ3-1, CQ4 |
| **consequencesIfNotApproved** | Effects if the change is not approved | CR document field "Consequences if not approved" | CQ1-3 |

### 1.2 Effects Across Specifications

| Term | Description | Data source | Related CQ |
| --- | --- | --- | --- |
| **affectsCoreSpec** | Core specification affected by the CR | CR document field "Other specs affected: Core Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectsTestSpec** | Test specification affected by the CR | CR document field "Other specs affected: Test Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectsOMSpec** | O&M specification affected by the CR | CR document field "Other specs affected: O&M Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectedByCR** | CRs affecting a specification | Reverse lookup through the preceding relationships | CQ2-3 |

### 1.3 Links Between CRs and Sections

| Term | Description | Related CQ |
| --- | --- | --- |
| **modifiesSection** | Section modified by the CR | CQ4-3 |
| **modifiedByCR** | CR that modifies the section (inverse relationship) | CQ4-1 |

### 1.4 CR Packs

| Term | Description | Related CQ |
| --- | --- | --- |
| **CRPack** | Group of CRs submitted to a TSG | CQ3 |
| **crPackId** | Unique CR pack identifier (RP-NNNNNN) | CQ3 |
| **tsgMeeting** | TSG meeting to which the pack was submitted | CQ3-3 |
| **hasCR** | CR included in a pack | CQ3-1 |
| **belongsToCRPack** | Pack to which the CR belongs (inverse of hasCR) | CQ3-2 |

### 1.5 Existing Links Reused from Phases 1–3

| Term | Description | Source | Related CQ |
| --- | --- | --- | --- |
| modifies | CR → Spec | Phase-1 | CQ2-2, CQ4 |
| submittedBy | CR → Company | Phase-1 | CQ4-4 |
| relatedTo | CR → WorkItem | Phase-1 | CQ3-2, CQ4-3 |
| presentedAt | CR → Meeting | Phase-1 | CQ4-5 |
| references | Resolution → Tdoc | Phase-2 | CQ4-2, CQ4-5 |
| madeAt | Resolution → Meeting | Phase-2 | CQ4-5 |
| belongsToSpec | Section → Spec | Phase-3 | CQ4-1, CQ4-3 |

---

### 2. Terms Required by Each CQ

| CQ | Required terms |
| --- | --- |
| 1-1 | reasonForChange |
| 1-2 | summaryOfChange |
| 1-3 | consequencesIfNotApproved |
| 2-1~2-4 | affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| 3-1 | CRPack, hasCR, summaryOfChange |
| 3-2 | belongsToCRPack, relatedTo (Phase-1) |
| 3-3 | CRPack, tsgMeeting |
| 4-1 | modifiedByCR, reasonForChange |
| 4-2 | references (Phase-2), reasonForChange, summaryOfChange |
| 4-3 | relatedTo (Phase-1), modifiesSection |
| 4-4 | submittedBy (Phase-1), affectsCoreSpec/TestSpec/OMSpec |
| 4-5 | madeAt (Phase-2), references, summaryOfChange |

---

### 3. Summary

### 3.1 Term List

| Category | Terms |
| --- | --- |
| **Candidate class** | CRPack |
| **CR body properties** | reasonForChange, summaryOfChange, consequencesIfNotApproved |
| **Relationships across specifications** | affectsCoreSpec, affectsTestSpec, affectsOMSpec, affectedByCR |
| **CR–Section relationships** | modifiesSection, modifiedByCR |
| **CRPack properties** | crPackId, tsgMeeting |
| **CRPack relationships** | hasCR, belongsToCRPack |
| **Reused from Phases 1–3** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

### 3.2 New and Reused Terms

| Category | Terms |
| --- | --- |
| **New in Phase 4** | CRPack, reasonForChange, summaryOfChange, consequencesIfNotApproved, affectsCoreSpec, affectsTestSpec, affectsOMSpec, affectedByCR, modifiesSection, modifiedByCR, crPackId, tsgMeeting, hasCR, belongsToCRPack |
| **Reused from Phases 1–3** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

### 3.3 Validation

| Check | Result |
| --- | --- |
| Do all terms fall within the Step 1 scope? | ✅ |
| Is every term required to answer the CQs? | ✅ |
| Can these values be extracted from CR documents or Cover Sheets? | ✅ |
| Are these terms consistent with the decisions in Step 2? | ✅ |
| Does the list include inverse relationships? | ✅ |

---

## Step 4: Define classes and hierarchies

> Ontology 101 principle
>
>
> *"Define the classes and the class hierarchy."*
>

---

### 1. Criteria for Classes

| Question | Classification |
| --- | --- |
| Can it have multiple instances? | ✅ Class |
| Does it exist independently? | ✅ Class |
| Is it an attribute or value of another object? | ❌ Property |

---

### 2. Classifying Step 3 Terms

### 2.1 Class Candidates

| Term | Multiple instances? | Independent object? | Classification |
| --- | --- | --- | --- |
| **CRPack** | ✅ Multiple packs exist | ✅ Independent of a CR | ✅ Class |

### 2.2 Attribute Terms

| Term | Classification | Representation |
| --- | --- | --- |
| reasonForChange, summaryOfChange, consequencesIfNotApproved | ❌ | Step 5 Data Property |
| crPackId, tsgMeeting | ❌ | Step 5 Data Property |

### 2.3 Relationship Terms

| Term | Classification | Representation |
| --- | --- | --- |
| affectsCoreSpec, affectsTestSpec, affectsOMSpec | ❌ | Step 5 Object Property |
| affectedByCR | ❌ | Step 5 object property (implemented as a query) |
| modifiesSection, modifiedByCR | ❌ | Step 5 Object Property |
| hasCR, belongsToCRPack | ❌ | Step 5 Object Property |

---

### 3. New Class in Phase 4

### 3.1 CRPack

| Item | Description |
| --- | --- |
| Definition | Group of CRs submitted to a TSG meeting |
| Superclass | None (standalone) |
| Subclasses | None |
| Data source | Cover Sheets and Phase 1 CR.tsgCRPack |

---

### 4. Extending Existing Classes

| Class | Extension |
| --- | --- |
| CR | Add datatype and object properties (see Step 5 §6 and §7) |
| Section | Add the modifiedByCR object property (see Step 5 §6) |

**Why extend CR?**

- CR body fields are **additional properties**, not separate classes.
- All CRs share this structure, so subclasses are unnecessary.
- Optional property values are expressed through cardinality (0..1).

---

### 5. Hierarchy Review

### 5.1 Do We Need Subclasses of CRPack?

| Criterion | Decision |
| --- | --- |
| A subtype with additional properties? | ❌ None |
| Different constraints? | ❌ None |
| Different relationships? | ❌ None |

**Conclusion:** CRPack does not need subclasses.

### 5.2 Do We Need Subclasses of CR? (Revisited)

Phase 1 defines CR as a subclass of Tdoc.

| Candidate | Additional properties? | Different relationships? | Decision |
| --- | --- | --- | --- |
| CR with cross-specification effects | ❌ Same properties | ❌ | Not needed |
| CR without cross-specification effects | ❌ Same properties | ❌ | Not needed |

**Conclusion:** CR does not need subclasses. The presence of a property value distinguishes the cases.

---

### 6. Full Class Hierarchy

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN4 CR Document Ontology (Phase-4)          │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  [Existing in Phase 1]                                         │
│  Tdoc                                                           │
│  ├── CR ◄─── Extended properties (Phase 4)                     │
│  └── LS                                                         │
│  Meeting  Company  WorkItem  Release  Spec  ...                 │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Existing in Phase 2]                                         │
│  Resolution (Agreement, Conclusion, WorkingAssumption)          │
│  Table                                                          │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Existing in Phase 3]                                         │
│  Section ◄─── Inverse relationship added (modifiedByCR)        │
│  TSTable  TSFigure                                              │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [New in Phase 4]                                              │
│  CRPack ⭐                                                     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

> The exclusion of the Summary class and the three initial WorkingAssumption instances in RAN4 Phase 2 follow the measurement scope in Step 2 §1.2.

---

### 7. Summary

### 7.1 New Phase 4 Class

| Class | Inheritance | Description |
| --- | --- | --- |
| CRPack | None (standalone) | Group of CRs submitted to a TSG |

### 7.2 Extended Classes

| Class | Extension |
| --- | --- |
| CR | See Step 5 for added datatype and object properties |

### 7.3 Terms Not Defined as Classes

| Term | Reason | Representation |
| --- | --- | --- |
| reasonForChange, summaryOfChange, consequencesIfNotApproved | Property values | Step 5 datatype properties |
| crPackId, tsgMeeting | Property values | Step 5 datatype properties |
| affectsCoreSpec and related terms | Relationships | Step 5 object properties |
| modifiesSection, modifiedByCR | Relationships | Step 5 object properties |
| hasCR, belongsToCRPack | Relationships | Step 5 object properties |

### 7.4 Cumulative Class Inventory

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table, Figure, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack** |

---

## Step 5: Define properties (slots)

> Ontology 101 principle
>
>
> *"Define the properties of classes—slots... Properties describe attributes of instances of a class and relations to other instances."*
>

---

### 1. Property types

| Type | Description | Example |
| --- | --- | --- |
| **Data Property** | Attribute value of an object | reasonForChange, crPackId |
| **Object Property** | Link to another object | affectsCoreSpec, hasCR |
| **Inverse Property** | Reverse relationship | hasCR ↔ belongsToCRPack |

---

### 2. CR class property extensions

### 2.1 New data properties

| Property | Type | Description | Data source |
| --- | --- | --- | --- |
| reasonForChange | String | Reason for the change | "Reason for change" field in the CR document |
| summaryOfChange | String | Change summary | "Summary of change" field in the CR document |
| consequencesIfNotApproved | String | Impact if the CR is not approved | "Consequences if not approved" field in the CR document |

### 2.2 New object properties

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| belongsToCRPack | CRPack | hasCR | Pack containing this CR |
| affectsCoreSpec | Spec | — | Core specification affected by the CR |
| affectsTestSpec | Spec | — | Test specification affected by the CR |
| affectsOMSpec | Spec | — | O&M specification affected by the CR |
| modifiesSection | Section | modifiedByCR | Section changed by the CR (structured from clausesAffected) |

*Note: CQ2-3 queries the inverse of affectsCoreSpec/TestSpec/OMSpec directly without a separate inverse property (see §7).*

---

### 3. CRPack properties

### 3.1 Data Property

| Property | Type | Description | Data source |
| --- | --- | --- | --- |
| crPackId | String | Unique CR pack identifier | Cover Sheet (e.g., "RP-250233") |
| tsgMeeting | String | TSG meeting to which the pack was submitted | Cover Sheet (e.g., "RAN#103") |

### 3.2 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasCR | CR | belongsToCRPack | CRs in the pack |

---

### 4. Inverse relationship on Section

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| modifiedByCR | CR | modifiesSection | CRs that modify this Section |

---

### 5. Relationship between modifiesSection and clausesAffected

| Property | Type | Origin | Purpose |
| --- | --- | --- | --- |
| clausesAffected | String | Phase 1 CR | Preserve source metadata (e.g. "5.1.3.2, 7.4") |
| modifiesSection | Object Property | Phase 4 extension | Structured link to a Section node |

**How it works**

- The two properties represent the same information in different forms.
- Parsing the clausesAffected string creates modifiesSection relationships.
- The original clausesAffected value is retained for compatibility with Phase 1.

> Even when `clausesAffected` is present, the target specification and section must fall within the selected Phase 3 scope. Of the 13,743 saved inputs, 10,789 CRs (78.5%) link to at least one section. [P4-V08] reports the distinct Section count.

---

### 6. All object properties added in Phase 4

| # | Property | Domain | Range | Inverse | Description |
| --- | --- | --- | --- | --- | --- |
| 1 | belongsToCRPack | CR | CRPack | hasCR | Pack containing the CR |
| 2 | hasCR | CRPack | CR | belongsToCRPack | CRs included in the pack |
| 3 | affectsCoreSpec | CR | Spec | — | Affected core specification |
| 4 | affectsTestSpec | CR | Spec | — | Affected test specification |
| 5 | affectsOMSpec | CR | Spec | — | Affected O&M specification |
| 6 | modifiesSection | CR | Section | modifiedByCR | Section changed by the CR |
| 7 | modifiedByCR | Section | CR | modifiesSection | CR that changes the Section |

---

### 7. All data properties added in Phase 4

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | reasonForChange | CR | String | Change rationale |
| 2 | summaryOfChange | CR | String | Change summary |
| 3 | consequencesIfNotApproved | CR | String | Impact if the CR is not approved |
| 4 | crPackId | CRPack | String | Pack identifier |
| 5 | tsgMeeting | CRPack | String | TSG meeting |

---

### 8. Inverse properties

| Forward | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasCR | belongsToCRPack | CRPack ↔ CR |
| modifiesSection | modifiedByCR | CR ↔ Section |

---

### 9. Reverse cross-specification lookup (affectedByCR)

`affectedByCR`, listed in Step 3, is not defined as a separate property.

**Rationale**

- A shared inverse would have to cover affectsCoreSpec, affectsTestSpec and affectsOMSpec.
- OWL 2 permits several inverse axioms for a property. If two properties are both inverses of the same property, they are inferred to be equivalent. A single common inverse would erase the Core/Test/OM distinction.
- Defining three separate inverses (coreSpecAffectedByCR, testSpecAffectedByCR and omSpecAffectedByCR) would add complexity.

**Resolution**
Use a query for CQ2-3 ("Which CRs identify a given specification as affected?"):

```cypher
MATCH (s:Spec)<-[:AFFECTS_CORE_SPEC|AFFECTS_TEST_SPEC|AFFECTS_OM_SPEC]-(cr:CR)
WHERE s.specNumber = $specNumber
RETURN cr
```

---

### 10. Phase 1–3 relationships reused for the CQs

| Property | Domain | Range | Origin | Relevant CQ |
| --- | --- | --- | --- | --- |
| modifies | CR | Spec | Phase-1 | CQ2-2, CQ4 |
| submittedBy | Tdoc | Company | Phase-1 | CQ4-4 |
| relatedTo | Tdoc | WorkItem | Phase-1 | CQ3-2, CQ4-3 |
| presentedAt | Tdoc | Meeting | Phase-1 | CQ4-5 |
| references | Resolution | Tdoc | Phase-2 | CQ4-2, CQ4-5 |
| madeAt | Resolution | Meeting | Phase-2 | CQ4-5 |
| belongsToSpec | Section | Spec | Phase-3 | CQ4-1, CQ4-3 |

---

### 11. Properties by class

| Class | Data Property | Object Property |
| --- | --- | --- |
| CR (extended) | reasonForChange, summaryOfChange, consequencesIfNotApproved | belongsToCRPack, affectsCoreSpec, affectsTestSpec, affectsOMSpec, modifiesSection |
| CRPack (new) | crPackId, tsgMeeting | hasCR |
| Section (inverse added) | — | modifiedByCR |

---

### 12. Check whether the CQs are answerable

| CQ | Required properties | Defined? |
| --- | --- | --- |
| CQ1-1~1-3 | reasonForChange, summaryOfChange, consequencesIfNotApproved | ✅ |
| CQ2-1~2-4 | affectsCoreSpec, affectsTestSpec, affectsOMSpec | ✅ |
| CQ3-1~3-3 | CRPack, hasCR, belongsToCRPack, tsgMeeting | ✅ |
| CQ4-1~4-5 | modifiesSection, references, submittedBy, madeAt | ✅ |

**All CQs are answerable** ✅ (see the CQ summary in Step 1 §5)

---

## Step 6: Define constraints (facets)

> Ontology 101 principle
>
>
> *"Define the facets of the slots."*
>

---

### 1. Facet types

| Facet | Meaning | Example |
| --- | --- | --- |
| **Cardinality** | Number of property values | 0..1, 1, 0..*, 1..* |
| **Required** | Whether a value is required | Yes / No |
| **Functional** | Allows only one value | Yes (at most one) |
| **InverseFunctional** | Functional inverse relationship | hasCR (at most one pack references each CR) |
| **Inverse** | Reverse relationship | hasCR ↔ belongsToCRPack |

### Cardinality notation

| Notation | Meaning | Required | Functional |
| --- | --- | --- | --- |
| 1 | Exactly one | Yes | Yes |
| 0..1 | Zero or one | No | Yes |
| 1..* | One or more | Yes | No |
| 0..* | Zero or more | No | No |

---

### 2. Facets for new CR data properties

| Property | Type | Cardinality | Required | Rationale |
| --- | --- | --- | --- | --- |
| reasonForChange | String | 0..1 | No | Some CRs leave this field blank |
| summaryOfChange | String | 0..1 | No | Some CRs leave this field blank |
| consequencesIfNotApproved | String | 0..1 | No | Some CRs leave this field blank |

---

### 3. Facets for new CR object properties

| Property | Domain | Range | Cardinality | Functional | Inverse | Rationale |
| --- | --- | --- | --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | 0..1 | Yes | hasCR | A CR belongs to at most one pack |
| affectsCoreSpec | CR | Spec | 0..* | No | — | A CR can affect more than one core specification |
| affectsTestSpec | CR | Spec | 0..* | No | — | A CR can affect more than one test specification |
| affectsOMSpec | CR | Spec | 0..* | No | — | A CR can affect more than one O&M specification |
| modifiesSection | CR | Section | 0..* | ❌ | modifiedByCR | CRs without clausesAffected have zero links (see [P4-V08] for coverage) |

---

### 4. CRPack Data Property Facet

| Property | Type | Cardinality | Required | Rationale |
| --- | --- | --- | --- | --- |
| crPackId | String | 1 | Yes | Primary key, pattern: `RP-\d{6}` |
| tsgMeeting | String | 0..1 | ❌ | Packs without a Cover Sheet have no tsgMeeting |

---

### 5. CRPack Object Property Facet

| Property | Domain | Range | Cardinality | Functional | InverseFunctional | Inverse |
| --- | --- | --- | --- | --- | --- | --- |
| hasCR | CRPack | CR | 1..* | ❌ | ✅ | belongsToCRPack |

---

### 6. Facets for the inverse relationship on Section

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| modifiedByCR | Section | CR | 0..* | ❌ | modifiesSection |

---

### 7. Range handling for cross-specification relationships

The range of affectsCoreSpec, affectsTestSpec and affectsOMSpec is Spec.

**Rules**

- Link to the existing Phase 1 Spec instance if one exists.
- Otherwise, create a minimal Spec instance as described in Step 7.

**Minimum properties of a dynamically created Spec**

| Property | Required | Description |
| --- | --- | --- |
| specNumber | ✅ | Specification number (e.g., "38.101-1") |
| specTitle | No | Specification title (look it up if possible) |

**Example**

- When a CR document refers to "36.101" and Phase 1 has no such instance, create a Spec instance with specNumber="36.101".

---

### 8. Required properties summary

| Class | Required Data | Required Object |
| --- | --- | --- |
| CR (extended) | — (all optional) | — (all optional) |
| CRPack | crPackId | hasCR (1..*) |

---

### 9. Functional and inverse-functional properties

| Property | Functional | InverseFunctional |
| --- | --- | --- |
| belongsToCRPack | ✅ | — |
| hasCR | — | ✅ |

---

### 10. Inverse properties

| Property | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasCR | belongsToCRPack | CRPack ↔ CR |
| modifiesSection | modifiedByCR | CR ↔ Section |

---

## Step 7: Instance generation specification

> Ontology 101 principle
>
>
> *"The last step is creating individual instances of classes in the hierarchy."*
>

---

### 1. Data sources

| Source | Format | Count | Purpose |
| --- | --- | --- | --- |
| CR documents | Word (.docx/.doc) | See [P4-V01] | CR extension properties |
| Cover Sheets | Word (.docx/.doc) | See [P4-V02] | CRPack instances |

---

### 2. Select CR documents for parsing

**Phase 4 parsing inputs**

- Include CR documents in RP folders (see [P4-V01] for counts).
- Create CRPack instances from Cover Sheets and extend the CR document metadata.

**Distinguishing CR input files from cover sheets:**

A suffix of `_cover.docx` excludes a file from CR body candidates. `RP-NNNNNN.docx` files are also candidates. Distinguish records with a confirmed WG CR identity and form from TSG-direct CR records. See [Step-1](../step1_cr_parsing.md) for how the loader handles separate covers for individual CRs and exceptional documents.

**Large-input processing strategy specific to RAN4:**

- The CR parser uses a process pool per batch. Set `SPECTRA_PARSE_WORKERS` to limit worker count according to available resources.
- Resume support is required, with a recorded restart point when interrupted.
- Manage memory by loading Neo4j in batches (1,000 records per batch recommended).

---

### 3. ID generation

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |
| CR | tdocNumber (existing in Phase 1) | `R4-\d{7}` | R4-2502652 |
| Spec | specNumber (existing in Phase 1) | `\d{2}\.\d{3}(-\d+)?` | 38.133, 38.101-1 |

---

### 4. CR Document Parsing Rules Specific to RAN4

> **Backfill:** Create CR nodes tagged `_createdBy='phase-4-backfill'` for CRs present in the document inputs but absent from the Phase 1 TDoc list. The recorded run contains four such nodes ([P4-V09]), the same nodes reported in Phase 1 [P1-V16].

### 4.1 Reading Fields from the CR Form Table

The current parser selects the form table with `find_cr_form_table` and reads Reason, Summary, Consequences, and Clauses with `cr_form_slot.form_value`. See [Step-1](../step1_cr_parsing.md#choose-the-cr-form-table) for fallbacks when labels or form positions are malformed, the minimum row count, and observations from real input files. The parser does not use heading styles to delimit the body.

### 4.2 Extract the TDoc number

| Pattern | Regular expression | Example |
| --- | --- | --- |
| RAN4 TDoc | `R4-\d{7}` | R4-2502652 |

### 4.3 Parse Other Specs Affected

```
Other specs affected:  Other core specifications  →  [List of Specs]
                       Test specifications        →  [List of Specs]
                       O&M Specifications         →  [List of Specs]
```

Extract specNumber with `\d{2}\.\d{3}(-\d+)?` from the text after each arrow.

> RAN4 specification numbers may include suffixes such as `-1`, `-2`, and `-3`, as in 38.101-1 and 38.101-3.

### 4.4 Create modifiesSection relationships

**Inputs**
- Parsed CR `clauses_affected` (String): "5.1.3.2, 6.2A.3"
- Parsed CR `spec_number`: 38.133, along with `release`

**Processing**
1. Use the shared `cr_clause.clause_candidates` function to identify clause, range, and table number candidates, then look up each clause's candidates in order.
2. Trim whitespace and remove annotations such as `(New)`. Match each sectionNumber to the Phase 3 release-keyed Section `{specNumber}-Rel-{N}-{sectionNumber}` for the target release. If that release lacks the section, use the newest release at or below the target, then the newest release that contains it if needed. Omit the link if no release contains it. When the target release is unknown, use the latest release.
3. Match the candidate to a Phase 3 Section instance.
4. If a match exists, create a modifiesSection relationship.

> Links are determined by the target release of the CR and the presence of the section in Phase 3. Individual clauses and `(New)` annotations are handled separately. [P4-V08] reports the distinct Section count.

> **E-5 policy for unmatched clauses, per-clause processing, and annotations:**
> - **No section match:** Leave the `modifiesSection` relationship absent and still create the CR node. Retain the original `clausesAffected` string as its Phase 1 property. Do not create a separate failure relationship or a placeholder Section node.
> - **Independent clauses:** If a CR with multiple clauses (`"5.1.3.2, 6.2A.3"`) matches one clause and not another, create `modifiesSection` only for matches. Skip each unmatched clause rather than rolling back the CR.
> - **(New) annotation:** A reference such as `"5.1.3.2 (New)"` signals a new section. If the Phase 3 snapshot has no corresponding Section node, record no link under the no-match policy. A subsequent run can link it after a TS reload creates that section.
> - **Diagnostics requirement:** Check unmatched clause, specification, and CR counts separately. See [Step-1](../step1_cr_parsing.md) for the current diagnostic output and verification commands.
> - **Denominator:** The link rate uses 13,743 parsed CRs with `clauses_affected` as the denominator and 10,789 CRs linked to at least one section as the numerator. The earlier Phase 1 attribute count of approximately 12,047 is separate. `[P4-V08]` itself reports 18,334 distinct sections, not a ratio.

**R-J4 dependency on stable Section nodes:**

- Phase 4 `modifiesSection` relationships refer to the `sectionId` (`{specNumber}-Rel-{N}-{sectionNumber}`) of Section nodes loaded in Phase 3.
- The current Phase 3 loader uses `MERGE` for Sections with the same `sectionId`, then reconciles structure owned by the selected inputs. A section outside that scope retains relationships created by another producer. A normal reload is not a wholesale Section deletion and reconstruction.
- If changed release or section IDs require CRs to be linked to new sections, regenerate and reload Phase 4. For a separate migration that deletes and recreates nodes, follow that migration's dependency and recovery instructions.
- When reproducing the build, check the load and validation results for the selected Phase 3 sections together with actual Phase 4 `modifiesSection` links. Historical fixed counts below do not determine completion in a new environment.

### 4.5 Handling .doc Files

Use the .docx conversions in `derived/` for .doc files and confirm conversion before parsing.

### 4.6 CR Filename Pattern

```
{specNumber}_CR{crNum}r{rev}_(Rel-{N})_R4-{tdocNumber}.docx
Example: 38133_CR5420r1_(Rel-18)_R4-2502652.docx
```

The filename can supply specNumber, crNumber, revision, release, and tdocNumber.

---

### 5. Generate CRPack instances

**Source**: Cover Sheets (.docx). See [P4-V02] for counts. Ensure .docx files are available in `derived`.

| Property | Source location | Transformation |
| --- | --- | --- |
| crPackId | Document title or body | Extract the `RP-\d{6}` pattern |
| tsgMeeting | Body text "for TSG RAN#XXX" | Extract the `(TSG\s+)?RAN#\d+` pattern |

**Extract the CR list**
1. Use only the part of a Cover Sheet TD# cell that matches `R4-\d{7}`. The full cell can include a meeting name, revision notation, or a typo.
2. Add tdocNumber values from CR documents alongside the Cover Sheet in the pack directory. The cover table and directory both indicate pack membership. Because hasCR is the inverse of belongsToCRPack (§11), use the **union** of the two sources.
3. Match the CR instances from Phase 1.
4. Create hasCR relationships.

Using only covers to determine which packs exist would drop a pack with a malformed cover cell. Its CRs would still carry belongsToCRPack links from their directory and point to a missing pack.

---

### 6. Extend CR instances

### 6.1 Use existing instances

- Add properties to the matched CR instances from Phase 1 (see [P4-V04]).
- Extend existing Phase 1 nodes. For CRs found in documents but missing from the Phase 1 list, create nodes under the backfill rule in [P4-V09].

### 6.2 Match CR documents to Phase 1 CRs

1. Extract tdocNumber from the "Tdoc #" field or document header.
2. Pattern: `R4-\d{7}`
3. Match Phase 1 CR instances by tdocNumber.
4. If there is no match, create a backfill CR node without a separate error log (see [P4-V09]).

### 6.3 Data property mapping

| Property | Source location | Transformation | Coverage |
| --- | --- | --- | --- |
| reasonForChange | "Reason for change:" field | Extract text, or use null if blank | See [P4-V07] |
| summaryOfChange | "Summary of change:" field | Extract text, or use null if blank | — |
| consequencesIfNotApproved | "Consequences if not approved:" field | Extract text, or use null if blank | — |

### 6.4 Object property mapping

| Relationship | Source | Transformation |
| --- | --- | --- |
| belongsToCRPack → CRPack | Directory containing the CR document plus Cover Sheet | Link to the crPackId of the containing pack. The directory is primary and covers supplement it. This is a functional property, so prefer the pack of the CR document selected by TSG decision priority. If absent, use only the first cover pack (§5) |
| affectsCoreSpec → Spec | "Other core specifications →" field | See §4.3 |
| affectsTestSpec → Spec | "Test specifications →" field | See §4.3 |
| affectsOMSpec → Spec | "O&M Specifications →" field | See §4.3 |
| modifiesSection → Section | clauses_affected, spec_number, and release from the parsed CR | See §4.4 |

---

### 7. Dynamically create Spec instances

### 7.1 When needed

A CR's "Other Specs Affected" fields reference a specification absent from the Phase 1 Spec instances.

### 7.2 Generation rules

| Property | Value |
| --- | --- |
| specNumber | Extracted specification number (e.g., "38.101-1") |
| specVersion | null (no version available) |

### 7.3 Limits of dynamically created Specs

| Item | Details |
| --- | --- |
| hasSection relationships | **None** (no links to Phase 3 Sections) |
| Purpose | Reference target for cross-specification impact analysis (CQ2) |
| Later extension | Add Section links when that TS is parsed |

---

### 8. CR distribution by specification (preliminary scan)

> The list records prominent specifications in the design-time inputs. It is not revised when the inputs change. See the implementation result logs for specific counts and percentages.

| Spec | Description |
| --- | --- |
| 38.133 | NR RRM |
| 38.101-1 | NR UE RF Tx/Rx |
| 36.133 | LTE RRM |
| 36.101 | LTE UE RF |
| 38.101-3 | NR Range 1 and Range 2 |
| Other | Multiple specifications |

> **RAN4 characteristics:** CRs are concentrated in 38.133 (RRM) and the 38.101 series (test specifications) and still span a wide range of specifications.

---

### 9. Example instances

The values below are synthetic examples of the fields and relationships.

### 9.1 CRPack example

```json
{
  "@type": "CRPack",
  "@id": "tdoc:crpack/RP-990001",
  "crPackId": "RP-990001",
  "tsgMeeting": "TSG RAN#999",
  "hasCR": [
    { "@id": "tdoc:R4-9900001" },
    { "@id": "tdoc:R4-9900002" }
  ]
}
```

### 9.2 Extended CR example

```json
{
  "@type": "CR",
  "@id": "tdoc:R4-9900001",
  "tdocNumber": "R4-9900001",
  "reasonForChange": "Reflect an additional test condition in the conformance requirements.",
  "summaryOfChange": "Add a test condition and decision criteria.",
  "consequencesIfNotApproved": "The new test condition would have no decision criteria.",
  "belongsToCRPack": { "@id": "tdoc:crpack/RP-990001" },
  "affectsTestSpec": [{ "@id": "tdoc:spec/38_101-1" }],
  "modifiesSection": [
    { "@id": "tdoc:section/38.133-Rel-18-8.3.12" }
  ]
}
```

---

### 10. Generation order

```
[Step 1] Check for Phase 1–3 instances
│
▼
[Step 2] Generate CRPack instances (parse Cover Sheets)
│
▼
[3] Dynamically create Specs for missing "Other Specs Affected" references.
│
▼
[4] Extend CRs (reasonForChange, summaryOfChange, Cross-Spec, modifiesSection).
│       → Parallel document parsing is already complete; create instances from those results here
▼
[5] Create inverse relationships (hasCR ← belongsToCRPack, modifiedByCR ← modifiesSection).
```

### 10.1 Neo4j Load Rules

| Rule | Action | Reason |
| --- | --- | --- |
| Merge duplicate backfill nodes | Before loading, merge a `_createdBy='phase-4-backfill'` CR node into the Phase 1 `:Tdoc` node with the same tdocNumber. Transfer relationships created by other phases and discard duplicates with the same type, adjacent node, and properties. If more than one node matches, count the case but leave it unchanged | The backfill node lacks the Phase 1 identity (`:Tdoc` and `id`). A Phase 1 reload otherwise creates a second node, duplicating properties and relationships matched by tdocNumber |
| Limit affects*Spec links to Spec hubs | Link AFFECTS_*_SPEC only to Spec hubs with `specRelease IS NULL` | Attaching these relationships to release-keyed Spec variants with the same specNumber would falsely state that a CR changed releases it does not identify |
| Reconcile owned outputs | After loading, remove this loader's outputs that are absent from input JSON-LD: CRPack nodes, BELONGS_TO_CR_PACK/HAS_CR, AFFECTS_*_SPEC, CR-originating MODIFIES_SECTION/MODIFIED_BY_CR, backfill CR nodes, and CR form properties | `MERGE` alone would retain outputs from older input files |
| `--dry-run` | Count the changes from merging and reconciling without writing to the graph. All counts should be zero immediately after a load | This checks whether the graph reflects the input |
| Count input pairs | Deduplicate input pairs before reporting load counts | UNWIND row counts otherwise count duplicate pairs twice and disagree with the graph |

---

### 11. Automatically create inverse relationships

| Forward relationship created | Inverse relationship generated |
| --- | --- |
| CR -[BELONGS_TO_CR_PACK]-> CRPack | CRPack -[HAS_CR]-> CR |
| CR -[MODIFIES_SECTION]-> Section | Section -[MODIFIED_BY_CR]-> CR |

> See [P4-V06] for MODIFIES_SECTION/MODIFIED_BY_CR relationship counts in both directions.

**Neo4j implementation**

```cypher
// Automatically create hasCR when creating belongsToCRPack.
MATCH (cr:CR)-[:BELONGS_TO_CR_PACK]->(pack:CRPack)
MERGE (pack)-[:HAS_CR]->(cr)

// Automatically create modifiedByCR when creating modifiesSection.
MATCH (cr:CR)-[:MODIFIES_SECTION]->(sec:Section)
MERGE (sec)-[:MODIFIED_BY_CR]->(cr)
```

---

### 12. Instance summary

| Phase | Class | Instance count | Status |
| --- | --- | --- | --- |
| Phase-1 | CR | See RAN4 Phase 1 | ✅ Existing |
| Phase-1 | Spec | See RAN4 Phase 1 | ✅ Existing |
| Phase-3 | Section | See RAN4 Phase 3 | ✅ Existing |
| **Phase-4** | **CRPack** | [P4-V03] | 🔶 New |
| **Phase-4** | **CR extension** | [P4-V04] | 🔶 Extends existing instances |
| **Phase-4** | **Spec (dynamic creation)** | [P4-V05] | 🔶 On references across specifications |
| **Phase-4** | **Section (modifiesSection)** | [P4-V08] | 🔶 Match clausesAffected to sections |

---

### 13. Validation rules

### 13.1 Integrity checks

| Check | Rule | Failure handling |
| --- | --- | --- |
| Duplicate CRPack IDs | crPackId must be unique | Log an error and skip |
| CRPack ID pattern | `RP-\d{6}` | Log an error |
| tsgMeeting pattern | `(TSG\s+)?RAN#\d+` | Error log |
| At least one hasCR link | Each CRPack contains at least one CR | Log an error |
| CR presence | hasCR targets exist in Phase 1 | If a CR is absent from Phase 1 but present in the CR documents (cr_extensions), create a `_createdBy='phase-4-backfill'` node ([P4-V09]). If no node exists for a hasCR target, MATCH fails and the relationship is not created. These cases are not counted separately |
| Duplicate CR reference | A CR belongs to more than one pack | Log an error (Functional violation) |
| Spec existence | Check affectsXXXSpec targets | Dynamically create missing targets |
| Section existence | Check modifiesSection targets | Log missing targets and do not create a relationship |
| CR does not match | The document's tdocNumber is absent from Phase 1 | Create a backfill CR node without a separate error log ([P4-V09]) |

### 13.2 Statistical checks

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] |
| CR (extension) | `R4-\d{7}` (existing) | CR document | [P4-V04] |
| Spec (dynamic) | `\d{2}\.\d{3}(-\d+)?` | CR document cross-specification reference | [P4-V05] |
| Section (modifiesSection) | — | Parse clausesAffected | [P4-V08] |

---

### 14. Summary

### 14.1 Instance generation

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] |
| CR (extension) | `R4-\d{7}` (existing) | CR document | [P4-V04] |
| Spec (dynamic) | `\d{2}\.\d{3}(-\d+)?` | CR document cross-specification reference | [P4-V05] |
| Section (modifiesSection) | — | Parse clausesAffected | [P4-V08] |

### 14.2 Relationships generated

| Relationship | Source | Target | Inverse |
| --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | hasCR |
| hasCR | CRPack | CR | belongsToCRPack |
| affectsCoreSpec | CR | Spec | — |
| affectsTestSpec | CR | Spec | — |
| affectsOMSpec | CR | Spec | — |
| modifiesSection | CR | Section | modifiedByCR |
| modifiedByCR | Section | CR | modifiesSection |

### 14.3 Instance summary by phase

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table, Figure, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack ([P4-V03]), CR extension ([P4-V04]), dynamic Spec ([P4-V05]), matching Section ([P4-V08])** |

---

## Phase 4 ontology design summary

| Item | Details |
| --- | --- |
| **New classes** | CRPack |
| **Extended classes** | CR (add datatype and object properties), Section (add modifiedByCR) |
| **New object properties** | See Step 5 §6 |
| **New datatype properties** | See Step 5 §7 |
| **CQ** | See Step 1 §5 |

---

## Appendix A: Baseline measurements

> This table preserves baseline measurements from the inputs used during development.

> When processing new meetings, check the parse, load, and validation results for your selected scope in your machine's run records.

> **Enter measured values after implementation.** Leave the table out until you have measurements rather than filling it with “not measured” rows.

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P4-V01 | CR documents parsed | 13,952 (unique) | 31,046 inputs, 16,882 duplicates removed, 208 without extractable tdocNumber, and four TSG CR directory documents excluded (the same CR can appear in multiple release directories) |
| P4-V02 | Cover Sheet count | 2,239 (1,331 unique packs) | Number of *_cover.docx files in `derived`, including originals and .doc conversions, counted once per release directory |
| P4-V03 | CRPack instances | 1,328 (JSON-LD = Neo4j) | Of 1,331 packs identified from covers, TSG CR directories RP-182836, RP-182837, and RP-190679 each had zero member CRs, so they were not instantiated under §13.1. tsgMeeting was populated for 1,328/1,328 packs (RAN#77 to RAN#112 across 36 meetings) |
| P4-V04 | Extended CR instances | 13,952 (Neo4j update) | 13,948 Phase 1 matches plus four backfill nodes. BELONGS_TO_CR_PACK = HAS_CR = 13,952 |
| P4-V05 | Dynamically created Spec instances | 43 | 377 Spec hubs (334 from Phase 1 plus 43 created dynamically). Phase 3 owns 124 release-keyed Spec nodes |
| P4-V06 | MODIFIES_SECTION relationship count | 38,102 | Measured. MODIFIES_SECTION = MODIFIED_BY_CR = 38,102. Distinct CRs: 10,789. Distinct sections: 18,334 |
| P4-V07 | reasonForChange coverage | 13,945 / 77,909 (17.90%) | The denominator is all nodes labeled :CR, equivalent to distinct tdocNumber after merging duplicate backfill nodes. See [backfill deduplication, lesson 61 in the operations rulebook](../../../../../../common/process/spectra_operations_rulebook.md) |
| P4-V08 | Distinct sections matched to clausesAffected | 18,334 | Measured. The distinct release-keyed Section count in MODIFIES_SECTION equals the number of section_extensions instances |
| P4-V09 | Phase 4 backfill (separate count) | 4 CRs (R4-1801044 · R4-1801083 · R4-1808635 · R4-1809527) | These CRs are absent from the Phase 1 TDoc list. If Phase 1 has a TDoc with the same number as a backfill node, merge the backfill node into that TDoc before loading. See the load procedure and `step2_neo4j_loading.md` |
