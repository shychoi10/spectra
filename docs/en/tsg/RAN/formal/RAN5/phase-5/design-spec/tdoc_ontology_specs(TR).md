# Phase 5: Extend the ontology for conformance testing engineers, part 3 (TR)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-5/design-spec/tdoc_ontology_specs(TR).md)

Examples of body text, context and equations use placeholders or synthetic values to show the field structure. Each user generates the actual source and parsed output locally. Historical build counts refer to the scope recorded in the relevant section.

The current generation, loading and semantic validation follow the [TR source-evidence contract](../../../../../build/standards/tr_source_evidence_contract.md). This document preserves earlier design and execution counts. In the current schema, `TRImpact` records claims, including `NoChange`. Canonical impact relationships require a causal claim with status `source_verified`. Separate evidence relationships represent discussion and recommendations.

The RAN5 parser derives trStatus from the major version. Completed classifies the research report itself. Confirm any TS changes separately through IMPACTS_SPEC, TRImpact and their linked source evidence. Reverse lookups of TRs by Release can traverse Cypher relationships in reverse without storing an inverse relationship. Scope and Conclusions each concatenate the first 10 paragraphs up to 800 characters. hasTRImpact allows 0..* instances, including NoChange claims.

## Step 1: Define domain and scope

> Ontology 101 design procedure
>
> Start ontology development by deciding what domain to model and how much of it to cover.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**The structure of 3GPP RAN5 Technical Reports (TRs) and their relationships to Technical Specifications (TSs)**

RAN5 is the Conformance Testing Working Group. Its TRs report studies on test methodologies, test tolerance calculations and derivation of test points.

### 1.2 For what are we going to use the ontology?

**Extend the Phase 1–4 ontology** to support:

- TR-to-TS traceability: identify specifications that incorporate findings from TR studies
- TR impact analysis by type, including ExtendSection and NoChange
- Search over TR Scope and Conclusions
- Links from TRs to existing Phase 1–4 WorkItems and Companies

### 1.3 Who will use and maintain the ontology?

| User | Main needs |
| --- | --- |
| **Conformance testing engineer** | Find TR study results and track which TSs they affect |
| **Standards engineer** | Understand the research behind test requirements |
| **Strategy and planning** | Analyze trends in test methodology |
| **IP and patents** | Use TR Conclusions to trace conformance testing contributions |

### 1.4 Data sources

| Phase | Data sources | Historical status |
| --- | --- | --- |
| Phase 1 | Tdoc_list (Excel) | Built |
| Phase 2 | Final Report (Word) | Built |
| Phase 3 | TS documents (Word) | Built |
| Phase 4 | CR bodies (Word) | Built |
| **Phase 5** | **TR documents ([P5-V01], Word)** | Added in this phase |

### 1.5 Prerequisites

> This ontology extends Phases 1–4.
>
> - Preserve all classes, relationships and instances from Phases 1–4.
> - Add TR document information and link it to existing TS and CR data.
> - Ensure all existing CQs remain answerable.

### 1.6 Characteristics of the RAN5 TR corpus

Results from scanning the TR DOCX input directory:

| Item | Value | Evidence |
| --- | --- | --- |
| TR documents | [P5-V01] (38.903, 38.905, 38.918) | All items in the TR directory |
| TRImpact count | [P5-V02] | `tr_impact_mapping.csv` |
| Multi-part TRs | 0 | All input documents are single DOCX files |
| ImpactType distribution | See [P5-V10] | NewTS and NewSection branches unused |
| Target specification series | 38.5xx | Impact mapping |
| TDoc pattern | `R5-\d{6}` (six digits) | RAN5 format |
| Resolution type (Phase 2 dependency) | Conclusion only | Phase 2 preliminary scan |
| Domain | Conformance testing | RAN5 WG |

---

### 2. Scope

### 2.1 Included

