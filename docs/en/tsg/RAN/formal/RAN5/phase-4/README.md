# RAN5 Phase 4 — CR Ontology Extension

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-4/README.md)

## Overview

This phase extracts the reason for change, summary of change, consequences if not approved, and effects on other specifications from RAN5 Change Requests (CRs). It extends the knowledge graph with those details and links the affected clauses to Phase 3 Section nodes. This makes it possible to follow the links from a Phase 2 meeting Conclusion through a CR to a TS clause.

The input, graph, and CQ counts below document a previous run. Check the artifacts for your own run to determine its input scope and results.

Most RAN5 CRs modify 38.5xx test specifications. Of the 29,438 unique CRs in the recorded run, 23,112 (78.5%) concern 38.5xx specifications.

## Goals

- **Inputs**: 40,920 CR documents from the Rel-15 through Rel-19 directories, excluding 1,790 pack covers
- **Core functions**: Look up reasons for change, analyze cross-specification impacts and CR Packs, and link to Phases 1–3
- **Competency questions (CQs)**: 15 (`logs/tsg/RAN/formal/RAN5/phase-4/cq_test_dataset.json`)

## Inputs

| Input | Path | Use |
|---|---|---|
| CR documents | `data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/Rel-*/TSG/{pack}/` | Extract change reasons, summaries, consequences, affected clauses (`clausesAffected`), cross-specification impacts, and releases |
| Pack cover (`RP-NNNNNN_cover.docx`) | Same pack directory | TSG meeting where the pack was submitted (`tsgMeeting`) |
| Phase 1 knowledge graph | RAN5 Neo4j (7691) | CR, Tdoc, Spec, and Meeting nodes |
| Phase 2 knowledge graph | RAN5 Neo4j (7691) | Conclusion nodes that reference CRs, used by CQ4 |
| Phase 3 knowledge graph | RAN5 Neo4j (7691) | 84,103 release-specific Section nodes across 15 specifications, used to link `clausesAffected` |

The `collect` function in `scripts/tsg/RAN/formal/common/cr_inputs.py` lists the inputs. Of the DOCX files in pack directories, 42,691 open as ZIP archives. Of the 11,210 DOC files, 11,193 have an equivalent DOCX conversion in the same directory. When both a distributed `X.docx` and a converted `X.doc.docx` are present in a directory, `docx_pick.drop_shipped_twins` excludes the one with less text. In the recorded dataset, that excludes one shipped DOCX in each of the Rel-18 and Rel-19 directories for R5-252974, `38.533 12.4.1.1 TT`. The collector retains 17 DOC files with no conversion and four DOCX files that do not open as ZIP archives (IRM encryption) as open-failure records, so they remain in the pack’s CR inventory. It also lists them in the `unconverted_doc` metadata in `cr_documents.json`. It excludes 1,790 covers whose filenames end in `_cover.docx`. This leaves 40,920 CR inputs (40,899 plus 21).

A RAN5 CR contains its form and body in one file. One parser therefore reads both the form table and the body.

## Stages

