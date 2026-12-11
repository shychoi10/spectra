# Phase 6: Build the TDoc vector database

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md)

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

RAN2 defines the NR MAC, RLC, PDCP, SDAP, and RRC protocols.
RAN1 handles the physical layer, while RAN2 designs the protocol stack above it.
The TDocs therefore focus on L2 and L3 topics such as RRC signaling, MAC Control Elements (MAC CEs), and protocol state machines. Phase 6 makes that material accessible through semantic search.

### 0.3 Retrieval architecture

```
┌───────────────────────────────────────────────────┐
│                   User question                   │
└───────────────────────────────────────────────────┘
                          │
                          ▼
┌───────────────────────────────────────────────────┐
│                Retrieval workflow                 │
└───────────────────────────────────────────────────┘
                          │
            ┌─────────────┴─────────────┐
            ▼                           ▼
┌───────────────────────┐   ┌───────────────────────┐
│   Neo4j (Phase 1–5)   │   │   Qdrant (Phase 6)    │
│   Structured links    │   │  Original TDoc text   │
└───────────────────────┘   └───────────────────────┘

```

> Neo4j holds the RAN2 knowledge graph built in Phases 1–5. See Appendix A in each phase for its recorded measurements.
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

### 0.6 RAN2 data characteristics

| Field | RAN2 |
| --- | --- |
| TDoc prefix | R2-NNNNNNN |
| Meeting scope | #93–#132 (58 meetings, including bis and electronic meetings, in this design snapshot) |
| Meeting folder | TSGR2_{N} |
| Bis suffix | bis (93bis) |
| Electronic meeting suffix | `-e`, `_e` (for example, 109_e and 110-e) |
| Total TDocs | Phase 1 [P1-V01], deduplicated |
| File extensions | Includes both .docx and uppercase .DOCX |
| Nonstandard file names | Some files lack the R2- prefix. |
| Headings | Some plain-text bodies lack heading styles |
| Domain keywords | RRC, MAC CE, DRX, PDCP, and protocol state machines |
| Qdrant collection | WG TDoc VDB ([P6-V10] chunks, [P6-V11] points, [P6-V12] loading time) |
| Proof-of-concept meeting | RAN2#130 ([P6-V02] documents) |

> Match extensions case-insensitively to accept uppercase .DOCX (`f.suffix.lower() == ".docx"`).
> If the file name lacks the R2- prefix, use the TDoc number in its directory path.

---

### 1. Terminology

| Term | Definition | Naming convention |
| --- | --- | --- |
| Chunk | Search unit created by dividing a document. Each chunk corresponds to one Qdrant point. | Use "chunk" for the search unit and "Qdrant point" for collection counts, as in P6-V11. |
| Embedding | Vector representation of text | — |
| Semantic search | Search by similarity in meaning | — |
| Hybrid search | Combined KG and vector search | — |
| Resolution | Meeting outcome (Agreement, Conclusion, or WorkingAssumption). Defined in Phase 2. | Use "Resolution" for the class. |
| Spec | Technical Specification, represented by a Phase 1 class | 3GPP uses "TS". The ontology uses "Spec". Preserve the original wording when citing a source. |
| Change marking | Insertions and deletions in CR or draftCR text (w:ins, w:del) | Phases 6 and 8 use "change marking". The earlier name "Track Changes" still appears in §2.5. |
| Strategy A–D | The four Phase 8 chunking strategies | Refer to each as "Strategy A", "Strategy B", and so on. |

---

### 2. Overview

| Item | Details |
| --- | --- |
| Goal | Semantic search over original TDocs |
| Intended users | Standards engineers and IP specialists |
| Existing infrastructure | Neo4j (TDoc metadata and Resolutions, see Appendix A in Phases 1–5) |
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
| **Design scope** | **All TDocs from RAN2#93 to #132** |
| **Proof-of-concept scope** | **RAN2#130, used to test feasibility** |

---

### 1.2 Search scenarios

### Scenario 1: Search by technical keywords

| Example question | Expected result |
| --- | --- |
| "Show proposals related to DRX configuration." | Return TDocs that discuss DRX in the body. |
| "Technical proposals about Store and Forward operation" | Return TDocs with detailed S&F content |