| Category | Included | Compared to Phases 1–4 |
| --- | --- | --- |
| **TR metadata** | TR number, version, release and status | **New** |
| **Main TR sections** | Summaries of Scope and Conclusions | **New** |
| **TR-to-TS impact links** | ImpactType and target TS | **New** |
| **Cross-references among TRs** | Other TRs mentioned by a TR | **New** |
| **WorkItem links** | TR ↔ WorkItem | **Extended** |

### 2.2 Excluded

| Excluded | Handled by |
| --- | --- |
| Entire TR body text | Vector database |
| Measurement data | Vector database |
| Numerical values of test parameters | Vector database |
| Annex details | Vector database |

### 2.3 Graph database and vector database responsibilities

| Graph DB (Phase-5) | Vector DB |
| --- | --- |
| TR metadata (number, version, release and status) | Full TR body text |
| TR Scope and Conclusions extracts (first 10 paragraphs, at most 800 characters) | Numerical measurement results |
| TR-to-TS impact links | Test parameter details |
| References between TRs | Annex details |

**Join keys:** `trNumber` (e.g. `38.903`), `specNumber` (e.g. `38.521-1`)

---

### 3. Terminology

| Term | Definition | Ontology | Example |
| --- | --- | --- | --- |
| **TR** | Technical Report (research report) | TechnicalReport (Phase 5) | 38.903 |
| **TS** | Technical Specification | Spec (Phase 1) | 38.521-1 |
| **ImpactType** | Type of impact a TR has on a TS | Enum (Phase 5) | ExtendSection, NoChange |
| **TRStatus** | Report status inferred from the version by the parser | Enum (Phase 5) | Completed |

### 3.1 Distinctions

| Terms | Distinction |
| --- | --- |
| TR vs. TS | A TR is an informative research report. A TS is a normative technical specification. |
| Spec vs. TS | Spec is the Phase 1 class for specification numbers, including TS and TR identifiers. TS names the Technical Specification document type. |
| TR vs. TDoc | A TR is a type of standards document. A TDoc is a meeting contribution. |

### 3.2 ImpactType definitions (RAN5)

| ImpactType | Meaning | RAN5 example |
| --- | --- | --- |
| **NewTS** | Create a completely new TS | Unused by RAN5, where conformance TS changes mostly extend existing documents |
| **NewSection** | Add a new section to an existing TS | Unused by RAN5 |
| **ExtendSection** | Extend an existing TS section | TR 38.903 → TS 38.521-1/2/3, 38.522 and 38.533 (test tolerance derivation) |
| **NoChange** | Study only, without a TS change | TR 38.918 (network slicing study) |

### 3.3 TRStatus definitions

| TRStatus | Meaning | RAN5 example |
| --- | --- | --- |
| **Draft** | Study in progress | (TBD on implementation) |
| **Completed** | Research report classified as complete by the parser. Confirm TS changes separately through the impact type and source evidence. | 38.903, 38.905, 38.918 |

### 3.4 RAN5 TR characteristics

| Characteristic | Description | Design implications |
| --- | --- | --- |
| **Small TR corpus** | [P5-V01] (38.903, 38.905, 38.918) | Straightforward to parse |
| **Single-file reports** | No multi-part reports | No multi-part handling required |
| **Mostly ExtendSection claims** | See [P5-V10] | Extends testing methodology |
| **NewTS and NewSection unused** | RAN5 only extends existing TSs in this corpus | Branch for creation of new TSs unused |
| **Impact on 38.5xx** | 38.521-1/2/3/4, 38.522 and 38.533 | Conformance testing specifications |

---

### 4. Competency Questions

### CQ1: TR research status

| # | Question |
| --- | --- |
| 1-1 | What is the full list of RAN5 TRs? |
| 1-2 | What is the Scope of a TR? |
| 1-3 | What are the Conclusions of a TR? |
| 1-4 | Which TRs have status Completed? |

### CQ2: Trace TS impact (primary use case)

| # | Question |
| --- | --- |
| 2-1 | Which TSs did a given TR affect? |
| 2-2 | What is the ImpactType of a given TR? |
| 2-3 | Which TRs had an ExtendSection impact? |
| 2-4 | Which TRs are NoChange (study only)? |
| 2-5 | Which TRs affected a given TS (reverse lookup)? |

