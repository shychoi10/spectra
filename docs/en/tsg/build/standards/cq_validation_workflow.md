# Preflight checks for workflow questions and Cypher

**English** · [한국어](../../../../tsg/build/standards/cq_validation_workflow.md)

Use this procedure to check competency questions (CQs) the system should be able to answer, along with their Cypher queries.

> This preflight runs workflow questions and Cypher against the RAN1 knowledge graph. Vector search uses separate phase CQs with independently chosen expected results. See the [search evaluation guide](../known-limitations/vdb_semantic_search_evaluation.md) for the distinction in purpose and criteria.

---

## Process overview

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│ 1. Design   │ →  │ 2. Run      │ →  │ 3. Diagnose │ →  │ 4. Run      │
│  questions  │    │  preflight  │    │  zero rows  │    │  again      │
└─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘
```

---

## Step 1: Design questions

### 1.1 Create the workflow JSON

Add questions to the `workflows` array in `logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json`. Here is one illustrative element.

```json
{
  "workflow_id": "WF_EXAMPLE",
  "name": "Example workflow",
  "level": "...",
  "persona": "Hardware engineer",
  "scenario": "Review the standard before implementing PDCCH blind decoding",
  "questions": [
    {
      "step": 1,
      "question": "List the standardization agreements on PDCCH blind decoding",
      "expected_output": "Agreements on PDCCH blind decoding"
    }
  ]
}
```

Put each step's evidence query in `WORKFLOW_CYPHER_QUERIES[workflow_id][step]` in `scripts/common/cq/workflow/workflow_cypher_queries.py`. The workflow and Cypher keys must correspond one to one. On a mismatch, the Step 2 validator exits 2 before connecting to the knowledge graph.

### 1.2 Design principles

| Principle | Application |
|:-----|:-----|
| **Confirm data scope** | Check that the required material is in scope. Distinguish unavailable material from search and query defects. |
| **Expand domain vocabulary** | Map user language to terms actually used in the TS. |
| **Use a natural number of steps** | Let the scenario determine the sequence rather than imposing four steps. |
| **Design for a persona** | Base questions on a real user role. |

---

## Step 2: Run preflight validation

### 2.1 Command

From the repository root, select your installation's virtual environment and pass the JSON you prepared.

```bash
PY="$PWD/scripts/common/bootstrap/.venv-cpu/bin/python" # CPU profile
# For a GPU installation, use the GPU virtual environment instead.
# PY="$PWD/scripts/common/bootstrap/.venv/bin/python"
"$PY" -B scripts/common/cq/workflow/validate_workflow_cq.py \
  logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json
```

Without an argument, the command uses the JSON path above. It runs Cypher against the RAN1 knowledge graph and overwrites `logs/common/cq-workflow/cq_validation_report.md`. A FAIL or ERROR causes exit 1.

### 2.2 Result criteria

| State | Condition | Meaning |
|:-----|:-----|:-----|
| PASS | At least 3 rows | Sufficient rows for preflight. |
| WARN | 1–2 rows | Investigate the result. |
| FAIL | 0 rows | **Correction required.** |
| ERROR | Query execution failure | Diagnose syntax, permissions, connection, or another reported cause. |

Regardless of row count, `ORDER BY ... ASC` can trigger a sort warning. Reverse chronological order (`DESC`) is the default for time-based results under [the query standards](../../../capability/answer/standards/query_standards.md). The warning is suppressed when the question contains markers of historical or early results, such as `오래된`, `역사`, or `처음`. A warning appears under items to fix even when the step otherwise passes.

### 2.3 Illustrative output

```
Validation in progress: WF_HW_PDCCH
  Step 1: PASS 15 rows — OK
  Step 2: PASS 20 rows — OK
  Step 3: FAIL 0 rows — revise the query or question

Saved report: logs/common/cq-workflow/cq_validation_report.md
```

---

## Step 3: Diagnose zero-result items

### 3.1 Identify causes

| Cause | Example | Response |
|:---------|:-----|:------|
| **Terminology mismatch** | Searching for `beam` yields no rows. | Expand to terms such as TCI, QCL, and spatial. |
| **Data absence** | No records match the intersection of CSI, Samsung, and cross-spec criteria. | Record the gap for the original question and consider a wider collection scope or a separate question. |
| **Query error** | A relationship or property name is misspelled. | Check the TTL schema. |

### 3.2 Expand domain terms

From the repository root, add `scripts/tsg/RAN/domain-vocab/` to your import path. The current WG dictionary determines the returned terms.

```python
import sys
sys.path.insert(0, "scripts/tsg/RAN/domain-vocab")
from domain_utils import expand_search_term, get_ts_terms

