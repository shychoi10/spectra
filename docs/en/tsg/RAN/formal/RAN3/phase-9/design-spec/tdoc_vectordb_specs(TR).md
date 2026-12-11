# Historical operating checks and design criteria

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-9/design-spec/tdoc_vectordb_specs(TR).md)

Counts such as 507 records and 29 text mismatches come from an earlier operating check. This documentation update did not rerun parsing, loading, or search. Follow the operating overview and validation guide below for the current procedures.

The design and the Appendix A reference values are retained. See the [operating overview](../README.md) for current measurements and [Step-3](../step3_validation.md) for the scope of the recorded validation. The file set and Qdrant each contain 507 entries, with the same IDs but 29 text differences. All 12 TR keys in the files and Qdrant are present in the KG. These figures did not replace the 486-entry baseline.

The design statements about zero extracted entries for 38.745, where to apply the upper bound, cross-collection search, and answer quality describe design decisions rather than current operation. Five passing keyword checks do not establish complete metadata, KG, or answer-quality coverage. The [shared TR source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md) defines TR-to-TS candidates, source evidence, and `source_verified`. The impact types in this early design do not all represent verified changes to a specification.

---

# Phase 9. Building the TR vector database

## Step 0. Background

### 0.1 Problem

| Phase | Data stored | Limitation |
| --- | --- | --- |
| Phase 5 | TR metadata, TR-to-TS impact relationships, and references between TRs | No search over the **TR body text** |
| Phase 6 | Semantic search over TDoc source text | No search over the **TR research report** text |
| Phase 7 | Semantic search over TS section text | No search over the **TR research report** text |
| **Phase 9** | **Semantic search over TR section text** | — |

> The Phase 5 TR ontology stores the scope and conclusions of a TR as summaries of 1–10 sentences. It does not store the detailed technical analysis, simulation results, or evaluation data from the report body.
>
>
> Phase 9 stores the body text in the vector database for semantic search.
>

### 0.2 What Phase 9 adds

| Earlier capability | Capability added by Phase 9 |
| --- | --- |
| Search TR metadata (Phase 5) | Semantic search across **TR body text** (Phase 9 alone) |
| Trace TR-to-TS impact relationships (Phase 5) | Retrieve the **study evidence** behind an impact relationship (Phases 5 and 9) |
| Explore references between TRs (Phase 5) | Read the **content of the referenced TR** (Phases 5 and 9) |
| Search TDoc source text (Phase 6) | **Search across** TR findings and TDoc proposals (Phases 6 and 9) |
| Search TS section text (Phase 7) | **Trace back** to TS sections where a TR finding was incorporated (Phases 7 and 9) |

### 0.3 Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                            User question                            │
└─────────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────┐
│                       LlamaIndex (Orchestrator)                     │
└─────────────────────────────────────────────────────────────────────┘
                                  │
        ┌────────────┬────────────┼────────────┐
        ▼            ▼            ▼            ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│ Neo4j        │ │ Qdrant       │ │ Qdrant       │ │ Qdrant       │
│ (Phases 1–5) │ │ (Phase 6)    │ │ (Phase 7)    │ │ (Phase 9)    │
│              │ │              │ │              │ │              │
│ TDoc (P1)    │ │ TDoc text    │ │ TS text      │ │ TR text      │
│ Resol. (P2)  │ │              │ │              │ │              │
│ TS (P3)      │ │ Join key:    │ │ Join key:    │ │ Join key:    │
│ CR (P4)      │ │ tdocNumber   │ │ sectionId    │ │ trNumber     │
│ TR (P5)      │ │              │ │              │ │              │
└──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘
       │                                                   │
       └────────────── joined on trNumber ─────────────────┘
