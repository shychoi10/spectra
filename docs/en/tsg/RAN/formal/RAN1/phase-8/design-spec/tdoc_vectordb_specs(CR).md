# RAN1 Phase 8: Vector database design for CR text

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md)

The body, context and equation examples are placeholders or synthetic values used to describe field structure. Each reader obtains the source and produces parsed results on their own PC. Historical build counts refer to the scope recorded in each section.

See the [README](../README.md#full-run-of-the-shared-search-tests) and [Validation](../step3_validation.md#full-results-for-shared-search) for build and rerun records. The comparisons below describe earlier inputs and executions.

This design preserves the original figures, baseline, decision criteria and past measurements. Precision@5, Recall@5, Recall@10 and expected CRs in §4.2 and §4.3 are original design criteria. Current search CQs follow the criteria_gold definition in [Validation](../step3_validation.md), which uses lenient hits among the top ten distinct TDocs and a hypergeometric threshold k_min.

## Earlier comparisons

The files contained 12,506 chunks (2,127 header and 10,379 body), and Qdrant had 12,513. Counts of zero same-ID text mismatches, file-only IDs and Qdrant-only IDs date from an earlier generation with equal counts on both sides and were not remeasured with these files. No body was below 50 tokens, 73 exceeded 5,000, and none were missing required Spec or CR numbers. The 55 search CQs were rerun on that collection, with 43 PASS, 2 FAIL (S5-02 and H-04), 5 SKIP (not_testable, excluded from PASS) and 5 DEFER. Separate KG rows had 4 PASS and 1 WARN. The 28 criteria_gold CQs comprise 18 criteria_precision_at_k (16 PASS), 5 filter_conformance (5 PASS) and 5 not_testable.

Appendix A values remeasured from the files at the time are listed here. The original table below predates reparsing. [P8-V01]: 12,506. [P8-V02]: 6,700 mappings (2,096 of 2,120 CRs mapped, 98.9%, and 1,013 unique sectionIds). [P8-V03]: 2,179 parser input DOCX files (2,795 after excluding cover sheets, 2,794 after excluding non-CR forms, 2,179 after deduplicating by tdocNumber). The parser did not verify these against the Portal or FTP list. Of these, 59 are direct TSG submissions without an identifier and are not CRs. The folder also contained two Rel-20 files (38.769). [P8-V04]: 2,120 CRs, zero parse failures. [P8-V05]: 2,127 header chunks, more than the CR count because two CRs (R1-1814395 and R1-2213012) had headers over 6,500 tokens and were split. [P8-V07] and [P8-V11] therefore count CRs by tdocNumber and not chunks. [P8-V06]: 10,379 body chunks. [P8-V07]: A 22, B 1,385, C 597 and D 116. [P8-V10]: 22 specs and 15,278,135 body tokens (38.214 contributed 34.8%). [P8-V11]: 22 specs (38.213: 741 and 38.214: 713, 68.6% combined). [P8-V20]: 2,098 CRs with bodies. The 300 CRs with at least 10K tokens contributed 77.6% of body tokens. Token counts use stored tokenCount from the embedding tokenizer. Parser log totals instead estimate tokens as character count // 4 before HARD_MAX splits.

K-03 sampling and prefix checks and K-05 relationship presence checks do not establish semantic agreement for every section. Use the linked validation guide's per-mode scope for the diagnostic PASS results and differences between the documentation and CQ criteria. Twenty-eight search CQs (S1, S2, S3, S4, S5, S7, E-04, E-05, E-06, H-03 and H-04) use criteria_gold, which derives expectations from the run criteria instead of the expected CRs and Recall in the design tables. No RAN1 CQ criterion was changed after seeing results. The LLM evaluation (`cq_ndcg_results.json`) was not rerun on that collection.

---

## Design specification

## Step 0. Background

### 0.1 Problem statement

| Phase | Stored content | Retrieval role |
| --- | --- | --- |
| Phase 1 | CR metadata (title, organization, release, clausesAffected and other fields) | Identify documents and filter by metadata |
| Phase 4 | Structured CR ontology fields such as reasonForChange and modifiesSection | Look up change rationale and relationships |
| Phase 6 | Semantic retrieval over TDoc text | Search contributions |
| Phase 7 | Semantic retrieval over TS section text | Search specification clauses |
| **Phase 8** | **Semantic retrieval over CR change text** | **Find what a request changes and why** |

> Phase-1, the TDoc metadata phase, stores **structural information** such as CR title, company, release, and clausesAffected. It does not store the reason, summary, or revised TS text.
>
>
> Phase-6, the TDoc vector database, covers TDocs generally and does not use CR-specific metadata such as category, clauses affected, and work item.
>
> Phase-8 stores change text and CR-specific metadata in the vector database, allowing users to search which technology changed and why.
>

### 0.2 What Phase-8 adds

| Existing lookup | What Phase 8 retrieval adds |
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
| Input documents | TDoc DOCX (Phase 1 Appendix A [P1-V01]) | TS DOCX ([P7-V10]) | CR DOCX ([P8-V03]) |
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
| **tdocNumber** | Unique TDoc identifier (e.g. R1-2504995) | Phase 1 Tdoc.tdocNumber |
| **sectionId** | Unique TS section identifier (e.g. 38.214-5.1.2.1) | Phase 3 Section.sectionId |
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
| **Change body** | TS change text after the CR form header, representing the specification content in the request | TS heading and changed paragraphs |
| **Category** | CR change type, such as B for a feature addition, F for a correction, and A for a change corresponding to a previous release | B, F |
| **Cover sheet** | Document grouping CRs from the same work item for TSG-RAN approval. Corresponds to **CRPack** in the Phase-4 ontology. | RP-251578 |
| **Change marking** | Revision marks for inserted or deleted content in the CR body (w:ins and w:del) | ins in most cases, del in some |
| **modifiesSection** | Phase 4 ontology relationship linking a CR to the section it modifies, from a clausesAffected string to a Section node | CR → Section(38.214-5.1.2.1) |

---

### 2. Data sources at a glance
| Item | Description |
| --- | --- |
| Scope | RAN1 CRs (Rel-15 through Rel-19, [P8-V03]), of which [P8-V04] were parsed successfully |
| Document format | DOCX (3GPP CR form template) |
| Meetings | RAN1#92 through RAN1#124 |
| Target TSs | 38.211, 38.212, 38.213, 38.214, 38.215, 38.202, 36.213, 37.213, 36.212 and others |
| Release | Rel-15, Rel-16, Rel-17, Rel-18, Rel-19 |
| Category | F, A, B, D, C |

### 2.1 Target TS documents

38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, 38.291.

> 38.213 and 38.214 account for most CRs and have the greatest influence on search quality.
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
| TS number | Filename | 38.214 | Extracted from the filename |
| CR number | Filename | CR0675 | Extracted from the filename |
| Rev | Filename | r1 or empty | Extracted from the filename |
| TDoc number | Filename | R1-2504995 | Extracted from the filename |
| Title | Portal collection | "Multi-carrier support update" (illustrative) | Portal data supplements DOCX with merged cells |
| Source | Portal collection | Nokia, Samsung, Huawei | Portal wg_source |
| Category | Portal collection | F, A, B, D, C | Portal cr_category |
| Work Item | Portal collection | NR_newRAT-Core | Portal work_items |
| Reason for change | DOCX parse | "Add support for SBFD operation" (illustrative) | Coverage: Phase 4 [P4-V07] |
| Summary of change | DOCX parse | "Add a condition to the procedure" (illustrative) | Coverage: around Phase 4 [P4-V07] |
| Clauses affected | DOCX parse | "5.1.2.1, 5.1.3.2, 5.1.5" | Coverage: Phase 4 [P4-V08] |
| Consequences if not approved | DOCX parse | "Different UE implementations could behave differently" (illustrative) | Supports Phase 4 CQ1-3 |
| Other specs affected | DOCX parse | Core: 38.331, Test: - | Supports Phase 4 CQ2 |
| Release | Filename | Rel-15 through 19 | Extracted from the filename |

> **CR form parsing:** When parsing the DOCX directly, merged cells can leave the Title and Source fields empty. Portal data can fill these fields. Reason, Summary, and Consequences coverage is comparable to the Phase-4 parsing results ([P4-V07], [P4-V08]).
>

### 2.6 Structure of the change body
| Feature | Notes |
| --- | --- |
| Change marking (ins) | Added text indicated by revision markup. Observed in many CRs in the historical document analysis |
| Change marking (del) | Deleted text indicated by revision markup. Observed in over half of the CRs in the historical analysis |
| TS headings | The body in many CRs uses TS section heading styles. Other CRs describe section numbers in Normal style |
| "unchanged text omitted" marker | Present in some CRs to skip unchanged text |
| Tables | CR form tables and body tables (§2.8.2) |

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
| CRs from other WGs | Outside the RAN1 scope |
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
| **Scope** | **RAN1 Rel-15 through Rel-19 CRs ([P8-V03])** |
| Target TSs | 38.201, 38.202, 38.211–215, 38.291 |
| Target meetings | RAN1#92 through RAN1#124 |

### 1.2 User needs

| User | Main need | Example question |
| --- | --- | --- |
| **Standards engineer** | Understand how a CR changes a TS | "SBFD 관련 38.214 변경 내용은?" (What were the SBFD changes in 38.214?) |
| **HW/SW engineer** | Check why a feature was added and what changed | "LP-WUS 동작이 왜 이렇게 정의됐는지?" (Why is LP-WUS behavior defined this way?) |
| **Strategy or planning** | Track changes and effects by work item | "MIMO Phase 5에서 어떤 TS가 변경됐나?" (Which TSs changed in MIMO Phase 5?) |
| **IP or patents** | Trace the rationale and change history of a section | "38.214-5.2.1.1이 왜 변경됐는지 근거 찾아줘" (Find the rationale for changing 38.214-5.2.1.1) |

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
| "SBFD resource allocation" | Return 38.214 CR0673 (duplex_evo) change text |
| "wake-up signal DRX" | Return 38.213 CR0708 and 38.214 CR0674 (LPWUS) change text |
| "beam prediction AI/ML" | Return 38.214 CR0672 and CR0690 (AIML) change text |

### Scenario 2. Find changes grouped by work item

| Item | Description |
| --- | --- |
| **Description** | Find changes from CRs belonging to a given work item |
| **Users** | Strategy and planning, standards engineers |
| **Search method** | Vector search with a metadata filter (workItem) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "MIMO Phase 5에서 CSI 관련 변경" (CSI changes in MIMO Phase 5) | workItem=NR_MIMO_Ph5-Core | Return CSI-related change text from the work item's CRs |
| "NTN Phase 3의 전체 변경 요약" (Summarize all NTN Phase 3 changes) | workItem=NR_NTN_Ph3-Core | Return the work item's CR change bodies for LLM summarization |
| "TEI19에서 SRS 관련 변경" (SRS changes in TEI19) | workItem=TEI19 | Return SRS-related change text from the work item's CRs |

### Scenario 3. Search by TS and technical keyword

| Item | Description |
| --- | --- |
| **Description** | Search for CR change text by technical keyword within a specific TS |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | Vector search with a metadata filter (specNumber) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "PDCCH monitoring" | specNumber=38.213 | Return PDCCH-related change text from 38.213 CRs |
| "resource allocation 변경" (Resource allocation changes) | specNumber=38.214 | Return resource allocation change text from 38.214 CRs |
| "HARQ process" | specNumber=38.212 | Return HARQ change text from 38.212 CRs |

### Scenario 4. Search changes by CR category

| Item | Description |
| --- | --- |
| **Description** | Search changes by feature introduction (B) or correction (F) |
| **Users** | Strategy and planning, standards engineers |
| **Search method** | Vector search with a metadata filter (category) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "Rel-19에서 새로 도입된 beam management 기능" (New beam management features in Rel-19) | category=B | Return beam-related change bodies from category B CRs |
| "Corrections related to mobility" | category=F | Return mobility-related change text from Category F CRs |

> **B → F pattern**: For eight work items, RAN1#121 (category B, feature introduction) was followed by RAN1#122 (category F, correction). Combine category and meeting filters to distinguish introduction from correction.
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
| "38.214-5.2.1.1이 왜 변경됐나?" (Why did 38.214-5.2.1.1 change?) | Filter CRs whose clausesAffected includes 5.2.1.1 and return their reasons and change bodies | Five results: CR0672 (AIML), CR0673 (duplex_evo), CR0677 (MIMO_Ph5), CR0679 (Mob_Ph4) and CR0694 (Mob_Ph4) |
| "38.213-9.1 관련 변경 이력" (Change history for 38.213-9.1) | Filter CRs whose clausesAffected includes 9.1 and return change bodies | CR0709 (MC_enh2), multi-carrier changes |

> **clausesAffected mapping**: Parsed CRs have [P8-V02] affected-clause entries. Mapping them to the Phase 7 sectionId format ({specNumber}-{clause}) supports tracing a TS section to CRs that changed it. In the vector database this metadata implements the Phase 4 ontology modifiesSection object property.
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
| "38.214-5.1.2.1의 현재 내용과 관련된 CR 변경 이력" (CR history related to the current text of 38.214-5.1.2.1) | Embed the TS section and search Phase 8 Qdrant for similar CR changes |

> Scenario 6 requires the same embedding model in Phase 7 and 8 so their vectors share a space. Similarity search supplies candidate sections and CRs. To verify whether the change was incorporated, compare the CR disposition, TS text for the same release and version, and follow-up CRs.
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
| "HARQ process 수를 32개로 확장한 이유" (Why was the HARQ process count increased to 32?) | Return the reason and summary from CR0222r1 (TEI19) |
| "NTN에서 PDCCH repetition이 도입된 배경" (Why was PDCCH repetition introduced in NTN?) | Return the reason and summary from CR0226 (NTN_Ph3) |
| "에너지 절감을 위한 UE 동작 변경 목적" (Purpose of UE behavior changes for energy savings) | Return reasons and summaries from Netw_Energy CRs |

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
| Other specs affected | Effects on core, test and O&M specs | Look up through Phase 4 KG properties. Supports CQ2 (affectsCoreSpec and related properties) |
| Equations | Linear equation text and surrounding explanatory text | Preserve the original position in paragraphs and table cells. Deleted equations go inside `[DEL]…[/DEL]` (§2.8.1) |

### Exclude

| Item | Reason | Notes |
| --- | --- | --- |
| Binary images and figures | Text extraction does not process binary content |  |
| CR form template text | Stock guidance on choosing a category, for example | Search noise |
| "unchanged text omitted" marker | Identifies unchanged material | No search value |
| Sections without tracked changes | Standard text reproduced in CRs that contain tracked changes | See the note below |
| Change History table | History at the end of the CR form | Already parsed into metadata |
| CRs from other WGs | Outside the current scope | Possible future extension |
| Semantic search for cross-spec effects | Phase 4 CQ2 (affectsCoreSpec/TestSpec/OMSpec) uses KG queries | Look up Other specs affected through Phase 4 KG properties (§3.4.4) |

> If a CR contains at least one revision mark (insertion, deletion, move, or formatting change), the Strategy C parser treats unmarked sections as context copied from the standard, not as changed text (`cr_revision_marks`). It retains every section in CRs with no marks. In marked CRs, it still retains the clauses listed in the cover sheet's Clauses affected field, their ancestors and descendants, and sections with manually underlined or struck-out text. It always retains text before the first heading. Strategies B and D are unchanged. Color and highlighting do not count: colors regularly appear in ASN.1 and references, and highlighting marks omissions. `unchangedSectionsOmitted` in `parse_stats.json` records omitted sections per CR (tdocNumber, specNumber, and section number). The chunk file's metadata field of the same name records the count.
>
> Evidence: Four CRs in a random sample of 60 for this WG had 33 sections removed, including repeated sections, title-only parent sections and change markers.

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

> **Relationship to Phase 6**: Phase 6 provides general retrieval across all TDocs (~125K). Phase 8 specializes in CRs for narrower searches using metadata such as category, workItem and clausesAffected. Phase 6 can find CRs, but the structured CR form header and Phase 7 sectionId joins are specific to Phase 8.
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
| **Reading** | Read change body and table-cell paragraphs with `docx_text.chunk_text(deleted=MARK)`. Include insertions (`w:ins`) and retain deletions (`w:del`) at their original positions inside `[DEL]…[/DEL]`. Equations in deletions share the same markup |
| **Deleted table row** | Wrap all cell text in a row marked deleted (`w:trPr/w:del`) once in `[DEL]…[/DEL]` using `docx_text.table_rows(deleted=MARK)` |
| **Titles** | Read section titles with deleted text and equations excluded. If this yields an empty title because the entire section was deleted, read it again with deleted text included |
| **Rationale** | Deleted text helps answer questions about what a specification said previously. Extracting only insertions loses context about the transition. |
| **Trade-off** | Deleted text makes chunks larger. The impact is limited because each CR has a relatively small change body |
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

### 1.9.5 Include 36.211 CRs (LTE TS)

| Item | Description |
| --- | --- |
| **Decision** | Include LTE TS CRs and distinguish the target specification by specNumber |
| **Rationale** | Step 0 analyzed one TEI19 CR and decided to include it. The current chunk schema uses specNumber (§3.4.1). Confirm actual specifications and versions loaded in Phase 7 before cross-database search |

### 1.9.6 Share responsibilities with Phase-4 CQs

| Item | Description |
| --- | --- |
| **Decision** | Define which of the 15 Phase-4 CQs Phase-8 addresses through semantic search. |
| **CQ1 (change rationale)** | Phase-8 Scenario 7 enables semantic search over reason, summary, and consequences, where the KG supported exact matching only. |
| **CQ2 (cross-spec)** | Look up Other specs affected with Phase 4 KG queries (affectsCoreSpec and related properties) (§3.4.4) |
| **CQ3 (CR Pack)** | Outside Phase-8. Store cover sheet (CRPack) data as crPackId and tsgMeeting metadata. Search it with KG queries. |
| **CQ4 (linked analysis)** | Partially covered by Scenarios 5 and 6. CQ4-1 (Section → CR rationale) combines a clausesAffected filter and reason search. CQ4-3 (WI → Section → change rationale) combines workItem and clausesAffected filters. |

---

## Step 2. Data sources

---

### 2.0 Input populations used throughout Step 2

| Stage | Reference ID | Meaning |
| --- | --- | --- |
| DOCX file count | [P8-V03] | Successfully fetched from FTP |
| Parsed raw CRs | (Total) | Count per-input parse results before deduplication |
| Unique CRs (after deduplication) | (Total) | Sum of strategies A–D per deduplicated CR in the same run |
| Qdrant chunks | [P8-V01] | Headers and bodies |
| clausesAffected mappings | [P8-V02] | Raw CR parse |

> Use pre-deduplication inputs as the denominator for raw CRs and post-deduplication inputs for unique CRs. Appendix A [P8-V07] gives the strategy distribution at the time stated in its notes. For later CR counts and split header differences, see the earlier comparison above and linked Step 1 record.
>

---

### 2.1 Input documents

| Item | Description |
| --- | --- |
| Scope | RAN1 CRs, Rel-15 through Rel-19 ([P8-V03]) |
| Document format | DOCX (3GPP CR form template) |
| Version | One version (the last approved one) |
| PoC scope | None. The full scope is small enough for a PoC. |

---

### 2.2 Typical CR structure

Follow the [common CR structure in Step 0](#24-common-cr-document-structure). The header may occupy more than one table; use the rules below to separate it from the change body.

### Boundary between Part 1 and Part 2

| Boundary signal | Description |
| --- | --- |
| Unchanged or omitted marker | Most begin with a marker such as "--- unchanged text omitted ---" |
| TS heading | Some change bodies start in a heading style without a leading marker |
| Not detected | A few have very short bodies |
---

### 2.3 Part 1: CR form header fields

See Step 0 §2.5 for sources and coverage by field.

> **Reason, Summary, and Consequences:** These short fields explain why a change was made (supports Phase-4 CQ1).
>
>
> **Other specs affected**: Look up in the Phase 4 KG. See §3.4 for supported Qdrant chunk fields and §3.4.4 for cross-spec links.
>

---

### 2.4 Part 2 structure: Proposed changes

### 2.4.1 Heading structure
| Item | Value |
| --- | --- |
| CRs with headings | Many in the original build analysis |
| CRs without headings | Some in the original build analysis (§2.4.2) |
| Counts by heading level | See the original build distribution below |
| Headings per CR | Count from parse inputs and results for the same run |

The original build observed the following counts by heading level.

| Heading level | Count | Note |
| --- | --- | --- |
| Heading 1 | 718 | Top-level section (e.g. "5 Physical layer procedures") |
| Heading 2 | 1,639 | 2nd level |
| Heading 3 | 2,197 | Third level (most common) |
| Heading 4 | 2,062 | 4th level |
| Heading 5 | 1,411 | 5th level |
| Heading 6 | 116 | Very uncommon |

> **Note**: These counts by heading level come from parsing at build time. The strategy classification (§2.9) uses heading_count on this basis.
>

> **Difference from Phase-7:** Phase-7 TS documents have a complete heading hierarchy and every section has a heading. Phase-8 CRs contain excerpts for the proposed changes, so their heading structure may be incomplete or absent. CRs without headings require a separate chunking strategy.
>

### 2.4.2 CRs without headings in Rel-19

> The original Rel-19 analysis found large CRs without headings concentrated in 38.212 and 38.214. They are primary candidates for strategy D token splitting. Appendix A [P8-V07] gives overall CR counts by strategy.

> **Large CR without headings**: Many tokens in the Normal style and no headings. Token splitting is required because there are no section boundaries. Many examples in the build analysis belonged to 38.212.
>

---

### 2.5 Change body token distribution

### 2.5.1 Token counts by TS
See Appendix A for the build-time distribution and scope.

> 38.214 accounts for the largest share, 39.6% of body tokens (Appendix A [P8-V10]). Along with 38.212 and 38.213, it heavily influences search quality.
>

### 2.5.2 CR size distribution
See Appendix A [P8-V20] for the seven original CR size ranges, based on 1,945 CRs with body text.

> Large CRs contribute most tokens. Their splitting strategy is important for retrieval. The 196 CRs with 10K–50K and 42 with 50K+ tokens account for 71.7% of tokens (Appendix A [P8-V20]).
>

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
| Item | Value |
| --- | --- |
| CRs with markers | Common in the original build analysis |
| Counting markers | Use parse inputs and change marker criteria from the same run |

| Marker pattern | Share |
| --- | --- |
| Contains "omitted" | Vast majority |
| Contains "unchanged" | A minority |

> These shares are qualitative observations from the original build analysis.

> Markers show that material is unchanged or indicate the start of the next change. Step 1 excludes them from searchable text. They have no search value themselves but can **help detect section boundaries**. Step 3 makes that decision.
>

| Item | Description |
| --- | --- |
| **Decision** | Exclude markers announcing a change start, end or omission from change body chunks, such as `<End of modified section 1>`, `<< Unchanged sections omitted >>` and `-------- Skipped unchanged clauses --------`. Apply the same `_is_change_marker` predicate to paragraphs, text boxes anchored to paragraphs and table rows. A line is a marker if it satisfies either the dash rule or word rule below |
| **Dash rule** | Starts with at least two dashes followed by `next change`, `unchanged`, `start of`, `end of`, `first change`, `last change` or `new clause` (`MARKER_RE`). An ASN.1 comment beginning with two dashes (`-- …`) is removed only if it satisfies the word rule |
| **Word rule** | After stripping decorative characters, at most 16 words (`_MARKER_MAX_WORDS`), all of which are marker vocabulary, ordinals, numbers or TDoc IDs in the form `R1-2301234`. At least one word must be a core marker term. Core terms refer to changes, omissions or irrelevance (`change`, `modified`, `unchanged`, `omitted`, `skipped`, `proposal`, `irrelevant` and `unrelated`), including spelling variants collected from CR markers, such as `unchaged`, `skiped` and `chnage` |
| **Companion words** | `changed` and `request` count as marker vocabulary only with a companion (`_MARKER_NEEDS`). `changed` takes words such as `not`, `section`, `start` and `end` or another core marker. `request` takes a word such as `start`, `end` or `next`, or an ordinal |
| **Joined words** | Marker words joined to numbers (`change1`, `2ndchange`) count as vocabulary. A form like `TP1` counts as vocabulary but not as a core marker. Evaluate each component of a hyphenated word (`change-1`) separately |
| **Section numbers** | Section and table numbers (`A.4.1`, `5.5A.3.2-1c`) count as vocabulary only when the line starts with `<`, `[`, `{` or `(`. A line beginning with a section number (`5.3.5 Changes`) is a heading, not a marker. A bracketed line such as `<6.6 skipped>` is a marker |
| **`omit`** | With no core marker term, a line with `omit` is a marker only if it has at least two words or decorative characters. A comma, semicolon, equals sign or unmatched parenthesis makes it TTCN content or code (`omit));`, `= omit;`), so keep it |
| **Body text forms** | Strip `[DEL]` and `[/DEL]` before classification. Deleted markers are still markers. A line ending with a comma, containing a semicolon or having unmatched braces is code (`};<<SKIPPED CODE>>`) and matches neither marker rule |
| **Table rows** | Split on vertical bars and ignore cells without words (`…`, `⋮`). Remove a row only when every remaining cell is a marker. Keep rows with any body cell, such as a `<ROWS SKIPPED>` cell beside `pc_eTDD` |
| **Rationale** | Markers add text and tokens to the body without providing retrieval value |

---

### 2.8 Handle special elements
| Element | Vector database handling |
| --- | --- |
| **Equation (OMML or embedded equation)** | Convert to linear text in place, keeping deleted equations inside `[DEL]…[/DEL]` (§2.8.1) |
| **Images** | Exclude binary content. |
| **Tables in the body** | Extract cell text and include it in the corresponding chunk. |
| **CR form tables** | Parse separately into metadata from Part 1. |

> See §2.8.1 for equation sample counts and measurement methods. See below for image and table handling.

### 2.8.1 Process equations

| Handling | Description |
| --- | --- |
| Equation (OMML) | Convert to linear text and keep it in place in paragraphs and table cells |
| Embedded equation (OLE, Equation Editor 3 or MathType) | Decode MTEF to linear text. If decoding fails or produces different characters from the preview, use the preview image's characters. Skip previews that are not equations |
| Deleted equation | Keep equations inside deletion markup `w:del` with deleted text in `[DEL]…[/DEL]` (§1.9.2) |
| Text around equations | Include explanatory text such as "where X is..." and "The value is given by...". |
| Section titles | Skip equations in titles (§1.9.2). |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert equations (OMML and embedded objects) to linear text and retain them in place in change chunks (`docx_text.chunk_text(deleted=MARK)`). Phase 7 TS text uses style-aware `ts_search_renderer`, while CRs use this reader to preserve deletion markers |
| **Evidence** | Identifiers with subscripts or superscripts that appear only in equations would be absent from every chunk if equations were dropped. The parser selects 2,180 CR documents (`collect_cr_files`). Sort paths lexicographically and measure every seventh file for a sample of 300. Of these, 224 contain equations. Of 20,281 undeleted equations (12,242 OMML and 8,039 embedded objects), 14,905 have identifiers with subscripts or superscripts. Of these, 13,040 contain at least one identifier absent from non-equation text (body, tables, footnotes and endnotes) in that document. Of 5,341 identifiers counted per document, 4,738 (88.7%) appeared only in equations. `38214_CR0006r2_(Rel-15)_R1-1814395.docx` has 1,475 equations and 324 of 398 identifiers appear only in equations. Tracked deletions contain a separate 34 OMML and 121 embedded equations, which are included within `[DEL]…[/DEL]` |
| **Measurement method** | An identifier counted as appearing outside equations if its characters appeared as a substring after removing whitespace, or if its exact linear notation appeared. This broad criterion yields a conservative count of equation-only identifiers. Full-document measurements include equations in form tables and text outside the change body |
| **Storage** | There is no separate equation extraction file. Equation text is included only in the chunk body |

### 2.8.2 Process tables

| Item | Handling |
| --- | --- |
| CR form table | Parse in Part 1 to extract metadata |
| Body table | Extract cell text into the section chunk |
| Table caption | Include caption text in the corresponding chunk |

> Handle tables according to their role in the form or change body.

> CR body tables commonly describe parameters and conditions, in the same format as TS tables in Phase-7. Extract and include cell text in the corresponding section chunk.
>

---

### 2.9 Chunking strategies by raw CR (before deduplication)

The analysis assigns CRs to four chunking strategies.
| Strategy | Criterion |
| --- | --- |
| **A. Header only** | Little or no body text (header only) |
| **B. Single chunk** | Ordinary body text that fits in one chunk |
| **C. Split by section** | Several headings allow splitting by section |
| **D. Split by tokens** | Large body with no headings or few headings |

> See Appendix A [P8-V07] for counts and proportions by strategy. Strategy B (single chunk) is most common, followed by C (section split), D (token split) and A (header only).

> **Strategy A:** Do not create a change body chunk. Append short body text to the header chunk for searching with Reason, Summary, and Consequences (§3.7).
>
>
> **Strategy B**: Store the change body in one chunk and the rationale in a separate header chunk.
>
> **Strategy C:** Split the change body by section using its headings, as in Phase-7.
>
> **Strategy D**: When a long body has one heading or none, split tokens along paragraph boundaries (§3.2). For change markers, follow §2.7.
>
> Step 3 designs the chunk size, overlap, and metadata for each strategy.
>

---

### 2.10 CR characteristics by TS
| TS | Key characteristics | Chunking considerations |
| --- | --- | --- |
| **38.214** | Data procedures and highest total token count | Many large CRs. Highest search frequency |
| **38.213** | Control procedures, many equations | Mostly split by section |
| **38.212** | Multiplexing and coding, many CRs without headings | High share requiring token splits |
| **38.211** | Physical channels and modulation | Mostly single chunks or small section splits |
| **36.213** | LTE physical layer procedures, mostly large CRs | specNumber=36.213. Split by section |
| **37.213** | Multi-RAT physical layer procedures | specNumber=37.213 metadata |
| **38.215** | Physical layer measurements | Mostly single chunks |
| **36.212** | LTE multiplexing and coding, mostly large CRs | specNumber=36.212 metadata |
| **38.202** | Physical layer services overview | Mostly single chunks |
| **Other TSs** | Small | Mostly single chunks |

> See Appendix A [P8-V10] and [P8-V11] for CR counts, tokens and shares by TS.

---

### 2.11 Map to the Phase-4 ontology

Map the Step-2 findings to Phase-4 CR ontology properties.
| Phase-4 property | Phase-8 data source | Step-2 finding | Handling |
| --- | --- | --- | --- |
| reasonForChange (DP) | CR form "Reason for change" | See [P4-V07] for coverage | Searchable text |
| summaryOfChange (DP) | CR form "Summary of change" | Coverage comparable to [P4-V07] | Searchable text |
| consequencesIfNotApproved (DP) | CR form "Consequences..." | Coverage comparable to [P4-V07] | Searchable text |
| modifiesSection (OP) | clausesAffected → sectionId | [P8-V02] mappings | Qdrant metadata array |
| belongsToCRPack (OP) | Cover sheet → CRPack | Extracted from the cover sheet | Qdrant metadata |
| affectsCoreSpec (OP) | "Other specs affected" | Only some CRs | Look up Phase 4 KG properties (§3.4.4) |

---

### 2.12 Compare document structure with Phase-7
| Item | Phase-7 (TS) | Phase-8 (CR) | Reason for difference |
| --- | --- | --- | --- |
| Document count | [P7-V10] | [P8-V04] (successful parses) | CRs are separate documents per feature |
| Token counts | Section token ranges in Phase 7 Appendix A | Stored body token counts in Appendix A | Interpret at each input's granularity |
| Heading structure | Section hierarchy | CRs both with and without headings (§2.4.1) | CRs excerpt changed parts |
| Container sections | (Phase 7 [P7-V03]) | Not applicable | CRs have no empty structural sections |
| Token ranges | Phase 7 Appendix A [P7-V12] | Appendix A [P8-V20] | Per section and per CR, respectively |
| Special elements (equations) | 20,945 equations in eight TSs (Phase 7 §2.6.3) | 20,281 equations in 224 of 300 sampled CRs (§2.8.1) | - |
| Change marking | None | "omitted" in the vast majority, some ins and a few del | Characteristic of CRs |

---

## Step 3. Storage structure

---

### 3.1 Chunk units

### 3.1.1 Default rules

| Item | Description |
| --- | --- |
| **Header and body** | Store CR rationale in **header chunks** and changes in **body chunks** according to strategy. Strategy A puts the body in the header |
| **Header chunk** | Combines Reason, Summary and Consequences. One by default, split further if over HARD_MAX (§3.3) |
| **Body chunks** | Change text (Part 2). Strategy B, C or D yields one or more chunks through section or token splitting. Strategy A puts the body in the header |
| **Rationale** | Scenario 7 searches reasons for changes. Scenarios 1 to 6 search change text. Embedding them separately helps each search target the right content. |

> **Decision for Step 1 §1.9.1:** Use option A (separate chunks).
>
> - Option B prepends the same text to every body chunk, adding embedding noise.
> - Option C stores metadata only and cannot support semantic search.
> - Option A lets users search rationale separately from the body and validate each separately (§4.3 and §4.6).

### 3.1.2 Differences from Phase 7

| Item | Phase 7 (TS) | Phase 8 (CR) |
| --- | --- | --- |
| Chunk unit | One section per chunk (fixed) | **Four strategies** (A/B/C/D) |
| Header chunk | None | One by default (Reason + Summary + Consequences), with more parts if over HARD_MAX |
| Split targets | See [Phase 7 chunk size criteria](../../phase-7/design-spec/tdoc_vectordb_specs(TS).md#32-chunk-size-limits) | Mix of heading and token splits |
| Heading structure | Section hierarchy | CRs with or without headings (§2.4.1) |

---

### 3.2 Four chunking strategies
This is the design for the four strategies defined in Step 2 §2.9. The header and body counts below precede HARD_MAX post-processing (§3.3). Count final chunks after that step.

### Strategy A: Header only (body < 100 tok)

| Item | Description |
| --- | --- |
| Target | Body under 100 tokens (see §3.7 for short bodies) |
| Chunks | **One header chunk only**. Do not create a body chunk. |
| Rationale | A very short body produces a poor standalone embedding. Append the body to the header so both are searchable in one chunk. |
| Body handling | Append `Change text: {body text}` to the end of the header before embedding. Also store the full body in the bodySnippet metadata field. |

### Strategy B: One body chunk (body < 2K tok)

| Item | Description |
| --- | --- |
| Inputs | Body between 100 and 2,000 tokens, with or without headings |
| Chunks | **One header chunk** plus **one body chunk** |
| Rationale | No split is needed. One chunk fits all the change text. |

### Strategy C: Section splitting (Heading ≥ 2)

| Item | Description |
| --- | --- |
| Inputs | Body ≥ 2K tokens with at least 2 headings |
| Chunks | **One header chunk** plus **N body chunks by section** |
| Split rule | Treat Heading 1–6 styles as section boundaries |
| Oversized sections | Split further at paragraph boundaries if a section exceeds the maximum chunk size |
| Rationale | Same approach as Phase-7. A heading marks a meaningful unit. |

> **Strategy C details**: Split a section further if it exceeds the token cap. See Appendix A [P8-V07] for CR counts by strategy and [P8-V06] for all body chunks. Record per-strategy chunk counts and averages from the same run.
>

### Strategy D: Token splitting (0–1 heading and body ≥ 2K)

| Item | Description |
| --- | --- |
| Inputs | Large body and no headings or few headings (see implementation settings for thresholds) |
| Chunks | **One header chunk** plus **N body chunks split by tokens** |
| Split rule | Split at paragraph boundaries (`split_by_tokens`). Change marker paragraphs are removed from the body and cannot act as split boundaries (§2.7). |
| Piece size | (See implementation settings) |
| Overlap | (See implementation settings) |
| Rationale | Without headings, the parser cannot split by section. |

> **Strategy D details**: Split one change body into multiple chunks. See Appendix A [P8-V07] for the number of strategy D CRs and [P8-V06] for all body chunks.
>

---

### 3.3 Chunk size limits

| Item | Value | Applies to | Notes |
| --- | --- | --- | --- |
| **Minimum chunk** | (See implementation settings) | Merge target | Merge adjacent pieces based on source position, markers and cap. Check the final size using stored tokenCount |
| **Maximum chunk size** | (See implementation settings) | Body chunks | Target size. Split above it. |
| **Header chunk** | Check stored tokenCount | One per CR by default | Split according to the HARD_MAX row if over 6,500 tokens. See the linked Step 1 record for header and CR counts |
| **Overlap** | (See implementation settings) | Between split chunks | Maintains context for extra splits in Strategy C and splits in Strategy D. `split_by_tokens` keeps adding text, even if the next paragraph goes past the target, when the amount of new text excluding the carried overlap is below `MIN_CHUNK_TOKENS`. |
| **HARD_MAX (absolute limit)** | 6,500 tokens (`HARD_MAX_DEFAULT`) | All chunks | Apply separately to header and body lists per TDoc and Spec pair (`_harden_keep_prefix`). See the procedure below |

**Applying the hard limit**

1. Use the shared `enforce_hard_max` result if no chunk exceeds the cap.
2. For oversized chunks, remove the CR prefix (header `[CR x for spec]`, or body `[CR x …]`). Subtract the prefix tokens from the available size and split the body with the shared function. Force row- or character-level splitting for a paragraph over the limit.
3. Restore the prefix to each part. If the prefixed part exceeds the cap, shrink the target by the excess and split again.
4. Add `-NNN` to its parent chunk ID, using the next free number on collision. Reassign chunkIndex and totalChunks over the entire list. For strategy D, set each `Part i/N` to reflect the final body order and count.

> **Difference from Phase-7:** Phase-7 uses split threshold [P7-V06], target piece size [P7-V07], and overlap [P7-V08]. Phase-8 selects a strategy rather than applying one global split threshold.
>

---

### 3.4 Metadata schema

### 3.4.1 Shared metadata (all chunks)

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **chunkId** | String | Unique chunk ID | "R1-2504995-38_214-body-003" | Query and update |
| **tdocNumber** | String | TDoc number (**KG join key**) | "R1-2504995" | KG link (Phase 1) |
| **chunkType** | String | Chunk type | "header" / "body" | Separate Scenario 7 from Scenarios 1 to 6 |
| **specNumber** | String | Target TS number | "38.214" | Filter (scenario 3) |
| **crNumber** | String | CR number | "CR0675" | Identifier |
| **category** | String | CR category | "B" / "F" | Filter (Scenario 4) |
| **workItem** | String | Work item | "NR_MC_enh2-Core" | Filter (scenario 2) |
| **meeting** | String | Meeting | "RAN1#121" | Filter |
| **source** | String | Submitting company | "Samsung" | Filter |

### 3.4.2 Additional metadata for body chunks

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **clausesAffected** | String[] | List of changed sections | ["5.1.2.1", "5.1.3.2"] | Filter (scenario 5). Phase 4 modifiesSection |
| **sectionIds** | String[] | Phase 7 sectionId format | ["38.214-5.1.2.1"] | Phase 7 join key |
| **chunkSectionId** | String | Section containing the chunk (strategy C) | "38.214-5.1.2.1" | Section identifier |
| **chunkIndex** | Integer | Position after splitting (0-based) | 0, 1, 2 | Restore order |
| **totalChunks** | Integer | Number of body chunks for the CR | 5 | Context |
| **strategy** | String | Chunking strategy used | "A" / "B" / "C" / "D" | Debugging and analysis |

### 3.4.3 Additional metadata for header chunks

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **title** | String | CR title | "Multi-carrier support update" (illustrative) | Result display |
| **bodySnippet** | String | First 200 characters of the body (all of it for strategy A) | "Illustrative change text" | Preview |
| **crPackId** | String | RP number on the cover sheet | "RP-251578" | Phase 4 CRPack link |
| **tsgMeeting** | String | TSG meeting (cover sheet) | "RAN#107" | Phase 4 CRPack.tsgMeeting |
| **clausesAffected** | String[] | List of changed sections | ["5.1.2.1", "5.1.3.2"] | Phase 4 modifiesSection; supports scenario 5 |
| **sectionIds** | String[] | Phase 7 sectionId format | ["38.214-5.1.2.1"] | Phase 7 join key; supports scenario 6 |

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

> **Cross-spec (Phase 4 CQ2)**: affectsCoreSpec, affectsTestSpec and affectsOMSpec apply to few CRs and are not included in Qdrant metadata. Query the KG as needed. Likewise, hasCR (the reverse CRPack → CR relationship) belongs in the KG.
>

---

### 3.5 Chunk ID rules

| Chunk type | Pattern | Example |
| --- | --- | --- |
| Header chunk | `{tdocNumber}-{spec}-header` | "R1-2504995-38_214-header" |
| Body chunk (single) | `{tdocNumber}-{spec}-body-000` | "R1-2504995-38_214-body-000" |
| Body chunk (split) | `{tdocNumber}-{spec}-body-{NNN}` | "R1-2504995-38_214-body-003" |
| HARD_MAX part | `{parent chunkId}-{NNN}` | "R1-2504995-38_214-body-003-001" |

> `{spec}` is specNumber with `.` replaced by `_`, or `unknown` if missing. It prevents chunk ID collisions when a TDoc changes multiple specs. See `build_header_chunk` and `_make_body_chunk` in `01_parse_cr_chunks.py`.
> The body suffix NNN is three digits, zero-padded, starting at 000. HARD_MAX parts start at 001 and take the next free number on collision (`_harden_keep_prefix`). A header over the cap gets `-header-{NNN}` in the same way.
>

---

### 3.6 Chunk count estimate by unique CR (after deduplication)
> Appendix A [P8-V07] gives CR counts by strategy. [P8-V05] and [P8-V06] give total header and body counts, respectively. Calculate chunk counts by strategy independently from one run's outputs.

> Unique CRs ([P8-V04]) produce [P8-V01] chunks, more than Phase 7 ([P7-V05] chunks).
>

> Strategy B had the most CRs during the original build ([P8-V07]). Its default is one body chunk per CR. Strategies C and D can produce multiple body chunks (§3.2 and §3.3).
>

### 3.6.1 Strategy D details
See Appendix A for the build-time distribution and scope.

> CRs targeted by strategy D (large bodies with few or no headings) are concentrated in 38.212 and 38.214. [P8-V07] gives CR counts by strategy. [P8-V20] gives token ranges for all CRs with body text. Tally strategy D tokens and chunks per CR from the same run.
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
| Item | Value |
| --- | --- |
| Token count | Check the saved header chunk's tokenCount |
| Structure | Structured text. Include field labels to give context for search. |

> Including labels such as "Reason for change:" in the text helps queries about the reason match relevant chunks.
> Only strategy A appends `Change text:`. Excluding change marker paragraphs such as `<End of modified section>` from body tokens can reclassify short CRs from B to A. Embedding just the header would discard their change content from search. For example, CSI-RS/SSB beam correspondence appears only in the body of RAN4 R4-1913520. The body is under 100 tokens, so it does not obscure the header's Reason or Summary.
>

---

### 3.8 Body chunk text

### Strategy B (one body chunk)

```
[CR {crNumber} | {specNumber} | Clauses: {clausesAffected}]
{full change body text}
```

> Note: `{clausesAffected}` uses the text written in the Clauses affected field on the CR cover sheet, with consecutive whitespace collapsed to a single space (`clauses_affected_text`). Using the validated clause list (`clauses_affected_list`, the source of payload `clausesAffected` and `sectionIds`) would make new clauses such as `5.2.x`, `ASN.1`, `All`, annexes and table cells unsearchable. For example, R3-196459 specifies `5.2.x, 6.1.x` on the cover sheet but its empty parsed clause list formerly left only `Clauses: `. Measured before this rule, 4 RAN1, 61 RAN2, 34 RAN3 and 97 RAN4 strategy B CRs had empty lists. In 28 RAN1, 265 RAN2, 533 RAN3 and 749 RAN4 CRs, the lists were shorter than on the cover sheet. Use the validated list only for section links and payload filters. RAN5 has preserved the written text from the start.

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
| Collection name | (See implementation settings) | Separate from the Phase 6 TDoc and Phase 7 TS Section collections. For the name see Phase 11 [P11-V03] |
| Vector dimensions | Determined by the embedding model | Use the same model as Phase-7 for Scenario 6 cross-database search |
| Distance function | Cosine | Default for semantic similarity |
| Indexed points | [P8-V01] | Small scope |
| Payload indexes | chunkType, specNumber, category, workItem, meeting, clausesAffected | For filtering |

> **Scale**: [P8-V01] points is greater than Phase 7 ([P7-V05]) and less than all of Phase 6 (see Phase 6 Appendix A). Embedding and chunk quality are central.
>
>
> **Embedding model:** We recommend the same model as Phase-7 because Scenario 6 (CR ↔ TS search) requires compatible vector spaces.
>

---

### 3.10 KG join design

| Connection | Phase-8 Qdrant | → | KG or other vector database | Key |
| --- | --- | --- | --- | --- |
| CR → Phase-1 TDoc | tdocNumber | → | Neo4j CR node | tdocNumber |
| CR → Phase 7 TS section | sectionIds[] | → | Phase 7 TS Section collection | sectionId |
| CR → Phase-4 CRPack | crPackId | → | Neo4j CRPack node | crPackId |
| CR → Phase-4 Section | clausesAffected[] | → | Neo4j Section node | sectionId (modifiesSection) |

> **Join direction:** Phase-8 → Phase-1 (required), Phase-8 → Phase-7 (optional), and Phase-8 → Phase-4 (optional). Basic semantic search runs without the graph database, as described in Step 0.
>

### 3.10.1 Map clausesAffected to sectionId

Mapping from clausesAffected to sectionId:

| Item | Value |
| --- | --- |
| Total mappings | [P8-V02] (from CRs) |
| Unique sectionId | See the matched run's mapping totals in the linked Step 1 |
| Average per CR | Original Appendix A [P8-V02] average: 2.6 (using that table's CR denominator) |

> Many sections were changed by several CRs. Scenario 5 (“Why did this section change?”) can return several CRs for one section. This corresponds to the Phase-4 modifiedByCR inverse relationship.
>

---

### 3.11 Output files

The CR chunk parser (`01_parse_cr_chunks.py`) writes two files to the WG directory. It writes no subdirectory for each CR and no separate header chunk file. Use `chunkType` to distinguish header chunks from body chunks.

```
vectordb/parsed/cr/RAN1/
├── ran1_cr_chunks.json      # All chunks and metadata (input for vector database loading)
└── parse_stats.json          # Parsing statistics
```

Cover sheet metadata is an input, not an output, of this phase. Read Phase 4's `ontology/output/tsg/RAN/formal/parsed_cr/RAN1/cover_sheets.json` and `cr_documents.json` and add their data to chunk metadata.

---

### 3.12 Chunk examples

### Header chunk example

```json
{
  "chunkId": "R1-2504995-38_214-header",
  "chunkType": "header",
  "tdocNumber": "R1-2504995",
  "specNumber": "38.214",
  "crNumber": "CR0675",
  "category": "B",
  "workItem": "NR_MC_enh2-Core",
  "meeting": "RAN1#121",
  "source": "Nokia",
  "title": "Introduction of Multi-carrier enhancements",
  "crPackId": "RP-251578",
  "clausesAffected": ["5.1.2.1", "5.1.3.2", "5.1.5"],
  "sectionIds": ["38.214-5.1.2.1", "38.214-5.1.3.2", "38.214-5.1.5"],
  "bodySnippet": "<illustrative bodySnippet value: generated by parsing the source on your PC>",
  "text": "<illustrative text value: generated by parsing the source on your PC>"
}
```

### Body chunk example (strategy C: split by section)

```json
{
  "chunkId": "R1-2504995-38_214-body-002",
  "chunkType": "body",
  "tdocNumber": "R1-2504995",
  "specNumber": "38.214",
  "crNumber": "CR0675",
  "category": "B",
  "workItem": "NR_MC_enh2-Core",
  "meeting": "RAN1#121",
  "source": "Nokia",
  "clausesAffected": ["5.1.2.1", "5.1.3.2", "5.1.5"],
  "sectionIds": ["38.214-5.1.2.1", "38.214-5.1.3.2", "38.214-5.1.5"],
  "chunkSectionId": "38.214-5.1.3.2",
  "chunkIndex": 2,
  "totalChunks": 5,
  "strategy": "C",
  "text": "<illustrative text value: generated by parsing the source on your PC>"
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
| **Trade-off** | Slight increase in total tokens, negligible at the [P8-V01] scale |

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
| **Rationale** | About [P8-V01] points is small. A chunkType filter distinguishes headers from bodies. Additional collections would complicate management |
| **Alternative** | Separate header and body collections if scale grows. See Phase 11 [P11-V03] for collection names |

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
| **Precision@5** | Fraction of the top five chunks from relevant CRs |  | Small database of roughly [P8-V01] points |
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
| 1-1 | "SBFD resource allocation" | Body chunks of 38.214 CR0673 (duplex_evo) | Recall@10 |
| 1-2 | "wake-up signal DRX configuration" | Body chunks of 38.213 CR0708 and 38.214 CR0674 (LPWUS) | Recall@10 |
| 1-3 | "beam prediction AI/ML" | Body chunks of 38.214 CR0672 and CR0690 (AIML) | Recall@10 |
| 1-4 | "multi-carrier scheduling" | Body chunks of 38.214 CR0675 (MC_enh2) | Recall@10 |
| 1-5 | "NTN PDCCH repetition" | Body chunks of 38.213 CR0712 or CR0723 (NTN_Ph3) | Recall@10 |
| 1-6 | "HARQ process extension 32" | Body chunks of 38.212 CR0222r1 (TEI19) | Recall@10 |

### Scenario 2. Find changes grouped by work item (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "CSI 관련 변경" (CSI changes) | workItem=NR_MIMO_Ph5-Core | CSI-related bodies from this work item's CRs | Recall@5 |
| 2-2 | "전체 변경 요약" (Summarize all changes) | workItem=NR_NTN_Ph3-Core | Return all CR bodies for the work item | 100% coverage |
| 2-3 | "SRS 관련 변경" (SRS changes) | workItem=TEI19 | SRS-related bodies from this work item's CRs | Recall@5 |
| 2-4 | "energy saving 관련 변경" (energy saving changes) | workItem=Netw_Energy_NR_enh-Core | Return CR body text for the work item | Recall@5 |

### Scenario 3. Search by TS and technical keyword (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 3-1 | "PDCCH monitoring" | specNumber=38.213 | PDCCH-related 38.213 CRs | Recall@5 |
| 3-2 | "resource allocation 변경" (Resource allocation changes) | specNumber=38.214 | Relevant 38.214 CRs | Recall@5 |
| 3-3 | "HARQ process" | specNumber=38.212 | Relevant 38.212 CRs | Recall@5 |
| 3-4 | "CAS muting" | specNumber=38.211 | Relevant 38.211 CRs | Recall@5 |

### Scenario 4. Search changes by category (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 4-1 | "beam management 새 기능" (New beam management features) | category=B | Beam-related category B CRs | Recall@5 |
| 4-2 | "mobility 오류 수정" (mobility corrections) | category=F | Category F CRs related to mobility | Recall@5 |
| 4-3 | "MIMO Phase 5 기능 도입" (MIMO Phase 5 feature introduction) | category=B, workItem=NR_MIMO_Ph5-Core | Check the combined filter | Recall@5 |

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
| F-1 | specNumber="38.214" | "CSI" | Return only 38.214 chunks | 100% filter accuracy |
| F-2 | workItem="TEI19" | "HARQ" | Return only TEI19 CR chunks | 100% filter accuracy |
| F-3 | category="F" | "correction" | Return only Category F chunks | 100% filter accuracy |
| F-4 | meeting="RAN1#121" | "beam" | Return only RAN1#121 chunks | 100% filter accuracy |
| F-5 | chunkType="header" | "reason" | Return only header chunks | 100% filter accuracy |
| F-6 | chunkType="body" | "PDCCH" | Return only body chunks | 100% filter accuracy |

---

### 4.5 Edge-case tests

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Nonexistent keyword "xyzabc123" | Empty result or very low similarity | Similarity < 0.3 |
| E-2 | Very generic keyword "the UE shall" | Many chunks (noise) | Check the noise level |
| E-3 | Strategy A CR query, "LP-WUS measurement definition" | Return only header chunks of 38.215 CR0071/CR0074 (no body chunks) | Only chunkType=header exists |
| E-4 | Strategy D split chunk query, "multi-carrier scheduling bandwidth part" | Return relevant split chunks for CR0675 | Check the relevant chunkIndex |
| E-5 | Korean query "빔 예측 AI/ML 변경" (AI/ML beam prediction changes) | Return related AIML CRs | Recall@10 |
| E-6 | Long natural-language query "In Rel-19, which CRs modified the CSI reporting procedure?" | Return MIMO_Ph5-related CRs | Recall@10 |
| E-7 | Combined filter: category=B + workItem=NR_MIMO_Ph5-Core + specNumber=38.214 | Return only matching CRs | 100% filter accuracy |

---

### 4.6 Validate the two-part chunk structure

Check how separating headers from the body affects retrieval quality:

| # | Test | Comparison | Success criterion |
| --- | --- | --- | --- |
| H-1 | "SBFD 도입 이유" (Why introduce SBFD?), chunkType=header versus chunkType=body | Higher similarity for the header | Header similarity > body similarity |
| H-2 | "SBFD resource allocation procedure", header versus body | Higher similarity for the body | Body similarity > header similarity |
| H-3 | "MIMO Phase 5 변경 이유" (Why did MIMO Phase 5 change?), header only | Check reason and summary matches | Recall@5 |
| H-4 | "MIMO Phase 5 CSI 변경 내용" (MIMO Phase 5 CSI changes), body only | Check change body matches | Recall@5 |

> H-1 and H-2 test the central hypothesis: header chunks should better match why a change was made. Body chunks should better match what changed.
>

---

### 4.7 KG join integrity tests

> K-3 checks whether Phase 8 sectionIds ([P8-V02] mappings) exist in Phase 7. Supported TSs are the 38.2xx specs in its list, including 38.291, so mappings for 36.211 are outside its scope.
K-4 checks Phase 4 CRPack node existence. Only crPackId values parsed from cover sheets are in scope (see Phase 4 Appendix A).
>

---

### 4.8 Validate splits by strategy
| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| S-1 | Strategy A (Appendix A [P8-V07]): header chunks only, no body chunks | Header chunk count equals the number of strategy A CRs | 100% |
| S-2 | Strategy B (Appendix A [P8-V07]): one header plus one body = two chunks per CR | Chunk count equals twice the number of strategy B CRs | 100% |
| S-3 | Strategy C (Appendix A [P8-V07]): body chunk count per CR equals heading-derived section count | Correct section splits | 95% (with tolerance) |
| S-4 | Strategy D (Appendix A [P8-V07]): chunk count per CR approximately equals body_tokens divided by the configured part size | Correct token splits | 90% (with tolerance) |
| S-5 | Total chunk count approximately [P8-V01] | Header and body | ±10% |
| S-6 | All body chunks ≤ maximum chunk size | No chunk over the maximum | 100% |
| S-7 | All chunks ≥ minimum chunk size (except Strategy A) | No chunk under the minimum | 100% |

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

> Stage 1 runs with Phase 8 alone. See §4.12 for test categories. Stage 2 requires the KG, and stage 3 needs Phase 7.
>

---

### 4.10 Validate natural-language LLM answers

### 4.10.1 Tests by persona

| ID | Persona | Scenario | Question | Expected source CR | Reference answer summary |
| --- | --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "SBFD에서 resource allocation 절차가 어떻게 변경됐나?" (How did resource allocation change for SBFD?) | CR0673 (duplex_evo) | Separation of UL and DL resources in subband full duplex |
| LLM-002 | Standards | 7 | "MIMO Phase 5에서 CSI 보고가 변경된 이유는?" (Why did CSI reporting change in MIMO Phase 5?) | Headers of MIMO_Ph5 CRs | Completing support for NR MIMO Phase 5 |
| LLM-003 | IP or patents | 5 | "38.214-5.2.1.1이 왜 변경됐는지 근거를 찾아줘" (Find the rationale for changes to 38.214-5.2.1.1) | CR0672, CR0673, CR0677 and others | AIML beam prediction, duplex evo and MIMO_Ph5 |
| LLM-004 | Strategy or planning | 2 | "NTN Phase 3에서 어떤 변경이 있었는지 요약해줘" (Summarize the NTN Phase 3 changes) | Seven NTN_Ph3 CRs | Changes include PDCCH repetition and timing advance |
| LLM-005 | HW/SW | 1 | "AI/ML 빔 예측 관련 38.214 변경 내용을 설명해줘" (Describe 38.214 changes for AI/ML beam prediction) | CR0672 and CR0690 (AIML) | Beam prediction procedure and CSI reporting |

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
| Accuracy | ≥ 80% |
| Source citation rate | 100% |
| Completeness | ≥ 80% |
| Unsupported claim rate | 0% |

---

### 4.11 Validation report format

```
=== Phase-8 CR vector database validation results ===

[Summary]
- Total test cases: see the list in §4.12 (five distinct LLM answer tests).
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

### 4.12 Test case categories

See §4.3–§4.10 for individual tests and §4.10 for LLM answers.

| Category | Requires KG | Requires Phase 7 | Validation stage |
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

> Stage 1 (Phase 8 only) runs first: scenarios 1–5 and 7, plus F, E, H and S.
>
>
> Stage 2 (KG integration): K for KG link integrity requires Phase 1 and 4 Neo4j.
>
> Stage 3 (Phase 7 Qdrant): scenario 6.
>
> Stage 4 (LLM answers): answer quality.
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
| **Priority** | Check that strategy D splits large CRs with no headings correctly. See the linked Step 1 record for split outputs |

### 4.13.3 Run Scenario 5 in Stage 1

| Item | Description |
| --- | --- |
| **Decision** | Run Scenario 5 (clausesAffected filtering) in Stage 1 without the KG. |
| **Rationale** | Qdrant stores clausesAffected as metadata and can filter it without the KG. This represents Phase-4 modifiesSection in the vector database, so Phase-8 alone is enough for the test. |
| **Difference from Phase-7** | Phase-7 Scenario 5 (TDoc ↔ TS search) relied on Phase-6. Phase-8 Scenario 5 uses metadata and adds no dependency. |

## Appendix A: Baseline measurements (Phase-8)

> This table preserves design criteria and build-time observations with their notes. For later runs' inputs, outputs and measurement scope, see the linked records near the top.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P8-V01 | Total chunks (header and body) | 11,416 | Loaded Qdrant point count, remeasured after an incremental Phase 11 update. Previous measurement: 11,172 |
| P8-V02 | clausesAffected mappings | 6,302 | Parsed from 2,434 CRs, mean 2.6 per CR |
| P8-V03 | CR DOCX inputs | 1,942 | Successfully downloaded DOCX files. Excludes 25 missing FTP files from 1,967 Portal entries |
| P8-V04 | Successfully parsed CRs | 1,961 | header_chunks count equals the number of CRs assigned a strategy. Remeasured using the Qdrant chunkType=header facet. Previously 1,962, down by one due to HARD_MAX splits (after excluding 514 errors) |
| P8-V05 | Header chunks | 1,961 | Every successfully parsed CR has a header chunk. Remeasured using Qdrant facet (previously 1,962, down by one) |
| P8-V06 | Body chunks | 9,455 | Remeasured using the Qdrant chunkType=body facet. [P8-V01]=11,416 = 1,961 header + 9,455 body. Previously 9,210 body (1,962 header + 9,210 body = 11,172) |
| P8-V07 | Strategy distribution | Four strategies | Remeasured using Qdrant chunkType=header, total [P8-V04]=1,961: A header only 17 (0.9%), B single 1,272 (64.9%), **C section splits 558 (28.5%, previously 559, down one)**, D token splits 114 (5.8%). The one-CR decrease is in strategy C, under 38.214 (see P8-V11) |
| P8-V10 | Body tokens by TS | 17 specs | Remeasured using Qdrant facet, 10,413,737 tokens across 9,455 body chunks: 38.214=4,119,892 (39.6%), 38.213=2,477,837 (23.8%), 38.212=1,660,633 (15.9%), 38.211=1,108,389 (10.6%), 36.213=655,511 (6.3%), 37.213=143,892 (1.4%), 38.215=95,732 (0.9%), 36.212=91,835 (0.9%), 38.202=40,588 (0.4%), 37.985=10,609 (0.1%) and 7 other specs=8,819 (0.1%). Up 305,438 tokens from 10,108,299 over 9,210 body chunks (HARD_MAX splitting and Phase 11 incremental growth) |
| P8-V11 | CR counts by TS | 17 specs | Remeasured with 1,961 header chunks as denominator: 38.213=694 (35.4%), 38.214=681 (34.7%, previously 682, down one), 38.212=232 (11.8%), 38.211=158 (8.1%), 38.215=68 (3.5%), 37.213=54 (2.8%), 38.202=34 (1.7%), 36.213=16 (0.8%), 37.985=7 (0.4%, newly present), 36.212=5 (0.3%) and 7 other specs=12 (0.6%). 38.213 and 38.214 account for 70.1% combined |
| P8-V20 | CR body token ranges (per CR) | Seven ranges | Remeasured: 1,945 CRs with bodies and 10,413,737 tokens. 0–100=0 (0.0%), 100–500=512 (26.3%), 500–2K=756 (38.9%), 2K–5K=288 (14.8%), 5K–10K=151 (7.8%), 10K–50K=196 (10.1%, previously 203, down seven), 50K+=42 (2.2%, previously 35, up seven). Token shares: 100–500=1.6%, 500–2K=7.5%, 2K–5K=8.8%, 5K–10K=10.4%, 10K–50K=39.4%, 50K+=32.3%. Large CRs account for 71.7% of tokens. Seven CRs moved above 50K after exact token remeasurement |
