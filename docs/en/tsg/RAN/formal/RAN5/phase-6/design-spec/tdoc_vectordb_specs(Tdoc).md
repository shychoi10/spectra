# Phase 6: TDoc vector database build (RAN5)

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md)

Examples of body text, context and equations use placeholders or synthetic values to show the field structure. Each user generates the actual source and parsed output locally. Historical build counts refer to the scope recorded in the relevant section.

## Interface for parsing and enriching a single TDoc

The existing parsing and enrichment CLIs 03 through 07 use `--tdoc` to select the exact TDoc number in one meeting.
For 03, pass one real meeting folder with `--meetings`. For 04 through 07, pass the meeting ID of the parsed output with `--meeting`.
The tools stop if the WG or TDoc number differs or a selection input is missing. Script 03 retains the document ownership check within the meeting.
Outputs and ownership records for documents outside the selection remain unchanged.

`--limit` limits the number of documents processed. `--resume` and script 07's `--force` keep their existing rules for determining completion.
A valid document without figures completes step 04 with nothing to process. Scripts 04 through 07 first check the selected document's `chunks.json`.
For examples and when to rerun after the original changes, see
See [the single-document selection guide](../step1_parsing.md#parse-and-enrich-just-one-tdoc).

## Current procedure and archived design

This document preserves the initial design and its historical appendix measurements. For current selection and execution, see [parsing](../step1_parsing.md), [loading](../step2_loading.md) and [validation](../step3_validation.md). The [README](../README.md) records later parsing and loading measurements separately.

Today `03_parse_full_scope.py` parses the selected Word documents and attaches KG metadata. The older notes on skipping documents over 10,000 paragraphs or 1,500 tables and imposing a 180-second timeout document historical safeguards. The current driver has neither that precheck nor that timeout. Archived counts such as 35 meetings and 177 cases apply to the original run.

## Step 0: Background

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase 1 | RAN5 TDoc metadata | No full-text TDoc search |
| Phase 2 | Resolution Conclusions | No full-text TDoc search |
| Phase 4 | CR metadata | No semantic search over CR body text |
| **Phase 6** | **Original TDoc content** | - |

### 0.2 What this phase adds

| Available before Phase 6 | Added in Phase 6 |
| --- | --- |
| Search by TDoc title | Search the TDoc body |
| Search CR metadata (Phase 4) | Semantic search for test cases and signalling descriptions in CRs |
| Search Resolution Conclusions | Search detailed original TDoc content |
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
│         Neo4j          │     │    ran5_tdoc_chunks    │
└────────────────────────┘     └────────────────────────┘
```

### 0.4 Prerequisites

> This vector database extends the RAN5 Phase 1–5 knowledge graph.
>
> - Links to Phase 1 TDoc metadata by tdocNumber (R5-\d{6} pattern).
> - Links to Phase 2 Resolution Conclusions to search referenced TDocs.
> - Links to the Phase 3 TS structure (38.5xx series) through reverse lookups from CRs to sections.
> - Links to Phase 4 CR metadata for the CR-Form Text Proposal body.
> - Basic semantic search also runs without KG data.

### 0.5 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 1 TDoc metadata | Required | KG links and metadata filters |
| Phase 2 Resolution Conclusions | Optional | Scenario 3 (find evidence for a Resolution) |
| Phase 3 TS Section | Optional | Scenario 4 (reverse lookup from a specification section) |
| Phase 4 CR | Optional | Cross-check CR-Form metadata |
| Phase 5 TR | None | No direct dependency |

### 0.6 RAN5-specific characteristics

| Characteristic | RAN5 | Design consequence |
| --- | --- | --- |
| TDoc prefix | R5-\d{6} | Six-digit TDoc number (RAN1 and RAN4 use seven) |
| Meeting range | RAN5#76–#110 | Conformance Testing WG (range documented in [P6-V01]) |
| TDoc volume | Mid-sized | See [P6-V02]–[P6-V03] for measured counts |
| Document mix | Largest CR share and smallest LS share | Vector database designed around CR retrieval |
| Domain | **Conformance Testing (38.5xx)** | Test cases, signalling and test tolerance analysis |
| Document structure | **CR-Form and Text Proposal** | Text Proposal extraction is central due to the high CR share |
| Neo4j port | **7691** | Default port from the WG registry. An explicit parser URI must use this port. |
| Qdrant collection | **WG TDoc VDB** | Name with the WG prefix |
| Folder naming | Location suffix and double underscore from meeting 100 | RAN5-specific branch of `convert_meeting_id` |
| Documents costly to process | WID compilations (very large paragraphs and tables) | Historical size precheck (§2.5) |

---

### 1. Terminology

| Term | Definition |
| --- | --- |
| Chunk | Portion of a document used as one retrieval unit |
| Embedding | Vector representation of text |
| Semantic search | Similarity search based on meaning |
| Hybrid search | Search across the KG (Neo4j) and vectors (Qdrant) |
| CR-Form | Official Change Request form, with a cover sheet, affected scope and Text Proposal |
| Text Proposal | CR body text proposing the actual specification change. Included in search. |

---

### 2. Overview

| Item | Details |
| --- | --- |
| Goal | Semantic search over original RAN5 TDocs, especially CRs |
| Intended users | Conformance testing engineers, standards professionals and CR authors |
| Existing components | Neo4j (TDoc and CR metadata, Resolutions and TS structure) — Neo4j KG URI |
| Components added | Qdrant (original TDoc content) — WG TDoc VDB |
| Data sources | RAN5 TDoc DOCX files. See Appendix A P6-V01–V02 for meeting range and volume. |

---

### 3. Design steps

| Step | Name | Key question | Deliverable |
| --- | --- | --- | --- |
| Step 1 | Goals and scope | What should users be able to search? | Search scenarios and inclusion/exclusion criteria |
| Step 2 | Data sources | How are the documents structured? | Document structure analysis and special element handling |
| Step 3 | Storage structure | How should the data be stored? | Chunk boundaries, metadata and KG join keys |
| Step 4 | Validation | How do we check that it works? | Test scenarios and success criteria |

---

## Step 1: Objectives and scope

---

### 1.1 Goals and scope

| Item | Details |
| --- | --- |
| Primary objective | Semantic search over TDocs, with emphasis on RAN5 CRs, and natural-language answers |
| Intended users | Conformance testing engineers who write or review test cases, CR authors and standards professionals |
| **Scope** | **All TDocs from RAN5#76 through #110** (meeting count [P6-V01]) |
| Priorities | CR Text Proposal > discussion > LS, reflecting the high CR share |

---

### 1.2 Search scenarios

### Scenario 1: Search by test-case keywords

| Example question | Expected result |
| --- | --- |
| "FR1 HPUE PC2 transmit power test case" | Return TDocs containing this material among CRs related to 38.521-1 |
| "NR CA carrier aggregation throughput demod" | Return CR body text related to 38.521-4 |
| "IMS emergency call signalling test procedure" | Return CR body text related to 38.523-1 |

### Scenario 2: Find the rationale for a CR (central to RAN5)

| Example question | Expected result |
| --- | --- |
| "Why were the 38.533 RRM test tolerances relaxed?" | Return Reason for change and Summary of change from the relevant CR |
| "Change to signalling 4.6.1 Generic Test Procedure" | Return the Text Proposal body for that CR |

### Scenario 3: Find evidence for a Resolution

| Example question | Expected result |
| --- | --- |
| "Which TDoc details support this Conclusion?" | Follow the Phase 2 Resolution to its referenced TDoc and return the original content |

### Scenario 4: Reverse lookup from a specification section

| Example question | Expected result |
| --- | --- |
| "CR proposals related to 38.521-1 §6.2.1" | Follow MODIFIES_SECTION (Phase 4) to the CR and return its body |
| "CR changing 38.508-1 Common procedures" | Return CR bodies that change the specified document |

### Scenario 5: Semantic search for related terms

| Example question | Expected result |
| --- | --- |
| Search for "test tolerance" | Return TDocs containing terms such as "TT", "measurement uncertainty" or "MU" |
| Search for "frequency error" | Return TDocs containing terms such as "freq. offset", "Δf" or "frequency accuracy" |

---

### 1.3 Inclusion and exclusion

### Include

| Item | Description |
| --- | --- |
| TDoc body text | Proposals, technical explanations, test procedures and similar material |
| CR-Form Text Proposal | Proposed specification changes, with insertions and strikethrough applied |
| CR Reason/Summary of change | Rationale and change summary, important for retrieval quality |
| TDoc table text | Text in test-parameter table cells |
| Table and figure captions | Captions such as "Table N: ..." and "Figure N: ..." |
| Text surrounding equations | Explanatory context for equations |
| Equations (OMML and equation objects) | Insert linear notation at the original position in the paragraph (§3.6.4) |

### Exclude

| Item | Reason |
| --- | --- |
| CR-Form cover sheet | Metadata handled by the Phase 4 KG |
| CR-Form affected-scope table | Metadata (Phase 4 clausesAffected) |
| Images and figures themselves | The text parser does not extract their content |
| Deleted equations (inside tracked change `w:del`) | Not part of the final text |
| Headers, footers and tables of contents | Would add noise to search |
| Bibliography of the contribution itself | Would add noise to search. Proposals changing Section 2 (References) of a specification are retained: lines made entirely of tracked insertions (`w:ins` or `w:moveTo`), their section headings and any section containing the standard Section 2 lead-in (`constitute provisions of the present document`). |
| Cover sheet | Metadata is already in the KG |
| Standard PPTX/PDF files | Outside the standard Word parser. Verified supplemental PPTX and workbook files use the separate route in §2.6. |
| Oversized WID compilations | Excluded by the historical size precheck (§2.5). See the linked parsing guide for current selection. |

---

### 1.4 KG integration patterns

| Pattern | Description | Example |
| --- | --- | --- |
| Vector → KG | Run semantic search, then look up metadata | Search for relaxed TT, get matching CRs, then look up company, meeting and specification |
| KG → Vector | Filter by metadata, then run semantic search | "Search for HPUE in Samsung CRs" |
| KG → Vector → KG | Follow Resolution to TDoc to full text | Follow Conclusion to referenced TDoc to body text |
| Spec → CR → Vector | Reverse lookup from a section, then search the body | TS 38.533 §6.2.1 → MODIFIED_BY_CR → CR body |

---

## Step 2: Data sources

---

### 2.1 Source documents

| Item | Details |
| --- | --- |
| Meetings | RAN5#76 through RAN5#110 (meeting count [P6-V01]) |
| Total TDocs (parse tasks) | [P6-V02] (after DOCX filtering) |
| Successfully parsed TDocs | [P6-V03] |
| Parsing failures or skips | [P6-V04] (oversized WIDs, missing Neo4j metadata and otherwise malformed input) |
| chunks.json files created | [P6-V05] |
| Total chunks | [P6-V06] |
| TDoc type distribution | CR, general TDoc and LS (see Appendix A for measurements) |
| Document formats | The standard parser processes DOCX/DOCM. Verified supplements use the route in §2.6. |
| Meeting prefix | TSGR5_ (76–99) or TSGR5__ (100–110, double underscore) |
| TDoc prefix | R5- (six digits) |

---

### 2.2 TDoc document structure

| Section | Description | Search |
| --- | --- | --- |
| Cover sheet | TDoc number, meeting, source and other metadata | In KG |
| CR-Form header table | Affected scope and metadata | In Phase 4 KG |
| Reason for change | Change rationale | Included |
| Summary of change | Change summary | Included |
| Consequences if not approved | Impact if the CR is not approved | Included |
| Text Proposal | Proposed body changes | Included |
| Discussion/Analysis | Technical analysis and measurement results | Included |
| Proposal | Proposal summary | Included |
| Conclusion | Conclusions | Included |
| References | Bibliography | Excluded |

---

### 2.3 RAN5 document types

| Type | Characteristics | Notes |
| --- | --- | --- |
| CR / draftCR / pCR | Proposed specification changes in CR-Form structure | Main focus of Phase 6 extraction (largest CR share among WGs) |
| discussion | Test methods, analysis of results and test tolerance discussions | Medium length |
| LS in / LS out | Coordination with other WGs, including RAN1 and RAN4 | Short (smallest share among WGs) |
| report | Action points and agenda summaries | Medium length |

---

### 2.4 Special elements

| Element | For vector search | For rendering | Measured count |
| --- | --- | --- | --- |
| Table | Cell text and caption | Original table as HTML | — |
| Figure | Caption only | Original image | [P6-V08] (enhance_figures) |
| Equation (OMML or equation object) | Linear notation in its original position, excluding deleted equations | LaTeX (`equations.json`) | [P6-V09] (enhance_equations) |
| CR-Form | Reason, Summary and Text Proposal only | - | — |

### 2.4.1 CR-Form structure (central to RAN5)

RAN5 has the largest share of CRs among the WGs, so accurate CR-Form parsing directly affects vector retrieval quality.

| Position | Content | Handling |
| --- | --- | --- |
| Table 1 | Cover sheet (title, source, meeting, etc.) | Excluded (Phase 4 metadata) |
| Table 2 | CR category (F, A, B, C, etc.) and affected scope | Excluded (Phase 4 metadata) |
| Text Field | Reason for change | Extract |
| Text Field | Summary of change | Extract |
| Text Field | Consequences if not approved | Extract |
| Body | Text Proposal (insertions and strikethrough) | Extract the resulting text |

---

### 2.5 Historical safeguards against documents that stalled the parser

During smoke testing on TSGR5_86_Electronic, a WID compilation with very large paragraphs and tables caused an O(N²) parser stall. The safeguards at that time were as follows.

| Safeguard | Details |
| --- | --- |
| Size precheck | Mark as oversized and skip above MAX_PARAGRAPHS=10000 or MAX_TABLES=1500 |
| Timeout | 180-second signal.alarm to handle other unknown patterns |
| Extension filter | DOCX and DOCM only. Skip PPTX (as in RAN4 lesson 29). |

---

### 2.6 Native body text of verified supplemental documents

`tdoc_supplement_vectors.py --wg RAN5 --native-only` selects only non-Word documents in `tdoc_source_supplements.json` with verified source SHA, unique document number, actual cover or cell evidence, final minutes decision and Phase 1 identity. It supports PPTX and XLSX, as well as XLS whose original and persistent XLSX view have verified hashes and conversion lineage. Full parsing and the supplement command without this option still use the Word route.

- PPTX parsing reads actual slide text and table cells in their original order. Workbook parsing reads sheet and cell coordinates, actual values and formula strings. Each slide or sheet creates a `Section`, and the text of each chunk includes the original locator of its contents. The native cover and cell context remain part of the original text. The parser does not reinterpret figures, shapes or equations as Word elements or produce rendering output.
- `ParsedContent`, `chunks.json`, point IDs and payloads keep the schema in §3. Here `paragraphCount` and section indexes represent the number and positions of the native content units. Document type, title and meeting are checked against the actual Phase 1 KG. Empty bodies, unsupported formats or lineage and identity mismatches cause failure before anything is applied.
- Use the existing chunker and the pinned local encoder's actual tokenizer. Enforce HARD_MAX. First write the parsed output, then add only its chunks to `ran5_tdoc_chunks`. Preserve the content, payload and vector of existing points. Do not overwrite IDs with different content or IDs that appeared during the run. This mode does not read or write CR outputs or collections.
- Record SHAs for the ledger, source, native view, generation code, chunker and encoder declaration. Check them again before, during and after applying the changes. After the write, reread the actual payloads and new vectors and compare the existing vectors too. Record the write results separately from the historical Word measurements in the appendix.

---

## Step 3: Storage structure

---

### 3.1 Chunk units

| Document type | Chunk unit | Description |
| --- | --- | --- |
| CR / draftCR / pCR | One chunk each for Reason, Summary, Consequences and Text Proposal. Split a long Text Proposal by section. | Central to RAN5 |
| discussion (short) | Whole document | One chunk |
| discussion (standard or long) | By section (based on headings) | |
| discussion (very long) | By subsection (e.g. 2.1 or 2.2) | |
| LS in / LS out | Whole document | Short documents |
| report | By section | |

> Section heading detection tests the following rules in order and uses the first match.
> 1. A paragraph style named `Heading N` indicates level N. Use the style name instead of styleId because localized Word versions may use IDs such as `30` or `Titre3`.
> 2. A style declaring an outline level (`w:outlineLvl` 0–8) is a heading at level value+1. If it does not declare a level, use the value inherited through `w:basedOn`. Ignore direct paragraph formatting. This catches custom and localized headings such as `RAN4 H1`, `3GPP H2`, `H3_Proposal` and `标题一`. The document styles `Title` and `Subtitle` are cover text and are excluded.
> 3. If the style does not identify a heading, check the numbering pattern. A number followed by a space and immediately by text (`2.1 Discussion`, with no limit on numbering depth), or a multi-level number followed by exactly one tab and then text (`5.2.2\tGeneral`), starts a heading. Heading level follows numbering depth. A single-level number followed by a tab (`1.\tThe UE …`) or a space and tab (`2. \tThe …`) is a numbered list. Two tabs (`30.04.2024\t\t…`) mark a change history row. Paragraphs with 3GPP list styles `B1`–`B5` and table-of-contents rows ending in a page number are not headings.
>
> No rule treats a paragraph in `toc N` or `Contents N` style as a heading (see §1.3). A few styles that declare outline levels, such as `Contact` (contact details) and `Separation` (`< Unchanged sections omitted >`), do not mark section headings by intent but are still recognized by the parser.

### 3.1.1 Chunk size limits

| Item | Value |
| --- | --- |
| Minimum chunk | 100 tokens (merge below this threshold) |
| Maximum chunk | 2,000 tokens (split when exceeded) |
| Overlap | 100 tokens (preserve context at splits) |
| HARD_MAX (absolute limit) | [P6-V18] tokens (force-split an over-limit paragraph by line or character using the regular pipeline hook) |
| EMBEDDING_MODEL | [P6-V19] (model limit of 8,192 tokens) |

---

### 3.2 Metadata schema

| Field | Type | Description | Example | KG mapping |
| --- | --- | --- | --- | --- |
| chunkId | String | Chunk ID | R5-241234-003 | - |
| tdocNumber | String | TDoc number (R5-NNNNNN) | R5-241234 | Tdoc.tdocNumber |
| meetingId | String | Meeting ID | RAN5#110 | Name of the parsed output directory (`vectordb/parsed/tdocs/{WG}/{directory}`). `02_load_qdrant.load_chunks_from_directory` uses `meeting_dir.name` verbatim. This comes from the TDoc list rather than the normalized ID, so it may differ from `Meeting.canonicalMeetingNumber`. |
| source | Array | Submitting companies | ["Samsung"] | Company (via SUBMITTED_BY) |
| type | String | Document type | CR | Tdoc.type |
| release | String | Release | Rel-18 | Release (via TARGET_RELEASE) |
| agendaItem | String | Agenda | 6.3.1.5 | AgendaItem |
| title | String | Title | HPUE PC2 FR1 transmit power TC | Tdoc.title |
| sectionTitle | String | Section title | Reason for change / Text Proposal §6.2.1 | - |
| chunkIndex | Integer | Position | 3 | - |
| content | String | Text content | (text) | - |
| tokenCount | Integer | Number of tokens | 450 | - |

> chunkId: `{tdocNumber}-{chunkIndex:03d}`
> Look up metadata in Neo4j (Neo4j KG URI) by tdocNumber.
> The current parser chooses the explicit URI, `NEO4J_URI`, `NEO4J_BOLT` or the default WG registry URI, in that order. It refuses the connection before opening it if the port differs from the registered WG port. `metadata/01_enrich_metadata.py` uses `axis.bolt_uri(WG)`.

---

### 3.3 KG join key

```
[Qdrant chunk]                      [Neo4j RAN5 KG]
tdocNumber: "R5-241234" ──────→ (Tdoc|CR {tdocNumber: "R5-241234"})
                                          │
                                          ├── :SUBMITTED_BY → (Company)
                                          ├── :PRESENTED_AT → (Meeting)
                                          ├── :TARGET_RELEASE → (Release)
                                          ├── :BELONGS_TO → (AgendaItem)
                                          ├── :MODIFIES → (Spec)       (CR only)
                                          └── :MODIFIES_SECTION → (Section) (Phase-4)
```

---

### 3.4 Storage for rendering

```
{TDoc parse output root}/{meetingId}/{tdocNumber}/
├── chunks.json          # Chunks and metadata
├── figures/
│   ├── index.json       # Figure metadata list
│   └── media/           # Original images
├── tables/
│   ├── index.json       # Table metadata
│   └── html/            # Tables converted to HTML
└── equations.json       # OMML and equation objects. OMML entries include LaTeX.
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
      "caption": "<illustrative caption value: generated by parsing the original on the user's PC>",
      "filePath": "media/image1.emf"
    }
  ],
  "image_count": 1,
  "caption_count": 1,
  "matched_count": 1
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
| Vector dimensions | 1024 |
| Distance metric | Cosine |
| Embedding model | Local GPU encoder ([P6-V19]) |

