# Phase 4: Extending the Ontology 101 Model for Hardware and Software Engineers, Part 2 (CR)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-4/design-spec/tdoc_ontology_specs(CR).md)

> This document preserves the original design and the historical measurements in Appendix A. For current inputs and extraction, see [Step 1](../step1_cr_parsing.md). For loading, see [Step 2](../step2_neo4j_loading.md). The current parser reads labels from the CR form table and links sections using the parsed `clauses_affected`, `spec_number` and `release`. The loader backfills CRs missing from Phase 1 with `MERGE`.

## Step 1: Define domain and scope

> Ontology 101 principle
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope."*
>

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**Body content of 3GPP RAN3 Change Requests (CRs) and cross-specification impact**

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
| CR documents | [P4-V01] Word documents (.docx) |
| Cover Sheets | [P4-V02] Word documents (Rel-15 to Rel-19) |
| Pack directory | RP folder under TSG |

### 1.5 Prerequisites

> This ontology extends Phases 1–3.
>
> - Preserve all Phase 1–3 classes, relationships and instances.
> - Add CR body information and link it to existing data.
> - Ensure all existing CQs remain answerable.

### 1.6 RAN3 CR data characteristics

| Item | RAN3 | Evidence |
| --- | --- | --- |
| CR document count | **[P4-V01]** | Initial scan (all .docx) |
| **Heading styles** | **Heading 2–4** | Initial scan sample |
| Specification with most CRs | **38.473** | Based on filenames (see §8) |
| .doc share | **0%** (all .docx) | Initial scan |
| Cover Sheets | **[P4-V02]** | Confirmed after implementation |
| Distinct specifications | **Mainly 38.4xx** | Based on filenames |
| CRs with ASN.1 | **Present** (mostly 38.413/423/473) | Initial scan estimate |
| TDoc prefix | **R3-NNNNNN (six digits)** | |
| CR form | **Present in all sampled documents** | Initial scan |

> **RAN3 CRs** are all .docx, which requires no conversion, and mainly affect three protocol specifications (38.473/423/413).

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
| ASN.1 source text | Vector DB, as in Phase 3 |

### 2.3 Graph database and vector database responsibilities

| Graph DB (Phase-4) | Vector DB |
| --- | --- |
| CR metadata (reasonForChange, summaryOfChange, consequencesIfNotApproved) | Tracked changes |
| CRPack structure (ID, TSG meeting and CR list) | Technical table cell data |
| Cross-specification impact | ASN.1 source text |
| CR → Section links | |

**Join key:** tdocNumber (for example, `R3-241234`)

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
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, Table |
| Phase-3 | Section, TSTable, TSFigure |

> The initial Phase-2 classification included Summary (Moderator). The current table and figure extraction scope is in the [Phase-2 guide](../../phase-2/README.md), including Figures.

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
| crCategory | Enum | Category (F/A/B/C/D and legacy 1/2/3) |
| clausesAffected | String | Affected Sections |
| tsgCRPack | String | TSG CR pack number |
| crRevision | String | CR revision number |
| affectsUICC~affectsCN | Boolean | Affected areas |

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
| **Phase-4 extensions** | CR (3 DPs and 5 OPs), Section (1 OP) |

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
| CR | Add 3 DPs and 5 OPs (see Step 5) |
| Section | Add 1 OP (modifiedByCR) |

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
│                    RAN3 CR Document Ontology (Phase-4)          │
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

> The initial Phase-2 classification included Summary (Moderator). See the [Phase-2 guide](../../phase-2/README.md) for current Figure support.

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
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, Table |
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

**Total new OPs: 7**

---

### 7. All data properties added in Phase 4

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | reasonForChange | CR | String | Change rationale |
| 2 | summaryOfChange | CR | String | Change summary |
| 3 | consequencesIfNotApproved | CR | String | Impact if the CR is not approved |
| 4 | crPackId | CRPack | String | Pack identifier |
| 5 | tsgMeeting | CRPack | String | TSG meeting |

**Total new DPs: 5**

---

### 8. Inverse properties

> **Terminology (also Phase-3 §9):** “Inverse Property”, “inverse relationship” and “reverse direction” refer to the same concept here. The OWL term is Inverse Property (`owl:inverseOf`).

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

