# RAN5 Phase 8: CR vector database design and measurements

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-8/design-spec/tdoc_vectordb_specs(CR).md)

## Current procedure and earlier output comparison

The baseline, validation criteria, and earlier measurements below remain as recorded. See the [README](../README.md) for current status and [validation](../step3_validation.md) for the checks. The design's expected benefits are distinct from measured retrieval quality. For example, the CQ Recall@10 row in §4.1 is part of the original design. Current CQs use the `criteria_gold` definition in [validation](../step3_validation.md).

In an earlier comparison, 267,849 chunk files matched 267,849 Qdrant points. There were no differences in text for matching IDs and no IDs found on only one side. All 37,170 chunks under 50 tokens came from Strategy C, which retains short sections as individual chunks. There were no missing `tdocNumber`, `specNumber`, `crNumber`, or `text` fields. Both sides had 63 distinct nonempty `specNumber` values. The 113,183 points in [P8-V13] and the 4,899 and 41 empty values reported in [P8-V18] and its footnote describe earlier output before reloading. That comparison did not evaluate search or LLM performance on the reloaded collection. For later measurements on 280,129 inputs and search CQs, see the [operational overview](../README.md) and [validation](../step3_validation.md).

In the earlier dataset, as recorded in `metadata.selection_method`, expected CRs were drawn from the Qdrant top K after checking relevance. That recall was not an independent retrieval measurement, and the 6/6 PASS after selecting expected results again does not measure an improvement in the current system. Instead of the historical recall criteria, today's six CQs use `criteria_gold` without an expected list. At runtime, the gold answers come from Neo4j CR metadata and Qdrant header payloads, independent of vector similarity. K-01 checks up to 100 entries in the TDoc set and passes if at least 90% are present. K-02 checks the existence of `38.5` and `38.9` specification numbers, with one row per key. Distinguish the WARN from historic counts that included separate release nodes from the current presence check. Likewise, the K-01 sample of up to 100 TDocs and the full ID query check different scopes. These checks did not establish exact section-to-node linkage or semantic equivalence.

---

## Original design record

<!-- Vector database design snapshot: the figures in this spec are baseline measurements from Appendix A. Use V-IDs for figures from other phases. -->

## Step 0: Background

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase 4 | CR metadata (reason, summary, specification and section relationships) | Does not support searching proposed text changes |
| Phase 6 | Semantic search of TDoc text (see the Phase 6 snapshot) | Does not specifically search CR changes |
| Phase 7 | Semantic search of TS section text (see the Phase 7 snapshot) | Does not include the CR change context |
| **Phase 8** | **Semantic search of CR changes (header and body)** | — |

### 0.2 What this phase adds

| Available before Phase 8 | Added in Phase 8 |
| --- | --- |
| Search CR reason and summary metadata (Phase 4) | Semantic search of the proposed changes |
| Identify sections that a CR modifies (Phase 4) | Search why a change was proposed and what was changed together |
| Search TDoc text (Phase 6) | Search CR headers and bodies separately |
| Search TS section text (Phase 7) | Search from CR changes to TS sections |

### 0.3 Architecture

```
┌─────────────────────────────────────────────┐
│                User question                │
└─────────────────────────────────────────────┘
                       │
         ┌─────────────┴──────────────┐
         ▼                            ▼
┌─────────────────┐         ┌──────────────────┐
│ Neo4j Phase 4   │         │ Qdrant Phase 8   │
│ CR metadata     │         │ CR change text   │
│                 │         │ ran5_cr_chunks   │
└─────────────────┘         └──────────────────┘
```

### 0.4 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 4 CR knowledge graph | Required | CR metadata (reason, summary, specification) |
| Phase 3 section knowledge graph | Optional | Trace changes from CR to section |
| Phase 7 TS vector database | Optional | Search from CR changes to TS text |

### 0.5 RAN5 characteristics

| Characteristic | RAN5 | Design consequence |
| --- | --- | --- |
| CR inputs | **DOCX** (see P8-V01) | High volume in a CR-heavy working group |
| TDoc prefix | **`R5-\d{6}`** | Six-digit TDoc pattern |
| Specification number pattern | **`38\d{3}(-\d)?`** | Includes hyphenated numbers such as 38.521-1 |
| Neo4j port | **7691** | Look up through the axis registry |
| Collection | **Working group's CR chunk vector database** | Uses a working-group prefix |
| Domain | **Conformance testing** | Mainly additions and corrections to conformance test cases |
| Typical document structure | Mostly paragraphs and tables | High table density |

