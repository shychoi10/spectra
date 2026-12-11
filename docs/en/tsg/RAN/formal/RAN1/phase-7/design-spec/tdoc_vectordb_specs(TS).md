> Scope: This document preserves the design and validation criteria for searching TS section text, alongside observations from the build. See [implementation and counts](../README.md) and [validation procedure and evidence](../step3_validation.md) for current procedures and recorded comparisons.

Body text, context, and equation examples use placeholders or synthetic values to illustrate field structure. Each user downloads source documents and produces parsed outputs locally. Historical build counts apply to the recorded scope.

# **Phase-7: Build the TS Vector Database**

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-7/design-spec/tdoc_vectordb_specs(TS).md)

## Step 0. Background

### 0.1 Problem statement

| Phase | Stored content | Role in search |
| --- | --- | --- |
| Phase-3 | TS section structure, table and figure metadata, and references | Browse section structure and relationships |
| Phase-6 | Semantic search over original TDoc text | Search contribution body text |
| **Phase-7** | **Semantic search over TS section body text** | **Search specification section text** |

> Phase-3, the TS ontology, stores **structural information** such as section IDs, titles, hierarchy, and references. It does not store the body text that defines technologies, describes procedures, or explains equations.
>
>
> Phase-7 stores this body text in the vector database so it can be searched by meaning.
>

### 0.2 What this phase adds

| Existing structural navigation | Body text search added by Phase-7 |
| --- | --- |
| Find a section by title or number (Phase-3) | Search section **body text** semantically (Phase-7 alone) |
| Follow references between TS documents (Phase-3) | Read **the referenced section's contents** (Phase-3 and Phase-7) |
| Locate a section by ID (Phase-3) | Find **related sections automatically** from technical keywords (Phase-7 alone) |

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
          ┌───────────────┼───────────────┐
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
| Input documents | TDoc DOCX (see Phase-6 Appendix A) | TS DOCX ([P7-V10] documents) |
| Document type | Less structured company contributions | Structured official 3GPP specifications |
| Document structure | Varies by document | Strict hierarchy with Heading 1–6 |
| KG join key | tdocNumber | sectionId |
| Chunk unit | Section or full document | Section (fixed) |
| Metadata | Meeting, company, release, document type | TS number, section number, level, title |
| Index scope | See Phase-6 Appendix A | All [P7-V10] documents (see §2.4.1 for token counts) |
| Proof-of-concept scope | RAN1#120 (see Phase-6 [P6-V01]) | None. All [P7-V10] documents fit together. |
| Qdrant collection | Separate collection | Separate collection |

> Phase-7 indexes all [P7-V10] TS documents together without a separate proof-of-concept subset. See §2.4.1 for token counts.
>

---

### 1. Terminology

Phase-7 uses two groups of terms.

### Existing terms defined by the Phase-3 ontology

| Term | Definition | Phase-3 reference |
| --- | --- | --- |
| **TS** | Technical Specification, an official 3GPP specification document | Spec class |
| **Section** | A unit of the TS hierarchy, synonymous with “Clause” | Section class |
| **sectionId** | Identifier for a body section, in the form `{specNumber}-{sectionNumber}` | Section.sectionId constructed with the source release |
| **TSTable** | A table in a TS | TSTable class |
| **TSFigure** | A figure in a TS | TSFigure class |
| **Void section** | A deleted section whose number is retained. It has no body text. | Section.isVoid |

### Terms introduced in Phase-7

| Term | Definition | Example |
| --- | --- | --- |
| Chunk | A searchable part of a document | One section typically produces one chunk |
| Embedding | Vector representation of text | |
| Semantic search | Search for similarity of meaning | "빔 관리" (beam management) → beam management |
| Hybrid search | KG and vector search together. In this design, “hybrid” means graph traversal in Neo4j plus semantic search in Qdrant, not dense plus sparse vector search. | Traverse the section hierarchy in the KG, then retrieve body text from the vector database |

> Step 2 (data sources) defines parsing terms in detail, including TF style, definition tables, container sections, oversized sections, and sections with letter suffixes.
>

---

### 2. Overview

| Item | Description |
| --- | --- |
| Main objective | Semantic search over TS section body text and natural-language answer generation |
| Intended users | Hardware and software engineers, standards engineers, strategy and planning teams, and IP specialists |
| Existing components | Neo4j (TS structure in Phase-3), Qdrant (TDoc body text in Phase-6) |
| New component | Qdrant (TS section body text) |
| Data source | [P7-V10] TS DOCX documents (see Appendix A notes for the inventory) |
| Scope | All [P7-V10] TS documents, with no separate proof-of-concept subset |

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
| TS documents outside RAN1, such as 36.xxx | Limit the scope to RAN1 |

---

## Step 1. Objectives and scope

---

### 1.1 Objective

| Item | Description |
| --- | --- |
| Main objective | Semantic search over TS section body text and natural-language answer generation |
| Intended users | Hardware and software engineers, standards engineers, strategy and planning teams, and IP specialists |
| **Scope** | **All [P7-V10] TS documents (see Appendix A notes for the inventory)** |
| Target version | One version (the latest) |
| Proof-of-concept scope | None. All [P7-V10] documents fit within this scope. |

### 1.2 User needs

| User | Main need | Example question |
| --- | --- | --- |
| **Hardware and software engineers** | Find detailed technology or procedures in TS text | "What is the PDSCH resource allocation procedure?" |
| **Standards engineers** | Check the relationship between TS body text and TDoc proposals | “Which TDoc proposals are related to this section?” |
| **Strategy and planning** | Find how the specifications define a technical area | "Show the specifications for beam management." |
| **IP and patent specialists** | Find TS clauses corresponding to a claim | "What is the calculation procedure for CSI feedback?" |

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
| "PDSCH resource mapping procedure" | Return body text from relevant sections such as 38.211-7.3.1 |
| "SRS frequency hopping" | Return relevant sections, including 38.211-6.4.1.4.3 and 38.214-6.2.1 |
| "HARQ-ACK codebook" | Return body text of subsections of 38.213-9.1 |

### Scenario 2: Combine the TS number with technical keywords

| Item | Description |
| --- | --- |
| **Description** | Search for a technical keyword within a specific TS |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | Vector search and metadata filters |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "power control" | specNumber=38.213 | Return body text of subsections of 38.213-7 |
| "CSI reporting" | specNumber=38.214 | Return body text of subsections of 38.214-5.2 |
| "modulation mapping" | specNumber=38.211 | Return body text of subsections of 38.211-5.1 |