```

> Step 1 defines cross-collection search between the Phase 6/7 and Phase 9 Qdrant collections. The collections must use the same embedding model for those searches.
>

### 0.4 Prerequisites

> This vector database extends the Phase 1–5 knowledge graph.
>
> - Join to the Phase 5 TR metadata on **trNumber**.
> - Use Phase 5 TRImpact relationships to trace the impact from a TR to a TS.
> - Use Phase 5 referencesTR relationships to follow cross-TR references.
> - Basic semantic search works without graph data.

### 0.5 Dependencies

| Dependency | Required? | Purpose |
| --- | --- | --- |
| Phase 5 TR ontology | Required at design time | Defines trNumber and the TRImpact/referencesTR relationships |
| Phase 5 Neo4j instance | Optional at runtime | Follows TR-to-TS impact and cross-TR references in hybrid search. Basic semantic search runs without it. |
| Phase 6 TDoc vector database | Optional | Semantic search across TDocs and TRs |
| Phase 7 TS vector database | Optional | Semantic search across TS sections and TRs |
| Phases 1–4 | None | Indirect connection through Phase 5 |

### 0.6 Relationship with Phases 6 and 7

All three phases use Qdrant, but their documents have different structures.

| Item | Phase 6 (TDoc VDB) | Phase 7 (TS VDB) | Phase 9 (TR VDB) |
| --- | --- | --- | --- |
| Documents | TDoc DOCX (see Phase 1 [P1-V01]) | TS DOCX (see the Phase 3 §2.1 list) | TR DOCX ([P9-V06] files) |
| Document type | Unstructured proposals from companies | Structured official 3GPP specifications | Semi-structured 3GPP study reports |
| Document structure | Varies by document | Strict hierarchy (H1–H5 observed in RAN3 TSs, parser handles H6) plus H8 annexes | Consistent hierarchy (H1–H6 observed in RAN3 TRs, parser handles H7) plus H8/H9 annexes |
| KG join key | tdocNumber | sectionId | trNumber |
| Section structure in the KG | None. TDoc-level only. | Present in Phase 3 (sectionId) | **None.** Phase 9 creates trSectionId. |
| Scale | PoC: [P6-V01]. Full scope: Phase 1 [P1-V01]. | See Phase 3 §2.1 and Phase 7 Appendix A. | [P9-V06] files (see §2.1 and §2.2) |
| PoC scope | RAN3#120 | None | None. The full scope is small enough for a PoC. |
| Annex handling | Not applicable | Annexes with content only | Merge split files and exclude change history |

> Phase 9 has no separate PoC scope. The document set is small enough to process in one run.
>

---

### 1. Terminology

**Terms defined by the Phase 5 ontology**

| Term | Definition | Phase 5 reference |
| --- | --- | --- |
| **TR** | Technical Report, a 3GPP study report | TechnicalReport class |
| **trNumber** | Unique identifier for a TR | TechnicalReport.trNumber |
| **TRImpact** | Impact relationship from a TR to a TS | TRImpact class |
| **ImpactType** | Type of impact (NewTS, NewSection, ExtendSection, NoChange) | Enum |
| **TRStatus** | TR status (Draft, Completed, Living) | Enum |

**Terms introduced in Phase 9**

| Term | Definition | Example |
| --- | --- | --- |
| trSectionId | Unique identifier for a TR section, formatted as `{trNumber}-{sectionNumber}` | 38.743-4.2.1, 38.879-A.1 |
| Chunk | Piece of a document indexed as one search unit | One section per chunk by default |
| Embedding | Vector representation of text |  |
| Semantic search | Search based on similarity of meaning | The Korean term for handover management retrieves “handover management.” |
| Hybrid search | Search that combines the Neo4j knowledge graph with Qdrant semantic retrieval | Trace TR-to-TS impact in the KG, then retrieve the TR text from the vector store. |
| Split annex file | Separate DOCX file for an annex | Not applicable |

> Step 2 defines the parsing terms, including annex-boundary detection, inverted heading levels, container sections, and oversized sections.
>

---

### 2. Overview

| Item | Details |
| --- | --- |
| Main goal | Semantic search over TR section text, with natural-language answers |
| Intended users | Hardware and software engineers, standards engineers, strategy and planning teams, and IP specialists |
| Existing components | Neo4j (Phase 5 TR metadata) and Qdrant (Phase 6 TDoc text and Phase 7 TS text) |
| New component | Qdrant collection for TR section text |
| Input documents | TR DOCX files, including main text and split annexes |
| Scope | All TRs in scope. No separate PoC is needed. |

---

### 3. Design steps

| Step | Name | Main question | Outcome |
| --- | --- | --- | --- |
| Step 0 | Background | Why is this needed? | Problem definition, architecture, dependencies |
| Step 1 | Goals and scope | What is searched? | Search scenarios, included and excluded content |
| Step 2 | Input documents | How are the documents structured? | Document structure, annex handling, special elements |
| Step 3 | Storage structure | How is the data stored? | Chunk units, metadata, KG join keys |
| Step 4 | Validation | How is it checked? | Test scenarios and success criteria |

---

### 4. Out of scope

| Exclusion | Reason |
| --- | --- |
| Embedding model selection | Decided during implementation |
| Qdrant settings and index configuration | Decided during implementation |
| Chunking algorithm code | Written during implementation |
| Performance optimization (latency, throughput) | After implementation |
| Multiple TR versions | Added complexity, reserved for future expansion |
| TRs outside RAN3 (such as 36.xxx) | Beyond the selected scope |
| TR section nodes in the Phase 5 ontology | Beyond Phase 9, possible in a future extension |

---

## Step 1. Goals and scope

---

### 1.1 Goals

| Item | Details |
| --- | --- |
| Main goal | Semantic search over TR section text, with natural-language answers |
| Intended users | Hardware and software engineers, standards engineers, strategy and planning teams, and IP specialists |
| **Scope** | **All TRs in scope** |
| Versions | One version (latest). Prefer the clean (cl) version and use the original if no clean version exists. |
| PoC scope | None. The full scope is small enough for a PoC. |

### 1.2 User needs

| User | Main need | Example question |
| --- | --- | --- |
| **Hardware and software engineers** | Find technical analysis and simulation details in TR study results | “What were the results of the AI/ML-based NG-RAN network slicing analysis in 38.743?” |
| **Standards engineers** | See how TR findings relate to changes in a TS | “Which findings of the 38.821 NTN study were incorporated into TS 38.413?” |
| **Strategy and planning teams** | Understand current research and future directions in a technical area | “What did the Rel-17 NG-RAN interface study conclude about disaggregated gNBs (38.823)?” |
| **IP specialists** | Find evidence of technical contributions and read supporting study text | “What were the evaluation results for local NR positioning with NRPPa signaling (38.856)?” |

### 1.3 Search scenarios

### Scenario 1. Technical keyword search (vector only)

| Item | Details |
| --- | --- |
| Description | Find relevant sections in the TR body using a technical keyword. |
| Input | Natural-language question or technical keyword |
| Output | Relevant TR section text and trSectionId |
| KG dependency | None |
| Priority | High |
| Example | “AI/ML for Network Slicing” retrieves relevant sections of 38.743. |

### Scenario 2. TR number and keyword (vector with metadata filter)

| Item | Details |
| --- | --- |
| Description | Search for a keyword within a specific TR. |
| Input | trNumber and a natural-language question |
| Output | Relevant section text from that TR |
| KG dependency | None. The search uses only a metadata filter. |
| Priority | High |
| Example | “Find material on backhaul routing procedures in 38.821.” |

### Scenario 3. Status or release and keyword (vector with metadata filter)

| Item | Details |
| --- | --- |
| Description | Filter on TR status (Draft, Completed, or Living) or release before searching for a keyword. |
| Input | trStatus or release and a natural-language question |
| Output | Relevant section text from the selected TRs |
| KG dependency | None. The search uses only a metadata filter. |
| Priority | High |
| Example | “What did Rel-18 TRs find about interface enhancements?” |

### Scenario 4. Connect a TR to its impact on a TS (KG to vector)

| Item | Details |
| --- | --- |
| Description | Follow TR-to-TS impact relationships in the KG, then retrieve the study evidence from the TR text. |
| Input | TS number or section, with a question such as “What study led to this change?” |
| Output | Relevant TR section text from reports that affected the selected TS |
| KG dependency | Phase 5 required (TRImpact: impactsSpec, impactsSection) |
| Priority | Medium |
| Example | For “Which TR findings affected 38.413?”, find TRs such as 38.743 in Phase 5, then retrieve their text in Phase 9. |

### Scenario 5. Cross-references between TRs (KG to vector)

| Item | Details |
| --- | --- |
| Description | Find cross-TR references in the KG, then retrieve text from the referenced TRs. |
| Input | TR number and a question such as “What do the TRs referenced here say?” |
| Output | Relevant section text from referenced TRs |
| KG dependency | Phase 5 required (referencesTR/referencedByTR) |
| Priority | Medium |
| Example | “Find related study results in the other TRs that 38.879 cites.” |

### Scenario 6. Cross-collection semantic search between TDoc/TS and TR (vector to vector)

| Item | Details |
| --- | --- |
| Description | Find semantic similarity between the Phase 6 TDoc or Phase 7 TS collections and the Phase 9 TR collection. |
| Input | TDoc text or TS section text, used to find related study material in TRs |
| Output | Semantically similar TR section text |
| KG dependency | None. The search compares vector collections. |
| Phase 6 or Phase 7 dependency | Optional |
| Priority | Low |
| Example | “Which TR provides study background for this TDoc proposal?” |

### Scenario 7. Cross-language semantic search (vector only)

| Item | Details |
| --- | --- |
| Description | Search English TR text with a Korean question. |
| Input | Natural-language question in Korean |
| Output | English TR section text and trSectionId |
| KG dependency | None |
| Priority | High |
| Example | The Korean question “What AI/ML technology applies to NG-RAN network slicing?” retrieves relevant sections in 38.743. |

### 1.4 Scenario summary

| Scenario | Retrieval method | KG dependency | Phase 6/7 dependency | Priority |
| --- | --- | --- | --- | --- |
| 1. Technical keyword | Vector only | None | None | High |
| 2. TR and keyword | Vector and metadata filter | None | None | High |
| 3. Status/release and keyword | Vector and metadata filter | None | None | High |
| 4. TR-to-TS impact | KG to vector | Phase 5 required | None | Medium |
| 5. Cross-TR references | KG to vector | Phase 5 required | None | Medium |
| 6. Cross-collection TDoc/TS and TR | Vector to vector | None | Optional | Low |
| 7. Cross-language semantic search | Vector only | None | None | High |

> Scenarios 1, 2, 3, and 7 run in Phase 9 alone.
> Scenarios 4 and 5 need the Phase 5 knowledge graph.
> Scenario 6 needs either Phase 6 or Phase 7 Qdrant.
>

### 1.5 Included and excluded content

**In scope**

| Category | Included content | Notes |
| --- | --- | --- |
| TR body | Scope, background, technical analysis, simulation results, evaluation, and conclusions | Core study content |
| Annex body | Technical details, simulation data, and evaluation results | Excludes the change history annex |
| Table text | Extract cell text and include it in the corresponding section chunk |  |
| Split annex files | Not applicable in RAN3 (only RAN1 has them) | — |

**Out of scope**

| Excluded content | Reason |
| --- | --- |
| Foreword | Standard boilerplate with no search value |
| References (Section 2) | Citation list, which adds search noise |
| Definitions/Abbreviations (Section 3) | Abbreviation list, handled as KG metadata |
| Change history annex | Revision history with low search value |
| Void sections | Removed sections with no body content |
| Image binary data | Not embedded here |
| Draft TR identified by TDoc number | TRs identified by six-digit R3-NNNNNN TDoc numbers are in the Phase 6 TDoc vector database. |
| Redline (rm) version | Use the clean (cl) version. This affects only 38.760-3. |

### 1.6 KG integration patterns

### Pattern A. Vector only (Scenarios 1, 2, 3, and 7)

```
User question
    │
    ▼
Qdrant (Phase-9)
    │ Semantic search and metadata filter
    ▼
Return TR section text
```

### Pattern B. KG to vector (Scenarios 4 and 5)

```
User question
    │
    ▼
Neo4j (Phase-5)
    │ Follow TRImpact / referencesTR
    │ Collect trNumber values
    ▼
Qdrant (Phase-9)
    │ Filter by trNumber and search semantically
    ▼
Return TR section text
```

> At the time of this design, Phase 5 referencesTR/referencedByTR had not been loaded into Neo4j (see Phase 5 Appendix A.3). Scenario 5 becomes available after the planned Phase 5.1 implementation. Its specification remains in this document.
>

### Pattern C. Vector to vector (Scenario 6)

```
User question (or TDoc/TS section text)
    │
    ├──→ Qdrant (Phase-6 or Phase-7)
    │        │ Semantic search
    │        ▼
    │    Return TDoc/TS chunks
    │
    └──→ Qdrant (Phase-9)
             │ Search for similarity in the same embedding space
             ▼
         Return TR section text