---

## Step 1: Objectives and scope

---

### 1.1 Objectives

| Item | Description |
| --- | --- |
| Primary objective | Semantic search of CR changes (header and body) |
| Intended users | Conformance test engineers, standards engineers, and CR authors |
| **Scope** | **RAN5 CR DOCX from Rel-15 through Rel-19 (see P8-V01)** |

### 1.2 Search scenarios

### Scenario 1: Find why a change was proposed (header)

| Example question | Expected result |
| --- | --- |
| "Why did the NR carrier aggregation maximum output power test case change?" | Header chunks with the reason and summary |
| "Why were conformance requirements for RedCap UEs added?" | Relevant text from Reason for change |

### Scenario 2: Find the proposed change (body)

| Example question | Expected result |
| --- | --- |
| "What changed in the 38.521-1 Power Class 2 test parameters?" | Body chunks from Text Proposal |
| "What changed in the measurement gap configuration procedure?" | Relevant changes from the body chunks |

### Scenario 3: Search the header and body together

| Example question | Expected result |
| --- | --- |
| "Why and how did the FR2 beam management test case change?" | Return both the header (why) and body (what changed) |

---

### 1.3 Inclusion and exclusion

| Include | Exclude |
| --- | --- |
| CR header (reason, summary, consequences) | Cover sheet (`RP-xxx_cover.docx`) |
| CR body (Text Proposal) | CR Form metadata fields such as Category and Release, separate from the chunk text |
| Table and equation text (see §2.7.2 for equations) | Documents whose filenames cannot be parsed |
| | Image binaries |
| | Unmarked sections in CRs with tracked changes, subject to the exceptions below |

> If a CR has tracked insertions, deletions, moves, or formatting changes, an unmarked section may be copied standards text included only to show where a change belongs. Exclude such sections from Strategy C body chunks (`cr_revision_marks`). Keep all sections in CRs with no tracked changes. In tracked CRs, keep sections named in the cover's Clauses affected field, their ancestors and descendants, and sections with directly underlined or struck-out text that marks a manual edit. Always keep text preceding the first heading. Strategies B and D are unchanged. The check ignores text color and highlighting, which routinely appear in ASN.1, references, and omission markers. For each CR, `unchangedSectionsOmitted` in `parse_stats.json` records omitted sections by `tdocNumber`, `specNumber`, and section number. The chunk metadata field of the same name records their count.
>
> In a random sample of 63 CRs from this working group, 21 CRs omitted 112 sections. These comprised copied clauses, omission markers such as `<< Unchanged sections omitted >>`, and heading-like paragraphs for unchanged test conditions, such as `System Simulator:`, `UE:`, `Preamble:`, and `(1)`. The specifically examined CRs `R5-193862`, `R5-210136`, and `R5-191034` omitted no sections.

---

## Step 2: Data sources

---

### 2.1 Source documents

| Item | Description |
| --- | --- |
| CR DOCX | CR input directory with subdirectories by release, TSG, and RP |
| Total files | See P8-V01 |
| Release | Rel-15, 16, 17, 18, 19 |
| Filename pattern | `{specNum}_CR{num}_(Rel-{N})_R5-{6digit}.docx` |

### 2.2 Filename regex (RAN5-specific)

```
(\d{5}(?:-\d)?)_CR(\d+(?:r\d+)?)_\(Rel-\d+\)_\s*(R5-\d{6})
```

- `\d{5}(?:-\d)?` matches a `specNumber` such as 38521 or 38521-1.
- `R5-\d{6}` matches a six-digit RAN5 TDoc number.

### 2.3 Phase 4 metadata

| Source | Location | Description |
| --- | --- | --- |
| cr_documents.json | CR parser output directory | See the Phase 4 snapshot |

### 2.4 Specifications modified by RAN5 CRs

| TS | Domain |
| --- | --- |
| 38.523-1 | Protocol conformance |
| 38.533 | RRM conformance |
| 38.521-1 | Standalone RF Range 1 conformance |
| 38.508-1 | Defaults and information elements for conformance testing |
| 38.521-3 | RF conformance for interworking between Range 1 or 2 and other radio technologies |
| 38.521-4 | NR performance conformance |
| 38.521-2 | Standalone RF Range 2 conformance |
| 38.508-2 | Common conformance ICS proforma |
| 38.522 | Applicability of RF and RRM conformance tests |
| Other (36.508, 36.523, etc.) | E-UTRAN conformance |

### 2.5 Typical CR structure

