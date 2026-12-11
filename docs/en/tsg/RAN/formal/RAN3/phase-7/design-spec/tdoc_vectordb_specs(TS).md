> Earlier validation snapshot: the design below and the baseline figures in Appendix A reflect different dates from parts of the implementation and its output. The parser evaluated at that time split text to enforce the encoder's actual limit even when its estimate was below 10K. The latest files on disk (3,686 chunks), the latest-version points in Qdrant (3,662), and historical release points (4,011) differed in IDs and text. None matched a Phase-3 release-aware section ID directly. The stored CQ result for that local instance was 3/5 PASS and did not test answer generation. See the [current operating instructions](../README.md) and [validation evidence](../step3_validation.md). Distinguish design baselines and ID contracts from observations made on a given date.

# Phase-7: Build the TS Vector Database

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-7/design-spec/tdoc_vectordb_specs(TS).md)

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
| - | Find **interface procedures** in the explanatory body text (Phase-7 alone) |

### 0.3 Architecture

```
┌──────────────────────────────────────────────────────┐
│                      User question                     │
└──────────────────────────────────────────────────────┘
                          │
                          ▼
┌──────────────────────────────────────────────────────┐
│               LlamaIndex (Orchestrator)                │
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
| Input documents | TDoc DOCX | TS DOCX |
| Document type | Less structured company contributions | Structured official 3GPP specifications |
| Document structure | Varies by file | Strict hierarchy using Heading 1–5, Heading 8 for annexes, and fallback mappings for Heading 6 and 7 |
| KG join key | tdocNumber | sectionId |
| Chunk unit | Section or full document | Section (fixed) |
| Metadata | Meeting, company, release, document type | TS number, section number, level, title |
| Index scope | See the original Phase-6 verification IDs | See the original Phase-3 verification IDs ([P7-V01]) |
| Proof-of-concept scope | See the Phase-6 specification | No separate subset. The full scope fits the proof of concept. |
| Qdrant collection | WG TDoc vector database | WG TS section vector database |
| **RAN3-specific** | ASN.1 uses PL style, which does not create a section | **Number of ASN.1 definition sections [P7-V10]** (based on dash-prefixed headings in 38.423) |

> Phase-7 indexes the entire TS scope and has no separate proof-of-concept subset.
>

### 0.7 RAN3 Phase-7 data characteristics

| Item | RAN3 Phase-7 |
| --- | --- |
| TS documents | All TS documents in the Phase-3 scope (see §2.1) |
| Total sections | [P7-V01] |
| Heading depth | 1–5 (observed), plus Heading 8 for annexes. Fallback mappings exist for Heading 6 and 7 (zero observed in RAN3). |
| ASN.1 | [P7-V10] (PL style, based on dash-prefixed headings) |
| Equations (OMML or equation objects) | 22 equations in 4 of 24 TS documents (§2.6.4) |
| Document type | Interface protocols (NGAP/XnAP/F1AP/E1AP) |
| Qdrant collection | WG TS section vector database |

---

### 1. Terminology

Phase-7 uses two groups of terms.

### Existing terms defined by the Phase-3 ontology

| Term | Definition | Phase-3 reference |
| --- | --- | --- |
| **TS** | Technical Specification, an official 3GPP specification document | Spec class |
| **Section** | A unit of the hierarchy within a TS. Official 3GPP documents use “Clause.” Project classes, properties and documentation use **Section**, as in `sectionId` and `sectionNumber`. Only the legacy property `clausesAffected` retains the older name from Phase-1. The text “clause X.X.X” is a pattern matched in original CRs, not another name for the project class. | Section class |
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
| **ASN.1 definition section** | Defines ASN.1 IEs in 38.413/423/473. RAN3 uses PL style, so it does not create a Section node for these definitions. | Not applicable to RAN3 (see Phase-3 §4.1) |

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
| Data source | RAN3 protocol-layer TS DOCX documents (see table in §2.1) |
| Scope | All RAN3 TS documents (no separate proof-of-concept scope) |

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
| TS documents outside RAN3, such as 36.xxx | Bound the scope |

---

## Step 1. Objectives and scope

---

### 1.1 Objective

| Item | Description |
| --- | --- |
| Main objective | Semantic search over TS section body text and natural-language answer generation |
| Intended users | Hardware and software engineers, standards engineers, strategy and planning teams, and IP specialists |
| **Scope** | **All RAN3 TS documents** |
| Target version | One version (the latest) |
| PoC scope | None. The full scope is small enough for a PoC. |

### 1.2 User needs

| User | Main need | Example question |
| --- | --- | --- |
| **Hardware and software engineers** | Find protocol procedures and behavior described in TS body text | “Which IEs does XnAP Handover Preparation pass to the target NG-RAN node?” |
| **Standards engineers** | Check the relationship between TS body text and TDoc proposals | “Which TDoc proposals are related to this section?” |
| **Strategy and planning** | Find how the specifications define a technical area | “Show the specifications relating to Xn handover.” |
| **IP and patents** | Find the TS clauses corresponding to a claim | “Where is the F1AP UE Context Setup IE defined?” |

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
| "NGAP UE Context Release" | Return subsections of 38.413-8.3.3 |
| "NGAP Initial UE Message" | Return subsections of 38.413-8.6 |
| "NG-U PDU Session User Plane" | Return subsections of 38.415 |
| "F1AP UE Context Setup" | Return subsections of 38.473-8.3 |
| "Xn Handover Preparation" | Return subsections of 38.423-8.2.1 |

### Scenario 2: Combine the TS number with technical keywords

| Item | Description |
| --- | --- |
| **Description** | Search for a technical keyword within a specific TS |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | Vector search and metadata filters |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "handover" | specNumber=38.423 | Return subsections of 38.423-8.2.1 (Handover Preparation) |
| "PDU Session Resource Setup" | specNumber=38.413 | Return subsections of 38.413-8.2.1 |
| "positioning protocol" | specNumber=38.455 | Return relevant sections in 38.455 (NRPPa) |
| "QoS flow" | specNumber=38.413 | Return sections related to QoS Flow in 38.413 |

### Scenario 3: Navigate the section hierarchy and search text

| Item | Description |
| --- | --- |
| **Description** | Navigate the section hierarchy in the graph database, then retrieve the relevant section body text |
| **Users** | Hardware and software engineers, strategy and planning |
| **Search method** | KG → vector search |
| **KG dependency** | Required (Phase-3 hasSubSection and parentSection relationships) |

| Example question | Expected result |
| --- | --- |
| "Content about connections in subsections of 38.423 Section 5.3" | List subsections of 5.3 in the KG and retrieve their body text from the vector database |
| "Summarize the structure of 38.413 Section 5 and the contents of its subsections" | Retrieve the hierarchy from the KG and the text of each section from the vector database, then summarize it with the LLM |

### Scenario 4: Search across specifications using citations

| Item | Description |
| --- | --- |
| **Description** | Retrieve body text for the sections that reference or are referenced by a given section |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | KG → vector search |
| **KG dependency** | Required (Phase-3 referencesSection and referencedBySection relationships) |

| Example question | Expected result |
| --- | --- |
| "Content of the 38.413 sections referenced by 38.423-8.2.1.2" | Read references from the KG and retrieve the target body text from the vector database |
| "Summarize all sections that reference 38.401-4.2.2" | Read reverse references from the KG, retrieve body text from the vector database, and summarize it with the LLM |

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
| "TDoc proposals related to 38.423-8.2.1 (Handover Preparation)" | Embed the TS section body text and search the Phase-6 Qdrant collection for similar TDocs |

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
| "Content of sections changed by recent CRs for 38.423" | In the KG, follow Spec ← CRs → Section. Then retrieve the body text from the vector database. |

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
| "핸드오버 절차" (Korean for “handover procedure”) | Return sections related to Handover Preparation in 38.423 |
| "측위 프로토콜" (Korean for “positioning protocol”) | Return relevant sections in 38.455 (NRPPa) |
| "how target gNB receives handover request" | Return sections related to 38.423-8.2.1 (Handover Preparation) |
| "bearer setup during handover" | Return sections on Handover Request and PDU Session setup in 38.423 |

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
| **ASN.1 definition sections** | PL-style code embeds poorly. Look up definition names in Phase-3. | [P7-V10] (applies to 38.423) |
| Binary images and figures | The text extractor does not process binary content | Captions are included |
| Foreword | Common boilerplate across TS documents | One per TS |
| Change History table | Version history adds search noise | One table per TS |
| References section (Section 2) | The list of TS references adds search noise | References in body text are included |
| Void sections | No body text | [P7-V02]. Only the title is stored in the Phase-3 graph database. |

> **RAN3-specific exclusion:** ASN.1 definition sections (dash-prefixed headings) are excluded in RAN3. RAN1 does not have this exclusion. See [P7-V10] for the observed count.
>

---

### 1.6 KG integration patterns

| Pattern | Description | Example | Scenarios |
| --- | --- | --- | --- |
| **Vector search alone** | Semantic search without the KG | Search “handover request” and return relevant sections | 1, 2, 7 |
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

### 1.8.1 ASN.1 definition section exclusions

| Item | Description |
| --- | --- |
| **Previous decision (superseded)** | Exclude ASN.1 definition sections (headings prefixed with `–`, [P7-V10]) from chunking |
| **🟢 Current decision** | Index ASN.1 IE body text in a separate ASN.1 IE collection. Keep only headings and metadata in the main collection. See the load results for specifications covered and IE counts. |
| **Rationale** | ASN.1 body text in PL style is code. It embeds poorly with natural-language models and adds search noise. |
| **Trade-off** | A search for an ASN.1 definition name cannot return a direct result. Look up definition names in the Phase-3 KG instead. |
| **Alternative considered** | Chunk only the definition name and its natural-language comments. Decide after testing this option during implementation. |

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
| Inputs | RAN3 protocol-layer TS documents (see the list below) |
| Format | DOCX (official 3GPP template) |
| Version | One version (the latest) |
| PoC scope | None. The full scope is small enough for a PoC. |

| TS number | Title | File | Interface |
| --- | --- | --- | --- |
| 38.401 | NG-RAN; Architecture description | 38401-j00.docx | Architecture |
| 38.410 | NG-RAN; NG general aspects and principles | 38410-j20.docx | NG |
| 38.411~38.414 | NG layer 1~data transport | 384xx-j00.docx | NG |
| 38.413 | NG Application Protocol (NGAP) | 38413-j00.docx | NG (ASN.1) |
| 38.415 | PDU Session User Plane protocol | 38415-j10.docx | NG UP |
| 38.420 | Xn general aspects and principles | 38420-j00.docx | Xn |
| 38.421~38.424 | Xn layer 1~data transport | 384xx-j00.docx | Xn |
| 38.423 | Xn Application Protocol (XnAP) | 38423-j00.docx | Xn (ASN.1) |
| 38.425 | Xn user plane protocol | 38425-j00.docx | Xn UP |
| 38.455 | NRPPa (NR Positioning Protocol A) | 38455-j00.docx | LMF↔NG-RAN (Positioning) |
| 38.460~38.463 | E1 general aspects~E1AP | 384xx-j00.docx | E1 |
| 38.470 | F1 general aspects and principles | 38470-j00.docx | F1 |
| 38.471~38.474 | F1 layer 1~data transport | 384xx-j00.docx | F1 |
| 38.473 | F1 Application Protocol (F1AP) | 38473-j00.docx | F1 (ASN.1) |
| 38.475 | F1 interface user plane protocol | 38.475-030 cl.docx | F1 UP |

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

RAN3 TS documents reuse the mapping in the Phase-3 specification §3.1. See its heading style to level table.

| Heading style | Level | Description | Notes |
| --- | --- | --- | --- |
| Heading 1 | 1 | Top-level body section | All TS documents |
| Heading 2 | 2 | Subsection | All TS documents |
| Heading 3 | 3 | Subsection | All TS documents |
| Heading 4 | 4 | Subsection | Most common |
| Heading 5 | 5 | Subsection | Some TS documents |
| Heading 6 | 6 | (Fallback mapping) | Zero observed in RAN3. Retained in the parser for inputs from other WGs. |
| Heading 7 | 7 | (Fallback mapping) | Zero observed in RAN3. Retained in the parser for inputs from other WGs. |
| **Heading 8** | **1 (Annex)** | **Annex title** | All TS documents. Maps to level 1. |

> This is the same mapping as Phase-3 specification §3.1. Count the levels on parsed Section objects to obtain the distribution. [P7-V06] is the split threshold, not a distribution.
> Observed RAN3 levels are 1–5 only. The Heading 6 and 7 entries match the fallback mappings retained by the Phase-3 TS parser.
>

---

### 2.3 Section categories and counts

### 2.3.1 Categories for all sections

| TS | Total | Foreword | References | Change History | Void | ASN.1 | Container | **Eligible for chunking** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 38.460 | 54 | 1 | 1 | 1 | 0 | 0 | [measure] | [measure] |
| 38.401 | 604 | 1 | 1 | 1 | 5 | 0 | [measure] | [measure] |
| 38.410 | 91 | 1 | 1 | 1 | 0 | 0 | [measure] | [measure] |
| 38.411 | 546 | 1 | 1 | 1 | 1 | 0 | [measure] | [measure] |
| 38.473 | 127 | 1 | 1 | 1 | 7 | 0 | [measure] | [measure] |
| 38.455 | 74 | 1 | 1 | 1 | 0 | 0 | [measure] | [measure] |
| 38.413 | 327 | 1 | 1 | 1 | 7 | 0 | [measure] | [measure] |
| 38.415 | 104 | 1 | 1 | 1 | 0 | 0 | [measure] | [measure] |
| 38.420 | 136 | 1 | 1 | 1 | 0 | 0 | [measure] | [measure] |
| 38.423 | 1,049 | 1 | 1 | 1 | 21 | **0** | [measure] | [measure] |
| 38.470 | 67 | 1 | 1 | 1 | 0 | 0 | [measure] | [measure] |
| 38.471 | 62 | 1 | 1 | 1 | 0 | 0 | [measure] | [measure] |
| 38.472 | 147 | 1 | 1 | 1 | 1 | 0 | [measure] | [measure] |
| 38.475 | 46 | 1 | 1 | 1 | 0 | 0 | [measure] | [measure] |
> “Total” counts all DOCX heading sections, including Foreword ([P7-V01]).
>
> The parser excludes Foreword, References, and Change History during parsing.
> It further excludes void sections [P7-V02], ASN.1 sections [P7-V10], and container sections [P7-V03].
>
> Chunk total: **[P7-V05] chunks**, including splits of oversized sections [P7-V04].
>

### 2.3.2 Exclusion rules

The table preserves the original design categories. The current `detect_void_sections` function selects sections with a void title or whose nonempty body paragraphs are all void markers. It retains sections where `void` merely appears somewhere in body text.

| Category | Identification rule | Reason for exclusion |
| --- | --- | --- |
| **Foreword** | Heading contains "Foreword" | Boilerplate shared across TS documents |
| **References** | Section number is "2" and text contains "Reference" | List of referenced TS documents adds search noise |
| **Void** | Heading or body text contains "void" (case-insensitive substring match) | Deleted section with no body text |
| **Change History** | Heading contains "Change history" | Version history table |
| **ASN.1 definition** | Section heading starts with an en dash (`–`) or a hyphen (`-`). Scoped to 38.423. | PL-style code is unsuitable for embedding |
| **Container** | Zero characters of body text and zero characters of table text (after the five exclusions above) | Structural section that contains only subsections |

> Apply exclusions in this order: Foreword → References → Void → Change History → ASN.1 → container. Once a section is excluded, the later checks skip it.
>

> **Difference from RAN1:** This design adds the ASN.1 check for 38.423. See [P7-V10] for the excluded count.
>

---

### 2.4 Token distribution

### 2.4.1 Token counts by TS

See Appendix A for token counts and proportions by TS. 38.423 (XnAP) and 38.413 (NGAP) account for more than half of the tokens. In both documents, IE and PDU definitions account for a large share. 38.401 (Architecture) and 38.473 (F1AP) are next. RAN3 has no distinct dash-prefixed headings for ASN.1 definitions ([P7-V10]=0), so the proportions cover all body text including IE and PDU definitions.

### 2.4.2 Distribution of section sizes by tokens

Sections range from short definitions to oversized sections. Very short sections yield poor standalone embeddings. Split oversized sections [P7-V04]. RAN3 TS documents divide content into individual protocol procedures, so few sections exceed the threshold. Appendix A reports counts by size.

### 2.4.3 Oversized sections (10,000+ tokens)

Oversized sections are concentrated in IE Definitions (9.4.5/9.3.5) and PDU Definitions (9.4.4/9.3.4). The interface protocol TS documents (38.413/423/473/455) group message IE definitions into a single large section. 38.473 (F1AP) has the largest share, followed by 38.423 (XnAP), 38.413 (NGAP), and 38.455 (NRPPa). See Appendix A for sectionIds, token counts, and the distribution by TS ([P7-V04]).

---

### 2.5 Parsing terms
| Term | Definition | Example | Applicable TS |
| --- | --- | --- | --- |
| **Heading** | Word style applied to a section title. Observed RAN3 body headings use Heading 1–5, and annexes use Heading 8. Heading 6 and 7 are parser fallbacks, with zero observed cases. | Heading 4 → level 4 | All |
| **TH/TF styles** | Dedicated styles for table and figure captions. Table captions use Style=TH and figure captions use Style=TF. | Table: Style=TH, Figure: Style=TF | All |
| **PL style** | Dedicated style for an ASN.1 code paragraph (38.423) | `PL` → ASN.1 code paragraph | 38.423 |
| **Section with a letter suffix** | A section inserted between existing numbers, using a lowercase suffix (a or b) | 9.3.1.50a and similar | 38.413/423/473 and others |
| **Container section** | A structural section with only subsections and no body text. It does not need a chunk. | "8 Elementary procedures" → 8.1, 8.2... | All |
| **Oversized section** | A section of at least 10,000 tokens that must be split | 38.473-9.4.5 IE Definitions (example of an oversized section. See Appendix A for tokens.) | 38.413/423/473/455 (see the P7-V04 distribution) |
| **ASN.1 definition section** | Heading prefixed with an en dash (`–`) followed by PL-style body text. Candidate ASN.1 attachment for 38.423/413/473. | Format `– XnAP-PDU` (observed RAN3 count P7-V10=0) | None in RAN3 38.4xx |

---

### 2.6 Special elements

| Element | Total count | Detection | Vector database handling |
| --- | --- | --- | --- |
| **Tables** | (See Appendix A for the distribution) | XML `w:tbl` element | Extract cell text and include it in the section chunk |
| **Table captions** | (See Appendix A for the distribution) | Style=TH, starts with "Table" | Include caption text in the section chunk |
| **Figure captions** | (TF style, see Appendix A for the distribution) | Style=TF, starts with "Figure" | Include caption text in the section chunk |
| **Binary images and figures** | [measure] (w:drawing, w:pict) | XML w:drawing or w:pict element | Excluded. Include captions only. |
| **Equations (OMML or equation objects)** | 22 equations in 4 TS documents (§2.6.4) | XML m:oMath and m:oMathPara elements, and OLE objects in `w:object` with a `Equation.*` ProgID | Convert to linear notation and include it in place (§2.6.4) |
| **ASN.1 (PL style)** | 38.423 Style=PL paragraphs | Style=PL | Exclude full definition sections |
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
| Scope | 38.423 only. Other TS documents in scope have no dash-prefixed headings. |
| Excluded content | The heading and all its PL and Normal paragraphs (the entire section) |
| Count | See [P7-V10] |

> Exclude the full ASN.1 definition section. On detecting a dash at the start of the heading, skip the heading and all its body text.
>
> **Why document a rule with zero observed cases?** RAN3 38.4xx specifications put ASN.1 only in PL-style code paragraphs, so no dash-prefixed headings were observed ([P7-V10]=0). Some TS documents in RAN1/2/4/5, particularly LTE specifications such as 36.413, may use dash-prefixed headings. The parser defines this fallback so it can exclude such content consistently when an input from another WG appears. The decision in §1.8.1 follows the RAN1 design rationale.
>

### 2.6.4 Process equations

| Handling | Description |
| --- | --- |
| OMML equations | Convert to linear notation and insert in the original position within the paragraph or table cell. Skip tracked deletions inside `w:del`. |
| Equation objects (OLE, Equation Editor 3, MathType) | Decode the object's MTEF and insert the equation in linear notation. If decoding fails or its characters differ from the preview, use the preview characters instead. Skip previews that are not equations. |
| Surrounding text | Include explanatory body text such as "where X is..." and "The value is given by...". |
| Equation counts | 38.473: 12. 38.455: 5. 38.423: 4. 38.401: 1. The other 20 TS documents have zero. |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in place within section bodies, table cells, and captions. Read section headings with `docx_text.final_text`. Read searchable body text, tables, and captions with the style-aware `ts_search_renderer`. Each reading path determines how to handle deleted equations |
| **Rationale** | Omitting equations removes subscripted and superscripted identifiers that appear nowhere else in a chunk. The measurement covered all 24 TS documents read by the parser. Four contained equations. Of 22 equations not marked as deleted (15 OMML, 7 equation objects), 19 had subscripted or superscripted identifiers. In 7 of those equations, at least one such identifier did not occur outside equations in its document (body, tables, footnotes, or endnotes). Counting identifiers separately by document, 3 of 12 (25.0%) appeared only in equations. In 38473-j00.docx, 1 of 7 identifiers (`RBstart`) appeared only in its 12 equations. Queries for identifiers like this cannot locate the definition or calculation if the equations are omitted. |
| **Measurement method** | An occurrence outside equations was counted when the identifier was present as a substring after removing whitespace, or when its exact linear notation appeared outside equations. This broad rule makes the equation-only count conservative. Because the measurement covers entire documents, it includes equations in sections the parser does not chunk, including Foreword, References, and Change History. |
| **Storage** | No separate equation output file (§3.6). Equation text appears only in the chunk text. |

---

### 2.7 TS characteristics at a glance

| TS | Key characteristics | Embedding considerations |
| --- | --- | --- |
| **38.460** | E1 general aspects and principles | Very few tokens |
| **38.401** | NG-RAN Architecture description. Many figures. | Figure captions are important for descriptions of architecture and function allocation. |
| **38.410** | NG general aspects and principles | General principles and procedures for the NG interface |
| **38.411** | NG layer 1 (NG transport) | Short transport-layer specification |
| **38.473** | F1AP, F1 Application Protocol | Procedures and IE/PDU definitions. Five oversized sections (IE, PDU, and constants). |
| **38.455** | NRPPa (NR Positioning Protocol A) | Positioning protocol with large IE definition sections |
| **38.413** | NGAP (NG Application Protocol). Two oversized sections (IE and PDU). | Procedures and IE/PDU definitions for messages between the AMF and an NG-RAN node |
| **38.415** | NG-U PDU Session User Plane protocol | GTP-U extension headers, PDU Session indicators, and more |
| **38.420** | Xn general aspects and principles | General principles for the gNB-to-gNB interface |
| **38.423** | **XnAP, Xn Application Protocol. Largest TS.** | IE/PDU definitions and procedures. Four oversized sections. |
| **38.470** | F1 general aspects and principles | General principles for the F1 interface between gNB-CU and gNB-DU |
| **38.471** | F1 layer 1 (F1 transport) | F1 physical-layer transport |
| **38.472** | F1 signalling transport | F1 signalling transport based on SCTP |
| **38.475** | F1 interface user plane protocol | F1-U GTP-U and user-plane frame formats |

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
| Under 10,000 (most sections) | One chunk per section |
| **10,000 or more ([P7-V04])** | **Split required** (see 3.1.3) |

### 3.1.3 Split oversized sections

Split oversized sections ([P7-V04]) above [P7-V06] as follows:

| Item | Value | Notes |
| --- | --- | --- |
| Split piece size | [P7-V07] | Adjustable to the embedding model's maximum input length |
| Overlap | [P7-V08] | Retains context across pieces. Adjustable after implementation tests. |

> Retain the original sectionId for every piece of an oversized section. Use chunkId to distinguish the pieces.
>

---

### 3.2 Chunk-size limits

| Item | Value | Applies to | Notes |
| --- | --- | --- | --- |
| Minimum chunk size | [P7-V09] | All chunks | Consider merging below this size (see 3.9.1) |
| **Split threshold** | **[P7-V06]** | **Evaluated per section** | **Only sections above the threshold are eligible for splitting. Adjustable after implementation tests.** |
| Split piece size | [P7-V07] | Split chunks | Target size for each piece of an oversized section |
| Overlap | [P7-V08] | Between split chunks | Retains context |
| HARD_MAX (absolute limit) | [P7-V12] tokens | All chunks | Force a split by row or character when a single paragraph exceeds HARD_MAX. Adjustable when changing models. |

> **Why HARD_MAX exists:** Some paragraphs, including tables with many rows, exceed the embedding model's input limit and cannot be handled by splitting only on paragraph boundaries. HARD_MAX sets an absolute limit. Above it, split by row or character. See [P7-V12] for the value and revalidate it when changing the embedding model.
> **Separate ASN.1 collection:** See §1.8.1. Load ASN.1 IEs from 38.413/38.423/38.473 into a dedicated WG collection for ASN.1 IEs. The RAN3 proof of concept had 2,995 IEs (Appendix A [P7-V13], `ran3_ts_asn1_chunks`). A separate collection for IE field descriptions does not apply to RAN3 because 38.4xx uses different header patterns from 38.331 ([P7-V14]). Neither does a separate capability-row collection, because the 38.306 format is absent ([P7-V15]).

---

### 3.3 Metadata schema

Each chunk has the following metadata.

| Field | Type | Description | Example | Purpose | Phase-3 KG counterpart |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | Unique chunk ID | "38.423-8.2.1.2-001" | Retrieval and updates | - |
| **sectionId** | String | Unique section ID used to join to the KG | "38.423-8.2.1.2" | **Join to KG** | Section.sectionId |
| **specNumber** | String | TS number | "38.423" | Filtering | Spec.specNumber |
| **sectionNumber** | String | Section number | "8.2.1.2" | Filtering and sorting | Section.sectionNumber |
| **sectionTitle** | String | Section title | "Successful Operation" (under Handover Preparation) | Display in search results | Section.title |
| **level** | Integer | Section depth (heading level) | 4 | Filtering | Section.level |
| **parentSectionId** | String | Parent section ID | "38.423-8.2.1" | Hierarchy traversal | Section → parentSection |
| **tokenCount** | Integer | Chunk token estimate (len(text)//4) | 510 | Identify chunk size | - |
| **chunkIndex** | Integer | Order of a split chunk | 1 | Reference | — |
| **totalChunks** | Integer | Total chunks from this section | 1 | Check whether it was split | — |
| **text** | String | Chunk body text passed to the embedding model | "Illustrative procedure summary" | **Semantic search** | - |

> **chunkId format:** `{sectionId}-{chunkIndex:03d}`
> - Unsplit: `38.413-8.3.3.2-001`
> - Split: `38.473-9.4.5-001`, `38.473-9.4.5-002`, ... (pieces of the oversized IE Definitions section)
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

sectionId: "38.423-8.2.1.2"   ──────→   (Section {sectionId: "38.423-8.2.1.2"})
specNumber: "38.423"                                │
sectionNumber: "8.2.1.2"                            ├── :belongsToSpec → (Spec {specNumber: "38.423"})
sectionTitle: "Successful Operation"                ├── :hasSubSection → (Section ×N)
level: 4                                            ├── :parentSection → (Section "38.423-8.2.1")
parentSectionId: "38.423-8.2.1"                     ├── :referencesSection → (Section ×M)
chunkIndex: 1                                       ├── :containsTable → (TSTable ×K)
totalChunks: 1                                      └── :containsFigure → (TSFigure ×J)
```

