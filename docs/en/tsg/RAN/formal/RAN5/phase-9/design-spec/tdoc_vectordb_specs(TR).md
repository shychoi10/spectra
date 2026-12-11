# RAN5 Phase 9: TR section vector database design and measurements

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-9/design-spec/tdoc_vectordb_specs(TR).md)

## Current operation and design baseline

Chunks split from a TR section share the same `trSectionId` (`sectionId`). Check point uniqueness with `chunkId`, which includes a chunk index, and count section entities by distinct `trSectionId`.

The design record and baseline measurements in Appendix A remain as recorded.

See the [operational overview](../README.md) for the latest-version and per-release measurements on record and [Step 3](../step3_validation.md) for what was checked. All 411 files match the 411 latest-version Qdrant points by ID, text, and payload. So do the 127 planned release points and 127 stored release points. The baseline was kept unchanged.

The design and rollout record below describes an earlier implementation. Today's parser enforces the encoder token limit per section in `generate_chunks` (see the [parser steps](../step1_tr_parsing.md)). The 29,572-token outlier, automatic truncation, 379 points, and 6 PASS describe earlier runs. The recorded local run returned 5 PASS and 1 PARTIAL.

---

## Original design record

## Step 0: Background

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase 5 | TR metadata (`trNumber`, `trTitle`, `trVersion`, `trStatus`, `scope`, `conclusions`) and TRImpact | Does not search TR section text |
| Phase 7 | Semantic search of TS section text (38.5xx) | Does not search TR research content |
| **Phase 9** | **TR section text (38.903, 38.905, 38.918)** | — |

### 0.2 What this phase adds

| Available before Phase 9 | Added in Phase 9 |
| --- | --- |
| Look up TR scope and conclusions metadata (Phase 5) | Search the technical content of TR sections |
| Follow TR-to-TS impact relationships (Phase 5 `IMPACTS_SPEC`) | Find the TR section that supports an impact relationship |
| Explore test case structure (Phase 3) | Find TR sections that describe how measurement uncertainty and test tolerance were derived |

### 0.3 Architecture

```
┌─────────────────────────────────────────────┐
│                User question                │
└─────────────────────────────────────────────┘
                       │
         ┌─────────────┴──────────────┐
         ▼                            ▼
┌─────────────────┐         ┌──────────────────┐
│ Neo4j Phase 5   │         │ Qdrant Phase 9   │
│ TR metadata     │         │ TR section text  │
│ Bolt port 7691  │         │ ran5_tr_sections │
└─────────────────┘         └──────────────────┘
         │ trNumber              │ trNumber
         └───────────┬───────────┘
                     ▼
               Combined answer
```