| Stage | Work | Script | Details |
|---|---|---|---|
| Step 1 | Parse CR documents and read the TSG meeting from each pack cover | `cr-parser/01_parse_cr_documents.py` | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step 2 | Load Neo4j | `neo4j/01_load_cr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step 3 | Validate 15 CQs with Cypher | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

The parser batches documents in groups of 2,000 (21 batches in the historical run). It defaults to a maximum of eight workers, with a lower limit when memory or `SPECTRA_PARSE_WORKERS` requires it ([Step 1](step1_cr_parsing.md#stage-1-9-parallel-parsing-and-resume)). It writes progress to `logs/tsg/RAN/formal/RAN5/phase-4/01_resume_state.json` after each batch. Rerun the same command after an interruption to continue. If the inputs, batch size, or parser code have changed, it starts again instead, using the fingerprint saved in the progress file to detect changes. It removes the file after completion. The loader reads `cr_documents.json` and `crpacks.json` directly, without a separate JSON-LD generation step.

## Key figures

Parsing figures come from `logs/tsg/RAN/formal/RAN5/phase-4/01_parse_cr_documents.log` and `ontology/output/tsg/RAN/formal/parsed_cr/RAN5/parse_summary.json`. Graph figures were counted in RAN5 Neo4j on port 7691.

### CR documents and packs

| Item | Value |
|---|---|
| CR document inputs | 40,920 |
| Unique CRs by `tdocNumber` | 29,438. The remaining inputs include 9,614 duplicates across release directories or packs, 1,839 documents without a recognizable R5 number, 27 attachments filed under other CR directories, one CR submitted directly to the TSG and tracked separately, and one document without a CR form. These counts add up to 40,920 |
| CRs with `R5s` numbers | 3,582. The parser keeps the `R5s` prefix rather than changing it to `R5-` |
| Parse errors | 18. The parser could not read the body of 14 DOC files without conversions or open four IRM-encrypted files. See Known limitations |
| CR Packs | 1,430. The parser extracted the TSG meeting from the cover for each pack, spanning 35 meetings (RAN#78 through RAN#112) |
| Dynamic Spec nodes | 16. They represent affected specifications that lack a hub in the graph: 34.229, 36.101, 36.102, 36.579, 37.144, 38.101-1 through 38.101-5, 38.133, 38.151, 38.161, 38.508, 38.521, and 38.523. Their titles are blank |

### CR metadata coverage

| Field | Value |
|---|---|
| reasonForChange | 29,420 / 29,438 (99.94%) |
| summaryOfChange | 29,416 / 29,438 (99.93%) |
| consequencesIfNotApproved | 29,408 / 29,438 (99.90%) |
| clausesAffected | 29,379 / 29,438 (99.80%) |
| CRs with cross-specification impacts | 5,638 / 29,438 (19.15%) |

The 18 CRs without a change reason are the same 18 CRs with parse errors.

### CRs by release

| Release | Unique CRs | With a change reason | Parse errors |
|---|---:|---:|---:|
| Rel-13 | 18 | 18 | 0 |
| Rel-14 | 297 | 297 | 0 |
| Rel-15 | 3,869 | 3,869 | 0 |
| Rel-16 | 7,991 | 7,977 | 14 |
| Rel-17 | 8,488 | 8,488 | 0 |
| Rel-18 | 6,124 | 6,120 | 4 |
| Rel-19 | 2,651 | 2,651 | 0 |
| **Total** | **29,438** | **29,420** | **18** |

The parser looks for the release in the filename’s `Rel-N` token, the CR form’s `Release:` field, and then the enclosing release directory, in that order. A release in the TSG meeting’s CR sheet for the same pack and WG document pair overrides that value (see the note in Step 1). This is why Rel-13 and Rel-14 appear even though the directories span Rel-15 through Rel-19. A matching filename token occurs for 310 of the 315 documents. The CR in `37571-3_CR0127_(Rel-10)_R5-201624.docx` is assigned Rel-16 because that is the value in the sheet.

### Graph relationships

After loading, the loader reconciles the Phase 4 subgraph with the inputs by removing nodes, edges, and properties left by earlier inputs. The following counts came from the historical RAN5 database. The CR form text (reason, summary, and consequences) and the `MODIFIES_SECTION` pairs matched the parse output in that run.

| Relationship | Direction | Count |
|---|---|---|
| `BELONGS_TO_CR_PACK` / `HAS_CR` | CR → CRPack / CRPack → CR | 29,438 |
| `AFFECTS_CORE_SPEC` | CR → Spec (core specification impact) | 88 across 88 CRs and 20 Spec nodes, including 11 dynamic Specs |
| `AFFECTS_TEST_SPEC` | CR → Spec (test specification impact) | 6,292 across 5,561 CRs and 51 Spec nodes, including eight dynamic Specs |
| `AFFECTS_OM_SPEC` | CR → Spec (O&M specification impact) | 1 (R5-216347 → 36.579-1) |
| `MODIFIES_SECTION` / `MODIFIED_BY_CR` | CR → Section / Section → CR | 38,324 across 20,173 CRs and 13,612 Section nodes |

The knowledge graph contained 59,672 CR nodes. Phase 1 created 56,087 from the TDoc List. Phase 4 created the other 3,585 as backfill for CRs absent from the Phase 1 TDoc List, marking them `_createdBy = 'phase-4-backfill'`. Of the backfill nodes, 3,582 have `R5s` numbers. The Phase 1 TDoc List has no `R5s` Tdoc nodes. The CRs with a change reason include 25,835 Phase 1 nodes and 3,585 backfill nodes, for a total of 29,420 that matches the parse output.

`MODIFIES_SECTION` links a CR’s `clausesAffected` to Phase 3 Section nodes. The loader checks candidate identifiers in order and links each clause to the first matching Section. For example, it tries annex table identifier `A.4.3-1` before `A.4.3`. It prefers the CR’s own release. If the clause is absent there, it uses the most recent earlier release. If no earlier release matches, it uses the newest matching later release. Applying this rule to the historical `cr_documents.json` gave the following counts.

| Match | Clauses |
|---|---:|
| Same release as the CR | 16,482 |
| Most recent matching earlier release | 3,923 |
| Newest matching later release | 17,939 |
| No match because the specification lacks Phase 3 Section nodes | 9,993 |
| No match because the specification lacks that clause number | 3,701 |

Of 38,344 clause matches, 20 repeated a same-CR link to the same Section. Deduplication leaves 38,324 CR–Section pairs, matching the graph. This gives at least one Section for 20,173 (68.7%) of the 29,379 CRs with `clausesAffected`.

Many matches use later releases because Phase 3 Section coverage varies by release. Rel-15 through Rel-17 have only five to eight Section nodes for several specifications, while Rel-18 and Rel-19 contain the body clauses. For example, 38.521-1 has six each in Rel-15, Rel-16, and Rel-17, 4,906 in Rel-18, and 5,247 in Rel-19. For 38.533 those counts are 7, 8, 6, 12,454, and 12,671. The graph’s `MODIFIES_SECTION` targets span Rel-15 (4,908), Rel-16 (98), Rel-17 (2,194), Rel-18 (9,579), and Rel-19 (21,545).

### Specifications with the most CRs

Four specifications account for 48.9% of the 29,438 unique CRs: 38.523-1 (4,286), 38.533 (4,071), 38.521-1 (3,060), and 38.508-1 (2,982). The next two are 38.523-3 (2,792) and 38.521-3 (1,622).

The most frequent `AFFECTS_TEST_SPEC` targets are 38.533 (869), 38.523-2 (808), 38.523-1 (621), 38.522 (591), 38.905 (550), and 38.903 (502). The most frequent `AFFECTS_CORE_SPEC` targets are 38.133 (25) and 38.101-1 (19).

## CQ validation results

`logs/tsg/RAN/formal/RAN5/phase-4/cq_cypher_results.json` records a run against RAN5 Neo4j on port 7691.

| Group | CQs | Result |
|---|---:|---:|
| CQ1 Reasons for change | 3 | 3/3 PASS |
| CQ2 Cross-specification impacts | 4 | 4/4 PASS |
| CQ3 CR Pack analysis | 3 | 3/3 PASS |
| CQ4 Links to Phases 1–3 (Section, Conclusion, Work Item, and company) | 5 | 5/5 PASS |
| **Total** | **15** | **15/15 PASS** |

The current validator reports PASS when a query meets its `expected_min_rows` and has no `guard_defects`. It checks that the graph contains nodes explicitly named by a CQ, such as CR or meeting numbers, and that the query only uses existing labels, relationships, and properties. The 15/15 in the table is the recorded run result. The current CLI returns 0 when all CQs pass and 1 otherwise. It reports query failures as ERROR.

## Design

### Extending Phase 1 CR nodes

The loader uses `MERGE` on `tdocNumber`, then writes the extracted `reasonForChange`, `summaryOfChange`, and `consequencesIfNotApproved`. It extends the Phase 1 node if present, or creates a node with `_createdBy = 'phase-4-backfill'` if the CR is absent from the Phase 1 TDoc List. If Phase 1 later imports a Tdoc with the same number, the graph has two nodes. The loader merges the backfill node into the Phase 1 node and moves any edges created by other phases.

The loader uses `clausesAffected` to create `MODIFIES_SECTION` without writing it as a CR property. The property present on 8,891 CR nodes in the graph came from the Phase 1 TDoc List’s `Clauses Affected` column.

### CR Pack

The pack number comes from the CR file’s enclosing pack directory (`TSG/RP-NNNNNN/`). The same pack includes files in its subdirectories. The parser assigns the pack’s `tsgMeeting` by looking for `RAN#N` in the first five paragraphs of `RP-NNNNNN_cover.docx`. If a pack has multiple covers with conflicting meeting numbers, the parser leaves the value blank. No such conflict occurred in the recorded run. The loader connects CRs and packs in both directions using `BELONGS_TO_CR_PACK` and `HAS_CR`.