**All CQs are answerable** ✅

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
| modifiesSection | CR | Section | 0..* | ❌ | modifiedByCR | Zero for CRs without clausesAffected |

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
| specNumber | ✅ | Spec number (for example, "38.423") |
| specTitle | No | Specification title (look it up if possible) |

**Example**

- A CR cites "36.413" and Phase 1 has no corresponding instance. Create a Spec with specNumber="36.413" dynamically.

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
| CR documents | Word (.docx/.doc) | [P4-V01] | CR extension properties |
| Cover Sheets | Word (.docx/.doc) | [P4-V02] | CRPack instances |

---

### 2. Select CR documents for parsing

**Phase 4 parsing inputs**

- Include CR documents from RP folders under TSG.
- Create CRPack instances from Cover Sheets and extend the CR document metadata.

**Exclude files that are only CR pack covers:**

- Exclude standalone CR pack covers matching `RP-XXXXXX.docx` from individual CR parsing.
- This prevents the parser from using an R3 number mentioned on a pack cover as the individual CR's tdocNumber.
- This is separate from the `_cover.docx` exclusion.

---

### 3. ID generation

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |
| CR | tdocNumber (existing in Phase 1) | `R3-\d{6}` | R3-241234 |
| Spec | specNumber (existing in Phase 1) | `\d{2}\.\d{3}` | 38.423 |

---

### 4. CR document parsing rules specific to RAN3

### 4.1 Heading style mapping

> **RAN3** primarily uses `Heading 4` in these CRs.

> Confirm this mapping against a full scan during implementation. It reflects the initial sample.

| Heading style | Estimated role |
| --- | --- |
| Heading 4 | CR Cover Sheet field label (Reason for change, Summary, etc.) |
| Heading 3 | Parent section delimiter |
| Heading 5 | Subfield |
| Heading 2 | Main document title |
| Heading 1 | Highest-level heading |
| H6, Heading 6, Heading 8 | Other |
| Header | Page header |

**Parsing approach:**

1. Treat text styled `Heading 4` in the CR document as a field label.
2. Match labels such as "Reason for change", "Summary of change" and "Consequences if not approved".
3. Read the text following that heading until the next heading as the field value.

> **Design assumption:** This mapping comes from the initial sample. Validate it on more samples during implementation.

### 4.2 Extract the TDoc number

| Pattern | Regular expression | Example |
| --- | --- | --- |
| RAN3 TDoc | `R3-\d{6}` | R3-241234 |

### 4.3 Parse Other Specs Affected

```
Other specs affected:  Other core specifications  →  [List of Specs]
                       Test specifications        →  [List of Specs]
                       O&M Specifications         →  [List of Specs]
```

Extract a specNumber matching `\d{2}\.\d{3}` from the text after each arrow.

### 4.4 Create modifiesSection relationships

**Inputs**
- Phase-1 CR.clausesAffected (String): "5.1.3.2, 7.4"
- Phase-1 CR.modifies → Spec: 38.423

**Processing**
1. Split clausesAffected at commas.
2. Match each sectionNumber to the Phase-3 release-keyed Section `{specNumber}-Rel-{N}-{sectionNumber}` for the CR's target release. If unavailable, use the latest release no later than the target, or the latest release that contains that section. With no target release, use the latest. Skip sections that cannot be found in any release.
3. Match the candidate to a Phase 3 Section instance.
4. If a match exists, create a modifiesSection relationship.

### 4.5 CRs with ASN.1

CRs for 38.413/423/473 contain ASN.1. Extract CR metadata such as reasonForChange as usual. ASN.1 source text belongs outside the graph database, consistent with Phase 3.

### 4.6 Handling .doc inputs

Use the .docx conversions in `derived/` for .doc files and confirm conversion before parsing.

---

### 5. Generate CRPack instances

**Source:** Cover Sheet (.docx)

| Property | Source location | Transformation |
| --- | --- | --- |
| crPackId | Document title or body | Extract the `RP-\d{6}` pattern |
| tsgMeeting | Body text "for TSG RAN#XXX" | Extract the `(TSG\s+)?RAN#\d+` pattern |

**Extract the CR list**
1. Extract identifiers matching `R3-\d{6}` from the Cover Sheet table.
2. Match to Phase-1 CR instances.
3. Create the hasCR relationships.

---

### 6. Extend CR instances

### 6.1 Use existing instances

