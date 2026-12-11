# RAN1 Phase-9: Vector database design for TR text

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-9/design-spec/tdoc_vectordb_specs(TR).md)

The text, context, and equation examples use placeholders or synthetic values to illustrate field structure. Each user builds the source corpus and parsed outputs on their own PC. Earlier build counts apply to the recorded runs described in the corresponding sections.

This design defines TR section retrieval, metadata filters, knowledge-graph integration, and answer validation. The original latest-only design and Appendix A baseline remain as historical records. See the [operational overview](../README.md) for release-aware extension and per-input measurements, and [Step 3](../step3_validation.md) for the current checks. Separate procedures verify metadata completeness, KG accuracy, and answer quality.

The recorded run contains 26 TRs and 3,323 chunks on disk, and 3,143 latest-layer and 99 release-layer points in Qdrant. The release plan records 139 candidates while the load report records 99. The counts refer to different steps and are preserved separately alongside the design baseline.

---

## Step 0. Background

### 0.1 Problem

| Phase | Content | Role |
| --- | --- | --- |
| Phase-5 | TR metadata, TR-to-TS impact, and cross-TR references | Identify reports and explore impact and reference relationships. |
| Phase-6 | Semantic search over TDoc text | Retrieve proposals from meeting contributions. |
| Phase-7 | Semantic search over TS section text | Retrieve technical content from specification sections. |
| **Phase-9** | **Semantic search over TR section text** | **Retrieve study analysis and evaluation from the report body.** |

> The Phase 5 TR ontology stores the scope and conclusions of a TR as summaries of 1–10 sentences. It does not store the detailed technical analysis, simulation results, or evaluation data from the report body.
>
>
> Phase 9 stores the body text in the vector database for semantic search.
>

### 0.2 What Phase 9 adds

| Existing retrieval | Retrieval with Phase-9 text |
| --- | --- |
| Search TR metadata (Phase 5) | Semantic search across **TR body text** (Phase 9 alone) |
| Trace TR-to-TS impact relationships (Phase 5) | Retrieve the **study evidence** behind an impact relationship (Phases 5 and 9) |
| Explore references between TRs (Phase 5) | Read the **content of the referenced TR** (Phases 5 and 9) |
| Search TDoc source text (Phase 6) | **Search across** TR findings and TDoc proposals (Phases 6 and 9) |
| TS section text search (Phase-7) | Find candidate TR and TS sections and compare the evidence that study results informed a specification (Phase-7 and Phase-9). |

### 0.3 Architecture