---

### 3.5 Storage examples
### 3.5.1 Ordinary section (not split)

38.423 Section 8.2.1.2, "Successful Operation" (Handover Preparation, about 10,400 tokens, needs splitting but illustrates ordinary procedure text):

> Illustrative unsplit example with paraphrased text: 38.413 Section 8.3.3.2, "Successful Operation" (UE Context Release, about 1,200 tokens).

```json
{
  "chunkId": "38.413-8.3.3.2-001",
  "sectionId": "38.413-8.3.3.2",
  "specNumber": "38.413",
  "sectionNumber": "8.3.3.2",
  "sectionTitle": "Successful Operation",
  "level": 4,
  "parentSectionId": "38.413-8.3.3",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "Example summary: during UE context release, the AMF sends UE CONTEXT RELEASE COMMAND to the NG-RAN node."
}
```

### 3.5.2 Oversized section (split)

38.473 Section 9.4.5, "Information Element Definitions" (example of an oversized IE definition section. See Appendix A for token and chunk counts.):

Metadata for the fifth chunk:

```json
{
  "chunkId": "38.473-9.4.5-005",
  "sectionId": "38.473-9.4.5",
  "specNumber": "38.473",
  "sectionNumber": "9.4.5",
  "sectionTitle": "Information Element Definitions",
  "level": 3,
  "parentSectionId": "38.473-9.4",
  "chunkIndex": 5,
  "totalChunks": 40,
  "text": "..."
}
```

