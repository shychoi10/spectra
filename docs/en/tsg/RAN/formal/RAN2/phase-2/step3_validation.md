# Step 3 — CQ validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-2/step3_validation.md)

## Overview

Run the Cypher for 25 competency questions (CQs) directly against Neo4j to verify the loaded data and relationships.

The former Text2Cypher path used an external model API. Its runner and outputs are no longer available. The historical scores in the change log are not current validation evidence. See AGENTS.md §1.2 for the current model policy.

## Stage

| Stage | Work | Recorded result |
|-------|------|-----------------|
| 3-1 | Direct Cypher validation (25 questions) | 25/25 PASS |

## Technology

| Component | Implementation |
|-----------|----------------|
| Direct Cypher | Neo4j Python Driver |

## Validation results

### Direct Cypher validation

| Metric | Recorded result |
|--------|-----------------|
| PASS | 25 (100%) |
| NO_DATA | 0 |
| FAIL | 0 |
| **Query success rate** | **25/25 (100%)** |

> The earlier figure of “24 PASS and 1 NO_DATA (CQ1-4)” predates the correction to the dataset's `meetingNumber` format. The recorded result after the correction is 25 PASS. Use the metadata in `logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json` as the reference.

## Results by CQ category

| Category | Queries | Cypher PASS | What it checks |
|----------|---------|-------------|----------------|
| CQ1 — Resolution lookup | 10 | 10/10 | Look up resolutions by meeting, agenda item, release, or type |
| CQ2 — TDoc–Resolution tracing | 6 | 6/6 | Trace TDoc–Resolution links and find FFS and comeback items |
| CQ3 — Company contributions | 5 | 5/5 | Aggregate contributions by company and rank contributors by specification |
| CQ6 — Trends | 4 | 4/4 | Compare resolution trends over time, by type, and by release |
| **Total** | **25** | **25/25** | Recorded in `cq_cypher_results.json` |

### RAN2 CQ coverage (25 questions)

| Category | RAN2 CQs | Notes |
|----------|----------|-------|
| CQ1 — Resolution lookup | 10 | Includes counts by decision type |
| CQ2 — TDoc–Resolution tracing | 6 | Includes searches for FFS |
| CQ3 — Company contributions | 5 | Includes company rankings |
| CQ6 — Trends | 4 | Time series |

### Categories without CQs

| Category | Reason |
|----------|--------|
| CQ4 — Roles | No structured Moderator or Chair data. A scan of all 58 reports found one mention. |
| CQ5 — Follow-up | Action items and CR/LS lists are in annexes outside the parser's scope. |

## CQ dataset design

### Intended readers

| Reader | Main needs |
|--------|------------|
| Strategy and planning teams | Understand meeting outcomes, technical trends, and competitor activity |
| IP and patent teams | See whether a contribution entered the standard and find the relevant evidence |

### Question categories (4 categories, 25 questions)

| Category | Count | Main checks |
|----------|-------|-------------|
| CQ1 — Resolution lookup | 10 | Filter resolutions by meeting, agenda item, release, and type, with counts by type |
| CQ2 — TDoc–Resolution tracing | 6 | Trace TDoc–Resolution links and find comeback and FFS items |
| CQ3 — Company contributions | 5 | Count contributions by company, rank contributors by specification, and rank all companies |
| CQ6 — Trends | 4 | Track Rel-18 resolutions, changes in company contribution shares, and Agreement and Conclusion trends |

### Example questions

| CQ ID | Question |
|-------|----------|
| CQ1-1 | Which agreements were reached at RAN2 #117? |
| CQ1-9 | What are the total counts by Resolution type (Agreement, Conclusion, WA)? |
| CQ2-5 | Which Resolution did TDoc R2-2600228 lead to? |
| CQ2-6 | Which agreements contain Further For Study (FFS) items? |
| CQ3-5 | Which ten companies contributed most by TDocs cited in resolutions? |
| CQ6-3 | How does the number of agreements vary by meeting? |
| CQ6-4 | How does the number of conclusions vary by meeting? |