```

### 1.7 Main differences from Phase 7

| Item | Phase 7 (TS VDB) | Phase 9 (TR VDB) |
| --- | --- | --- |
| KG join key | sectionId, defined in Phase 3 | trNumber, defined in Phase 5. Phase 9 generates trSectionId itself. |
| Section structure in the KG | Complete section hierarchy in Phase 3 | **None.** Phase 5 defines no TR section nodes. |
| KG-to-vector pattern | Map directly on sectionId | Filter by trNumber, then search semantically within the matching TRs |
| Annex handling | Annexes embedded in a TS only | Merge split files and exclude change history |
| Cross-collection search | Phase 6 TDocs | Phase 6 TDocs and Phase 7 TSs |

> Phase 7 can map sections one to one to Phase 3 nodes with sectionId. As Phase 5 has no TR section nodes, Phase 9 joins to the KG only at the TR level using trNumber. Its vector database metadata identifies individual sections with trSectionId. This distinction defines the Phase 9 storage design.
>

## Step 2. Input documents

---

### 2.1 Selected documents

| Item | Details |
| --- | --- |
| Scope | TRs relevant to RAN3 |
| Format | DOCX (official 3GPP template) |
| Versions | One version (latest). Prefer clean (cl), with the original as fallback. |
| PoC scope | None. The full scope is small enough for a PoC. |

| TR number | File name |
| --- | --- |
| 38.743 | 38743-j00.docx |
| 38.745 | RP-260263...docx |
| 38.760-3 | 38.760-3 V0.4.0.docx |
| 38.799 | 38799-j00.docx |
| 38.801 | 38801-e00.docx |
| 38.806 | 38806-f00.docx |
| 38.816 | 38816-f00.docx |
| 38.821 | 38821-g20.docx |
| 38.823 | 38823-g00.docx |
| 38.856 | 38856-g00.docx |
| 38.879 | 38879-i00.docx |
| 38.890 | 38890-h00.docx |

> **Input path** is the TR DOCX input directory, with a subdirectory for each TR number.
>
>
> **Token counting** uses the same `len(text) // 4` approximation as Phases 6 and 7. Text includes both paragraph and table cell text.
>
> See Appendix A for counts of headings and tables and the token distribution by TR.

---

### 2.2 Split annex files are not applicable to RAN3

> **None of the 12 RAN3 TRs has a split annex.** Each is a single DOCX file.
> RAN1 had 17 split annex files from 3 TRs. This case does not occur in RAN3.
> RAN3 therefore does not need split annex handling logic such as sourceFile or isAnnex.

---

### 2.3 Excluded files

| File | Reason |
| --- | --- |
| 38760-1-010_rm.docx | Redline version. Use the clean (cl) version. |
| R3-258087 Skeleton TR38.760-3 (cover page).docx | TR skeleton with a six-digit TDoc number. Belongs in the Phase 6 TDoc vector database. |
| R3-258274_[pCR to draft TR 38.760-3] *.docx | Pseudo CR (pCR) with a six-digit TDoc number. Belongs in the Phase 6 vector database. |

---

### 2.4 Common TR structure

All TRs follow the 3GPP document template with the same top-level sections.

| Section | Occurrence | Chunk? | Notes |
| --- | --- | --- | --- |
| Foreword | 10/12 | No | Boilerplate. Absent in 38.745 (zero headings) and 38.760-3 (draft). |
| Introduction | Many | Yes | Includes unnumbered introductions, which give each TR’s technical motivation and background. |
| 1 Scope | 11/12 | Yes | Study scope. Excludes 38.745 (zero headings). |
| 2 References | 11/12 | No | List of references. Excludes 38.745. |
| 3 Definitions, terms... | 11/12 | No | Abbreviations and terms are KG metadata. Excludes 38.745. |
| 4–N (body) | 12/12 | Yes | Core study content. For 38.745, this is the presentation body. |
| Annex (technical) | Many | Yes | Excludes the change history annex. |
| Annex: Change History | Many | No | Version history |

> **TR with zero headings.** The 38.745 presentation (RP-260263) uses no Word Heading styles, so the parser extracts zero sections. See Phase 5 Appendix A.4 [P5-V04] = 10/12 (scope extraction rate).
> **Draft TR.** 38.760-3 is a draft (V0.4.0) with possibly unwritten sections.
>

---

### 2.5 Section categories and counts

### 2.5.1 Categories for main-text files

| Category | Count | Share |
| --- | --- | --- |
| All headings | [P9-V01] | |
| Foreword | (See list by TR) |  |
| References (Section 2) | (See list by TR) |  |
| Definitions (all of Section 3) | (See list by TR) |  |
| Change History | (See list by TR) |  |
| Void | [P9-V02] |  |
| Container | [P9-V05] |  |
| **Eligible for chunks** | **[P9-V03]** |  |

> RAN3 has no split annexes. See [P9-V01] for all headings and [P9-V03] for headings eligible for chunks.
>
> The Definitions exclusion covers both the “3 Definitions...” H1 and its subsections 3.1–3.3. It excludes the entire heading subtree.
>

### 2.5.2 Rules by exclusion category

| Category | Identification rule | Reason for exclusion |
| --- | --- | --- |
| **Foreword** | Heading contains “Foreword” | Boilerplate |
| **References** | Section number is “2” and heading contains “Reference” | List of references |
| **Definitions** | Section number is “3” and heading contains “Definition” or “Abbreviation.” **Includes subsections 3.1–3.3.** | List of abbreviations |
| **Change History** | Heading contains “Change history” | Version history |
| **Void** | The current parser identifies sections when `is_void_text` matches the title or every nonempty body paragraph. A match in only part of the body does not exclude the whole section. | Removed section |
| **Container** | Zero characters in both the body and table text, after the preceding five exclusions | Structure only |

> Apply the exclusions in order: Foreword, References, Definitions, Change History, Void, then Container. Do not reevaluate an already excluded section for later categories.
>

---

### 2.6 Token distribution

### 2.6.1 Estimated token count by TR (main-text files)

See Appendix A [P9-V01] for heading counts and estimated token distributions. 38.821 (NTN) and 38.801 (NR Stage-2) account for most tokens, with 38.821 the largest. The 38.745 AI/ML presentation has the fewest tokens and yields zero sections because it lacks Word Heading styles.

### 2.6.2 Section size distribution (tokens in main-text files)

Section lengths range from empty containers to oversized sections that require splitting. Excluding containers, most fit under the embedding limit and produce one chunk. Split oversized sections using the [P9-V04] threshold. Appendix A gives measured counts and proportions by size band ([P9-V01], [P9-V03], and [P9-V05]).

> Phase 9 had two 10K+ TR sections based on the earlier paragraph estimate, compared with the Phase 7 TS sections discussed in Phase 7 §2.4. The current check including table cell text finds none. TRs tend to have finer-grained heading structure than TSs.
>

### 2.6.3 Oversized sections (10K+ tokens)

| trSectionId | Title | Tokens (estimated) |
| --- | --- | --- |
| (RAN3 measured P9-V04=0) | No sections reach the splitting threshold | — |

> **RAN3 measurements.** None of the 12 TRs reach the splitting threshold (P9-V04=0), even large TRs such as 38.821 NTN, 38.890 QoE, and 38.801 NR Stage-2. Large estimated sections such as 38.821-6.2.1 and 38.890-7.3.1.1.2.1 stay under the threshold even with table cell text included. Step 3 implements the splitter, but it does not activate for RAN3.
>

---

### 2.7 Special elements

| Element | Main-text count | Annex count | Detection | Vector database handling |
| --- | --- | --- | --- | --- |
| **Tables** | (See §2.1) | (See §2.2) | XML `w:tbl` | Extract cell text into the section chunk. |
| **Images and figures** | Many | Many | XML w:drawing or w:pict | Exclude the image and include the caption. |
| **Equations (OMML and equation objects)** | 27 equations in 38.821, the only one of the 12 TRs with equations (main text and annexes combined, §2.7.2) | Included in main-text count | XML m:oMath and m:oMathPara, and OLE equation objects in `w:object` | Include as linear text in the original position (§2.7.2). |
| **Change history table** | (One per TR) | — | Table in the change history section | Exclude. |

### 2.7.1 Tables

TR tables contain technical data, including simulation results, evaluation parameters, and performance comparisons.

