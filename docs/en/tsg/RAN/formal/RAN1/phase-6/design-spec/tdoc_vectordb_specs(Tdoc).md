# Phase 6: Build the TDoc vector database

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md)

The text, context, and equation examples use placeholders or synthetic values to illustrate field structure. Each user generates the source inputs and parsed outputs on their own PC. Historical totals apply to the scope stated in their section.

## Interface for parsing and enriching a single TDoc

The existing parsing and enrichment CLIs 03 through 07 use `--tdoc` to select the exact TDoc number in one meeting.
For 03, pass one real meeting folder with `--meetings`. For 04 through 07, pass the meeting ID of the parsed output with `--meeting`.
The tools stop if the WG or TDoc number differs or a selection input is missing. Script 03 retains the document ownership check within the meeting.
Outputs and ownership records for documents outside the selection remain unchanged.

`--limit` limits the number of documents processed. `--resume` and script 07's `--force` keep their existing rules for determining completion.
A valid document without figures completes step 04 with nothing to process. Scripts 04 through 07 first check the selected document's `chunks.json`.
For examples and when to rerun after the original changes, see
[the single-document selection guide](../step1_parsing.md#parse-and-enhance-one-tdoc).

## **Step 0: Background**

> This document preserves the Phase 6 design and proof-of-concept observations. Follow the [Phase 6 README](../README.md) and [Step 3 validation guide](../step3_validation.md) for the current execution and validation contracts. The figures in Appendix A apply to the proof-of-concept scope.

### 0.1 Motivation

| Phase | Stored data | Search |
| --- | --- | --- |
| Phase 1 | TDoc metadata | Structured information such as title, company, and meeting |
| Phase 2 | Resolution content | Agreements and reference relationships |
| **Phase 6** | **Original TDoc text** | **Semantic search of document bodies** |

### 0.2 What this phase adds

| Search before Phase 6 | Phase 6 design goal |
| --- | --- |
| Search by TDoc title | Search the TDoc body |
| Search Resolution content | Search detailed content in original TDocs |
| Keyword matching | Semantic search, including similar meanings |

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
| Intended users | Standards engineers and technical reviewers |
| Existing assets | Neo4j (TDoc metadata and Resolutions) |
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
| **Design scope** | **All TDocs from RAN1#84 through #122b** |
| **Proof-of-concept scope** | **RAN1#120, used to test feasibility** |

---

### 1.2 Search scenarios

### Scenario 1: Search by technical keywords

| Example question | Expected result |
| --- | --- |
| "Show proposals about MIMO beamforming." | Return TDocs that discuss MIMO beamforming in the body. |
| "Technical proposals about CSI feedback" | Return TDocs with detailed information on CSI feedback. |

### Scenario 2: Search by company and technology

| Example question | Expected result |
| --- | --- |
| "Beam management proposals from Samsung" | Search Samsung's TDocs for beam management text. |
| "HARQ proposals from Qualcomm" | Search Qualcomm's TDocs for HARQ text. |

### Scenario 3: Find evidence for a Resolution

| Example question | Expected result |
| --- | --- |
| "What were the details of the proposal behind this Agreement?" | Follow the Resolution to its referenced TDoc and return the original content |
| "Proposals behind this Conclusion" | Trace the Resolution to cited TDocs and retrieve their full text |

### Scenario 4: Search by specification clause

| Example question | Expected result |
| --- | --- |
| "Proposals related to 38.214 §5.2" | Search the bodies of TDocs mentioning that clause. |
| "Proposals related to changes in TS 38.211" | Search CR and proposal text for that TS. |

### Scenario 5: Semantic search for related terms

| Example question | Expected result |
| --- | --- |
| Search "빔 관리" (beam management) | Include TDocs using related terms such as "beam management" or "beam tracking". |
| Search "전력 제어" (power control) | Include TDocs using related terms such as "power control" or "TPC". |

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
| Footnotes | Part of the technical description |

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
| PPTX files | Different format from DOCX |
| Structured CR form metadata | Category, Release and Work item code are stored in the KG |
| Track Changes markup | Extract the final text |

---

### 1.4 KG integration patterns

| Pattern | Description | Example |
| --- | --- | --- |
| Vector to KG | Look up metadata after a semantic search. | Search for MIMO, retrieve TDocs, then look up company, status, and other attributes. |
| KG to vector | Use a metadata filter before semantic search. | Search Samsung's TDocs for MIMO. |
| KG to Vector to KG | Follow a Resolution to cited TDocs and search full text | Agreement, cited TDocs, then body text |

---

## Step 2: Data sources

---

### 2.1 Source documents

### Full scope

| Item | Details |
| --- | --- |
| Meetings | RAN1#84–#122b (Phase 1 scope at the time of this design) |
| Total TDocs | [P1-V01] (Phase 1 reference) |
| Document format | DOCX |

### Proof-of-concept scope

| Item | Details |
| --- | --- |
| Meeting | RAN1#120 (Athens, Greece, February 17–21, 2025) |
| Total TDocs | [P6-V01] rows in Excel |
| Parsed documents | [P6-V02] DOCX documents |
| Reason for selection | A recent meeting covering several document types when the proof of concept was designed. |

> See Appendix A for the difference between the registered [P6-V01] and parsed [P6-V02] counts.
>

---

### 2.2 TDoc document structure

### Shared structure

| Section | Description | Search |
| --- | --- | --- |
| Cover page | TDoc number, meeting, Source and Title | ❌ (available in the KG) |
| Table of contents | Section index in long documents | ❌ |
| Introduction | Background and WID references | Included |
| Discussion or analysis | Technical analysis and simulation results | Yes |
| Proposal/Observation | Summary of proposed changes | ✅ |
| Conclusion | Conclusions | Included |
| References | Bibliography | ❌ |

---

### 2.3 Characteristics by document type
| Type | Characteristics | Notes |
| --- | --- | --- |
| discussion | Technical proposals and simulations | Many tables and figures, variable length, and the most common type |
| LS in | Incoming coordination request from another WG | Short (one or two pages) |
| CR | Proposed specification change | CR form and Text Proposal |
| LS out | Outgoing coordination request to another WG | Short (one or two pages) |
| other | Highlights and similar content | Many PPTX files, which are excluded |
| draftCR | Draft CR | CR form and Text Proposal |
| report | Final Minutes Report | Very large. Requires special handling. |

> The parser chooses how to process the body with `classify_document_type()`, which can differ from the original Type in Excel. Appendix A records total and parsed document counts for the proof of concept.
>

---

### 2.4 Document length distribution
| Type | Threshold | Examples |
| --- | --- | --- |
| Short | Fewer than [P6-V06] paragraphs | LS or short discussion (minority) |
| Ordinary | [P6-V06] to [P6-V07] paragraphs | Typical discussion documents (majority) |
| Long | [P6-V07] to [P6-V08] paragraphs | AI/ML or MIMO proposals (minority) |
| Very large | At least [P6-V08] paragraphs | Extensive proposals or Final Minutes Reports (some documents) |

> This table shows the design criteria by document length. See Appendix A for the proof-of-concept counts.

---

### 2.5 Handling special elements

| Element | Observed in | Vector database | Stored for rendering |
| --- | --- | --- | --- |
| Table | R1-2500033, R1-2500311 | Extract text and keep the caption. | Original HTML representation |
| Figure | R1-2500033, R1-2500060 | Extract only the caption for search. | Original image file |
| Equation | R1-2605158, R1-2601752 | Insert linear notation in place for OMML and equation objects. Exclude deleted equations. | Convert to LaTeX (`equations.json`). |
| Agreement or proposal box | R1-2500142, R1-2500151 | Extract the text because it is useful for retrieval. | — |
| Track Changes | R1-2500199 | Extract the final reading of the text. | — |
| CR form | R1-2500199 | Extract only technical explanations from the form. See below. | — |
| HTML table | R1-2500101 | Strip tags for text search. | Keep the original HTML representation. |

### 2.5.1 Table types

| Type | Style | Size | Purpose | Handling |
| --- | --- | --- | --- | --- |
| Agreement box | Table Grid | 1x1 | Emphasize a proposal or agreement | Extract text, which is valuable for retrieval |
| Data table | Normal Table | N×M | For example, simulation results | Save HTML and extract text. |

### 2.5.2 CR form layout

CR and draftCR documents start with form tables, followed by the change text (Text Proposal):

| Position | Content | Detection | Handling |
| --- | --- | --- | --- |
| Table 1 | Cover Sheet | First cell contains "CR-Form" or "CHANGE REQUEST". | Exclude as metadata. |
| Table 2 | Proposed change affects | First nonempty cell is a form field label. | Exclude as metadata. |
| Table 3 | Title, Source to WG, Category, Release, Reason for change, and other fields | First nonempty cell is a form field label. | Extract the three technical explanation fields as a `CR-Form` section. The KG holds the remaining fields. |
| After the form | Text Proposal | May contain Track Changes. | Extract. |

**First form table.** Among the first three top-level tables, use the first whose first cell contains "CR-Form" or "CHANGE REQUEST". If a CR follows discussion material, the second or third table may start the form. Do not use the meeting header "3GPP TSG-RAN WG1" as a CR keyword because it also appears in the first table of non-CR documents.

**Check of start-table selection.** In the 119,437-document staging snapshot, treating the meeting header as a keyword would have classified 11,049 documents as CRs. Of those, 10,833 included actual form keywords in Table 1 and 24 included them in Tables 2–3. The match in the other 192 cases came only from the meeting header, and those documents were not CRs.

**Form boundary.** Include up to two more consecutive tables if their first nonempty cells contain form labels such as Proposed change affects, Title, Source to WG/TSG, Work item code, Date, Category, Release, Reason for change, Summary of change, Consequences if …, Clauses affected, Other specs, Other comments, or This CR …. A form can span one, two, or three tables. Always discarding three would remove body tables from short forms. Normalize spaces between words when matching because LibreOffice conversions can omit them, as in 'Proposed changeaffects:'.

**Check of form boundaries.** Of 400 sampled CRs (seed 211), 390 had three form tables, two had two, and eight had one.

**Cover table.** If no text precedes the first table and its first cell is a meeting header without a form keyword, treat that table as part of the cover and omit it (§1.3).

**Technical explanation fields.** Find Reason for change, Summary of change, and Consequences if not approved in the form tables, including forms nested within an outer table. Use the right-hand cells as values and emit `field: value` lines. If the next row has an empty label cell and the preceding cell is also empty, append its trailing text to the previous value. This handles values placed on a following row and omitted copies of a field label. A row with different text in the label cell ends the value. A vertically merged repetition of the same label does not. Omit empty values and keep the first populated occurrence of each label. Match alphabetic text only because older forms, such as CR-Form-v9.6, can mix help symbols and line breaks into a label.

**Check of technical fields.** The 400-document sample contained 1,179 label rows in top-level tables, excluding nested ones. Of these, 1,172 held a value in the same row and seven were empty. None continued on the next row or repeated the same populated label in a document.

**Section order.** Build the CR sections in the following order.

| Section | Contents |
| --- | --- |
| Text before form | If a form follows a discussion, keep the remaining text after removing cover lines and references, splitting by heading. Text before the first heading is `Preamble`. |
| `Tables` | Tables before the form, excluding the cover table |
| `CR-Form` | Technical explanation fields |
| `Text Proposal` | Paragraphs and table text after the form, excluding tables of contents and empty paragraphs. Keep a specification's References section when it is part of the proposed change. |

If Text Proposal is empty, read the form table again and put its text in that section. Draft CRs can put the form and all proposed changes in the same table, so excluding the form entirely would discard the body. Omit the separate `CR-Form` section in that case because the technical fields are already included.

Illustrative field structure for `CR-Form`:

```
Reason for change: <illustrative reason>
Summary of change: <illustrative summary>
Consequences if not approved: <illustrative consequence>
```

In the 400-document sample, 398 produced a `CR-Form` section: 394 with all three fields, four with two. One of the remaining documents had no values and the other used the fallback that rereads the form. The median section length was 682 characters and the maximum was 5,834. These sections accounted for 5.7% of all section text. All other sections were unchanged across the sample.

---

### 2.6 Sample documents

| File | Type | Characteristics |
| --- | --- | --- |
| R1-2500033 | discussion | Tables, figures, and equations |
| R1-2500050 | discussion | AI/ML beam management and several proposals |
| R1-2500060 | discussion | Very long, with a table of contents |
| R1-2500101 | discussion | Many HTML tables |
| R1-2500151 | discussion | Long document |
| R1-2500311 | discussion | Short, mainly tables |
| R1-2500005 | LS in | Short document |
| R1-2500142 | LS out | Agreement box |
| R1-2500199 | draftCR | CR form, equations, and Track Changes |
| R1-2501501 | CR | Text Proposal only |

---

## Step 3: Storage structure

---

### 3.1 Chunk units

| Document type | Chunk unit | Description | Observed examples |
| --- | --- | --- | --- |
| discussion (short) | Whole document | No section structure. Use one chunk. | Fewer than [P6-V06] paragraphs |
| discussion (ordinary or long) | Section | Introduction, Discussion, Proposal, and similar headings | R1-2500050, R1-2500311 |
| discussion (very large) | Subsection | 2.1, 2.2, 3.1, and similar numbered subsections | R1-2500060, R1-2500151 |
| CR or draftCR | CR-Form explanations and Text Proposal | Extract only the technical explanations from the form as `CR-Form` and retain the body after the form (§2.5.2). | R1-2501501, R1-2500199 |
| LS in or LS out | Whole document | Short, typically one or two pages | R1-2500005, R1-2500142 |
| report | Section or exclude | Very large documents need special handling. | R1-2500003 |

### 3.1.1 Document-length thresholds

| Band | Threshold | Chunk plan |
| --- | --- | --- |
| Short | Fewer than [P6-V06] paragraphs | Whole document as one chunk |
| Ordinary | [P6-V06] to [P6-V07] paragraphs | Section |
| Long | [P6-V07] to [P6-V08] paragraphs | Section, with further splitting when needed |
| Very large | At least [P6-V08] paragraphs | Subsection |

> Adjust these thresholds in light of proof-of-concept results.
>

---

### 3.2 Chunk boundaries

| Boundary | Description |
| --- | --- |
| Primary | Section heading, such as 1. Introduction or 2. Discussion |
| Secondary | Subsection heading such as 2.1 or 2.2 for long and very large documents |

> Section heading detection tests the following rules in order and uses the first match.
> 1. A paragraph style named `Heading N` indicates level N. Use the style name instead of styleId because localized Word versions may use IDs such as `30` or `Titre3`.
> 2. A style declaring an outline level (`w:outlineLvl` 0–8) is a heading at level value+1. If it does not declare a level, use the value inherited through `w:basedOn`. Ignore direct paragraph formatting. This catches custom and localized headings such as `RAN4 H1`, `3GPP H2`, `H3_Proposal` and `标题一`. The document styles `Title` and `Subtitle` are cover text and are excluded.
> 3. If styles do not identify a heading, look for a numbered line. It must have a number, one or more spaces or one tab, then text. A space before a tab (`2. \tThe …`) is an indented list. Two tabs (`30.04.2024\t\t…`) indicate a change history entry. Do not accept these, paragraphs with 3GPP list styles `B1`–`B5`, or contents entries ending in a page number. Otherwise the number of components sets the heading level, subject to the exceptions below.
>    - General: If the first token contains no letters, treat it as part of an equation, as in the `*` of `1.96 * UC.`. A token containing letters can start with punctuation, as in `(Void)` or `[Reserved]`. A sign (`−`, `–`, `+`, `±`, or `-`) followed immediately by a number identifies a value or an equation rather than a heading.
>    - Multilevel numbers (`2.1`, `5.2.2`): A specification number (two digits, a dot, and three digits) is not a heading. After a space separator, reject a unit such as in `0.5 dB …` or `0.5 Mbps …` (see `_UNIT_WORDS`), or a lowercase-only token. For compound units, split at `/` and remove leading digits from the second unit, as for `MHz` in `dBm/3MHz`. Tab-separated headings can start with a lowercase token, as in `5.2\tvoid`.
>    - Single-level numbers (`2.`, `15`): Before a space, require a trailing period, so `2 Tx in CC2 …` is a value. Before a tab, require no trailing period, so `15\tChannel access procedures for LAA` is a heading and `1.\tThe UE …` a list item. An adjacent nonempty paragraph with an unstyled single-level number indicates a list. A trailing period indicates a sentence. More than 10 words (`_ONE_LEVEL_MAX_WORDS`) indicates a list item or proposal sentence.
>
> The 10-word threshold came from 800 sampled documents. Of 2,727 top-level styled headings (`Heading 1` or outline level 0), 2,683 (98.4%) had 10 words or fewer after the number. Unstyled numbered lines with more than 10 words were list items or proposals, such as the 19–27 word lines in R1-2311188. An independent 800-document sample compared the current rule with the earlier one, which accepted any space-separated number and treated single-level tab-separated numbers as lists. Among unstyled lines outside contents, references, and covers, the new rule rejects 307 previously accepted single-level lines with spaces (277 without a period, 16 next to lists, five ending in a period, six beyond 10 words, and three without letters in the first token) and nine space-separated multilevel lines (six unit expressions, two specification numbers, and one lowercase token). It recognizes 19 previously rejected single-level headings with tabs.
>
> No rule treats a paragraph in `toc N` or `Contents N` style as a heading (see §1.3). A few styles that declare outline levels, such as `Contact` (contact details) and `Separation` (`< Unchanged sections omitted >`), do not mark section headings by intent but are still recognized by the parser.

### 3.2.1 Chunk limits

| Item | Value | Notes |
| --- | --- | --- |
| Minimum chunk size | [P6-V03] tokens | Merge shorter chunks into the previous chunk. |
| Maximum chunk size | [P6-V04] tokens | Split above the limit. |
| Overlap | [P6-V05] tokens | Preserve context across splits. |

> Adjust these values in light of proof-of-concept results.
>

> The design allows exceptions in at most 1% of cases where merging or splitting is not possible, as with the final section of a document. The current data integrity check enforces the token range in [Step 3](../step3_validation.md), independently of this design allowance.
>

---

### 3.3 Metadata schema

Metadata attached to every chunk:

| Field | Type | Description | Example | Use | Phase-1 KG field |
| --- | --- | --- | --- | --- | --- |
| chunkId | String | Unique chunk ID | "R1-2500033-003" | Lookup or update | — |
| tdocNumber | String | TDoc number (KG join key) | "R1-2500033" | Link to KG | Tdoc.tdocNumber |
| meetingId | String | Meeting ID from the parsed document directory | "RAN1#120" | Filtering | Can differ from `Meeting.canonicalMeetingNumber` (see below). |
| source | Array | Submitting organizations, potentially more than one | ["Example Systems", "Demo Networks"] | Filtering | `Company.name` (via submittedBy) |
| type | String | Document type from the KG when available, with parser classification as a fallback | "discussion" | Filtering | Tdoc.type (see below) |
| release | String | Target release | "Rel-19" | Filter | `Release.name` (via targetRelease) |
| agendaItem | String | Agenda item number | "9.4.1" | Filtering | AgendaItem.agendaNumber via belongsTo |
| title | String | TDoc title | "Example Ambient IoT proposal" | Result display | Tdoc.title |
| sectionTitle | String | Section title | "2. Example discussion" | Reference | - |
| chunkIndex | Integer | Chunk order | 3 | Reference | - |

**Meeting ID storage.** `02_load_qdrant.load_chunks_from_directory` preserves `meeting_dir.name` from the parsed output path `vectordb/parsed/tdocs/{WG}/{directory}`. This preserves the TDoc List spelling, so it can differ from `Meeting.canonicalMeetingNumber`.

**Document type precedence.** Load the 3GPP TDoc List type recorded in `metadata.type` by `01_enrich_metadata.py`, such as 'discussion', 'other', 'draftCR', 'LS out', 'CR', and 'LS in'. The parser's top-level `type` in `chunks.json` ('CR', 'draftCR', 'LS_in', 'LS_out', 'report', or 'discussion') tells you which chunking routine was used. A pCR without a CR form uses 'discussion'. Fall back to that parser type only when the TDoc is absent from the KG and `metadata.type` is empty.

> Look up metadata in Neo4j by tdocNumber and attach it to each chunk.
>
>
> Generate chunkId as `{tdocNumber}-{chunkIndex:03d}`.
>

---

### 3.4 KG join key

| Vector DB | Join key | Neo4j (KG) |
| --- | --- | --- |
| Chunk metadata | tdocNumber | TDoc node |

```text
[Vector DB chunk]                    [Neo4j KG]
tdocNumber: "R1-2500033" ──────→ (Tdoc {tdocNumber: "R1-2500033"})
meetingId: "RAN1#120"                        │
source: ["Example Systems"]                  ├── :SUBMITTED_BY → (Company)
type: "discussion"                           ├── :PRESENTED_AT → (Meeting)
release: "Rel-19"                            ├── :TARGET_RELEASE → (Release)
agendaItem: "9.4.1"                          ├── :BELONGS_TO → (AgendaItem)
title: "Example Ambient IoT proposal"        └── :REFERENCED_BY → (Resolution)
```

---

### 3.5 Stored chunk example

Illustrative chunk layout based on R1-2500050. The headings, organization, and title below are examples.

| chunkIndex | sectionTitle | Content summary |
| --- | --- | --- |
| 1 | Introduction | Work item description background and introduction to AI/ML beam management |
| 2 | AI/ML beam management support | Technical analysis |
| 3 | Performance monitoring example | Proposal 1 |
| 4 | Model inference example | Proposal 2~4 |
| 5 | Data collection example | Proposal 5~6 |
| 6 | Assistance information example | Proposal 7 |
| 7 | RRC parameter example | Proposal 8 |
| 8 | References | Bibliography, excluded from search |

This example combines common document metadata with each chunk's `sectionTitle` and `chunkIndex`. The References row shows where the bibliography appears. It does not become a chunk.

```json
{
  "tdocNumber": "R1-2500050",
  "meetingId": "RAN1#120",
  "source": ["Example Systems"],
  "type": "discussion",
  "release": "Rel-19",
  "agendaItem": "9.1.1",
  "title": "Example beam management proposal",
  "sectionTitle": "Model inference example",
  "chunkIndex": 4
}
```

---

### 3.6 Data retained for rendering

Retain original elements for UI rendering separately from the vector index.

**Purpose:** Render figures, tables and equations without opening the original TDoc file.

**Storage layout:** Organize chunk JSON, figure and table metadata and media, and equation lists by meeting ID and TDoc number. The table below lists the individual files.

**Per-file contents:**

| File | Contents |
| --- | --- |
| `chunks.json` | Chunk text by section and metadata |
| `figures/index.json` | Figure IDs, captions and file paths |
| `tables/index.json` | Table IDs, captions, file paths and embedded equations |
| `equations.json` | OMML and equation objects, locations, linearized text and LaTeX for OMML |

**Figure index.json structure:**

Any `<integer>` in the illustrative figure and equation structures stands for an integer at runtime. Follow the types given in the field list.

```text
{
  "tdocNumber": "R1-2500033",
  "meetingId": "RAN1#120",
  "figures": [
    {
      "figureId": "FIG-R1-2500033-001",
      "figureNumber": "Figure 1",
      "caption": "<caption generated from the local source document>",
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

**Sample table index.json:**

```json
{
  "tdocNumber": "R1-2500033",
  "tables": [
    {
      "tableId": "TBL-R1-2500033-001",
      "tableNumber": "Table 1",
      "caption": "<caption generated from the local source document>",
      "filePath": "tables/html/table_001.html",
      "equations": ["$P_{tx} = 23 dBm$"],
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

> Unlike figures/index.json, this file has no top-level `meetingId`. Infer it from the directory hierarchy.
>

**equations.json structure:**

```text
{
  "tdocNumber": "R1-2500033",
  "meetingId": "RAN1#120",
  "equations": [
    {
      "equationId": "EQ-R1-2500033-001",
      "index": 1,
      "mathml": "<math><m:oMath>...</m:oMath></math>",
      "latex": "$P_{rx} = P_{tx} - PL$",
      "context": "<context generated from the local source document>",
      "paragraph_index": 12,
      "source": "omml",
      "text": "<linear notation from OMML>"
    },
    {
      "equationId": "EQ-R1-2500033-002",
      "index": 2,
      "mathml": "",
      "latex": "",
      "context": "...",
      "paragraph_index": 15,
      "source": "ole",
      "text": "<linear text read from the equation object>"
    }
  ],
  "enhanced": true,
  "total_count": 2,
  "omml_count": 1,
  "ole_count": 1,
  "with_latex": 1
}

```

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

> Legacy files that were not enriched can omit the top-level `enhanced`, `meetingId`, `total_count`, and `with_latex` fields. Individual equations can omit `mathml` or `paragraph_index`. Readers accept those omissions. Newly parsed outputs must follow the current schema above.
>

### 3.6.1 Pair figures with captions

See the [shared contract](../../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-figure-captions) for the summary and expected results on synthetic layouts. Run the [caption-matching regression tests](../../../../../../../../scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py) to verify the implementation.

---

### 3.7 Validation results

| Validation item | Checked on | Status |
| --- | --- | --- |
| discussion (short) | R1-2500050, R1-2500311 | Pass |
| discussion (long) | R1-2500060, R1-2500151, R1-2500101 | Pass |
| CR | R1-2501501 | ✅ |
| draftCR | R1-2500199 | ✅ |
| LS in | R1-2500005 | ✅ |
| LS out | R1-2500142 | ✅ |
| Metadata fields | Checked against the TDoc List workbook | Pass |
| KG join key | Matches the Phase-1 specification | ✅ |

### 3.8 Design decisions

### 3.8.1 Include equations in chunk text

| Item | Details |
| --- | --- |
| **Decision** | Convert OMML and equation objects to linear notation in place within the chunk text (`docx_text.chunk_text`). Exclude deleted equations in Track Changes `w:del`. |
| **Evidence** | Excluding an equation can remove identifiers found only in that equation. In two RAN1 meetings (TSGR1_124b and TSGR1_125), we measured 3,320 ZIP-format documents selected by the parser. 1,770 contained equations. Of 93,776 nondeleted equations (90,165 OMML and 3,611 equation objects), 58,121 had identifiers with subscripts or superscripts. In 44,150, at least one identifier did not occur outside the equations in the document body, tables, footnotes, or endnotes. Of 27,292 such identifiers counted per document, 21,996 appeared only in equations. R1-2605158 contained 1,571 equations, and 355 of its 423 identifiers appeared only in equations. Omitting equations would prevent searches for these identifiers from finding the chunks with definitions or calculations. |
| **Measurement** | A non-equation match was counted if the identifier appeared as a substring of whitespace-stripped text, or as identical linear notation. This broad rule makes the count of equation-only identifiers conservative. |
| **Rendering** | Store LaTeX separately in `equations.json` for rendering. Linear notation remains in the chunk text. |

### 3.8.2 Exclude PPTX files

| Item | Details |
| --- | --- |
| **Decision** | Exclude PPTX from Phase 6. |
| **Reason** | These formats require different parsing from DOCX and account for only some documents of type other (§2.3). |
| **Trade-off** | Some documents may be missing from retrieval, including Highlights and Reports. |
| **Alternative** | Add a PPTX parser in a future extension. |

### 3.8.3 Select chunk units

| Item | Details |
| --- | --- |
| **Decision** | Use sections or subsections instead of fixed token windows. |
| **Reason** | TDocs with unambiguous section structure retain meaningful units. |
| **Trade-off** | Chunk sizes may be uneven. |

### 3.8.4 Handle reports

| Item | Details |
| --- | --- |
| **Decision** | Chunk Final Minutes Reports by section. Allow exclusion when needed. |
| **Reason** | Large reports cover entire meetings and can add unrelated search matches. |
| **Trade-off** | Exclusion prevents retrieving the broader meeting context. |
| **Alternative** | Split and process by agenda item. |

### 3.8.5 Handle short documents

| Item | Details |
| --- | --- |
| **Decision** | Store a short document as one chunk. |
| **Rationale** | Section structure is absent or unclear and splitting can lose context. |
| **Trade-off** | Chunk sizes vary. |

### 3.8.6 Technical explanation fields of a CR form

| Item | Details |
| --- | --- |
| **Decision** | Put only Reason for change, Summary of change, and Consequences if not approved from the CR form in a `CR-Form` section before Text Proposal. Omit other fields, such as Title, Category, Release, and Work item code (§2.5.2). |
| **Reason** | §1.3 includes these three fields because they describe the motivation and changes in natural language. This helps users ask why a change was made, which is hard to tell from the Text Proposal alone. Neo4j already stores the other metadata. |
| **Trade-off** | Total section text grew 5.7% in the 400-document sample, so the number of chunks may increase. |
| **Alternative** | Storing the three fields only in metadata would leave them inaccessible to semantic search. |

## Step 4: Validation

---

### 4.1 Validation objectives

| Item | Description |
| --- | --- |
| Goal | Verify that the search scenarios defined in Step 1 work on actual inputs. |
| Method | Define tests and success criteria for each scenario. |

---

### 4.2 Original design success criteria

| Metric | Definition | Notes |
| --- | --- | --- |
| Precision@5 | Share of the top five retrieved documents that are relevant | Proof-of-concept criterion |
| CQ hit rate (originally labeled Recall@K) | Fraction of CQs with at least one expected TDoc in the top K | K comes from the relevant design test table or the CQ input. |
| Metadata accuracy | Correct metadata on returned chunks | Required |

> The original design counted a hit for a CQ if at least one expected TDoc appeared in the top K, then measured the fraction of CQs that hit. The original test tables below use Recall@K with that meaning.
>
> The current `04_validate_search.py` reports `recall_at_k` as the fraction of each question's expected TDocs found. Finding all expected documents yields PASS. A partial result yields PASS for `topic_search` and `comparison`, and PARTIAL for the other types. An empty expected list and zero results count as PASS only when `expect_empty=true` is explicit. Without that flag, an empty expected list defers the decision as UNVERIFIED_LABELS, as does `label_review_required`. See [Step 3](../step3_validation.md) for CLI status and procedures.
>

---

### 4.3 Original design test cases

This section and §4.4–§4.5 describe example design scenarios. The 13 CQs in Appendix A form a separate dataset from a recorded run, and their scenario numbers and distribution follow that dataset. Use the actual CQ input to determine which questions and expected answers to validate now.

### Scenario 1: Search by technical keyword

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 1-1 | "OOK modulation" | R1-2500033 | Recall@10 |
| 1-2 | "AI/ML beam management" | R1-2500050 | Recall@10 |
| 1-3 | "positioning accuracy enhancement" | R1-2500060 | Recall@10 |
| 1-4 | "CSI compression" | R1-2500151 | Recall@10 |
| 1-5 | "LP-WUS receiver" | R1-2500311 | Recall@10 |
| 1-6 | "UE feature MIMO" | R1-2500101 | Recall@10 |

### Scenario 2: Combine company and technical terms

| # | Test question | Filter | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| 2-1 | "positioning" | source=Ericsson | R1-2500060 | Recall@5 |
| 2-2 | "MIMO" | source=Huawei | R1-2500101 | Recall@5 |
| 2-3 | "beam management" | source=Futurewei | R1-2500050 | Recall@5 |
| 2-4 | "MIMO" | source=["Huawei", "HiSilicon"] | R1-2500101 | Recall@5 (multiple submitters) |

### Scenario 3: Find evidence for a Resolution

> Run after the KG integration is ready.
>

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 3-1 | Full text of TDocs cited by Agreement "X" | Relevant chunks | Verify relevance |
| 3-2 | Full text of TDocs cited by Conclusion "Y" | Relevant chunks | Verify relevance |

### Scenario 4: Search by specification clause

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 4-1 | "TS 38.211 changes" | R1-2500199 | Recall@10 |
| 4-2 | "38.214" | Any of R1-2500060, R1-2500101, or R1-2500151 | Recall@10 |
| 4-3 | "38.212" | R1-2500199 | Recall@10 |

### Scenario 5: Search by meaning

| # | Test question | Expected result | Success criterion |
| --- | --- | --- | --- |
| 5-1 | "빔 관리" (Korean for beam management) | R1-2500050 | Recall@10 |
| 5-2 | "전력 절감 수신기" (Korean for power-saving receiver) | R1-2500311 | Recall@10 |
| 5-3 | "wake up signal" | R1-2500311 | Recall@10 |
| 5-4 | "machine learning positioning" | R1-2500060 | Recall@10 |

---

### 4.4 Metadata filter tests

| # | Filter | Keyword | Expected result | Success criterion |
| --- | --- | --- | --- | --- |
| F-1 | meetingId="RAN1#120" | "MIMO" | Only documents from RAN1#120 | 100% filter accuracy |
| F-2 | type="CR" or "draftCR" | "BWP" | R1-2501501, R1-2500199 | 100% filter accuracy |
| F-3 | release="Rel-19" | "beam" | Only Rel-19 documents | 100% filter accuracy |
| F-4 | agendaItem="9.1.1" | "AI/ML" | R1-2500050 | 100% filter accuracy |

---

### 4.5 Edge-case tests

| # | Test | Expected result | Success criterion |
| --- | --- | --- | --- |
| E-1 | Unknown keyword "xyzabc123" | Empty or very low similarity | Similarity < 0.3 |
| E-2 | Generic phrase "the proposal" | Multiple documents | Check retrieval noise |
| E-3 | Query with punctuation: "38.211" | Normal search | R1-2500199 returned |
| E-4 | Long query (a full sentence) | Normal retrieval | Returns relevant documents |

---

### 4.6 Validation process

```text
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
- Validate edge cases.
│
▼
[6] Assess results and write the report
```

---

### 4.7 Validation report template

=== Phase-6 vector DB validation results ===

[Summary]

- Total test cases: (see §4.3–4.5)
- Passed: X (X%)
- Failed: X (X%)

[Metrics]

| Metric | Observed | Status |
| --- | --- | --- |
| Precision@5 | ?% | ? |
| CQ hit rate (labeled Recall@K in the original design) | ?% | ? |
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
| Strategy or planning team | Track technology trends and compare organizations | "What technology did Company A propose?" |
| Technical review team | Check the original proposal and gather evidence | "How exactly is technology X implemented?" |
| Standards engineer | Find technical details and compare proposals. | "How do methods X and Y differ?" |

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
>

### 4.8.5 Test case structure

Include the following fields in each test case.

| Item | Description | Example |
| --- | --- | --- |
| ID | Unique test case identifier | VDB-CQ-001 |
| User role | Role of the questioner | Standards engineer |
| Scenario | Mapping to §1.2 | Scenario 1: technical keyword search |
| Question | Natural-language question | "Explain the proposal for AI/ML-based beam management." |
| Search query | Vector search query | "AI/ML beam management" |
| Filter | Metadata filter expression | {} |
| Expected TDoc | TDoc that should appear in search results | ["R1-2500050"] |
| Ground Truth | Answer summary | "Example verified summary of the beam management proposal" |

### 4.8.5.1 CQ dataset scope

| Item | Value | Notes |
| --- | --- | --- |
| Total CQs | [P6-V09] | Proof-of-concept baseline. See Appendix A for the recorded count. |
| CQs by scenario | [P6-V10] | Covers five scenarios. See Appendix A for the measurements. |

> A full-scope build can add CQs.
>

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
| Success criteria | Defines Precision@5 and the original CQ hit rate. | Pass |
| Multiple organizations | Covered by Scenario 2-4 | ✅ |
| Scenario 3 dependency | Test follows KG integration | ✅ |
| Metadata filtering | Covered in its own section | ✅ |
| Edge cases | Covered in a dedicated section | Pass |
| Validation process | Defined step by step | ✅ |
| Report format | Includes per-metric and per-scenario results | ✅ |
| LLM answer validation | Defines criteria and process | ✅ |

---

## Appendix A: Baseline measurements

> This table records design thresholds and historical proof-of-concept observations. Compare any threshold change with the implementation and validation. Record new observations with their run inputs, outputs, and measurement scope.
>

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P6-V01 | RAN1#120 TDocs listed in Excel | 1,674 | Total rows in the proof-of-concept meeting's TDoc List |
| P6-V02 | Parsed RAN1#120 documents | 1,622 | Of 52 fewer than registered, 17 had no FTP file, 16 no extension, four a non-DOCX extension, 14 parser errors, and one a classification change. |
| P6-V03 | Minimum chunk tokens | 100 | See §3.2.1. Merge shorter chunks with the previous one. Adjust after the proof of concept if needed. |
| P6-V04 | Maximum chunk tokens | 2,000 | See §3.2.1. Split above the threshold. Adjust after the proof of concept if needed. |
| P6-V05 | Chunk overlap tokens | 100 | See §3.2.1. Preserve context across splits. Adjust after the proof of concept if needed. |
| P6-V06 | Short-document threshold | 30 paragraphs | See §3.1. Below the threshold, make one chunk. Adjust after the proof of concept if needed. |
| P6-V07 | Long-document threshold | 300 paragraphs | See §3.1.1. Split as needed at or above the threshold. Adjust after the proof of concept if needed. |
| P6-V08 | Very-large-document threshold | 500 paragraphs | See §3.1.1. Split by subsection at or above the threshold. Adjust after the proof of concept if needed. |
| P6-V09 | Total CQ dataset size | 13 | Count from `logs/tsg/RAN/formal/RAN1/phase-6/cq_test_dataset.json` for the proof of concept. Includes five scenarios. |
| P6-V10 | CQs by scenario | {1: 4, 2: 3, 3: 2, 4: 2, 5: 2} | 1: technical keyword (4). 2: company (3). 3: KG integration (2). 4: comparison (2). 5: chronology (2). |
