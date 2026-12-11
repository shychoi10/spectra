# Phase 5: Extend the ontology for hardware and software engineers (TRs, part 3)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-5/design-spec/tdoc_ontology_specs(TR).md)

The current 7.0.0 generation, loading, and semantic validation follow the [TR source-evidence contract](../../../../../build/standards/tr_source_evidence_contract.md). The original design and run figures in this document are historical. `TRImpact` now records assertions of all types, including `NoChange`. Links to changes in the specification require a causal assertion marked `source_verified`. Discussions and recommendations use separate evidence links.

Status interpretation: The current RAN3 parser classifies major version 0 as Draft and all other values, including `unknown`, as Completed. Completed describes the TR, not whether a change reached a TS. To check incorporation, inspect IMPACTS_SPEC, TRImpact, and the linked source. Cypher can traverse the TR relationships by release in reverse without a separate inverse edge. Scope and Conclusions join up to ten paragraphs and retain up to 800 characters. hasTRImpact has cardinality 0..*, including NoChange.

## Step 1: Define the domain and scope

> Ontology 101 principle
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope."*
>

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**Structure of 3GPP RAN3 Technical Reports (TRs) and their relationships to Technical Specifications (TSs)**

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
| Phase-3 | TS documents (Word) | ✅ Implemented |
| Phase 4 | CR bodies (Word) | Built |
| **Phase-5** | **TR documents (Word, all .docx; see Appendix A [P5-V01])** | 🔶 Added here |

### 1.5 Prerequisites

> This ontology extends Phases 1–4.
>
> - Preserve all classes, relationships and instances from Phases 1–4.
> - Add TR document information in Phase 5 and link it to existing TS and CR data.
> - Ensure all existing CQs remain answerable.

### 1.6 Characteristics of the RAN3 TR corpus

| Attribute | RAN3 | Evidence |
| --- | --- | --- |
| TR count | See Appendix A [P5-V01] | Preliminary scan |
| File format | All .docx | Preliminary scan |
| Maximum body heading depth | 6 | The document bodies use Heading 1 through 6. No Heading 7 was observed; the parser handles it defensively. Annex Heading 8/9 is remapped to level 1 and is excluded from the body depth. |
| TR without headings | 38.745 (zero headings, nonstandard filename) | Special case |
| Hyphenated TR number | 38.760-3 | Special case |

> **RAN3 special cases:** TR 38.745 is a presentation with no headings. TR 38.760-3 has a hyphenated number. Several source DOCX files use Heading 9 for annexes. The parser needs to handle all three cases.
> Phase-9 maps Heading 8 and 9 to level 1 when parsing top-level annex headings, so this does not contradict the maximum body depth of 6.

---

### 2. Scope

### 2.1 Included

| Category | Included | Compared to Phases 1–4 |
| --- | --- | --- |
| **TR metadata** | TR number, version, release and status | **New** |
| **Main TR sections** | Summaries of Scope and Conclusions | **New** |
| **TR-to-TS impact** | ImpactType, target TS and section | **New** |
| **Cross-TR references** | Other TRs cited by a TR | **New** (two observed in RAN3) |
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

**Join keys:** `trNumber` (e.g., `38.823`), `specNumber` (e.g., `38.423`)

**Why these values belong in the graph database:**

- The original design treated Scope and Conclusions as short metadata summaries of 1–10 sentences.
- CQ answers use these properties directly through Text-to-Cypher queries.
- These serve the same purpose as Phase 4's `summaryOfChange`.

---

### 3. Terminology

| Term | Definition | Ontology | Example |
| --- | --- | --- | --- |
| **TR** | Technical Report | TechnicalReport (Phase-5) | 38.823 |
| **TS** | Technical Specification | Spec (Phase-1) | 38.423 |
| **ImpactType** | Category of impact asserted by a TR with respect to a TS | Enum (Phase 5) | NewTS, ExtendSection and others |
| **TRStatus** | Current classification of a TR | Enum (Phase 5) | Draft, Completed, Living |

### 3.1 Distinctions

| Terms | Distinction |
| --- | --- |
| TR vs. TS | A TR is an informative research report. A TS is a normative technical specification. |
| Spec vs. TS | Spec is the Phase 1 class name for a TS, which is the official 3GPP term. |
| TR vs. TDoc | A TR is a type of standards document. A TDoc is a meeting contribution. |

### 3.2 ImpactType definitions