### CQ3: Impact by technology

| # | Question |
| --- | --- |
| 3-1 | Which TSs did TR 38.903 affect? |
| 3-2 | Which TSs did TR 38.905 affect? |
| 3-3 | What are the findings of TR 38.918 (NoChange)? |

### CQ4: Research impact by release

| # | Question |
| --- | --- |
| 4-1 | Which TRs target a given Release? |
| 4-2 | Which TRs affected 38.521-1 and what were their impact types? |
| 4-3 | Which TRs affected 38.533 and what were their impact types? |

### CQ5: References between TRs

| # | Question |
| --- | --- |
| 5-1 | Which other TRs does a given TR reference? |
| 5-2 | Which other TRs reference a given TR (reverse lookup)? |
| 5-3 | What are the top N most-referenced TRs? |

---

### 5. CQ result rules

### 5.1 Sort order

| CQ group | Primary sort | Secondary sort |
| --- | --- | --- |
| CQ1 | trNumber ASC | - |
| CQ2 | ImpactType ASC | trNumber ASC |
| CQ3 | trNumber ASC | specNumber ASC |
| CQ4 | Release DESC | trNumber ASC |
| CQ5 | Reference count DESC | trNumber ASC |

### 5.2 Result count

| CQ type | Default | Applicable CQs |
| --- | --- | --- |
| Single result | 1 | 1-2, 1-3, 2-2 |
| List | 10 | All others |
| Top N | 10 | 5-3 |

---

### 6. Constraints

| Item | Constraint | Notes |
| --- | --- | --- |
| **TR-to-TS impact claims** | Link the original CSV claims to their source-evidence assessment | Canonical relationships are generated from causal claims with status `source_verified` |
| **References between TRs** | Extract automatically from References | Match the TR number regular expression |
| **TR scope** | RAN5 38.9xx ([P5-V01]) | 38.903, 38.905 and 38.918 |
| **TR versions** | One selected primary document per directory | Prefer the version and release from the cover over the filename-derived values |
| **TR-to-WorkItem links** | The parser extracts candidate RP properties from SID/WID markers in the Scope and body. `relatedToWorkItem` is part of the design but the current RAN5 loader does not load the relationship. | Require one candidate per role and check for role conflicts |

---

### 7. CQ summary

| CQ group | Purpose |
| --- | --- |
| CQ1. TR research status | TR metadata |
| CQ2. Trace TS impact | **Core: follow research results to specifications** |
| CQ3. Impact by technology | Summarize the TS impact of specific TRs |
| CQ4. Research impact by release | Research by release and technology |
| CQ5. References between TRs | TR reference network |

---

## Step 2: Consider reusing existing ontologies

> Ontology 101 design procedure
>
> Review existing ontologies and decide whether any of them can be reused.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Evaluate reuse from Phases 1–4

| Phase | Core classes | Phase 5 connection |
| --- | --- | --- |
| **Phase 1** | Spec, Meeting, Tdoc, Release, WorkItem, Company | Links to Spec (TR→TS) |
| **Phase 2** | Conclusion, Table, Figure | No direct link |
| **Phase 3** | Section, TSTable, TSFigure | Links to Section (TR→Section) |
| **Phase 4** | CRPack | Indirect link (TR→TS→CR) |

> RAN5 Phase 2 has only Conclusion, not Agreement or WorkingAssumption.

### 2. Core decision: Add a TechnicalReport class

Phase 1 Spec identifies specification numbers, including TS and TR numbers, and represents the target of a CR's modifies relationship. Add a separate **TechnicalReport** class for report-specific properties such as scope, conclusions and trStatus.

| Decision | Rationale |
| --- | --- |
| Add TechnicalReport | Report-specific properties (scope, conclusions, trStatus and impactType) |
| Reuse Spec | TS affected by a TR (unchanged from Phase 1) |
| Reuse Section | Section affected by a TR (optional) |
| Reuse WorkItem | Work item linked to the TR |

### 3. Reuse summary