```
    +---------------------------------------------------------------+
    |                         User question                         |
    +---------------------------------------------------------------+
                                    |
                                    v
    +---------------------------------------------------------------+
    |                 LlamaIndex (original design)                  |
    +---------------------------------------------------------------+
                                    |
        +------------------+--------+---------+------------------+
        v                  v                  v                  v
+----------------+ +----------------+ +----------------+ +----------------+
|Neo4j           | |Qdrant          | |Qdrant          | |Qdrant          |
|Phase-1 to 5    | |Phase-6         | |Phase-7         | |Phase-9         |
|                | |                | |                | |                |
|TDoc (P1)       | |TDoc text       | |TS text         | |TR text         |
|Resolution (P2) | |                | |                | |                |
|TS (P3)         | |Join key        | |Join key        | |Join key        |
|CR (P4)         | |tdocNumber      | |sectionId       | |trNumber        |
|TR (P5)         | |                | |                | |                |
+----------------+ +----------------+ +----------------+ +----------------+
        |                                                        |
        +---------------------- trNumber ------------------------+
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
| Input documents | TDoc DOCX (Phase-1 [P1-V01]) | TS DOCX ([P7-V10] documents) | TR DOCX (§2.1 and §2.2) |
| Document type | Unstructured proposals from companies | Structured official 3GPP specifications | Semi-structured 3GPP study reports |
| Document structure | Varies by document | Strict hierarchy (H1–H6) | Consistent hierarchy (H1–H7) with annexes |
| KG join key | tdocNumber | sectionId | trNumber |
| Section structure in the KG | None. TDoc-level only. | Present in Phase 3 (sectionId) | **None.** Phase 9 creates trSectionId. |
| Scale | PoC: [P6-V01]. Full scope: Phase-1 [P1-V01]. | [P7-V10] documents (Phase-7 Appendix A) | §2.1 and §2.2 |
| PoC scope | RAN1#120 | None | None (the full scope is PoC-sized) |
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
| trSectionId | Unique identifier for a TR section in the form `{trNumber}-{sectionNumber}` | 38.769-4.2.1, 38.875-A.1 |
| Chunk | Piece of a document indexed as one search unit | One section per chunk by default |
| Embedding | Vector representation of text |  |
| Semantic search | Retrieval based on similarity of meaning | Korean input "빔 관리" matches English "beam management." |
| Hybrid search | Search that combines the Neo4j knowledge graph with Qdrant semantic retrieval | Trace TR-to-TS impact in the KG, then retrieve the TR text from the vector store. |
| Split annex file | Annex stored as a separate DOCX file from the main document | 38858-i20_Annex_B_1_B_2.docx |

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
| TRs outside RAN1 (36.xxx, etc.) | Outside the study scope |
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
| **Hardware and software engineers** | Find technical analysis and simulation details in TRs. | “What does the analysis say about energy harvesting for Ambient IoT?” |
| **Standards engineers** | See how TR study results inform a TS. | “Which AI/ML results in 38.843 appeared in technical specifications?” |
| **Strategy and planning** | Understand study trends and likely directions for a technical area. | “What were the Rel-18 positioning study conclusions?” |
| **IP and patent specialists** | Find evidence of a technical contribution and its study background. | “What did the evaluation report about LP-WUS receiver performance?” |

### 1.3 Search scenarios

### Scenario 1. Technical keyword search (vector only)

| Item | Details |
| --- | --- |
| Description | Find relevant sections in the TR body using a technical keyword. |
| Input | Natural-language question or technical keyword |
| Output | Relevant TR section text and trSectionId |
| KG dependency | None |
| Priority | High |
| Example | “energy harvesting for ambient IoT” retrieves relevant sections of 38.769. |

### Scenario 2. TR number and keyword (vector with metadata filter)

| Item | Details |
| --- | --- |
| Description | Search for a keyword within a specific TR. |
| Input | trNumber and a natural-language question |
| Output | Relevant section text from that TR |
| KG dependency | None. The search uses only a metadata filter. |
| Priority | High |
| Example | “Content about inference procedure in 38.843” |

### Scenario 3. Status or release and keyword (vector with metadata filter)

| Item | Details |
| --- | --- |
| Description | Filter on TR status (Draft, Completed, or Living) or release before searching for a keyword. |
| Input | trStatus or release and a natural-language question |
| Output | Relevant section text from the selected TRs |
| KG dependency | None. The search uses only a metadata filter. |
| Priority | High |
| Example | “Positioning enhancement results in Rel-18 TRs” |

### Scenario 4. Connect a TR to its impact on a TS (KG to vector)

| Item | Details |
| --- | --- |
| Description | Follow TR-to-TS impact relationships in the KG, then retrieve the study evidence from the TR text. |
| Input | TS number or section, with a question such as “What study led to this change?” |
| Output | Relevant TR section text from reports that affected the selected TS |
| KG dependency | Phase 5 required (TRImpact: impactsSpec, impactsSection) |
| Priority | Medium |
| Example | “What TR research affected 38.211?” Find reports such as 38.769 through Phase-5, then retrieve their text through Phase-9. |

### Scenario 5. Cross-references between TRs (KG to vector)

| Item | Details |
| --- | --- |
| Description | Find cross-TR references in the KG, then retrieve text from the referenced TRs. |
| Input | TR number and a question such as “What do the TRs referenced here say?” |
| Output | Relevant section text from referenced TRs |
| KG dependency | Phase 5 required (referencesTR/referencedByTR) |
| Priority | Medium |
| Example | “Related study results from reports referenced by 38.875” |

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
| Example | Korean input “주변 IoT 에너지 하베스팅 기술” retrieves relevant sections of 38.769. |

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
| Split annex files | Annex DOCX files separated from the main document | Merge into the parent report. |

**Out of scope**

| Excluded content | Reason |
| --- | --- |
| Foreword | Standard boilerplate with no search value |
| References (Section 2) | Citation list, which adds search noise |
| Definitions/Abbreviations (Section 3) | Abbreviation list, handled as KG metadata |
| Change history annex | Revision history with low search value |
| Void sections | Removed sections with no body content |
| Image binary data | Not embedded here |
| Draft TR with a TDoc number | A draft TR with a TDoc number (R1-26xxxxx) belongs in the Phase-6 TDoc VDB. |
| Redline version (rm) | Use the clean (cl) version. This applies only to 38.760-1. |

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

> At the time of design, the Phase-5 record stated that referencesTR and referencedByTR had not been loaded into Neo4j (see Phase-5 Appendix A.3). Check the actual relationship load before running Scenario 5.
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

See Appendix A [P9-V05] for the target TR list.

> **Token estimation**: The estimates use the same approximation as Phases 6 and 7, counting both paragraph and table-cell text. See the implementation and operational guides for the formula.
>

---

### 2.2 Split annex files

Three TRs (38.857, 38.858, and 38.859) store annexes in separate DOCX files.

| Parent TR | Annex file |
| --- | --- |
| **38.857** | 38857-h00_annex_C1_1_1-7.docx |
|  | 38857-h00_annex_C1_1_8-11.docx |
|  | 38857-h00_annex_C1_2.docx |
|  | 38857-h00_annex_C2_1.docx |
|  | 38857-h00_annex_C2_2.docx |
|  | 38857-h00_annex_C3.docx |
| **38.858** | 38858-i20_Annex_A.docx |
|  | 38858-i20_Annex_B_1_B_2.docx |
|  | 38858-i20_Annex_B_3.docx |
|  | 38858-i20_Annex_B_4.docx |
|  | 38858-i20_Annex_C_D.docx |
|  | 38858-i20_Annex_E.docx |
| **38.859** | 38859-i10_AnnexB1_B2_B3.docx |
|  | 38859-i10_AnnexB4.docx |
|  | 38859-i10_AnnexB5.docx |
|  | 38859-i10_AnnexB6.docx |

> This section lists the split annex files. Appendix A [P9-V11] summarizes section and chunk counts per TR.

> **Split annex handling**: Treat a split annex as part of its parent TR. Use the parent's trNumber and form trSectionId from the annex section number, such as `38.857-C.1.1`.
>
>
> **Distinguishing annex types**: A change history annex in the main document (such as `Annex D: Change history`) differs from a separate technical annex file (such as `annex_C1_1_1-7`). Include split technical files and exclude change history.
>

---

### 2.3 Excluded files

| File | Reason |
| --- | --- |
| 38760-1-010_rm.docx | Redline version. Use the clean (cl) version. |
| R1-2601174_TR_update.docx | Draft TR with a TDoc number. Belongs in the Phase-6 TDoc VDB. |
| R1-2601321_Draft_TR_38_742_*.docx | Draft TR with a TDoc number. Belongs in the Phase-6 TDoc VDB. |

---

### 2.4 Common TR structure

All TRs follow the 3GPP document template with the same top-level sections.

| Section | Chunked? | Notes |
| --- | --- | --- |
| Foreword | No | Boilerplate. Check whether each input has a foreword. |
| Introduction | Yes | Includes unnumbered introductions. Contains distinct study motivation and background. |
| 1 Scope | Yes | TR study scope |
| 2 References | No | Reference list |
| 3 Definitions, terms... | No | Definitions and abbreviations, handled in the KG metadata |
| 4–N (body) | Yes | Core study content |
| Technical annex | Yes | Excludes change history. |
| Annex: Change History | No | Version history |

> **Foreword handling**: Check the input headings for a foreword and the location of the first section. Appendix A [P9-V11] summarizes section and chunk counts.
>

---

### 2.5 Section categories and counts

### 2.5.1 Categories for main-text files

| Category | Count | Share |
| --- | --- | --- |
| All headings | [P9-V01] | 100% |
| Foreword | (See list by TR) |  |
| References (Section 2) | (See list by TR) |  |
| Definitions (all of Section 3) | (See list by TR) |  |
| Change History | (See list by TR) |  |
| Void | [P9-V02] |  |
| Containers | See each TR's count. |  |
| **Historical output chunks** | **[P9-V03]** | Distinct from the unique section count |

> The full heading count is [P9-V01] plus the headers in the split annex files.
>
>
> The parser's statistics, including split annexes, show the chunks' source sections. The historical [P9-V03] count refers to loaded chunks, rather than input headings or unique sections.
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
| **Void** | Heading text contains "Void" or "void." | Removed section |
| **Container** | Zero characters in both the body and table text, after the preceding five exclusions | Structure only |

> Apply the exclusions in order: Foreword, References, Definitions, Change History, Void, then Container. Do not reevaluate an already excluded section for later categories.
>

---

### 2.6 Token distribution

### 2.6.1 Estimated token count by TR (main-text files)
Check per-TR token counts in the parser statistics for the selected inputs. Appendix A [P9-V11] summarizes section and chunk counts.

> 38.843 (AI/ML) and 38.858 account for most tokens in the recorded inputs. After adding its split annexes, 38.858 is the largest report.
>

### 2.6.2 Section size distribution (tokens in main-text files)
See Appendix A [P9-V09] for the recorded token distribution.

> The recorded section token distribution is [P9-V09]. The [P9-V04] sections in the 10K+ bucket are estimates that count both paragraph and table-cell text. The current parser also applies the actual encoder's HARD_MAX after splitting.
>

> Phase-7 (TS) has [P7-V04] sections at 10K+ tokens, compared with [P9-V04] in Phase-9 (TR). TRs tend to use finer heading divisions than TSs.
>

### 2.6.3 Oversized sections (10K+ tokens)

Appendix A [P9-V10] records the historical oversized-section count. The largest entry it lists is 38.858-B.2.1.1.1. Compare the full inventory with the separate source text counts, which include table-cell text for [P9-V04] sections.

> All [P9-V04] sections require the splitting strategy defined in Step 3.
>

---

### 2.7 Special elements

| Element | Main-text count | Annex count | Detection | Vector database handling |
| --- | --- | --- | --- | --- |
| **Tables** | Count from each source document | Count from each split file | XML `w:tbl` element | Extract cell text into the corresponding section chunk. |
| **Images and figures** | Many | Many | XML w:drawing or w:pict | Exclude the image and include the caption. |
| **Equations (OMML and equation objects)** | Present, varies by TR | Present | XML m:oMath and m:oMathPara elements and equation objects (OLE) in `w:object` | Convert to linear text and retain the original position (§2.7.2). |
| **Change history table** | (One per TR) | — | Table in the change history section | Exclude. |

### 2.7.1 Tables

TR tables contain technical data, including simulation results, evaluation parameters, and performance comparisons.

| Handling | Description |
| --- | --- |
| Cell text | Include the text of every cell in the corresponding section chunk. |
| Captions | Include the caption directly preceding the table. |
| Row and cell rendering | Separate cells with a pipe and rows with a newline. Keep text from vertically merged cells and nested tables. |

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
| **Evidence** | Removing equations drops subscript and superscript identifiers that occur only inside those equations. In the 42 TR documents selected by the parser (main and split annex files), 36 contain equations. Of 4,406 non-deleted equations (3,668 OMML and 738 equation objects), 3,237 contain a subscripted or superscripted identifier, and 2,588 contain at least one such identifier absent from the document outside equations (text, tables, footnotes, and endnotes). Across documents, 1,501 of 1,906 subscripted or superscripted identifiers (78.8%) occur only in equations. In 38901-j30.docx, there are 1,695 equations, and 633 of 775 identifiers occur only in equations. Linear rendering retains those identifiers in the corresponding chunks for search. These counts measure text preservation rather than retrieval performance. |
| **Measurement** | An identifier counts as present outside an equation when the text contains its letters as a substring after removing whitespace, or contains its linear rendering. This broad definition makes the equation-only estimate conservative. The measurement counted the full documents, including equations in sections the parser does not chunk, such as the foreword, references, and change history. |
| **Storage** | The design produces no separate equation file such as `equations.json` or an exported LaTeX file (§3.6). Equation text stays in the chunk body. |

---

### 2.8 TR and TS document characteristics

| Item | Phase 7 (TS) | Phase 9 (TR) |
| --- | --- | --- |
| Document count | [P7-V10] documents | [P9-V05] (§2.1) |
| Document type | Normative specification | Informative study |
| Document structure | Highly structured, consistent across [P7-V10] documents | Consistent template with body structures that differ by TR |
| Total tokens | Parser statistics for the selected TS inputs | Parser statistics for the main files and split annexes |
| 10K+ sections | [P7-V04] | [P9-V04] including table-cell text |
| Container count | [P7-V03] (Phase-7 Appendix A) | [P9-V06]. [P9-V07] counts unique sections in a separate run. |
| Split annexes | None | See §2.2. |
| Equations | 20,945 equations across eight TSs (Phase-7 §2.6.3) | 4,406 equations across 36 of 42 files (§2.7.2) |
| Excluded sections | Foreword, References, Void, CH | Foreword, References, Definitions, CH, Void |

> For Phase-7 measurements, see Phase-7 Appendix A, including [P7-V04] for 10K+ sections and [P7-V03] for containers.
>

> Unlike TSs, TRs exclude Section 3 (Definitions/Abbreviations). Definitions in TS Section 3 are technically meaningful, while TR Section 3 is mostly an abbreviation list.
>

---

### 2.9 Parsing terminology

The detailed parsing terms referenced from Step 0 are defined here.

| Term | Definition | Example | Relevant TRs |
| --- | --- | --- | --- |
| **Heading** | Word style assigned to a section title. Heading 1–6 for the body and Heading 8–9 for annexes. | Heading 3 represents level 3. | All TRs |
| **Container section** | Structural section with child sections but no own body text. It does not produce a chunk. | “5 Example Solutions” contains 5.1, 5.2, and later sections. | All TRs |
| **Oversized section** | Section above the split threshold. Split it using the documented strategy ([P9-V04] when including table cells). | See the representative entry in Appendix A [P9-V10]. | See Appendix A. |
| **Split annex file** | Annex DOCX separate from the main report. Merge into its parent TR. | 38858-i20_Annex_B_1_B_2.docx | 38.857, 38.858, 38.859 |
| **Annex boundary detection** | Detect the start of an annex using Heading 8 or 9 style. | Heading 9 with “Annex A:” | All |

---

### 2.10 Summary by TR

| TR | Key characteristics | Implications for embeddings |
| --- | --- | --- |
| **38.760-1** | 6G radio RAN1 aspects. Has cl and rm versions. | Use the clean version. This is the only report with a redline version. |
| **38.765** | Integrated sensing and communication (ISAC). Draft. | Low token count. Study in progress in the recorded scope. |
| **38.769** | Ambient IoT. Large document. | Technical analysis and evaluation, including study evidence for TS 38.291. |
| **38.802** | NR study of early access technology | Early NR study referenced by many TRs |
| **38.808** | NR above 52.6 GHz | Many tables. High-frequency channel access. |
| **38.812** | NOMA for NR | Many images. Receiver algorithm analysis. |
| **38.824** | NR URLLC physical-layer enhancements | Low-latency, high-reliability physical-layer analysis. |
| **38.830** | NR coverage enhancement | Coverage evaluation methodology and link budget. |
| **38.838** | XR evaluation for NR | Many tables focused on simulation results. |
| **38.840** | UE power saving in NR | Power-saving methods and procedures. |
| **38.843** | AI/ML for the NR air interface. CSI, beam, and positioning analysis. | The parser statistics report token and section distributions for the selected inputs. |
| **38.855** | NR positioning support (Rel-16 foundation) | Many tables and images. |
| **38.857** | NR positioning enhancements with split annexes | Large when main text and annexes are combined. |
| **38.858** | Evolution of NR duplex operation (SBFD, with split annexes) | Largest report in the recorded scope. Annex B accounts for a large share. |
| **38.859** | Expanded and improved NR positioning with split annexes | Simulation results concentrated in the annexes. |
| **38.864** | Network energy savings for NR | Network energy-saving techniques and evaluation. |
| **38.865** | Further reduction of NR RedCap UE complexity | Complexity and power-saving analysis. |
| **38.866** | Remote interference management for NR | Analysis of atmospheric ducting. |
| **38.867** | NR network-controlled repeaters | Low token count. Repeater control techniques. |
| **38.869** | LP-WUS and LP-SS. Large document. | Low-power wake-up technology. |
| **38.875** | NR RedCap (Reduced Capability) | UE complexity reduction and coverage analysis. |
| **38.885** | NR V2X | Sidelink analysis. Many images. |
| **38.889** | NR-based access to unlicensed spectrum (NR-U) | Regulation, coexistence, and performance evaluation for NR-U. |
| **38.900** | Channel model above 6 GHz (predecessor) | Predecessor to 38.901. Channel-model study. |
| **38.901** | Channel model for 0.5–100 GHz (living TR) | Periodically updated. Adds an ISAC channel model. |

> Appendix A [P9-V11] summarizes section and chunk counts per TR. See §2.2 for split annex files and §2.7.2 for equation measurements.

## Step 3. Storage structure

---

### 3.1 Chunk unit

### 3.1.1 Default rule

| Item | Details |
| --- | --- |
| **Chunk unit** | One chunk per section by default |
| **Rationale** | TRs follow the heading-based hierarchy of the 3GPP document template. Each section is a unit of meaning. |
| **Same as Phase 7** | One section per chunk, as in Phase 7 for TSs. TRs also have a consistent heading hierarchy. |

> As with TSs, each section in the heading hierarchy is the default unit. Apply the following split rules to each section.
>

### 3.1.2 Chunking by section size

See §2.6.2 for the section size distribution. The chunking rules are as follows.

| Size | Chunking rule |
| --- | --- |
| Below 10K estimated tokens | Build one chunk per section, then apply HARD_MAX. |
| **At least 10K ([P9-V04] sections)** | **Splitting required** (see 3.1.3) |

>
>
>
> The [P9-V04] oversized sections, including table-cell text in the estimates, require splitting.
> [P9-V03] and [P9-V08] count historical output chunks. [P9-V07] counts unique sections in its run. After the 10K-estimate split, the current parser applies the encoder's actual HARD_MAX to all output chunks.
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
> Example: 38.843-6.2.1 (~11,478 tokens) splits into about six chunks, all with trSectionId "38.843-6.2.1."
>

---

### 3.2 Chunk-size limits

| Item | Value | Applies to | Notes |
| --- | --- | --- | --- |
| Minimum chunk size | See implementation settings. | Split pieces from oversized sections | Merge small pieces with neighbors (3.9.1). |
| **Split threshold** | See implementation settings. | **Estimated token count per section** | **Split at paragraph boundaries at or above this size (3.1.3).** |
| Split piece size | (See implementation settings)  | Split chunks | Target size for each piece of an oversized section |
| Overlap | (See implementation settings)  | Adjacent split chunks | Preserves context |

> **Default rule**: Start with one chunk per section (3.1.1). At or above the threshold, split on paragraph boundaries. Independently, the current implementation applies the encoder's actual HARD_MAX to every final chunk.
>
>
> **Rationale**: Keep the section context as the basic unit and split the final chunks to fit the encoder. The shared chunker and collection encoder settings define the actual size limits.
>
> **Minimum chunk rule**: Embedding a section with a heading and just one or two lines of body text alone can reduce its usefulness. The original design defers to implementation experiments to test merging those sections with their parent or retaining their search value through metadata (trSectionId and title). See 3.9.1.
>

---

### 3.3 Metadata schema

Each chunk has the following metadata.

| Field | Type | Description | Example | Use | Phase 5 KG equivalent |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | Unique chunk ID | "38.769-4.1-001" | Lookup and update | — |
| **trSectionId** | String | Unique section ID (generated in Phase-9) | "38.769-4.1" | **Identify the section** | None. The KG has no TR section nodes. |
| **trNumber** | String | TR number (KG join key) | "38.769" | **Join to the KG** | TechnicalReport.trNumber |
| **sectionNumber** | String | Section number | "4.1" | Filter and sort | — |
| **sectionTitle** | String | Section title | "Example design targets" | Display in results | — |
| **level** | Integer | Section depth (heading level) | 2 | Filter | — |
| **parentTrSectionId** | String | Parent section ID | "38.769-4" | Navigate hierarchy | — |
| **release** | String | TR release number | "Rel-19" | Filter | TechnicalReport.release |
| **status** | String | TR status | "Completed" | Filter | TechnicalReport.trStatus |
| **isAnnex** | Boolean | Whether the section is an annex | false | Filter | — |
| **sourceFile** | String | Source file name | "38769-j00.docx" | Track file origin | — |
| **chunkIndex** | Integer | Order of a split chunk | 1 | Reference | — |
| **totalChunks** | Integer | Total chunks from this section | 1 | Check whether it was split | — |
| **text** | String | Chunk body text to embed | "<section text generated locally>" | **Semantic search** | — |
| **tokenCount** | Integer | Actual encoder tokens in the final chunk. The 10K branch and distribution statistics use the len(text)//4 approximation. | 312 | Statistics and filters | — |

> **chunkId rule:** `{trSectionId}-{chunkIndex:03d}`
>
> - Unsplit: `38.769-4.1-001`
> - Split: `38.843-6.2.1-001`, `38.843-6.2.1-002`, ..., `38.843-6.2.1-006`

> **trSectionId rule:** `{trNumber}-{sectionNumber}`
>
> - Body section: `38.769-4.2.1` (sectionNumber is the heading's numeric prefix).
> - Annex section: `38.857-C.1.1` (sectionNumber is the annex letter plus a subsection number).
> - Unnumbered introduction: `38.769-Introduction` (sectionNumber is "Introduction").
> - A report with no foreword (38.869 or 38.901) has no corresponding section.

### 3.3.1 Comparison with Phase 7 metadata

| Item | Phase 7 (TS) | Phase 9 (TR) | Notes |
| --- | --- | --- | --- |
| KG join key | sectionId | trNumber | Phase 7 joins by section. Phase 9 joins by TR. |
| Section identity | sectionId (present in the KG) | trSectionId (generated locally) | No TR section nodes in Phase 5 |
| Document identity | specNumber | trNumber |  |
| Hierarchy | parentSectionId | parentTrSectionId | Same purpose, different KG mappings |
| Filters | specNumber, level | trNumber, level, release, status, isAnnex | Additional TR filters |
| Split tracking | chunkIndex + totalChunks | chunkIndex + totalChunks | Same |
| Source tracking | Unnecessary with one file per TS | sourceFile | Required to track split annex files |

> **Main difference.** Phase 7 joins directly to KG section nodes on `sectionId`. Phase 9 has no TR section nodes in the KG, so it joins to TechnicalReport nodes on `trNumber` and navigates sections via Qdrant metadata (trSectionId, parentTrSectionId, and level).
>

---

### 3.4 KG join key

| Vector database | Join key | Neo4j knowledge graph |
| --- | --- | --- |
| Chunk metadata | **trNumber** | TechnicalReport node |

```
[Vector database chunk — Qdrant]             [Neo4j KG — Phase-5]