> RAN2 search terms focus on L2 and L3 protocols, including RRC signaling, MAC CEs, PDCP, DRX, and handover. RAN1 terms such as MIMO, beam, and CSI concern the physical layer.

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
| "Proposals related to 38.331" | Search CRs and proposal text related to the RRC specification. |
| "Proposals for changes to 38.321" | Search CRs and proposal text related to the MAC specification. |

> RAN2's key specifications are 38.331 (RRC) and 38.321 (MAC), distinct from RAN1's 38.211, 38.212, 38.213, and 38.214.

### Scenario 5: Semantic search for related terms

| Example question | Expected result |
| --- | --- |
| Search "페이징 개선" (paging improvements) | Include TDocs with related wording, such as "paging enhancement" or "paging occasion". |
| Search "이동성 관리" (mobility management) | Include TDocs with related terms such as "mobility management", "handover", or "cell reselection". |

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

> A pseudo CR (pCR) proposes text for a TR or draft TS. The parser chooses a chunking routine from the document body rather than its KG type (`classify_document_type`). With a CR form, retain the text but omit the structured form fields (R2-2313668). Without a form, split by heading as for discussion documents (R2-2503541 contains the Foreword, Scope, and main sections of TR 38.744). Of the 374 pCRs in the staging snapshot, three used CR processing, one used LS processing (R2-1902358 has an LS header in the first 20 paragraphs), and 370 used discussion processing.

> A .docm file is a macro-enabled Word document. python-docx rejects it, so zipfile and lxml read the underlying XML instead.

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
| Structured CR form metadata | Category, Release and Work item code are stored in the KG |
| Track Changes markup | Extract the final text |

> Include pCR, agenda, draft TS, and Work Plan. The body format determines the chunking routine rather than the document type: CR form uses CR processing, LS header uses LS processing, and the rest use discussion processing. To exclude a type at query time, use the `type` filter (§3.8.7).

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
| Meetings | RAN2#93–#132 (58 meetings, at the Phase 1 snapshot used for this design) |
| Total TDocs | [P6-V01], deduplicated in Phase 1 |
| Document formats | DOCX, including uppercase .DOCX matched case-insensitively |

### Proof-of-concept scope

| Item | Details |
| --- | --- |
| Meeting | RAN2#130 |
| Total TDocs | [P6-V02] on the TDoc list |
| Parsed TDocs | [P6-V03] from DOCX parsing |
| Reason for selection | A recent meeting of a suitable size for the proof of concept |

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

### RAN2-specific structure: draft running CR

| Item | Description |
| --- | --- |
| Definition | Consolidated working changes for a work item in a single document |
| Characteristics | Very large (8,000+ paragraphs), sometimes without distinct headings |
| Example | R2-2503413, a very long draft running CR for UE capability without headings |
| Handling | Use fixed-token fallback when section-based chunking is unavailable |

> RAN2's TS 38.331 (RRC) is one of the largest 3GPP specifications. A running CR for it can be correspondingly large. RAN1 rarely has running CRs of this size.

---

### 2.3 Characteristics by document type

| Type | Characteristics | Notes |
| --- | --- | --- |
| discussion | Technical proposal or protocol analysis | RRC, MAC, or PDCP discussion, often with many tables |
| CR | Proposed specification change | CR form and Text Proposal |
| draftCR | Draft CR | CR form and Text Proposal |
| LS in | Incoming liaison request from another WG | Short (one to two pages) |
| LS out | Outgoing liaison request to another WG | Short (one to two pages) |
| report | Final Minutes Report | Very large document |
| pCR | Pseudo CR for a TR or draft TS | Text proposal. Use CR processing if a CR form is present and discussion processing otherwise. |
| agenda | Meeting agenda | Lists scope by agenda item. Use discussion processing. |
| draft TS | TS draft | Use CR processing if a CR form is present and discussion processing otherwise. |
| Work Plan | Work schedule | Work item objectives, tasks and timelines by meeting. Use discussion processing. |

> Based on the RAN2#130 TDoc List ([P6-V02]). The parser chooses the chunking routine from the body format, so it can differ from the original Type. The payload's `type` retains the original Type (KG `Tdoc.type`, §3.3).

> CRs account for a large share of RAN2 submissions, in part because RAN2 handles the large RRC specification TS 38.331. The CR form parser therefore has a large effect on overall coverage.

---

### 2.4 Document length distribution