---

### 3.6 Design decisions

### 3.6.1 Neo4j port (RAN5; lesson 26)

| Item | Details |
| --- | --- |
| **Initial decision** | Require the NEO4J_URI=Neo4j KG URI environment variable |
| **Rationale** | Dedicated Neo4j instance for RAN5 (lesson 26: avoid missing metadata caused by hardcoding another WG's port) |
| Current execution | The parser checks that the overriding URI uses the port registered for `--wg`. Metadata enrichment uses the WG registry URI. `run_pipeline.sh` does not set `NEO4J_URI`, so check the environment and selected WG before invoking the parser. |

**Why use separate Neo4j instances per WG? (Audit item J-6)**

| Aspect | Details |
| --- | --- |
| Single Qdrant instance, WG-prefixed collections | Namespace isolation by collection is sufficient for vector search. The WGs share one Qdrant instance on port 6333. |
| Separate Neo4j instances by WG (7687/7688/7689/7690/7691) | Instance-level isolation was chosen for the following three reasons. |
| 1 — **Independent schema development** | Each WG develops its ontology (classes and object properties) at its own pace. One Neo4j instance with label prefixes can also isolate data, but schema migrations such as `CREATE CONSTRAINT` and index changes affect the entire database. Separate instances avoid these conflicts. |
| 2 — **Memory and cache isolation** | Sharing Neo4j's page cache can put larger and smaller WGs in competition for cache space (the archived design cites approximately 720,000 nodes for RAN1). With separate instances, each WG sets its own memory budgets (`NEO4J_server_memory_heap_max_size` and `NEO4J_server_memory_pagecache_size`). |
| 3 — **Independent backup, recovery and experiments** | `neo4j-admin database dump/load` operates on a database. Separate instances simplify backup, recovery, parsing and experiments for a selected WG. |
| Licensing | Community Edition limits each WG to one database. Using separate instances avoids Enterprise multi-database licensing costs. |

**Port assignment when adding WGs**

| WG | Bolt port | HTTP port |
| --- | --- | --- |
| RAN1 | 7687 | 7474 |
| RAN2 | 7688 | 7475 |
| RAN3 | 7689 | 7476 |
| RAN4 | 7690 | 7477 |
| RAN5 | **7691** | 7478 |
| New WG | 7692+ | 7479+ |

- Assign Bolt ports in order as 7687 + WG index. Assign HTTP ports as 7474 + WG index.
- The WG index follows the project order (RAN1=0, RAN2=1, ..., RAN5=4).
- Use this rule when creating an instance or `docker-compose` configuration and update the infrastructure port mapping in `CLAUDE.md`.

### 3.6.2 Collection name (lesson 27)

| Item | Details |
| --- | --- |
| **Decision** | WG TDoc VDB (with WG prefix) |
| **Rationale** | A single Qdrant instance and WG-prefixed collections avoid collisions with other WGs. |

### 3.6.3 Normalize meeting folder names (RAN5)

| Item | Details |
| --- | --- |
| **Problem** | RAN5 folder names include a location suffix (`TSGR5_76_Berlin`) and use a double underscore starting at meeting 100 (`TSGR5__101_Chicago`). |
| **Decision** | The RAN5 branch in `convert_meeting_id` extracts the numeric portion to generate IDs such as `RAN5#76` and `RAN5#101`. |
| **Rationale** | All 35 folders were checked. Their paths differ from RAN1–4, so the WG needs its own normalization logic. |

### 3.6.4 Include equations and exclude standard PPTX

| Item | Details |
| --- | --- |
| Equations | Convert equations (OMML and embedded equation objects) to linear notation and insert them at the original position in the chunk body (`docx_text.chunk_text`). Exclude equations inside a tracked deletion (`w:del`). Store LaTeX separately in `equations.json` for rendering. |
| Why include equations? | A subscripted or superscripted identifier that appears only in an equation is entirely absent from the chunk if equations are dropped. Across two recent meetings (TSGR5__111_Dalian and TSGR5__112_Maastricht), the parser selected 3,098 ZIP-format documents, of which 534 contained equations. Of 6,048 equations not marked deleted (3,919 OMML and 2,129 equation objects), 5,295 had subscripted or superscripted identifiers. In 4,476 of those equations, at least one such identifier did not occur in the non-equation text of the same document (body, tables, footnotes or endnotes). At document level, 1,972 of 2,519 subscripted or superscripted identifiers appeared only in equations (R5-262984 had 267 equations and 54 of its 59 identifiers appeared only in equations). |
| Measurement method | We used a broad match: an identifier counted as present outside an equation if the non-equation text with spaces removed contained the identifier as a substring or contained its exact linear notation. This makes the estimate of identifiers found only in equations conservative. |
| Standard PPTX/PDF files | Excluded by the standard Word parser. Verified supplemental PPTX and workbook bodies follow §2.6. |

### 3.6.5 Historical safeguards against parser stalls

| Item | Details |
| --- | --- |
| **Decision** | Skip oversized documents (>10K paragraphs or >1.5K tables) and set a 180-second signal.alarm timeout. |
| **Rationale** | The TSGR5_86 WID compilation had very large paragraphs and tables and caused an O(N²) parser stall. |

### 3.6.6 Chunk units

| Item | Details |
| --- | --- |
| **Decision** | Split by section or subsection. Split CRs by CR-Form fields. |
| **Rationale** | Preserve units of meaning and let users search Reason, Summary and Text Proposal independently. |

---

## Step 4: Validation

---

### 4.1 Success criteria

| Metric | Description | Measurement |
| --- | --- | --- |
| Recall@10 | Expected TDocs appear in the top 10 | [P6-V17] CQ 6/6 PASS |
| Metadata accuracy | Qdrant payloads match the Neo4j KG | [P6-V10] metadata enrichment rate, [P6-V16] consistency |
| KG link integrity | tdocNumber matches (criterion from lesson 26) | [P6-V14] L4 KG Existence, [P6-V15] Qdrant↔Neo4j Coverage |
| Parsing success rate | DOCX documents (excluding oversized skips) | [P6-V03] / [P6-V04] (failures and skips) |
| Unique chunkIds | Zero duplicates | [P6-V11] |
| Tokens in range | Permitted levels for undersized, oversized and empty chunks | [P6-V12] |
| Metadata filter accuracy | Pass both single and combined filters | [P6-V13] |
| Qdrant point count | About 99.1% of chunks loaded (about 952 fewer points) | [P6-V06] 111,019 chunks versus [P6-V07] 110,067 points (remeasured, baseline 110,065). The historical difference was 954 at baseline and 952 when remeasured. To classify the causes, compare current counters and input IDs as described below. |

**Comparing chunk and point counts in the current implementation**

The current loader is `qdrant/02_load_qdrant.py`. It uses the encoder's own tokenizer and counts empty text (`empty_dropped`), embedding failure (`embed_failed`), already existing points on resume (`skipped_points`) and truncation (`truncated_points`) separately. It validates input IDs, indexes and content types. `chunkType` is optional. Check for misplaced copies and duplicate point IDs when comparing input and point counts.

The 952/954 counts above come from the archived runs. To classify actual causes with the current code, compare the counters and input ID sets from the same run. Keep the archived measurements unchanged.

---

### 4.2 Design competency questions (RAN5 CRs)

| # | Scenario | Query intent | How expected results were selected |
| --- | --- | --- | --- |
| CQ1 | Test-case keywords | "FR1 HPUE PC2 transmit power test case" | Neo4j: title CONTAINS 'HPUE' AND 'PC2' |
| CQ2 | CR change rationale | "Why were the 38.533 RRM test tolerances relaxed?" | Neo4j: CR MODIFIES Spec WHERE specNumber='38.533' |
| CQ3 | Signalling procedure | "IMS emergency call signalling test procedure" | Neo4j: CR MODIFIES Spec WHERE specNumber='38.523-1' |
| CQ4 | CRs by company | "Samsung CRs related to FR2" | Neo4j: SUBMITTED_BY Samsung AND title CONTAINS 'FR2' |
| CQ5 | Reverse lookup from specification section | "CRs related to 38.521-1 §6.2.1" | Neo4j: MODIFIES_SECTION (Phase 4) |
| CQ6 | Semantic synonyms | Expand "test tolerance" to "TT" and "MU" | Define domain terms and check with Neo4j after retrieval |

**Avoid circular validation** by selecting expected_tdocs independently from Neo4j. Do not copy retrieved results (lesson 29).

---

### 4.3 Validate metadata filters

| Test | Filter | Expected |
| --- | --- | --- |
| F-1 | meetingId=RAN5#109 | Only chunks from that meeting |
| F-2 | type=CR | Only CR chunks |
| F-3 | release=Rel-18 | Only the requested release |
| F-4 | source=["Samsung"] | Only TDocs submitted by Samsung |
| F-5 | meetingId=RAN5#109 AND type=CR | Combined filter |

---

### 4.4 Validation levels

| Level | Name | Checks | Dependencies |
| --- | --- | --- | --- |
| 1 | Integrity | Unique chunkIds, token ranges and complete metadata | None |
| 2 | Search | Recall@10 on semantic CQ retrieval | Local GPU encoder |
| 3 | Filter | Metadata filtering accuracy | Qdrant indexes |
| 4 | KG | Sample consistency between Neo4j (7691) and Qdrant | Phase 1 KG |

---

### 4.5 Measured validation results

> Record measured results in Appendix A.2 after implementation. Leave the table out until there are measurements instead of filling it with “not measured” entries (lesson 28).

---

## Step 2: Data sources in detail

---

### 2.1 RAN5 meetings

> See Appendix A [P6-V01] for the total meeting count.

| Meeting group | Notes |
| --- | --- |
| RAN5#76–#85 | Early NR (Rel-15–16), in person |
| RAN5#86–#96 | E-meetings during COVID-19 |
| RAN5#97–#99 | Return to in-person meetings (Toulouse/Athens/Incheon) |
| RAN5#100–#110 | Rel-18–19 expansion (double-underscore folder names) |

Meeting prefix: `TSGR5_` (76~99) / `TSGR5__` (100~110)

### 2.2 TDoc file layout

```
{converted meeting data root}/TSGR5[_]?{num}_{location}/
└── Docs/
    └── R5-{6digit}/
        ├── R5-{6digit}_{title}.docx   # Main document
        └── R5-{6digit}_coversheet.docx # CR cover sheet (optional)
```

### 2.3 RAN5-specific TDoc characteristics

| Characteristic | Description |
| --- | --- |
| CR-focused | Largest share of CRs among the WGs (calculated from Phase 1 Appendix A [P1-V01]/[P1-V02]), making CR-Form Text Proposal extraction central. |
| Nested LS DOCX files | SP-* and R4-* DOCX files inside R5-* folders under TSGR5__109 (cross-WG LS files) |
| Standardized CR-Form | Consistent cover sheet and affected-scope table structure |
| Double underscore | Meeting folders from 100 onward. Normalized by convert_meeting_id. |
| Location suffix | All folders contain a city name, which is removed from the meeting ID. |

### 2.4 RAN5 Resolution characteristics (Phase 2 integration)

- RAN5 Phase 2 has **Conclusion** Resolutions only (no Agreement or Working Assumption). See the Phase 2 Appendix A for counts.
- discussionText is stored on Tdoc nodes. See Phase 2 Appendix A for counts.
- Resolution bodies stay in the Phase 2 Neo4j graph rather than the vector database.
- Scenario 3 follows a Conclusion to the referenced TDoc and searches its body text in Qdrant.

---

## Step 3: Storage in detail

---

### 3.1 Detailed metadata mapping

| Vector DB field | Phase 1 KG mapping | Notes |
| --- | --- | --- |
| tdocNumber | Tdoc.tdocNumber / CR.tdocNumber | Direct key |
| meetingId | Name of the parsed output directory (`vectordb/parsed/tdocs/{WG}/{directory}`). `02_load_qdrant.load_chunks_from_directory` uses `meeting_dir.name` verbatim. This comes from the TDoc list rather than the normalized ID, so it may differ from `Meeting.canonicalMeetingNumber`. | Not a one-to-one string match. A meeting with a format suffix is stored under a different name from its normalized ID. |
| source | Company.companyName (via :SUBMITTED_BY) | Many-to-many |
| type | Tdoc.type | Direct mapping from the 3GPP TDoc list Type ('CR', 'discussion', 'pCR', 'WI status report', 'other', 'WID new', etc.). `02_load_qdrant.load_chunks_from_directory` stores `metadata.type` from chunks.json, written by `01_enrich_metadata.py`. The parser writes the top-level chunks.json `type` to indicate how it splits the body ('CR', 'draftCR', 'LS_in', 'LS_out', 'report' or 'discussion'. A pCR without a CR form is 'discussion'). It is not used for type filtering, except as a fallback when the document is absent from the KG and `metadata.type` is empty. |
| release | Release.releaseName (via :TARGET_RELEASE) | 1:1 |
| agendaItem | AgendaItem.agendaNumber (via :BELONGS_TO) | 1:1 |
| title | Tdoc.title / CR.title | Direct |

## Step 4: Validation in detail

---

### 4.1 Detailed validation levels

| Level | Name | Checks | Criteria |
| --- | --- | --- | --- |
| 1 | Integrity | Unique chunkIds, token range and complete metadata | See the Appendix A measurements. Interpret by WG corpus mix. For RAN5, account for the prevalence of CRs and Text Proposal content. |
| 2 | Search | Recall@10 for design and extended CQs | Aim for PASS. Diagnose failures rather than explaining them away (lesson 25). See Appendix A for measurements. |
| 3 | Filter | Single and combined metadata filters | See Appendix A for measurements. |
| 4 | KG | Sample consistency between Neo4j (7691) and Qdrant | See Appendix A for measurements. |

### 4.2 Responding to CQ failures

1. Investigate the cause as soon as any CQ fails. Do not dismiss a failure as normal variance (lesson 25).
2. Check for an incorrect expected_tdocs selection, imprecise query wording, poor embedding quality or a missing metadata filter.
3. Rerun validation after fixing the cause. Declare the phase complete only after achieving 100% PASS.
4. The Phase 6 CQ search result file is required. Do not report PASS without it (lesson 28).

### 4.3 Re-embedding an operational collection (lesson 31)

- If the current collection passes CQ validation, do not re-embed it in place. Follow the [embedding model change guide](../../../../../../common/process/internal_embedding_guide.md) to evaluate another model in a separate collection.
- If re-embedding is needed, review the entire re-embedding decision checklist in CLAUDE.md.
- Preserve the collection with a snapshot or alias before deleting it.

---

## Appendix A: Baseline measurements

> This table contains the specification's baseline measurements. Record actual measurements after implementation.

| ID | Item | Value | Notes |
| --- | --- | --- | --- |
| P6-V01 | Meetings | 35 | RAN5#76–#110 |
| P6-V02 | TDocs selected for parsing (tasks) | 56,669 | After DOCX filtering |
| P6-V03 | Successfully parsed TDocs | 56,492 (99.7%) | |
| P6-V04 | Parse failures and skips | 177 | Oversized WIDs, missing Neo4j metadata and problematic documents |
| P6-V05 | Documents with chunks.json generated | 56,499 | |
| P6-V06 | Total chunks | 111,019 | 2.0 chunks per document on average |
| P6-V07 | Qdrant points | 110,067 (remeasured, +2 from baseline of 110,065) | collection=ran5_tdoc_chunks. The difference from the 111,019 chunks in P6-V06 is 952. The historical report attributed that to embedding filters. With the current implementation, compare input IDs and loading counters from the same run to determine the cause. |
| P6-V08 | Figure | 9,955 (3,133 docs) | enhance_figures |
| P6-V09 | Equation | 143,036 (5,865 docs) | enhance_equations |
| P6-V10 | Metadata enrichment rate | 100% (56,499/56,499) | Option B: enrich from Neo4j at parse time and fail fast |
| P6-V11 | L1 Integrity: unique chunkIds | 100% (111,019 unique) | |
| P6-V12 | L1 token counts in range | 81.2% | Undersized 17.0%, oversized 0.95% and empty 0.88%. Token range validation failed because both the undersized and oversized shares must be below 5%. |
| P6-V13 | L3 Metadata Filter | 25/25 PASS | single 20/20 + combined 5/5 |
| P6-V14 | L4 KG Existence | 100.0% (955/955) | Qdrant samples exist in Neo4j |
| P6-V15 | L4 Qdrant ↔ Neo4j Coverage | 89.5% (55,552/62,069) | Above the 80% threshold |
| P6-V16 | L4 Metadata consistency | 100% (source/release/agendaItem) | |
| P6-V17 | L2 Search CQ | **6/6 PASS (100%)** | cq_test_dataset.json v1.2 |
| P6-V18 | HARD_MAX (absolute limit) | 6,500 tokens | Added to the regular pipeline. `parse_tdoc_lib.py` calls `enforce_hard_max(chunks)` just before saving chunks. Canonical historical record: `logs/capability/answer/improvements/post_p2b_v2_violations.json`. |
| P6-V19 | EMBEDDING_MODEL | `BAAI/bge-m3` | Local space, 1024 dimensions |

### A.2 Implementation CQ validation

> The CQs in Step 4 §4.2 **guide the design** of semantic search for RAN5 CRs.
The **validation CQs** below (the Phase 6 dataset) include the design questions but extend and restructure them to test the implementation.
>

| Item | Design CQs (design spec §4.2) | Validation CQs (implementation) |
| --- | --- | --- |
| Categories | 6 | 6 (one-to-one correspondence) |
| Questions | 6 | 6 |
| Dataset | - | Phase 6 CQ dataset v1.2 |
| Result file | - | Phase 6 CQ search results |
| Validation result | - | **6/6 PASS (100%)** |

### A.2.1 CQ dataset change history

| Version | Change | Rationale |
| --- | --- | --- |
| v1.0 | Initial version: eight most recent expected_tdocs | Independently selected in Neo4j (lesson 29) |
| v1.1 | Specify NR and 38.5xx in search_query | 3/6 FAIL on the first validation because LTE (36.521) results appeared. Adding NR was intended to separate the two. |
| v1.2 | Expand CQ1/2/5 expected_tdocs (409/1125/343) | 3/6 still failed on the second validation. Retrieved CRs were semantically appropriate and referred to the same specification, but expected results covered only the 15 latest documents. Expanded to all Neo4j matches, preserving an independent selection criterion. Final result: 6/6 PASS. |

**Responding to CQ failures (lesson 25)**: For each failure, analyze query wording, expected result scope and specification boundaries. Check corrections against independent evidence in Neo4j before rerunning validation. The table records historical query refinements and expansion to all qualifying expected results. Do not alter expectations to match retrieved results or seek a pass by rerunning alone. Phase completion requires 100% PASS. Retain any lower result with its run conditions.

### A.3 Unmeasured or limited cases

| Item | Status | Rationale |
| --- | --- | --- |
| Korean cross-lingual search | Not supported in the historical measurement | Measured against the previous remote encoder (`openai/text-embedding-3-small`), as noted in RAN2 Phase 9. This finding cannot be applied to the current space until remeasured. |
| Standard PPTX body text | Outside the standard Word parser | Verified supplemental PPTX bodies follow the separate route in §2.6. |
