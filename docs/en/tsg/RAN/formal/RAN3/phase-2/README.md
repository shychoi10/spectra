# RAN3 Phase 2 — Resolution and Moderator Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-2/README.md)

## Overview

This phase extracts decisions (agreements, conclusions, and working assumptions), per-agenda moderator records, tables, and figures from RAN3 final meeting reports and adds them to the Phase 1 knowledge graph.

## Goals

- **Intended users.** Strategy, planning, and intellectual property specialists.
- **Core capabilities.** Analyze meeting outcomes and moderator roles, track technology adoption, and trace company contributions.
- **Competency questions (CQs).** The 22 questions cover resolution lookup (CQ1, eight), TDoc-to-resolution tracing (CQ2, four), company contributions (CQ3, four), moderator roles (CQ4, three), and trend comparison (CQ6, three). Follow-up actions (CQ5) are outside scope.

## Inputs

| Input | Location | Count |
|------|------|-----|
| Final meeting reports (Word) | `ontology/input/tsg/RAN/formal/meetings/RAN3/Final_Report/` | 60 (#91 to #132) |

The initial implementation used 51 reports spanning #91 to #130. The documented later corpus contains 60.

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Write the specification, implement the ten parser modules, parse final reports, and generate JSON-LD | [Parsing guide](step1_parsing.md) |
| Step 2 | Extend the Phase 1 Neo4j database with Resolution, Summary, Table, and Figure nodes | [Neo4j guide](step2_neo4j.md) |
| Step 3 | Verify 22 CQs directly with Cypher | [CQ guide](step3_validation.md) |

## RAN3 design choices

These choices follow the initial survey of RAN3 reports.

- **Moderator records (Summary).** RAN3 reports often identify the moderator's company at each agenda item, for example `(ZTE - moderator)` (1,703 instances in the initial survey). The parser recognizes `(COMPANY - moderator)` and `(moderator - COMPANY)` and supports CQ4 role analysis.
- **SessionNotes and follow-up actions.** The SessionNotes class and CQ5 are outside scope.
- **Tables and figures.** Figure extraction follows the RAN1, RAN2, and RAN4 rule, using captions and shared `docx_figures.report_units` for figures with no caption. It has no minimum size and skips the cover and annexes. All RAN working groups retain and trace figures, tables, and equations where present. Charts are retained as figures because there is no separate chart extractor. The surveyed RAN3 reports had no equations, so the body uses only `content`. See Spec Step 4 §4.3 and the figure notes in [the parsing guide](step1_parsing.md).
- **Round numbers.** RAN3 reports do not divide discussions into rounds, so the schema inputs omit `roundNumber`.
- **TDoc references.** The parser matches six digits after `R3-`.
- **Meeting suffixes.** Filename forms such as `91bis`, `95Bis`, `107bis-e`, and `121-bis` normalize to lowercase `bis`.
- **Reports without heading styles.** The initial survey found no heading styles in the #121-bis report. The fallback in `report_parser.py` finds agenda items by bold text and the `N.N title` pattern when a table of contents is absent. The later copy inspected for this record had 103 heading-style paragraphs.

## Recorded counts

JSON-LD counts come from `ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/`. Neo4j figures come from a read-only query at the time of the recorded run. The recorded moderator links are shown separately.

| Item | Value |
|------|-----|
| Agreement | 2,028 |
| Conclusion | 537 |
| WorkingAssumption | 357 |
| All Resolution nodes | 2,922 |
| Summary (moderator record) | 309 across 23 meetings. Of these, 269 have a moderator company (`moderatedBy`), and 261 linked to a Phase 1 Company in Neo4j (`MODERATED_BY`). |
| Table | 24 across 14 meetings. Thirteen fell within a decision's body and linked through `HAS_TABLE`. |
| Figure | Two, across meetings #93 (`FIG-93-001`) and #126 (`FIG-126-001`), both units without captions. One falls within a decision's body and links through `HAS_FIGURE` (`AGR-126-12.3-001` → `FIG-126-001`). |
| TDocs referenced by resolutions (`references`) | 329 (210 from Agreement, 114 from Conclusion, and five from Working Assumption). The 199 resolutions with references mention 307 distinct TDocs, all of which exist in Phase 1. Neo4j also contains 329 `REFERENCES` edges. |
| Meetings with resolutions | 59 of 60 |
| Cypher CQ validation | 22/22 PASS in the saved `logs/tsg/RAN/formal/RAN3/phase-2/cq_cypher_results.json`. |

Notes on the recorded runs:

- Spec Appendix A, `step1_parsing.md`, and `step2_neo4j.md` were brought into line with the table. The earlier 51-report run produced 1,192 Agreement, 537 Conclusion, 140 Working Assumption, 242 Summary, 36 Table, 211 `MODERATED_BY`, and 7,353 `REFERENCES`.
- The documentation records a rerun of all 60 reports to regenerate JSON-LD. The immediately preceding parse had 2,003 Agreement, 539 Conclusion, 172 Working Assumption, and 10,722 `references`. The revised parser ends a decision body before the next `Decision:` line or subsequent TDoc entry, subject to the exceptions documented at the top of `scripts/tsg/RAN/formal/common/decision_marks.py`. Earlier output attached revision notices and further TDoc entries to the decision text, so the shortened decision bodies yielded fewer extracted `references`.
- The most frequent moderator companies, counted case-insensitively, were ZTE (57), Huawei (49), Ericsson (32), CATT (24), and Nokia (23).

## Known limitations

| Item | Details |
|------|------|
| Meeting with no decision | The #91 report produced no Resolution. |
| Concentration of conclusions | Meetings #94, #97, and #93bis account for 468 of 537 conclusions (87.2%). |
| Moderator company names | JSON-LD retains names as written in the reports. The loader uses declared Phase 1 aliases to normalize company URIs and link them to `Company.id`. Co-moderators link to individual companies. The eight unmatched entries in the recorded query included joint moderators in one cell, abbreviations of at most two characters, abbreviations with no alias, and personal names. Use the loader's `[MODERATED_BY]` summary to verify a new run. |
| Summary without a moderator company | 40 of 309. The parser rejects template text such as `Company Owner` as a company name (`summary_extractor.py`). |

## Neo4j relationships

| Relationship | Direction | Meaning |
|------|------|------|
| `MADE_AT` | Resolution → Meeting | The meeting where the decision was made. |
| `PRESENTED_AT` | Summary → Meeting | The meeting containing the moderator record. |
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | The decision's agenda item. If there is no exact match, looks for a child or parent agenda item from the same meeting. |
| `BELONGS_TO` | Summary → AgendaItem | The moderator record's agenda item. Applies the same matching rule as Resolution. |
| `REFERENCES` | Resolution → Tdoc | A TDoc referenced by the decision. |
| `MODERATED_BY` | Summary → Company | The company that moderated the agenda item. |
| `CONTAINED_IN` | Table or Figure → Meeting | The meeting that contains the table or figure. |
| `HAS_TABLE` | Resolution → Table | A table from the same meeting within the decision's body span. A `Table N` mention alone does not create the link. See the parsing guide's notes. |
| `HAS_FIGURE` | Resolution → Figure | A figure from the same meeting within the decision's body span, using the same positional rule as `HAS_TABLE`. |

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN3/phase-2/
├── README.md                                    # This document
├── step1_parsing.md                             # Step 1 details
├── step2_neo4j.md                               # Step 2 details
├── step3_validation.md                          # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec

scripts/tsg/RAN/formal/RAN3/phase-2/
├── report-parser/                               # Parser (10 modules)
│   ├── 01_parse_all.py
│   ├── models.py
│   ├── report_parser.py
│   ├── toc_parser.py
│   ├── agenda_matcher.py
│   ├── annex.py                                 # Detect annex starts for tables, decisions, and figures
│   ├── decision_extractor.py
│   ├── summary_extractor.py                     # Moderator record extraction (RAN3 only)
│   ├── table_extractor.py
│   └── figure_extractor.py                      # Figure extraction with or without captions
├── neo4j/                                       # Load Neo4j
│   └── 01_load_decisions.py
└── validation/
    └── 01_validate_cq_cypher.py                 # Validate CQs via Cypher

ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/       # Six JSON-LD files including figures.jsonld
ontology/output/tsg/RAN/formal/tables/RAN3/                  # Table HTML
ontology/output/tsg/RAN/formal/figures/RAN3/                 # Figure files (RAN3_{meeting}/FIG-{meeting}-{SEQ}.*)
logs/tsg/RAN/formal/RAN3/phase-2/cq_test_dataset.json         # CQ dataset (22 questions)
logs/tsg/RAN/formal/RAN3/phase-2/cq_cypher_results.json       # CQ Cypher results
```

`logs/tsg/RAN/formal/RAN3/phase-2/cq_test_dataset.dq_tier2_candidates.json` contains candidate data-quality CQs generated by `scripts/common/cq/data-quality/`.

## Run

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-2

# Step-1: Parse reports and generate JSON-LD (use --meetings RAN3#132 for that meeting only)
python3 report-parser/01_parse_all.py

# Step-2: Load Neo4j (RAN3 Neo4j must be running on 7689)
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