| Handling | Description |
| --- | --- |
| Cell text | Include the text of every cell in the corresponding section chunk. |
| Captions | Include the caption directly preceding the table. |
| Layout | Extract text without preserving row and column layout. |

> Phase 7 detects table captions using Style=TH. TR documents use the same 3GPP template styles as TSs, but individual TRs may use them less consistently. Validate the caption rule against TRs during implementation.
>

### 2.7.2 Equations

| Element | Handling |
| --- | --- |
| OMML equations | Include linearized text in its original position in a paragraph or table cell. Exclude deleted equations inside a tracked-deletion `w:del` element. |
| OLE equation objects (Equation Editor 3 or MathType) | Decode the enclosed MTEF as linear text. If decoding fails or its characters differ from those shown in the preview image, use the characters from the preview. Ignore previews that do not show an equation. |
| Text around equations | Include explanatory prose around the equation, such as variable definitions or introductions. |

**Decision to include equations**

| Item | Details |
| --- | --- |
| **Decision** | Linearize OMML equations and equation objects and insert the result at its original position in the section text or table cell (`docx_text.chunk_text`). Exclude deleted equations. Read section titles without equations (`docx_text.final_text`). Table and figure caption paragraphs (TH and TF styles) use `chunk_text` like other paragraphs, so caption equations are linearized too. |
| **Rationale** | Identifiers with subscripts or superscripts that appear only in equations disappear from the chunks if equations are dropped. The study counted all 12 TR documents read by the parser. One contains equations. Of the 27 undeleted equations (27 OMML, zero equation objects), 21 contain an identifier with a subscript or superscript. Fifteen of those contain at least one such identifier absent from non-equation text in that document, including paragraphs, tables, footnotes, and endnotes. Counting distinct identifiers per document, 8 of 12 (66.7%) appear only in equations (for example, `NTA,offset` and `Δfmax` from 38821-g20.docx). Dropping equations would prevent queries about these identifiers from finding sections with definitions or calculations. |
| **Measurement** | To count an identifier as appearing outside equations, the study accepted either a substring match in non-equation text stripped of spaces or an exact match to the linear notation. This makes the equation-only count conservative. The study used the entire document, including equations from sections not indexed as chunks (Foreword, References, Definitions, and Change History). |
| **Storage** | No separate equation output file (§3.6). Equation text appears only in the chunk text. |

---

### 2.8 TR and TS document characteristics

| Item | Phase 7 (TS) | Phase 9 (TR) |
| --- | --- | --- |
| Document count | See Phase 3 §2.1 for the list | [P9-V06] |
| Document type | Normative specification | Informative study |
| Structure | Highly structured (see Phase 3 §2.1) | Consistent template with a body structure that varies by TR |
| Total tokens | See Phase 7 Appendix A | Main text and annexes (see §2.1 and §2.2) |
| 10K+ sections | See Phase 7 §2.4 | [P9-V04] (measured) |
| Container share | See Phase 7 §2.4 | [P9-V05] (measured) |
| Split annexes | None | **None** in RAN3 |
| Equation prevalence | 22 equations in 4 of 24 TSs (Phase 7 §2.6.4) | 27 equations in 1 of 12 TRs (§2.7.2) |
| Excluded sections | Foreword, References, Void, CH | Foreword, References, Definitions, CH, Void |

> Phase 7 counts were estimates at design start and may differ from confirmed Phase 7 appendix counts ([P7-V04] for 10K+ sections and [P7-V03] for containers). The equation row uses the measurements from Phase 7 §2.6.4 and this document’s §2.7.2.
>

> Unlike TSs, TRs exclude Section 3 (Definitions/Abbreviations). Definitions in TS Section 3 are technically meaningful, while TR Section 3 is mostly an abbreviation list.
>

---

### 2.9 Parsing terminology

The detailed parsing terms referenced from Step 0 are defined here.

| Term | Definition | Example | Relevant TRs |
| --- | --- | --- | --- |
| **Heading** | Word style applied to a section title. In measured RAN3 TRs, the body uses Heading 1–6 (parser lines 49–57 also handle Heading 7), while annex Heading 8 or 9 maps to level 1. | Heading 3 maps to level 3. | All |
| **Container section** | A structural section with subsections but no text of its own. Generates no chunk. **The body and table text both have zero characters.** This uses the same rule as Phase 7 §2.3.2. | Section 5 on AI/ML use cases in 38.743 contains 5.1, 5.2, and so on. Section 4 on NTN scenarios in 38.821 contains 4.1, 4.2, and so on. | All |
| **Oversized section** | Section that reaches the splitting threshold. Two were estimated from paragraphs and zero measured with table cell text (P9-V04). RAN3 currently has no sections to split. | P9-V04=0. Even large sections on NTN evaluation in 38.821 or the QoE summary in 38.890 are below the threshold. | 38.821, 38.890, and others |
| **Split annex file** | Separate annex DOCX merged into its parent TR | Not applicable | None in RAN3 |
| **Annex boundary detection** | Detect the start of an annex using Heading 8 or 9 style. | Heading 9 with “Annex A:” | All |

---

### 2.10 Summary by TR

| TR | Key characteristics | Implications for embeddings |
| --- | --- | --- |
| **38.743** | AI/ML for NG-RAN, including network slicing and coverage and capacity optimization. Rel-19, Living. | Study evidence for TS 38.423. Has 41 headings and conclusions. |
| **38.745** | AI/ML for NG-RAN Rel-19, including multi-hop UE trajectory, intra-CU LTM, and handover enhancements. RP-260263 presentation. | **Zero headings.** No Word Heading styles, so zero sections are extracted. Smallest at ~245 tokens. No spec extraction. |
| **38.760-3** | 6G Radio Access Architecture and Interface (Stage-2). Has cl and rm versions. | Uses the clean (cl) version. **TR number has a hyphen** (38.760-3). Conclusions unwritten (draft). |
| **38.799** | Wireless Access Backhaul (WAB), a study of additional topological enhancements for NR. Rel-19. | 78 headings and 20 tables. Analysis of WAB-MT mobility and BH-UPF procedures. |
| **38.801** | NR Stage-2 radio access architecture and interfaces (initial NR design). Rel-14, Completed, NewTS (basis for 38.401/410/420/470). | **Most headings** and a large body. See Appendix A for headings and tokens. Referenced by later TRs 38.806/38.816/38.823. |
| **38.806** | Separation of the NR control and user planes, following 38.801. Rel-15, Completed. | 48 headings and 12 tables. Analysis of the CP-UP functional split. |
| **38.816** | CU-DU lower-layer split for NR, following 38.801. Rel-15, Completed. | 17 headings and 4 tables. Evaluates PHY-MAC layer split options. |
| **38.821** | NG-RAN aspects of NR support for Non-Terrestrial Networks (NTN). Source file `38821-g20.docx` is Rel-16 (V16.2.0), Completed, ExtendSection. **Most body tokens** (~60K–187K). | Very long body with many NTN scenarios (LEO/GEO and others). Follows 38.811 NTN. |
| **38.823** | Enhancements to disaggregated gNB, strengthening the CU-CP, CU-UP, and DU split. Rel-16, Completed, ExtendSection (36.323/36.331). | 28 headings and 14 tables. Follow-up analysis of disaggregated gNB interfaces. |
| **38.856** | Local NR positioning in NG-RAN (Rel-17 SI). Rel-17, Completed, NoChange. | 34 headings and 9 tables. Analysis of NRPPa signaling. **No TRImpact** (NoChange). |
| **38.879** | Resiliency on gNB-CU-CP failure scenarios (Rel-18 SI). Rel-18, Completed, ExtendSection. | 37 headings and 2 tables. Analysis of CU-CP failure recovery procedures. |
| **38.890** | NR Quality of Experience (QoE) management and optimization for diverse services. Rel-17, Completed, ExtendSection (38.401/423). | 31 headings and 8 tables. QoE measurement framework for triggers, configuration, collection, and reporting. |

## Step 3. Storage structure

---

### 3.1 Chunk unit

### 3.1.1 Default rule

| Item | Details |
| --- | --- |
| **Chunk unit** | One chunk per section by default |
| **Rationale** | TRs follow the heading-based hierarchy of the 3GPP document template. Each section is a unit of meaning. |
| **Same as Phase 7** | One section per chunk, as in Phase 7 for TSs. TRs also have a consistent heading hierarchy. |

> Phase 6 uses length-based rules because TDocs are unstructured. Like TSs, TRs follow a heading hierarchy and use one chunk per section.
>

