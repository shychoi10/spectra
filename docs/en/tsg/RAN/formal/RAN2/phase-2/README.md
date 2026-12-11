# RAN2 Phase 2 — Resolution Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-2/README.md)

## Overview

This phase extracts resolutions (agreements, conclusions, and working assumptions) and tables from RAN2 final meeting reports and adds them to the Phase 1 knowledge graph.

## Goals

- **Intended users.** Strategy, planning, and intellectual property specialists.
- **Core capabilities.** Analyze meeting outcomes, track technology adoption, and trace company contributions.
- **Competency questions (CQs).** Four of six design groups are used: CQ1 for resolution lookup, CQ2 for TDoc-to-resolution tracing, CQ3 for company contributions, and CQ6 for trend comparison. CQ4 (roles) and CQ5 (follow-up actions) are outside this implementation. The implementation validation suite expands these groups into 25 questions (Spec Appendix A.2).

## Inputs

| Input | Location | Count |
|------|------|-----|
| Final meeting reports (Word) | `ontology/input/tsg/RAN/formal/meetings/RAN2/Final_Report/` | 61 |

The initial implementation used 58 reports. The documented later corpus contains 61 reports spanning meetings #93 to #134.

## Steps

| Step | Work performed | Detailed guide |
|------|------|------|
| Step 1 | Write the specification (14 checks and 12 corrections), implement the seven parser modules, and verify against the specification | [Parsing guide](step1_parsing.md) |
| Step 2 | Add resolutions and tables to the Phase 1 Neo4j database | [Neo4j guide](step2_neo4j.md) |
| Step 3 | Verify 25 CQs directly with Cypher | [CQ guide](step3_validation.md) |

Step 3 previously explored using an LLM to translate natural-language questions into Cypher (Text2Cypher). Its runner and outputs are absent from the repository, so it is not a source of verification evidence. See `step3_validation.md` for the remaining record.

## RAN2 design choices

These choices follow the initial survey of the RAN2 meeting reports.

- **Roles.** The survey found one Moderator entry, no FL Summary entries, and no Session Notes. The model omits the Summary and SessionNotes classes and CQ4 role analysis.
- **Follow-up actions.** CQ5 is outside scope and the parser excludes annexes outside the body.
- **Charts, figures, equations, and tables.** The survey found no charts. The parser stores 71 Figure instances found across 19 of the 61 meetings. Equations are stored in Table `equations` and Resolution `contentWithEquations`, rather than separate classes. Each report contains 14–33 tables.
- **Body fields.** Search uses `content`, which marks equations as `[EQUATION]`. Only the three resolutions with equations (AGR-109bis-e-6.2.3-003, WA-95-UNKNOWN-001, and WA-95bis-UNKNOWN-002) have `contentWithEquations`. RAN1 follows the same rule.

## Recorded counts

These counts come from the JSON-LD output under `ontology/output/tsg/RAN/formal/instances/phase-2/RAN2/` at the time of the recorded build.

