> Implementation and measurement status: This design and Appendix A preserve the original build criteria. The current parser splits chunks at the actual encoder limit even below the estimated 10K tokens. An earlier check recorded ID and body differences among 2,573 latest chunks on disk, 2,504 latest and 2,604 historical release points in Qdrant, zero direct matches to Phase 3 release-aware section IDs, and 37/42 passing local CQs. The 2026-06-11 run in `cq_search_results.json` passed 42/42. Keep each run's inputs and search conditions separate. For search CQ and answer generation validation scope, see the [current guide](../README.md) and [validation procedure](../step3_validation.md).

# Phase-7: Build the TS Vector Database

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-7/design-spec/tdoc_vectordb_specs(TS).md)

## Step 0. Background

### 0.1 Problem statement

| Phase | Stored content | Limitation |
| --- | --- | --- |
| Phase-3 | TS section structure, table and figure metadata, reference relationships | Cannot search section **body text** |
| Phase 6 | Semantic search of TDoc text | Does not search TS text |
| **Phase-7** | **Semantic search over TS section body text** | - |

> Phase-3, the TS ontology, stores **structural information** such as section IDs, titles, hierarchy, and references. It does not store the body text that describes procedures, parameters, or the context around ASN.1.
>

> Phase-7 stores this body text in the vector database so it can be searched by meaning.
>

### 0.2 What this phase adds

| Existing capability | Capability added by Phase-7 |
| --- | --- |
| Find a section by title or number (Phase-3) | Search section **body text** semantically (Phase-7 alone) |
| Follow references between TS documents (Phase-3) | Read **the referenced section's contents** (Phase-3 and Phase-7) |
| Locate a section by ID (Phase-3) | Find **related sections automatically** from technical keywords (Phase-7 alone) |
| - | Search RRC procedure descriptions for **protocol behavior** (Phase 7 only) |

### 0.3 Architecture

```
┌──────────────────────────────────────────────────────┐
│                      User question                     │
└──────────────────────────────────────────────────────┘
                          │
                          ▼
┌──────────────────────────────────────────────────────┐
│                LlamaIndex (Orchestrator)               │
└──────────────────────────────────────────────────────┘
                          │
                          ├──────────────┬───────────────┐
                          ▼               ▼               ▼
┌────────────────┐ ┌────────────────┐ ┌────────────────┐
│   Neo4j        │ │   Qdrant       │ │   Qdrant       │
│  (Phase-1~5)   │ │  (Phase-6)     │ │  (Phase-7)      │
│                │ │                │ │                │
│ TDoc meta. (1) │ │ TDoc body text │ │ TS body text   │
│ Resolution (2) │ │ Semantic search│ │ Semantic search│
│ TS (3)         │ │                │ │                │
│ CR ext. (4)    │ │ Join key:      │ │ Join key:      │
│ TR (5)         │ │ tdocNumber     │ │ sectionId      │
└────────────────┘ └────────────────┘ └────────────────┘
         │                  :                  │
         │                  :  Cross-corpus search │
         │                  :  (optional)          │
         └───── Join on sectionId ─────────────────┘
```

### 0.4 Prerequisites

> This vector database extends the Phase 1–5 knowledge graph.
>
> - Link to the Phase-3 section structure using the **sectionId** key.
> - Use the Phase-3 TSTable and TSFigure metadata.
> - Follow graph edges to parent and child sections and referenced sections.
> - Basic semantic search works without graph data.

### 0.5 Dependencies

| Dependency | Required? | Purpose |
| --- | --- | --- |
| Phase-3 TS ontology | Required at design time | Defines the sectionId scheme, hierarchy, and references |
| Phase-3 Neo4j instance | Optional at runtime | Traverses hierarchies and references in hybrid search. Basic semantic search can run without it. |
| Phase-1 TDoc metadata | Optional | Searches the link from a CR to a TS section |
| Phase-2 resolution | Optional | Searches the path from a resolution through a CR to a TS section |
| Phase-4 to Phase-5 | None | No direct dependency |
| Phase-6 TDoc vector database | Optional | Semantic search across TDoc and TS |

### 0.6 Relation to Phase 6

Phase-7 uses Qdrant like Phase-6, but indexes a different kind of document.
| Item | Phase-6 (TDoc vector database) | Phase-7 (TS vector database) |
| --- | --- | --- |
| Input documents | TDoc DOCX (Phase 1 [P1-V01]) | TS DOCX (see §2.1) |
| Document type | Less structured company contributions | Structured official 3GPP specifications |
| Document structure | Varies by document | Strict hierarchy (Heading 1–7, plus Heading 8 for annexes) |
| KG join key | tdocNumber | sectionId |
| Chunk unit | Section or full document | Section (fixed) |
| Metadata | Meeting, company, release, document type | TS number, section number, level, title |
| VDB scope | Full scope: Phase 6 [P6-V01] | Full scope: §2.1 list, ~1,516,000 tokens |
| PoC scope | RAN2#130 (Phase 6 [P6-V02]) | None: the full §2.1 scope is small enough |
| Qdrant collection | Phase 6 TDoc VDB | Phase 7 TS Section VDB (separate collection) |
| **RAN2-specific** | CR share (see Phase 6) | **Exclude ASN.1 definition sections from the main collection** (38.331; see [P7-V10]) |

> Phase 7 does not need separate PoC coverage. All TS documents in §2.1 can be processed together. See §2.4.1 for the token-count snapshot.
>

### 0.7 RAN2 Phase 7 data characteristics

| Item | RAN2 Phase 7 |
| --- | --- |
| TS scope | Protocol layer series |
| Total sections | [P7-V01] |
| Heading depth | 1–7 (Heading 8 = Annex) |
| ASN.1 | [P7-V10] sections **excluded from the main collection** |
| Equations (OMML and embedded objects) | 683 equations across 8 of 14 TS documents, including 505 in 38.314 (§2.6.4) |
| Document subject | Protocol layers (MAC/RLC/PDCP/RRC) |
| Qdrant collection | Phase 7 TS Section VDB (see Appendix A) |

---

### 1. Terminology

Phase-7 uses two groups of terms.

### Existing terms defined by the Phase-3 ontology

| Term | Definition | Phase-3 reference |
| --- | --- | --- |
| **TS** | Technical Specification, an official 3GPP specification document | Spec class |
| **Section** | A unit of the TS hierarchy, synonymous with “Clause” | Section class |
| **sectionId** | Unique section identifier in the format `{specNumber}-{sectionNumber}` | Section.sectionId |
| **TSTable** | A table in a TS | TSTable class |
| **TSFigure** | A figure in a TS | TSFigure class |
| **Void section** | A deleted section whose number is retained. It has no body text. | Section.isVoid |

### Terms introduced in Phase-7

| Term | Definition | Example |
| --- | --- | --- |
| Chunk | A searchable part of a document | One section typically produces one chunk |
| Embedding | Vector representation of text | |
| Semantic search | Search by similarity of meaning | Find “handover procedure” by querying the same concept |
| Hybrid search | KG and vector search together. In this design, “hybrid” means graph traversal in Neo4j plus semantic search in Qdrant, not dense plus sparse vector search. | Traverse the section hierarchy in the KG, then retrieve body text from the vector database |
| **ASN.1 definition section** | Heading in 38.331 for an ASN.1 message or IE definition. Starts with an en dash (`–`) and has PL-style body text | `– RRCReconfiguration`, `– MIMO-ParametersPerBand` |

> Step 2 (data sources) defines parsing terms in more detail, including TH/TF styles, container sections, and oversized sections.
>

---

### 2. Overview

| Item | Description |
| --- | --- |
| Main objective | Semantic search over TS section body text and natural-language answer generation |
| Intended users | Hardware and software engineers, standards engineers, strategy and planning teams, and IP specialists |
| Existing components | Neo4j (TS structure in Phase-3), Qdrant (TDoc body text in Phase-6) |
| New component | Qdrant (TS section body text) |
| Data source | TS DOCX (37.324, 38.300, 38.304–306, 38.314, 38.321–323, 38.331, 38.340, 38.351, 38.355, 38.391) |
| Scope | All TS documents above (no separate PoC needed) |

---

### 3. Design steps

