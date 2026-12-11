# Phase 4: Extending the Ontology 101 Model for Hardware and Software Engineers, Part 2 (CR)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-4/design-spec/tdoc_ontology_specs(CR).md)

Examples of body text, context and equations use placeholders or synthetic values to show the field structure. Each user generates the actual source and parsed output locally. Historical build counts refer to the scope recorded in the relevant section.

This document records the original ontology design and baseline build figures. See the [Phase-4 README](../README.md) and the individual Step documents for current input, parsing, generation, and loading procedures. The example instances illustrate how properties are organized.

## Step 1: Define domain and scope

> Application of the method: Define the domain, purpose, competency questions, users, and maintainers first.

Reference method: [Ontology Development 101 (Noy and McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). The design below applies this method to the product's data model.

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**Content of 3GPP RAN1 Change Requests (CRs) and their impact on other specifications**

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
| CR documents | Word format, [P4-V01] documents (scope in Appendix A) |
| Cover Sheets | Word format, [P4-V02] documents (scope in Appendix A) |
| Pack directories | Covers both packs with and without a Cover Sheet. See Appendix A for file and distinct pack counts. |

### 1.5 Prerequisites

> This ontology extends Phases 1–3.
>
> - Preserve all Phase 1–3 classes, relationships and instances.
> - Add CR body information and link it to existing data.
> - Ensure all existing CQs remain answerable.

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

### 2.3 Graph database and vector database responsibilities

| Graph DB (Phase-4) | Vector DB |
| --- | --- |
| CR metadata (reasonForChange, summaryOfChange, consequencesIfNotApproved) | Tracked changes |
| CRPack structure (ID, TSG meeting and CR list) | Technical table cell data |
| Cross-specification impacts |  |
| CR-to-Section links |  |

**Join key:** tdocNumber (e.g., `R1-2500001`)

**Why these values belong in the graph database:**

- reasonForChange, summaryOfChange, and consequencesIfNotApproved are short metadata fields of one to five sentences.
- CQ answers use these properties directly through Text-to-Cypher queries.
- They serve the same role as sectionTitle in Phase 3.

---

### 3. Competency Questions

### CQ1: Analyze CR rationale

| # | Question |
| --- | --- |
| 1-1 | Why is the change in a specific CR necessary? |
| 1-2 | What changes does a specific CR propose? |
| 1-3 | What happens if a specific CR is not approved? |

### CQ2: Analyze cross-specification effects

| # | Question |
| --- | --- |
| 2-1 | Which other specifications does a specific CR affect? |
| 2-2 | Which other specifications are most frequently affected by CRs modifying a given specification? |
| 2-3 | Which CRs name a specific specification as an affected Core, Test, or O&M specification? |
| 2-4 | Which N CRs affect the most other specifications? |

### CQ3: Analyze CR packs

| # | Question |
| --- | --- |
| 3-1 | Which CRs are in a specific CR Pack, and what changes does each propose? |
| 3-2 | In which CR Packs were the CRs for a specific Work Item submitted? |
| 3-3 | Which CR Packs were submitted at a specific TSG meeting, and how many CRs does each contain? |

### CQ4: Trace links across Phases 1–3

| # | Question |
| --- | --- |
| 4-1 | What are the reasons given by CRs that change a specific TS Section? |
| 4-2 | Why were the changes proposed in the CRs approved by a specific Resolution, and what did they change? |
| 4-3 | Which Sections were changed by CRs for a specific Work Item, and why? |
| 4-4 | What patterns appear in CRs with cross-specification impacts submitted by a specific company? |
| 4-5 | What changes were agreed in CRs at a specific meeting? |

**Approval in CQ4-2 and CQ4-5:** These questions require a disposition per target CR. `REFERENCES` only records a document citation. Current approval queries traverse `HAS_DISPOSITION` to a `DecisionDisposition` with `dispositionCode=agreed` and `evidenceStatus=source_verified`, then follow `DISPOSITION_TARGET`. The [shared disposition contract](../../../../../build/standards/decision_disposition_contract.md) defines the decision, target document and revision, disposition, applicable scope, and source passage. A source example in which one Agreement referenced both an agreed and a withdrawn CR was used to check the distinction between targets. The measurements and evidence were recorded locally in `logs/common/verification/ontology-system-review/approval_reference_counterexamples.json`, which is generated after the run and excluded from distribution.

---

### 4. CQ result rules

### 4.1 Default Sort Order

| CQ group | Primary sort | Secondary sort |
| --- | --- | --- |
| CQ1. Reasons for changes | N/A (single lookup) | N/A |
| CQ2. Cross-specification impact | Affected specification count DESC | Specification number ASC |
| CQ3. CR Packs | TSG meeting DESC | CR count DESC |
| CQ4. Links across Phases 1–3 | Meeting number DESC | CR number ASC |

**CQ1 looks up the properties of one CR and therefore has no ordering rule.**

### 4.2 Default Result Limit

| CQ type | Default | CQs |
| --- | --- | --- |
| Single lookup | 1 | CQ1 |
| List query | 10 | CQ2-1, 2-3, CQ3, CQ4 |
| Top-N query | 10 | CQ2-4 |
| Full result | All | CQ2-2 |

---

### 5. CQ summary

| CQ group | Main purpose |
| --- | --- |
| CQ1. Reasons for changes | Information from the CR body |
| CQ2. Cross-specification impact | Dependencies between specifications |
| CQ3. CR Packs | Structure of the CR packs |
| CQ4. Links across Phases 1–3 | End-to-end connections |

---

## Step 2: Consider reusing existing ontologies

> Application of the method: Identify which concepts to reuse and where to extend the existing ontology.

---

### 1. Review Candidates for Reuse

### 1.1 Premise

> Phase-4 extends the Phase-1 through Phase-3 ontology.
>
> - Retain all prior classes, relationships, and instances.
> - Add information from the CR body and connect it to existing data.
> - Preserve coverage of existing CQs.

### 1.2 Ontology from Phases 1–3

| Phase | Domain |
| --- | --- |
| Phase-1 | TDoc metadata |
| Phase-2 | Final Report Resolution/Role |
| Phase-3 | TS document structure |

### 1.3 External Standard Ontologies

| Ontology | Existing use |
| --- | --- |
| Dublin Core | Document metadata |
| FOAF | Organizations and people |

---

### 2. Class Use by CQ

### 2.1 Classes required by each CQ group

| CQ | Required classes | Origin |
| --- | --- | --- |
| CQ1 (reasons for changes) | **CR** | Phase-1 |
| CQ2 (cross-specification impact) | **CR**, **Spec** | Phase-1 |
| CQ3 (CR Pack) | **CR**, WorkItem | Phase-1 |
|  | **CRPack** | New in Phase-4 |
| CQ4 (links across Phases 1–3) | **CR**, Spec, Company, WorkItem, Meeting | Phase-1 |
|  | **Resolution** | Phase-2 |
|  | **Section** | Phase-3 |

### 2.2 Phase-1 classes

| Class | Use in Phase-4 CQs | Reuse |
| --- | --- | --- |
| **CR** | ✅ CQ1, CQ2, CQ3, and CQ4 | **Main class to extend** |
| **Spec** | ✅ CQ2, CQ4 | ✅ Required |
| **Company** | ✅ CQ4-4 | ✅ Required |
| **WorkItem** | ✅ CQ3-2, CQ4-3 | ✅ Required |
| **Meeting** | ✅ CQ4-5 | ✅ Required |
| Tdoc | ⚪ Parent class of CR | Retained |
| LS | ⚪ | Retained |
| Contact | ⚪ | Retained |
| WorkingGroup | ⚪ | Retained |
| AgendaItem | ⚪ | Retained |
| Release | ⚪ | Retained |

### 2.3 Phase-2 classes

| Class | Use in Phase-4 CQs | Reuse |
| --- | --- | --- |
| **Resolution** | ✅ CQ4-2, CQ4-5 | ✅ Required |
| Agreement | ⚪ Subclass of Resolution | Retained |
| Conclusion | ⚪ | Retained |
| WorkingAssumption | ⚪ | Retained |
| Summary | ⚪ | Retained |
| SessionNotes | ⚪ | Retained |
| Figure | ⚪ | Retained |
| Table | ⚪ | Retained |
| Chart | ⚪ | Retained |

### 2.4 Phase-3 classes

| Class | Use in Phase-4 CQs | Reuse |
| --- | --- | --- |
| **Section** | ✅ CQ4-1, CQ4-3 | ✅ Required |
| TSTable | ⚪ | Retained |
| TSFigure | ⚪ | Retained |

---

### 3. Relationship Use by CQ

### 3.1 Phase 1 Relationships

| Relationship | Domain → Range | Use in Phase-4 CQs |
| --- | --- | --- |
| **modifies** | CR → Spec | ✅ CQ2, CQ4 |
| **submittedBy** | Tdoc → Company | ✅ CQ4-4 |
| **relatedTo** | Tdoc → WorkItem | ✅ CQ3-2, CQ4-3 |
| **presentedAt** | Tdoc → Meeting | ✅ CQ4-5 |
| isRevisionOf | Tdoc → Tdoc | ⚪ |
| revisedTo | Tdoc → Tdoc | ⚪ |
| targetRelease | Tdoc → Release | ⚪ |
| belongsTo | Tdoc → AgendaItem | ⚪ |
| hasContact | Tdoc → Contact | ⚪ |
| sentTo | LS → WorkingGroup | ⚪ |
| ccTo | LS → WorkingGroup | ⚪ |
| originalLS | LS → Tdoc | ⚪ |
| originatedFrom | LS → WorkingGroup | ⚪ |
| replyTo | Tdoc → Tdoc | ⚪ |
| replyIn | Tdoc → Tdoc | ⚪ |

### 3.2 Phase 2 Relationships

| Relationship | Domain → Range | Use in Phase-4 CQs |
| --- | --- | --- |
| **references** | Resolution → Tdoc | ✅ Document citation path for CQ4-2 and CQ4-5 |
| **madeAt** | Resolution → Meeting | ✅ CQ4-5 |
| resolutionBelongsTo | Resolution → AgendaItem | ⚪ |
| hasResolutions | AgendaItem → Resolution | ⚪ |
| promotedTo | WorkingAssumption → Agreement | ⚪ |
| moderatedBy | Summary → Company | ⚪ |
| chairedBy | SessionNotes → Company | ⚪ |
| hasFigure | Resolution → Figure | ⚪ |
| hasTable | Resolution → Table | ⚪ |
| hasChart | Resolution → Chart | ⚪ |
| containedIn | Figure/Table/Chart → Meeting | ⚪ |

### 3.3 Phase 3 Relationships

| Relationship | Domain → Range | Use in Phase-4 CQs |
| --- | --- | --- |
| **belongsToSpec** | Section → Spec | ✅ CQ4-1, CQ4-3 |
| hasSection | Spec → Section | ⚪ |
| hasSubSection | Section → Section | ⚪ |
| parentSection | Section → Section | ⚪ |
| referencesSection | Section → Section | ⚪ |
| referencedBySection | Section → Section | ⚪ |
| containsTable | Section → TSTable | ⚪ |
| containsFigure | Section → TSFigure | ⚪ |
| tableInSection | TSTable → Section | ⚪ |
| figureInSection | TSFigure → Section | ⚪ |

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
| crRevision | String | CR revision number |
| affectsUICC | Boolean | Impact on UICC |
| affectsME | Boolean | Impact on ME |
| affectsRAN | Boolean | Impact on RAN |
| affectsCN | Boolean | Impact on CN |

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
| Data source | Cover Sheets and Phase 1 CR.tsgCRPack |
| Related CQs | All CQ3 questions |

**Proposed relationships:**

| Property | Kind | Range or type | Description |
| --- | --- | --- | --- |
| hasCR | Object | CR | CR contained in the pack |
| tsgMeeting | Data | String | TSG meeting at which the pack was submitted (e.g., "RAN#103") |

---

### 6. Reuse of external ontologies

| Ontology | Phase-4 need | Decision |
| --- | --- | --- |
| Dublin Core | Continue existing use | ✅ Retain |
| FOAF | Continue existing use | ✅ Retain |
| Additional ontology | No new requirement | ❌ |

---

### 7. Summary

### 7.1 Reused classes

| Origin | Classes | Purpose |
| --- | --- | --- |
| Phase-1 | CR, Spec, Company, WorkItem, Meeting | Used directly by CQs |
| Phase-2 | Resolution | Links to CQ4 |
| Phase-3 | Section | Links to CQ4 |
| **New in Phase-4** | **CRPack** | CQ3 |

### 7.2 Reused relationships

| Origin | Relationships |
| --- | --- |
| Phase-1 | modifies, submittedBy, relatedTo, presentedAt |
| Phase-2 | references, madeAt |
| Phase-3 | belongsToSpec |

### 7.3 New Phase-4 class

| Class | Proposed relationships |
| --- | --- |
| CRPack | hasCR (OP), tsgMeeting (DP) |

---

## Step 3: List important terms

> Application of the method: Gather concepts and terms, then distinguish candidate classes from candidate properties.

---

### 1. Purpose of Step 3

- List domain nouns and verbs.
- Record them as candidates before classifying them as classes or properties.
- Verify that the information can be extracted from CR documents.

---

### 2. Data sources

| Item | Details |
| --- | --- |
| CR documents | [P4-V01] files (Word format, scope in Appendix A) |
| Pack directories | Packs with and without covers. See Appendix A for file and distinct pack counts. |

---

### 3. Candidate terms

### 3.1 Terms for CR body content

| Term | Description | Data source | Related CQ |
| --- | --- | --- | --- |
| **reasonForChange** | Why the change is needed | "Reason for change" field in the CR | CQ1-1, CQ4-1, CQ4-2, CQ4-3 |
| **summaryOfChange** | Summary of proposed changes | "Summary of change" field in the CR | CQ1-2, CQ3-1, CQ4-2, CQ4-5 |
| **consequencesIfNotApproved** | Effects if the change is not approved | CR document field "Consequences if not approved" | CQ1-3 |

### 3.2 Cross-specification impact terms

| Term | Description | Data source | Related CQ |
| --- | --- | --- | --- |
| **affectsCoreSpec** | Core specification affected by the CR | CR document field "Other specs affected: Core Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectsTestSpec** | Test specification affected by the CR | CR document field "Other specs affected: Test Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectsOMSpec** | O&M specification affected by the CR | CR document field "Other specs affected: O&M Specifications" | CQ2-1, CQ2-2, CQ2-4, CQ4-4 |
| **affectedByCR** | CRs that affect a given Spec | Inverse of the previous relationship | CQ2-3 |

### 3.3 Links between CRs and Sections

| Term | Description | Data source | Related CQs |
| --- | --- | --- | --- |
| **modifiesSection** | Section modified by a CR | "Clauses affected" field in the CR | CQ4-3 |
| **modifiedByCR** | CRs modifying a given Section | Inverse of the previous relationship | CQ4-1 |

### 3.4 CR Pack terms

| Term | Description | Data source | Related CQs |
| --- | --- | --- | --- |
| **CRPack** | Group of CRs submitted to TSG | Cover Sheet | All CQ3 questions |
| **crPackId** | Unique CR Pack identifier | Cover Sheet (e.g., "RP-250233") | All CQ3 questions |
| **tsgMeeting** | TSG meeting at which the pack was submitted | Cover Sheet | CQ3-3 |
| **hasCR** | CR contained in the pack | CR list on the Cover Sheet | CQ3-1 |
| **belongsToCRPack** | Pack to which a CR belongs | Inverse of hasCR | CQ3-2 |

### 3.5 Existing links reused from Phases 1–3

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

### 4. Terms required by each CQ group

### CQ1: Reasons for changes

| CQ | Required terms |
| --- | --- |
| 1-1 | reasonForChange |
| 1-2 | summaryOfChange |
| 1-3 | consequencesIfNotApproved |

### CQ2: Cross-specification impact

| CQ | Required terms |
| --- | --- |
| 2-1 | affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| 2-2 | modifies, affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| 2-3 | affectedByCR |
| 2-4 | affectsCoreSpec, affectsTestSpec, affectsOMSpec |

### CQ3: CR Packs

| CQ | Required terms |
| --- | --- |
| 3-1 | CRPack, hasCR, summaryOfChange |
| 3-2 | CRPack, belongsToCRPack, relatedTo |
| 3-3 | CRPack, crPackId, tsgMeeting, hasCR |

### CQ4: Links across Phases 1–3

| CQ | Required terms |
| --- | --- |
| 4-1 | modifiedByCR, reasonForChange, belongsToSpec |
| 4-2 | references, reasonForChange, summaryOfChange. Check the source_verified, agreed disposition and source evidence for each target. |
| 4-3 | relatedTo, modifiesSection, reasonForChange |
| 4-4 | submittedBy, affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| 4-5 | madeAt, references, summaryOfChange. Check the source_verified, agreed disposition and source evidence for each target. |

---

### 5. Summary

### 5.1 Term list

| Category | Terms |
| --- | --- |
| **Candidate class** | CRPack |
| **CR body properties** | reasonForChange, summaryOfChange, consequencesIfNotApproved |
| **Relationships across specifications** | affectsCoreSpec, affectsTestSpec, affectsOMSpec, affectedByCR |
| **CR–Section relationships** | modifiesSection, modifiedByCR |
| **CRPack properties** | crPackId, tsgMeeting |
| **CRPack relationships** | hasCR, belongsToCRPack |
| **Reused from Phases 1–3** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

### 5.2 New and reused terms

| Category | Terms |
| --- | --- |
| **New in Phase 4** | CRPack, reasonForChange, summaryOfChange, consequencesIfNotApproved, affectsCoreSpec, affectsTestSpec, affectsOMSpec, affectedByCR, modifiesSection, modifiedByCR, crPackId, tsgMeeting, hasCR, belongsToCRPack |
| **Reused from Phases 1–3** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

### 5.3 Validation

| Check | Result |
| --- | --- |
| Do all terms fall within the Step 1 scope? | ✅ |
| Is every term required to answer the CQs? | ✅ |
| Can these values be extracted from CR documents or Cover Sheets? | ✅ |
| Are these terms consistent with the decisions in Step 2? | ✅ |
| Does the list include inverse relationships? | ✅ |

---

## Step 4: Define classes and hierarchies

> Application of the method: Define classes and inheritance, and check that each child belongs under its parent.
> Application of the method: Subclasses inherit parent characteristics and are distinguished by additional properties or value constraints.

---

### 1. Purpose of Step 4

- Select classes from the terms listed in Step 3.
- Use inheritance (is-a relationships) to define the hierarchy.
- Define properties in Step 5.

---

### 2. Class selection criteria

| Question | Classification |
| --- | --- |
| Can it have multiple instances? | ✅ Class |
| Does it exist independently? | ✅ Class |
| Is it an attribute or value of another object? | ❌ Property |

---

### 3. Class selection from Step 3 terms

### 3.1 Candidate classes

| Term | Multiple instances? | Independent object? | Classification |
| --- | --- | --- | --- |
| **CRPack** | ✅ Multiple packs exist | ✅ Independent of a CR | ✅ Class |

### 3.2 Terms representing properties

| Term | Classification | Representation |
| --- | --- | --- |
| reasonForChange | ❌ | Step 5 Data Property |
| summaryOfChange | ❌ | Step 5 Data Property |
| consequencesIfNotApproved | ❌ | Step 5 Data Property |
| crPackId | ❌ | Step 5 Data Property |
| tsgMeeting | ❌ | Step 5 Data Property |

### 3.3 Terms representing relationships

| Term | Classification | Representation |
| --- | --- | --- |
| affectsCoreSpec, affectsTestSpec, affectsOMSpec | ❌ | Step 5 Object Property |
| affectedByCR | ❌ | Step 5 Object Property (Inverse) |
| modifiesSection | ❌ | Step 5 Object Property |
| modifiedByCR | ❌ | Step 5 Object Property (Inverse) |
| hasCR | ❌ | Step 5 Object Property |
| belongsToCRPack | ❌ | Step 5 Object Property (Inverse) |

---

### 4. New Phase-4 class

### 4.1 CRPack

| Item | Description |
| --- | --- |
| Definition | Group of CRs submitted to a TSG meeting |
| Superclass | None (standalone) |
| Subclasses | None |
| Data source | Cover Sheets and Phase 1 CR.tsgCRPack |

---

### 5. Extension of the existing CR class

### 5.1 CR class extension

| Item | Details |
| --- | --- |
| Definition | Phase-1: Change Request (subclass of Tdoc) |
| Phase-4 change | The class hierarchy stays the same |

**Extensions:**

| Aspect | Change |
| --- | --- |
| Inheritance | Remains a subclass of Tdoc |
| Data Property | reasonForChange, summaryOfChange, consequencesIfNotApproved |
| Object Property | belongsToCRPack, affectsCoreSpec, affectsTestSpec, affectsOMSpec, modifiesSection |

**Rationale:**

- CR body fields are **additional properties**, not separate classes.
- All CRs share this structure, so subclasses are unnecessary.
- Optional property values are expressed through cardinality (0..1).

---

### 6. Review of the class hierarchy

### 6.1 Do we need CRPack subclasses?

| Criterion | Decision |
| --- | --- |
| A subtype with additional properties? | ❌ None |
| Different constraints? | ❌ None |
| Different relationships? | ❌ None |

**Conclusion:** CRPack does not need subclasses.

### 6.2 Do we need CR subclasses? (Revisited)

Phase 1 defines CR as a subclass of Tdoc.

Does Phase-4 require subclasses of CR?

| Candidate | Additional properties? | Different relationships? | Decision |
| --- | --- | --- | --- |
| CR with cross-specification effects | ❌ Same properties | ❌ | Not needed |
| CR without cross-specification effects | ❌ Same properties | ❌ | Not needed |

**Conclusion:** CR does not need subclasses. The presence of a property value distinguishes the cases.

---

### 7. Full class hierarchy

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN1 CR Document Ontology (Phase-4)          │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  [Existing Phase-1 classes, retained]                           │
│                                                                 │
│  Tdoc                                                           │
│  ├── CR ◄───────────── Properties extended in Phase-4            │
│  └── LS                                                         │
│                                                                 │
│  Meeting    Company    WorkItem    Release    Spec              │
│  Contact    AgendaItem WorkingGroup                             │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Existing Phase-2 classes, retained]                           │
│                                                                 │
│  Resolution                                                     │
│  ├── Agreement                                                  │
│  ├── Conclusion                                                 │
│  └── WorkingAssumption                                          │
│                                                                 │
│  Summary    SessionNotes    Figure    Table    Chart            │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [Existing Phase-3 classes, retained]                           │
│                                                                 │
│  Section    TSTable    TSFigure                                 │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤
│  [New in Phase 4]                                              │
│                                                                 │
│  CRPack ⭐                                                     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