trNumber: "38.769"           ──────→   (TechnicalReport {trNumber: "38.769"})
trSectionId: "38.769-4.1"                         │
sectionNumber: "4.1"                              ├── :impactsSpec → (Spec) via TRImpact
sectionTitle: "Example design targets"              ├── :impactsSection → (Section) via TRImpact
level: 2                                          ├── :referencesTR → (TechnicalReport ×N)
parentTrSectionId: "38.769-4"                     ├── :referencedByTR → (TechnicalReport ×M)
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

### 3.5.1 Ordinary section (not split)

Structure of a 38.769 Section 4.1 entry, shown with a synthetic title and an illustrative count of about 475 tokens:

```json
{
  "chunkId": "38.769-4.1-001",
  "trSectionId": "38.769-4.1",
  "trNumber": "38.769",
  "sectionNumber": "4.1",
  "sectionTitle": "Example design targets",
  "level": 2,
  "parentTrSectionId": "38.769-4",
  "release": "Rel-19",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "38769-j00.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<section text generated by local parsing>",
  "tokenCount": 475
}
```

### 3.5.2 Oversized section (split)

Example metadata for split section 38.843 Section 6.2.1. Values of `chunkIndex`, `totalChunks`, and `tokenCount` are illustrative. Appendix A [P9-V10] summarizes the largest section in a separate measurement.