### 3.1.2 Chunking by section size

See §2.6.2 for the section size distribution. The chunking rules are as follows.

| Size | Chunking rule |
| --- | --- |
| Below 10K (most sections) | One chunk per section |
| **At least 10K ([P9-V04] sections)** | **Splitting required** (see 3.1.3) |

>
>
>
> The table above uses paragraph text. The splitter uses the count with table cell text included, which is [P9-V04] oversized sections.
> After excluding containers, only the [P9-V04] oversized sections out of the [P9-V03] eligible sections need splitting.
>

### 3.1.3 Splitting oversized sections

Rules for splitting the [P9-V04] oversized sections:

| Split method | Description | Condition |
| --- | --- | --- |
| **Subheading boundaries** | Split the section at its subheadings. | Preferred if subheadings exist |
| **Paragraph boundaries** | Split at paragraph boundaries based on max_chunk_size. | If there are no subheadings |

| Item | Value | Notes |
| --- | --- | --- |
| Split piece size | (See implementation settings) | Adjustable to the embedding model’s maximum input length |
| Overlap | (See implementation settings) | Preserves context across splits |

> Splitting a section preserves its trSectionId and assigns a distinct chunkId to each piece.
>
>
> For example, 38.821-6.2.1 (~11,478 tokens) would produce ~6 chunks, each with trSectionId “38.821-6.2.1.”
>

---

### 3.2 Chunk-size limits

| Item | Value | Applies to | Notes |
| --- | --- | --- | --- |
| Minimum chunk size | (See implementation settings)  | All chunks | Consider merging anything smaller (see 3.9.1). |
| **Split threshold** | (See implementation settings)  | **Section-level check** | **Only sections exceeding this value are split (3.1.3).** |
| Split piece size | (See implementation settings)  | Split chunks | Target size for each piece of an oversized section |
| Overlap | (See implementation settings)  | Adjacent split chunks | Preserves context |
| HARD_MAX (absolute limit) | [P9-V08] tokens | All chunks | Split at line or character boundaries when one paragraph exceeds the limit. The `generate_chunks` hook calls `enforce_hard_max` after each section is generated. |
| EMBEDDING_MODEL | [P9-V09] | — | Model limit of 8,192 tokens |

> **Main rule.** One chunk per section (3.1.1). A section below the split threshold produces one chunk at any size within that threshold. Only the [P9-V04] oversized sections above the threshold are split.
>
>
> **Rationale.** A medium-size section forms one unit of meaning, so splitting would lose context. When the embedding model’s input limit is sufficiently above the split threshold, below-threshold sections can use truncation or the full input as needed.
>
> **Minimum-size rule.** A very short section containing little more than a title and one or two lines of text is a poor candidate for embedding on its own. Implementation experiments determine whether to merge it into the parent section or use metadata (trSectionId and title) to retain search value (see 3.9.1).
>

---

### 3.3 Metadata schema

Each chunk has the following metadata.

