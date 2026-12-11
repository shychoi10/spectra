# Step-3: CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-2/step3_validation.md)

Examples of text, context, and formulas use placeholders or synthetic values to illustrate field structure. Source documents and parsed results are generated on each user's PC. Historical build counts apply to the runs described in the relevant sections.

## Overview

Run the **16 competency questions (CQs)** in Phase 2 Spec Step 1 §2 as Cypher queries against the RAN5 knowledge graph (Neo4j at bolt://localhost:7691). RAN5 has only one Resolution subtype, Conclusion, and no Agreement or WorkingAssumption instances. The 16 CQs therefore focus on Conclusions.

## Result Summary

The 16/16 result, row counts, and samples below are from a previous run. To verify the current graph, rerun the same dataset and graph scope and check the new log.

| Metric | Value |
|------|-----|
| Total CQs | 16 |
| **PASS** | **16** |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |
| **Pass rate** | **100%** |

Validation log: `logs/tsg/RAN/formal/RAN5/phase-2/cq_cypher_results.json`

## Results by CQ Category

| Category | Count | Result |
|----------|------|------|
| CQ1. Resolution lookup | 6 | 6 PASS |
| CQ2. Trace between TDocs and Resolutions | 4 | 4 PASS |
| CQ3. Company contributions | 4 | 4 PASS |
| CQ6. Trends and comparisons | 2 | 2 PASS |

## CQ Categories

### CQ1. Resolution Lookup (6)

Retrieve Conclusion text by meeting, agenda item, release, specification, or work item. These queries verify the graph paths needed to answer questions such as “What conclusions did RAN5#81 reach?”

- **Main paths**: `(Conclusion)-[:MADE_AT]->(Meeting)` and `(Conclusion)-[:RESOLUTION_BELONGS_TO]->(AgendaItem)`. CQ1-3 through CQ1-5 reach a Release, Spec, or WorkItem through `(Conclusion)-[:ABOUT_TDOC|REFERENCES]->(Tdoc)`.
- **Sort order**: `meetingNumberInt DESC` (most recent first).
- **Spec reference**: §2 CQ1-1 through CQ1-6.

### CQ2. Trace Between TDocs and Resolutions (4)

Trace which Conclusions referred to a TDoc and which TDocs a Conclusion referred to. The set also covers decisions to bring a TDoc back for further discussion.

- **Main path**: `(Conclusion)-[:ABOUT_TDOC|REFERENCES]->(Tdoc)` covers the TDoc a Conclusion addresses and the TDocs mentioned in its text. See the notes below.
- **Cross-reference path**: `(Tdoc)-[:MODIFIES]->(Spec)` reuses the Phase 1 relationship.

### CQ3. Company Contributions (4)

Group TDocs linked to Conclusions by their submitting company for a work item, specification, or pair of companies. An intellectual property team is one audience for these queries.

- **Main path**: `(Conclusion)-[:ABOUT_TDOC|REFERENCES]->(Tdoc)-[:SUBMITTED_BY]->(Company)`
- **Sort order**: `count DESC`

### CQ6. Trends and Comparisons (2)

Track the number of Conclusions for a work item and changes in a company's contribution share. As in the other groups, both queries show the most recent meetings first (`meetingNumberInt DESC`) because neither question asks for oldest-first order. See `docs/capability/answer/standards/query_standards.md` §1.3 and §3.2.

## Why Some CQ Categories Are Omitted

The RAN5 graph contains none of the following nodes or concepts, so its CQ set does not include questions that depend on them.

| Absent node or concept | RAN5 count | Implication |
|-----------------|----------|------|
| Agreement node | 0 | Questions about standalone meeting Agreements do not apply. |
| WorkingAssumption node | 0 | Questions asking for Working Assumption lists do not apply. |
| Summary or Moderator node | 0 | Questions about the Moderator role do not apply. |
| Annex classification | 0 | Annex parsing is outside the scope of Spec §5. |

These findings are from a review of all 37 RAN5 Final Reports in the historical build. Unlike RAN1 reports, the RAN5 reports do not group decisions under `Agreement:` or `Working assumption` headings. The sole `Agreement:` block was an empty heading in RAN5#77. All 61 uses of `working assumption` across 23 reports, and all uses of `agreement`, occurred in decision sentences within TDoc items, incoming liaison statement text, or the `For: Agreement` header field. The 516 `Moderator` paragraphs across 22 reports summarized email discussions under individual TDoc items, so they were assigned to those TDocs' Conclusions. There were no Chairman Summary section headings. The 16 RAN5 CQs reflect this report structure. The 16/16 PASS result means each question met its minimum expected row count, including CQ2-3, which permits zero rows. The validator checks query errors and shared safeguards separately. See “Validation Criteria and Input Alignment” in the README.

## Full CQ List and Results

| CQ ID | Question | rows | min | Status |
|-------|------|------|-----|------|
| CQ1-1 | What Conclusions did the RAN5#81 meeting reach? | 9 | 1 | ✅ |
| CQ1-2 | What Resolutions (Conclusions) fall under a given agenda item? | 5 | 1 | ✅ |
| CQ1-3 | What Resolutions are related to a given release? | 8 | 1 | ✅ |
| CQ1-4 | What Resolutions change a given specification? | 10 | 1 | ✅ |
| CQ1-5 | What Resolutions are associated with a given work item? | 10 | 1 | ✅ |
| CQ1-6 | Which ten agenda items have the most Resolutions? | 10 | 1 | ✅ |
| CQ2-1 | What Resolution did a given TDoc lead to? | 10 | 1 | ✅ |
| CQ2-2 | What TDocs did a given Resolution refer to? | 10 | 1 | ✅ |
| CQ2-3 | What TDocs were marked to return for further discussion? | 0 | 0 | ✅ |
| CQ2-4 | What specifications incorporated changes from a given TDoc? | 10 | 1 | ✅ |
| CQ3-1 | Which ten companies submitted the most TDocs linked to Resolutions? | 10 | 1 | ✅ |
| CQ3-2 | How do companies contribute to Resolutions for a particular work item? | 10 | 1 | ✅ |
| CQ3-3 | Who are the leading contributors to a particular specification? | 10 | 1 | ✅ |
| CQ3-4 | How do two companies compare in contributions? | 2 | 1 | ✅ |
| CQ6-1 | How does the Resolution count for a work item change over time? Select the work item with the most linked Resolutions and list the most recent meetings first. | 13 | 1 | ✅ |
| CQ6-2 | How does a company's contribution share change? Select the company with the most linked Resolutions and show its share of TDoc-linked Resolutions per meeting, most recent first. | 7 | 1 | ✅ |

> Note: `REFERENCES` connects a Conclusion to a TDoc only if the Conclusion text contains the TDoc number (Spec `references`). After truncating Conclusion text at decision markers such as `Decision:`, four of the 87 Conclusions have one reference each: `CON-77-6.5.6.5-001` to R5-176584, `CON-78-5.4.1.2.1-001` to R5-181652, `CON-79-6.3.15.19-001` to R5-183243, and `CON-94-6.6.8.2-001` to R5-221411. The earlier parser appended subsequent TDoc items to the Conclusion text and produced 358 references. RAN5 reports write the Conclusion for a TDoc under its `[Tdoc]` entry (Spec §1.7), so Conclusions rarely name other TDocs. CQs linking Conclusions and TDocs therefore follow both `REFERENCES` and `ABOUT_TDOC` as explained below. Queries that had counted something different from their question were aligned as follows.
> - CQ2-1: The dataset asked for TDocs mentioned in two or more Resolutions, contrary to Spec CQ2-1, which asks which Resolutions a given TDoc led to. No TDoc was mentioned in two or more Conclusions, so the query returned zero rows. The dataset now uses the Spec question and returns the list of Conclusions for each TDoc.
> - CQ3-4 and CQ6-2: The Cypher does not hardcode company names. Keep the questions in the Spec as written and select companies from the data by descending linked Conclusion count, breaking ties by name. CQ3-4 chooses the top two companies (Ericsson with 13 and Rohde & Schwarz with 11 in the recorded run). CQ6-2 chooses the top company (Ericsson).
> - CQ1-2: This question asks for the Conclusions of one agenda item, but its Cypher had counted Conclusions for the ten leading agenda items, duplicating CQ1-6. Select the agenda item with the most Conclusions and return its Conclusions. Agenda items are separate nodes per meeting, so this does not mix meetings. The recorded result was RAN5#81 item 6.3.9.19 with five Conclusions.
> - CQ6-1: This question asks for a trend by work item. Follow the Conclusion to Tdoc to WorkItem path, select the work item with the most Conclusions (breaking ties by work item code), and return the count by meeting.
> - The revised Cypher is in `logs/tsg/RAN/formal/RAN5/phase-2/cq_test_dataset.json`.

> Note: A Conclusion can connect to a TDoc in two ways. `ABOUT_TDOC` points to the TDoc addressed by the Conclusion. It uses the TDoc number from the closest preceding TDoc header (`R5-NNNNNN`) before the `Conclusion:` line (Spec Step 7 §4.1). The 87 Conclusions have one such relation each. `REFERENCES` uses TDoc numbers written in the Conclusion text and yields four relationships. These relationships may target the same or different TDocs. `CON-77-6.5.6.5-001` addresses R5-176583 and mentions its related CR R5-176584. `CON-94-6.6.8.2-001` addresses R5-220428 and mentions R5-221411. For `CON-78-5.4.1.2.1-001` (R5-181652) and `CON-79-6.3.15.19-001` (R5-183243), both relationships point to the same TDoc.
> - The CQs that connect Conclusions and TDocs (CQ1-3 through CQ1-5, CQ2-1, CQ2-2, CQ2-4, CQ3, and CQ6) use `[:ABOUT_TDOC|REFERENCES]` to follow both relationships. Following only `REFERENCES` would reach TDocs from only four of the 87 Conclusions. Following only `ABOUT_TDOC` would miss TDocs mentioned separately in the text (R5-176584 and R5-221411). `count(DISTINCT r)` counts a Conclusion once even if two relationships lead to the same TDoc.
> - When both relationships are used, a Conclusion can reach one TDoc twice, as in the R5-181652 and R5-183243 examples. Apply `DISTINCT` to collections and counts of TDocs or Conclusions. CQ2-2 uses `count(DISTINCT t)` and `collect(DISTINCT t.tdocNumber)`, breaking count ties by Conclusion ID. Without `DISTINCT`, those two Conclusions would each show `cnt` of two and repeat the same TDoc number. CQ2-1 similarly uses `collect(DISTINCT rid)` for the Conclusion list.
> - CQ6-1: In the recorded run, the work item with the most linked Conclusions was 5GS_NR_LTE-UEConTest with 28. The result contains 13 meeting rows in descending meeting order (`ORDER BY mNum DESC`).
> - CQ6-2: For each meeting, calculate `shareOfLinked = round(100 × companyCount / linked, 1)`. `companyCount` counts Conclusions connected to TDocs from the selected company in that meeting. `linked` counts the meeting's Conclusions connected to a TDoc through `ABOUT_TDOC` or `REFERENCES`. Since every Conclusion has `ABOUT_TDOC`, `linked` equals the meeting's total Conclusion count (`total`). The result for Ericsson covers seven meetings, most recent first. The first row is RAN5#111, with two of five Conclusions contributing a share of 40.0.

**CQ2-3 (Comeback)**: The recorded run returned zero rows and passed with `expected_min=0`. That minimum reflects what the reports showed in the recorded scope. On reruns, check query errors and shared safeguards separately.

## CQ Examples

### CQ1-1: Conclusions From One Meeting

```cypher
MATCH (c:Conclusion)-[:MADE_AT]->(m:Meeting {canonicalMeetingNumber: 'RAN5#81'})
RETURN c.resolutionId AS id, c.content AS content, c.hasConsensus AS consensus
ORDER BY c.sequence
LIMIT 10
```

This synthetic example shows the return fields. Check the selected data on your PC for actual rows and counts.
```jsonl
{"id": "CON-EXAMPLE-001", "content": "<example conclusion text>", "consensus": true}
{"id": "CON-EXAMPLE-002", "content": "<example conclusion text>", "consensus": true}
{"id": "CON-EXAMPLE-003", "content": "<example conclusion text>", "consensus": true}
```

### CQ3-1: Top 10 Companies by Resolution Contribution

```cypher
MATCH (r:Resolution)-[:ABOUT_TDOC|REFERENCES]->(t:Tdoc)-[:SUBMITTED_BY]->(c:Company)
WITH c.companyName AS company, count(DISTINCT r) AS resolution_count
ORDER BY resolution_count DESC LIMIT 10
RETURN company, resolution_count
```

- Since Conclusion is the only Resolution subtype in RAN5, matching the `Resolution` label here is equivalent to matching `Conclusion`.
- Count the Conclusions by company that submitted a TDoc addressed in or mentioned by the Conclusion. The return fields are `company` and `resolution_count`. Companies and counts depend on the selected data.

### CQ6-1: Conclusion Counts by Meeting for a Work Item

```cypher
MATCH (r:Resolution)-[:ABOUT_TDOC|REFERENCES]->(:Tdoc)-[:RELATED_TO]->(wi:WorkItem)
WITH wi, count(DISTINCT r) AS total ORDER BY total DESC, wi.workItemCode ASC LIMIT 1
MATCH (r:Resolution)-[:ABOUT_TDOC|REFERENCES]->(:Tdoc)-[:RELATED_TO]->(wi)
MATCH (r)-[:MADE_AT]->(m:Meeting)
RETURN wi.workItemCode AS wi_id, m.canonicalMeetingNumber AS meeting, m.meetingNumberInt AS mNum, count(DISTINCT r) AS cnt
// Most recent meetings first.
ORDER BY mNum DESC, meeting DESC
```

- The question does not ask for oldest-first order, so return the most recent meetings first.
- The return fields are `wi_id`, `meeting`, `mNum`, and `cnt`. Check the meeting-by-meeting Conclusion counts for the selected work item.

## Sorting Rules (Spec §2)

| CQ group | Primary sort | Implementation |
|---------|--------------|----------|
| CQ1. Resolution lookup | Meeting number DESC | `meetingNumberInt DESC` |
| CQ2. Trace between TDocs and Resolutions | Meeting number DESC | `meetingNumberInt DESC` |
| CQ3. Company contributions | Count DESC | `cnt DESC` |
| CQ6. Trends and comparisons | Meeting number DESC | `meetingNumberInt DESC` |

CQ1, CQ2, and CQ6 follow the project-wide most-recent-first rule (`docs/capability/answer/standards/query_standards.md` §1). Use ASC only when the question requests oldest-first order (see §3.2 of the same document). Neither CQ6 question does. The sorting table in Spec §2 specifies the same rule, `meetingNumberInt DESC` with meeting name descending as the tiebreaker.

## Scripts

| Path | Purpose |
|------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-2/validation/01_validate_cq_cypher.py` | Runs the 16 CQs. |
| `logs/tsg/RAN/formal/RAN5/phase-2/cq_test_dataset.json` | CQ dataset with Cypher and expected_min. |
| `logs/tsg/RAN/formal/RAN5/phase-2/cq_cypher_results.json` | Run results with status, row_count, and sample. |

## How to Run

```bash
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN5/phase-2/validation/01_validate_cq_cypher.py
```

Example output:
```
[CQ1-1] <status>  rows=<row count measured on this PC>  (min=<threshold>)
[CQ1-2] <status>  rows=<row count measured on this PC>  (min=<threshold>)
...
[CQ6-2] <status>  rows=<row count measured on this PC>  (min=<threshold>)

SUMMARY: <passed>/<run> PASS
```

## Related Documents

- [Phase 2 overview](README.md)
- [Step 1: Report parsing](step1_parsing.md)
- [Step 2: Neo4j loading](step2_neo4j.md)
- [Phase 2 Spec](design-spec/tdoc_ontology_specs(Final_report).md)

## Change History

| Date | Change |
|------|----------|
| 2026-04-13 | Authored 16 CQs and verified a 16/16 PASS run. |