| Step | Name | Key question | Output |
| --- | --- | --- | --- |
| Step 0 | Background | Why is this needed? | Problem definition, architecture, dependencies |
| Step 1 | Objectives and scope | What do we search? | Retrieval scenarios and what is included or excluded |
| Step 2 | Data sources | How are the documents structured? | Document structure analysis and special element handling |
| Step 3 | Storage structure | How do we store it? | Chunk units, metadata, and KG join keys |
| Step 4 | Validation | How do we verify it works? | Test scenarios and success criteria |

---

### 4. Out of scope

| Out of scope | Reason |
| --- | --- |
| Embedding model selection | Decided during implementation |
| Qdrant settings and index configuration | Decided during implementation |
| Chunking algorithm code | Written during implementation |
| Performance optimization (latency, throughput) | After implementation |
| TS version management | Increases complexity. A possible future extension. |
| Semantic search over ASN.1 source text | Embedding quality is very poor. Search ASN.1 definition names in the Phase-3 graph database. |
| TS outside RAN2 (36.xxx and others) | Outside this scope |

---

## Step 1. Objectives and scope

---

### 1.1 Objective

| Item | Description |
| --- | --- |
| Main objective | Semantic search over TS section body text and natural-language answer generation |
| Intended users | Hardware and software engineers, standards engineers, strategy and planning teams, and IP specialists |
| **Scope** | **All TS documents in §2.1** |
| Target version | One version (the latest) |
| PoC scope | None (the entire §2.1 scope fits a PoC) |

### 1.2 User needs

| User | Main need | Example question |
| --- | --- | --- |
| **HW/SW engineer** | Find details of protocol procedures and behavior in TS text | "RRC Reconfiguration 절차에서 SCG 설정 단계는?" (What is the SCG setup step in RRC Reconfiguration?) |
| **Standards engineers** | Check the relationship between TS body text and TDoc proposals | “Which TDoc proposals are related to this section?” |
| **Strategy or planning** | Determine how a technical area is specified | "핸드오버 관련 규격 전체 보여줘" (Show all handover specifications) |
| **IP or patents** | Locate TS clauses relevant to patent claims | "DRX 타이머 관련 구체적 동작 절차는?" (What are the specific DRX timer procedures?) |

---

### 1.3 Search scenarios

### Scenario 1. Search TS body text by technical keyword

| Item | Description |
| --- | --- |
| **Description** | Find TS section body text relevant to a technical keyword |
| **Users** | All users |
| **Search method** | Vector search alone |
| **KG dependency** | None |

| Example question | Expected result |
| --- | --- |
| "RRC connection establishment" | Return descendants of 38.331-5.3.3 |
| "MAC random access procedure" | Return descendants of 38.321-5.1 |
| "RLC AM mode operation" | Return descendants of 38.322-5.2.3 |
| "DRX operation timer" | Return descendants of 38.321-5.7 |
| "measurement configuration" | Return descendants of 38.331-5.5 |

### Scenario 2: Combine the TS number with technical keywords

| Item | Description |
| --- | --- |
| **Description** | Search for a technical keyword within a specific TS |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | Vector search and metadata filters |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "handover" | specNumber=38.331 | Return descendants of 38.331-5.3.5.4 |
| "scheduling request" | specNumber=38.321 | Return descendants of 38.321-5.4.4 |
| "positioning protocol" | specNumber=38.305 | Return related sections of 38.305 |
| "QoS flow" | specNumber=38.323 | Return descendants of 38.323-5.8 |

### Scenario 3: Navigate the section hierarchy and search text

| Item | Description |
| --- | --- |
| **Description** | Navigate the section hierarchy in the graph database, then retrieve the relevant section body text |
| **Users** | Hardware and software engineers, strategy and planning |
| **Search method** | KG → vector search |
| **KG dependency** | Required (Phase-3 hasSubSection and parentSection relationships) |

| Example question | Expected result |
| --- | --- |
| "38.331 Section 5.3의 하위 섹션 중 connection 관련 내용" (Content on connections in 38.331 §5.3 subsections) | List descendants of 5.3 in the KG and retrieve their text from the vector store |
| "38.321 Section 5의 구조와 각 하위 섹션 내용 요약" (Structure of 38.321 §5 and summary of each subsection) | Read the hierarchy from the KG, retrieve each section's text from the vector store, then have the LLM summarize it |

### Scenario 4: Search across specifications using citations

| Item | Description |
| --- | --- |
| **Description** | Retrieve body text for the sections that reference or are referenced by a given section |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | KG → vector search |
| **KG dependency** | Required (Phase-3 referencesSection and referencedBySection relationships) |

| Example question | Expected result |
| --- | --- |
| "38.331-5.3.5.3이 참조하는 38.321 Section들의 내용" (Text of the 38.321 sections referenced by 38.331-5.3.5.3) | Find references in the KG and return referenced section text from the vector store |
| "38.300-4.2.2를 참조하는 모든 Section 내용 요약" (Summarize all sections citing 38.300-4.2.2) | Find incoming references in the KG, retrieve text from the vector store, then have the LLM summarize it |

### Scenario 5. Semantic search across TDoc and TS databases

| Item | Description |
| --- | --- |
| **Description** | Find TS sections similar to a TDoc proposal or search the other way around |
| **Users** | Standards engineers and IP specialists |
| **Search method** | Vector ↔ vector (Phase-6 ↔ Phase-7) |
| **KG dependency** | None. Uses embedding similarity, but requires the Phase-6 Qdrant instance. |

| Example question | Expected result |
| --- | --- |
| "Which TS sections reflect this TDoc proposal?" | Embed the TDoc body text and search the Phase-7 Qdrant collection for similar sections |
| "38.331-5.3.5.3 관련 Tdoc 제안들" (TDoc proposals related to 38.331-5.3.5.3) | Embed the TS section body and search the Phase 6 Qdrant collection for similar TDocs |

> Scenario 5 requires Phase-6 and Phase-7 to use the same embedding model and compatible vector spaces.
>

### Scenario 6. Retrieve the TS sections changed by a CR

| Item | Description |
| --- | --- |
| **Description** | Retrieve the actual body text of the sections changed by a CR |
| **Users** | Standards engineers and IP specialists |
| **Search method** | KG → vector search |
| **KG dependency** | Required (Phase-1 CR.modifies → Spec and Phase-3 Spec → Section) |

| Example question | Expected result |
| --- | --- |
| "What is the current content of the section this CR revised?" | In the KG, follow CR → Spec, parse clausesAffected, and identify the section. Then retrieve the body text from the vector database. |
| "38.331을 수정한 최근 CR들이 변경한 Section 내용" (Sections changed by recent CRs for 38.331) | In the KG, follow Spec ← CR list → Section and retrieve bodies from the vector store |

> Scenario 6 limitations:
> - Only CRs with clausesAffected can link at section level.
> - Other CRs link to the specification without identifying a section (CR → Spec).
>

### Scenario 7. Semantic search with similar meanings

| Item | Description |
| --- | --- |
| **Description** | Search by meaning or across languages without matching exact terminology |
| **Users** | All users |
| **Search method** | Vector search alone |
| **KG dependency** | None |

| Example question | Expected result |
| --- | --- |
| "핸드오버 절차" (Korean for "handover procedure") | Return sections on handover and mobility |
| "불연속 수신" (Korean for "discontinuous reception") | Return sections on DRX |
| "how UE establishes connection after power on" | Return sections on RRC connection establishment |
| "bearer setup during handover" | Return sections on 38.331 RRC Reconfiguration and bearer setup |

> Semantic search quality depends on how well the embedding model covers multiple languages and technical terminology. Model selection is an implementation decision.
>

---

### 1.4 Scenario summary

| Scenario | Search method | KG dependency | Phase-6 dependency | Priority |
| --- | --- | --- | --- | --- |
| 1. Technical keyword | Vector only | None | None | High |
| 2. TS plus keyword | Vector search and metadata filters | None | None | High |
| 3. Section hierarchy plus body text | KG → vector search | Phase-3 required | None | High |
| 4. References across TS documents | KG → vector search | Phase-3 required | None | Medium |
| 5. TDoc ↔ TS | Vector ↔ vector | None | Phase-6 required | Low |
| 6. TS changes from a CR | KG → vector search | Phase-1 and Phase-3 required | None | Medium |
| 7. Semantic search | Vector search alone | None | None | High |

