# Phase 5: Extend the ontology for hardware and software engineers (TRs, part 3)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-5/design-spec/tdoc_ontology_specs(TR).md)

Current version 7.0.0 generation, loading, and semantic validation follow the [TR source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md). Steps 1–7 below record the initial design. See the [Phase 5 guide](../README.md) for the current execution order and inputs. The figures in this document are observations from an earlier local build. In the current model, `TRImpact` records claims including `NoChange`. Causal claims verified as `source_verified` can establish relationships to incorporated changes in the authoritative specification. Separate evidence relationships represent discussion and recommendations.

How to interpret status: each WG parser classifies `trStatus` using version, release, and the Living list. Completed describes the report's status. Verify whether a TS changed from IMPACTS_SPEC, TRImpact, and the linked documents. TR lookup by release is supported by following the existing edge in reverse in Cypher. Scope and Conclusions join the first 10 paragraphs and limit the result to 800 characters. hasTRImpact permits 0..* claims, including NoChange.

## Step 1: Define the domain and scope

> Ontology 101 principle
>
>
> *"We suggest starting the development of an ontology by defining its domain and scope. That is, answer several basic questions: What is the domain that the ontology will cover? For what we are going to use the ontology? For what types of questions the information in the ontology should provide answers? Who will use and maintain the ontology?"*
>
> — Noy & McGuinness, Ontology Development 101
>

---

### 1. Answers to basic questions

### 1.1 What is the domain?

**Structure of 3GPP RAN4 Technical Reports (TRs) and their relationships to Technical Specifications (TSs)**

RAN4 covers radio frequency (RF), electromagnetic compatibility (EMC), and antenna performance requirements. Its TRs document findings from studies on topics such as new frequency bands, carrier aggregation and dual connectivity band combinations, and measurement methods.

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
| **Hardware and software engineers** | Understand the research behind RF and EMC test requirements. |
| **Strategy and planning** | Analyze trends in frequency bands and band combinations. |
| **Intellectual property and patents** | Trace evidence of RF technology contributions in TR conclusions. |

### 1.4 Data sources

| Phase | Data sources | Historical status |
| --- | --- | --- |
| Phase 1 | Tdoc_list (Excel) | Built |
| Phase 2 | Final Report (Word) | Built |
| Phase-3 | TS documents (Word) | ✅ Implemented |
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
| Simulation and measurement data | Covered by the vector database. |
| RF performance tables and figures | Covered by the vector database. |
| Annex details | Vector database |

### 2.3 Graph database and vector database responsibilities

| Graph DB (Phase-5) | Vector DB |
| --- | --- |
| TR metadata (number, version, release and status) | Full TR body text |
| Excerpts of TR Scope and Conclusions (first ten paragraphs, up to 800 characters) | Numerical simulation and measurement results |
| TR–TS impact relationships | Detailed RF requirements for each band combination |
| References between TRs | Annex details |

**Join keys**. `trNumber`, for example `38.803`, and `specNumber`, for example `38.101-1`.

**Why these values belong in the graph database:**

- Scope and Conclusions are stored as excerpt metadata from the first ten paragraphs of the relevant section, concatenated to a maximum of 800 characters.
- CQ answers use these properties directly through Text-to-Cypher queries.
- These serve the same purpose as Phase 4's `summaryOfChange`.

---

### 3. Terminology

| Term | Definition | Ontology | Example |
| --- | --- | --- | --- |
| **TR** | Technical Report (study report) | TechnicalReport (Phase 5) | 38.803 |
| **TS** | Technical Specification | Spec (Phase 1) | 38.101-1 |
| **ImpactType** | Type of impact a TR had on a TS | Enum (Phase 5) | NewTS, NewSection, and others |
| **TRStatus** | Current classification of a TR | Enum (Phase 5) | Draft, Completed, Living |

### 3.1 Distinctions

| Terms | Distinction |
| --- | --- |
| TR vs. TS | A TR is an informative research report. A TS is a normative technical specification. |
| Spec vs. TS | Spec is the Phase 1 class name for a TS, which is the official 3GPP term. |
| TR vs. TDoc | A TR is a type of standards document. A TDoc is a meeting contribution. |
| Multipart TR versus a single TR | 38.716-01-01 is part 01, volume 01 of TR 38.716. Each part is a separate TechnicalReport instance. |

### 3.2 ImpactType definitions

| ImpactType | Description | Example |
| --- | --- | --- |
| **NewTS** | Creation of a new TS. | TR 38.803 to TS 38.101-3 |
| **NewSection** | Addition of a section to an existing TS. | TR 38.xxx to Section N |
| **ExtendSection** | Extension of an existing TS section. | TR 38.746 to an extension of the TS 38.101-1 band table |
| **NoChange** | No TS change. For reference or research. | Ongoing studies or TRs for data collection |

### 3.3 TRStatus definitions

| TRStatus | Description | Example TR |
| --- | --- | --- |
| **Draft** | Study ongoing. | 38.922 |
| **Completed** | The study report is classified as complete. Verify any incorporation into a TS from separate evidence of that link. | 38.803 |
| **Living** | Updated continually. | 38.717 series (new band combinations added over time) |

### 3.4 RAN4-specific TR characteristics

