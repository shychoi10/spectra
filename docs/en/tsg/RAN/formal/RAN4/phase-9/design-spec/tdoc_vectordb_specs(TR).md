# Current operation and design baseline

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-9/design-spec/tdoc_vectordb_specs(TR).md)

Chunks from the same TR section share a `trSectionId`. Verify point uniqueness using `chunkId`, which contains a chunk index, and count section entities by distinct `trSectionId`.

The design record below and baseline figures in Appendix A remain as recorded. See the [operational overview](../README.md) for measurements and [Step 3](../step3_validation.md) for what was checked. The 12,852 files match the 12,852 latest-version Qdrant points by ID, text, and payload. So do the 86 planned release points and 86 stored release points.

The original point counts and historical CQ results are separate from the current implementation. The five TR-level keyword queries that passed did not establish 100% metadata accuracy or section-level retrieval accuracy.

---

# Phase 9: RAN4 TR section vector database design

## Step 0: Background

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase 5 | TR metadata, including scope, conclusions, and impacts (see [P5-V*]) | Does not search TR section text |
| Phase 7 | Semantic search of TS section text | Does not search TR research content |
| **Phase 9** | **TR section text** | — |

### 0.2 What this phase adds

| Available before Phase 9 | Added in Phase 9 |
| --- | --- |
| Look up TR scope and conclusions metadata (Phase 5) | Search the technical content of TR sections |
| Follow TR-to-TS impact relationships (Phase 5) | Search TR simulation results and analysis |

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
│                 │         │ ran4_tr_sections │
└─────────────────┘         └──────────────────┘
```

### 0.4 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 5 TR knowledge graph | Required | TR metadata (`trNumber`, `trTitle`, `trStatus`) |
| Phase 7 TS vector database | Optional | Search from TR research to related specifications |

### 0.5 RAN4 characteristics

| Characteristic | RAN4 | Design consequence |
| --- | --- | --- |
| Number of TRs | See [P5-V*] | Large corpus |
| Multipart TRs | The 38.716–38.719 and 38.817 series | Parse each independently |
| Domain | **RF and EMC research** | Band combinations and measurement methods |
| Conclusions available | A minority of TRs | Most reports accumulate data |
| Number of chunks | [P9-V05] | Large index |

---

## Step 1: Objectives and scope

---

### 1.1 Objectives

| Item | Description |
| --- | --- |
| Primary objective | Semantic search of TR section text |
| Intended users | Standards engineers and strategy and planning teams |
| **Scope** | **All RAN4 TRs in this design (38.716–38.922; see [P5-V*])** |

### 1.2 Search scenarios

### Scenario 1: Search by technical keywords

| Example question | Expected result |
| --- | --- |
| "NR RF co-existence study" | Return sections from 38.803 |
| "OTA testing methodology NR UE" | Return relevant sections from 38.810 and 38.827 |

### Scenario 2: Combine a TR number and keywords

| Example question | Expected result |
| --- | --- |
| "IAB RF requirements in 38.809" | Filter by `trNumber` and perform semantic search |

### Scenario 3: Search from a TR to the TS it affects

| Example question | Expected result |
| --- | --- |
| "How did the research in 38.803 affect 38.101-1?" | Start in the Phase 5 graph, then search the Phase 9 TR vector database and the Phase 7 TS vector database |

---

### 1.3 Inclusion and exclusion

| Include | Exclude |
| --- | --- |
| TR section text | Foreword, References, Definitions (clause 3 and all 3.x subclauses), and Change History |
| Table and equation text | Void and container sections |
| Text of simulation results | Image binaries |

---

## Step 2: Data sources

---

### 2.1 Source documents

| Item | Description |
| --- | --- |
| TR DOCX | TR DOCX input directory with one subdirectory per TR number |
| Total TRs loaded in Phase 5 | See Phase 5 Appendix A (single-part and multipart reports) |
| TRs successfully parsed in Phase 9 | [P9-V01] |
| TR number range | 38.716–38.922 |

### 2.2 Section classification

| Class | Definition | Handling |
| --- | --- | --- |
| Ordinary section | Has body text | Generate chunks |
| Void | "void" | Exclude |
| Container | Has only subordinate sections | Exclude |
| Oversized | More than 10,000 tokens | Split ([P9-V04]) |

> See [P9-V02] for the total section count and [P9-V03] for the measured number of excluded void or container sections.

---

## Step 3: Storage

---

### 3.1 Chunking

Build chunks by section and split sections estimated to exceed 10,000 tokens. Also enforce `HARD_MAX` using the actual encoder for shorter sections.

### 3.2 Metadata schema

| Field | Type | Description |
| --- | --- | --- |
| chunkId | String | `{trNumber}-{sectionNumber}-{chunkIndex:03d}` |
| trSectionId | String | Section ID |
| trNumber | String | TR number (38.803) |
| sectionNumber | String | Section number |
| sectionTitle | String | Section title |
| level | Integer | Heading level |
| tokenCount | Integer | Token count |

### 3.3 Qdrant collection

| Item | Value |
| --- | --- |
| Collection | Working group's TR section vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |
| Loaded points | [P9-V06] (= total chunks [P9-V05]) |

---

## Step 4: Validation

---

### 4.1 Success criteria

| Criterion | Target | Implemented check |
| --- | --- | --- |
| Recall@10 (design) | At least 80% (aspirational) | Search validator uses `recall >= 0.5` as the practical threshold |
| Metadata accuracy | 100% | — |

> The 80% design target remains. The search validator requires **at least 50% strict recall** to pass, not simply any hit. CQ-002 had recall 0.50 and passed at the practical threshold.

### 4.2 CQs designed independently using the Neo4j graph

| # | Search query | expected | selection_method |
| --- | --- | --- | --- |
| 001 | NR RF coexistence | 38.803 | Neo4j: TechnicalReport {trNumber:'38.803'} |
| 002 | OTA testing methodology | 38.810, 38.827 | Neo4j: trTitle CONTAINS 'OTA' |
| 003 | IAB RF requirements | 38.809 | Neo4j: TechnicalReport {trNumber:'38.809'} |
| 004 | V2X sidelink RF | 38.886, 38.785 | Neo4j: trTitle CONTAINS 'sidelink' |
| 005 | NTN RF coexistence | 38.863 | Neo4j: TechnicalReport {trNumber:'38.863'} |

### 4.3 Recorded validation results

**[P9-V07]**

- CQ-001: PASS (matched 38.803)
- CQ-002: PASS (matched 38.810)
- CQ-003: PASS (matched 38.809)
- CQ-004: PASS (matched 38.886 and 38.785)
- CQ-005: PASS (matched 38.863)

---

## Step 2: Data sources in detail

---

### 2.1 RAN4 TRs in scope

| TR group | Description |
| --- | --- |
| 38.7xx | NR RF studies, measurement methods, and bands |
| 38.8xx | RF requirements, simulations, and tests |
| 38.9xx | New studies |
| Multipart (38.716–38.719, 38.817) | Each part is a separate instance |

### 2.2 Typical TR structure

| Section | Description | Search |
| --- | --- | --- |
| Foreword | Standard front matter | Exclude |
| Scope | Research scope (1–10 sentences) | Include. Also available as metadata in the Phase 5 graph |
| References | Referenced TS and TR | Exclude |
| Definitions, abbreviations | Definitions | Exclude clause 3 and all of its subclauses if its title contains `definition` or `abbreviation` |
| Background | Research context | Include |
| Methodology | Research methods | Include |
| Simulation Results | Simulation results | Include. Often contains many tables |
| Analysis | Analysis | Include |
| Conclusions | Conclusions, available in some TRs | Include. Also available as metadata in the Phase 5 graph |
| Annex | Supporting material, such as simulation parameters and measurement results | Include |
| Change history | Revision record | Exclude |

### 2.3 Token distribution (sections in [P9-V02])

Section lengths range from short definitions and references to long simulation results with tables. Oversized sections in [P9-V04] are split. See Appendix A for the measurements.

### 2.4 RAN4 TR characteristics

| Characteristic | Description |
| --- | --- |
| Many band-combination TRs | The 38.716–38.719 series accumulates only CA and DC band-combination data |
| Few TRs include conclusions | Most accumulate data and have no final conclusion |
| Simulation-heavy | Contains many tables and graphs |
| Extensive annexes | Annexes hold a large share of the measurement parameters and results |

### 2.5 Special elements

| Element | Handling |
| --- | --- |
| Simulation result tables | Extract text, preserving band names and numerical values |
| Figures (such as CDF and bar charts) | Extract captions only |
| Equations (OMML and equation objects) | Convert to linear notation in place (§2.5.1) |
| Code and examples | Extract text |

The parser (`01_parse_tr_chunks.py`) writes `chunks.json` per TR and a shared `parse_summary.json`. Table text, captions, and equations go into chunk text. It does not render them into separate files.

### 2.5.1 Equations

| Element | Handling |
| --- | --- |
| Equations (OMML) | Convert to linear notation in the original position within the paragraph or table cell. Omit deleted equations within the `w:del` revision marker |
| Equation objects (OLE, Equation Editor 3, or MathType) | Decode the MTEF stream and convert to linear notation. If decoding fails or the decoded characters differ from those in the preview image, use the preview's characters. Skip a preview that does not depict an equation |
| Surrounding prose | Include text such as "where X is..." or "The value is given by..." |
| Equation count | 2,988 equations in 61 of 99 TRs. The five highest counts are 38.870 (294), 38.753 (226), 38.803 (208), 38.922 (202), and 38.762 (180) |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in the original position within the section text or table cells (`docx_text.chunk_text`). Omit deleted equations. Read section headings without equations (`docx_text.final_text`). Treat table and figure caption paragraphs (TH and TF styles) as body text in `chunk_text`, so equations in those captions are included in linear notation |
| **Rationale** | Without equations, identifiers used only inside them would be missing from the chunks. A scan of all 99 TRs read by the parser found equations in 61 documents. Of the 2,988 non-deleted equations (2,216 OMML and 772 equation objects), 2,365 contained a subscripted or superscripted identifier. In 1,831 of those equations, at least one such identifier did not occur elsewhere in the document's prose, tables, footnotes, or endnotes. Of 1,955 such identifiers counted by document, 1,363 (69.7%) appeared only in equations. For `38870-j30.docx`, where the scan found 294 equations, the corresponding count was 151 of 203. Omitting equations would prevent queries about those identifiers from finding their definitions and computations |
| **Measurement** | An identifier counted as appearing outside equations if its characters occurred as a substring after removing whitespace, or if its linear representation occurred as written. This favors counting it as present outside equations and therefore gives a conservative count of equation-only identifiers. The scan included entire documents, including equations from Foreword, References, Definitions, and Change History sections excluded from chunks |
| **Storage** | Equation text appears in chunk text only. No separate equation output is written (§2.5) |

---

## Step 3: Storage in detail

---

### 3.1 Chunking

Use the same section-based strategy as Phase 7:

| Item | Value | Notes |
| --- | --- | --- |
| Default unit | One chunk per section | |
| Split threshold | 10,000 tokens | |
| Chunk size when split | 2,000 tokens | |
| Overlap | 100 tokens | |
| Minimum chunk | 50 tokens | |
| HARD_MAX | [P9-V08] tokens | If one paragraph exceeds the limit, the shared enforcement hook splits it by lines or characters |
| EMBEDDING_MODEL | [P9-V09] | 8,192-token model limit |

### 3.2 Multipart TRs

Treat each part of a multipart TR such as 38.716-01-01 as a **separate TR instance**.

- `trSectionId` is `{trNumber}-{sectionNumber}`, for example `38.716-01-01-5.2`.
- Keep chunks separate by part even within the same TR series.

### 3.3 Metadata schema

| Field | Type | Description | Example |
| --- | --- | --- | --- |
| chunkId | String | Chunk ID | 38.803-5.2-001 |
| trSectionId | String | Section ID | 38.803-5.2 |
| trNumber | String | TR number | 38.803 |
| sectionNumber | String | Section number | 5.2 |
| sectionTitle | String | Section title | RF Coexistence Analysis |
| level | Integer | Heading level | 2 |
| parentTrSectionId | String | Parent section | 38.803-5 |
| tokenCount | Integer | Token count | 1,234 |
| chunkIndex | Integer | Chunk index | 1 |
| totalChunks | Integer | Total chunks for the section | 1 |

### 3.4 Graph join

```
[Qdrant chunk]                    [Neo4j Phase 5 KG]
trNumber: "38.803" ──────→ (TechnicalReport {trNumber: "38.803"})
trSectionId: "38.803-5.2"                     │
                                            ├── :HAS_TR_IMPACT → (TRImpact)
                                            ├── :TARGET_RELEASE → (Release)
                                            └── :REFERENCES_TR → (TR)
