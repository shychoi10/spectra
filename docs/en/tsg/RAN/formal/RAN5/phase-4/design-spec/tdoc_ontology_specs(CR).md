# Phase 4: Extend the ontology for conformance testing engineers, part 2 (CR)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-4/design-spec/tdoc_ontology_specs(CR).md)

Examples of body text, context and equations use placeholders or synthetic values to show the field structure. Each user generates the actual source and parsed output locally. Historical build counts refer to the scope recorded in the relevant section.

> This document preserves the original design and the historical measurements in Appendix A. For current inputs and extraction, see [Step 1](../step1_cr_parsing.md). For loading, see [Step 2](../step2_neo4j_loading.md). The current parser reads labels from the CR form table and links sections using the parsed `clauses_affected`, `spec_number` and `release`. The loader backfills CRs missing from Phase 1 with `MERGE`.

Appendix A preserves the original build result (P4-V04: 16 dynamically created Specs out of 169 Specs). Dynamic Specs allow `hasSection` cardinality `0..*`.

## Step 1: Define domain and scope

> Ontology 101 design procedure
>
> Start ontology development by deciding what domain to model and how much of it to cover.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**The contents of 3GPP RAN5 Change Requests (CRs) and their effects on specifications**

### 1.2 For what are we going to use the ontology?

- Trace the rationale for a CR: why was the change needed?
- Analyze cross-specification impact: which other specifications are affected?
- Analyze CRs grouped by the packs submitted to TSG.
- Connect Phases 1–3 by tracing a Conclusion through its CR to a TS Section.

### 1.3 Who will use and maintain the ontology?

| User | Main needs |
| --- | --- |
| Conformance testing engineers | Review the rationale for similar CRs and assess their impact before making a change |
| Standards engineers | Understand the reasons behind changes to a given section |
| Strategy and planning | Analyze technology trends from the reasons for frequent changes |
| IP and patents | Trace technical contributions using the reasons and summaries in CRs |

### 1.4 Data sources

| Item | Details |
| --- | --- |
| CR documents | Word (.docx), [P4-V01] (Rel-15 through Rel-19) |
| File structure | One file per CR (CR-Form cover sheet and body). Each pack has one separate `RP-NNNNNN_cover.*` cover, in the TSG folder. |
| Pack directory | RP folder under TSG |

> **RAN5 CR file structure:** Extract cover sheet fields such as spec, CR number, release, title and source and body fields such as reasonForChange from the CR-Form table in the same file. The pack directory (`Rel-*/TSG/RP-*/`) also contains a separate TSG **pack cover** named `RP-NNNNNN_cover.doc(x)`. Exclude it from CR collection and use it only for `CRPack.tsgMeeting` (see §5 CRPack).

### 1.5 Prerequisites

> This ontology extends Phases 1–3.
>
> - Preserve all Phase 1–3 classes, relationships and instances.
> - Add CR body information and link it to existing data.
> - Ensure all existing CQs remain answerable.

### 1.6 RAN5 CR corpus characteristics

Preliminary scan results:

| Item | Value | Evidence |
| --- | --- | --- |
| CR documents in the input folder | [P4-V01] | Full scan of the CR input directory |
| Total CRs in Neo4j | [P1-V02] | Phase 1 baseline |
| CR → 38.5xx Spec | [P1-V10] | Phase 1 `MODIFIES` relationships (Spec count) |
| clausesAffected coverage | [P3-V05] | See Phase 3 Appendix A |
| File structure | Combined CR-Form and body, plus 1,512 separate pack covers (1,355 original `.doc` and 157 `.docx` files) | Input tree measurements |
| File formats | 26,342 original `.docx` and 9,829 original `.doc` files (read the latter from their converted `.docx` copies in the derived tree) | Input tree measurements |
| TDoc prefix | `R5-\d{6}` (six digits) | RAN5 format |
| Phase 2 Resolution types | Conclusion only (no Agreement or WorkingAssumption) | Phase 2 results |
| Domain | Conformance Testing | 38.5xx series |

---

### 2. Scope

### 2.1 Included

| Category | Included | Compared to Phase 1 |
| --- | --- | --- |
| Change rationale | Reason for change | **New** |
| Change summary | Summary of change | **New** |
| Impact if the change is rejected | Consequences if not approved | **New** |
| Cross-specification relationships | Other Specs Affected (Core/Test/O&M) | **New** |
| CR Pack structure | Group CRs using CR-Form tables | **More detailed** |
| Clauses Affected | CR → Section links | **Extended** |

