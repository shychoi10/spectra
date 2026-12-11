# Phase 5: TR ontology design

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-5/design-spec/tdoc_ontology_specs(TR).md)

The text, context, and formula examples use placeholders or synthetic values to illustrate field structure. Each user generates the original inputs and parsed outputs on their own PC. Historical totals apply to the scope described in their respective sections.

Current generation, loading and semantic validation follow the [TR source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md). The original design and counts below are historical. A `TRImpact` now records a claim, including `NoChange`. A change to the normative specification is linked only when a causal claim is `source_verified`. Discussion and recommendations use separate evidence relationships.

How to interpret status: each WG parser classifies `trStatus` using version, release, and the Living list. Completed describes the report's status. Verify whether a TS changed from IMPACTS_SPEC, TRImpact, and the linked documents. TR lookup by release is supported by following the existing edge in reverse in Cypher. Scope and Conclusions join the first 10 paragraphs and limit the result to 800 characters. hasTRImpact permits 0..* claims, including NoChange.

## Reading the original design record

Steps 1–7 describe how the initial design defined TR classes, properties, and queries, and what that local build observed. Completion, CQ PASS, and instance counts in its tables apply to those inputs. Build and measure again with the scope selected on the new PC. For current runs, follow the source evidence contract above and the [Phase 5 guide](../README.md). JSON and Cypher examples illustrate the original structure. Check the current generator and loader for their exact output and Neo4j relationship names.

## Step 1: Define the domain and scope

> Method used here: define the domain, purpose, questions, users, and maintainers before modeling.