| ImpactType | Description | RAN3 example |
| --- | --- | --- |
| **NewTS** | Creation of a Technical Specification | 38.801 → 38.401, 38.410, 38.420, 38.470 |
| **NewSection** | Addition of a section to an existing TS | (No example in the RAN3 dataset) |
| **ExtendSection** | Extension of an existing TS section | 38.743 → 38.423 (AI/ML XnAP signalling) |
| **NoChange** | No TS change (reference or study only) | 38.856 (Local NR positioning) |

### 3.3 TRStatus definitions

| TRStatus | Description | RAN3 example |
| --- | --- | --- |
| **Draft** | Study in progress | (No example in the RAN3 dataset) |
| **Completed** | Completed report classification. Check linked evidence separately for incorporation into a TS. | 38.823 (Disaggregated gNB), 38.890 (NR QoE management) |
| **Living** | Receives ongoing updates (used for evaluation) | (No example in the RAN3 dataset) |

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
| 3-1 | Which TSs did the disaggregated gNB study in TR 38.823 affect? |
| 3-2 | What effect did the NR QoE management study in TR 38.890 have on TS 38.401 and TS 38.423? |
| 3-3 | What was the effect of the AI/ML study in TR 38.743 on TS 38.423, and what were the details? |

### CQ4: Research impact by release

| # | Question |
| --- | --- |
| 4-1 | Which TRs target Rel-17, and what impact type does each record? |
| 4-2 | What is the status and scope of the AI/ML study on network slicing and coverage and capacity optimization in TR 38.743? |
| 4-3 | What did the gNB-CU-CP resiliency study in TR 38.879 conclude, and which findings have reached a TS? |

### CQ5: References between TRs

| # | Question |
| --- | --- |
| 5-1 | Which other TRs does a given TR reference? |
| 5-2 | Which other TRs reference a given TR (reverse lookup)? |
| 5-3 | What are the top N most-referenced TRs? |

> Of the TRs cited in the References sections of these 12 RAN3 TRs, two links target a report in this corpus (38.806 → 38.801 and 38.816 → 38.801). CQ5-1 and CQ5-2 should return these two pairs as rows.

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
| **TR-to-TS impact links** | The original input was a manually maintained CSV (Appendix A [P5-V02]). The contract linked above governs how the current system evaluates source evidence and generates these links. The TSG_RAN decision step uses deterministic rules with zero runtime LLM calls. | `tr_impact_mapping.csv` |
| **Cross-TR references** | Two pairs observed in References sections | 38.806 → 38.801 · 38.816 → 38.801 |
| **TR scope** | TRs relevant to RAN3 (38.743, 38.745, 38.760-3, 38.799, 38.801, 38.806, 38.816, 38.821, 38.823, 38.856, 38.879, 38.890) | See Appendix A [P5-V01] |
| **TR version** | The original build used only the latest version | Version history was outside that build |
| **Version extraction** | Check the document at implementation time and parse filename codes for the remainder | A filename-code parser is required |

---

### 7. CQ summary

| CQ group | Purpose |
| --- | --- |
| CQ1. TR research status | TR metadata |
| CQ2. Trace TS impact | **Core: follow research results to specifications** |
| CQ3. Impact by technology | Combined TS impact of TRs in a technology area |
| CQ4. Research impact by release | Research by release and technology |
| CQ5. Cross-TR references | TR citation network (two links in RAN3) |

---

## Step 2: Consider reusing existing ontologies

> Ontology 101 principle
>
>
> *"It is almost always worth considering what someone else has done and checking if we can refine and extend existing sources."*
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
├── specNumber (e.g., 38.423)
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
| trStatus | ✅ | ❌ | Draft, Completed, Living |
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

> *"If a class has different constraints, different properties, or participates in different relationships, it should be a separate class."*

A TR differs from a TS on all three criteria, so a **separate class** fits the Ontology 101 principle.

### 2.5 Decision on specType

**Keep Spec as the TS class and omit specType.**

- Adding specType to the Phase-1 Spec class would require `WHERE s.specType = 'TS'` in every existing Phase-1 through Phase-4 CQ.
- Both the TR and TS sets are small enough that a subclass hierarchy would provide little benefit (see Appendix A [P5-V01] for the TR count and Phase-3 for the TS count).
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
| **CQ query path** | “Which TS did 38.823 affect and in what way?” Traverse through the TRImpact node. |

