# Phase 5: Extend the ontology for hardware and software engineers (TRs, part 3)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-5/design-spec/tdoc_ontology_specs(TR).md)

The current 7.0.0 generation, loading and semantic validation follow the [TR source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md). Earlier designs and measurements are retained for historical reference. The current `TRImpact` class records assertions, including `NoChange`. Canonical impact relationships require causal assertions with status `source_verified`. Discussions and recommendations use separate evidence relationships. The current RAN2 inputs preserve the 15 original assertions and one additional source-derived assertion. See the [README](../README.md) for the two verified scopes and saved CQ results.

The working group parser classifies `trStatus` using version, release and living-report rules. Completed describes the research report's status. To determine whether a TS incorporates its findings, check `IMPACTS_SPEC`, `TRImpact` and the linked source. Cypher can traverse relationships in reverse to find TRs for a release without creating a separate inverse relationship. The parser joins the first ten paragraphs of Scope or Conclusions and takes up to 800 characters. `hasTRImpact` allows zero or more links, including NoChange.

## Step 1: Define the domain and scope

> Ontology 101 principle
>
>
> Begin by deciding what the ontology covers and how its users will use it.
>

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**The structure of 3GPP RAN2 Technical Reports (TRs) and their relationships to Technical Specifications (TSs)**

### 1.2 For what are we going to use the ontology?

**Extend the Phase 1–4 ontology** to support:

- TR-to-TS traceability: identify specifications that incorporate findings from TR studies
- Analysis by impact type, including NewTS, NewSection and ExtendSection
- Search over TR Scope and Conclusions
- Links from TRs to existing Phase 1–4 WorkItems and Companies

### 1.3 Who will use and maintain the ontology?

| User | Main needs |
| --- | --- |
| **Standards engineers** | Refer to TR findings and trace what is incorporated in a TS |
| **Hardware and software engineers** | Understand the research behind a technology |
| **Strategy and planning teams** | Analyze technology trends and anticipate future TS changes |
| **Intellectual property and patent teams** | Locate evidence of technical contributions in TR Conclusions |

### 1.4 Data sources

| Phase | Data sources | Historical status |
| --- | --- | --- |
| Phase 1 | Tdoc_list (Excel) | Built |
| Phase 2 | Final Report (Word) | Built |
| Phase 3 | 14 TS documents (Word) | Built |
| Phase 4 | CR bodies (Word) | Built |
| **Phase 5** | **[P5-V01] TR documents (Word, all .docx)** | New |

### 1.5 Prerequisites

> This ontology extends Phases 1–4.
>
> - Preserve all classes, relationships and instances from Phases 1–4.
> - Add TR document information in Phase 5 and link it to existing TS and CR data.
> - Ensure all existing CQs remain answerable.

### 1.6 Characteristics of RAN2 data

| Item | RAN2 | Evidence |
| --- | --- | --- |
| TR count | [P5-V01] | Appendix A |
| File format | **All .docx**, so no conversion was needed | Preliminary scan |
| Conclusions section | Present in most TRs | Motivates the parser fallback |
| Impact section | Present in some TRs | Motivates conditional extraction |
| Cross-references between TRs | No references within the corpus, so CQ5 was expected to return zero | Inspection of References sections |
| Version extraction | Some TRs give versions explicitly; the rest use the filename code | Requires parsing the filename code |
| Release range | **Rel-14 through Rel-19** | Preliminary scan |
| ImpactType enum | NewTS / NewSection / ExtendSection / NoChange | Defined in §3.2 |

> **The measured corpus had no cross-references between included TRs.** The parser located the References sections in all eight RAN2 TRs, but none of the cited reports was part of that corpus. This was measured by `extract_tr_references` in `01_parse_tr_docs.py`, so a zero-result CQ5 lookup is expected for that scope.

---

### 2. Scope

### 2.1 Included

| Category | Included | Compared to Phases 1–4 |
| --- | --- | --- |
| **TR metadata** | TR number, version, release and status | **New** |
| **Main TR sections** | Summaries of Scope and Conclusions | **New** |
| **TR-to-TS impact** | ImpactType, target TS and section | **New** |
| **TR references** | Other TRs referenced by a TR | **New** (measurements in Appendix A) |
| **WorkItem links** | TR ↔ WorkItem | **Extended** |

### 2.2 Excluded

| Excluded content | Reason |
| --- | --- |
| Entire TR body text | Vector database |
| Detailed evaluation methodology | Vector database |
| Performance tables and measurements | Vector database |
| Annex details | Vector database |

### 2.3 Graph database and vector database responsibilities

| Graph DB (Phase-5) | Vector DB |
| --- | --- |
| TR metadata (number, version, release and status) | Full TR body text |
| Short TR Scope and Conclusions summaries (1–10 sentences in the original design) | Evaluation and performance details |
| TR-to-TS impact relationships | Numerical simulation results |
| References between TRs | Annex details |

**Join keys** are `trNumber` (for example, `38.825`) and `specNumber` (for example, `38.331`).

**Why these values belong in the graph database:**

- The original design treated Scope and Conclusions as short metadata summaries of 1–10 sentences.
- CQ answers use these properties directly through Text-to-Cypher queries.
- These serve the same purpose as Phase 4's `summaryOfChange`.

---

### 3. Terminology

| Term | Definition | Ontology | Example |
| --- | --- | --- | --- |
| **TR** | Technical Report (informative research report) | TechnicalReport (Phase 5) | 38.825 |
| **TS** | Technical Specification (normative technical specification) | Spec (Phase 1) | 38.331 |
| **ImpactType** | Category of impact asserted by a TR with respect to a TS | Enum (Phase 5) | NewTS, ExtendSection and others |
| **TRStatus** | Current classification of a TR | Enum (Phase 5) | Draft, Completed, Living |

### 3.1 Distinctions

| Terms | Distinction |
| --- | --- |
| TR vs. TS | A TR is an informative research report. A TS is a normative technical specification. |
| Spec vs. TS | Spec is the Phase 1 class name for a TS, which is the official 3GPP term. |
| TR vs. TDoc | A TR is a type of standards document. A TDoc is a meeting contribution. |

### 3.2 ImpactType definitions

| ImpactType | Meaning | RAN2 example from the original design |
| --- | --- | --- |
| **NewTS** | Creates a new TS | 38.804 → 38.300, 38.331, 38.321, 38.306 |
| **NewSection** | Adds a section to an existing TS | No example in the RAN2 data |
| **ExtendSection** | Extends an existing TS section | 38.744 → 38.331 (AI/ML Mobility) |
| **NoChange** | Research or background material without a TS change | 38.832 (RAN Slicing) |

### 3.3 TRStatus definitions