### 2.2 Excluded

| Excluded | Handled by |
| --- | --- |
| Tracked changes | Vector database |
| Technical table cell data | Vector database |
| Numerical values of test parameters | Vector database |

### 2.3 Graph database and vector database responsibilities

| Graph DB (Phase-4) | Vector DB |
| --- | --- |
| CR metadata (reasonForChange, summaryOfChange, consequencesIfNotApproved) | Tracked changes |
| CRPack structure (ID, TSG meeting and CR list) | Technical table cell data |
| Cross-specification effects | Numerical test parameters |
| CR → Section links | |

**Join key:** tdocNumber (e.g. `R5-242321`)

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
| 4-2 | What are the reasons and summaries for CRs cited by a given Conclusion? |
| 4-3 | Which Sections do CRs for a given WorkItem modify? |
| 4-4 | Which other specifications are affected by a company's CRs? |
| 4-5 | What are the change summaries of CRs referenced at a given meeting? |

---

### 4. CQ result rules

### 4.1 Sort order

| CQ group | Primary sort | Secondary sort |
| --- | --- | --- |
| CQ1 | tdocNumber DESC | - |
| CQ2 | Count DESC | Spec ASC |
| CQ3 | Descending by numerical tsgMeeting number (integer after `RAN#`). A string sort puts `RAN#99` ahead of `RAN#111`. | crPackId ASC |
| CQ4 | meetingNumberInt DESC | tdocNumber DESC |

---

### 5. CQ summary

| CQ group |
| --- |
| CQ1 (change rationale) |
| CQ2 (Cross-Spec) |
| CQ3 (CR Pack) |
| CQ4 (links across Phases 1–3) |

---

## Step 2: Consider reusing existing ontologies

> Ontology 101 design procedure
>
> Review existing ontologies and consider whether to reuse, refine or extend them.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Existing ontology from Phases 1–3

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Conclusion, Table, Figure |
| Phase-3 | Section, TSTable, TSFigure |

> RAN5 Phase 2 has only Conclusion, not Agreement or WorkingAssumption.

### 2. Classes and relationships required by CQs

| Phase 1 class | CQ | Role |
| --- | --- | --- |
| CR | All CQs | Core class to extend |
| Spec | CQ2, CQ4 | ✅ |
| Meeting | CQ4-5 | ✅ |
| Company | CQ4-4 | ✅ |
| WorkItem | CQ3-2, CQ4-3 | ✅ |

| Phase 2 class | CQ | Role |
| --- | --- | --- |
| Conclusion | CQ4-2, CQ4-5 | ✅ |

| Phase 3 class | CQ | Role |
| --- | --- | --- |
| Section | CQ4-1, CQ4-3 | ✅ |

### 3. Summary

| Category | Items |
| --- | --- |
| **Reused from Phases 1–3** | CR, Spec, Meeting, Company, WorkItem, Conclusion, Section |
| **New in Phase 4** | CRPack |
| **Extended in Phase 4** | CR (data and object properties), Section (object property) |

---

## Step 3: List important terms

> Ontology 101 design procedure
>
> List the important terms for the things and relationships to be described.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Terms

| Category | Terms |
| --- | --- |
| **Candidate class** | CRPack |
| **CR body properties** | reasonForChange, summaryOfChange, consequencesIfNotApproved |
| **Cross-specification relationships** | affectsCoreSpec, affectsTestSpec, affectsOMSpec |
| **CR–Section relationships** | modifiesSection, modifiedByCR |
| **CRPack properties** | crPackId, tsgMeeting |
| **CRPack relationships** | hasCR, belongsToCRPack |
| **Reused from Phases 1–3** | modifies, submittedBy, relatedTo, presentedAt, references, madeAt, belongsToSpec |

---

## Step 4: Define classes and hierarchies

> Ontology 101 design procedure
>
> Define the classes and their hierarchy.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Class added in Phase 4

| Class | Definition | Parent | Children |
| --- | --- | --- | --- |
| **CRPack** | Group of CRs submitted to a TSG meeting | None | None |

### 2. Extensions to existing classes

| Class | Extension |
| --- | --- |
| CR | Add data and object properties (see Step 5) |
| Section | Add object property modifiedByCR |

### 3. Full class hierarchy

