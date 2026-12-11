# Phase 6: TDoc vector database build (RAN4)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md)

## Interface for parsing and enriching a single TDoc

The existing parsing and enrichment CLIs 03 through 07 use `--tdoc` to select the exact TDoc number in one meeting.
For 03, pass one real meeting folder with `--meetings`. For 04 through 07, pass the meeting ID of the parsed output with `--meeting`.
The tools stop if the WG or TDoc number differs or a selection input is missing. Script 03 retains the document ownership check within the meeting.
Outputs and ownership records for documents outside the selection remain unchanged.

`--limit` limits the number of documents processed. `--resume` and script 07's `--force` keep their existing rules for determining completion.
A valid document without figures completes step 04 with nothing to process. Scripts 04 through 07 first check the selected document's `chunks.json`.
For examples and when to rerun after the original changes, see
[the single-document selection guide](../step1_parsing.md#parse-and-enrich-just-one-tdoc).

## **Step 0: Background**

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase 1 | TDoc metadata (P1-Vxx) | No full-text TDoc search |
| Phase 2 | Resolution content | No full-text TDoc search |
| **Phase 6** | **Original TDoc content** | - |

### 0.2 What this phase adds

| Available before Phase 6 | Added in Phase 6 |
| --- | --- |
| Search by TDoc title | Search the TDoc body |
| Search Resolution content | Search detailed content in original TDocs |
| Keyword matching | Semantic search, including similar meanings |

### 0.3 Architecture

```
┌─────────────────────────────────────────────────┐
│                  User question                  │
└─────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────┐
│            LlamaIndex (Orchestrator)            │
└─────────────────────────────────────────────────┘
                         │
             ┌───────────┴─────────────────┐
             ▼                             ▼
┌────────────────────────┐     ┌────────────────────────┐
│   Neo4j (Phases 1–5)   │     │    Qdrant (Phase 6)    │
│    Structured links    │     │   Original TDoc text   │
│         Neo4j          │     │    ran4_tdoc_chunks    │
└────────────────────────┘     └────────────────────────┘
```

### 0.4 Prerequisites

> This vector database extends the Phase 1–5 knowledge graph.
>
> - Links to Phase 1 TDoc metadata by `tdocNumber` (R4-\d{7} pattern).
> - Links to Phase 2 Resolutions to search referenced TDocs.
> - Uses KG filters such as company, release and meeting.
> - Basic semantic search also runs without KG data.

### 0.5 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 1 TDoc metadata | Required | KG links and metadata filters |
| Phase 2 Resolutions | **Required only for scenario 3** (optional otherwise) | Scenario 3 (find evidence for a Resolution) |
| Phases 3–5 | None | No direct dependency. Metadata enrichment uses only Phase 1 source, release and agendaItem. |

**R-J6 dependencies by scenario**

- **Basic semantic search (scenarios 1 and 2)** runs with Phase 1 alone.
- **Scenario 3 (find evidence for a Resolution)** requires Phase 2 Resolution instances. Without the Phase 2 load, scenario 3 is **not guaranteed to work**. Phase 2 is optional for the overall pipeline, but required for this scenario.
- Reproduction checklist: confirm the Phase 2 Neo4j load before verifying scenario 3.

### 0.6 RAN4-specific characteristics

| Characteristic | RAN4 | Design consequence |
| --- | --- | --- |
| TDoc prefix | R4-\d{7} | Seven-digit TDoc number |
| Meeting count | [P6-V01] | - |
| TDoc count | [P6-V02] | Large corpus |
| Domain | **RF/EMC/Antenna** | RF, EMC and conformance terminology |
| Document characteristics | **Emphasis on band-combination tables** | High table density |
| Neo4j port | **7690** | Default from the RAN4 registry. An explicit URI or environment variable must use that port. |
| Qdrant collection | **WG TDoc VDB** | Name with the WG prefix |

---

### 1. Terminology

| Term | Definition |
| --- | --- |
| Chunk | Portion of a document used as one retrieval unit |
| Embedding | Vector representation of text |
| Semantic search | Similarity search based on meaning |
| Hybrid search | Search combining KG and vector retrieval |

---

### 2. Overview

| Item | Details |
| --- | --- |
| Goal | Semantic search over original TDocs |
| Intended users | Standards and patent/IP professionals |
| Existing components | Neo4j (TDoc metadata and Resolutions) — Neo4j KG URI |
| Components added | Qdrant (original TDoc content) — WG TDoc VDB |
| Data source | TDoc DOCX files ([P6-V02]) |

---

### 3. Design steps

| Step | Name | Key question | Deliverable |
| --- | --- | --- | --- |
| Step 1 | Goals and scope | What should users be able to search? | Search scenarios and inclusion/exclusion criteria |
| Step 2 | Data sources | How are the documents structured? | Document structure analysis |
| Step 3 | Storage structure | How should the data be stored? | Chunk boundaries, metadata and KG join keys |
| Step 4 | Validation | How do we check that it works? | Test scenarios and success criteria |

---

## Step 1: Objectives and scope

---

### 1.1 Goals and scope

| Item | Details |
| --- | --- |
| Primary goal | Semantic search over original TDocs and natural-language answers |
| Intended users | Standards and patent/IP professionals |
| **Scope** | **All TDocs from RAN4#78 through #117, including bis variants ([P6-V01]: 68 meetings after remeasurement, previously 58, same as Phase 1 [P1-V04])** |

---

### 1.2 Search scenarios

### Scenario 1: Search by technical keywords

| Example question | Expected result |
| --- | --- |
| "Proposals on FR2 inter-band CA RF requirements" | Return TDocs with relevant FR2 CA content |
| "HPUE power class 2 SAR analysis" | Return TDocs containing detailed HPUE SAR analysis |

### Scenario 2: Search by company and technology

| Example question | Expected result |
| --- | --- |
| "FR2 requirements proposed by Qualcomm" | Search for FR2 in the bodies of TDocs submitted by Qualcomm |
| "Ericsson proposals on band combinations" | Search for band combinations in TDocs submitted by Ericsson |

### Scenario 3: Find evidence for a Resolution

| Example question | Expected result |
| --- | --- |
| "What were the details of the proposal behind this Agreement?" | Follow the Resolution to its referenced TDoc and return the original content |

### Scenario 4: Search by specification clause

| Example question | Expected result |
| --- | --- |
| "CR proposals related to 38.101-1" | Search the bodies of CRs and proposals related to that specification |
| "Proposals to change TS 38.133 RRM requirements" | Search the bodies of CRs and proposals related to that specification |

### Scenario 5: Semantic search for related terms

| Example question | Expected result |
| --- | --- |
| Search for "RF requirements" | Return TDocs containing terms such as "RF requirements" or "UE transmit power" |
| Search for "OTA testing" | Return TDocs containing terms such as "over-the-air" or "radiated performance" |

---

### 1.3 Inclusion and exclusion

### Include

| Item | Description |
| --- | --- |
| TDoc body text | Proposals, technical explanations and similar content |
| Text in TDoc tables | Table cell text, including many band-combination tables |
| Table and figure captions | For example, "Table 1: ..." and "Figure 1: ..." |
| Text surrounding equations | Explanatory context for equations |
| Equations (OMML and equation objects) | Insert linear notation at the original position in the paragraph (§3.6.3) |
| CR-Form technical explanations | Reason for change and Summary of change |

### Exclude

| Item | Reason |
| --- | --- |
| Figure binaries | Retain original figures for rendering and use their captions in searchable chunks |
| Deleted equations (inside tracked change `w:del`) | Not part of the final text |
| Headers, footers and tables of contents | Would add noise to search |
| Bibliography of the contribution itself | Would add noise to search. Proposals changing Section 2 (References) of a specification are retained: lines made entirely of tracked insertions (`w:ins` or `w:moveTo`), their section headings and any section containing the standard Section 2 lead-in (`constitute provisions of the present document`). |
| Cover sheet | Metadata is already in the KG |
| PPTX files | Their structure differs from DOCX |
| CR-Form metadata | Handled by the KG |

---

### 1.4 KG integration patterns

| Pattern | Description | Example |
| --- | --- | --- |
| Vector → KG | Run semantic search, then look up metadata | Search FR2, get matching TDocs, then look up company and status |
| KG → Vector | Filter by metadata, then run semantic search | "Search Qualcomm TDocs for FR2" |
| KG → Vector → KG | Follow Resolution to TDoc to full text | Follow Agreement to referenced TDoc to body text |

---

## Step 2: Data sources

---

### 2.1 Source documents

| Item | Details |
| --- | --- |
| Meetings | RAN4#78 through #117, including bis variants ([P6-V01]: 68 meetings after remeasurement, previously 58) |
| Total TDocs | [P6-V02] (DOCX files) |
| Document format | DOCX |
| Meeting prefix | TSGR4_ |
| TDoc prefix | R4- (seven digits) |

---

### 2.2 TDoc document structure

| Section | Description | Search |
| --- | --- | --- |
| Cover sheet | TDoc number, meeting, source and other metadata | In KG |
| Table of contents | Section list | Excluded |
| Introduction | Background and WID references | Included |
| Discussion/Analysis | Technical analysis and simulations | Included |
| Proposal | Proposal summary | Included |
| Conclusion | Conclusions | Included |
| References | Bibliography | Excluded |

---

### 2.3 RAN4 document types

| Type | Characteristics | Notes |
| --- | --- | --- |
| discussion | RF analysis, band combinations and simulations | High table density |
| LS in/out | Coordination requests to or from other WGs | Short |
| CR/draftCR | Proposed specification changes | CR-Form and Text Proposal |
| report | Final minutes | Very long |

---

### 2.4 Special elements

| Element | For vector search | For rendering | Measured count |
| --- | --- | --- | --- |
| Table | Extracted text and caption | Original table as HTML | - |
| Figure | Caption only | Original image | [P6-V05] |
| Equation (OMML or equation object) | Linear notation in its original position, excluding deleted equations | LaTeX (`equations.json`) | [P6-V06] |
| CR-Form | Technical explanations only | - | - |

<a id="cr-form-extraction"></a>
### 2.4.1 CR-Form structure

Among the first three top-level tables, find the table with a `CR-Form` or `CHANGE REQUEST` marker. Determine the form's extent from its row labels. The parser does not unconditionally discard three tables.

| Region | Handling |
| --- | --- |
| Technical explanation fields in the form | Identify fields such as Reason and Summary and extract them to the `CR-Form` section |
| Metadata-only fields and paragraphs between parts of the form | Exclude |
| Body and tables after the form | Extract to `Text Proposal` in document order |
| Discussion body and tables before the form | Extract by section, excluding the cover and bibliography |

If there is no body after the form, the draft may contain all its body text in a single table. Preserve the form table's text as `Text Proposal`. In this case, do not generate a duplicate `CR-Form` section.

---

## Step 3: Storage structure

---

### 3.1 Chunk units

| Document type | Chunk unit | Description |
| --- | --- | --- |
| discussion (short) | Whole document | One chunk |
| discussion (standard or long) | Section | Based on headings |
| discussion (very long) | Subsection | For example, 2.1 or 2.2 |
| CR / draftCR | Technical explanations and Text Proposal | Extract the technical explanation fields of the CR-Form and skip metadata-only fields |
| LS | Whole document | Short document |

> **E-7 Known limitation: The same CR may be indexed in the Phase 6 TDoc collection and the Phase 8 CR collection**
> - **Behavior**: Both collections index the same CR TDoc: the Phase 6 TDoc collection uses Text Proposal chunks (chunkId=`{tdocNumber}-{idx:03d}`), while the Phase 8 CR collection uses the four chunking strategies A/B/C/D (chunkId=`{tdocNumber}-header-{crNumber}` or `{tdocNumber}-body-{idx:03d}`). The collection names are in Appendix A of the Phase 6 and Phase 8 specifications.
> - **Rationale**: Each collection serves different queries. Phase 6 retrieves TDocs by meeting and agenda context alongside discussion and LS documents. Phase 8 searches both CR metadata and content through several strategies and uses metadata such as sectionId and crCategory. The two collections deliberately index the same CR to separate search responsibilities.
> - **Retrieval policy**: The orchestration layer prioritizes **Phase 8 for CR queries** and **Phase 6 for discussion and LS queries**. If it combines results, it deduplicates by `tdocNumber` and reranks based on Phase 8 metadata.
> - **Operations**: When rerunning Phase 10 or 11, **update both collections together** to prevent stale results from appearing on one side. See Phase 11 design §§0.4 and 5.5.
> - **Related sections**: Phase 8 design §3.2 (four strategies) and §3.1.1 of this document (chunk size limits for both collections).

> Section heading detection tests the following rules in order and uses the first match.
> 1. A paragraph style named `Heading N` indicates level N. Use the style name instead of styleId because localized Word versions may use IDs such as `30` or `Titre3`.
> 2. A style declaring an outline level (`w:outlineLvl` 0–8) is a heading at level value+1. If it does not declare a level, use the value inherited through `w:basedOn`. Ignore direct paragraph formatting. This catches custom and localized headings such as `RAN4 H1`, `3GPP H2`, `H3_Proposal` and `标题一`. The document styles `Title` and `Subtitle` are cover text and are excluded.
> 3. If the style does not identify a heading, check the numbering pattern. A number followed by a space and immediately by text (`2.1 Discussion`, with no limit on numbering depth), or a multi-level number followed by exactly one tab and then text (`5.2.2\tGeneral`), starts a heading. Heading level follows numbering depth. A single-level number followed by a tab (`1.\tThe UE …`) or a space and tab (`2. \tThe …`) is a numbered list. Two tabs (`30.04.2024\t\t…`) mark a change history row. Paragraphs with 3GPP list styles `B1`–`B5` and table-of-contents rows ending in a page number are not headings.
>
> No rule treats a paragraph in `toc N` or `Contents N` style as a heading (see §1.3). A few styles that declare outline levels, such as `Contact` (contact details) and `Separation` (`< Unchanged sections omitted >`), do not mark section headings by intent but are still recognized by the parser.

### 3.1.1 Chunk size limits

| Item | Value |
| --- | --- |
| Minimum chunk | Declared by the parser in [ChunkEngine.MIN_TOKENS](../../../../../../../../scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/parse_tdoc_lib.py) |
| Maximum chunk | 2,000 tokens |
| Overlap | 100 tokens |

---

### 3.2 Metadata schema

| Field | Type | Description | Example | KG mapping |
| --- | --- | --- | --- | --- |
| chunkId | String | Chunk ID | R4-2104508-003 | - |
| tdocNumber | String | TDoc number | R4-2104508 | Tdoc.tdocNumber |
| meetingId | String | Meeting ID | RAN4#100-e | Meeting |
| source | Array | Submitting companies | ["Qualcomm"] | Company |
| type | String | Document type | draftCR | Tdoc.type |
| release | String | Release | Rel-18 | Release |
| agendaItem | String | Agenda | 6.1.1 | AgendaItem |
| title | String | Title | FR2 inter-band CA | Tdoc.title |
| sectionTitle | String | Section title | 2. Discussion | - |
| chunkIndex | Integer | Position | 3 | - |
| content | String | Text content | (text) | - |
| tokenCount | Integer | Number of tokens | 450 | - |

> chunkId: `{tdocNumber}-{chunkIndex:03d}`
> Look up metadata in Neo4j (Neo4j KG URI) by tdocNumber.
> The parser's `MetadataResolver` tries the explicit URI, `NEO4J_URI`, `NEO4J_BOLT` and then the WG registry. With no override it uses the RAN4 registry URI. If the selected port differs from the registered RAN4 port, it refuses the connection before opening it.

---

### 3.3 KG join key

```
[Qdrant chunk]                      [Neo4j KG]
tdocNumber: "R4-2104508" ──────→ (Tdoc {tdocNumber: "R4-2104508"})
```

---

### 3.4 Storage for rendering

```
{TDoc parse output root}/{meeting_id}/{tdoc_number}/
├── chunks.json
├── figures/ (index.json + media/)
├── tables/ (index.json + html/)
└── equations.json
```

**Example Figure index.json structure**:

```text
{
  "tdocNumber": "<TDoc number>",
  "meetingId": "<meeting ID>",
  "figures": [
    {
      "figureId": "FIG-<TDoc number>-001",
      "figureNumber": "Figure 1",
      "caption": "Figure 1: <caption>",
      "filePath": "media/image1.emf"
    }
  ],
  "image_count": <integer>,
  "caption_count": <integer>,
  "matched_count": <integer>
}
```

Top-level Figure index.json fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| tdocNumber | String | Yes | TDoc number |
| meetingId | String | Yes | Meeting ID |
| figures | Array | Yes | Array of Figure objects |
| image_count | Integer | Yes | Total images in the document |
| caption_count | Integer | Yes | Number of images with captions |
| matched_count | Integer | Yes | Number of entries matched to a figure file (with `filePath`) |

Figure object fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| figureId | String | Yes | Unique Figure ID in the form `FIG-{tdocNumber}-{sequence:03d}` |
| figureNumber | String | No | Figure number extracted from the caption |
| caption | String | No | Figure caption |
| filePath | String | Yes | Path under media/. If the primary image part is absent, use its paired fallback image, then a content part (chart, SmartArt data, ink XML or OLE object without a preview). For a grouped shape or canvas without any parts, use the figure-unit XML (`media/drawings/drawing{n}.xml`). Set it to an empty string if the source has no included content, for example an external link or a missing relationship target. |
| moreFilePaths | String[] | No | Paths to additional parts when the figure has more than one. List image parts in document order, followed by content parts. Omit the key if the figure has only one part. |

### 3.4.1 Figure caption matching

See the [shared contract](../../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-figure-captions) for the summary and expected results on synthetic layouts. Run the [caption-matching regression tests](../../../../../../../../scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py) to verify the implementation.

---

### 3.5 Qdrant collection

| Item | Value |
| --- | --- |
| Collection name | WG TDoc VDB |
| Vector dimension | Defined in the central `embedding_registry` (currently 1024) |
| Distance metric | Cosine |

---

### 3.6 Design decisions

### 3.6.1 Neo4j port (RAN4; lesson 26)

| Item | Details |
| --- | --- |
| **Decision** | The parser defaults to the RAN4 registry URI. It checks the port for an explicit URI or an environment override against the registered port. The metadata enrichment CLI uses the registered URI for `--wg RAN4`. |
| **Rationale** | The registered Bolt port for RAN4 is 7690. Checking it avoids connecting to a different WG's KG when another URI remains in the environment. |

### 3.6.2 Collection name (lesson 27)

| Item | Details |
| --- | --- |
| **Decision** | WG TDoc VDB (with WG prefix) |
| **Rationale** | A single Qdrant instance and WG-prefixed collections |

### 3.6.3 Include equations and exclude PPTX

| Item | Details |
| --- | --- |
| Equations | Convert equations (OMML and embedded equation objects) to linear notation and insert them at the original position in the chunk body (`docx_text.chunk_text`). Exclude equations inside a tracked deletion (`w:del`). Store LaTeX separately in `equations.json` for rendering. |
| Why include equations? | A subscripted or superscripted identifier that appears only in an equation is entirely absent from the chunk if equations are dropped. Across two recent meetings (TSGR4_118bis and TSGR4_119), the parser selected 3,985 ZIP-format documents, of which 847 contained equations. Of 11,570 equations not marked deleted (9,946 OMML and 1,624 equation objects), 8,524 had subscripted or superscripted identifiers. In 7,011 of those equations, at least one such identifier did not occur in the non-equation text of the same document (body, tables, footnotes or endnotes). At document level, 4,313 of 5,506 subscripted or superscripted identifiers appeared only in equations (R4-2605323 had 423 equations and 93 of its 106 identifiers appeared only in equations). |
| Measurement method | We used a broad match: an identifier counted as present outside an equation if the non-equation text with spaces removed contained the identifier as a substring or contained its exact linear notation. This makes the estimate of identifiers found only in equations conservative. |
| PPTX | Out of scope |

### 3.6.4 Chunk units

| Item | Details |
| --- | --- |
| **Decision** | Section and subsection boundaries |
| **Rationale** | Preserve units of meaning |

---

## Step 4: Validation

---

### 4.1 Success criteria

| Metric | Description |
| --- | --- |
| Recall@10 | Expected TDocs appear in the top 10 |
| Metadata accuracy | 100% |
| KG link integrity | tdocNumber matches |

---

### 4.2 Competency questions designed independently from retrieval results, using the Neo4j KG

| # | Scenario | Search query | expected | selection_method |
| --- | --- | --- | --- | --- |
| 001 | Technical keyword | FR2 inter-band CA testing | R4-2104508 and four others | Neo4j: title CONTAINS 'FR2' |
| 002 | Technical keyword | RedCap UE HD-FDD switching | R4-2104450 and four others | Neo4j: title CONTAINS 'RedCap' |
| 003 | Technical keyword | HPUE sidelink FDD SAR | R4-2104531 and four others | Neo4j: title CONTAINS 'HPUE' |
| 004 | Company | Qualcomm FR2 | R4-2002873 and four others | Neo4j: SUBMITTED_BY Qualcomm |
| 005 | KG integration | NTN UL synchronization RRM | R4-2104462 and four others | Neo4j: title CONTAINS 'NTN' |
| 006 | Comparative analysis | V2X sidelink demodulation | R4-2104573 and four others | Neo4j: title CONTAINS 'V2X' |

**Avoid circular validation** by selecting expected results independently in Neo4j. Do not copy retrieval results (lesson 29).

---

### 4.3 Validate metadata filters

| Test | Filter | Expected |
| --- | --- | --- |
| F-1 | meetingId=RAN4#100-e | 100% |
| F-2 | type=CR | Only matching results |
| F-3 | release=Rel-18 | Only matching results |
| F-4 | source=["Qualcomm"] | Only matching results |

---

### 4.4 Validation levels

| Level | Name | Checks |
| --- | --- | --- |
| 1 | Integrity | Chunk counts and metadata completeness |
| 2 | Search | Recall@10 for six CQs |
| 3 | Filter | 100% accurate metadata filters |
| 4 | KG | Neo4j and Qdrant consistency |

---

### 4.5 Measured validation results

| Level | Result | Notes |
| --- | --- | --- |
| 1 Integrity | [P6-V08] | Unique chunkIds (for total chunks see [P6-V03]) |
| 2 Search CQ | [P6-V10] | Independent expected results |
| 3 Filter | [P6-V09] | |
| 4 KG matching | [P6-V07] | tdocNumber matches between Neo4j and Qdrant |

---

## Step 2: Data sources in detail

---

### 2.1 RAN4 meeting list ([P6-V01])

| Meeting group | Notes |
| --- | --- |
| RAN4#80–94 | Early NR (Rel-15–16) |
| RAN4#95-e through #100-e | E-meeting period |
| RAN4#101-e through #110bis | Main NR work (Rel-17) |
| RAN4#111 through #116bis | NR expansion (Rel-18–19) |

Meeting prefix: `TSGR4_`. ID format: `RAN4#{num}[bis][-e]`

### 2.2 TDoc file layout

```
{converted meeting data root}/TSGR4_{num}/
└── Docs/
    └── R4-{7digit}/
        ├── R4-{7digit}.docx        # Main document
        └── R4-{7digit}_*.docx      # Supplement (e.g. annex)
```

### 2.3 TDoc types (RAN4)

| Type | Characteristics |
| --- | --- |
| discussion | Technical analysis, simulations and band combinations |
| LS in/out | Cross-WG coordination (RF impact notices) |
| CR/draftCR | Proposed changes to a TS |
| report | Final Minutes Report |
| other | |

### 2.4 Document length distribution (measured against [P6-V02] TDocs)

| Type | Criterion | Notes |
| --- | --- | --- |
| Short | < 30 paragraphs | LS and short discussion documents |
| Standard | 30–200 paragraphs | Typical discussion documents |
| Long | 200–500 paragraphs | Comprehensive analysis and simulations |
| Very long | 500+ paragraphs | Final reports and large analyses |

### 2.5 RAN4-specific TDoc characteristics

| Characteristic | Description |
| --- | --- |
| Band-combination tables | Most TDocs contain band-combination analysis tables |
| Simulation results | Many RF simulation graphs, including CDFs |
| OTA measurement results | Tables of measurement data |
| LS volume | Many LS documents coordinate with other WGs |
| Final minutes | Available for each meeting |

### 2.6 Handling special elements

### 2.6.1 Tables

| Type | Handling |
| --- | --- |
| RF requirements table | Extract cell text and captions |
| Band-combination table | Preserve headers and cell text |
| Agreement or Proposal box | Extract text from the 1×1 table. High retrieval value. |
| HTML table | Strip tags and retain the text |

### 2.6.2 Figures

| Type | Vector search | Rendering |
| --- | --- | --- |
| RF simulation graph | Caption only | Original image |
| CDF or bar graph | Caption only | Original image |
| Measurement setup diagram | Caption only | Original image |

### 2.6.3 Equations

| Type | Vector search | Rendering |
| --- | --- | --- |
| Power calculation equations | Insert linear notation in its original position | LaTeX |
| EVM equations | Insert linear notation in its original position | LaTeX |
| Channel model equations | Insert linear notation in its original position | LaTeX |

### 2.6.4 CR-Form structure

Apply the [form detection and technical explanation extraction rules](#cr-form-extraction).

---

## Step 3: Storage in detail

---

### 3.1 Chunk units by document type

| Document type | Chunk unit | Description |
| --- | --- | --- |
| discussion (short) | Whole document | One chunk with no section structure |
| discussion (standard or long) | Section | Introduction, Discussion, Proposal |
| discussion (very long) | Subsection | For example, 2.1 or 2.2 |
| CR / draftCR | Header and body | Phase 6 handles these independently from Phase 8 |
| LS in / LS out | Whole document | Short documents |
| report | By section or excluded | Very long documents |

### 3.2 Chunk size limits

| Item | Value | Notes |
| --- | --- | --- |
| Minimum chunk | Declared by [MIN_TOKENS](../../../../../../../../scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/07_rechunk_all.py) in the rechunking code | Merge below this threshold |
| Maximum chunk | 2,000 tokens | Split when exceeded |
| Overlap | 100 tokens | Preserve context at splits |
| HARD_MAX (absolute limit) | [P6-V11] tokens | Split an individual paragraph exceeding the limit by line or character. Enforced by the regular pipeline hook. |
| EMBEDDING_MODEL | [P6-V12] | Model limit of 8,192 tokens |

### 3.3 Detailed metadata mapping

| Vector DB field | Phase 1 KG mapping | Notes |
| --- | --- | --- |
| tdocNumber | Tdoc.tdocNumber | Direct key |
| meetingId | Name of the parsed output directory (`vectordb/parsed/tdocs/{WG}/{directory}`). `02_load_qdrant.load_chunks_from_directory` uses `meeting_dir.name` verbatim. This comes from the TDoc list rather than the normalized ID, so it may differ from `Meeting.canonicalMeetingNumber`. | Not a one-to-one string match. A meeting with a format suffix is stored under a different name from its normalized ID. |
| source | Company.name (via :SUBMITTED_BY) | Many-to-many (multiple companies) |
| type | Tdoc.type | Direct mapping from the 3GPP TDoc list Type ('discussion', 'CR', 'other', 'draftCR', 'pCR', 'LS out', etc.). `02_load_qdrant.load_chunks_from_directory` stores `metadata.type` from chunks.json, written by `01_enrich_metadata.py`. The parser writes the top-level chunks.json `type` to indicate how it splits the body ('CR', 'draftCR', 'LS_in', 'LS_out', 'report' or 'discussion'. A pCR without a CR form is 'discussion'). It is not used for type filtering, except as a fallback when the document is absent from the KG and `metadata.type` is empty. |
| release | Release.name (via :TARGET_RELEASE) | 1:1 |
| agendaItem | AgendaItem.agendaNumber (via :BELONGS_TO) | 1:1 |
| title | Tdoc.title | Direct |

### 3.4 KG join details

```
[Vector DB chunk]                   [Neo4j Phase 1 KG]
tdocNumber: "R4-2104508" ──────→ (Tdoc {tdocNumber: "R4-2104508"})
                                          │
                                          ├── :SUBMITTED_BY → (Company {name: "Qualcomm"})
                                          ├── :PRESENTED_AT → (Meeting {canonicalMeetingNumber: "RAN4#100-e"})
                                          ├── :TARGET_RELEASE → (Release {name: "Rel-18"})
                                          ├── :BELONGS_TO → (AgendaItem {agendaNumber: "6.1.1"})
                                          └── :REFERENCED_BY → (Resolution)
```

### 3.5 Detailed file layout for rendering

```
{TDoc parse output root}/{meetingId}/{tdocNumber}/
├── chunks.json           # Chunks and metadata
├── figures/
│   ├── index.json        # Figure metadata list (see [P6-V05])
│   └── media/            # Original images (PNG, EMF, etc.)
├── tables/
│   ├── index.json        # Table metadata
│   └── html/             # Tables converted to HTML
└── equations.json        # Equations: OMML and equation objects. OMML entries include LaTeX (see [P6-V06]).
```

---

## Step 4: Validation in detail

---

### 4.1 Detailed validation levels

| Level | Name | Checks | Dependencies |
| --- | --- | --- | --- |
| 1 | Integrity | Unique chunkIds, token ranges and complete metadata | None |
| 2 | Search | Recall@10 for six CQs | OpenRouter API — **historical measurement in the pre-migration remote embedding space** |
| 3 | Filter | 100% accurate metadata filtering | Qdrant index |
| 4 | KG | Neo4j and Qdrant consistency (100 samples) | Phase 1 KG |

### 4.2 Level 1: Integrity

| Item | Criteria |
| --- | --- |
| Unique chunkIds | 100% |
| Standard token range (100–2000) | ≥90% |
| Undersized (<100) | <10% |
| Oversized (>2000) | <5% |
| Empty (0) | <1% |

> See [P6-V03] for the total chunk count and [P6-V08] for the overall measured result.

### 4.3 Level 3: Filtering

| Category | Description |
| --- | --- |
| Single filter | One condition such as meetingId, type, release or source |
| Combined filter | Two or more conditions |

> Overall measured result: [P6-V09]

### 4.4 Level 4: KG consistency results

The target is a match rate of at least 80% from Neo4j samples to Qdrant. See [P6-V07] for the measured match count.

### 4.5 Level 2: CQ results

See [P6-V10] for the overall measured results (scenario categories 1–5).

> The user updated the CQ dataset to v2.0. The `expected_tdocs` values were selected independently from the Neo4j KG.

---

## Appendix A: Baseline measurements

| ID | Item | Measurement | Notes |
| --- | --- | --- | --- |
| P6-V01 | Meetings | 68 | Remeasured after incremental updates. Same as Phase 1 [P1-V04]. |
| P6-V02 | Parsed TDocs | 144,015 | |
| P6-V03 | Total chunks | 503,394 | |
| P6-V04 | Qdrant points | 643,758 | Remeasured after the Phase 11 incremental update (+658). |
| P6-V05 | Figure | 259,654 | |
| P6-V06 | Equation | 505,792 | LaTeX 99.8% |
| P6-V07 | Neo4j matches | 126,612 | 87.9% |
| P6-V08 | Level 1 | ✅ PASS | |
| P6-V09 | Level 3 | ✅ 25/25 PASS | |
| P6-V10 | Level 2 CQ | 5/6 PASS + 1/6 PARTIAL | Measured in v4.0 (confirmed against `logs/tsg/RAN/formal/RAN4/phase-6/cq_search_results.json`). VDB-CQ-004 was PARTIAL. |
| P6-V11 | HARD_MAX (absolute limit) | 6,500 tokens | Additional guard in the regular pipeline. `parse_tdoc_lib.py` calls `enforce_hard_max(chunks)` immediately before saving chunks. An over-limit paragraph is split. Canonical historical record: `logs/capability/answer/improvements/post_p2b_v2_violations.json`. |
| P6-V12 | EMBEDDING_MODEL | Local `BAAI/bge-m3` from the central registry | Use the token budget declared for this encoder. Preserve remote-space evaluation as a record from before migration. |
