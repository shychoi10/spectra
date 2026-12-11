# Current operation and the original design

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-9/design-spec/tdoc_vectordb_specs(TR).md)

The design and Appendix A retain the original baseline. See the [operational overview](../README.md) for current measurements and [Step 3](../step3_validation.md) for current validation scope. The later recorded files contain eight TRs and 696 chunks. Qdrant contains 692 latest-layer points and eight release-layer points. The release plan's 28 candidates and the stored load report's eight points refer to separate records. These counts leave the original baseline unchanged.

Prefix recall and a pass on some filter CQs do not replace the design criteria for Precision@5, full metadata accuracy, or full KG join accuracy. The H7 and introduction counts, location of the size cap, and Korean query notes in the original design are historical descriptions distinct from current code.

---

# Phase-9: Build a vector database for TR section text

## Step 0. Background

### 0.1 Problem

RAN2 Phase-5 loaded metadata for eight technical reports (TRs) into the Neo4j KG, including titles, status, release, and impact relationships. Phase-9 adds semantic search over the full text of their sections.

### 0.2 What Phase 9 adds

| Requirement | Design |
|------|------|
| Search TR body text by keyword and meaning. | Embed individual sections and store them in Qdrant. |
| Link TR text to the Phase-5 KG. | Join on `trNumber`. |
| Search by release or status. | Index the metadata in the payload. |

### 0.3 Architecture

```
TR DOCX (Phase-5 §2.1) → Parse sections → Chunk → Embed → Qdrant (ran2_tr_sections)
                                                              ↕ trNumber
                                                           Neo4j (Phase-5 KG)
```

### 0.4 Prerequisites

| Prerequisite | Recorded readiness |
|------|------|
| Phase-5 complete (TR KG loaded) | [P5-V01] TechnicalReport and [P5-V02] TRImpact |
| TR DOCX prepared | Phase-5 §2.1 lists the TR DOCX inputs. |
| Qdrant instance | Qdrant |
| Embedding model | Local GPU encoder ([P9-V09]) |

### 0.5 Dependencies

| Dependency | Data provided | Use |
|------------|-----------|------|
| Phase-5 | TechnicalReport nodes (trNumber, trStatus, release) | Metadata filters |
| Phase-5 | TRImpact relationships (TR→TS impact) | KG-based scenarios |
| Phase-7 | Working group's TS section collection | Cross-collection search scenarios |

### 0.6 Relationship to Phases 6, 7, and 8

| Item | Phase-6 (TDoc) | Phase-7 (TS section) | Phase-8 (CR) | **Phase-9 (TR section)** |
|------|----------------|---------------------|--------------|--------------------------|
| Indexed text | TDoc body | TS section | CR change text | **TR section** |
| Collection | WG TDoc VDB | WG TS Section VDB | WG CR Chunk VDB | **WG TR Section VDB** |
| KG join | tdocNumber | sectionId (Phase-3) | tdocNumber (Phase-4) | **trNumber (Phase-5)** |
| Chunking | Section-based | Section plus oversized-section splitting | Four strategies | **Section plus oversized-section splitting** |

### 0.7 RAN2 Phase-9 data characteristics

| Item | RAN2 |
|------|------|
| TR count | All TRs loaded by Phase-5 (§2.1) |
| Split annexes | **None** |
| Void sections | **[P9-V02]** |
| Main-body headings | [P9-V01] |
| H7 use | **None** |
| Collection | **WG TR Section VDB** |

**Recorded characteristics**: No split annexes, no void sections, and no H7. Parse by section headings, split oversized sections, and exclude void and container sections.

### 1. Terminology

| Term | Definition |
|------|------|
| Section | Document unit starting at a heading. Levels 1–6 for the body and 8–9 for annexes. |
| Chunk | Smallest search unit in Qdrant. One chunk per section by default. |
| Oversized section | Section over 10K tokens. Split by subheading or paragraph boundaries. |
| Container section | Structural section with no body or table text. The child sections carry the content. |
| Void section | Removed section with "void" or "Void" in the heading. |
| trSectionId | Unique section ID in the form `{trNumber}-{sectionNumber}` |

### 2. Overview

Store the section text of eight RAN2 TRs in Qdrant to support semantic search.

- **Input**: Eight TR DOCX files
- **Output**: Qdrant collection `WG TR Section VDB`
- **Validation**: CQ tests

### 3. Design steps

