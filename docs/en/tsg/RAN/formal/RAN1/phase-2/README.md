# RAN1 Phase 2: Resolution ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-2/README.md)

## Overview

Extract three kinds of information from RAN1 final meeting reports and add them to the Phase 1 knowledge graph.

- Resolutions, including agreements, conclusions, and working assumptions.
- Summary and SessionNotes documents from moderators or chairs, and their companies.
- Figures, tables, and charts attached to resolution text.

The parser converts inline Word equations (OMML) to LaTeX. Meeting agreements and TDoc references help trace the standards process. To determine whether a resolution was incorporated, check the relevant specification text and subsequent CRs together.

## Goals

- **Users:** Strategy and planning and IP and patent staff (specification §1.3). The CQ dataset also incorporates questions from standards engineers.
- **Core tasks:** Analyze meeting outcomes, trace technology adoption, measure contributions by company, and identify companies that led discussions as moderators or ad-hoc chairs.
- **Competency questions (CQs):** Of six CQ areas in the design, the implementation leaves out CQ5 (follow-up actions), which requires report annexes. The dataset's 34 items cover resolution lookups (7), TDoc–resolution tracing (5), contributions by company (6), technology leadership (3), and technology trends (13).

## Inputs

These input counts, output counts, and CQ results describe an earlier build and verification run. Check current corpus coverage against the actual inputs and outputs of your run.

| Input | Path | Coverage |
|------|------|-----|
| Final meeting reports in Word | `ontology/input/tsg/RAN/formal/meetings/RAN1/Final_Report/` | 61 reports, #84 through #124bis |
| Phase 1 knowledge graph | RAN1 Neo4j | TDoc, Meeting, Company, and AgendaItem nodes to connect to resolutions and documents |

## Stages

| Stage | Role | Details |
|------|------|------|
| Step 1 | Parse reports to extract resolutions, role documents, figures, tables, charts, and equations, then generate JSON-LD | [step1_parsing.md](step1_parsing.md) |
| Step 2 | Load resolutions, role documents, figures, tables, and charts into the Phase 1 Neo4j database | [step2_neo4j.md](step2_neo4j.md) |
| Step 3 | Verify all 34 CQs directly in Cypher | [step3_validation.md](step3_validation.md) |

Step 3 previously included an LLM route that generated Cypher from natural-language questions (Text2Cypher) and a route that drafted an LLM answer report. Their runners are no longer in the repository, so the current workflow does not use these routes as verification evidence. See `step3_validation.md` for the retained record.

## RAN1 design decisions