⭐ = New class in Phase-4

---

### 8. Summary

### 8.1 New Phase-4 class

| Class | Inheritance | Description |
| --- | --- | --- |
| CRPack | None (standalone) | Group of CRs submitted to a TSG |

### 8.2 Extended class

| Class | Extension |
| --- | --- |
| CR | See Step 5 for added datatype and object properties |

### 8.3 Terms not modeled as classes

| Term | Reason | Representation |
| --- | --- | --- |
| reasonForChange, summaryOfChange, consequencesIfNotApproved | Property values | Step 5 datatype properties |
| crPackId, tsgMeeting | Property values | Step 5 datatype properties |
| affectsCoreSpec and related terms | Relationships | Step 5 object properties |
| modifiesSection, modifiedByCR | Relationships | Step 5 object properties |
| hasCR, belongsToCRPack | Relationships | Step 5 object properties |

### 8.4 Cumulative class list

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, SessionNotes, Figure, Table, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack** |

---

## Step 5: Define properties (slots)

> Application of the method: Define class characteristics and relationships to other entities as properties.
> Application of the method: Attach each property to the most general class that shares the characteristic.

---

### 1. Purpose of Step 5

- Define properties (slots) for the classes selected in Step 4.
- **Data property**: A value of an instance (String, Integer, Boolean, etc.).
- **Object property**: A relationship between instances.
- **Inverse property**: The reverse of a relationship.
- Set constraints such as cardinality in Step 6.