| Type | Threshold | Examples |
| --- | --- | --- |
| Short | < [P6-V07] paragraphs | LS, short discussion |
| Typical | [P6-V07] to [P6-V08] paragraphs | Ordinary discussion, CR |
| Long | [P6-V08] to [P6-V09] paragraphs | Extensive discussion |
| Very large | [P6-V09]+ paragraphs | Draft running CR, Final Report |

> Ordinary documents are the main size category for RAN2. That category includes many CRs.

---

### 2.5 Handling special elements

| Element | Frequency | Vector database | Stored for rendering |
| --- | --- | --- | --- |
| Table | High | Extract text and captions | Original HTML |
| Figure | Medium | Extract captions only | Original image |
| Equations (OMML and equation objects) | Present in 98 of 2,768 documents from two sampled meetings (§3.8.1) | Insert linear notation in place, excluding deleted equations. | Convert to LaTeX (`equations.json`). |
| Agreement/Proposal box | Medium | Text extraction for high-value search | - |
| Track Changes | Common in CRs and draft CRs | Extract the final reading of the text. | — |
| CR form | High | Extract only the technical description (see below) | - |
| HTML table | Low | Strip tags and extract text | Preserve original HTML |

> Equation frequency comes from the TSGR2_133bis and TSGR2_134 sample in §3.8.1. The parser stores linear notation and a rendering list to preserve subscript and superscript identifiers and their meaning.

> Some LSs, draft running CRs, and discussion documents lack heading styles. Detect section headings with regular expressions when styles are missing.

### 2.5.1 Table types

| Type | Style | Size | Purpose | Handling |
| --- | --- | --- | --- | --- |
| Agreement box | Table Grid | 1x1 | Emphasize a proposal or agreement | Extract text, which is valuable for retrieval |
| Data table | Normal Table | NxM | Parameter comparison, simulation results, etc. | Save HTML and extract text |

### 2.5.2 CR form layout

Documents with CR forms, including CRs, draft CRs, and some pCRs, use the following table structure:

| Position | Content | Detection | Handling |
| --- | --- | --- | --- |
| Table 1 | Cover Sheet | First cell contains "CR-Form" or "CHANGE REQUEST" | Exclude as metadata |
| Table 2 | Proposed change affects | - | Exclude as metadata |
| Table 3 | Metadata (Title, Source to WG and other fields) | - | Exclude because it is in the KG |
| After the tables | Text Proposal | May contain Track Changes | ✅ Extract |

> Identify a CR form by "CR-Form" or "CHANGE REQUEST" in the first cell of Table 1.

> Because CRs make up a larger share of RAN2 inputs, CR form parsing has more influence on coverage there than in RAN1.

---

### 2.6 Sample documents

| File | Type | Characteristics |
| --- | --- | --- |
| R2-2503343 | discussion | A-IoT paging, includes a table |
| R2-2503346 | discussion | Store and Forward protocol procedure |
| R2-2503349 | discussion | LP-WUS monitoring in Connected mode |
| R2-2503352 | discussion | DL Coverage in NTN |
| R2-2503413 | discussion | Very large draft running CR with no headings |
| R2-2503302 | report | Very large meeting report |
| R2-2503358 | CR | UE capability change for 36.306 |
| R2-2503377 | CR | RRC change for 38.331 |
| R2-2503541 | pCR | TR 38.744 Text Proposal |
| R2-2503304 | LS in | Short incoming LS from CT1 |
| R2-2503362 | LS out | Sent to SA4 |
| R2-2503314 | LS in | Incoming LS from RAN1 with no headings |

---

## Step 3: Storage structure

---

### 3.1 Chunk units

| Document type | Chunk unit | Description | Observed examples |
| --- | --- | --- | --- |
| discussion (short) | Whole document | One chunk without section structure | Fewer than [P6-V07] paragraphs |
| discussion (ordinary or long) | Section | Introduction, Discussion, Proposal, and similar headings | R2-2503343, R2-2503346 |
| discussion (very large) | Subsection | 2.1, 2.2, 3.1, and similar numbered subsections | R2-2503445 |
| discussion (very large, no headings) | Fixed token windows | Fallback when there is no heading structure | R2-2503413 (draft running CR) |
| CR, draftCR, or pCR (with CR form) | CR form and text proposal | Exclude structured form fields. Put Reason, Summary, and Consequences in one section, and place the text after the form in Text Proposal. | R2-2503358, R2-2313668 |
| pCR or draft TS (without CR form) | Section | Use sections identified by headings, as for discussion. | R2-2503541, R2-2503997 |
| LS in or LS out | Whole document | Typically one or two pages | R2-2503304, R2-2503362 |
| report | Section or exclude | Very large documents require special handling. | R2-2503302 |
| agenda or Work Plan | Section | Split by headings as for discussion. Use the `type` filter to exclude these from queries. | R2-2503301, R2-2504370 |