---

### 1.5 Included and excluded content

### Include

| Item | Description | Notes |
| --- | --- | --- |
| Section body text | Procedures, parameters, behavior descriptions, and more | Primary search material |
| Text inside tables | Text in each table cell | Included in the chunk for its section |
| Table and figure captions | "Table 5.1.3.2-1: ...", "Figure 4.3.1-1: ..." | Included in the chunk for its section |
| Equations | Linearized equations and their explanatory context | Included in paragraphs in source order (§2.6.4) |
| Annex content | Annex sections with body text | Heading 8 is level 1 (annex title) |

### Exclude

| Item | Reason | Count or notes |
| --- | --- | --- |
| **ASN.1 definition sections** | PL-style code performs poorly as a general text embedding. Find definition names in Phase 3 | [P7-V10] total (see Appendix A for distribution by spec and PL paragraph counts) |
| Binary images and figures | The text extractor does not process binary content | Captions are included |
| Foreword | Common boilerplate across TS documents | One per TS |
| Change History table | Version history adds search noise | One table per TS |
| References section (Section 2) | The list of TS references adds search noise | References in body text are included |
| Void section | No text | [P7-V02]. Only the title exists in the Phase 3 graph database |

> **RAN2-specific main-collection exclusion**: [P7-V10] ASN.1 definition sections are in a new exclusion category absent in RAN1. They constitute about half of 38.331 and 38.355 (see Appendix A for shares by spec).
>

---

### 1.6 KG integration patterns

| Pattern | Description | Example | Scenarios |
| --- | --- | --- | --- |
| **Vector only** | Semantic search without the KG | Query "RRC setup" and return relevant sections | 1, 2, 7 |
| **Vector search → KG** | Add structure from the KG after semantic search | Find a section, then retrieve its hierarchy path and related tables and figures | 1, 2, 7 (result enrichment) |
| **KG → vector search** | Use the KG to identify sections first, then retrieve their body text | Find subsections of Section 5.3 and retrieve their body text | 3, 4, 6 |
| **Vector ↔ vector** | Search across the Phase-6 and Phase-7 Qdrant collections | Find TS sections similar to a TDoc proposal | 5 |

---

### 1.7 How these scenarios relate to Phase-6 retrieval

| Phase-6 scenario | Phase-7 counterpart | Notes |
| --- | --- | --- |
| Technical keywords → TDoc | Scenario 1. Technical keywords → TS sections | Search both databases using the same keywords |
| Company plus technology → TDoc | No direct counterpart | TS documents do not carry company metadata |
| Resolution → original TDoc | Scenario 6. CR → TS section body text | Extend the path from resolution through CR to TS section |
| Specification clause → TDoc | Scenario 3. Retrieve the body text of a specification clause | Phase-6 finds TDocs that mention a clause. Phase-7 retrieves the clause itself. |
| Semantic search → TDoc | Scenario 7. Semantic search → TS sections | Same approach |

---

### 1.8 Design decisions

### 1.8.1 Handling ASN.1 definition sections

**Policy**:

| Item | Description |
| --- | --- |
| **Decision** | Load ASN.1 IE definitions into a **dedicated ASN.1 collection**. Keep only sectionTitle, level and parent metadata of ASN.1 headings in the main collection |
| **Rationale** | If a natural language query names an IE, searching the ASN.1 collection first is more precise. Hybrid retrieval with sparse BM25 can help compensate for embedding limitations |
| **Extraction unit** | Per IE name (SEQUENCE, CHOICE, ENUMERATED, INTEGER and other definitions). See [P7-V10] for eligible specs and IE counts |
| **Chunk format** | `chunkId="{specNumber}-asn1-{IE_NAME}-{idx}"`, `sectionTitle="{IE_NAME} IE"`, `text=ASN.1 SEQUENCE { ... } body`, `payload.asn1={ieName, ieKind}` |
| **Search modes** | For RAG, search the main and ASN.1 collections and merge by score, or prioritize ASN.1 when an IE name pattern is detected |
| **Validation** | Verify loading into the dedicated ASN.1 collection through the separate operations validation procedure |

> See the operations documentation for policy revisions, comparisons, exact IE counts and changes in PoC scores. Separate collection loading results: ASN.1 IE bodies [P7-V13] (`ran2_ts_asn1_chunks`), IE field descriptions [P7-V14] (`ran2_ts_ie_descriptions`, 100% coverage of 38.331 and 38.355), and capability rows [P7-V15] (`ran2_ts_capabilities`, 38.306 row granularity).

### 1.8.2 Priority for Scenario 5 (cross-database search)

| Item | Description |
| --- | --- |
| **Decision** | Assign low priority |
| **Rationale** | This scenario needs the same embedding model as Phase-6 and cannot be validated until Phase-6 is implemented. |
| **Alternative** | Validate it separately as an integrated Phase-6 and Phase-7 scenario after Phase-7 is complete. |

### 1.8.3 Why scenarios 1 and 7 are separate

| Item | Description |
| --- | --- |
| **Decision** | Treat technical keyword search (1) and semantic search (7) as separate scenarios. |
| **Rationale** | Scenario 1 matches exact or similar English technical terms. Scenario 7 depends more on the model for multilingual input, nonstandard phrasing, and natural-language requests. |
| **Trade-off** | Both use the same vector retrieval technique but have different test success criteria. |

### 1.8.4 Container section exclusions

| Item | Description |
| --- | --- |
| **Decision** | Do not make separate chunks for container sections without their own body text. |
| **Rationale** | A title with no body text produces a poor embedding. The structure remains available in the Phase-3 graph database. |
| **Trade-off** | Searching for a container title yields its subsections instead of a direct hit. |
| **Analysis** | Step 2 defines how to identify and count container sections. |

---

## Step 2. Data sources

---

### 2.1 Target documents

| Item | Description |
| --- | --- |
| Scope | RAN2 protocol layer TS documents (list in §2.1) |
| Format | DOCX (official 3GPP template) |
| Version | One version (the latest) |
| PoC scope | None. The full scope is small enough for a PoC. |

| TS number | Title | File | File size | Protocol layer |
| --- | --- | --- | --- | --- |
| 37.324 | Service Data Adaptation Protocol (SDAP) | 37324-j00.docx | 409 KB | SDAP |
| 38.300 | NR; Overall description | 38300-j00.docx | 8,141 KB | Architecture |
| 38.304 | UE procedures in idle mode and in RRC inactive state | 38304-j00.docx | 310 KB | RRC |
| 38.305 | NG-RAN; Stage 2 functional specification of UE positioning | 38305-j00.docx | 4,039 KB | Positioning |
| 38.306 | UE Radio Access Capabilities | 38306-j00.docx | 1,093 KB | Capability |
| 38.314 | Layer 2 measurements | 38314-j00.docx | 286 KB | L2 measurements |
| 38.321 | MAC protocol specification | 38321-j00.docx | 4,057 KB | MAC |
| 38.322 | RLC protocol specification | 38322-j00.docx | 781 KB | RLC |
| 38.323 | PDCP protocol specification | 38323-j00.docx | 989 KB | PDCP |
| 38.331 | RRC protocol specification | 38331-j00.docx | 4,450 KB | RRC |
| 38.340 | Backhaul Adaptation Protocol (BAP) | 38340-j00.docx | 489 KB | BAP |
| 38.351 | Sidelink Adaptation Protocol (SLAP) | 38351-j10.docx | 444 KB | SLAP |
| 38.355 | Sidelink Positioning Protocol (SLPP) | 38355-j00.docx | 453 KB | SLPP |
| 38.391 | NR; Ambient IoT Medium Access Control Protocol specification | 38391-j20.docx | 418 KB | Ambient IoT MAC |

> **Input path:** TS DOCX directory with one subdirectory per specification number.
>
>
> **Token estimation:** Uses `len(text) // 4`, as in Phase-6. The text includes both paragraphs and table cells.
>

---

### 2.2 Typical TS structure

All TS documents follow the 3GPP template and share the same top-level structure.