- **Use Tdoc subclasses for role documents.** Summary (FL Summary and Moderator Summary) and SessionNotes each have their own TDoc number. They inherit Tdoc properties and add `moderatedBy` and `chairedBy` relationships (specification Step 4 §4.2).
- **Load metadata for figures, tables, and charts.** The graph stores IDs, captions, and file paths. Figure PNGs, table HTML, and chart XML are stored separately. Table equations are included in the graph (specification Step 1 §3.2).
- **Treat equations as part of the resolution text.** Insert them as LaTeX strings rather than giving them a separate class.
- **Parse the body of the report, excluding annexes.** A `Decision:` label in the body is not a technical agreement, conclusion, or working assumption. Read a `Decision:` paragraph about disposition of an individual TDoc as a document disposition event. See the [disposition contract](../../../../build/standards/decision_disposition_contract.md#document-specific-decisions-and-annex-tables). The RAN1 chair is a standing role and is not modeled as a role document.

## Resolution text fields

A resolution can have two text fields. `contentWithEquations` exists only when the resolution contains equations.

| Use | Field | Reason |
|------|------|------|
| Search conditions (`WHERE`) | `content` | Replace equations with `[EQUATION]` so equation syntax does not affect text matching |
| Answer or display (`RETURN`) | `COALESCE(contentWithEquations, content)` | Use text with LaTeX when available, otherwise use the base text |

```cypher
// Section 8 example: search content, return contentWithEquations, and fall back to content
MATCH (r:Agreement)
WHERE r.content CONTAINS 'processing time'
RETURN r.resolutionId, COALESCE(r.contentWithEquations, r.content)
```

## Recorded counts

These counts were taken from the JSON-LD output under `ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/` and the RAN1 Neo4j database loaded from it in a previous validation run.

| Item | Value |
|------|-----|
| Agreement | 22,094 |
| Conclusion | 2,824 |
| WorkingAssumption | 938 |
| Total resolutions | 25,856 |
| Resolutions containing equations (`contentWithEquations`) | 1,749 |
| TDocs cited by resolutions (`references`) | 4,405 JSON-LD references from 2,978 resolutions to 3,592 distinct TDocs. Of these, 4,344 became relationships from 2,962 resolutions to 3,540 Phase 1 TDocs |
| Meetings with resolutions | 61 |
| Summary | 3,710: 2,964 FL Summary and 746 Moderator Summary, all with `MODERATED_BY` |
| SessionNotes | 721, all with `CHAIRED_BY` |
| Meetings with Summary or SessionNotes | 36 (#100bis-e through #124bis) |
| Figures / tables / charts | 1,411 / 1,518 / 1. All 61 meetings had figures, and 15 figures had captions. File paths are repository-relative and all resolved in the measured run |
| Figures / tables / charts linked to resolutions | 1,297 / 1,281 / 1. The 1,297 figures were linked to 392 resolutions. Unlinked figures were associated with their meeting only |
| CQ validation in Cypher | 34/34 PASS (`logs/tsg/RAN/formal/RAN1/phase-2/cq_cypher_results.json`) |

Notes:

- An earlier version of this README reported 246 more `MADE_AT` relationships than resolutions, attributing this to RAN1 #100 resolutions linked to both #100 and #100-e. The current loader (`01_load_decisions.py`) uses each JSON-LD `madeAt` meeting ID directly and removes old relationships that the run did not write. Each resolution is now linked to one meeting.

## Reference number recognition

| Item | Detail |
|------|------|
| TDoc numbers with spaces | The initial parser omitted 16 references, including IDs with spaces ([historical record](step2_neo4j.md)). The current parser uses `decision_marks.tdoc_ids` to normalize `R1- 2004871`, `R1 - 2102245`, `R12211014`, and multiple hyphen characters. A graph relationship still needs the TDoc in Phase 1 |

Query for Summary nodes without an associated moderator company. The previous validation count was 0.

```cypher
MATCH (sm:Summary) WHERE NOT (sm)-[:MODERATED_BY]->() RETURN count(sm);
```

## Neo4j relationships

| Relationship | Direction | Meaning |
|------|------|------|
| `MADE_AT` | Resolution → Meeting | Meeting where the resolution was made |
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | Agenda for the resolution. When the exact number is absent from Phase 1, try a descendant, then an ancestor. If neither exists, create an agenda only for a well-formed agenda number |
| `REFERENCES` | Resolution → Tdoc | TDoc that the resolution references. Only TDocs present in Phase 1 are linked |
| `MODERATED_BY` | Summary → Company | Company of the moderator who submitted the Summary |
| `CHAIRED_BY` | SessionNotes → Company | Company of the ad-hoc chair who submitted the SessionNotes |
| `PRESENTED_AT` | Summary/SessionNotes → Meeting | Meeting where the document was presented |
| `HAS_FIGURE`, `HAS_TABLE`, `HAS_CHART` | Resolution → Figure/Table/Chart | Figure, table, or chart attached to the resolution |
| `CONTAINED_IN` | Figure/Table/Chart → Meeting | Meeting where the figure, table, or chart appeared |

## Document and script locations

```
docs/tsg/RAN/formal/RAN1/phase-2/
├── README.md                                    # this document
├── step1_parsing.md                             # Step 1 details
├── step2_neo4j.md                               # Step 2 details
├── step3_validation.md                          # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec

scripts/tsg/RAN/formal/RAN1/phase-2/
├── report-parser/                               # parsers and agenda alignment CLI
│   ├── 01_parse_all.py                          # run parsing for all reports
│   ├── report_parser.py                         # parse one report
│   ├── toc_parser.py                            # map agenda numbers to titles from the contents
│   ├── agenda_matcher.py                        # assign agenda numbers to headings
│   ├── annex.py                                 # detect annex boundaries for resolutions, roles, tables, figures, and charts
│   ├── reconcile_agendas.py                     # compare source headings, propose agenda alignment, and apply files (separate CLI)
│   ├── decision_extractor.py                    # extract resolutions
│   ├── role_extractor.py                        # extract Summary and SessionNotes
│   ├── figure_extractor.py                      # extract figures
│   ├── table_extractor.py                       # extract tables
│   ├── chart_extractor.py                       # extract charts
│   ├── equation_converter.py                    # convert Word equations to LaTeX
│   └── models.py                                # parser data structures
├── ontology/
│   └── 01_generate_jsonld.py                    # generate JSON-LD
├── neo4j/
│   ├── 01_load_decisions.py                     # load resolutions
│   ├── 02_load_roles.py                         # load Summary and SessionNotes
│   └── 03_load_embedded.py                      # load figures, tables, and charts
└── validation/
    └── 01_validate_cq_cypher.py                 # verify CQs in Cypher

ontology/output/tsg/RAN/formal/parsed_reports/RAN1/          # parsed JSON indexed by meeting
ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/       # nine parser and role JSON-LD files plus separate disposition layer
ontology/output/tsg/RAN/formal/figures/RAN1/                 # figure PNG files
ontology/output/tsg/RAN/formal/tables/RAN1/                  # table HTML files
ontology/output/tsg/RAN/formal/charts/RAN1/                  # chart XML files
logs/tsg/RAN/formal/RAN1/phase-2/cq_test_dataset.json         # CQ dataset
logs/tsg/RAN/formal/RAN1/phase-2/cq_cypher_results.json       # Cypher CQ results
logs/tsg/RAN/formal/RAN1/phase-2/cq_test_dataset.dq_tier2_candidates.json  # two proposed data-regression CQs, kept apart from canonical cq_test_dataset.json
```

## Related documents

- [Step 1: Parse meeting reports](step1_parsing.md)
- [Step 2: Load into Neo4j](step2_neo4j.md)
- [Step 3: Validate CQs](step3_validation.md)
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