# Look up standard terms for a user phrase
print(get_ts_terms("beam"))
# → ['TCI', 'QCL', 'spatial relation', 'CSI-RS', 'SSB', ...]

# Expand a Cypher regex, escaping each term with re.escape
pattern = expand_search_term("beam")
# → "(beam|TCI|QCL|spatial\ relation|CSI\-RS|SSB|...)"
```

### 3.3 Choose a correction

| Change | When | Example |
|:-----|:-----|:-----|
| **Revise the query** (`workflow_cypher_queries.py`) | Terms do not match. | Change `=~ '(?i).*beam.*'` to `=~ '(?i).*(TCI\|QCL).*'`. |
| **Design a separate question** (workflow JSON) | A wider scope also serves the user's task. | Preserve the record of missing data for the original question and add a separate question about all Samsung CRs. |

---

## Step 4: Rerun preflight

After applying the correction, rerun the same preflight.

```bash
"$PY" -B scripts/common/cq/workflow/validate_workflow_cq.py
```

**Exit criteria.** FAIL or ERROR produces exit 1. PASS and WARN alone produce exit 0. Review any WARN and sort warning in context and judge whether the actual workflow question is answered. This exit code does not determine phase-wide CQ completion.

### Return conditions for Cypher-based CQs

WG validators run phase-specific CQs from `scripts/common/bootstrap/seeds/formal-cq/`. Cypher validators use `cq_anchor_guard.py` independently of the preflight workflow above to check IDs, schema, document roles, and declared result conditions. Vector retrieval CQs follow their own search metrics and pass criteria. For Cypher, check both that rows exist and that they contain the requested values.

| CQ field | Check |
|:--------|:----------|
| `nonzero_columns` | Every named column must have a truthy value in at least one row. |
| `nonnull_columns` | Every row must contain all named columns and each named value must be non-`null`. |
| `equal_columns` | For column pairs such as `[["linked", "total"]]`, each row must contain numerically typed values of the same type and value. Reject booleans, strings, missing values, `null`, and non-finite floats. |
| `true_columns` | For columns such as `["found"]`, the value must be boolean `True` in every row. |

Violations of `equal_columns` and `true_columns` record the CQ ID and result row number. The validator also includes sample query rows as example answers in its report. Empty-result acceptance depends on its row-count contract, such as `expected_min_rows`.

`absent_by_design` is a separate contract for entities intentionally left outside a given WG's load. For example, RAN1 `P3-S8-CQ06` checks the absence of RRCParameter as a diagnostic. The corresponding RAN2 and RAN3 CQ requires specific IEs to exist using `true_columns`. Read the WG load scope and question definition together.

---

## Lessons learned

### Issue 1: No results for `beam`

**Observation.** Searching for `beam` alone in the checked titles and query scope returned zero rows.
**Change.** Expand domain synonyms (`TCI|QCL|spatial|CSI-RS`).
**Category.** Query correction and system improvement.

### Issue 2: No results for Samsung CSI cross-spec CRs

**Cause.** The 42 Samsung CSI CRs and 83 cross-spec CRs in the observed sets did not intersect.
**Change.** Designed a separate, broader workflow asking for the top ten cross-spec CRs from Samsung. Interpret it independently of the original CSI intersection.
**Category.** Workflow redesign.

---

## Related files

| Component | Path |
|:---------|:-----|
| Preflight validator | `scripts/common/cq/workflow/validate_workflow_cq.py` |
| Per-step Cypher | `scripts/common/cq/workflow/workflow_cypher_queries.py` |
| Domain term utilities | `scripts/tsg/RAN/domain-vocab/domain_utils.py` |
| Synonyms | `ontology/config/tsg/RAN/formal/{WG}/domain_synonyms.json` (RAN1 by default), merged in `ontology/config/domain_synonyms_merged.json` |
| Validation report | `logs/common/cq-workflow/cq_validation_report.md` |
| Workflow data | `logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json` |

---