### Scenario 3: Navigate the section hierarchy and search text

| Item | Description |
| --- | --- |
| **Description** | Navigate the section hierarchy in the graph database, then retrieve the relevant section body text |
| **Users** | Hardware and software engineers, strategy and planning |
| **Search method** | KG → vector search |
| **KG dependency** | Required (Phase-3 hasSubSection and parentSection relationships) |

| Example question | Expected result |
| --- | --- |
| "Resource allocation in subsections of 38.214 Section 5.1" | List subsections of 5.1 in the KG and retrieve their body text from the vector database |
| "Summarize the structure of 38.213 Section 9 and the content of its subsections" | Retrieve the hierarchy from the KG and each section's body from the vector database, then have the LLM summarize the results |

### Scenario 4: Search across specifications using citations

| Item | Description |
| --- | --- |
| **Description** | Retrieve body text for the sections that reference or are referenced by a given section |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | KG → vector search |
| **KG dependency** | Required (Phase-3 referencesSection and referencedBySection relationships) |

| Example question | Expected result |
| --- | --- |
| "Content of the 38.211 sections referenced by 38.214-5.1.6.2" | Read references from the KG and retrieve target section text from the vector database |
| "Summarize all sections that reference 38.211-6.3.1.5" | Read reverse references from the KG, retrieve body text from the vector database, and summarize it with the LLM |

### Scenario 5. Semantic search across TDoc and TS databases

| Item | Description |
| --- | --- |
| **Description** | Find TS sections similar to a TDoc proposal or search the other way around |
| **Users** | Standards engineers and IP specialists |
| **Search method** | Vector ↔ vector (Phase-6 ↔ Phase-7) |
| **KG dependency** | None. Uses embedding similarity, but requires the Phase-6 Qdrant instance. |

| Example question | Expected result |
| --- | --- |
| "Which TS sections are similar to this TDoc proposal?" | Embed the TDoc body and search the Phase-7 Qdrant collection for similar sections |
| "TDoc proposals related to CSI reporting in 38.214-5.2.2.1" | Embed the TS section body and search the Phase-6 Qdrant collection for similar TDocs |

> Scenario 5 requires Phase-6 and Phase-7 to use the same embedding model and compatible vector spaces. Similarity search finds candidate sections. Verify whether a proposal was adopted using its disposition and evidence from linked CRs and TS sources.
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
| "Which sections changed in recent CRs for 38.214?" | In the KG, follow Spec ← CRs → Section. Retrieve body text from the vector database. |
> Scenario 6 limitations:
• Only CRs with clausesAffected can link at section level ([P3-V05]).
• Other CRs link to the specification only (CR → Spec).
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
| "빔 관리" (Korean for beam management) | Return sections on beam management |
| "전력 제어" (Korean for power control) | Return sections on power control and TPC |
| "channel estimation for demodulation" | Return sections related to DM-RS |
| "how UE determines which slot to use" | Return sections on slot configuration and slot formats |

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

> **Priority:** High means the scenario runs with Phase-7 alone or only requires Phase-3 and is expected to be common. Medium requires a KG from another phase. Low requires another vector database and additional prerequisites.
>

---

### 1.5 Included and excluded content

### Include

| Item | Description | Notes |
| --- | --- | --- |
| Section body text | Technical definitions, procedures, parameter descriptions, and more | Primary search material |
| Text inside tables | Text in each table cell | Included in the chunk for its section |
| Table and figure captions | "Table 5.1.3.2-1: ...", "Figure 4.3.1-1: ..." | Included in the chunk for its section |
| Equations | Linearized equations and their explanatory context | Included in paragraphs in source order (§2.6.3) |
| Definition tables (38.215) | Uncaptioned 2×N tables defining measurements | Extract as section body text. A major content format in 38.215 (see §2.6 for prevalence). |
| Annex content | For example, 38.201 Annex A (Preferred mathematical notations) | Annex sections with content only |

### Exclude

| Item | Reason | Count or notes |
| --- | --- | --- |
| Binary images and figures | The text extractor does not process binary content | Captions are included |
| Foreword | Common boilerplate across TS documents | One per TS |
| Change History table | Version history adds search noise | One table per TS |
| References section (Section 2) | The list of TS references adds search noise | References in body text are included |
| Void sections | No body text | [P7-V02] sections. Only the title is stored in the Phase-3 graph database. |

---

### 1.6 KG integration patterns

| Pattern | Description | Example | Scenarios |
| --- | --- | --- | --- |
| **Vector search alone** | Semantic search without the KG | Search "PDSCH" and return relevant sections | 1, 2, 7 |
| **Vector search → KG** | Add structure from the KG after semantic search | Find a section, then retrieve its hierarchy path and related tables and figures | 1, 2, 7 (result enrichment) |
| **KG → vector search** | Use the KG to identify sections, then retrieve their text | Find subsections of Section 5.1 and retrieve each section's body | 3, 4, 6 |
| **Vector ↔ vector** | Search across the Phase-6 and Phase-7 Qdrant collections | Find TS sections similar to a TDoc proposal | 5 |

---

### 1.7 How these scenarios relate to Phase-6 retrieval

| Phase-6 scenario | Phase-7 counterpart | Notes |
| --- | --- | --- |
| 1. Technical keyword → TDoc | Scenario 1. Technical keyword → TS section | Both databases accept the same keywords |
| 2. Company and technology → TDoc | No direct counterpart | TS documents do not carry company metadata |
| 3. Resolution → original TDoc | Scenario 6. CR → TS section body text | Extend the path from resolution through CR to TS section |
| 4. Specification clause → TDoc | Scenario 3. Read the body text of a specification clause | Phase-6 finds TDocs that mention a clause. Phase-7 retrieves the clause itself. |
| 5. Semantic search → TDoc | Scenario 7. Semantic search → TS section | Same approach |

---

### 1.8 Design decisions

### 1.8.1 Priority for Scenario 5 (cross-database search)

| Item | Description |
| --- | --- |
| **Decision** | Assign low priority |
| **Rationale** | This scenario needs the same embedding model as Phase-6 and cannot be validated until Phase-6 is implemented. |
| **Trade-off** | TDoc-to-TS linking is a key use case, but Phase-7 standalone functionality comes first. |
| **Alternative** | Validate it separately as an integrated Phase-6 and Phase-7 scenario after Phase-7 is complete. |