---

### 2. Types of properties

| Type | Description | Example |
| --- | --- | --- |
| **Data Property** | Attribute value of an object | reasonForChange, crPackId |
| **Object Property** | Link to another object | affectsCoreSpec, hasCR |
| **Inverse Property** | Reverse relationship | hasCR ↔ belongsToCRPack |

---

### 3. Extended CR properties

### 3.1 New data properties

| Property | Type | Description | Data source |
| --- | --- | --- | --- |
| reasonForChange | String | Reason for the change | "Reason for change" field in the CR document |
| summaryOfChange | String | Change summary | "Summary of change" field in the CR document |
| consequencesIfNotApproved | String | Impact if the CR is not approved | "Consequences if not approved" field in the CR document |

### 3.2 New object properties

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| belongsToCRPack | CRPack | hasCR | Pack containing this CR |
| affectsCoreSpec | Spec | - | Core Spec affected by a CR |
| affectsTestSpec | Spec | - | Test Spec affected by a CR |
| affectsOMSpec | Spec | - | O&M Spec affected by a CR |
| modifiesSection | Section | modifiedByCR | Section changed by the CR (structured from clausesAffected) |

*For CQ2-3, query affectsCoreSpec, affectsTestSpec, and affectsOMSpec in reverse without separate inverse properties (see §8).*