```json
{
  "chunkId": "38.843-6.2.1-003",
  "trSectionId": "38.843-6.2.1",
  "trNumber": "38.843",
  "sectionNumber": "6.2.1",
  "sectionTitle": "Example evaluation method",
  "level": 3,
  "parentTrSectionId": "38.843-6.2",
  "release": "Rel-18",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "38843-j00.docx",
  "chunkIndex": 3,
  "totalChunks": 6,
  "text": "...",
  "tokenCount": 475
}
```

### 3.5.3 Section in a split annex

Example based on 38.858 Annex B.1, from the split file 38858-i20_Annex_B_1_B_2.docx:

```json
{
  "chunkId": "38.858-B.1-001",
  "trSectionId": "38.858-B.1",
  "trNumber": "38.858",
  "sectionNumber": "B.1",
  "sectionTitle": "Example annex results",
  "level": 2,
  "parentTrSectionId": "38.858-B",
  "release": "Rel-18",
  "status": "Completed",
  "isAnnex": true,
  "sourceFile": "38858-i20_Annex_B_1_B_2.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "...",
  "tokenCount": 475
}
```

### 3.5.4 Introduction section (no section number)

Example metadata structure for the 38.769 introduction:

```json
{
  "chunkId": "38.769-Introduction-001",
  "trSectionId": "38.769-Introduction",
  "trNumber": "38.769",
  "sectionNumber": "Introduction",
  "sectionTitle": "Introduction",
  "level": 1,
  "parentTrSectionId": null,
  "release": "Rel-19",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "38769-j00.docx",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<section text generated by local parsing>",
  "tokenCount": 475
}
```

