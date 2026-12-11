# Earlier implementation and output review snapshot

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-8/design-spec/tdoc_vectordb_specs(CR).md)

The file and collection counts and validation results in this section were recorded during an earlier review. The documentation edit did not rerun parsing, loading, or search. Follow the README and validation guide below for current procedures.

The historical baselines, acceptance criteria, and measurements are retained below. The [README](../README.md) and [validation guide](../step3_validation.md) describe the current state separately. Design expectations are not measured retrieval quality. The Recall@5 and Recall@10 targets and expected CRs in §4.3 through §4.6 are the original design criteria. Current search CQ results use the criteria_gold definition in the [validation guide](../step3_validation.md). The current dataset has five keyword CQs and omits most scenarios in §4.3 through §4.6.

The current files contain 27,645 points and Qdrant contains 27,630. The zero counts for mismatched text on the same ID, file-only IDs, and Qdrant-only IDs came from an earlier generation and were not remeasured on the current files. Two body chunks have fewer than 50 tokens. No required tdocNumber, specNumber, crNumber, or text field is missing. The search CQs were rerun on the files and collection from that run (27,629 from the parser check, population 3,038), with 4 PASS, 1 FAIL, and 0 not_testable. RAN3-CR-CQ-005 failed. There were 7 lenient relevant results and k_min was 1, but none of the top 10 distinct TDocs matched. Two of the four passing CQs, RAN3-CR-CQ-002 and RAN3-CR-CQ-003, were amended after reviewing results (`amended_post_hoc`). See the [validation guide](../step3_validation.md) for individual CQ values. The LLM evaluation was not rerun.

Appendix A figures recalculated from the current files are as follows. The original table below reflects the pre-reparse data. [P8-V01] 27,645 (3,038 header and 24,607 body chunks). [P8-V02] 12,436 mappings (2,925 of 3,038 CRs have a mapping, averaging 4.25 per mapped CR; 3,035 unique sectionId values). [P8-V03] 3,102 parser inputs (all .docx), including 3,038 CRs and 64 direct TSG submissions with no identifier. Read any use of [P8-V03] for the CR count in the original design as 3,038. [P8-V04] 0 limit violations (maximum tokenCount 6,496). [P8-V05] BAAI/bge-m3. Of the distributions referred to Appendix A, the strategy counts per CR were A 58, B 1,644, C 1,292, and D 44. Body chunks totalled 37,146,777 tokens and averaged 1,510 tokens. Heading, marker, and token bucket distributions were not remeasured. The token totals use tokenCount in the saved output (from the embedding tokenizer), not the character count // 4 estimate in parser logs before HARD_MAX splitting.

All five CQs are technical keyword searches without filters and use `criteria_gold` (see the [validation guide](../step3_validation.md)). The current validator enables reranking (`use_rerank = True`). A cross-encoder reranks up to 500 candidate chunks, retains the first result per TDoc, and returns the top 10 distinct TDocs. The stored results have an empty `rerank_pool_size` and used Qdrant grouping without reranking (group by `tdocNumber`, one chunk per group). RAN3-CR-CQ-002 and RAN3-CR-CQ-003 are reported separately as `amended_post_hoc` because their criteria changed after reviewing result samples. The evidence for earlier manual checks was not confirmed. Causes of low scores and cumulative passes across stages were not measured. K-01 checks for CR nodes for all TDocs, excluding nodes labeled only Tdoc. K-02 returns one row per Spec node with the number, so release-specific instances can be counted more than once. K-03 takes up to 20 keys from a set, and the prefix fallback reads only a limited number of points. K-05 samples the first 10 CRs at most for a `38.` Spec and passes when at least one CR was sampled and all sampled CRs have a `MODIFIES_SECTION` edge. K-01, K-02, and K-04 pass when they have at least one key to check and all keys are found. K-03 passes when at least one section remains after design exclusions and all those sections are found. These checks do not prove that a change matches the content of a particular section.

---

# Phase-8: Build the CR Vector Database

## Step 0. Background

### 0.1 Problem statement

| Phase | Stored content | Limitation |
| --- | --- | --- |
| Phase-1 | CR metadata (title, company, release, clausesAffected, and more) | Cannot search the CR's **change text** |
| Phase-4 | CR ontology with structured reasonForChange, modifiesSection, and more | KG queries only, **no semantic search** |
| Phase-6 | Semantic search of original TDoc body text | No search tailored to **CR body text** |
| Phase-7 | Semantic search of TS section body text | Cannot search **why or how** a CR changed it |
| **Phase-8** | **Semantic search over CR change text** | - |

> Phase-1, the TDoc metadata phase, stores **structural information** such as CR title, company, release, and clausesAffected. It does not store the reason, summary, or revised TS text.
>
>
> Phase-6, the TDoc vector database, covers TDocs generally and does not use CR-specific metadata such as category, clauses affected, and work item.
>
> Phase-8 stores change text and CR-specific metadata in the vector database, allowing users to search which technology changed and why.
>

### 0.2 What Phase-8 adds

| Existing capability | Capability added by Phase-8 |
| --- | --- |
| Find CRs by title or number (Phase-1) | Search the CR's **changes** semantically (Phase-8 alone) |
| Link CR to Spec (Phase-1) | Retrieve **the relevant TS text** changed by a CR (Phase-7 and Phase-8) |
| Search original TDoc text (Phase-6) | **Find changes grouped by work item** (Phase-8 alone) |
| Search TS section body text (Phase-7) | Trace **why** a section changed (Phase-7 and Phase-8) |

### 0.3 Architecture

```
┌──────────────────────────────────────────────────────┐
│                       User question                       │
└──────────────────────────────────────────────────────┘
                          │
                          ▼
┌──────────────────────────────────────────────────────┐
│                LlamaIndex (Orchestrator)               │
└──────────────────────────────────────────────────────┘
                          │
          ┌───────────┬───┼───┬───────────┐
          ▼           ▼   ▼   ▼           ▼
┌──────────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
│   Neo4j      │ │  Qdrant  │ │  Qdrant  │ │  Qdrant  │
│  (Phase-1~5) │ │ (Phase-6)│ │ (Phase-7)│ │ (Phase-8)│
│              │ │          │ │          │ │          │
│ TDoc meta. (1)│ │ TDoc text │ │ TS text   │ │ CR change │
│ Resolution (2)│ │ Semantic  │ │ Semantic  │ │ text      │
│ TS (3)        │ │ search    │ │ search    │ │ search    │
│ CR (4)        │ │ Join key: │ │ Join key: │ │ Join key: │
│ TR (5)        │ │ tdocNumber│ │ sectionId │ │ tdocNumber│
└──────────────┘ └──────────┘ └──────────┘ └──────────┘
         │                         │             │
         │                         │     CR→TS   │
         └───── Join on tdocNumber ──────┘─────────────┘
                           Join on sectionId
```

### 0.4 Prerequisites

> This vector database extends the Phase-1 to Phase-5 knowledge graph and the Phase-7 TS vector database.
>
> - Link to Phase-1 TDoc and CR metadata using **tdocNumber**.
> - Use **modifiesSection** in the Phase-4 CR ontology to link clausesAffected to structured sections.
> - Join to the Phase-7 TS section vector database by mapping **clausesAffected → sectionId**.
> - Use the CR → Spec and CR → clausesAffected relationships in the graph database.
> - Basic semantic search works without graph data.
>
> **Relationship to the Phase-4 CQs:** The Phase-4 ontology defined 15 Competency Questions (CQs) for CRs. Phase-8 semantic search complements CQ1 (rationale for a change, using reasonForChange, summaryOfChange, and consequencesIfNotApproved) and CQ4 (links to Phases 1–3, using modifiesSection and modifiedByCR). CQ2 (cross-specification impact, using affectsCoreSpec/TestSpec/OMSpec) and CQ3 (CR Pack) use KG queries and are outside the scope of the Phase-8 vector database.
>

### 0.5 Dependencies

| Dependency | Required? | Purpose |
| --- | --- | --- |
| Phase-1 TDoc metadata | Required at design time | Defines tdocNumber and CR metadata |
| Phase-1 Neo4j instance | Optional at runtime | Queries CR → Spec and clausesAffected relationships. Basic semantic search works without it. |
| Phase-7 TS vector database | Optional | Search across CR change text and TS section text |
| Phase-3 TS ontology | Optional | Uses the hierarchy when mapping clausesAffected to sectionId |
| Phase-6 TDoc vector database | Optional | Search across CRs and general TDocs |
| Phase-2 resolution | Optional | Path from resolution through CR to changes |
| Phase-4 CR ontology | Optional | Provides modifiesSection and modifiedByCR, which link clausesAffected to structured sections |
| Phase-5 | None | No direct dependency |

### 0.6 Relationship to Phase-6 and Phase-7

Phase-8 uses Qdrant like Phase-6 (TDoc) and Phase-7 (TS), but indexes a different kind of document.

| Item | Phase-6 (TDoc vector database) | Phase-7 (TS vector database) | Phase-8 (CR vector database) |
| --- | --- | --- | --- |
| Input documents | TDoc DOCX (see Phase-1 Appendix A [P1-V01]) | TS DOCX (see the list in Phase-3 §2.1) | CR DOCX ([P8-V03] documents) |
| Document type | Less structured company contributions | Structured official 3GPP specifications | Semistructured CR form header and changed TS body text |
| Document structure | Varies by document | Strict heading hierarchy | CR form tables and TS heading hierarchy |
| KG join key | tdocNumber | sectionId | tdocNumber |
| Distinct metadata | Meeting, company, release | TS number, section number, level | category, workItem, clausesAffected |
| Index scope | Proof of concept: see Phase-6 [P6-V01] | Full: see Phase-7 [P7-V05] | Full: [P8-V01] chunks |
| Qdrant collection | Separate | Separate | Separate |

> **Difference from Phase-6:** Phase-6 covers all TDoc types, whereas Phase-8 focuses on CRs. Phase-8 uses structured CR form metadata (reason, summary, and clauses affected) and detects the TS section hierarchy in the change text.
>
>
> **Link to Phase-7:** Mapping clausesAffected to the Phase-7 sectionId lets users search CR change text for the reason why a TS section changed.
>

---

### 1. Terminology

Phase-8 uses three groups of terms.

### Existing terms from Phase-1 and Phase-3

| Term | Definition | Reference |
| --- | --- | --- |
| **CR** | Change Request, a document proposing a change to a TS | Phase 1 Tdoc.type = "CR" |
| **Tdoc** | Technical Document, a contribution submitted to a 3GPP meeting | Phase-1 Tdoc class |
| **tdocNumber** | Unique TDoc identifier (for example, R3-211263) | Phase-1 Tdoc.tdocNumber |
| **sectionId** | Unique TS section identifier (for example, 38.473-5.1.2.1) | Phase-3 Section.sectionId |
| **Section / Clause / clausesAffected** | These names refer to the same concept at different layers. **Section** is the ontology class name, as in Phase-3 §3.1. **Clause** is official 3GPP terminology, as in the CR form field "Clauses affected" and the source pattern `clause X.X.X`. **clausesAffected** is the legacy Phase-1 property that supplies the original string to the Phase-4 modifiesSection object property. This design uses “Section” in explanations and class names and keeps “Clause” and “clausesAffected” in CR form headers, quotations, and legacy property names. | Phase-3 §3.1 glossary |
| **Work Item** | 3GPP work item used to group CRs by feature | Phase-1 Tdoc.workItem |

