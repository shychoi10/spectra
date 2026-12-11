# Step-3: CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-3/step3_validation.md)

## Overview

Run 49 Cypher competency questions (CQs) against the **RAN5 TS structure graph (Neo4j on port 7691)**: the 41 base questions in Phase 3 Spec §4 and the eight questions from Step 8. The Phase 2 model and parser for this WG use Conclusion as the Resolution subtype, so Resolution queries in this set target Conclusions. The pass count and rows below are from recorded graph runs.

## Result Summary

| Metric | Value |
|------|-----|
| Total CQs | 49 |
| **PASS** | **49** |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |
| **Pass rate** | **100%** |

## Results by CQ Category

| Category | Count | Result |
|----------|------|------|
| CQ1. TS structure navigation | 16 | 16/16 PASS |
| CQ2. References between TSs | 8 | 8/8 PASS |
| CQ3. CR to TS links | 6 | 6/6 PASS |
| CQ4. Resolution (Conclusion) to TS links | 4 | 4/4 PASS |
| CQ5. Combined analysis | 7 | 7/7 PASS |
| P3-S8 (Step 8 and README) | 8 | 8/8 PASS |
| **Total** | **49** | **49/49 (100%)** |

## CQ Categories

### CQ1. TS Structure Navigation (16)

Explore the tables of contents of 15 RAN5 TSs and query their Section, Table, and Figure structure. Main paths:

```
Spec -[HAS_SECTION]-> Section -[HAS_SUB_SECTION*]-> Section
Section -[CONTAINS_TABLE]-> TSTable
Section -[CONTAINS_FIGURE]-> TSFigure
```

**Hardware and software engineers** use these queries to find a specification's table of contents, subsections, and lists of tables or figures.

### CQ2. References Between TSs (8)

Identify dependencies and the extent of their effects from cross-references extracted from Section bodies. Main paths:

```
Section -[REFERENCES_SECTION]-> Section -[BELONGS_TO_SPEC]-> Spec
Section -[REFERENCES_SPEC]-> Spec
```

**Standards engineers** use these queries to find the TSs most often cited by a given TS and trace the effects of changes across Sections.

### CQ3. CR to TS Links (6)

Link Phase 1 CR nodes to Phase 3 Sections and Specs to trace changes. Main paths:

```
CR -[MODIFIES]-> Spec(abstract hub, no specRelease)
Spec(release-keyed) -[IN_RELEASE_OF]-> Spec(abstract hub)
Section -[BELONGS_TO_SPEC]-> Spec(release-keyed)
```

**Standards and implementation engineers** use these queries to list CRs that modify a Section and identify Sections a CR affects.

### CQ4. Resolution (Conclusion) to TS Links (4)

In the Phase 2 model for this WG, Resolution queries target **Conclusion**. The path from a Resolution through a CR to a TS in this CQ set is specifically **Conclusion to CR to Spec**. Main paths:

```
Conclusion -[ABOUT_TDOC|REFERENCES]-> Tdoc(CR) -[MODIFIES]-> Spec(abstract hub)
Conclusion -[MADE_AT]-> Meeting
```

Follow both `ABOUT_TDOC` (the TDoc addressed by the Conclusion) and `REFERENCES` (a TDoc cited in the Conclusion text) to reach CRs. See the notes in [Phase 2 Step 3](../phase-2/step3_validation.md) for the difference and why both matter. In the recorded CQ4-4 run, these paths reached 19 CRs from 18 Conclusions. `ABOUT_TDOC` linked 17 Conclusions to 17 CRs, while `REFERENCES` linked three Conclusions to three CRs.

- CQ4-1 returns 38.5-series TSs modified by CRs addressed or referenced by Conclusions, in descending Conclusion ID order. It returned nine rows, all through `ABOUT_TDOC`.
- CQ4-2 selects the Spec linked to the most Conclusions from the data rather than hardcoding a Spec. Break ties by descending `specNumber`. Return the CRs modifying that Spec and their Conclusions. The recorded result was 38.523-1 with five Conclusions and five rows. The next Spec, 36.523-1, had three Conclusions, so there was no tie.
- CQ4-3 counts CRs addressed or cited by Conclusions for each meeting and Spec. It returned six rows.
- CQ4-4 returns Conclusion-to-CR coverage in one row with `resCount` of 18 and `crCount` of 19.