| Category | Items | Origin |
| --- | --- | --- |
| **Reused** | Spec, Section, WorkItem, Release | Phases 1 and 3 |
| **New** | TechnicalReport, TRImpact, TRStatus, ImpactType | Phase 5 |

---

## Step 3: List important terms

> Ontology 101 design procedure
>
> List the important terms for the things and relationships to be described.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Data sources

| Item | Details |
| --- | --- |
| Documents | TRs ([P5-V01], 38.903, 38.905, 38.918) |
| Format | Individual Word documents |
| Scope | RAN5 study items related to conformance testing |

### 1.1 RAN5 TR inputs used in the initial build

| TR | Title | Release | ImpactType |
| --- | --- | --- | --- |
| 38.903 | Derivation of test tolerances and measurement uncertainty for UE conformance | Rel-15+ | ExtendSection |
| 38.905 | Derivation of test points for radio TX/RX | Rel-15+ | ExtendSection |
| 38.918 | Study on 5G NR UE Full Stack Testing for Network Slicing | Rel-18 | NoChange |

---

### 2. Candidate classes

| Term | Data source | Notes |
| --- | --- | --- |
| **TechnicalReport** | Entire TR document | Added in Phase 5, represents the TR itself |
| **TRImpact** | tr_impact_mapping.csv | Added in Phase 5, represents the TR-to-TS impact as its own instance (reification) |

### 3. Candidate TechnicalReport data properties

| Term | Type | Required | Notes |
| --- | --- | --- | --- |
| trNumber | String | Yes | For example, "38.903" |
| trVersion | String | Yes | For example, "19.0.0" |
| trTitle | String | Yes | TR title |
| trStatus | TRStatus | ✅ | Completed |
| scope | String | No | Scope summary |
| conclusions | String | No | Conclusions summary |
| studyItemRpNumber | String | ❌ | RP-xxxxxx |
| workItemRpNumber | String | ❌ | RP-xxxxxx |

### 4. Candidate TRImpact data properties

| Term | Type | Required | Notes |
| --- | --- | --- | --- |
| trImpactId | String | Yes | Unique identifier |
| impactType | ImpactType | ✅ | ExtendSection, NoChange |
| affectedSection | String | No | Affected section number (empty for RAN5) |
| impactDescription | String | No | Impact description |

### 5. Candidate object properties

**TechnicalReport**

| Term | Domain | Range | Inverse | Notes |
| --- | --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | impactOfTR | Impacts associated with the TR |
| referencesTR | TR | TR | referencedByTR | TR that is referenced |
| referencedByTR | TR | TR | referencesTR | TR that makes the reference |
| relatedToWorkItem | TR | WorkItem | hasRelatedTR | Work item associated with the TR |
| targetRelease | TR | Release | - | Target release of the TR |

**TRImpact**

| Term | Domain | Range | Inverse | Notes |
| --- | --- | --- | --- | --- |
| impactOfTR | TRImpact | TR | hasTRImpact | Source TR (inverse) |
| impactsSpec | TRImpact | Spec | specImpactedBy | Affected TS |
| specImpactedBy | Spec | TRImpact | impactsSpec | Impact on the TS |
| impactsSection | TRImpact | Section | sectionImpactedBy | Affected section (optional) |

### 6. Candidate enumerations

**TRStatus:**

| Value | Meaning |
| --- | --- |
| Draft | In progress |
| Completed | Complete |

**ImpactType:**

| Value | Meaning |
| --- | --- |
| NewTS | Create a TS |
| NewSection | Add a section |
| ExtendSection | Extend an existing section |
| NoChange | No TS change |

---

## Step 4: Define classes and hierarchies

> Ontology 101 design procedure
>
> Define the classes and their hierarchy.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. Classes added in Phase 5

| Class | Definition | Parent | Children |
| --- | --- | --- | --- |
| **TechnicalReport** | The TR document itself (RAN5 38.9xx) | None | None |
| **TRImpact** | Reified TR-to-TS impact relationship | None | None |

### 2. Why reify the impact relationship?