| Step | Name | Description |
|------|------|------|
| Step-1 | Goals and scope | Search scenarios and included or excluded content |
| Step-2 | Input documents | TR list, document structures, and section categories |
| Step-3 | Storage structure | Chunking, metadata schema, and Qdrant design |
| Step-4 | Validation | CQ cases and success criteria |

### 4. Out of scope

- LLM summaries and answers. Phase-9 covers retrieval.
- Translation of report bodies. Store the original English text.
- Image binary embeddings. Index text, including linearized equations (§2.7.1).
- Real-time TR updates

---

## Step 1. Goals and scope

### 1.1 Goals

Enable semantic search over RAN2 TR sections so searches can connect structural relationships in the Phase-5 KG to the corresponding text.

### 1.2 User needs

| User | Need | Scenario |
|--------|------|----------|
| 3GPP engineer | “Find TR content on AI/ML for mobility.” | Technical keyword search |
| Standards analyst | “Find the NR architecture sections in 38.804.” | TR and keyword |
| Project manager | “Find discussions of relays in completed TRs.” | Status filter |

### 1.3 Search scenarios

#### Scenario 1. Search technical keywords (vector only)

Use a technical term to search TR section text semantically.
- Example: “sidelink relay L2 architecture” retrieves relevant sections in 38.836.
- Example: “IAB multi-hop topology” retrieves relevant sections in 38.874.

#### Scenario 2. Search by TR and keyword (vector with metadata filter)

Search for a keyword within one TR.
- Example: trNumber="38.804" and “RRC configuration” retrieve RRC sections in 38.804.

#### Scenario 3. Search by status or release and keyword (vector with metadata filter)

Apply a release or status filter before searching.
- Example: release="Rel-19" and “mobility prediction” retrieve relevant sections in 38.744 and 38.822.

#### Scenario 4. Search TR impact on TSs (KG to vector)

Use the Phase-5 KG's TRImpact relationships to retrieve TR sections.
- Example: sections from TRs that influenced 38.331, including 38.744, 38.804, 38.822, and 38.825.
- **DEFER**: Requires Phase-5 KG integration.

#### Scenario 5. Search related TRs (KG to vector)

Search across reports that affected the same TS.
- Example: TRs that affect 38.300 include 38.804, 38.835, 38.836, and 38.874.
- **DEFER**: Requires Phase-5 KG integration.

#### Scenario 6. Cross-collection search

Search across TS and TR section collections.
- Example: “handover procedure” retrieves relevant sections in TS 38.331 and TR 38.744.
- **DEFER**: Requires the Phase-7 working-group TS section collection.

#### Scenario 7. Cross-language semantic search (Korean and English)

Search English TR text with a Korean query.
- Example: “사이드링크 릴레이” retrieves relevant sections in 38.836.
- An earlier Phase-7 run recorded two failures on Korean queries. Keep those results separate from runs with different embedding spaces or queries.

### 1.4 Scenario summary

| Scenario | Search type | Phase-9 alone | DEFER |
|----------|----------|:------------:|:-----:|
| 1. Technical keyword | Vector only | Yes | |
| 2. TR and keyword | Vector and metadata | Yes | |
| 3. Status or release | Vector and metadata | Yes | |
| 4. TR-to-TS impact | KG to vector | | DEFER |
| 5. Related TRs | KG to vector | | DEFER |
| 6. Cross-collection search | Cross-collection | | DEFER |
| 7. Cross-language semantic search | Vector only | Yes | |

### 1.5 Included and excluded content

#### Included

- Parse and chunk the sections of eight TR DOCX files.
- Load Qdrant collection `WG TR Section VDB`.
- Integrate release and status metadata from Phase-5.
- Validate with CQs.

#### Excluded

- Merging split annexes, since the selected RAN2 TRs have none.
- Generating parsed_tr JSON. Phase-5 does not generate it. Parse the DOCX directly.
- LLM answer generation and RAG pipeline
- Evaluating multilingual embedding models

### 1.6 KG integration patterns

| Pattern | Flow | Example |
|------|------|------|
| A: Vector only | Query Qdrant and return results. | Scenarios 1, 2, 3, and 7 |
| B: KG to vector | Query Neo4j for trNumber values, then query Qdrant with that filter. | Scenarios 4 and 5 |
| C: Cross-collection | Search the Qdrant collections for WG TR and TS sections, then merge the results. | Scenario 6 |

