# Cypher query standards

**English** · [한국어](../../../../capability/answer/standards/query_standards.md)

> **Core rule**: Use newest-first (`DESC`) for chronological sorting by default.

---

## 1. Sort order

### 1.1 Default to newest first

| Sort by | Direction | Example |
|----------|------|------|
| Meeting number | `DESC` | `ORDER BY m.meetingNumberInt DESC` |
| Document number | `DESC` | `ORDER BY t.tdocNumber DESC` |
| CR number | `DESC` | `ORDER BY cr.tdocNumber DESC` |
| Date | `DESC` | `ORDER BY n.date DESC` |

### 1.2 Why

- **Make recent records easy to find.** Unless the question asks otherwise, show recent meetings and documents first.
- **Keep display order separate from normative applicability.** Check the relevant edition, release, and approval evidence to establish whether a decision applies.
- **Keep ordering predictable.** Follow the same direction across queries.

### 1.3 When to make an exception

Use `ASC` (oldest first) when the question explicitly asks for one of the following.

| Exception | Example question |
|----------|----------|
| Oldest first | “Show me the oldest agreements first.” |
| The history | “How did this technology develop over time?” |
| From the beginning | “Start with the first agreement, then go in time order.” |
| The early discussion | “Show the initial discussions.” |

“Chronological order” alone still means newest first in this project. Use `DESC` unless the user indicates otherwise.

---

## 2. Code standards

### 2.1 Required comment

Every `ORDER BY` must have a comment that explains the direction.

```cypher
// Newest first: use DESC unless the question explicitly asks otherwise.
ORDER BY m.meetingNumberInt DESC
```

### 2.2 Disallowed patterns

```cypher
// Incorrect: ASC without a reason from the question.
ORDER BY m.meetingNumberInt ASC

// Incorrect: no comment explaining the sort direction.
ORDER BY m.meetingNumberInt DESC
```

### 2.3 Correct patterns

```cypher
// Default: newest first.
ORDER BY m.meetingNumberInt DESC

// Exception: the question explicitly asks for the history.
ORDER BY m.meetingNumberInt ASC
```

### 2.4 Aggregate with `WITH` and return the sort key

When a `RETURN` aggregates rows, its `ORDER BY` can see only values exported by that `RETURN`. Neo4j rejects an order that refers directly to a property of the earlier variable (`m`).

```
SyntaxError: In a WITH/RETURN with DISTINCT or an aggregation,
it is not possible to access variables declared before the WITH/RETURN
```

```cypher
// Incorrect: accesses the original variable after aggregation.
RETURN m.meetingNumber AS meeting, count(a) AS cnt
ORDER BY m.meetingNumberInt DESC

// Aggregate with WITH and return the sort key.
WITH m, collect(DISTINCT a) AS agreements
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount
// Newest first.
ORDER BY meetingOrder DESC
```

### 2.5 Return sample IDs with aggregate values

A count alone gives the answer nothing to cite. Return a few representative evidence IDs with the count.

```cypher
// Count alone.
RETURN m.meetingNumber AS meeting, count(a) AS agreementCount

// Count with sample IDs.
WITH m, collect(DISTINCT a) AS agreements
RETURN m.meetingNumber AS meeting,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..5] AS sampleAgreements
```

### 2.6 Keep synthesis steps as broad as the earlier steps

For a multi-step workflow CQ, narrowing the filters in the synthesis or summary step can leave only one or two rows and too little evidence to cite. Use the same breadth as the preceding steps.

```cypher
// Narrower than the preceding steps.
WHERE a.content =~ '(?i).*CSI.?port.*'
  AND a.content =~ '(?i).*(128|64).*'

// Same breadth as the preceding steps.
WHERE a.content =~ '(?i).*(CSI|port|128|64).*'
  AND (a.content CONTAINS 'port' OR a.content CONTAINS 'CSI')
```

---

## 3. Validation

### 3.1 Preflight check

`scripts/common/cq/workflow/validate_workflow_cq.py` checks workflow competency questions (CQs). If a Cypher step uses `ORDER BY ... ASC` and the step's question does not contain an allowed keyword below, the script adds a sorting warning. A flagged step appears under items to fix in the validation report even when its count passes. See [`cq_validation_workflow.md`](../../../tsg/build/standards/cq_validation_workflow.md) for the procedure.

### 3.2 Allowed keywords

A question containing any of the following literal keywords permits `ASC`. Matching ignores case.

- `오래된`, `역사`, `히스토리`, `history`, `처음`, `초기`, `시작`, `발전 과정`, `earliest`, `oldest`, `first`

---

## 4. Where the checks apply

### 4.1 Covered scripts

| Query location | Runner | Automated sort check |
|----------|------|------|
| Workflow CQs in `scripts/common/cq/workflow/workflow_cypher_queries.py` | `scripts/common/cq/workflow/validate_workflow_cq.py` | Yes (§3.1) |
| Phase CQs in each `cq_test_dataset*.json` | The CQ validation scripts under `scripts/tsg/RAN/formal/RAN{N}/phase-*/validation/` | No |

### 4.2 When writing a query

1. Use `DESC` by default in `ORDER BY`.
2. Add a comment explaining the direction.
3. If you need `ASC`, confirm that the question supports the exception.
4. Confirm the preflight check passes.

---

## 5. References

- [CLAUDE.md](../../../reference/CLAUDE.md) — Project guide.
- [naming_conventions.md](../../../common/standards/naming_conventions.md) — Naming conventions.

---

**Change history**

| Date | Version | Change |
|------|------|----------|
| 2026-02-06 | v1.0 | Established the newest-first default |