> CQ2-4 and CQ2-5 returned no rows after the parser started ending decision text at the correct boundary. The previous parser had included the following TDoc item in the decision body.
> - CQ2-5 now uses a contribution cited in the Agreement itself. The old example came from an incoming-document list outside the decision text. Check the source report to confirm the ID is a direct citation.
> - CQ2-4 originally selected RAN2 #132. Its 53 agreements refer to five discussion TDocs, none with a `MODIFIES` relationship. The revised query takes the latest meetings and returns the decision, the reference TDoc, and the modified specification in descending meeting number and ascending sequence order.
> - The revised definitions are in `logs/tsg/RAN/formal/RAN2/phase-2/cq_test_dataset.json`.

## Design decisions

### Scope of validation

Direct Cypher runs predefined queries from the CQ dataset to check graph loading and relationships. All in-scope CQs must pass. Natural-language answer quality is evaluated separately against the source, retrieval log, and generated answer.

### Sorting rules

| CQ group | Primary sort | Secondary sort |
|----------|--------------|----------------|
| CQ1 — Resolution lookup | Meeting number DESC (latest first) | Agenda ASC, sequence ASC |
| CQ2 — TDoc–Resolution tracing | Meeting number DESC | Sequence ASC |
| CQ3 — Company contributions | Count DESC (highest first) | Company name ASC |
| CQ6 — Trends | Meeting number DESC (latest first) | Meeting name DESC |

> CQ6 trend results are also latest-first. Use chronological order only when the question asks for the earliest results, oldest-first results, or a history. See `docs/capability/answer/standards/query_standards.md` §1.3. At the same meeting number, descending meeting name puts the bis meeting before the regular one.
>
> For CQ6-2, the contribution share is `shareOfLinked = companyCount / linked`. The denominator counts the meeting's Resolution nodes with at least one `REFERENCES` link to a TDoc. The numerator counts those linked to a Huawei TDoc (`count(DISTINCT r2)`). Dividing by all resolutions (`total`) would conflate the company's share with the proportion of resolutions linked to a TDoc. In the recorded RAN2 dataset, 507 of 5,371 resolutions link to a TDoc. At RAN2 #131bis, the total was 73, the linked count was 11, and Huawei's count was 3, giving 27.3%. The query also returns `total` for context.
>
> CQ2-1 matches `{tdocNumber: 'R2-2508373'}`. The earlier expression `'R2-2508373' IN t.tdocNumber` applied `IN` to a string rather than a list, so Neo4j returned a type error (expected List).

## How to interpret selected results

| Item | Notes |
|------|-------|
| UNKNOWN agendas | Some resolutions have no parsed agenda item. Statistics filter these out. |
| Conclusion count | Of 23 conclusions, 19 came from lines marked `Conclusion` and four from cells in the company comments table for the RIL review at RAN2 #109bis-e. Eleven came from #109bis-e alone, which affects trends by meeting. See Spec P2-V02. |
| WorkingAssumption `hasFFS` | The current JSON-LD generator exports FFS/TBD values only for Agreement. WorkingAssumption lacks the exported property, so the loader defaults to `false`. Consult the decision text to determine whether an actual WorkingAssumption includes FFS. |

## Local output files

| File | Purpose |
|------|---------|
| `logs/tsg/RAN/formal/RAN2/phase-2/cq_test_dataset.json` | Dataset of 25 CQs |
| `logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json` | Direct Cypher validation results |

## Related documentation

- [Phase 2 overview](README.md)
- [Step 1 — Report parsing](step1_parsing.md)
- [Step 2 — Neo4j loading](step2_neo4j.md)
- [Phase 2 specification](design-spec/tdoc_ontology_specs(Final_report).md)

## Change log

| Date | Change |
|------|--------|
| 2026-03-31 | Designed the CQ dataset with 18 questions in four categories. |
| 2026-03-31 | Direct Cypher validation recorded 18/18 PASS (100%). |
| 2026-03-31 | The former Text2Cypher path recorded 8/18 PASS. Multi-hop questions were a limitation. |
| 2026-03-30 | Expanded the dataset from 18 to 25 questions, adding counts by type, FFS, company rankings, and time-series questions. |
| 2026-03-30 | Direct Cypher validation recorded 25/25 PASS (100%). |