### Terms from Phase-7

| Term | Definition | Reference |
| --- | --- | --- |
| **Chunk** | Searchable part of a document | Phase-7 Step 3 |
| **Embedding** | Vector representation of text | Phase-7 Step 0 |
| **Semantic search** | Search by similarity of meaning | Phase-7 Step 0 |

### Terms introduced in Phase-8

| Term | Definition | Example |
| --- | --- | --- |
| **CR form header** | Structured metadata tables at the start of a CR, with fields such as Title, Source, Category, Reason, Summary, and Clauses affected | Common to all CRs |
| **Change text** | TS text after the CR form header showing changes proposed for the specification | TS headings and changed paragraphs |
| **Category** | CR change type, such as B for a feature addition, F for a correction, and A for a change corresponding to a previous release | B, F |
| **Cover sheet** | Document grouping CRs from the same work item for TSG-RAN approval. Corresponds to **CRPack** in the Phase-4 ontology. | RP-251578 |
| **Change marking** | Revision marks for inserted or deleted content in the CR body (w:ins and w:del) | ins in most cases, del in some |
| **modifiesSection** | Phase-4 structured relationship linking a CR with the section it modifies (clausesAffected text to a Section node) | CR → Section(38.473-5.1.2.1) |

---

### 2. Data sources at a glance

| Item | Description |
| --- | --- |
| Inputs | CRs under RAN3 (Rel-15 through 19, [P8-V03] documents) |
| Document format | DOCX (3GPP CR form template) |
| Meetings | RAN3#91 through RAN3#130 (same as Phase-6 and Phase-10) |
| Target TS documents (core RAN3 38.4xx) | Same 24 as in Phase-3 §2.1: 38.401, 38.410–38.415, 38.420–38.425, 38.455, 38.460–38.463, and 38.470–38.475 |
| Release | Rel-15, Rel-16, Rel-17, Rel-18, Rel-19 |
| Category | F, A, B, D, C |

### 2.1 Target TS documents

The core scope is the same **24 TS documents** as in Phase-3 §2.1 (38.401, 38.410–38.415, 38.420–38.425, 38.455, 38.460–38.463, and 38.470–38.475). The observed CRs also include a few specifications outside the core RAN3 scope, such as older LTE 36.xxx, 37.xxx, and 29.413. The parser preserves the `specNumber` payload from the CR header. See implementation outputs (`cr_list.csv` and the Qdrant `WG CR Chunk VDB` payload) for the breakdown by TS.

> 38.423 and 38.473 account for most CRs and have the greatest impact on search quality.
>

### 2.2 Work item distribution

> See implementation data (cr_list.csv) for the CR distribution by work item.
>

### 2.3 Token distribution

> CR change text tends to be longer than Phase-7 TS sections, which mostly have fewer than 500 tokens.
>

### 2.4 Common CR document structure

CRs follow a two-part structure based on the 3GPP CR form template.