### Cross-specification impacts

The parser classifies the specification numbers it reads from the CR form’s “Other specs affected” cell and the four rows below as Core, Test, or O&M. A number must belong to a recognized series (01–13, 21–38, 41–52, or 55) and appear in the repository’s TS/TR corpus directories, Phase 1 Spec inventory, or `ontology/input/spec_titles.json`. A known part number such as 38.101-1 also makes the family number 38.101 eligible. The run recorded 13 rejected occurrences across ten distinct numbers in `rejected_spec_refs`. Three were outside the recognized series (39.903, 39.905, and 58.521-2). Seven belonged to a recognized series but were absent from the repository, including 35.521-1 and 37.371-5.

The loader connects accepted targets using `AFFECTS_CORE_SPEC`, `AFFECTS_TEST_SPEC`, and `AFFECTS_OM_SPEC`. These edges target only the hub Spec node, which has no release. A match on specification number alone would also link every release-specific node with that number, making the CR appear to affect releases not stated in the form. The loader creates a Spec node with `_dynamic = true` if a hub does not exist.

### Knowledge graph and vector database boundary

Change reasons, summaries, and consequences are brief and are stored as graph properties. The vector database handles tracked changes in the document body, technical table cells, and numeric test parameters (design specification §2.3).

## RAN5 data characteristics