| Section | Description | Chunk? |
| --- | --- | --- |
| Foreword | 3GPP boilerplate shared across TS documents | No, adds search noise |
| 1 Scope | Scope of the TS | Yes |
| 2 References | List of referenced TS documents | No, adds search noise |
| 3 Definitions, terms... | Definitions, terms, and abbreviations | Yes |
| 4 to N (body) | Body of the technical specification | Yes, primary material |
| Annex | Annex other than Change History | Yes, if it has content |
| Annex: Change History | Table of version changes | No, adds search noise |

### 2.2.1 Map heading styles to levels

RAN2 TS documents use a deeper hierarchy than RAN1.

| Heading style | Level | Description | Notes |
| --- | --- | --- | --- |
| Heading 1 | 1 | Top-level body section | All TS documents |
| Heading 2 | 2 | Subsection | All TS documents |
| Heading 3 | 3 | Subsection | All TS documents |
| Heading 4 | 4 | Subsection | Most common (1,101 in 38.331) |
| Heading 5 | 5 | Subsection | 38.304, 38.305, 38.306, 38.314, 38.321, 38.322, 38.331, 38.340 |
| Heading 6 | 6 | Subsection | 38.305, 38.321, 38.331 |
| Heading 7 | 7 | Deepest body section | 38.305, 38.331 (deeper than RAN1) |
| **Heading 8** | **1 (Annex)** | **Annex title** | All TS documents. Maps to level 1. |

> RAN1 uses Heading 1–6 and Heading 8–9 (annexes). RAN2 uses Heading 1–7 and Heading 8 (annexes), with no Heading 9.
>

---

### 2.3 Section categories and counts

### 2.3.1 Categories for all sections

See Appendix A for totals (all [P7-V01], Void [P7-V02], containers [P7-V03], ASN.1 [P7-V10] and chunk targets [P7-V05]), and for counts by TS, including total sections, Void and ASN.1.

While parsing, exclude three fixed sections from each TS: Foreword, References and Change History. Then exclude [P7-V02] Void sections, [P7-V10] ASN.1 sections and [P7-V03] container sections.

See Appendix A [P7-V05] for the chunk target count.

### 2.3.2 Exclusion rules

| Category | Identification rule | Reason for exclusion |
| --- | --- | --- |
| **Foreword** | Heading contains "Foreword" | Boilerplate shared across TS documents |
| **References** | Section number is "2" and text contains "Reference" | List of referenced TS documents adds search noise |
| **Void** | Heading or body text contains "void" (case-insensitive substring match) | Deleted section with no body text |
| **Change History** | Heading contains "Change history" | Version history table |
| **ASN.1 definition** | A heading starting with a dash (`–` or `-`), in 38.331 only | PL-style code body, unsuitable for general embeddings |
| **Container** | Zero characters of body text and zero characters of table text (after the five exclusions above) | Structural section that contains only subsections |

> Apply exclusions in this order: Foreword → References → Void → Change History → ASN.1 → container. Once a section is excluded, the later checks skip it.
>

> **Difference from RAN1**: The ASN.1 detection step applies to 38.331 and 38.355, excluding [P7-V10] sections from the main collection.
>

---

### 2.4 Token distribution

### 2.4.1 Token counts by TS

See Appendix A for tokens and their distribution by TS. 38.331 (RRC) accounts for over half of all tokens, with a substantially smaller share after excluding ASN.1. 38.321 (MAC) and 38.300 (Architecture) have the next largest shares.

### 2.4.2 Distribution of section sizes by tokens

Sections range from short definitions to extra-large sections. Standalone embeddings may be poor for very short sections, and [P7-V04] extra-large ones require splitting. RAN2 TS documents are divided into specific protocol procedures, so few sections are extra-large ([P7-V04]). See Appendix A for the measured size ranges.

### 2.4.3 Extra-large sections ([P7-V06]+ tokens)

The [P7-V04] extra-large sections are concentrated in 38.321 (MAC) and 38.331 (RRC). The largest is 38.321-5.22.1.1 (SL Grant reception). See Appendix A for the individual sectionId, title and token count.

The detailed procedure structure keeps most RAN2 TS sections small, with only [P7-V04] extra-large ones.

---

### 2.5 Parsing terms

| Term | Definition | Example | Applicable TS |
| --- | --- | --- | --- |
| **Heading** | Word style for section titles. Heading 1–7 mark the body, Heading 8 marks annexes | Heading 4 → Level 4 | All |
| **TH/TF styles** | Dedicated styles for table and figure captions. Table captions use Style=TH and figure captions use Style=TF. | Table: Style=TH, Figure: Style=TF | All |
| **PL style** | Dedicated Word paragraph style used for ASN.1 code in 3GPP TS 38.331. Here the style name "PL" means the Paragraph Language style for ASN.1 code paragraphs, rather than a programming language. See Appendix A for the PL paragraph count | `PL` → ASN.1 code paragraph | 38.331 |
| **Alphabetic section suffix** | Sections inserted into an existing numbering scheme with a lowercase suffix (a or b) | 5.3.3.1a, 5.2.2.3.3a | 38.331 and others |
| **Container section** | Structural section with subsections but no prose. It does not produce a chunk | "5 Main procedures" → 5.1, 5.2... | All |
| **Extra-large section** | Section with at least [P7-V06] tokens, requiring a splitting strategy | 38.321-5.22.1.1 (representative extra-large section; see Appendix A) | 38.321, 38.331 |
| **ASN.1 definition section** | Heading starting with an en dash (`–`), with a PL-style section body. Specific to 38.331 in this definition | `– RRCReconfiguration` | 38.331 |

> **ASN.1 keywords (B-07)**: `::=` denotes assignment, `SEQUENCE` is a record type with a list of fields, `ENUMERATED` is an enumeration, and `CHOICE` specifies alternatives. See ITU-T X.680–X.683 for details. This design excludes ASN.1 code bodies from the main vector database, so detailed syntax knowledge is unnecessary here.

---

### 2.6 Special elements

| Element | Count | Detection | Vector DB processing |
| --- | --- | --- | --- |
| **Table** | Appendix A | XML `w:tbl` element | Extract cell text into the section chunk |
| **Table caption** | Appendix A | Style TH, starts with "Table" | Include caption text in the section chunk |
| **Figure caption** | Appendix A | Style TF, starts with "Figure" | Include caption text in the section chunk |
| **Image or figure binary** | Appendix A (`w:drawing` and `w:pict`) | XML `w:drawing` or `w:pict` element | Exclude the image, include its caption |
| **Equation (OMML or embedded equation object)** | 683, of which 505 are in 38.314 (§2.6.4) | XML `m:oMath` or `m:oMathPara` or OLE objects in `w:object` with ProgID `Equation.*` | Convert to linear text and retain in place (§2.6.4) |
| **ASN.1 (PL style)** | Concentrated in 38.331 (Appendix A) | Style PL | Exclude the entire definition section from the main collection |
| **Change History table** | One per TS | Table within Change History | Excluded |

### 2.6.1 Detect table captions

| Rule | Description |
| --- | --- |
| First check | Treat the preceding paragraph as a caption if it has Style=TH and starts with "Table" |
| Second check | If the first check fails, accept a preceding Normal paragraph that matches "Table X.X.X-N:" |
| No match | If both checks fail, classify it as a table without a caption |

### 2.6.2 Detect figure captions

| Rule | Description |
| --- | --- |
| First check | Accept as a caption if Style=TF and the text starts with "Figure" |
| Distinguish body references | Treat "Figure X shows..." in Normal style as body text, not a caption |

### 2.6.3 Detect ASN.1 definition sections

| Rule | Description |
| --- | --- |
| Rule | Heading begins with an en dash (`–` U+2013) or a hyphen (`-` U+002D) |
| Scope | 38.331 and 38.355, [P7-V10] in total (mostly 38.331; see Appendix A for counts by spec) |
| Excluded content | The heading and all its PL and Normal paragraphs (the entire section) |
| Count | [P7-V10] headings (see Appendix A for heading-depth distribution) |

> Exclude the full ASN.1 definition section. On detecting a dash at the start of the heading, skip the heading and all its body text.
>

### 2.6.4 Process equations