| Option | Description | Decision |
| --- | --- | --- |
| A. Store properties directly on the relationship | TR-[IMPACTS{type:..}]→TS | Rejected: more complexity |
| B. Add a TRImpact class (reification) | TR→TRImpact→TS | Chosen: consistent with Phases 1–4 |

The intermediate TRImpact class preserves claim identity and properties. Linked EvidenceAssertion and EvidenceFragment instances represent the assessment and the original evidence.

### 3. Full class hierarchy

```
┌─────────────────────────────────────────────────────────────────┐
│                    RAN5 TR Ontology (Phase-5)                    │
├─────────────────────────────────────────────────────────────────┤
│  [Phase-1] Tdoc, CR, LS, Meeting, Company, ... Spec ◄──┐        │
│  [Phase-2] Resolution, Conclusion, Table               │        │
│  [Phase-3] Section ◄────────────────────────────┐      │        │
│  [Phase-4] CRPack                               │      │        │
│  [Phase-5] TechnicalReport ⭐                  │      │        │
│              │                                  │      │        │
│              └──[hasTRImpact]──→ TRImpact ⭐  │      │        │
│                                       │         │      │        │
│                                       ├──[impactsSpec]──┘       │
│                                       └──[impactsSection]─┘     │
└─────────────────────────────────────────────────────────────────┘
```

### 4. Classes by phase

| Phase | Classes |
| --- | --- |
| Phase-1 | Tdoc, CR, LS, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup |
| Phase-2 | Resolution, Conclusion, Table, Figure |
| Phase-3 | Section, TSTable, TSFigure |
| Phase-4 | CRPack |
| **Phase-5** | **TechnicalReport, TRImpact** |

---

## Step 5: Define properties (slots)

> Ontology 101 design procedure
>
> Define the properties of class instances and their links to other instances.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. TechnicalReport properties

### 1.1 Data Property

| Property | Type | Cardinality | Required | Data source |
| --- | --- | --- | --- | --- |
| trNumber | String | 1 | Yes | Filename (e.g. "38.903") |
| trVersion | String | 1 | Yes | Prefer the cover version, otherwise use the filename version code (e.g. "19.2.0") |
| trTitle | String | 1 | Yes | TR document title |
| trStatus | TRStatus | 1 | ✅ | Draft, Completed |
| scope | String | 0..1 | No | Concatenate the first 10 paragraphs of Scope, up to 800 characters |
| conclusions | String | 0..1 | No | Concatenate the first 10 paragraphs of a section starting with "Conclusion" or "Recommendation", up to 800 characters |
| studyItemRpNumber | String | 0..1 | No | RP-xxxxxx pattern |
| workItemRpNumber | String | 0..1 | No | RP-xxxxxx pattern |

### 1.2 Object Property

| Property | Range | Cardinality | Inverse | Notes |
| --- | --- | --- | --- | --- |
| hasTRImpact | TRImpact | 0..* | impactOfTR | Impacts associated with the TR |
| referencesTR | TR | 0..* | referencedByTR | Other TRs referenced |
| referencedByTR | TR | 0..* | referencesTR | Reverse references |
| relatedToWorkItem | WorkItem | 0..* | hasRelatedTR | TR-to-WI link |
| targetRelease | Release | 0..1 | - | Target release of the TR |

---

### 2. TRImpact properties

### 2.1 Data Property

| Property | Type | Cardinality | Required | Data source |
| --- | --- | --- | --- | --- |
| trImpactId | String | 1 | Yes | Generated from target, section and CSV row according to Step 7 §6 |
| impactType | ImpactType | 1 | ✅ | tr_impact_mapping.csv |
| affectedSection | String | 0..1 | No | (Empty for RAN5) |
| impactDescription | String | 0..1 | No | impactDescription column |

### 2.2 Object Property

| Property | Range | Cardinality | Inverse | Notes |
| --- | --- | --- | --- | --- |
| impactOfTR | TR | 1 | hasTRImpact | Source TR (functional) |
| impactsSpec | Spec | 0..1 | specImpactedBy | TS linked to a causal claim with status `source_verified` |
| impactsSection | Section | 0..* | sectionImpactedBy | Section linked to a verified causal claim and evidence for a specific version |