```
┌──────────────────────────────────────────────────────────────────┐
│                    RAN5 CR Ontology (Phase-4)                    │
├──────────────────────────────────────────────────────────────────┤
│  [Phase 1] Tdoc → CR (extended), LS, Meeting, Company, …         │
│  [Phase-2] Conclusion                                            │
│  [Phase-3] Section ◄─ modifiedByCR, TSTable, TSFigure            │
│  [Phase-4] CRPack ⭐                                             │
└──────────────────────────────────────────────────────────────────┘
```

### 4. Classes by phase

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Conclusion, Table, Figure |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase-4** | **CRPack** |

---

## Step 5: Define properties (slots)

> Ontology 101 design procedure
>
> Define the properties of class instances and their links to other instances.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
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

*For reverse lookup of affectsCoreSpec/TestSpec/OMSpec (CQ2-3), use a query instead of adding inverse properties (see Step 5 §9).*

---

### 3. CRPack properties

### 3.1 Data Property

| Property | Type | Description | Data source |
| --- | --- | --- | --- |
| crPackId | String | Unique identifier of the CR pack | RP pack directory name (e.g. "RP-250233") |
| tsgMeeting | String | TSG meeting where the pack was submitted | Pack cover `RP-NNNNNN_cover.*` (e.g. "RAN#103") |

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

- Preserve Phase 1 `clausesAffected` as original metadata.
- The current Section links use `clauses_affected`, `spec_number` and `release` extracted from the Phase 4 CR form.
- Resolve candidate clauses to Section nodes for each release and create `modifiesSection` relationships.

> **Input scope:** [P3-V05] is coverage for Phase 1 metadata. Phase 4 form field coverage and actual Section link counts are measured separately.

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

The design does not define a separate `affectedByCR` property for reverse cross-specification lookups.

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

**The designed properties and relationships provide query paths for all CQs.** Check results on actual inputs separately from the historical validation in Appendix A.

---

## Step 6: Define constraints (facets)

> Ontology 101 design procedure
>
> Define constraints such as value ranges and cardinality.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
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
| modifiesSection | CR | Section | 0..* | No | modifiedByCR | Depends on parsed `clauses_affected` candidates and their Section matches |

---

### 4. CRPack Data Property Facet

| Property | Type | Cardinality | Required | Rationale |
| --- | --- | --- | --- | --- |
| crPackId | String | 1 | Yes | Primary key, pattern: `RP-\d{6}` |
| tsgMeeting | String | 0..1 | No | Null if no pack cover is present, the meeting cannot be read or covers disagree (see §5 CRPack) |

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
| specNumber | Yes | Specification number (e.g. "38.508") |
| specTitle | No | Specification title (look it up if possible) |

**Example**

- If the CR cites "36.521-1" and Phase 1 has no such instance, dynamically create a Spec with specNumber="36.521-1".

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

> Ontology 101 design procedure
>
> Create instances of the classes defined above.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Data sources

| Source | Format | Count | Purpose |
| --- | --- | --- | --- |
| CR documents | Word (.docx) | [P4-V01] | Extended CR properties and CRPack instances |

> **RAN5-specific:** A single file combines the cover sheet and body of each CR. The parser finds the CR-Form table using its labels and any attached form tables, then extracts metadata. The pack cover (`RP-NNNNNN_cover.*`) supplies `CRPack.tsgMeeting`.

---

### 2. Select CR documents for parsing

**Phase 4 parsing inputs**

- CR documents in TSG folders (`Rel-*/TSG/RP-*/*.docx` under the CR input directory)
- Create CRPacks from CR-Form tables and extend document metadata.

**Exclude pack-only cover documents**

- Exclude stand-alone CR pack covers from individual CR parsing. The preliminary scan found 1,512 named `RP-XXXXXX_cover.doc(x)`. Current collection identifies them by the `_cover.docx` suffix. An inconsistent name may cause a cover to be counted as a CR with failed TDoc extraction.
- This prevents treating an R5 number mentioned in pack cover prose as the tdocNumber of an individual CR.

**High-volume processing**

- The CR parser uses a process pool for each batch. Set `SPECTRA_PARSE_WORKERS` to a positive integer to lower the worker limit.
- Resume support is required, with a recorded restart point when interrupted.
- For memory management, load Neo4j in batches (the current loader uses `BATCH_SIZE=500`).

---