---

### 4. CRPack properties

### 4.1 Data Property

| Property | Type | Description | Data source |
| --- | --- | --- | --- |
| crPackId | String | Unique CR pack identifier | Cover Sheet (e.g., "RP-250233") |
| tsgMeeting | String | TSG meeting to which the pack was submitted | Cover Sheet (e.g., "RAN#103") |

### 4.2 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasCR | CR | belongsToCRPack | CRs in the pack |

---

### 5. New inverse relationships for existing classes

### 5.1 Inverse relationship for Section (Phase-3)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| modifiedByCR | CR | modifiesSection | CRs that modify this Section |

---

### 6. modifiesSection and clausesAffected

| Property | Type | Origin | Purpose |
| --- | --- | --- | --- |
| clausesAffected | String | Phase 1 CR | Preserve source metadata (e.g. "5.1.3.2, 7.4") |
| modifiesSection | Object Property | Phase 4 extension | Structured link to a Section node |

**How it works**

- Retain Phase-1 `clausesAffected` as metadata from the TDoc List.
- Phase-4 parses `clauses_affected` from the CR form to create `modifiesSection`.
- Resolve links using the target specification and release on the CR form and the Phase-3 section index. Preserve the existing Phase-1 property.

---

### 7. New Phase-4 object properties

| # | Property | Domain | Range | Inverse | Description |
| --- | --- | --- | --- | --- | --- |
| 1 | belongsToCRPack | CR | CRPack | hasCR | Pack containing the CR |
| 2 | hasCR | CRPack | CR | belongsToCRPack | CRs included in the pack |
| 3 | affectsCoreSpec | CR | Spec | - | Affected Core Spec |
| 4 | affectsTestSpec | CR | Spec | - | Affected Test Spec |
| 5 | affectsOMSpec | CR | Spec | - | Affected O&M Spec |
| 6 | modifiesSection | CR | Section | modifiedByCR | Section changed by the CR |
| 7 | modifiedByCR | Section | CR | modifiesSection | CR that changes the Section |