| Characteristic | Description | Design implications |
| --- | --- | --- |
| **Multipart TRs** | 38.716-XX-YY, 38.717-XX-YY, 38.718-XX-YY, 38.719-XX-YY, and 38.817-XX | Include multipart numbers in the trNumber pattern. |
| **Conclusions present only in some TRs** | Most band-combination TRs collect data. See [P5-V06] for measured coverage. | conclusions is optional. |
| **Deep heading structure** | Heading levels 8 and 9 subdivide band combinations. | The parser accommodates variable heading depths. |
| **Wide variation in document size** | Paragraph counts vary considerably between TRs. | Account for parsing timeouts. |
| **Regulations section** | NTN and frequency-related TRs include regulatory background. | Outside ontology scope and covered by the vector database. |
| **TS references concentrated in a few series** | References mainly point to 38.101, 38.104, 38.133, and 38.141. | Limits the observed impactsSpec target TSs. |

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
| 3-1 | Which TSs and sections did the early NR RF study, TR 38.803, influence? |
| 3-2 | How did the study of FR2 extension to 52.6–71 GHz (TR 38.820) affect the specifications? |
| 3-3 | How did the NTN RF requirements study (TR 38.863) affect the specifications, and what changed? |

> These scenarios group the TR-to-TS impact questions from CQ2 by technology. They illustrate NR RF, FR2, and NTN RF, the main areas in RAN4.
>

### CQ4: Research impact by release

| # | Question |
| --- | --- |
| 4-1 | Which TRs target Rel-17, and what impact type does each record? |
| 4-2 | What is the current status and scope of the IAB RF requirements study (TR 38.809)? |
| 4-3 | What did the RedCap RF requirements study (TR 38.860) conclude, and what has been incorporated into the specifications? |

### CQ5: References between TRs

| # | Question |
| --- | --- |
| 5-1 | Which other TRs does a given TR reference? |
| 5-2 | Which other TRs reference a given TR (reverse lookup)? |
| 5-3 | What are the top N most-referenced TRs? |

> Based on referencesTR and referencedByTR.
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
| **TR–TS impact relationships** | Based on LLM analysis | Extracted from Scope, Conclusions, and References. |
| **References between TRs** | Extract automatically from References | Match the TR number regular expression |
| **TR scope** | RAN4-related TRs in the 38.7xx, 38.8xx, and 38.9xx series | [P5-V01] including multipart documents |
| **TR version** | The original build used only the latest version | Version history was outside that build |
| **TR-to-WorkItem links** | Extract from the TR Scope | RP-xxxxxx pattern |
| **Share with conclusions** | Present in some reports | See [P5-V06] for measured coverage. |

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

> Ontology 101 principle
>
>
> *"It is almost always worth considering what someone else has done and checking if we can refine and extend existing sources for our particular domain and task."*
>
> — Noy & McGuinness, Ontology Development 101
>

---

### 1. Review Candidates for Reuse

### 1.1 Existing SPECTRA ontology (Phases 1–4)

| Phase | Main classes | Phase 5 integration |
| --- | --- | --- |
| **Phase 1** | Spec, Meeting, Tdoc, WorkItem, Company, CR | ✅ Links to Spec (TR to TS) and WorkItem (TR and WI). |
| **Phase 2** | Resolution, Agreement, Conclusion, WorkingAssumption, Table | △ Indirect link when tracing a TR's discussion history. |
| **Phase 3** | Section, TSTable, TSFigure | Links to Section (TR→Section) |
| **Phase 4** | CRPack | △ Indirect link through TR to TS to CRPack. |

**R-J5 evaluation of the Phase 4 dependency**:

- The Phase 5 pipeline (TR parsing, TRImpact generation, and Neo4j loading) **does not directly query** Phase 4 CR or CRPack instances. TR-to-TS links target Phase 3 Section instances (ExtendSection in §3.3), and the Phase 9 vector database uses only `trNumber` (§3.4).
- An indirect link describes **a path for analysis**. CRs in a CRPack may modify the same Spec that a TR discusses. **Loading Phase 4 is not a prerequisite** to reproduce Phase 5.
- The formal reproduction dependencies are Phase 1 Spec and WorkItem and Phase 3 Section. Phases 2 and 4 are optional for shared analyses.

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
├── specNumber: String (for example, "38.101-1")
└── specVersion: String (optional)

```

**Characteristics of Phase 1 Spec**

- Instances: 357 (RAN4 Phase 1).
- Use: target of the CR relationship `modifies` (a TS changed by a CR).
- A `specType` property was not needed to distinguish a TS from a TR.

### 2.2 TR-specific properties

| Property | Needed for TRs? | Needed for TSs? | Meaning |
| --- | --- | --- | --- |
| scope | Yes | No | Summary of the research scope |
| conclusions | Yes | No | Summary of research conclusions |
| trStatus | Yes | No | Draft, Completed, Living |
| impactType | Yes | No | NewTS, NewSection, and so on |
| referencedTRs | Yes | No | Other TRs cited |

### 2.3 Compare the modeling options

| Option | Description | Advantage | Trade-off |
| --- | --- | --- | --- |
| **A. Extend Spec** | Add specType and TR properties to Spec. | One class | Adds properties to TSs that do not need them. |
| **B. Create TechnicalReport** | Model TRs separately from Spec. | Separates the two document types | New class |
| **C. Subclass Spec** | TechnicalReport extends Spec. | Reuses common properties | More complex |

### 2.4 Applying the Ontology 101 method

> "Subclasses of a class usually (1) have additional properties that the superclass does not have, or (2) restrictions different from those of the superclass, or (3) participate in different relationships than the superclasses"
>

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
- CRs **modify TSs only**. TRs are not revised by CRs.
- Phase 1 Spec therefore **effectively contains only TSs**.

**Decision: omit specType.**

---

### 3. Reuse from Phases 1–4

### 3.1 Spec class (Phase 1)

```
Existing definition:
├── specNumber: String (for example, "38.101-1")
└── specVersion: String

