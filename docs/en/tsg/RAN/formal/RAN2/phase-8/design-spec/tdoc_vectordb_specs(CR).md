# Implementation and output checks

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-8/design-spec/tdoc_vectordb_specs(CR).md)

See the [README](../README.md#outputs-and-result-checks) to inspect results on your PC and [Validation](../step3_validation.md#measurements-from-earlier-inputs) for earlier measurements and later checks. The comparisons below describe earlier inputs and runs.

This design preserves the baseline, evaluation criteria and historical measurements. Distinguish predicted effects from observed retrieval quality. The Recall@5, Recall@10 and expected CRs in §4.3–§4.6 are original design figures. See the `criteria_gold` definition in [Validation](../step3_validation.md) for current search CQ evaluation.

## Earlier comparisons

There were 53,377 file chunks and 53,373 Qdrant points at validation. The difference of four reflects a generation mismatch after recreating the chunk files, tracked under Qdrant resynchronization. Counts of zero same-ID body mismatches, file-only IDs and Qdrant-only IDs date from an earlier generation in which both had 53,372 items. They were not remeasured for that generation. There were no bodies under 50 tokens and no missing required fields (tdocNumber 0, specNumber 0, crNumber 0, text 0). The original [P8-V01] count of 213,394 and its "not yet loaded" status describe the period before reloading. Collection `ran2_cr_chunks` had 41 PASS and 1 FAIL out of 42 search CQs (`criteria_gold`: 24 PASS and 1 FAIL out of 25, the post-edit S1-03, with 0 not_testable), and 4 PASS and 1 WARN for separate KG rows (K-03 actually missing 2). See [Validation](../step3_validation.md). The LLM relevance evaluation was not rerun.

Appendix A values remeasured from the files available at the time are listed here. The original table below predates reparsing. [P8-V01]: 53,377 (5,956 header and 47,421 body). [P8-V02]: 5,849/5,939 CRs (98.5%), 2,897 unique sectionIds. [P8-V03]: 8,874 DOCX, 6,058 after deduplication by tdocNumber, and 5,939 CRs parsed with 0 parse failures. The difference of 119 consists of direct submissions to the TSG without identifiers, which are not CRs. [P8-V04]: No breaches of the cap (max tokenCount 6,491 for bodies and 6,054 for headers). Five CRs had split headers. [P8-V05]: BAAI/bge-m3. Strategy counts per CR are A 59, B 2,697, C 2,502 and D 681. Token counts use the stored `tokenCount` from the embedding tokenizer. Parser log totals estimate tokens as character count // 4 before HARD_MAX splitting, so they differ.

Of 42 CQs, 25 are scored as `criteria_gold` (defined in [Validation](../step3_validation.md)). The validator had reranking enabled (`use_rerank = True`), used a cross-encoder to reorder up to 500 candidate chunks, then took the highest result per TDoc to return ten distinct TDocs. Stored results were reranked. All 25 criteria_gold checks had `rerank_pool_size`=500 except S4-03 (477 after filtering). The edited CQ S1-03 is reported separately. `noise_check` is a diagnostic PASS. An empty filtered result, missing header and body, or a tie accepted by `>=` is not proof of semantic accuracy. K-01 checks every TDoc for a CR or TDoc node. K-02 counts a row per Spec number, checking for at least one matching node. K-03 sorts section IDs of Specs in the Phase 7 `ran2_ts_sections` collection, samples 20 with a fixed seed, then pages through subsection prefixes if there is no exact match. Sections the Phase 7 design excludes (References, Void and ASN.1) are classified by a Phase 7 parser function, counted separately and not treated as missing. K-05 samples up to the first ten CRs for `38.` Specs. It passes with a nonempty sample and a `MODIFIES_SECTION` relationship on every sampled CR. K-01, K-02 and K-04 pass when at least one key needs checking and all keys are found. K-03 passes when at least one eligible section needs checking after exclusions and all are found. None of these establish that a specific section matches its change text.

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
> Phase-6, the TDoc vector database, covers TDocs generally and does not use CR-specific metadata such as category, clauses affected, and work item.
>
> Phase-8 stores change text and CR-specific metadata in the vector database, allowing users to search which technology changed and why.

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
> **Relationship to Phase 4 CQs**: The Phase 4 ontology defines CR Competency Questions (CQs). Phase 8 semantic search complements CQ1 (rationale: reasonForChange, summaryOfChange and consequencesIfNotApproved) and CQ4 (Phase 1–3 links: modifiesSection and modifiedByCR). CQ2 (cross-spec effects: affectsCoreSpec, affectsTestSpec and affectsOMSpec) and CQ3 (CR Pack) belong to the KG, outside Phase 8 vector search. Use graph database queries for them.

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
| Input documents | TDoc DOCX | TS DOCX (see Phase 7 target TS set) | CR DOCX ([P8-V03]) |
| Document type | Less structured company contributions | Structured official 3GPP specifications | Semistructured CR form header and changed TS body text |
| Document structure | Varies by document | Strict heading hierarchy | CR form tables and TS heading hierarchy |
| KG join key | tdocNumber | sectionId | tdocNumber |
| Distinct metadata | Meeting, company, release | TS number, section number, level | category, workItem, clausesAffected |
| Qdrant collection | Separate | Separate (WG TS Section VDB) | Separate (WG CR Chunk VDB) |

> **Difference from Phase-6:** Phase-6 covers all TDoc types, whereas Phase-8 focuses on CRs. Phase-8 uses structured CR form metadata (reason, summary, and clauses affected) and detects the TS section hierarchy in the change text.
>
> **Link to Phase-7:** Mapping clausesAffected to the Phase-7 sectionId lets users search CR change text for the reason why a TS section changed.

### 0.7 RAN2 data characteristics

| Item | RAN2 | Impact |
| --- | --- | --- |
| CR DOCX count | DOCX collected in Phase 0 (large scope) | The volume requires parallel processing |
| Phase 4 CR metadata | [P4-V01] (cr_documents.json) | |
| CRPack (cover_sheets.json) | [P4-V02] | |
| Neo4j CR nodes | Phase 1 and 4 load results (measure during implementation) | Targets for KG links |
| Most changed TSs | 38.331, 38.306 and 38.300 | RRC, UE capability and overall architecture |
| CRs containing ASN.1 | Some 38.331 (RRC) CRs | Potential embedding noise |
| Release distribution (values) | Rel-15, Rel-16, Rel-17, Rel-18, Rel-19 | See parser output for enum counts |
| Category distribution (values) | F, A, B, C, D | See parser output for enum counts |
| Metadata source | cr_documents.json | |
| Phase 7 TS VDB mapping | Most CRs are within the 14 TS documents in the Phase 7 VDB | Some map to 36.xxx or 37.xxx TSs outside its scope |

> **ASN.1**: CRs for 38.331 (RRC) may contain ASN.1 code such as `::=`, `SEQUENCE` and `ENUMERATED`. The embedding model may perform poorly on programming syntax, affecting search. Step 2 analyzes this in detail.
>
> **Category distribution**: Category F (corrections) is the majority in RAN2. A category-only filter may be of limited use.
>
> **cr_documents.json** directly includes reason, summary, consequences and clauses, so a separate DOCX parse is unnecessary for that metadata.

---

### 1. Terminology

Phase-8 uses three groups of terms.

### Existing terms from Phase-1 and Phase-3

| Term | Definition | Reference |
| --- | --- | --- |
| **CR** | Change Request, a document proposing a change to a TS | Phase 1 Tdoc.type = "CR" |
| **Tdoc** | Technical Document, a contribution submitted to a 3GPP meeting | Phase-1 Tdoc class |
| **tdocNumber** | Unique TDoc identifier (for example R2-2401234) | Phase 1 Tdoc.tdocNumber |
| **sectionId** | Unique TS section identifier (for example 38.331-5.3.5) | Phase 3 Section.sectionId |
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
| **Category** | Change type, such as F for correction, A for a corresponding change to an earlier release, or B for addition of a feature | F, A, B |
| **Cover sheet** | Document grouping CRs under a work item for TSG-RAN approval. Corresponds to the Phase 4 ontology class **CRPack** | RP-241234 |
| **Change marking** | Revision markup for insertions and deletions in a CR body (w:ins, w:del). Also known as tracked changes or revision marks | ins: most, del: some |
| **modifiesSection** | Phase 4 ontology relationship linking a CR to the Section it modifies, from a clausesAffected string to a Section node | CR → Section(38.331-5.3.5) |
| **ASN.1 code** | Abstract Syntax Notation One used for structure definitions in RRC protocol (38.331) CRs | `::=`, `SEQUENCE`, `ENUMERATED` |

---

### 2. Data sources at a glance

| Item | Description |
| --- | --- |
| Scope | RAN2 CRs from Rel-15 through Rel-19 ([P8-V03]) |
| Document format | DOCX (3GPP CR form template) |
| Meetings | RAN2#100 to RAN2#132 |
| Target TSs | 38.331, 38.306, 38.300, 38.321, 36.331, 37.340, 38.304, 37.355, 38.305, 36.300 and others |
| Release | Rel-15, Rel-16, Rel-17, Rel-18, Rel-19 |
| Category | F, A, B, C, D |

### 2.1 Target TS documents

38.331, 38.306, 38.300, 38.321, 36.331, 37.340, 38.304, 37.355, 38.305, 36.300, 38.314, 38.322, 38.323, 38.340 and others.

> 38.331 (RRC) accounts for the largest share of CRs. Use cr_documents.json at implementation time for exact counts. It has the greatest effect on search quality.

### 2.2 Work item distribution

> See the implementation data (cr_documents.json) for CR distribution by work item.

### 2.3 Token distribution

> CR change bodies are typically longer than Phase 7 TS sections, most of which are under 500 tokens. The original design expected more long CRs in RAN2 due to the large CRs for 38.331.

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
| CRs from other WGs | Outside the RAN2 scope |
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
| **Scope** | **RAN2 Rel-15 through Rel-19 CRs ([P8-V03])** |
| Target TSs | 38.331, 38.306, 38.300, 38.321, 36.331, 37.340 and others (see the full §2.1 list) |
| Target meetings | RAN2#100 to RAN2#132 |

### 1.2 User needs

| User | Main need | Example question |
| --- | --- | --- |
| **Standards engineer** | Understand how a CR changed a TS | "NR-DC 관련 38.331 변경 내용은?" (What changed in 38.331 for NR-DC?) |
| **HW/SW engineer** | Check why a feature was added and what changed | "conditional handover 절차가 왜 이렇게 정의됐는지?" (Why was conditional handover defined this way?) |
| **Strategy or planning** | Identify changes, work items and affected specifications | "V2X sidelink에서 어떤 TS가 변경됐나?" (Which TSs changed for V2X sidelink?) |
| **IP or patents** | Trace a section's change history and rationale | "38.331-5.3.5가 왜 변경됐는지 근거 찾아줘" (Find the rationale for changes to 38.331-5.3.5) |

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
| "conditional handover reconfiguration" | Return related 38.331 CR change text |
| "NR sidelink V2X resource allocation" | Return change text from related 38.331 and 38.321 CRs (5G_V2X_NRSL) |
| "MBS multicast session management" | Return change text from related 38.331 CRs (NR_MBS) |

### Scenario 2. Find changes grouped by work item

| Item | Description |
| --- | --- |
| **Description** | Find changes from CRs belonging to a given work item |
| **Users** | Strategy and planning, standards engineers |
| **Search method** | Vector search with a metadata filter (workItem) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "NR-DC 관련 RRC 변경" (NR-DC-related RRC changes) | workItem=NR_newRAT-Core | Return related NR-DC change text from the work item's CRs |
| "V2X sidelink 전체 변경 요약" (Summarize all V2X sidelink changes) | workItem=5G_V2X_NRSL-Core | Return the work item's CR change text for LLM summarization |
| "positioning 관련 변경" (Positioning changes) | workItem=NR_pos-Core | Return related positioning change text from the work item's CRs |

### Scenario 3. Search by TS and technical keyword

| Item | Description |
| --- | --- |
| **Description** | Search for CR change text by technical keyword within a specific TS |
| **Users** | Hardware and software engineers, standards engineers |
| **Search method** | Vector search with a metadata filter (specNumber) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "RRC connection reconfiguration" | specNumber=38.331 | Return related RRC reconfiguration change text from 38.331 CRs |
| "UE capability 변경" (UE capability changes) | specNumber=38.306 | Return related UE capability change text from 38.306 CRs |
| "MAC entity HARQ" | specNumber=38.321 | Return related HARQ change text from 38.321 CRs |

### Scenario 4. Search changes by CR category

| Item | Description |
| --- | --- |
| **Description** | Search changes by feature introduction (B) or correction (F) |
| **Users** | Strategy and planning, standards engineers |
| **Search method** | Vector search with a metadata filter (category) |
| **KG dependency** | None. Uses Qdrant metadata filters only. |

| Example query | Filter | Expected result |
| --- | --- | --- |
| "Rel-19에서 새로 도입된 conditional handover 기능" (New conditional handover features in Rel-19) | category=B | Return related conditional handover change text from category B CRs |
| "RRC 관련 오류 수정 내역" (RRC corrections) | category=F | Return related RRC change text from category F CRs |

> **Category distribution**: Category F (corrections) dominates in RAN2. Combining category with workItem or specNumber may be more useful than using a category-only filter.

### Scenario 5. Trace changes to a TS section back to CRs

| Item | Description |
| --- | --- |
| **Description** | Find why a TS section changed and which CR changed it |
| **Users** | IP and patent specialists, standards engineers |
| **Search method** | Metadata filter (clausesAffected) → vector search |
| **KG dependency** | Optional. Precision improves with the Phase-3 section hierarchy and Phase-4 modifiesSection and modifiedByCR. |

| Example query | Search path | Expected result |
| --- | --- | --- |
| "38.331-5.3.5가 왜 변경됐나?" (Why was 38.331-5.3.5 changed?) | Filter CRs whose clausesAffected includes 5.3.5. Return their reasons and change text | List of relevant CRs |
| "38.306-4.3 관련 변경 이력" (Change history for 38.306-4.3) | Filter CRs whose clausesAffected includes 4.3. Return change text | UE capability changes |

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
| "38.331-5.3.5의 현재 내용과 관련된 CR 변경 이력" (CR history related to the current text of 38.331-5.3.5) | Embed the TS section body, then search Phase 8 Qdrant for similar CR change text |

> Scenario 6 requires Phase-7 and Phase-8 to use the same embedding model and compatible vector spaces.

### Scenario 7. Use Reason and Summary to find why a change was made

| Item | Description |
| --- | --- |
| **Description** | Find the purpose and rationale of a change using Reason, Summary, and Consequences in the CR form header. Supports Phase-4 CQ1 on reasons for changes. |
| **Users** | All users |
| **Search method** | Vector search over Reason, Summary, and Consequences text |
| **KG dependency** | None |

| Example question | Expected result |
| --- | --- |
| "conditional handover를 도입한 이유" (Why was conditional handover introduced?) | Return relevant CR reasons and summaries |
| "NR sidelink에서 resource allocation이 변경된 배경" (Why did NR sidelink resource allocation change?) | Return reasons and summaries from V2X CRs |
| "에너지 절감을 위한 UE 동작 변경 목적" (Purpose of UE behavior changes for energy savings) | Return reasons and summaries from energy-saving CRs |

> Reason, Summary and Consequences are structured text extracted from the CR form header (Phase 4 CR.reasonForChange, CR.summaryOfChange and CR.consequencesIfNotApproved). Embedding them separately from the change body (Part 2) is intended to improve retrieval of change rationale. Step 3 defines their storage in the chunk design.
>
> **RAN2 cr_documents.json**: Coverage of reason, summary and consequences is high. See Phase 4 parsing results for exact figures. The design therefore expected good search quality for scenario 7.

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
| ASN.1 code text | ASN.1 structure definitions in 38.331 CRs | Include in search, recognizing the potential embedding noise |
| Equations | Linear equation text and its explanatory context | Include in place within the paragraph or table cell. Place deleted equations inside `[DEL]…[/DEL]` (§2.8.1). |

### Exclude

| Item | Reason | Notes |
| --- | --- | --- |
| Binary images and figures | Text extraction does not process binary content |  |
| CR form template text | Stock guidance on selecting a category, for example | Search noise |
| Change markers (such as “unchanged text omitted”) | Mark omitted unchanged text or the start and end of a change | No retrieval value. See §2.8.4 for detection rules |
| Sections without tracked changes | Standard text reproduced in CRs that contain tracked changes | See the note below |
| Change History table | History at the end of the CR form | Already parsed into metadata |
| CRs from other WGs | Outside the RAN2 scope | Possible future extension |
| Semantic search for cross-spec impacts | Phase 4 CQ2 uses KG queries | Store Other specs affected as metadata, rather than embedding it for semantic search |

> If a CR contains at least one revision mark (insertion, deletion, move, or formatting change), the Strategy C parser treats unmarked sections as context copied from the standard, not as changed text (`cr_revision_marks`). It retains every section in CRs with no marks. In marked CRs, it still retains the clauses listed in the cover sheet's Clauses affected field, their ancestors and descendants, and sections with manually underlined or struck-out text. It always retains text before the first heading. Strategies B and D are unchanged. Color and highlighting do not count: colors regularly appear in ASN.1 and references, and highlighting marks omissions. `unchangedSectionsOmitted` in `parse_stats.json` records omitted sections per CR (tdocNumber, specNumber, and section number). The chunk file's metadata field of the same name records the count.
>
> Evidence: `R2-2314072` repeats 102 sections of 38.322 and changes only section 3.1. In a random sample of 300 CRs for this WG, 150 contained change markings. For those CRs, 13,448 unmarked sections were removed and 1,513 retained. The removed sections included 6,085 with color, 61 with highlighting, 26 with underlining and 7 with strikethrough. Underlining and strikethrough can be manual change marks (`R2-2008286` section 5.5.3.3 has only underlined text), so a rule was added to retain them. After that rule, in a random sample of 62 CRs, 12 had 4,717 sections removed.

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

---

### 1.8 Relationship to Phase-6 retrieval scenarios

| Phase-6 scenario | Phase-8 counterpart | Notes |
| --- | --- | --- |
| 1. Technical keyword → TDoc | Scenario 1. Technical keyword → CR | Phase-8 focuses on CRs and uses CR-specific metadata |
| 2. Company and technology → TDoc | Scenarios 2 to 4. Metadata filter plus keyword | Phase-8 uses CR-specific filters such as workItem and category |
| 3. Resolution → TDoc | No direct counterpart | Resolution is outside Phase 8 |
| 4. Spec clause → TDoc | Scenario 5: trace from CR to TS section | Reverse direction |
| 5. Semantic search | Scenarios 1 and 7 |  |

> **Relationship to Phase 6**: Phase 6 offers general retrieval across all TDocs. Phase 8 specializes in CRs, using fields such as category, workItem and clausesAffected for narrower searches.

---

### 1.9 Design decisions

### 1.9.1 Store Reason, Summary, and Consequences

| Item | Description |
| --- | --- |
| **Decision** | Compare the three options and make the final choice in Step 3. |
| **Option A** | Separate chunk. Store Reason, Summary, and Consequences together in a dedicated chunk for Scenario 7. |
| **Option B** | Prepend the Reason, Summary, and Consequences text to each change body chunk. |
| **Option C** | Store them as Qdrant string metadata for filtering, without semantic search. |
| **Rationale** | Reason, Summary and Consequences average one to two sentences, so embedding them separately risks low information density. Their connection to the change body matters too. RAN2 coverage is 99.7% |

### 1.9.2 Handle change marking (ins/del)

| Item | Description |
| --- | --- |
| **Decision** | Extract both inserted and deleted text and make both searchable. |
| **Reading** | Read body and table cell paragraphs with `docx_text.chunk_text(deleted=MARK)`. Include text in `w:ins` directly. Keep text in `w:del` in its original position between `[DEL]…[/DEL]` markers, including any equations |
| **Deleted table rows** | If a row has a deletion mark (`w:trPr/w:del`), enclose all its cell text in one `[DEL]…[/DEL]` pair (`docx_text.table_rows(deleted=MARK)`). |
| **Titles** | Read section titles without deleted text or equations. If that gives an empty title, as in a completely deleted section, include the deleted text |
| **Rationale** | Deleted text helps answer questions about what a specification said previously. Extracting only insertions loses context about the transition. |
| **Metadata** | Do not add a per-block changeType (ins/del/unchanged) field. Delimit deleted text inside the chunk with `[DEL]…[/DEL]`. |

### 1.9.3 Include ASN.1

| Item | Description |
| --- | --- |
| **Decision** | Include ASN.1 code in search |
| **Rationale** | Many 38.331 CRs contain it (see Phase 7 §2.5 for the ASN.1 snapshot). ASN.1 defines RRC parameters, so it helps answer which IEs were added. Embeddings have limited code understanding, but excluding ASN.1 would lose more information |
| **Trade-off** | Potential embedding noise. Step 4 validates search quality for CRs with ASN.1 separately |

### 1.9.4 Mapping to the Phase 7 TS scope

| Item | Description |
| --- | --- |
| **Decision** | Most CRs map to a Phase 7 VDB TS, while some map outside that scope |
| **Rationale** | The Phase 7 VDB contains only the supported RAN2 set. For 36.xxx and 37.xxx, check individual TS entries in Phase 7, including 37.324 (SDAP). Distinguish clausesAffected search from cross-database search for CRs whose TS is outside Phase 7. See [P8-V02] for measured clausesAffected-to-sectionId coverage |

### 1.9.5 Priority of scenario 6 (cross-database search)

| Item | Description |
| --- | --- |
| **Decision** | Assign low priority |
| **Rationale** | This requires the same embedding model as Phase-7 and both Phase-7 and Phase-8 implementations. |
| **Trade-off** | Linking CRs and TS is a key use case. Scenario 5 makes a metadata-based link available first using clausesAffected. |

### 1.9.6 Use of cover sheets

| Item | Description |
| --- | --- |
| **Decision** | Use cover sheets as metadata only. Do not create separate chunks. |
| **Rationale** | A cover sheet lists CRs and supplements their metadata (RP number, work item, and approval meeting). It has no standalone search value. |

### 1.9.7 Division of responsibilities with Phase 4 CQs

| Item | Description |
| --- | --- |
| **Decision** | Identify which Phase 4 CQs Phase 8 complements through semantic search |
| **CQ1 (change rationale)** | Phase-8 Scenario 7 enables semantic search over reason, summary, and consequences, where the KG supported exact matching only. |
| **CQ2 (cross-spec)** | Outside Phase 8. Store Other specs affected as metadata and search the KG |
| **CQ3 (CR Pack)** | Outside Phase-8. Store cover sheet (CRPack) data as crPackId and tsgMeeting metadata. Search it with KG queries. |
| **CQ4 (link analysis)** | Partly supported by scenarios 5 and 6 |

---

## Step 2. Data sources

---

### 2.1 Input documents

| Item | Description |
| --- | --- |
| Scope | RAN2 CRs from Rel-15 through Rel-19 ([P8-V03]) |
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
├─────────────────────────────────────────┤
│  Part 2: Change body (TS text)               │
│  ┌─────────────────────────────────────┐ │
│  │ --- next change / unchanged ---     │ │
│  │ [Heading] 5.3.5 RRC reconfiguration │ │
│  │ Changed paragraphs (with revision marks)│ │
│  │ --- next change / unchanged ---     │ │
│  │ [Heading] 5.3.5.4 Reconfiguration   │ │
│  │ Changed paragraphs                      │ │
│  │ [ASN.1 block — 38.331 CRs only]   │ │
│  └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

---

### 2.3 CR form header fields

| Field | Data source | Example | Notes |
| --- | --- | --- | --- |
| TS number | Filename or cr_documents.json | 38.331 | spec field |
| CR number | Filename or cr_documents.json | CR1234 | cr_number field |
| TDoc number | Filename or cr_documents.json | R2-2401234 | tdoc_number field |
| Title | cr_documents.json or CRPack | "Conditional handover correction" (illustrative) | title field |
| Source | CRPack entries | Nokia, Samsung, Huawei | source field |
| Category | CRPack entries | F, A, B, D, C | category field |
| Work Item | CRPack entries | NR_newRAT-Core | work_item field |
| Reason for change | cr_documents.json | "Introduce CHO support" (illustrative) | JSON key: `reason_for_change` |
| Summary of change | cr_documents.json | "Add a clarification" (illustrative) | JSON key: `summary_of_change` |
| Clauses affected | cr_documents.json | "5.3.5, 5.3.5.4" | JSON key: `clauses_affected` |
| Consequences if not approved | cr_documents.json | "Different UE implementations could behave differently" (illustrative) | JSON key: `consequences_if_not_approved` |
| Release | Filename or CRPack | Rel-15 through Rel-19 | release field |

> **RAN2 metadata source**: RAN1 uses cr_extensions.jsonld, while RAN2 uses cr_documents.json as its sole source. It includes reason, summary, consequences and clauses, so the metadata can be used without parsing the DOCX.
>
> **CRPack entries**: `crpacks[].cr_entries[]` in cover_sheets.json gives spec, cr_number, category, work_item, source and other values. See [P4-V02] for the CRPack count.

---

### 2.4 Change body structure

### 2.4.1 Heading structure

| Item | Value |
| --- | --- |
| Heading style | Heading4 is most common (without a space) |
| Presence of headings | Measure during implementation |

> **RAN2 headings**: Resolve paragraph styleId from `word/styles.xml` to the style name and outline level. Match the name with HEADING_LEVEL_MAP (`Heading 1` through `Heading 7`, `Heading1` through `Heading9` without spaces, and annex styles `Heading 8` and `Heading 9`). Fall back to the outline level when the name is not in the map. See the notes in [CR parsing](../step1_cr_parsing.md) for headings previously missed by direct styleId matching and the measured results.

### 2.4.2 ASN.1 blocks

| Item | Value |
| --- | --- |
| CRs with ASN.1 | Some 38.331 CRs (estimated) |
| ASN.1 patterns | `::=`, `SEQUENCE`, `ENUMERATED`, `CHOICE`, `BIT STRING` |
| Placement | In the change body between TS headings |

> ASN.1 defines RRC Information Element (IE) structures. 38.331 has the most CRs, so ASN.1 represents a meaningful share of all CRs.

---

### 2.5 CR distribution by TS

> Check cr_documents.json parser output for counts by TS during implementation.
> Leading TSs in descending order by CR count. See implementation results for counts.

| TS | Note |
| --- | --- |
| 38.331 | RRC protocol, highest CR count, includes ASN.1 |
| 38.306 | UE capability |
| 38.300 | Overall architecture |
| 38.321 | MAC |
| 36.331 | LTE RRC |
| 37.340 | NR multi-connectivity |
| 38.304 | Idle mode |
| 37.355 | LPP |
| 38.305 | NG-RAN positioning |
| 36.300 | LTE architecture |

> 38.331 has the largest share. See parser results for concentration and exact proportions.

---

### 2.6 Release distribution (values)

Release values are Rel-15, Rel-16, Rel-17, Rel-18 and Rel-19. Check cr_documents.json during implementation for each release's count and share.

---

### 2.7 Work item distribution (values)

Common work items include NR_newRAT-Core, 5G_V2X_NRSL-Core, TEI16, NR_pos-Core and TEI17. See parser results for counts by work item.

---

### 2.8 Handle special elements

| Element | Vector database handling |
| --- | --- |
| **Equations (OMML and equation objects)** | Convert to linear notation and include in place. Put deleted equations in `[DEL]…[/DEL]` (§2.8.1). |
| **Images** | Exclude binary content. |
| **Tables in the body** | Extract cell text and include it in the corresponding chunk. |
| **CR form tables** | Parse separately into metadata from Part 1. |
| **ASN.1 code** | Extract as text and include in the corresponding chunk. May add embedding noise |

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
| **Evidence** | Identifiers with subscripts or superscripts that appear only in equations would be absent from every chunk if equations were dropped. Sort the paths of 6,056 CR files returned by `collect_cr_files` and measure every twentieth file, a sample of 300. Of these, 28 contain equations. Of 362 undeleted equations (316 OMML and 46 embedded objects), 218 contain identifiers with subscripts or superscripts. Of these, 185 contain at least one identifier absent from non-equation text in that document (body, tables, footnotes and endnotes). Of 124 identifiers counted per document, 94 (75.8%) appear only in equations. `38331_CR4667r4_(Rel-18)_R2-2406124.docx` has 26 equations and 8 of its 11 identifiers appear only in equations. The sample had no equations inside tracked deletions. Excluding equations would stop queries for those identifiers from finding chunks with their definitions or calculations |
| **Measurement** | An identifier counted as appearing outside equations if its characters occurred as a substring after removing whitespace, or if its linear representation occurred as written. This gives a conservative count of equation-only identifiers. The scan covered the full documents, including equations in CR Form tables and outside the change body |
| **Storage** | Equation text appears only in chunk bodies. No separate equation file is written. |

### 2.8.2 Process tables

| Item | Handling |
| --- | --- |
| CR form table | Parse in Part 1 to extract metadata |
| Body table | Extract cell text into the section chunk |

### 2.8.3 ASN.1 processing

| Handling | Description |
| --- | --- |
| ASN.1 text | Extract as ordinary text and preserve indentation and structure |
| IE names | Names such as the one in `RRCReconfiguration ::=` are useful for retrieval |
| Syntax keywords | `SEQUENCE`, `ENUMERATED` and `OPTIONAL` add noise, but retain them alongside IE names |
| Step 4 validation | Validate retrieval for CRs with ASN.1 using separate tests |

### 2.8.4 Change marker paragraphs

| Item | Description |
| --- | --- |
| **Decision** | Exclude markers indicating the start, end, or omission of changed material, such as “<End of modified section 1>” or “<< Unchanged sections omitted >>”, from change body chunks. Apply the same `_is_change_marker` rule to paragraphs, text boxes anchored to paragraphs, and table rows. |
| **Rules** | Use the RAN1 Phase 8 rules, including dashes, word matches, associated words, joined forms, clause numbers, `omit`, forms retained as body text, and rows. See [RAN1 CR design specification](../../../RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md) §2.7 |

---

### 2.9 Preliminary chunking strategy classification

The analysis distinguishes four chunking strategies for CRs, shared with RAN1.

| Strategy | Criteria | Typical CR |
| --- | --- | --- |
| **A. Header only** | Very short body | Very small CR |
| **B. One chunk** | Regular body | Small CR |
| **C. Split by section** | Multiple headings | Medium or large CR with section headings |
| **D. Token-based split** | Few or no headings and a large body | Large CR without headings |

> Measure each strategy's count during implementation. The design expected a higher share for strategy C because 38.331 accounts for many large RAN2 CRs.
>
> Step 3 designs the chunk size, overlap, and metadata for each strategy.

---

### 2.10 Phase 4 ontology mapping

| Phase 4 property | Phase 8 data source | Handling |
| --- | --- | --- |
| reasonForChange (DP) | cr_documents.json reason | Searchable text |
| summaryOfChange (DP) | cr_documents.json summary | Searchable text |
| consequencesIfNotApproved (DP) | cr_documents.json consequences | Searchable text |
| modifiesSection (OP) | clausesAffected → sectionId | Qdrant metadata array |
| belongsToCRPack (OP) | Cover sheet → CRPack | Qdrant metadata |
| affectsCoreSpec (OP) | "Other specs affected" | Stored metadata, not searchable text |

---

### 2.11 CR document characteristics by TS

| TS | Key characteristics | Chunking considerations |
| --- | --- | --- |
| **38.331** | RRC protocol, includes ASN.1 and many large CRs | Mainly section splits, with ASN.1 block handling |
| **38.306** | UE capability | Mostly single chunks or small sections |
| **38.300** | Overall architecture | Mainly descriptions of structure |
| **38.321** | MAC | Changes to procedures and timers |
| **36.331** | LTE RRC, specSeries=36 | LTE-only filtering |
| **37.340** | NR multi-connectivity | NR-DC changes |
| **38.304** | Idle mode | Cell selection and reselection |
| **Other** | 37.355, 38.305, 36.300 and others | Mostly single chunks |

> See cr_documents.json for CR counts by TS during implementation, as in §2.5.

---

### 2.12 Compare document structure with Phase-7

| Item | Phase-7 (TS) | Phase-8 (CR) | Reason for difference |
| --- | --- | --- | --- |
| Document count | TS set (see §2.1 list) | [P8-V03] | Individual CRs target particular features |
| Complete headings | 100% (all sections) | To be measured | A CR is an extract, so headings can be incomplete |
| Special elements | Equations and tables | Equations, tables and ASN.1 | ASN.1 is specific to RAN2 in this comparison |
| Change marking | None | Includes ins and del | CR-specific |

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
> - Option A offers enough header information to embed on its own because the text exceeds the minimum size.

### 3.1.2 Differences from Phase 7

| Item | Phase 7 (TS) | Phase 8 (CR) |
| --- | --- | --- |
| Chunk unit | One section per chunk (fixed) | **Four strategies** (A/B/C/D) |
| Header chunk | None | One per CR (Reason, Summary, and Consequences) |
| Split targets | Extra-large 10K+ sections only | Heading-based and token-based splitting |
| ASN.1 | None | Included in 38.331 CRs |

---

### 3.2 Four chunking strategies

### Strategy A: Header only (body < 100 tok)

| Item | Description |
| --- | --- |
| Target | Body under 100 tokens |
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
| Split boundary | Heading levels resolved from style name and outline level (§2.4.1) |
| Oversized sections | Split further at paragraph boundaries if a section exceeds the maximum chunk size |
| Rationale | Same approach as Phase-7. A heading marks a meaningful unit. |

### Strategy D. Split by tokens (large body with no headings or few headings)

| Item | Description |
| --- | --- |
| Inputs | Large body and no headings or few headings (see implementation settings for thresholds) |
| Chunks | **One header chunk** plus **N body chunks split by tokens** |
| Split boundary | Paragraphs (`split_by_tokens`). Change marker paragraphs are removed and do not mark split boundaries (§2.8.4) |
| Piece size | (See implementation settings) |
| Overlap | (See implementation settings) |
| Rationale | Without headings, the parser cannot split by section. |

---

### 3.3 Chunk size limits

| Item | Value | Applies to | Notes |
| --- | --- | --- | --- |
| **Small-section merge threshold** | (See implementation settings) | Strategy C body sections | Merge chunks below the threshold with neighbors. An isolated chunk may remain |
| **Maximum chunk size** | (See implementation settings) | Body chunks | Target size. Split above it. |
| **Header chunk** | Measured | One per CR | Normally one chunk. If it exceeds 6,500 tokens, split using the HARD_MAX row |
| **Overlap** | (See implementation settings) | Between split chunks | Maintains context for extra splits in Strategy C and splits in Strategy D. `split_by_tokens` keeps adding text, even if the next paragraph goes past the target, when the amount of new text excluding the carried overlap is below `MIN_CHUNK_TOKENS`. |
| **HARD_MAX (absolute limit)** | [P8-V04] tokens | All chunks | Apply separately to header and body lists for each CR (TDoc) with `_harden_keep_prefix`. When all chunks already fit, keep the shared `enforce_hard_max` result. For oversized chunks, remove the initial CR prefix (header `[CR x for spec]`, body `[CR x …]`). Use the shared splitter with a limit reduced by the prefix token count, forcing a row or character split if one paragraph exceeds it. Restore the prefix to each piece. Append `-NNN` to the parent ID using the next free number if an ID collides. Reassign chunkIndex and totalChunks for the whole list. For Strategy D, rewrite `Part i/N` to reflect final body chunk position and count. When restoring the prefix takes a piece over the limit, reduce the split size by the excess and split again. |
| **EMBEDDING_MODEL** | [P8-V05] | - | Model limit: 8,192 tokens. Verify it when changing the chunker |

---

### 3.4 Metadata schema

### 3.4.1 Shared metadata (all chunks)

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **chunkId** | String | Unique chunk ID | "R2-2401234-body-003" | Query and update |
| **tdocNumber** | String | TDoc number (**KG join key**) | "R2-2401234" | KG link (Phase 1) |
| **chunkType** | String | Chunk type | "header" / "body" | Separate Scenario 7 from Scenarios 1 to 6 |
| **specNumber** | String | Target TS number | "38.331" | Filter (scenario 3) |
| **crNumber** | String | CR number | "CR1234" | Identifier |
| **category** | String | CR category | "F" / "B" | Filter (scenario 4) |
| **workItem** | String | Work item | "NR_newRAT-Core" | Filter (scenario 2) |
| **meeting** | String | Meeting | "RAN2#120" | Filter |
| **source** | String | Submitting company | "Samsung" | Filter |

### 3.4.2 Additional metadata for body chunks

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **clausesAffected** | String[] | List of changed sections | ["5.3.5", "5.3.5.4"] | Filter (scenario 5). Phase 4 modifiesSection |
| **sectionIds** | String[] | Phase 7 sectionId format | ["38.331-5.3.5"] | Phase 7 join key |
| **chunkSectionId** | String | Section containing the chunk (strategy C) | "38.331-5.3.5" | Section identifier |
| **chunkIndex** | Integer | Position after splitting (0-based) | 0, 1, 2 | Restore order |
| **totalChunks** | Integer | Number of body chunks for the CR | 5 | Context |
| **strategy** | String | Chunking strategy used | "A" / "B" / "C" / "D" | Debugging and analysis |

### 3.4.3 Additional metadata for header chunks

| Field | Type | Description | Example | Purpose |
| --- | --- | --- | --- | --- |
| **title** | String | CR title | "Conditional handover correction" (illustrative) | Result display |
| **bodySnippet** | String | First 200 characters of the body (all of it for strategy A) | "Illustrative protocol text" | Preview |
| **crPackId** | String | RP number on the cover sheet | "RP-241234" | Phase 4 CRPack link |
| **tsgMeeting** | String | TSG meeting (cover sheet) | "RAN#106" | Phase 4 CRPack.tsgMeeting |
| **clausesAffected** | String[] | List of changed sections | ["5.3.5", "5.3.5.4"] | Phase 4 modifiesSection; supports scenario 5 |
| **sectionIds** | String[] | Phase 7 sectionId format | ["38.331-5.3.5"] | Phase 7 join key; supports scenario 6 |

---

### 3.5 Chunk ID rules

| Chunk type | Pattern | Example |
| --- | --- | --- |
| Header chunk | `{tdocNumber}-header` | "R2-2401234-header" |
| Body chunk (single) | `{tdocNumber}-body-000` | "R2-2401234-body-000" |
| Body chunk (split) | `{tdocNumber}-body-{NNN}` | "R2-2401234-body-003" |

---

### 3.6 Header chunk format

Text template for embedding a header chunk:

```
[CR {crNumber} for {specNumber}]
Reason for change: {reasonForChange}
Summary of change: {summaryOfChange}
Consequences if not approved: {consequencesIfNotApproved}
Change text: {change body}          (Strategy A only)
```

> Including labels such as "Reason for change:" in the text helps queries about the reason match relevant chunks.
> Only Strategy A adds a `Change text:` line. Removing marker paragraphs such as `<End of modified section>` from the token count can move a short CR from strategy B to A. Embedding the header alone would then make its changes unsearchable. For example, the CSI-RS/SSB beam correspondence statement in RAN4 R4-1913520 is in the body only. With fewer than 100 tokens, the body does not drown out Reason and Summary.

---

### 3.7 Body chunk format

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

### Strategy D (split by tokens)

```
[CR {crNumber} | {specNumber} | Part {chunkIndex+1}/{totalChunks}]
{change text for this token range}
```

---

### 3.8 Qdrant collection design

| Item | Value | Notes |
| --- | --- | --- |
| Collection name | WG CR Chunk VDB | Separate from Phase 7 TS Section collection (name in Appendix A) |
| Vector dimensions | Determined by the embedding model | Use the same model as Phase-7 for Scenario 6 cross-database search |
| Distance function | Cosine | Default for semantic similarity |
| Index point count | [P8-V01] | Measured |
| Payload indexes | chunkType, specNumber, category, workItem, meeting, clausesAffected | For filtering |

---

### 3.9 KG link design

| Connection | Phase-8 Qdrant | → | KG or other vector database | Key |
| --- | --- | --- | --- | --- |
| CR → Phase-1 TDoc | tdocNumber | → | Neo4j CR node | tdocNumber |
| CR → Phase-7 TS Section | sectionIds[] | → | Qdrant WG TS Section VDB | sectionId |
| CR → Phase-4 CRPack | crPackId | → | Neo4j CRPack node | crPackId |
| CR → Phase-4 Section | clausesAffected[] | → | Neo4j Section node | sectionId (modifiesSection) |

---

### 3.10 Output files

The CR chunk parser (`01_parse_cr_chunks.py`) writes two files to the WG directory. It writes no subdirectory for each CR and no separate header chunk file. Use `chunkType` to distinguish header chunks from body chunks.

```
vectordb/parsed/cr/RAN2/
├── ran2_cr_chunks.json      # All chunks and metadata (input for vector database loading)
└── parse_stats.json          # Parsing statistics
```

Cover sheet metadata is an input here, not an output. Read Phase 4's `ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cover_sheets.json` and `cr_documents.json` and attach their data to the chunk metadata.

---

### 3.11 Chunk examples

### Header chunk example (synthetic)

```json
{
  "chunkId": "R2-2401234-header",
  "chunkType": "header",
  "tdocNumber": "R2-2401234",
  "specNumber": "38.331",
  "crNumber": "CR1234",
  "category": "F",
  "workItem": "NR_newRAT-Core",
  "meeting": "RAN2#120",
  "source": "Nokia",
  "title": "Conditional handover correction",
  "crPackId": "RP-241234",
  "clausesAffected": ["5.3.5", "5.3.5.4"],
  "sectionIds": ["38.331-5.3.5", "38.331-5.3.5.4"],
  "bodySnippet": "<illustrative protocol text>",
  "text": "[CR CR1234 for 38.331]\nReason for change: <illustrative rationale>\nSummary of change: <illustrative summary>\nConsequences if not approved: <illustrative consequence>"
}
```

### Body chunk example (synthetic, strategy C: split by section)

```json
{
  "chunkId": "R2-2401234-body-002",
  "chunkType": "body",
  "tdocNumber": "R2-2401234",
  "specNumber": "38.331",
  "crNumber": "CR1234",
  "category": "F",
  "workItem": "NR_newRAT-Core",
  "meeting": "RAN2#120",
  "source": "Nokia",
  "clausesAffected": ["5.3.5", "5.3.5.4"],
  "sectionIds": ["38.331-5.3.5", "38.331-5.3.5.4"],
  "chunkSectionId": "38.331-5.3.5.4",
  "chunkIndex": 2,
  "totalChunks": 5,
  "strategy": "C",
  "text": "[CR CR1234 | 38.331 | Section 5.3.5.4]\n<illustrative section change text>"
}
```

---

### 3.12 Design decisions

### 3.12.1 Separate header and body chunks

| Item | Description |
| --- | --- |
| **Decision** | Put Reason, Summary, and Consequences in a separate header chunk. |
| **Rationale** | (1) Scenario 7 searches change rationale, while scenarios 1–6 search change details. (2) The header is long enough to embed independently. (3) A chunkType filter separates the two parts at search time |
| **Phase-4 counterpart** | Dedicated retrieval path for CQ1 on the reason for change |

### 3.12.2 Single collection

| Item | Description |
| --- | --- |
| **Decision** | Store header and body chunks in a single collection (WG CR Chunk VDB) |
| **Rationale** | chunkType distinguishes header and body chunks. Separate collections would complicate management |

### 3.12.3 ASN.1 within chunks

| Item | Description |
| --- | --- |
| **Decision** | Include ASN.1 in the corresponding section chunk like any other text |
| **Rationale** | Extracting ASN.1 blocks separately would separate IE names from their context. Keeping both supports searches for which IEs were added |
| **Trade-off** | Long ASN.1 blocks make chunks larger. The split logic in strategies C and D handles them |

### 3.12.4 Chunk overlap

| Item | Description |
| --- | --- |
| **Decision** | Overlap parts when splitting, using a larger overlap than Phase 7 |
| **Rationale** | CR change text is continuous within a TS section and depends on surrounding coverage. Increase overlap to preserve context at split boundaries. |

### 3.12.5 Store clausesAffected as an array

| Item | Description |
| --- | --- |
| **Decision** | Store clausesAffected as an array of strings and use Qdrant's match_any filter. |
| **Rationale** | One CR can affect multiple clauses. Scenario 5 must be able to filter CRs that include a specific clause. |
| **Phase 4 counterpart** | Vector database representation of the modifiesSection object property |

---

### 3.13 Chunk counts (design estimates and measurements)

The original design estimated the share of each of the four strategies. See Appendix A [P8-V01] for observed shares and CR counts.

> **Why the estimates differ from measurements**: RAN2 had fewer small CRs and more large CRs with few or no headings than expected, so strategy D token splitting was much more common, especially for running CRs. Use measured shares. The estimates explain the original design.

---

## Step 4. Validation

---

### 4.1 Validation objective

| Item | Description |
| --- | --- |
| Objective | Check that the seven search scenarios from Step 1 work |
| Method | Define test cases and success criteria by scenario |
| Scope | All CRs, with no separate proof-of-concept subset |
| Special checks | Validate separate header and body chunks, and CRs containing ASN.1 |

---

### 4.2 Success criteria

| Metric | Description | Criterion | Notes |
| --- | --- | --- | --- |
| **Metadata accuracy** | Correctness of tdocNumber, specNumber, workItem, and other returned metadata | 100% | Required |
| **KG join accuracy** | Whether tdocNumber joins a chunk to a Neo4j CR node | 100% | Required |
| **chunkType split** | Whether filtering separately for header and body chunks works | 100% | Essential to Scenario 7 |
| **Chunking strategy accuracy** | Whether all four strategies split as specified in Step 3 | 100% | Implementation check |

---

### 4.3 Test cases

### Scenario 1. Search CR changes by technical keyword (vector search alone)

| # | Test query | Expected CR | Success criterion |
| --- | --- | --- | --- |
| 1-1 | "conditional handover reconfiguration" | Body chunks of related 38.331 CRs | Recall@10 |
| 1-2 | "NR sidelink V2X resource allocation" | Body chunks of related 38.331 or 38.321 V2X CRs | Recall@10 |
| 1-3 | "MBS multicast session management" | Body chunks of related 38.331 NR_MBS CRs | Recall@10 |
| 1-4 | "NR-DC bearer configuration" | Body chunks of related 37.340 NR-DC CRs | Recall@10 |
| 1-5 | "positioning measurement reporting" | Body chunks of related 38.305 or 37.355 positioning CRs | Recall@10 |
| 1-6 | "UE capability enquiry procedure" | Body chunks of related 38.306 CRs | Recall@10 |

### Scenario 2. Find changes grouped by work item (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "RRC 변경" (RRC changes) | workItem=NR_newRAT-Core | RRC-related body chunks of the work item's CRs | Recall@5 |
| 2-2 | "sidelink 전체 변경 요약" (Summarize all sidelink changes) | workItem=5G_V2X_NRSL-Core | Return all CR body chunks for the work item | 100% coverage |
| 2-3 | "positioning 관련 변경" (Positioning changes) | workItem=NR_pos-Core | Positioning-related body chunks of the work item's CRs | Recall@5 |

### Scenario 3. Search by TS and technical keyword (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 3-1 | "RRC connection reconfiguration" | specNumber=38.331 | Relevant 38.331 CRs | Recall@5 |
| 3-2 | "UE capability" | specNumber=38.306 | Relevant 38.306 CRs | Recall@5 |
| 3-3 | "MAC HARQ process" | specNumber=38.321 | Relevant 38.321 CRs | Recall@5 |

### Scenario 4. Search changes by category (vector search and metadata filters)

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 4-1 | "conditional handover 새 기능" (New conditional handover features) | category=B | Category B CRs for CHO | Recall@5 |
| 4-2 | "RRC 오류 수정" (RRC corrections) | category=F | Category F CRs for RRC | Recall@5 |
| 4-3 | "V2X 기능 도입" (V2X feature introduction) | category=B, workItem=5G_V2X_NRSL-Core | Check the combined filter | Recall@5 |

### Scenario 5. Trace changes to a TS section back to CRs (metadata filter → vector search)

| # | Test question | Retrieval path | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 5-1 | "38.331-5.3.5가 왜 변경됐나?" (Why was 38.331-5.3.5 changed?) | Filter CRs with 5.3.5 in clausesAffected and get the reason and body text | Return a list of relevant CRs | Recall@10 |
| 5-2 | "38.306-4.3 관련 변경 이력" (Change history for 38.306-4.3) | Filter CRs with 4.3 in clausesAffected and get the change body | UE capability CRs | Recall@10 |

### Scenario 6. Semantic search across CR and TS databases

> Depends on Phase 7 Qdrant (WG TS Section VDB) and the same embedding model.

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| 6-1 | Embed the CR change body and search Phase 7 ran2_ts_sections for similar TS sections | Return related TS sections | Recall@10 |
| 6-2 | Embed the Phase 7 TS section body and search Phase 8 ran2_cr_chunks for similar CR changes | Return related CRs | Recall@10 |

### Scenario 7. Search Reasons, Summaries, and Consequences for a change's rationale (header vectors)

| # | Test query | Expected CR | Success criterion |
| --- | --- | --- | --- |
| 7-1 | "conditional handover를 도입한 이유" (Why was conditional handover introduced?) | Header chunks of CHO CRs | Recall@5 |
| 7-2 | "NR sidelink resource allocation이 변경된 배경" (Why did NR sidelink resource allocation change?) | Header chunks of V2X CRs | Recall@5 |
| 7-3 | "positioning measurement 정확도를 높이기 위한 변경 목적" (Why were changes made to improve positioning measurement accuracy?) | Header chunks of positioning CRs | Recall@5 |

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | specNumber="38.331" | "RRC" | Return 38.331 chunks only | 100% filter accuracy |
| F-2 | workItem="NR_newRAT-Core" | "handover" | Return only CR chunks from this work item | 100% filter accuracy |
| F-3 | category="F" | "correction" | Return only Category F chunks | 100% filter accuracy |
| F-4 | chunkType="header" | "reason" | Return header chunks only | 100% filter accuracy |
| F-5 | chunkType="body" | "RRC reconfiguration" | Return body chunks only | 100% filter accuracy |

---

### 4.5 Edge-case tests

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Nonexistent keyword "xyzabc123" | Empty result or very low similarity | Similarity < 0.3 |
| E-2 | Very generic keyword "the UE shall" | Many chunks (noise) | Check the noise level |
| E-3 | ASN.1 IE name query "RRCReconfiguration SEQUENCE" | Return relevant 38.331 CRs | Recall@10 |
| E-4 | Search chunks split by strategy D | Check the relevant chunkIndex | Recall@10 |
| E-5 | Korean query "conditional handover 관련 변경" (Conditional handover changes) | Return CHO-related CRs | Recall@10 |
| E-6 | Combined filter: category=B + specNumber=38.331 | Return only matching CRs | 100% filter accuracy |

---

### 4.6 Validate the two-part chunk structure

| # | Test | Comparison | Success criterion |
| --- | --- | --- | --- |
| H-1 | "conditional handover 도입 이유" (Reason for introducing conditional handover), header versus body | Higher similarity for the header | header > body |
| H-2 | "RRC reconfiguration procedure", header versus body | Higher similarity for the body | body > header |
| H-3 | "V2X 변경 이유" (Reason for V2X changes), header only | Check reason and summary matches | Recall@5 |
| H-4 | "V2X sidelink 변경 내용" (V2X sidelink changes), body only | Check matching change text | Recall@5 |

---

### 4.7 Validate each splitting strategy

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| S-1 | Strategy A: header chunks only, no body chunks | Corresponding number of header chunks | 100% |
| S-2 | Strategy B: one header and one body chunk per CR = two chunks | Exact count | 100% |
| S-3 | Strategy C: each CR's body chunk count matches its heading-derived section count | Section splits match | 95% |
| S-4 | Strategy D: each CR's chunk count is approximately body_tokens divided by target size | Token-based splits match | 90% |
| S-5 | Total chunk count = [P8-V01] | Header and body | ±10% |

---

### 4.8 Validation procedure

```
[Stage 1] Basic semantic search (Phase-8 alone)
- Test scenarios 1, 2, 3, 4, 5, and 7
- Metadata filter tests (F-1–F-5)
- Check the header and body split (H-1 to H-4)
- Edge case tests (E-1–E-6)
- Splitting strategy checks (S-1–S-5)
│
▼
[Stage 2] KG join integrity (requires Phase-1 and Phase-4 KG)
- Confirm the tdocNumber → Neo4j CR link.
- Confirm sectionIds exist in Phase 7 ran2_ts_sections.
- Confirm crPackId exists as a Neo4j CRPack node.
│
▼
[Stage 3] Cross-database search (requires Phase-7 Qdrant)
- Test Scenario 6
│
▼
[Stage 4] LLM answer quality
│
▼
[Stage 5] Evaluate results and write the report
```

---

### 4.9 Test case summary

For test lists, see §4.3 (scenarios 1–7), §4.4 (F), §4.5 (E), §4.6 (H) and §4.7 (S).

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
| S. Splits by strategy | None | None | 1 |

> See §4.3–§4.7 for individual test counts.
> - Stage 1 (Phase 8 only) can run first.
> - Stage 2 (KG integration) requires Phase 1 and 4 Neo4j.
> - Stage 3 (Phase 7 Qdrant) requires the Phase 7 vector database.

---

### 4.10 KG link integrity checks

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| K-1 | tdocNumber → Neo4j CR node | Every chunk's tdocNumber exists in Neo4j | 100% |
| K-2 | crPackId → Neo4j CRPack node | crPackId exists as a Neo4j CRPack node | 100% |
| K-3 | sectionIds → Phase 7 WG TS Section VDB | sectionIds exist in the Phase 7 vector database. Check TS eligibility against the supported list, including 37.324 | 100% of mappable IDs |

---

### 4.11 LLM answer validation

### 4.11.1 Tests by persona

| ID | Persona | Scenario | Question | Expected source CR |
| --- | --- | --- | --- | --- |
| LLM-001 | HW/SW | 1 | "conditional handover 절차가 어떻게 변경됐나?" (How did the conditional handover procedure change?) | 38.331 CHO CRs |
| LLM-002 | Standards | 7 | "V2X sidelink resource allocation이 변경된 이유는?" (Why did V2X sidelink resource allocation change?) | Headers of 5G_V2X_NRSL CRs |
| LLM-003 | IP or patents | 5 | "38.331-5.3.5가 왜 변경됐는지 근거를 찾아줘" (Find the rationale for changes to 38.331-5.3.5) | CRs with 5.3.5 in clausesAffected |
| LLM-004 | Strategy or planning | 2 | "NR positioning에서 어떤 변경이 있었는지 요약해줘" (Summarize the changes to NR positioning) | NR_pos-Core CRs |
| LLM-005 | HW/SW | 1 | "ASN.1에서 RRCReconfiguration IE가 어떻게 변경됐나?" (How did the RRCReconfiguration ASN.1 IE change?) | 38.331 CRs with ASN.1 |

### 4.11.2 Evaluation criteria

| Criterion | Description | Importance |
| --- | --- | --- |
| **Accuracy** | Matches the key points of the reference answer | Required |
| **Completeness** | Covers all major changes | Required |
| **Source citations** | Cites the correct tdocNumber or crNumber | Required |
| **Groundedness** | Includes only claims supported by CR change text | Required |

---

### 4.12 Validation report format

```
=== Phase 8 CR Vector DB validation results (RAN2) ===

[Summary]
- Total test cases: see lists in §4.3–§4.7 (LLM answers are separate in §4.11)
- Passed: X cases (X%)
- Failed: X cases (X%)

[Results by scenario]
See the category summary in §4.9 for test counts by scenario.
| Scenario                        | Passed | Failed | Pass rate |
|------------------------|------|------|--------|
| 1. Technical keywords → CR      | ?      | ?      | ?%        |
| ...                    |      |      |        |

[Failed case details]
(Explain why each case failed.)

[Suggested improvements]
(Suggest changes to chunking, the embedding model, metadata, or related steps.)
```

---

### 4.13 Design decisions

### 4.13.1 Add ASN.1 validation (test E-3)

| Item | Description |
| --- | --- |
| **Decision** | Validate ASN.1 IE-name search separately as an edge case |
| **Rationale** | This test is specific to RAN2, not RAN1. It checks how well embeddings handle programming language syntax |

### 4.13.2 Validate splitting by strategy (S category)

| Item | Description |
| --- | --- |
| **Decision** | Validate results from the four splitting strategies (A/B/C/D) as category S. |
| **Rationale** | Phase 8 combines four strategies, a hard chunk limit and marker-based splitting. Test the implementation of this logic separately |

---

## Appendix A: Baseline measurements (Phase-8)

> Maintain the design's reference values in this table.
Update only this table when the values change.
>
> **Note**: Record measurements only after implementation. Skip placeholder tables filled entirely with "not measured."

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P8-V01 | Total chunks (header and body) | 213,394 | Measured Qdrant ran2_cr_chunks points_count (5,680 header and 207,714 body). The latest parse on disk at the time had 213,397 (5,680 header and 207,717 body) and had not yet been loaded. Former space: 193,912 (4,864 header and 189,048 body). Counts use unique chunkId after DOCX deduplication (Lesson 24) |
| P8-V02 | clausesAffected mappings | 5,608/5,663 CRs (99.0%), 2,795 unique sectionIds | Measured in Qdrant from header chunks. Earlier parse: 4,804/4,864 CRs, 2,616 sectionIds |
| P8-V03 | CR DOCX inputs | 8,326 DOCX → 5,721 unique CR files (deduplicated by tdocNumber) → 5,663 parsed CRs | The 2,605 duplicate DOCX files came from 3GPP CRPack redistribution. See README for 58 parse failures. Earlier parse: 7,479 → 4,864 |
| P8-V04 | HARD_MAX (absolute limit) | 6,500 tokens | Before saving, `01_parse_cr_chunks.py` calls `_harden_keep_prefix` separately on header and body lists for each CR (TDoc). For oversized chunks, remove the initial CR prefix, split with shared `enforce_hard_max` (forcing row or character splits on oversized paragraphs), and restore the prefix to each part. See the HARD_MAX row in §3.3. No saved chunk exceeded the cap (max tokenCount 6,491). Recorded measurement: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P8-V05 | EMBEDDING_MODEL | `BAAI/bge-m3` | Adopted. Maximum 8,192 tokens. |
