# Standard procedure for the answer improvement cycle (Flywheel)

**English** · [한국어](../../../../../capability/answer/flywheel/process/flywheel-process.md)

This guide covers the steps, outputs, and tools for improving an answer after receiving feedback. The procedure in `.claude/skills/flywheel-cycle/SKILL.md` uses the same step numbers.

---

## 1. Purpose

Trace defects identified in feedback to their causes in the authoring rules, audit tools, retrieval code, dictionaries, or knowledge graph. Record fixes in the lesson repository (`../lessons/`) so they can inform diagnosis and generation in later cases. See `../lessons/stats.yaml` for what each cycle added.

---

## 2. Steps

```
① Confirm the defect list
      ↓
② Diagnose the root cause
      ↓
③ Fix the relevant system layers
      ↓
④ Regenerate answers
      ↓
⑤ Run automated audits
      ↓
⑥ Independently derive findings and run a self-evaluation
      ↓
⑥a Check for regressions ── Stop here if any appear
      ↓
⑦ Update related documents and check consistency
      ↓
⑧ Seek external review ── If new feedback arrives, return to ①
      ↓
⑨ Update the lesson repository
```

Steps ⑤ and ⑥ look at an answer in isolation. Step ⑥a separately checks whether it regressed relative to the previous answer.

---

## 3. Outputs, tools, and checks by step

### ① Confirm the defect list

- **Input**: Review notes or a message from a standards engineer.
- **Output**: A list with one line per defect saying where it occurs, what is wrong, and why.
- **Record**: `docs/capability/answer/flywheel/cycles/cycle-{NN}-{슬러그}-{날짜}/defect-fix-log.md`. Use the next cycle number after the last one in `stats.yaml`.

### ② Diagnose the root cause

Work through five actions for each defect.

- **α Measure the current state** — Scan the full relevant scope to establish what is missing and where. Record what you actually found.
- **β Fix the symptom** — Apply the code or data change at ③.
- **γ Find the cause** — Identify why it occurred and which layer is responsible.
- **δ Prevent recurrence** — Add checks, gates, or self-checks at ③.
- **ε Record what changed** — Update the lesson repository and authoring rules at ⑦ and ⑨.

Assign the root cause to one of the five layers.

| Layer | Responsibility |
|---|---|
| L1 | Code, including code that is never called |
| L2 | Fields passed from retrieval to synthesis |
| L3 | Authoring rules (`system_prompt.md`) |
| L4 | Domain vocabulary in the dictionaries |
| L5 | Knowledge graph (Neo4j labels and Feature instances) |

Look in `taxonomy.yaml` and `patterns.yaml` for this category first. If it exists, start by asking why the previous fix did not catch this instance.

### ③ Fix the relevant system layers

Changes can affect eight areas.

| # | Area | Location |
|---|---|---|
| 1 | Ontology TTL | `ontology/schema/tdoc-ontology.ttl` |
| 2 | SHACL constraints | `ontology/schema/tdoc-ontology-shapes.ttl` |
| 3 | Domain vocabulary | `ontology/config/domain_synonyms_*.json` and the WG dictionaries |
| 4 | Feature catalog | `ontology/config/feature_catalog.yaml` |
| 5 | Authoring rules | `scripts/capability/answer/answer_pipeline/system_prompt.md` |
| 6 | Retrieval code | `retrieve.py` and related tools in `scripts/capability/answer/answer_pipeline/` |
| 7 | Per-question cross-WG settings | Cross-WG seeds for each question |
| 8 | Qdrant and Neo4j data | Payload `classType`, Section labels, and Feature instances |

- Consult `fix_recipes.yaml` first if it already contains a fix for the category.
- Apply both the symptom fix (β) and a check for recurrence (δ).
- The active session decides on technical changes that alter meaning, including rules, gates, ontology classes and relationships, and verification procedures. Under AGENTS.md §3.1, compare the evidence and impact and verify the decision through execution, counterexamples, and regression checks.

### ④ Regenerate answers

- **Case answers** (`docs/capability/answer/cases/…`): Regenerate using the regeneration procedure in `/spectra-answer`. Keep the previous answer intact, as required by Rule 35. Include each reported issue as a new probe.
- **Local case regression comparison**: Save the previous answer outside the case in `logs/capability/answer/flywheel/<사이클ID>/previous/` and keep it closed during regeneration. After regenerating and reviewing the answer, save its comparison copy in `current/` for the same run. Keep the case's usual evidence ledger, audit, and final hash records.
- **Benchmark answers**: Use this branch only if you separately maintain development evaluation data. Regenerate answers in `docs/capability/answer/evaluation/answers/spectra_v{N}_{라벨}/`. Local case comparison is the default. If you use a benchmark, retain the previous directory as the baseline for ⑥a.
- Follow the approved model call policy in AGENTS.md §1.2 for answer synthesis. Generate embeddings locally with a model registered in `scripts/common/common/embedding_registry.py`. The default is the pinned `BAAI/bge-m3`. For a model change, follow the [embedding guide](../../../../common/process/internal_embedding_guide.md) for profiles, file verification, and migration to a separate collection. Use the same model, revision, and profile processing rules for document text and queries.

### ⑤ Run automated audits

- Full integrity suite: `python3 scripts/common/data-integrity/run_all_integrity_checks.py --strict`. The tests called by this runner define the suite.
- Answer audit: Run `audit_answer.py --all` and `test_retrieve.py`. For regenerated case answers, also run the commands in `/spectra-answer` Stage 7.
- See [audit-tools.md](audit-tools.md) for each tool's scope.
- Check that commands exit with code 0 and that every individual check passed. Keep actual output in the cycle directory. Automated checks apply registered rules. The next step independently reviews the technical meaning of the answer.