```

**Reuse decision:**

- The Phase 1 Spec class continues to represent TSs.
- Phase 5 models TRs with the **separate TechnicalReport class**.
- The original design depicts TR-to-TS impact as `TechnicalReport --IMPACTS--> Spec`.

### 3.2 WorkItem class (Phase 1)

```
Existing definition:
├── workItemId: String (for example, "NR_RF_req")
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
├── sectionNumber: String (for example, "6.2")
├── sectionTitle: String
└── belongs to Spec via belongsToSpec (hasSection links only to top-level sections)

```

**Reuse decision:**

- A TR can affect a specific TS section, for example TR 38.803 to Section 6 of TS 38.101.
- **Reuse the existing Section class and refer to Sections from TRImpact.**

---

### 4. Reuse and new elements

| Element | Decision | Reason |
| --- | --- | --- |
| **TechnicalReport** | New | Scope, conclusions, and other TR-specific properties |
| **TRStatus** | New enum | Draft, Completed, Living |
| **ImpactType** | New enum | NewTS, NewSection, ExtendSection, NoChange |
| **IMPACTS relationship** | New | TR-to-TS impact with properties |
| **Spec** | ♻️ Reuse | TS affected by the TR, reused from Phase 1. |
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
| affectedSection | String? | Number of the affected section (for example, "6" or "7"). |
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
| Add a specType property? | ❌ Not needed | Phase 1 Spec effectively contains only TSs. |
| Modify Spec? | Keep the existing class. | Preserve the Phase 1 definition. |

---

## Step 3: List important terms

> Ontology 101 principle
>
>
> *"It is useful to write down a list of all terms we would like either to make statements about or to explain to a user. What are the terms we would like to talk about? What properties do those terms have? What would we like to say about those terms?"*
>
> — Noy & McGuinness, Ontology Development 101
>

---

### 1. Goal of Step 3

- List **the nouns and verbs** used in the domain.
- Collect terms **before separating classes from properties**.
- Check whether the values **can be extracted from the TRs**.

---

### 2. Sources

| Item | Description |
| --- | --- |
| Documents | [P5-V01] TRs (38.716 through 38.922) |
| Format | Word |
| Scope | Rel-14 through Rel-19 |

### 2.1 Selected TRs reviewed during design

| TR | Title | Release | ImpactType |
| --- | --- | --- | --- |
| 38.803 | Study on new radio access technology: Radio Frequency (RF) | Rel-15 | NewTS |
| 38.817-01 | CA/DC Band Combinations (Vol. 1) | Rel-15+ | Living |
| 38.810 | Study on test methods | Rel-15 | ExtendSection |
| 38.809 | Study on NR IAB RF requirements | Rel-16 | ExtendSection |
| 38.860 | Study on RF requirements for NR RedCap | Rel-17 | ExtendSection |
| 38.820 | Study on 52.6 to 71 GHz | Rel-17 | ExtendSection |
| 38.863 | Study on RF requirements for NTN | Rel-17 | ExtendSection |
| 38.741 | Study on NR NTN | Rel-17 | ExtendSection |
| 38.746 | Band n106, n107 | Rel-18 | ExtendSection |
| 38.908 | Study on RAN4 led NR-NTN | Rel-18 | ExtendSection |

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
| trNumber | String | TechnicalReport | ✅ | ✅ | For example, "38.803" or "38.716-01-01". |
| trVersion | String | TechnicalReport | ✅ | ✅ | For example, "15.0.0". |
| trTitle | String | TechnicalReport | ✅ | ✅ | For example, "Study on new radio access technology". |
| trStatus | TRStatus | TechnicalReport | ✅ | ✅ | Draft, Completed, Living |
| scope | String | TechnicalReport | Yes | No | Scope section excerpt (1–10 sentences in the initial design) |
| conclusions | String | TechnicalReport | △ | ❌ | Summary of the Conclusions section, present in some TRs. See [P5-V06]. |
| studyItemRpNumber | String | TechnicalReport | △ | ❌ | Study item RP number in RP-xxxxxx format. See [P5-V07] for the measured extraction rate. |
| workItemRpNumber | String | TechnicalReport | △ | ❌ | Work item RP number in RP-xxxxxx format. See [P5-V08] for the measured extraction rate. |

### 3.3 TRImpact data property candidates

| Term | Type | Class | Available? | Required? | Notes |
| --- | --- | --- | --- | --- | --- |
| trImpactId | String | TRImpact | Yes | Yes | Unique TRImpact identifier |
| impactType | ImpactType | TRImpact | ✅ | ✅ | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | TRImpact | ✅ | ❌ | Text of the affected section number (for example, "6" or "7"). See [P5-V09] for measured coverage. |
| impactDescription | String | TRImpact | Yes | No | Description of the impact |

### 3.4 Object property candidates

**TechnicalReport**

| Term | Domain | Range | Inverse | Available? | Notes |
| --- | --- | --- | --- | --- | --- |
| hasTRImpact | TR | TRImpact | impactOfTR | ✅ | Impact relationship recorded for the TR. See [P5-V03] for the measured count. |
| referencesTR | TR | TR | referencedByTR | ✅ | Other TRs referenced by this TR. See [P5-V04] for the measured count. |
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
| Draft | Study ongoing. | 38.922 |
| Completed | The study report is classified as complete. Verify incorporation into a TS from separate evidence of that link. | 38.803 |
| Living | Updated continually. | 38.717 series |

**ImpactType:**

| Value | Definition | Example TR |
| --- | --- | --- |
| NewTS | Creation of a new TS. | 38.803 to 38.101-3 |
| NewSection | Addition of a section to an existing TS. | 38.xxx to Section N |
| ExtendSection | Extension of a section in an existing TS. | 38.746 to a band extension in 38.101-1 |
| NoChange | No change to the TS. The TR is for reference. | Ongoing TR |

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

### CQ3: Impact by technology

| CQ | Question | Required terms |
| --- | --- | --- |
| 3-1 | Which TSs and sections did the NR RF study TR 38.803 influence? | TechnicalReport, **hasTRImpact**, TRImpact, **impactsSpec**, Spec, **impactsSection**, Section |
| 3-2 | How did the FR2 extension study TR 38.820 affect the specifications? | TechnicalReport, hasTRImpact, TRImpact, impactsSpec, Spec, **impactType** |
| 3-3 | How did the NTN RF study TR 38.863 affect the specifications, and what changed? | TechnicalReport, hasTRImpact, TRImpact, impactsSpec, Spec, impactsSection, Section, **impactDescription** |

### CQ4: Research and impact by release

| CQ | Question | Required terms |
| --- | --- | --- |
| 4-1 | Which studies target Rel-17, and what types of impact did each have on the specifications? | TechnicalReport, **targetRelease**, Release, hasTRImpact, TRImpact, impactType |
| 4-2 | What is the current status and scope of the IAB RF study (TR 38.809)? | TechnicalReport, trNumber, **trStatus**, **scope** |
| 4-3 | What did the RedCap RF study TR 38.860 conclude, and what was incorporated into the specifications? | TechnicalReport, trNumber, **conclusions**, hasTRImpact, TRImpact, impactsSpec, Spec |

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
| Candidate data properties | See the lists in §§3.2 and 3.3. |
| Candidate object properties | See the list in §3.4. |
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
| Do CQs that need inverse relationships have them? | ✅ | CQs 2-5, 3-2, and 4-1 |
| Can these be extracted from the TR documents? | ✅ | Some values need LLM analysis. |
| Are all terms within the Step 1 scope? | Yes | All terms fit the scope. |
| Is the vocabulary consistent with Step 2? | Yes | TechnicalReport is new. Spec is reused. |
| Is the design consistent with Phases 1–4? | Yes | Reification avoids placing the properties on the relationships directly. |

---

## Step 4: Define the classes and class hierarchy

> Ontology 101 principle
>
>
> *"Define the classes and the class hierarchy... A class can have subclasses that represent concepts that are more specific than the superclass."*
>
> *"Subclasses of a class usually (1) have additional properties that the superclass does not have, or (2) restrictions different from those of the superclass, or (3) participate in different relationships than the superclasses"*
>
> — Noy & McGuinness, Ontology Development 101
>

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
| **TRImpact** | ✅ (estimated count [P5-V02]) | ✅ | ✅ Class | Added in Phase 5 (reification). |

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
| **Definition** | 3GPP RAN4 Technical Report (study report). |
| **Superclass** | None. This is an independent class. |
| **Subclasses** | None |
| **Instances** | [P5-V01] (38.716 through 38.922, including multipart TRs) |
| **Identifier** | trNumber (for example, "38.803" or "38.716-01-01") |

### 4.2 TRImpact class

| Field | Value |
| --- | --- |
| **Definition** | A reified claim about a TR's impact on a TS or Section. |
| **Superclass** | None. This is an independent class. |
| **Subclasses** | None |
| **Instances** | [P5-V02]. Each TR has a few or none. See Appendix A for the distribution. |
| **Identifier** | Composite key (trNumber + specNumber) or generated ID. |

**Reasons for using TRImpact:**

1. **Consistency with Phases 1–4:** Place properties on nodes rather than directly on edges.
2. **OWL and RDF compatibility:** Model the relationship as a node through reification.
3. **Extensibility:** The class can take additional properties later.

---

### 5. Class hierarchy review

### 5.1 Should TechnicalReport have subclasses?

| Candidate | Additional properties? | Different constraints? | Different relationships? | Create subclass? |
| --- | --- | --- | --- | --- |
| BandCombination TR | ❌ Same | ❌ Same | ❌ Same | ❌ Not needed |
| RF Requirements TR | ❌ Same | ❌ Same | ❌ Same | ❌ Not needed |
| EMC/Antenna TR | ❌ Same | ❌ Same | ❌ Same | ❌ Not needed |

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

> Avoid introducing classes that the model does not need.
>

**Decision:** Keep the classes independent because no Document superclass is needed.

---

### 6. Class diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                    New Phase 5 classes                            │
└─────────────────────────────────────────────────────────────────┘

[TechnicalReport]                              [TRImpact]
│                                              │
│ hasTRImpact (1..*)                          │ impactOfTR (1)
└──────────────────────▶◀──────────────────────┘
                        │
    ┌──────────────────────┼──────────────────────┐
    │                      │                      │
    │ impactsSpec (1)      │ impactsSection (0..1)│
    ▼                      ▼                      │
  [Spec]               [Section]                      │
  (Phase-1)              (Phase-3)                     │

┌─────────────────────────────────────────────────────────────────┐
│                    References between TRs                         │
└─────────────────────────────────────────────────────────────────┘

[TechnicalReport] ──referencesTR──▶ [TechnicalReport]
                  ◀──referencedByTR──

┌─────────────────────────────────────────────────────────────────┐
│                    Connections to Phase 1–2 classes                │
└─────────────────────────────────────────────────────────────────┘

[TechnicalReport] ──relatedToWorkItem──▶ [WorkItem]
                  ◀──hasRelatedTR────────  (Phase-2)

[TechnicalReport] ──targetRelease──▶ [Release]
                                      (Phase-1)
```

