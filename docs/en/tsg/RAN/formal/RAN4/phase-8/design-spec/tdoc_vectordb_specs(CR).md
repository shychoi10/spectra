# Current implementation and artifact comparison

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-8/design-spec/tdoc_vectordb_specs(CR).md)

The baseline, validation criteria, and earlier measurements below remain as recorded. See the [README](../README.md) for current status and [validation](../step3_validation.md) for the checks. Expected design benefits are distinct from measured retrieval quality. The 60% CQ Recall@10 target in the earlier §4.1 belongs to the original design. Current search CQs use `criteria_gold` as defined in [validation](../step3_validation.md).

The current files contain 200,945 chunks and Qdrant contains 199,684 points. The prior generation matched by text and had no file-only or Qdrant-only IDs. That comparison has not been repeated on the current files. Two chunks contain fewer than 50 body tokens. No chunk is missing `tdocNumber`, `specNumber`, `crNumber`, or `text`. Search CQs were rerun using `criteria_gold` on the `ran4_cr_chunks` collection as it existed at the time. LLM relevance evaluation was not rerun.

The following are measurements against the current files. The figures in Appendix A below describe the earlier parser output. [P8-V01] is 13,952 identified CRs. The current parser prefers Phase 4 records over filenames (only 13,556 are identifiable from the filename regex alone). Of 14,155 DOCX inputs, 203 are direct TSG submissions without CR identifiers. [P8-V02] is 200,945 chunks (13,984 header and 186,961 body). Eleven CRs had large headers split into multiple chunks, giving 32 more header chunks than CRs. Thus, H-1 in §4.5 refers to the number of CRs with at least one header chunk. At the CR level, [P8-V03] through [P8-V06] count 106 instances of Strategy A, 5,967 of B, 6,656 of C, and 1,223 of D (13,952 total). [P8-V07] is 0 parser errors. [P8-V08] is 256,420,155 body tokens. [P8-V09] is 1,372 body tokens per chunk on average. [P8-V10] is 199,684 points. [P8-V12] is zero chunks over the limit (maximum `tokenCount` of 6,499). [P8-V13] is BAAI/bge-m3. The search CQs [P8-V11] returned 5/5 PASS under `criteria_gold`, with 0 FAIL and 0 not_testable. One criterion, RAN4-CR-CQ-002, was amended after looking at results. Graph checks returned 3 PASS and 2 WARN. See [validation](../step3_validation.md) for each CQ's population, `k_min`, and hit count. These token counts use `tokenCount` in the saved output, measured with the embedding tokenizer. Parser log totals instead estimate tokens by dividing the character count by 4 before applying HARD_MAX.

The earlier dataset chose expected CRs from semantic search candidates, so its recall was not an independent retrieval measure. The current dataset evaluates all five CQs using `criteria_gold` without a list of expected hits. Gold answers come from Neo4j CR metadata and header payloads at runtime, independently of vector similarity. RAN4-CR-CQ-002 is separately marked `amended_post_hoc` because its criterion changed after reviewing sample results. K-01 checks for a CR node for every TDoc, and a node with only the `Tdoc` label does not count. K-02 counts duplicate specification rows across releases. K-03 scopes a clause by the longest matching Phase 7 specification prefix, which includes hyphenated TS numbers such as `38.101-1`. It takes up to 20 clauses from the set and reads only a limited number of points in its prefix fallback. K-05 samples up to the first 10 CRs for `38.` specifications. It passes if the sample is nonempty and every sampled CR has a `MODIFIES_SECTION` relationship. K-01, K-02, and K-04 pass if there is at least one key to check and all keys are found. K-03 passes if at least one clause remains after the design exclusions and all checked clauses are found. These checks are not a completeness audit of all edges or a check of semantic equivalence for any specific clause. The current overall clause count includes hyphenated TS numbers by matching them against Phase 7's specification list.

---

# phase-8: CR VectorDB Construction (RAN4)

## Step 0: Background

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase 4 | CR metadata (reason, summary, specification and section relationships) | Does not support searching proposed text changes |
| Phase 6 | Semantic search of TDoc text | Does not specifically search CR changes |
| **Phase 8** | **CR text (header and body)** | — |

### 0.2 What this phase adds