**Intellectual property teams and standards leads** use these queries to trace CRs addressed or referenced by a technical Conclusion to the TSs those CRs modify.

### CQ5. Combined Analysis (7)

Combine CQ1 through CQ4 for analyses such as company contributions, change trends by release, and the distribution of a topic across Specs using keywords in Section titles. These queries traverse Phase 1 (Meeting, TDoc, and CR), Phase 2 (Conclusion), and Phase 3 (Section).

**Strategy, planning, and research teams** use these queries to count Section changes by release, find which TSs cover a keyword, and track company contributions to TSs over time.

## The 41 Base CQs at a Glance (See the README for the Eight Step 8 CQs)

| ID | Category | Questions covered |
|----|----------|------|
| CQ1-1 through CQ1-16 | TS structure navigation | 16 questions on the table of contents, subsections, tables, figures, void Sections, and counts by level. |
| CQ2-1 through CQ2-8 | TS references | Eight questions on top referenced TSs, bidirectional references, reference depth, and sources referring to a given Section. |
| CQ3-1 through CQ3-6 | CR to TS | Six questions on TSs a CR modifies, CRs modifying a TS, counts of CRs with clausesAffected, and modified TSs for a WorkItem or company. |
| CQ4-1 through CQ4-4 | Conclusion to TS | Four questions on Conclusion-to-CR-to-Spec paths, CRs and Conclusions for the most discussed TS, TSs modified by CRs per meeting, and Conclusion-to-CR coverage. |
| CQ5-1 through CQ5-7 | Combined analysis | Seven questions on keyword distribution, company contributions, and release trends. |

## CQ Examples

### CQ1-1: Sections in 38.533

```cypher
MATCH (s:Section)-[:BELONGS_TO_SPEC]->(sp:Spec {specNumber: '38.533'})
RETURN s.sectionId, s.sectionNumber, s.sectionTitle, s.level
ORDER BY s.sectionNumber
LIMIT 25
```

### CQ2-1: Other Sections Referenced by Section 6.5D.3.3.5 of 38.521-1 (Latest Release)

```cypher
MATCH (rk:Spec {specNumber:'38.521-1'})<-[:BELONGS_TO_SPEC]-(a:Section {sectionNumber:'6.5D.3.3.5'})
WHERE rk.specRelease IS NOT NULL
WITH a, rk ORDER BY toInteger(replace(rk.specRelease,'Rel-','')) DESC LIMIT 1
MATCH (a)-[:REFERENCES_SECTION]->(b:Section)
RETURN b.sectionId, b.sectionTitle
ORDER BY b.sectionNumber
LIMIT 25
```

### CQ4-1: TSs Modified by CRs Addressed or Referenced by a Conclusion (Resolution to TS)

```cypher
// The Resolution target in this WG's Phase 2 model is Conclusion.
MATCH (res:Conclusion)-[:ABOUT_TDOC|REFERENCES]->(t:Tdoc)-[:MODIFIES]->(sp:Spec)
WHERE sp.specNumber STARTS WITH '38.5'
RETURN res.resolutionId, t.tdocNumber, sp.specNumber
ORDER BY res.resolutionId DESC
LIMIT 10
```

First three of nine rows in the recorded run (JSONL):

```jsonl
{"res.resolutionId": "CON-96-4.5.1-001", "t.tdocNumber": "R5-225170", "sp.specNumber": "38.522"}
{"res.resolutionId": "CON-93-5.3.32.2.1-001", "t.tdocNumber": "R5-217175", "sp.specNumber": "38.521-3"}
{"res.resolutionId": "CON-87-6.3.2.4.3.1.2-002", "t.tdocNumber": "R5-201444", "sp.specNumber": "38.523-1"}
```

## Sorting Rules

| Sort field | Order | Notes |
|----------|------|------|
| Meeting number | DESC | Most recent meeting first. |
| Document number (TDoc or CR) | DESC | Most recent document first. |
| Section number | ASC | Ascending string order. Use a separate sort key for natural ordering by number component. |
| Level or depth | ASC | From the root. |