---

### 7. Class definitions

### 7.1 TechnicalReport

| Field | Value |
| --- | --- |
| **Name** | TechnicalReport |
| **Definition** | 3GPP RAN4 Technical Report (study report). |
| **Superclass** | None |
| **Subclasses** | None |
| **Identifier** | trNumber |
| **Example instances** | TR 38.803, TR 38.716-01-01, and TR 38.860 |

### 7.2 TRImpact

| Field | Value |
| --- | --- |
| **Name** | TRImpact |
| **Definition** | A claim about a TR's impact on a TS or Section. |
| **Superclass** | None |
| **Subclasses** | None |
| **Identifier** | trImpactId (generated or formed from a composite key). |
| **Example instances** | "38.803 → 38.101-3 (NewTS)", "38.746 → 38.101-1 (ExtendSection)" |

---

### 8. Class summary

### 8.1 New Phase 5 classes

| Class | Inheritance | Instance count | Description |
| --- | --- | --- | --- |
| **TechnicalReport** | None (independent) | [P5-V01] | 3GPP TR document |
| **TRImpact** | None (standalone) | [P5-V02] (estimate) | TR-to-TS impact relationship (reification) |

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
| Phase-2 | Resolution, Agreement, Conclusion, WorkingAssumption, Table, Figure (v2), Chart (v2) |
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

