# Step-3: CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-2/step3_validation.md)

## Overview

Run Cypher implementations of the 22 competency questions defined in Step 1 §2 of the design specification against the RAN3 Neo4j graph.

## Results at a glance

These results come from the recorded `cq_cypher_results.json`. Run the command below to verify your current database.

| Metric | Value |
|--------|-------|
| Total CQs | 22 |
| **PASS** | **22** |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |
| **Pass rate** | **100%** |

## Results by CQ category

| Category | Count | Result |
|----------|-------|--------|
| CQ1. Resolution lookup | 8 | 8 PASS |
| CQ2. TDoc and resolution traceability | 4 | 4 PASS |
| CQ3. Contributions by company | 4 | 4 PASS |
| **CQ4. Moderator roles** | **3** | **3 PASS** (RAN3 only) |
| CQ6. Trends and comparisons | 3 | 3 PASS (CQ6-3 is RAN3 only) |

## Full CQ list and results

| CQ ID | Question | Rows | Min | Status |
|-------|----------|------|-----|--------|
| CQ1-1 | Which agreements were made at RAN3#121? | 15 | 10 | PASS |
| CQ1-2 | Which conclusions were made at RAN3#94? | 15 | 10 | PASS |
| CQ1-3 | What were the working assumptions at RAN3#112? | 15 | 1 | PASS |
| CQ1-4 | List resolutions under agenda 8.1. | 15 | 10 | PASS |
| CQ1-5 | List Rel-18 resolutions. | 15 | 1 | PASS |
| CQ1-6 | Which resolutions change specification 38.423? | 13 | 1 | PASS |
| CQ1-7 | List resolutions for a given work item. | 10 | 1 | PASS |
| CQ1-8 | Which ten agenda items have the most resolutions? | 10 | 10 | PASS |
| CQ2-1 | Which resolutions reference a given TDoc (the TDoc with the most references)? | 3 | 1 | PASS |
| CQ2-2 | Which TDocs does a given resolution reference (the resolution with the most TDoc references)? | 7 | 1 | PASS |
| CQ2-3 | Verify TDoc references in resolution content. | 5 | 1 | PASS |
| CQ2-4 | Which specifications incorporated a given TDoc? | 10 | 1 | PASS |
| CQ3-1 | What share of ZTE TDocs is linked to resolutions? | 1 | 1 | PASS |
| CQ3-2 | Rank the ten leading companies by resolution contributions. | 10 | 10 | PASS |
| CQ3-3 | Rank major contributors to 38.423. | 10 | 1 | PASS |
| CQ3-4 | Compare ZTE and Huawei contributions. | 2 | 2 | PASS |
| **CQ4-1** | **Who moderated agenda 8.1?** | **10** | **1** | **PASS** |
| **CQ4-2** | **List agenda items moderated by ZTE.** | **15** | **10** | **PASS** |
| **CQ4-3** | **Rank the ten companies by moderation share.** | **10** | **10** | **PASS** |
| CQ6-1 | How many resolutions concern incoming liaison statements under agenda 8.1? List recent meetings first. | 23 | 5 | PASS |
| CQ6-2 | How has ZTE's share of resolutions linked to TDocs changed? List recent meetings first. | 22 | 5 | PASS |
| **CQ6-3** | **How has ZTE's moderation role changed?** List recent meetings first. | **17** | **3** | **PASS** |

## Example CQ queries

### CQ1-1: Agreements at a given meeting

```cypher
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {canonicalMeetingNumber: 'RAN3#121'})
OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
RETURN a.resolutionId, a.content, ai.agendaNumber
ORDER BY ai.agendaNumber, a.sequence
LIMIT 15
```

### CQ4-1: Agenda 8.1 moderator (RAN3 only)

```cypher
MATCH (s:Summary)-[:BELONGS_TO]->(ai:AgendaItem {agendaNumber: '8.1'})
MATCH (s)-[:MODERATED_BY]->(c:Company)
MATCH (s)-[:PRESENTED_AT]->(m:Meeting)
RETURN c.companyName, m.canonicalMeetingNumber, count(s) AS cnt
ORDER BY cnt DESC, c.companyName ASC
LIMIT 10
```

### CQ6-3: ZTE moderation by meeting (RAN3 only)

```cypher
MATCH (s:Summary)-[:MODERATED_BY]->(c:Company {companyName: 'ZTE'})
MATCH (s)-[:PRESENTED_AT]->(m:Meeting)
RETURN m.canonicalMeetingNumber AS meeting, m.meetingNumberInt AS mNum, count(s) AS cnt
ORDER BY mNum DESC, meeting DESC
```

## Sorting rules (design specification §2)

| CQ group | Primary sort | Implementation |
|----------|--------------|----------------|
| CQ1. Resolution lookup | Meeting number descending | `meetingNumberInt DESC` |
| CQ2. TDoc and resolution links | Meeting number descending | `meetingNumberInt DESC` |
| CQ3. Contributions by company | Count descending | `count DESC` |
| CQ4. Moderator roles | Count descending | `count DESC` |
| CQ6. Trends and comparisons | Meeting number descending (latest first) | `meetingNumberInt DESC` |

> CQ6 uses the latest meeting first, including for trends. The words “trend” or “time series” alone do not request ascending order (`docs/capability/answer/standards/query_standards.md` §1.3). For regular and bis meetings with the same number, break ties by descending meeting name.
>
> CQ2-1 and CQ2-2 choose one target before answering. CQ2-1 chooses the TDoc referenced by the most resolutions (recorded as `R3-173338`, three conclusions). CQ2-2 chooses the resolution referencing the most TDocs (recorded as `AGR-123-9.1.7.1-001`, seven TDocs). Break ties by identifier. The earlier queries listed TDocs with at least three references or resolutions referencing at least five TDocs, answering a different question.
>
> CQ3-1 uses TDoc counts for both numerator and denominator. `resolutionLinkedTdocs` counts distinct ZTE TDocs referenced by one or more resolutions (64). The corresponding resolution count (39) is separate in `linkingResolutions`. The prior query returned the number of resolutions as `resolutionLinkedTdocs`.
>
> CQ6-2 defines `shareOfLinked = companyCount / linked`. `linked` counts that meeting's resolutions with any TDoc link. `companyCount` counts that subset linked to a ZTE TDoc. The measured RAN3 graph contained 199 linked resolutions out of 2,922. Dividing by `total` would measure link coverage along with company share.

## Scripts and outputs

| Path | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-2/validation/01_validate_cq_cypher.py` | Run 22 CQs |
| `logs/tsg/RAN/formal/RAN3/phase-2/cq_test_dataset.json` | CQ dataset |
| `logs/tsg/RAN/formal/RAN3/phase-2/cq_cypher_results.json` | Run results |

## Running the check

```bash
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN3/phase-2/validation/01_validate_cq_cypher.py
```

## Related documents

- [Phase-2 overview](README.md)
- [Step-1: Report parsing](step1_parsing.md)
- [Step-2: Neo4j loading](step2_neo4j.md)
- [Phase-2 design specification](design-spec/tdoc_ontology_specs(Final_report).md)

## Revision history

| Date | Change |
|------|--------|
| 2026-04-06 | Implemented 22 CQs and verified 22/22 PASS. |