| Available before Phase 8 | Added in Phase 8 |
| --- | --- |
| Search CR reason and summary metadata (Phase 4) | Semantic search of the proposed changes |
| Identify sections that a CR modifies (Phase 4) | Search why a change was proposed and what was changed together |
| Search TDoc text (Phase 6) | Search CR headers and bodies separately |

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
│                 │         │ ran4_cr_chunks   │
└─────────────────┘         └──────────────────┘
```

### 0.4 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 4 CR knowledge graph | Required | CR metadata (reason, summary, specification) |
| Phase 3 section knowledge graph | **Required for graph joins** (optional for chunking and embedding alone) | Trace CR changes to sections and validate `sectionId` values |
| Phase 7 TS vector database | **Required for cross-database search only** (optional otherwise) | Search from CR changes to TS body text |

**R-J8: Dependency on section IDs**

- The Phase 8 `sectionId` metadata field in body chunks (§3.4.2) **reuses** the Phase 3 format `{specNumber}-{sectionNumber}`.
- Chunking, embedding, and Qdrant loading can run before loading Phase 3. The following uses still require the graph:
  - Checking that `sectionId` values refer to actual Section nodes requires the Phase 3 graph.
  - Joins between the graph and vector database for CR-to-section searches (see mapping in §3.7.1) **require Phase 3 Section nodes**.
- Thus, Phase 3 is optional for building the Phase 8 vector index, but **required for any downstream use involving graph joins**.

### 0.5 RAN4 characteristics

| Characteristic | RAN4 | Design consequence |
| --- | --- | --- |
| CR inputs | Phase 4 CRPack and CR counts (see [P4-V*]) | Large corpus |
| TDoc prefix | **`R4-\d{7}`** | Seven-digit TDoc pattern |
| Specification number pattern | **`38\d{3}(-\d)?`** | Includes hyphenated numbers such as 38.101-1 |
| Neo4j port | **7690** | Configure through environment variables |
| Collection | **Working group's CR chunk vector database** | Uses a working-group prefix |
| Domain | **RF and EMC CRs** | Mainly changes to band requirements |

---

## Step 1: Objectives and scope

---

### 1.1 Objectives

| Item | Description |
| --- | --- |
| Primary objective | Semantic search of CR changes (header and body) |
| Intended users | Standards engineers and intellectual property specialists |
| **Scope** | **RAN4 CRs across five releases (all Phase 4 CRs; see [P4-V*])** |

### 1.2 Search scenarios

### Scenario 1: Find why a change was proposed (header)

| Example question | Expected result |
| --- | --- |
| "Why did a CR add an FR2 band?" | Header chunks with the reason and summary |
| "Why were the RRM measurement requirements revised?" | Related content from Reason for change |

### Scenario 2: Find the proposed change (body)

| Example question | Expected result |
| --- | --- |
| "What changed when band n87 was added in 38.101-1?" | Body chunks from Text Proposal |
| "What changed in the OTA test procedure?" | Relevant changes from body chunks |

### Scenario 3: Search the header and body together

| Example question | Expected result |
| --- | --- |
| "Why was this band added, and what was changed?" | Return both the header (why) and body (what changed) |

---

### 1.3 Inclusion and exclusion

| Include | Exclude |
| --- | --- |
| CR header (Reason, Summary, Consequences) | Cover sheet (RP-xxx_cover.docx) |
| CR body (Text Proposal) | CR Form metadata fields such as Category and Release, separate from the chunk text |
| Table and equation text | Documents without a CR identifier in either the Phase 4 records or filename |
| | Image binaries |
| | Unmarked sections in CRs with tracked changes, subject to the exceptions below |

> If a CR has tracked insertions, deletions, moves, or formatting changes, an unmarked section may be copied standards text included only to show where a change belongs. Exclude such sections from Strategy C body chunks (`cr_revision_marks`). Keep all sections in CRs with no tracked changes. In tracked CRs, keep sections named in the cover's Clauses affected field, their ancestors and descendants, and sections with directly underlined or struck-out text that marks a manual edit. Always keep text preceding the first heading. Strategies B and D are unchanged. The check ignores text color and highlighting, which routinely appear in ASN.1, references, and omission markers. For each CR, `unchangedSectionsOmitted` in `parse_stats.json` records omitted sections by `tdocNumber`, `specNumber`, and section number. The chunk metadata field of the same name records their count.
>
> In a random sample of 60 CRs from this working group, 15 CRs omitted 395 sections. These were copied sections, title-only parent sections, and change markers. An unchanged table caption formatted as a heading in `R4-1712003` was also omitted.

---

## Step 2: Data sources

---

### 2.1 Source documents

| Item | Description |
| --- | --- |
| CR DOCX | CR input directory with subdirectories by release, TSG, and RP |
| Total files | Phase 4 CR input count (see [P4-V*]) |
| Release | Rel-15, 16, 17, 18, 19 |
| Filename pattern | `{specNum}_CR{num}_(Rel-{N})_R4-{7digit}.docx` |

### 2.2 Filename regex (RAN4-specific)

The filename is a fallback identifier. The current parser prioritizes Phase 4 records, including choosing the Phase 4 file when multiple copies of the same CR are available.

```
(\d{5}(?:-\d)?)_CR(\d+(?:r\d+)?)_\(Rel-\d+\)_\s*(R4-\d{7})
```

- `\d{5}(?:-\d)?` matches `specNumber` values such as 38133 or 38101-1.
- `R4-\d{7}` matches a seven-digit RAN4 TDoc number.

### 2.3 Phase 4 metadata

| Source | Location | Description |
| --- | --- | --- |
| cover_sheets.json | CR parser output directory | CRPack (see [P4-V*]) |
| cr_documents.json | CR parser output directory | CR (see [P4-V*]) |

---

## Step 3: Storage

---

### 3.1 Two chunk types (header and body)

For each CR, create separate header chunks for the reason, summary, and consequences and body chunks for the proposed changes.
- Search why a change was proposed using the header, and what changed using the body.

### 3.2 Four chunking strategies

| Strategy | Condition | Output | Count |
| --- | --- | --- | --- |
| A | Body under 100 tokens | One header chunk | [P8-V03] |
| B | Body under 2,000 tokens | One header and one body chunk | [P8-V04] |
| C | At least two headings | One header and multiple body chunks, split by section | [P8-V05] |
| D | Zero or one heading and body at least 2,000 tokens | One header and multiple body chunks, split by token count | [P8-V06] |

### 3.3 chunkId

- Header: `{tdocNumber}-header`
- Body: `{tdocNumber}-body-{index:03d}` (index starts at 000).
- HARD_MAX fragments: append `-{n:03d}` to the parent ID, starting at 001 or the next available number if the ID exists. Examples: `{tdocNumber}-header-001` and `{tdocNumber}-body-002-001`.

> **E-7: CRs indexed in both the Phase 6 TDoc and Phase 8 CR collections**
> - **What is indexed.** A CR TDoc's Text Proposal is indexed in its working group's Phase 6 TDoc collection (`chunkId` uses `{tdocNumber}-{idx:03d}`). Its header and body are also indexed in the working group's Phase 8 CR collection using the four strategies. Both collections contain the same `tdocNumber`.
> - **Why.** Phase 6 supports searches for TDoc context, while Phase 8 supports searches over structured CR changes. The collections serve complementary purposes.
> - **Combining search results.** Prefer Phase 8 for CR-specific queries about reason, summary, or strategy. Prefer Phase 6 for agenda and meeting context. Deduplicate combined results by `tdocNumber` and display Phase 8 metadata such as `crNumber`, `sectionId`, and `strategy` first.
> - **Keeping collections in sync.** When rerunning Phase 10 or 11, update both the working group's TDoc and CR collections together. Updating only one can leave inconsistent results.
> - **Related design.** See the corresponding block in Phase 6 §3.1.

### 3.4 Qdrant collection

| Item | Value |
| --- | --- |
| Collection | Working group's CR chunk vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |

---

## Step 4: Validation

---

### 4.1 Success criteria

| Criterion | Target |
| --- | --- |
| Parsing success rate | At least 95% |
| Chunks in the expected token range | At least 90% |
| CQ Recall@10 | ≥60% |

### 4.2 CQ

After loading Qdrant, run search CQs independently designed from the Neo4j graph. The current dataset uses `criteria_gold` for every CQ without an expected list (`expected_tdocs`). Gold answers come from Neo4j CR metadata and header payloads at runtime without using vector similarity. See [validation](../step3_validation.md).
The earlier design chose `expected_tdocs` using Neo4j keyword matches on CR `reasonForChange` and `summaryOfChange`.

### 4.3 Recorded parser measurements

| Item | Value |
| --- | --- |
| CR inputs | [P8-V01] (inputs identified by filename) |
| Parser errors | [P8-V07] |
| Total chunks | [P8-V02] (header and body) |
| Total body tokens | [P8-V08] |
| Mean tokens per body chunk | [P8-V09] |
| Qdrant | [P8-V10] |
| CQs | [P8-V11] (the historical design notes similar text across different CRs) |

---

## Step 2: Data sources in detail

---

### 2.1 Specifications modified by RAN4 CRs

| TS | Domain |
| --- | --- |
| 38.101-1 | FR1 UE TX/RX |
| 38.101-2 | FR2 UE TX/RX |
| 38.101-3 | Range 1/2 interworking UE RF |
| 38.101-4 | Performance |
| 38.101-5 | NTN UE |
| 38.104 | BS TX/RX |
| 38.133 | RRM requirements |
| 38.141-1/2 | Base station conformance |
| 38.151–195 | OTA, performance, and IAB |
| Other (38.176, 38.181, etc.) | Associated specifications |

### 2.2 Typical CR structure

| Part | Contents | Chunk |
| --- | --- | --- |
| Cover Sheet (CR Form) | Metadata (Title, Source, Category, etc.) | Graph only |
| Reason for change | Reason for change | Header |
| Summary of change | Summary of change | Header |
| Consequences if not approved | Effect of not approving | Header |
| Clauses affected | Affected clause numbers | Body metadata |
| Other comments | Additional comments | Header |
| === Boundary between Parts 1 and 2 === | | |
| Text Proposal | Proposed changes (zero or more headings) | Body |

### 2.3 Boundary between Parts 1 and 2

The parser uses the CR Form tables to separate Part 1 (metadata) from Part 2 (proposed changes). Part 1 includes the last table with Reason for change or Summary of change, plus any subsequent Other specs, Change history, or revision history tables. Part 2 begins with the next element (`find_last_form_table_index`). The following dash-prefixed forms mark changes inside Part 2 rather than separating it from Part 1:

| Marker | Regex | Description |
| --- | --- | --- |
| next change | `^-{2,}\s*next\s+change` | Start of a change |
| unchanged | `^-{2,}\s*unchanged` | Unchanged region |
| first change | `^-{2,}\s*first\s+change` | First change |
| start of change | `^-{2,}\s*start\s+of` | Start of a change |
| end of change | `^-{2,}\s*end\s+of` | End of a change |
| new clause | `^-{2,}\s*new\s+clause` | New clause |

> The parser uses these forms only to recognize change markers through `MARKER_RE`. It excludes marker paragraphs and rows from the change body chunks (§2.6.4).

---

### 2.4 Part 2 structure: Proposed changes

### 2.4.1 Heading structure

Two kinds of headings occur in Text Proposal:
1. **Style-based**, including `Heading 1` and `Heading 2`.
2. **Number-based**, such as `5.2.3` and `8.1.1.1`, identified by a regex.

### 2.4.2 CRs without headings

A CR without headings uses Strategy A (under 100 tokens), B (under 2,000 tokens), or D (at least 2,000 tokens), depending on body length.

---

### 2.5 Change body token distribution

Body length and structure determine the strategy. Short bodies use the header-only Strategy A. Ordinary bodies fit in one chunk under Strategy B. Large bodies use Strategy C to split by section or Strategy D to split by token count. See Appendix A for measured counts by strategy.

### 2.5.1 Body token counts

- **Total body tokens**: [P8-V08]
- **Mean body tokens per chunk**: [P8-V09]

---

### 2.6 Special elements

### 2.6.1 Equations

| Element | Handling |
| --- | --- |
| Equations (OMML) | Convert to linear notation in place within a paragraph or table cell |
| Equation objects (OLE, Equation Editor 3, or MathType) | Decode MTEF and convert to linear notation. If decoding fails or the decoded characters differ from those in the preview image, use the preview's characters. Skip a preview that does not depict an equation |
| Deleted equations | Keep equations inside `w:del` with the deleted text between `[DEL]…[/DEL]` markers (§2.6.3) |
| Surrounding prose | Include text such as "where X is..." and "The value is given by..." |
| Section titles | Omit equations from titles (§2.6.3) |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in place in the change body chunks using `docx_text.chunk_text(deleted=MARK)`. Equations within a tracked deletion appear inside `[DEL]…[/DEL]` with the deleted text |
| **Rationale** | An identifier that occurs only in an equation would otherwise be absent from the chunks. The sample comprised 300 of the 14,157 CR files selected by `collect_cr_files`, sampled at every 47th path in lexical order. Equations appeared in 99 files. Of the 4,993 non-deleted equations (3,049 OMML and 1,944 equation objects), 4,482 contained a subscripted or superscripted identifier. Of those equations, 2,708 contained at least one such identifier that did not occur elsewhere in that file's prose, tables, footnotes, or endnotes. Of the 1,086 identifiers counted by document, 742 (68.3%) occurred only in equations. In `37941_CR0013r2_(Rel-15)_R4-2017683.docx`, which contains 366 equations, the corresponding count was 124 of 191. The sample also had 24 deleted OMML equations and 114 deleted equation objects, kept between `[DEL]…[/DEL]` markers. Including equations makes chunks with definitions and computations searchable by these identifiers |
| **Measurement** | An identifier counted as appearing outside equations if its characters occurred as a substring after removing whitespace, or if its linear representation occurred as written. This gives a conservative count of equation-only identifiers. The scan covered the full documents, including equations in CR Form tables and outside the change body |
| **Storage** | Equation text appears only in the chunk body. No separate equation file is written |

### 2.6.2 Tables

RAN4 CRs contain numerous **band requirement tables**, including:
- Maximum output power tables
- Spurious emission tables
- Band combination tables for CA and DC

| Element | Handling |
| --- | --- |
| Text extraction | Include text from individual cells in the chunk |
| Header preservation | Keep column headers for context |
| Captions | Extract forms such as "Table N: ..." |

### 2.6.3 Tracked insertions and deletions

| Item | Description |
| --- | --- |
| **Decision** | Include inserted and deleted text in the change body. Mark deleted text with `[DEL]…[/DEL]` |
| **Reading** | Read body and table cell paragraphs with `docx_text.chunk_text(deleted=MARK)`. Include text in `w:ins` directly. Keep text in `w:del` in its original position between `[DEL]…[/DEL]` markers, including any equations |
| **Deleted table rows** | Mark the cell text of an entire deleted row once with `[DEL]…[/DEL]` when its row properties include `w:trPr/w:del`. Use `docx_text.table_rows(deleted=MARK)` |
| **Titles** | Read section titles without deleted text or equations. If that gives an empty title, as in a completely deleted section, include the deleted text |
| **End of the form** | When checking for an empty paragraph after the CR Form table, ignore deleted text and equations through `docx_text.paragraph_text(math=False)` |
| **Mismatched tags** | If the XML cannot be read because of an unmatched closing tag, use `docx_text.repair_tag_balance` to remove it and retry |
| **Rationale** | Deleted text shows the state before the CR. If only inserted text is indexed, the chunk lacks what the new text replaced |
| **Metadata** | There is no per-block `changeType` field for insertions, deletions, or unchanged text. Identify deletions from `[DEL]…[/DEL]` in chunk text |

### 2.6.4 Change markers

| Item | Description |
| --- | --- |
| **Decision** | Omit markers for the start, end, or omission of changes, such as `<End of modified section 1>` and `<< Unchanged sections omitted >>`, from the change body chunks. Apply `_is_change_marker` to paragraphs, anchored text boxes, and table rows |
| **Rules** | Use the RAN1 Phase 8 rules, including dashes, word matches, associated words, joined forms, clause numbers, `omit`, forms retained as body text, and rows. See [RAN1 CR design specification](../../../RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md) §2.7 |

---

### 2.7 Phase 4 ontology mapping

| Phase 4 graph | Phase 8 chunk metadata |
| --- | --- |
| CR.tdocNumber | tdocNumber |
| CR.crNumber | crNumber |
| CR.reasonForChange | Header chunk body |
| CR.summaryOfChange | Header chunk body |
| CR.clausesAffected | clausesAffected (array) |
| CR.targetRelease | release |
| CR.workItemCode | workItem |
| CR.affectsCoreSpec | spec |
| CR.affectsTestSpec | testSpec (optional) |

---

## Step 3: Storage in detail

---

### 3.1 Chunk units

### 3.1.1 Principles

Each CR is divided into **a header and a body**. The final numbers of header and body chunks include any HARD_MAX splits:
- **Header**: Reason, summary, and consequences (the intent of the change).
- **Body**: Text Proposal (the proposed changes).

### 3.1.2 Differences from Phase 7

| Item | Phase 7 (TS) | Phase 8 (CR) |
| --- | --- | --- |
| Unit | Section | Separate header and body |
| Metadata per chunk | sectionId | tdocNumber and crNumber |
| Search pattern | Section body | Intent and substance of a change |

---

### 3.2 Four chunking strategies (measured for RAN4)

### Strategy A: Header only ([P8-V03], body under 100 tokens)
- The body is too short for a separate chunk.
- Output: one header chunk.
- Append the body, under 100 tokens, to the header as `Change text: {body}` before embedding. Also retain the whole body in `bodySnippet`. Omitting change markers from the body token count can move short CRs from B to A (for example, R4-1913520). Appending the body keeps those changes searchable.

### Strategy B: Single body chunk ([P8-V04], body under 2,000 tokens)
- The body is small enough to keep intact.
- Output: one header and one body chunk.

### Strategy C: Split by section ([P8-V05], at least two headings)
- The body has a recognizable section structure.
- Output: one header and multiple body chunks, split by section.

### Strategy D: Split by token count ([P8-V06], zero or one heading and body at least 2,000 tokens)
- The body is large and has at most one heading.
- Output: one header and multiple body chunks of around 2,000 tokens.

---

### 3.3 Chunk size limits

| Item | Value | Notes |
| --- | --- | --- |
| Header limit | Apply HARD_MAX | Split if needed while retaining reason, summary, and consequences |
| Minimum body | 100 tokens | Use Strategy A below this size |
| Body maximum (Strategy B) | 2,000 tokens | Use C or D above the threshold |
| Target body chunk size (D) | 2,000 tokens per chunk | |
| Overlap | 200 tokens (`SPLIT_OVERLAP`) | Carry over trailing paragraphs within 200 tokens of the end. If the last paragraph alone is longer, carry over only its final 800 characters |
| Minimum new text after a split | 50 tokens (`MIN_CHUNK_TOKENS`) | When a new paragraph would exceed the target, do not split if the new text after excluding overlap is below this limit. This applies to `split_by_tokens` for oversized Strategy C sections and Strategy D |
| HARD_MAX | [P8-V12] tokens | Apply `_harden_keep_prefix` separately to header and body lists for each TDoc. Where no chunk exceeds the limit, use the shared `enforce_hard_max` results unchanged. For an oversized chunk, remove its CR prefix (header `[CR x for spec]`, body `[CR x …]`). If it has a title, the prefix includes `[CR x for spec] Title` and the second line for the strategy (B `Clauses affected: …`, C `Section …`, or D `Part i/N`). Subtract its token count from the limit, split the body with the shared function (using lines or characters if one paragraph is too large), and reattach the prefix to each fragment. Append `-NNN` to the parent ID, using the next available number if necessary. Renumber `chunkIndex` and `totalChunks` across the list and update Strategy D's `Part i/N` to the final body position and count. If reattaching the prefix leaves a fragment over the limit, reduce the body budget by the excess and split again |
| EMBEDDING_MODEL | [P8-V13] | 8,192-token model limit |

---

### 3.4 Metadata schema

### 3.4.1 Shared metadata (all chunks)

| Field | Type | Description | Example |
| --- | --- | --- | --- |
| chunkId | String | Chunk ID | R4-2104450-header |
| tdocNumber | String | TDoc number | R4-2104450 |
| crNumber | String | CR number | CR1234 |
| specNumber | String | Target specification | 38.101-1 |
| chunkType | String | header / body | header |
| strategy | String | A / B / C / D | B |
| tokenCount | Integer | Token count | 450 |

### 3.4.2 Additional body metadata

| Field | Type | Description |
| --- | --- | --- |
| clausesAffected | Array[String] | Affected clause numbers, for example ["5.2.1", "5.2.2"] |
| sectionIds | Array[String] | Join keys for affected clauses, for example ["38.101-1-5.2.1"] |
| chunkSectionId | String | Section key represented by this Strategy C chunk |
| sectionTitle | String | Section title |
| chunkIndex | Integer | Body chunk position |
| totalChunks | Integer | Total body chunks |

### 3.4.3 Additional header metadata

| Field | Type | Description |
| --- | --- | --- |
| bodySnippet | String | Excerpt from the change body (the complete body for Strategy A) |
| crPackId | String | CRPack chosen by Phase 4 |
| tsgMeeting | String | TSG meeting of the selected package |

Store reason, summary, and consequences as labeled text in `text`, not separate camelCase fields. The table above describes the parser's `CRChunk` fields. See the chunk examples in §3.8.

---

### 3.5 Chunk ID rules

| Chunk type | Pattern | Example |
| --- | --- | --- |
| Header | `{tdocNumber}-header` | R4-2104450-header |
| Body | `{tdocNumber}-body-{index:03d}` (starting at 000) | R4-2104450-body-000 |
| HARD_MAX fragment | `{parent chunkId}-{n:03d}` (starting at 001) | R4-2104450-header-001 |

> Strategy A generates a header only.
> Strategy B generates one body chunk, `body-000`.
> Strategies C and D generate multiple body chunks, `body-000`, `body-001`, and so on.

---

### 3.6 Qdrant collection design

| Item | Value |
| --- | --- |
| Collection | Working group's CR chunk vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |
| Indexes | tdocNumber, crNumber, spec, release, chunkType |

---

### 3.7 Graph join

```
[Qdrant chunk]                      [Neo4j Phase 4 KG]
tdocNumber: "R4-2104450" ──────→ (CR {tdocNumber: "R4-2104450"})
crNumber: "CR1234"                          │
spec: "38.101-1"                            ├── :AFFECTS_CORE_SPEC → (Spec)
clausesAffected: ["5.2.1"]                  ├── :MODIFIES_SECTION → (Section)
sectionId: ["38.101-1-5.2.1"]              └── :BELONGS_TO_CR_PACK → (CRPack)
```

### 3.7.1 sectionId mapping

Combine `clausesAffected` (for example, "5.2.1") and `spec` (for example, "38.101-1") to get a `sectionId` such as "38.101-1-5.2.1".

Join directly to the Phase 3 Section node and use the result to retrieve section text from the Phase 7 TS vector database.

---

### 3.8 Chunk examples

### Header chunk example

```json
{
  "chunkId": "R4-2104450-header",
  "chunkType": "header",
  "tdocNumber": "R4-2104450",
  "specNumber": "38.101-1",
  "crNumber": "CR0123",
  "category": "F",
  "workItem": "NR_redcap-Core",
  "meeting": "RAN4#98-e",
  "source": "(submitting company)",
  "title": "(CR title)",
  "clausesAffected": ["5.2.1.4", "5.2.1.5"],
  "sectionIds": ["38.101-1-5.2.1.4", "38.101-1-5.2.1.5"],
  "chunkSectionId": "",
  "chunkIndex": 0,
  "totalChunks": 0,
  "strategy": "B",
  "bodySnippet": "(start of the body)",
  "crPackId": "RP-210000",
  "tsgMeeting": "RAN#92",
  "text": "[CR CR0123 for 38.101-1]\nReason for change: Half-duplex FDD switching time...\nSummary of change: Add switching time requirement for RedCap UE...\nConsequences if not approved: RedCap UE performance unclear",
  "tokenCount": 234
}
```

### Body chunk example (Strategy C)

```json
{
  "chunkId": "R4-2104450-body-001",
  "chunkType": "body",
  "tdocNumber": "R4-2104450",
  "specNumber": "38.101-1",
  "crNumber": "CR0123",
  "category": "F",
  "workItem": "NR_redcap-Core",
  "meeting": "RAN4#98-e",
  "source": "(submitting company)",
  "title": "",
  "clausesAffected": ["5.2.1.4", "5.2.1.5"],
  "sectionIds": ["38.101-1-5.2.1.4", "38.101-1-5.2.1.5"],
  "chunkSectionId": "38.101-1-5.2.1.4",
  "chunkIndex": 1,
  "totalChunks": 3,
  "strategy": "C",
  "bodySnippet": "",
  "crPackId": "",
  "tsgMeeting": "",
  "text": "[CR CR0123 for 38.101-1] (CR title)\nSection 5.2.1.4\n(Text Proposal body)",
  "tokenCount": 1450
}
```

---

## Step 4: Validation

---

### 4.1 Validation objective

| Item | Description |
| --- | --- |
| Objective | Verify that the search scenarios in Step 1 work |
| Method | Test cases for each CQ scenario, metadata filter tests, and graph consistency checks |

### 4.2 Success criteria

| Metric | Criterion |
| --- | --- |
| Search CQs | PASS under `criteria_gold` (defined in [validation](../step3_validation.md)). The older Recall@10 criterion of at least one expected CR is not used |
| Metadata accuracy | 100% (required) |
| Graph join | `sectionId` matches a Section node |

### 4.3 CQ scenarios: Original expected-result design

| # | Scenario | Verification method | Selection of expected results |
| --- | --- | --- | --- |
| CQ-001 | Adding an FR2 band | Vector search alone | Neo4j: CR.reasonForChange CONTAINS 'FR2' |
| CQ-002 | Changes to RedCap RF requirements | Vector search alone | Neo4j: CR.reasonForChange CONTAINS 'RedCap' |
| CQ-003 | Changes to NTN UE requirements | Vector search and metadata | Neo4j: spec=38.101-5 + CONTAINS 'NTN' |
| CQ-004 | Changes to OTA test procedures | Vector search alone | Neo4j: CR.reasonForChange CONTAINS 'OTA' |
| CQ-005 | Header and body matching | Verify the two chunk types | Filter on chunkType |

The current `criteria_gold` decision follows the [validation guide](../step3_validation.md). See the opening measurements note for how to read results using the earlier expected lists and any criterion amended after the fact.

> See [P8-V11] for recorded CQ counts. Earlier runs returned some FAIL where CR change texts were very similar.

### 4.4 Metadata filters

| Test | Filter | Expected |
| --- | --- | --- |
| F-1 | specNumber="38.101-1" | All results from that specification |
| F-2 | release="Rel-18" | Only that release |
| F-3 | chunkType="header" | Only header chunks |
| F-4 | strategy="C" | Only chunks split by section |

### 4.5 Validate the header and body structure

Count chunks after HARD_MAX splitting separately from distinct CRs:

| Check | Method |
| --- | --- |
| H-1 | Number of distinct CRs with at least one header chunk = [P8-V01] |
| H-2 | Number of distinct CRs with a body chunk = total number of CRs using B, C, or D |
| H-3 | At least one header per `tdocNumber` and no duplicate IDs introduced by HARD_MAX splitting |
| H-4 | Number of body chunks per `tdocNumber` follows the strategy |

### 4.6 Validate chunk counts by strategy

| Check | Method |
| --- | --- |
| S-1 | Strategy A chunks = [P8-V03] (header only) |
| S-2 | Strategy B chunks = [P8-V04] (one header and one body) |
| S-3 | Strategy C chunks ≥ [P8-V05] × 2 (header and one or more body chunks) |
| S-4 | Strategy D chunks ≥ [P8-V06] × 2 (header and one or more body chunks) |

---

## Appendix A: Baseline measurements

| ID | Item | Measurement | Notes |
| --- | --- | --- | --- |
| P8-V01 | CR inputs (identified by filename) | 12,266 | Count matching `R4-\d{7}` in the filename. This was 23 fewer than the 12,289 unique CRs successfully parsed for Phase 4 [P4-V01]. Phase 4 identified CRs from document content, whereas Phase 8 then counted only files whose filenames matched `R4-\d{7}` before loading the vector database. Phase 4 included 23 files with nonstandard names such as RP-XXXXXX and 38817-XX_CR. See the original error list in `vectordb/parsed/cr/RAN4/parse_stats.json` |
| P8-V02 | Total chunks | 108,821 | 11,734 header and 97,087 body |
| P8-V03 | Strategy A | 62 | body < 100 tok |
| P8-V04 | Strategy B | 4,989 | body < 2K tok |
| P8-V05 | Strategy C | 4,122 | headings ≥ 2 |
| P8-V06 | Strategy D | 2,561 | headings 0-1 & body ≥ 2K |
| P8-V07 | Parser errors | 532 | 4.3% (special filenames or nonstandard format) |
| P8-V08 | Total body tokens | 118,300,752 | About 118.3 million |
| P8-V09 | Mean body tokens per chunk | 1,218 tokens per chunk | |
| P8-V10 | Qdrant points | 172,679 | Recorded `ran4_cr_chunks` point count after CR ZIP recovery and removal of 33 orphan points. Before recovery the rerun measured 154,814, reflecting the Phase 11 incremental update and HARD_MAX splits. Qdrant's `chunkType` facet reported 11,744 header and 143,070 body points before recovery, not remeasured afterward. There were 42,854 points with `_v2Split=true` from the HARD_MAX split. The first count was 115,460, a difference of 57,219. See [recovery measurements](../../../../../../common/baselines/README.md#cr-zip-recovery-measurement) |
| P8-V11 | CQs | 5/5 PASS (search) | v4.0 measurement (`logs/tsg/RAN/formal/RAN4/phase-8/cq_search_results.json`). "1/5 PASS" and "4/5 PASS + 1/5 PARTIAL" describe older runs. Search CQ-001 through CQ-005 all passed. The three graph CQs K-01, K-03, and K-04 warned about partial section matching in that parse |
| P8-V12 | HARD_MAX | 6,500 tokens | Before saving chunks, `01_parse_cr_chunks.py` calls `_harden_keep_prefix` separately on each CR's header and body lists. When a chunk exceeds the limit, remove the CR prefix, split using the shared `enforce_hard_max` (by lines or characters if one paragraph is oversized), and reattach the prefix to every fragment. See the HARD_MAX row in §3.3 of the detailed storage design. No saved chunk exceeded the limit (maximum `tokenCount` 6,499). Original record: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P8-V13 | EMBEDDING_MODEL | `BAAI/bge-m3` | Selected model. Maximum 8,192 tokens |