> Ontology 101 principle
>
>
> *"Define the properties of classes—slots... Properties describe attributes of instances of a class and relations to other instances."*
>
> *"A slot should be attached at the most general class that can have that property."*
>
> — Noy & McGuinness, Ontology Development 101
>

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
| trNumber | String | Unique TR number | TR document number (for example, "38.803" or "38.716-01-01"). |
| trVersion | String | TR version | TR document version (for example, "15.0.0"). |
| trTitle | String | TR title | Title of the TR document |
| trStatus | TRStatus | TR status | Draft, Completed, Living |
| scope | String | Study scope summary | Scope section (1–10 sentences). |
| conclusions | String | Study conclusions summary | Conclusions section (1–10 sentences), where present. See [P5-V06]. |
| studyItemRpNumber | String | Study Item RP number | RP-xxxxxx pattern |
| workItemRpNumber | String | Work Item RP number | RP-xxxxxx pattern |

### 3.2 Object properties (new or with expanded domain)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| hasTRImpact | TRImpact | impactOfTR | Impact claim recorded for the TR. |
| referencesTR | TechnicalReport | referencedByTR | Another TR cited by this TR |
| referencedByTR | TechnicalReport | referencesTR | A TR citing this TR (inverse) |
| relatedToWorkItem | WorkItem | hasRelatedTR | Work Item associated with this TR |
| targetRelease | Release | — | Declared in Phase 1. Phase 5 adds TR to the domain. |

---

### 4. TRImpact properties

### 4.1 Data Property

| Property | Type | Description | Source |
| --- | --- | --- | --- |
| trImpactId | String | Unique TRImpact identifier | Generated (for example, "38.803-38.101-3"). |
| impactType | ImpactType | Type of impact | NewTS, NewSection, ExtendSection, NoChange |
| affectedSection | String | Affected section number as text | For example, "6" or "7". |
| impactDescription | String | Description of impact | Analysis result |

**trImpactId generation rules**:

- Base form: `{trNumber}-{specNumber}` (for example, "38.803-38.101-3").
- With a section: `{trNumber}-{specNumber}-S{sectionNumber}` (for example, "38.746-38.101-1-S6").

### 4.2 Object properties (new and inverse)

| Property | Range | Inverse | Description |
| --- | --- | --- | --- |
| impactOfTR | TechnicalReport | hasTRImpact | TR from which the impact claim originates (inverse relationship). |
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

*Look up TRs by release in Cypher by traversing `targetRelease` in reverse.*

---

### 9. Design decisions

### 9.1 No separate inverse of targetRelease

| Item | Details |
| --- | --- |
| **Decision** | Keep only the existing targetRelease relationship. |
| **Rationale** | Release-based lookups for CQ1-1 and CQ4-1 can traverse the existing `targetRelease` relationship in reverse. |
| **Query** | Use a Cypher query for reverse traversal. |

### 9.2 Reuse targetRelease

| Item | Details |
| --- | --- |
| **Decision** | Use the existing Phase 1 property `targetRelease`. |
| **Rationale** | Ontology 101 recommends assigning a property at the most general applicable class. |
| **Effect** | Tdoc, CR, and TechnicalReport refer to Release using the same property. |

### 9.3 Rules for inferring trStatus

| Item | Details |
| --- | --- |
| **Decision** | Determine trStatus from the version pattern and the explicit list of Living TRs. |
| **Rule** | Parse `vX.Y.Z`, check whether the TR belongs to `LIVING_TR_SET`, and classify as indicated below. |
| **Rationale** | This parser uses Draft when the major version is 0. It checks Living status against the `LIVING_TRS` list in the code. |