### 1.8.2 Why scenarios 1 and 7 are separate

| Item | Description |
| --- | --- |
| **Decision** | Treat technical keyword search (1) and semantic search (7) as separate scenarios. |
| **Rationale** | Scenario 1 matches exact or similar English technical terms. Scenario 7 depends more on the model for multilingual input, nonstandard phrasing, and natural-language requests. |
| **Trade-off** | Both use the same vector retrieval technique but have different test success criteria. |

### 1.8.3 Exclude container sections

| Item | Description |
| --- | --- |
| **Decision** | Do not make separate chunks for container sections without their own body text. |
| **Rationale** | A title with no body text produces a poor embedding. The structure remains available in the Phase-3 graph database. |
| **Trade-off** | Searching for a container title yields its subsections instead of a direct hit. |
| **Analysis** | Step 2 defines how to identify and count container sections. |

### 1.8.4 Separate collections across WGs (not applicable to RAN1)

RAN1 does not use the separate collections for ASN.1 IE text, IE field descriptions, or capability rows used by RAN2/3. RAN1 covers PHY specifications (38.201/38.202/38.211/38.212/38.213/38.214/38.215/38.291), with no ASN.1 IE definitions ([P7-V17]), 38.331-style IE field descriptions ([P7-V18]), or 38.306-style capability tables ([P7-V19]). See Appendix A for the general policy, and the respective Phase-7 designs for the WGs that use it.

---

## Step 2. Data sources

---

### 2.1 Target documents

| Item | Description |
| --- | --- |
| Inputs | [P7-V10] RAN1 physical-layer TS documents |
| Format | DOCX (official 3GPP template) |
| Version | One version (the latest) |
| PoC scope | None. The full scope is small enough for a PoC. |

The target TS list is in Appendix A [P7-V10].

> **Token counting**: Interpret the design estimates and historical measurements according to their respective notes in Appendix A. `text` includes prose paragraphs and table-cell text. The current parser and default loader measure local encoder tokens with shared `count_tokens`. Keep the recorded distribution separate from results regenerated with the current parser.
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

---

### 2.3 Section categories and counts

### 2.3.1 Categories for all sections

See Appendix A [P7-V01]–[P7-V03] and [P7-V11] for the original build counts.

> "All" means [P7-V01] DOCX headings, including the Foreword.
>
>
> During parsing, the parser excludes three metadata sections, Foreword, References and Change History, one each per TS. In `parse_summary.json`: `totalSections` = [P7-V01] minus the total number of Foreword, References and Change History sections.
>
> It then excludes Void [P7-V02] plus container [P7-V03] sections, or [P7-V02] + [P7-V03] in total.
>
> Chunk targets are **all headings minus actual metadata sections, Void sections and containers**. Apply this formula to categories counted from the same input. Appendix A [P7-V01]–[P7-V03] and [P7-V11] record separate observations. Do not combine these values to reconstruct the number of targets.
>

### 2.3.2 Exclusion rules

| Category | Identification rule | Reason for exclusion |
| --- | --- | --- |
| **Foreword** | Heading contains "Foreword" | Boilerplate shared across TS documents |
| **References** | Section number is "2" and text contains "Reference" | List of referenced TS documents adds search noise |
| **Void** | Heading or body text contains "void" (case-insensitive substring match) | Deleted section with no body text |
| **Change History** | Heading contains "Change history" | Version history table |
| **Container** | No prose or table text after excluding the four categories above | Structural section with only subsections |

> Classification checks Foreword, References, Void, Change History and containers in that order. Once a section is excluded, it is not checked again.
>

> Void detection uses exact-title matching or a contained `(void)` marker. Total: [P7-V02]. Some previously classified containers are now Void. The number of chunk targets is unchanged. See the notes for Appendix A [P7-V02] or implementation logs for the distribution.
>

---

### 2.4 Token distribution

### 2.4.1 Token counts by TS

Appendix A [P7-V12] gives token ranges by section and [P7-V14] gives chunk counts by TS. Use measurements from the same input and encoder for total token counts by TS.

### 2.4.2 Distribution of section sizes by tokens

See the distribution in Appendix A [P7-V12].

> Most sections have under 500 tokens and fit in one chunk.
For the [P7-V06]+ sections, distinguish the 19 observed in [P7-V12] and [P7-V13] from the 17 in [P7-V04]. See Step 3 for the splitting strategy.
>

### 2.4.3 Extra-large sections ([P7-V06]+ tokens)

See the summary list in Appendix A [P7-V13].

> Largest section: 38.212-7.3.1.1.2 (DCI Format 0_1, token count in Appendix A [P7-V13]).
>
>
> Extra-large sections are concentrated in 38.211, 38.212, 38.213 and 38.214. [P7-V13] gives counts by spec for the 19 observed sections. [P7-V04] records the 17 counted with table cell text included. See Appendix A [P7-V12] for the token-range distribution and [P7-V14] for chunks by spec.
>

---

### 2.5 Parsing terms

This section defines the parsing terms introduced in Step 0.

| Term | Definition | Example | Applicable TS |
| --- | --- | --- | --- |
| **Heading** | Word style for a section title. Heading 1–6 mark the main body and Heading 8–9 mark annexes | Heading 3 → Level 3 | All |
| **TH/TF styles** | Dedicated caption styles: TH for tables and TF for figures. Distinct from prose references such as "Figure X shows..." in the Normal style | Table: Style=TH, Figure: Style=TF | All |
| **Alphabetic section suffix** | Section inserted into an existing numbering scheme using an uppercase (A, B) or lowercase (a, b, c) suffix | 4.1.1A, 5.1.2.1a | 38.211–214 |
| **Definition table** | Uncaptioned 2×N table used in 38.215 to define a measurement. Row 0: [Definition, text], row 1: [Applicable for, conditions] | 5.1.1 SS-RSRP definition | 38.215 |
| **Container section** | Structural section with subsections only and no prose. It does not produce a chunk | "5 Generic functions" → 5.1, 5.2... | All |
| **Extra-large section** | Section with at least [P7-V06] tokens. Requires a splitting strategy | Example: 38.212-7.3.1.1.2 (Appendix A [P7-V13]) | 38.211–214 |

---

