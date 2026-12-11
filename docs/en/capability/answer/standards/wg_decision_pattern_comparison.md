# How five WGs record decisions (Phase 1 status and Phase 2 Resolution)

**English** · [한국어](../../../../capability/answer/standards/wg_decision_pattern_comparison.md)

The five WGs use different formats for decisions in their final meeting reports. This comparison helps choose which graph nodes or properties to query when writing a competency question (CQ).

The counts and meeting samples below are development measurements recorded in [Section 7](#7-history-of-the-investigation). For the current data scope and parsing results, refer to each WG's Phase 1 and Phase 2 READMEs. When writing a CQ, check both the disposition of each TDoc and the separate decision nodes.

---

## 1. Main finding

Decision information appears in two places.

- **Phase 1 `Tdoc.status`** records the disposition of each TDoc, such as a decision line indicating that the submitted document was agreed.
- **Phase 2 `Resolution` nodes** (`Agreement`, `Conclusion`, `WorkingAssumption`) capture dedicated sections or lists beginning with a heading such as `Agreement:`.

The share of decisions reported in each format varied by WG in the measured meeting reports.

## 2. Measured decision distribution across five WGs

| WG | TDocs | Agreed | Revised | Noted | Phase 2 Resolution | Pattern |
|---|---|---|---|---|---|---|
| RAN1 | 123,676 | 4,008 (3%) | 8,318 (7%) | 21,551 | 24,710 (Agr 21K, Con 2.7K, WA 949) | **Mostly dedicated headings** |
| RAN2 | 117,756 | 9,016 (8%) | 12,786 | 21,986 | 3,773 (Agr 3,413, Con 171, WA 189) | Mostly dedicated headings |
| RAN3 | 49,557 | 5,975 (12%) | 8,988 | 15,367 | 1,869 (Agr 1,192, Con 537, WA 140) | **Mixed** |
| RAN4 | 163,476 | 16,528 (10%) | 20,471 | 51,568 | 1,985 (Agr 1,905, Con 77, WA 3) | **Mostly tied to TDocs** |
| **RAN5** | **62,069** | **30,950 (50%)** | 17,785 | 4,880 | **83 (Conclusion only)** | **Strongly concentrated in TDocs** |

## 3. Samples by meeting (final report text)

| WG | Meetings sampled | `Agreement:` headings | `Conclusion:` headings | `Decision:` lines |
|---|---|---|---|---|
| RAN1 | #99 | 363 | 28 | 135 |
| RAN2 | #99bis | 62 | 0 | 0 |
| RAN3 | #99Bis | 16 | 0 | **919** |
| RAN4 | #100–#103 | **0** | 0 | **982–1,192** |
| RAN5 | #99 | 1 | 0 | **644** |
| RAN5 | #100 | 0 | 0 | **653** |

RAN3, RAN4, and RAN5 primarily used TDoc-level `Decision:` lines in these samples, with few sections using dedicated headings. RAN1 primarily used headings and also included some decision lines. The RAN2 sample used headings without separate decision lines.

## 4. What to query when writing a CQ

### 4.1 RAN1: Many decisions represented as Resolution nodes

```cypher
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {meetingNumber: 'RAN1#100'})
RETURN count(a)
```

### 4.2 RAN5: Tdoc.status predominated in the samples

```cypher
// Check counts for each type of Resolution.
MATCH (r:Resolution)-[:MADE_AT]->(m:Meeting {meetingNumber: 'RAN5#100'})
RETURN labels(r) AS types, count(r) AS resolutionCount

// Check dispositions at the TDoc level.
MATCH (t:Tdoc {status: 'agreed'})-[:PRESENTED_AT]->(m:Meeting {meetingNumber: 'RAN5#100'})
RETURN count(t)
```

The two queries count different units. Confirm current counts and the substance of decisions against the results and the original meeting records.

### 4.3 RAN3 and RAN4: Check both representations

- Some meetings recorded decisions under `Agreement` headings, which map to `Resolution` nodes.
- Many meetings used `Decision:` lines, represented as `Tdoc.status`.
- Query both locations for CQs.

## 5. Decision formats used in the sampled reports

| WG | Technical area | Meeting report format |
|---|---|---|
| RAN1 (PHY/L1) | Algorithms and signaling | Dedicated `Agreement` headings and paragraphs describing outcomes |
| RAN2 (RRC) | Protocols | Dedicated `Agreement` headings, similar to RAN1 |
| RAN3 (NG-RAN signaling) | Interface procedures | Mainly TDoc-level `Decision:` lines |
| RAN4 (RF/EMC) | Measurements and testing | Mainly `Decision:` lines with attached tables |
| RAN5 (test specifications) | Conformance testing | Mainly `Decision:` lines (50% of TDocs marked agreed) |

For RAN5, `agreed` is the disposition of a TDoc concerning a test specification. Query the `agreed` rate and `Resolution` count separately because they measure different units. Verify the substance of a standards decision in the TDoc and meeting report text.

## 6. Historical Phase 2 documentation and current references

The following list records what the Phase 2 documentation showed at the time of the comparison. For current parse and load counts, see the Phase 2 READMEs for [RAN1](../../../tsg/RAN/formal/RAN1/phase-2/README.md), [RAN2](../../../tsg/RAN/formal/RAN2/phase-2/README.md), [RAN3](../../../tsg/RAN/formal/RAN3/phase-2/README.md), [RAN4](../../../tsg/RAN/formal/RAN4/phase-2/README.md), and [RAN5](../../../tsg/RAN/formal/RAN5/phase-2/README.md).

- RAN1: 21K Agreement, 2.7K Conclusion, and 949 WA nodes, mainly extracted from headings.
- RAN2: 3.4K Agreement and 171 Conclusion nodes (8 headings and 163 inline mentions).
- RAN3: 1.2K Agreement and 537 Conclusion nodes (88% concentrated in three meetings). A Summary class was added.
- RAN4: 1.9K Agreement and 77 Conclusion nodes, with Agreement predominating.
- RAN5: 83 Conclusion nodes. The parser also extracted Discussion text. No Agreement or WA nodes were recorded.

This comparison provides historical context and guidance for writing CQs across the five WGs.

## 7. History of the investigation

- 2026-04-29: A user asked why there were so few RAN5 Resolution nodes. The development team traced the difference to how the WG recorded decisions and how the parser represented them. Most were captured through `Tdoc.status` (about 30K agreed out of 62K TDocs). The investigation produced this cross-WG comparison.