- **A single file per CR**: The file contains both the form and the body. The parser finds a form table with at least ten rows and reads values under “Reason for change”, “Summary of change”, “Consequences if not approved”, and “Clauses affected”. The separate pack cover supplies only the TSG meeting.
- **TDoc numbers**: Both `R5-` and `R5s` prefixes are followed by six digits. The parser first checks the filename, then the 3GPP/TSG header in the first eight paragraphs. If a CR form exists, it also checks the paragraphs before the change description. It normalizes `R5_NNNNNN` to `R5-NNNNNN`.
- **Cross-specification impacts mainly target test specifications**: Of 5,638 CRs with these impacts, 5,561 identified test specifications, 88 identified core specifications, and one identified an O&M specification.
- **Phase 2 links run through Conclusion nodes**: The 87 Phase 2 Conclusion nodes reach CRs through the Tdocs they concern (`ABOUT_TDOC`) and those they mention (`REFERENCES`). The edges reaching CRs include 17 `ABOUT_TDOC` and three `REFERENCES` edges, spanning 19 CRs. CQ4-2 and CQ4-5 traverse both using `[:ABOUT_TDOC|REFERENCES]`. The [Phase 2 README](../phase-2/README.md) explains why the Conclusion count is small.

## Known limitations

| Item | Details |
|---|---|
| CR form fields and backfill enrichment | The current parser records `title` and `work_item`. The loader uses values from the form to populate titles and connect backfill CRs to existing Spec and WorkItem nodes ([Step 2](step2_neo4j_loading.md#3-extend-cr-properties)). Phase 1 values follow the TDoc List. See [known_limit.md](known_limit.md) for historical measurements, including 56,087 titles and 3,585 backfill nodes with missing values, and the analysis of missing `source` and `meeting`. These are not new measurements of current missing values |
| Documents without a recognizable R5 number | 1,839. These include 621 TP analysis files such as `38.521-1_TPanalysis_6.2.3_AMPR_NS_41.docx` and another 1,207 files with names such as `38.533 7.3.4.3 TT.docx`. The remaining 11 are forms submitted directly to the TSG under an RP number with no WG number and recorded in `tsg_direct_cr`. The twelfth entry in `tsg_direct_cr`, RP-193059, is outside these 1,839. It was separately classified as a direct TSG CR with WG number R5-197218, and R5-197218 itself is recorded as CR0887 in pack RP-191692. See `tdoc_extraction_failed_paths` for the full list |
| Parse errors | 18, including 14 unconverted DOC files (R5-198526 through R5-206750, all 38.521-1 CRs) and four IRM-encrypted documents (R5-241785 through R5-241788). Their reasons, summaries, and consequences are blank. R5-244000, a 38.903 PRD without a CR form, was excluded from the CR records and listed as `no_cr_form` in metadata |
| Clauses without a Section link | 13,694. Of those, 9,993 are in 47 specifications without Phase 3 Section nodes. The largest groups are 38.903 (1,182), 38.905 (1,082), 37.571-1 (1,003), and 36.521-1 (846). Only 15 specifications have Phase 3 Section nodes. The remaining 3,701 belong to specifications that have nodes but lack that clause number |
| Later-release matches go to the newest version | Of 17,939 links to later releases, 17,934 skipped an intermediate release that also contained the clause. Among Rel-16 CRs, 7,151 matched Rel-19 when the clause existed in Rel-18 but not Rel-17, and 2,533 matched Rel-19 when both Rel-17 and Rel-18 had the clause. Among Rel-17 CRs, 6,283 matched Rel-19 when the clause also existed in Rel-18. Phase 3’s `migrate_to_release_aware.py` uses the same rule |
| Dynamic Spec hubs based on family numbers | Five of the 16 dynamic Spec nodes use family numbers cited without a part number: 34.229, 36.579, 38.508, 38.521, and 38.523. These are separate from part-specific nodes such as 38.508-1 |
| CQ value requirements | CQ1-1 through CQ1-3 return Phase 4 fields for CR R5-261671. These entries omit `nonnull_columns`, so the validator checks the row counts and other guard conditions. The prose in `expected` is not an executable value check. Requirements such as non-null values follow structured declarations such as `nonnull_columns`. The recorded results contain populated values |

## Where to find documentation and scripts

```
docs/tsg/RAN/formal/RAN5/phase-4/
├── README.md                          # This document
├── known_limit.md                     # Historical missing-field measurements and current coverage
├── step1_cr_parsing.md                # Step 1 details
├── step2_neo4j_loading.md             # Step 2 details
├── step3_validation.md                # Step 3 details
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Design specification

scripts/tsg/RAN/formal/RAN5/phase-4/
├── cr-parser/
│   └── 01_parse_cr_documents.py       # Parse CRs and read the TSG meeting from the pack cover
├── neo4j/
│   └── 01_load_cr_ontology.py         # Load Neo4j (supports --dry-run)
└── validation/
    └── 01_validate_cq_cypher.py       # Cypher CQ validation

ontology/output/tsg/RAN/formal/parsed_cr/RAN5/
├── cr_documents.json                  # 29,438 CRs
├── crpacks.json                       # 1,430 CR Packs
└── parse_summary.json                 # Parse summary

logs/tsg/RAN/formal/RAN5/phase-4/
├── 01_parse_cr_documents.log          # Step 1 parse log
├── cq_test_dataset.json               # CQ dataset (15 questions)
└── cq_cypher_results.json             # Cypher CQ validation results
```

In the same log directory, `cq_test_dataset.dq_candidates.json` (Tier 1, one candidate) and `cq_test_dataset.dq_tier2_candidates.json` (Tier 2, two candidates) contain candidate data quality CQs generated by `scripts/common/cq/data-quality/`. These were not merged into the CQ dataset. The values queried by the candidates (59,679 CR nodes, 6,292 `AFFECTS_TEST_SPEC` relationships, and 808 such relationships targeting 38.523-2) fell within the expected ranges at the time.

## Running the phase

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-4

# Step-1: Parse CR documents (rerun the same command to resume)
python3 cr-parser/01_parse_cr_documents.py

# Step-2: Load Neo4j (the RAN5 instance must be running on port 7691)
python3 neo4j/01_load_cr_ontology.py --dry-run   # Only preview counts of nodes and edges to merge or remove
python3 neo4j/01_load_cr_ontology.py

# Step-3: Validate CQs
python3 validation/01_validate_cq_cypher.py
```

When new CRs arrive, the Phase 11 CR task (`scripts/tsg/RAN/formal/RAN5/phase-11/tasks/cr_kg.py`) reruns the parser and loader in that order.

## Related documentation

- [Step 1: CR parsing](step1_cr_parsing.md)
- [Step 2: Neo4j loading](step2_neo4j_loading.md)
- [Step 3: CQ validation](step3_validation.md)
- [Phase 4 design specification](design-spec/tdoc_ontology_specs(CR).md)
- [Historical missing-field measurements and current coverage](known_limit.md)

### Other phases

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