### 2.6 Special elements
| Element | Total count | Detection | Vector database handling |
| --- | --- | --- | --- |
| **Table** | (See the full list) | XML `w:tbl` element | Extract cell text into the section chunk |
| **Table caption** | (See the full list) | Prior paragraph has style TH and starts with "Table" | Include caption text in the section chunk |
| **Uncaptioned table** | (See the full list) | No caption with style TH | Extract cell text as for other tables |
| **Definition table** | Many in 38.215 | Uncaptioned 2×N, with "Definition" and "Applicable for" rows | Extract text into the section body |
| **Figure caption** | (See the full list) | Style TF, starts with "Figure" | Include caption text in the section chunk |
| **Image or figure binary** | (See the full list) | XML `w:drawing` or `w:pict` element | Exclude the image itself; include its caption |
| **Equation (OMML or embedded equation object)** | (See the full list) | XML `m:oMath` or `m:oMathPara` or an OLE object in `w:object` with ProgID `Equation.*`. Count inline `m:oMath` instances separately | Convert to linear equation text and retain its position (§2.6.3) |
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

### 2.6.3 Equation handling

| Handling | Description |
| --- | --- |
| Equation (OMML) | Convert to linear notation and retain at its original position in the paragraph. Exclude equations inside deletion markup (`w:del`) |
| Embedded equation (OLE, Equation Editor 3 or MathType) | Decode the object's MTEF to linear text. Use the characters in the preview image if decoding fails or yields characters different from the preview. Skip previews that are not equations |
| Surrounding text | Include explanatory body text such as "where X is..." and "The value is given by...". |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert equations (OMML and embedded objects) to linear text and preserve their positions in section prose and table cells. The current parser uses `docx_text.final_text` to detect section headings and the style-aware `ts_search_renderer` for prose, tables and captions. That reading path also handles deleted equations |
| **Evidence** | Identifiers with subscripts or superscripts that appear only in equations would be lost from every chunk if equations were dropped. All eight TS documents parsed were measured and contain equations. Of 20,945 undeleted equations (16,849 OMML and 4,096 embedded objects), 14,886 have identifiers with subscripts or superscripts, and 11,921 of these contain at least one identifier absent from non-equation text in that document (body, tables, footnotes and endnotes). Of 4,129 identifiers counted per document, 3,558 (86.2%) appear only in equations. `38213-j30.docx` has 6,046 equations and 649 of its 756 identifiers appear only in equations. Removing equations makes sections containing the corresponding definitions or calculations unavailable to queries for such identifiers |
| **Measurement method** | An identifier counted as appearing outside equations if its characters appeared as a substring after removing whitespace, or if its exact linear notation appeared. This broad test gives a conservative count of equation-only identifiers. The measurement covers the full document, including Foreword, References and Change History, which the parser excludes from chunks |
| **Storage** | Equations do not produce separate extraction files (§3.6). Equation text is part of the chunk body |
| **Check** | Check the effect of linear notation on retrieval through Step 4 CQ validation after reloading |

---

### 2.7 TS characteristics at a glance
| TS | Key characteristics | Embedding considerations |
| --- | --- | --- |
| **38.201** | Overview consisting mostly of short sections | Few tokens. May add noise to unfiltered searches |
| **38.202** | Service definitions with many tables | Reliable table text extraction matters |
| **38.211** | Physical channels and modulation, with many equations and tables | Preserve linear equation text alongside surrounding text (§2.6.3) |
| **38.212** | Multiplexing and coding, with the largest section (Appendix A [P7-V13]) and many tables | Requires splitting. DCI format sections are especially large |
| **38.213** | Control procedures, the most equation-heavy document, with many extra-large sections | Its long, complex procedures make context preservation important when splitting |
| **38.214** | Data procedures, highest total token count and many extra-large sections | Covers complex procedures such as CSI and QCL. Expected to be queried most often |
| **38.215** | Physical layer measurements, with many Definition tables | Uncaptioned table extraction is essential |
| **38.291** | Ambient IoT, a newer TS with short sections | Few tokens today, with room to grow |

> See Appendix A for counts of extra-large sections, token-range distributions and chunk counts by spec.

---

### 2.8 Revisions to earlier counts

Revised observations from the initial analysis appear in the relevant Appendix A notes (all headings [P7-V01], containers [P7-V03], Void [P7-V02], and processing targets [P7-V11]).

> For future tallies, verify the input and point in time for each count and compare like scopes.
>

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

> Phase 6 TDocs have no common structure and therefore need length-based branching. TS documents follow a common heading hierarchy, so one section can define one chunk.
>

### 3.1.2 Chunking by section size

See §2.4.2 for the section size distribution. The chunking strategy is as follows.

| Size | Chunking rule |
| --- | --- |
| Under [P7-V06] (most sections) | 1 section = 1 chunk |
| **[P7-V06] or more ([P7-V04] sections)** | **Split required** (see 3.1.3) |

> Most eligible sections require one chunk and no splitting.
>

### 3.1.3 Splitting extra-large sections

Splitting strategy for the [P7-V04] sections with [P7-V06]+ tokens:

| Item | Value | Notes |
| --- | --- | --- |
| Part size when splitting | [P7-V07] tokens | Adjustable to the embedding model's maximum input length |
| Overlap | [P7-V08] tokens | Preserves context between parts. Adjustable after implementation tests |

> Preserve the original sectionId when splitting a section. The chunkId identifies the individual part.
>
>
> Example: 38.212-7.3.1.1.2 (representative extra-large section; token and chunk counts in Appendix A [P7-V13]) splits into several chunks. Each has sectionId "38.212-7.3.1.1.2".
>

---

### 3.2 Chunk-size limits

The following table and rationale record the original design. The current parser also splits sections under 10,000 tokens if their measured token count exceeds HARD_MAX. See the [parsing guide](../step1_ts_parsing.md) for the procedure.

| Item | Value | Applies to | Notes |
| --- | --- | --- | --- |
| Minimum chunk | [P7-V09] tokens | All chunks | Consider merging below this threshold (see 3.9.1) |
| **Split threshold** | **[P7-V06] tokens** | **Per section** | **Eligible above this threshold only (3.1.3). Can be tuned following tests** |
| Part size when splitting | [P7-V07] tokens | Split chunks | Target size for each part of an extra-large section |
| Overlap | [P7-V08] tokens | Between chunks from splits | Preserves context |