> A direct TR-to-TS link without reification leaves no clear place to represent the impactType.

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
> *"It is useful to write down a list of all terms we would like either to make statements about or to explain to a user."*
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
| trNumber | String | ✅ | Example: "38.823" |
| trVersion | String | Yes | Example: "16.0.0" |
| trTitle | String | ✅ | Example: "Study on NR Industrial IoT" |
| trStatus | TRStatus | ✅ | Draft, Completed, Living |
| scope | String | No | Scope summary |
| conclusions | String | ❌ | Summary of the Conclusions section |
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
| Candidate data properties | TR and TRImpact (see §2.2–2.3) |
| Candidate object properties | TR, TRImpact, and inverse relationships (see §2.4) |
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

### 2.1 Check class candidates

| Term | Multiple instances? | Independent object? | Classification |
| --- | --- | --- | --- |
| **TechnicalReport** | ✅ (see Appendix A [P5-V01]) | ✅ | ✅ Class |
| **TRImpact** | ✅ (see Appendix A [P5-V02]) | ✅ | ✅ Class (reification) |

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
| **Definition** | 3GPP RAN3 Technical Report |
| **Superclass** | None, independent class |
| **Subclasses** | None |
| **Instance count** | [P5-V01] |
| **Identifier** | trNumber (e.g., "38.823") |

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
┌─────────────────────────────────────────────────────────────────┐
│                    RAN3 TR Ontology (Phase-5)                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  [New in Phase 5]                                                  │
│                                                                 │
│  TechnicalReport ⭐                                            │
│  ├── hasTRImpact ──▶ TRImpact ⭐                              │
│  ├── referencesTR ──▶ TechnicalReport (self-reference, two links in RAN3) │
│  ├── relatedToWorkItem ──▶ WorkItem (Phase-1)                  │
│  └── targetRelease ──▶ Release (Phase-1)                       │
│                                                                 │
│  TRImpact ⭐                                                   │
│  ├── impactsSpec ──▶ Spec (Phase-1)                            │
│  └── impactsSection ───▶ Section (Phase 3, optional)                │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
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
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, Table |
| Phase-3 | Section, TSTable, TSFigure |
| Phase-4 | CRPack |
| **Phase-5** | **TechnicalReport, TRImpact** |

---

## Step 5: Define properties (slots)

> Ontology 101 principle
>
>
> *"Define the properties of classes—slots."*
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
| trNumber | String | TR number | Directory name (e.g., "38.823") |
| trVersion | String | TR version | Prefer the cover version and fall back to the filename code |
| trTitle | String | TR title | Document cover |
| trStatus | TRStatus | TR status | Version-based status in the current RAN3 parser (Draft or Completed) |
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

(Including the targetRelease extension to the domain)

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

**All CQs are answerable in this design.** ✅

---

## Step 6: Define constraints (facets)

> Ontology 101 principle
>
>
> *"Define the facets of the slots."*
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
| 1..* | At least one (required, multiple allowed) | hasTRImpact |
| 0..* | Zero or more (optional, multiple allowed) | referencesTR |

---

### 3. Enum definitions

### 3.1 TRStatus Enum

| Value | Description |
| --- | --- |
| **Draft** | Study in progress |
| **Completed** | Completed report classification. Check linked evidence separately for incorporation into a TS. |
| **Living** | Receives ongoing updates |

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
| trNumber | 1 | ✅ | ✅ | `^\d{2}\.\d{3}(-\d+)?$` | Identifier, allowing a hyphen as in 38.760-3 (see the special cases in §1.6) |
| trVersion | 1 | ✅ | ✅ | `^\d+\.\d+\.\d+$` | Example: "16.0.0" |
| trTitle | 1 | ✅ | ✅ | — | Document title |
| trStatus | 1 | ✅ | ✅ | TRStatus Enum | Draft/Completed/Living |
| scope | 0..1 | ❌ | ✅ | — | Scope summary (extraction rate in Appendix A [P5-V04]) |
| conclusions | 0..1 | ❌ | ✅ | — | Conclusions summary (extraction rate in Appendix A [P5-V05]) |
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

> **hasTRImpact:** The current cardinality is 0..*. If the input records NoChange, it also generates an assertion instance. The original design allowed zero instances because it did not generate assertions of that type and cited TR 38.856 as a NoChange example.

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
| trNumber | `^\d{2}\.\d{3}(-\d+)?$` | 38.823, 38.760-3 |
| trVersion | `^\d+\.\d+\.\d+$` | 16.0.0 |
| trImpactId | `^\d{2}\.\d{3}-\d{2}\.\d{3}$` | 38.823-36.323 |
| studyItemRpNumber | `^RP-\d{6}$` | RP-181456 |
| workItemRpNumber | `^RP-\d{6}$` | RP-192754 |