| Part | Contents | Chunk |
| --- | --- | --- |
| "Reason for change" row in the CR Form table | Reason for change | Header |
| "Summary of change" row in the CR Form table | Summary of change | Header |
| "Consequences if not approved" row in the CR Form table | Consequences if not approved | Header |
| "Clauses affected" row in the CR Form table | Clauses affected | Body metadata |
| "Category" row in the CR Form table | Category | Metadata |
| === Boundary between Parts 1 and 2 === | | |
| Text Proposal | Proposed changes (zero or more headings) | Body |

The CR Form table is the first table with `Reason for change` in one of its own cells, including a table nested inside another table. Some documents have more introductory tables or contain the full form in a single outer cell. Locate fields by their row labels rather than table positions such as `Table 2` or row numbers. For Title and Category, read the values after removing form placeholders such as `<Title>` and `<Cat>`.

### 2.6 Release range

| Release |
| --- |
| Rel-15 |
| Rel-16 |
| Rel-17 |
| Rel-18 |
| Rel-19 |

### 2.7 Special elements

### 2.7.1 Tracked insertions and deletions

| Item | Handling |
| --- | --- |
| **Decision** | Include inserted and deleted text in the change body. Mark deleted text with `[DEL]…[/DEL]` |
| **Reading** | Read body and table cell paragraphs with `docx_text.chunk_text(deleted=MARK)`. Include text in `w:ins` directly. Keep text in `w:del` in its original position between `[DEL]…[/DEL]` markers, including any equations |
| **Deleted table rows** | Mark the cell text of an entire deleted row once with `[DEL]…[/DEL]` when its row properties include `w:trPr/w:del`. Use `docx_text.table_rows(deleted=MARK)` |
| **Titles** | Read section titles without deleted text or equations. If that gives an empty title, as in a completely deleted section, include the deleted text |
| **Table and figure captions** | Apply the same body text rules to `TH` and `TF` paragraphs. Include them as `[Table] …` and `[Figure] …` |
| **Rationale** | Deleted text shows the state before the CR. If only inserted text is indexed, the chunk lacks what the new text replaced |
| **Metadata** | There is no per-block `changeType` field for insertions, deletions, or unchanged text. Identify deletions from `[DEL]…[/DEL]` in chunk text |

### 2.7.2 Equations

| Element | Handling |
| --- | --- |
| Equations (OMML) | Convert to linear notation in place within a paragraph or table cell |
| Equation objects (OLE, Equation Editor 3, or MathType) | Decode the MTEF stream and convert to linear notation. If decoding fails or the decoded characters differ from those in the preview image, use the preview's characters. Skip a preview that does not depict an equation |
| Deleted equations | Keep equations inside `w:del` with the deleted text between `[DEL]…[/DEL]` markers (§2.7.1) |
| Surrounding prose | Include text such as "where X is..." and "The value is given by..." |
| Section titles | Omit equations (§2.7.1) |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in place in the change body chunks using `docx_text.chunk_text(deleted=MARK)`. Equations within a tracked deletion appear inside `[DEL]…[/DEL]` with the deleted text |
| **Rationale** | An identifier that occurs only in an equation would otherwise be absent from every chunk. The parser orders inputs by paths recorded in Phase 4 first, then by path. After excluding `_cover.docx` files, 40,901 CR files were reduced to 31,334 by using only one copy per TDoc number. A sample of 300 was taken from the resulting paths sorted in lexical order, selecting every 104th path. The scan found equations in 56 documents. Of 971 non-deleted equations (293 OMML and 678 equation objects), 897 contained a subscripted or superscripted identifier. Of those, 379 contained at least one such identifier that did not appear outside equations in prose, tables, footnotes, or endnotes. Of the 208 identifiers counted by document, 147 (70.7%) appeared only in equations. For the file `38533_CR4373r1_(Rel-19)_R5-261588_NR_eRedCap_clause 16.docx`, the corresponding count was 13 of 29 identifiers across 555 equations. The sample separately contained 4 deleted equation objects and no deleted OMML equations. These appear between `[DEL]…[/DEL]` markers. Retaining equations makes the chunks containing their definitions or computations searchable by those identifiers |
| **Measurement** | An identifier counted as appearing outside equations if its characters occurred as a substring after removing whitespace, or if its linear representation occurred as written. This gives a conservative count of equation-only identifiers. The scan covered the full documents, including equations in CR Form tables and outside the change body |
| **Storage** | Equation text appears only in the chunk body. No separate equation file is written |