### 1.7 Design implications for RAN2

> See §0.7 for the data characteristics. This section explains how they shape the design.

| Item | Implication |
|------|------|
| TR count | Small enough that parallelism is unnecessary. |
| No split annexes | No need for merge logic in the selected scope. |
| Void sections | Keep exclusion logic even though there are few candidates. |
| No H7 | The main body reaches H6 and annex headings are H8–H9. |
| Introduction | Some TRs have one, so retain introduction handling. |
| parsed_tr | Not generated. The parser reads DOCX directly. |
| Collection | WG TR Section VDB (separate per working group) |

---

## Step 2. Input documents

### 2.1 Selected documents

The scope is eight RAN2 TR DOCX files. Each TR consists of one DOCX and has no split annexes.

| TR | File name | Release | Status |
|----|--------|---------|--------|
| 38.744 | 38744-j01.docx | Rel-19 | Living |
| 38.804 | 38804-e00.docx | Rel-14 | Completed |
| 38.822 | 38822-j00.docx | Rel-19 | Completed |
| 38.825 | 38825-g00.docx | Rel-16 | Completed |
| 38.832 | 38832-h00.docx | Rel-17 | Completed |
| 38.835 | 38835-i01.docx | Rel-18 | Completed |
| 38.874 | 38874-g00.docx | Rel-16 | Completed |
| 38.836 | 38836-h00.docx | Rel-17 | Completed |

> See Appendix A for file sizes and the distribution of headings, tables, and tokens. [P9-V01] gives the heading total.

**Path**: `{trNumber}/{trNumber}-{version}.docx` under the TR DOCX input directory

### 2.2 Excluded files

All eight RAN2 TRs are included because none is a draft. RAN1 excluded the 38.742 draft in its corresponding selection.

### 2.3 Common TR structure

```
Foreword                    ← Exclude (boilerplate)
Introduction                ← Include (3 of 8 TRs in the original count)
1  Scope                    ← Include
2  References               ← Exclude (reference list)
3  Definitions/Abbreviations ← Exclude (abbreviations and all 3.x subsections)
4  ...                      ← Include (start of body)
...
N  Conclusions              ← Include
Annex A–E                   ← Include (H8/H9)
Change history              ← Exclude
```

### 2.4 Section categories and counts

#### 2.4.1 All section categories

| Category | Count | Notes |
|------|-----:|------|
| All headings | [P9-V01] | Recognized by the parser |
| Foreword | One per TR | Boilerplate |
| References (§2) | One per TR | Reference list |
| Definitions (§3 and subsections) | [P9-V06] | Few subsections per TR |
| Change History | One per TR | Version history |
| Void | [P9-V02] | Few entries during scanning |
| Container | [P9-V03] | No characters in body or table text |
| **Chunked sections** | **[P9-V04]** | Remaining after exclusions |

#### 2.4.2 Exclusion rules in evaluation order

1. **Foreword**. Heading text contains "Foreword". Exclude boilerplate.
2. **References**. Section number is "2" and the text contains "Reference". Exclude the reference list.
3. **Definitions**. Section number is "3" and the text contains "Definition" or "Abbreviation". Exclude it and its **subsections (3.1–3.3)**.
4. **Change History**. Heading text contains "Change history". Exclude version history.
5. **Void**. Heading text contains "Void" or "void" (case-insensitive substring match). Exclude the removed section.
6. **Container**. After the above rules, exclude structural sections with zero characters in both their body and table text.

Apply the rules in order, and do not reconsider a section already excluded.

### 2.5 Heading depth distribution

[P9-V01] gives the total heading count. See Appendix A for counts and proportions at each level (H1–H9).

**Observed in the design inputs**:
- H3 accounts for the largest share. 38.822 is table-heavy and uses a mostly H3 structure.
- H7 was not used in the recorded corpus. Unlike RAN1, RAN2's main body reaches only H6.
- Annex lead-in paragraphs (`Annex A (…): …`) use H8 or H9. Annex subsections such as `A.1` and `A.2.1` use H1 or H2. Chunk level follows numbering depth rather than style.

### 2.6 Token distribution

#### 2.6.1 Tokens per TR

See Appendix A for the counts and distribution by TR. 38.874 (IAB multi-hop relay) and 38.835 (XR enhancements) are the largest in this comparison. The table-heavy 38.822 is the smallest.