| Field | Type | Description | Example | Use | Phase 5 KG equivalent |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | Unique chunk ID | "38.743-4.1-001" | Lookup and update | 38743-j00.docx |
| **trSectionId** | String | Unique section ID generated in Phase 9 | "38.743-4.1" | **Identify the section** | — (no TR section nodes in KG) |
| **trNumber** | String | TR number and KG join key | "38.743" | **Join to KG** | TechnicalReport.trNumber |
| **sectionNumber** | String | Section number | "4.1" | Filter and sort | — |
| **sectionTitle** | String | Section title | "RAN design target details" | Display results | — |
| **level** | Integer | Section depth (heading level) | 2 | Filter | — |
| **parentTrSectionId** | String | Parent section ID | "38.743-4" | Navigate the hierarchy | 38743-j00.docx |
| **release** | String | TR release number | "Rel-19" | Filter | TechnicalReport.release |
| **status** | String | TR status | "Completed" | Filter | TechnicalReport.trStatus |
| **isAnnex** | Boolean | Whether the section is an annex | false | Filter | — |
| **sourceFile** | String | Source file name |  "..."  | Trace provenance | — |
| **chunkIndex** | Integer | Order of a split chunk | 1 | Reference | — |
| **totalChunks** | Integer | Total chunks from this section | 1 | Check whether it was split | — |
| **text** | String | Chunk text to embed | "Details of RAN design targets" | **Semantic search** | — |
| **tokenCount** | Integer | Chunk token count (len(text)//4 estimate) | 312 | Statistics and filters | — |

> **chunkId rule:** `{trSectionId}-{chunkIndex:03d}`
>
> - Without splitting: `38.743-4.1-001`
> - With splitting: `38.821-6.2.1-001`, `38.821-6.2.1-002`, ..., `38.821-6.2.1-006`

> **trSectionId rule:** `{trNumber}-{sectionNumber}`
>
> - Numbered section: `38.743-4.2.1` (sectionNumber is the number in the heading).
> - Annex section: `38.856-C.1.1` (sectionNumber is the annex letter and subsection number).
> - Unnumbered introduction: `38.743-Introduction` (sectionNumber = "Introduction").
> - Not applicable to the foreword of TRs without one (38.821 and 38.890).

### 3.3.1 Comparison with Phase 7 metadata

| Item | Phase 7 (TS) | Phase 9 (TR) | Notes |
| --- | --- | --- | --- |
| KG join key | sectionId | trNumber | Phase 7 joins by section. Phase 9 joins by TR. |
| Section identity | sectionId (present in the KG) | trSectionId (generated locally) | No TR section nodes in Phase 5 |
| Document identity | specNumber | trNumber |  |
| Hierarchy | parentSectionId | parentTrSectionId | Same purpose, different KG mappings |
| Filters | specNumber, level | trNumber, level, release, status, isAnnex | Additional TR filters |
| Split tracking | chunkIndex + totalChunks | chunkIndex + totalChunks | Same |
| Source tracking | Unnecessary (one file per TS) | sourceFile | Not applicable to split files (single file) |

> **Main difference.** Phase 7 joins directly to KG section nodes on `sectionId`. Phase 9 has no TR section nodes in the KG, so it joins to TechnicalReport nodes on `trNumber` and navigates sections via Qdrant metadata (trSectionId, parentTrSectionId, and level).
>

---

### 3.4 KG join key

| Vector database | Join key | Neo4j knowledge graph |
| --- | --- | --- |
| Chunk metadata | **trNumber** | TechnicalReport node |

```
[Vector database chunk — Qdrant]             [Neo4j KG — Phase-5]

trNumber: "38.743"           ──────→   (TechnicalReport {trNumber: "38.743"})
trSectionId: "38.743-4.1"                         │
sectionNumber: "4.1"                              ├── :impactsSpec → (Spec) via TRImpact
sectionTitle: "RAN design target details"         ├── :impactsSection → (Section) via TRImpact
level: 2                                          ├── :referencesTR → (TechnicalReport ×N)
parentTrSectionId: "38.743-4"                     ├── :referencedByTR → (TechnicalReport ×M)
release: "Rel-19"                                 └── :targetRelease → (Release)
status: "Completed"
isAnnex: false
```

> **Structural difference from Phase 7**
>
> - Phase 7 joins directly to a KG section node with `sectionId`, providing the hierarchy, references, tables, and figures.
> - Phase 9 joins to a KG TechnicalReport node with `trNumber`, providing TR metadata, TR-to-TS impacts, and references between TRs. **Section-level navigation uses Qdrant metadata.**

---

### 3.5 Storage examples

These JSON illustrations use synthetic text to show the field structure. Check the selected source and current `chunks.json` for actual section titles, text, release, status, and token counts.

### 3.5.1 Ordinary section (not split)

38.743 Section 4.1, on RAN design target details (~475 tokens):

```json
{
  "chunkId": "38.743-4.1-001",
  "trSectionId": "38.743-4.1",
  "trNumber": "38.743",
  "sectionNumber": "4.1",
  "sectionTitle": "AI/ML use case overview for network slicing",
  "level": 2,
  "parentTrSectionId": "38.743-4",
  "release": "Rel-19",
  "status": "Living",
  "isAnnex": false,
  "sourceFile": "38743-j00.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "Illustrative summary: AI and ML use cases for network slicing and optimization of coverage and capacity.",
  "tokenCount": 475
}
```

### 3.5.2 Oversized section (split)

38.821 Section 6.2.1, covering NTN evaluation assumptions and KPIs (representative example; see Appendix A for token and chunk counts).
> **Note.** The measured RAN3 value P9-V04=0 means it produced no split chunks. The example below illustrates the metadata schema for a split.

```json
{
  "chunkId": "38.821-6.2.1-003",
  "trSectionId": "38.821-6.2.1",
  "trNumber": "38.821",
  "sectionNumber": "6.2.1",
  "sectionTitle": "Evaluation criteria for NTN scenarios",
  "level": 3,
  "parentTrSectionId": "38.821-6.2",
  "release": "Rel-19",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "38821-g20.docx",
  "chunkIndex": 3,
  "totalChunks": 6,
  "text": "Illustrative summary: the study can compare one representative NTN scenario when several have equivalent maximum delay constraints.",
  "tokenCount": 475
}
```

### 3.5.3 Annex section in a single TR file

38.890 Annex A.1 (RAN3 has no split annex files; this annex is in the TR DOCX itself):

```json
{
  "chunkId": "38.890-A.1-001",
  "trSectionId": "38.890-A.1",
  "trNumber": "38.890",
  "sectionNumber": "A.1",
  "sectionTitle": "Example of measuring quality of experience",
  "level": 2,
  "parentTrSectionId": "38.890-A",
  "release": "Rel-17",
  "status": "Completed",
  "isAnnex": true,
  "sourceFile": "38890-h00.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "Illustrative summary: examples of triggering and reporting quality-of-experience measurements across different services.",
  "tokenCount": 475
}
```

### 3.5.4 Introduction section (no section number)

38.743 Introduction (~678 tokens):

```json
{
  "chunkId": "38.743-Introduction-001",
  "trSectionId": "38.743-Introduction",
  "trNumber": "38.743",
  "sectionNumber": "Introduction",
  "sectionTitle": "Introduction",
  "level": 1,
  "parentTrSectionId": null,
  "release": "Rel-19",
  "status": "Living",
  "isAnnex": false,
  "sourceFile": "38743-j00.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "Illustrative summary: the study covers proposed AI and ML uses in network slicing, coverage, and capacity, plus an initial look at outstanding Rel-18 work.",
  "tokenCount": 475
}
```

---

### 3.6 Parsed output structure

**Storage.** Each TR number has a directory containing its chunk JSON. This is the only file the loader reads.

| File | Content |
| --- | --- |
| `chunks.json` | Chunk text and metadata grouped by section |

There are no separate rendering files for tables, figures, or equations. The parser (`01_parse_tr_chunks.py`) writes `chunks.json` per TR and one `parse_summary.json`. Table text, captions, and equations are included in the chunk text.

> Both Phase 7 and Phase 9 use the same WG-separated directory pattern. Phase 7 organizes the TS parsing output by specification number. Phase 9 organizes the TR output by TR number.
>
>
> RAN3 has no split annex files.
>

---

### 3.7 Estimated chunk counts

| Category | Sections | No split needed | Oversized (split) | Estimated total chunks |
| --- | --- | --- | --- | --- |
| Eligible body sections | [P9-V03] | [P9-V03] - [P9-V04] | [P9-V04] (~22K tok) | Based on [P9-V03] |
| Annex chunks (within main file) | Counted separately | Most | 0 (estimated) | Estimated separately |

> Splitting the [P9-V04] oversized sections adds chunks according to the configured split piece size. Implementation gives the exact count.
>
>
> Implementation determines the splitting overhead compared with Phase 7 ([P7-V01] sections to [P7-V05] chunks).
>

---

### 3.8 Qdrant collection design

| Item | Value | Notes |
| --- | --- | --- |
| Collection name | `WG TR Section VDB` | Separate from the Phase 6 TDoc and Phase 7 TS section collections. See Appendix A for the collection name. |
| Vector dimension | Determined by the embedding model | Implementation |
| Distance function | Cosine | Default for semantic similarity |
| Index points | Determined at implementation | Compare with Phase 7 [P7-V05]. Implementation determines scale. |
| Payload indexes (Keyword) | trNumber, sectionNumber, parentTrSectionId, trSectionId, release, status, sourceFile | String filters |
| Payload index (Integer) | level | Integer range filter |
| Payload index (Bool) | isAnnex | Boolean filter |

> The payload keeps `release`, `status`, and `isAnnex` in addition to the Phase 7 indexes. They support release and status filters (Step 1, Scenario 3) and annex filtering. Even without split annex files in RAN3, `isAnnex` identifies sections within an annex.
>

---

### 3.9 Design decisions

### 3.9.1 Default to one chunk per section

| Item | Details |
| --- | --- |
| **Decision** | Use one chunk per section by default. |
| **Rationale** | TRs, like TSs, have a consistent heading structure in which a section forms a unit of meaning. |
| **Trade-off** | Very short sections below the minimum chunk size may produce lower-quality embeddings. See Appendix A for the distribution. |
| **Alternative** | Try merging very short sections into their parents during implementation experiments. |

### 3.9.2 Generate trSectionId in Phase 9

| Item | Details |
| --- | --- |
| **Decision** | Generate `trSectionId` in Phase 9 because there are no TR section nodes in the KG. |
| **Rationale** | The Phase 5 ontology has no TR section class. Qdrant metadata can manage the section structure independently without extending Phase 5 outside Phase 9’s scope. |
| **Trade-off** | The Phase 7 Scenario 3 approach to following section hierarchy in the KG is not available. Filtering Qdrant metadata (parentTrSectionId and level) gives comparable navigation. |
| **Extension** | If Phase 5 introduces TR section nodes, trSectionId can become the KG join key. |

### 3.9.3 Include release and status in metadata

| Item | Details |
| --- | --- |
| **Decision** | Include release and status in every chunk’s metadata. |
| **Rationale** | Step 1 Scenario 3 needs status and release filters. Chunk metadata lets Qdrant apply them without the KG. |
| **Trade-off** | The two values repeat across chunks of one TR, but the filters are faster than a round trip to the knowledge graph. |
| **Source** | The current parser reads `targetRelease` and `trStatus` from the `documents` list of Phase 5 `tr_documents.json` and writes them to release and status. It stops if the file or list is missing. |

### 3.9.4 Use one Qdrant collection

| Item | Details |
| --- | --- |
| **Decision** | Store all TRs in one collection. |
| **Rationale** | The expected number of chunks is similar to or slightly larger than Phase 7. A separate collection per TR only adds management complexity. |
| **Trade-off** | Updating individual TRs independently is harder, but reloading the entire collection is quick at this scale. |
| **Alternative** | Reconsider one collection per TR if the collection grows. |

### 3.9.5 Include sourceFile

| Item | Details |
| --- | --- |
| **Decision** | Include sourceFile (the source file name) in each chunk’s metadata. |
| **Rationale** | RAN3 has no split annexes, but sourceFile is useful for debugging. |
| **Difference from Phase 7** | Phase 7 needs no sourceFile because each TS is one file. Split annex tracking does not apply to RAN3 Phase 9. |

## Step 4. Validation

---

### 4.1 Validation goals

| Item | Description |
| --- | --- |
| Goal | Check whether the seven search scenarios defined in Step 1 work. |
| Method | Define test cases and success criteria for each scenario. |
| Scope | All TRs in scope. No separate PoC is needed. |

---

### 4.2 Success criteria

| Metric | Description | Criterion | Notes |
| --- | --- | --- | --- |
| **Precision@5** | Share of the top five chunks that come from a relevant section |  | TR studies cover broader topics than TSs, so precision may be somewhat lower. |
| **Recall@10** | Whether the expected section is among the top ten |  |  |
| **Metadata accuracy** | Whether each retrieved chunk has the correct trSectionId, trNumber, release, status, and other metadata | 100% | Required |
| **KG join accuracy** | Whether trNumber joins to a Neo4j TechnicalReport node | 100% | Required |

---

### 4.3 Test cases

### Scenario 1. Search TR text by technical keyword (vector only)

| # | Test question | Expected section | Success criterion |
| --- | --- | --- | --- |
| 1-1 | "NTN handover and mobility procedures" | Subsections of 38.821-5.2 (NTN mobility) | Recall@10 |
| 1-2 | "AI/ML use case for Network Slicing in NG-RAN" | Subsections of 38.743-5 (AI/ML use cases) | Recall@10 |
| 1-3 | "WAB (Wireless Access Backhaul) architecture and BH-UPF" | Subsections of 38.799-4 | Recall@10 |
| 1-4 | "CU-CP failure scenario and gNB-CU-CP resiliency" | Sections of 38.879 | Recall@10 |
| 1-5 | "QoE measurement triggering and reporting" | Sections of 38.890 | Recall@10 |
| 1-6 | "NRPPa signalling for local positioning in NG-RAN" | Sections of 38.856 | Recall@10 |

### Scenario 2. Search by TR number and keyword (vector with metadata filter)

| # | Test question | Filter | Expected section | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "NTN scenarios delay constraint" | trNumber=38.821 | 38.821 body (NTN scenarios) | Recall@5 |
| 2-2 | "CU-DU lower layer split option" | trNumber=38.816 | 38.816 body (PHY-MAC split) | Recall@5 |
| 2-3 | "AI/ML use case Network Slicing" | trNumber=38.743 | 38.743 body (AI/ML solutions) | Recall@5 |
| 2-4 | "gNB-CU-CP failure scenario" | trNumber=38.879 | 38.879 body (failure scenarios) | Recall@5 |

### Scenario 3. Search by status or release and keyword (vector with metadata filter)

> Use the Phase 5 KG TechnicalReport node values for release and status. Adjust the specific release values below after the Phase 5 data is settled, if needed.
>

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 3-1 | "CP-UP separation" | release=(38.806 release, Rel-15) | Return only TR sections of that release, with 38.806 near the top. | Filter accuracy |
| 3-2 | "NRPPa positioning signalling" | release=(38.856 release, Rel-17) | Return only TR sections of that release, with 38.856 near the top. | Filter accuracy |
| 3-3 | "NG-RAN architecture" | status=Completed | Return only completed TRs. | Filter accuracy |

### Scenario 4. Search by TR-to-TS impact (KG to vector)

> Dependency: run after connecting the Phase 5 Neo4j instance.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 4-1 | Follow 38.743 through TRImpact to impactsSpec(38.423) in the KG, then search relevant 38.743 TR section text. | Return material relevant to 38.423 from the body of 38.743. | Verify relevance. |
| 4-2 | Follow 38.821 through TRImpact to impactsSection in the KG, then search the corresponding TR section text. | Return the part of 38.821 that concerns its impact on a TS. | Verify relevance. |

### Scenario 5. Search by references between TRs (KG to vector)

> Dependency: run after connecting the Phase 5 Neo4j instance.
>
>
> Phase 5 Appendix A.3 referencesTR/referencedByTR data may not have been loaded yet.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 5-1 | Follow referencedByTR from 38.801 in the KG, then search the bodies of the citing TRs. | Return relevant section text from the citing TRs. | Verify relevance. |
| 5-2 | Follow referencesTR from 38.821 in the KG, then retrieve the cited TRs. | Return text from the cited TRs. | Verify relevance. |

### Scenario 6. Cross-collection semantic search across TDoc/TS and TR

> Dependencies: Phase 6 and Phase 7 Qdrant collections with the same embedding model.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 6-1 | Embed TDoc text and search Phase 9 Qdrant. | Return relevant TR sections. | Recall@10 |
| 6-2 | Embed TR section text and search Phase 7 Qdrant. | Return relevant TS sections. | Recall@10 |
| 6-3 | Embed TS section text and search Phase 9 Qdrant. | Return relevant TR sections. | Recall@10 |

### Scenario 7. Semantic search (similarity in meaning)

| # | Test question | Expected section | Success criterion |
| --- | --- | --- | --- |
| 7-1 | "비지상 네트워크 핸드오버 절차" (Korean for non-terrestrial network handover procedures) | Subsections of 38.821 on NTN mobility | Recall@10 |
| 7-2 | "CU-CP 장애 복구 방법" (Korean for CU-CP failure recovery) | 38.879 sections on CU-CP resiliency | Recall@10 |
| 7-3 | "how to improve disaggregated gNB CU-DU interface" | Relevant sections of 38.823 or 38.806 | Recall@10 |
| 7-4 | "evaluation of QoE measurement reporting framework" | Sections of 38.890 | Recall@10 |

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | trNumber="38.821" | "evaluation" | Return only sections from 38.821. | 100% filter accuracy |
| F-2 | release="Rel-17" | "인터페이스" (Korean for interface) | Return only Rel-17 TR sections. | 100% filter accuracy |
| F-3 | isAnnex=true | "simulation" | Return only annex sections. | 100% filter accuracy |
| F-4 | level=1 | "conclusions" | Return only level 1 sections. | 100% filter accuracy |

---

### 4.5 Edge cases

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Nonexistent keyword "xyzabc123" | No results or very low similarity | Similarity < 0.3 |
| E-2 | Very common keyword "the UE shall" | Many sections (noise) | Check the level of noise. |
| E-3 | TR number alone, "38.821" | Observe whether relevant sections are returned. | Verify that search works. |
| E-4 | Long question "What are the evaluation results for NTN handover scenarios compared to terrestrial network mobility approaches?" | Return 38.821 NTN mobility text. | Recall@10 |
| E-5 | Search for an oversized section’s split pieces with "evaluation methodology KPIs". | RAN3 P9-V04=0, so there are no split chunks. Return an ordinary section. | Check the relevant chunkIndex. Not applicable if P9-V04=0. |
| E-6 | Annex search "study conclusions" | Return annex sections from 38.890 or 38.799. | Return an annex section. |

---

### 4.6 KG join integrity

Verify that the trNumber for every chunk in the vector database exists in Phase 5 Neo4j.

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| K-1 | Each chunk’s trNumber joins to a Neo4j TechnicalReport node. | 100% mapped | 100% |
| K-2 | Each chunk’s release matches the release of its TR. | 100% match | 100% |
| K-3 | Each chunk’s status matches the trStatus of its TR. | 100% match | 100% |
| K-4 | Each Neo4j TR has at least one chunk in the vector database (reverse check). | 100% coverage | 100% |

> K-4 verifies that every TR in the Phase 5 KG has at least one vector database chunk.
>

---

### 4.7 Validation sequence

```
[Stage 1] Basic semantic search (KG not needed)
  - Scenarios 1, 2, 3, and 7
  - Metadata filter tests (F-1–F-4)
  - Edge cases (E-1–E-6)
         │
         ▼
[Stage 2] KG join integrity (requires Phase 5 Neo4j)
  - All tests K-1–K-4
         │
         ▼
[Stage 3] KG-assisted search (requires Phase 5 Neo4j)
  - Scenarios 4 and 5
         │
         ▼
[Stage 4] Cross-collection search (requires Phase 6 and 7 Qdrant)
  - Scenario 6
         │
         ▼
[Stage 5] LLM answer quality (see 4.9)
         │
         ▼
[Stage 6] Evaluate results and write a report (see 4.8)
```

> Stage 1 runs on Phase 9 alone. Stages 2 and 3 require Phase 5, and Stage 4 requires Phases 6 and 7.
>
>
> Unlike Phase 7 Scenario 3 (section hierarchy and text), Phase 9 Scenario 3 (status/release filters) needs only Qdrant metadata. It is included in Stage 1.
>

---

### 4.8 Report format

```
=== Phase-9 TR Vector DB validation ===

[Summary]
- Total test cases: (sum across categories)
- Pass: X (X%)
- Fail: X (X%)

[Results by metric]
| Metric            | Target | Actual | Status |
|-------------------|--------|--------|--------|
| Precision@5       |        | ?%     | ?      |
| Recall@10         |        | ?%     | ?      |
| Metadata accuracy | 100%   | ?%     | ?      |
| KG join accuracy  | 100%   | ?%     | ?      |
| Filter accuracy   | 100%   | ?%     | ?      |

[Results by scenario]
See §4.10 for scenario test listings.

| Scenario                        | Pass | Fail | Pass rate |
|---------------------------------|------|------|-----------|
| 1. Technical keywords           | ?    | ?    | ?%        |
| 2. TR and keyword               | ?    | ?    | ?%        |
| 3. Status/release and keyword   | ?    | ?    | ?%        |
| 4. TR-to-TS impact              | ?    | ?    | ?%        |
| 5. References between TRs       | ?    | ?    | ?%        |
| 6. Cross-collection TDoc/TS/TR   | ?    | ?    | ?%        |
| 7. Semantic search              | ?    | ?    | ?%        |
| F. Metadata filters             | ?    | ?    | ?%        |
| E. Edge cases                   | ?    | ?    | ?%        |
| K. KG join integrity            | ?    | ?    | ?%        |

[Failure details]
(Analysis of causes for failed cases)

[Improvements]
(Changes to the chunking strategy, embedding model, metadata, and so on)
```

---

### 4.9 Validate natural-language LLM answers

### 4.9.1 Goal

| Item | Description |
| --- | --- |
| Goal | Evaluate the quality of natural-language answers grounded in retrieved results. |
| Input | Natural-language questions matching the Step 1 search scenarios. |

### 4.9.2 Personas

| Persona | Role | Typical question |
| --- | --- | --- |
| **Hardware and software engineers** | Find technical details in study results. | “What are the AI/ML-based NG-RAN intra-CU LTM procedures (38.745)?” |
| **Standards engineers** | Connect study results with specification changes. | “Which findings of the 38.821 NTN study were incorporated into TS 38.413?” |
| **Strategy and planning teams** | Understand research trends by technical area. | “What did the Rel-18 NG-RAN CU-CP resiliency study conclude (38.879)?” |
| **IP specialists** | Find evidence of technical contributions and read the supporting study text. | “What were the evaluation results for local NR positioning with NRPPa signaling (38.856)?” |

### 4.9.3 Evaluation criteria

| Criterion | Description | Importance |
| --- | --- | --- |
| **Accuracy** | Matches the key points of the reference answer | Required |
| **Completeness** | Covers all major points | Required |
| **Source citation** | Cites the correct trSectionId | Required |
| **Readability** | Clearly structured and written | Recommended |
| **Grounding** | Every generated statement is supported by the TR text | Required |

### 4.9.4 Test cases

| ID | Persona | Scenario | Question | Expected source section | Reference answer (summary) |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | Hardware/software | 1 | “What solutions and data collection procedures support AI/ML-based network slicing?” | 38.743 body on AI/ML use cases | Network slicing AI/ML use cases and data collection |
| LLM-002 | Hardware/software | 1 | “What are the NTN mobility scenarios and handover evaluation methods?” | 38.821 body on NTN mobility | NTN handover scenarios and delay constraints |
| LLM-003 | IP specialist | 1 | “What is the NRPPa signaling procedure for local NR positioning?” | 38.856 body on local positioning | Local NR positioning and NRPPa signaling |
| LLM-004 | Strategy/planning | 3 | “Summarize the NG-RAN interface findings in completed Rel-17 TRs.” | Conclusion of 38.856 or 38.890 | Conclusions on Rel-17 NG-RAN interfaces |
| LLM-005 | Hardware/software | 7 | "CU-CP 장애 복구 방법을 설명해줘" (Korean for explaining CU-CP failure recovery) | 38.879 sections on CU-CP resiliency | gNB-CU-CP failure scenarios and recovery procedures |

### 4.9.5 Success criteria

| Metric | Criterion | Notes |
| --- | --- | --- |
| Accuracy | ≥ 80% of test cases include the main points of the reference answer |  |
| Citation rate | 100% | Cite trSectionId in every answer. |
| Completeness | ≥ 80% of test cases cover all major points |  |
| Hallucination rate | 0% | Keep all answer content supported by the TR text. |

### 4.9.6 Validation sequence

```
[1] Enter a natural-language question for a persona.
         │
         ▼
[2] Run vector search (return top-K chunks).
         │
         ▼
[3] Add knowledge graph metadata where needed.
    - TR metadata (release, status, scope)
    - TRImpact relationships (affected TSs)
    - referencesTR relationships (cited TRs)
         │
         ▼
[4] Generate the LLM answer.
         │
         ▼
[5] Compare against the reference answer.
    - Accuracy, completeness, citations, and grounding
         │
         ▼
[6] Write the validation report.
```

---

### 4.10 Test case summary

See §4.3–§4.7 and §4.9 for the detailed test list by category.

| Category | KG dependency | Phase 6/7 dependency | Validation stage |
| --- | --- | --- | --- |
| Scenario 1. Technical keyword | None | None | 1 |
| Scenario 2. TR and keyword | None | None | 1 |
| Scenario 3. Status/release and keyword | None | None | 1 |
| Scenario 4. TR-to-TS impact | Phase 5 | None | 3 |
| Scenario 5. References between TRs | Phase 5 | None | 3 |
| Scenario 6. Cross-collection TDoc/TS and TR | None | Phases 6 and 7 | 4 |
| Scenario 7. Semantic search | None | None | 1 |
| F. Metadata filters | None | None | 1 |
| E. Edge cases | None | None | 1 |
| K. KG join integrity | Phase 5 | None | 2 |
| LLM answer quality | Optional | None | 5 |

> Stage 1 (Phase 9 alone) can run first. It includes more scenarios than Phase 7 because Scenario 3 no longer depends on the KG.
>
>
> Stages 2 and 3: require Phase 5.
>
> Stage 4: requires Phases 6 and 7.
>
> Stage 5: LLM answers.
>
> Stage 6: compile validation results into a report.
>

**Measured pass rates by scenario** (updated after implementation):

| Category | Measured result |
| --- | --- |
| Scenario 1. Technical keyword search | See Appendix A [P9-V07]. |

> Record pass rates for the remaining categories (2, 3, 4, 5, 6, 7, F, E, K, and LLM) by stage after their dependencies are met.

---

### 4.11 Design decisions

### 4.11.1 Split validation into stages

| Item | Details |
| --- | --- |
| **Decision** | Run six validation stages in dependency order. |
| **Rationale** | Phase 9 alone can run Stage 1 first (see §4.10). Core functions can be checked before the KG and cross-collection links are ready. |
| **Difference from Phase 7** | Phase 7 Scenario 3 depended on KG section hierarchy. Phase 9 Scenario 3 needs only Qdrant metadata to filter on status and release and is included in Stage 1. |

### 4.11.2 Narrow the KG join integrity checks

| Item | Details |
| --- | --- |
| **Decision** | Omit Phase 7’s K-3 check for a KG node matching parentSectionId in Phase 9. |
| **Rationale** | No KG node corresponds to parentTrSectionId because Phase 5 has no TR section nodes. K-2 and K-3 instead check that release and status match the KG. |
| **Complementary check** | The parser checks parentTrSectionId internally for logical consistency of the parent–child relationships. |

### 4.11.3 Extend Scenario 6 cross-collection tests

| Item | Details |
| --- | --- |
| **Decision** | Extend Phase 7 Scenario 5 (TDoc and TS) to TDoc with TR, TS with TR, and search from TR to TS. |
| **Rationale** | Phase 9 can search across both Phase 6 (TDoc) and Phase 7 (TS) collections, so all three directions are tested. |

## Appendix A. Phase 9 baseline

> These are the initial design and build baselines. Record later checks separately with their inputs, outputs, and run times. Preserve the historical measurements below.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P9-V01 | Body headings (all sections) | 644 | Measured RAN3 count (parse_summary.tr.RAN3 totalSections). Sum of headings in 12 TR DOCX files. |
| P9-V02 | Void sections | 7 | Measured in RAN3 (sum of perTR.excludedVoid) in main-text files. |
| P9-V03 | Sections eligible for chunks (main text) | 486 | Measured in RAN3. totalChunkTargets=486, totalChunks=486, and Qdrant ran3_tr_sections points_count=486 (one to one). |
| P9-V04 | Oversized sections (10K+) | 0 | Measured in RAN3 (totalGiantSections=0). None of its 12 TRs reached the split threshold. |
| P9-V05 | Container sections | 151 | Measured in RAN3 (sum of perTR.excludedContainer). Zero body and table text characters. |
| P9-V06 | TRs processed | 12 | Measured in RAN3 (trsProcessed=12). 38.743/745/760-3/799/801/806/816/821/823/856/879/890. |
| P9-V07 | CQ pass rate | 5/5 (100%) | Measured (logs/tsg/RAN/formal/RAN3/phase-9/cq_search_results.json, passRate=100.0) for technical keyword searches. |
| P9-V08 | HARD_MAX (absolute limit) | 6,500 tokens | `01_parse_tr_chunks.py::generate_chunks` runs `enforce_hard_max` after generating each section and preserves the order within the section. Reference: `logs/capability/answer/improvements/post_p2b_v2_violations.json`. |
| P9-V09 | EMBEDDING_MODEL | `BAAI/bge-m3` | Adopted. Maximum 8,192 tokens. |