---

### 3. Inverse relationships added to existing classes

| Property | Domain | Range | Inverse |
| --- | --- | --- | --- |
| specImpactedBy | Spec | TRImpact | impactsSpec |
| sectionImpactedBy | Section | TRImpact | impactsSection |
| hasRelatedTR | WorkItem | TR | relatedToWorkItem |

---

### 4. All object properties added in Phase 5

| # | Property | Domain | Range | Inverse |
| --- | --- | --- | --- | --- |
| 1 | hasTRImpact | TR | TRImpact | impactOfTR |
| 2 | impactOfTR | TRImpact | TR | hasTRImpact |
| 3 | impactsSpec | TRImpact | Spec | specImpactedBy |
| 4 | specImpactedBy | Spec | TRImpact | impactsSpec |
| 5 | impactsSection | TRImpact | Section | sectionImpactedBy |
| 6 | sectionImpactedBy | Section | TRImpact | impactsSection |
| 7 | referencesTR | TR | TR | referencedByTR |
| 8 | referencedByTR | TR | TR | referencesTR |
| 9 | relatedToWorkItem | TR | WorkItem | hasRelatedTR |
| 10 | hasRelatedTR | WorkItem | TR | relatedToWorkItem |
| 11 | targetRelease | TR | Release | - |

### 5. All data properties added in Phase 5

| # | Property | Domain | Type |
| --- | --- | --- | --- |
| 1 | trNumber | TR | String |
| 2 | trVersion | TR | String |
| 3 | trTitle | TR | String |
| 4 | trStatus | TR | TRStatus |
| 5 | scope | TR | String |
| 6 | conclusions | TR | String |
| 7 | studyItemRpNumber | TR | String |
| 8 | workItemRpNumber | TR | String |
| 9 | trImpactId | TRImpact | String |
| 10 | impactType | TRImpact | ImpactType |
| 11 | affectedSection | TRImpact | String |
| 12 | impactDescription | TRImpact | String |

---

## Step 6: Define constraints (facets)

> Ontology 101 design procedure
>
> Define constraints such as value ranges and cardinality.
> — Summary of the design procedure in Noy & McGuinness, *Ontology Development 101*
>

---

### 1. TechnicalReport Facet

| Property | Type | Cardinality | Required | Constraint |
| --- | --- | --- | --- | --- |
| trNumber | String | 1 | Yes | Primary key, pattern: `38\.\d{3}` |
| trVersion | String | 1 | Yes | Pattern: `\d+\.\d+\.\d+` |
| trTitle | String | 1 | ✅ | - |
| trStatus | TRStatus | 1 | ✅ | Enum: Draft, Completed |
| scope | String | 0..1 | ❌ | - |
| conclusions | String | 0..1 | ❌ | - |

### 2. TRImpact Facet

| Property | Type | Cardinality | Required | Constraint |
| --- | --- | --- | --- | --- |
| trImpactId | String | 1 | ✅ | PK |
| impactType | ImpactType | 1 | ✅ | Enum |
| affectedSection | String | 0..1 | ❌ | - |
| impactDescription | String | 0..1 | ❌ | - |

### 3. Functional and inverse-functional properties

| Property | Functional | InverseFunctional |
| --- | --- | --- |
| impactOfTR | ✅ | - |
| hasTRImpact | - | ✅ |
| targetRelease | ✅ | - |

### 4. Inverse properties

| Forward | Inverse |
| --- | --- |
| hasTRImpact | impactOfTR |
| impactsSpec | specImpactedBy |
| impactsSection | sectionImpactedBy |
| referencesTR | referencedByTR |
| relatedToWorkItem | hasRelatedTR |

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
| TR documents | Word (.docx) | [P5-V01] | TR metadata, scope and conclusions |
| tr_impact_mapping.csv | CSV | [P5-V02] rows | TRImpact instances |

### 2. TR document list

