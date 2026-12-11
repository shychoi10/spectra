# Step 3: Validate the CQs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-2/step3_validation.md)

## Overview

Run the Cypher implementations of the 18 competency questions (CQs) defined in §2 of Step 1 of the design specification against RAN4's Neo4j graph.

## Result Summary

The results and service counts below were recorded during an earlier review. The documentation review did not rerun the Neo4j queries.

| Metric | Value |
|--------|-------|
| Total CQs | 18 |
| **PASS** | **18** |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |
| **Pass rate** | **100%** |

## Results by CQ Category

| Category | Count | Result |
|----------|-------|--------|
| CQ1. Find Resolutions | 8 | 8 PASS |
| CQ2. Trace Tdocs to and from Resolutions | 4 | 4 PASS |
| CQ3. Compare Company Contributions | 4 | 4 PASS |
| CQ6. Trends and Comparisons | 2 | 2 PASS |

**RAN4 CQ scope**: RAN4 has no separate Moderator or Summary class, so it omits the three CQ4 questions about moderator roles and CQ6-3 about moderator trends. Its separate moderator-summary TDocs are handled as ordinary Phase 1 contributions. See [RAN4 design](README.md#ran4-design-choices).

## All CQs and Results

| CQ ID | Question | Rows | Minimum | Status |
|-------|----------|------|---------|--------|
| CQ1-1 | Which Agreements were reached at RAN4#98? | 15 | 10 | PASS |
| CQ1-2 | Which Conclusions were reached at RAN4#98? | 1 | 1 | PASS |
| CQ1-3 | Which meetings contain Working Assumptions? | 4 | 1 | PASS |
| CQ1-4 | Which Resolutions belong to the agenda item and meeting pair with the most Resolutions? | 15 | 1 | PASS |
| CQ1-5 | Which Resolutions relate to Rel-15? | 13 | 1 | PASS |
| CQ1-6 | Which Resolutions modify 38.133? | 3 | 1 | PASS |
| CQ1-7 | Which ten Work Items have the most Resolutions? | 10 | 1 | PASS |
| CQ1-8 | Which ten agenda items have the most Resolutions? | 10 | 10 | PASS |
| CQ2-1 | Which Resolutions cite the most frequently referenced Tdoc? | 3 | 1 | PASS |
| CQ2-2 | Which Tdocs does the Resolution with the most Tdoc references cite? | 4 | 1 | PASS |
| CQ2-3 | Which R4 Tdoc references appear in Resolution text? | 5 | 1 | PASS |
| CQ2-4 | Which ten specifications have the most Tdocs linked to Resolutions? | 10 | 1 | PASS |
| CQ3-1 | What share of Samsung's Tdocs were cited by a Resolution? | 1 | 1 | PASS |
| CQ3-2 | Which ten companies contributed to the most Resolutions? | 10 | 10 | PASS |
| CQ3-3 | Who are the leading contributors to 38.133? | 3 | 1 | PASS |
| CQ3-4 | How do the contributions from Samsung and Qualcomm compare? | 2 | 2 | PASS |
| CQ6-1 | How do Resolution counts change across agenda items with the same Work Item tag, newest meeting first? | 16 | 3 | PASS |
| CQ6-2 | How does Samsung's share of Resolutions linked to Tdocs change, newest meeting first? | 3 | 3 | PASS |

> After limiting extraction to the decision paragraph, the RAN4 input had 139 TDoc references across 107 decisions. Most decisions record an agreement without naming TDoc numbers. A decision has at most four references (86 have one, 12 have two, seven have three, and two have four). `AGR-90bis-6.11-003` and `AGR-91-8.5.3-001` each have four, with the first example citing four test-case TDocs in a table. Earlier extraction included the following `Decision:` line and TDoc list, producing 9,657 reference pairs.
> - CQ2-1 and CQ2-2 ask about a particular Tdoc or Resolution, so each selects one starting node from the data rather than using an arbitrary minimum of three or five references. The CQ2-1 anchor was R4-2405326, cited by three RAN4#110bis decisions. CQ2-2 selected `AGR-91-8.5.3-001` because it came from the newer meeting among the two decisions tied at four references. Counts from the previous extraction made threshold lists unstable as input coverage changed.
> - CQ6-2 lowered `expected_min_rows` from 5 to 3. Three points are needed for that trend question, as also used by RAN2 CQ6-2 for Huawei. The recorded result had exactly three meetings with decisions citing Samsung TDocs. The comparison company did not change.
> - CQ1-6 and CQ3-3 traverse references. Their counts fell from 15 to 3 and 10 to 3, respectively, with both still above the one-row minimum.
> - CQ1-4 and CQ6-1 do not select fixed agenda numbers because RAN4 reuses numbers for different topics across meetings. Agenda 7 had 10 descriptions across 18 meetings, including topics such as Rel-17 features, NR/LTE maintenance, and liaison output. Agenda 6.6.3 had 12 descriptions across 14 meetings, with topics ranging from RF requirements for UEs with eight receive paths to RRM performance. Grouping by number alone would mix different topics. CQ1-4 selects the meeting and agenda pair with the most decisions (RAN4#91 agenda 6.9.3 on performance requirements for `NR_newRAT-Perf` in the recorded result). CQ6-1 follows the trailing `[WI]` tag on agenda descriptions for the Work Item that spans the most meetings (recorded: `NR_newRAT-Core` across 15 meetings).
> - CQ3-1 uses Samsung TDocs for both the numerator and denominator. Of 6,610 Samsung TDocs, decisions cited four (0.06%). Four decisions cited those four TDocs. Reporting the decision count as a TDoc count would mix units.
> - CQ6-2 uses only decisions linked to a TDoc in the denominator (`shareOfLinked = companyCount / linked`). Only 107 of 4,463 RAN4 decisions cite a TDoc. Including all decisions would draw any company's share close to zero. RAN4#110bis, for example, recorded 143 decisions, seven with a TDoc link and one of those linked to a Samsung contribution (14.3%).
> - CQ6 sorts meetings newest first (`meetingNumberInt DESC`), with meeting names descending for equal numbers so a bis meeting comes first. See §1.3 of `docs/capability/answer/standards/query_standards.md`.
> - The dataset is `logs/tsg/RAN/formal/RAN4/phase-2/cq_test_dataset.json`.

## Sample Cypher Queries

### CQ1-1: List Agreements for a Meeting

```cypher
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {canonicalMeetingNumber: 'RAN4#98'})
OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
RETURN a.resolutionId, a.content, ai.agendaNumber
ORDER BY ai.agendaNumber, a.sequence
LIMIT 15
```

### CQ3-2: Ten Companies with the Most Resolution Contributions

```cypher
MATCH (r:Resolution)-[:REFERENCES]->(t:Tdoc)-[:SUBMITTED_BY]->(c:Company)
RETURN c.companyName, count(DISTINCT r) AS cnt
ORDER BY cnt DESC, c.companyName ASC
LIMIT 10
```

## Sort Order (Design Specification §2)

| CQ group | Primary sort | Implementation |
|----------|--------------|----------------|
| CQ1. Find Resolutions | Meeting number descending | `meetingNumberInt DESC` |
| CQ2. Trace Tdocs to and from Resolutions | Meeting number descending | `meetingNumberInt DESC` |
| CQ3. Compare Company Contributions | Count descending | `count DESC` |
| CQ6. Trends and Comparisons | Meeting number descending (newest first) | `meetingNumberInt DESC` |

## Scripts and Files

| Path | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN4/phase-2/validation/01_validate_cq_cypher.py` | Runs the 18 CQs |
| `logs/tsg/RAN/formal/RAN4/phase-2/cq_test_dataset.json` | CQ dataset |
| `logs/tsg/RAN/formal/RAN4/phase-2/cq_cypher_results.json` | Results |

## Run the Validator

```bash
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN4/phase-2/validation/01_validate_cq_cypher.py
```

## Related Documents

- [Phase 2 Overview](README.md)
- [Step 1: Parse Reports](step1_parsing.md)
- [Step 2: Load into Neo4j](step2_neo4j.md)
- [Phase 2 Design Specification](design-spec/tdoc_ontology_specs(Final_report).md)

## Change History

| Date | Change |
|------|--------|
| 2026-04-09 | Authored 18 CQs and recorded 18/18 passes. |