**Note**: The estimate uses `len(paragraph_text) // 4` and excludes table-cell text.
38.822 has few heading-text tokens, but its many tables increase the actual amount of content.

#### 2.6.2 Oversized sections

[P9-V05] gives the measured count of sections over 10K tokens, including table-cell text.
(Recorded in Appendix A after implementation measurements.)

### 2.7 Special elements

| Element | Handling | Notes |
|------|------|------|
| Tables | Extract cell text and include it in the corresponding section chunk. | 38.822 and 38.835 have many tables (§2.1). |
| Images and figures | Retain captions and omit the binary images. | |
| Equations (OMML and equation objects) | Convert to linear text and preserve their position. | §2.7.1 |
| Change history table | Exclude along with the change history section. | |

#### 2.7.1 Equations

| Element | Handling |
| --- | --- |
| OMML equations | Include linearized text in its original position in a paragraph or table cell. Exclude deleted equations inside a tracked-deletion `w:del` element. |
| OLE equation objects (Equation Editor 3 or MathType) | Decode the enclosed MTEF as linear text. If decoding fails or its characters differ from those shown in the preview image, use the characters from the preview. Ignore previews that do not show an equation. |
| Text around equations | Include explanatory prose around the equation, such as variable definitions or introductions. |

**Decision to include equations**

| Item | Details |
| --- | --- |
| **Decision** | Linearize OMML equations and equation objects and insert the result at its original position in the section text or table cell (`docx_text.chunk_text`). Exclude deleted equations. Read section titles without equations (`docx_text.final_text`). Table and figure caption paragraphs (TH and TF styles) use `chunk_text` like other paragraphs, so caption equations are linearized too. |
| **Evidence** | Dropping equations drops subscript or superscript identifiers that occur only inside equations. All eight TRs in the parser's scope were measured. One contained equations. All six non-deleted equations were OMML, with no equation objects. Each equation included at least one subscripted or superscripted identifier absent from the text outside equations (body, tables, footnotes, and endnotes). One of the one distinct identifiers counted by document (100%) occurred only in equations, in 38822-j00.docx. Retaining equations keeps that identifier in the chunks for search. |
| **Measurement** | Count an identifier as present outside equations when the text contains its letters as a substring after whitespace removal or contains its linear rendering. This makes the estimate for equation-only identifiers conservative. The measurement counted the entire document, including equations in sections the parser does not chunk, such as the foreword, references, and change history. |
| **Storage** | The pipeline stores equation text in the chunk body, with no separate equation file. |

### 2.8 Parsing terminology

| Term | Definition |
|------|------|
| Main-text heading | H1–H6 (body sections) |
| Annex heading | H8–H9 (annex sections) |
| Unnumbered heading | Heading without a section number, such as "Introduction" or "Foreword" |
| Table-cell text | Text combined from all cells of a table |

### 2.9 TR characteristics in the original design

| TR | Topic | Key characteristics | Impact type |
|----|------|----------|-------------|
| 38.744 | AI/ML mobility | RRM measurement and event prediction | ExtendSection |
| 38.804 | NR Stage-2 foundation | NR architecture, RRC, MAC, and UE capability | NewTS |
| 38.822 | UE feature list | Track UE features by release in tables. | ExtendSection |
| 38.825 | IIoT PDCP enhancements | PDCP duplication with four copies and prioritization | ExtendSection |
| 38.832 | RAN slicing | Slicing enhancements, with no RAN2 impact | **NoChange** |
| 38.835 | XR enhancements | Power saving and capacity improvements | ExtendSection |
| 38.836 | Sidelink relay | L2 UE-to-UE and network relay | ExtendSection |
| 38.874 | IAB | Multi-hop relay architecture | ExtendSection |

---

## Step 3. Storage structure

### 3.1 Chunk unit

#### 3.1.1 Default rule

**One section per chunk.** Preserve section boundaries to keep the unit of meaning intact.

#### 3.1.2 Chunking by section size

| Condition | Strategy | Notes |
|------|------|------|
| Tokens ≤ 10K | One chunk per section | Most sections |
| Tokens > 10K (oversized) | Split at subheadings or paragraph boundaries. | [P9-V05] sections |
| Container (no body text) | Exclude. | The content is in child sections. |
| Void | Exclude. | Removed section |

#### 3.1.3 Split oversized sections