### 2.7.3 Change markers

| Item | Handling |
| --- | --- |
| **Decision** | Omit paragraphs marking the start, end, or omission of a change, such as `<End of modified section 1>`, `<< End of changes >>`, and `-------- Skipped unchanged clauses --------`. Apply the same rule to markers in anchored text boxes, on heading lines, in rows where every cell is a marker, and at table and figure caption positions (`TH` or `TF`), for example `<Unchanged tables omitted>`. Count body tokens after removing markers before choosing a strategy |
| **Rules** | Use the same rules as the RAN1–RAN4 Phase 8 parsers, including dashes, individual words, word pairs, joined words, clause numbers, `omit`, forms retained as body text, and rows. See [RAN1 CR design specification](../../../RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md) §2.7. Classify a table row after joining its cell text with vertical bars |
| **Rationale** | As in the RAN1–RAN4 designs, markers add text and tokens without adding searchable change content. Applying the rule to body chunks generated before marker removal found 23,441 marker lines across 11,679 CRs. Common forms included `<End of modified section>` (1,859), `<End of modified section 1>` (1,429), `<< End of changes >>` (1,420), `<< Unchanged sections omitted >>` (1,289), and `< Unchanged sections omitted >` (1,106) |
| **Start of Text Proposal** | The rule that a paragraph containing `=====` starts Text Proposal is unchanged. Earlier paragraphs are already excluded, so the preceding marker is outside this filter |

---

## Step 3: Storage

---

### 3.1 Two chunk types (header and body)

For each CR, create separate header chunks for the reason, summary, and consequences and body chunks for the proposed changes.

- This allows searches for why a change was proposed (header) or what changed (body) independently.

### 3.2 Four chunking strategies

| Strategy | Condition | Output |
| --- | --- | --- |
| A | Body under 100 tokens | One header chunk. Apply `header_min_tokens=20` to header text only. Append the body as `Change text: {body}` to the header before embedding |
| B | Body under 2,000 tokens | One header chunk and one body chunk |
| C | At least 2 headings | One header chunk and one body chunk per section. Start the chunk with the section title. A title without following body text is prepended to the next section that has content, rather than generating its own chunk. Keep the receiving section's number, title, and change classification. Do not merge short sections into neighboring chunks |
| D | 0 or 1 heading and body at least 2,000 tokens | One header chunk and multiple body chunks through `split_by_paragraphs`. Aim for 1,500 tokens. Carry over trailing paragraphs within the `SPLIT_OVERLAP` of 80 tokens. If the last paragraph alone is longer, carry over its last 320 characters. If the next paragraph takes the chunk over the target but the new text excluding overlap is under `MIN_CHUNK_TOKENS` (50), keep it in the same chunk |

All strategies enforce `HARD_MAX` ([P8-V19] tokens). A paragraph exceeding the limit is split by lines or characters. The embedding model [P8-V20] has an 8,192-token limit.

### 3.3 Chunk ID rules

| Chunk type | Pattern | Example |
| --- | --- | --- |
| Header | `{tdocNumber}-header` | R5-196402-header |
| Body | `{tdocNumber}-body-{index:03d}` | R5-196402-body-001 |

### 3.4 Metadata schema

| Field | Type | Description | Example |
| --- | --- | --- | --- |
| chunkId | String | Chunk ID | R5-196402-header |
| tdocNumber | String | TDoc number | R5-196402 |
| specNumber | String | Target specification | 38.521-1 |
| release | String | Target release | Rel-17 |
| chunkType | String | header / body / body_section | header |
| strategy | String | A / B / C / D | B |
| tokenCount | Integer | Token count | 450 |
| category | String | CR category | F |
| clausesAffected | String | Affected clause numbers | 4.6.1, 4.6.3 |
| sectionTitle | String | Section title | |
| hasTables | Boolean | Whether the body includes a table row or table caption line (`TH`) | true |
| hasFigures | Boolean | Whether the body includes a figure caption line (`TF`) | false |
| text | String | Text used for embedding | ... |

> **Body field.** Across all five working groups, the parser JSON and CR chunk vector database payload store the body only in `text`. The loader `01_load_qdrant.py` reads `text` first and falls back to `content` only for older inputs lacking `text`.

### 3.5 Qdrant collection

| Item | Value |
| --- | --- |
| Collection | Working group's CR chunk vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |
| Keyword indexes | chunkType, specNumber, tdocNumber, category, strategy, clausesAffected, release, sectionTitle |
| Integer indexes | tokenCount |