```
┌─────────────────────────────────────────┐
│  Part 1: CR form header (structured tables)  │
│  ┌─────────────────────────────────────┐ │
│  │ TS number, CR number, Rev, Version      │ │
│  │ Title, Source, Category, Release    │ │
│  │ Work Item, Date                    │ │
│  │ Reason for change                  │ │
│  │ Summary of change                  │ │
│  │ Consequences if not approved       │ │
│  │ Clauses affected                   │ │
│  │ Other specs affected               │ │
│  └─────────────────────────────────────┘ │
├─────────────────────────────────────────┤
│  Part 2: Change body (TS text)               │
│  ┌─────────────────────────────────────┐ │
│  │ --- unchanged text omitted ---      │ │
│  │ [Heading] 5.1.2.1 Resource alloc... │ │
│  │ Changed paragraphs (with revision marks)│ │
│  │ --- unchanged text omitted ---      │ │
│  │ [Heading] 5.1.3.2 Antenna port...  │ │
│  │ Changed paragraphs                      │ │
│  └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

### 2.5 CR form header fields

| Field | Data source | Example | Notes |
| --- | --- | --- | --- |
| TS number | Filename | 38.473 | Extracted from the filename |
| CR number | Filename | CR0728r2 | Extracted from the filename |
| Rev | Filename | r1 or empty | Extracted from the filename |
| TDoc number | Filename | R3-211263 | Extracted from the filename |
| Title | Portal collection | "Example: corrections to IAB definitions" | Portal data supplements DOCX tables with merged cells |
| Source | Portal collection | ZTE, Samsung, Huawei, Nokia | Portal wg_source |
| Category | Portal collection | F, A, B, D, C | Portal cr_category |
| Work Item | Portal collection | NR_IAB-Core | Portal work_items |
| Reason for change | DOCX parsing | "Example: NR IAB definitions need fuller coverage" | See Phase-4 [P4-V07] for coverage |
| Summary of change | DOCX parsing | "Example: clarify when a BH RLC channel ID must be unique" | Coverage comparable to Phase-4 [P4-V07] |
| Clauses affected | DOCX parsing | "3.1, 8.3.1, 8.4.2" | See Phase-4 [P4-V08] for coverage |
| Consequences if not approved | DOCX parsing | "Example: IAB nodes may behave differently" | Corresponds to Phase-4 CQ1-3 |
| Other specs affected | DOCX parsing | Core: 38.423, Test: - | Corresponds to Phase-4 CQ2 |
| Release | Filename | Rel-15 through 19 | Extracted from the filename |

> **CR form parsing:** When parsing the DOCX directly, merged cells can leave the Title and Source fields empty. Portal data can fill these fields. Reason, Summary, and Consequences coverage is comparable to the Phase-4 parsing results ([P4-V07], [P4-V08]).
>

### 2.6 Structure of the change body

Change text has the features below. See Appendix A for incidence rates and average distributions.

| Feature | Notes |
| --- | --- |
| Change marking (ins) | Revision marks identify inserted text. Most CRs use them. |
| Change marking (del) | Revision marks identify deleted text. More than half of CRs use them. |
| TS headings | Some change text uses TS section heading styles. Other change text includes section numbers in Normal paragraphs. |
| "unchanged text omitted" marker | Indicates that unchanged content has been omitted |
| Tables | CR form tables and body tables (see Appendix A for distribution) |

---

### 3. Design steps

| Step | Name | Key question | Output |
| --- | --- | --- | --- |
| Step 0 | Background | Why is this needed? | Problem statement, architecture, dependencies, basic analysis |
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
| Performance optimization | After implementation |
| CRs from WGs other than RAN3 | Limit this design to RAN3 |
| Visualization of revision marks | Focus is on search. Diff rendering is an implementation concern. |
| Tracking prior CR revisions | Increases complexity. A possible future extension. |

---

## Step 1. Objectives and scope

---

### 1.1 Objective

| Item | Description |
| --- | --- |
| Main objective | Semantic search over CR change text, with CR-specific metadata filters |
| Intended users | Standards engineers, hardware and software engineers, strategy and planning, and IP and patent specialists |
| **Scope** | **RAN3 CRs from Rel-15 through 19 ([P8-V03] documents)** |
| Target TS documents (core RAN3 38.4xx) | Same **24** as in Phase-3 §2.1 (see §2.1). The observed CRs include a few legacy LTE 36.xxx, 37.xxx, and 29.413 specifications. The parser preserves the original `specNumber` payload value. |
| Target meetings | RAN3#91 through RAN3#130 (same as Phase-6 and Phase-10) |

### 1.2 User needs

| User | Main need | Example question |
| --- | --- | --- |
| **Standards engineers** | Understand how a CR changed the TS | "What changes to 38.473 were related to handover?" |
| **Hardware and software engineers** | Determine why a technology or feature was introduced and check detailed changes | "Why is the F1AP IAB BAP address configuration defined this way?" |
| **Strategy and planning** | Understand changes and their scope by work item | "Which TS documents changed for IAB?" |
| **IP and patent specialists** | Trace reasons and history for changes to a section | "Find the rationale for changes to 38.473-5.2.1.1." |

---

### 1.3 Search scenarios

### Scenario 1. Search CR changes by technical keyword

| Item | Description |
| --- | --- |
| **Description** | Find relevant CR change text by technical keyword |
| **Users** | All users |
| **Search method** | Vector search alone |
| **KG dependency** | None |

| Example question | Expected result |
| --- | --- |
| "IAB BH RLC channel" | Return change text from 38.473 CR0728r2 (NR_IAB-Core) |
| "Xn handover preparation" | Return change text from 38.423 CR1056r1 (NR_IAB-Core) |
| "IAB BAP address configuration" | Return change text from 38.473 CR0722 and CR0838 (NR_IAB-Core) |

### Scenario 2. Find changes grouped by work item

| Item | Description |
| --- | --- |
| **Description** | Find changes from CRs belonging to a given work item |
| **Users** | Strategy and planning, standards engineers |
| **Search method** | Vector search with a metadata filter (workItem) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "NGAP-related changes for IAB" | workItem=NR_IAB-Core | Return NGAP-related change text from CRs in the work item |
| "Summarize all Network Energy Saving changes" | workItem=Netw_Energy_NR-Core | Retrieve change text from CRs in the work item for the LLM to summarize |
| "X2AP-related changes for TEI19" | workItem=TEI19 | Return X2AP-related change text from CRs in the work item |

### Scenario 3. Search by TS and technical keyword

| Item | Description |
| --- | --- |
| **Description** | Search for CR change text by technical keyword within a specific TS |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | Vector search with a metadata filter (specNumber) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "Xn Setup procedure" | specNumber=38.423 | Return change text related to Xn Setup in 38.423 CRs |
| "F1AP UE Context Setup" | specNumber=38.473 | Return change text related to UE Context Setup in 38.473 CRs |
| "Initial UE Message" | specNumber=38.413 | Return change text related to NGAP Initial UE Message in 38.413 CRs |

### Scenario 4. Search changes by CR category

| Item | Description |
| --- | --- |
| **Description** | Search changes by feature introduction (B) or correction (F) |
| **Users** | Strategy and planning, standards engineers |
| **Search method** | Vector search with a metadata filter (category) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "IAB routing features introduced in Rel-19" | category=B | Return IAB-related change text from Category B CRs |
| "Corrections related to mobility" | category=F | Return mobility-related change text from Category F CRs |

> **B → F pattern:** Eight work items showed a clear transition from feature introductions at RAN3#121 (Category B) to corrections at RAN3#122 (Category F). Combining category and meeting filters separates introductions from later corrections.
>

### Scenario 5. Trace changes to a TS section back to CRs

| Item | Description |
| --- | --- |
| **Description** | Find why a TS section changed and which CR changed it |
| **Users** | IP and patent specialists, standards engineers |
| **Search method** | Metadata filter (clausesAffected) → vector search |
| **KG dependency** | Optional. Precision improves with the Phase-3 section hierarchy and Phase-4 modifiesSection and modifiedByCR. |

| Example query | Search path | Expected result |
| --- | --- | --- |
| "Why did 38.473-8.3.1 change?" | Filter CRs whose clausesAffected includes 8.3.1 and return their reasons and change text | UE Context procedure CRs such as CR0728r2, CR0285r17, and CR0772r1 (NR_IAB-Core) |
| "Change history for Xn handover in 38.423" | Filter CRs whose clausesAffected covers the handover procedure and return change text | CR1056r1 and CR1057r1 (NR_IAB-Core), changes related to IAB Xn handover |

> **clausesAffected mapping:** See [P8-V02] for affected clauses parsed from CRs. Map them to the Phase-7 sectionId format ({specNumber}-{clause}) to find the CRs that changed a TS section. This represents the Phase-4 modifiesSection object property as vector database metadata.
>

### Scenario 6. Semantic search across CR and TS databases

| Item | Description |
| --- | --- |
| **Description** | Find TS sections similar to CR change text, or find CR changes similar to a TS section |
| **Users** | Standards engineers and IP specialists |
| **Search method** | Vector ↔ vector (Phase-7 ↔ Phase-8) |
| **KG dependency** | None. Uses embedding similarity, but requires Phase-7 Qdrant. |

| Example question | Expected result |
| --- | --- |
| "How is the CR's change reflected in the current TS?" | Embed CR change text and find similar TS sections in Phase-7 Qdrant |
| "CR change history related to the current 38.473-5.1.2.1 text" | Embed the TS section body and find similar CR change text in Phase-8 Qdrant |

> Scenario 6 requires Phase-7 and Phase-8 to use the same embedding model and compatible vector spaces.
>

### Scenario 7. Use Reason and Summary to find why a change was made

| Item | Description |
| --- | --- |
| **Description** | Find the purpose and rationale of a change using Reason, Summary, and Consequences in the CR form header. Supports Phase-4 CQ1 on reasons for changes. |
| **Users** | All users |
| **Search method** | Vector search over Reason, Summary, and Consequences text |
| **KG dependency** | None |

| Example question | Expected result |
| --- | --- |
| "Why was IAB inter-donor DU re-routing introduced?" | Return reason and summary from CR0910r1 (NR_IAB_enh-Core) |
| "Rationale for the X2AP rapporteur correction" | Return reason and summary from CR1817r1 (TEI19) |
| "Purpose of changes that introduced Network Energy Saving" | Return reason and summary from CR1129r11 (Netw_Energy_NR-Core) |

> Reason, Summary, and Consequences are structured text extracted from the CR form header (Phase-4 CR.reasonForChange, CR.summaryOfChange, and CR.consequencesIfNotApproved). Embedding these fields separately from Part 2 helps search specifically for the rationale. Step 3 evaluates whether to store them as separate chunks, metadata, or part of the change body.
>

---

### 1.4 Scenario summary

| Scenario | Search method | KG dependency | Phase-7 dependency | Priority |
| --- | --- | --- | --- | --- |
| 1. Technical keyword → CR | Vector search alone | None | None | High |
| 2. Changes by work item | Vector search and metadata filters | None | None | High |
| 3. TS plus keyword | Vector search and metadata filters | None | None | High |
| 4. Search by category | Vector search and metadata filters | None | None | High |
| 5. Trace CRs that changed a TS section | Metadata filter → vector search | Optional (Phase-3 and Phase-4) | None | Medium |
| 6. CR ↔ TS search | Vector ↔ vector | None | Phase-7 required | Low |
| 7. Search Reason, Summary, and Consequences | Vector search alone | None | None | High |

> **Priority:** High means the scenario runs with Phase-8 alone and is expected to be common. Medium requires a metadata mapping. Low requires another vector database and additional prerequisites.
>

---

### 1.5 Included and excluded content

### Include

| Item | Description | Notes |
| --- | --- | --- |
| CR form header text | Reason, Summary, Consequences, Title, and more | Structured metadata and searchable text. Supports Phase-4 CQ1. |
| Change body text | Revised TS text after the CR form, including revision marks | Primary search material |
| Text in tables | Text from table cells in the change body | Included in the corresponding chunk |
| Text with revision marks | Both inserted text (w:ins) and deleted text (w:del) | Extract both for search |
| Cover sheet metadata | RP number (crPackId), approval meeting (tsgMeeting), and work item grouping | Used as metadata. Corresponds to the Phase-4 CRPack class. |
| clausesAffected | List of TS section numbers changed by the CR | Metadata filter and Phase-7 join key. Corresponds to Phase-4 modifiesSection. |
| Other specs affected | Impact on core, test, and O&M specifications | Stored as metadata. Corresponds to Phase-4 CQ2 (affectsCoreSpec and others). |
| Equations | Linear equation text and its explanatory context | Include in place within the paragraph or table cell. Place deleted equations inside `[DEL]…[/DEL]` (§2.8.1). |

### Exclude

| Item | Reason | Notes |
| --- | --- | --- |
| Binary images and figures | Text extraction does not process binary content |  |
| CR form template boilerplate | Instructions for choosing a category, for example | Adds search noise |
| "unchanged text omitted" marker | Identifies unchanged material | No search value |
| Sections without tracked changes | Standard text reproduced in CRs that contain tracked changes | See the note below |
| Change History table | History at the end of the CR form | Already parsed into metadata |
| CRs from other WGs | Limit the scope to RAN3 | Possible future extension |
| Semantic search of cross-specification impacts | Phase-4 CQ2 (affectsCoreSpec/TestSpec/OMSpec) uses KG queries | Other specs affected is metadata, not embedded text |

> If a CR contains at least one revision mark (insertion, deletion, move, or formatting change), the Strategy C parser treats unmarked sections as context copied from the standard, not as changed text (`cr_revision_marks`). It retains every section in CRs with no marks. In marked CRs, it still retains the clauses listed in the cover sheet's Clauses affected field, their ancestors and descendants, and sections with manually underlined or struck-out text. It always retains text before the first heading. Strategies B and D are unchanged. Color and highlighting do not count: colors regularly appear in ASN.1 and references, and highlighting marks omissions. `unchangedSectionsOmitted` in `parse_stats.json` records omitted sections per CR (tdocNumber, specNumber, and section number). The chunk file's metadata field of the same name records the count.
>
> Evidence: In a random sample of 60 CRs from this WG, 20 had omissions totaling 1,441 sections. These included unchanged sections copied into the CR, parent headings without body text, and change markers. Unmodified ASN.1 lines with heading styles were also omitted (`R3-181491`).

---

### 1.6 KG integration patterns

| Pattern | Description | Scenarios |
| --- | --- | --- |
| **Vector search alone** | Semantic search without the KG | 1, 7 |
| **Vector search and metadata filters** | Narrow the Qdrant scope with metadata and perform semantic search | 2, 3, 4 |
| **Metadata filters → vector search** | Identify CRs by clausesAffected and retrieve change text. Vector database representation of Phase-4 modifiesSection. | 5 |
| **Vector ↔ vector** | Search across Phase-7 and Phase-8 Qdrant collections | 6 |
| **Vector search → KG** | Add CR metadata such as company, meeting, and release after semantic search | All scenarios (result enrichment) |

---

### 1.7 Relationship to Phase-7 retrieval scenarios

| Phase-7 scenario | Phase-8 counterpart | Notes |
| --- | --- | --- |
| 1. Technical keyword → TS section | Scenario 1. Technical keyword → CR change text | Both databases accept the same keywords |
| 2. TS plus keyword | Scenario 3. TS plus keyword | Same structure, with CR as the return type instead of TS |
| 3. Section hierarchy and body text | No direct counterpart | CRs have no corresponding hierarchy |
| 4. References between TS documents | No direct counterpart | CRs have no corresponding reference relationship |
| 5. TDoc ↔ TS search | Scenario 6. CR ↔ TS search | Phase-8 focuses on CRs |
| 6. TS changes from a CR | Scenario 5. Trace a changed TS section to a CR | Phase-8 returns the CR's change text itself |
| 7. Semantic search | Included in Scenarios 1 and 7 |  |

> **Key difference:** Phase-7 retrieves what the TS currently says. Phase-8 retrieves why and how it changed. Combining them brings current text and reasons for changes together.
>

---

### 1.8 Relationship to Phase-6 retrieval scenarios

| Phase-6 scenario | Phase-8 counterpart | Notes |
| --- | --- | --- |
| 1. Technical keyword → TDoc | Scenario 1. Technical keyword → CR | Phase-8 focuses on CRs and uses CR-specific metadata |
| 2. Company and technology → TDoc | Scenarios 2 to 4. Metadata filter plus keyword | Phase-8 uses CR-specific filters such as workItem and category |
| 3. Resolution → TDoc | No direct counterpart | Resolutions are outside Phase-8. Use the Phase-2 → Phase-6 path. |
| 4. Specification clause → TDoc | Scenario 5. Trace a changed TS section to a CR | Phase-6 goes from clause to TDoc. Phase-8 goes from clause to the CR's change text. |
| 5. Semantic search | Scenarios 1 and 7 |  |

> **Relationship to Phase-6:** Phase-6 provides general retrieval over all TDocs (see Phase-1 [P1-V01]). Phase-8 supports precise CR search with category, workItem, clausesAffected, and other CR-specific metadata. CRs are searchable in Phase-6, but structured CR form headers and the Phase-7 sectionId connection are specific to Phase-8.
>

---

### 1.9 Design decisions

### 1.9.1 Store Reason, Summary, and Consequences

| Item | Description |
| --- | --- |
| **Decision** | Compare the three options and make the final choice in Step 3. |
| **Option A** | Separate chunk. Store Reason, Summary, and Consequences together in a dedicated chunk for Scenario 7. |
| **Option B** | Prepend the Reason, Summary, and Consequences text to each change body chunk. |
| **Option C** | Store them as Qdrant string metadata for filtering, without semantic search. |
| **Rationale** | Reason, Summary, and Consequences average one to two sentences. Separate embeddings may have low information density. The text should stay connected to the change body. |
| **Phase-4 mapping** | reasonForChange, summaryOfChange, consequencesIfNotApproved (CQ1-1, CQ1-2, CQ1-3) |

### 1.9.2 Handle change marking (ins/del)

| Item | Description |
| --- | --- |
| **Decision** | Extract both inserted and deleted text and make both searchable. |
| **Reading** | Read body and table cell paragraphs with `docx_text.chunk_text(deleted=MARK)`. Include text in `w:ins` directly. Keep text in `w:del` in its original position between `[DEL]…[/DEL]` markers, including any equations |
| **Deleted table rows** | If a row has a deletion mark (`w:trPr/w:del`), enclose all its cell text in one `[DEL]…[/DEL]` pair (`docx_text.table_rows(deleted=MARK)`). |
| **Titles** | Read section titles without deleted text or equations. If that gives an empty title, as in a completely deleted section, include the deleted text |
| **Rationale** | Deleted text helps answer questions about what a specification said previously. Extracting only insertions loses context about the transition. |
| **Trade-off** | Deleted text increases chunk size. The impact is limited because change bodies are small even across [P8-V03] documents. |
| **Metadata** | Do not add a per-block changeType (ins/del/unchanged) field. Delimit deleted text inside the chunk with `[DEL]…[/DEL]`. |

### 1.9.3 Priority for Scenario 6 (cross-database search)

| Item | Description |
| --- | --- |
| **Decision** | Assign low priority |
| **Rationale** | This requires the same embedding model as Phase-7 and both Phase-7 and Phase-8 implementations. |
| **Trade-off** | Linking CRs and TS is a key use case. Scenario 5 makes a metadata-based link available first using clausesAffected. |

### 1.9.4 Cover sheet scope

| Item | Description |
| --- | --- |
| **Decision** | Use cover sheets as metadata only. Do not create separate chunks. |
| **Rationale** | A cover sheet lists CRs and supplements their metadata (RP number, work item, and approval meeting). It has no standalone search value. |

### 1.9.5 Include CRs outside the core TS scope

| Item | Description |
| --- | --- |
| **Decision** | Preserve the original specification number in `specNumber` and restrict searches with specification filters as needed. |
| **Rationale** | As described in §0 and §1, the parser also covers CRs outside the core RAN3 TS list, such as legacy LTE. To join Phase-7, check separately whether the corresponding specification and section exist in that TS collection. |

### 1.9.6 Share responsibilities with Phase-4 CQs

| Item | Description |
| --- | --- |
| **Decision** | Define which of the 15 Phase-4 CQs Phase-8 addresses through semantic search. |
| **CQ1 (change rationale)** | Phase-8 Scenario 7 enables semantic search over reason, summary, and consequences, where the KG supported exact matching only. |
| **CQ2 (cross-specification impact)** | Outside Phase-8. Store Other specs affected as metadata and search it with KG queries such as affectsCoreSpec. |
| **CQ3 (CR Pack)** | Outside Phase-8. Store cover sheet (CRPack) data as crPackId and tsgMeeting metadata. Search it with KG queries. |
| **CQ4 (linked analysis)** | Partially covered by Scenarios 5 and 6. CQ4-1 (Section → CR rationale) combines a clausesAffected filter and reason search. CQ4-3 (WI → Section → change rationale) combines workItem and clausesAffected filters. |

---

## Step 2. Data sources

---

### 2.1 Input documents

| Item | Description |
| --- | --- |
| Inputs | CRs under RAN3 (Rel-15 through 19, [P8-V03] documents) |
| Document format | DOCX (3GPP CR form template) |
| Version | One version (the last approved one) |
| PoC scope | None. The full scope is small enough for a PoC. |

---

### 2.2 Typical CR structure

CRs follow a two-part structure based on the 3GPP CR form template.

```
┌─────────────────────────────────────────┐
│  Part 1: CR form header (structured tables)  │
│  ┌─────────────────────────────────────┐ │
│  │ TS number, CR number, Rev, Version      │ │
│  │ Title, Source, Category, Release    │ │
│  │ Work Item, Date                    │ │
│  │ Reason for change                  │ │
│  │ Summary of change                  │ │
│  │ Consequences if not approved       │ │
│  │ Clauses affected                   │ │
│  │ Other specs affected               │ │
│  └─────────────────────────────────────┘ │
│  Tables: 3–4, depending on the CR          │
├─────────────────────────────────────────┤
│  Part 2: Change body (TS text)               │
│  ┌─────────────────────────────────────┐ │
│  │ --- next change / unchanged ---     │ │
│  │ [Heading] 5.1.2.1 Resource alloc... │ │
│  │ Changed paragraphs (with revision marks)│ │
│  │ --- next change / unchanged ---     │ │
│  │ [Heading] 5.1.3.2 Antenna port...  │ │
│  │ Changed paragraphs                      │ │
│  └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