Reference method: [Ontology Development 101 (Noy and McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). The design notes below describe how this project applies that method.

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**The structure of a 3GPP RAN1 Technical Report (TR) and its relationship to a Technical Specification (TS)**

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
| Phase 3 | TS documents in Word (see the Phase 3 §2 scope) | Built |
| Phase 4 | CR bodies (Word) | Built |
| **Phase 5** | **[P5-V01] TR documents in Word** | New source material |

### 1.5 Prerequisites

> This ontology extends Phases 1–4.
>
> - Preserve all classes, relationships and instances from Phases 1–4.
> - Add TR document information in Phase 5 and link it to existing TS and CR data.
> - Ensure all existing CQs remain answerable.

---

### 2. Scope

### 2.1 Included

| Category | Included | Compared to Phases 1–4 |
| --- | --- | --- |
| **TR metadata** | TR number, version, release and status | **New** |
| **Main TR sections** | Summaries of Scope and Conclusions | **New** |
| **TR-to-TS impact** | ImpactType, target TS and section | **New** |
| **References between TRs** | Other TRs cited by a report | **New** |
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

**Join keys:** `trNumber` (for example, `38.769`) and `specNumber` (for example, `38.211`)

**Why these values belong in the graph database:**

- The original design treated Scope and Conclusions as short metadata summaries of 1–10 sentences.
- CQ answers use these properties directly through Text-to-Cypher queries.
- These serve the same purpose as Phase 4's `summaryOfChange`.

---

### 3. Terminology

| Term | Definition | Ontology | Example |
| --- | --- | --- | --- |
| **TR** | Technical Report | TechnicalReport (Phase 5) | 38.769 |
| **TS** | Technical Specification | Spec (Phase 1) | 38.211 |
| **ImpactType** | Type of impact a TR had on a TS | Enum (Phase 5) | NewTS, NewSection, and others |
| **TRStatus** | Current classification of a TR | Enum (Phase 5) | Draft, Completed, Living |

### 3.1 Distinctions

| Terms | Distinction |
| --- | --- |
| TR vs. TS | A TR is an informative research report. A TS is a normative technical specification. |
| Spec vs TS | Spec models the document type that 3GPP calls a TS. |
| TR vs. TDoc | A TR is a type of standards document. A TDoc is a meeting contribution. |

### 3.2 ImpactType definitions

| ImpactType | Description | Example |
| --- | --- | --- |
| **NewTS** | A completely new TS | TR 38.769 → TS 38.291 |
| **NewSection** | A new section in an existing TS | TR 38.885 → Section 8 (Sidelink) |
| **ExtendSection** | An extension of an existing TS section | TR 38.843 → Section 5.2 (CSI) |
| **NoChange** | No TS change (a reference or study only) | TR 38.901 (Channel Model) |

### 3.3 TRStatus definitions

| TRStatus | Description | Example |
| --- | --- | --- |
| **Draft** | Study in progress | TR 38.765 (ISAC) |
| **Completed** | Completed report. Supporting evidence must separately show whether a TS changed. | TR 38.769 (Ambient IoT) |
| **Living** | Continuously updated for evaluation | TR 38.901 (Channel Model) |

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
| 2-4 | Which TRs added a new section (ImpactType = NewSection)? |
| 2-5 | Which TRs affected a given TS (reverse lookup)? |

> The design proposed CQ2-6 (which TR led to a given TS section?) and CQ2-7 (which TRs were not adopted in a TS?). Limited impactsSection coverage left these questions for future work.
>

### CQ3: Impact by technology

| # | Question |
| --- | --- |
| 3-1 | Which TSs and sections were affected by TR 38.875 on RedCap (Reduced Capability)? |
| 3-2 | How did TR 38.869 on LP-WUS (Low-Power Wake-Up Signal) affect TS 38.211 and 38.213? |
| 3-3 | How did TR 38.824 on URLLC affect TS 38.211 and 38.214, and what changed? |

> These questions group CQ2's TR-to-TS analysis by technology. Trace how the TR affected multiple TSs and sections together.
>

### CQ4: Research impact by release

| # | Question |
| --- | --- |
| 4-1 | Which TR studies targeted Rel-18, and what type of impact did each study have on a TS? |
| 4-2 | What are the current status and scope of the 6G Radio study (TR 38.760-1)? |
| 4-3 | What were the study conclusions and TS adoption status for TR 38.808 on 52.6–71 GHz? |

### CQ5: References between TRs

| # | Question |
| --- | --- |
| 5-1 | Which other TRs does a given TR reference? |
| 5-2 | Which other TRs reference a given TR (reverse lookup)? |
| 5-3 | What are the top N most-referenced TRs? |

> These queries use referencesTR and referencedByTR. The earlier Phase 5.1 implementation is described in Appendix A.3.
>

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

| CQ type | Default limit | Applicable CQs |
| --- | --- | --- |
| Single result | 1 | 1-2, 1-3, 2-2 |
| List | 10 | 1-1, 1-4, 2-1, 2-3, 2-4, 2-5, 3-1, 3-2, 3-3, 4-1, 4-2, 4-3, 5-1, 5-2 |
| Top N | 10 | 5-3 |

---

### 6. Constraints

| Item | Constraint | Notes |
| --- | --- | --- |
| **TR-to-TS impact relationships** | The original input was a hand-curated CSV. For current claim and evidence rules, see the shared contract and the TSG_RAN implementation. | Principal TR mappings (see list) |
| **References between TRs** | Extracted automatically from the TR References section | referencesTR / referencedByTR |
| **TR scope** | RAN1-related TRs (38.7xx, 38.8xx, 38.9xx) |  |
| **TR version** | The original build used only the latest version | Version history was outside that build |
| **TR-to-WorkItem links** | Extract from the TR Scope | RP-xxxxxx pattern |

---

### 7. CQ summary

| CQ group | Purpose |
| --- | --- |
| CQ1. TR research status | TR metadata |
| CQ2. Trace TS impact | **Core: follow research results to specifications** |
| CQ3. Impact by technology | Combined impact of a technology's TRs on TSs and sections |
| CQ4. Research impact by release | Research by release and technology |
| CQ5. References between TRs | Network of TR citations |

---

## Step 2: Consider reusing existing ontologies

> Method used here: identify which concepts can be reused from an existing ontology and which ones this project needs to extend.

---

### 1. Review Candidates for Reuse

### 1.1 Existing SPECTRA ontology (Phases 1–4)

| Phase | Main classes | Phase 5 integration |
| --- | --- | --- |
| **Phase 1** | Spec, Meeting, Tdoc, CR, WorkItem, Company | Connect to Spec and WorkItem |
| **Phase 2** | Resolution and its subclasses | Trace decision evidence through a TS and its CRs |
| **Phase 3** | Section, TSTable, TSFigure | Links to Section (TR→Section) |
| **Phase 4** | CRPack, expanded CR properties and Section relationships | Indirect link from TR to TS to CR |

### 1.2 External ontologies

| Ontology | Domain | Assessment |
| --- | --- | --- |
| Dublin Core | Document metadata | Concepts useful for title, identifier, and references |
| FOAF | People and organizations | Phase 2 already defines these concepts locally. |
| SKOS | Terminology and concept systems | Outside Phase 5 scope |
| BIBO | Bibliographic data | Useful concepts include report and status. |

---

### 2. Design decision: Spec vs. TechnicalReport

### 2.1 Existing Phase 1 Spec class

```
Spec (Phase 1 definition)
├── specNumber: String (e.g., "38.212")
└── specVersion: String (optional)

```

**Characteristics of Phase 1 Spec**

- Instance count: see Phase 1 Spec.
- Use: target of the CR relationship `modifies` (a TS changed by a CR).
- A `specType` property was not needed to distinguish a TS from a TR.

### 2.2 TR-specific properties

| Property | Needed for TRs? | Needed for TSs? | Meaning |
| --- | --- | --- | --- |
| scope | Yes | No | Summary of the research scope |
| conclusions | Yes | No | Summary of research conclusions |
| trStatus | ✅ | ❌ | Draft, Completed, Living |
| impactType | Yes | No | NewTS, NewSection, and so on |
| referencedTRs | Yes | No | Other TRs cited |

### 2.3 Compare the modeling options

| Option | Description | Advantage | Trade-off |
| --- | --- | --- | --- |
| **A. Extend Spec** | Add specType and TR properties to Spec. | One class | Adds properties to TSs that do not need them. |
| **B. Create TechnicalReport** | Model TRs separately from Spec. | Separates the two document types | New class |
| **C. Subclass Spec** | TechnicalReport extends Spec. | Reuses common properties | More complex |

### 2.4 Applying the Ontology 101 method

> Method used here: subclasses inherit properties and are distinguished by additional properties or more specific value constraints.

**TR and TS comparison:**

| Criterion | TR | TS | Different? |
| --- | --- | --- | --- |
| Additional properties | scope, conclusions, trStatus | None | Yes |
| Constraints | Draft/Completed/Living | Version-based | Yes |
| Relationships | IMPACTS→TS, REFERENCES→TR | Subject to modification by a CR | Yes |

**Decision: choose B and define TechnicalReport as a separate class.**

### 2.5 Decision on specType

**Assessment:**

- Phase 1 Spec instances are targets of a CR's `modifies` relationship.
- The original Phase 1 and 4 model connects collected CRs to instances of Spec.
- Phase 1 Spec represents TSs in that collection scope. Changes to TRs are a separate workflow.

**Decision: omit specType.**

---

### 3. Reuse from Phases 1–4

### 3.1 Spec class (Phase 1)

```
Existing definition:
├── specNumber: String (e.g., "38.211")
└── specVersion: String

```

**Reuse decision:**

- The Phase 1 Spec class continues to represent TSs.
- Phase 5 models TRs with the **separate TechnicalReport class**.
- The original design depicts TR-to-TS impact as `TechnicalReport --IMPACTS--> Spec`.

### 3.2 WorkItem class (Phase 1)

```
Existing definition:
├── workItemId: String (e.g., "NR_pos_enh2")
├── workItemTitle: String
└── release: String

```

**Reuse decision:**

- A TR is linked to a Study Item (SI) or Work Item (WI).
- The RP-xxxxxx pattern in a TR Scope can help identify a Study Item or Work Item.
- **Reuse WorkItem** and add a relationship from TR to WorkItem.

### 3.3 Section class (Phase 3)

```
Existing definition:
├── sectionNumber: String (e.g., "8.1")
├── sectionTitle: String
└── belongs to Spec via belongsToSpec (hasSection links only to top-level sections)

```

**Reuse decision:**

- A TR can affect a specific TS section (for example, TR 38.885 and Section 8).
- **Reuse the existing Section class and refer to Sections from TRImpact.**

---

### 4. Reuse and new elements

| Element | Decision | Reason |
| --- | --- | --- |
| **TechnicalReport** | New | Scope, conclusions, and other TR-specific properties |
| **TRStatus** | New enum | Draft, Completed, Living |
| **ImpactType** | New enum | NewTS, NewSection, ExtendSection, NoChange |
| **IMPACTS relationship** | New | TR-to-TS impact with properties |
| **Spec** | Reused | TS affected by a TR (existing Phase 1 class) |
| **Section** | Reused | Section affected by a TR |
| **WorkItem** | Reused | Study Item or Work Item related to a TR |

---

### 5. Relationships between classes (design draft)

```
[TechnicalReport] --IMPACTS--> [Spec]
                  --IMPACTS_SECTION--> [Section]
                  --REFERENCES_TR--> [TechnicalReport]
                  --RELATED_TO--> [WorkItem]

[Spec] <--IMPACTS-- [TechnicalReport]  (reverse traversal)

```

### 5.1 IMPACTS relationship properties

| Property | Type | Description |
| --- | --- | --- |
| impactType | ImpactType | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String? | Affected section number (for example, "8" or "17") |
| description | String? | Description of the impact |

---

### 6. Reference ontologies

### 6.1 Dublin Core

| Dublin Core property | Phase 5 equivalent | Adoption |
| --- | --- | --- |
| dc:title | trTitle | Concept reused |
| dc:identifier | trNumber | Concept reused |
| dc:date | Included in the version | Partial |
| dc:references | referencedTRs | Concept reused |

### 6.2 BIBO

| BIBO property | Phase 5 equivalent | Adoption |
| --- | --- | --- |
| bibo:Report | TechnicalReport | Concept reused |
| bibo:status | trStatus | Concept reused |

**Use these as references without importing them directly.** Keep the domain-specific 3GPP terms in the ontology.

---

### 7. Summary of reuse

| Category | Items | Origin |
| --- | --- | --- |
| **Reused** | Spec, Section, WorkItem | Phases 1–3 |
| **New** | TechnicalReport, TRStatus, ImpactType, IMPACTS | Phase 5 |
| **Concepts reused** | title, identifier, references, status | Dublin Core and BIBO |

---

### 8. Key design decisions

| Question | Decision | Reason |
| --- | --- | --- |
| Reuse Spec for TRs? | Separate TechnicalReport class | TRs need their own properties and relationships. |
| Add specType? | Omit it. | Phase 1 Spec models TSs in the original collection scope. |
| Modify Spec? | Keep the existing class. | Preserve the Phase 1 definition. |

---

## Step 3: List important terms

> Method used here: list the concepts and vocabulary needed to describe the domain, then distinguish class candidates from property candidates.

---

### 1. Goal of Step 3

- List **the nouns and verbs** used in the domain.
- Collect terms **before separating classes from properties**.
- Check whether the values **can be extracted from the TRs**.

---

### 2. Sources

| Item | Description |
| --- | --- |
| Documents | [P5-V01] TRs (38.7xx, 38.8xx, 38.9xx) |
| Format | Word |
| Scope | Rel-15 through Rel-20 |

### 2.1 Selected TRs reviewed during design

| TR | Title | Release | ImpactType |
| --- | --- | --- | --- |
| 38.769 | Study on Ambient IoT | Rel-19 | NewTS |
| 38.889 | Study on NR-based access to unlicensed spectrum | Rel-16 | NewTS |
| 38.885 | Study on NR Vehicle-to-Everything (V2X) | Rel-16 | NewSection |
| 38.875 | Study on support of reduced capability NR devices | Rel-17 | NewSection |
| 38.869 | Study on low-power Wake Up Signal and Receiver | Rel-18 | NewSection |
| 38.843 | Study on Artificial Intelligence (AI)/Machine Learning (ML) | Rel-18 | ExtendSection |
| 38.857 | Study on NR positioning enhancements | Rel-17 | ExtendSection |
| 38.840 | Study on UE power saving in NR | Rel-16 | ExtendSection |
| 38.901 | Study on channel model for frequencies from 0.5 to 100 GHz | Rel-14+ | NoChange |
| 38.812 | Study on Non-Orthogonal Multiple Access (NOMA) | Rel-16 | NoChange |

> These are ten representative entries. For the full list, see your locally generated data.

---

### 3. Vocabulary

### 3.1 Class candidates

| Term | Data source | Can it be populated? | Notes |
| --- | --- | --- | --- |
| **TechnicalReport** | Entire TR | Yes | New Phase 5 class representing the TR itself |
| **TRImpact** | Analysis result | Yes | New Phase 5 class modeling TR-to-TS impact as a node |

**What TRImpact represents:**

- A class between the TR and the affected TS.
- This reification pattern lets the relationship carry properties such as impactType.
- As in Phases 1–4, these properties belong on a node rather than directly on the relationship.

### 3.2 TechnicalReport data property candidates

| Term | Type | Class | Available? | Required? | Notes |
| --- | --- | --- | --- | --- | --- |
| trNumber | String | TechnicalReport | Yes | Yes | Example: "38.769" |
| trVersion | String | TechnicalReport | Yes | Yes | Example: "19.0.0" |
| trTitle | String | TechnicalReport | Yes | Yes | Example: "Study on Ambient IoT" |
| trStatus | TRStatus | TechnicalReport | ✅ | ✅ | Draft, Completed, Living |
| scope | String | TechnicalReport | Yes | No | Scope section excerpt (1–10 sentences in the initial design) |
| conclusions | String | TechnicalReport | Yes | No | Conclusions section excerpt (1–10 sentences in the initial design) |
| studyItemRpNumber | String | TechnicalReport | Sometimes | No | RP-xxxxxx pattern (Study Item RP number) |
| workItemRpNumber | String | TechnicalReport | Sometimes | No | RP-xxxxxx pattern (Work Item RP number) |

### 3.3 TRImpact data property candidates

| Term | Type | Class | Available? | Required? | Notes |
| --- | --- | --- | --- | --- | --- |
| trImpactId | String | TRImpact | Yes | Yes | Unique TRImpact identifier |
| impactType | ImpactType | TRImpact | ✅ | ✅ | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | TRImpact | Yes | No | Affected section number as text (for example, "8" or "17") |
| impactDescription | String | TRImpact | Yes | No | Description of the impact |

### 3.4 Object property candidates

**TechnicalReport**

| Term | Domain | Range | Inverse | Available? | Notes |
| --- | --- | --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | impactOfTR | Yes | Impact associated with the TR |
| referencesTR | TR | TR | referencedByTR | Yes | Another TR the source TR cites |
| referencedByTR | TR | TR | referencesTR | Yes | A TR citing this TR (inverse) |
| relatedToWorkItem | TR | WorkItem | hasRelatedTR | Sometimes | Work Item associated with the TR |
| targetRelease | TR | Release | — | Yes | Declared in Phase 1. Phase 5 adds TR to the domain. |

**TRImpact**

| Term | Domain | Range | Inverse | Available? | Notes |
| --- | --- | --- | --- | --- | --- |
| impactOfTR | TRImpact | TR | hasTRImpact | Yes | Source TR of this impact (inverse) |
| impactsSpec | TRImpact | Spec | specImpactedBy | Yes | Affected TS |
| specImpactedBy | Spec | TRImpact | impactsSpec | Yes | Impact on the TS (inverse) |
| impactsSection | TRImpact | Section | sectionImpactedBy | Yes | Affected Section (optional) |

**Inverse relationship for WorkItem**

| Term | Domain | Range | Inverse | Available? | Notes |
| --- | --- | --- | --- | --- | --- |
| hasRelatedTR | WorkItem | TR | relatedToWorkItem | Sometimes | TR associated with this Work Item (inverse) |

**Inverse relationship from Section:**

| Term | Domain | Range | Inverse | Available? | Notes |
| --- | --- | --- | --- | --- | --- |
| sectionImpactedBy | Section | TRImpact | impactsSection | Yes | Impact on the section (inverse) |

### 3.5 Enumeration candidates

**TRStatus:**

| Value | Definition | Example TR |
| --- | --- | --- |
| Draft | Study in progress | 38.765 (ISAC) |
| Completed | Completed report. Verify any corresponding TS change separately. | 38.769 (Ambient IoT) |
| Living | Continuously updated for evaluation | 38.901 (Channel Model) |

**ImpactType:**

| Value | Definition | Example TR |
| --- | --- | --- |
| NewTS | A completely new TS | 38.769 → 38.291 |
| NewSection | A new section of an existing TS | 38.885 → Section 8 |
| ExtendSection | An extension to an existing TS section | 38.843 → Section 5.2 |
| NoChange | No TS change (reference only) | 38.901, 38.812 |

---

### 4. Reused classes (Phases 1–3)

| Term | Source phase | Use in Phase 5 | Relationship |
| --- | --- | --- | --- |
| Spec | Phase 1 | Target TS of impactsSpec | TRImpact --impactsSpec--> Spec |
| Section | Phase 3 | Target of impactsSection | TRImpact --impactsSection--> Section |
| WorkItem | Phase 1 | Target of relatedToWorkItem | TR --relatedToWorkItem--> WorkItem |
| Release | Phase 1 | Target of targetRelease | TR --targetRelease--> Release |

---

### 5. Vocabulary required by each CQ

### CQ1: Basic TR lookup

| CQ | Question | Required terms |
| --- | --- | --- |
| 1-1 | Which TRs have been completed for a given release? | TechnicalReport, targetRelease, trStatus |
| 1-2 | What is the scope of a particular TR? | TechnicalReport, trNumber, scope |
| 1-3 | What are the conclusions of a particular TR? | TechnicalReport, trNumber, conclusions |
| 1-4 | Which TRs are still in progress (Draft)? | TechnicalReport, trStatus |

### CQ2: Trace impact from TR to TS

| CQ | Question | Required terms |
| --- | --- | --- |
| 2-1 | Which TSs did a particular TR affect? | TR, **hasTRImpact**, **TRImpact**, **impactsSpec**, Spec |
| 2-2 | What are the ImpactType values for a particular TR? | TR, hasTRImpact, TRImpact, **impactType** |
| 2-3 | Which TRs led to a new TS? | TR, hasTRImpact, TRImpact, impactType (=NewTS) |
| 2-4 | Which TRs led to a new section? | TR, hasTRImpact, TRImpact, impactType (=NewSection) |
| 2-5 | Which TRs affected a particular TS? | Spec, **specImpactedBy**, TRImpact, **impactOfTR**, TR |
| 2-6 | Which TR led to a particular section? | Section, **sectionImpactedBy**, TRImpact, impactOfTR, TR |
| 2-7 | Which TRs did not lead to a TS change? | TR, trStatus, hasTRImpact, TRImpact, impactType |

### CQ3: Impact by technology

| CQ | Question | Required terms |
| --- | --- | --- |
| 3-1 | Which TSs and sections did the RedCap study TR 38.875 affect? | TechnicalReport, **hasTRImpact**, TRImpact, **impactsSpec**, Spec, **impactsSection**, Section |
| 3-2 | How did the LP-WUS study TR 38.869 affect TS 38.211 and 38.213? | TechnicalReport, hasTRImpact, TRImpact, impactsSpec, Spec, **impactType** |
| 3-3 | How did the URLLC study TR 38.824 affect TS 38.211 and 38.214, and what changed? | TechnicalReport, hasTRImpact, TRImpact, impactsSpec, Spec, impactsSection, Section, **impactDescription** |

### CQ4: Research and impact by release

| CQ | Question | Required terms |
| --- | --- | --- |
| 4-1 | Which TRs targeted Rel-18, and what effect did each have on a TS? | TechnicalReport, **targetRelease**, Release, hasTRImpact, TRImpact, impactType |
| 4-2 | What are the current status and scope of the 6G Radio study (TR 38.760-1)? | TechnicalReport, trNumber, **trStatus**, **scope** |
| 4-3 | What did TR 38.808 conclude about 52.6–71 GHz, and what did the TS adopt? | TechnicalReport, trNumber, **conclusions**, hasTRImpact, TRImpact, impactsSpec, Spec |

### CQ5: References between TRs

| CQ | Question | Required terms |
| --- | --- | --- |
| 5-1 | Which TRs are cited by this TR? | TechnicalReport, **referencesTR** |
| 5-2 | Which TRs cite this TR? | TechnicalReport, **referencedByTR** |
| 5-3 | What are the Top N most cited TRs? | TechnicalReport, referencedByTR (count) |

---

### 6. Vocabulary summary

| Area | Result |
| --- | --- |
| New class candidates | TechnicalReport, TRImpact |
| Data property candidates | See §3.2 (TR) and §3.3 (TRImpact). |
| Object property candidates | See §3.4 (new properties, expanded domains, and inverse properties). |
| Enumeration candidates | TRStatus and ImpactType (see the values in §3.5) |
| Reused classes | Spec, Section, WorkItem, Release |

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

### 8. Validation

| Check | Result | Notes |
| --- | --- | --- |
| Can the vocabulary express all the CQs? | Yes | Covers all the design questions. |
| Are the required inverse relationships available? | Yes | CQ 2-5, 2-6, 3-2, 4-1 |
| Can the required values be extracted from TRs? | Yes, with a separate input for impact claims | The original design used a CSV for the impact claims. |
| Are all terms within the Step 1 scope? | Yes | All terms fit the scope. |
| Is the vocabulary consistent with Step 2? | Yes | TechnicalReport is new. Spec is reused. |
| Is the design consistent with Phases 1–4? | Yes | Reification avoids placing the properties on the relationships directly. |

---

## Step 4: Define the classes and class hierarchy

> Method used here: define classes and their hierarchy, and check that each subclass represents a more specific form of its superclass.
> Subclasses inherit properties and are distinguished by additional properties or narrower value constraints.

---

### 1. Goal of Step 4

- **Select the classes** from the Step 3 vocabulary.
- Define the class hierarchy with **is-a relationships**.
- Define properties in Step 5.

---

### 2. How to identify a class

| Question | Decision |
| --- | --- |
| Can it have multiple instances? | Class |
| Is it an object that exists independently? | Class |
| Is it a property or value of another object? | Property |

---

### 3. Class decisions for the Step 3 vocabulary

### 3.1 Class candidates

| Term | Multiple instances? | Independent object? | Decision | Notes |
| --- | --- | --- | --- | --- |
| **TechnicalReport** | Yes ([P5-V01]) | Yes | Class | New in Phase 5 |
| **TRImpact** | Yes ([P5-V02]) | Yes | Class | New in Phase 5 (reification) |

### 3.2 Data property candidates

| Term | Class? | Treatment |
| --- | --- | --- |
| trNumber, trVersion, trTitle | ❌ | Step 5 Data Property (TR) |
| trStatus | No | Step 5 data property (TR, enumerated value) |
| scope, conclusions | ❌ | Step 5 Data Property (TR) |
| studyItemRpNumber, workItemRpNumber | ❌ | Step 5 Data Property (TR) |
| impactType | No | Step 5 data property (TRImpact, enumerated value) |
| affectedSection, impactDescription | ❌ | Step 5 Data Property (TRImpact) |

### 3.3 Object property candidates

| Term | Class? | Treatment |
| --- | --- | --- |
| hasTRImpact, impactOfTR | ❌ | Step 5 Object Property |
| impactsSpec, specImpactedBy | ❌ | Step 5 Object Property |
| impactsSection, sectionImpactedBy | ❌ | Step 5 Object Property |
| referencesTR, referencedByTR | ❌ | Step 5 Object Property |
| relatedToWorkItem, hasRelatedTR | ❌ | Step 5 Object Property |
| targetRelease | ❌ | Step 5 Object Property |

### 3.4 Enumeration candidates

| Term | Class? | Treatment |
| --- | --- | --- |
| TRStatus | No | Define the enumeration in Step 6. |
| ImpactType | No | Define the enumeration in Step 6. |

### 3.5 Reused classes (Phases 1–3)

| Term | Source phase | Phase 5 role |
| --- | --- | --- |
| Spec | Phase 1 | Target TS of impactsSpec |
| Section | Phase 3 | Target of impactsSection |
| WorkItem | Phase 1 | Target of relatedToWorkItem |
| Release | Phase 1 | Target of targetRelease |

---

### 4. New Phase 5 classes

### 4.1 TechnicalReport class

| Field | Value |
| --- | --- |
| **Definition** | 3GPP Technical Report |
| **Superclass** | None. This is an independent class. |
| **Subclasses** | None |
| **Instance count** | [P5-V01] (38.7xx, 38.8xx, 38.9xx) |
| **Identifier** | trNumber (for example, "38.769") |

### 4.2 TRImpact class

| Field | Value |
| --- | --- |
| **Definition** | A claim about the effect of a TR on a TS or section, modeled as a class (reification) |
| **Superclass** | None. This is an independent class. |
| **Subclasses** | None |
| **Instance count** | [P5-V02] (zero or more per TR) |
| **Identifier** | Compound key (trNumber and specNumber) or generated ID in the initial design |

**Reasons for using TRImpact:**

1. **Consistency with Phases 1–4:** Place properties on nodes rather than directly on edges.
2. **OWL and RDF compatibility:** Model the relationship as a node through reification.
3. **Extensibility:** The class can take additional properties later.

---

### 5. Class hierarchy review

### 5.1 Should TechnicalReport have subclasses?

| Candidate | Additional properties? | Different constraints? | Different relationships? | Create subclass? |
| --- | --- | --- | --- | --- |
| StudyItem TR | Same | Same | Same | No |
| WorkItem TR | Same | Same | Same | No |
| Channel Model TR | Same | Same | Same | No |

**Decision:** Keep one TechnicalReport class and distinguish reports using `trStatus` and `impactType`.

### 5.2 Should TRImpact have subclasses?

| Candidate | Additional properties? | Different constraints? | Different relationships? | Create subclass? |
| --- | --- | --- | --- | --- |
| NewTSImpact | Same | Same | Same | No |
| NewSectionImpact | Same | Same | Same | No |

**Decision:** Keep one TRImpact class and use the `impactType` enumeration.

### 5.3 TechnicalReport and Spec

**Step 2 decision:**

| Criterion | TechnicalReport | Spec (TS) |
| --- | --- | --- |
| Additional properties | scope, conclusions, trStatus | None |
| Distinct constraints | Draft, Completed, Living | Version-based |
| Distinct relationships | hasTRImpact, referencesTR | Modified by a CR |

**Decision:** Keep TechnicalReport and Spec as independent classes.

### 5.4 A common superclass

| Candidate | TR properties | Spec properties | Shared? | Create superclass? |
| --- | --- | --- | --- | --- |
| Document | trNumber, trVersion | specNumber, specVersion | Similar | No |

**Ontology 101 principle:**

> Introduce classes only when they serve a modeling purpose.
>

**Decision:** Keep the classes independent because no Document superclass is needed.

---

### 6. Class diagram

The diagram shows the initial classes and reference model. Currently, `TRImpact` records a claim. Relationships representing a specification change follow the verification rules in the TR source evidence contract.

```mermaid
flowchart TD
    TR[TechnicalReport] -->|"hasTRImpact 0..*"| TI[TRImpact]
    TI -->|"impactOfTR 1"| TR
    TI -->|impactsSpec| SP[Spec]
    TI -->|impactsSection| SE[Section]
    TR -->|referencesTR| OTHER[Referenced TechnicalReport]
    OTHER -->|referencedByTR| TR
    TR -->|relatedToWorkItem| WI[WorkItem]
    WI -->|hasRelatedTR| TR
    TR -->|targetRelease| REL[Release]
```

`impactType`, `affectedSection`, and `impactDescription` are properties of `TRImpact`. `Spec` comes from Phase 1 and `Section` from Phase 3.

---

### 7. Class definitions

### 7.1 TechnicalReport

| Field | Value |
| --- | --- |
| **Name** | TechnicalReport |
| **Definition** | 3GPP RAN1 Technical Report |
| **Superclass** | None |
| **Subclasses** | None |
| **Identifier** | trNumber |
| **Example instances** | TR 38.769, TR 38.885, TR 38.901 |

### 7.2 TRImpact

| Field | Value |
| --- | --- |
| **Name** | TRImpact |
| **Definition** | A claim about the effect of a TR on a TS or section |
| **Superclass** | None |
| **Subclasses** | None |
| **Identifier** | trImpactId (generated or compound key in the initial design) |
| **Example instances** | "38.769→38.291 (NewTS)" and "38.885→38.211-Section8 (NewSection)" |

---

### 8. Class summary

### 8.1 New Phase 5 classes

| Class | Inheritance | Instance count | Description |
| --- | --- | --- | --- |
| **TechnicalReport** | None (independent) | [P5-V01] | 3GPP TR document |
| **TRImpact** | None (independent) | [P5-V02] | Reified claim of TR-to-TS impact |

### 8.2 Terms not modeled as classes

| Term | Reason | Treatment |
| --- | --- | --- |
| trNumber, trVersion, trTitle, and others | Property values | Step 5 data properties |
| impactType, affectedSection, and others | Property values | Step 5 data properties |
| TRStatus, ImpactType | Enumerated values | Step 6 enumerations |
| hasTRImpact, referencesTR, and others | Relationships | Step 5 object properties |

### 8.3 Cumulative class inventory

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, SessionNotes, Figure, Table, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| Phase-4 | CRPack |
| **Phase-5** | **TechnicalReport, TRImpact** |

---

### 9. Validation

| Check | Result | Notes |
| --- | --- | --- |
| Do the classes express all CQs? | Yes | TR, TRImpact, and four reused classes |
| Does the design avoid unnecessary classes? | Yes | Independent classes suffice. |
| Does it follow the Step 2 decisions? | Yes | Create TechnicalReport and reuse Spec. |
| Does it cover the Step 3 terms? | Yes | Model them as classes, properties, or enumerations. |
| Is it consistent with Phases 1–4? | Yes | Use reification for relationships with properties. |

---

## Step 5: Define properties (slots)

> Method used here: define the attributes and relationships that each class needs as properties.
> Attach a property to the broadest class whose instances share that attribute or relationship.

---

### 1. Goal of Step 5

- Define **properties (slots)** for the classes in Step 4.
- **Data properties** record values such as strings, integers, and booleans.
- **Object properties** connect class instances.
- **Inverse properties** describe the reverse of a relationship.
- Step 6 defines cardinality and other constraints.

---

### 2. Types of properties

| Type | Description | Example |
| --- | --- | --- |
| **Data property** | Value of an object's attribute | trNumber, impactType |
| **Object property** | Relationship to another object | hasTRImpact, impactsSpec |
| **Inverse property** | Reverse relationship | hasTRImpact ↔ impactOfTR |

---

### 3. TechnicalReport properties

### 3.1 Data Property

| Property | Type | Description | Source |
| --- | --- | --- | --- |
| trNumber | String | Unique TR number | TR document number (for example, "38.769") |
| trVersion | String | TR version | TR document version (for example, "19.0.0") |
| trTitle | String | TR title | Title of the TR document |
| trStatus | TRStatus | TR status | Draft, Completed, Living |
| scope | String | Study scope excerpt | First 10 paragraphs of Scope, up to 800 characters |
| conclusions | String | Study conclusions excerpt | First 10 paragraphs of Conclusions, up to 800 characters |
| studyItemRpNumber | String | Study Item RP number | RP-xxxxxx pattern |
| workItemRpNumber | String | Work Item RP number | RP-xxxxxx pattern |

### 3.2 Object properties (new or with expanded domain)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasTRImpact | TRImpact | impactOfTR | Impact claim associated with this TR |
| referencesTR | TechnicalReport | referencedByTR | Another TR cited by this TR |
| referencedByTR | TechnicalReport | referencesTR | A TR citing this TR (inverse) |
| relatedToWorkItem | WorkItem | hasRelatedTR | Work Item associated with this TR |
| targetRelease | Release | — | Declared in Phase 1. Phase 5 adds TR to the domain. |

---

### 4. TRImpact properties

### 4.1 Data Property

| Property | Type | Description | Source |
| --- | --- | --- | --- |
| trImpactId | String | Unique TRImpact identifier | Generated (for example, "38.769-38.291") |
| impactType | ImpactType | Type of impact | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | Affected section number as text | For example, "8", "17", "5.2" |
| impactDescription | String | Description of impact | Analysis result |

**Initial trImpactId patterns:**

- Default: `{trNumber}-{specNumber}` (for example, "38.769-38.291")
- With a section: `{trNumber}-{specNumber}-S{sectionNumber}` (for example, "38.885-38.211-S8")

### 4.2 Object properties (new and inverse)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| impactOfTR | TechnicalReport | hasTRImpact | TR associated with this claim (inverse) |
| impactsSpec | Spec | specImpactedBy | Affected TS |
| specImpactedBy | Spec | impactsSpec | Impact on the TS (inverse from Spec) |
| impactsSection | Section | sectionImpactedBy | Affected Section (optional) |

---

### 5. Properties added to reused classes

Phase 5 adds **inverse relationships** to existing classes:

### 5.1 Spec class (Phase 1)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| specImpactedBy | TRImpact | impactsSpec | TR impact on this TS (inverse) |

### 5.2 Section class (Phase 3)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| sectionImpactedBy | TRImpact | impactsSection | TR impact on this Section (inverse) |

### 5.3 WorkItem class (Phase 1)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasRelatedTR | TechnicalReport | relatedToWorkItem | TR associated with this Work Item (inverse) |

---

### 6. Phase 5 data properties

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | trNumber | TechnicalReport | String | Unique TR number |
| 2 | trVersion | TechnicalReport | String | TR version |
| 3 | trTitle | TechnicalReport | String | TR title |
| 4 | trStatus | TechnicalReport | TRStatus | TR status |
| 5 | scope | TechnicalReport | String | Study scope excerpt |
| 6 | conclusions | TechnicalReport | String | Study conclusions excerpt |
| 7 | studyItemRpNumber | TechnicalReport | String | Study Item RP number |
| 8 | workItemRpNumber | TechnicalReport | String | Work Item RP number |
| 9 | trImpactId | TRImpact | String | Unique TRImpact identifier |
| 10 | impactType | TRImpact | ImpactType | Type of impact |
| 11 | affectedSection | TRImpact | String | Affected section number as text |
| 12 | impactDescription | TRImpact | String | Impact description |

---

### 7. Phase 5 object properties

| # | Property | Domain | Range | Inverse | Description |
| --- | --- | --- | --- | --- | --- |
| 1 | hasTRImpact | TechnicalReport | TRImpact | impactOfTR | TR → Impact |
| 2 | impactOfTR | TRImpact | TechnicalReport | hasTRImpact | Impact to TR (inverse) |
| 3 | impactsSpec | TRImpact | Spec | specImpactedBy | Impact → TS |
| 4 | specImpactedBy | Spec | TRImpact | impactsSpec | TS to impact (inverse) |
| 5 | impactsSection | TRImpact | Section | sectionImpactedBy | Impact → Section |
| 6 | sectionImpactedBy | Section | TRImpact | impactsSection | Section to impact (inverse) |
| 7 | referencesTR | TechnicalReport | TechnicalReport | referencedByTR | Reference from TR to TR |
| 8 | referencedByTR | TechnicalReport | TechnicalReport | referencesTR | Reference from TR to TR (inverse) |
| 9 | relatedToWorkItem | TechnicalReport | WorkItem | hasRelatedTR | TR → WI |
| 10 | hasRelatedTR | WorkItem | TechnicalReport | relatedToWorkItem | Work Item to TR (inverse) |
| * | targetRelease | TechnicalReport | Release | — | Declared in Phase 1. Domain expanded in Phase 5 and excluded from the new property count. |

---

### 8. Inverse property summary

| Forward | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasTRImpact | impactOfTR | TechnicalReport ↔ TRImpact |
| impactsSpec | specImpactedBy | TRImpact ↔ Spec |
| impactsSection | sectionImpactedBy | TRImpact ↔ Section |
| referencesTR | referencedByTR | TechnicalReport ↔ TechnicalReport |
| relatedToWorkItem | hasRelatedTR | TechnicalReport ↔ WorkItem |

*Use reverse traversal in Cypher to query targetRelease in the opposite direction.*

---

### 9. Design decisions

### 9.1 No separate inverse of targetRelease

| Item | Details |
| --- | --- |
| **Decision** | Keep only the existing targetRelease relationship. |
| **Reason** | To list TRs by release, traverse targetRelease in reverse. |
| **Query** | Use a Cypher query for reverse traversal. |

### 9.2 Reuse targetRelease

| Item | Details |
| --- | --- |
| **Decision** | Use the existing Phase 1 property `targetRelease`. |
| **Reason** | Ontology 101 recommends putting a property on the broadest class to which it applies. |
| **Effect** | Tdoc, CR, and TechnicalReport refer to Release using the same property. |

### 9.3 Inferring trStatus (optional)

| Item | Details |
| --- | --- |
| **Decision** | Infer trStatus from the version pattern. |
| **Rule** | v0.x.x maps to Draft. vX.0.0 (X > 0) maps to Completed. vX.Y.Z maps to Living if Y or Z is greater than zero and the TR is on the Living list. |
| **Reason** | Version patterns matched the status categories in the design review. |

---

### 10. Summary

### 10.1 Phase 5 property definitions

See §3 (new TechnicalReport properties), §4 (TRImpact properties), and §5 (additions to reused classes).

### 10.2 Properties by class

| Class | Data Property | Object Property |
| --- | --- | --- |
| TechnicalReport | See §3.1 | See §3.2 |
| TRImpact | See §4.1 | See §4.2 |
| Spec (extended) | — | §5.1 (inverse) |
| Section (extended) | — | §5.2 (inverse) |
| WorkItem (extended) | — | §5.3 (inverse) |

---

### 11. Validation

| Check | Result | Notes |
| --- | --- | --- |
| Does the design cover all CQs? | Yes | It provides terms to express all the design questions. |
| Does it define all Step 3 terms? | Yes | It covers the listed terms and adds trImpactId. |
| Does each class have an identifier? | Yes | trNumber and trImpactId |
| Are inverse properties accounted for? | Yes | See the property list. |
| Are the domains and ranges valid? | Yes | All listed classes exist. |
| Are property names consistent? | Yes | All names use camelCase. |

---

## Step 6: Define constraints (facets)

> Method used here: define value types, allowed values, and cardinalities so input and validation use the same constraints.

---

### 1. Goal of Step 6

- Define **facets** for the properties from Step 5.
- **Cardinality:** Constrain the number of values (0..1, 1, 0..*, 1..*).
- **Required:** Whether a value must exist.
- **Functional:** Whether at most one value is allowed.
- **InverseFunctional:** Whether the inverse relationship is functional.
- **Other characteristics:** Irreflexive, asymmetric, and related constraints.
- **Enumerated values:** List the allowed values.
- **Pattern:** Constrain the format of a value.

---

### 2. Types of facets

| Facet | Description | Example |
| --- | --- | --- |
| **Cardinality** | Number of values | 0..1, 1, 0..*, 1..* |
| **Required** | Whether a value is required | Yes / No |
| **Functional** | At most one value | Yes (maximum 1) |
| **InverseFunctional** | The inverse relationship is functional. | hasTRImpact |
| **Inverse** | Reverse of a relationship | hasTRImpact ↔ impactOfTR |
| **Irreflexive** | A relationship cannot link an instance to itself. | A-R-A is disallowed. |
| **Asymmetric** | A relationship cannot exist in both directions. | A-R-B rules out B-R-A. |

### Cardinality notation

| Notation | Meaning | Required | Functional |
| --- | --- | --- | --- |
| 1 | Exactly one | Yes | Yes |
| 0..1 | Zero or one | No | Yes |
| 1..* | One or more | Yes | No |
| 0..* | Zero or more | No | No |

---

### 3. Enum definitions

### 3.1 TRStatus

| Value | Definition | Example TR |
| --- | --- | --- |
| **Draft** | Study in progress | 38.765 (ISAC) |
| **Completed** | Completed report. Verify whether the TS changed using linked evidence. | 38.769 (Ambient IoT) |
| **Living** | Continuously updated for evaluation | 38.901 (Channel Model) |

### 3.2 ImpactType

| Value | Definition | Example |
| --- | --- | --- |
| **NewTS** | A completely new TS | 38.769 → 38.291 |
| **NewSection** | A new section in an existing TS | 38.885 → Section 8 |
| **ExtendSection** | An extension to an existing TS section | 38.843 → Section 5.2 |
| **NoChange** | No TS change (reference only) | 38.901, 38.812 |

---

### 4. TechnicalReport Data Property Facet

| Property | Type | Cardinality | Required | Constraint | Description |
| --- | --- | --- | --- | --- | --- |
| trNumber | String | 1 | Yes | Primary key, pattern | `^\\d{2}\\.\\d{3}(-\\d+)?$` (for example, 38.769 or 38.760-1) |
| trVersion | String | 1 | Yes | Pattern | `^\d+\.\d+\.\d+$` (for example, 19.0.0) |
| trTitle | String | 1 | Yes | — | Nonempty string |
| trStatus | TRStatus | 1 | ✅ | Enum | Draft, Completed, Living |
| scope | String | 0..1 | No | — | Join the first 10 paragraphs and keep up to 800 characters. |
| conclusions | String | 0..1 | No | — | Join the first 10 paragraphs and keep up to 800 characters. |
| studyItemRpNumber | String | 0..1 | No | Pattern | `^RP-\d{6}$` (for example, RP-213599) |
| workItemRpNumber | String | 0..1 | No | Pattern | `^RP-\d{6}$` (for example, RP-213599) |

---

### 5. TechnicalReport Object Property Facet

| Property | Domain | Range | Cardinality | Functional | InverseFunctional | Inverse | Characteristics |
| --- | --- | --- | --- | --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | 0..* | ❌ | ✅ | impactOfTR | - |
| referencesTR | TR | TR | 0..* | ❌ | ❌ | referencedByTR | Irreflexive |
| referencedByTR | TR | TR | 0..* | ❌ | ❌ | referencesTR | Irreflexive |
| relatedToWorkItem | TR | WorkItem | 0..* | ❌ | ❌ | hasRelatedTR | - |
| targetRelease | TR | Release | 1 | Yes | No | — | Declared in Phase 1, domain expanded |

### Relationship characteristics

| Property | Characteristic | Reason |
| --- | --- | --- |
| referencesTR | Irreflexive | A TR cannot cite itself. |
| referencesTR | NOT Asymmetric | Two TRs may cite each other. |
| referencesTR | NOT Transitive | A→B→C does not automatically imply A→C. |

---

### 6. TRImpact Data Property Facet

| Property | Type | Cardinality | Required | Constraint | Description |
| --- | --- | --- | --- | --- | --- |
| trImpactId | String | 1 | Yes | Primary key | Unique identifier |
| impactType | ImpactType | 1 | ✅ | Enum | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | 0..1 | No | — | Section number as text (for example, "8" or "17") |
| impactDescription | String | 0..1 | No | — | Explanation of the impact |

---

### 7. TRImpact Object Property Facet

| Property | Domain | Range | Cardinality | Functional | InverseFunctional | Inverse | Characteristics |
| --- | --- | --- | --- | --- | --- | --- | --- |
| impactOfTR | TRImpact | TR | 1 | ✅ | ❌ | hasTRImpact | - |
| impactsSpec | TRImpact | Spec | 1 | ✅ | ❌ | specImpactedBy | - |
| impactsSection | TRImpact | Section | 0..1 | ✅ | ❌ | sectionImpactedBy | - |

---

### 8. Object property facets on reused classes

### 8.1 Spec (Phase 1) extension

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| specImpactedBy | Spec | TRImpact | 0..* | ❌ | impactsSpec |

### 8.2 Section (Phase 3) extension

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| sectionImpactedBy | Section | TRImpact | 0..* | ❌ | impactsSection |

### 8.3 WorkItem (Phase 1) extension

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| hasRelatedTR | WorkItem | TR | 0..* | ❌ | relatedToWorkItem |

---

### 9. Required properties

### 9.1 Required data properties

| Class | Required Properties |
| --- | --- |
| TechnicalReport | trNumber, trVersion, trTitle, trStatus |
| TRImpact | trImpactId, impactType |

### 9.2 Required object properties

| Class | Required Properties |
| --- | --- |
| TechnicalReport | targetRelease (1) |
| TRImpact | impactOfTR (1), impactsSpec (1) |

---

### 10. Functional and inverse-functional properties

| Property | Functional | InverseFunctional | Description |
| --- | --- | --- | --- |
| targetRelease | Yes | — | A TR targets only one Release. |
| impactOfTR | Yes | — | Exactly one TR is the source of a given TRImpact. |
| impactsSpec | Yes | — | A TRImpact affects one TS. |
| impactsSection | Yes | — | A TRImpact affects at most one Section. |
| hasTRImpact | — | Yes | Only one TR refers to a given TRImpact. |

---

### 11. Summary of inverse properties

| Property | Inverse | Domain ↔ Range |
| --- | --- | --- |
| hasTRImpact | impactOfTR | TR ↔ TRImpact |
| impactsSpec | specImpactedBy | TRImpact ↔ Spec |
| impactsSection | sectionImpactedBy | TRImpact ↔ Section |
| referencesTR | referencedByTR | TR ↔ TR |
| relatedToWorkItem | hasRelatedTR | TR ↔ WorkItem |

*Use reverse traversal in Cypher to query targetRelease in the opposite direction.*

---

### 12. Data patterns

### 12.1 ID patterns

| Class | Property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `^\d{2}\.\d{3}(-\d+)?$` | 38.769, 38.901, 38.760-1 |
| TRImpact | trImpactId | `{trNumber}-{specNumber}[-S{section}]` | 38.769-38.291, 38.885-38.211-S8 |

### 12.2 Version patterns

| Class | Property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | trVersion | `^\d+\.\d+\.\d+$` | 19.0.0, 16.2.0 |

### 12.3 Reference ID patterns

| Class | Property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | studyItemRpNumber | `^RP-\d{6}$` | RP-213599 |
| TechnicalReport | workItemRpNumber | `^RP-\d{6}$` | RP-213599 |

---

### 13. Summary

### 13.1 Phase 5 facets

See §4–§5 (TechnicalReport facets), §6–§7 (TRImpact facets), §8 (facets for reused classes), §9 (required properties), and §10 (functional and inverse-functional properties).

### 13.2 Constraints by class

See Step 6 §3–§8.

### 13.3 Enumeration definitions

| Enumeration | Values |
| --- | --- |
| TRStatus | Draft, Completed, Living |
| ImpactType | NewTS, NewSection, ExtendSection, NoChange |

### 13.4 Relationship characteristics

| Property | Irreflexive | Asymmetric | Transitive |
| --- | --- | --- | --- |
| referencesTR | ✅ | ❌ | ❌ |
| referencedByTR | ✅ | ❌ | ❌ |

---

### 14. Validation

| Check | Result | Notes |
| --- | --- | --- |
| Is this consistent with Phases 1–4? | Yes | Cardinality, functional and inverse-functional properties, and characteristics |
| Can the model express all CQs? | Yes | The design covers all proposed questions. |
| Do the enumerations cover the expected values? | Yes | See TRStatus and ImpactType in §3.1 and §3.2. |
| Do the patterns match? | Yes | Regular expressions were checked in the original review. |
| Are the required properties appropriate? | Yes | They were checked against the source fields. |

---

## Step 7: Instance generation specification

> Method used here: build instances from the class and property definitions, then verify them with the competency questions.

---

### 1. Goal of Step 7

- Define **instance generation rules** based on the classes, properties, and constraints in Steps 4–6.
- **ID generation rules**. Patterns for instance identifiers.
- **Input mapping**. Map values from TR documents to properties.
- **Example instances**. Examples modeled on real inputs.

---

### 2. Input data

| Source | Format | Count | Purpose |
| --- | --- | --- | --- |
| TR documents | Word (.docx) | [P5-V01] | TechnicalReport instances |
| TR-to-TS impact mapping | CSV input in the original design. For the current workflow, follow the shared TR source evidence contract. | Principal TRs (see the list) | TRImpact instances |

### 2.1 TR document inventory

| TR | Title | Release | Status | ImpactType |
| --- | --- | --- | --- | --- |
| 38.769 | Study on Ambient IoT | Rel-19 | Completed | NewTS |
| 38.889 | Study on NR-based access to unlicensed spectrum | Rel-16 | Completed | NewTS |
| 38.885 | Study on NR Vehicle-to-Everything (V2X) | Rel-16 | Completed | NewSection |
| 38.875 | Study on support of reduced capability NR devices | Rel-17 | Completed | NewSection |
| 38.869 | Study on low-power Wake Up Signal and Receiver | Rel-18 | Completed | NewSection |
| 38.843 | Study on AI/ML for NR air interface | Rel-18 | Completed | ExtendSection |
| 38.857 | Study on NR positioning enhancements | Rel-17 | Completed | ExtendSection |
| 38.840 | Study on UE power saving in NR | Rel-16 | Completed | ExtendSection |
| 38.901 | Study on channel model | Rel-14+ | Living | NoChange |
| 38.812 | Study on NOMA for NR | Rel-16 | Completed | NoChange |

---

### 3. Instance counts

| Phase | Class | Instance count | Status |
| --- | --- | --- | --- |
| **Phase 5** | **TechnicalReport** | **[P5-V01]** | 🔶 New |
| **Phase 5** | **TRImpact** | **[P5-V02]** | 🔶 New |

### 3.1 TRImpact generation rules

**How the initial design handled NoChange**. The current generator also records `NoChange` as a `TRImpact` claim. The rule below describes the earlier design. Current generation and loading follow the [TR source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md) at the beginning of this document.

- NoChange means there is no direct effect on a TS (reference or evaluation only).
- The initial design **does not generate TRImpact** for a TR classified as NoChange.
- Examples: 38.901 (channel model) and 38.812 (NOMA).

---

### 4. ID generation rules

### 4.1 ID principles

| Principle | Meaning |
| --- | --- |
| Uniqueness | Unique within the class. |
| Immutability | Cannot change once generated. |
| Meaningful IDs | Reflect the domain concept. |
| Traceability | Can be matched to the input data. |

### 4.2 ID patterns by class

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `\d{2}\.\d{3}(-\d+)?` | 38.769, 38.901, 38.760-1 |
| TRImpact | trImpactId | `{trNumber}-{specNumber}[-S{section}]` | 38.769-38.291, 38.885-38.211-S8 |

### 4.3 ID reference format (URI prefix)

| Class | Prefix | Example |
| --- | --- | --- |
| TechnicalReport | `tr:` | `tr:38.769` |
| TRImpact | `impact:` | `impact:38.769-38.291` |
| Spec (Phase-1) | `spec:` | `spec:38.211` |
| Section (Phase-3) | `section:` | `section:38.211-8` |
| WorkItem (Phase-1) | `wi:` | `wi:NR_AIoT` |
| Release (Phase-1) | `rel:` | `rel:Rel-19` |

---

### 5. Creating cross-reference targets

### 5.1 Cross-specification references

Processing rules for the Spec referenced by `impactsSpec`:

| Condition | Action |
| --- | --- |
| Present in the Phase 1 Spec instances | Reuse the existing instance. |
| Absent from the Phase 1 Spec instances | Create a minimal Spec instance with specNumber only. |

**Example**:

- TR 38.769 references TS 38.291.
- If 38.291 is absent from Phase 1, create a Spec instance with specNumber="38.291".

### 5.2 Cross-Section reference rules

Processing rules for the Section referenced by `impactsSection`:

| Condition | Handling |
| --- | --- |
| Present in the Phase 3 Section instances | Reuse the existing instance. |
| Absent from the Phase 3 Section instances | Create a minimal Section instance with sectionId and sectionNumber only. |

**Example**:

- TR 38.885 references Section 8 of TS 38.211.
- If Section 38.211-8 is absent from Phase 3, create a Section instance with sectionId="38.211-8" and sectionNumber="8".

### 5.3 Minimum properties for dynamically generated instances

| Class | Required properties | Optional properties (null allowed) |
| --- | --- | --- |
| Spec | specNumber | specVersion, specTitle |
| Section | sectionId, sectionNumber | sectionTitle |

---

### 6. Generate TechnicalReport instances

### 6.1 Map source data to properties

| Property | Input location | Transformation |
| --- | --- | --- |
| trNumber | Document number | Extract with `\d{2}\.\d{3}`. |
| trVersion | Document version | Extract from the cover sheet (for example, "V19.0.0"). |
| trTitle | Document title | Extract from the cover sheet. |
| trStatus | Document status | Determine whether Draft, Completed, or Living. |
| scope | Scope section | Concatenate the first ten paragraphs and keep up to 800 characters. |
| conclusions | Conclusions section | Concatenate the first ten paragraphs and keep up to 800 characters. |
| studyItemRpNumber | Scope section | Extract the `RP-\d{6}` pattern. |
| workItemRpNumber | Scope section | Extract the `RP-\d{6}` pattern. |

### 6.2 Object property mappings

| Property | Input | Target class | Mapping rule |
| --- | --- | --- | --- |
| targetRelease | Document version or cover sheet | Release | Match by release name. |
| relatedToWorkItem | Scope section | WorkItem | Match by WI code. |
| referencesTR | References section | TechnicalReport | Match by TR number. |
| hasTRImpact | Analysis output | TRImpact | Link the impact instance. |

### 6.3 Example instances from the initial design

The sample JSON below illustrates the field structure. `scope` and `conclusions` mark where to put source text. The TR–TS combinations, statuses, and identifiers in these examples alone do not verify incorporation into a specification.

**TR 38.769 (Ambient IoT) - Completed, NewTS:**

```json
{
  "@type": "TechnicalReport",
  "@id": "tr:38.769",
  "trNumber": "38.769",
  "trVersion": "19.0.0",
  "trTitle": "Study on Ambient IoT (Internet of Things) for NR",
  "trStatus": "Completed",
  "scope": "<opening excerpt from Scope>",
  "conclusions": "<opening excerpt from Conclusions>",
  "studyItemRpNumber": "RP-213599",
  "targetRelease": { "@id": "rel:Rel-19" },
  "relatedToWorkItem": [
    { "@id": "wi:NR_AIoT" }
  ],
  "referencesTR": [
    { "@id": "tr:38.901" }
  ],
  "hasTRImpact": [
    { "@id": "impact:38.769-38.291" }
  ]
}

```

**TR 38.901 (Channel Model) - Living, NoChange:**

```json
{
  "@type": "TechnicalReport",
  "@id": "tr:38.901",
  "trNumber": "38.901",
  "trVersion": "17.1.0",
  "trTitle": "Study on channel model for frequencies from 0.5 to 100 GHz",
  "trStatus": "Living",
  "scope": "<opening excerpt from Scope>",
  "conclusions": "<opening excerpt from Conclusions>",
  "targetRelease": { "@id": "rel:Rel-14" },
  "referencesTR": [],
  "hasTRImpact": []
}

```

*The initial examples left hasTRImpact empty for a Living or NoChange TR. The current generator also generates NoChange claims when present in the input.*

---

### 7. Generate TRImpact instances in the original design

### 7.1 Generation conditions

| Condition | Generate TRImpact? |
| --- | --- |
| impactType = NewTS | ✅ Generate |
| impactType = NewSection | ✅ Generate |
| impactType = ExtendSection | ✅ Generate |
| impactType = NoChange | ❌ Do not generate |

### 7.2 Map source data to properties

| Property | Input | Transformation |
| --- | --- | --- |
| trImpactId | Generated | `{trNumber}-{specNumber}[-S{section}]` |
| impactType | Analysis output | NewTS, NewSection, ExtendSection |
| affectedSection | Analysis output | Affected section number as text. |
| impactDescription | Analysis output | Description of the impact. |

### 7.3 Object property mappings

| Property | Input | Target class | Mapping rule |
| --- | --- | --- | --- |
| impactOfTR | Analysis output | TechnicalReport | Match by TR number. |
| impactsSpec | Analysis output | Spec | Match by specification number. Can be created dynamically. |
| impactsSection | Analysis output | Section | Match by Section ID. Optional; the design allows dynamic creation. |

### 7.4 Illustrative instances

The examples show how initial candidates were structured. To find verified incorporation, query the generated output that links each claim to the decision, source, and scope required by the source evidence contract.

**NewTS example (38.769 to 38.291)**:

```json
{
  "@type": "TRImpact",
  "@id": "impact:38.769-38.291",
  "trImpactId": "38.769-38.291",
  "impactType": "NewTS",
  "impactDescription": "<initial description of a candidate new specification, with source evidence and verification scope to be linked upon confirmation>",
  "impactOfTR": { "@id": "tr:38.769" },
  "impactsSpec": { "@id": "spec:38.291" }
}

```

**NewSection example (38.885 to 38.211 Section 8)**:

```json
{
  "@type": "TRImpact",
  "@id": "impact:38.885-38.211-S8",
  "trImpactId": "38.885-38.211-S8",
  "impactType": "NewSection",
  "affectedSection": "8",
  "impactDescription": "<initial description of a candidate new section, with source evidence and verification scope to be linked upon confirmation>",
  "impactOfTR": { "@id": "tr:38.885" },
  "impactsSpec": { "@id": "spec:38.211" },
  "impactsSection": { "@id": "section:38.211-8" }
}

```

**ExtendSection example (38.843 to 38.214 Section 5.2)**:

```json
{
  "@type": "TRImpact",
  "@id": "impact:38.843-38.214-S5.2",
  "trImpactId": "38.843-38.214-S5.2",
  "impactType": "ExtendSection",
  "affectedSection": "5.2",
  "impactDescription": "<initial description of a candidate change to an existing section, with source evidence and verification scope to be linked upon confirmation>",
  "impactOfTR": { "@id": "tr:38.843" },
  "impactsSpec": { "@id": "spec:38.214" },
  "impactsSection": { "@id": "section:38.214-5.2" }
}

```

---

### 8. Generation order in the original design

```
[1. Check existing instances]
Check Phase 1 Spec instances
Check Phase 1 Release instances
Check Phase 1 WorkItem instances
Check Phase 3 Section instances
    │
    ▼
[2. Create instances dynamically if needed]
Check the Spec or Section referenced by the TR or TRImpact
    │
    ├─ Spec present in Phase 1 → reuse the existing instance
    ├─ Spec absent from Phase 1 → create a minimal Spec instance
    ├─ Section present in Phase 3 → reuse the existing instance
    ├─ Section absent from Phase 3 → create a minimal Section instance
    │
    ▼
[3. Generate TechnicalReport instances]
Parse the TR documents ([P5-V01])
    │
    ├─ Extract trNumber, trVersion, trTitle, and trStatus
    ├─ Extract scope and conclusions summaries
    ├─ Extract studyItemRpNumber and workItemRpNumber when present
    ├─ Link targetRelease
    ├─ Link relatedToWorkItem when available
    ├─ Link referencesTR when available
    │
    ▼
[4. Generate TRImpact instances]
TR-to-TS impact mapping (original CSV input)
    │
    ├─ For NoChange → omit TRImpact
    ├─ For NewTS, NewSection, or ExtendSection:
    │   ├─ Create a TRImpact instance
    │   ├─ Link impactOfTR
    │   ├─ Link impactsSpec (may create the target dynamically)
    │   ├─ Link impactsSection if known (may create the target dynamically)
    │
    ▼
[5. Link TR.hasTRImpact]
Update TechnicalReport.hasTRImpact
    │
    ▼
[6. Generate inverse relationships automatically]
referencedByTR ← referencesTR
specImpactedBy ← impactsSpec
sectionImpactedBy ← impactsSection
hasRelatedTR ← relatedToWorkItem
impactOfTR ← hasTRImpact
```

---

### 9. Automatic creation of inverse relationships

| When creating the forward relationship | Automatically create the inverse relationship |
| --- | --- |
| TR -[referencesTR]-> TR | TR -[referencedByTR]-> TR |
| TR -[hasTRImpact]-> TRImpact | TRImpact -[impactOfTR]-> TR |
| TRImpact -[impactsSpec]-> Spec | Spec -[specImpactedBy]-> TRImpact |
| TRImpact -[impactsSection]-> Section | Section -[sectionImpactedBy]-> TRImpact |
| TR -[relatedToWorkItem]-> WorkItem | WorkItem -[hasRelatedTR]-> TR |

**Neo4j implementation**:

```
// Create referencedByTR automatically when creating referencesTR
MATCH (tr1:TechnicalReport)-[r:referencesTR]->(tr2:TechnicalReport)
MERGE (tr2)-[:referencedByTR]->(tr1)

// Create impactOfTR automatically when creating hasTRImpact
MATCH (tr:TechnicalReport)-[r:hasTRImpact]->(impact:TRImpact)
MERGE (impact)-[:impactOfTR]->(tr)

// Create specImpactedBy automatically when creating impactsSpec
MATCH (impact:TRImpact)-[r:impactsSpec]->(spec:Spec)
MERGE (spec)-[:specImpactedBy]->(impact)

// Create sectionImpactedBy automatically when creating impactsSection
MATCH (impact:TRImpact)-[r:impactsSection]->(sec:Section)
MERGE (sec)-[:sectionImpactedBy]->(impact)

// Create hasRelatedTR automatically when creating relatedToWorkItem
MATCH (tr:TechnicalReport)-[r:relatedToWorkItem]->(wi:WorkItem)
MERGE (wi)-[:hasRelatedTR]->(tr)

```

---

### 10. Validation rules

### 10.1 Integrity checks

| Validation item | Rule | Error handling |
| --- | --- | --- |
| Duplicate TR ID | trNumber must be unique. | Log an error and skip. |
| Duplicate TRImpact ID | trImpactId must be unique. | Log an error and skip. |
| Self-reference | The referencesTR target cannot be the same TR. | Ignore (irreflexive property). |

### 10.2 Required property checks

| Class | Required data properties | Required object properties |
| --- | --- | --- |
| TechnicalReport | trNumber, trVersion, trTitle, trStatus | targetRelease |
| TRImpact | trImpactId, impactType | impactOfTR, impactsSpec |

### 10.3 Referential integrity checks

| Validation item | Rule | Error handling |
| --- | --- | --- |
| targetRelease exists | The target Release exists in Phase 1. | Log an error. |
| relatedToWorkItem exists | The target WorkItem exists in Phase 1. | Log a warning (optional property). |
| referencesTR exists | The target TR exists in Phase 5. | Log a warning (optional property). |
| impactsSpec exists | The target Spec exists or can be generated dynamically. | Generate dynamically. |
| impactsSection exists | The target Section exists or can be generated dynamically. | Generate dynamically. |

### 10.4 Enum validation

| Property | Allowed values |
| --- | --- |
| trStatus | Draft, Completed, Living |
| impactType | NewTS, NewSection, ExtendSection, NoChange |

### 10.5 Pattern validation

| Property | Pattern | Example |
| --- | --- | --- |
| trNumber | `^\d{2}\.\d{3}(-\d+)?$` | 38.769 ✅, 38.760-1 ✅, 38.7 ❌ |
| trVersion | `^\d+\.\d+\.\d+$` | 19.0.0 ✅ |
| studyItemRpNumber | `^RP-\d{6}$` | RP-213599 ✅ |
| workItemRpNumber | `^RP-\d{6}$` | RP-213599 ✅ |

### 10.6 Count checks

| Validation item | Expected value |
| --- | --- |
| Total TechnicalReport count | [P5-V01] |
| Total TRImpact count | [P5-V02] |
| targetRelease links | [P5-V01] (100%) |
| hasTRImpact links | Completed TRs (see Appendix A for the distribution). |

---

### 11. Summary

### 11.1 Instance generation specification

| Class | ID pattern | Input | Expected count |
| --- | --- | --- | --- |
| TechnicalReport | `{trNumber}` | TR document | [P5-V01] |
| TRImpact | `{trNumber}-{specNumber}[-S{section}]` | Analysis output | [P5-V02] |
| Spec (dynamically generated) | `{specNumber}` | TR reference | [P5-V03] (combined Spec and Section count) |
| Section (dynamically generated) | `{specNumber}-{sectionNumber}` | TR reference | [P5-V03] (combined Spec and Section count) |

### 11.2 Relationship generation summary

| Relationship | Source | Target | Inverse |
| --- | --- | --- | --- |
| targetRelease | TR | Release | - |
| relatedToWorkItem | TR | WorkItem | hasRelatedTR |
| referencesTR | TR | TR | referencedByTR |
| hasTRImpact | TR | TRImpact | impactOfTR |
| impactsSpec | TRImpact | Spec | specImpactedBy |
| impactsSection | TRImpact | Section | sectionImpactedBy |

### 11.3 Cumulative inventory

| Phase | Class |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Summary, SessionNotes, Figure, Table, Chart |
| Phase-3 | Section, TSTable, TSFigure |
| Phase-4 | CRPack |
| **Phase 5** | **TechnicalReport ([P5-V01]), TRImpact ([P5-V02]), and dynamically generated instances ([P5-V03])** |

---

### 12. Validation of the original design

| Validation item | Result | Notes |
| --- | --- | --- |
| Consistent with Phases 1–4? | ✅ | ID rules, mappings, and example format. |
| Cross-references can be generated dynamically? | ✅ | Rules for dynamically generating Spec and Section. |
| Is NoChange handling clear? | ✅ | TRImpact omitted in the initial design. |
| Do the validation rules cover all the required checks? | ✅ | Integrity, references, enums, patterns, and counts. |

---

## Phase 5 ontology design completed

| Item | Details |
| --- | --- |
| Classes | TechnicalReport and TRImpact |
| Data properties | See the list. |
| Object properties (new) | See the list. |
| Object properties (extended domain) | targetRelease |
| Enum | TRStatus, ImpactType |
| Instances | [P5-V01]+[P5-V02]+[P5-V03] |

---

## Appendix A: Observations from the initial build

> These counts and PASS results describe the initial local build and validation. Measure and record the selected input scope and results for each new installation.
>

> When adding a meeting, collect the source documents, generate and load the graph, run CQ validation, and record both the run's input scope and results.
>

| ID | Item | Reference value | Notes |
| --- | --- | --- | --- |
| P5-V01 | TechnicalReport instance count | 26 | Parsed from TR documents. |
| P5-V02 | TRImpact instance count | 29 | Based on TR–TS impact analysis, excluding NoChange. |
| P5-V03 | Dynamically generated instance count | 0 | The design allows minimal Spec or Section instances if they are missing from Phase 1 or 3. Phase 1 already contained every TS in the impact table, and the generator creates no Section instances. |

### A.2 Implementation CQ validation

> The CQs in Step 1 inform the ontology design.
>

> The implementation validated the CQs in §4. The numbering follows §4.
>

| CQ group | Count | Result | Notes |
| --- | --- | --- | --- |
| CQ1 (TR study status) | 4 | 4/4 PASS |  |
| CQ2 (Trace incorporation into TSs) | 5 | 5/5 PASS | CQ2-6 and CQ2-7 were not implemented (future extensions). |
| CQ3 (Impact by technology) | 3 | 3/3 PASS |  |
| CQ4 (Study impact by release) | 3 | 3/3 PASS |  |
| CQ5 (TR cross-references) | 3 | 3/3 PASS | 25 referencesTR relationships (Phase 5.1). |
| Dataset | v2.0 | [P5-V01]+[P5-V02]+[P5-V03] instances |  |

### A.3 Object property implementation

> This table records TTL declarations and Neo4j loading for the initial inputs. Current relationships to incorporated changes in authoritative specifications depend on evidence verification.
>
>
| Object property | Declared in TTL | Loaded into Neo4j | Implementation status | Notes |
| --- | --- | --- | --- | --- |
| hasTRImpact | ✅ | ✅ | Implemented | 29 |
| impactOfTR | ✅ | ✅ | Implemented | 29 (inverse) |
| impactsSpec | ✅ | ✅ | Implemented | 29 |
| specImpactedBy | ✅ | ✅ | Implemented | 29 (inverse) |
| impactsSection | ✅ | ✅ | Implemented | 21 |
| sectionImpactedBy | ✅ | ✅ | Implemented | 21 (inverse) |
| referencesTR | ✅ | ✅ | Implemented | 25 from 13 of the 26 TRs. Completed in Phase 5.1. |
| referencedByTR | ✅ | ✅ | Implemented | 25 automatically generated inverse links. Completed in Phase 5.1. |
| relatedToWorkItem | ✅ | ✅ | Implemented | 26 |
| hasRelatedTR | ✅ | ✅ | Implemented | 26 (inverse) |
| targetRelease | ✅ | ✅ | Implemented | 26. Declared in Phase 1, with the domain extended in Phase 5. |