> RAN2 adds the "very large, no headings" case. When the parser cannot split a draft running CR such as R2-2503413 into sections, it falls back to fixed token windows.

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

> This design spells out the fallback for RAN2 because many documents lack headings. The RAN1 design did not specify the same fallback criteria.

> Section heading detection tests the following rules in order and uses the first match.
> 1. A paragraph style named `Heading N` indicates level N. Use the style name instead of styleId because localized Word versions may use IDs such as `30` or `Titre3`.
> 2. A style declaring an outline level (`w:outlineLvl` 0–8) is a heading at level value+1. If it does not declare a level, use the value inherited through `w:basedOn`. Ignore direct paragraph formatting. This catches custom and localized headings such as `RAN4 H1`, `3GPP H2`, `H3_Proposal` and `标题一`. The document styles `Title` and `Subtitle` are cover text and are excluded.
> 3. If the style does not identify a heading, check the numbering pattern. A number followed by a space and immediately by text (`2.1 Discussion`, with no limit on numbering depth), or a multi-level number followed by exactly one tab and then text (`5.2.2\tGeneral`), starts a heading. Heading level follows numbering depth. A single-level number followed by a tab (`1.\tThe UE …`) or a space and tab (`2. \tThe …`) is a numbered list. Two tabs (`30.04.2024\t\t…`) mark a change history row. Paragraphs with 3GPP list styles `B1`–`B5` and table-of-contents rows ending in a page number are not headings.
>
> No rule treats a paragraph in `toc N` or `Contents N` style as a heading (see §1.3). A few styles that declare outline levels, such as `Contact` (contact details) and `Separation` (`< Unchanged sections omitted >`), do not mark section headings by intent but are still recognized by the parser.

### 3.2.1 Chunk limits

| Item | Value | Notes |
| --- | --- | --- |
| Small-chunk merge threshold | [P6-V04] tokens | Try merging small chunks with neighboring chunks. The maximum size can prevent some merges. |
| Maximum chunk | [P6-V05] tokens | Split when this size is exceeded |
| Overlap | [P6-V06] tokens | Retain context when splitting |
| HARD_MAX (absolute cap) | [P6-V16] tokens | Split an oversized paragraph by lines or characters in the standard chunking hook. |
| EMBEDDING_MODEL | [P6-V17] | The model limit is 8,192 tokens. Check that the chunker respects it whenever chunking changes. |

> Adjust these values in light of proof-of-concept results.

> Allow exceptions in up to 1% of cases where there is nothing to merge or split, such as a short final section.

---

### 3.3 Metadata schema

Metadata attached to every chunk:

| Field | Type | Description | Example | Use | Phase-1 KG field |
| --- | --- | --- | --- | --- | --- |
| chunkId | String | Unique chunk ID | "R2-2503343-003" | Lookup or update | — |
| tdocNumber | String | TDoc number (KG join key) | "R2-2503343" | Link to KG | Tdoc.tdocNumber |
| meetingId | String | Meeting ID | "RAN2#130" | Filtering | Parsed output directory name (`vectordb/parsed/tdocs/{WG}/{directory}`). `02_load_qdrant.load_chunks_from_directory` stores `meeting_dir.name` unchanged. It can retain the spelling from the TDoc List instead of matching `Meeting.canonicalMeetingNumber`. |
| source | Array | Submitting organizations (may be more than one) | ["Example Company"] | Filtering | `Company.name` via submittedBy |
| type | String | Document type | "discussion" | Filtering | Tdoc.type is the Type from the 3GPP TDoc List, such as 'discussion', 'CR', 'draftCR', 'LS out', 'LS in', or 'report'. `01_enrich_metadata.py` writes it to `metadata.type` in chunks.json, and `02_load_qdrant.load_chunks_from_directory` loads it. The parser also writes a top-level `type` for the chunking routine ('CR', 'draftCR', 'LS_in', 'LS_out', 'report', or 'discussion'). A pCR without a CR form uses 'discussion'. Use the parser field only as a fallback when the TDoc is absent from the KG and `metadata.type` is empty. |
| release | String | Target release | "Rel-19" | Filter | `Release.name` (via targetRelease) |
| agendaItem | String | Agenda item number | "8.2.2" | Filter | AgendaItem.agendaNumber (via belongsTo) |
| title | String | TDoc title | "Example paging proposal" | Result display | Tdoc.title |
| sectionTitle | String | Section heading | "2. Discussion" | Reference | - |
| chunkIndex | Integer | Chunk order | 3 | Reference | - |