The table of contents examples sort Section numbers as ascending strings. Meetings and documents sort newest first by default. Select releases according to the scope of each question.

## Scripts

| Script or file | Purpose |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-3/validation/01_validate_cq_cypher.py` | Runs the 49 CQs and summarizes results. |
| `logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.json` | Canonical CQ dataset. |
| `logs/tsg/RAN/formal/RAN5/phase-3/cq_cypher_results.json` | Run results (49/49 PASS in the recorded run). |

## How to Run

```bash
set -a; . ./.env; set +a
  python3 scripts/tsg/RAN/formal/RAN5/phase-3/validation/01_validate_cq_cypher.py
```

Check the result:

```bash
jq '.summary' logs/tsg/RAN/formal/RAN5/phase-3/cq_cypher_results.json
```

## Related Documents

- [Phase 3 overview](README.md)
- [Step 1: TS parsing](step1_ts_parsing.md)
- [Step 2: Neo4j loading](step2_neo4j_loading.md)

## Change History

| Date | Change |
|------|----------|
| 2026-04-14 | Authored the 41 base CQs and verified a 41/41 PASS run using Conclusion as the only RAN5 Resolution subtype. |
| 2026-10-17 | Corrected cross-document citation parsing in `ts_citation` for parentheses between the citation introducer and the document number, bibliography indices after section numbers, trailing letters, lists, and ranges. Reparsed and reloaded. REFERENCES_SECTION increased from 52,600 to 79,042 (26,634 additions and 192 removals). The removed links had assigned sections cited by another document's bibliography entry to the current TS. REFERENCES_SPEC increased from 14,679 to 22,409. Sections, tables, figures, and hierarchy stayed unchanged across all 67 structure files. Section relationships to other TS documents increased from 20,530 to 32,173. There were no relationships across releases. All 49 CQs passed. |

## Validation Scope After the Reference Correction

The 49/49 P3 CQ result and counts above are historical. A separate input-list check confirmed 66 spec-release combinations in the new canonical set, 117 skipped for lack of input, and zero excluded specifications. The native release validator exited with code 0. The parser output had 78,912 Section references and 22,409 specification references. Those counts alone are not CQ results. See the parse summary (generated after the run and excluded from the distribution: `ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json`) and [native release validator](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/validate_release_integrity.py).

The references-only DB update and a separate native post-run dry run confirmed the canonical Section reference pairs matched the DB. The original Tier 2 generator query independently counted 78,912 Section references and 20,476 references to TS 38.533. The measurements establish the baseline values and NOTES for `CQ-RAN5-P3-DQ-T2-02` and `CQ-RAN5-P3-DQ-T2-03`. Existing date metadata, tolerance ratios, and prior NOTES were preserved. No other WG baselines or global baselines changed. See the DB summary (generated after the run and excluded from the distribution: `logs/common/data-integrity/baseline_drift_report.json`), the [baseline generator](../../../../../../../scripts/common/cq/data-quality/generate_tier2.py), and RAN5 P3 Tier 2 inputs (generated after the run and excluded from the distribution: `logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.dq_tier2_candidates.json`).

Four subsequent native checks exited with code 0. The baseline drift check evaluated 85 items, all within range, with zero drift and zero skips. The Tier 1 and Tier 2 generators' verify-only runs also exited with code 0. The shared data quality CQs reported 85 PASS, zero NO_DATA, and zero FAIL. See the baseline drift result (generated after the run and excluded from the distribution: `logs/common/data-integrity/baseline_drift_report.json`) and shared data-quality CQ result (generated after the run and excluded from the distribution: `logs/common/cq-data-quality/last_run_results.json`). Historical CQ results are not new results. P3 CQs, shared data-quality CQs, and P8 search CQs each cover their own set of checks.

The full integrity check was not rerun after adopting the updated canonical inputs and baseline. The previous results of 12 failures in default mode and 13 failures in strict mode are retained as historical records. The later individual checks do not establish a new pass of the full gate.