| Handling | Description |
| --- | --- |
| OMML equations | Convert to linear notation and insert in the original position within the paragraph or table cell. Skip tracked deletions inside `w:del`. |
| Equation objects (OLE, Equation Editor 3, MathType) | Decode the object's MTEF and insert the equation in linear notation. If decoding fails or its characters differ from the preview, use the preview characters instead. Skip previews that are not equations. |
| Surrounding text | Include explanatory body text such as "where X is..." and "The value is given by...". |
| Equation count | 38.314 505, 38.306 76, 38.391 40, 38.331 28, 38.321 18, 38.300 11, 38.355 3 and 38.305 2. The other six TS documents have none |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in place within section bodies, table cells, and captions. Read section headings with `docx_text.final_text`. Read searchable body text, tables, and captions with the style-aware `ts_search_renderer`. Each reading path determines how to handle deleted equations |
| **Evidence** | Identifiers with subscripts or superscripts that appear only in equations would be absent from every chunk if equations were dropped. All 14 TS documents read by the parser were measured, and 8 contain equations. Of 683 undeleted equations (657 OMML and 26 embedded objects), 135 contain identifiers with subscripts or superscripts. Of these, 119 contain at least one identifier absent from non-equation text in that document, including the body, tables, footnotes and endnotes. Of 62 identifiers counted per document, 49 (79.0%) appear only in equations. `38314-j00.docx` has 505 equations and all 7 of its identifiers appear only in equations. If equations were excluded, queries for these identifiers could not find the sections with the corresponding definitions or calculations |
| **Measurement method** | An identifier counted as appearing outside equations if its characters appeared as a substring after removing whitespace, or if its exact linear notation appeared. This broad test gives a conservative count of equation-only identifiers. The measurement includes the entire document, including Foreword, References, Change History and ASN.1 definition sections, which the parser does not include in main chunks |
| **Storage** | No separate equation output file (§3.6). Equation text appears only in the chunk text. |

---

### 2.7 TS characteristics at a glance

| TS | Key characteristics | Embedding considerations |
| --- | --- | --- |
| **37.324** | SDAP protocol, mostly short sections | Few tokens |
| **38.300** | Overall NR architecture, with the highest figure share | Figure caption extraction matters. Little table text |
| **38.304** | Idle and inactive mode procedures | Mainly procedure descriptions |
| **38.305** | UE positioning, deep hierarchy (L7), many figures | Uses Heading 7 and describes positioning algorithms |
| **38.306** | UE capability with many tables, mostly capability definitions | Very high table share, little prose |
| **38.314** | L2 measurements, most equations (505) | Preserve equation text and surrounding text together (§2.6.4) |
| **38.321** | MAC protocol, one extra-large section (SL Grant), many figures | Mix of procedures and tables |
| **38.322** | RLC protocol | Regular hierarchy |
| **38.323** | PDCP protocol | Regular hierarchy |
| **38.331** | **RRC protocol, largest TS, many ASN.1 definitions to exclude from the main collection** | Most tokens even excluding ASN.1. Procedure descriptions are central |
| **38.340** | BAP protocol | Dedicated to IAB backhaul |
| **38.351** | SLAP sidelink | Small |
| **38.355** | SLPP sidelink positioning, many ASN.1 definitions to exclude from the main collection | Many tables, including capability definitions |
| **38.391** | Ambient IoT MAC | Small, with 40 equations |

> See Appendix A for counts of figures, tables and ASN.1 definition sections by spec. Equation counts appear in §2.6.4.

---

## Step 3. Storage structure

---

### 3.1 Chunk units

### 3.1.1 Default rule

| Item | Description |
| --- | --- |
| **Chunk unit** | One section produces one chunk by default |
| **Rationale** | The strict heading hierarchy of a TS makes its sections meaningful units. |
| **Difference from Phase-6** | Phase-6 uses different chunking strategies for TDocs depending on their type and length. Phase-7 chunks TS documents by section. |

### 3.1.2 Chunking by section size

| Size | Chunking rule |
| --- | --- |
| Under [P7-V06] (most sections) | 1 section = 1 chunk |
| **[P7-V06] or more ([P7-V04] sections)** | **Split required** (see 3.1.3) |

### 3.1.3 Split oversized sections

Splitting strategy for the [P7-V04] sections with [P7-V06]+ tokens:

| Item | Value | Notes |
| --- | --- | --- |
| Part size when splitting | [P7-V07] tokens | Adjustable to the embedding model's maximum input length |
| Overlap | [P7-V08] tokens | Preserves context between parts. Adjustable after implementation tests |

> Retain the original sectionId for every piece of an oversized section. Use chunkId to distinguish the pieces.
>

---

### 3.2 Chunk-size limits

| Item | Value | Applies to | Notes |
| --- | --- | --- | --- |
| Minimum chunk | [P7-V09] tokens | All chunks | Consider merging below this threshold (see 3.9.1) |
| **Split threshold** | **[P7-V06] tokens** | **Per section** | **Only sections above the threshold are eligible for splitting. Can be tuned after implementation tests** |
| Part size when splitting | [P7-V07] tokens | Split chunks | Target size for each part of an extra-large section |
| Overlap | [P7-V08] tokens | Between chunks from splits | Preserves context |
| HARD_MAX (absolute limit) | [P7-V12] tokens | All chunks | A paragraph beyond HARD_MAX is forcibly split at row or character boundaries. Tune when changing the embedding model |

> **Why HARD_MAX exists:** Some paragraphs, including tables with many rows, exceed the embedding model's input limit and cannot be handled by splitting only on paragraph boundaries. HARD_MAX sets an absolute limit. Above it, split by row or character. See [P7-V12] for the value and revalidate it when changing the embedding model.

---

### 3.3 Metadata schema

Each chunk has the following metadata.