> **Principle**: One section per chunk (3.1.1). Each section below [P7-V06] tokens remains a single chunk. Splitting applies only to the [P7-V04] extra-large sections with [P7-V06]+ tokens.
>
>
> **Rationale**: A medium section, from 2K to [P7-V06] tokens, is a coherent unit. Splitting it loses context. If the embedding model's input limit ([P7-V16]) is sufficiently above the split threshold, sections under [P7-V06] can be processed either in full or with truncation. A paragraph over HARD_MAX ([P7-V15]) is split forcibly at line or character boundaries.
>
> **Minimum [P7-V09] tokens**: A very short section with a title and one or two lines of prose may be a poor standalone embedding. Implementation tests determine whether to merge it with its parent or preserve retrieval value through metadata (sectionId and title). See 3.9.1.
>

---

### 3.3 Metadata schema

Each chunk has the following metadata.

| Field | Type | Description | Example | Purpose | Phase-3 KG counterpart |
| --- | --- | --- | --- | --- | --- |
| **chunkId** | String | Unique chunk ID | "38.214-5.1.5-001" | Query and update | - |
| **sectionId** | String | Base section ID | "38.214-5.1.5" | **KG link** | Section.sectionId with the source release included |
| **specNumber** | String | TS number | "38.214" | Filtering | Spec.specNumber |
| **sectionNumber** | String | Section number | "5.1.5" | Filtering and sorting | Section.sectionNumber |
| **sectionTitle** | String | Section title | "Antenna ports quasi co-location" | Result display | Section.title |
| **level** | Integer | Section depth (heading level) | 3 | Filtering | Section.level |
| **parentSectionId** | String | Parent section ID | "38.214-5.1" | Hierarchy traversal | Section → parentSection |
| **tokenCount** | Integer | Chunk token count measured by the current parser with the actual encoder | 510 | Size check | - |
| **chunkIndex** | Integer | Order of a split chunk | 1 | Reference | — |
| **totalChunks** | Integer | Total chunks from this section | 1 | Check whether it was split | — |
| **text** | String | Chunk body (embedding input) | "Illustrative resource allocation text" | **Semantic search** | - |

> **chunkId format:** `{sectionId}-{chunkIndex:03d}`
>
> - Without splitting: `38.214-5.1.5-001`
> - With splitting: `38.212-7.3.1.1.2-001`, `38.212-7.3.1.1.2-002`, ..., `38.212-7.3.1.1.2-018`

### 3.3.1 Comparison with Phase-6 metadata

| Item | Phase-6 (TDoc) | Phase-7 (TS) | Notes |
| --- | --- | --- | --- |
| Join key | tdocNumber | sectionId | Each links to a different node type in the KG |
| Document identifier | tdocNumber | specNumber |  |
| Section identifier | sectionTitle (text) | sectionId + sectionNumber (structured) | Phase-7 provides a more precise link |
| Filtering | meetingId, source, type, release, agendaItem | specNumber, level | A TS has no meeting or company metadata |
| Hierarchy information | None | parentSectionId, level | Phase-7 uses these to traverse the KG hierarchy |
| Split tracking | chunkIndex | chunkIndex + totalChunks | Adds totalChunks |

---

### 3.4 KG join key

| Latest file on disk | Join key | Section identity in the Phase 3 loader input |
| --- | --- | --- |
| Chunk file provenance and section identifier | **specNumber + release + section identifier part of sectionId** | Release-keyed Section node |

```
[Latest chunk file on disk: chunks.json]      [Phase 3 loader input: sections.jsonld]

File provenance: specNumber="38.214", release="Rel-19"
Original chunk: sectionId="38.214-5.1.5"
Section part: "5.1.5"       ──────→  @id="tdoc:section/38.214-Rel-19-5.1.5"
                                  sectionId="38.214-Rel-19-5.1.5"
```

> To validate the latest files on disk, form the Phase 3 KG key from their `specNumber` and `release` plus the section portion of `sectionId`. Compare release-bearing IDs unchanged, and preserve `-dupN` suffixes. The check never rewrites source chunk IDs or Phase 3 keys, and fails if the release provenance is missing or explicit metadata conflict. Qdrant's `specReleases`, the list of releases sharing the same body, is not a substitute for the file's source release. This join exposes the hierarchy, references, tables and figures. Actual database lookup and loading, and historical release point consistency, are checked separately.
>

---

### 3.5 Storage examples
### 3.5.1 Ordinary section (not split)

38.214 Section 5.1.2.2.1 "Downlink resource allocation type 0" (~510 tokens):

```json
{
  "chunkId": "38.214-5.1.2.2.1-001",
  "sectionId": "38.214-5.1.2.2.1",
  "specNumber": "38.214",
  "sectionNumber": "5.1.2.2.1",
  "sectionTitle": "Downlink resource allocation type 0",
  "level": 5,
  "parentSectionId": "38.214-5.1.2.2",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<illustrative text value: generated by parsing the source on your PC>"
}
```

### 3.5.2 Extra-large section (split)

38.212 Section 7.3.1.1.2 "Format 0_1" (representative extra-large section; token and chunk counts in Appendix A [P7-V13]):

| chunkIndex | Content summary | Estimated tokens |
| --- | --- | --- |
| 1 | DCI format 0_1 overview and beginning of the field list | ~[P7-V07] |
| 2 | Frequency domain resource assignment | ~[P7-V07] |
| ... | ... | ~[P7-V07] |
| 23 | Final fields and notes | ~600 |

Metadata common to all chunks:

```json
{
  "chunkId": "38.212-7.3.1.1.2-005",
  "sectionId": "38.212-7.3.1.1.2",
  "specNumber": "38.212",
  "sectionNumber": "7.3.1.1.2",
  "sectionTitle": "Format 0_1",
  "level": 5,
  "parentSectionId": "38.212-7.3.1.1",
  "chunkIndex": 5,
  "totalChunks": 23,
  "text": "..."
}
```

### 3.5.3 Very short section

38.215 Section 5.1.1 "SS-RSRP" (Definition table, ~200 tokens):

```json
{
  "chunkId": "38.215-5.1.1-001",
  "sectionId": "38.215-5.1.1",
  "specNumber": "38.215",
  "sectionNumber": "5.1.1",
  "sectionTitle": "SS-RSRP",
  "level": 3,
  "parentSectionId": "38.215-5.1",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<illustrative text value: generated by parsing the source on your PC>"
}
```

---

### 3.6 Parsed output structure

**Storage structure:** Store chunk JSON in subdirectories by TS number. The loader reads only these files.

| File | Contents |
| --- | --- |
| `chunks.json` | Chunk text and metadata grouped by section |