### Boundary between Part 1 and Part 2

Detect the boundary between Part 1 and Part 2 by these signals.

| Boundary signal | Description |
| --- | --- |
| Unchanged or omitted marker | Starts with a marker such as "--- unchanged text omitted ---" |
| TS heading | The change body starts immediately with a heading style |
| Not detected | Very short body text, possible in an isolated CR |

> The first nonempty paragraph after the last CR form table is a reliable boundary between Part 1 and Part 2. See Appendix A for the breakdown of boundary signals.
>

---

### 2.3 Part 1: CR form header fields

See Step 0 §2.5 for sources and coverage by field.

> **Reason, Summary, and Consequences:** These short fields explain why a change was made (supports Phase-4 CQ1).
>
>
> **Other specs affected:** Store as metadata and exclude from semantic search, as specified in Step 0.
>

---

### 2.4 Part 2 structure: Proposed changes

### 2.4.1 Heading structure

Heading structure in CR change bodies has the characteristics below. See Appendix A for the measured distribution.

- Many CRs have headings, but others use only the Normal style. See Appendix A for the proportion.
- CRs with headings have several on average. The count across CRs ranges from zero to dozens.
- Heading levels range from 1 to 6, most commonly levels 3 and 4. See Appendix A for the breakdown.

> **Note:** Heading level counts use the parser's exact detection rules. Chunk strategy classification (§2.9) uses the same heading_count.
>

> **Difference from Phase-7:** Phase-7 TS documents have a complete heading hierarchy and every section has a heading. Phase-8 CRs contain excerpts for the proposed changes, so their heading structure may be incomplete or absent. CRs without headings require a separate chunking strategy.
>

### 2.4.2 Representative CRs without headings (7 Rel-19 cases observed for RAN3)

| TS | CR (TDoc) | Tokens (estimated) | Work item | Styles |
| --- | --- | --- | --- | --- |
| 38.401 | CR0428r7 (R3-253946) | ~1,925 | NR_Mob_enh2-Core | Normal only |
| 38.401 | CR0462r6 (R3-256005) | ~3,562 | NR_Mob_Ph4-Core | Normal + B1 |
| 38.401 | CR0463r6 (R3-256011) | ~3,764 | NR_SL_relay_multihop-Core | Normal + B1/TH |
| 38.423 | CR1438r1 (R3-250780) | ~5,566 | NR_IAB_enh-Core | Normal + B1 |
| 38.423 | CR1440r2 (R3-250880) | ~7,330 | NR_SON_MDT-Core, TEI18 | Normal + B1/B2 |
| **38.473** | **CR1592r3 (R3-258750)** | **~6,332** | **NR_pos_enh2-Core** | **Normal only** |
| 38.473 | CR1591r2 (R3-258076) | ~6,268 | NR_pos_enh2-Core | Normal only |

> **Representative CR (CR1592r3):** This long body text uses only Normal style and has no headings (see Appendix A for tokens). It cannot be split by section, so it requires token-based splitting. Rel-19 RAN3 strategy D cases are concentrated in 38.401 and 38.423. References to 38.413 and 38.473 came from an earlier RAN1 adaptation and do not reflect the RAN3 measurements.
>

---

### 2.5 Change body token distribution

### 2.5.1 Token counts by TS

See Appendix A for CR counts, total tokens, and per-CR mean, minimum, and maximum by TS. 38.473 (F1AP) accounts for most tokens. Together with 38.413 (NGAP) and 38.423 (XnAP), it contributes most to search quality. RAN3 CRs are concentrated in interface protocol specifications (38.4xx). Some have very large body text and are the main targets for splitting.

### 2.5.2 CR size distribution

Change bodies range from short header-only CRs to more than 50K tokens. Large CRs account for most tokens, so how they are split affects search quality. See Appendix A for observed CR and token counts by size.

---

### 2.6 Change marking distribution

See Step 0 §2.6 for the structure of change bodies.

> **Key observation:** Most text is unchanged context surrounding a change. Inserted text is a small share, and deleted text is smaller still.
>
>
> **Check on the Step-1 decision:** Including both insertions and deletions is useful. Deleted text adds very few tokens and helps retrieve what the document said before the change.
>

---

### 2.7 Unchanged and next-change markers

Many CRs have unchanged or next-change markers. Most marker patterns include "omitted" and fewer contain "unchanged". See Appendix A for incidence and pattern counts.

> Markers show that material is unchanged or indicate the start of the next change. Step 1 excludes them from searchable text. They have no search value themselves but can **help detect section boundaries**. Step 3 makes that decision.
>

| Item | Description |
| --- | --- |
| **Decision** | Exclude markers indicating the start, end, or omission of changed material, such as “<End of modified section 1>” or “<< Unchanged sections omitted >>”, from change body chunks. Apply the same `_is_change_marker` rule to paragraphs, text boxes anchored to paragraphs, and table rows. |
| **Rules** | Use the RAN1 Phase 8 rules, including dashes, word matches, associated words, joined forms, clause numbers, `omit`, forms retained as body text, and rows. See [RAN1 CR design specification](../../../RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md) §2.7 |

---

### 2.8 Handle special elements

| Element | Vector database handling |
| --- | --- |
| **Equations (OMML and equation objects)** | Convert to linear notation and include in place. Put deleted equations in `[DEL]…[/DEL]` (§2.8.1). |
| **Images** | Exclude binary content. |
| **Tables in the body** | Extract cell text and include it in the corresponding chunk. |
| **CR form tables** | Parse separately into metadata from Part 1. |

> See §2.8.1 for equation counts and Appendix A for counts and incidence of other elements. Some CRs contain body tables. Cell text contributes to the meaning of the change and is included in chunks. All CRs have CR form tables in Part 1.

### 2.8.1 Process equations

| Handling | Description |
| --- | --- |
| Equations (OMML) | Convert to linear notation in place within a paragraph or table cell |
| Equation objects (OLE, Equation Editor 3, MathType) | Decode the object's MTEF and insert the resulting linear notation. If decoding fails or its characters differ from the preview, use text from the preview. Skip previews that are not equations. |
| Deleted equations | Place equations inside revision mark `w:del` within `[DEL]…[/DEL]` together with the deleted text (§1.9.2). |
| Text around equations | Include explanatory text such as "where X is..." and "The value is given by...". |
| Section titles | Skip equations in titles (§1.9.2). |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in place in the change body chunks using `docx_text.chunk_text(deleted=MARK)`. Equations within a tracked deletion appear inside `[DEL]…[/DEL]` with the deleted text |
| **Rationale** | Omitting equations drops subscripted and superscripted identifiers that occur nowhere else in a chunk. Of 3,091 CR documents selected by the parser (`collect_cr_files`), 300 were measured by sorting paths and taking every tenth file. Six documents had equations. Of 23 equations not marked as deleted (10 OMML and 13 equation objects), 20 used subscripted or superscripted identifiers. In all 20, at least one such identifier occurred only in equations within its document, rather than in body text, tables, footnotes, or endnotes. Counting identifiers by document, all 6 (100%) were equation-only. For 38.473 CR1667r1 (Rel-19, R3-258835), 2 of 2 identifiers appeared only in its 6 equations. No equation in the sample was inside a deletion mark. Queries for such identifiers cannot find a chunk with the corresponding definition or calculation if equations are omitted. |
| **Measurement** | An identifier counted as appearing outside equations if its characters occurred as a substring after removing whitespace, or if its linear representation occurred as written. This gives a conservative count of equation-only identifiers. The scan covered the full documents, including equations in CR Form tables and outside the change body |
| **Storage** | Equation text appears only in chunk bodies. No separate equation file is written. |

### 2.8.2 Process tables