---

### 13. Summary

### 13.1 Phase 5 facets

| Class | Data Property | Object Property |
| --- | --- | --- |
| TechnicalReport | See §4 | See §5 |
| TRImpact | See §6 | See §7 |
| Reused inverse relationships | — | See §8 (Spec, Section, WorkItem) |

### 13.2 Enum values

| Enum | Values |
| --- | --- |
| TRStatus | Draft, Completed, Living |
| ImpactType | NewTS, NewSection, ExtendSection, NoChange |

---

### 14. Validation

| Check | Result |
| --- | --- |
| Cardinality defined for every property? | ✅ |
| Required properties clearly identified? | ✅ |
| Functional properties defined? | ✅ |
| Enum values defined? | ✅ |
| Inverse properties defined? | ✅ |

---

## Step 7: Instance generation specification

> Ontology 101 principle
>
>
> *"Create individual instances of classes in the hierarchy."*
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

### 2.1 TR document inventory

| # | trNumber | Filename | Release | Status | ImpactType | Conclusions |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 38.743 | 38743-j00.docx | Rel-19 | Living | ExtendSection | ✅ |
| 2 | 38.801 | 38801-e00.docx | Rel-14 | Completed | NewTS | ❌ |
| 3 | 38.821 | 38821-g20.docx | Rel-19 | Completed | ExtendSection | ❌ |
| 4 | 38.823 | 38823-g00.docx | Rel-16 | Completed | ExtendSection | ✅ |
| 5 | 38.856 | 38856-g00.docx | Rel-17 | Completed | NoChange | ✅ |
| 6 | 38.879 | 38879-i00.docx | Rel-18 | Completed | ExtendSection | ✅ |
| 7 | 38.890 | 38890-h00.docx | Rel-17 | Completed | ExtendSection | ✅ |

> See Appendix A [P5-V01] and [P5-V02] for the TR and TRImpact counts.

> **Current release and version extraction:** Prefer both values from the document cover. If either is missing, recover it from the filename code according to the TS 21.801 convention.
> Read version `{release}.{y}.{z}` from a filename such as `{spec}-{release_code}{y}{z}.docx`.
> Release codes: e=14, f=15, g=16, h=17, i=18, j=19.
> For example, `38744-j01` encodes Rel-19 and version 19.0.1.
> **No Conclusions text:** TR 38.801 (overall NR design) has no Conclusions section. TR 38.821 (non-terrestrial network aspects of NG-RAN) has a Conclusions heading with no content.
> **RP identifiers:** No TR in the selected set has an `RP-\d{6}` pattern in its Scope. All studyItemRpNumber and workItemRpNumber values are null, and there are no relatedToWorkItem links.

---

### 3. Instance counts

| Class | Instance count | Notes |
| --- | --- | --- |
| **TechnicalReport** | [P5-V01] | — |
| **TRImpact** | [P5-V02] | Excluding NoChange |

### 3.1 Basis for the original TRImpact count

- NoChange rows in the CSV (with an empty impactsSpec) did not generate a TRImpact.
- **Generated types:** NewTS and ExtendSection (observed count in Appendix A [P5-V02]).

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
| TechnicalReport | trNumber | `{series}.{number}` | `38.823` |
| TRImpact | trImpactId | `{trNumber}-{specNumber}` | `38.823-36.323` |

### 4.3 Reference identifiers

| Prefix | Class | Example |
| --- | --- | --- |
| `tr:` | TechnicalReport | `tr:38.823` |
| `impact:` | TRImpact | `impact:38.823-36.323` |
| `spec:` | Spec (Phase-1) | `spec:38.423` |
| `section:` | Section (Phase-3) | `section:38.423-8.2.2` |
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

> **Dynamic Spec nodes in RAN3:** If Phase-1 already contains 36.323 and 36.331, MERGE reuses them and no new nodes are created. Otherwise, it creates the missing nodes. Confirm the observed counts during implementation.

---

### 6. Generate TechnicalReport instances

### 6.1 Map source data to properties