---

### 8. Reverse cross-specification traversal (affectedByCR)

`affectedByCR`, listed in Step 3, is not defined as a separate property.

**Rationale**

- A shared inverse would have to cover affectsCoreSpec, affectsTestSpec and affectsOMSpec.
- OWL 2 permits several inverse axioms for a property. If two properties are both inverses of the same property, they are inferred to be equivalent. A single common inverse would erase the Core/Test/OM distinction.
- Adding separate inverse relationships would add complexity (coreSpecAffectedByCR, testSpecAffectedByCR, omSpecAffectedByCR).

**Resolution**
For CQ2-3, query which CRs name a given specification as an affected Core, Test, or O&M Spec:

```
MATCH (s:Spec)<-[:AFFECTS_CORE_SPEC|AFFECTS_TEST_SPEC|AFFECTS_OM_SPEC]-(cr:CR)
WHERE s.specNumber = $specNumber
RETURN cr

```

---

### 9. New Phase-4 data properties

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | reasonForChange | CR | String | Reason for the change |
| 2 | summaryOfChange | CR | String | Summary of proposed changes |
| 3 | consequencesIfNotApproved | CR | String | Consequences if not approved |
| 4 | crPackId | CRPack | String | Unique pack identifier |
| 5 | tsgMeeting | CRPack | String | TSG meeting |

---

### 10. Summary of inverse properties

| Forward | Inverse | Domain → Range |
| --- | --- | --- |
| hasCR | belongsToCRPack | CRPack ↔ CR |
| modifiesSection | modifiedByCR | CR ↔ Section |

*Query affectsCoreSpec, affectsTestSpec, and affectsOMSpec in reverse as shown in §8.*

---

### 11. Relationships reused from Phases 1–3 to answer CQs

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

### 12. Properties by class

| Class | Data Property | Object Property |
| --- | --- | --- |
| CR (extended) | reasonForChange, summaryOfChange, consequencesIfNotApproved | belongsToCRPack, affectsCoreSpec, affectsTestSpec, affectsOMSpec, modifiesSection |
| CRPack (new) | crPackId, tsgMeeting | hasCR |
| Section (new inverse relationship) | - | modifiedByCR |

---

## Step 6: Define constraints (facets)

> Application of the method: Choose property types, allowed values, and cardinalities to align input handling and validation.

---

### 1. Purpose of Step 6

- Define constraints (facets) on the properties introduced in Step 5.
- **Cardinality** sets how many values are allowed (0..1, 1, 0..*, 1..*).
- **Required** indicates whether the property must have a value when an instance is created.
- **Functional** limits the property to one value.
- **InverseFunctional** limits the inverse to one value.
- **Inverse** specifies the reverse relationship.

---

### 2. Facet types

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

### 3. Facets for extended CR data properties

| Property | Type | Cardinality | Required | Rationale |
| --- | --- | --- | --- | --- |
| reasonForChange | String | 0..1 | No | Some CRs leave this field blank |
| summaryOfChange | String | 0..1 | No | Some CRs leave this field blank |
| consequencesIfNotApproved | String | 0..1 | No | Some CRs leave this field blank |

---

### 4. Facets for extended CR object properties

| Property | Domain | Range | Cardinality | Functional | Inverse | Rationale |
| --- | --- | --- | --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | 0..1 | ✅ | hasCR | In this design snapshot, all [P4-V04] distinct Phase-4 CRs belong to a pack. Most Phase-1 CRs have no pack information. |
| affectsCoreSpec | CR | Spec | 0..* | ❌ | - | Zero or more affected Core Specs |
| affectsTestSpec | CR | Spec | 0..* | ❌ | - | Zero or more affected Test Specs |
| affectsOMSpec | CR | Spec | 0..* | ❌ | - | Zero or more affected O&M Specs |
| modifiesSection | CR | Section | 0..* | ❌ | modifiedByCR | Zero for CRs without clausesAffected |

---

### 5. CRPack Data Property Facet

| Property | Type | Cardinality | Required | Constraint | Rationale |
| --- | --- | --- | --- | --- | --- |
| crPackId | String | 1 | ✅ | Primary key, pattern `RP-\d{6}` | A pack must have a unique ID |
| tsgMeeting | String | 0..1 | ❌ | Pattern `(TSG\s+)?RAN#\d+` | Extracted from [P4-V09] packs. The [P4-V10] no-cover directories have no member CRs and produce no CRPack. In this snapshot all generated CRPacks have tsgMeeting. |

---

### 6. CRPack Object Property Facet

| Property | Domain | Range | Cardinality | Functional | InverseFunctional | Inverse | Rationale |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hasCR | CRPack | CR | 1..* | ❌ | ✅ | belongsToCRPack | Each pack contains at least one CR. Each CR is referenced by at most one pack. |

---

### 7. Facets for the inverse Section relationship

| Property | Domain | Range | Cardinality | Functional | Inverse | Rationale |
| --- | --- | --- | --- | --- | --- | --- |
| modifiedByCR | Section | CR | 0..* | ❌ | modifiesSection | Multiple CRs can modify the same Section |