| Type | Count | Handling |
| --- | --- | --- |
| CR form tables | 8,284 | Parse Part 1 and extract metadata |
| Body tables | 5,206 | Extract cell text and include it in the corresponding section chunk |
| Table captions | Not measured | Include caption text in the corresponding chunk |

> CR body tables commonly describe parameters and conditions, in the same format as TS tables in Phase-7. Extract and include cell text in the corresponding section chunk.
>

---

### 2.9 Preliminary chunking strategy classification

The analysis assigns CRs to four chunking strategies.

| Strategy | Criterion |
| --- | --- |
| **A. Header only** | Little or no body text (header only) |
| **B. Single chunk** | Ordinary body text that fits in one chunk |
| **C. Split by section** | Several headings allow splitting by section |
| **D. Split by tokens** | Large body with no headings or few headings |

> See Appendix A for CR counts and examples by strategy.

> **Strategy A:** Do not create a change body chunk. Append short body text to the header chunk for searching with Reason, Summary, and Consequences (§3.7).
>
>
> **Strategy B:** Store the entire CR in one chunk without splitting.
>
> **Strategy C:** Split the change body by section using its headings, as in Phase-7.
>
> **Strategy D:** A large body has no headings or just one. Split by tokens or use markers such as "next change". CR0728r2 (NR_IAB-Core) is an example.
>
> Step 3 designs the chunk size, overlap, and metadata for each strategy.
>

---

### 2.10 CR characteristics by TS

| TS | Key characteristics | Chunking considerations |
| --- | --- | --- |
| **38.473** | F1AP, the CU/DU split interface. Largest token share. | Many large CRs. Most frequent searches. |
| **38.423** | XnAP, control procedures between NG-RAN nodes | Mainly split by section |
| **38.413** | NGAP, NG interface procedures and IE definitions. High proportion of CRs without headings. | Frequently requires token-based splitting |
| **38.401** | NG-RAN architecture and procedures at a glance | Mostly single chunks or small section splits |
| **38.460** | E1 general aspects (gNB-CU-CP/UP split) | Split by section |
| **38.461** | E1 layer 1 (signalling transport L1) | E1 metadata |
| **38.455** | NRPPa (NR Positioning Protocol A) | Mostly single chunks |
| **38.462** | E1 signalling transport | E1 metadata |
| **38.410** | NG general aspects | Mostly single chunks |
| **Other (7 TS documents)** | Small scope (38.420/425/463/470 and others) | Mostly single chunks |

> See Appendix A for CR counts and total tokens by TS.

---

### 2.11 Map to the Phase-4 ontology

Map the Step-2 findings to Phase-4 CR ontology properties.

| Phase-4 property | Phase-8 data source | Step-2 finding | Handling |
| --- | --- | --- | --- |
| reasonForChange (DP) | CR form "Reason for change" | See [P4-V07] for coverage | Searchable text |
| summaryOfChange (DP) | CR form "Summary of change" | Coverage comparable to [P4-V07] | Searchable text |
| consequencesIfNotApproved (DP) | CR form "Consequences..." | Coverage comparable to [P4-V07] | Searchable text |
| modifiesSection (OP) | clausesAffected → sectionId | [P8-V02] | Qdrant metadata array |
| belongsToCRPack (OP) | Cover sheet → CRPack | Extracted from the cover sheet | Qdrant metadata |
| affectsCoreSpec (OP) | "Other specs affected" | Applies to some CRs | Metadata only, not searchable text |

---

### 2.12 Compare document structure with Phase-7

| Item | Phase-7 (TS) | Phase-8 (CR) | Reason for difference |
| --- | --- | --- | --- |
| Document count | See Phase-3 §2.1 | [P8-V03] | CRs are separate documents by feature |
| Total tokens | See Phase-7 Appendix A | See the Phase-8 §2.5 snapshot | CRs cover only changes but are numerous |
| Heading completeness | 100% by definition (every section) | See the Phase-8 §2.4 snapshot | CRs contain excerpts, so headings are incomplete |
| Container sections | [P7-V03] | Not applicable | CRs do not contain empty structural sections |
| Tokens per section | See Phase-7 §2.4 | See the Phase-8 §2.5 snapshot | CRs present related material together |
| Special elements (equations) | 22 equations in 4 of 24 TS documents (Phase-7 §2.6.4) | 23 equations in 6 of 300 sampled CRs (§2.8.1) | - |
| Change marking | None | unchanged, ins, and del (see §2.7 snapshot) | Specific to CRs |

---

## Step 3. Storage structure

---

### 3.1 Chunk units

### 3.1.1 Default rules

| Item | Description |
| --- | --- |
| **Two-part chunk structure** | Store **header chunks** and **body chunks** separately for each CR |
| **Header chunk** | Combined Reason, Summary, and Consequences text. One per CR. |
| **Body chunks** | Part 2 change text divided into 1 to N chunks by section or tokens |
| **Rationale** | Scenario 7 searches reasons for changes. Scenarios 1 to 6 search change text. Embedding them separately helps each search target the right content. |

> **Decision for Step 1 §1.9.1:** Use option A (separate chunks).
>
> - Option B prepends the same text to every body chunk, adding embedding noise.
> - Option C stores metadata only and cannot support semantic search.
> - With option A, header text (average 272 tokens) exceeds the minimum size for standalone embeddings, which helps maintain quality.

### 3.1.2 Differences from Phase 7

| Item | Phase 7 (TS) | Phase 8 (CR) |
| --- | --- | --- |
| Chunk unit | One section per chunk (fixed) | **Four strategies** (A/B/C/D) |
| Header chunk | None | One per CR (Reason, Summary, and Consequences) |
| Splitting | Oversized sections only ([P7-V04]) | Combination of heading-based and token-based splitting |
| Heading completeness | 100% by definition | See Phase-8 §2.4.1 snapshot. Some CRs have no headings. |

---

### 3.2 Four chunking strategies

Step 2 §2.9 identified four strategies. Their detailed design follows.

### Strategy A. Header only (12 cases, body < 100 tokens)

| Item | Description |
| --- | --- |
| Inputs | Body under 100 tokens. 38.455 CR0071 (33 tokens) and 38.455 CR0074 (33 tokens). |
| Chunks | **One header chunk only**. Do not create a body chunk. |
| Rationale | A very short body produces a poor standalone embedding. Append the body to the header so both are searchable in one chunk. |
| Body handling | Append `Change text: {body text}` to the end of the header before embedding. Also store the full body in the bodySnippet metadata field. |

### Strategy B. Single body chunk (620 cases, body < 2K tokens)

| Item | Description |
| --- | --- |
| Inputs | Body between 100 and 2,000 tokens, with or without headings |
| Chunks | **One header chunk** plus **one body chunk** |
| Rationale | No split is needed. One chunk fits all the change text. |

### Strategy C. Split by section (508 cases, Heading ≥ 2)

| Item | Description |
| --- | --- |
| Inputs | Body ≥ 2K tokens with at least 2 headings |
| Chunks | **One header chunk** plus **N body chunks by section** |
| Split rule | Treat Heading 1–6 styles as section boundaries |
| Oversized sections | Split further at paragraph boundaries if a section exceeds the maximum chunk size |
| Rationale | Same approach as Phase-7. A heading marks a meaningful unit. |

> **Strategy C details:** Split the change body by section based on its headings. Apply the §3.3 target size within each section, and verify the final limit using [P8-V04] HARD_MAX. See Appendix A for measured chunk counts per CR.
>

### Strategy D. Split by tokens (large body with no headings or few headings)

| Item | Description |
| --- | --- |
| Inputs | Large body and no headings or few headings (see implementation settings for thresholds) |
| Chunks | **One header chunk** plus **N body chunks split by tokens** |
| Split rule | Split at paragraph boundaries (`split_by_tokens`). Change marker paragraphs are removed from the body and cannot act as split boundaries (§2.7). |
| Piece size | (See implementation settings) |
| Overlap | (See implementation settings) |
| Rationale | Without headings, the parser cannot split by section. |

> **Strategy D details:** 83 CRs produced 321 body chunks.
>

---

### 3.3 Chunk size limits

| Item | Value | Applies to | Notes |
| --- | --- | --- | --- |
| **Small chunk merge threshold** | (See implementation settings) | Strategy C body chunks | `_merge_small_chunks` merges small chunks with adjacent ones. A CR may have one chunk only, or chunks may remain short after merging. This is not a guaranteed minimum for every final chunk. |
| **Maximum chunk size** | (See implementation settings) | Body chunks | Target size. Split above it. |
| **Header chunk** | ~88 tokens (mean) | One per CR | 36 tokens minimum and 170 maximum. Usually one chunk. Split according to the HARD_MAX rule above 6,500 tokens. |
| **Overlap** | (See implementation settings) | Between split chunks | Maintains context for extra splits in Strategy C and splits in Strategy D. `split_by_tokens` keeps adding text, even if the next paragraph goes past the target, when the amount of new text excluding the carried overlap is below `MIN_CHUNK_TOKENS`. |
| **HARD_MAX (absolute limit)** | [P8-V04] tokens | All chunks | Apply separately to header and body lists for each CR (TDoc) with `_harden_keep_prefix`. When all chunks already fit, keep the shared `enforce_hard_max` result. For oversized chunks, remove the initial CR prefix (header `[CR x for spec]`, body `[CR x …]`). Use the shared splitter with a limit reduced by the prefix token count, forcing a row or character split if one paragraph exceeds it. Restore the prefix to each piece. Append `-NNN` to the parent ID using the next free number if an ID collides. Reassign chunkIndex and totalChunks for the whole list. For Strategy D, rewrite `Part i/N` to reflect final body chunk position and count. When restoring the prefix takes a piece over the limit, reduce the split size by the excess and split again. |
| **EMBEDDING_MODEL** | [P8-V05] | - | Model limit: 8,192 tokens |

> **Difference from Phase-7:** Phase-7 uses split threshold [P7-V06], target piece size [P7-V07], and overlap [P7-V08]. Phase-8 selects a strategy rather than applying one global split threshold.
>

---

### 3.4 Metadata schema

### 3.4.1 Shared metadata (all chunks)

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **chunkId** | String | Unique chunk ID | "R3-211263-body-003" | Retrieval and updates |
| **tdocNumber** | String | TDoc number (**KG join key**) | "R3-211263" | Join to the KG (Phase-1) |
| **chunkType** | String | Chunk type | "header" / "body" | Separate Scenario 7 from Scenarios 1 to 6 |
| **specNumber** | String | Target TS number | "38.473" | Filter (Scenario 3) |
| **crNumber** | String | CR number | "CR0728r2" | Identification |
| **category** | String | CR category | "B" / "F" | Filter (Scenario 4) |
| **workItem** | String | Work item | "NR_IAB-Core" | Filter (Scenario 2) |
| **meeting** | String | Meeting | "RAN3#111" | Filter by canonical meeting number. Remove the `-e` suffix under the Phase-10 canonicalMeetingNumber rule. |
| **source** | String | Submitting company | "ZTE" | Filter |