| TR | Filename | Version code | Notes |
| --- | --- | --- | --- |
| 38.903 | 38903-j20.docx | j20 | Test tolerance derivation |
| 38.905 | 38905-j30.docx | j30 | Test point derivation |
| 38.918 | 38918-i40.docx | i40 | Network Slicing study (NoChange) |

### 3. ID generation

| Class | ID property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `38\.\d{3}` | 38.903 |
| TRImpact | trImpactId | Target, section and row rule in Step 7 §6 | 38.903-38.521-1 |

### 4. Extract trVersion

Decode the filename version code to a version string. If the version and release can be extracted from the actual cover, use those values first:

- `j20` → 19.2.0 (j=19)
- `j30` → 19.3.0
- `i40` → 18.4.0 (i=18)

Alphabetic codes: a=10, b=11, ..., i=18, j=19, k=20

### 5. Parse TR documents

| Property | Extraction method |
| --- | --- |
| trTitle | Document title on the first page |
| scope | Concatenate the first 10 paragraphs under the Scope Heading 1, up to 800 characters |
| conclusions | Concatenate the first 10 paragraphs under a Conclusion or Recommendation Heading 1, up to 800 characters |
| trStatus | Draft if the major version is 0, otherwise Completed |
| studyItemRpNumber | The RP-\d{6} number in a Scope or body paragraph with a single number and only an SID or Study Item marker (exclude LS paragraphs). Store it only if there is exactly one candidate and it differs from the workItemRpNumber candidate. |
| workItemRpNumber | The RP-\d{6} number in a Scope or body paragraph with a single number and only a WID or Work Item marker (exclude LS paragraphs). Store it only if there is exactly one candidate and it differs from the studyItemRpNumber candidate. |
| referencesTR | Extract the 38\.\d{3} pattern from References |

### 6. TRImpact generation

Create a TRImpact instance for each row of `tr_impact_mapping.csv`:

```
trNumber, impactType, impactsSpec, impactsSection, impactDescription
38.903, ExtendSection, 38.521-1, , "Test tolerance derivation ..."
```

- For a row with a target Spec, use `{trNumber}-{impactsSpec}` as the ID and append `-S{impactsSection}` if it has a section.
- For a row without a target Spec, use `{trNumber}-{impactType}-{i}` as the ID, where `i` is the zero-based CSV data row index. Duplicate IDs stop generation.
- The generator keeps the original CSV rows and additional claims found in the source. It attaches evidence assessments to each claim through `assess_impacts` and `evidence_instance`.
- Use `candidateImpactsSpec` and `candidateImpactsSection` for the original target candidates. Create canonical `impactsSpec` and `impactsSection` relationships for causal claims with status `source_verified`.
- Preserve `NoChange` as a claim record with assessment scope and evidence. Appendix A reflects the initial build with nine CSV rows.

### 7. Example instances

The following synthetic examples illustrate the original property structure. For current evidence status, canonical relationships and IDs, follow the generation rules in §6 and the TR source-evidence contract.

### 7.1 TechnicalReport example (38.903)

```json
{
  "@type": "TechnicalReport",
  "@id": "tdoc:tr/38.903",
  "trNumber": "38.903",
  "trVersion": "19.2.0",
  "trTitle": "Derivation of test tolerances and measurement uncertainty for User Equipment conformance test cases",
  "trStatus": "Completed",
  "scope": "...",
  "conclusions": "...",
  "hasTRImpact": [
    { "@id": "tdoc:trimpact/38.903-38.521-1" },
    { "@id": "tdoc:trimpact/38.903-38.521-2" },
    { "@id": "tdoc:trimpact/38.903-38.521-3" },
    { "@id": "tdoc:trimpact/38.903-38.522" },
    { "@id": "tdoc:trimpact/38.903-38.533" }
  ]
}
```

### 7.2 TRImpact example

The `impactDescription` below is a synthetic value illustrating the field.