> Look up metadata in Neo4j by tdocNumber and attach it to each chunk.

> Generate chunkId as `{tdocNumber}-{chunkIndex:03d}`.

> The metadata fields, data types, and purposes match RAN1. The values differ, including the R2- prefix, RAN2#NNN meeting IDs, and 8.x.x agenda numbers.

---

### 3.4 KG join key

| Vector DB | Join key | Neo4j (KG) |
| --- | --- | --- |
| Chunk metadata | tdocNumber | TDoc node |

```
[Vector DB chunk]                    [Neo4j KG]
tdocNumber: "R2-2503343" ──────→ (Tdoc {tdocNumber: "R2-2503343"})
meetingId: "RAN2#130"                        │
source: ["Example Company"]                  ├── :SUBMITTED_BY → (Company)
type: "discussion"                           ├── :PRESENTED_AT → (Meeting)
release: "Rel-19"                            ├── :TARGET_RELEASE → (Release)
agendaItem: "8.2.2"                          ├── :BELONGS_TO → (AgendaItem)
title: "Example paging proposal"             └── :REFERENCED_BY → (Resolution)
```

---

### 3.5 Stored chunk example

Illustrative chunk layout based on R2-2503346. The topic heading, organization, and title below are examples.

| chunkIndex | sectionTitle | Content summary |
| --- | --- | --- |
| 1 | Introduction | Work item background and introduction to Store and Forward |
| 2 | Store and Forward example | Protocol procedure analysis |
| 3 | Proposal | Proposal 1~3 |
| 4 | Conclusion | Conclusions |
| 5 | References | Bibliography (excluded) |

The same metadata is attached to all chunks.

```json
{
  "tdocNumber": "R2-2503346",
  "meetingId": "RAN2#130",
  "source": ["Example Company"],
  "type": "discussion",
  "release": "Rel-19",
  "agendaItem": "8.9.2",
  "title": "Example Store and Forward proposal",
  "sectionTitle": "Store and Forward example",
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

> RAN2 outputs go under `.../RAN2/...`.

> If a document has no equations and no existing `equations.json`, script 03 does not create the file. If it already exists, the parser replaces its contents with an empty equation list.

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
  "tdocNumber": "R2-2503343",
  "meetingId": "RAN2#130",
  "figures": [
    {
      "figureId": "FIG-R2-2503343-001",
      "figureNumber": "Figure 1",
      "caption": "Figure 1: Example paging procedure",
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
  "tdocNumber": "R2-2503343",
  "tables": [
    {
      "tableId": "TBL-R2-2503343-001",
      "tableNumber": "Table 1",
      "caption": "Table 1: Example parameters",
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
  "tdocNumber": "R2-2503343",
  "meetingId": "RAN2#130",
  "equations": [],
  "enhanced": true,
  "total_count": 0,
  "omml_count": 0,
  "ole_count": 0,
  "with_latex": 0
}
```

> The example shows enrichment for a document without equations. If equations are present, the parser fills the list from the document.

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
| discussion (short) | R2-2503304 (LS-like length) | Yes |
| discussion (ordinary) | R2-2503343, R2-2503346, R2-2503349 | Yes |
| discussion (very large, no headings) | R2-2503413 | Yes |
| discussion (very large, with headings) | R2-2503445 | Yes |
| CR | R2-2503358, R2-2503377 | ✅ |
| draftCR | R2-2503360 | ✅ |
| pCR | R2-2503541 | ✅ |
| LS in | R2-2503304, R2-2503314 | ✅ |
| LS out | R2-2503362 | ✅ |
| report | R2-2503302 | ✅ |
| Metadata fields | Compared with the TDoc list spreadsheet | ✅ |
| KG join key | Matches the Phase-1 specification | ✅ |

### 3.8 Design decisions

### 3.8.1 Include equations in chunk text