| Property | Source | Transformation |
| --- | --- | --- |
| trNumber | Folder name | Insert a dot, e.g., `38744` becomes `38.744`. |
| trVersion | Document cover, then filename code | Prefer the cover value; otherwise decode `{spec}-{code}{y}{z}` as `{release}.{y}.{z}` |
| trTitle | Cover page or heading | Use the first non-standard heading or the cover page. |
| trStatus | Classification by version | Major version 0 is Draft; all other values, including `unknown`, are Completed |
| scope | Numbered Heading 1 titled "Scope" | Join up to ten paragraphs and retain at most 800 characters. If unavailable, extraction returns an empty string and the parsed JSON stores `null`. |
| conclusions | Heading 1 titled "Conclusion(s)" | Join up to ten paragraphs and retain at most 800 characters. If unavailable, extraction returns an empty string and the parsed JSON stores `null`. |
| studyItemRpNumber | Scope and body paragraphs | Consider paragraphs with one `RP-\d{6}`, no LS marker and only an SID or Study Item marker. Use the number only if there is exactly one candidate and it differs from the workItemRpNumber candidate. |
| workItemRpNumber | Scope and body paragraphs | Consider paragraphs with one `RP-\d{6}`, no LS marker and only a WID or Work Item marker. Use the number only if there is exactly one candidate and it differs from the studyItemRpNumber candidate. |

### 6.2 Object property mappings

| Property | Source | Mapping |
| --- | --- | --- |
| hasTRImpact | CSV | Link TRImpact by trNumber |
| referencesTR | References section | Other TRs in the corpus found through `TR \d{2}.\d{3}` (two pairs in RAN3) |
| relatedToWorkItem | RP number in Scope | MERGE the Phase 1 WorkItem |
| targetRelease | Document cover, then filename code | Prefer the cover release; otherwise recover it from the filename code and MERGE the Phase-1 Release |

### 6.3 trStatus classification in the original design

The table records the original classification. The current RAN3 parser uses the version rule in §6.1 above and does not use the Living classification in the table.

| Condition | trStatus | TRs |
| --- | --- | --- |
| Conclusions present and release complete | Completed | 38.823, 38.856, 38.879, 38.890, 38.743 |
| No Conclusions text and release complete | Completed | 38.801, 38.821 |
| Release active (e.g., Rel-19) | Living | 38.743 |

> **38.801:** An early Rel-14 NR design TR. It lacks a Conclusions section, but Rel-14 was closed, so the original design listed it as Completed.
> **38.821:** A TR on NG-RAN aspects of non-terrestrial networks (NTN). It lacks Conclusions text, but the Rel-19 NTN study was complete, so the original design listed it as Completed.
> **38.743:** A Rel-19 AI/ML study for NG-RAN, including network slicing and coverage and capacity optimization. It has Conclusions text, but Rel-19 was still active, so the original design listed it as Living.

### 6.4 Illustrative instances

The titles, body text, and RP numbers below are synthetic examples of the field structure.

**38.823 (Disaggregated gNB, Completed, ExtendSection)**

```json
{
  "@id": "tr:38.823",
  "@type": "TechnicalReport",
  "trNumber": "38.823",
  "trVersion": "16.0.0",
  "trTitle": "Example review of procedures for a disaggregated base station",
  "trStatus": "Completed",
  "scope": "Review the procedures between components of a disaggregated base station.",
  "conclusions": "Summarize the reviewed procedures and the scope of subsequent specification work.",
  "studyItemRpNumber": "RP-990001",
  "hasTRImpact": ["impact:38.823-36.323", "impact:38.823-36.331"],
  "targetRelease": "rel:Rel-16"
}
```

**38.856 (Local NR positioning, Completed, NoChange)**

```json
{
  "@id": "tr:38.856",
  "@type": "TechnicalReport",
  "trNumber": "38.856",
  "trVersion": "17.0.0",
  "trTitle": "Example review of local positioning management",
  "trStatus": "Completed",
  "scope": "Review the applicability of positioning management and the effect on relevant specifications.",
  "conclusions": "Summarize the scope of the review and the conditions to consider during implementation.",
  "targetRelease": "rel:Rel-17"
}
```

> This original example represented NoChange without a link. The current contract allows `hasTRImpact` cardinality 0..* for all types, including NoChange. The system creates links according to the input mapping.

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
| impactsSpec | CSV impactsSpec | `spec:{specNumber}` (Phase-1 MERGE) |
| impactsSection | CSV impactsSection | `section:{specNumber}-{sectionNumber}` when a section is present |

