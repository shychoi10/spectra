# Phase 7: RAN5 TS section vector database design

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-7/design-spec/tdoc_vectordb_specs(TS).md)

## Current implementation and scope of the historical design

Some of the design choices and fixed figures in Appendix A below differ from the current implementation and artifacts.

On the main path the current parser counts body tokens with the model tokenizer and splits text that exceeds `HARD_MAX`. For sections covered by a reviewed source-context plan, it first applies splits tied to the exact version and source text. The character-based estimate below is from the original design. In a recorded comparison, the IDs, text, and payload matched for all 31,250 latest-version chunks on disk and Qdrant points, as well as for the 7,441 additional planned chunks and Qdrant points for earlier releases.

A recorded comparison against Phase 3 release-aware section IDs found zero direct matches. The local embedding space has a recorded CQ result of 2/6 PASS, which is not an answer-generation check. See the [current counts](../README.md) and [validation sources](../step3_validation.md). This documentation update kept the design criteria, ID contract, and baseline.

From Step 0 onward, this page records the initial design and figures from that time. For today's build and load commands, use the linked operational steps. The historical 6/6 result applies to the inputs and embedding space used in that run.


## Step 0: Background

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase 3 | TS section structure and table and figure metadata | Does not support search over section text |
| Phase 6 | Semantic search of TDoc text | Does not search TS text |
| **Phase 7** | **TS section text (38.5xx)** | — |

### 0.2 What this phase adds

| Available before Phase 7 | Added in Phase 7 |
| --- | --- |
| Explore the graph using a TS section number (Phase 3) | Semantic search of TS section text |
| Find the section a CR changed (Phase 4 `MODIFIES_SECTION`) | Search the actual text of the section |
| Navigate the Phase 3 hierarchy | Find related test case sections for a query such as "RRM inter-frequency event triggered" |

### 0.3 Architecture

```
┌─────────────────────────────────────────────┐
│                User question                │
└─────────────────────────────────────────────┘
                       │
         ┌─────────────┴──────────────┐
         ▼                            ▼
┌─────────────────┐         ┌──────────────────┐
│ Neo4j Phase 3   │         │ Qdrant Phase 7   │
│ Section tree    │         │ Section text     │
│                 │         │ ran5_ts_sections │
└─────────────────┘         └──────────────────┘
         │ sectionId             │ sectionId
         └────────────┬───────────┘
                      ▼
                Combined answer
```

### 0.4 Prerequisites

> The design requires the RAN5 Phase 3 TS structure graph.
> - Use the Phase 3 Section node's `sectionId` to join the vector database.
> - Follow the Phase 3 `HAS_SECTION` and `PARENT_SECTION` relationships to navigate the hierarchy and find body text.
> - Follow Phase 4 `MODIFIES_SECTION` relationships from a CR to the modified TS section text.

### 0.5 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 3 section knowledge graph | Required | Join by `sectionId` and navigate the hierarchy |
| Phase 4 CR knowledge graph (`MODIFIES_SECTION`) | Optional | Trace changes from a CR to a section |
| Phase 6 TDoc vector database | Optional | Cross-database search |

### 0.6 Relation to Phase 6