### 3.4.2 Additional metadata for body chunks

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **clausesAffected** | String[] | Changed sections | ["3.1", "8.3.1", "8.4.2"] | Filter (Scenario 5). Phase-4 modifiesSection. |
| **sectionIds** | String[] | Phase-7 sectionId format | ["38.473-8.3.1"] | Phase-7 join key |
| **chunkSectionId** | String | Section for this chunk (Strategy C) | "38.473-8.3.1" | Section-level identification |
| **chunkIndex** | Integer | Position after splitting (0-based) | 0, 1, 2 | Restore order |
| **totalChunks** | Integer | Number of body chunks for the CR | 5 | Context |
| **strategy** | String | Chunking strategy used | "A" / "B" / "C" / "D" | Debugging and analysis |

### 3.4.3 Additional metadata for header chunks

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **title** | String | CR title | "Example: corrections to IAB definitions" | Display in results |
| **bodySnippet** | String | First 200 body characters (full body for Strategy A) | "Example: change in Section 3.1" | Preview |
| **crPackId** | String | Cover sheet RP number | "RP-210231" | Join to Phase-4 CRPack |
| **tsgMeeting** | String | TSG meeting from the cover sheet | "RAN#93-e" | Phase-4 CRPack.tsgMeeting |
| **clausesAffected** | String[] | Changed sections | ["3.1", "8.3.1", "8.4.2"] | Phase-4 modifiesSection. Supports Scenario 5. |
| **sectionIds** | String[] | Phase-7 sectionId format | ["38.473-8.3.1"] | Phase-7 join key. Supports Scenario 6. |

### 3.4.4 Map to the Phase-4 ontology

| Qdrant metadata | Phase-4 property | Type or use |
| --- | --- | --- |
| Text with chunkType="header" | reasonForChange + summaryOfChange + consequencesIfNotApproved | Embedding input |
| clausesAffected[] | modifiesSection (OP) | Metadata array |
| sectionIds[] | modifiesSection → sectionId | Phase-7 join |
| crPackId | belongsToCRPack → crPackId | Metadata |
| tsgMeeting | CRPack.tsgMeeting | Metadata |
| tdocNumber | CR identifier (Phase-1) | KG join key |
| (KG only) | affectsCoreSpec / affectsTestSpec / affectsOMSpec | Outside vector database scope. Use graph queries. |
| (KG only) | hasCR (CRPack → CR inverse relationship) | Outside vector database scope. Use graph queries. |

> **Cross-specification impact (Phase-4 CQ2):** affectsCoreSpec, affectsTestSpec, and affectsOMSpec applied to one case only, so they were omitted from Qdrant metadata. Use KG queries for these relationships and for hasCR (the inverse relationship from CRPack to CR).
>

> **Why modifiesSection (Phase-4 OP) and sectionIds[] and clausesAffected[] (Phase-8 metadata) both represent the same inputs** (resolves audit round 3 J-3):
>
> | Aspect | Phase-4 modifiesSection | Phase-8 sectionIds[] / clausesAffected[] |
> | --- | --- | --- |
> | Store | Neo4j (KG) | Qdrant (vector database payload) |
> | Use | Structural queries: traverse `CR → Section` and trace affectedBy | Vector filter: semantically search CRs affecting a specific section |
> | Query | Graph traversal (cross-entity join) | Top-K vector search with filtering |
> | Access | Neo4j traversal | Qdrant inverted index (payload_index) |
>
> The KG and vector database use separate storage processes and file systems. They must share **one normalized parse result**. The Phase-4 parser extracts the CR DOCX `clausesAffected` header under one normalization rule. Phase-4 loads it as a `modifiesSection` relationship in the KG, and Phase-8 loads the same result as vector database metadata. Both paths must use **the same parsing logic**.
>
> 1. Reuse the Phase-4 parser. Phase-8 `01_parse_cr_chunks.py` must `import` the Phase-4 `clausesAffected` normalization function and call it, without duplicating the logic.
> 2. Follow R-MS-SYNC. If Phase-4 changes how it extracts `clausesAffected`, re-embed or update Phase-8 metadata. Cross-reference the changes when editing the designs for the two phases.
> 3. Run the validation CQ (V-3 orphan points). The Phase-8 `sectionIds` must match the sectionId values of the Phase-4 `modifiesSection` relationships. See the KG and vector database sectionId comparison in §4 for the cross-check.
>
> The overlap is deliberate because the two stores serve different queries. The shared parser is authoritative. Apply R-MS-SYNC when changing either phase design.


---

### 3.5 Chunk ID rules

| Chunk type | Pattern | Example |
| --- | --- | --- |
| Header chunk | `{tdocNumber}-header` | "R3-211263-header" |
| Body chunk (single) | `{tdocNumber}-body-000` | "R3-211263-body-000" |
| Body chunk (split) | `{tdocNumber}-body-{NNN}` | "R3-211263-body-003" |

> NNN uses three zero-padded digits. Three digits are sufficient.
>

---

### 3.6 Estimated chunk count

| Strategy | Header chunks | Body chunks |
| --- | --- | --- |
| A (header only) | One per CR | None |
| B (single body chunk) | One per CR | One per CR |
| C (section split) | One per CR | N, based on headings |
| D (token split) | One per CR | N, based on tokens |

> See [P8-V01] for the total chunk count. It is larger than Phase-7 ([P7-V05]). See Appendix A for CR and chunk counts by strategy.
>

> Strategy C is the main source of body chunks. Strategy B covers the most CRs, but produces only one body chunk per CR.
>

### 3.6.1 Representative Strategy D cases

| TS | CR (TDoc) | Tokens | Headings | Estimated chunks |
| --- | --- | --- | --- | --- |
| 38.473 | R3-212799 (CR0772r1, NR_IAB-Core) | ~16,937 | 0 | 12 |
| 38.413 | R3-224053 (CR0790r2, NR_newRAT-Core/TEI16) | ~12,206 | 0 | 10 |
| 38.413 | R3-224099 (CR0791r3, NR_newRAT-Core/TEI16) | ~12,206 | 0 | 10 |
| 38.473 | R3-223201 (CR0878, NR_newRAT-Core/TEI16) | ~10,570 | 0 | 8 |
| 38.473 | R3-224097 (CR0879r1, NR_newRAT-Core/TEI16) | ~10,570 | 0 | 8 |
| 38.473 | R3-225136 (CR0981r1, NR_IAB_enh-Core) | ~9,875 | 0 | 8 |
| 38.473 | R3-211263 (CR0728r2, NR_IAB-Core) | ~9,687 | 0 | 8 |
| 38.473 | R3-234149 (CR1202, NR_IAB-Core) | ~8,124 | 0 | 6 |
| 38.473 | R3-204177 (CR0575r1, NR_newRAT-Core) | ~7,018 | 0 | 6 |
| 38.473 | R3-204178 (CR0576r1, NR_newRAT-Core) | ~7,018 | 0 | 6 |

> Shows the top 10. See parsing logs for all 83 cases.
>

---

### 3.7 Header chunk text

Text template for embedding a header chunk:

```
[CR {crNumber} for {specNumber}]
Reason for change: {reasonForChange}
Summary of change: {summaryOfChange}
Consequences if not approved: {consequencesIfNotApproved}
Change text: {change body}          (Strategy A only)
```

| Item | Description |
| --- | --- |
| Token count | See Appendix A for the range in header text length. Header length varies by CR. |
| Structure | Structured text. Include field labels to give context for search. |

> Including labels such as "Reason for change:" in the text helps queries about the reason match relevant chunks.
> Only Strategy A adds a `Change text:` line. Removing marker paragraphs such as `<End of modified section>` from the token count can move a short CR from strategy B to A. Embedding the header alone would then make its changes unsearchable. For example, the CSI-RS/SSB beam correspondence statement in RAN4 R4-1913520 is in the body only. With fewer than 100 tokens, the body does not drown out Reason and Summary.
>

---

### 3.8 Body chunk text

### Strategy B (one body chunk)

```
[CR {crNumber} | {specNumber} | Clauses: {clausesAffected}]
{full change body text}
```

> In `{clausesAffected}`, include the CR cover sheet field as written (collapse repeated whitespace only) using `clauses_affected_text`. The list of validated section numbers (`clauses_affected_list`, used for payload `clausesAffected` and `sectionIds`) omits labels like new sections (`5.2.x`), `ASN.1`, `All`, annexes, and table cells, making those terms unsearchable. In R3-196459 the cover sheet listed `5.2.x, 6.1.x`, but the filtered list was empty and only `Clauses: ` remained. Before this rule, empty lists in Strategy B affected 4 RAN1, 61 RAN2, 34 RAN3, and 97 RAN4 CRs. Shorter lists than the cover sheet affected 28 RAN1, 265 RAN2, 533 RAN3, and 749 RAN4 CRs. Use the filtered list only for section joins and payload filters. RAN5 kept the text as written from the start.

### Strategy C (split by section)

```
[CR {crNumber} | {specNumber} | Section {sectionNumber}]
{change text for this section}
```

> Include the heading as the section title. Other sections from the same CR are separate chunks.
>

### Strategy D (split by tokens)

```
[CR {crNumber} | {specNumber} | Part {chunkIndex+1}/{totalChunks}]
{change text for this token range}
```

> Include the CR number and TS number in the prefix to identify every split chunk's source.
>

---

### 3.9 Qdrant collection design

| Item | Value | Notes |
| --- | --- | --- |
| Collection name | (See implementation settings) | Separate from Phase-6 `WG TDoc VDB` and the Phase-7 collection |
| Vector dimensions | Determined by the embedding model | Use the same model as Phase-7 for Scenario 6 cross-database search |
| Distance function | Cosine | Default for semantic similarity |
| Indexed points | [P8-V01] | Small scope |
| Payload indexes | chunkType, specNumber, category, workItem, meeting, clausesAffected | For filtering |

> **Scale:** The point count ([P8-V01]) is larger than Phase-7 ([P7-V05]) but smaller than the full Phase-6 corpus (see its Appendix A). Embedding and chunk quality are the main considerations.
>
>
> **Embedding model:** We recommend the same model as Phase-7 because Scenario 6 (CR ↔ TS search) requires compatible vector spaces.
>

---

### 3.10 KG join design

| Connection | Phase-8 Qdrant | → | KG or other vector database | Key |
| --- | --- | --- | --- | --- |
| CR → Phase-1 TDoc | tdocNumber | → | Neo4j CR node | tdocNumber |
| CR → Phase-7 TS Section | sectionIds[] | → | Qdrant WG TS Section VDB | sectionId |
| CR → Phase-4 CRPack | crPackId | → | Neo4j CRPack node | crPackId |
| CR → Phase-4 Section | clausesAffected[] | → | Neo4j Section node | sectionId (modifiesSection) |

> **Join direction:** Phase-8 → Phase-1 (required), Phase-8 → Phase-7 (optional), and Phase-8 → Phase-4 (optional). Basic semantic search runs without the graph database, as described in Step 0.
>

### 3.10.1 Map clausesAffected to sectionId

Mapping from clausesAffected to sectionId:

| Item | Value |
| --- | --- |
| Total mappings | [P8-V02] |
| Unique sectionIds | (See implementation logs) |
| Mean per CR | 2.6 (based on [P8-V02] / [P8-V03]) |

> Many sections were changed by several CRs. Scenario 5 (“Why did this section change?”) can return several CRs for one section. This corresponds to the Phase-4 modifiedByCR inverse relationship.
>

---

### 3.11 Output files