```

### 3.5 Qdrant collection

| Item | Value |
| --- | --- |
| Collection | Working group's TR section vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |
| Indexes | `trNumber`, `trSectionId` |

> See [P9-V06] for the Qdrant point count. It should match the chunk count in [P9-V05].

---

## Step 4: Validation in detail

---

### 4.1 Validation objective

Check the search scenarios in Step 1.

### 4.2 Success criteria

| Metric | Criterion |
| --- | --- |
| Recall@10 | At least 80% (aspirational design target). The validator requires **at least 50% strict recall** (see the earlier §4.1 note) |
| Metadata accuracy | 100% |
| Graph join | Match `trNumber` to `TechnicalReport` |

### 4.3 CQ scenarios designed independently using the Neo4j graph

| # | Search query | expected | selection_method | recall_at |
| --- | --- | --- | --- | --- |
| 001 | NR RF coexistence study | 38.803 | Neo4j: TR {trNumber:'38.803'} | 10 |
| 002 | OTA testing methodology NR UE | 38.810, 38.827 | Neo4j: trTitle CONTAINS 'OTA' | 10 |
| 003 | IAB integrated access backhaul RF | 38.809 | Neo4j: TR {trNumber:'38.809'} | 10 |
| 004 | NR sidelink V2X RF requirements | 38.886, 38.785 | Neo4j: trTitle CONTAINS 'sidelink' | 10 |
| 005 | NTN non-terrestrial network RF | 38.863 | Neo4j: TR {trNumber:'38.863'} | 10 |

### 4.4 Metadata filters

| Test | Filter | Expected |
| --- | --- | --- |
| F-1 | trNumber="38.803" | 100% from the specified TR |
| F-2 | level=1 | Only Heading 1 chunks |
| F-3 | sectionTitle CONTAINS 'Conclusion' | Only conclusions sections |

### 4.5 Graph join integrity

| Check | Method |
| --- | --- |
| K-1 | Every `trNumber` exists in the Phase 5 graph |
| K-2 | `chunkId` is unique per point. Chunks from the same section share a `trSectionId` |
| K-3 | Check referential integrity of `parentTrSectionId` |

### 4.6 Recorded validation results (all CQs)

**[P9-V07]**

| CQ | Search query | expected | Result |
| --- | --- | --- | --- |
| 001 | NR RF coexistence | 38.803 | PASS |
| 002 | OTA testing | 38.810, 38.827 | PASS |
| 003 | IAB RF | 38.809 | PASS |
| 004 | V2X sidelink | 38.886, 38.785 | PASS |
| 005 | NTN RF | 38.863 | PASS |

---

## Appendix A: Baseline measurements

| ID | Item | Measurement | Notes |
| --- | --- | --- | --- |
| P9-V01 | TRs parsed | 99 | Of Phase 5's 100 inputs [P5-V01], the vector loading stage excluded one with no searchable section content. Phase 5 registered all 100 in the graph. Phase 9 chunked sections for 99 TRs |
| P9-V02 | Total sections | 16,417 | |
| P9-V03 | Excluded (void or container) | 4,324 | |
| P9-V04 | Oversized sections | 2 | |
| P9-V05 | Total chunks | 12,119 | |
| P9-V06 | Qdrant points | 12,236 | Later measurement (Phase 11 incremental update +116) |
| P9-V07 | CQs | 5/5 PASS | |
| P9-V08 | HARD_MAX | 6,500 tokens | `01_parse_tr_chunks.py::generate_chunks` invokes `enforce_hard_max(sec_chunks)` for each section. File output, releases, and the Phase 11 update path share that function's output. The original record refers to `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P9-V09 | EMBEDDING_MODEL | `BAAI/bge-m3` | Selected model. Maximum 8,192 tokens |