```json
{
  "@type": "TRImpact",
  "@id": "tdoc:trimpact/38.903-38.521-1",
  "trImpactId": "38.903-38.521-1",
  "impactType": "ExtendSection",
  "impactDescription": "Expand the section on test conditions and tolerances based on the review findings.",
  "impactOfTR": { "@id": "tdoc:tr/38.903" },
  "impactsSpec": { "@id": "tdoc:spec/38.521-1" }
}
```

### 7.3 NoChange example (38.918)

```json
{
  "@type": "TRImpact",
  "@id": "tdoc:trimpact/38.918-NoChange-8",
  "trImpactId": "38.918-NoChange-8",
  "impactType": "NoChange",
  "impactDescription": "NoChange claim about the scope of the study's direct outputs at completion.",
  "impactOfTR": { "@id": "tdoc:tr/38.918" }
}
```

### 8. Generation order

```
1. Parse TR documents to create TechnicalReport instances ([P5-V01]).
2. Generate TRImpact instances from CSV and source-discovered claims, with their evidence assessments.
3. Create hasTRImpact and impactOfTR relationships ([P5-V04] and [P5-V05]).
4. Create impactsSpec for verified causal claims and record the original target candidates.
5. Create referencesTR relationships by analyzing References in each TR.
6. relatedToWorkItem is in the design scope. The loader currently saves RP candidate properties without loading this relationship.
```

### 9. Validation rules

| Check | Rule |
| --- | --- |
| TR instance count | See Appendix A [P5-V01] |
| TRImpact instance count | See Appendix A [P5-V02] |
| impactsSpec relationship count | Reconcile the count of causal claims with status `source_verified` and their target links. See Appendix A [P5-V03] for the historical measurement. |
| specImpactedBy relationship count (inverse of impactsSpec) | [P5-V06] |
| scope property coverage | [P5-V07] (Scope extracted from 100% of TRs) |
| referencesTR relationship count | [P5-V09] (whether RAN5 TRs reference each other) |
| TRStatus | Compare against the classification rule for the major version of each input |
| CQ validation | [P5-V11] records 18 / 18 PASS on the historical run. Rerun CQ validation using current inputs and evidence status. |

---

## Phase 5 ontology design summary

| Item | Details |
| --- | --- |
| **New classes** | TechnicalReport, TRImpact |

---

## Appendix A: Baseline measurements

> The table records initial build measurements. When updating inputs, verify parsing, loading, evidence assessments and CQ results together. Record the counts for that run separately.
>

> **Enter measured values after implementation.** Leave the table out until you have measurements rather than filling it with “not measured” rows.
>

| ID | Metric | Baseline | Notes |
| --- | --- | --- | --- |
| P5-V01 | TechnicalReport instances | **3** | 38.903, 38.905, 38.918 |
| P5-V02 | TRImpact instances | **9** | Based on nine rows in tr_impact_mapping.csv |
| P5-V03 | impactsSpec relationships | **8** | Excluding one NoChange |
| P5-V04 | hasTRImpact relationships | **9** | TR → TRImpact |
| P5-V05 | impactOfTR relationships | **9** | TRImpact → TR |
| P5-V06 | specImpactedBy relationships | **8** | Inverse of impactsSpec |
| P5-V07 | scope coverage | **3 / 3** (100%) | Scope extracted from every TR |
| P5-V08 | conclusions coverage | **1 / 3** (33%) | Only 38.918 has conclusions |
| P5-V09 | referencesTR relationships | **0** | No references between the three RAN5 TRs |
| P5-V10 | ImpactType distribution | **ExtendSection=8, NoChange=1** | No RAN5 NewTS or NewSection instances |
| P5-V11 | CQs passed | **18 / 18** (100%) | CQ1×4 + CQ2×5 + CQ3×3 + CQ4×3 + CQ5×3 (5 design groups and 18 validation items) |

### A.2 Implementation CQ validation

| Item | Design CQs (design specification) | Validation CQs (implementation) |
| --- | --- | --- |
| Count | CQ1–CQ5 (5 groups) | 18 items (P5-V11) |
| Historical validation | - | 18 / 18 PASS |
| Result file | - | Phase 5 CQ Cypher results |

---