### 3.6 Graph join

```
[Qdrant chunk]                     [Neo4j Phase 4 KG]
tdocNumber: "R5-196402" ──────→ (CR {tdocNumber: "R5-196402"})
specNumber: "38.521-1"                       │
clausesAffected: "6.2.1"                     ├── :MODIFIES → (Spec)
                                             └── :MODIFIES_SECTION → (Section)
```

---

## Step 4: Validation

---

### 4.1 Success criteria

| Criterion | Target | Measurement |
| --- | --- | --- |
| CR DOCX inputs | All input files | [P8-V01] |
| Unique CRs parsed successfully | Successes after deduplication | [P8-V02] |
| Total chunks | Sum of header, body, and body_section | [P8-V03] |
| Qdrant points | One point per chunk | [P8-V13] (= [P8-V03]) |
| Chunk token range | Minimum, maximum, and average | [P8-V14] |
| Parser errors | Below allowed threshold | [P8-V11] |
| Duplicate TDocs skipped | Remove copies of the same CR from different release folders | [P8-V12] |
| CQ Recall@10 | `contains_any` passing criterion | [P8-V15] |
| Graph check K-1 (TDoc to Neo4j) | 100% | [P8-V16] |
| Graph check K-2 (specification to Neo4j) | 100% | [P8-V17] |

### 4.2 Competency questions

Run search CQs after loading Qdrant. The current dataset uses `criteria_gold` for all CQs and does not supply `expected_tdocs`. Construct the gold answers at runtime from Neo4j CR metadata and header payloads without using vector similarity (see the [validation](../step3_validation.md) definition).
In the earlier design, `expected_tdocs` were drawn from the Qdrant top K after confirming relevance, so the earlier recall was not an independent measurement.
The six keyword CQs cover NR carrier aggregation output power, RRC pre-testing, measurement gaps, FR2 beams, RedCap, and V2X sidelink. See [P8-V15] for the historical results.

### 4.3 Measured strategy distribution

The four strategies in §3.2 reflect the distribution of CR sizes. Recorded counts by strategy:

| Strategy | Condition | Measurement |
| --- | --- | --- |
| A | Header only (body under 100 tokens) | [P8-V04] |
| B | Single body chunk (body under 2,000 tokens) | [P8-V05] |
| C | Split by section (at least 2 headings) | [P8-V06] |
| D | Split by token count (0 or 1 heading and body at least 2,000 tokens) | [P8-V07] |

### 4.4 Measured chunk type distribution

There is one header chunk per successfully parsed unique CR ([P8-V02]).

| ChunkType | Description | Measurement |
| --- | --- | --- |
| header | One chunk for reason, summary, and consequences | [P8-V08] |
| body | Body chunks created by Strategy B or D | [P8-V09] |
| body_section | Chunks split by heading in Strategy C | [P8-V10] |

### 4.5 Measured specNumber coverage

Count distinct specifications affected by CRs after correcting `specNumber` against Phase 4. In the recorded procedure, TDocs without a Phase 4 entry had an empty value.

| Item | Measurement |
| --- | --- |
| Distinct `specNumber` values after Phase 4 correction | [P8-V18] |

> **Cause of empty values.** The 4,899 empty values in [P8-V18] came from TDoc IDs that were absent from Phase 4's `cr_documents.json` and could not be mapped to `specNumber`. These TDocs were outside Phase 4's parser coverage, recorded in its Appendix A. The vectors were present in Qdrant, but their `specNumber` payload was an empty string, so a `specNumber` filter excluded the affected records. The count alone does not measure overall search quality.

**Empty values (audit issue E-12):**

| Item | Value | Evidence |
| --- | --- | --- |
| Unique CRs parsed in Phase 8 | 26,333 | [P8-V02] |
| CRs parsed in Phase 4 (`cr_documents.json`) | 26,328 | Phase 4 Appendix A [P4-V01]. The 4,899 empty values in [P8-V18] were measured against an earlier parser output with 23,109 entries. Measure again against the current parser output when reloading Phase 8 |
| CRs with empty `specNumber` values | 4,899 | [P8-V18] footnote |
| Share of Phase 8 unique CRs with empty values | 0.16% (41 / 26,333) in the parser output then available; 21.3% (4,899 / 22,957) in the input for the earlier load | Chunk file measurements |

---

## Appendix A: Baseline measurements