The CR chunk parser (`01_parse_cr_chunks.py`) writes two files to the WG directory. It writes no subdirectory for each CR and no separate header chunk file. Use `chunkType` to distinguish header chunks from body chunks.

```
vectordb/parsed/cr/RAN3/
├── ran3_cr_chunks.json      # All chunks and metadata (vector DB load input)
└── parse_stats.json          # Parsing statistics
```

Cover sheet metadata is an input to this phase. Read the Phase-4 outputs `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cover_sheets.json` and `cr_documents.json` and attach their metadata to the chunks.

---

### 3.12 Chunk examples

### Header chunk example (paraphrased sample text)

```json
{
  "chunkId": "R3-211263-header",
  "chunkType": "header",
  "tdocNumber": "R3-211263",
  "specNumber": "38.473",
  "crNumber": "CR0728r2",
  "category": "F",
  "workItem": "NR_IAB-Core",
  "meeting": "RAN3#111",
  "source": "ZTE",
  "title": "Example: corrections to IAB definitions and BH RLC channel establishment failures",
  "crPackId": "RP-210231",
  "clausesAffected": ["3.1", "8.3.1", "8.4.2"],
  "sectionIds": ["38.473-3.1", "38.473-8.3.1", "38.473-8.4.2"],
  "bodySnippet": "Example summary: Section 3.1 definitions for elementary procedures.",
  "text": "[CR CR0728r2 for 38.473]\nReason for change: Example summary: NR IAB needs clearer definitions and procedures for BH RLC channel identifiers and unsuccessful establishment.\nSummary of change: Example summary: define when identifiers must be unique on the IAB-MT and IAB-DU sides and what to do when establishment fails.\nConsequences if not approved: Example summary: IAB implementations could differ and F1AP procedures could remain ambiguous."
}
```

### Body chunk example (Strategy C, split by section; paraphrased sample text)

```json
{
  "chunkId": "R3-204464-body-002",
  "chunkType": "body",
  "tdocNumber": "R3-204464",
  "specNumber": "38.473",
  "crNumber": "CR0285r17",
  "category": "B",
  "workItem": "NR_IAB-Core",
  "meeting": "RAN3#108",
  "source": "Ericsson",
  "clausesAffected": ["8.2.1", "8.3.1", "8.4.2"],
  "sectionIds": ["38.473-8.2.1", "38.473-8.3.1", "38.473-8.4.2"],
  "chunkSectionId": "38.473-8.3.1",
  "chunkIndex": 2,
  "totalChunks": 5,
  "strategy": "C",
  "text": "[CR CR0285r17 | 38.473 | Section 8.3.1]\n8.3.1 UE Context Setup\nExample summary: with this procedure, the gNB-CU sets up the UE context in the gNB-DU."
}
```

---

### 3.13 Design decisions

### 3.13.1 Separate header and body chunks

| Item | Description |
| --- | --- |
| **Decision** | Put Reason, Summary, and Consequences in a separate header chunk. |
| **Rationale** | (1) Scenario 7 searches intent or rationale, while Scenarios 1 to 6 search the changes. (2) The average header text is 272 tokens, enough for a standalone embedding under this design. (3) Use a chunkType filter to select the desired text. |
| **Trade-off** | Header chunks increase the count (total [P8-V01] includes header and body chunks). The scope is small enough to absorb them. |
| **Phase-4 counterpart** | Dedicated retrieval path for CQ1 on the reason for change |

### 3.13.2 Increase overlap for splits

| Item | Description |
| --- | --- |
| **Decision** | Increase overlap when splitting compared with Phase-7. |
| **Rationale** | CR change text is continuous within a TS section and depends on surrounding coverage. Increase overlap to preserve context at split boundaries. |
| **Trade-off** | Slightly more tokens, negligible at [P8-V01] scale. See Appendix A for the measured increase. |

### 3.13.3 Store clausesAffected as an array

| Item | Description |
| --- | --- |
| **Decision** | Store clausesAffected as an array of strings and use Qdrant's match_any filter. |
| **Rationale** | One CR can affect multiple clauses. Scenario 5 must be able to filter CRs that include a specific clause. |
| **Phase-4 counterpart** | Vector database representation of the modifiesSection object property. Store the original values (clausesAffected) and structured IDs (sectionIds). |

### 3.13.4 Use one collection

| Item | Description |
| --- | --- |
| **Decision** | Store header and body chunks in one collection. |
| **Rationale** | At [P8-V01] points, the scope is small. Use chunkType to select headers or bodies. Separate collections add management overhead. |
| **Alternative** | Split into `cr_headers` and `cr_bodies` if the collection grows. |

---

## Step 4. Validation

---

### 4.1 Validation objective

| Item | Description |
| --- | --- |
| Objective | Check that the seven search scenarios from Step 1 work |
| Method | Define test cases and success criteria by scenario |
| Scope | All CRs, with no separate proof-of-concept subset |
| Additional checks | Verify the header/body chunk structure and the splitting results for strategies A, B, C, and D |

---

### 4.2 Success criteria

| Metric | Description | Criterion | Notes |
| --- | --- | --- | --- |
| **Precision@5** | Fraction of the top five chunks from relevant CRs |  | Small database with [P8-V01] points |
| **Recall@10** | Whether an expected CR or chunk is among the top 10 |  |  |
| **Metadata accuracy** | Correctness of tdocNumber, specNumber, workItem, and other returned metadata | 100% | Required |
| **KG join accuracy** | Whether tdocNumber joins a chunk to a Neo4j CR node | 100% | Required |
| **chunkType split** | Whether filtering separately for header and body chunks works | 100% | Essential to Scenario 7 |
| **Chunking strategy accuracy** | Whether all four strategies split as specified in Step 3 | 100% | Implementation check |

---

### 4.3 Test cases

### Scenario 1. Search CR changes by technical keyword (vector search alone)

| # | Test query | Expected CR | Success criterion |
| --- | --- | --- | --- |
| 1-1 | "IAB Support BL CR" | Body chunk from 38.473 CR0285r17 (NR_IAB-Core) | Recall@10 |
| 1-2 | "F1AP UE Context Modification procedure" | Body chunk from 38.473 CR0728r2 (NR_IAB-Core) | Recall@10 |
| 1-3 | "IAB BAP address configuration" | Body chunks from 38.473 CR0722 and CR0838 (NR_IAB-Core) | Recall@10 |
| 1-4 | "Network Energy Saving introduction" | Body chunk from 38.473 CR1129r11 (Netw_Energy_NR-Core) | Recall@10 |
| 1-5 | "NRPPa positioning measurement" | Relevant body chunks from 38.455 NR_pos-Core | Recall@10 |
| 1-6 | "X2AP rapporteur correction" | Body chunk from 36.423 CR1817r1 (TEI19) | Recall@10 |

### Scenario 2. Find changes grouped by work item (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "NGAP 관련 변경" (NGAP-related changes) | workItem=NR_IAB-Core | NGAP change text from CRs in the work item | Recall@5 |
| 2-2 | "전체 변경 요약" (summarize all changes) | workItem=Netw_Energy_NR-Core | Return all CR body text for the work item | 100% coverage |
| 2-3 | "X2AP 관련 변경" (X2AP-related changes) | workItem=TEI19 | X2AP change text from CRs in the work item | Recall@5 |
| 2-4 | "energy saving 관련 변경" (energy saving changes) | workItem=Netw_Energy_NR_enh-Core | Return CR body text for the work item | Recall@5 |

### Scenario 3. Search by TS and technical keyword (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 3-1 | "Xn Setup procedure" | specNumber=38.423 | Changes related to Xn Setup in 38.423 CRs | Recall@5 |
| 3-2 | "F1AP UE Context Setup" | specNumber=38.473 | Relevant 38.473 CRs | Recall@5 |
| 3-3 | "NGAP Initial UE Message" | specNumber=38.413 | Relevant 38.413 CRs | Recall@5 |
| 3-4 | "NG-RAN architecture IAB" | specNumber=38.401 | 38.401 CRs about IAB and NG-RAN architecture | Recall@5 |

### Scenario 4. Search changes by category (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 4-1 | "IAB routing 새 기능" (new IAB routing features) | category=B | Category B CRs related to IAB | Recall@5 |
| 4-2 | "mobility 오류 수정" (mobility corrections) | category=F | Category F CRs related to mobility | Recall@5 |
| 4-3 | "IAB 기능 도입" (IAB feature introductions) | category=B, workItem=NR_IAB-Core | Verify combined filters | Recall@5 |

### Scenario 5. Trace changes to a TS section back to CRs (metadata filter → vector search)

| Item | Description |
| --- | --- |
| **Description** | Find why a TS section changed and which CR changed it |
| **Users** | IP and patent specialists, standards engineers |
| **Search method** | Metadata filter (clausesAffected) → vector search |
| **KG dependency** | Optional. Precision improves with the Phase-3 section hierarchy and Phase-4 modifiesSection and modifiedByCR. |

### Scenario 6. Semantic search across CR and TS databases

> Requires Phase-7 Qdrant and the same embedding model.
>

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 6-1 | Embed CR change text and search Phase-7 Qdrant for similar TS sections | Return relevant TS sections | Recall@10 |
| 6-2 | Embed Phase-7 TS section body text and search Phase-8 Qdrant for similar CR change text | Return relevant CRs | Recall@10 |

### Scenario 7. Search Reasons, Summaries, and Consequences for a change's rationale (header vectors)

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.473" | "NGAP" | Return only 38.473 chunks | 100% filter accuracy |
| F-2 | workItem="TEI19" | "X2AP" | Return only CR chunks for TEI19 | 100% filter accuracy |
| F-3 | category="F" | "correction" | Return only Category F chunks | 100% filter accuracy |
| F-4 | meeting="RAN3#121" | "IAB" | Return only RAN3#121 chunks | 100% filter accuracy |
| F-5 | chunkType="header" | "reason" | Return only header chunks | 100% filter accuracy |
| F-6 | chunkType="body" | "F1AP" | Return only body chunks | 100% filter accuracy |

---

### 4.5 Edge-case tests

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Nonexistent keyword "xyzabc123" | Empty result or very low similarity | Similarity < 0.3 |
| E-2 | Very generic keyword "the UE shall" | Many chunks (noise) | Check the noise level |
| E-3 | Query for a Strategy A CR: "NRPPa SSB subcarrier spacing" | Return the header chunk for 38.455 CR0074 (NR_pos-Core), with no body chunk | Only chunkType=header is present |
| E-4 | Query for a Strategy D split chunk: "F1AP IAB BH RLC channel configuration" | Return relevant split chunk from CR0728r2 | Verify the relevant chunkIndex |
| E-5 | Korean query "IAB 백홀 라우팅 변경" (IAB backhaul routing changes) | Return CRs related to NR_IAB-Core | Recall@10 |
| E-6 | Long natural-language query: "In Rel-19, which CRs modified the NGAP signalling procedure?" | Return NR_IAB-related CRs | Recall@10 |
| E-7 | Combined filter: category=B + workItem=NR_IAB-Core + specNumber=38.473 | Return only matching CRs | 100% filter accuracy |

---

### 4.6 Validate the two-part chunk structure

Check how separating headers from the body affects retrieval quality:

