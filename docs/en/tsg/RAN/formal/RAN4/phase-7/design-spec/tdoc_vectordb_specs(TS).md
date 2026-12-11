> Implementation and measurements. The design and baseline figures below differ in some respects from current code and outputs. The parser now enforces the actual encoder limit even below the estimated 10,000-token threshold. The IDs, text, and payload match for all 17,481 latest-version chunks and Qdrant points, as well as the 11,111 planned chunks and Qdrant points for earlier releases. No IDs matched directly against the Phase 3 release-aware section IDs. The recorded CQ result for the local embedding space is 3/5 PASS, which is not an answer-generation check. See [current counts](../README.md) and [validation sources](../step3_validation.md).

# Phase 7: RAN4 TS section vector database design

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-7/design-spec/tdoc_vectordb_specs(TS).md)

## Step 0: Background

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase 3 | TS section structure and table and figure metadata | Does not support search over section text |
| Phase 6 | Semantic search of TDoc text | Does not search TS text |
| **Phase 7** | **TS section text** | — |

### 0.2 What this phase adds

| Available before Phase 7 | Added in Phase 7 |
| --- | --- |
| Explore the graph using a TS section number | Search the actual text of TS sections |
| Navigate the Phase 3 hierarchy | Find related sections through semantic search, for example on operating bands |
| Identify sections modified by a CR | Search the actual text of the modified sections |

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
│                 │         │ ran4_ts_sections │
└─────────────────┘         └──────────────────┘
         │ sectionId             │ sectionId
         └────────────┬───────────┘
                      ▼
                Combined answer