### 3.5.3 Very short section

38.460 Section 5, "General" (under approximately 50 tokens, E1 general aspects), with paraphrased sample text:

```json
{
  "chunkId": "38.460-5-001",
  "sectionId": "38.460-5",
  "specNumber": "38.460",
  "sectionNumber": "5",
  "sectionTitle": "General",
  "level": 1,
  "parentSectionId": null,
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "Example summary: E1 connects the gNB-CU-CP and gNB-CU-UP."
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

> Eligible sections = total ([P7-V01]) minus Foreword/References/CH, void ([P7-V02]), ASN.1 ([P7-V10]), and containers ([P7-V03]).
> Splitting oversized sections ([P7-V04]) creates additional chunks. One oversized section yields N chunks, where N = body tokens / [P7-V07].
> Total chunks: [P7-V05]
>
> **How the baseline counts were calculated:**
> - [P7-V01]: Sections recognized by the Phase-7 parser. The total may differ slightly from the Phase-3 parser's count because the inclusion criteria differ.
> - [P7-V02] + [P7-V03] + [P7-V10] + the sections excluded for Foreword/References/CH gives the total excluded count.
> - Add pieces split from [P7-V04] oversized sections to obtain [P7-V05], matching Qdrant's points_count.
> - See the baseline figures in Appendix A for each [P7-Vxx] value.
>

---

### 3.8 Qdrant collection design

| Item | Value | Notes |
| --- | --- | --- |
| Collection name | WG TS Section VDB | Separate from the Phase-6 `WG TDoc VDB` |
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
| **Trade-off** | Most results have totalChunks=1, but the field is important for oversized sections ([P7-V04]). |

### 3.9.4 Exclude ASN.1 definitions at section level

| Item | Description |
| --- | --- |
| **Decision** | Exclude whole ASN.1 definition sections ([P7-V10]), rather than filtering out only PL paragraphs. |
| **Rationale** | The body of an ASN.1 definition section is PL code. Normal paragraphs are often ASN.1 comments as well. Filtering the whole section keeps it out of the main index. |
| **Trade-off** | Any natural-language comments in the ASN.1 definition are excluded along with the code. |
| **Alternative** | Extract only the ASN.1 comments into their own chunks. The expected benefit does not justify the added complexity. |

### 3.9.5 Use a single Qdrant collection

| Item | Description |
| --- | --- |
| **Decision** | Store all RAN3 TS documents in one collection (WG TS Section VDB). |
| **Rationale** | There are few points ([P7-V05]). Splitting by TS would add management overhead. |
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
| Scope | All RAN3 TS documents |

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
| 1-1 | "F1AP UE Context Setup" | Subsections of 38.473-8.3 (F1AP UE Context) | Recall@10 |
| 1-2 | "NGAP Initial UE Message" | Subsections of 38.413-8.6 (NAS Transport) | Recall@10 |
| 1-3 | "NG-U PDU Session User Plane" | Relevant sections in 38.415 | Recall@10 |
| 1-4 | "NGAP UE Context Release" | Subsections of 38.413-8.3.3 | Recall@10 |
| 1-5 | "Xn Handover Preparation" | Subsections of 38.423-8.2.1 (Handover Preparation) | Recall@10 |
| 1-6 | "NG-RAN architecture overview" | Subsections of 38.401-4 | Recall@10 |

### Scenario 2. Combine TS number and technical keyword (vector search and metadata filters)

| # | Test question | Filter | Expected section | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "handover" | specNumber=38.423 | Subsections of 38.423-8.2.1 (Handover Preparation) | Recall@5 |
| 2-2 | "PDU Session Resource Setup" | specNumber=38.413 | Subsections of 38.413-8.2.1 | Recall@5 |
| 2-3 | "positioning" | specNumber=38.455 | Relevant sections in 38.455 (NRPPa) | Recall@5 |
| 2-4 | "QoS flow" | specNumber=38.413 | Sections related to QoS Flow IEs in 38.413 | Recall@5 |

### Scenario 3. Navigate the section hierarchy and retrieve body text (KG → vector search)

> Run these tests after connecting the Phase-3 Neo4j instance.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 3-1 | Find subsections of 38.423-8.2 in the KG and retrieve each one's body text from the vector database | Body text of subsections 8.2.1 through 8.2.N (XnAP Mobility procedures) | 100% mapping |
| 3-2 | Find subsections of 38.413-8 in the KG and retrieve each one's body text from the vector database | Body text of subsections 8.1 through 8.x (NGAP Elementary procedures) | 100% mapping |
| 3-3 | Find subsections of 38.401-4 in the KG and retrieve each one's body text from the vector database | Body text of subsections 4.1 through 4.x (NG-RAN Architecture) | 100% mapping |

### Scenario 4. Search across TS documents using references (KG → vector search)

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 4-1 | Follow referencesSection from 38.423-8.2.1.2 in the KG and retrieve body text from the vector database | Referenced sections, including those in 38.413 | Check relevance |
| 4-2 | Follow referencedBySection from 38.401-4.2 in the KG and retrieve body text from the vector database | Body text of the referencing sections | Check relevance |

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

| # | Test question | Expected section | Success criterion |
| --- | --- | --- | --- |
| 7-1 | "핸드오버 절차" (Korean for “handover procedure”) | Subsections of 38.423-8.2.1 (Handover Preparation) | Recall@10 |
| 7-2 | "측위 프로토콜" (Korean for “positioning protocol”) | Relevant sections in 38.455 (NRPPa) | Recall@10 |
| 7-3 | "how target gNB handles handover request" | Relevant to 38.423-8.2.1.2 (Successful Operation) | Recall@10 |
| 7-4 | "PDU session setup during handover" | Sections on Handover Request and PDU Session in 38.413/38.423 | Recall@10 |

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.423" | "XnAP" | Return only 38.423 sections | 100% filter accuracy |
| F-2 | specNumber="38.413" | "NGAP" | Return only 38.413 sections | 100% filter accuracy |
| F-3 | level=1 | "protocol" | Return only level 1 sections | 100% filter accuracy |
| F-4 | specNumber="38.455" | "positioning" | Return only 38.455 (NRPPa) sections | 100% filter accuracy |

---

### 4.5 Edge cases

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Nonexistent keyword "xyzabc123" | No results or very low similarity | Similarity < 0.3 |
| E-2 | Very common keyword "the UE shall" | Many sections (noise) | Check the level of noise. |
| E-3 | A TS number by itself, "38.423" | Whether relevant sections are returned | Verify search behavior |
| E-4 | Long natural-language query: "In NG-RAN, how does the source gNB initiate handover to the target gNB over Xn?" | Return subsections of 38.423-8.2.1 (Handover Preparation) | Recall@10 |
| E-5 | Search chunks from an oversized section: "Information Element definition" | Return relevant split chunks from IE Definitions, such as 38.473-9.4.5 or 38.423-9.3.5 | Check the relevant chunkIndex |
| E-6 | Search for a RAN3 IE or PDU name: "HandoverRequest message IE" | RAN3 P7-V10=0 (no separate dash-prefixed headings extracted). Return the XnAP IE definition section (38.423-9.3.5) or the procedure section (38.423-8.2.1.2). | Return a relevant section |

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
=== Phase-7 TS vector database validation results (RAN3) ===

[Summary]
- Total test cases: (see §4.10)
- Passed: X cases (X%)
- Failed: X cases (X%)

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
| **Hardware and software engineers** | Check procedure details for protocol implementation | "How does the NGAP Initial UE Message procedure work?" |
| **Standards engineers** | Compare TS body text with TDoc proposals | "Which TDoc proposals are related to this section?" |
| **Strategy and planning** | Identify specifications for a technical area | "Summarize the specifications related to Xn handover." |
| **IP and patents** | Identify the TS clause relevant to a claim | "Where are the F1AP UE Context Setup IEs defined?" |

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
| LLM-001 | HW/SW | "Explain the NGAP NG Setup procedure." | Subsections of 38.413-8.7 (NG Setup) | "NG-RAN node sends NG SETUP REQUEST to the AMF. The AMF replies with NG SETUP RESPONSE." |
| LLM-002 | HW/SW | "What does the target NG-RAN node do when it receives an XnAP Handover Request?" | 38.423-8.2.1.2 (Successful Operation, Handover Preparation) | "The target NG-RAN node reserves resources and replies with HANDOVER REQUEST ACKNOWLEDGE." |
| LLM-003 | IP and patents | "Where are the IEs for F1AP UE Context Setup defined?" | 38.473-9.4.5 (Information Element Definitions) | "Specifications for the IEs included in UE Context Setup Request and Response." |
| LLM-004 | Strategy and planning | "Summarize the NG-RAN protocol stack." | Subsections of 38.401-4 | "Control plane: NGAP (NG), XnAP (Xn), F1AP (F1), and E1AP (E1). User plane: NG-U (38.415), F1-U (38.475), and Xn-U (38.425)." |
| LLM-005 | HW/SW | "Xn 핸드오버 준비 절차를 설명해줘" (Korean for “explain the Xn handover preparation procedure”) | Subsections of 38.423-8.2.1 (Handover Preparation) | "Source NG-RAN node sends HANDOVER REQUEST, then the target reserves resources and sends an ACK." |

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

> **What was measured:** Appendix A [P7-V11] reports 5/5 (100%) on five questions for **Scenario 1 (technical keyword search)**. The other categories in §4.3–4.9 form a design catalog and were outside the scope of the Phase-7 CQ run. See the table below in §4.10.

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
> Stages 2–3 (require Phase-3): K and scenarios 3, 4, and 6.
> Stage 4 (requires Phase-6): Scenario 5.
> Stage 5 (LLM answers): LLM answer quality.
> Stage 6: compile validation results into a report.
>

**Measured pass rates by scenario** (updated after implementation):

| Category | Measured result |
| --- | --- |
| Scenario 1. Technical keyword search | See Appendix A [P7-V11] |

> Record pass rates for the remaining categories (2, 3, 4, 5, 6, 7, F, E, K, and LLM) by stage after their dependencies are met.

---

### 4.11 Design decisions

### 4.11.1 Split validation into stages

| Item | Description |
| --- | --- |
| **Decision** | Split validation into six stages and run them as their dependencies become available. |
| **Rationale** | Phase-7 alone can run the Stage 1 tests (see §4.10). Core functionality can be validated before the KG or Phase-6 integration is ready. |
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
> Preserve the historical measurements below. Record the input scope, date, and model results of new local runs separately.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P7-V01 | Total sections recognized by the parser | 3,996 | Measured for RAN3 (parse_summary.json totalSections), across 24 TS documents |
| P7-V02 | Void sections | 155 | Measured for RAN3 (sum of perSpec.excludedVoid). Historical title/body "void" matching. |
| P7-V03 | Container sections | 527 | Measured for RAN3 (sum of perSpec.excludedContainer), with zero characters in body and tables |
| P7-V04 | Oversized sections (10K+) | 12 | Measured for RAN3: 38.473: 5, 38.423: 4, 38.413: 2, 38.455: 1 |
| P7-V05 | Total chunks | 3,560 | RAN3 remeasurement. Qdrant `ran3_ts_sections` had points_count=3,560 (curl http://localhost:6333/collections/ran3_ts_sections). The 31-point increase from the previous 3,529 reflects cumulative Phase-11 incremental updates. |
| P7-V06 | Split threshold | 10,000 tokens | §3.2. Sections above this value were eligible for splitting. |
| P7-V07 | Split piece size | 2,000 tokens | §3.1.3. Adjustable to the embedding model. |
| P7-V08 | Overlap | 100 tokens | §3.1.3. Preserves context across pieces. |
| P7-V09 | Minimum chunk size | 50 tokens | §3.2. Consider merging smaller chunks. |
| P7-V10 | ASN.1 definition section count | 0 | Measured for RAN3 (totalASN1Excluded=0). The RAN3 TS documents (38.4xx) had no separate dash-prefixed headings to extract. |
| P7-V11 | CQ pass rate | 5/5 (100%) | Measured (`logs/tsg/RAN/formal/RAN3/phase-7/cq_search_results.json`, `metadata.totalCQs=5, passCount=5, passRate=100.0`). The RAN3 Phase-7 CQ dataset covered five Scenario 1 keyword questions only. The other scenarios in §4.3–4.9 were design examples and outside the scope of that CQ run. |
| P7-V12 | HARD_MAX (absolute limit) | 6,500 tokens | §3.2. Adds margin below the embedding model's 8,192-token limit. A paragraph exceeding this value is split by row or character. Adjustable when changing the embedding model. |
| P7-V13 | Separate ASN.1 IE body text collection | `ran3_ts_asn1_chunks` 2,995 chunks | Exclude NGAP/XnAP/F1AP ASN.1 IE SEQUENCE and CHOICE definitions in 38.413/38.423/38.473 from the main `ts_sections` collection. Load them into the separate collection (`docs/tsg/build/standards/extraction_policy.md` §1.3). RAN3 places ASN.1 in PL-style code paragraphs, so the dedicated collection is necessary for searching its body text. |
| P7-V14 | Separate IE field description collection | (Not applicable) | The review found different patterns in RAN3 38.4xx DOCX files and RAN2 38.331, including the absence of the `<IE name> field descriptions` heading. A separate collection was not used. Revisit after examining the patterns. |
| P7-V15 | Separate collection for capability rows | (Not applicable) | The review found no 38.306-style capability tables in RAN3. A separate collection was not used. |