| # | Test | Comparison | Success criterion |
| --- | --- | --- | --- |
| H-1 | "IAB 도입 이유" (why IAB was introduced) → chunkType=header compared with chunkType=body | Higher similarity in header chunks | Header similarity > body similarity |
| H-2 | "IAB routing procedure" → header compared with body | Higher similarity in body chunks | Body similarity > header similarity |
| H-3 | "IAB 변경 이유" (why IAB changed) → search headers only | Check matches against Reason and Summary | Recall@5 |
| H-4 | "IAB 변경 내용" (what changed for IAB) → search bodies only | Check matches against change text | Recall@5 |

> H-1 and H-2 test the central hypothesis: header chunks should better match why a change was made. Body chunks should better match what changed.
>

---

### 4.7 KG join integrity tests

> K-3 checks that Phase-8 sectionIds ([P8-V02]) exist in Phase-7. Phase-7 covers 38.4xx TS documents, so 36.413 mappings are outside the check.
K-4 checks for Phase-4 CRPack nodes. Covers only crPackId values parsed from seven cover sheets.
>

---

### 4.8 Validate splits by strategy

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| S-1 | Strategy A: header chunk only, no body chunk | Header chunk only | 100% |
| S-2 | Strategy B: 1 header + 1 body = 2 chunks per CR | One header and one body chunk | 100% |
| S-3 | Strategy C: body chunks per CR match the heading-based section count | Section splits match | 95% (tolerance allowed) |
| S-4 | Strategy D: chunks per CR ≈ body_tokens / 1800 | Token-based splits match | 90% (tolerance allowed) |
| S-5 | Total chunks [P8-V01] | Header and body | ±10% |
| S-6 | All body chunks ≤ maximum chunk size | No chunk over the maximum | 100% |
| S-7 | All chunks ≥ minimum chunk size (except Strategy A) | No chunk under the minimum | 100% |

> See Appendix A for CR counts by strategy.

---

### 4.9 Validation sequence

```
[Stage 1] Basic semantic search (Phase-8 alone)
- Test scenarios 1, 2, 3, 4, 5, and 7
- Test metadata filters (F-1 to F-6)
- Check the header and body split (H-1 to H-4)
- Test edge cases (E-1 to E-7)
- Validate splitting by strategy (S-1 to S-7)
│
▼
[Stage 2] KG join integrity (requires Phase-1 and Phase-4 KG)
- Run integrity checks K-1 to K-5
│
▼
[Stage 3] Cross-database search (requires Phase-7 Qdrant)
- Test Scenario 6
│
▼
[Stage 4] LLM answer quality (see 4.10)
│
▼
[Stage 5] Evaluate results and write the report (see 4.11)
```

> Stage 1 runs using Phase-8 alone. Stage 2 requires the KG, and Stage 3 requires Phase-7. See §4.12 for test counts by stage.
>

---

### 4.10 Validate natural-language LLM answers

### 4.10.1 Tests by persona

| ID | Persona | Scenario | Question | Expected source CR | Reference answer summary |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "How did resource allocation for an IAB BH RLC channel change?" | CR0728r2 (NR_IAB-Core) | Uniqueness of BH RLC channel IDs across the IAB MT and DU, and handling of failed establishment. |
| LLM-002 | Standards | 7 | "Why did F1AP signalling for IAB change?" | CR headers related to NR_IAB-Core | Fill gaps in definitions and procedures for NR IAB. |
| LLM-003 | IP and patents | 5 | "Find the rationale for the change to the 38.473 IAB BAP address configuration procedure." | CR0722, CR0838, CR0728r2, and others | NR_IAB-Core changes for BAP addresses and BH RLC channel uniqueness, among others. |
| LLM-004 | Strategy and planning | 2 | "Summarize the changes that introduced Network Energy Saving." | CRs for Netw_Energy_NR-Core | Extensions to F1AP and XnAP IEs and procedures for activating and deactivating gNB cells. |
| LLM-005 | HW/SW | 1 | "Explain the 38.473 changes for IAB inter-donor DU re-routing." | CR0910r1 and CR0981r1 (NR_IAB_enh-Core) | IAB inter-donor re-routing and resource multiplexing. |

### 4.10.2 Evaluation criteria

| Criterion | Description | Importance |
| --- | --- | --- |
| **Accuracy** | Matches the key points of the reference answer | Required |
| **Completeness** | Covers all major changes | Required |
| **Source citations** | Cites the correct tdocNumber or crNumber | Required |
| **Rationale for changes** | Explains why the change was made using Reason and Summary (linked to Scenario 7) | Recommended |
| **Groundedness** | Includes only claims supported by CR change text | Required |

### 4.10.3 Success criteria

| Metric | Criterion |
| --- | --- |
| Accuracy | ≥ 80% (4/5) |
| Source citation rate | 100% |
| Completeness | ≥ 80% (4/5) |
| Unsupported claim rate | 0% |

---

### 4.11 Validation report format

```
=== Phase-8 CR vector database validation results ===

[Summary]
- Total test cases: (sum across categories, excluding LLM answers)
- Passed: X cases (X%)
- Failed: X cases (X%)

[Results by metric]
| Metric            | Target | Actual | Status |
|-------------------|--------|--------|------|
| Precision@5       |        | ?%     | ?    |
| Recall@10         |        | ?%     | ?    |
| Metadata accuracy | 100%   | ?%     | ?      |
| KG join accuracy  | 100%   | ?%     | ?      |
| chunkType split   | 100%   | ?%     | ?      |
| Chunk split accuracy | 100% | ?%    | ?      |
| Filter accuracy   | 100%   | ?%     | ?      |

[Results by scenario]
See §4.12 for test counts by scenario.

| Scenario                        | Passed | Failed | Pass rate |
|------------------------|------|------|--------|
| 1. Technical keywords → CR      | ?      | ?      | ?%        |
| 2. Search by work item          | ?      | ?      | ?%        |
| 3. TS plus keyword              | ?      | ?      | ?%        |
| 4. Search by category           | ?      | ?      | ?%        |
| 5. Trace TS section changes     | ?      | ?      | ?%        |
| 6. CR ↔ TS search               | ?      | ?      | ?%        |
| 7. Search Reason and Summary    | ?      | ?      | ?%        |
| F. Metadata filters             | ?      | ?      | ?%        |
| E. Edge cases                   | ?      | ?      | ?%        |
| H. Header and body structure    | ?      | ?      | ?%        |
| K. KG join integrity            | ?      | ?      | ?%        |
| S. Splits by strategy           | ?      | ?      | ?%        |

[Failed case details]
(Explain why each case failed.)

[Suggested improvements]
(Suggest changes to chunking, the embedding model, metadata, or related steps.)
```

---

### 4.12 Test case summary

See §4.3 through §4.9 for detailed tests by category.

| Category | KG dependency | Phase-7 dependency | Stage |
| --- | --- | --- | --- |
| Scenario 1. Technical keyword | None | None | 1 |
| Scenario 2. Search by work item | None | None | 1 |
| Scenario 3. TS plus keyword | None | None | 1 |
| Scenario 4. Search by category | None | None | 1 |
| Scenario 5. Trace sections | None | None | 1 |
| Scenario 6. CR ↔ TS search | None | Phase-7 | 3 |
| Scenario 7. Reason and Summary | None | None | 1 |
| F. Metadata filters | None | None | 1 |
| E. Edge cases | None | None | 1 |
| H. Header and body chunk structure | None | None | 1 |
| K. KG join integrity | Phase-1 and Phase-4 | Phase-7 | 2 |
| S. Splits by strategy | None | None | 1 |
| LLM answer quality | Optional | None | 4 |

> Stage 1 (Phase-8 alone) can run first.
>
>
> Stage 2 (KG integration) requires Phase-1 and Phase-4 Neo4j.
>
> Phase 3 (Phase-7 Qdrant)
>
> Stage 4 checks LLM answers.
>
> Stage 5 compiles validation results into a report.
>

---

### 4.13 Design decisions

### 4.13.1 Test the header/body split separately (category H)

| Item | Description |
| --- | --- |
| **Decision** | Validate the effect of separating header and body chunks as category H. |
| **Rationale** | Phase-7 typically uses one chunk per section, making split validation simple. Phase-8 needs independent checks because it was designed around four strategies, a maximum chunk size, and other decisions such as marker-based splitting. |
| **Difference from Phase-7** | Phase-7 uses a single chunk type for sections and needs no test of the header and body split. |

### 4.13.2 Add tests for each splitting strategy (category S)

| Item | Description |
| --- | --- |
| **Decision** | Validate results from the four splitting strategies (A/B/C/D) as category S. |
| **Rationale** | Phase-7 typically uses one chunk per section, making split validation simple. Phase-8 needs independent checks because it was designed around four strategies, a maximum chunk size, and other decisions such as marker-based splitting. |
| **Priority check** | Ensure that Strategy D splits large NR_IAB-Core CRs correctly. Example: CR0772r1 R3-212799 (16,937 tokens → 12 chunks). |

### 4.13.3 Run Scenario 5 in Stage 1

| Item | Description |
| --- | --- |
| **Decision** | Run Scenario 5 (clausesAffected filtering) in Stage 1 without the KG. |
| **Rationale** | Qdrant stores clausesAffected as metadata and can filter it without the KG. This represents Phase-4 modifiesSection in the vector database, so Phase-8 alone is enough for the test. |
| **Difference from Phase-7** | Phase-7 Scenario 5 (TDoc ↔ TS search) relied on Phase-6. Phase-8 Scenario 5 uses metadata and adds no dependency. |

## Appendix A: Baseline measurements (Phase-8)

> These are the initial design and build baselines. Record later checks separately with their inputs, outputs, and run times. Preserve the historical measurements below.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P8-V01 | Total distinct header and body chunks | 39,998 | Measured in RAN3. Qdrant `ran3_cr_chunks` points_count=39,998 (curl http://localhost:6333/collections/ran3_cr_chunks). The chunkType facet counted 2,108 headers and 37,890 body chunks (curl POST /facet), matching all 39,998 parsed outputs. Because point_id is `int(md5(chunkId)[:16], 16)`, each forced split gets a unique chunkId (parent ID plus split index suffix). This prevents point_id collisions that silently overwrite rows and permits a lossless `--recreate` rebuild. |
| P8-V02 | clausesAffected mappings | 6,302 | Parsed from 2,434 CRs, mean 2.6 per CR |
| P8-V03 | Input CR DOCX count | 3,271 | All .docx |
| P8-V04 | HARD_MAX (absolute limit) | 6,500 tokens | Before saving chunks, `01_parse_cr_chunks.py` calls `_harden_keep_prefix` separately on each CR's (TDoc's) header and body lists. For a chunk over the limit, remove its CR prefix, split using shared `enforce_hard_max` (force a split by row or character if a single paragraph is over the limit), and restore the prefix to each piece. See the HARD_MAX row in §3.3. No saved chunk exceeded the limit (maximum tokenCount 6,496). The evidence file is `logs/capability/answer/improvements/post_p2b_v2_violations.json`. |
| P8-V05 | EMBEDDING_MODEL | `BAAI/bge-m3` | Adopted. Maximum 8,192 tokens. |