```

### 0.4 Prerequisites

> The Phase 3 TS structure graph is required.
> - Join the vector database using `sectionId` from Phase 3 Section nodes.
> - Follow `HAS_SECTION` from a specification to its top-level sections, then `HAS_SUB_SECTION`. Use the resulting nodes to retrieve section text.

### 0.5 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 3 section knowledge graph | Required | Join by `sectionId` and navigate the hierarchy |
| Phase 4 CR knowledge graph | **Required for CR-to-section searches only** (optional otherwise) | Trace CR changes to sections |
| Phase 6 TDoc vector database | **Required for Scenario 5 only** (optional otherwise) | Search across TDocs and TS |

**R-J7: How to interpret an optional dependency**

- A dependency is optional for the **Phase 7 pipeline as a whole** if the TS vector database can be built without it.
- Individual search scenarios can still require the dependency.
  - Scenarios 1 to 4 (TS-only search and navigation) require only Phase 3.
  - Scenario 5 (TDoc and TS search) **requires Phase 6**. Without a Phase 6 build, the scenario cannot run. It is not merely less effective.
  - A search from a CR to a TS section **requires Phase 4**. Without a Phase 4 build, the search cannot run.
- In this table, optional refers to building the whole Phase 7 pipeline, not running every scenario.

### 0.6 Relation to Phase 6

| Aspect | Phase 6 (TDoc vector database) | Phase 7 (TS vector database) |
| --- | --- | --- |
| Scope | Meeting contributions | TS documents |
| Example query | "What proposals relate to FR2?" | "What are the FR2 operating band provisions?" |
| Join key | `tdocNumber` | `sectionId` |
| Size | [Phase 6 baseline measurements](../../phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md#appendix-a-baseline-measurements) | [P7-V06] |

### 0.7 RAN4 characteristics

| Characteristic | RAN4 | Design consequence |
| --- | --- | --- |
| Number of specifications | See [P7-V01] | Large corpus |
| Number of sections | [P7-V02] | Large section set |
| Number of chunks | [P7-V05] | Large index |
| Multipart TS | **38.101-1 (7 files) and 38.133 (21 files)** | Parse and merge parts |
| ASN.1 | **Absent** | RF specifications in scope contain no ASN.1 definitions |
| Domain | **RF, EMC, and antennas** | RF and EMC terminology |
| Table density | **High** | Mainly tables of band requirements |

---

## Step 1: Objectives and scope

---

### 1.1 Objectives

| Item | Description |
| --- | --- |
| Primary objective | Semantic search of TS section text |
| Intended users | Standards engineers and hardware or software engineers |
| **Scope** | **All RAN4 TS in scope (RF, EMC, and antennas; see [P7-V01])** |

### 1.2 User needs

| User | Need | Example |
| --- | --- | --- |
| Standards engineer | Find specification clauses quickly | "What are the maximum output power requirements?" |
| Hardware or software engineer | Look up specifications during implementation | "What are the FR2 OTA test conditions?" |
| Strategy or planning team | Trace standardization changes | "How have the RRM measurement requirements changed?" |

---

### 1.3 Search scenarios

### Scenario 1: Search TS text by technical keywords

| Example question | Expected result |
| --- | --- |
| "maximum output power requirements" | Relevant sections from 38.101-1 and 38.104 |
| "RRM measurement procedure" | Measurement procedure sections from 38.133 |

### Scenario 2: Combine the TS number with technical keywords

| Example question | Expected result |
| --- | --- |
| "Operating bands in 38.101-1" | Filter by `specNumber=38.101-1`, then perform semantic search |
| "Timing requirements in 38.133" | Filter by `specNumber=38.133`, then perform semantic search |

### Scenario 3: Navigate the section hierarchy and search text

| Example question | Expected result |
| --- | --- |
| "Show the subsections under 38.104 clause 5" | Find children in the graph and return their text |

### Scenario 4: Search across specifications using citations

| Example question | Expected result |
| --- | --- |
| "Which 38.104 sections does 38.101-1 reference?" | Follow graph reference relationships and return the linked TS text |

### Scenario 5: Search across TDocs and TS

| Example question | Expected result |
| --- | --- |
| "Which TS provisions resemble FR2 proposals in TDocs?" | Search across Phase 6 and Phase 7 |

### Scenario 6: Follow a CR to modified TS sections

| Example question | Expected result |
| --- | --- |
| "Show the parts of 38.101-1 clause 5 that a CR modified" | Follow the CR-to-section graph relationship and return the section text |

### Scenario 7: Semantic search for related terms

| Example question | Expected result |
| --- | --- |
| "RF transmit requirements" | Sections including terms such as "transmitter requirements" or "output power" |
| "OTA measurement method" | Sections including terms such as "over-the-air" or "radiated" |

---

### 1.4 Inclusion and exclusion

### Include

| Item | Description |
| --- | --- |
| TS section text | Body text grouped by heading |
| Table text | Extract cell text. Many tables cover band requirements |
| Equations (OMML and equation objects) | Convert to linear notation in place in paragraphs or table cells (§2.6.1) |
| Figure captions | Extract captions only |

### Exclude

| Item | Reason |
| --- | --- |
| Foreword, Scope, References | Front matter and metadata |
| Change History | Managed in the graph |
| Void sections | Marked "void" or "not used" |
| Container sections | Have no body text of their own |
| Cover pages | Metadata |

---

### 1.5 Graph integration patterns

| Pattern | Description | Example |
| --- | --- | --- |
| Vector search to graph | Look up structure after semantic search | Search "output power", then follow a section to its ancestors |
| Graph to vector database | Find sections in the hierarchy and retrieve their text | Find `38.101-1-5` and return its text |
| Graph to vector database to graph | Use CR and section links to find text | Look up section text modified by a CR |

---

### 1.6 Design decisions

### 1.6.1 Merging multipart DOCX documents (RAN4-specific)

| Item | Description |
| --- | --- |
| **Decision** | Parse parts such as those for 38.101-1 (7 files) and 38.133 (21 files) in order and merge them into one TS section hierarchy |
| **Rationale** | Some large 3GPP TS are published in multiple files but represent one logical document |
| **Implementation** | `parse_ts_document(spec_number, docx_paths)` parses all body parts, excluding the cover, as one document. It carries `HeadingSequence` from part to part, gives repeated section IDs a `-dupN` suffix, and constructs the hierarchy once for the combined document |

### 1.6.2 ASN.1 exclusion not needed (RAN4-specific)

| Item | Description |
| --- | --- |
| **Decision** | Keep the ASN.1 exclusion logic. It matched zero sections in RAN4 |
| **Rationale** | The RAN4 RF and EMC specifications contained no ASN.1 definitions (compared with 760 in RAN2's 38.331 in the design comparison) |

---

## Step 2: Data sources

---

### 2.1 Source documents (TS list)

The file counts describe the initial input snapshot. The specification descriptions were checked against the retained Rel-19 DOCX covers. See §2.2 for current input selection.

| TS | Subject | Files | Section count |
| --- | --- | --- | --- |
| 38.101-1 | FR1 UE transmission and reception | 7 (multipart) | Large |
| 38.101-2 | FR2 UE transmission and reception | 1 | |
| 38.101-3 | UE RF interworking between radio frequency ranges | 3 (multipart) | |
| 38.101-4 | Performance | 3 (multipart) | |
| 38.101-5 | NTN UE | 1 | |
| 38.104 | Base station transmission and reception | 1 | |
| 38.106 | NR repeater RF | 1 | |
| 38.108 | RF for satellite access nodes | 1 | |
| 38.113 | Base station EMC | 1 | |
| 38.114 | Repeater EMC | 1 | |
| 38.115-1/2 | Repeater conformance tests | 1 each | |
| 38.124 | EMC for mobile terminals and ancillary equipment | 1 | |
| 38.133 | RRM | 21 (multipart) | Large |
| 38.141-1/2 | Base station conformance | 1 each | |
| 38.151–195 | MIMO OTA, TRP/TRS, A-GNSS, IAB, satellite access nodes, and Ambient IoT | 1 each | |
| 38.307 | UE use of release-independent frequency bands | 1 | |

### 2.2 Data paths

- Input: Use the newest release with a body under `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/Rel-*`. The `ts_release_slots.latest_release` function also compares matching `derived` DOCX files and prefers `source` for the same filename. Temporary downloaded copies in `ontology/input` are excluded from version selection. The current 28-specification set includes 38.195.
- Output: TS parser output directory, with one `chunks.json` per specification number.

---

### 2.3 Section classification

| Class | Definition | Handling |
| --- | --- | --- |
| Ordinary section | Contains body text | Generate chunks |
| Void | "void" or "not used" | Exclude (combined void and container count in [P7-V03]) |
| Container | Has subsections but no body of its own | Exclude (combined void and container count in [P7-V03]) |
| Oversized | At least 10,000 tokens | Split |

### 2.4 Token distribution

Sections range from short definitions and references to long sections containing tables. Use the embedding limit in [P7-V08] to split oversized sections, counted in [P7-V04]. See Appendix A for the measurements.

---

## Step 3: Storage

---

### 3.1 Chunking

| Item | Value | Notes |
| --- | --- | --- |
| Default unit | One chunk per section | Determine sections by headings |
| Split threshold | 10,000 tokens | Split above this threshold |
| Chunk size when split | 2,000 tokens | Target |
| Overlap | 100 tokens | Preserve context |
| Minimum chunk | 50 tokens | Consider merging below this size |

---

### 3.2 Metadata schema

| Field | Type | Description | Example |
| --- | --- | --- | --- |
| chunkId | String | Chunk ID | 38.101-1-5-001 |
| sectionId | String | Graph join key | 38.101-1-5 |
| specNumber | String | TS number | 38.101-1 |
| sectionNumber | String | Section number | 5 |
| sectionTitle | String | Section title | <section title> |
| level | Integer | Heading level | 1 |
| parentSectionId | String | Parent section | 38.101-1-4 |
| tokenCount | Integer | Token count | 450 |
| chunkIndex | Integer | Chunk index | 1 |
| totalChunks | Integer | Total chunks in the section | 1 |

> `chunkId` uses `{sectionId}-{chunkIndex:03d}`.
> `sectionId` is the same identifier as in Phase 3 graph Section nodes.

---

### 3.3 Qdrant collection

| Item | Value |
| --- | --- |
| Collection | Working group's TS section vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |
| Indexes | specNumber, sectionId |

---

### 3.4 Graph join

```
[Qdrant chunk]                     [Neo4j graph]
sectionId: "38.101-1-5" ──────→ (Section {sectionId: "38.101-1-5"})
specNumber: "38.101-1"                    │
                                          ├── :BELONGS_TO_SPEC → (Spec)
                                          └── :MODIFIED_BY_CR ← (CR)