### 7.4 Illustrative instances

**NewTS (38.801 → 38.401)**

```json
{
  "@id": "impact:38.801-38.401",
  "@type": "TRImpact",
  "trImpactId": "38.801-38.401",
  "impactType": "NewTS",
  "impactDescription": "NR Stage-2 study that informed the NR architecture and protocol design",
  "impactOfTR": "tr:38.801",
  "impactsSpec": "spec:38.401"
}
```

**ExtendSection (38.823 → 36.323)**

```json
{
  "@id": "impact:38.823-36.323",
  "@type": "TRImpact",
  "trImpactId": "38.823-36.323",
  "impactType": "ExtendSection",
  "impactDescription": "Disaggregated gNB - Enhancement for CU-CP/CU-UP/DU disaggregation impact on PDCP signalling",
  "impactOfTR": "tr:38.823",
  "impactsSpec": "spec:36.323"
}
```

---

### 8. Generation order in the original design

```
Stage 1: Parse TR documents and extract TechnicalReport properties
Stage 2: Read the CSV to create TRImpact instances
Stage 3: Cross-Reference → Spec/Release/WorkItem MERGE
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
Traversing either direction yields the same result. The loader is `scripts/tsg/RAN/formal/RAN3/phase-5/neo4j/01_load_tr_ontology.py`.

---

### 10. Validation rules

The fixed counts and zero NoChange links in this section are checks recorded for the original inputs. Current runs validate against the selected input scope and the current TR contract.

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
| trNumber | `^\d{2}\.\d{3}(-\d+)?$` |
| trImpactId | `^\d{2}\.\d{3}(-\d+)?-\d{2}\.\d{3}$` |

### 10.6 Count checks

| Item | Expected result |
| --- | --- |
| Number of HAS_TR_IMPACT relationships | Equals the number of TRImpact instances |
| IMPACTS_SPEC relationship count | Equals the TRImpact instance count in the original design. |
| TARGET_RELEASE relationship count | Equals the TechnicalReport instance count. |
| HAS_TR_IMPACT links on a NoChange TR | 0 |

---

### 11. Summary

The counts and CSV groupings below record results from the original implementation. Follow the [Phase-5 guide](../README.md) for current input and validation procedures.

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
| referencesTR | REFERENCES_TR | Two (38.806 → 38.801 · 38.816 → 38.801) |
| relatedToWorkItem | RELATED_TO_WORK_ITEM | 0 (no RP numbers in Scope) |
| targetRelease | TARGET_RELEASE | [P5-V01] |

### 11.3 Cumulative inventory

| Phase | Main classes | Instance count |
| --- | --- | --- |
| Phase 1 | Tdoc, Meeting, Company, ... | Existing instances retained |
| Phase 2 | Resolution, Agreement, ... | Existing instances retained |
| Phase 3 | Section, TSTable, TSFigure | Existing instances retained |
| Phase 4 | CRPack, CR extensions | Existing instances retained |
| **Phase-5** | **TechnicalReport, TRImpact** | **[P5-V01] + [P5-V02] + [P5-V03]** |

---

### 12. Validation of the original design

| Check | Result |
| --- | --- |
| Are generation rules defined for all classes? | Yes |
| Are ID patterns defined? | Yes |
| Are data source mappings complete? | Yes |
| Are cross-reference rules defined? | Yes |
| Are validation rules defined? | Yes |
| All CQs answerable? | ✅ |

---

## Appendix A: Baseline measurements

> **Record measurements after implementation.** Leave the table out of an implementation report rather than populating it with placeholders.

---

### A.1 Baseline measurements

| ID | Item | Observed value | Notes |
| --- | --- | --- | --- |
| P5-V01 | TechnicalReport instance count | 12 | All 12 TRs parsed |
| P5-V02 | TRImpact instance count | 18 | 19 CSV rows minus one NoChange row |
| P5-V03 | Dynamically created Spec count | 0 | All eight referenced Specs existed in Phase-1 |
| P5-V04 | Scope extraction rate | 10/12 | No text extracted for 38.745 or 38.760-3 |
| P5-V05 | Conclusions extraction rate | 8/12 | Four TRs lacked Conclusions text |

---

### A.2 Implementation CQ validation

| CQ group | CQ count | Result |
| --- | --- | --- |
| CQ1~CQ5 | 18 | **18/18 PASS** |