> **E-6 trStatus decision tree (clarifies edge cases and removes redundancy)**:
> ```
> ver = parse(version)  # "v{X}.{Y}.{Z}"
> if ver.major == 0:
>     return "Draft"          # v0.x.x
> if trNumber in LIVING_TR_SET:
>     return "Living"         # Use the explicit list regardless of version at this point
> if ver.minor == 0 and ver.patch == 0:
>     return "Completed"      # vX.0.0 (X>0), not in the Living list
> return "Completed"          # vX.Y.Z (Y|Z>0) outside the Living list, including post-freeze edits
> ```
> - **`LIVING_TR_SET`** means the inline `LIVING_TRS` list in the current `scripts/tsg/RAN/formal/RAN4/phase-5/tr-parser/01_parse_tr_docs.py`. To reproduce status assignments, use the list from the same parser version.
> - **Distribution in the earlier local build**. 78 Completed, 20 Living, and 2 Draft, for a total of 100. On a new PC, measure again using the selected inputs and parser version.
> - **Edge cases**:
>   - `v0.0.0` is Draft because the major version 0 rule takes precedence.
>   - A list entry with major=0 is still Draft. The version rule takes precedence until the report is out of draft.
>   - If the file name supplies neither version nor release, their initial values are `0.0.0` and `Unknown`. Fill each from the cover if available, then classify the status. Passing a major version directly to `infer_tr_status()` that cannot be converted to an integer causes a numeric conversion error.

---

### 10. Summary

### 10.1 Phase 5 property definitions

See the lists in §3 for new properties and §5 for extensions to reused classes.

### 10.2 Properties by class

| Class | Data Property | Object Property |
| --- | --- | --- |
| TechnicalReport | List in §3.1 | List in §3.2, including the expanded targetRelease domain |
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

> Ontology 101 principle
>
>
> *"Slots can have different facets describing the value type, allowed values, the number of the values (cardinality), and other features of the values the slot can take."*
>
> — Noy & McGuinness, Ontology Development 101
>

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
| **Draft** | Study ongoing. | 38.922 |
| **Completed** | The study report is classified as complete. Verify any incorporation into a TS from separate evidence of that link. | 38.803 |
| **Living** | Updated continually. | 38.717 series (new band combinations added over time) |

### 3.2 ImpactType

| Value | Definition | Example |
| --- | --- | --- |
| **NewTS** | Creation of a new TS. | 38.803 to 38.101-3 |
| **NewSection** | Addition of a section to an existing TS. | 38.xxx to Section N |
| **ExtendSection** | Extension of an existing TS section. | 38.746 to an extension of the 38.101-1 band table |
| **NoChange** | No TS change. For reference. | Ongoing studies or TRs for data collection only |

---

### 4. TechnicalReport Data Property Facet

| Property | Type | Cardinality | Required | Constraint | Description |
| --- | --- | --- | --- | --- | --- |
| trNumber | String | 1 | ✅ | Primary key and pattern | `^\d{2}\.\d{3}(-\d{2}(-\d{2})?)?$` (for example, 38.803 or 38.716-01-01). |
| trVersion | String | 1 | ✅ | Pattern | `^\d+\.\d+\.\d+$` (for example, 15.0.0). |
| trTitle | String | 1 | Yes | — | Nonempty string |
| trStatus | TRStatus | 1 | ✅ | Enum | Draft, Completed, Living |
| scope | String | 0..1 | ❌ | — | Summary of 1–10 sentences. |
| conclusions | String | 0..1 | ❌ | — | Summary of 1–10 sentences, where present. See [P5-V06]. |
| studyItemRpNumber | String | 0..1 | No | Pattern | `^RP-\d{6}$` (for example, RP-213599) |
| workItemRpNumber | String | 0..1 | No | Pattern | `^RP-\d{6}$` (for example, RP-213599) |

**RAN4 trNumber patterns**:

- Standalone TRs such as `38.803` and `38.860`. Most TRs use this form.
- Multipart TRs such as `38.716-01-01` and `38.717-04-02`, in four series.
- Two-level multipart format, `{series}-{volume}`, for example 38.817-01 in the 38.817 series.
- Three-level multipart format, `{series}-{volume}-{part}`, for example 38.716-01-01 in the 38.716, 38.717, 38.718, and 38.719 series.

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
| affectedSection | String | 0..1 | ❌ | — | Section number as text (for example, "6" or "7"). |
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

*Look up TRs by release by traversing `targetRelease` in reverse.*

---

### 12. Data patterns

### 12.1 ID patterns

| Class | Property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | trNumber | `^\d{2}\.\d{3}(-\d{2}(-\d{2})?)?$` | 38.803, 38.817-01, 38.716-01-01 |
| TRImpact | trImpactId | `{trNumber}-{specNumber}[-S{section}]` | 38.803-38.101-3, 38.746-38.101-1-S6 |

### 12.2 Version patterns

| Class | Property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | trVersion | `^\d+\.\d+\.\d+$` | 15.0.0, 17.2.0 |

### 12.3 Reference ID patterns

| Class | Property | Pattern | Example |
| --- | --- | --- | --- |
| TechnicalReport | studyItemRpNumber | `^RP-\d{6}$` | RP-213599 |
| TechnicalReport | workItemRpNumber | `^RP-\d{6}$` | RP-213599 |

---

### 13. Summary

### 13.1 Phase 5 facets

See §4 for TR facets, §§5–7 for required properties and functional/inverse-functional constraints, and §8 for extensions to reused classes.

### 13.2 Enum definitions

| Enumeration | Values |
| --- | --- |
| TRStatus | Draft, Completed, Living |
| ImpactType | NewTS, NewSection, ExtendSection, NoChange |

### 13.3 Property characteristics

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

> Ontology 101 principle
>
>
> *"The last step is creating individual instances of classes in the hierarchy. Defining an individual instance of a class requires (1) choosing a class, (2) creating an individual instance of that class, and (3) filling in the slot values."*
>
> — Noy & McGuinness, Ontology Development 101
>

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
| TR–TS impact mapping | Legacy CSV used in the initial build. Current inputs follow the TR source evidence contract. | Main TRs (see the list) | TRImpact instances |