| TRStatus | Meaning | RAN2 example |
| --- | --- | --- |
| **Draft** | Research is in progress | No example in the RAN2 data |
| **Completed** | Research report classified as complete. Check linked evidence separately for adoption in a TS. | 38.825 (IIoT), 38.836 (Sidelink Relay) |
| **Living** | Updated on an ongoing basis, for example for evaluations | The original design recorded no example. See the [TR list in the README](../README.md#tr-inventory) for current classifications. |

---

### 4. Competency Questions

### CQ1: TR research status

| # | Question |
| --- | --- |
| 1-1 | Which TRs were completed for a given release? |
| 1-2 | What is the Scope of a TR? |
| 1-3 | What are the Conclusions of a TR? |
| 1-4 | Which TRs are in progress (Draft)? |

### CQ2: Trace TS impact (primary use case)

| # | Question |
| --- | --- |
| 2-1 | Which TSs did a given TR affect? |
| 2-2 | What is the ImpactType of a given TR? |
| 2-3 | Which TRs led to a new TS (ImpactType = NewTS)? |
| 2-4 | Which TRs extended an existing TS section (ImpactType = ExtendSection)? |
| 2-5 | Which TRs affected a given TS (reverse lookup)? |

### CQ3: Impact by technology

| # | Question |
| --- | --- |
| 3-1 | Which TSs did IIoT study TR 38.825 affect? |
| 3-2 | How did Sidelink Relay study TR 38.836 affect TSs 38.300 and 38.321? |
| 3-3 | How did IAB study TR 38.874 affect TS 38.300, and what did it change? |

### CQ4: Research impact by release

| # | Question |
| --- | --- |
| 4-1 | Which TRs target Rel-17, and what impact type does each record? |
| 4-2 | What are the status and Scope of AI/ML Mobility study TR 38.744? |
| 4-3 | What did XR Enhancement study TR 38.835 conclude, and what was incorporated in a TS? |

### CQ5: References between TRs

| # | Question |
| --- | --- |
| 5-1 | Which other TRs does a given TR reference? |
| 5-2 | Which other TRs reference a given TR (reverse lookup)? |
| 5-3 | What are the top N most-referenced TRs? |

> The parser found References sections in all eight RAN2 TRs. `extract_tr_references` in `01_parse_tr_docs.py` measured zero cited TRs within that corpus. CQ5 therefore expects zero results, and the dataset declares this using `allow_zero` and `absent_by_design: relationship:REFERENCES_TR`.

---

### 5. CQ result rules

### 5.1 Default sort order

| CQ group | Primary sort | Secondary sort |
| --- | --- | --- |
| CQ1. TR research status | Release DESC | TR number ASC |
| CQ2. Trace TS impact | ImpactType ASC | TR number ASC |
| CQ3. Impact by technology | TR number ASC | Section number ASC |
| CQ4. Research impact by release | Release DESC | TR number ASC |
| CQ5. References between TRs | Reference count DESC | TR number ASC |

### 5.2 Default result limits

| CQ type | Default |
| --- | --- |
| Single-item lookup | 1 |
| List lookup | 10 |
| Top N lookup | 10 |

---

### 6. Constraints

| Item | Constraint | Notes |
| --- | --- | --- |
| **TR-to-TS impact** | The original input was a manually curated CSV with [P5-V02] rows. The SPECTRA-native TSG_RAN workflow records source evidence for candidate assertions. | `tr_impact_mapping.csv` |
| **References between TRs** | Inspection of References sections found zero in-corpus links | No RAN2 TR in this scope cited another TR in the corpus |
| **TR scope** | [P5-V01] RAN2 TRs (38.7xx and 38.8xx) | |
| **TR version** | The original build used only the latest version | Version history was outside that build |
| **Version extraction** | Some versions appear in text; others use the filename code | Requires parsing the filename code |

---

### 7. CQ summary

| CQ group | Purpose |
| --- | --- |
| CQ1. TR research status | TR metadata |
| CQ2. Trace TS impact | **Core: follow research results to specifications** |
| CQ3. Impact by technology | Combined TS impact of TRs in a technology area |
| CQ4. Research impact by release | Research by release and technology |
| CQ5. References between TRs | TR reference network, expected to yield zero results in this RAN2 scope |

---

## Step 2: Consider reusing existing ontologies

> Ontology 101 principle
>
>
> Review existing ontologies first and reuse the parts that fit the new domain.
>

---

### 1. Review Candidates for Reuse

### 1.1 Existing SPECTRA ontology (Phases 1–4)

| Phase | Main classes | Phase 5 integration |
| --- | --- | --- |
| **Phase 1** | Spec, Release, WorkItem | Links to Spec (TR→TS) and reuses Release |
| **Phase 2** | Resolution, Table | Indirect link (TR→TS→CR→Resolution) |
| **Phase 3** | Section, TSTable, TSFigure | Links to Section (TR→Section) |
| **Phase 4** | CRPack, CR extensions | Indirect link (TR→TS→CR) |

### 1.2 External ontologies

| Ontology | Review result |
| --- | --- |
| Dublin Core | Partial reference for title, identifier and references |
| BIBO | Partial reference for report and status |
| FOAF / SKOS | Outside Phase 5 scope |

---

### 2. Design decision: Spec vs. TechnicalReport

### 2.1 Existing Phase 1 Spec class

```
Spec (Phase 1 definition)
├── specNumber: String (e.g., "38.331")
└── specVersion: String (optional)
```

**Characteristics of Phase 1 Spec**

- Target of a CR's `modifies` relationship, representing the TS changed by that CR.
- A `specType` property was not needed to distinguish a TS from a TR.

### 2.2 TR-specific properties

| Property | Needed for TRs? | Needed for TSs? | Meaning |
| --- | --- | --- | --- |
| scope | Yes | No | Summary of the research scope |
| conclusions | Yes | No | Summary of research conclusions |
| trStatus | Yes | No | Draft, Completed, Living |
| impactType | Yes | No | NewTS, ExtendSection and others |

### 2.3 Compare the modeling options

| Option | Description | Advantage | Trade-off |
| --- | --- | --- | --- |
| **A. Spec subclass** | TechnicalReport rdfs:subClassOf Spec | Existing Spec queries would still work | Mixes TR-specific `scope` and `conclusions` with specifications |
| **B. Spec with specType** | Add a specType property to Spec | Keeps a single class | Requires a WHERE filter in every existing query |
| **C. Separate class** | TechnicalReport is independent | Keeps concepts separate and permits TR-specific constraints | Adds a class |

| Criterion | TR | TS | Different? |
| --- | --- | --- | --- |
| Additional properties | scope, conclusions, trStatus | None | Yes |
| Constraints | Draft/Completed/Living | Version-based | Yes |
| Relationships | IMPACTS→TS, REFERENCES→TR | Subject to modification by a CR | Yes |

### 2.4 Apply the Ontology 101 principle

> Define a separate class when the entities have different constraints, properties or relationships.

A TR differs from a TS on all three criteria, so a **separate class** fits the Ontology 101 principle.

### 2.5 Decision on specType

**Keep Spec as the TS class and omit specType.**

- Adding specType to the Phase 1 Spec class would require a `WHERE s.specType = 'TS'` condition in all existing Phases 1–4 CQs.
- The original scope included at most a few dozen TRs and TSs, so a shared superclass added little value.
- **Option C** creates a separate TechnicalReport class.

---

### 3. Reuse from Phases 1–4

### 3.1 Spec class (Phase 1)

- The Phase 1 Spec class continues to represent TSs.
- A TR-to-TS impact assertion refers to a TS through `TRImpact --impactsSpec--> Spec`.

### 3.2 WorkItem class (Phase 1)

- A TR is linked to a Study Item (SI) or Work Item (WI).
- **Reuse WorkItem** and add a relationship from TR to WorkItem.

### 3.3 Section class (Phase 3)

- A TR can affect a specific section of a TS.
- **Reuse Section** as an optional target from TRImpact.

---

### 4. Reuse and new elements

| Element | Decision | Reason |
| --- | --- | --- |
| **TechnicalReport** | New class | TR-specific properties |
| **TRImpact** | New class | Represents an impact assertion about a TS as a node |
| **TRStatus** | New enum | Draft, Completed, Living |
| **ImpactType** | New enum | NewTS, NewSection, ExtendSection, NoChange |
| **Spec** | Reuse | Phase 1 |
| **Section** | Reuse | Phase 3 |
| **WorkItem** | Reuse | Phase 1 |
| **Release** | Reuse | Phase 1 |

---

### 5. Relationships between classes (design draft)

```
[TechnicalReport] --hasTRImpact--> [TRImpact] --impactsSpec--> [Spec]
                  --referencesTR--> [TechnicalReport]
                  --relatedToWorkItem--> [WorkItem]
                  --targetRelease--> [Release]

[TRImpact] --impactsSection--> [Section] (optional)
```

### 5.1 Why represent an impact relationship as a TRImpact node?

The design represents TR-to-TS impact as a **TRImpact instance**, rather than using only the `impactsSpec` object property.

| Reason | Explanation |
| --- | --- |
| **Properties of an assertion** | An impact assertion has its own impactType, impactDescription and other properties. |
| **Many-to-many relationships** | One TR can affect several TSs, with a different type of impact for each. |
| **Optional section target** | The assertion can also link to a Section, which a single direct object property cannot express on its own. |
| **CQ support** | To ask which TSs TR 38.825 affected and in what way, query its TRImpact nodes. |

> A separate TRImpact node provides an explicit place to record impactType and other properties of the assertion.

---

### 6. Summary

| Category | Items | Origin |
| --- | --- | --- |
| **Reused** | Spec, Section, WorkItem, Release | Phases 1–3 |
| **New** | TechnicalReport, TRImpact, TRStatus, ImpactType | Phase 5 |

---

## Step 3: List important terms

> Ontology 101 principle
>
>
> List the terms the ontology must describe to its users.
>

---

### 1. Goal of Step 3

List every term used by the Phase 5 ontology and classify it as a class, property or enum.

---

### 2. Term inventory

### 2.1 Class candidates

| Term | Data source | Can it be populated? | Notes |
| --- | --- | --- | --- |
| **TechnicalReport** | Full TR document | Yes | New in Phase 5 |
| **TRImpact** | CSV analysis | Yes | New in Phase 5, represents the assertion as a node |

### 2.2 Candidate data properties for TechnicalReport

| Term | Type | Required | Notes |
| --- | --- | --- | --- |
| trNumber | String | Yes | Example: "38.825" |
| trVersion | String | Yes | Example: "16.0.0" |
| trTitle | String | Yes | Example: "Example study report" |
| trStatus | TRStatus | ✅ | Draft, Completed, Living |
| scope | String | No | Scope summary |
| conclusions | String | No | Conclusions summary, when available |
| studyItemRpNumber | String | No | RP-xxxxxx pattern |
| workItemRpNumber | String | No | RP-xxxxxx pattern |

### 2.3 Candidate data properties for TRImpact

| Term | Type | Required | Notes |
| --- | --- | --- | --- |
| trImpactId | String | Yes | Unique TRImpact identifier |
| impactType | ImpactType | ✅ | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | No | Affected section number as text |
| impactDescription | String | No | Impact description |

### 2.4 Candidate object properties

**TechnicalReport**

| Term | Domain | Range | Inverse |
| --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | impactOfTR |
| referencesTR | TR | TR | referencedByTR |
| referencedByTR | TR | TR | referencesTR |
| relatedToWorkItem | TR | WorkItem | hasRelatedTR |
| targetRelease | TR | Release | — |

**TRImpact**

| Term | Domain | Range | Inverse |
| --- | --- | --- | --- |
| impactOfTR | TRImpact | TR | hasTRImpact |
| impactsSpec | TRImpact | Spec | specImpactedBy |
| specImpactedBy | Spec | TRImpact | impactsSpec |
| impactsSection | TRImpact | Section | sectionImpactedBy |
| sectionImpactedBy | Section | TRImpact | impactsSection |

**Inverse relationship for WorkItem**

| Term | Domain | Range | Inverse |
| --- | --- | --- | --- |
| hasRelatedTR | WorkItem | TR | relatedToWorkItem |

### 2.5 Candidate enums

**TRStatus:** Draft, Completed, Living

**ImpactType:** NewTS, NewSection, ExtendSection, NoChange

### 2.6 Existing terms reused from Phases 1–4

| Term | Origin | Use in Phase 5 |
| --- | --- | --- |
| Spec | Phase 1 | Target of impactsSpec (a TS) |
| Section | Phase 3 | Target of impactsSection |
| WorkItem | Phase 1 | Target of relatedToWorkItem |
| Release | Phase 1 | Target of targetRelease |

---

### 3. Terms needed for each CQ

| CQ | Required terms |
| --- | --- |
| 1-1 | TechnicalReport, targetRelease, trStatus |
| 1-2 | TechnicalReport, trNumber, scope |
| 1-3 | TechnicalReport, trNumber, conclusions |
| 1-4 | TechnicalReport, trStatus |
| 2-1 | TR, hasTRImpact, TRImpact, impactsSpec, Spec |
| 2-2 | TR, hasTRImpact, TRImpact, impactType |
| 2-3 | TR, hasTRImpact, TRImpact, impactType (=NewTS) |
| 2-4 | TR, hasTRImpact, TRImpact, impactType (=ExtendSection) |
| 2-5 | Spec, specImpactedBy, TRImpact, impactOfTR, TR |
| 3-1~3-3 | TR, hasTRImpact, TRImpact, impactsSpec, impactsSection, impactDescription |
| 4-1~4-3 | TR, targetRelease, trStatus, scope, conclusions, hasTRImpact |
| 5-1~5-3 | TR, referencesTR, referencedByTR |

---

### 4. Summary

### 4.1 Term categories

| Area | Result |
| --- | --- |
| New class candidates | TechnicalReport, TRImpact |
| Data property candidates | See §§2.2 and 2.3 |
| Object property candidates | See §2.4 |
| Enum candidates | TRStatus, ImpactType (see §2.5) |
| Reused classes | Spec, Section, WorkItem, Release |

### 4.2 New and reused terms

| Category | Terms |
| --- | --- |
| **New in Phase 5** | TechnicalReport, TRImpact, trNumber through workItemRpNumber, trImpactId through impactDescription, hasTRImpact through sectionImpactedBy, TRStatus, ImpactType |
| **Reused from Phases 1–4** | Spec, Section, WorkItem, Release, targetRelease |

### 4.3 Inverse properties

| Forward | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasTRImpact | impactOfTR | TR ↔ TRImpact |
| impactsSpec | specImpactedBy | TRImpact ↔ Spec |
| impactsSection | sectionImpactedBy | TRImpact ↔ Section |
| referencesTR | referencedByTR | TR ↔ TR |
| relatedToWorkItem | hasRelatedTR | TR ↔ WorkItem |

### 4.4 Validation

| Check | Result |
| --- | --- |
| Do the listed terms support all CQs? | Yes |
| Are inverse relationships available where CQs need them? | Yes |
| Can the terms be populated from TR documents? | Yes, with some manually prepared CSV data |
| Are they within the scope defined in Step 1? | Yes |
| Are these terms consistent with the decisions in Step 2? | ✅ |

---

## Step 4: Define classes and hierarchies

> Ontology 101 principle
>
>
> Define the classes and how they fit into a hierarchy.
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

### 2.1 Check class candidates

| Term | Multiple instances? | Independent object? | Classification |
| --- | --- | --- | --- |
| **TechnicalReport** | Yes ([P5-V01]) | Yes | Class |
| **TRImpact** | Yes ([P5-V02]) | Yes | Class representing an assertion |

### 2.2 Attribute Terms

| Term | Classification | Representation |
| --- | --- | --- |
| trNumber, trVersion, trTitle, trStatus | ❌ | Step 5 Data Property |
| scope, conclusions | ❌ | Step 5 Data Property |
| studyItemRpNumber, workItemRpNumber | ❌ | Step 5 Data Property |
| impactType, affectedSection, impactDescription | ❌ | Step 5 Data Property |

### 2.3 Relationship Terms

| Term | Classification | Representation |
| --- | --- | --- |
| hasTRImpact, impactOfTR | ❌ | Step 5 Object Property |
| impactsSpec, specImpactedBy | ❌ | Step 5 Object Property |
| impactsSection, sectionImpactedBy | ❌ | Step 5 Object Property |
| referencesTR, referencedByTR | ❌ | Step 5 Object Property |
| relatedToWorkItem, hasRelatedTR | ❌ | Step 5 Object Property |
| targetRelease | ❌ | Step 5 Object Property |

### 2.4 Classifying enum candidates

| Term | Classification | Representation |
| --- | --- | --- |
| TRStatus | No | Enum defined in Step 6 |
| ImpactType | No | Enum defined in Step 6 |

---

### 3. New Phase 5 classes

### 3.1 TechnicalReport class

| Item | Definition |
| --- | --- |
| **Definition** | 3GPP RAN2 Technical Report |
| **Superclass** | None, independent class |
| **Subclasses** | None |
| **Instance count** | [P5-V01] |
| **Identifier** | trNumber (e.g., "38.825") |

### 3.2 TRImpact class

| Item | Definition |
| --- | --- |
| **Definition** | A node representing an assertion about a TR's impact on a TS or section |
| **Superclass** | None, independent class |
| **Subclasses** | None |
| **Instance count** | [P5-V02], excluding NoChange in this historical count |
| **Identifier** | trImpactId (composite key) |

---

### 4. Review the class hierarchy

### 4.1 Should TechnicalReport have subclasses?

| Candidate | Additional properties? | Different relationships? | Subclass needed? |
| --- | --- | --- | --- |
| StudyItem TR | No | No | No |
| Channel Model TR | No | No | No |

**Decision:** Use `trStatus` and `impactType` for distinctions without adding subclasses.

### 4.2 Should TRImpact have subclasses?

| Candidate | Additional properties? | Different relationships? | Subclass needed? |
| --- | --- | --- | --- |
| NewTSImpact | No | No | No |
| ExtendSectionImpact | No | No | No |

**Decision:** Use the `impactType` enum to distinguish impact types without adding subclasses.

### 4.3 Relationship between TechnicalReport and Spec

TechnicalReport and Spec are independent classes, as decided in Step 2.

---

### 5. Class diagram

```
┌────────────────────────────────────────────────────────────────────┐
│                    RAN2 TR ontology (Phase 5)                      │
├────────────────────────────────────────────────────────────────────┤
│                                                                    │
│  [New in Phase 5]                                                  │
│                                                                    │
│  TechnicalReport                                                   │
│  ├── hasTRImpact ────────▶ TRImpact                                 │
│  ├── referencesTR ───────▶ TechnicalReport (RAN2: 0 in-corpus links) │
│  ├── relatedToWorkItem ──▶ WorkItem (Phase 1)                        │
│  └── targetRelease ──────▶ Release (Phase 1)                         │
│                                                                    │
│  TRImpact                                                          │
│  ├── impactsSpec ──────▶ Spec (Phase 1)                             │
│  └── impactsSection ───▶ Section (Phase 3, optional)                │
│                                                                    │
└────────────────────────────────────────────────────────────────────┘
```

---

### 6. Class summary

### 6.1 New Phase 5 classes

| Class | Inheritance | Instance count | Description |
| --- | --- | --- | --- |
| **TechnicalReport** | None | [P5-V01] | 3GPP TR document |
| **TRImpact** | None | [P5-V02] | Node representing a TR-to-TS impact assertion |

### 6.2 Terms represented without classes

| Term | Reason | Representation |
| --- | --- | --- |
| trNumber through workItemRpNumber | Attribute values | Data properties in Step 5 |
| TRStatus, ImpactType | Enum values | Enums in Step 6 |
| hasTRImpact through targetRelease | Relationships | Object properties in Step 5 |

### 6.3 Cumulative class list

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table |
| Phase-3 | Section, TSTable, TSFigure |
| Phase-4 | CRPack |
| **Phase-5** | **TechnicalReport, TRImpact** |

---

## Step 5: Define properties (slots)

> Ontology 101 principle
>
>
> Define the properties of each class.
>

---

### 1. Property types

| Type | Description | Example |
| --- | --- | --- |
| **Data property** | Attribute value | trNumber, impactType |
| **Object property** | Relationship to another object | hasTRImpact, impactsSpec |
| **Inverse property** | Relationship in the opposite direction | hasTRImpact ↔ impactOfTR |

---

### 2. TechnicalReport properties

### 2.1 Data Property

| Property | Type | Description | Data source |
| --- | --- | --- | --- |
| trNumber | String | TR number | Folder name (e.g., "38.825") |
| trVersion | String | TR version | Document text or filename code |
| trTitle | String | TR title | Document cover |
| trStatus | TRStatus | TR status | Version and living TR rules in the parser (Step 7, §6.1) |
| scope | String | Scope summary | Text after the Heading 1 titled "Scope" |
| conclusions | String | Conclusions summary | Text after the Heading 1 titled "Conclusions" |
| studyItemRpNumber | String | Study Item RP number | RP-\d{6} associated with paragraph markers for SID or Study Item (§6.1) |
| workItemRpNumber | String | Work Item RP number | RP-\d{6} associated with paragraph markers for WID or Work Item (§6.1) |

### 2.2 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasTRImpact | TRImpact | impactOfTR | Impact assertions associated with a TR |
| referencesTR | TechnicalReport | referencedByTR | Another TR referenced by this TR |
| referencedByTR | TechnicalReport | referencesTR | Other TRs that reference this TR (inverse) |
| relatedToWorkItem | WorkItem | hasRelatedTR | WorkItem linked to this TR |
| targetRelease | Release | — | Release targeted by the TR |

---

### 3. TRImpact properties

### 3.1 Data Property

| Property | Type | Description | Data source |
| --- | --- | --- | --- |
| trImpactId | String | Unique TRImpact ID | Generated from {trNumber}-{specNumber} |
| impactType | ImpactType | Type of impact | CSV values such as NewTS and ExtendSection |
| affectedSection | String | Affected section number | Optional CSV field |
| impactDescription | String | Description of impact | CSV |

### 3.2 Object Property

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| impactOfTR | TechnicalReport | hasTRImpact | Source TR (inverse) |
| impactsSpec | Spec | specImpactedBy | Affected TS |
| impactsSection | Section | sectionImpactedBy | Affected Section (optional) |

---

### 4. Inverse properties on reused classes

### 4.1 Inverse property on Spec (Phase 1)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| specImpactedBy | TRImpact | impactsSpec | Impact assertions targeting the TS |

### 4.2 Inverse property on Section (Phase 3)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| sectionImpactedBy | TRImpact | impactsSection | Impact assertions targeting the Section |

### 4.3 Inverse property on WorkItem (Phase 1)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasRelatedTR | TechnicalReport | relatedToWorkItem | TR linked to the WorkItem |

---

### 5. Complete list of Phase 5 data properties

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | trNumber | TR | String | TR number |
| 2 | trVersion | TR | String | TR version |
| 3 | trTitle | TR | String | TR title |
| 4 | trStatus | TR | TRStatus | TR status |
| 5 | scope | TR | String | Scope summary |
| 6 | conclusions | TR | String | Conclusions summary |
| 7 | studyItemRpNumber | TR | String | Study Item RP number |
| 8 | workItemRpNumber | TR | String | Work Item RP number |
| 9 | trImpactId | TRImpact | String | Impact ID |
| 10 | impactType | TRImpact | ImpactType | Type of impact |
| 11 | affectedSection | TRImpact | String | Affected section |
| 12 | impactDescription | TRImpact | String | Description of impact |

> The table lists the new data properties.

---

### 6. Complete list of Phase 5 object properties

| # | Property | Domain | Range | Inverse | Description |
| --- | --- | --- | --- | --- | --- |
| 1 | hasTRImpact | TR | TRImpact | impactOfTR | TR→TRImpact |
| 2 | impactOfTR | TRImpact | TR | hasTRImpact | TRImpact→TR (inverse) |
| 3 | impactsSpec | TRImpact | Spec | specImpactedBy | TRImpact→Spec |
| 4 | specImpactedBy | Spec | TRImpact | impactsSpec | Spec→TRImpact (inverse) |
| 5 | impactsSection | TRImpact | Section | sectionImpactedBy | TRImpact→Section |
| 6 | sectionImpactedBy | Section | TRImpact | impactsSection | Section→TRImpact (inverse) |
| 7 | referencesTR | TR | TR | referencedByTR | TR→TR reference |
| 8 | referencedByTR | TR | TR | referencesTR | TR→TR inverse reference |
| 9 | relatedToWorkItem | TR | WorkItem | hasRelatedTR | TR→WI |
| 10 | hasRelatedTR | WorkItem | TR | relatedToWorkItem | WI→TR (inverse) |
| 11 | targetRelease | TR | Release | — | TR→Release |

> The table lists the new object property structure. The domain of Phase 1's targetRelease is extended.

---

### 7. Inverse properties

| Forward | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasTRImpact | impactOfTR | TR ↔ TRImpact |
| impactsSpec | specImpactedBy | TRImpact ↔ Spec |
| impactsSection | sectionImpactedBy | TRImpact ↔ Section |
| referencesTR | referencedByTR | TR ↔ TR |
| relatedToWorkItem | hasRelatedTR | TR ↔ WorkItem |

---

### 8. Properties by class

| Class | Data Property | Object Property |
| --- | --- | --- |
| TechnicalReport | trNumber, trVersion, trTitle, trStatus, scope, conclusions, studyItemRpNumber, workItemRpNumber | hasTRImpact, referencesTR, referencedByTR, relatedToWorkItem, targetRelease |
| TRImpact | trImpactId, impactType, affectedSection, impactDescription | impactOfTR, impactsSpec, impactsSection |
| Spec (inverse property added) | — | specImpactedBy |
| Section (inverse property added) | — | sectionImpactedBy |
| WorkItem (inverse property added) | — | hasRelatedTR |

---

### 9. Check CQ coverage

| CQ | Required properties | Defined? |
| --- | --- | --- |
| CQ1-1~1-4 | trNumber, trStatus, scope, conclusions, targetRelease | ✅ |
| CQ2-1~2-5 | hasTRImpact, impactsSpec, impactType, specImpactedBy | ✅ |
| CQ3-1~3-3 | hasTRImpact, impactsSpec, impactsSection, impactDescription | ✅ |
| CQ4-1~4-3 | targetRelease, trStatus, scope, conclusions, hasTRImpact | ✅ |
| CQ5-1~5-3 | referencesTR, referencedByTR | ✅ |

**The schema covers all CQs in §4.**

---

## Step 6: Define property constraints (facets) in the original design

> Ontology 101 principle
>
>
> Set the constraints for each property.
>

---

### 1. Goal of Step 6

Use **facets** to constrain Step 5 properties and keep their values consistent.

---

### 2. Types of facets

| Facet | Meaning | Notation |
| --- | --- | --- |
| **Cardinality** | Number of values allowed for a property | 1, 0..1, 1..*, 0..* |
| **Required** | Whether a value is required | Yes / No |
| **Functional** | At most one value | FP Yes / No |
| **InverseFunctional** | At most one subject for a given value | IFP Yes / No |
| **Inverse** | Corresponding inverse property | Inverse property name |
| **Pattern** | Format of a value | Regular expression |
| **Enum** | Allowed values | Enumerated values |

### 2.1 Cardinality notation

| Notation | Meaning | Example |
| --- | --- | --- |
| 1 | Exactly one (required, single) | trNumber |
| 0..1 | Zero or one (optional, single) | conclusions |
| 1..* | One or more (required, multiple allowed) | hasTRImpact in the original comparison; see §5 for the actual constraint |
| 0..* | Zero or more (optional, multiple allowed) | referencesTR |

---

### 3. Enum definitions

### 3.1 TRStatus Enum

| Value | Meaning | RAN2 TRs in this design |
| --- | --- | --- |
| **Draft** | Research is in progress | None in this scope |
| **Completed** | Research report classified as complete. Check linked evidence separately for adoption in a TS. | 38.804, 38.822, 38.825, 38.832, 38.835, 38.836, 38.874 |
| **Living** | Updated on an ongoing basis | 38.744 (AI/ML Mobility, Rel-19) |

### 3.2 ImpactType Enum

| Value | Meaning |
| --- | --- |
| **NewTS** | Creates a new TS |
| **NewSection** | Adds a new section to an existing TS |
| **ExtendSection** | Extends an existing TS section |
| **NoChange** | Records no TS change |

---

### 4. TechnicalReport Data Property Facet

| Property | Cardinality | Required | FP | Pattern | Notes |
| --- | --- | --- | --- | --- | --- |
| trNumber | 1 | ✅ | ✅ | `^\d{2}\.\d{3}$` | Identifier |
| trVersion | 1 | ✅ | ✅ | `^\d+\.\d+\.\d+$` | Example: "16.0.0" |
| trTitle | 1 | ✅ | ✅ | — | Document title |
| trStatus | 1 | ✅ | ✅ | TRStatus Enum | Draft/Completed/Living |
| scope | 0..1 | ❌ | ✅ | — | Scope summary |
| conclusions | 0..1 | ❌ | ✅ | — | Conclusions summary, when available |
| studyItemRpNumber | 0..1 | ❌ | ✅ | `^RP-\d{6}$` | Study Item RP number |
| workItemRpNumber | 0..1 | ❌ | ✅ | `^RP-\d{6}$` | Work Item RP number |

---

### 5. TechnicalReport Object Property Facet

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| hasTRImpact | 0..* | ❌ | ❌ | impactOfTR | TR → TRImpact |
| referencesTR | 0..* | ❌ | ❌ | referencedByTR | TR → TR |
| referencedByTR | 0..* | ❌ | ❌ | referencesTR | TR → TR |
| relatedToWorkItem | 0..* | ❌ | ❌ | hasRelatedTR | TR → WorkItem |
| targetRelease | 1 | ✅ | ❌ | — | TR → Release |

> **hasTRImpact** has a current cardinality of 0..*. The current generator treats `NoChange` as an assertion when it appears in the input. The original design used TR 38.832 as its `NoChange` example and allowed zero links because it did not create instances for that value.

---

### 6. TRImpact Data Property Facet

| Property | Cardinality | Required | FP | Pattern | Notes |
| --- | --- | --- | --- | --- | --- |
| trImpactId | 1 | ✅ | ✅ | `^\d{2}\.\d{3}-\d{2}\.\d{3}$` | Composite key: {trNumber}-{specNumber} |
| impactType | 1 | ✅ | ✅ | ImpactType Enum | NewTS, ExtendSection and others |
| affectedSection | 0..1 | ❌ | ✅ | — | Optional affected section number |
| impactDescription | 0..1 | ❌ | ✅ | — | Optional description of the impact |

---

### 7. TRImpact Object Property Facet

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| impactOfTR | 1 | ✅ | ❌ | hasTRImpact | TRImpact → TR |
| impactsSpec | 1 | ✅ | ❌ | specImpactedBy | TRImpact → Spec |
| impactsSection | 0..1 | ✅ | ❌ | sectionImpactedBy | TRImpact → Section |

> **impactOfTR** is functional. Each TRImpact belongs to exactly one TR.
> **impactsSpec** is functional in this original design. Each TRImpact targets exactly one Spec.
> **impactsSection** is optional. Create the link only when the CSV supplies a section number.

---

### 8. Object property facets on reused classes

### 8.1 Inverse property on Spec (Phase 1)

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| specImpactedBy | 0..* | ❌ | ❌ | impactsSpec | Spec → TRImpact |

### 8.2 Inverse property on Section (Phase 3)

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| sectionImpactedBy | 0..* | ❌ | ❌ | impactsSection | Section → TRImpact |

### 8.3 Inverse property on WorkItem (Phase 1)

| Property | Cardinality | FP | IFP | Inverse | Domain → Range |
| --- | --- | --- | --- | --- | --- |
| hasRelatedTR | 0..* | ❌ | ❌ | relatedToWorkItem | WorkItem → TR |

---

### 9. Required properties

| Class | Required properties |
| --- | --- |
| **TechnicalReport** | trNumber, trVersion, trTitle, trStatus, targetRelease |
| **TRImpact** | trImpactId, impactType, impactOfTR, impactsSpec |

---

### 10. Functional and inverse-functional properties

| Property | FP | IFP | Reason |
| --- | --- | --- | --- |
| trNumber | ✅ | — | One number per TR |
| trImpactId | ✅ | — | One ID per impact assertion |
| impactOfTR | ✅ | ❌ | Each assertion belongs to one TR |
| impactsSpec | ✅ | ❌ | Each assertion targets one Spec in the original design |
| targetRelease | ✅ | ❌ | One target release per TR |

---

### 11. Summary of inverse properties

| Forward | Inverse | FP/IFP |
| --- | --- | --- |
| hasTRImpact | impactOfTR | —/— |
| impactsSpec | specImpactedBy | FP/— |
| impactsSection | sectionImpactedBy | FP/— |
| referencesTR | referencedByTR | —/— |
| relatedToWorkItem | hasRelatedTR | —/— |

---

### 12. Data patterns

| Property | Pattern | Example |
| --- | --- | --- |
| trNumber | `^\d{2}\.\d{3}$` | 38.825 |
| trVersion | `^\d+\.\d+\.\d+$` | 16.0.0 |
| trImpactId | `^\d{2}\.\d{3}-\d{2}\.\d{3}$` | 38.825-36.323 |
| studyItemRpNumber | `^RP-\d{6}$` | RP-181456 |
| workItemRpNumber | `^RP-\d{6}$` | RP-192754 |

---

### 13. Summary

### 13.1 Phase 5 facets

> See the data and object property facet tables in this step. Counts are not repeated here.

### 13.2 Enum values

| Enum | Values |
| --- | --- |
| TRStatus | Draft, Completed, Living |
| ImpactType | NewTS, NewSection, ExtendSection, NoChange |

---

### 14. Validation

| Check | Result |
| --- | --- |
| Are cardinalities defined for all properties? | Yes (see the facet tables) |
| Are required properties identified? | Yes (see the Required columns in the facet tables) |
| Are functional properties identified? | Yes (see the FP columns in the facet tables) |
| Are enum values defined? | Yes (see §§3.1 and 3.2) |
| Are inverse properties defined? | Yes (see the object property facet tables) |

---

## Step 7: Instance generation specification

> Ontology 101 principle
>
>
> Create instances of the classes using the chosen schema.
>

---

### 1. Goal of Step 7

Define how to generate instances from the classes, properties and constraints specified in Steps 4–6.

---

### 2. Input data

| Input | File path | Purpose |
| --- | --- | --- |
| **TR documents** | TR DOCX input directory with a subdirectory per TR number | TR metadata, Scope and Conclusions |
| **TR-to-TS mapping CSV** | tr_impact_mapping.csv in the TR input directory | TRImpact instances |

### 2.0 tr_impact_mapping.csv schema (B-06)

| Column | Type | Required | Description | Example |
| --- | --- | --- | --- | --- |
| trNumber | String | Yes | Number of the source TR | 38.825 |
| impactType | ImpactType Enum | ✅ | NewTS / ExtendSection / NoChange | ExtendSection |
| impactsSpec | String | Yes | Spec (TS) number targeted by the assertion | 36.331 |
| impactsSection | String | Yes when impactType=ExtendSection | Affected section number. May be empty for NoChange or NewTS. | 5.3.5 |
| impactDescription | String | Yes | Summary of the impact (free text) | "Sample description of an asserted procedure change" |

The object property mapping in §7.3 uses these columns to populate TRImpact properties and relationships.

### 2.1 TR document inventory

| # | trNumber | Filename | Release | Status | ImpactType | Conclusions |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 38.744 | 38744-j01.docx | Rel-19 | Living | ExtendSection | ✅ |
| 2 | 38.804 | 38804-e00.docx | Rel-14 | Completed | NewTS | ❌ |
| 3 | 38.822 | 38822-j00.docx | Rel-19 | Completed | ExtendSection | ❌ |
| 4 | 38.825 | 38825-g00.docx | Rel-16 | Completed | ExtendSection | ✅ |
| 5 | 38.832 | 38832-h00.docx | Rel-17 | Completed | NoChange | ✅ |
| 6 | 38.835 | 38835-i01.docx | Rel-18 | Completed | ExtendSection | ✅ |
| 7 | 38.836 | 38836-h00.docx | Rel-17 | Completed | ExtendSection | ✅ |
| 8 | 38.874 | 38874-g00.docx | Rel-16 | Completed | ExtendSection | ✅ |

> **Release and version extraction** uses the 3GPP filename code (TS 21.801 convention).
> Read version `{release}.{y}.{z}` from a filename such as `{spec}-{release_code}{y}{z}.docx`.
> Release codes: e=14, f=15, g=16, h=17, i=18, j=19.
> For example, `38744-j01` encodes Rel-19 and version 19.0.1.
> **Conclusions missing** in 38.804 (an overall NR design TR without a Conclusions section) and 38.822 (a UE feature list organized by release).
> **RP numbers:** No Scope section in this build matched `RP-\d{6}`. studyItemRpNumber and workItemRpNumber were null, so relatedToWorkItem was not generated (see Appendix A).

---

### 3. Instance counts

| Class | Instance count | Notes |
| --- | --- | --- |
| **TechnicalReport** | [P5-V01] | Appendix A |
| **TRImpact** | [P5-V02] | Excludes NoChange in the original build. See Appendix A. |

### 3.1 Basis for the original TRImpact count

- In the original CSV, NoChange rows had an empty impactsSpec value and did not produce TRImpact nodes.
- NewTS and ExtendSection rows were used to generate nodes, resulting in the measured count [P5-V02].

> **Original NoChange rule:** With impactType=NoChange and an empty impactsSpec, the generator left `hasTRImpact` empty. Use the current TR evidence contract for present behavior.

---

### 4. ID generation rules

### 4.1 ID principles

| Principle | Meaning |
| --- | --- |
| **Uniqueness** | An ID is unique within its class. |
| **Immutability** | Keep the assigned ID unchanged. |
| **Meaning** | The parts of an ID convey its meaning. |
| **Traceability** | An ID can be traced back to the source data. |

### 4.2 ID patterns by class

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `{series}.{number}` | `38.825` |
| TRImpact | trImpactId | `{trNumber}-{specNumber}` | `38.825-36.323` |

### 4.3 Reference identifiers

| Prefix | Class | Example |
| --- | --- | --- |
| `tr:` | TechnicalReport | `tr:38.825` |
| `impact:` | TRImpact | `impact:38.825-36.323` |
| `spec:` | Spec (Phase-1) | `spec:38.331` |
| `section:` | Section (Phase-3) | `section:38.331-5.3.2` |
| `wi:` | WorkItem (Phase-1) | `wi:RP-181456` |
| `rel:` | Release (Phase-1) | `rel:Rel-16` |

---

### 5. Creating cross-reference targets

### 5.1 Cross-specification references

When the Spec targeted by impactsSpec already exists from Phase 1, reuse it. Otherwise, create it with the minimum required properties for this design.

| Condition | Action |
| --- | --- |
| Spec already exists from Phase 1 | MERGE to reuse the existing node |
| Spec is absent from Phase 1 | CREATE with at least specNumber |

### 5.2 Minimum properties for dynamically created instances

| Class | Minimum properties | Notes |
| --- | --- | --- |
| Spec | specNumber | A TS missing from Phase 1 (e.g., 36.323 and 36.331) |

> For RAN2 cross-references to 36.323 or 36.331, reuse Phase 1 nodes via MERGE when they exist. If absent, the original design creates them. See [P5-V03] for the measured count of new nodes.

---

### 6. Generate TechnicalReport instances

### 6.1 Map source data to properties

| Property | Source | Transformation |
| --- | --- | --- |
| trNumber | Folder name | Insert a dot, e.g., `38744` becomes `38.744`. |
| trVersion | Cover first, filename as fallback | Use the version on the cover when available. Otherwise extract `{release}.{y}.{z}` from `{spec}-{code}{y}{z}`. Prefer the cover for the release as well. |
| trTitle | Cover page or heading | Use the first non-standard heading or the cover page. |
| trStatus | Parser classification | Apply the version and living TR rules in `infer_tr_status`. Section 6.3 records the original design. |
| scope | Heading 1 "Scope" | Join the first ten paragraphs in this section and take up to 800 characters. |
| conclusions | Heading 1 "Conclusion(s)" | Join the first ten paragraphs and take up to 800 characters. Use an empty value if the section is absent. |
| studyItemRpNumber | Scope and body paragraphs | Consider paragraphs with one `RP-\d{6}`, no LS marker and only an SID or Study Item marker. Use the number only if there is exactly one candidate and it differs from the workItemRpNumber candidate. |
| workItemRpNumber | Scope and body paragraphs | Consider paragraphs with one `RP-\d{6}`, no LS marker and only a WID or Work Item marker. Use the number only if there is exactly one candidate and it differs from the studyItemRpNumber candidate. |

### 6.2 Object property mappings

| Property | Source | Mapping |
| --- | --- | --- |
| hasTRImpact | CSV | Link TRImpact by trNumber |
| referencesTR | References section | Include other TRs matching `TR \d{2}.\d{3}` only if they are in the corpus (zero links in this RAN2 scope). |
| relatedToWorkItem | RP number in Scope | MERGE the Phase 1 WorkItem |
| targetRelease | Filename code | MERGE the Phase 1 Release using the release code table |

### 6.3 trStatus classification in the original design

| Condition | trStatus |
| --- | --- |
| Conclusions present and release complete | Completed |
| Conclusions absent and release complete | Completed |
| Release active at the time (e.g., Rel-19) | Living |

> Appendix A gives the validation counts. Section 3.1 groups TRs by status, while this table groups them by the conditions used to assign that status.

> **38.804** was an early NR design TR for Rel-14. The original design classified it as Completed because the release was complete, even without a Conclusions section.
> **38.822** lists UE features by release. The original design classified it as Completed because it was outside the Living classification, even without Conclusions.
> **38.744** covered AI/ML Mobility in Rel-19. It had Conclusions but was classified as Living in the original design because Rel-19 was active at the time.

### 6.4 Illustrative instances

**38.825 (IIoT, Completed, ExtendSection)**

```json
{
  "@id": "tr:38.825",
  "@type": "TechnicalReport",
  "trNumber": "38.825",
  "trVersion": "16.0.0",
  "trTitle": "Example study report A",
  "trStatus": "Completed",
  "scope": "Example scope summary.",
  "conclusions": "Example findings summary.",
  "studyItemRpNumber": "RP-181456",
  "hasTRImpact": ["impact:38.825-36.323", "impact:38.825-36.331"],
  "targetRelease": "rel:Rel-16"
}
```

**38.832 (RAN Slicing, Completed, NoChange)**

```json
{
  "@id": "tr:38.832",
  "@type": "TechnicalReport",
  "trNumber": "38.832",
  "trVersion": "17.0.0",
  "trTitle": "Example study report B",
  "trStatus": "Completed",
  "scope": "Example scope summary.",
  "conclusions": "Example findings summary.",
  "targetRelease": "rel:Rel-17"
}
```

> The original design omitted hasTRImpact for 38.832 because it was classified as NoChange.

---

### 7. Generate TRImpact instances in the original design

### 7.1 Generation conditions

| impactType | Generate instance? | impactsSpec | impactsSection |
| --- | --- | --- | --- |
| NewTS | Yes | Required | Optional |
| NewSection | Yes | Required | Optional |
| ExtendSection | Yes | Required | Optional |
| NoChange | ❌ | — | — |

### 7.2 Map source data to properties

| Property | Source | Transformation |
| --- | --- | --- |
| trImpactId | CSV trNumber + impactsSpec | `{trNumber}-{specNumber}` |
| impactType | CSV impactType | Copy the value unchanged. |
| affectedSection | CSV impactsSection | Copy the value if present, otherwise use null. |
| impactDescription | CSV impactDescription | Copy the value if present. |

### 7.3 Object property mappings

| Property | Source | Mapping |
| --- | --- | --- |
| impactOfTR | CSV trNumber | `tr:{trNumber}` |
| impactsSpec | CSV impactsSpec | `spec:{specNumber}` (MERGE Phase 1 Spec) |
| impactsSection | CSV impactsSection | `section:{specNumber}-{sectionNumber}` when a section is present |

### 7.4 Illustrative instances

**NewTS (38.804 → 38.300)**

```json
{
  "@id": "impact:38.804-38.300",
  "@type": "TRImpact",
  "trImpactId": "38.804-38.300",
  "impactType": "NewTS",
  "impactDescription": "Example assertion about the creation of a specification.",
  "impactOfTR": "tr:38.804",
  "impactsSpec": "spec:38.300"
}
```

**ExtendSection (38.825 → 36.323)**

```json
{
  "@id": "impact:38.825-36.323",
  "@type": "TRImpact",
  "trImpactId": "38.825-36.323",
  "impactType": "ExtendSection",
  "impactDescription": "Example assertion about an extension to an existing specification.",
  "impactOfTR": "tr:38.825",
  "impactsSpec": "spec:36.323"
}
```

---

### 8. Generation order in the original design

```
Stage 1: Parse TR documents and extract TechnicalReport properties
Stage 2: Read the CSV to create TRImpact instances
Stage 3: Resolve cross-references and MERGE Spec, Release and WorkItem
Stage 4: Generate JSON-LD
Stage 5: Load into Neo4j
Stage 6: Validate CQs
```

---

### 9. Inverse relationships in Neo4j

| Forward | Inverse | Neo4j relationship | Implementation |
| --- | --- | --- | --- |
| hasTRImpact | impactOfTR | HAS_TR_IMPACT | Store `IMPACT_OF_TR` alongside the forward edge. |
| impactsSpec | specImpactedBy | IMPACTS_SPEC | Store `SPEC_IMPACTED_BY` alongside the forward edge. The target is the Spec hub (without `specRelease`). |
| impactsSection | sectionImpactedBy | IMPACTS_SECTION | Not loaded for this input scope because it supplied no section numbers (§11.2). |
| referencesTR | referencedByTR | REFERENCES_TR | Store `REFERENCED_BY_TR` alongside the forward edge. |
| relatedToWorkItem | hasRelatedTR | RELATED_TO_WORK_ITEM | Not loaded for this input scope because it supplied no RP numbers (§11.2). |
| targetRelease | — | TARGET_RELEASE | Store the forward edge only. |

As in RAN1, the loader creates inverse edges in the same MERGE as the forward edges. This keeps traversal results
consistent in both directions. The loader is `scripts/tsg/RAN/formal/RAN2/phase-5/neo4j/01_load_tr_ontology.py`.

---

### 10. Validation rules in the original design

The expected counts and exclusion of NoChange below document the original design. The TR source evidence contract linked at the top governs current `TRImpact` generation and relationship validation.

### 10.1 Integrity checks

| # | Check | Expected result |
| --- | --- | --- |
| V01 | TechnicalReport instance count | [P5-V01] |
| V02 | TRImpact instance count, excluding NoChange | [P5-V02] |
| V03 | Dynamically created Spec count | [P5-V03] |

### 10.2 Required property checks

| Class | Required properties | Check |
| --- | --- | --- |
| TechnicalReport | trNumber, trVersion, trTitle, trStatus | NOT NULL |
| TRImpact | trImpactId, impactType | NOT NULL |

### 10.3 Referential integrity

| Relationship | Check |
| --- | --- |
| impactOfTR → TR | The source TR exists for every TRImpact. |
| impactsSpec → Spec | The target Spec exists for every TRImpact in this design. |
| targetRelease → Release | The target Release exists for every TR. |

### 10.4 Valid enum values

| Property | Allowed values |
| --- | --- |
| trStatus | Draft, Completed, Living |
| impactType | NewTS, NewSection, ExtendSection, NoChange |

### 10.5 Pattern checks

| Property | Pattern |
| --- | --- |
| trNumber | `^\d{2}\.\d{3}$` |
| trImpactId | `^\d{2}\.\d{3}-\d{2}\.\d{3}$` |

### 10.6 Count checks

| Item | Expected result |
| --- | --- |
| HAS_TR_IMPACT relationship count | Equals the TRImpact instance count, with one edge per TRImpact rather than one per TR. |
| IMPACTS_SPEC relationship count | Equals the TRImpact instance count in the original design. |
| TARGET_RELEASE relationship count | Equals the TechnicalReport instance count. |
| HAS_TR_IMPACT for a NoChange TR | Zero, consistent with 0..* cardinality in §5. The original design did not create TRImpact for NoChange examples such as 38.832. |

---

### 11. Summary

### 11.1 Instance generation

| Class | Instance count | Source |
| --- | --- | --- |
| TechnicalReport | [P5-V01] | Parsed TR .docx files |
| TRImpact | [P5-V02] | CSV mappings, excluding NoChange in the original design |
| Dynamically created Spec | [P5-V03] | Cross-reference |

### 11.2 Relationship summary

| Relationship | Neo4j relationship | Expected count |
| --- | --- | --- |
| hasTRImpact | HAS_TR_IMPACT | [P5-V02] |
| impactsSpec | IMPACTS_SPEC | [P5-V02] |
| impactsSection | IMPACTS_SECTION | 0 (the CSV contained no section numbers) |
| referencesTR | REFERENCES_TR | 0 (no in-corpus references observed) |
| relatedToWorkItem | RELATED_TO_WORK_ITEM | 0 (no RP numbers in Scope) |
| targetRelease | TARGET_RELEASE | [P5-V01] |

### 11.3 Cumulative inventory

| Phase | Main classes | Instance count |
| --- | --- | --- |
| Phase 1 | Tdoc, Meeting, Company, ... | Existing instances retained |
| Phase 2 | Resolution, Agreement, ... | Existing instances retained |
| Phase 3 | Section, TSTable, TSFigure | Existing instances retained |
| Phase 4 | CRPack, CR extensions | Existing instances retained |
| **Phase-5** | **TechnicalReport, TRImpact** | **[P5-V01]+[P5-V02]+[P5-V03]** |

---

### 12. Validation of the original design

| Check | Result |
| --- | --- |
| Are generation rules defined for all classes? | Yes |
| Are ID patterns defined? | Yes |
| Are data source mappings complete? | Yes |
| Are cross-reference rules defined? | Yes |
| Are validation rules defined? | Yes |
| Are all CQs from §4 supported? | Yes |

---

## Appendix A: Baseline measurements

> Measurements recorded after the original implementation.

---

### A.1 Baseline measurements

| ID | Item | Measured value |
| --- | --- | --- |
| P5-V01 | TechnicalReport instance count | 8 |
| P5-V02 | TRImpact instance count, excluding NoChange | 14 |
| P5-V03 | Dynamically created Spec count | 0 (all six Spec nodes already existed in Phase 1) |

---

### A.2 Implementation CQ validation

| CQ group | CQ count | Result |
| --- | --- | --- |
| CQ1. TR research status | 4 | 4/4 PASS |
| CQ2. Trace TS impact | 5 | 5/5 PASS |
| CQ3. Impact by technology | 3 | 3/3 PASS |
| CQ4. Research impact by release | 3 | 3/3 PASS |
| CQ5. References between TRs | 3 | 3/3 PASS (zero results expected) |

---

### A.3 Object properties implemented

| Object property | Neo4j relationship | Count | Notes |
| --- | --- | --- | --- |
| hasTRImpact | HAS_TR_IMPACT | 14 | — |
| impactsSpec | IMPACTS_SPEC | 14 | — |
| impactsSection | IMPACTS_SECTION | 0 | The CSV contained no section numbers. |
| referencesTR | REFERENCES_TR | 0 | Inspection found no in-corpus references. |
| relatedToWorkItem | RELATED_TO_WORK_ITEM | 0 | No RP numbers appeared in Scope. |
| targetRelease | TARGET_RELEASE | 8 | — |