---

### 8. Resolving the target of a cross-specification relationship

The range of affectsCoreSpec, affectsTestSpec and affectsOMSpec is Spec.

**Rules**

- Link to the existing Phase 1 Spec instance if one exists.
- Otherwise, create a minimal Spec instance as described in Step 7.

**Minimum properties of a dynamically created Spec**

| Property | Required | Description |
| --- | --- | --- |
| specNumber | ✅ | Specification number (e.g., "38.331") |
| specTitle | ❌ | Specification title, looked up on the 3GPP site when available |

**Example**

- A CR names "38.331". If Phase-1 has no matching instance, create a Spec with specNumber="38.331" and specTitle=null.

---

### 9. Required properties

### 9.1 Required data properties

| Class | Required Properties |
| --- | --- |
| Extended CR | - (all optional) |
| CRPack | crPackId |

### 9.2 Required object properties

| Class | Required Properties |
| --- | --- |
| Extended CR | - (all optional) |
| CRPack | hasCR (1..*) |

---

### 10. Functional and inverse-functional properties

| Property | Functional | InverseFunctional | Description |
| --- | --- | --- | --- |
| belongsToCRPack | ✅ | - | A CR belongs to at most one pack |
| hasCR | - | ✅ | A CR is referenced by at most one pack |

---

### 11. Inverse properties

| Property | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasCR | belongsToCRPack | CRPack ↔ CR |
| modifiesSection | modifiedByCR | CR ↔ Section |

---

### 12. Data patterns

### 12.1 ID patterns

| Class | Property | Pattern | Example |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |

### 12.2 Reference patterns

| Property | Pattern | Example |
| --- | --- | --- |
| tsgMeeting | `(TSG\s+)?RAN#\d+` | RAN#103, TSG RAN#107 |

---

### 13. Summary

### 13.1 Phase-4 facets

| Kind | Required | Functional | InverseFunctional |
| --- | --- | --- | --- |
| Data Property | crPackId | - | - |
| Object Property | hasCR | belongsToCRPack | hasCR |

### 13.2 Constraints by class

| Class | Required Data | Required Object | Functional | InverseFunctional |
| --- | --- | --- | --- | --- |
| Extended CR | - (all optional) | - (all optional) | belongsToCRPack | - |
| CRPack | crPackId | hasCR | - | hasCR |

---

## Step 7: Instance generation

> Application of the method: Create instances from the defined classes and properties, and validate the results against the competency questions.

---

### 1. Purpose of Step 7

- Use the classes, properties, and constraints defined in Steps 4–6 to specify how instances are generated.
- **ID generation:** Specify instance identifier patterns.
- **Source mapping:** Map CR documents and Cover Sheets to property values.
- **Example instances:** Illustrate the field structure in the original design.

---

### 2. Data sources

| Source | Format | Count | Purpose |
| --- | --- | --- | --- |
| CR documents | Word (.docx) | [P4-V01] | Extended CR properties such as reasonForChange |
| Cover Sheets | Word (.docx) | [P4-V02] | CRPack instances |
| Pack directories (No-Cover) | - | [P4-V10] | Packs containing CRs with no Cover Sheet |

---

### 3. Selecting which CRs to parse

**Phase 4 parsing inputs**

- Read CRs in both covered and uncovered pack directories. Appendix A and [Step 1](../step1_cr_parsing.md) distinguish the number of cover files from the number of distinct packs.
- A Cover Sheet lists CRs submitted to the TSG RAN meeting. Check approvals and dispositions for each target against the TSG record and the shared disposition contract.

*For the contents of the [P4-V10] no-cover directories and whether they qualify as pack candidates, see P4-V03 and P4-V10 in Appendix A.*

**Exclude files that are only CR pack covers:**

- Exclude standalone CR Pack covers named `RP-XXXXXX.docx` from individual CR parsing.
- This prevents extracting R1 numbers cited by a cover as if they identified individual CR documents.
- This applies in addition to the existing `_cover.docx` exclusion.

---

### 4. Instance summary

| Phase | Class | Instance count | Status |
| --- | --- | --- | --- |
| Phase-1 | CR | - | ✅ Existing |
| Phase-1 | Spec | - | ✅ Existing |
| Phase-3 | Section | - | ✅ Existing |
| **Phase-4** | **CRPack** | **[P4-V03]** | 🔶 New, by distinct RP number |
| **Phase-4** | **Extended CR** | **[P4-V04]** | 🔶 Existing instance extended, by distinct tdocNumber |
| **Phase-4** | **Spec (created dynamically)** | **[P4-V05]** | 🔶 Created for cross-specification references |
| **Phase-4** | **Section (modifiesSection)** | **[P4-V06]** | 🔶 Match clausesAffected to Section |

---

### 5. ID generation rules

### 5.1 ID properties

| Property | Description |
| --- | --- |
| Unique | Distinct within a class |
| Immutable | Stable after creation |
| Meaningful | Reflects the meaning in the domain |
| Traceable | Can be mapped to source data |

### 5.2 ID patterns by class

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |
| CR | tdocNumber (existing Phase-1 property) | `R1-\d{7}` | R1-2500001 |
| Spec | specNumber (existing Phase-1 property) | `\d{2}\.\d{3}(?:-\d{1,2})*` | 38.214, 38.101-1 |

### 5.3 ID reference prefixes

| Class | Prefix | Example |
| --- | --- | --- |
| CR | `tdoc:` | `tdoc:R1-2500001` |
| CRPack | `tdoc:crpack/` | `tdoc:crpack/RP-250233` |
| Spec | `tdoc:spec/` | `tdoc:spec/38_214` |
| Section | `tdoc:section/` | `tdoc:section/38.214-Rel-16-5.1.3.2` |

---

### 6. Creating CRPack instances

### 6.1 Data source mapping

**Source:** Cover Sheet (.docx)

| Property | Source location | Transformation |
| --- | --- | --- |
| crPackId | Document title or body | Extract the `RP-\d{6}` pattern |
| tsgMeeting | "for TSG RAN#XXX" or "for RAN#XXX" in the body | Extract the `(TSG\s+)?RAN#\d+` pattern |

### 6.2 Extracting the CR list

**Extraction rules:**

1. Identify the "Tdoc" or "CR" column in the Cover Sheet table.
2. Extract the tdocNumber pattern `R1-\d{7}` from each row.
3. Combine pack directory membership with the cover's CR list. Verify cover-only CRs against the TSG disposition.
4. Create `hasCR` for each membership. Retain CRs absent from Phase-1 for extension and backfill ([Step 1](../step1_cr_parsing.md)).

