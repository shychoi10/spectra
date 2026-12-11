# RAN4 Phase 2 — Resolution Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-2/README.md)

## Overview

This phase extracts resolutions (agreements, conclusions, and working assumptions), tables, figures, and charts from RAN4 final meeting reports and adds them to the Phase 1 knowledge graph. For decisions containing equations, it stores a separate form of the body text with LaTeX.

## Goals

- **Intended users.** Strategy, planning, and intellectual property specialists.
- **Core capabilities.** Analyze meeting outcomes, track technology adoption, and trace company contributions.
- **Competency questions (CQs).** 18 questions cover resolution lookup (CQ1, eight), TDoc-to-resolution tracing (CQ2, four), company contributions (CQ3, four), and trends (CQ6, two). Moderator role analysis (CQ4) and moderator trends (CQ6-3) are outside the model. The specification also excludes follow-up actions (CQ5).

## Inputs

| Input | Location | Count |
|------|------|-----|
| Final meeting reports (Word) | `ontology/input/tsg/RAN/formal/meetings/RAN4/Final_Report/` | 61 (#78 to #119). The parser reads all 61. See the [parsing guide](step1_parsing.md) for why #99-e is included. |

- **Meeting suffixes.** File names use uppercase `Bis` for eight even-numbered meetings between #78 and #92 and lowercase `bis` for eleven meetings between #94bis-e and #118bis. Both are normalized to lowercase `bis` to match Phase 1.
- **Cover for a later meeting.** The approval TDocs for #99-e, #100-e, and #101-e (R4-2111700, R4-2116999, and R4-2200001) use the next meeting on the cover, while the body records the meeting named in the filename. The parser reads these three documents and finds 46, 168, and 174 decisions, respectively. The #99-e input formerly held the next meeting's Annex A contributions list and was skipped as empty. Report selection now excludes annex documents. See `get_all_reports` in `01_parse_all.py`.

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Write the specification, implement the eleven parser modules, parse reports, and generate JSON-LD | [Parsing guide](step1_parsing.md) |
| Step 2 | Add Resolution, Table, Figure, and Chart nodes to the Phase 1 Neo4j database | [Neo4j guide](step2_neo4j.md) |
| Step 3 | Verify 18 CQs directly with Cypher | [CQ guide](step3_validation.md) |

## RAN4 design choices

- **Moderator records.** RAN4 reports use no `(company - moderator)` lines beside agenda titles, so there are no separate Summary or SessionNotes classes. Reports from #94-e identify moderator-authored email discussion and topic summaries by company, and 24 reports from #104-e onward have a moderator summary and conclusions section for each agenda item. The Phase 1 graph treats the summary documents as ordinary TDocs and links them to their submitting companies. Of 4,223 TDocs with titles beginning with the email discussion or topic summary prefixes, 127 have no submitting company. Phase 2 keeps these documents in the Phase 1 structure.
- **Figures, charts, and equations.** The parser extracts images with `Figure X:` captions and uncaptained body figure units identified by `docx_figures.report_units`, including DrawingML, VML, and non-equation OLE objects of any size. It skips the cover before `cover_end` and content from the first annex onward. It extracts Word chart objects (`c:chart`). Pandoc converts OMML to LaTeX for `contentWithEquations`; the search field `content` retains `[EQUATION]` placeholders.
- **Round numbers.** The parser omits `roundNumber`.
- **TDoc references.** The parser recognizes seven digits after `R4-`.
- **Table-of-contents and heading styles.** The table of contents uses `toc 1` through `toc 7` or `TOC 1` through `TOC 3`. A body line in one of these styles opens a section at the corresponding Heading N level if it begins with an agenda number. Lines inside TOC fields or blocks, or ending in page numbers, do not open body sections (Spec §4.7). The parser uses style names rather than IDs. Sixteen reports have a style named `toc N` with a `Contents1`–`Contents6` or numeric ID. The name provides N. Paragraphs styled `R4_Topic`, `FP`, or `TH` remain body text. See `toc_parser.py` and `report_parser.py`.
- **Agenda matching.** When a decision's agenda number has no exact match in Phase 1, the loader looks for a child agenda item, then for a parent, at the same meeting.

## Recorded counts

The prior review compared JSON-LD in `ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/` with RAN4 Neo4j on port 7690. Differences are explained below. The documentation review did not query the services again.

| Item | JSON-LD on disk | Neo4j |
|------|-----|-----|
| Agreement | 4,361 | 4,361 |
| Conclusion | 98 (`hasConsensus` true for 86, false for 12) | 98 (86 true, 12 false) |
| WorkingAssumption | 4 | 4 |
| All Resolution nodes | 4,463 across 49 meetings | 4,463 across 49 meetings |
| Table | 1,487 (856 without captions) | 1,487 |
| Figure | 403 across 35 meetings (six with captions) | 403 |
| Chart | 16 across 14 meetings (13 with titles and three labeled `Chart N` by order) | 16 |
| TDocs referenced by resolutions (`references` and `REFERENCES`) | 140 pairs across 108 decisions and 136 TDocs | 139 edges across 107 decisions and 135 TDocs. R4-1801202 was missing from Phase 1 and could not link. |
| Decisions with equations (`contentWithEquations`) | 33 | 33 |
| Table-cell equations (Table `equations`) | 60 equations across 15 tables and eight meetings | 60 equations across 15 tables in `Table.equations` |
| Decisions with FFS or TBD markers | 587 with `hasFFS`; 45 with `hasTBD` | 587 and 45 |
| Agenda links | Every decision has an agenda number | All 4,463 linked: 4,249 exact, 172 child, 42 parent, and no new agenda nodes |
| Equation tags in reports | 618 (540 `m:oMath`, 78 `m:oMathPara`) across 25 reports | — |
| CQ Cypher validation | — | 18/18 PASS (`logs/tsg/RAN/formal/RAN4/phase-2/cq_cypher_results.json`) |

The largest recorded decision counts on disk are #108bis (309), #107 (307), #97-e (233), #102-e (231), and #104-e (193).

The parser ends the body at the end of the decision paragraph. `scripts/tsg/RAN/formal/common/decision_marks.py` defines decision markers and body boundaries. Later `Decision:` lines and TDoc lists are not part of the body. As references are extracted from `R4-` IDs in the decision text, only 108 of 4,463 decisions have references. In Neo4j, 86 decisions reference one TDoc, 12 reference two, seven reference three, and two reference four.

The equation-tag count was computed against `word/document.xml` within the report packages.

```bash
python3 -c "
import zipfile, glob, re
n = 0
for f in glob.glob('ontology/input/tsg/RAN/formal/meetings/RAN4/Final_Report/*.docx'):
    x = zipfile.ZipFile(f).read('word/document.xml').decode('utf-8', 'ignore')
    n += len(re.findall(r'<m:oMath[ >]', x)) + len(re.findall(r'<m:oMathPara[ >]', x))
print(n)"
```

Notes on the recorded runs:

- Spec Appendix A reflects the 61-report run shown above. The first 55-report parse yielded 1,905 Agreement, 77 Conclusion, 3 WorkingAssumption, 1,388 Table, 1,985 total Resolution, and 8,111 `REFERENCES`. The previous count of 580 equation tags represented 19 meetings through #96. The later set yielded 618 tags across 25 reports.
- The saved CQs were run against Neo4j loaded from this JSON-LD. Twelve of 18 only require one result row. CQ2-2 and CQ6-2 criteria changed when the parser confined the body to the decision paragraph; see [CQ validation](step3_validation.md).
- All 4,463 decisions linked to Phase 1 agenda items: 4,249 exact matches, 172 child matches, and 42 parent matches. None needed the loader to create an agenda item through `backfill_agenda_items_and_rematch` (`matchType: backfill`).

## Known limitations

| Item | Details |
|------|------|
| Meetings without a resolution | Twelve of the 61 reports produced no Resolution (#106, #108, #110, #113, #114, #114bis, #115, #116bis, #117, #118, #118bis, #119). Their per-TDoc `Decision:` lines do not serve as resolution paragraphs. The parser looks for `Agreement`, `Conclusion`, or `Working assumption` paragraphs instead. One candidate in #114 was not selected. |
| Meetings with few decisions | Counts on disk are one in #116, two in #112bis, five in #98bis-e, and six in #94-e. |
| Annex tables | The specification excludes annexes from Phase 2. `annex.py` detects the first paragraph beginning with `Annex X` whose style is a heading or has an outline level, and skips its subsequent tables, figures, and charts. The JSON-LD and Neo4j each record 1,487 tables. |
| Chart content | Twelve of the 16 charts show pre-meeting contributions by area (#108bis–#116), one shows CR distribution (#108), and two count CRs by release (#109 and #110). The one technical chart is CHT-102-e-001 in #102-e, documenting PC3 allocation size and fallback MPR. |
| Equation conversion | Without pandoc, `equation_converter.py` raises an exception and `01_parse_all.py` reports the affected report as `status: error`. |

## Neo4j relationships

| Relationship | Direction | Meaning |
|------|------|------|
| `MADE_AT` | Resolution → Meeting | The meeting where the decision was made. |
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | The decision's agenda item. If the exact number is absent, looks for a child or parent agenda item from the same meeting. |
| `REFERENCES` | Resolution → Tdoc | A TDoc referenced by the decision. |
| `HAS_TABLE` | Resolution → Table | A table from the same meeting within the decision's body span. A `Table N` or `Figure N` mention alone does not create a link. See the parsing guide's notes. |
| `HAS_FIGURE` | Resolution → Figure | A figure linked by the same rule as `HAS_TABLE` (73 edges, 63 figures, 24 decisions). |
| `HAS_CHART` | Resolution → Chart | A chart linked by the same rule. No chart fell within a decision's body span in the recorded run. |
| `CONTAINED_IN` | Table, Figure, or Chart → Meeting | The meeting that contains the item. |

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN4/phase-2/
├── README.md                                    # This document
├── step1_parsing.md                             # Step 1 details
├── step2_neo4j.md                               # Step 2 details
├── step3_validation.md                          # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec (1,401 lines)

scripts/tsg/RAN/formal/RAN4/phase-2/
├── report-parser/                               # Parser (11 modules)
│   ├── 01_parse_all.py
│   ├── models.py
│   ├── report_parser.py
│   ├── toc_parser.py
│   ├── agenda_matcher.py
│   ├── annex.py                                 # Find the first annex block
│   ├── decision_extractor.py
│   ├── table_extractor.py
│   ├── figure_extractor.py                      # Extract figures
│   ├── chart_extractor.py                       # Extract charts
│   └── equation_converter.py                    # Convert equations to LaTeX with pandoc
├── neo4j/                                       # Load Neo4j
│   └── 01_load_decisions.py
└── validation/
    └── 01_validate_cq_cypher.py                 # Validate CQs via Cypher

scripts/tsg/RAN/formal/common/decision_marks.py  # Shared decision paragraph rules

ontology/output/tsg/RAN/formal/parsed_reports/RAN4/          # 61 per-meeting parsing results plus _summary_report.json
ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/       # Six JSON-LD files
ontology/output/tsg/RAN/formal/tables/RAN4/                  # Table HTML
ontology/output/tsg/RAN/formal/figures/RAN4/                 # Figure files
ontology/output/tsg/RAN/formal/charts/RAN4/                  # Chart XML
logs/tsg/RAN/formal/RAN4/phase-2/cq_test_dataset.json         # CQ dataset (18 questions)
logs/tsg/RAN/formal/RAN4/phase-2/cq_cypher_results.json       # CQ Cypher results
```

## Run

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-2

# Step-1: Parse reports and generate JSON-LD (use --meetings RAN4#119 for that meeting only)
#         Install pandoc to convert equations
python3 report-parser/01_parse_all.py

# Step-2: Load Neo4j (RAN4 Neo4j must be running on 7690)
python3 neo4j/01_load_decisions.py

# Step-3: Validate CQs
python3 validation/01_validate_cq_cypher.py
```

## Related documents

- [Step 1 — Report parsing](step1_parsing.md)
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