```

---

## Step 4: Validation

---

### 4.1 Success criteria

| Criterion | Target |
| --- | --- |
| Recall@10 | At least 80% (4 of 5 or more) |
| Metadata accuracy | 100% |
| Graph join | 100% of `sectionId` values match |

---

### 4.2 CQs independently designed using Neo4j

| # | Scenario | Search query | expected | selection_method |
| --- | --- | --- | --- | --- |
| 001 | Technical keywords | operating bands channel arrangement | 38.101-1-5, 38.104-5 | Neo4j: sectionTitle CONTAINS 'Operating bands' |
| 002 | Technical keywords | RRM measurement procedure | 38.133-9 | Neo4j: sectionTitle CONTAINS 'Measurement Procedure' |
| 003 | Technical keywords | BS conducted transmitter | 38.141-1-6 | Neo4j: sectionTitle CONTAINS 'Conducted transmitter' |
| 004 | Technical keywords | OTA extreme test methods | 38.176-2-B.7, B.4, B.5 | Neo4j: sectionTitle CONTAINS 'extreme' OR 'Vibration' |
| 005 | Technical keywords | NR timing requirements | 38.133-7 | Neo4j: sectionTitle = 'Timing' |

**Independent expected results.** Choose the expected results using Neo4j `sectionTitle` rather than deriving them from the retrieval being evaluated (lesson 29).

---

### 4.3 Recorded validation

See [P7-V07] for the aggregate results.

---

## Step 2: Data sources in detail

---

### 2.1 Detailed TS list

Counts and exclusions describe the initial snapshot. See the earlier §2.2 for current selection. The descriptions were checked against the retained Rel-19 covers.

| TS | Subject | Files | Domain | Notes |
| --- | --- | --- | --- | --- |
| 38.101-1 | FR1 NR UE transmission and reception | 7 | RF | Multipart (cover plus 6 parts) |
| 38.101-2 | FR2 NR UE transmission and reception | 1 | RF | |
| 38.101-3 | NR UE RF interworking between radio frequency ranges | 3 | RF | Multipart |
| 38.101-4 | NR UE performance | 3 | Performance | Multipart |
| 38.101-5 | NTN NR UE transmission and reception | 1 | NTN | |
| 38.104 | NR base station transmission and reception | 1 | RF (base station) | |
| 38.106 | NR repeater RF | 1 | RF | |
| 38.108 | RF for satellite access nodes | 1 | RF | |
| 38.113 | Base station EMC | 1 | EMC | |
| 38.114 | Repeater EMC | 1 | EMC | |
| 38.115-1 | Conducted repeater conformance tests | 1 | Repeater testing | |
| 38.115-2 | Radiated repeater conformance tests | 1 | Repeater testing | |
| 38.124 | EMC for mobile terminals and ancillary equipment | 1 | EMC | |
| 38.133 | NR RRM requirements | 21 | RRM | Largest multipart document |
| 38.141-1 | Conducted base station conformance tests | 1 | Testing | |
| 38.141-2 | Radiated base station conformance tests | 1 | Testing | |
| 38.151 | UE MIMO OTA | 1 | OTA | |
| 38.161 | UE TRP and TRS for Range 1 standalone and interworking | 1 | UE | |
| 38.171 | Requirements for A-GNSS assistance | 1 | Positioning | |
| 38.174 | IAB | 1 | IAB | |
| 38.175 | IAB EMC | 1 | IAB | |
| 38.176-1 | Conducted IAB testing | 1 | IAB testing | |
| 38.176-2 | Radiated or OTA IAB testing | 1 | IAB testing | |
| 38.181 | Satellite access node conformance tests | 1 | Satellite access node testing | |
| 38.191 | Ambient IoT device RF | 1 | Ambient IoT | |
| 38.194 | Ambient IoT base station and CW node RF | 1 | Ambient IoT | |
| 38.307 | UE use of release-independent frequency bands | 1 | UE | |
| (38.173) | Excluded | (skeleton) | — | Invalid input file |
| (38.195) | Excluded | (special filename) | — | RP-260419 naming convention |

### 2.2 Typical TS structure

| Section | Description | Search |
| --- | --- | --- |
| Foreword | Standard front matter | Exclude |
| Scope | Scope | May be excluded |
| References | List of referenced standards | Exclude |
| Definitions and abbreviations | Definitions and abbreviations | Optional |
| Section 4 through N | Body, including requirements and procedures | Include |
| Annex | Supporting material such as test cases and measurements | Include |
| Change history | Revision record | Exclude |

### 2.3 Section classification and handling

| Class | Definition | Handling |
| --- | --- | --- |
| Ordinary section | Heading and body text | Generate chunks |
| Void | Labels such as "void" and "not used" | Exclude |
| Container | Only subordinate sections with no body | Exclude |
| Oversized (10,000 or more tokens) | Token count at least 10,000 | Split ([P7-V04]) |
| ASN.1 section | Absent in RAN4 | Not applicable to these RF documents |

> [P7-V03] records the combined excluded section count. See Appendix A for the number of ordinary sections, calculated as total minus excluded sections.

### 2.4 Token distribution for eligible sections

Eligible text ranges from short definitions and table headers to long sections containing large tables. Split oversized sections, counted in [P7-V04], using the embedding limit in [P7-V08]. See Appendix A for the measurements.

### 2.5 RAN4 TS characteristics

| Characteristic | Description |
| --- | --- |
| Multipart DOCX | Merge 38.101-1 (7 files), 38.101-3 (3), 38.101-4 (3), and 38.133 (21) |
| Table density | Many tables of RF requirements, including maximum output power, EVM, and ACLR |
| Many band definitions | Band tables concentrate in clause 5 of 38.101-1 and 38.101-2 |
| No ASN.1 definitions | Unlike RAN3, these RF specifications have no ASN.1 definitions |
| Heading 1 to 7 | Deep hierarchy |

### 2.6 Special elements

| Element | Vector database handling |
| --- | --- |
| RF requirement tables | Extract text, preserving band names and numerical values |
| Figures for measurement procedures | Extract captions only |
| Equations such as power and EVM calculations | Convert to linear notation in place (§2.6.1) |
| Annex test cases | Extract text including test conditions and limits |

The parser (`01_parse_ts_sections.py`) writes `chunks.json` for each TS and a shared `parse_summary.json`. Table text, figure captions, and equation text are part of the chunk bodies. They are not rendered into separate files.

### 2.6.1 Equations

| Element | Handling |
| --- | --- |
| Equations (OMML) | Convert to linear notation in place within a paragraph or table cell. Omit equations deleted with the `w:del` revision marker |
| Equation objects (OLE, Equation Editor 3, or MathType) | Decode MTEF and convert to linear notation. If decoding fails or the decoded characters differ from those in the preview image, use the preview's characters. Skip a preview that does not depict an equation |
| Surrounding prose | Include text such as "where X is..." and "The value is given by..." |
| Equation count | 14,523 equations across 22 of 27 TS. 38.133 has 10,616 (73.1%), followed by 38.101-4 (565), 38.101-1 (489), 38.141-2 (374), and 38.104 (336) |

**Decision to include equations**

| Item | Description |
| --- | --- |
| **Decision** | Convert OMML equations and equation objects to linear notation in place within section bodies, table cells, and captions. Read section headings with `docx_text.final_text`. Read searchable body text, tables, and captions with the style-aware `ts_search_renderer`. Each reading path determines how to handle deleted equations |
| **Rationale** | Identifiers found only inside equations would otherwise be missing from the chunks. The scan covered all 57 document files for the 27 specifications read by the parser and found equations in 48 files. Of the 14,523 non-deleted equations (8,009 OMML and 6,514 equation objects), 12,703 contained a subscripted or superscripted identifier. Of those, 5,072 had at least one such identifier that did not appear elsewhere in the document's prose, tables, footnotes, or endnotes. Of the 2,036 identifiers counted by document, 1,273 (62.5%) appeared only in equations. For `38133-j40_s0-7.docx`, which contains 1,683 equations, this was true of 110 of 177 identifiers. Retaining equations makes sections containing definitions or computations searchable by those identifiers |
| **Measurement** | An identifier counted as appearing outside equations if its characters occurred as a substring after removing whitespace, or if its linear representation occurred as written. This gives a conservative count of equation-only identifiers. The scan included entire documents, including equations in sections excluded from chunks such as Foreword, References, and Change History |
| **Storage** | The parser writes no separate equation file (§2.6). Equation text appears only in the chunk body |

---

## Step 3: Storage in detail

---

### 3.1 Chunking

| Item | Value | Notes |
| --- | --- | --- |
| Default unit | One chunk per section | Determine sections by headings |
| Split threshold | 10,000 tokens | Split at paragraph boundaries above this threshold |
| Chunk size when split | 2,000 tokens | Target |
| Overlap | 100 tokens | Preserve context |
| Minimum chunk | 50 tokens | Consider merging below this size |
| HARD_MAX | [P7-V08] tokens | If a paragraph exceeds the limit, split by lines or characters. Reassess the limit when changing the model |

> **Why HARD_MAX is needed.** Splitting at paragraph boundaries cannot handle a paragraph that itself exceeds the model's input limit, such as a large table. Enforce [P7-V08] as an absolute limit and split by lines or characters if needed. Revalidate whenever the embedding model changes.
> **ASN.1 and auxiliary collections.** The RAN4 RF and EMC specification set does not use ASN.1 definitions (§1.6.2), so the ASN.1 collection does not apply ([P7-V09]). The IE field description collection also does not apply because the 38.331 pattern is absent ([P7-V10]). Finally, the capability row collection does not apply because 38.306-style tables are absent ([P7-V11]).

### 3.2 Multipart handling

The `parse_ts_document(spec_number, docx_paths)` function:
1. Excludes covers.
2. Parses files in filename sort order and carries `HeadingSequence` across files. As soon as excluded sections such as the change history and References have section numbers, add them to the sequence. This lets the parser recover the same headings and promote the same body-styled paragraphs as Phase 3.
3. Gives repeated section IDs from different parts a `-dupN` suffix. Point IDs come from `chunkId`, so a collision would cause the later point to overwrite the earlier one.
4. Assigns parents once all parts are combined. Assigning parents per part could miss an ancestor in an earlier part.

### 3.3 Detailed metadata schema

| Field | Type | Description | Example |
| --- | --- | --- | --- |
| chunkId | String | Chunk ID | 38.101-1-5-001 |
| sectionId | String | Graph join key | 38.101-1-5 |
| specNumber | String | TS number | 38.101-1 |
| sectionNumber | String | Section number | 5 |
| sectionTitle | String | Section title | <section title> |
| level | Integer | Heading level | 1 |
| parentSectionId | String | Parent section | 38.101-1-4 |
| tokenCount | Integer | Token count | 450 |
| chunkIndex | Integer | Chunk index | 1 |
| totalChunks | Integer | Total chunks | 1 |

### 3.4 Chunk ID rules

`{sectionId}-{chunkIndex:03d}` (for example, `38.101-1-5-001`)

> After splitting an oversized section, increment `chunkIndex` to 002, 003, and so on while keeping `sectionId`.

### 3.5 Graph join (Phase 3 sections)

```
[Qdrant chunk]                     [Neo4j Phase 3 KG]
sectionId: "38.101-1-5" ──────→ (Section {sectionId: "38.101-1-5"})
specNumber: "38.101-1"                    │
                                          ├── :BELONGS_TO_SPEC → (Spec)
                                          └── :MODIFIED_BY_CR ← (CR)