| Field | Type | Description | Example | Purpose | Phase-3 KG counterpart |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | Unique chunk ID | "38.331-5.3.5.3-001" | Query and update | - |
| **sectionId** | String | Unique section ID (KG join key) | "38.331-5.3.5.3" | **KG link** | Section.sectionId |
| **specNumber** | String | TS number | "38.331" | Filtering | Spec.specNumber |
| **sectionNumber** | String | Section number | "5.3.5.3" | Filtering and sorting | Section.sectionNumber |
| **sectionTitle** | String | Section title | "Reception of an RRCReconfiguration by the UE" | Result display | Section.title |
| **level** | Integer | Section depth (heading level) | 4 | Filtering | Section.level |
| **parentSectionId** | String | Parent section ID | "38.331-5.3.5" | Hierarchy traversal | Section → parentSection |
| **tokenCount** | Integer | Chunk token estimate (len(text)//4) | 510 | Identify chunk size | - |
| **chunkIndex** | Integer | Order of a split chunk | 1 | Reference | — |
| **totalChunks** | Integer | Total chunks from this section | 1 | Check whether it was split | — |
| **text** | String | Chunk body text (embedding input) | "Illustrative protocol text" | **Semantic search** | - |

> **chunkId format:** `{sectionId}-{chunkIndex:03d}`
> - Without splitting: `38.331-5.3.5.3-001`
> - With splitting: `38.321-5.22.1.1-001`, `38.321-5.22.1.1-002`, ...
>

### 3.3.1 Comparison with Phase-6 metadata

| Item | Phase-6 (TDoc) | Phase-7 (TS) | Notes |
| --- | --- | --- | --- |
| Join key | tdocNumber | sectionId | Each links to a different node type in the KG |
| Document identifier | tdocNumber | specNumber |  |
| Section identifier | sectionTitle (text) | sectionId + sectionNumber (structured) | Phase-7 provides a more precise link |
| Filtering | meetingId, source, type, release, agendaItem | specNumber, level | TS documents have no meeting or company metadata |
| Hierarchy information | None | parentSectionId, level | Phase-7 uses these to traverse the KG hierarchy |
| Split tracking | chunkIndex | chunkIndex + totalChunks | Adds totalChunks |

---

### 3.4 KG join key

| Vector database | Join key | Neo4j knowledge graph |
| --- | --- | --- |
| Chunk metadata | **sectionId** | Section node |

```
[Vector DB chunk — Qdrant]                     [Neo4j KG — Phase-3]

sectionId: "38.331-5.3.5.3"   ──────→   (Section {sectionId: "38.331-5.3.5.3"})
specNumber: "38.331"                              │
sectionNumber: "5.3.5.3"                          ├── :belongsToSpec → (Spec {specNumber: "38.331"})
sectionTitle: "Reception..."                      ├── :hasSubSection → (Section ×N)
level: 4                                          ├── :parentSection → (Section "38.331-5.3.5")
parentSectionId: "38.331-5.3.5"                   ├── :referencesSection → (Section ×M)
chunkIndex: 1                                     ├── :containsTable → (TSTable ×K)
totalChunks: 1                                    └── :containsFigure → (TSFigure ×J)
```

---

### 3.5 Storage examples

### 3.5.1 Ordinary section (not split)

38.321 Section 5.4.4 "Scheduling Request" (~800 tokens):

```json
{
  "chunkId": "38.321-5.4.4-001",
  "sectionId": "38.321-5.4.4",
  "specNumber": "38.321",
  "sectionNumber": "5.4.4",
  "sectionTitle": "Scheduling Request",
  "level": 3,
  "parentSectionId": "38.321-5.4",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<illustrative scheduling request text>"
}
```

### 3.5.2 Oversized section (split)

38.321 Section 5.22.1.1 "SL Grant reception and SCI transmission" (representative extra-large section; token count in Appendix A):

Metadata common to all chunks:

```json
{
  "chunkId": "38.321-5.22.1.1-005",
  "sectionId": "38.321-5.22.1.1",
  "specNumber": "38.321",
  "sectionNumber": "5.22.1.1",
  "sectionTitle": "SL Grant reception and SCI transmission",
  "level": 4,
  "parentSectionId": "38.321-5.22.1",
  "chunkIndex": 5,
  "totalChunks": 12,
  "text": "..."
}
```

### 3.5.3 Very short section

37.324 Section 5.1 "General" (~50 tokens):

```json
{
  "chunkId": "37.324-5.1-001",
  "sectionId": "37.324-5.1",
  "specNumber": "37.324",
  "sectionNumber": "5.1",
  "sectionTitle": "General",
  "level": 2,
  "parentSectionId": "37.324-5",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<illustrative service data adaptation text>"
}
```

---

### 3.6 Parsed output structure

**Storage structure:** Store chunk JSON in subdirectories by TS number. The loader reads only these files.

| File | Contents |
| --- | --- |
| `chunks.json` | Chunk text and metadata grouped by section |

The parser does not create separate rendering files for tables, figures, or equations (`tables/`, `figures/`, or `equations.json`). `01_parse_ts_sections.py` writes one `chunks.json` per TS and a corpus-wide `parse_summary.json`. Table text, captions, and equation text go in the chunk body.

---

### 3.7 Estimated chunk counts

> Chunk-eligible sections = parsed sections minus Void [P7-V02] and containers [P7-V03] = the unsplit base for [P7-V05]. Splitting [P7-V04] extra-large sections adds chunks.
> See Appendix A [P7-V05] for total chunks, including the count updated after Phase 10 and Phase 11 incremental updates.
>

---

### 3.8 Qdrant collection design

| Item | Value | Notes |
| --- | --- | --- |
| Collection name | Phase 7 TS Section VDB (WG prefix) | Separate from Phase 6 TDoc VDB |
| Vector dimensions | (See implementation settings) | Determined by the embedding model |
| Distance function | Cosine | Default for semantic similarity |
| Indexed points | [P7-V05] |  |
| Payload indexes | sectionId, specNumber, level, sectionNumber, parentSectionId | Filtering and joining to the KG |

---

### 3.9 Design decisions

### 3.9.1 Default to one chunk per section

| Item | Description |
| --- | --- |
| **Decision** | Use one section per chunk by default. |
| **Rationale** | Because TS documents have a strict heading hierarchy, sections are meaningful units. |
| **Trade-off** | Very short sections may embed poorly. |
| **Alternative** | Merge very short sections into the parent section and decide after testing during implementation. |

### 3.9.2 Include parentSectionId in metadata

| Item | Description |
| --- | --- |
| **Decision** | Include parentSectionId in every chunk's metadata. |
| **Rationale** | Qdrant can find sections sharing the same parent even without the KG. |
| **Trade-off** | Metadata grows by one string, a negligible cost. |
| **Difference from Phase-6** | Phase-6 has no hierarchy metadata. Phase-7 takes advantage of the strict TS hierarchy. |

### 3.9.3 Add the totalChunks field

| Item | Description |
| --- | --- |
| **Decision** | Add the totalChunks field to split chunks. |
| **Rationale** | Search results can show whether a section was split, for example, “chunk 5 of 12 for this section.” |
| **Trade-off** | Most results have totalChunks=1, so this is mainly useful for the [P7-V04] extra-large sections |

### 3.9.4 Exclude ASN.1 definitions at section level

| Item | Description |
| --- | --- |
| **Decision** | Exclude all [P7-V10] ASN.1 definition sections (760 from 38.331 and 76 from 38.355) from the main collection as whole sections, rather than filtering just their PL paragraphs |
| **Rationale** | The body of an ASN.1 definition section is PL code. Normal paragraphs are often ASN.1 comments as well. Filtering the whole section keeps it out of the main index. |
| **Trade-off** | Any natural-language comments in the ASN.1 definition are excluded along with the code. |
| **Alternative** | Extract only the ASN.1 comments into their own chunks. The expected benefit does not justify the added complexity. |

### 3.9.5 Use a single Qdrant collection

| Item | Description |
| --- | --- |
| **Decision** | Store the target TS list (§2.1) in one collection |
| **Rationale** | The collection is small at [P7-V05] points. Splitting by TS would complicate management |
| **Trade-off** | It is harder to update one TS independently, but reloading the entire collection takes only a few minutes. |
| **Alternative** | Revisit separate collections by TS if the collection grows. |

---

## Step 4. Validation

---

### 4.1 Validation objective

| Item | Description |
| --- | --- |
| Objective | Verify that the retrieval scenarios in Step 1 work |
| Method | Define test cases and success criteria for each scenario. |
| Scope | All TS documents in §2.1 |

---

### 4.2 Success criteria

| Metric | Description | Criterion | Notes |
| --- | --- | --- | --- |
| **Precision@5** | Fraction of the top 5 chunks that belong to relevant sections |  | Assess by scenario |
| **Recall@10** | Whether an expected section appears in the top 10 results |  |  |
| **Metadata accuracy** | Correctness of metadata such as sectionId, specNumber, and level in returned chunks | 100% | Required |
| **KG join accuracy** | Whether sectionId joins a chunk to a Neo4j Section node | 100% | Required |

---

### 4.3 Test cases

### Scenario 1. Search TS body text by technical keyword (vector search alone)

| # | Test question | Expected section | Success criterion |
| --- | --- | --- | --- |
| 1-1 | "RRC connection establishment" | Descendants of 38.331-5.3.3 | Recall@10 |
| 1-2 | "MAC random access procedure" | Descendants of 38.321-5.1 | Recall@10 |
| 1-3 | "RLC AM mode retransmission" | Descendants of 38.322-5.2.3 | Recall@10 |
| 1-4 | "DRX operation" | Descendants of 38.321-5.7 | Recall@10 |
| 1-5 | "measurement configuration" | Descendants of 38.331-5.5 | Recall@10 |
| 1-6 | "NR architecture overview" | Descendants of 38.300-4 | Recall@10 |

### Scenario 2. Combine TS number and technical keyword (vector search and metadata filters)

| # | Test question | Filter | Expected section | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "handover" | specNumber=38.331 | Descendants of 38.331-5.3.5.4 | Recall@5 |
| 2-2 | "scheduling request" | specNumber=38.321 | Descendants of 38.321-5.4.4 | Recall@5 |
| 2-3 | "positioning" | specNumber=38.305 | Related 38.305 sections | Recall@5 |
| 2-4 | "QoS flow" | specNumber=38.323 | Descendants of 38.323-5.8 | Recall@5 |

### Scenario 3. Navigate the section hierarchy and retrieve body text (KG → vector search)

> Run these tests after connecting the Phase-3 Neo4j instance.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 3-1 | Find descendants of 38.331-5.3 in the KG, then retrieve their bodies from the vector store | Return 5.3.1–5.3.14 and descendant text | 100% mapping |
| 3-2 | Find descendants of 38.321-5 in the KG, then retrieve their bodies from the vector store | Return 5.1–5.25 and descendant text | 100% mapping |
| 3-3 | Find L2 descendants of 38.300-4 in the KG, then retrieve their bodies from the vector store | Return 4.1–4.6 text | 100% mapping |

### Scenario 4. Search across TS documents using references (KG → vector search)

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 4-1 | In the KG, follow referencesSection from 38.331-5.3.5.3, then retrieve the bodies from the vector store | Return text from referenced 38.321 and other sections | Check relevance |
| 4-2 | In the KG, follow referencedBySection from 38.300-4.2.2, then retrieve bodies from the vector store | Return the text of incoming references | Check relevance |

### Scenario 5. Semantic search across TDoc and TS databases

> Requires Phase-6 Qdrant and the same embedding model.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 5-1 | Embed TDoc body text and search Phase-7 Qdrant | Return relevant TS sections | Recall@10 |
| 5-2 | Embed TS section body text and search Phase-6 Qdrant | Return relevant TDocs | Recall@10 |

### Scenario 6. Retrieve TS sections changed by a CR (KG → vector search)

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 6-1 | Retrieve the section body text for a CR with clausesAffected | Return section body text | 100% mapping |
| 6-2 | Find CRs targeting a specification, then retrieve changed section body text | Verify the link at specification level | Check relevance |

### Scenario 7. Semantic search with similar meanings

| # | Test query | Expected section | Success criterion | Measured result |
| --- | --- | --- | --- | --- |
| 7-1 (original) | "핸드오버 절차" (Korean for "handover procedure") | Descendants of 38.331-5.3.5.4 | Recall@10 | FAIL. Attributed to weak Korean cross-lingual retrieval in the tested model (see Appendix A P7-V11) |
| 7-1 (English alternative) | "handover procedure" (English) | Descendants of 38.331-5.3.5.4 | Recall@10 | PASS. The alternative query was used for P7-V11 |
| 7-2 (original) | "불연속 수신" (Korean for "discontinuous reception") | Descendants of 38.321-5.7 | Recall@10 | FAIL, same explanation |
| 7-2 (English alternative) | "discontinuous reception" (English) | Descendants of 38.321-5.7 | Recall@10 | PASS. The alternative query was used for P7-V11 |
| 7-3 | "how UE establishes connection" | Descendants of 38.331-5.3.3 | Recall@10 | PASS |
| 7-4 | "bearer setup during handover" | 38.331 RRC Reconfiguration sections | Recall@10 | PASS |

> **Evaluation conditions by language**: The initial 42/42 in P7-V11 came from replacing two Korean queries with English. The original queries scored 40/42. In the saved run from 2026-06-11, the queries for 7-1 and 7-2 were `RRC reconfiguration handover mobility connected mode` and `discontinuous reception DRX sleep mode power saving`, respectively. Keep original Korean and English alternative evaluations separate. Do not assume future outcomes or change queries to obtain a particular score.

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.331" | "RRC" | Only 38.331 sections | 100% filter accuracy |
| F-2 | specNumber="38.321" | "MAC" | Only 38.321 sections | 100% filter accuracy |
| F-3 | level=1 | "protocol" | Return only level 1 sections | 100% filter accuracy |
| F-4 | specNumber="38.305" | "positioning" | Only 38.305 sections | 100% filter accuracy |

---

### 4.5 Edge cases

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Nonexistent keyword "xyzabc123" | No results or very low similarity | Similarity < 0.3 |
| E-2 | Very common keyword "the UE shall" | Many sections (noise) | Check the level of noise. |
| E-3 | TS number itself, "38.331" | Check whether relevant sections are returned | Check search behavior |
| E-4 | Long natural-language query, "In NR, how does the UE perform handover from source to target cell?" | Return descendants of 38.331-5.3.5.4 | Recall@10 |
| E-5 | Search split chunks of an extra-large section, "SL grant reception SCI" | Return relevant split chunks from 38.321-5.22.1.1 | Check the relevant chunkIndex |
| E-6 | Query an ASN.1 definition name, "RRCReconfiguration" | Because the main collection excludes ASN.1 definitions, return procedural sections such as 5.3.5.3 | Return relevant procedure sections |

---

### 4.6 KG join integrity

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| K-1 | Each chunk's sectionId maps to an existing Neo4j Section node | 100% mapping | 100% |
| K-2 | Each chunk's specNumber maps to an existing Neo4j Spec node | 100% mapping | 100% |
| K-3 | Each chunk's parentSectionId maps to an existing Neo4j Section node | 100% mapping (except level 1) | 100% |
| K-4 | Every content Section in Neo4j has a vector database chunk (reverse check) | 100% coverage outside the defined exclusions | 100% |

---

### 4.7 Validation sequence

```
[Stage 1] Basic semantic search (no KG required)
  - Test scenarios 1, 2, and 7
  - Test metadata filters (F-1 to F-4)
  - Test edge cases (E-1 to E-6)
         │
         ▼
[Stage 2] KG join integrity (requires Phase-3 Neo4j)
  - Check all K-1 to K-4 cases
         │
         ▼
[Stage 3] Search with KG integration (requires Phase-3 Neo4j)
  - Test scenarios 3, 4, and 6
         │
         ▼
[Stage 4] Cross-database search (requires Phase-6 Qdrant)
  - Test scenario 5
         │
         ▼
[Stage 5] LLM answer quality (see 4.9)
         │
         ▼
[Stage 6] Evaluate results and write the report (see 4.8)
```

> Stage 1 runs using Phase-7 alone. Stages 2 and 3 require Phase-3. Stage 4 requires Phase-6.
>

---

### 4.8 Report format

```
=== Phase 7 TS Vector DB validation results (RAN2) ===

[Summary]
- Total test cases: (see §4.10)
- Passed: X cases (X%)
- Failed: X cases (X%)
- Measured CQ pass rate: [P7-V11]. Appendix A P7-V11 and step3_validation.md explain the English alternatives to Korean queries and measurements on the current embedding space.

[Results by metric]
| Metric            | Target | Actual | Status |
|-----------------|--------|--------|------|
| Precision@5     |        | ?%     | ?    |
| Recall@10       |        | ?%     | ?    |
| Metadata accuracy | 100%   | ?%     | ?      |
| KG join accuracy  | 100%   | ?%     | ?      |
| Filter accuracy   | 100%   | ?%     | ?      |

[Results by scenario]
See §4.10 for the number of tests in each scenario.
| Scenario              | Passed | Failed | Pass rate |
|----------------------|------|------|--------|
| 1. Technical keywords | ?      | ?      | ?%        |
| ...                  | ...  | ...  | ...    |

[Failed case details]
(Explain why each case failed.)

[Suggested improvements]
(Suggest changes to chunking, the embedding model, metadata, or related steps.)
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
| **HW/SW engineer** | Check procedure details for protocol implementation | "RRC connection setup 절차는?" (What is the RRC connection setup procedure?) |
| **Standards engineers** | Compare TS body text with TDoc proposals | "Which TDoc proposals are related to this section?" |
| **Strategy or planning** | Identify specifications for a technical area | "핸드오버 관련 규격을 요약해줘" (Summarize the specifications on handover) |
| **IP or patents** | Identify TS clauses relevant to patent claims | "DRX 타이머 관련 구체적 동작 절차는?" (What are the specific DRX timer procedures?) |

### 4.9.3 Evaluation criteria

| Criterion | Description | Importance |
| --- | --- | --- |
| **Accuracy** | Matches the key points of the reference answer | Required |
| **Completeness** | Covers all major points | Required |
| **Source citations** | Cite the correct sectionId | Required |
| **Readability** | Clearly structured and written | Recommended |
| **Groundedness** | Include only claims supported by the TS body text | Required |

### 4.9.4 Test cases

| ID | Persona | Question | Expected source section | Reference answer summary |
| --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | "MAC random access 절차를 설명해줘" (Explain MAC random access) | Descendants of 38.321-5.1 | The UE sends an RA preamble and receives the RAR |
| LLM-002 | HW/SW | "RRC Reconfiguration 수신 시 UE 동작은?" (How does the UE behave upon receiving RRC Reconfiguration?) | 38.331-5.3.5.3 | UE behavior after receiving the reconfiguration message |
| LLM-003 | IP or patents | "DRX 타이머 동작 절차는?" (How do DRX timers work?) | Descendants of 38.321-5.7 | UE use of onDurationTimer and drx-InactivityTimer |
| LLM-004 | Strategy or planning | "NR 프로토콜 스택 구조를 요약해줘" (Summarize the NR protocol stack structure) | Descendants of 38.300-4 | User plane layers include SDAP, PDCP, RLC, MAC and PHY |
| LLM-005 | HW/SW | "핸드오버 절차를 설명해줘" (Korean for "Explain the handover procedure") | Descendants of 38.331-5.3.5.4 | Handover from source cell to target cell |

### 4.9.5 Success criteria

| Metric | Criterion |
| --- | --- |
| Accuracy | At least 80% of test cases include the key points of the reference answer |
| Source citation rate | 100% |
| Completeness | At least 80% of test cases cover all key points |
| Unsupported claim rate | 0% |

### 4.9.6 Validation sequence

```
[1] Enter a natural-language question for the persona
         │
         ▼
[2] Search the vector database and return the top K chunks
         │
         ▼
[3] Enrich results with KG metadata when needed
    - Hierarchy path (breadcrumb)
    - Metadata for related tables and figures
    - Referenced and referencing sections
         │
         ▼
[4] Generate the LLM answer
         │
         ▼
[5] Evaluate against the reference answer
    - Accuracy, completeness, citations, and unsupported claims
         │
         ▼
[6] Write the validation report
```

---

### 4.10 Test case summary

See §4.3 (Scenarios 1 to 7), §4.4 (F), §4.5 (E), §4.6 (K), and §4.9 (LLM) for detailed test lists by category.

| Category | KG dependency | Phase-6 dependency | Validation stage |
| --- | --- | --- | --- |
| Scenario 1. Technical keyword | None | None | 1 |
| Scenario 2. TS plus keyword | None | None | 1 |
| Scenario 3. Section hierarchy plus body text | Phase-3 | None | 3 |
| Scenario 4. References across TS documents | Phase-3 | None | 3 |
| Scenario 5. TDoc ↔ TS search | None | Phase-6 | 4 |
| Scenario 6. TS changes from a CR | Phase-1 and Phase-3 | None | 3 |
| Scenario 7. Semantic search | None | None | 1 |
| F. Metadata filters | None | None | 1 |
| E. Edge cases | None | None | 1 |
| K. KG join integrity | Phase-3 | None | 2 |
| LLM answer quality | Optional | None | 5 |

> Stage 1 (Phase-7 only): Scenarios 1, 2, and 7 plus F and E can run first.
> Stages 2–3 (require Phase 3): scenarios 3, 4 and 6, plus K
> Stage 4 (requires Phase-6): Scenario 5.
> Stage 5 (LLM answers): LLM answer quality.
> Stage 6: compile validation results into a report.
>

---

### 4.11 Design decisions

### 4.11.1 Split validation into stages

| Item | Description |
| --- | --- |
| **Decision** | Split validation into six stages and run them as their dependencies become available. |
| **Rationale** | Start with stage 1 tests using Phase 7 alone. The critical features can be checked before integrating the KG or Phase 6 |
| **Trade-off** | Results from earlier stages affect later ones. For example, if Stage 1 fails, there is little value in Stage 3 results. |

### 4.11.2 Check KG join integrity separately

| Item | Description |
| --- | --- |
| **Decision** | Keep KG join integrity tests (K-1 through K-4) in their own category. |
| **Rationale** | Verify metadata mapping independently of semantic search quality. Scenarios 3, 4, and 6 require 100% mapping. |

### 4.11.3 Check for unsupported claims in LLM answers

| Item | Description |
| --- | --- |
| **Decision** | Include groundedness in the LLM answer evaluation. |
| **Rationale** | TS documents are official specifications, and incorrect information can have serious consequences. They require higher factual accuracy than Phase-6 TDoc answers. |
| **Validation method** | Verify claims against the body text of the cited sectionId. |

---

## Appendix A: Baseline measurements

> This table records the historical design baseline.
> Update only this table when the values change.
> Replace estimates with measurements once implementation is complete.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P7-V01 | Total sections recognized by the parser | 3,870 | 2,992 parsed plus 836 ASN.1 and 42 Foreword, References and Change History sections. Five fewer than the prescan's 3,875 because the parser does not recognize nonstandard headings such as `.6` |
| P7-V02 | Void sections | 45 | Contains matching in title and body ("void"). The prescan found 42 and body detection found three more |
| P7-V03 | Container sections | 660 | Both body and table text empty after excluding Void and ASN.1 |
| P7-V04 | Extra-large sections (10K+) | 12 | Counts table cell text. Prescan found 4 before including table text (38.306: 8, 38.321: 1, 38.331: 3 after inclusion) |
| P7-V05 | Total chunks | 2,451 | Loaded Qdrant point count, remeasured. Up 136 from 2,315 at the Phase 10–11 incremental update. Initial count: 2,314 |
| P7-V06 | Split threshold | 10,000 tokens | §3.2. Sections above this value were eligible for splitting. |
| P7-V07 | Split piece size | 2,000 tokens | §3.1.3. Adjustable to the embedding model. |
| P7-V08 | Overlap | 100 tokens | §3.1.3. Preserves context across pieces. |
| P7-V09 | Minimum chunk size | 50 tokens | §3.2. Consider merging smaller chunks. |
| P7-V10 | ASN.1 definition sections | 836 | 38.331: 760, 38.355: 76. Headings with dash prefix. Prescan found 760; 38.355 was found later |
| P7-V11 | Initial CQ pass rate | **42/42 (100%, two English alternatives)** | The original Korean queries 7-1 and 7-2 yielded 40/42 (95%, two failures). Replacing their search_query with English yielded 42/42. The original document attributed this to a language difference in the former remote embedding space (`openai/text-embedding-3-small`). Migration to the local model is a separate run condition. Measure the Korean results with the original queries. See §4.3 and the validation guide for the stored 2026-06-11 results and queries |
| P7-V12 | HARD_MAX (absolute limit) | 6,500 tokens | §3.2. Adds margin below the embedding model's 8,192-token limit. A paragraph exceeding this value is split by row or character. Adjustable when changing the embedding model. |
| P7-V13 | Separate collection for ASN.1 IE bodies | `ran2_ts_asn1_chunks`, 2,365 chunks | Exclude 38.331/38.355 ASN.1 IE SEQUENCE and CHOICE definitions from the main `ts_sections` collection and load them separately (`docs/tsg/build/standards/extraction_policy.md` §1.3). Include this collection for searches about IE structure |
| P7-V14 | Separate collection for IE field descriptions | `ran2_ts_ie_descriptions`, 723 chunks (693 from 38.331 and 30 from 38.355, 100% coverage) | Initial strict regex (`[A-Z][a-zA-Z0-9]{2,}(?:-[A-Z]...)`) missed short IE names (SIB1–27, MIB, BWP, NR, S-NSSAI) and hyphen-prefixed IE names (SL-BWP-Config and UE-CapabilityRAT-Request), giving 90% coverage. The audit's permissive pattern (`[A-Z][A-Za-z0-9\-]+`) and ENGLISH_BLACKLIST brought coverage to 100% (`scripts/tsg/RAN/formal/common/phase-7/p1_1b_extract_ie_descriptions.py`). See `docs/tsg/build/standards/extraction_policy.md` §1.1 category B |
| P7-V15 | Separate collection for capability table rows | `ran2_ts_capabilities`, 1,716 rows | Split RAN2 38.306 capability tables into row-sized chunks (`extraction_policy.md` §1.1 category C). Extract rows from tables in 38.306 §4.2.7.x, §5.4, §5.6 and other sections using the `<feature> Indicates whether the UE supports …` pattern (`scripts/tsg/RAN/formal/common/phase-7/p1_1c_extract_capability_rows.py`) |