---

### 3.6 Parsed output structure

**Storage.** Each TR number has a directory containing its chunk JSON. This is the only file the loader reads.

| File | Content |
| --- | --- |
| `chunks.json` | Chunk text and metadata grouped by section |

The pipeline keeps table text, captions, and equation text in chunk bodies. It does not emit separate table, figure, or equation files for rendering.

> Phase-7 organizes files by TS number and Phase-9 by TR number. Both retain working-group directories.
>
>
> Sections from split annexes are chunked with sections from their parent TR into the parent's `chunks.json`. For example, sections from `38858-i20_Annex B.1_B.2.docx` go into the 38.858 `chunks.json`.
>

---

### 3.7 Estimated chunk counts

| Category | Sections | No split needed | Oversized (split) | Estimated total chunks |
| --- | --- | --- | --- | --- |
| Main text | Unique section count in parser statistics | Sections within both the split threshold and HARD_MAX | Sections that are split | Sum after splitting by section |
| Split annexes | Count separately | Most sections | 0 (estimate) | Separate estimate |

> The [P9-V04] oversized sections add chunks based on the target size of split pieces. Examples in the historical estimate include 38.843-6.2.1 at ~11.5K and 38.858-7.3.1.1.2.1 at ~10.8K. Measure the total additional chunks during implementation.
>
>
> See Phase-7 Appendix A [P7-V05] for TS chunk counts and [P9-V11] here for TR section and chunk counts.
>