- Threshold: 10,000 tokens including table-cell text
- Prefer subheading boundaries, then paragraph boundaries.
- Target size: roughly half the embedding model's limit. See implementation settings for the exact value.
- Overlap: 100 tokens
- Minimum chunk size: 50 tokens. Merge smaller pieces into the previous chunk.

### 3.2 Chunk-size limits

| Item | Value | Notes |
|------|-----|------|
| Oversized-section threshold | 10,000 tokens | [P9-V05] |
| Split target | 2,000 tokens per chunk | |
| Overlap | 100 tokens | |
| Minimum chunk size | 50 tokens | |
| HARD_MAX (absolute cap) | 6,500 tokens | [P9-V08]. In the original design, if one paragraph exceeds the cap, integrate `enforce_hard_max` before `01_parse_tr_chunks.py::save_chunks` to split at lines or characters. |
| EMBEDDING_MODEL | [P9-V09] | The encoder declaration defines its name and limit. |

### 3.3 Metadata schema

| Field | Type | Meaning | Example | Index |
|------|------|------|------|--------|
| chunkId | String | `{trSectionId}-{chunkIndex:03d}` | "38.874-4.1-001" | — |
| trSectionId | String | `{trNumber}-{sectionNumber}` | "38.874-4.1" | Keyword |
| trNumber | String | **KG join key** | "38.874" | Keyword |
| sectionNumber | String | Section number or "Introduction" | "4.1" | Keyword |
| sectionTitle | String | Section title | "Example node architecture" | — |
| level | Integer | Heading depth (1–6 or 8–9 in this design) | 2 | Integer |
| parentTrSectionId | String | Parent section ID | "38.874-4" | Keyword |
| release | String | Phase-5 TechnicalReport.release | "Rel-16" | Keyword |
| status | String | Phase-5 TechnicalReport.trStatus | "Completed" | Keyword |
| isAnnex | Boolean | Indicates annex membership (H8/H9 in this design). | false | Bool |
| sourceFile | String | Source file name | "..." | Keyword |
| chunkIndex | Integer | Chunk order when split | 1 | — |
| totalChunks | Integer | Total chunks for this section | 1 | — |
| text | String | Chunk text used for embedding | "<section text generated locally>" | — |
| tokenCount | Integer | `len(text) // 4` approximation in this design | 312 | — |

#### 3.3.1 Comparison with Phase-7 metadata

| Field | Phase-7 (TS) | Phase-9 (TR) | Notes |
|------|-------------|-------------|------|
| Join key | sectionId → Phase-3 KG | trNumber → Phase-5 KG | Different KG targets |
| specNumber | TS number | Replaced by trNumber | |
| release | — | Yes (provided by Phase-5) | TR-specific metadata |
| status | — | Yes (provided by Phase-5) | TR-specific metadata |
| isAnnex | — | Yes | Detect annexes with H8/H9. |
| sourceFile | — | Yes | Track split annexes in RAN1. RAN2 keeps the field even though it uses one file per TR. |

### 3.4 KG join key

- **Join key**: `trNumber` (for example, "38.874")
- **KG node**: `TechnicalReport` (Phase-5)
- **Cypher example**:
  ```cypher
  MATCH (tr:TechnicalReport {trNumber: $trNumber})
  RETURN tr.trTitle, tr.trStatus, tr.release
  ```

### 3.5 Storage examples
The titles and text below are synthetic examples of the storage structure. Each installation generates the actual results by parsing the source documents locally.
#### 3.5.1 Ordinary section

```json
{
  "chunkId": "38.874-4.1-001",
  "trSectionId": "38.874-4.1",
  "trNumber": "38.874",
  "sectionNumber": "4.1",
  "sectionTitle": "Example node architecture",
  "level": 2,
  "parentTrSectionId": "38.874-4",
  "release": "Rel-16",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "...",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<section text generated by local parsing>",
  "tokenCount": 245
}
```

#### 3.5.2 Annex section

```json
{
  "chunkId": "38.804-A.1-001",
  "trSectionId": "38.804-A.1",
  "trNumber": "38.804",
  "sectionNumber": "A.1",
  "sectionTitle": "Example deployment scenario",
  "level": 9,
  "parentTrSectionId": "38.804-A",
  "release": "Rel-14",
  "status": "Completed",
  "isAnnex": true,
  "sourceFile": "...",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<section text generated by local parsing>",
  "tokenCount": 180
}
```

#### 3.5.3 Introduction (unnumbered heading)