There are no separate rendering files (`tables/`, `figures/` or `equations.json`) for tables, figures or equations. No UI or code read them. Table text, captions and equation text go into chunk bodies. The old equation list included only OMML and omitted 4,096 embedded equations (OLE) with text.

> Phase 6 is organized by meeting ID and TDoc number. Phase 7 is organized by TS number. Both maintain separate directories per WG. With only [P7-V10] TS documents, Phase 7 has a simpler layout.
>

---

### 3.7 Estimated chunk counts
See Appendix A for the original chunk counts, including scope and notes.

> The target sections become [P7-V05] chunks when split with a part size of [P7-V07] tokens and a split threshold of [P7-V06] tokens.
>

---

### 3.8 Qdrant collection design

| Item | Value | Notes |
| --- | --- | --- |
| Collection name | (See implementation settings) | Separate from the Phase 6 TDoc collection (see Phase 11 [P11-V03] for the name) |
| Vector dimensions | (See implementation settings) | Determined by the embedding model |
| Distance function | Cosine | Default for semantic similarity |
| Indexed points | [P7-V05] |  |
| Payload indexes | sectionId, specNumber, level, sectionNumber, parentSectionId | Filtering and joining to the KG |

> [P7-V05] points is a small collection. At this scale, embedding quality matters more than index optimization.
>

---

### 3.9 Design decisions

### 3.9.1 Default to one chunk per section

| Item | Description |
| --- | --- |
| **Decision** | Use one section per chunk by default. |
| **Rationale** | The TS heading structure is strict and each section is a coherent unit. Unlike Phase 6, no document-type branching is necessary |
| **Trade-off** | Very short sections (under [P7-V09] tokens, see §2.4.2) may yield lower-quality embeddings |
| **Alternative** | Merge very short sections into their parent. Decide after implementation tests |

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
| **Rationale** | Results show whether a section was split. For instance, telling the user that this is the fifth of 23 chunks helps them understand its context |
| **Trade-off** | Most results have totalChunks=1, so this is mainly useful for the [P7-V04] extra-large sections |

### 3.9.4 Single Qdrant collection

| Item | Description |
| --- | --- |
| **Decision** | Keep TS chunks in one collection |
| **Rationale** | With [P7-V05] points this is a small collection. Splitting by TS would only complicate management |
| **Initial load design** | The original design assumed full reloads. For current individual TS updates, follow TS-2 in the [Phase 11 guide](../../phase-11/README.md) |
| **Alternative** | Revisit separate collections by TS if the collection grows. |

The initial design estimated a full TS reload "within a few minutes." That was a design estimate. Use each current run's execution record for actual elapsed time.

---

## Step 4. Validation

---

### 4.1 Validation objective

| Item | Description |
| --- | --- |
| Objective | Verify that the retrieval scenarios in Step 1 work |
| Method | Define test cases and success criteria for each scenario. |
| Scope | All [P7-V10] TS documents, with no separate PoC scope needed |

---

### 4.2 Success criteria

These are the design metrics. The current search validator's `exact_any` checks whether at least one expected section is found. `prefix` measures the fraction of expected sections found with the correct prefix boundary. Record the configured `recall_at` and each mode's verdict as described in the [validation guide](../step3_validation.md).

| Metric | Description | Criterion | Notes |
| --- | --- | --- | --- |
| **Precision@5** | Fraction of the top five chunks from relevant sections |  | Precision was expected to be high because Phase 7 is a small database with [P7-V05] points |
| **Recall@10** | Whether an expected section appears in the top 10 results |  |  |
| **Metadata accuracy** | Correctness of metadata such as sectionId, specNumber, and level in returned chunks | 100% | Required |
| **KG join accuracy** | Whether sectionId joins a chunk to a Neo4j Section node | 100% | Required |

---

### 4.3 Test cases

### Scenario 1. Search TS body text by technical keyword (vector search alone)

| # | Test question | Expected section | Success criterion |
| --- | --- | --- | --- |
| 1-1 | "PDSCH resource mapping" | Descendants of 38.211-7.3.1 | Recall@10 |
| 1-2 | "SRS frequency hopping" | 38.211-6.4.1.4.3 or 38.214-6.2.1 | Recall@10 |
| 1-3 | "HARQ-ACK codebook determination" | Descendants of 38.213-9.1 | Recall@10 |
| 1-4 | "DCI format 0_1" | 38.212-7.3.1.1.2 | Recall@10 |
| 1-5 | "SS-RSRP definition" | 38.215-5.1.1 | Recall@5 |
| 1-6 | "PRACH preamble format" | Descendants of 38.211-6.3.3 | Recall@10 |

### Scenario 2. Combine TS number and technical keyword (vector search and metadata filters)

| # | Test question | Filter | Expected section | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "power control" | specNumber=38.213 | Descendants of 38.213-7 | Recall@5 |
| 2-2 | "CSI reporting" | specNumber=38.214 | Descendants of 38.214-5.2 | Recall@5 |
| 2-3 | "modulation" | specNumber=38.211 | Descendants of 38.211-5.1 | Recall@5 |
| 2-4 | "resource allocation" | specNumber=38.214 | Descendants of 38.214-5.1.2 | Recall@5 |

### Scenario 3. Navigate the section hierarchy and retrieve body text (KG → vector search)

> Run these tests after connecting the Phase-3 Neo4j instance.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 3-1 | Find descendants of 38.214-5.1 in the KG, then retrieve each body from the vector store | Return all text for 5.1.1–5.1.7 and their descendants | 100% mapping |
| 3-2 | Find descendants of 38.213-9 in the KG, then retrieve each body from the vector store | Return all text for 9.A and 9.1–9.3 and their descendants | 100% mapping |
| 3-3 | Find L2 descendants of 38.211-6 in the KG, then retrieve each body from the vector store | Return the bodies for 6.1–6.4 | 100% mapping |

### Scenario 4. Search across TS documents using references (KG → vector search)

> Run these tests after connecting the Phase-3 Neo4j instance.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 4-1 | In the KG, follow referencesSection from 38.214-5.1.6.2, then retrieve its body from the vector store | Return the body of the referenced 38.211 section | Check relevance |
| 4-2 | In the KG, follow referencedBySection from 38.211-6.3.1.5, then retrieve its body from the vector store | Return the body of the section that references it | Check relevance |

### Scenario 5. Semantic search across TDoc and TS databases

