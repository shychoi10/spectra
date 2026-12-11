# Phase 6: Build the TDoc vector database

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md)

> This document preserves the initial design and historical measurements. Use the [Phase-6 guide](../README.md) for current parsing, enrichment, loading and validation. Counts, remote model timings and search results in the appendix describe the recorded run rather than your current PC's input scope or local model performance.

## Interface for parsing and enriching a single TDoc

The existing parsing and enrichment CLIs 03 through 07 use `--tdoc` to select the exact TDoc number in one meeting.
For 03, pass one real meeting folder with `--meetings`. For 04 through 07, pass the meeting ID of the parsed output with `--meeting`.
The tools stop if the WG or TDoc number differs or a selection input is missing. Script 03 retains the document ownership check within the meeting.
Outputs and ownership records for documents outside the selection remain unchanged.

`--limit` limits the number of documents processed. `--resume` and script 07's `--force` keep their existing rules for determining completion.
A valid document without figures completes step 04 with nothing to process. Scripts 04 through 07 first check the selected document's `chunks.json`.
For examples and when to rerun after the original changes, see
[the single-document selection guide](../step1_parsing.md#parse-and-enrich-one-tdoc).

## **Step 0: Background**

### 0.1 Problem

| Phase | Indexed information | Gap |
| --- | --- | --- |
| Phase-1 | TDoc metadata | No full-text TDoc search |
| Phase 2 | Resolution content | No full-text TDoc search |
| **Phase 6** | **Original TDoc content** | - |

### 0.2 What this phase adds

| Available before Phase 6 | Added in Phase 6 |
| --- | --- |
| Search by TDoc title | Search the TDoc body |
| Search Resolution content | Search detailed content in original TDocs |
| Keyword matching | Semantic search, including similar meanings |

RAN3 is responsible for NG-RAN architecture and interface protocols (NG/Xn/F1/E1).
RAN1 addresses the physical layer, RAN2 covers L2/L3 protocols, and RAN3 designs interfaces among network nodes, including NGAP, XnAP, F1AP and E1AP.
RAN3 TDocs therefore focus on interface procedures such as handover and UE Context Setup, Information Element (IE) definitions and architecture. This phase brings that content into semantic search.

### 0.3 Architecture

```
┌─────────────────────────────────────────────────┐
│                  User question                  │
└─────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────┐
│               LlamaIndex (Orchestrator)          │
└─────────────────────────────────────────────────┘
                         │
         ┌───────────────┴───────────────┐
         ▼                               ▼
┌──────────────────┐        ┌──────────────────┐
│ Neo4j (Phase-1~5)│        │ Qdrant (Phase-6)│
│    Structured links    │     │   Original TDoc text   │
└──────────────────┘        └──────────────────┘

```

> Neo4j is the KG built for RAN3 in Phases 1–5.
> Qdrant shares the RAN1 instance in this design, with a dedicated collection (`WG TDoc VDB`).

### 0.4 Prerequisites

> This vector database extends the Phase 1–5 knowledge graph.
>
> - Links to Phase-1 TDoc metadata by tdocNumber.
> - Links to Phase 2 Resolutions to search referenced TDocs.
> - Uses KG filters such as company, release and meeting.
> - Basic semantic search also runs without KG data.

### 0.5 Dependencies

| Dependency | Requirement | Purpose |
| --- | --- | --- |
| Phase 1 TDoc metadata | Required | KG links and metadata filters |
| Phase-2 Resolutions | Optional | Scenario 3 (retrieve evidence for a Resolution) |
| Phases 3–5 | None | No direct dependency |
| Phase-0 conversion output (`derived`) | Required | DOCX inputs, including converted DOC files |

### 0.6 RAN3 Phase-6 data characteristics

| Item | RAN3 |
| --- | --- |
| TDoc prefix | R3-NNNNNN (six digits) |
| Meeting range | See Phase-1 Appendix A (including bis and e meetings) |
| Meeting folder | TSGR3_{N} |
| bis suffix | bis/Bis/-bis (three forms) |
| Electronic meeting suffix | `-e`, as in 114bis-e |
| Total files to parse (DOC and DOCX) | See Appendix A [P6-V02] |
| DOC share | High (drafts also require conversion) |
| Extensions | .docx and .DOCX, plus .doc converted to DOCX |
| Headings | Some plain-text bodies lack heading styles |
| Domain keywords | Interface terms such as NGAP, XnAP, F1AP, Handover, UE Context and IE |
| Qdrant collection | WG TDoc VDB |
| Proof-of-concept meeting | RAN3#130 |

> Match extensions case-insensitively to accept uppercase .DOCX (`f.suffix.lower() == ".docx"`).
> For filenames without the R3- prefix, fall back to extracting the TDoc number from the directory path.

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
| Intended users | Standards engineers and IP specialists |
| Existing resources | Neo4j (TDoc metadata and Resolutions from Phases 1–5) |
| New component | Qdrant (TDoc full text) |
| Input | TDoc DOCX files |

---

### 3. Design steps

| Step | Name | Key question | Deliverable |
| --- | --- | --- | --- |
| Step 1 | Goals and scope | What should users be able to search? | Search scenarios and inclusion/exclusion criteria |
| Step 2 | Data sources | How are the documents structured? | Document structure analysis |
| Step 3 | Storage structure | How should the data be stored? | Chunk boundaries, metadata and KG join keys |
| Step 4 | Validation | How do we check that it works? | Test scenarios and success criteria |

---

### 4. Out of scope

| Excluded decision | Where it belongs |
| --- | --- |
| Embedding model choice | Implementation |
| Qdrant settings | Implementation |
| Chunking algorithm code | Implementation |
| Performance optimization | After implementation |

## Step 1: Objectives and scope

---

### 1.1 Goals and scope

| Item | Details |
| --- | --- |
| Primary goal | Semantic search over original TDocs and natural-language answers |
| Intended users | Standards and patent/IP professionals |
| **Scope** | **All TDocs from RAN3#91 through #130, including bis and e meetings** |
| **Proof of concept** | **RAN3#130, to verify implementation feasibility** |

---

### 1.2 Search scenarios

### Scenario 1: Search by technical keywords

| Example question | Expected result |
| --- | --- |
| "Show proposals related to Inter-CU LTM" | Return TDocs discussing Inter-CU LTM in the body |
| "Technical proposals about Store and Forward operation" | Return TDocs with detailed S&F content |

> RAN3 centers on interface protocols, so search terms often include NGAP, XnAP, F1AP, Handover Request and UE Context.

### Scenario 2: Search by company and technology

| Example question | Expected result |
| --- | --- |
| "LP-WUS monitoring proposals from Xiaomi" | Search LP-WUS in the body of TDocs submitted by Xiaomi |
| "NTN proposals from vivo" | Search NTN in the body of TDocs submitted by vivo |

### Scenario 3: Find evidence for a Resolution

| Example question | Expected result |
| --- | --- |
| "What were the details of the proposal behind this Agreement?" | Follow the Resolution to its referenced TDoc and return the original content |
| "Proposals behind this Conclusion" | Trace the Resolution to cited TDocs and retrieve their full text |

### Scenario 4: Search by specification clause

| Example question | Expected result |
| --- | --- |
| "Proposals related to 38.423" | Search CR and proposal text for the XnAP specification |
| "Proposals about changes to 38.413" | Search CR and proposal text for the NGAP specification |

> 38.423 (XnAP) and 38.473 (F1AP) are core RAN3 specifications.

### Scenario 5: Semantic search for related terms

| Example question | Expected result |
| --- | --- |
| Search "handover improvements" | Include TDocs with phrases such as "handover enhancement" and "AIML based mobility" |
| Search "mobility management" | Include TDocs with terms such as "mobility management", "handover" and "Inter-CU LTM" |

---

### 1.3 Inclusion and exclusion

### Include

| Item | Description |
| --- | --- |
| TDoc body text | Proposals, technical explanations and similar content |
| Table text within a TDoc | Text inside tables |
| Table and figure captions | For example, "Table 1: ..." and "Figure 1: ..." |
| Text surrounding equations | Explanatory context for equations |
| Equations (OMML or equation objects) | Put linearized notation in place within the paragraph (§3.8.1) |
| CR form technical description | Reason for change, Summary of change, Consequences if not approved |
| pCR body | Text Proposal (pseudo CR for a TR) |
| Footnotes | Part of the technical description |
| .docm body | Macro-enabled Word document with the same internal OOXML structure as .docx |

> RAN3 has pCRs (pseudo CRs), text proposals for a TR that are parsed like CRs.

> A .docm file is a macro-enabled Word document. python-docx rejects it, so zipfile and lxml read the underlying XML instead.

> **Current implementation.** Exclusions for `agenda` and `Work Plan` below describe the original design. The current [input collector](../../../../../../../../scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/03_parse_full_scope.py) selects files through `meeting_slots` and `collect_tasks` based on document availability, ID ownership, duplicates and copies. The [body parser's](../../../../../../../../scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser/parse_tdoc_lib.py) `classify_document_type` and `parse` functions distinguish CR forms, liaison statements, reports and general body text. Neither type is excluded by its source label. The original KG `type` is retained in the metadata described in §3.3. The choices and measurements below are historical.

### Exclude

| Item | Reason |
| --- | --- |
| Images and figures | Body text extraction unavailable |
| Deleted equations (inside tracked change `w:del`) | Not part of the final text |
| Headers and footers | Search noise |
| Bibliography of the contribution itself | Would add noise to search. Proposals changing Section 2 (References) of a specification are retained: lines made entirely of tracked insertions (`w:ins` or `w:moveTo`), their section headings and any section containing the standard Section 2 lead-in (`constitute provisions of the present document`). |
| Attachments | Separate documents |
| Table of contents | Search noise |
| Cover sheet | Metadata is already in the KG |
| PPTX files | Presentation structure differs from DOCX |
| XLSX files | Spreadsheet tabular lists such as RIL, not suited to this semantic search |
| agenda type | Little search value for meeting agendas |
| Work Plan type | Little search value for schedules |
| Structured CR form metadata | Category, Release and Work item code are stored in the KG |
| Track Changes markup | Extract the final text |

> RAN3's specific document types include pCR, agenda, draft TS and Work Plan. The original design includes pCR, treats draft TS like CR and excludes agenda and Work Plan.

---

### 1.4 KG integration patterns

| Pattern | Description | Example |
| --- | --- | --- |
| Vector to KG | Run semantic search, then retrieve metadata | Search for "DRX", return TDocs, then look up organization and status |
| KG to Vector | Filter by metadata before semantic search | "Search Xiaomi TDocs for LP-WUS" |
| KG to Vector to KG | Follow a Resolution to cited TDocs and search full text | Agreement, cited TDocs, then body text |

---

## Step 2: Data sources

---

### 2.1 Source documents

### Full scope

| Item | Details |
| --- | --- |
| Meetings | RAN3#91 to #130, as in Phase 1, including bis and e meetings |
| Total TDocs | [P6-V01], deduplicated in Phase 1 |
| Document formats | DOCX, including uppercase .DOCX matched case-insensitively |

### Proof-of-concept scope

| Item | Details |
| --- | --- |
| Meeting | RAN3#130 |
| Total TDocs | [P6-V02] on the TDoc list |
| Parsed TDocs | [P6-V03] from DOCX parsing |
| Selection rationale | Latest meeting for that trial |

> See Appendix A for why [P6-V03] is smaller than [P6-V02].

---

### 2.2 TDoc document structure

### Shared structure

| Section | Description | Search |
| --- | --- | --- |
| Cover page | TDoc number, meeting, Source and Title | ❌ (available in the KG) |
| Table of contents | Section index in long documents | ❌ |
| Introduction | Background and WID references | Included |
| Discussion/Analysis | Technical analysis and protocol procedure descriptions | ✅ |
| Proposal/Observation | Summary of proposed changes | ✅ |
| Conclusion | Conclusions | Included |
| References | Bibliography | ❌ |

### RAN3 structure: Draft Running CR

| Item | Description |
| --- | --- |
| Definition | Consolidated working changes for a work item in a single document |
| Characteristics | Very large (8,000+ paragraphs), sometimes without distinct headings |
| Example | R3-258880, a large NGAP running CR for Inter-CU LTM that may not use heading styles |
| Handling | Use fixed-token fallback when section-based chunking is unavailable |

> Very large cross-node interface specifications such as 38.413 (NGAP), 38.423 (XnAP) and 38.473 (F1AP) yield unusually large running CRs.

---

### 2.3 Characteristics by document type

| Type | Characteristics | Notes |
| --- | --- | --- |
| discussion | Technical proposal or interface procedure analysis | NGAP/XnAP/F1AP procedures, IE definitions and many tables |
| CR | Proposed specification change | CR form and Text Proposal |
| draftCR | Draft CR | CR form and Text Proposal |
| LS in | Incoming liaison request from another WG | Short (one to two pages) |
| LS out | Outgoing liaison request to another WG | Short (one to two pages) |
| report | Final Minutes Report, the official 3GPP designation for the Phase-2 Final Report | Very large |
| pCR | Pseudo CR for a TR | Text Proposal processed like a CR |
| agenda | Meeting agenda | **Excluded** in the design, for low retrieval value |
| draft TS | Draft specification | Processed like a CR |
| Work Plan | Work schedule | **Excluded** in the design, for low retrieval value |

> See Appendix A for shares by type. The parser's content-based reclassification may differ from the original type.

> Large interface specifications bring many CRs per RAN3 meeting. CR form parsing accuracy therefore strongly affects coverage.

---

### 2.4 Document length distribution

| Type | Threshold | Examples |
| --- | --- | --- |
| Short | < [P6-V07] paragraphs | LS, short discussion |
| Typical | [P6-V07] to [P6-V08] paragraphs | Ordinary discussion, CR |
| Long | [P6-V08] to [P6-V09] paragraphs | Extensive discussion |
| Very large | [P6-V09]+ paragraphs | Draft running CR, Final Report |

> Typical-length files are common in RAN3, while short documents are uncommon, because many CRs fall in the typical band. Appendix A gives measured shares.

---

### 2.5 Handling special elements

| Element | Share | Vector DB | Format retained for rendering |
| --- | --- | --- | --- |
| Table | High | Extract text and captions | Original HTML |
| Figure | Medium | Extract captions only | Original image |
| Equation (OMML or equation object) | **Very low** | Insert linearized notation in place, excluding deleted formulas | LaTeX conversion (`equations.json`) |
| Agreement/Proposal box | Medium | Text extraction for high-value search | - |
| Track Changes | High | Extract the final text | - |
| CR form | High | Extract only the technical description (see below) | - |
| HTML table | Low | Strip tags and extract text | Preserve original HTML |

> Appendix A provides element shares and sample counts.

> **Equations are uncommon in RAN3.** Interface work focuses on protocol state machines, signaling procedures and information-element definitions rather than mathematics.

> **Some documents have no heading styles** (see §2.3). Use the regex-based section-heading fallback for liaison statements, draft running CRs and discussions that omit them.

### 2.5.1 Table types

| Type | Style | Size | Purpose | Handling |
| --- | --- | --- | --- | --- |
| Agreement box | Table Grid | 1x1 | Emphasize a proposal or agreement | Extract text, which is valuable for retrieval |
| Data table | Normal Table | NxM | Parameter comparison, simulation results, etc. | Save HTML and extract text |

### 2.5.2 CR form layout

CR, draftCR and pCR documents use this table layout.

| Position | Content | Detection | Handling |
| --- | --- | --- | --- |
| Table 1 | Cover Sheet | First cell contains "CR-Form" or "CHANGE REQUEST" | Exclude as metadata |
| Table 2 | Proposed change affects | - | Exclude as metadata |
| Table 3 | Metadata (Title, Source to WG and other fields) | - | Exclude because it is in the KG |
| After the tables | Text Proposal | May contain Track Changes | ✅ Extract |

> Identify a CR form by "CR-Form" or "CHANGE REQUEST" in the first cell of Table 1.

> CRs are common in RAN3 (§2.3), so accuracy of CR form parsing strongly affects overall coverage.

---

### 2.6 Sample documents

| File | Type | Characteristics |
| --- | --- | --- |
| R3-258186 | discussion/CR | Rel-19 NGAP CR about A-IoT device identification, with tables |
| R3-258020 | discussion | Protocol procedures for Store and Forward information |
| R3-258524 | discussion | CN assigned subgroup ID for LP-WUS |
| R3-258220 | discussion | Rel-18 NR NTN handover procedure |
| R3-258880 | CR | Large NGAP CR for Inter-CU LTM in 38.413 |
| R3-258665 | discussion | Remaining Issues on Inter-CU LTM |
| R3-258676 | CR | Correction on UHI for TS38.413 (NGAP) |
| R3-258411 | CR | (R17 CR to TS38.423) Clarification on TNLA handling during Xn handover |
| R3-258395 | pCR | (pCR to TR 38.745) AIML based mobility — Handover enhancements |
| R3-258761 | LS out | Brief outgoing LS about POLO LP-WUS |
| R3-258349 | LS out | paging loss-LS Out |
| R3-258469 | LS out | Brief outgoing public warning LS |

---

## Step 3: Storage structure

---

### 3.1 Chunk units

| Document type | Chunk unit | Description | Observed examples |
| --- | --- | --- | --- |
| discussion (short) | Whole document | One chunk without section structure | Fewer than [P6-V07] paragraphs |
| discussion (typical or long) | Section | Introduction, Discussion, Proposal, etc. | R3-258020, R3-258665 |
| discussion (very large) | Subsection | 2.1, 2.2, 3.1, etc. | R3-258406 |
| discussion (very large without headings) | Fixed-token split | Fallback when heading styles are absent | R3-258880 (Inter-CU LTM in 38.413) |
| CR / draftCR / pCR | Text Proposal | Exclude CR form tables and extract the body | R3-258676, R3-258395 |
| draft TS | Same as CR | Treat as CR when it contains a form, otherwise as discussion | R3-258275 |
| LS in / LS out | Whole document | A typical LS fits one or two pages | R3-258761, R3-258349 |
| report | Section or excluded | Large document with special processing | Draft RAN3#130 meeting report (no separate R3- ID, under Report) |
| agenda / Work Plan | **Excluded** in the design | Low search value | R3-258001 (agenda) |

> The RAN3 design specifies a fallback for very large documents without heading styles, unlike the RAN1 design. Use fixed-token splitting for cases such as the draft running CR R3-258880 for 38.413 Inter-CU LTM where section splitting is unavailable.

---

### 3.1.1 Document-length thresholds

| Band | Threshold | Chunk plan |
| --- | --- | --- |
| Short | < [P6-V07] paragraphs | Whole document as a single chunk |
| Typical | [P6-V07] to [P6-V08] paragraphs | By section |
| Long | [P6-V08] to [P6-V09] paragraphs | By section, with additional splits as needed |
| Very large | [P6-V09]+ paragraphs | By subsection |

> Adjust these thresholds in light of proof-of-concept results.

---

### 3.2 Chunk boundaries

| Boundary | Description |
| --- | --- |
| Primary | Section heading, such as 1. Introduction or 2. Discussion |
| Secondary | Subsection heading such as 2.1 or 2.2 for long and very large documents |
| Fallback | Fixed-token splitting for documents without heading styles |

> The RAN1 design did not specify this fallback. RAN3 calls it out because documents without heading styles are common (§2.5).

> Section heading detection tests the following rules in order and uses the first match.
> 1. A paragraph style named `Heading N` indicates level N. Use the style name instead of styleId because localized Word versions may use IDs such as `30` or `Titre3`.
> 2. A style declaring an outline level (`w:outlineLvl` 0–8) is a heading at level value+1. If it does not declare a level, use the value inherited through `w:basedOn`. Ignore direct paragraph formatting. This catches custom and localized headings such as `RAN4 H1`, `3GPP H2`, `H3_Proposal` and `标题一`. The document styles `Title` and `Subtitle` are cover text and are excluded.
> 3. If the style does not identify a heading, check the numbering pattern. A number followed by a space and immediately by text (`2.1 Discussion`, with no limit on numbering depth), or a multi-level number followed by exactly one tab and then text (`5.2.2\tGeneral`), starts a heading. Heading level follows numbering depth. A single-level number followed by a tab (`1.\tThe UE …`) or a space and tab (`2. \tThe …`) is a numbered list. Two tabs (`30.04.2024\t\t…`) mark a change history row. Paragraphs with 3GPP list styles `B1`–`B5` and table-of-contents rows ending in a page number are not headings.
>
> No rule treats a paragraph in `toc N` or `Contents N` style as a heading (see §1.3). A few styles that declare outline levels, such as `Contact` (contact details) and `Separation` (`< Unchanged sections omitted >`), do not mark section headings by intent but are still recognized by the parser.

### 3.2.1 Chunk limits

| Item | Value | Notes |
| --- | --- | --- |
| Merge threshold for small chunks | [P6-V04] tokens | Merge with a neighbor if the merged chunk remains within the limit. Isolated chunks or chunks that cannot merge can remain small. |
| Maximum chunk | [P6-V05] tokens | Split when this size is exceeded |
| Overlap | [P6-V06] tokens | Retain context when splitting |
| HARD_MAX (absolute cap) | [P6-V17] tokens | If a single paragraph exceeds the cap, split by line or character through the normal hook |
| EMBEDDING_MODEL | [P6-V18] | Model limit of 8,192 tokens |

> Adjust these values in light of proof-of-concept results.

> The initial design targeted an exception rate of at most 1% for cases with no valid merge or split. The current `_merge_small_chunks` checks for a neighbor and a merged size within the limit; it does not enforce a 1% rate.

---

### 3.3 Metadata schema

Metadata attached to every chunk:

| Field | Type | Description | Example | Use | Phase-1 KG field |
| --- | --- | --- | --- | --- | --- |
| chunkId | String | Unique chunk ID | "R3-258186-003" | Lookup and update | - |
| tdocNumber | String | TDoc number (KG join key) | "R3-258186" | Join to KG | Tdoc.tdocNumber |
| meetingId | String | Meeting ID | "RAN3#130" | Filter | Output directory name (`vectordb/parsed/tdocs/{WG}/{directory}`; `02_load_qdrant.load_chunks_from_directory` uses `meeting_dir.name` as-is). It reflects the TDoc list spelling, so it can differ from `Meeting.canonicalMeetingNumber`. |
| source | Array | Submitting organizations, possibly multiple | ["Huawei"] | Filter | `Company.name` (via submittedBy) |
| type | String | Document type | "CR" | Filter | Tdoc.type from the 3GPP TDoc list ('discussion', 'CR', 'other', 'pCR', 'draftCR', 'LS out', 'LS in', etc.). `01_enrich_metadata.py` writes `metadata.type` in chunks.json, which `02_load_qdrant.load_chunks_from_directory` loads. The top-level `type` records the parser's segmentation type ('CR', 'draftCR', 'LS_in', 'LS_out', 'report', 'discussion'; a pCR without a CR form is 'discussion'). Use it for filtering only as fallback when the TDoc is missing in the KG and `metadata.type` is empty. |
| release | String | Target release | "Rel-19" | Filter | `Release.name` (via targetRelease) |
| agendaItem | String | Agenda item number | "8.2.2" | Filter | AgendaItem.agendaNumber (via belongsTo) |
| title | String | TDoc title | "A-IoT device identification in NGAP (illustrative)" | Display | Tdoc.title |
| sectionTitle | String | Section heading | "2. Discussion" | Reference | - |
| chunkIndex | Integer | Chunk order | 3 | Reference | - |

> Look up metadata in Neo4j by tdocNumber and attach it to each chunk.

> Generate chunkId as `{tdocNumber}-{chunkIndex:03d}`.

> Field names, types and uses are compatible with RAN1 metadata. Values reflect this WG, such as the R3- prefix, RAN3#NNN and agenda items in 8.x.x form.

---

### 3.4 KG join key

| Vector DB | Join key | Neo4j (KG) |
| --- | --- | --- |
| Chunk metadata | tdocNumber | TDoc node |

```
[Vector DB chunk]                    [Neo4j KG]
tdocNumber: "R3-258186" ──────→ (Tdoc {tdocNumber: "R3-258186"})
meetingId: "RAN3#130"                       │
source: ["Huawei"]                          ├── :SUBMITTED_BY → (Company)
type: "CR"                                  ├── :PRESENTED_AT → (Meeting)
release: "Rel-19"                           ├── :TARGET_RELEASE → (Release)
agendaItem: "8.2.2"                         ├── :BELONGS_TO → (AgendaItem)
title: "A-IoT Device Identification..."     └── :REFERENCED_BY → (Resolution)
```

---

### 3.5 Stored chunk example

Example chunks for R3-258020 (Store and Forward information):

| chunkIndex | sectionTitle | Content summary |
| --- | --- | --- |
| 1 | Introduction | Work item background and introduction to Store and Forward |
| 2 | Discussion on S&F Operation | Interface procedure analysis |
| 3 | Proposal | Proposal 1~3 |
| 4 | Conclusion | Conclusions |
| 5 | References | Bibliography (excluded) |

The same metadata is attached to all chunks.

```json
{
  "tdocNumber": "R3-258020",
  "meetingId": "RAN3#130",
  "source": ["Ericsson"],
  "type": "discussion",
  "release": "Rel-19",
  "agendaItem": "8.9.2",
  "title": "Illustrative Store and Forward proposal",
  "sectionTitle": "Discussion",
  "chunkIndex": 2
}
```

---

### 3.6 Data retained for rendering

Retain original elements for UI rendering separately from the vector index.

**Purpose:** Render figures, tables and equations without opening the original TDoc file.

**Directory layout:**

```
{TDoc parse output root}/{meeting_id}/{tdoc_number}/
├── chunks.json           # Chunks and metadata for loading into the vector DB
├── figures/
│   ├── index.json        # Figure metadata
│   └── media/
│       ├── image1.png
│       └── image2.emf
├── tables/
│   ├── index.json        # Table metadata
│   └── html/
│       ├── table_1.html
│       └── table_2.html
└── equations.json        # OMML and equation objects; includes LaTeX for OMML
```

> The path includes the `RAN3` WG identifier.

> OMML equations are uncommon in RAN3 (§2.5), so equations.json can contain an empty array or be omitted for most documents.

**Per-file contents:**

| File | Contents |
| --- | --- |
| `chunks.json` | Chunk text by section and metadata |
| `figures/index.json` | Figure IDs, captions and file paths |
| `tables/index.json` | Table IDs, captions, file paths and embedded equations |
| `equations.json` | OMML and equation objects, locations, linearized text and LaTeX for OMML |

**Sample figure index.json:**

```json
{
  "tdocNumber": "R3-258186",
  "meetingId": "RAN3#130",
  "figures": [
    {
      "figureId": "FIG-R3-258186-001",
      "figureNumber": "Figure 1",
      "caption": "Figure 1: Example identification flow",
      "filePath": "media/image1.png"
    }
  ],
  "image_count": 2,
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

**Sample table index.json:**

```json
{
  "tdocNumber": "R3-258186",
  "tables": [
    {
      "tableId": "TBL-R3-258186-001",
      "tableNumber": "Table 1",
      "caption": "Table 1: Example IE parameters",
      "filePath": "tables/html/table_001.html",
      "equations": [],
      "isAgreementBox": false
    }
  ]
}
```

Table object fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| tableId | String | Yes | Unique ID in `TBL-{tdocNumber}-{sequence:03d}` form |
| tableNumber | String | No | Table number extracted from the caption |
| caption | String | No | Table caption |
| filePath | String | Yes | HTML path |
| equations | Array | No | LaTeX equations from the table |
| isAgreementBox | Boolean | Yes | Whether it is an agreement box (§2.5.1) |

> Unlike figures/index.json, there is no top-level `meetingId`. Infer the meeting ID from the meeting ID and TDoc number directories.

**Sample equations.json:**

```json
{
  "tdocNumber": "R3-258186",
  "meetingId": "RAN3#130",
  "equations": [],
  "enhanced": true,
  "total_count": 0,
  "omml_count": 0,
  "ole_count": 0,
  "with_latex": 0
}
```

> An empty array as above is typical because most RAN3 documents contain no equations (§2.5).

Top-level equations.json fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| tdocNumber | String | Yes | TDoc number |
| meetingId | String | Yes | Meeting ID |
| equations | Array | Yes | Array of equation objects |
| enhanced | Boolean | Yes | Whether enrichment finished |
| total_count | Integer | Yes | Total OMML and equation objects |
| omml_count | Integer | Yes | OMML equations (entries where `source` is `omml`) |
| ole_count | Integer | Yes | Equation objects (entries where `source` is `ole`) |
| with_latex | Integer | Yes | Equations converted to LaTeX |

Equation object fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| equationId | String | Yes | Unique ID in `EQ-{tdocNumber}-{sequence:03d}` form |
| index | Integer | Yes | Equation position (1-based) |
| mathml | String | Yes | Original Office MathML (OMML) wrapped in `<math>`; empty for equation objects |
| latex | String | No | LaTeX after conversion, null before enrichment; empty for equation objects |
| context | String | Yes | Text surrounding the equation |
| paragraph_index | Integer | Yes | Paragraph index within the document |
| source | String | Yes | `omml` for OMML (`m:oMath`), `ole` for equation objects (`w:object`, ProgID `Equation.`) |
| text | String | Yes | Linearized notation inserted into the chunk text at the equation position |

> The list follows document order for equations represented by linear notation in the chunk. It excludes deleted equations, duplicate `mc:AlternateContent` fallback entries and objects whose text could not be read. Steps 03 and 05 share the list and therefore the same `equationId`. Files predating equation-object support have OMML only and omit `source`, `text`, `omml_count` and `ole_count`.

### 3.6.1 Pair figures with captions

See the [shared contract](../../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-figure-captions) for the summary and expected results on synthetic layouts. Run the [caption-matching regression tests](../../../../../../../../scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py) to verify the implementation.

---

### 3.7 Validation results

| Validation item | Checked on | Status |
| --- | --- | --- |
| discussion (short) | R3-258469 (brief outgoing LS) | ✅ |
| discussion (typical) | R3-258020, R3-258406, R3-258665 | ✅ |
| discussion (very large without headings) | R3-258880 | ✅ |
| discussion (very large with headings) | R3-258128 | ✅ |
| CR | R3-258676, R3-258411 | ✅ |
| draftCR | R3-258458 | ✅ |
| pCR | R3-258395 | ✅ |
| LS in | R3-258383 | ✅ |
| LS out | R3-258761, R3-258349 | ✅ |
| report | Draft meeting report for RAN3#130 (Report folder) | ✅ |
| Metadata fields | Compared with the TDoc list spreadsheet | ✅ |
| KG join key | Matches the Phase-1 specification | ✅ |

### 3.8 Design decisions

### 3.8.1 Include equations in chunk text

| Item | Details |
| --- | --- |
| **Decision** | Convert OMML and equation objects to linear notation in place within the chunk text (`docx_text.chunk_text`). Exclude deleted equations in Track Changes `w:del`. |
| **Evidence** | Removing equations can drop identifiers that occur only in them. Across TSGR3_131-bis and TSGR3_132, the parser selected 1,197 ZIP-format documents. Ten contained equations. Of 56 non-deleted equations (52 OMML and four objects), 43 used identifiers with subscripts or superscripts. In 35 equations, at least one such identifier did not occur outside the equations in body text, tables, footnotes or endnotes. Of 27 identifiers counted per document, 25 appeared only in equations, including all 12 across four equations in R3-261085. |
| **Measurement** | A non-equation match was counted if the identifier appeared as a substring of whitespace-stripped text, or as identical linear notation. This broad rule makes the count of equation-only identifiers conservative. |
| **Impact** | Equations are uncommon (§2.5), but removing them would lose most of those identifiers from their documents' chunks. |
| **Rendering** | Store LaTeX separately in `equations.json` for rendering. Linear notation remains in the chunk text. |

### 3.8.2 Exclude PPTX files

| Item | Details |
| --- | --- |
| **Decision** | Exclude PPTX from Phase 6. |
| **Rationale** | PPTX and DOCX require different parsers. |
| **Trade-off** | Some presentation and highlights files are outside this scope. |
| **Alternative** | Add a PPTX parser in a future extension. |

### 3.8.3 Select chunk units

| Item | Details |
| --- | --- |
| **Decision** | Chunk by sections and subsections. Use fixed-token splitting as fallback for documents lacking heading styles. |
| **Rationale** | Section boundaries preserve coherent material when the structure is clear. Try regex-based headings first for unstyled documents (§2.5), then fall back to a fixed token count. |
| **Trade-off** | Chunk sizes vary, and fallback splits can cross conceptual boundaries. |

### 3.8.4 Handle reports

| Item | Details |
| --- | --- |
| **Decision** | Chunk Final Minutes Reports (Phase-2 Final Reports) by section, with the option to exclude certain reports. |
| **Rationale** | These can exceed 10,000 paragraphs and cover an entire meeting, introducing noise. |
| **Trade-off** | Exclusion prevents retrieving the broader meeting context. |
| **Alternative** | Split and process by agenda item. |

### 3.8.5 Handle short documents

| Item | Details |
| --- | --- |
| **Decision** | Store a short document as one chunk. |
| **Rationale** | Section structure is absent or unclear and splitting can lose context. |
| **Trade-off** | Chunk sizes vary. |

### 3.8.6 Handle draft running CRs in RAN3

| Item | Details |
| --- | --- |
| **Decision** | Use fixed-token splitting for very large documents without headings, such as draft running CRs. |
| **Rationale** | Large NGAP, F1AP and XnAP running CRs, such as R3-258880 on Inter-CU LTM in 38.413, may lack heading styles. Fixed-token splitting is the fallback if regex headings also fail. |
| **Trade-off** | The splitter can break a passage away from its conceptual boundary. |
| **Mitigation** | Retain context at boundaries with an overlap of [P6-V06] tokens. |

### 3.8.7 Handle RAN3 pCR, agenda, draft TS and Work Plan documents

| Item | Details |
| --- | --- |
| **Decision** | Process pCR like a CR; classify draft TS as CR or discussion; exclude agenda and Work Plan in the original design. |
| **Rationale** | A pCR has the Text Proposal structure of a CR. Draft TS handling depends on whether a CR form is present. Agendas list agenda items and Work Plans record schedules, with limited relevance to this semantic search. |
| **Trade-off** | In the design that excluded them, agenda and Work Plan content was outside the search index. |

## Step 4: Validation

---

### 4.1 Validation objectives

| Item | Description |
| --- | --- |
| Goal | Verify that the search scenarios defined in Step 1 work on actual inputs. |
| Method | Define tests and success criteria for each scenario. |

---

### 4.2 Success criteria

| Metric | Definition | Notes |
| --- | --- | --- |
| Precision@5 | Share of the top five retrieved documents that are relevant | Proof-of-concept criterion |
| Recall@K | Share of CQs with at least one expected TDoc in the top K | K ranges from 10 to 20 depending on the CQ's expected documents |
| Metadata accuracy | Correct metadata on returned chunks | Required |

> Historical `Recall@K` is a hit criterion: a CQ passes if at least one expected TDoc appears among the top K. The metric is the share of CQs that pass, not recall with all relevant documents in the denominator. The historical definition and values are retained.

---

### 4.3 Test cases

### Scenario 1: Search by technical keyword

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 1-1 | "A-IoT Device Identification" | R3-258186 | Recall@10 |
| 1-2 | "Store and Forward operation" | R3-258020 | Recall@10 |
| 1-3 | "LP-WUS subgroup ID" | R3-258524 | Recall@10 |
| 1-4 | "NR NTN Handover" | R3-258220 | Recall@10 |
| 1-5 | "Inter-CU LTM" | R3-258665 | Recall@10 |
| 1-6 | "AIML based mobility" | R3-258395 | Recall@10 |

### Scenario 2: Combine company and technical terms

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "A-IoT NGAP" | source=Huawei | R3-258186 | Recall@5 |
| 2-2 | "NTN Handover" | source=Ericsson | R3-258220 | Recall@5 |
| 2-3 | "LP-WUS" | source=Nokia | R3-258524 | Recall@5 |
| 2-4 | "Inter-CU LTM" | source=["Ericsson"] | R3-258665 | Recall@5 |

### Scenario 3: Find evidence for a Resolution

> Run after the KG integration is ready.

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 3-1 | Full text of TDocs cited by Agreement "X" | Relevant chunks | Verify relevance |
| 3-2 | Full text of TDocs cited by Conclusion "Y" | Relevant chunks | Verify relevance |

### Scenario 4: Search by specification clause

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 4-1 | "38.423 changes" | R3-258411 (Xn handover) or R3-258440 (SBFD) | Recall@10 |
| 4-2 | "38.473" | R3-258294 and R3-258494 (F1AP CRs) | Recall@10 |
| 4-3 | "38.413" | R3-258676 and R3-258880 (NGAP CRs) | Recall@10 |

> Core RAN3 specifications include 38.413 (NGAP), 38.423 (XnAP) and 38.473 (F1AP).

### Scenario 5: Search by meaning

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 5-1 | "핸드오버 개선" (Korean for handover improvements) | R3-258395 (AIML-based mobility and handover enhancements) | Recall@10 |
| 5-2 | "이동성 관리" (Korean for mobility management) | R3-258665 (Inter-CU LTM) and other mobility TDocs | Recall@10 |
| 5-3 | "early RACH Resource Requester" | R3-258661, R3-258662 | Recall@10 |
| 5-4 | "low power wakeup signal" | R3-258524 (CN assigned subgroup ID for LP-WUS) | Recall@10 |

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | meetingId="RAN3#130" | "NTN" | Only RAN3#130 documents | 100% filter accuracy |
| F-2 | type="CR" or "draftCR" | "38.423" | Only CR and draftCR documents | 100% filter accuracy |
| F-3 | release="Rel-19" | "Handover" | Only Rel-19 documents | 100% filter accuracy |
| F-4 | agendaItem="8.2.2" | "A-IoT" | R3-258186 | 100% filter accuracy |

---

### 4.5 Edge-case tests

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Unknown keyword "xyzabc123" | Empty or very low similarity | Similarity < 0.3 |
| E-2 | Generic phrase "the proposal" | Multiple documents | Check retrieval noise |
| E-3 | Keyword with punctuation "38.423" | Normal retrieval | Returns R3-258411, R3-258440, etc. |
| E-4 | Long query (a full sentence) | Normal retrieval | Returns relevant documents |
| E-5 | Text from an unstyled document | Finds content in R3-258880 | Returns relevant chunks |

> E-5 checks whether a very large RAN3 running CR remains searchable after loading it with fixed-token boundaries.

---

### 4.6 Validation process

```
[1] Prepare test data
- Chunk the selected TDoc DOCX inputs.
- Load chunks into the vector DB.
│
▼
[2] Run basic tests (Scenarios 1, 4 and 5)
- Run without a KG connection.
- Record search results.
│
▼
[3] Run filter tests (Scenario 2 and metadata filters)
- Verify metadata filters.
│
▼
[4] Test KG integration (Scenario 3)
- Run after connecting the KG.
│
▼
[5] Check edge cases
- Verify exceptional inputs, including E-5 documents without headings.
│
▼
[6] Assess results and write the report
```

---

### 4.7 Validation report template

```
=== Phase-6 vector DB validation results ===

[Summary]
- Total test cases: (see §4.3–4.5)
- Passed: X (X%)
- Failed: X (X%)

[Metrics]
| Metric | Observed | Status |
| --- | --- | --- |
| Precision@5 | ?% | ? |
| Recall@K | ?% | ? |
| Metadata accuracy | ?% | ? |
| Filter accuracy | ?% | ? |

[Results by scenario]
Scenario test counts are defined in §4.3–§4.5.

| Scenario | Passed | Failed | Pass rate |
| --- | --- | --- | --- |
| 1. Technical keywords | ? | ? | ?% |
| 2. Company and technology | ? | ? | ?% |
| 3. Resolution evidence | ? | ? | ?% |
| 4. Specification clause | ? | ? | ?% |
| 5. Semantic search | ? | ? | ?% |
| F. Metadata filters | ? | ? | ?% |
| E. Edge cases | ? | ? | ?% |

[Failure details]
(Analyze failed cases.)

[Proposed improvements]
(Where appropriate, suggest changes to chunking, metadata or embedding model.)
```

---

### 4.8 Validate natural-language answers

### 4.8.1 Objective

| Item | Description |
| --- | --- |
| Objective | Evaluate the quality of LLM answers grounded in retrieved material |
| Inputs | Natural-language questions for the Phase-6 scenarios (§1.2) |

### 4.8.2 User roles

| User role | Purpose | Common question |
| --- | --- | --- |
| Strategy and planning | Track technology trends and other companies' proposals | "What did company A propose for protocol procedure X?" |
| IP analysis | Review a specific technical contribution and gather evidence | "What protocol design does the document describe for technology X?" |
| Standards engineer | Find technical details and compare proposals | "How do approaches X and Y differ in their NGAP or XnAP procedures?" |

> RAN3 questions often concern procedures such as handover and UE Context Setup, IE definitions and architecture.

### 4.8.3 Evaluation criteria

| Criterion | Description | Priority |
| --- | --- | --- |
| Accuracy | Matches the important points in reference evidence | Required |
| Completeness | Covers the main points | Required |
| Attribution | Cites the exact TDoc number | Required |
| Readability | Clear organization and wording | Recommended |

### 4.8.4 Validation process

```
[1] Enter a CQ (a natural-language question based on the user role).
         │
         ▼
[2] Run vector search and return the top K chunks.
         │
         ▼
[3] Add KG metadata when needed.
    - Resolution status (approved or rejected)
    - Relevant Agreement or Conclusion
    - Related TDoc information such as document revision
         │
         ▼
[4] Generate an LLM answer.
         │
         ▼
[5] Compare with the reference evidence.
    - Record a decision for each evaluation criterion.
         │
         ▼
[6] Write the validation report.
```

> Chunk metadata already includes source, release and agendaItem. Only perform Step 3 when additional KG information is needed.

### 4.8.5 Test case structure

Include the following fields in each test case.

| Item | Description | Example |
| --- | --- | --- |
| ID | Unique test case identifier | VDB-CQ-001 |
| User role | Role of the questioner | Standards engineer |
| Scenario | Mapping to §1.2 | Scenario 1: technical keyword search |
| Question | Natural-language question | "What does the NGAP CR about A-IoT device identification propose?" |
| Search query | Vector search query | "A-IoT Device Identification" |
| Filter | Metadata filter expression | {} |
| Expected TDocs | IDs that should appear in the search output | ["R3-258186"] |
| Reference evidence | Answer criteria | Verify the described NGAP changes and release in the selected source document. |

### 4.8.5.1 CQ dataset scope

| Item | Value | Notes |
| --- | --- | --- |
| Total CQs | Sum of the lists in §4.3–§4.5 | Proof-of-concept scope |
| By scenario | See §4.3–§4.5 | Covers all five scenarios |

> A full-scope build can add CQs.

### 4.8.6 Success criteria

| Metric | Criterion | Notes |
| --- | --- | --- |
| Accuracy | Key points from reference evidence included in at least 80% of test cases | Proof-of-concept criterion |
| Attribution rate | 100% | Every answer cites TDoc IDs |
| Completeness | No key omissions in at least 80% of test cases | Proof-of-concept criterion |

### 4.9 Verify the Step 4 design

| Validation item | Criterion | Status |
| --- | --- | --- |
| Test cases | Mapped to Step 1 scenarios | ✅ |
| Success criteria | Precision@K and Recall@K are defined | ✅ |
| Multiple organizations | Covered by Scenario 2-4 | ✅ |
| Scenario 3 dependency | Test follows KG integration | ✅ |
| Metadata filtering | Covered in its own section | ✅ |
| Edge cases | Covered separately, including E-5 for documents without headings | ✅ |
| Validation process | Defined step by step | ✅ |
| Report format | Includes per-metric and per-scenario results | ✅ |
| LLM answer validation | Defines criteria and process | ✅ |
| RAN3-specific test | Includes E-5 (documents without headings) | ✅ |

---

### 4.10 Load results and retrieval validation

Verify using measured values after implementation. Appendix A records measurement evidence for these items.

| Validation item | Measurement |
| --- | --- |
| Full-scope chunks | See Appendix A [P6-V10] |
| Points loaded into Qdrant | See Appendix A [P6-V11] |
| Load time | See Appendix A [P6-V12] |
| Metadata joins (tdocNumber to Neo4j) | See Appendix A [P6-V13] |
| Semantic search validation (CQ results) | See Appendix A [P6-V14] |
| Figure images extracted | See Appendix A [P6-V15] (rendering files, §3.6) |
| Equations converted to LaTeX | See Appendix A [P6-V16] (rendering files, §3.6) |

---

## Appendix A: Baseline measurements

> This table records the specification's baseline values.
> Record the selected scope and execution date for each new run, and preserve the historical measurements below.

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P6-V01 | RAN3 TDocs, deduplicated in Phase 1 | 58,482 | Neo4j Phase-1 (updated with 8,682 TDoc and 389 CR backfills, consistent with P1-V01) |
| P6-V02 | Files to parse (DOC+DOCX) | 58,894 | 25,961 DOC plus 32,933 DOCX |
| P6-V03 | Completed parses | 54,353 | 100% success in the recorded parser run (57 meetings) |
| P6-V04 | Small-chunk merge threshold | 100 | See §3.2.1. Merge with a neighbor only if the result fits within the maximum. This is not an absolute lower bound. |
| P6-V05 | Maximum chunk tokens | 2,000 | Split above this threshold (§3.2.1). Adjust based on proof-of-concept results. |
| P6-V06 | Chunk overlap tokens | 100 | Preserve context at split boundaries (§3.2.1). Adjust based on proof-of-concept results. |
| P6-V07 | Short-document threshold | 30 paragraphs | Use one chunk below this threshold (§3.1). Adjust based on proof-of-concept results. |
| P6-V08 | Long-document threshold | 300 paragraphs | Split as needed at or above this threshold (§3.1.1). Adjust based on proof-of-concept results. |
| P6-V09 | Very large document threshold | 500 paragraphs | Chunk by subsection at or above this threshold (§3.1.1). Adjust based on proof-of-concept results. |
| P6-V10 | Full-scope chunks | 243,362 | 54,353 documents × about 4.5 chunks per document |
| P6-V11 | Qdrant points loaded | 243,186 | Load rate approximately 100% |
| P6-V12 | Load time | 163 minutes (9,821 seconds) | 25 points/sec, batch_size=30, OpenRouter text-embedding-3-small; **remote measurement before migration** |
| P6-V13 | Metadata joins | 48,234/56,951 | Neo4j join rate 84.7% (8,717 unmatched) |
| P6-V14 | Semantic search validation | 5 PASS + 1 PARTIAL / 6 CQs | Handover, NGAP, F1AP, DC and Xn: five passes (scores 0.63 to 0.69). Huawei source search VDB-CQ-004: PARTIAL (recall@10=0.40, top score 0.575). Cross-checking five areas found that the previously reported 5/5 (100%) omitted VDB-CQ-004. **Source:** `logs/tsg/RAN/formal/RAN3/phase-6/cq_search_results.json` v2.0 (design run, totalCQs=6). The 13 CQs in the former root `CLAUDE.md` phase summary refer to RAN1 Phase-6 only. RAN3 uses the six CQs in this table, with separate CQ sets for each WG. |
| P6-V15 | Figure images extracted | 63,823 | 20,024 documents, 46,652 captions |
| P6-V16 | Equations converted to LaTeX | 2,669 (99.8%) | 316 documents |
| P6-V17 | HARD_MAX (absolute cap) | 6,500 tokens | Added to the normal pipeline. `parse_tdoc_lib.py` calls `enforce_hard_max(chunks)` from `scripts/common/common/chunker.py` before saving chunks. If a single paragraph exceeds the cap, split by line or character. Historical source: `logs/capability/answer/improvements/post_p2b_v2_violations.json`. |
| P6-V18 | EMBEDDING_MODEL | Local `BAAI/bge-m3` from the central registry | Use the token budget declared by the encoder registered for the collection. Remote-model load and search figures are historical. |