```json
{
  "chunkId": "38.804-Introduction-001",
  "trSectionId": "38.804-Introduction",
  "trNumber": "38.804",
  "sectionNumber": "Introduction",
  "sectionTitle": "Introduction",
  "level": 1,
  "parentTrSectionId": null,
  "release": "Rel-14",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "...",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<section text generated by local parsing>",
  "tokenCount": 85
}
```

#### 3.5.4 Oversized section (split)

```json
{
  "chunkId": "38.874-6.2.1-002",
  "trSectionId": "38.874-6.2.1",
  "trNumber": "38.874",
  "sectionNumber": "6.2.1",
  "sectionTitle": "Example topology adaptation",
  "level": 3,
  "parentTrSectionId": "38.874-6.2",
  "release": "Rel-16",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "...",
  "chunkIndex": 2,
  "totalChunks": 5,
  "text": "<section text generated by local parsing>",
  "tokenCount": 1980
}
```

### 3.6 Estimated chunk count

| Item | Estimate |
|------|------|
| All headings | [P9-V01] |
| Excluded (Foreword, References, Definitions, Change History, and Void) | About 40–50 |
| Containers | [P9-V03] |
| Chunked sections | [P9-V04] |
| Additional oversized-section splits | [P9-V05] × about four |
| **Estimated total** | [P9-V04] plus additional splits |

(Record exact measurements in Appendix A after implementation.)

### 3.7 Qdrant collection design

| Item | Value |
|------|-----|
| Collection name | `WG TR Section VDB` |
| Vector dimension | 1024 (encoder declaration [P9-V09]) |
| Distance function | Cosine |
| Payload indexes (Keyword) | trNumber, sectionNumber, parentTrSectionId, trSectionId, release, status, sourceFile |
| Payload index (Integer) | level |
| Payload index (Bool) | isAnnex |

### 3.8 Design decisions

#### 3.8.1 Default to one chunk per section

- **Decision**: Use one chunk per section by default. Split oversized sections.
- **Rationale**: This pattern was tested in RAN2 Phase-7. Section boundaries preserve units of meaning.

#### 3.8.2 Generate trSectionId in the parser

- **Decision**: Generate IDs in the form `{trNumber}-{sectionNumber}`.
- **Rationale**: The Phase-5 KG has no section-level nodes, so joins use trNumber for the TR.

#### 3.8.3 Include release and status metadata

- **Decision**: Include release and trStatus from the Phase-5 TechnicalReport node in each chunk's metadata.
- **Rationale**: Qdrant can filter by release and status without querying the KG.

#### 3.8.4 Name the working-group TR collection

- **Decision**: `WG TR Section VDB` (with a working-group prefix)
- **Rationale**: Follow RAN2 Phase-7's `WG TS Section VDB` naming pattern to support several groups.

#### 3.8.5 Leave out split-annex merging

- **Decision**: Do not implement split-annex merge logic for the selected scope.
- **Rationale**: Each of the eight RAN2 TRs uses one DOCX. Annexes are embedded as H8/H9.

---

## Step-4 Validation

### 4.1 Validation goals

1. Parsing accuracy: Expected count after applying exclusions.
2. Search quality: Meet the per-scenario Precision@5 criterion.
3. Metadata accuracy: 100% for release, status, and isAnnex.
4. KG join integrity: Every trNumber matches a Phase-5 TechnicalReport node.

### 4.2 Success criteria

| Item | Criterion |
|------|------|
| Parser chunk count | [P9-V04] ± 2% |
| Precision@5 (Scenarios 1–3) | ≥ 0.6 |
| Metadata accuracy | 100% |
| KG join | All TR values of trNumber match the Phase-5 TechnicalReport set one to one. |
| CQ pass rate | ≥ 90% of active CQs (observed value [P9-V07]) |

### 4.3 Test cases

#### Scenario 1. Technical keyword search

| ID | Query | Expected TR | Notes |
|----|------|---------|------|
| 1-1 | "sidelink relay L2 architecture" | 38.836 | Sidelink Relay |
| 1-2 | "IAB multi-hop topology adaptation" | 38.874 | IAB |
| 1-3 | "AI ML mobility measurement prediction" | 38.744 | AI/ML |
| 1-4 | "PDCP duplication enhancement" | 38.825 | IIoT |
| 1-5 | "XR power saving capacity enhancement" | 38.835 | XR |
| 1-6 | "NR overall architecture" | 38.804 | NR Stage-2 |