### 2.1 TR input characteristics from the initial scan

| Characteristic | Value | Design consequence |
| --- | --- | --- |
| Total TR directories | See [P5-V01]. | trNumber pattern |
| Unique TR numbers | [P5-V01] | TechnicalReport instance count |
| Multipart TRs | Includes the 38.716–38.719 series. | Multipart trNumber pattern |
| Scope coverage | See [P5-V05]. | The scope field is usually filled. |
| Conclusions coverage | See [P5-V06]. | Present in some reports. |
| Release distribution | E (Rel-14) through J (Rel-19) | targetRelease range |

---

### 3. Instance counts

| Phase | Class | Instance count | Status |
| --- | --- | --- | --- |
| **Phase 5** | **TechnicalReport** | **[P5-V01]** | 🔶 New |
| **Phase 5** | **TRImpact** | **[P5-V02]** | 🔶 New |

### 3.1 Basis for the original TRImpact count

| TR status | TRImpact records per TR | Notes |
| --- | --- | --- |
| Draft | None | Ongoing study with no effect on specifications yet. |
| Completed | A few | Affects specifications. |
| Living | None or a few | Band-combination TRs; extensions to TS band tables. |

> See Appendix A for measured TRImpact instance counts by TR status.

The table above records initial design assumptions. In practice, each impact depends on the source evidence and the decision for that individual claim.

**How the initial design handled NoChange**. The current generator also records `NoChange` as a `TRImpact` claim. The rule below describes the earlier design. Current generation and loading follow the [TR source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md) at the beginning of this document.

- NoChange indicates no direct effect on a TS. The TR serves as reference, evaluation, or data collection.
- The initial design **does not generate TRImpact** for a TR classified as NoChange.
- Many RAN4 band-combination TRs can qualify as ExtendSection when they extend a TS band table. The initial design used NoChange if it could not identify a specific TS or section.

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
| TechnicalReport | trNumber | `\d{2}\.\d{3}(-\d{2}-\d{2})?` | 38.803, 38.716-01-01 |
| TRImpact | trImpactId | `{trNumber}-{specNumber}[-S{section}]` | 38.803-38.101-3, 38.746-38.101-1-S6 |

### 4.3 ID reference format (URI prefix)

| Class | Prefix | Example |
| --- | --- | --- |
| TechnicalReport | `tr:` | `tr:38.803` |
| TRImpact | `impact:` | `impact:38.803-38.101-3` |
| Spec (Phase-1) | `spec:` | `spec:38.101-1` |
| Section (Phase-3) | `section:` | `section:38.101-1-6` |
| WorkItem (Phase-1) | `wi:` | `wi:NR_RF_req` |
| Release (Phase-1) | `rel:` | `rel:Rel-15` |

---

### 5. Creating cross-reference targets

### 5.1 Cross-specification references

Processing rules for the Spec referenced by `impactsSpec`:

| Condition | Action |
| --- | --- |
| Present in the Phase 1 Spec instances | Reuse the existing instance. |
| Absent from the Phase 1 Spec instances | Create a minimal Spec instance with specNumber only. |

### 5.2 Cross-Section reference rules

Processing rules for the Section referenced by `impactsSection`:

| Condition | Handling |
| --- | --- |
| Present in the Phase 3 Section instances | Reuse the existing instance. |
| Absent from the Phase 3 Section instances | Create a minimal Section instance with sectionId and sectionNumber only. |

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
| trNumber | Directory name | Extract with `\d{2}\.\d{3}(-\d{2}-\d{2})?`. |
| trVersion | File name and cover | Read the file-name version code, then prefer the version on the cover if it is found in the first 30 paragraphs. |
| trTitle | Cover and body | Try the cover title first. See `extract_title()` for the exact order. |
| trStatus | trVersion and `LIVING_TRS` | Use Draft if major=0; otherwise use Living if on the list and Completed if not. |
| scope | Heading 1 "Scope" | Concatenate the first ten paragraphs and keep up to 800 characters. |
| conclusions | Heading 1 "Conclusions" or "Recommendations" | Concatenate the first ten paragraphs and keep up to 800 characters. Store null if the section is missing or empty. |
| studyItemRpNumber | Scope section | Extract the `RP-\d{6}` pattern. |
| workItemRpNumber | Scope section | Extract the `RP-\d{6}` pattern. |

### 6.2 Object property mappings

| Property | Input | Target class | Mapping rule |
| --- | --- | --- | --- |
| targetRelease | File-name release code | Release | Match by release name. |
| relatedToWorkItem | Scope section | WorkItem | Match by WI code. |
| referencesTR | References section | TechnicalReport | Match by regular expression on TR number, limited to TRs present in Phase 5. |
| hasTRImpact | Analysis output | TRImpact | Link the impact instance. |

### 6.3 Synthetic example instances

These synthetic values illustrate the fields. Verify actual TR titles, text, and relationships to changes in TSs from locally downloaded sources and the validation records.

**TR 38.803 (NR RF Requirements) - Completed, NewTS:**

```json
{
  "@type": "TechnicalReport",
  "@id": "tr:38.803",
  "trNumber": "38.803",
  "trVersion": "15.0.0",
  "trTitle": "Synthetic example: study of RF requirements",
  "trStatus": "Completed",
  "scope": "Synthetic example: excerpt describing the study scope",
  "targetRelease": { "@id": "rel:Rel-15" },
  "hasTRImpact": [
    { "@id": "impact:38.803-38.101-3" }
  ]
}

```