> Requires Phase-6 Qdrant and the same embedding model.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 5-1 | Embed TDoc body text and search Phase-7 Qdrant | Return relevant TS sections | Recall@10 |
| 5-2 | Embed TS section body text and search Phase-6 Qdrant | Return relevant TDocs | Recall@10 |

### Scenario 6. Retrieve TS sections changed by a CR (KG → vector search)

> Dependency: test after connecting the Phase 1 and Phase 3 Neo4j instances.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 6-1 | Retrieve the section body text for a CR with clausesAffected | Return section body text | 100% mapping |
| 6-2 | Find CRs targeting a specification, then retrieve changed section body text | Verify the link at specification level | Check relevance |

### Scenario 7. Semantic search with similar meanings

| # | Test question | Expected section | Success criterion |
| --- | --- | --- | --- |
| 7-1 | "빔 관리" (Korean for "beam management") | Descendants of 38.213-7 (beam failure or beam selection) | Recall@10 |
| 7-2 | "전력 제어" (Korean for "power control") | Descendants of 38.213-7 | Recall@10 |
| 7-3 | "channel estimation for demodulation" | 38.211 sections on DM-RS | Recall@10 |
| 7-4 | "how UE determines which slot to use" | 38.213 sections on slot configuration | Recall@10 |

The expected sections in this table and §4.9.4 are original design values. In particular, `38.213-7` for "beam management" overlaps with the expected sections for power control in this table. Confirm which clauses of the relevant specification version answer the question before interpreting search results. Keep the recorded expectations and original evaluation numbers unchanged.

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.214" | "CSI" | Only 38.214 sections returned | 100% filter accuracy |
| F-2 | specNumber="38.211" | "OFDM" | Only 38.211 sections returned | 100% filter accuracy |
| F-3 | level=1 | "physical channel" | Only level 1 sections returned | 100% filter accuracy |
| F-4 | specNumber="38.215" | "measurement" | Only 38.215 sections returned | 100% filter accuracy |

---

### 4.5 Edge cases

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Nonexistent keyword "xyzabc123" | No results or very low similarity | Similarity < 0.3 |
| E-2 | Very common keyword "the UE shall" | Many sections (noise) | Check the level of noise. |
| E-3 | TS number itself, "38.214" | Check whether related sections are returned | Check search behavior |
| E-4 | Long natural-language query, "In NR, how does the UE determine the number of HARQ-ACK bits to report on PUCCH?" | Descendants of 38.213-9 returned | Recall@10 |
| E-5 | Search within split chunks of an extra-large section, "DCI format 0_1 frequency domain" | Relevant split chunks from 38.212-7.3.1.1.2 returned | Check the relevant chunkIndex |
| E-6 | Search a Definition table, "SS-RSRP applicable for" | 38.215-5.1.1 returned | Recall@5 |

---

### 4.6 KG join integrity

Check that the sectionId of every chunk in the vector database exists in Phase 3 Neo4j:

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| K-1 | Each chunk's sectionId maps to an existing Neo4j Section node | 100% mapping | 100% |
| K-2 | Each chunk's specNumber maps to an existing Neo4j Spec node | 100% mapping | 100% |
| K-3 | Each chunk's parentSectionId maps to an existing Neo4j Section node | 100% mapping (except level 1) | 100% |
| K-4 | Every content Section in Neo4j has a vector database chunk (reverse check) | 100% coverage outside the defined exclusions | 100% |

> K-4: Reconcile the vector database with chunk-eligible sections in the Phase 3 KG for the same input after excluding Foreword, References, Change History, Void and containers. Count these exclusions from that input (§2.3.1). Keep Appendix A observations from different runs separate.
>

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
=== Phase 7 TS Vector DB validation results ===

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
| 2. TS + keyword           | ?    | ?    | ?%     |
| 3. Section hierarchy and text | ?    | ?    | ?%     |
| 4. Cross-TS references    | ?    | ?    | ?%     |
| 5. TDoc ↔ TS lookup      | ?    | ?    | ?%     |
| 6. CR → TS changes        | ?    | ?    | ?%     |
| 7. Semantic search        | ?    | ?    | ?%     |
| F. Metadata filtering    | ?    | ?    | ?%     |
| E. Edge cases             | ?    | ?    | ?%     |
| K. KG link integrity      | ?    | ?    | ?%     |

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
| **HW/SW engineer** | Check technical details for implementation | "PDSCH resource allocation type 0의 절차는?" (How does PDSCH resource allocation type 0 work?) |
| **Standards engineers** | Compare TS body text with TDoc proposals | "Which TDoc proposals are related to this section?" |
| **Strategy or planning** | Identify current specifications by technical area | "beam management 관련 규격을 요약해줘" (Summarize the specifications on beam management) |
| **IP or patents** | Identify TS clauses relevant to patent claims | "CSI feedback 계산 절차의 구체적 단계는?" (What are the specific steps of the CSI feedback calculation?) |

### 4.9.3 Evaluation criteria

| Criterion | Description | Importance |
| --- | --- | --- |
| **Accuracy** | Matches the key points of the reference answer | Required |
| **Completeness** | Covers all major points | Required |
| **Source citations** | Cite the correct sectionId | Required |
| **Readability** | Clearly structured and written | Recommended |
| **Groundedness** | Include only claims supported by the TS body text | Required |

### 4.9.4 Test cases

| ID | Persona | Scenario | Question | Expected source section | Ground truth summary |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "Downlink resource allocation type 0의 절차를 설명해줘" (Explain downlink resource allocation type 0) | 38.214-5.1.2.2.1 | The UE uses a bitmap-based RBG allocation |
| LLM-002 | HW/SW | 1 | "DCI format 0_1에 포함된 필드 목록은?" (Which fields are in DCI format 0_1?) | 38.212-7.3.1.1.2 | Includes frequency-domain and time-domain fields |
| LLM-003 | IP or patents | 1 | "Type-2 HARQ-ACK codebook 결정 절차는?" (How is the Type-2 HARQ-ACK codebook determined?) | 38.213-9.1.3.1 | The UE uses the DAI counter |
| LLM-004 | Strategy or planning | 3 | "38.214 Section 5.2 CSI 관련 하위 구조를 요약해줘" (Summarize the CSI subsection hierarchy in 38.214 §5.2) | Descendants of 38.214-5.2 | 5.2.1 reporting settings, 5.2.2 channel state, and related subsections |
| LLM-005 | HW/SW | 7 | "빔 관리 절차를 설명해줘" (Korean for "Explain the beam management procedure") | Descendants of 38.213-7 | UE beam failure detection and beam selection |