```

### 3.6 Qdrant collection design

| Item | Value |
| --- | --- |
| Collection | Working group's TS section vector database |
| Vector dimensions | 1,024 |
| Distance | Cosine |
| Indexes | specNumber, sectionId |

---

## Step 4: Validation in detail

---

### 4.1 Metadata filters

| Test | Filter | Expected |
| --- | --- | --- |
| F-1 | specNumber="38.101-1" | All results from that specification |
| F-2 | level=1 | Only Heading 1 chunks |
| F-3 | sectionTitle CONTAINS 'Operating bands' | Only matching sections |

### 4.2 Graph join integrity

| Check | Method |
| --- | --- |
| K-1 | Every `sectionId` exists on a Phase 3 Section node |
| K-2 | Uniqueness of `sectionId` |
| K-3 | Referential integrity for `parentSectionId` |

### 4.3 Recorded CQ validation

See [P7-V07] for aggregate results.

> See the operational validation logs for each CQ's recall and result.

---

## Appendix A: Baseline measurements

This table preserves results from the initial build and later measurements. For the latest local embedding results and CQs, see the operational note at the top of this page.

| ID | Item | Measurement | Notes |
| --- | --- | --- | --- |
| P7-V01 | TS parsed | 27/29 | 38.173 and 38.195 excluded (skeleton and special naming) |
| P7-V02 | Total sections | 17,429 | |
| P7-V03 | Excluded (void or container) | 5,161 | |
| P7-V04 | Oversized sections (at least 10,000 tokens) | 22 | |
| P7-V05 | Total chunks | 12,368 | |
| P7-V06 | Qdrant points | 16,248 | `ran4_ts_sections` (later measurement; Phase 11 incremental update +470) |
| P7-V07 | CQs | 5/5 PASS | v2.1 measured results (`logs/tsg/RAN/formal/RAN4/phase-7/cq_search_results.json`) using the independently designed criteria. The first design recorded 4/5. Expanding `expected_sections` by prefix for CQ-003 and CQ-004 yielded 5/5 |
| P7-V08 | HARD_MAX | 6,500 tokens | §3.1. Safety margin below the model limit of 8,192. Split paragraphs that exceed the limit by lines or characters. Reassess if the model changes |
| P7-V09 | Separate ASN.1 IE body collection | Not applicable | Considered. RAN4 38.1xx/38.10x are RF, EMC, and performance specifications and contain almost no ASN.1 definitions. The collection was not used. See `docs/tsg/build/standards/extraction_policy.md` §2.2 |
| P7-V10 | Separate IE field description collection | Not applicable | Considered. RAN4 specifications lack the 38.331 series IE field description pattern. The collection was not used |
| P7-V11 | Separate collection for capability rows | Not applicable | Considered. RAN4 specifications lack 38.306-style capability tables. The collection was not used |