---

### 3.8 Qdrant collection design

| Item | Value | Notes |
| --- | --- | --- |
| Collection name | See implementation settings. | Separate from the Phase-6 TDoc and Phase-7 TS collections. Phase-11 [P11-V04] lists the collection names. |
| Vector dimension | Determined by the embedding model | Implementation |
| Distance function | Cosine | Default for semantic similarity |
| Indexed points | Measure during implementation. | The original design anticipated more points than Phase-7 [P7-V05]. |
| Payload indexes (Keyword) | trNumber, sectionNumber, parentTrSectionId, trSectionId, release, status, sourceFile | String filters |
| Payload index (Integer) | level | Integer range filter |
| Payload index (Bool) | isAnnex | Boolean filter |

> The Phase-9 payload indexes add `release`, `status`, and `isAnnex` to those in Phase-7. This supports the Step-1 Scenario 3 status and release filters and the annex filter.
>

---

### 3.9 Design decisions

### 3.9.1 Default to one chunk per section

| Item | Details |
| --- | --- |
| **Decision** | Use one chunk per section by default. |
| **Rationale** | TRs, like TSs, have a consistent heading structure in which a section forms a unit of meaning. |
| **Trade-off** | A section smaller than the minimum chunk size can produce a less useful embedding. See Appendix A [P9-V09] for the size distribution. |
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
| **Storage** | Repeat the same release and status in each chunk for a TR so that Qdrant can filter on the fields directly. |
| **Data source** | Map `targetRelease` and `trStatus` from the Phase-5 `tr_metadata.json` to chunk `release` and `status`. |

### 3.9.4 Use one Qdrant collection

| Item | Details |
| --- | --- |
| **Decision** | Store all TRs in one collection. |
| **Rationale** | The anticipated number of chunks fits one collection. Splitting by TR adds operational complexity. |
| **Update scope** | Select records to update by TR metadata or chunk ID. For full replacements, use the loader's generation swap procedure. |
| **Alternative** | Reconsider one collection per TR if the collection grows. |

### 3.9.5 Include sourceFile