### 0.4 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 5 TR knowledge graph (`TechnicalReport`, `TRImpact`) | Required | Validate TR metadata and supply CQ `selection_method` |
| Phase 7 TS vector database (working group's TS sections) | Optional | Search across TR and TS |
| Phase 6 TDoc vector database (working group's TDocs) | Optional | Find contributions discussing a particular TR |

### 0.5 RAN5 characteristics

> These numbers come from the scan performed during design. Appendix A records implementation measurements.

| Characteristic | RAN5 TRs | Comparison with RAN4 | Design consequence |
| --- | --- | --- | --- |
| **Number of TRs** | See [P5-V01] (38.903, 38.905, 38.918) | Single digits versus triple digits. See RAN4 Phase 5 Appendix A for RAN4 measurements | CQs can cover every TR in the small corpus |
| **Domain** | **Conformance testing research** on measurement uncertainty (MU), test tolerance (TT), test points, and full-stack network slicing tests | RAN4 covers RF and EMC research | Terms include measurement uncertainty, test tolerance, test point, and application simulation |
| **Multipart TRs** | All three are single-part | RAN4 has numbered series such as 38.716–38.719 | No part merging needed |
| **Table density** | **Very high**. Appendix B lists tables and cells per TR | At least comparable to RAN4 simulation tables | Extract numerical TT and MU tables as text |
| **Heading depth** | Up to **H9** in 38.905 and 38.918 | Up to H8 in RAN4 | Represents detailed breakdowns of measurement uncertainty by test case |
| **Impact on TS** | [P5-V02] `TRImpact`. See Phase 5 Appendix A for the distribution | — | Use `IMPACTS_SPEC` as a `selection_method` |
| **Conclusions available** | See [P5-V08]. Only 38.918 has conclusions | A minority of RAN4 TRs have conclusions | 38.903 and 38.905 accumulate data |
| **Annex usage** | **Very high**. Annexes contain tables used to derive measurement uncertainty | Similar to RAN4 | Include annex sections |

---

## Step 1: Objectives and scope

---

### 1.1 Objectives

| Item | Description |
| --- | --- |
| Primary objective | Semantic search of section text in three RAN5 TRs |
| Intended users | Conformance engineers, TT/MU analysts, and standards specialists |
| **Scope** | **All three RAN5 TRs in this design (38.903, 38.905, 38.918)** |

### 1.2 Search scenarios

### Scenario 1: Find methods for deriving MU and TT

| Example question | Expected result |
| --- | --- |
| "FR2 UE RF test measurement uncertainty derivation" | Return a 38.903 section on deriving MU |
| "test tolerance relation to measurement uncertainty" | Return a 38.903 section on how TT and MU relate |

### Scenario 2: Combine a TR number filter with keywords

| Example question | Expected result |
| --- | --- |
| "38.905 test point derivation RF" | Filter to `trNumber="38.905"` and perform semantic search |
| "38.918 network slicing full stack" | Filter to `trNumber="38.918"` and perform semantic search |

### Scenario 3: Search from a TR to the TS it affects

| Example question | Expected result |
| --- | --- |
| "How did the research in 38.903 affect 38.521-1?" | Follow a Phase 5 `IMPACTS_SPEC` relationship, then search TR text in the Phase 9 vector database and TS text in the Phase 7 vector database |

### Scenario 4: Find statistical and simulation methods

| Example question | Expected result |
| --- | --- |
| "statistical analysis Monte Carlo UE conformance" | Return statistical methods from 38.903 or 38.918 |

---

### 1.3 Inclusion and exclusion

| Include | Exclude |
| --- | --- |
| TR section text (scope, background, methodology, analysis, annexes) | Foreword, References when it only lists numbered entries, and Change History |
| Table text (numerical TT and MU data, bands, measurement conditions) | Void and container sections, and image binaries |
| Equations (OMML and equation objects), converted to linear notation in place (§2.4.1) | Empty sections and sections under 50 tokens |
| Conclusions (38.918) | — |

---

## Step 2: Data sources

---

### 2.1 Source documents (all three)

> Appendix B gives heading, table, and cell counts from the design scan. The following table describes the documents.

| trNumber | Filename | Size | Characteristics |
| --- | --- | --- | --- |
| 38.903 | 38903-j20.docx | 3.0 MB | TT and MU derivation for UE conformance in FR2 RF, RRM, and demodulation tests. Contains large tables |
| 38.905 | 38905-j30.docx | 1.9 MB | Derivation and collection of NR RF test point data |
| 38.918 | 38918-i40.docx | 234 KB | Evaluates network slicing across the full stack of a 5G NR UE. The only document with conclusions |

**Input path.** The environment's TR DOCX directory contains files under `{trNumber}/{filename}.docx`.

**Filenames.** Use a five-digit TR number and a three-character version tag, as in `38903-j20.docx`. Read the actual `trVersion` from the Phase 5 graph (see Phase 5 Appendix A [P5-V01]).

### 2.2 Link to Phase 5 graph metadata

| Phase 5 field | Purpose |
| --- | --- |
| TechnicalReport.trNumber | Join key in the Qdrant payload |
| TechnicalReport.trTitle | Add to the chunk payload for search weighting |
| TechnicalReport.trVersion | Record in the payload and use to trigger re-embedding |
| TechnicalReport.trStatus | Record in the payload |
| TechnicalReport.scope | Optionally prepend to the first chunk |
| TRImpact.{trImpactId, impactType, impactDescription} | Validate searches across `IMPACTS_SPEC` |

### 2.3 Section classification

| Class | Definition | Handling |
| --- | --- | --- |
| Ordinary section | Heading followed by body text | Generate chunks |
| Foreword, References, and Change history | A matching heading title | Exclude |
| Void | Body is "void", ignoring case | Exclude |
| Container | Only subordinate headings, with fewer than 50 body tokens | Exclude |
| Oversized | More than 10,000 tokens | Split into chunks of 2,000 tokens with 100-token overlap |
| Table-only | Contains a table but no prose body | Generate chunks from the table text |

### 2.4 Special elements

| Element | Handling |
| --- | --- |
| TT and MU numerical tables | Serialize row and column headers with their values. Preserve band and parameter names |
| Figures | Extract captions only |
| Equations (OMML and equation objects) | Convert to linear notation in place (§2.4.1) |
| Footnotes and references | Merge inline into the body |

### 2.4.1 Equations

| Element | Handling |
| --- | --- |
| Equations (OMML) | Convert to linear notation in the original position within the paragraph or table cell. Omit deleted equations within the `w:del` revision marker |
| Equation objects (OLE, Equation Editor 3, or MathType) | Decode the MTEF stream and convert to linear notation. If decoding fails or the decoded characters differ from those in the preview image, use the preview's characters. Skip a preview that does not depict an equation |
| Surrounding prose | Include text such as "where X is..." or "The value is given by..." |
| Equation count | 27 in 38.903. None in 38.905 or 38.918 |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in the original position within the section text or table cells (`docx_text.chunk_text`). Omit deleted equations. Read section headings and table or figure captions without equations (`docx_text.final_text`) |
| **Rationale** | Identifiers used only inside equations would be lost from the chunks if equations were omitted. A scan of all three TRs read by the parser found equations in one document. Of the 27 non-deleted equations (5 OMML, 22 equation objects), 22 contained a subscripted or superscripted identifier. In 20 of those, at least one identifier did not occur elsewhere in that document's prose, tables, footnotes, or endnotes. Of 47 such identifiers counted by document, 39 (83.0%) appeared only in equations, such as `EProbe,T` in `38903-j20.docx`. Excluding equations prevents queries about those identifiers from finding the sections containing their definitions or computations |
| **Measurement** | An identifier counted as appearing outside equations if its characters occurred as a substring after removing whitespace, or if its linear representation occurred as written. This favors counting it as present outside equations and therefore gives a conservative count of equation-only identifiers. The scan included entire documents, including equations in sections excluded from chunks such as the Foreword, References, and Change History |
| **Storage** | The parser (`01_parse_tr_sections.py`) writes `chunks.json` per TR and `parse_summary.json` for the whole run. The converted equations appear only in chunk text |

---

## Step 3: Storage

---

### 3.1 Chunking

Use the same starting rule as Phase 7 TS: **one chunk per section**. The design split sections exceeding 10,000 tokens.

| Item | Value |
| --- | --- |
| Default unit | One chunk per section |
| Split threshold | 10,000 tokens |
| Chunk size when split | 2,000 tokens |
| Overlap | 100 tokens |
| Minimum chunk | 50 tokens |
| HARD_MAX | [P9-V13] tokens. If one paragraph exceeds this limit, the shared enforcement hook splits it by lines or characters |
| EMBEDDING_MODEL | [P9-V14] (8,192-token model limit) |

> **Historical audit E-14: why the maximum reached 29,572 tokens despite the 10,000-token split threshold**
> - P9-V11's minimum, maximum, and average of 19, 29,572, and 877 tokens were measured for **loaded Qdrant points**, not sections before splitting. Of the 309 baseline points in the working group's TR section vector database, one exceeded 10,000 tokens (29,572) and 33 exceeded 2,000. The later point count rose to 379, but the recorded token distribution is from the baseline.
> - The only point over 10,000 tokens came from a table-dominated section. `python-docx` serialized the table as one piece of section text. The Phase 9 implementation split on paragraph boundaries and could not split that table into 2,000-token chunks. The remote embedding context at that time was 8,191 tokens. The embedding call automatically truncated its input, while the payload retained the complete text.
> - The truncation excluded the later part of the section from its vector, which affected retrieval quality. Splitting by table cell was an option proposed at the time.
> - The same DOCX deterministically reproduced the 29,572-token section and behavior.

### 3.2 Metadata schema

| Field | Type | Description | Example |
| --- | --- | --- | --- |
| chunkId | String | `{trNumber}-{sectionNumber}-{chunkIndex:03d}` | `38.903-5.2-001` |
| sectionId | String | `{trNumber}-{sectionNumber}` | `38.903-5.2` |
| trNumber | String | TR number | `38.903` |
| trTitle | String | Supplied by Phase 5 | `<TR title>` |
| trVersion | String | Supplied by Phase 5 | `19.2.0` |
| trStatus | String | Supplied by Phase 5 | `Completed` |
| sectionNumber | String | Section number as published | `5.2` |
| sectionTitle | String | Section title | `<section title>` |
| level | Integer | Heading level (1–9) | 2 |
| parentSectionId | String | Parent section ID | `38.903-5` |
| tokenCount | Integer | Chunk token count | 1,234 |
| chunkIndex | Integer | Chunk index within the section | 1 |
| totalChunks | Integer | Number of chunks for the section | 1 |
| hasTable | Boolean | Whether the chunk contains a table | true |

### 3.3 Graph join

```
[Qdrant ran5_tr_sections]            [Neo4j Phase 5 KG]
trNumber: "38.903"  ──────────→  (TechnicalReport {trNumber:"38.903"})
sectionId: "38.903-5.2"                         │
                                                ├── :HAS_TR_IMPACT → (TRImpact)
                                                │                       │
                                                │                       └── :IMPACTS_SPEC → (Spec)
                                                └── :TARGET_RELEASE → (Release)
```

### 3.4 Qdrant collection

| Item | Value |
| --- | --- |
| Collection | Working group's TR section vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |
| Payload indexes | `trNumber`, `sectionId`, `level` |
| Qdrant port | 6333 (shared instance) |

### 3.5 RAN5 sizing estimates (design)

> These are rough estimates from the pre-scan in Appendix B. Appendix A contains measurements. A computed total is omitted here. See Appendix A [P9-V06] for the measured total.

| TR | Estimated eligible sections | Estimated chunks, including splits |
| --- | --- | --- |
| 38.903 | ~320 | ~350–450 after splitting oversized table sections |
| 38.905 | ~90 | ~100–140 |
| 38.918 | ~130 | ~130–160 |

---

## Step 4: Validation

---

### 4.1 Success criteria

| Criterion | Target | Measured result |
| --- | --- | --- |
| TR parsing | All 3 TRs | [P9-V01] |
| Total parsed sections | Sum across TRs | [P9-V02] |
| Excluded sections (void, container, under 50 tokens) | Apply quality filters | [P9-V03] |
| Sections eligible for chunking | Pass the post-parse filter | [P9-V04] |
| Oversized sections (over 10,000 tokens) | Identify for splitting | [P9-V05] |
| Chunk total | Sum across TRs | [P9-V06] |
| Qdrant points | One point per chunk | [P9-V07] (= [P9-V06]) |
| Tokens (min, max, average) | Expected range | [P9-V11] |
| Metadata completeness | No missing `trNumber`, `sectionId`, `trTitle`, `trVersion`, or `text` | [P9-V12] |
| CQ Recall@10 | PASS. Record failures as such | [P9-V08] |

### 4.2 CQ scenarios (selecting expected results from Qdrant top K)

> The design combines semantic search and filters across all TRs in [P5-V01]. Appendix A records the measured CQ count and results.
> Following the RAN4 Phase 9 method, choose expected `sectionId` values from the Qdrant top K only after confirming relevance to the query.
> Use Phase 5 Neo4j queries for the `trNumber` filter and K-1 and K-2 checks.

| # | Search query | expected | selection_method |
| --- | --- | --- | --- |
| 001 | measurement uncertainty derivation FR2 UE conformance | 38.903 | Neo4j: `TechnicalReport {trNumber:"38.903"}` |
| 002 | test point derivation NR RF transmission reception | 38.905 | Neo4j: `TechnicalReport {trNumber:"38.905"}` |
| 003 | network slicing full stack testing UE | 38.918 | Neo4j: `TechnicalReport {trNumber:"38.918"}` |
| 004 | test tolerance measurement uncertainty relation | 38.903 | Neo4j: `trTitle CONTAINS "tolerance"` |
| 005 | application simulation statistical analysis | 38.918 | Neo4j: `trTitle CONTAINS "full stack"` |
| 006 | UE conformance test input contributions | 38.903, 38.905 | Neo4j: `trTitle CONTAINS "conformance"` |
| 007 (filter) | trNumber="38.905" AND "carrier aggregation" | Carrier aggregation sections within 38.905 | Metadata filter and semantic search |
| 008 (cross-source) | "How did the research in 38.903 affect 38.521-1?" | Text from 38.903 and TRImpact (38.903–38.521-1) | Follow Phase 5 `IMPACTS_SPEC` |

### 4.3 Metadata filters

| Test | Filter | Expected |
| --- | --- | --- |
| F-1 | trNumber="38.903" | Only chunks from that TR |
| F-2 | level=1 | Only Heading 1 chunks |
| F-3 | sectionTitle CONTAINS "Annex" | Only annex sections |
| F-4 | hasTable=true AND trNumber="38.903" | Sections containing numerical MU tables |

### 4.4 Graph join integrity

| Check | Method | Measurement |
| --- | --- | --- |
| K-1 | Every Qdrant `trNumber` occurs as a Phase 5 `TechnicalReport.trNumber` | [P9-V09] |
| K-2 | Every `sectionId` is unique (no duplicates; historical design check) | — |
| K-3 | Each `parentSectionId` refers to a section in the same TR | — |
| K-4 | `TRImpact.trNumber` matches the Qdrant chunk's `trNumber` along `HAS_TR_IMPACT` and `IMPACTS_SPEC` | [P9-V10] |

### 4.5 Measured validation results

This was the designated place in the design for results. See Appendix A [P9-V08] for the recorded decision and [Step 3](../step3_validation.md) for the follow-up checks.

---

## Appendix A: Baseline measurements

| ID | Item | Measurement | Notes |
| --- | --- | --- | --- |
| P9-V01 | TRs parsed | 3/3 (38.903, 38.905, 38.918) | |
| P9-V02 | Total parsed sections | 507 (38.903=298, 38.905=87, 38.918=122) | |
| P9-V03 | Excluded sections (void, container, under 50 tokens) | 211 (38.903=103, 38.905=21, 38.918=87) | |
| P9-V04 | Sections eligible for chunking | 296 | |
| P9-V05 | Oversized sections (over 10,000 tokens) | 3 (38.903=2, 38.905=1) | |
| P9-V06 | Total chunks | **379** (later measurement; baseline 309 = 38.903=207, 38.905=67, 38.918=35). The later per-TR counts still need to be recomputed | |
| P9-V07 | Qdrant point count | **379 (100% match in the later measurement; baseline 309)** | |
| P9-V08 | CQ results (Phase B) | **6/6 PASS (100%)** | |
| P9-V09 | Graph K-1 (`trNumber` to `TechnicalReport`) | **3/3 PASS** | |
| P9-V10 | Graph K-4 (`HAS_TR_IMPACT` then `IMPACTS_SPEC`) | 5 specifications for 38.903, 3 for 38.905 | |
| P9-V11 | Tokens (min, max, average) | 19 / 29,572 / 877 | |
| P9-V12 | Metadata completeness (`trNumber`, `sectionId`, `trTitle`, `trVersion`, `text`) | OK (0 missing) | |
| P9-V13 | HARD_MAX | 6,500 tokens | Call `enforce_hard_max(chunks)` immediately before `01_parse_tr_sections.py::save_chunks`. The original record refers to `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P9-V14 | EMBEDDING_MODEL | `BAAI/bge-m3` | Selected model. Maximum 8,192 tokens |

---

## Appendix B: Evidence from the design pre-scan

| Item | Value | Source |
| --- | --- | --- |
| TR file count | 3 | `ls data/corpus/tsg/RAN/formal/TR/RAN5/derived/` = 38.903 / 38.905 / 38.918 |
| 38.903 structure | 2,399 paragraphs / 254 tables / 331 headings / max H8 / 38,881 table cells | `python-docx` scan |
| 38.905 structure | 813 paragraphs / 59 tables / 95 headings / max H9 / 16,098 table cells | `python-docx` scan |
| 38.918 structure | 760 paragraphs / 52 tables / 134 headings / max H9 / 4,389 table cells | `python-docx` scan |
| Phase 5 TR nodes | 3 (38.903, 38.905, 38.918) | Neo4j `MATCH (t:TechnicalReport)` |
| Phase 5 TRImpact | 9 (5 for 38.903, 3 for 38.905, 1 for 38.918) | Neo4j `HAS_TR_IMPACT` |
| TR-to-TS `IMPACTS_SPEC` | 9 mappings (38.521-1/-2/-3/-4, 38.522, 38.533) | Neo4j `IMPACTS_SPEC` |

> **From raw file counts to chunk counts.** The pre-scan counted physical DOCX paragraphs, tables, and headings. For Appendix A [P9-V02], the parser grouped the same files into **507 logical sections** using `Heading 1` through `Heading 9`. The [P9-V03] filter removed 211 void, container, or under-50-token sections, leaving **296 eligible sections** in [P9-V04]. Splitting oversized sections under [P9-V05] and merging table content yielded the [P9-V06] baseline of **309 chunks**, later remeasured at 379. Paragraph, table, and heading counts indicate parsing complexity, not a fixed proportion of the chunk count.