#### Scenario 2. TR and keyword

| ID | trNumber filter | Query | Expected section |
|----|-------------|------|----------|
| 2-1 | 38.804 | "RRC connection establishment" | RRC sections |
| 2-2 | 38.874 | "backhaul adaptation" | IAB backhaul sections |
| 2-3 | 38.744 | "measurement event prediction" | AI/ML prediction sections |
| 2-4 | 38.836 | "UE-to-Network relay" | L2 relay sections |

#### Scenario 3. Status and release filter

| ID | Filter | Query | Expected |
|----|------|------|------|
| 3-1 | release="Rel-19" | "mobility" | 38.744, 38.822 |
| 3-2 | status="Living" | "AI ML" | 38.744 |
| 3-3 | release="Rel-16" | "relay architecture" | 38.874 |

#### Scenario 7. Cross-language semantic search

| ID | Korean query | Expected TR | Notes |
|----|-------------|---------|------|
| 7-1 | "사이드링크 릴레이" | 38.836 | Cross-language |
| 7-2 | "멀티홉 중계 토폴로지" | 38.874 | Cross-language |
| 7-3 | "AI 기반 이동성 관리" | 38.744 | Cross-language |
| 7-4 | "전력 절감 기술" | 38.835 | Cross-language |

### 4.4 Metadata filter tests

| ID | Filter | Expected result |
|----|------|----------|
| F-1 | trNumber="38.832" | Return only sections from 38.832. |
| F-2 | isAnnex=true | Return only annex sections. |
| F-3 | level=1 | Return only H1 sections. |
| F-4 | release="Rel-14" | Return only sections from 38.804. |

### 4.5 Edge-case tests

| ID | Test | Expected |
|----|--------|------|
| E-1 | Empty query | Error or empty result |
| E-2 | Filter on a nonexistent trNumber | Empty result |
| E-3 | Very long query (500+ tokens) | Return results normally. |
| E-4 | Query with special characters | Process normally. |
| E-5 | Search introduction sections | Results with sectionNumber="Introduction" |
| E-6 | Search 38.832 (a NoChange TR) | Return content normally. The report has body text. |

### 4.6 KG join integrity tests (DEFER)

| ID | Test | Expected |
|----|--------|------|
| K-1 | Join Qdrant trNumber to Neo4j TechnicalReport. | Match all TRs. |
| K-2 | Follow Neo4j TRImpact to relevant Qdrant sections. | Trace TR-to-TS impact. |
| K-3 | Check that 38.832 (NoChange) has no related TS. | Zero TRImpact relationships |
| K-4 | Compare trNumber sets. | The intersection of Qdrant and Neo4j covers all TRs. |

### 4.7 Validation sequence

> The case summary in §4.9 gives the CQ counts for the design.

| Stage | Scope | Dependency |
|------|------|--------|
| Phase 1 | Phase-9 only (Scenarios 1, 2, 3, and 7, plus F and E) | None |
| Phase 2 | KG integrity (K-1–K-4) | Phase-5 |
| Phase 3 | Scenarios 4 and 5 | Phase-5 |
| Phase 4 | Scenario 6 (cross-collection) | Phase-7 |
| Phase 5 | LLM answer quality | LLM infrastructure |

### 4.8 Validate natural-language answers (DEFER)

| ID | Query | Expected answer topics | Notes |
|----|------|-------------|------|
| LLM-1 | “Summarize the IAB architecture in 38.874.” | Multi-hop relay and topology adaptation | |
| LLM-2 | “Which RAN2 TRs cover relays?” | 38.836, 38.874 | |
| LLM-3 | “Describe the AI/ML mobility technology in 38.744.” | Measurement prediction and event prediction | |
| LLM-4 | “What technical topics do the Rel-19 TRs cover?” | AI/ML mobility and UE feature list | |
| LLM-5 | “How are 38.804 and 38.331 related?” | NR Stage-2 foundation for RRC | KG integration |

### 4.9 Test case summary

| Category | CQ count | Phase-9 alone | DEFER |
|----------|------:|:------------:|:-----:|
| Scenario 1: Technical keyword | 6 | 6 | |
| Scenario 2: TR and keyword | 4 | 4 | |
| Scenario 3: Status or release | 3 | 3 | |
| Scenario 4: TR-to-TS impact | 2 | | 2 |
| Scenario 5: Related TRs | 2 | | 2 |
| Scenario 6: Cross-collection search | 3 | | 3 |
| Scenario 7: Cross-language semantic search | 4 | 4 | |
| Metadata filters (F) | 4 | 4 | |
| Edge cases (E) | 6 | 6 | |
| KG integrity (K) | 4 | | 4 |
| LLM answers (LLM) | 5 | | 5 |