### 3. ID generation

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| CRPack | crPackId | `RP-\d{6}` | RP-250233 |
| CR | tdocNumber (existing Phase 1 key) | `R5-\d{6}` | R5-242321 |
| Spec | specNumber (existing Phase 1 key) | `\d{2}\.\d{3}(-\d+)?` | 38.508, 38.521-1 |

---

### 4. CR document parsing rules (RAN5)

### 4.1 CR-Form table structure

> **RAN5:** A CR cover sheet is stored as a CR-Form table in the document. Table 0 and Table 2 below are historical examples. The current `find_cr_form_table` finds tables by labels and form blocks, including nested tables and forms split across tables. The pack cover is an input to §5 CRPack.

| Table | Content |
| --- | --- |
| Table 0 | spec, CR number, rev, version |
| Table 2 | Title, Source, Work Item, Category, Reason for change, Summary of change, Consequences if not approved, Clauses affected, Other Specs Affected |

**Parsing strategy**

1. Use `cr_form.form_tables` to find labeled form tables. Check that their continuation tables have at least ten rows in total.
2. Read the reasons, summary, consequences and affected clauses with `cr_form_slot.form_value`. Where a label cell is damaged, use the form slot layout too.
3. Read title, category and work item from the form fields. Prefer the filename for the CR number and revision, falling back to form values.

### 4.2 Extract the TDoc number

| Pattern | Regular expression | Example |
| --- | --- | --- |
| RAN5 TDoc | `R5-\d{6}` | R5-242321 |

### 4.3 Parse Other Specs Affected

```
Other specs affected:  Other core specifications  →  [List of Specs]
                       Test specifications        →  [List of Specs]
                       O&M Specifications         →  [List of Specs]
```

Extract specNumber with `\d{2}\.\d{3}(-\d+)?` from the text after each arrow.

> RAN5 specification numbers may have suffixes such as `-1`, `-2` and `-3` (e.g. 38.521-1 and 38.521-3).

### 4.4 Create modifiesSection relationships

**Inputs**
- The Phase 4 parsed `clauses_affected` value, such as "5.1.3.2, 6.2A.3"
- `spec_number` and `release` from the same result

**Processing**
1. Extract candidate clauses from `clauses_affected` with the shared `cr_clause.clause_candidates`.
2. Match each sectionNumber against Phase 3 release-scoped Section IDs (`{specNumber}-Rel-{N}-{sectionNumber}`). If the clause is absent in the target release, try the latest release at or below it. If none matches, try the latest release containing the clause. Drop the candidate if no release contains it. Use the latest release if the target release is unknown.
3. Match the candidate to a Phase 3 Section instance.
4. If a match exists, create a modifiesSection relationship.

> **Section scope:** Resolve candidates against Sections with a Phase 3 `BELONGS_TO_SPEC` link and use the index that passed the integrity check.

### 4.5 CR filename pattern

```
{specNumber}_CR{crNum}_(Rel-{N})_R5-{tdocNumber}_description.docx
Example: 38508-1_CR3115_(Rel-18)_R5-242321_description.docx
```

The filename can contain specNumber, crNumber, release and tdocNumber.

---

### 5. Generate CRPack instances

**Source:** crPackId comes from the RP folder name, tsgMeeting from its pack cover and the CR list from the CR forms in the folder ([P4-V01]).

| Property | Source location | Transformation |
| --- | --- | --- |
| crPackId | Parent directory name | Extract the `RP-\d{6}` pattern |
| tsgMeeting | First five paragraphs of pack cover `RP-NNNNNN_cover.docx`, including converted copies in the derived tree | Match `(TSG[- ]?)?RAN\s*(Meeting\s*)?#(\d+)` and normalize to `RAN#NNN`. Set null if the cover or meeting could not be read. If covers in the same pack name different meetings, set null and record a conflict. |

**Extract the CR list**
1. Extract the `R5-\d{6}` pattern from CR documents in the same RP folder.
2. Match Phase 1 CR instances.
3. Create hasCR relationships.

---

### 6. Extend CR instances

### 6.1 Use existing instances

- Add properties to matching Phase 1 CR instances.
- The current loader extends existing instances and backfills CRs missing from Phase 1 with `MERGE`. The initial design was limited to extending existing instances.

### 6.2 Match CR documents to Phase 1 CRs

1. Extract tdocNumber from the filename first. If missing, use the document contents and take the presence of a form into account.
2. Pattern: `R5-\d{6}`
3. Match Phase 1 CR instances by tdocNumber.
4. Use the current loader's backfill path for unmatched CRs. Earlier designs only logged match failures.