- Add properties to [P4-V04] Phase-1 CR instances, deduplicated by tdocNumber.
- **Extend existing instances** instead of creating new ones in this design.

### 6.2 Match CR documents to Phase 1 CRs

1. Extract tdocNumber from the "Tdoc #" field or document header.
2. Pattern: `R3-\d{6}`
3. Match Phase 1 CR instances by tdocNumber.
4. Log an error if the document does not match a CR.

### 6.3 Data property mapping

| Property | Source location | Transformation | Coverage |
| --- | --- | --- | --- |
| reasonForChange | "Reason for change:" field | Extract text, or null if empty | [P4-V07] |
| summaryOfChange | "Summary of change:" field | Extract text, or use null if blank | — |
| consequencesIfNotApproved | "Consequences if not approved:" field | Extract text, or use null if blank | — |

### 6.4 Object property mapping

| Relationship | Source | Transformation |
| --- | --- | --- |
| belongsToCRPack → CRPack | Cover Sheet | Link to the crPackId of the pack containing the CR |
| affectsCoreSpec → Spec | "Other core specifications →" field | See §4.3 |
| affectsTestSpec → Spec | "Test specifications →" field | See §4.3 |
| affectsOMSpec → Spec | "O&M Specifications →" field | See §4.3 |
| modifiesSection → Section | Phase-1 clausesAffected + modifies | See §4.4 |

---

### 7. Dynamically create Spec instances

### 7.1 When needed

A CR's "Other Specs Affected" fields reference a specification absent from the Phase 1 Spec instances.

### 7.2 Generation rules

| Property | Value |
| --- | --- |
| specNumber | Extracted Spec number (for example, "38.423") |
| specVersion | null (no version available) |

### 7.3 Limits of dynamically created Specs

| Item | Details |
| --- | --- |
| hasSection relationships | **None** (no links to Phase 3 Sections) |
| Purpose | Reference target for cross-specification impact analysis (CQ2) |
| Later extension | Add Section links when that TS is parsed |

---

### 8. CR distribution by specification (preliminary scan)

RAN3 CRs focus on key protocol specifications. The main target categories follow.

| Spec |
| --- |
| 38.473 (F1AP) |
| 38.423 (XnAP) |
| 38.413 (NGAP) |
| 38.455 (NRPPa) |
| 38.401 (Architecture) |
| 38.463 (E1) |
| 38.470 (F1 general) |
| Other 38.4xx |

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
    { "@id": "tdoc:R3-990001" },
    { "@id": "tdoc:R3-990002" }
  ]
}
```

### 9.2 Extended CR example

```json
{
  "@type": "CR",
  "@id": "tdoc:R3-990001",
  "tdocNumber": "R3-990001",
  "reasonForChange": "Clarify when the procedure applies.",
  "summaryOfChange": "Add the applicability condition and describe the associated information element.",
  "consequencesIfNotApproved": "Implementations may interpret the applicability condition differently.",
  "belongsToCRPack": { "@id": "tdoc:crpack/RP-990001" },
  "affectsCoreSpec": [{ "@id": "tdoc:spec/38_413" }],
  "modifiesSection": [
    { "@id": "tdoc:section/38.413-Rel-19-8.2.2" }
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
│
▼
[5] Create inverse relationships (hasCR ← belongsToCRPack, modifiedByCR ← modifiesSection).
```

---

### 11. Automatically create inverse relationships

| Forward relationship created | Inverse relationship generated |
| --- | --- |
| CR -[BELONGS_TO_CR_PACK]-> CRPack | CRPack -[HAS_CR]-> CR |
| CR -[MODIFIES_SECTION]-> Section | Section -[MODIFIED_BY_CR]-> CR |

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
| Phase-1 | CR | — | ✅ Existing |
| Phase-1 | Spec | — | ✅ Existing |
| Phase-3 | Section | — | ✅ Existing |
| **Phase-4** | **CRPack** | **[P4-V03]** | 🔶 New |
| **Phase-4** | **Extended CRs** | **[P4-V04]** | 🔶 Extend existing instances |
| **Phase-4** | **Spec (dynamic)** | **[P4-V05]** | 🔶 From cross-specification references |
| **Phase-4** | **Section (modifiesSection)** | **[P4-V06]** | 🔶 Match clausesAffected to Sections |

---

### 13. Validation rules

### 13.1 Integrity checks

| Check | Rule | Failure handling |
| --- | --- | --- |
| Duplicate CRPack IDs | crPackId must be unique | Log an error and skip |
| CRPack ID pattern | `RP-\d{6}` | Log an error |
| tsgMeeting pattern | `(TSG\s+)?RAN#\d+` | Error log |
| At least one hasCR link | Each CRPack contains at least one CR | Log an error |
| CR existence check | hasCR target exists in Phase 1 | Log an error |
| Duplicate CR reference | A CR belongs to more than one pack | Log an error (Functional violation) |
| Spec existence | Check affectsXXXSpec targets | Dynamically create missing targets |
| Section existence | Check modifiesSection targets | Log missing targets and do not create a relationship |
| CR match failure | The CR document's tdocNumber is absent from Phase 1 | Log an error |

### 13.2 Statistical checks

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] (unique) |
| CR (extended) | `R3-\d{6}` (existing) | CR documents | [P4-V04] (unique) |
| Spec (dynamic) | `\d{2}\.\d{3}(-\d+)?` | CR document cross-specification reference | [P4-V05] |
| Section (modifiesSection) | — | Parse clausesAffected | [P4-V06] |

**Additional coverage checks:**

- Extraction coverage for reasonForChange, summaryOfChange and consequencesIfNotApproved: [P4-V07] (successful extraction as a share of [P4-V01] CRs).
- Unique Section targets matched from clausesAffected: [P4-V08] (MODIFIES_SECTION targets after deduplication).

---

### 14. Summary

### 14.1 Instance generation

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] (unique) |
| CR (extended) | `R3-\d{6}` (existing) | CR documents | [P4-V04] (unique) |
| Spec (dynamic) | `\d{2}\.\d{3}(-\d+)?` | CR document cross-specification reference | [P4-V05] |
| Section (modifiesSection) | — | Parse clausesAffected | [P4-V06] |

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
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, Table |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack ([P4-V03]), extended CR ([P4-V04]), dynamic Spec ([P4-V05]), matched Section ([P4-V06])** |