### 4.9.5 Success criteria

| Metric | Threshold | Note |
| --- | --- | --- |
| Accuracy | Include the key ground truth in ≥ 80% of test cases |  |
| Source citation rate | 100% | Cite sectionId in every answer |
| Completeness | Omit no key details in ≥ 80% of test cases |  |
| Hallucination rate | 0% | Answers make no claims outside the TS text |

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

### 4.10 Test case categories

For the individual tests in each category, see §4.3 (scenarios 1–7), §4.4 (F), §4.5 (E), §4.6 (K) and §4.9 (LLM).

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
>
>
> Stage 2 (requires Phase 3): K (KG link integrity)
>
> Stage 3 (requires Phase 3): scenarios 3, 4 and 6
>
> Stage 4 (requires Phase-6): Scenario 5.
>
> Stage 5 (LLM answers): LLM answer quality.
>
> Stage 6: compile validation results into a report.
>
> **Validation scope**: The current CQ search runner evaluates search results, including for questions under "Answer quality." Answer generation and ground truth comparison are separate evaluations in §4.9. File-level KG link checks, Neo4j lookups and cross-database search each have their own inputs and results.
>

---

### 4.11 Design decisions

### 4.11.1 Split validation into stages

| Item | Description |
| --- | --- |
| **Decision** | Split validation into six stages and run them as their dependencies become available. |
| **Rationale** | Run 24 tests in Phase 7 alone (stage 1). This checks essential features without waiting for KG or Phase 6 integration |
| **Trade-off** | Results from earlier stages affect later ones. For example, if Stage 1 fails, there is little value in Stage 3 results. |

### 4.11.2 Check KG join integrity separately

| Item | Description |
| --- | --- |
| **Decision** | Keep KG join integrity tests (K-1 through K-4) in their own category. |
| **Rationale** | Verify metadata mapping independently of semantic search quality. Scenarios 3, 4, and 6 require 100% mapping. |
| **Difference from Phase 6** | Phase 6 did not separately test KG link integrity. Phase 7 checks it separately because linking by sectionId is central to its design |

### 4.11.3 Check for unsupported claims in LLM answers

| Item | Description |
| --- | --- |
| **Decision** | Include groundedness in the LLM answer evaluation. |
| **Rationale** | TS documents are official specifications, and incorrect information can have serious consequences. They require higher factual accuracy than Phase-6 TDoc answers. |
| **Validation method** | Verify claims against the body text of the cited sectionId. |

---

## Appendix A: Baseline measurements

> This table preserves design criteria and historical observations with their notes. Interpret observations from different runs or scopes alongside those notes. For new measurements, record the inputs, outputs and run scope together.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P7-V01 | Total sections (DOCX headings) | 1,002 | Includes Foreword. Counted after parsing DOCX |
| P7-V02 | Void sections | 9 | Contains matching (exact title and `(void)` form) |
| P7-V03 | Container sections | 151 | Body and table text both empty after excluding Void and other categories |
| P7-V04 | Extra-large sections (10K+) | 17 | Count includes table cell text |
| P7-V05 | Total chunks | 1,002 | Qdrant loaded point count from a remeasurement after an incremental Phase 11 update. Previous measurement: 952 |
| P7-V06 | Split threshold | 10,000 tokens | §3.2. Split sections above this value only. Can be tuned after testing |
| P7-V07 | Split piece size | 2,000 tokens | §3.1.3. Adjustable to the embedding model. |
| P7-V08 | Overlap | 100 tokens | §3.1.3. Preserves context after splitting. Can be tuned after testing |
| P7-V09 | Minimum chunk | 50 tokens | §3.2. Consider merging below this threshold. Decide after implementation tests |
| P7-V10 | Target TS count | 8 | 38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, 38.291 |
| P7-V11 | Sections eligible for processing | 822 | Measured from chunks.json. [P7-V01]=1,002 includes all headings, including metadata such as Foreword. Eligible sections exclude Foreword, Void and containers |
| P7-V12 | Section token ranges | 7 ranges | Measured from the 822 in [P7-V11]: 0–100=220 (26.8%), 100–500=296 (36.0%), 500–1K=118 (14.4%), 1K–2K=86 (10.5%), 2K–5K=60 (7.3%), 5K–10K=23 (2.8%), 10K+=19 (2.3%). This distribution reports 19 sections with 10K+ tokens, a separate observation from the 17 in [P7-V04]. The historical revision was from 17 including table cells to 19 measured sections |
| P7-V13 | Extra-large (10K+) section inventory | 19 | By spec: 38.211=2, 38.212=7, 38.213=6, 38.214=4. Largest: 38.212-7.3.1.1.2 (DCI Format 0_1), 65,239 tokens |
| P7-V14 | Chunks by spec | 8 specs | Measured, total 1,002: 38.201=24, 38.202=19, 38.211=211, 38.212=225, 38.213=178, 38.214=229, 38.215=70, 38.291=46 |
| P7-V15 | HARD_MAX (absolute limit) | 6,500 tokens | Fixes stale tokenCount in chunker.py, with a safety margin below the encoder limit (8,192). A paragraph exceeding the limit is split forcibly by line or character (`scripts/common/common/chunker.py::split_existing_chunk` and `_force_split_by_chars`). Adjust when changing the embedding model. Original measurement: `logs/capability/answer/improvements/post_p2b_v2_violations.json` (no violations across 3.43M chunks) |
| P7-V16 | EMBEDDING_MODEL | `BAAI/bge-m3` | Maximum 8,192 tokens. Check the chunker against this limit after changing it. See `docs/tsg/build/standards/extraction_policy.md` |
| P7-V17 | Separate collection for ASN.1 IE text | N/A | Reviewed. RAN1 PHY specs (38.201/38.202/38.211/38.212/38.213/38.214/38.215/38.291) contain no ASN.1 IE definitions, so the separate collection does not apply (`docs/tsg/build/standards/extraction_policy.md` §1.3). Implemented for RAN2 and RAN3 |
| P7-V18 | Separate collection for IE field descriptions | N/A | Reviewed. RAN1 PHY specs contain no 38.331-style IE field description tables. Implemented for RAN2 38.331 (700 chunks) and RAN5 38.523-1/3 (3 chunks) |
| P7-V19 | Separate collection for capability table rows | N/A | Reviewed. RAN1 contains no 38.306-style capability tables. Implemented for RAN2 38.306 (1,716 rows) |