### ⑥ Independently derive findings and run a self-evaluation

- **Independent derivation**: Give a new agent the question and standards text, without showing the regenerated answer or original feedback. The agent independently derives the verdict and the values that determine it (completion criteria in `system_prompt` §0.8). Retain the finding if the two agree. If they disagree, treat the discrepancy as counterevidence and return to ②. If the decisive values cannot be found, record that the verdict could not be determined.
- **Six-axis scoring (0–5)**: A1 accuracy, A2 coverage, A3 citation integrity, A4 hallucinations, A5 cross-document links, and A6 lifecycle.
- **Status per defect**: Fully resolved, partly resolved, disclosed as a limitation, or unresolved.
- Label this evaluation at the top of its document as a self-evaluation by the same system. It is not ground truth. Keep that label out of the answer body and put it in the answer's audit trail instead (Rule 24).
- **Record**: `v{X}-evaluation.md` in the cycle directory.

### ⑥a Check for regressions

```
python3 scripts/capability/answer/answer_pipeline/evaluate_evolution.py \
    --prev-dir <직전 답변 디렉토리> --curr-dir <이번 답변 디렉토리> \
    --output <사이클 디렉토리>/evolution-validation.md --strict
```

Replace the placeholders with the previous answer directory, current answer directory, and cycle directory, respectively.

- Compare metrics for the previous and current answers and check whether earlier defect patterns recur. The tool's `METRIC_MEANINGS` defines the metric list.
- The default regression patterns are in `docs/capability/answer/standards/answer_regression_patterns.yaml`.
- For local cases, point `--prev-dir` and `--curr-dir` to the comparison directories from ④. Put only answer bodies in those directories. Use matching filenames for the same question and distinguish multiple cases by case ID or an equivalent convention. The tool matches on the same `q<N>` prefix or filename. Confirm the number of actual pairs.
- A single regression stops the cycle before ⑦.
- The metrics are proxies. They are not proof of answer quality and do not replace external review at ⑧.

### ⑦ Update related documents and check consistency

Update every applicable item below for each area that changed at ③. This carries a one-time fix into future work.

| Changed area | Update or check alongside it |
|---|---|
| Ontology TTL | Affected specification documents, baselines in phase READMEs, relevant checks, lessons under `docs/capability/answer/flywheel/lessons/`, and local change and verification records |
| Domain vocabulary | Confirm the `audit_capability_mapping_coverage.py` baseline and pass the four-layer audit |
| Feature catalog | Pass `validate_feature_catalog.py` and retrieval integration checks, and synchronize Neo4j loads |
| Qdrant payload | Baselines in phase 6–9 READMEs and zero regressions from `audit_classtype_coverage.py` |
| Neo4j labels | Phase 3 specification, zero regressions from `audit_classtype_coverage.py`, and per-WG synchronization in Neo4j |
| New authoring rule | Add an enforcement check to `audit_answer.py`, add a self-check entry, and update `rule_registry.yaml` |
| Authoring rules changed without a new gate | Lesson entry, `stats.yaml` cycle entry, and the affected rule documents (`system_prompt`, `CLAUDE.md`) |
| Regenerated answer | Per-defect resolution table and differences from the previous answer |
| New audit tool | Connect it to `run_all_integrity_checks.py` and update [audit-tools.md](audit-tools.md) |

> Record changes to the authoring rules in the lesson repository even when they do not need a new gate. Avoid checks tailored to a single answer, but preserve the evidence that the next cycle needs for diagnosis. Give a new defect category a new ID. Add `refined_in` when refining an existing category. Record both types of change at ⑨.

### ⑧ Seek external review

- The user sends the regenerated answer and cycle results, including the per-defect resolution table and remaining limitations, to the standards engineer.
- Start another cycle at ① if new feedback arrives.

### ⑨ Update the lesson repository

- `taxonomy.yaml` — Assign an R ID to a new category or add `refined_in` to an existing one.
- `patterns.yaml` and `fix_recipes.yaml` — Record the symptom pattern and the verified fix. Put ineffective fixes in `antipatterns.yaml`.
- `rule_registry.yaml` — Update the mapping between a new or changed rule and its R number.
- `stats.yaml` — Add this cycle's entry.

---

## 4. Cycle records

- The `cycles:` entries in [`../lessons/stats.yaml`](../../../../../capability/answer/flywheel/lessons/stats.yaml) are the canonical list of cycles, what triggered them, new R/P/FR IDs, and cumulative measurements.
- Use `cycles/cycle-{NN}-{슬러그}-{날짜}/` with the standard files `defect-fix-log.md`, `v{N}-evaluation.md`, and `evolution-validation.md`.
- In the development record, Cycles 01–08 and 32 have their own directories. Other cycles are recorded only in `stats.yaml`.
- Preserve each cycle directory as a record of what happened at the time.

---

## 5. Related operating documents

- [README.md](../README.md) — The flywheel directory guide.
- [audit-tools.md](audit-tools.md) — Audit tool inventory.
- [`../lessons/`](../lessons/README.md) — Lesson repository.
- [Operating rulebook](../../../../common/process/spectra_operations_rulebook.md) — Rules for building the corpus and answering questions.
- `AGENTS.md` §1.2 and Rules 21 and 22 in `scripts/capability/answer/answer_pipeline/system_prompt.md` cover approved agents, local embeddings, and domain vocabulary. Neither self-evaluation nor a single LLM judgement is ground truth. Link independent review and regression evidence to `docs/capability/answer/flywheel/lessons/taxonomy.yaml` and the corresponding verification steps in this guide.