**TR 38.716-01-01 (CA/DC Band Combinations Vol.1) - Living:**

```json
{
  "@type": "TechnicalReport",
  "@id": "tr:38.716-01-01",
  "trNumber": "38.716-01-01",
  "trVersion": "16.1.0",
  "trTitle": "Synthetic example: study of band combinations",
  "trStatus": "Living",
  "scope": "Synthetic example: field describing the scope of the band-combination study",
  "targetRelease": { "@id": "rel:Rel-16" },
  "hasTRImpact": []
}

```

This example shows an empty `hasTRImpact`. Actual relationship counts come from verified claim records, not from TR status alone.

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
| impactType | LLM analysis output | NewTS, NewSection, ExtendSection |
| affectedSection | LLM analysis output | Number of the affected section as text. |
| impactDescription | LLM analysis output | Description of the impact. |

### 7.3 Synthetic example instances

**NewTS example (38.803 to 38.101-3)**:

```json
{
  "@type": "TRImpact",
  "@id": "impact:38.803-38.101-3",
  "trImpactId": "38.803-38.101-3",
  "impactType": "NewTS",
  "impactDescription": "Synthetic example: explanation to record when verified source evidence supports the creation of a new TS",
  "impactOfTR": { "@id": "tr:38.803" },
  "impactsSpec": { "@id": "spec:38.101-3" }
}

```

**ExtendSection example (38.860 to 38.101-1)**:

```json
{
  "@type": "TRImpact",
  "@id": "impact:38.860-38.101-1",
  "trImpactId": "38.860-38.101-1",
  "impactType": "ExtendSection",
  "impactDescription": "Synthetic example: explanation to record when verified source evidence supports an extension to a TS section",
  "impactOfTR": { "@id": "tr:38.860" },
  "impactsSpec": { "@id": "spec:38.101-1" }
}

```

---

### 8. Generation order in the original design

```
[1. Check existing instances]
Check Phase 1 Spec instances (see Phase 1 Appendix A [P1-V10])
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
TR–TS impact analysis output (LLM analysis)
    │
    ├─ For NoChange → omit TRImpact
    ├─ For NewTS, NewSection, or ExtendSection:
    │   ├─ Create a TRImpact instance
    │   ├─ Link impactOfTR
    │   ├─ Link impactsSpec (may create the target dynamically)
    │   └─ Link impactsSection when present (may be created dynamically)
```

---

### 9. Rules for multipart TRs

The 38.716, 38.717, 38.718, 38.719, and 38.817 series use multipart structures specific to this RAN4 design:

| Rule | Description |
| --- | --- |
| **Separate instances** | Each part, such as 38.716-01-01, is its own TechnicalReport instance. |
| **trNumber** | Use the full directory name (for example, "38.716-01-01"). |
| **trTitle** | Use the title of the part (for example, "CA/DC Band Combinations - Vol.1 Part 1"). |
| **referencesTR** | Skip links to other parts in the same series to avoid duplicates. |
| **targetRelease** | Use the file-name release code. Releases can differ by part. |

---

### 10. Validation

| Validation item | Result | Notes |
| --- | --- | --- |
| Are IDs unique? | ✅ | Both trNumber and trImpactId are unique. |
| Do the examples satisfy Steps 4–6? | ✅ | All required properties are present. |
| Do cross-reference rules cover missing targets? | ✅ | Spec and Section can be created dynamically. |
| Is the dependency order correct? | ✅ | Existing instances, then dynamic instances, then TR, then Impact. |
| Are multipart handling rules clear? | ✅ | Use separate instances and the full directory names. |
| Consistent with Phases 1–4? | ✅ | Same URI prefix and JSON-LD format. |

---

## Appendix A: Baseline figures measured in v1

> This table records measurements from the initial build. For current claim counts and verification status, see the TR source evidence contract and the Phase 5 guide linked at the top.

| ID | Item | Reference value | Notes |
| --- | --- | --- | --- |
| P5-V01 | TechnicalReport nodes | 100 | Parsed all TR input directories. |
| P5-V02 | TRImpact nodes | 68 | Based on `tr_impact_mapping.csv` (4 NewTS + 64 ExtendSection). |
| P5-V03 | HAS_TR_IMPACT relationships | 68 | TechnicalReport to TRImpact. |
| P5-V04 | REFERENCES_TR relationships | 30 | References between TRs. |
| P5-V05 | Scope extraction coverage | 100/100 (100%) | Matched Heading 1 "Scope". Measured by non-null scope in `tr_documents.json`. |
| P5-V06 | Conclusions extraction coverage | 14/100 (14%) | Matched Heading 1 "Conclusions". |
| P5-V07 | studyItemRpNumber extraction | **53/100 (v2)** | In v1, `RP-\d{6}` matching after truncating Scope to 800 characters found 0/100. In v2, scanning paragraphs across the document found 53/100 (`01_parse_tr_docs.py:137-155`). The remaining 47 TR bodies had no RP number (independent study items). |
| P5-V08 | workItemRpNumber extraction | **18/100 (v2)** | Extracted the second RP number from the full-document scan. |
| P5-V09 | TRImpact.affectedSection | **0/68 (not implemented in this build)** | The `impactsSection` column in `tr_impact_mapping.csv` is blank for all 68 rows other than NoChange. The CSV input had no section information, so §§7.2 and 3.3 were not realized in this build. |

### A.2 Implementation CQ validation

| Item | Value |
| --- | --- |
| Dataset | Phase 5 CQ dataset (18 CQs) |
| Validation outcome | **18/18 PASS** |
| Results file | Phase 5 CQ Cypher results |