---

## Phase 4 ontology design summary

| Item | Details |
| --- | --- |
| **New classes** | CRPack |
| **Extended classes** | CR (3 DPs + 5 OPs), Section (1 OP) |
| **New OPs** | 7 |
| **New DPs** | 5 |
| **CQs** | 15 |

---

## Appendix A: Baseline measurements

> This table preserves baseline measurements from the inputs used during development.
>

> For a new meeting, use the run record on that PC to check parsing, loading and validation for the selected scope. The figures below describe a past run.
>

> **Enter measured values after implementation.** Leave the table out until you have measurements rather than filling it with “not measured” rows.

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P4-V01 | Parsed CR documents | 3,038 | Unique by tdocNumber. Of 4,618 inputs, 1,516 duplicates were removed and 64 yielded no tdocNumber. Two files with RAN2 IDs belong to RAN2. A CR can occur in multiple release or pack directories. |
| P4-V02 | Cover Sheets | 603 | `*_cover.docx` under TSG, counted once per release directory (464 distinct packs). |
| P4-V03 | Unique CRPack instances | 463 | Of 475 candidates (464 with covers and 11 directory packs without covers), include those with at least one member CR (`hasCR` 1..*). A CR in two packs remains in the pack with the earlier TSG meeting decision, so 11 resubmitted packs without covers and cover pack RP-233836 ended with zero members and were not created. The 64 direct TSG RP inputs (`tsg_direct_cr`) are not WG CRs and do not create packs. All 463 have tsgMeeting. Measured in Neo4j. |
| P4-V04 | Extended CR instances | 3,038 | Every CR extended from the source document connects to exactly one CRPack, with zero in two packs. This is the CRPack-linked subset of 24,032 CR nodes in Neo4j. |
| P4-V05 | Dynamically created Specs | 11 | Cross-specification references (36.xxx, 37.xxx, etc.). |
| P4-V06 | Section matches (modifiesSection) | 10,064 | CR → Section relationships, across 2,397 CRs. Measured in Neo4j. |
| P4-V07 | reasonForChange coverage | 3,038/3,038 (100.0%) | summaryOfChange 3,037; consequences 3,028. |
| P4-V08 | Sections matched from clausesAffected | 3,972 | Unique MODIFIES_SECTION targets, equal to 3,972 in section_extensions.jsonld. Measured in Neo4j. |