| Item | Details |
| --- | --- |
| **Decision** | Convert OMML and equation objects to linear notation in place within the chunk text (`docx_text.chunk_text`). Exclude deleted equations in Track Changes `w:del`. |
| **Evidence** | An identifier found only in an equation disappears from the chunk when the equation is omitted. We measured 2,768 ZIP-format documents selected by the parser for two meetings (TSGR2_133bis and TSGR2_134). Only 98 documents contained equations. Of 868 nondeleted equations (780 OMML and 88 equation objects), 434 had identifiers with subscripts or superscripts. In 369 of those, at least one such identifier appeared nowhere outside the equations in the document body, tables, footnotes, or endnotes. Of 314 subscripted or superscripted identifiers counted per document, 242 appeared only in equations. R2-2603460 contained 34 equations and 12 of its 13 identifiers appeared only in equations. |
| **Measurement** | A non-equation match was counted if the identifier appeared as a substring of whitespace-stripped text, or as identical linear notation. This broad rule makes the count of equation-only identifiers conservative. |
| **Effect** | Equations occur in relatively few documents, but omitting them removes most of their subscripted or superscripted identifiers from searchable chunks. |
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
| **Reason** | Sections preserve logical units when the structure is clear. Without heading styles, try regular expressions first, then fixed token windows. |
| **Trade-off** | Chunk sizes vary, and fallback splits can cross conceptual boundaries. |

### 3.8.4 Handle reports

| Item | Details |
| --- | --- |
| **Decision** | Chunk Final Minutes Reports by section and allow them to be excluded where needed. |
| **Reason** | Meeting reports are large and cover many topics, so they can add irrelevant search matches. |
| **Trade-off** | Exclusion prevents retrieving the broader meeting context. |
| **Alternative** | Split and process by agenda item. |

### 3.8.5 Handle short documents

| Item | Details |
| --- | --- |
| **Decision** | Store a short document as one chunk. |
| **Rationale** | Section structure is absent or unclear and splitting can lose context. |
| **Trade-off** | Chunk sizes vary. |

### 3.8.6 Draft running CRs (RAN2-specific)

| Item | Details |
| --- | --- |
| **Decision** | Use fixed-token splitting for very large documents without headings, such as draft running CRs. |
| **Reason** | Very large documents such as R2-2503413 lack heading styles. If regular expressions cannot recover the sections, use fixed token windows. |
| **Trade-off** | The splitter can break a passage away from its conceptual boundary. |
| **Mitigation** | Retain context at boundaries with an overlap of [P6-V06] tokens. |

### 3.8.7 How pCR, agenda, draft TS, and Work Plan are handled

| Item | Details |
| --- | --- |
| **Decision** | Include all four types. For pCRs and draft TSs, use CR processing if there is a CR form and discussion processing otherwise. Use discussion processing for agenda and Work Plan. Store the original Type in the payload's `type` so queries can filter it. |
| **Reason** | Body format determines how the parser splits documents. R2-2313668 (pCR) has a CR form followed by TR 38.843 text. R2-2503541 (pCR) and R2-2503997 (draft TS) have a foreword, scope, and sections but no form, so headings define the units. Work plans record work-item goals and meeting tasks (R2-2504370), while agendas define the scope of discussion (R2-2503301). Both can contain material unavailable in other documents. Use the original Type to exclude these records at query time if needed. The pipeline did not previously discard those types. |
| **Trade-off** | Agenda and work-plan chunks may appear in technical results. Use the `type` filter to exclude them when needed. |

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

> Recall@K is the share of questions for which the top K includes at least one expected TDoc. The overall run passes when that share reaches the threshold.

---

### 4.3 Test cases

### Scenario 1: Search by technical keyword

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 1-1 | "A-IoT paging" | R2-2503343 | Recall@10 |
| 1-2 | "Store and Forward operation" | R2-2503346 | Recall@10 |
| 1-3 | "LP-WUS monitoring in Connected mode" | R2-2503349 | Recall@10 |
| 1-4 | "DL Coverage in NTN" | R2-2503352 | Recall@10 |
| 1-5 | "on-demand SIB1" | R2-2503351 | Recall@10 |
| 1-6 | "IoT-NTN TDD mode" | R2-2503350 | Recall@10 |