| Item | Value |
|------|-----|
| Agreement | 5,026 |
| Conclusion | 23 |
| WorkingAssumption | 322 |
| All Resolution nodes | 5,371 |
| Table | 57. Excludes tables in out-of-scope annexes and treats breakout-session annexes as body content. Two tables contain in-cell mathematics, with 18 `equations` total. |
| Figure | 71 across 19 meetings. Six were extracted by caption and 65 by document structure. |
| TDocs referenced by resolutions (`references`) | 1,024 (1,008 from Agreement, four from Conclusion, and 12 from Working Assumption). The 508 resolutions with references mention 988 distinct TDocs. R2-1801646 was absent from Phase 1, so Neo4j created 1,023 `REFERENCES` edges. |
| Resolutions without a recognized agenda number (`resolutionBelongsTo` is `UNKNOWN`) | 15 (#95bis: five, #95: four, #94: three, #96: two, #93bis: one). All are decisions from unnumbered summary sections in breakout-session annexes. `decision_extractor.py` (`_get_agenda_for_index`) inherits the agenda of the immediately preceding section. `agenda_matcher.inherit_unnumbered` assigns the earlier number only when the surrounding numbers stay within one agenda item. The section order in `parsed_reports/RAN2` shows these summaries occur before a lower number (for example, 18 before 8.3 and 8.6.3 before 7.14) or without a following number, so they remain `UNKNOWN`. The loader creates their nodes without `RESOLUTION_BELONGS_TO` edges. |
| Meetings with resolutions | 61 |
| Cypher CQ validation | 25/25 PASS (`logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json`), measured against the database loaded from this JSON-LD. |

Notes on the recorded runs:

- Spec Appendices A.1 and A.2, `step1_parsing.md`, and `step2_neo4j.md` use the same counts as the table. The earlier 58-report run produced 3,413 Agreement, 171 Conclusion, 189 Working Assumption, and 138 Table nodes. The current `report-parser/annex.py` skips out-of-scope annexes and treats breakout-session annexes as body content.
- The saved CQ results record 25/25 PASS.
- When this account was first documented, all 61 reports were re-parsed to regenerate JSON-LD. The immediately preceding parse produced 3,578 Agreement, 201 Conclusion, 199 Working Assumption, 13,556 `references`, and 28 resolutions with no recognized agenda. The new marker and end-of-body rules are explained at the top of `scripts/tsg/RAN/formal/common/decision_marks.py`. A decision ends before the next `Decision:` line or the next TDoc entry. Because `references` extracts TDoc IDs from the body, the number fell when trailing TDoc entries stopped being included.
- A later run added the annex rule and reloaded RAN2 Neo4j, producing the table's figures of 5,371 resolutions, 57 tables, 15 unassigned resolutions, and 61 meetings with resolutions. Most excluded conclusions recorded email discussions in Annex F (post-meeting follow-up); see the parsing guide's notes. A later reload expanded Figure parsing to cover all figure units in the body with no size threshold, increasing the count from 14 to 71.
- CQ2-4 and CQ2-5 returned zero rows after reload. Both depended on the prior behavior of appending a subsequent TDoc entry to a decision. The two examples were revised with an explanation in `step3_validation.md`.

## Known limitations

| Item | Details |
|------|------|
| Conclusion markers | Eleven of the 23 conclusions came from #109bis-e. The remaining 12 came from ten meetings (#95, #106, #107, #109-e, #116bis-e, #121, #124, #125bis, #130, and #131bis), at one or two each. Early meetings (#93 through #95bis) usually record conclusions from email discussions in Annex F, which the annex rule excludes (Spec P2-V02). |
| Decisions repeated in summary sections | Many of the 15 unassigned decisions restate a decision already found in the main report. For AGR-95-UNKNOWN-001, 55 of 66 lines also occur in other body decisions from the same meeting. AGR-95bis-UNKNOWN-002 duplicates all 83 lines of AGR-95-UNKNOWN-001 from the preceding meeting. The parser keeps every paragraph marked as a decision in its source. |
| Unmarked `=>` outcome lines | An outcome may appear as an agreement in a meeting summary even though the main body marks it only with `=>`. This pattern is outside the RAN2 decision markers in `decision_marks.py`. Meeting #96 block 6335 is an example. |

## Neo4j relationships

| Relationship | Direction | Meaning |
|------|------|------|
| `MADE_AT` | Resolution → Meeting | The meeting where the decision was made. Matches JSON-LD `madeAt` exactly to Phase 1 `Meeting.id` and creates no new Meeting node. No decision in the recorded graph was linked to more than one meeting, with 5,371 `MADE_AT` edges for 5,371 resolutions. |
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | The agenda item for the decision. |
| `REFERENCES` | Resolution → Tdoc | A TDoc referenced by the decision. |
| `HAS_TABLE` | Resolution → Table | A table from the same meeting whose blocks fall inside the decision's body. A `Table N` mention alone does not create the link. See the notes in `step1_parsing.md`. |
| `HAS_FIGURE` | Resolution → Figure | A figure linked by the same rule as `HAS_TABLE`. Fifteen figures are linked to seven decisions across five meetings. The other 56 figures are outside decision body spans. |
| `CONTAINED_IN` | Table or Figure → Meeting | The meeting that contains the material (57 tables, 71 figures). |

## Documentation and script locations

```
docs/tsg/RAN/formal/RAN2/phase-2/
├── README.md                                    # This document
├── step1_parsing.md                             # Step 1 details
├── step2_neo4j.md                               # Step 2 details
├── step3_validation.md                          # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec

scripts/tsg/RAN/formal/RAN2/phase-2/
├── report-parser/                               # Report parser
│   ├── 01_parse_all.py
│   ├── models.py
│   ├── report_parser.py
│   ├── toc_parser.py
│   ├── agenda_matcher.py
│   ├── decision_extractor.py
│   ├── equation_converter.py                    # Convert body and table-cell OMML to LaTeX
│   ├── table_extractor.py
│   ├── figure_extractor.py
│   └── annex.py
├── neo4j/                                       # Load Neo4j
│   └── 01_load_decisions.py
└── validation/
    └── 01_validate_cq_cypher.py                 # Validate CQs via Cypher

ontology/output/tsg/RAN/formal/instances/phase-2/RAN2/       # Five JSON-LD files
logs/tsg/RAN/formal/RAN2/phase-2/cq_test_dataset.json         # CQ dataset
logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json       # CQ Cypher results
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