### 6.3 Data property mapping

| Property | Source location | Transformation | Coverage |
| --- | --- | --- | --- |
| reasonForChange | CR-Form "Reason for change" | Extract text or set null if blank | [P4-V06] |
| summaryOfChange | CR-Form "Summary of change" | Extract text or set null if blank | (See Appendix A) |
| consequencesIfNotApproved | CR-Form "Consequences if not approved" | Extract text or set null if blank | (See Appendix A) |

### 6.4 Object property mapping

| Relationship | Source | Transformation |
| --- | --- | --- |
| belongsToCRPack → CRPack | RP folder name | Use the crPackId of the pack containing the CR |
| affectsCoreSpec → Spec | CR-Form "Other core specifications" | See §4.3 |
| affectsTestSpec → Spec | CR-Form "Test specifications" | See §4.3 |
| affectsOMSpec → Spec | CR-Form "O&M Specifications" | See §4.3 |
| modifiesSection → Section | Phase 4 `clauses_affected`, `spec_number` and `release` | See §4.4 |

---

### 7. Dynamically create Spec instances

### 7.1 When needed

A CR's "Other Specs Affected" fields reference a specification absent from the Phase 1 Spec instances.

### 7.2 Generation rules

| Property | Value |
| --- | --- |
| specNumber | Extracted specification number (e.g. "38.508") |
| specVersion | null (no version available) |

### 7.3 Limits of dynamically created Specs

| Item | Details |
| --- | --- |
| hasSection relationships | **None** (no links to Phase 3 Sections) |
| Purpose | Reference target for cross-specification impact analysis (CQ2) |
| Later extension | Add Section links when that TS is parsed |

> **Compatibility with Phase 3 hasSection:** `hasSection: Spec → Section` allows `0..*`. A dynamically created Spec initially serves as a cross-specification reference. Link Sections once its TS is parsed. Earlier counts of 22 (95−73) and Appendix A's 16 (169 total) describe different runs.

---

### 8. CR distribution by specification (preliminary scan)

| Spec |
| --- |
| 38.523-1 (NR UE conformance) |
| 38.533 (NR UE RRM conformance) |
| 38.521-1 (NR UE RF conformance, Range 1 Standalone) |
| 38.508-1 (UE conformance testing) |
| 38.521-3 (NR UE RF conformance for interworking between Ranges 1/2 and other radio) |
| 36.521-1 (LTE UE conformance) |
| Other |

> **RAN5 characteristic:** Most CRs target the 38.5xx conformance testing specifications.

---

### 9. Example instances

The JSON examples are synthetic and show the structure of properties and relationships.

### 9.1 CRPack example

```json
{
  "@type": "CRPack",
  "@id": "tdoc:crpack/RP-250233",
  "crPackId": "RP-250233",
  "tsgMeeting": "RAN#107",
  "hasCR": [
{ "@id": "tdoc:R5-242320" },
{ "@id": "tdoc:R5-242321" }
  ]
}
```

### 9.2 Extended CR example

The following body properties are synthetic values illustrating the fields, not excerpts from a real CR.

```json
{
  "@type": "CR",
  "@id": "tdoc:R5-242321",
  "tdocNumber": "R5-242321",
  "reasonForChange": "The test case must cover the additional conditions.",
  "summaryOfChange": "Add a test procedure and its verdict criteria.",
  "consequencesIfNotApproved": "The verification scope for the new test conditions would remain undefined.",
  "belongsToCRPack": { "@id": "tdoc:crpack/RP-250233" },
  "affectsTestSpec": [{ "@id": "tdoc:spec/38_521-1" }],
  "modifiesSection": [
{ "@id": "tdoc:section/38.508-1-Rel-18-4.5" }
  ]
}
```

---

### 10. Generation order

```
[1] Check Phase 1–3 instances and merge duplicate backfill nodes.
│
▼
[2] Create CRPacks from RP folders and parsed CR-Form tables.
│
▼
[3] Dynamically create Specs for missing "Other Specs Affected" references.
│
▼
[4] Extend CRs (reasonForChange, summaryOfChange, Cross-Spec, modifiesSection).
│   The parser uses a process pool per batch. The loader reads the resulting JSON directly.
▼
[5] Create inverse relationships (hasCR ← belongsToCRPack, modifiedByCR ← modifiesSection).
│
▼
[6] Reconcile the graph by removing Phase 4-owned nodes and relationships absent from input JSON.
```