| Item | Details |
| --- | --- |
| **Decision** | Include sourceFile (the source file name) in each chunk’s metadata. |
| **Rationale** | Identify which file each chunk came from. A TR with split annexes (§2.2) draws chunks from both its body and multiple annex files. |
| **Difference from Phase-7** | Phase-7 has one file per TS and does not need sourceFile. Phase-9 needs it to track split annexes. |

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
| 1-1 | "beam management AI/ML" | Subsections of 38.843-5.2 | Recall@10 |
| 1-2 | "energy harvesting for ambient IoT" | Subsections of 38.769-5 (device architectures) | Recall@10 |
| 1-3 | "positioning accuracy evaluation" | Subsections of 38.857-8 or 38.855-6 | Recall@10 |
| 1-4 | "sidelink resource allocation" | Subsections of 38.885-6 | Recall@10 |
| 1-5 | "channel model path loss" | Subsections of 38.901-7.4 | Recall@10 |
| 1-6 | "low power wake-up signal" | Subsections of 38.869-5 or 38.869-6 | Recall@10 |

### Scenario 2. Search by TR number and keyword (vector with metadata filter)

| # | Test question | Filter | Expected section | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "CSI feedback" | trNumber=38.843 | Subsections of 38.843-5.1 | Recall@5 |
| 2-2 | "coverage evaluation" | trNumber=38.864 | Subsections of 38.864-5 or 38.864-6 | Recall@5 |
| 2-3 | "coexistence" | trNumber=38.769 | Subsections of 38.769-6.6 | Recall@5 |
| 2-4 | "UE complexity reduction" | trNumber=38.875 | Subsections of 38.875-7 | Recall@5 |

### Scenario 3. Search by status or release and keyword (vector with metadata filter)