| ID | Item | Measurement | Notes |
| --- | --- | --- | --- |
| P8-V01 | CR DOCX files (`derived`, covers excluded) | 34,678 (plus 17 unconverted .doc files) | |
| P8-V02 | Unique CRs parsed successfully | 26,333 | |
| P8-V03 | Total chunks | 158,530 | |
| P8-V04 | Strategy A (header only) | 642 | |
| P8-V05 | Strategy B (single chunk) | 22,272 | |
| P8-V06 | Strategy C (split by section) | 109,396 | |
| P8-V07 | Strategy D (split by token count) | 26,220 | |
| P8-V08 | ChunkType header | 26,333 | |
| P8-V09 | ChunkType body | 32,132 | |
| P8-V10 | ChunkType body_section | 100,065 | |
| P8-V11 | Parser errors | 4 (IRM-encrypted) | |
| P8-V12 | Duplicate TDocs skipped (same CR in multiple release folders) | 7,038 | |
| P8-V13 | Qdrant points | 113,183 (earlier parser input loaded; measure again on reload) | |
| P8-V14 | Body tokens (min, max, average) | 8 / 6,202 / 1,712 | |
| P8-V15 | CQ results (Phase B) | 6/6 PASS (100%) | |
| P8-V16 | CQ Phase C K-1 (TDoc to Neo4j) | 100/100 PASS | |
| P8-V17 | CQ Phase C K-2 (specification to Neo4j) | **60/60 PASS (100%)** | |
| P8-V18 | Distinct `specNumber` values after Phase 4 correction | 61 (plus 41 CRs with empty values) in the parser output then available. The Qdrant payload held the earlier output, with 60 distinct values and 4,899 empty values. Measure again on reload | |
| P8-V19 | HARD_MAX | 6,500 tokens | `01_parse_cr_chunks.py` calls the shared `enforce_hard_max` for each CR's (TDoc's) list of chunks before saving them (`_harden_per_cr`). A paragraph over the limit is split by lines or characters. RAN5 chunks have no CR cover header to reattach to each part. No saved chunks exceeded the limit (maximum `tokenCount` 6,499). Original record: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P8-V20 | EMBEDDING_MODEL | `BAAI/bge-m3` | Selected model. Maximum 8,192 tokens |

---

## Appendix B: Issues and correction history

### B.1 Incorrect specNumber extraction (864 reduced to 60)

- **Problem.** The initial implementation used the `^\d{2}\.\d{3}$` regex to extract `specNumber` from the CR body. RAN5 CRs frequently use a format in which a five-digit number follows a `R5-xxxxx` TDoc number, causing repeated partial matches with the `xx.xxx` pattern. The payload incorrectly stored **pieces of TDoc identifiers** as the affected specification numbers.
- **Scope.** The error affected the Qdrant `specNumber` payload field, not vectors or body text. It introduced false matches for searches using a `specNumber` filter (K-2 in P8-V17).
- **Count.** The correction brought 864 distinct specification numbers down to 60, a reduction of about 93%. The other 804 were spurious values produced by the regex.
- **Correction.** Use the TDoc-to-`specNumber` mapping in Phase 4's `cr_documents.json` as the reference. Update only the Qdrant payload, preserving vectors and text without re-embedding.
- **Remaining empty values.** See the §4.5 footnote for the 4,899 TDocs missing from Phase 4.
- **Prevention.** Prefer structured Phase 4 CR parser output (`cr_documents.json`) to regex extraction.

### B.2 Metadata sources and earlier counts

The current parser prefers input paths recorded by Phase 4. After reading the form and body, it takes `tdoc_number`, `spec_number`, and `release` from the corresponding Phase 4 record when available. If the record or value is missing, it retains the value read from the document. See input selection and the correction after `reader.read` in `01_parse_cr_chunks.py`. This differs from clearing the specification number solely because a TDoc is absent from the Phase 1 TDoc List.

The table preserves an earlier measurement, distinct from the other measurements in §4.5, Appendix A, and the later comparison at the start of this page.

| Metric | Phase 4 record | Phase 8 record |
| --- | --- | --- |
| Unique CRs parsed successfully | 23,130 | 22,957 (difference of 173) |
| `reasonForChange` coverage | 23,026 / 23,130 (99.6%) | Not measured |
| `specNumber` coverage | Not measured | 18,058 / 22,957 (78.7%, 4,899 empty) |
| Duplicate TDocs skipped | — | 6,468 in the earlier P8-V12 record |

Change reason field coverage and specification number mapping coverage measure different things. To diagnose a mismatch, compare input paths, identifiers, parser fields, and payloads from the same run.