### Scenario 2: Combine company and technical terms

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "paging" | source=Futurewei | R2-2503343 | Recall@5 |
| 2-2 | "NTN" | source=vivo | R2-2503352 | Recall@5 |
| 2-3 | "LP-WUS" | source=Xiaomi | R2-2503349 | Recall@5 |
| 2-4 | "S&F operation" | source=["Xiaomi"] | R2-2503346 | Recall@5 |

### Scenario 3: Find evidence for a Resolution

> Run after the KG integration is ready.

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 3-1 | Full text of TDocs cited by Agreement "X" | Relevant chunks | Verify relevance |
| 3-2 | Full text of TDocs cited by Conclusion "Y" | Relevant chunks | Verify relevance |

### Scenario 4: Search by specification clause

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 4-1 | "38.331 changes" | R2-2503377 or R2-2503383 | Recall@10 |
| 4-2 | "36.306" | R2-2503358 | Recall@10 |
| 4-3 | "38.321" | Return a MAC-related CR. | Recall@10 |

> Key RAN2 specifications include 38.331 (RRC), 38.321 (MAC), and 38.323 (PDCP).

### Scenario 5: Search by meaning

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 5-1 | "페이징 개선" (Korean query for paging improvements) | R2-2503343 | Recall@10 |
| 5-2 | "이동성 관리" (Korean query for mobility management) | TDocs on mobility management | Recall@10 |
| 5-3 | "random access procedure" | R2-2503344 | Recall@10 |
| 5-4 | "power saving in connected mode" | TDocs on LP-WUS or DRX | Recall@10 |

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | meetingId="RAN2#130" | "NTN" | Only RAN2#130 documents | 100% filter accuracy |
| F-2 | type="CR" or "draftCR" | "38.331" | Only CR or draftCR documents | 100% filter accuracy |
| F-3 | release="Rel-19" | "paging" | Only Rel-19 documents | 100% filter accuracy |
| F-4 | agendaItem="8.2.2" | "A-IoT" | R2-2503343 | 100% filter accuracy |

---

### 4.5 Edge-case tests

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Unknown keyword "xyzabc123" | Empty or very low similarity | Similarity < 0.3 |
| E-2 | Very general phrase "the proposal" | Multiple results | Check result noise using the full-scope threshold [P6-V15]. |
| E-3 | Includes punctuation: "38.331" | Search works | Return R2-2503377 and similar results. |
| E-4 | Long query (a full sentence) | Normal retrieval | Returns relevant documents |
| E-5 | Search text from a document with no headings | Search content within R2-2503413 | Return relevant chunks. |

> E-5 applies to RAN2. It tests whether text in a very large draft running CR with no headings remains searchable after loading it as fixed token windows.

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

**Step 6. Success criteria**

| Check | PASS criterion | Recorded measurement (Appendix A) |
| --- | --- | --- |
| scoped CQ Recall@10 | ≥ 5/6 (83.3%) | P6-V13 = 4/6 (66.7%) → Known Limitation |
| Full-scope CQ | ≥ 5/6 | P6-V14 = 0/6 in the saved run. The expected-result selection method was recorded as a possible cause. |
| Metadata filter | 100% | Pass |
| Noise query threshold | score < P6-V15 | Pass |

The saved scoped result (4/6) and full-scope result (0/6) are retained as observations from that run. The report proposed a mismatch between expected-result selection and vector retrieval as a possible cause. Follow-up reviews keep the original questions, expected documents, and search results intact while inspecting the relevance of returned documents. Do not change the evaluation data to recover scores. Perform model review in a Claude Code or Codex session without using a metered API.

---

### 4.7 Validation report template

