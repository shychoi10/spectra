> This document records the original design and the measurements in the appendix. The cumulative class and relationship lists reflect that design snapshot. See the [Phase-2 README](../../phase-2/README.md) for current figure and table support and this [phase's README](../README.md) for its current implementation and outputs.

# Phase 4: Extending the Ontology 101 Model for Hardware and Software Engineers, Part 2 (CR)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-4/design-spec/tdoc_ontology_specs(CR).md)

## Step 1: Define domain and scope

> Ontology 101 principle
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope."*
>

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**Content of 3GPP RAN2 Change Request (CR) documents and their impact relationships with specifications**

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

> The figures below, including the format distribution and pack directory count, describe the data available at design time. They are a historical snapshot.

| Item | Details |
| --- | --- |
| CR documents | Word format (7,507 .docx + 1,558 .doc), [P4-V01] documents (Rel-15 through Rel-19) |
| Cover Sheets | [P4-V02] Word documents (Rel-15 to Rel-19) |
| Pack directories | 621 RP directories |

### 1.5 Prerequisites

> This ontology extends Phases 1–3.
>
> - Preserve all Phase 1–3 classes, relationships and instances.
> - Add CR body information and link it to existing data.
> - Ensure all existing CQs remain answerable.

### 1.6 Characteristics of the RAN2 corpus

| Item | RAN2 | Evidence |
| --- | --- | --- |
| CR documents parsed | [P4-V01] | Appendix A |
| Cover Sheet count | [P4-V02] | Appendix A |
| **Heading styles** | **Heading 4 predominated; Heading 1 was rare** | Preliminary scan for Cover Sheet field extraction |
| Dynamically created Specs | [P4-V05] | Appendix A, Specs referenced across documents |
| Mixed .doc input | Some .doc files require conversion | Evidence for the format-handling strategy |
| CRs containing ASN.1 | Present in some CRs for 38.331 | Preliminary scan estimate for the §4.5 ASN.1 policy |
| TDoc prefix | **R2-NNNNNNN** | |

> **Initial heading-style hypothesis:** Heading 4 was the predominant style in the 30-document sample. The current parser reads labels and values from CR form tables. See Step 7 §4.1 for the implementation.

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

**Join key:** tdocNumber (e.g., `R2-2500001`)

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

See the list in §3.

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
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table |
| Phase-3 | Section, TSTable, TSFigure |

> The original RAN2 Phase-2 list excluded Summary, SessionNotes, Figure, and Chart. See the [Phase-2 README](../../phase-2/README.md) for later Figure support.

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
| crCategory | Enum | Category (F/A/B/C/D/E) |
| clausesAffected | String | Affected Sections |
| tsgCRPack | String | TSG CR pack number |
| crRevision | String | Revision number of the CR (see the Phase-1 §5.1 snapshot for the RAN2 distribution) |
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
| **Phase-4 extensions** | CR (additional data and object properties, see Step 5), Section (one additional object property) |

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
│                    RAN2 CR Document Ontology (Phase-4)          │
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

> This cumulative list reflects the design that excluded Summary, SessionNotes, Figure, and Chart. See the [Phase-2 README](../../phase-2/README.md) for current Figure support.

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
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table |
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

(See the table above for the new object properties.)

---

### 7. All data properties added in Phase 4

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | reasonForChange | CR | String | Change rationale |
| 2 | summaryOfChange | CR | String | Change summary |
| 3 | consequencesIfNotApproved | CR | String | Impact if the CR is not approved |
| 4 | crPackId | CRPack | String | Pack identifier |
| 5 | tsgMeeting | CRPack | String | TSG meeting |

(See the table above for the new data properties.)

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

**All CQs in §3 are answerable in this design.** ✅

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
| modifiesSection | CR | Section | 0..* | ❌ | modifiedByCR | CRs without clausesAffected have zero. See [P4-V08] for the number of CRs with a match. |

---

### 4. CRPack Data Property Facet

| Property | Type | Cardinality | Required | Rationale |
| --- | --- | --- | --- | --- |
| crPackId | String | 1 | Yes | Primary key, pattern: `RP-\d{6}` |
| tsgMeeting | String | 0..1 | ❌ | Packs without a Cover Sheet have no tsgMeeting. See [P4-V09] for extraction coverage. |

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
| specNumber | ✅ | Specification number (e.g., "38.331") |
| specTitle | No | Specification title (look it up if possible) |

**Example**

- A CR references "38.331". If it is absent from Phase-1, create the Spec instance with specNumber="38.331".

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

- Select CR documents in the 621 RP directories.
- Create CRPack instances from Cover Sheets and extend the CR document metadata.

**Exclude files that are only CR pack covers:**

- Exclude standalone CR pack covers matching `RP-XXXXXX.docx` from individual CR parsing.
- This prevents mistaking an R2 number cited in a CR Pack Cover Sheet for the tdocNumber of the individual CR.
- This is separate from the `_cover.docx` exclusion.

---

### 3. ID generation

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |
| CR | tdocNumber (existing Phase-1 property) | `R2-\d{7}` | R2-2500001 |
| Spec | specNumber (existing Phase-1 property) | `\d{2}\.\d{3}` | 38.331 |

---

### 4. RAN2 CR document parsing rules

### 4.1 Heading style mapping

> **Heading styles in RAN2:** `Heading 4` predominated. Heading 1 was rare or not used. The design initially planned to extract Cover Sheet fields from `Heading 4`. See the appendix for frequency information.

| Heading style | Observed RAN2 frequency | Expected role |
| --- | --- | --- |
| Heading 4 | Most frequent | CR Cover Sheet field title (Reason for change, Summary, etc.) |
| Heading 3 | Frequent | Parent section delimiter |
| Heading 5 | Frequent | Subordinate field |
| Heading 2 | Occasional | Main title |
| Heading 1 | Rare | Top-level heading |
| H6, Heading 6, Heading 8 | Rare | Other |
| Header | Rare | Header |

**Parsing approach:**

1. Treat text styled `Heading 4` in the CR document as a field label.
2. Match labels such as "Reason for change", "Summary of change" and "Consequences if not approved".
3. Read the text following that heading until the next heading as the field value.

> This mapping came from a preliminary scan of 30 documents. It required validation on a larger set before implementation.
>
> **Current implementation:** `scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/02_parse_cr_documents.py` reads values from CR form rows labeled `reason for change`, `summary of change`, `consequences if not approved`, and `clauses affected`, rather than from `Heading 4` paragraphs. See `labelled_value` and `form_fields` in `scripts/tsg/RAN/formal/common/cr_form.py`.

### 4.2 Extract the TDoc number

| Pattern | Regular expression | Example |
| --- | --- | --- |
| RAN2 TDoc | `R2-\d{7}` | R2-2500001 |

### 4.3 Parse Other Specs Affected

```
Other specs affected:  Other core specifications  →  [List of Specs]
                       Test specifications        →  [List of Specs]
                       O&M Specifications         →  [List of Specs]
```

Extract a specNumber matching `\d{2}\.\d{3}` from the text after each arrow.

### 4.4 Create modifiesSection relationships

**Inputs**
- `clauses_affected` in `cr_documents.json`, taken from the CR form: "5.1.3.2, 7.4".
- `spec_number` in the same record, read from the filename and form and checked against the TSG CR sheet: 38.331.

**Processing**
1. Use the shared `cr_clause.clause_candidates` helper to obtain clause-number candidates. Select the first resolvable Section within each candidate group.
2. Match each sectionNumber to the Phase-3 release-keyed Section `{specNumber}-Rel-{N}-{sectionNumber}` for the CR's target release. If unavailable, use the latest release no later than the target, or the latest release that contains that section. With no target release, use the latest. Skip sections that cannot be found in any release.
3. Match the candidate to a Phase 3 Section instance.
4. If a match exists, create a modifiesSection relationship.

### 4.5 CRs with ASN.1

Some 38.331 CRs contain ASN.1 (see Appendix A for coverage). The parser extracts ordinary CR metadata such as reasonForChange. As in Phase-3, the graph stores metadata rather than the ASN.1 code body.

### 4.6 Handling .doc inputs

> The document captures the counts and ratios below as a snapshot of the design-time dataset.

The parser uses version-converted .docx files in `derived/` for 1,558 .doc files (17%). Confirm conversion before parsing.

---

### 5. Generate CRPack instances

**Source:** Cover Sheet (.docx)

| Property | Source location | Transformation |
| --- | --- | --- |
| crPackId | Document title or body | Extract the `RP-\d{6}` pattern |
| tsgMeeting | Body text "for TSG RAN#XXX" | Extract the `(TSG\s+)?RAN#\d+` pattern |

**Extract the CR list**
1. Extract the `R2-\d{7}` pattern from the Cover Sheet table.
2. Match to Phase-1 CR instances.
3. Create the hasCR relationships.

---

### 6. Extend CR instances

### 6.1 Use existing instances

- Add properties to [P4-V04] Phase-1 CR instances, deduplicated by tdocNumber.
- **Extend existing instances** instead of creating new ones in this design.

### 6.2 Match CR documents to Phase 1 CRs

1. Extract tdocNumber from the "Tdoc #" field or document header.
2. Pattern: `R2-\d{7}`
3. Match Phase 1 CR instances by tdocNumber.
4. Log an error if the document does not match a CR.

> **Current implementation:** The loader (`scripts/tsg/RAN/formal/RAN2/phase-4/neo4j/01_load_cr_ontology.py`) uses `MERGE (c:CR {tdocNumber})` to create CR nodes absent from Phase-1 and marks them with `_createdBy = 'phase-4-backfill'`. The historical rule above logged an error instead.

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
| modifiesSection → Section | clauses_affected, spec_number, and release from the parsed CR | See §4.4 |

---

### 7. Dynamically create Spec instances

### 7.1 When needed

A CR's "Other Specs Affected" fields reference a specification absent from the Phase 1 Spec instances.

### 7.2 Generation rules

| Property | Value |
| --- | --- |
| specNumber | Extracted specification number (e.g., "38.331") |
| specVersion | null (no version available) |

### 7.3 Limits of dynamically created Specs

| Item | Details |
| --- | --- |
| hasSection relationships | **None** (no links to Phase 3 Sections) |
| Purpose | Reference target for cross-specification impact analysis (CQ2) |
| Later extension | Add Section links when that TS is parsed |

---

### 8. CR distribution by specification

> CRs span many specifications, with some RRC and PDCP specifications accounting for a large share. This design does not maintain detailed counts or ratios. See [P4-V05] for the number of dynamically created Specs. To count CRs per specification, query the current parser outputs.

---

### 9. Example instances

### 9.1 CRPack example

```json
{
  "@type": "CRPack",
  "@id": "tdoc:crpack/RP-250233",
  "crPackId": "RP-250233",
  "tsgMeeting": "TSG RAN#107",
  "hasCR": [
    { "@id": "tdoc:R2-2500001" },
    { "@id": "tdoc:R2-2500002" }
  ]
}
```

### 9.2 Extended CR example

```json
{
  "@type": "CR",
  "@id": "tdoc:R2-2509337",
  "tdocNumber": "R2-2509337",
  "reasonForChange": "The current specification does not clearly define the UE behavior for RRC connection setup.",
  "summaryOfChange": "Add clarification for UE processing when multiple configurations are received.",
  "consequencesIfNotApproved": "Ambiguity in UE implementation.",
  "belongsToCRPack": { "@id": "tdoc:crpack/RP-250233" },
  "affectsCoreSpec": [{ "@id": "tdoc:spec/38_321" }],
  "modifiesSection": [
    { "@id": "tdoc:section/38.331-Rel-19-5.3.5" }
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
| CR (extended) | `R2-\d{7}` (existing) | CR document | [P4-V04] (unique) |
| Spec (dynamic) | `\d{2}\.\d{3}` | Cross-specification reference in a CR document | [P4-V05] |
| Section (modifiesSection) | — | Parse clausesAffected | [P4-V06] |

---

### 14. Summary

### 14.1 Instance generation

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] (unique) |
| CR (extended) | `R2-\d{7}` (existing) | CR document | [P4-V04] (unique) |
| Spec (dynamic) | `\d{2}\.\d{3}` | Cross-specification reference in a CR document | [P4-V05] |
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
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack ([P4-V03]), extended CR ([P4-V04]), dynamic Spec ([P4-V05]), matched Section ([P4-V06])** |

---

## Phase 4 ontology design summary

| Item | Details |
| --- | --- |
| **New classes** | CRPack |
| **Extended classes** | CR (see Step 5), Section (added modifiedByCR) |
| **New object properties** | See Step 5 §6 |
| **New data properties** | See Step 5 §7 |
| **CQs** | See Step 1 §3 |

---

## Appendix A: Baseline measurements

> This table records the baseline counts for the design.
>

> Update this table when recording measurements for newly added meetings.
>

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P4-V01 | CR documents parsed | 5,939 | Distinct tdocNumber |
| P4-V02 | Cover Sheet count | 805 | `*_cover.docx` files in `derived`: 105 native and 700 converted from `.doc`. Two converted files are covers of packs in the RAN3 slot that contain a RAN2 CR. The count covers 603 distinct packs. |
| P4-V03 | Unique CRPack instances | 602 | Of 603 candidate packs with covers, 602 contain at least one CR (`hasCR` 1..*), measured in Neo4j. |
| P4-V04 | Unique extended CR instances | 5,939 | CRs with extended properties from a CR document, measured in Neo4j. The `BELONGS_TO_CR_PACK` count is also 5,939. `R2-1813223` appears only on the cover, not in that pack's rows of the CR sheet, so it is not attached to the pack. |
| P4-V05 | Dynamically created Specs | 42 | Cross-specification references. All 42 records in `spec_dynamic.jsonld` exist in the graph. Reconciliation deletes dynamic Specs whose numbers are no longer extracted, such as `38.101-01`. |
| P4-V06 | Section matches (modifiesSection) | 12,732 | CR-to-Section relationship count, measured in Neo4j |
| P4-V07 | reasonForChange coverage | 5,939/5,939 (100%) | Phase-1-matched CRs with extended properties and reasonForChange, measured in Neo4j |
| P4-V08 | CRs with a clausesAffected match | 4,580 | CRs with MODIFIES_SECTION, measured in Neo4j |
| P4-V09 | tsgMeeting extraction coverage | 602/602 (100%) | Every CRPack had tsgMeeting, measured in Neo4j |