### 4.10 Design decisions

#### 4.10.1 CQ organization

- Use the complete CQ structure in the §4.9 summary.
- Scope report-specific queries to RAN2 TRs.
- Separate active and deferred cases as shown in §4.9.

#### 4.10.2 Cross-language retrieval risks in the original design

- An earlier RAN2 Phase-7 run recorded failures on some Korean CQs.
- The original design notes the possibility of Korean CQ failures in Phase-9 Scenario 7 as well.
- Diagnose actual failures using their inputs and results. Korean queries remain part of the completion criteria.

---

## Appendix A: Baseline measurements

> **Recorded measurements**

| ID | Item | Baseline | Notes |
|----|------|--------|------|
| P9-V01 | Main-body heading count | 697 | Recognized by the parser (eight TRs) |
| P9-V02 | Void sections | 0 | None in the recorded scan |
| P9-V03 | Container sections | 129 | No body text. Content resides in children. |
| P9-V04 | Final chunks (equal to latest-layer Qdrant points for this measurement) | 692 | 692 file chunks and 692 points with `isLatest=true` in Qdrant. The collection had 700 points total: 692 latest and eight with `releaseAware=true`. The 572 in `parse_summary.json` predates the final 6,500-token split. It is 568 sections (697 headings minus zero void sections and 129 containers) plus four chunks from oversized-section splitting. **P9-V04 counts the final chunks, not the 568 selected sections.** See the README's key figures for per-TR counts. |
| P9-V05 | Oversized sections (10K+) | 4 | All in 38.822, producing four extra chunks. |
| P9-V06 | Definitions excluded | 0 | The original record counts Foreword, References, Definitions, and Change History omissions at the heading level within the 129 containers. |
| P9-V07 | CQ pass rate | **92.6% (25/27)** | 27 active cases in the local `bge-m3` space, recorded in `logs/common/reembedding/local-space-migration/cq-revalidation/RAN2_p9.json`. One FAIL (TR-CQ-2-3) and one WARN (TR-CQ-E-4). The earlier `openai/text-embedding-3-small` space recorded 27/27 with an English search term. An earlier run of that space using a Korean TR-CQ-7-2 query recorded 26/27. An additional local comparison reported the same section for the original Korean and English queries. However, the stored dataset's TR-CQ-7-2 `question` is `multi-hop relay topology` and its `search_query` is `multi-hop relay topology IAB backhaul`. Count its stored result as English retrieval, not as a measurement of Korean retrieval. |
| P9-V08 | HARD_MAX (absolute cap) | 6,500 tokens | The recorded implementation called `enforce_hard_max(chunks, hard_max=HARD_MAX_DEFAULT)` before `01_parse_tr_chunks.py::save_chunks` and split over-limit paragraphs by line or character. Historical reference: `logs/capability/answer/improvements/post_p2b_v2_violations.json`. |
| P9-V09 | EMBEDDING_MODEL | `BAAI/bge-m3` | Adopted encoder. Maximum 8,192 tokens. |

### Chunk counts by TR

| TR | Sections | Containers | Chunkable | Oversized | Chunks | Annex | Intro |
|----|-----:|----------:|--------:|------:|-----:|------:|------:|
| 38.744 | 65 | 20 | 45 | 0 | 45 | 0 | 0 |
| 38.804 | 92 | 13 | 79 | 0 | 79 | 16 | 1 |
| 38.822 | 172 | 13 | 159 | 4 | 163 | 1 | 0 |
| 38.825 | 72 | 22 | 50 | 0 | 50 | 0 | 0 |
| 38.832 | 39 | 11 | 28 | 0 | 28 | 0 | 0 |
| 38.835 | 61 | 11 | 50 | 0 | 50 | 33 | 0 |
| 38.836 | 80 | 16 | 64 | 0 | 64 | 0 | 0 |
| 38.874 | 116 | 23 | 93 | 0 | 93 | 5 | 0 |

> See [P9-V01] for headings, [P9-V03] for containers, [P9-V04] for final chunks, and [P9-V05] for oversized sections.