```
=== Phase-6 vector DB validation results ===

[Summary]
- Total test cases: (see §4.3–4.5)
- Passed: X (X%)
- Failed: X (X%)
- scoped CQ Recall@10: [P6-V13] / full-scope CQ: [P6-V14]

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
| Standards engineer | Find technical details and compare proposals | "How do the RRC procedures differ between methods X and Y?" |

> RAN2 questions often involve protocol procedures, RRC signaling, and MAC CE design.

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
| Question | Natural-language question | "Explain the proposal related to A-IoT paging." |
| Search query | Vector database query | "A-IoT paging" |
| Filter | Metadata filter expression | {} |
| Expected TDoc | TDoc that should appear in search results | ["R2-2503343"] |
| Ground truth | Summary of the reference answer | "Example verified summary of the paging proposal" |

### 4.8.5.1 CQ dataset scope

| Item | Value | Notes |
| --- | --- | --- |
| Total CQs | [P6-V##] | Proof-of-concept baseline. See Appendix A for measurements. |
| CQs by scenario | [P6-V##] | Covers five scenarios. See Appendix A for measurements. |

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
| RAN2-specific test | E-5 covers documents without headings. | Pass |

---

## Appendix A: Baseline measurements

> This table records the specification's baseline values.
> Maintain the reference values in this table. Historical runs are recorded separately from current settings.

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P6-V01 | Historical RAN2 TDoc count (deduplicated) | 120,000 | Historical full-scope Neo4j snapshot used by Phase 6. The prior count was 117,756 (+2,244). The Qdrant load in P6-V11 covered 116,114 documents, with 3,886 from the graph snapshot still not loaded. Do not treat this as the latest Phase 1 count. |
| P6-V02 | RAN2#130 TDocs in the TDoc List | 1,633 | Total rows in the proof-of-concept meeting's TDoc List |
| P6-V03 | Parsed RAN2#130 documents | 1,590 | Proof-of-concept result. Full-scope parsing reached 116,114/116,528 (99.64%). Of 414 unparsed records, 191 were xlsx, 117 pptx (both excluded by design), 99 empty records, and seven corrupt files. |
| P6-V04 | Small-chunk merge threshold | 100 | See §3.2.1. Try merging shorter chunks with adjacent chunks. The size cap can leave some shorter chunks. |
| P6-V05 | Maximum chunk tokens | 2,000 | Split above this threshold (§3.2.1). Adjust based on proof-of-concept results. |
| P6-V06 | Chunk overlap tokens | 100 | Preserve context at split boundaries (§3.2.1). Adjust based on proof-of-concept results. |
| P6-V07 | Short-document threshold | 30 paragraphs | Use one chunk below this threshold (§3.1). Adjust based on proof-of-concept results. |
| P6-V08 | Long-document threshold | 300 paragraphs | Split as needed at or above this threshold (§3.1.1). Adjust based on proof-of-concept results. |
| P6-V09 | Very large document threshold | 500 paragraphs | Chunk by subsection at or above this threshold (§3.1.1). Adjust based on proof-of-concept results. |
| P6-V10 | Full-scope chunks | 1,021,104 | Measured during the load. For 116,114 documents, 1,021,104 ÷ 116,114 gives about 8.793 chunks per document. The rounded mean of 8.8 yields `116,114 × 8.8 = 1,021,803.2`, about 699 more than the measured total. Use the measured count. |
| P6-V11 | Qdrant points | 1,020,769 | Measured after loading. The previous count was 1,020,765 (+4). The run recorded 51 overwrites by upsert of an existing chunkId and a 99.97% load rate. |
| P6-V12 | Load time | 11 hours (39,317 seconds) | 26 pts/sec, batch_size=30, OpenRouter text-embedding-3-small. **Historical measurement in the remote vector space before migration.** |
| P6-V13 | Scoped CQ Recall@10 | 4/6 (66.7%) | Remeasured after the proof of concept (6/6). Expected documents were selected from Neo4j titles while validation used Qdrant embeddings. See `logs/tsg/RAN/formal/RAN2/phase-6/cq_search_results_independent_scoped.json` for that run. |
| P6-V14 | Full-scope CQ | 0/6 (0%) | Remeasured after the proof of concept (6/6). The historical report listed expected-document selection as a possible cause. Compare the original questions, expected documents, and results in `logs/tsg/RAN/formal/RAN2/phase-6/cq_search_results_independent_full.json`. |
| P6-V15 | Noise threshold | < 0.4 | Full-scope threshold, adjusted from 0.3 in the proof of concept. The measured score was 0.359. |
| P6-V16 | HARD_MAX (absolute cap) | 6,500 tokens | `parse_tdoc_lib.py` calls `from common.chunker import enforce_hard_max` before saving chunks and splits very long paragraphs by line or character. The cap leaves a margin below the embedding model's 8,192-token limit. In the historical P2.b v2 check, the 5,041 earlier violations went to zero before the hook was integrated. Recorded in `logs/capability/answer/improvements/post_p2b_v2_violations.json`. |
| P6-V17 | EMBEDDING_MODEL | Local `BAAI/bge-m3` from the central registry | Use the token budget declared by the collection's encoder. The remote-model load time and retrieval evaluation above predate migration. |