| Aspect | Phase 6 (TDoc vector database) | Phase 7 (TS vector database) |
| --- | --- | --- |
| Scope | Meeting contributions (RAN5 #76–#110) | TS documents (38.5xx) |
| Example query | "Which CR proposed changes related to HPUE PC2 power?" | "Which test case covers Power Class 2 transmit power requirements?" |
| Join key | `tdocNumber` (`R5-NNNNNN`) | `sectionId` (`38.521-1-6.2.3`) |
| Size | See Phase 6 Appendix A | [P7-V10] (Phase 3 aligned) |

### 0.7 RAN5 characteristics

| Characteristic | RAN5 | Design consequence |
| --- | --- | --- |
| Number of specifications | [P7-V01] | Conformance testing domain (38.5xx) |
| Section count (Phase 3) | See Phase 3 Appendix A | Mainly conformance test cases |
| Split body files | Published bodies for several TS are split by clause range (38.508, 38.521, 38.523, and 38.533 series) | Parse body files for the same version in document order, excluding the cover. These files are distinct from a specification's numbered Parts. See §2.1 and Appendix A for the historical file counts |
| Hierarchy depth | Calculated from ancestor clause numbers | Distinguish initial heading style levels from depth in the numbered hierarchy |
| Table density | Mostly conformance test parameter tables | See Phase 3 measurements |
| Figures | Few | Far fewer than RAN4 (see Phase 3 measurements) |
| ASN.1 | Distinguish definition sections from test defaults | Apply the exclusion rule in §1.6.2 |
| Domain | **Conformance testing** | Terminology such as TT, MU, test case, and signalling |

---

## Step 1: Objectives and scope

---

### 1.1 Objectives

| Item | Description |
| --- | --- |
| Primary objective | Index RAN5 TS body text (38.5xx) by section for semantic search. See [P7-V01] for the TS count |
| Intended users | Conformance test engineers, test case authors and reviewers, and CR authors |
| Scope | TS 38.508-1/2, 38.509, 38.521-1–5, 38.522, 38.523-1–3, 38.533, 38.551, 38.561 |
| Search unit | Sections except void and container sections, with oversized sections split into smaller chunks |

---

### 1.2 User needs

| User | Example need |
| --- | --- |
| Test case author | "Find the test case template for FR1 HPUE PC2 transmit power" |
| CR author | "Look up 38.533 text on RRM intra-frequency measurement" |
| Reviewer | "Compare the specification section text with the CR proposal" |
| Standards engineer | "Find the signalling procedure for IMS emergency calls" |

---

### 1.3 Search scenarios

### Scenario 1: Search TS body text by technical keywords

| Example question | Expected result |
| --- | --- |
| "NR FR1 Power Class 2 transmit power" | Relevant section text in 38.521-1 §6.2.x |
| "SSB based L1-RSRP measurement test tolerance" | Relevant sections in 38.533 §7.x or §9.x |

### Scenario 2: Combine the TS number with technical keywords

| Example question | Expected result |
| --- | --- |
| "38.521-4 PDSCH CA throughput demodulation" | Section text from 38.521-4 §5.2.x |
| "38.523-1 IMS emergency call §11" | 38.523-1 §11.4.x or §11.5.x |

### Scenario 3: Navigate the section hierarchy and search text

| Example question | Expected result |
| --- | --- |
| "38.508-1 Common procedures Chapter 4" | Subsection text from 38.508-1 §4.x |

### Scenario 4: Search across specifications using citations

| Example question | Expected result |
| --- | --- |
| "Which 38.101-1 section is referenced by 38.521-1 §A.3.x?" | Use Phase 3 `referencesSpec` relationships |

### Scenario 5: Follow a CR to modified TS sections

| Example question | Expected result |
| --- | --- |
| "Show the specification sections changed by R5-261436 (NS_100 PC2 FR1 A-MPR)" | Follow Phase 4 `MODIFIES_SECTION` and use the resulting `sectionId` in Qdrant |

### Scenario 6: Semantic search for related terms

| Example question | Expected result |
| --- | --- |
| "test tolerance" | Sections containing "TT", "measurement uncertainty", or "MU" |
| "high speed train" | Sections relating to "HST" or "FR2 HST" |

---

### 1.4 Inclusion and exclusion

### Include

| Item | Description |
| --- | --- |
| Section body paragraphs | Body text following the heading |
| Table text | Cell text, including conformance test parameter tables |
| Table captions | "Table N: ..." |
| Figure captions | "Figure N: ..." |
| Equations (OMML and equation objects) | Convert to linear notation in place within a paragraph or table cell (§1.6.5) |
| Prose surrounding equations | Context that explains the equation |

### Exclude

| Item | Reason |
| --- | --- |
| Cover files | Contents or cover only. The shared `ts_release_slots.body_parts` function excludes these from body candidates |
| Void sections | Text or title contains "void" under the recorded design |
| Container sections | Have subsections but no body text |
| Images and figures themselves | The text parser does not extract their content |
| ASN.1 definition sections | Exclude only when a dash heading candidate and a definition signature in a standalone body paragraph are both present (§1.6.2). Keep tables of test defaults |

---

### 1.5 Graph integration patterns

| Pattern | Description | Example |
| --- | --- | --- |
| Vector search to graph | Look up the Phase 3 hierarchy after semantic search | Search "PC2 power", then follow the section to its parent |
| Graph to vector database | Retrieve body text by section ID | `sectionId=38.521-1-6.2.3` to `content` |
| CR to vector database | Follow Phase 4 `MODIFIES_SECTION` to look up text | `R5-261436` to `6.2.3.x` to `content` |

---

### 1.6 Design decisions

### 1.6.1 Merging multipart DOCX documents (RAN5-specific)

| Item | Description |
| --- | --- |
| **Problem** | Six large TS have split body files. See §2.1 for counts |
| **Decision** | Use `ts_release_slots.latest_release` to select the latest body release for each specification in `TS_SPECS`, then parse the body files for that release in order |
| **Cover handling** | The shared selector's `body_parts` separates cover files from body content |
| **Rationale** | This follows Phase 3 `parse_ts_docx.py`. The RAN5 documents have relatively few parts compared with other working groups |

### 1.6.2 Distinguishing ASN.1 definitions from test defaults (RAN5-specific)

| Item | Description |
| --- | --- |
| **Decision** | Use dash headings only as candidates. Exclude the section as a definition if a standalone body paragraph before the next heading contains a line-start assignment with an identifier or type and `::=`, or a module declaration using `DEFINITIONS ::= BEGIN` |
| **Test defaults** | Keep tables listing message or IE fields and test values. ASN.1-like fields and values in table cells or an assignment quoted in explanatory text do not make a section a definition |

Keep unnumbered, non-definition dash headings and their body text, tables, and captions in document order within the current numbered section. A number after a preceding annotation starts its own section only if the shared numbering-sequence recovery check confirms it. Exclude subheadings within a genuine definition and restore the previous numbered section context at a heading of the same or higher level. This check uses the surrounding context and definition signature, not a full ASN.1 grammar.

### 1.6.3 Neo4j connectivity (RAN5-specific, lesson 26)

| Item | Description |
| --- | --- |
| **Decision** | Phase 7 writes only to the vector database and does not connect to Neo4j or enrich payloads with metadata as Phase 6 does |
| **Rationale** | TS parsing runs without Phase 3 graph metadata. Check the `sectionId` join separately against the actual graph and vector database ID sets |

### 1.6.4 Collection name (lesson 27)

| Item | Description |
| --- | --- |
| **Decision** | Use the working group's TS section collection, with a working-group prefix |
| **Rationale** | A single Qdrant instance uses working-group prefixes. Keep the Phase 7 collection separate from the working group's Phase 6 TDoc collection |

### 1.6.5 Equations

| Element | Handling |
| --- | --- |
| Equations (OMML) | Convert to linear notation in place within a paragraph or table cell. Omit equations deleted with the `w:del` revision marker |
| Equation objects (OLE, Equation Editor 3, or MathType) | Decode MTEF and convert to linear notation. If decoding fails or the decoded characters differ from those in the preview image, use the preview's characters. Skip a preview that does not depict an equation |
| Surrounding prose | Include text such as "where X is..." and "The value is given by..." |
| Equation count | 9,950 equations across 11 of 15 TS. 38.533 accounts for 5,520 (55.5%), followed by 38.523-1 (1,578), 38.521-1 (830), 38.521-4 (802), and 38.521-2 (411) |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in place within section bodies, table cells, and captions. Read section headings with `docx_text.final_text`. Read searchable body text, tables, and captions with the style-aware `ts_search_renderer`. Each reading path determines how to handle deleted equations |
| **Rationale** | An identifier that occurs only in an equation would otherwise be absent from the chunks. The scan covered all 49 document files for the 15 TS read by the parser and found equations in 42 files. Of 9,950 non-deleted equations (4,546 OMML and 5,404 equation objects), 8,602 contained a subscripted or superscripted identifier. Of those equations, 3,776 contained at least one such identifier that did not appear elsewhere in that document's prose, tables, footnotes, or endnotes. Out of 1,462 such identifiers counted by document, 902 (61.7%) appeared only in equations. In `38533-j00_s16-s19.docx`, which had 967 equations, this was 17 of 47 identifiers. Retaining equations makes sections containing definitions or calculations searchable by those identifiers |
| **Measurement** | An identifier counted as appearing outside equations if its characters occurred as a substring after removing whitespace, or if its linear representation occurred as written. This yields a conservative count of equation-only identifiers. The scan included entire documents, including equations in sections excluded from chunks such as Foreword, References, and Change History |
| **Storage** | Equation text appears only in chunk bodies. No separate equation output is written |

---

## Step 2: Data sources

---

### 2.1 Source documents

> See Appendix A [P7-V01] for the TS count and [P7-V02]/[P7-V03] for input and merged file counts.

| # | TS | Parts | Notes |
| --- | --- | --- | --- |
| 1 | 38.508-1 | 5 | Common UE and test configurations. Merge without the cover |
| 2 | 38.508-2 | 1 | Common implementation conformance statement (ICS) proforma |
| 3 | 38.509 | 1 | Functions used in UE conformance testing |
| 4 | 38.521-1 | 7 | UE RF conformance in FR1. Large and split |
| 5 | 38.521-2 | 4 | UE RF conformance in FR2. Split |
| 6 | 38.521-3 | 1 | RF interworking between Range 1 or 2 and other radio technologies |
| 7 | 38.521-4 | 3 | Performance, including carrier aggregation demodulation. Split |
| 8 | 38.521-5 | 1 | Satellite access RF and performance |
| 9 | 38.522 | 1 | Applicability of tests |
| 10 | 38.523-1 | 11 | UE signalling conformance. **Very large and split** |
| 11 | 38.523-2 | 1 | Applicability of signalling tests |
| 12 | 38.523-3 | 1 | Signalling test suite (TTCN) |
| 13 | 38.533 | 10 | UE RRM conformance. **Very large and split** |
| 14 | 38.551 | 1 | UE MIMO OTA performance and conformance in FR1 and FR2 |
| 15 | 38.561 | 1 | FR1 UE TRP and TRS requirements and test methods |

---

### 2.2 Data paths

```
data/corpus/tsg/RAN/formal/TS/RAN5/source/{specNumber}/Rel-{N}/  (release selection)
data/corpus/tsg/RAN/formal/TS/RAN5/derived/{specNumber}/Rel-{N}/ (candidate DOC conversions)
<ts-parser-output>/{specNumber}/chunks.json                    (output)
```

### 2.3 Section classification

| Class | Handling |
| --- | --- |
| Leaf section (no children) | Generate chunks |
| Container section (has children) | Exclude to avoid duplicating body text |
| Void section | Exclude when it contains "void" under design §2.3.2 |
| Annex section | Remap to level 1 and generate chunks |

### 2.4 Token distribution

Sections range from short test conditions to complex test case definitions. Split oversized test cases at the [P7-V##] threshold in Appendix A. See Appendix A for measured counts.

---

## Step 3: Storage

---

### 3.1 Chunking

| Stage | Operation |
| --- | --- |
| 1. Extract leaf sections | Take only nodes with no children |
| 2. Filter void sections | Exclude `is_void=True` |
| 3. Assemble the body | `body_paragraphs + table_texts + table_captions + figure_captions` |
| 4. Estimate tokens | `len(text) // 4` |
| 5. MIN_CHUNK=50 | Below this size, merge with the parent section |
| 6. SPLIT_THRESHOLD=10,000 | Above this threshold, split at paragraph boundaries (`SPLIT_TARGET=2,000`, `SPLIT_OVERLAP=100`) |
| 7. HARD_MAX | [P7-V14] tokens. If one paragraph exceeds the limit, split by lines or characters. Reassess this limit when changing the embedding model |

> **Why HARD_MAX is needed.** Splitting at paragraph boundaries cannot handle a paragraph that itself exceeds the model's input limit, such as a large table. Enforce [P7-V14] as an absolute limit and split by lines or characters if needed. Revalidate whenever the embedding model changes.
> **Auxiliary ASN.1 collections.** The design considered loading ASN.1 IEs from 38.508-1 in a separate collection. Fewer than three sections in the RAN5 38.5xx series qualified, so the separate body collection was not used ([P7-V15]). For the few IE field description tables in the series, three chunks were loaded in `ran5_ts_ie_descriptions` in this historical run ([P7-V16]). The capability-row collection was not used because the input had no 38.306-style tables ([P7-V17]).

---

### 3.2 Metadata schema

| Field | Type | Description | Example |
| --- | --- | --- | --- |
| chunkId | String | `{sectionId}-{chunkIdx:03d}` | 38.521-1-6.2.3-001 |
| sectionId | String | Phase 3 Section node ID | 38.521-1-6.2.3 |
| specNumber | String | TS number | 38.521-1 |
| sectionNumber | String | Section number | 6.2.3 |
| sectionTitle | String | Section title | <section title> |
| level | Integer | Depth in the numbered hierarchy | 3 |
| parentSectionId | String | Parent section ID | 38.521-1-6.2 |
| isAnnex | Boolean | Whether the section is an annex | false |
| content | String | Body text | ... |
| text | String | Body text (RAN5-specific) | Same value as `content` |
| tokenCount | Integer | Estimated token count | 1480 |
| hasTables | Boolean | Whether this chunk contains a table row or `TH` caption line. A textless `TH` paragraph with only a drawing or an empty or fully deleted table generates no line and leaves this false | true |
| hasFigures | Boolean | Whether this chunk contains a `TF` caption line. A drawing without a caption (`w:drawing` only) leaves this false | false |

> **RAN5 schema difference.** The RAN5 TS section payload has both `content` and `text`. RAN1–RAN4 payloads use `content` only. This RAN5-specific addition for search and payload retrieval compatibility arrived with the Phase 8 schema changes.

---

### 3.3 Qdrant collection

| Item | Value |
| --- | --- |
| Collection | Working group's TS section vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |
| Embedding model | Local GPU encoder. The encoder declaration defines the model name, dimensions, and token limit |
| Batch size | 30 |

---

### 3.4 Graph join

```
[Vector DB chunk]                  [Neo4j Phase 3 KG]
sectionId: "38.521-1-6.2.3" ──→ (Section {sectionId: "38.521-1-6.2.3"})
                                          │
                                          ├── :PARENT_SECTION → (Section)
                                          ├── :BELONGS_TO_SPEC → (Spec)
                                          ├── :CONTAINS_TABLE → (TSTable)
                                          └── :MODIFIED_BY_CR → (CR, Phase 4)
```

---

## Step 4: Validation

---

### 4.1 Success criteria

| Metric | Description | Measurement |
| --- | --- | --- |
| Parse success rate | Specifications in scope | [P7-V04] (original), [P7-V05] (Phase 3 aligned) |
| Chunk token range | Expected bounds | `MIN_CHUNK` merge [P7-V06], oversized section splits [P7-V07] |
| Qdrant points | One point per chunk | [P7-V05] versus [P7-V10] |
| Graph join | Match `sectionId` | Unmapped count [P7-V08], zero duplicate `chunkId` [P7-V09], 100% Qdrant-to-Neo4j matching [P7-V12] |
| Load time | Recorded throughput | [P7-V11] |
| CQ Recall@10 | Passing criterion. Record failures as such (lesson 25) | [P7-V13] |

---

### 4.2 Six CQs independently designed from Phase 3 Neo4j sections

| # | Category | Question | Selection of expected results |
| --- | --- | --- | --- |
| P7-CQ1 | RF test case (38.521-1) | "Sections on Power Class 2 transmit power measurements" | Neo4j: Section WHERE title CONTAINS 'Power Class 2' OR '6.2' |
| P7-CQ2 | RRM test case (38.533) | "intra-frequency event triggered reporting" | Neo4j: specNumber='38.533' WHERE title CONTAINS 'intra-frequency' |
| P7-CQ3 | Signalling test case (38.523-1) | "IMS emergency call registration" | Neo4j: specNumber='38.523-1' WHERE title CONTAINS 'IMS' OR 'emergency' |
| P7-CQ4 | Demodulation test case (38.521-4) | "PDSCH CA throughput demodulation" | Neo4j: specNumber='38.521-4' WHERE title CONTAINS 'PDSCH' OR 'throughput' |
| P7-CQ5 | Common procedures (38.508-1) | "UE registration initial attach" | Neo4j: specNumber='38.508-1' WHERE title CONTAINS 'procedure' |
| P7-CQ6 | Semantic synonyms | "test tolerance analysis" | Neo4j: title CONTAINS 'test tolerance' or 'TT' |

> Select `expected_sections` independently from Phase 3 Neo4j sections. Qdrant search results are not a source for expected answers (lesson 29).
> **From CQ dataset v1.0 onward, the design called for including all Neo4j matches in the expected set**, adopting the Phase 6 v1.2 pattern early.

---

### 4.3 Recorded validation

> Record implementation measurements in Appendix A.2 (lesson 28).

---

## Appendix A: Baseline measurements

> This table records the measurements used by the design, collected after implementation.

| ID | Item | Value | Notes |
| --- | --- | --- | --- |
| P7-V01 | TS count | 15 | RAN5 scope |
| P7-V02 | DOCX input files | 55 | Includes covers |
| P7-V03 | Merged parts | 49 | Excludes covers |
| P7-V04 | Sections parsed (original) | 33,700 | Phase 7 parser count |
| P7-V05 | Phase 3 aligned chunks | **9,921** | After `02_align_to_phase3.py`. Remeasured after restoring the 04-20 snapshot. The earlier 9,929 was an estimate on 04-25. This is the original latest-only load. A separate later record lists a parser tree of 27,055. See the current [README](../README.md) for the recorded comparison used in the operational guide |
| P7-V06 | MIN_CHUNK merges | 871 | Under 50 tokens, merged with the parent |
| P7-V07 | Oversized section splits | 66 | Over 10,000 tokens |
| P7-V08 | Unmapped Phase 7 chunks | 9 | No Phase 3 match |
| P7-V09 | Duplicate chunkId | 0 | |
| P7-V10 | Qdrant points | **9,921** (none lost) | `ran5_ts_sections`. Remeasured after restoring the 04-20 snapshot. This is the original latest-only load, whereas a separate later record lists 35,388 points. See the current [README](../README.md) for the recorded comparison |
| P7-V11 | Load time | 767 seconds (~13 minutes) | 12.9 points/s |
| P7-V12 | L4 Qdrant to Neo4j | **100.0%** | No Qdrant-only points |
| P7-V13 | **L2 Search CQs** | **6/6 PASS (100%)** | cq_test_dataset.json v1.3 |
| P7-V14 | HARD_MAX | 6,500 tokens | §3.1. Safety margin below the 8,192-token embedding model limit. Split paragraphs that exceed the limit by lines or characters. Reassess if the embedding model changes |
| P7-V15 | Separate ASN.1 IE body collection | Not applicable (fewer than 3 sections) | Considered. The RAN5 38.5xx series contained almost no ASN.1 IE definitions, so a separate collection was not justified |
| P7-V16 | Separate IE field description collection | 3 chunks in `ran5_ts_ie_descriptions` | Loaded the small number of IE field description tables found in the 38.5xx series into a separate collection. See `docs/tsg/build/standards/extraction_policy.md` §1.3 and `scripts/tsg/RAN/formal/common/phase-7/p1_1b_extract_ie_descriptions.py`. Despite having just three chunks, it followed the shared collection structure at the time |
| P7-V17 | Separate collection for capability rows | Not applicable | Considered. RAN5 lacks 38.306-style capability tables |

### A.2 Implementation CQ validation

> The design CQs in Step 4 §4.2 give the rationale for searching RAN5 specification sections.
> The Phase 7 validation dataset includes those CQs and adapts them to check the implementation.

| Item | Design CQs | Validation CQs |
| --- | --- | --- |
| Categories | 6 | 6 (one-to-one correspondence) |
| Questions | 6 | 6 |
| Dataset | — | Phase 7 CQ dataset v1.3 |
| Result file | — | Phase 7 CQ search results |
| Validation result | — | **6/6 PASS (100%, v1.3)** |

### A.2.1 CQ dataset changes (lesson 25: keep failed results visible)

| Version | PASS | Change | Evidence |
| --- | --- | --- | --- |
| v1.0 | 3/6 | Initial Neo4j title matching (parent sections only) | CQ1/3/5 failed. Search found child sections concerning test requirements, which were not included in the expected set |
| v1.1 | 3/6 | Recursively expanded descendants and used prefix matching | Phase 3 and 7 parser depths differed. Qdrant's `6.2E.1.2.5` did not exist in Neo4j |
| v1.2 | **6/6** | Used matching Neo4j `sectionId` values and expanded by prefixes of actual IDs in Qdrant | Accounted for the hierarchy depth difference while retaining the independent Neo4j criterion rather than selecting expected IDs from search results |
| v1.3 | **6/6** | Used original Neo4j `sectionId` values after aligning with Phase 3 | `02_align_to_phase3.py` resolved the depth mismatch and removed the need for prefix expansion |

### A.3 Phase 3 and Phase 7 parser hierarchy mismatch (resolved in the historical run)

| Item | Description |
| --- | --- |
| Symptom | Section counts differed between Phase 3 `parse_ts_docx.py` results (see [P3-V01]) and Phase 7 `01_parse_ts_sections.py` results (see [P7-V04]) |
| Cause | The two parsers detected heading levels and classified containers differently, yielding different tree depths |
| **Resolution** | Used `02_align_to_phase3.py` to align Phase 7 parser output to Phase 3 `sectionId` values |
| Result | The original [P7-V04] output became the aligned chunks in [P7-V05], matching the Qdrant point count [P7-V10]. The L4 Qdrant-to-Neo4j check [P7-V12] found no Qdrant-only points |
| CQ | v1.3 used original Neo4j `sectionId` values without prefix expansion. **PASS** (see [P7-V13]) |