> Use the Phase 5 KG TechnicalReport node values for release and status. Adjust the specific release values below after the Phase 5 data is settled, if needed.
>

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 3-1 | "MIMO" | release=(38.808's release) | Return only sections from TRs for that release. Rank 38.808 high. | Filter accuracy |
| 3-2 | "positioning" | release=(38.857's release) | Return only sections from TRs for that release. Rank 38.857 high. | Filter accuracy |
| 3-3 | "channel model" | status=Completed | Return only completed TRs. | Filter accuracy |

### Scenario 4. Search by TR-to-TS impact (KG to vector)

> Dependency: run after connecting the Phase 5 Neo4j instance.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 4-1 | Follow 38.769 → TRImpact → impactsSpec (38.291) in the KG, then search relevant 38.769 sections. | Return 38.769 text about 38.291. | Relevance |
| 4-2 | Follow 38.843 → TRImpact → impactsSection in the KG, then search relevant 38.843 sections. | Return 38.843 text about TS impacts. | Relevance |

### Scenario 5. Search by references between TRs (KG to vector)

> Dependency: run after connecting the Phase 5 Neo4j instance.
>
>
> Phase 5 Appendix A.3 referencesTR/referencedByTR data may not have been loaded yet.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 5-1 | Follow referencedByTR from 38.802 in the KG, then search the TRs that cite it. | Return relevant sections from the citing TRs. | Relevance |
| 5-2 | Follow referencesTR from 38.843 in the KG, then retrieve the cited TR text. | Return the cited TR text. | Relevance |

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
| 7-1 | "빔 관리" (Korean) | Subsections of 38.843-5.2 (beam management) | Recall@10 |
| 7-2 | "전력 소모 절감" (Korean) | Relevant sections of 38.869 or 38.875 | Recall@10 |
| 7-3 | "how to improve positioning accuracy in indoor environments" | Relevant sections of 38.857 or 38.855 | Recall@10 |
| 7-4 | "evaluation of sidelink performance for V2X" | Subsections of 38.885-6 | Recall@10 |

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | trNumber="38.843" | "evaluation" | Return 38.843 sections only. | 100% filter accuracy |
| F-2 | release="Rel-17" | "positioning" | Return only sections from Rel-17 TRs. | 100% filter accuracy |
| F-3 | isAnnex=true | "simulation" | Return only annex sections. | 100% filter accuracy |
| F-4 | level=1 | "conclusions" | Return only level 1 sections. | 100% filter accuracy |

---

### 4.5 Edge cases

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Nonexistent keyword "xyzabc123" | No results or very low similarity | Similarity < 0.3 |
| E-2 | Very common keyword "the UE shall" | Many sections (noise) | Check the level of noise. |
| E-3 | TR number alone ("38.843") | Check whether it returns relevant sections. | Search behavior |
| E-4 | Long question: "What are the evaluation results for AI/ML-based CSI feedback enhancement compared to traditional codebook approaches?" | Return subsections of 38.843-6.2. | Recall@10 |
| E-5 | Search split chunks of an oversized section with "evaluation methodology KPIs." | Return relevant chunks from 38.843-6.2.1. | Verify chunkIndex. |
| E-6 | Search split annexes with "simulation results Annex B." | Return annex sections of 38.858 or 38.859. | Verify isAnnex=true. |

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
- Test cases: see §4.10 (Scenarios 1–7 plus F, E, K, and LLM).
- Pass: X (X%)
- Fail: X (X%)

[Results by metric]

| Metric            | Target | Actual | Status |
|-----------------|--------|--------|------|
| Precision@5     |        | ?%     | ?    |
| Recall@10       |        | ?%     | ?    |
| Metadata accuracy | 100%   | ?%     | ?      |
| KG join accuracy  | 100%   | ?%     | ?      |
| Filter accuracy   | 100%   | ?%     | ?      |

[Results by scenario]
See §4.10 for scenario test listings.

| Scenario                        | Pass | Fail | Pass rate |
|--------------------------|------|------|--------|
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
| **Hardware and software engineers** | Find technical details from study results. | “How does an Ambient IoT device harvest energy?” |
| **Standards engineers** | See how study results affected a TS. | “Which AI/ML results in 38.843 appeared in technical specifications?” |
| **Strategy and planning** | Understand study trends by technical area. | “What were the Rel-18 positioning study conclusions?” |
| **IP and patent specialists** | Find evidence of a technical contribution or its study background. | “What did the evaluation report about LP-WUS receiver performance?” |

### 4.9.3 Evaluation criteria

| Criterion | Description | Importance |
| --- | --- | --- |
| **Accuracy** | Matches the key points of the reference answer | Required |
| **Completeness** | Covers all major points | Required |
| **Source citation** | Cites the correct trSectionId | Required |
| **Readability** | Clearly structured and written | Recommended |
| **Grounding** | Every generated statement is supported by the TR text | Required |

### 4.9.4 Test cases

| ID | Persona | Scenario | Question | Expected source section | What to verify in the selected version |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | “What is the receiver architecture for Ambient IoT Device 1?” | Subsections of 38.769-5.1 | Verify the power budget and energy harvesting description against the selected version. |
| LLM-002 | HW/SW | 1 | “What methodology evaluates AI/ML CSI feedback enhancement?” | Subsections of 38.843-6.2 | Check evaluation assumptions and KPIs against the selected version. |
| LLM-003 | IP and patents | 1 | “What is the method for NR positioning integrity?” | Subsections of 38.857-9.4 | Identify the positioning integrity error categories in the selected version. |
| LLM-004 | Strategy and planning | 3 | “Summarize the positioning conclusions of completed Rel-17 TRs.” | 38.857-11 or 38.855-8 | Check the conclusions for Rel-17 positioning against the selected version. |
| LLM-005 | HW/SW | 7 | "전력 소모 절감 방법을 설명해줘" (Korean) | Relevant sections of 38.869 or 38.875 | Verify any LP-WUS or RedCap UE claims against the selected version. |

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

### 4.10 Test categories

See §4.3–§4.9 for individual tests.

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

> Stage 1 (Phase-9 alone): Scenarios 1, 2, 3, and 7, plus F and E. Run these first. Unlike Phase-7, Scenario 3 does not require the KG.
>
>
> Stage 2 (Phase-5 required): K, the KG join integrity checks.
>
> Stage 3 (Phase-5 required): Scenarios 4 and 5.
>
> Stage 4 (Phases 6 and 7 required): Scenario 6.
>
> Stage 5 (LLM answers): LLM answer quality.
>
> Stage 6: compile validation results into a report.
>

---

### 4.11 Design decisions

### 4.11.1 Split validation into stages

| Item | Details |
| --- | --- |
| **Decision** | Run six validation stages in dependency order. |
| **Rationale** | Phase-9 alone can run the first 27 tests in Stage 1. This checks core functions ahead of KG and cross-collection integration. |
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
| **Decision** | Expand the two TDoc–TS tests in Phase-7 Scenario 5 to three in Phase-9: TDoc to TR, TS to TR, and TR to TS. |
| **Rationale** | Phase 9 can search across both Phase 6 (TDoc) and Phase 7 (TS) collections, so all three directions are tested. |

## Appendix A. Phase 9 baseline

> This table records the historical design baseline.
Record changes to these baseline figures in this table.
If implementation measurements differ, keep those measurements separate from this design baseline.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P9-V01 | Main-body heading count | 2,829 | §2.5. Sum of headings across 25 main-body DOCX files. Parsing baseline. |
| P9-V02 | Void sections | 4 | §2.5. From main-body files. Check that these sections are excluded. |
| P9-V03 | Chunked body count | 2,967 | Parser output and Qdrant points: 2,967 on remeasurement after the Phase-11 incremental update, compared with 2,634 previously. |
| P9-V04 | Oversized sections (10K+) | 18 | §3.1. Includes table-cell text. These sections require splitting. The earlier count was 17. The remeasurement found 18 in both the P9-V09 distribution and P9-V10 inventory. |
| P9-V05 | TRs selected for body parsing | 26 | 38.742, 38.760-1, 38.765, 38.769, 38.802, 38.808, 38.812, 38.824, 38.830, 38.838, 38.840, 38.843, 38.855, 38.857, 38.858, 38.859, 38.864, 38.865, 38.866, 38.867, 38.869, 38.875, 38.885, 38.889, 38.900, 38.901 |
| P9-V06 | Container sections | 566 | Excluded from chunking. Sum from parse_summary. |
| P9-V07 | Selected body sections | 2,422 | Remeasured with distinct trSectionId through a Qdrant facet. [P9-V03] = 2,967, comprising 2,422 body sections and 545 additional HARD_MAX split chunks. The largest count of splits was 77 for 38.858-B.2.1.1.1. The earlier run had 2,428 sections when P9-V03 was 2,634. The remeasurement recorded 801 isAnnex=true and 2,166 isAnnex=false. |
| P9-V08 | Total body chunks | 2,967 | Remeasured from Qdrant points_count. [P9-V07] gives 2,422 sections with 545 additional HARD_MAX split chunks. The previously recorded chunk total was 2,681. |
| P9-V09 | Section token distribution | Seven buckets | Measured on the earlier [P9-V07] set of 2,428 sections: 0–100=441 (18.2%), 100–500=979 (40.3%), 500–1K=437 (18.0%), 1K–2K=278 (11.4%), 2K–5K=218 (9.0%), 5K–10K=57 (2.3%), and 10K+=18 (0.7%). Separately counted containers [P9-V06]=566. |
| P9-V10 | Oversized section inventory (10K+) | 18 | Measured with table-cell text. The largest section, 38.858-B.2.1.1.1, has 154,425 tokens. Many of these sections are from 38.858, 38.859, and 38.769. |
| P9-V11 | Sections and chunks by TR | 26 TRs | Largest: 38.858 (296 sections and 387 chunks), 38.838 (228/232), 38.857 (200/207), 38.769 (180/247), and 38.859 (160/219). Smallest: 38.765 (17/17), 38.760-1 (20/20), and 38.867 (20/20). See §3.3 of the comparison document for the full list. |