**Reconciliation.** MERGE loads do not remove objects omitted from the current input. Without reconciliation, the KG would keep the union of previous loads instead of matching the current parser output. The loader reconciles only the data it owns.

| Element | Removal condition |
| --- | --- |
| CRPack nodes | crPackId absent from the crpacks input |
| BELONGS_TO_CR_PACK / HAS_CR | The (CR, pack) pair is absent from the input. |
| AFFECTS_CORE_SPEC / AFFECTS_TEST_SPEC / AFFECTS_OM_SPEC | Relationships pointing to a non-hub Spec (hub condition: `specRelease IS NULL`), or (CR, Spec) pairs absent from Other Specs Affected in the input |
| CR reasonForChange / summaryOfChange / consequencesIfNotApproved | Values left on CRs absent from the input. Phase 1 owns the node, so clear only the properties. Otherwise the graph could attribute reasons from an earlier parse to that CR. |
| MODIFIES_SECTION / MODIFIED_BY_CR | (CR, Section) pairs not resolved during this load |
| Phase 4 backfill CR nodes | A `Tdoc` node has the same tdocNumber or the CR is absent from the input. Preserve nodes linked by another stage (for example Email Layer `ANCHORS`) and report their count. |

**Merge duplicate backfill nodes.** If Phase 1 loads a Tdoc with the same tdocNumber after a backfill CR without Phase 1 identity (`:Tdoc` label and `id`), nodes and relationships can be duplicated. The loader first finds and merges the corresponding Tdoc. It also moves relationships created by other stages to the Tdoc, unless a relationship with the same type, other node and properties already exists. If it finds several matching Tdoc nodes, it does not merge them and reports the count. The table's removal criteria apply to ambiguous duplicates and out-of-scope backfill nodes remaining after the merge. Merges precede deletion to preserve relationships.

`--dry-run` makes no KG writes. It reports counts for nodes and relationships that merging and reconciliation would change. An idempotent load yields zero changes in the next `--dry-run`, excluding the count of nodes deliberately retained.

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
| Phase 1 | CR | [P1-V02] | Existing |
| Phase 1 | Spec | [P1-V10] | Existing |
| Phase 3 | Section | [P3-V01] | Existing |
| **Phase 4** | **CRPack** | **[P4-V02]** | Added |
| **Phase 4** | **Extended CR** | **[P4-V03]** | Extended existing instances |
| **Phase 4** | **Dynamically created Spec** | **[P4-V04]** | Created for cross-specification references |
| **Phase 4** | **Section (modifiesSection)** | **[P4-V07]** | Matches between clausesAffected and Sections |

---

### 13. Validation rules

### 13.1 Integrity checks

| Check | Rule | Failure handling |
| --- | --- | --- |
| Duplicate CRPack IDs | crPackId must be unique | Log an error and skip |
| CRPack ID pattern | `RP-\d{6}` | Log an error |
| tsgMeeting pattern | `RAN#\d+` (the parser normalizes the cover notation to this form) | Log an error |
| At least one hasCR link | Each CRPack contains at least one CR | Log an error |
| CR existence | Each hasCR target exists | The current loader extends Phase 1 matches and backfills the rest |
| Duplicate CR reference | A CR belongs to more than one pack | Log an error (Functional violation) |
| Spec existence | Check affectsXXXSpec targets | Dynamically create missing targets |
| Section existence | Check modifiesSection targets | Log missing targets and do not create a relationship |
| CR match | Join CRs by parsed tdocNumber | Apply `MERGE` backfill and duplicate merge rules |

### 13.2 Statistical checks

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | RP directory, pack cover and CR documents | [P4-V02] |
| CR (extended) | `R5-\d{6}` (existing) | CR documents | [P4-V03] |
| Spec (dynamic) | `\d{2}\.\d{3}(-\d+)?` | CR document cross-specification references | [P4-V04] |
| Section (modifiesSection) | — | Parsed clausesAffected | [P4-V07] |

---

### 14. Summary

### 14.1 Instance generation

| Class | ID pattern | Data source | Instance count |
| --- | --- | --- | --- |
| CRPack | `RP-\d{6}` | RP directory, pack cover and CR documents | [P4-V02] |
| CR (extended) | `R5-\d{6}` (existing) | CR documents | [P4-V03] |
| Spec (dynamic) | `\d{2}\.\d{3}(-\d+)?` | CR document cross-specification references | [P4-V04] |
| Section (modifiesSection) | — | Parsed clausesAffected | [P4-V07] |