### 6.3 Example instance

```json
{
  "@type": "CRPack",
  "@id": "tdoc:crpack/RP-250233",
  "crPackId": "RP-250233",
  "tsgMeeting": "TSG RAN#107",
  "hasCR": [
    { "@id": "tdoc:R1-2500001" },
    { "@id": "tdoc:R1-2500002" },
    { "@id": "tdoc:R1-2500003" }
  ]
}
```

---

### 7. Extending CR instances

### 7.1 Reusing existing instances

- Generate extended instances from [P4-V04] parsed CRs, by unique tdocNumber.
- Add properties to Phase-1 CR nodes when they exist. For absent CRs, the loader uses `MERGE` on `tdocNumber` and sets `_createdBy = 'phase-4-backfill'` ([Step 2 load contract](../step2_neo4j_loading.md#extend-cr-nodes-with-set)).

### 7.2 Matching CR documents to Phase-1 CRs

**Matching rules:**

1. Extract tdocNumber from "Tdoc #" or the document heading.
2. Match the pattern `R1-\d{7}`.
3. Count the matches against Phase-1 CR instances by tdocNumber.
4. Include unmatched CRs as extended records. The loader creates backfill nodes for them.

### 7.3 Data property mapping

**Source:** CR document (.docx)

| Property | Source field | Mapping rule | Coverage |
| --- | --- | --- | --- |
| reasonForChange | "Reason for change:" | Extract the text, or null if empty | [P4-V07] |
| summaryOfChange | "Summary of change:" | Extract the text, or null if empty | - |
| consequencesIfNotApproved | "Consequences if not approved:" | Extract the text, or null if empty | - |

### 7.4 Object property mapping

| Relationship | Source field | Mapping rule |
| --- | --- | --- |
| belongsToCRPack → CRPack | Cover Sheet | Link to the pack's crPackId |
| affectsCoreSpec → Spec | "Other core specifications →" | See §7.5 |
| affectsTestSpec → Spec | "Test specifications →" | See §7.5 |
| affectsOMSpec → Spec | "O&M Specifications →" | See §7.5 |
| modifiesSection → Section | clauses_affected, spec_number, and release from the CR form | See §7.6 |

### 7.5 Parsing Other Specs Affected

**Field format:**

```
Other specs affected:  Other core specifications  →  [List of Specs]
                       Test specifications        →  [List of Specs]
                       O&M Specifications         →  [List of Specs]

```

**Parsing rules:**

1. Read the text following "Other core specifications →" for affectsCoreSpec.
2. Read the text following "Test specifications →" for affectsTestSpec.
3. Read the text following "O&M Specifications →" for affectsOMSpec.
4. Use `cr_form.text_specs` to read part numbers and compare with specification numbers present in the source slot. Keep the recorded number if present. Remove leading zeros only if that is the sole form present.
5. If the value is empty, omit the relationship.

### 7.6 Creating modifiesSection relationships

**Inputs**

- `clauses_affected` from the parsed CR form (String): "5.1.3.2, 7.4"; see [P4-V08] for coverage.
- `spec_number` on the same CR record: 38.214. `release`: the target release.

**Processing**

1. Obtain candidate clause IDs with `cr_clause.clause_candidates`. Select the first resolvable clause in each candidate group.
2. Match each sectionNumber to the Phase-3 release-keyed Section `{specNumber}-Rel-{N}-{sectionNumber}` for the CR's target release. If unavailable, use the latest release no later than the target, or the latest release that contains that section. With no target release, use the latest. Skip sections that cannot be found in any release.
3. Match the candidate to a Phase 3 Section instance.
4. If a match exists, create a modifiesSection relationship.

**Example:**

```
clausesAffected = "5.1.3.2, 7.4"
modifies → Spec(38.214), target release = Rel-16

→ modifiesSection → Section(38.214-Rel-16-5.1.3.2)
→ Clause 7.4 matches no release of 38.214 in the example, so no relationship is created.

```

**Exceptions:**

| Condition | Handling |
| --- | --- |
| Missing clausesAffected | Omit modifiesSection |
| No matching Section instance | Omit the relationship. Count the skipped item as `drop-nosec` or `drop-nospec` in the Section resolution run statistics. |

### 7.7 Example instance after extension

```json
{
  "@type": "CR",
  "@id": "tdoc:R1-2500001",
  "tdocNumber": "R1-2500001",
  "title": "Correction to PDSCH processing time",
  "type": "CR",
  "status": "agreed",
  "modifies": { "@id": "tdoc:spec/38_214" },
  "clausesAffected": "5.1.3.2, 7.4",

  "reasonForChange": "<illustrative reasonForChange value: generated by parsing the document on the user's PC>",
  "summaryOfChange": "<illustrative summaryOfChange value: generated by parsing the document on the user's PC>",
  "consequencesIfNotApproved": "<illustrative consequencesIfNotApproved value: generated by parsing the document on the user's PC>",

  "belongsToCRPack": { "@id": "tdoc:crpack/RP-250233" },
  "affectsCoreSpec": [
    { "@id": "tdoc:spec/38_212" }
  ],
  "affectsTestSpec": [],
  "affectsOMSpec": [],
  "modifiesSection": [
    { "@id": "tdoc:section/38.214-Rel-16-5.1.3.2" }
  ]
}

```

---

### 8. Dynamic Spec creation

### 8.1 When it is needed

A CR's "Other Specs Affected" fields reference a specification absent from the Phase 1 Spec instances.

### 8.2 Creation rules

| Property | Value |
| --- | --- |
| specNumber | Extracted specification number (e.g., "38.331") |
| specVersion | null (no version available) |

### 8.3 Constraints on dynamically created Specs

| Item | Details |
| --- | --- |
| hasSection relationships | **None** (no links to Phase 3 Sections) |
| Purpose | Reference target for cross-specification impact analysis (CQ2) |
| Later extension | Add Section links when that TS is parsed |

*Dynamically created Specs are targets of references such as affectsCoreSpec and do not have internal structure (Section instances) in this output.*

### 8.4 Example

**CR document:**

```
Other specs affected: Other core specifications → 38.331, 36.213

```

**Processing:**

- If 38.331 is not present in Phase-1, create it dynamically.
- If 36.213 is not present in Phase-1, create it dynamically.

```json
{
  "@type": "Spec",
  "@id": "tdoc:spec/38_331",
  "specNumber": "38.331",
  "specVersion": null
}

```

---

### 9. Generation sequence

```
[1 — Check existing instances]

Check Phase-1 CR instances
Check Phase-1 Spec instances
Check Phase-3 Section instances
│
▼
[2 — Generate CRPack instances]
Parse the Cover Sheet
│
├─ Create CRPack instances ([P4-V03], by distinct RP number)
├─ Collect the CR list ([P4-V01] files → [P4-V04] distinct tdocNumber values)
│
▼
[3 — Create dynamic Spec instances (preliminary scan)]
Scan all [P4-V04] CR documents
│
├─ Collect specNumber values from Other Specs Affected
├─ Compare against Phase-1 Spec instances
├─ Create missing Specs ([P4-V05])
│
▼
[4 — Extend CR instances]
Parse the [P4-V04] CR documents
│
├─ Match Phase-1 CRs by tdocNumber and count. Retain unmatched CRs for extension and backfill.
├─ Add reasonForChange, summaryOfChange, and consequencesIfNotApproved
├─ Link belongsToCRPack
├─ Link affectsCoreSpec, affectsTestSpec, and affectsOMSpec
├─ Link modifiesSection (parse clausesAffected and match [P4-V06] Sections)
│
▼
[5 — Create inverse relationships]
hasCR ← belongsToCRPack (automatic)
```

---

### 10. Automatic inverse relationship generation

| Forward relationship created | Inverse relationship generated |
| --- | --- |
| CR -[belongsToCRPack]-> CRPack | CRPack -[hasCR]-> CR |
| CR -[modifiesSection]-> Section | Section -[modifiedByCR]-> CR |

**Neo4j implementation:** Neo4j relationship types use uppercase snake case, distinct from JSON-LD property names.

```
// Automatically create hasCR when creating belongsToCRPack.
MATCH (cr:CR)-[r:BELONGS_TO_CR_PACK]->(pack:CRPack)
MERGE (pack)-[:HAS_CR]->(cr)

// Automatically create modifiedByCR when creating modifiesSection.
MATCH (cr:CR)-[r:MODIFIES_SECTION]->(sec:Section)
MERGE (sec)-[:MODIFIED_BY_CR]->(cr)

```

---

### 11. Validation rules

### 11.1 Integrity validation

| Check | Rule | Failure handling |
| --- | --- | --- |
| Duplicate CRPack IDs | crPackId must be unique | Log an error and skip |
| CRPack ID pattern | `RP-\d{6}` | Log an error |
| tsgMeeting pattern | `(TSG\s+)?RAN#\d+` | Error log |
| At least one hasCR link | Each CRPack contains at least one CR | Log an error |
| CR existence | Check tdocNumber of each hasCR target | Backfill any CR in the extended input that was absent from Phase-1 |
| Duplicate CR reference | A CR belongs to more than one pack | Log an error (Functional violation) |
| Spec existence | Check affectsXXXSpec targets | Dynamically create missing targets |
| Section existence | Verify each modifiesSection target | Omit the relationship and log it if the target is absent |
| CR match | CR document's tdocNumber is absent from Phase-1 | Count unmatched CRs and retain them for extension and backfill |

### 11.2 Count checks

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] distinct |
| Extended CR | `R1-\d{7}` (existing) | CR document | [P4-V04] distinct |
| Spec (dynamic) | `\d{2}\.\d{3}(?:-\d{1,2})*` | Cross-specification reference in CR document | [P4-V05] |
| Section (modifiesSection) | - | Parsed clausesAffected | [P4-V06] |

---

### 12. Summary

### 12.1 Instance generation

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | Cover Sheet | [P4-V03] distinct |
| Extended CR | `R1-\d{7}` (existing) | CR document | [P4-V04] distinct |
| Spec (dynamic) | `\d{2}\.\d{3}(?:-\d{1,2})*` | Cross-specification reference in CR document | [P4-V05] |
| Section (modifiesSection) | - | Parsed clausesAffected | [P4-V06] |

### 12.2 Relationship generation

| Relationship | Source | Target | Inverse |
| --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | hasCR |
| hasCR | CRPack | CR | belongsToCRPack |
| affectsCoreSpec | CR | Spec | - |
| affectsTestSpec | CR | Spec | - |
| affectsOMSpec | CR | Spec | - |
| modifiesSection | CR | Section | modifiedByCR |
| modifiedByCR | Section | CR | modifiesSection |

### 12.3 Cumulative instance counts

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, SessionNotes, Figure, Table, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack ([P4-V03]), extended CR ([P4-V04]), dynamic Spec ([P4-V05]), matched Section ([P4-V06])** |

---

## Phase 4 ontology design summary

This concludes the original Phase-4 CR document ontology design.

| Item | Details |
| --- | --- |
| **New classes** | CRPack |
| **Extended classes** | CR (additional data and object properties), Section (additional object property) |
| **Data sources** | [P4-V04] distinct CR documents and [P4-V02] covers. See the appendix and README for pack candidate counts, generated counts, and the No-Cover classification. |

## Appendix A: Baseline measurements

> This table records the baseline values from the earlier build and validation.
>

> For new input, run parsing, generation, loading, and validation and compare the outputs. Preserve the earlier values with their run records.
>

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P4-V01 | CR document count (raw) | 2,795 | Rel-15 through Rel-20 |
| P4-V02 | Cover Sheet count | 650 | *_cover.docx files, counted once per release directory. There are 525 distinct packs. |
| P4-V03 | Unique CRPack instances | 522 | Distinct RP IDs. Of 525 candidates (packs with a Cover Sheet or no-cover directories containing an R1 CR), three had zero member CRs and were not created (hasCR 1..*). The 59 no-cover directories without an R1 CR contain only a TSG direct submission and are not candidates. The same CR files had been resubmitted under different RP IDs. Membership followed the approved packs, leaving the three reissued packs (`RP-251576`, `RP-251587`, and `RP-253016`) empty. |
| P4-V04 | Unique extended CR instances | 2,120 | By distinct tdocNumber, excluding standalone CR Pack covers and documents with `no_cr_form`. |
| P4-V05 | Dynamically created Specs | 7 | Specs cited in Other Specs Affected that were absent from Phase-1 |
| P4-V06 | Section matches (modifiesSection) | 1,621 | Parsed clausesAffected matched against release-keyed Sections |
| P4-V07 | reasonForChange coverage | 100.0% | 2,120/2,120 = 100.0% |
| P4-V08 | clausesAffected coverage | 99.0% | 2,099/2,120 = 99.0% |
| P4-V09 | tsgMeeting extraction coverage | 100% | 522/522 generated CRPacks |
| P4-V10 | No-Cover pack directory count | 59 | Observed directories without a cover DOCX. Each contains one direct TSG submission identified only by an RP number and no R1 CR document. With no member CR, none produces a CRPack. |
