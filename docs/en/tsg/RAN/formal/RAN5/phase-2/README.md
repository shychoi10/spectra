# RAN5 Phase 2 — Resolution Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-2/README.md)

## Overview

This phase extracts conclusions, tables, figures, and per-TDoc discussion text (`discussionText`) from 37 RAN5 final meeting reports and adds them to the Phase 1 knowledge graph.

## Goals

- **Intended users.** Strategy, planning, and intellectual property specialists (Spec §1.3).
- **Core capabilities.** Analyze meeting outcomes, trace contributions to conclusions, and compare company contributions.
- **Competency questions (CQs).** 16 questions cover conclusion lookup (six), TDoc-to-conclusion tracing (four), company contributions (four), and trends (two). The specification excludes CQ4 (no independent role nodes or structured summaries detected), CQ5 (follow-up actions, which rely on annexes), and Agreement and Working Assumption queries, because there are no items of those types in scope.

## Inputs

| Input | Format | Location |
|------|------|------|
| Final meeting reports (Word) | Documents | `ontology/input/tsg/RAN/formal/meetings/RAN5/Final_Report/` (37 files, RAN5 #76–#112) |
| Phase 1 KG | Graph | Meeting, AgendaItem, and Tdoc nodes in RAN5 Neo4j (port 7691) |

- The parser reads meeting numbers from filenames. The 37 meetings form an uninterrupted sequence with no bis entries.
- Agenda numbers and titles come from TOC styles 1–8. When a report has no table of contents, the parser uses Heading paragraphs. Heading 1 is the document title and is excluded. Heading 2–8 correspond to agenda levels 1–7 (Spec §4.6).

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Parse final reports and generate JSON-LD | [Parsing guide](step1_parsing.md) |
| Step 2 | Load Neo4j | [Neo4j guide](step2_neo4j.md) |
| Step 3 | Verify 16 CQs with Cypher | [CQ guide](step3_validation.md) |

## RAN5 design choices

- **Conclusion is the only decision class.** The specification treats Agreement as effectively absent and Working Assumption as absent (Spec §6.4). In `decision_extractor.py`, their markers help determine where a Conclusion ends without generating separate nodes.
- **Conclusion IDs.** `CON-{meeting number}-{agenda number}-{sequence}`, for example `CON-77-6.5.6.5-001`. The sequence follows order within the agenda. If parsing adds or removes a conclusion, later IDs can change which conclusion they identify. The loader tags edges on each run and removes ones not created again (`reclaim_stale_edges`). It also deletes Conclusion and Table nodes absent from the new JSON-LD.
- **TDoc addressed by a conclusion (`ABOUT_TDOC`).** The parser finds the nearest preceding TDoc heading beginning with `R5-NNNNNN`. For each TDoc, the reports place the heading before Type/Source, Abstract/Discussion, `Conclusion:`, and `Decision:`. If the backward scan first reaches a section heading or the prior TDoc's `Decision:` field, `_subject_tdoc` finds no target. Each Conclusion can link to at most one existing Phase 1 TDoc (Spec Step 7 §4.1).
- **TDoc references inside a conclusion (`REFERENCES`).** The parser extracts `R5-NNNNNN` IDs from the body and links only to TDocs present in Phase 1 (Spec §4.1). Many conclusions contain only a short outcome, so CQs that connect conclusions to TDocs traverse both relationships with `[:ABOUT_TDOC|REFERENCES]`. See the CQ guide's notes.
- **Consensus and unresolved markers.** `hasConsensus` is false if the body indicates no consensus, such as `no consensus`, `did not reach consensus`, or `lack of consensus`. `FFS` and `TBD` set `hasFFS` and `hasTBD`, respectively.
- **Discussion text (`discussionText`).** A paragraph starting with a TDoc ID begins its discussion. The parser reads to the next heading or TDoc marker or decision marker, skips Type, Source, and For lines, and retains text longer than 50 characters. If a TDoc occurs in several meetings, it retains the longest text. This is a property on the existing Phase 1 Tdoc node rather than a new node.
- **Tables.** The parser ignores tables from the first annex block onward (`annex.block_annex_start`). It retains a table when one of the three preceding paragraphs contains a `Table N` caption. Otherwise, `table_extractor.py` requires all of the following to recognize a technical table.
  - At least four rows, two columns, and five cells.
  - At least one number.
  - Fewer TDoc IDs than half the number of rows.
  - Fewer than three matches of timetable or agenda words, such as a weekday, SWG, or Chairman.
  - First cells are not all TDoc header fields such as `Agenda Item:`, `Source:`, `Title:`, and `Document for:` (`_is_tdoc_header`).
- **Figures.** RAN5 uses the same rule as RAN1, RAN2, and RAN4 to retain and trace figures, tables, and equations where they exist. `figure_extractor.py` uses captions and shared `docx_figures.report_units` to detect uncaptained figure units, with no minimum size, inside the body and outside the cover and annexes. Charts are retained as figures because there is no dedicated chart extractor. The corpus has no equations to model here. See Spec Step 4 §4.3 and the figure notes in [the parsing guide](step1_parsing.md).

  Table content is stored in HTML. The graph retains the table ID, caption, number, and file path.
- **Agenda matching (`RESOLUTION_BELONGS_TO`).** The loader searches for an exact agenda number in the same meeting, then for a child (for example, `6.5.1` for `6.5`), then for a parent (`6.5` for `6.5.1`). If none exists, it creates an AgendaItem. The edge's `matchType` records the matching method.

## Recorded counts

Use these historical parse and load measurements to check that the inputs, parsed output, and graph are from the same run. See `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/` and `parsed_reports/RAN5/_summary_report.json` for parse outputs.

| Item | Value |
|------|-----|
| Final reports | 37. All had an agenda number and none failed to parse. |
| Conclusion | 87 from 27 meetings, with the highest counts in #81 (nine), #78 (eight), and #80 (six). |
| Conclusion agenda links | All 87 have a Phase 1 AgendaItem with the same meeting and number. |
| TDocs addressed by conclusions | All 87 conclusions address one TDoc each. They cover 86 distinct TDocs, because R5-200241 has two conclusions. |
| TDoc references inside conclusions | Four conclusions reference one TDoc each. Two reference the same TDoc that they address (`CON-78-5.4.1.2.1-001` → R5-181652 and `CON-79-6.3.15.19-001` → R5-183243). |
| `hasConsensus = false` | One case (`hasFFS` is true once and `hasTBD` is never true). |
| Table | Zero. The 52 tables in the prior output were annex attendee lists, work-item lists, and schedules. The revised parser excludes annex tables and filters out the first #111 table as a TDoc header table. |
| Figure | Zero. All figure units after the cover occurred at or after the first annex block, leaving no Figure nodes or `HAS_FIGURE` edges (Spec Appendix A [P2-V07]). |
| `discussionText` | 11,726 distinct TDocs after merging 11,729 per-meeting records. Length ranges from 51 to 11,462 characters. Extraction stops at the `Decision:` field, so no saved text contains that line. |
| CQ Cypher validation | 16/16 PASS (`cq_cypher_results.json`) against Neo4j reloaded from these outputs. |

Notes on the recorded runs:

- The reloaded RAN5 Neo4j database (port 7691) had 87 Conclusion nodes, 87 `MADE_AT` edges, 87 `RESOLUTION_BELONGS_TO` edges (all exact), 87 `ABOUT_TDOC` edges, four `REFERENCES` edges, zero Table nodes, and 11,720 `discussionText` properties. The loader clears discussion text from TDocs outside the latest result. This cleared 34,227 older texts (see the Neo4j guide's notes). Repeating this run removed no obsolete edges, orphan agenda items, or discussion text.
- The earlier parse had 91 conclusions, 360 references, and 45,994 discussion texts across 45,990 distinct TDocs. The current parser stops at decision markers such as `Decision:`. In the earlier parse, later TDoc entries and `Decision:` lines leaked into the conclusion body, so correcting the body also reduced the extracted reference count. Seven IDs appear only in the old output and three only in the later output.
- Spec Appendix A reports the later counts of 87 Conclusion, zero Table, four `REFERENCES`, 87 `ABOUT_TDOC`, and 11,720 `discussionText` properties.

## Verification criteria and input matching

| Item | Details |
|------|------|
| CQ2-3 accepts zero rows | This query looks for comeback decisions. The dataset's `note` allows zero rows based on observed conclusion and TDoc text. Query errors and common guards are still evaluated independently. |
| Six discussion records did not match Phase 1 TDocs | The load record shows six TDoc IDs that `MATCH` could not find in the Phase 1 graph. Compare equivalent inputs and the same Phase 1 build scope when rerunning. |

## Neo4j relationships

| Relationship or property | Direction | How it is created |
|------|------|------|
| `MADE_AT` | Conclusion → Meeting | Matches `canonicalMeetingNumber` with `-e` removed. Does not create a Meeting node. |
| `RESOLUTION_BELONGS_TO` | Conclusion → AgendaItem | Tries exact, then child, then parent, and creates an item if none exists. |
| `ABOUT_TDOC` | Conclusion → Tdoc | Uses the nearest TDoc heading above the Conclusion marker. |
| `REFERENCES` | Conclusion → Tdoc | Uses the TDoc IDs inside the Conclusion body. |
| `CONTAINED_IN` | Table or Figure → Meeting | The meeting containing the table or figure. |
| `HAS_TABLE` | Conclusion → Table | A table from the same meeting within the body span. A `Table N` mention alone does not create a link. See the parsing guide's notes. |
| `HAS_FIGURE` | Conclusion → Figure | A figure from the same meeting within the body span, using the same positional rule as `HAS_TABLE`. |
| `discussionText` | Tdoc property | Follows the discussion-text rule above. |

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN5/phase-2/
├── README.md                                    # This document
├── step1_parsing.md                             # Step 1 details
├── step2_neo4j.md                               # Step 2 details
├── step3_validation.md                          # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec

scripts/tsg/RAN/formal/RAN5/phase-2/
├── report-parser/
│   ├── 01_parse_all.py                          # Entrypoint for parsing and JSON-LD generation
│   ├── models.py                                # Parser output data types
│   ├── report_parser.py                         # Split a document into agenda sections
│   ├── toc_parser.py                            # Read agenda numbers and titles from the TOC
│   ├── agenda_matcher.py                        # Match headings by number, title, prefix, or approximate text
│   ├── annex.py                                 # Detect annex starts for tables, decisions, and figures
│   ├── decision_extractor.py                    # Extract conclusions and discussion text
│   ├── table_extractor.py                       # Select tables and save them as HTML
│   └── figure_extractor.py                      # Extract figures with or without captions
├── neo4j/
│   └── 01_load_decisions.py                     # Load Neo4j
└── validation/
    └── 01_validate_cq_cypher.py                 # Validate CQs via Cypher

ontology/output/tsg/RAN/formal/parsed_reports/RAN5/      # 37 per-meeting parsing results plus _summary_report.json
ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/   # Four JSON-LD files (conclusions, discussion text, tables, figures)
ontology/output/tsg/RAN/formal/tables/RAN5/              # Table HTML (zero in the recorded run, grouped by meeting)
ontology/output/tsg/RAN/formal/figures/RAN5/             # Figure files (RAN5_{meeting}/FIG-{meeting}-{SEQ}.*)
logs/tsg/RAN/formal/RAN5/phase-2/cq_test_dataset.json     # CQ dataset (16 questions)
logs/tsg/RAN/formal/RAN5/phase-2/cq_cypher_results.json   # CQ Cypher results
```

## Run

```bash
# Step-1: Parse and generate JSON-LD (--meetings reparses the selected meetings, then regenerates all JSON-LD)
python3 scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py

# Step-2: Load Neo4j (RAN5 Neo4j on port 7691)
python3 scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py

# Step-3: Validate CQs
python3 scripts/tsg/RAN/formal/RAN5/phase-2/validation/01_validate_cq_cypher.py
```

## Related documents

- [Step 1 — Report parsing and JSON-LD generation](step1_parsing.md)
- [Step 2 — Neo4j loading](step2_neo4j.md)
- [Step 3 — CQ validation](step3_validation.md)
- [Phase 2 specification](design-spec/tdoc_ontology_specs(Final_report).md)

### Other phases

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