### 14.2 Relationships generated

| Relationship | Source | Target | Inverse | Measured |
| --- | --- | --- | --- | --- |
| belongsToCRPack | CR | CRPack | hasCR | [P4-V03] |
| hasCR | CRPack | CR | belongsToCRPack | [P4-V03] |
| affectsCoreSpec | CR | Spec | — | — |
| affectsTestSpec | CR | Spec | — | — |
| affectsOMSpec | CR | Spec | — | — |
| modifiesSection | CR | Section | modifiedByCR | [P4-V05] |
| modifiedByCR | Section | CR | modifiesSection | [P4-V05] (same in both directions) |

### 14.3 Instance summary by phase

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Conclusion, Table, Figure |
| Phase-3 | Section, TSTable, TSFigure |
| **Phase 4** | **CRPack ([P4-V02]), extended CR ([P4-V03]), dynamic Spec ([P4-V04]) and Section matches ([P4-V07])** |

---

## Phase 4 ontology design summary

| Item | Details |
| --- | --- |
| **New classes** | CRPack |
| **Extended classes** | CR, Section |

---

## Appendix A: Baseline measurements

> This is the reference table for updating the design's measurements.

> When adding meeting data, check the parsing, loading and CQ validation outputs on that PC and update this table together with its linked documents.

> **Enter measured values after implementation.** Leave the table out until you have measurements rather than filling it with “not measured” rows.

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P4-V01 | Parsed CR documents | 29,438 | Unique. Of 40,920 inputs, 9,614 duplicates, 1,839 TDoc extraction failures, 27 CR folder attachments, one TSG CR directory document and one document without a CR form were excluded. The inputs include 21 unreadable files recorded as open failures and exclude 1,790 pack covers. |
| P4-V02 | CRPack instances | 1,430 | tsgMeeting populated on 1,430/1,430 packs (RAN#78 through RAN#112, 35 meetings) |
| P4-V03 | Extended CR instances | 29,438 | Based on BELONGS_TO_CR_PACK. No duplicate CR nodes with the same tdocNumber. |
| P4-V04 | Dynamically created Specs | 16 | Specs tagged `_dynamic` (169 Specs in total). The loader counts only Specs created during this load, so a repeat load returns 0. |
| P4-V05 | MODIFIES_SECTION relationships | 38,324 | Both directions have the same count (including MODIFIED_BY_CR). Measured in Neo4j. |
| P4-V06 | reasonForChange coverage | 29,420/29,438 (99.9%) | Parser output agrees with the extended values measured in Neo4j |
| P4-V07 | Sections matched to clausesAffected | 13,612 | DISTINCT Section |

### A.2 Implementation CQ validation

> The CQs in Step 1 §3 are the **basis for the ontology design**.
The **validation CQs** below retain the design questions but are arranged to test the implementation.
>

| Item | Design CQs (design §3) | Validation CQs (implementation) |
| --- | --- | --- |
| CQ groups | 4 (CQ1–CQ4) | 4 (CQ1–CQ4) |
| Questions | 15 | 15 |
| Dataset | - | Phase 4 CQ dataset |
| Result file | - | Phase 4 CQ Cypher results |
| Historical validation | - | 15/15 PASS |

Validation CQs map one-to-one to design CQs, with the following details:

- **CQ3-3 (packs by TSG meeting):** Filter by `CRPack.tsgMeeting` for a specific TSG meeting (RAN#111) and return its packs and the number of CRs in each.
- **CQ4-2:** The design asks for the reasons and change summaries of CRs referenced by one Conclusion. The implementation limits the summary to five results. The current CQ uses `ABOUT_TDOC|REFERENCES` to reach CRs from a Conclusion and `REVISED_TO*0..` to retrieve the reasons and summary from the final version.

### A.3 Unmeasured or limited cases

| Item | Current status | Details |
| --- | --- | --- |
| Extract CRPack.tsgMeeting | Implemented | Extracted from the pack cover (§5 CRPack). All 1,430 loaded packs have a value with zero cover conflicts. |
| Packs without covers | 0 (loaded packs) | The ten pack directories without covers also contain no CR documents, so they do not generate CRPacks. |
| LLM natural-language answer report | Not generated | Only direct Cypher validation was performed. Integration belongs to the Query Interface (Phase 6 onward). |
