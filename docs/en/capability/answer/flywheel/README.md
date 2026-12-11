# Answer improvement cycle (Self-Improvement Flywheel)

**English** · [한국어](../../../../capability/answer/flywheel/README.md)

Use this process to turn feedback on an answer into improvements to retrieval, the ontology, authoring rules, and checks. The aim is to correct the answer and update the rules and checks so that the same kind of problem can be caught on the next question.

If you are new to SPECTRA, run a question of your own first using the [getting started guide](../../../common/process/internal_agent_workflow.md) and the [question-answering guide](../README.md). To improve the result, follow [Section 4](#4-starting-a-new-cycle) and the [step-by-step improvement process](process/flywheel-process.md).

[`lessons/stats.yaml`](../../../../capability/answer/flywheel/lessons/stats.yaml) keeps the accumulated record of lessons and development cycles. Those measurements and the results from the first three cycles below are separate from anything run on a new PC. On a new PC, link your own inputs, source documents, results, and reviews to the record of what actually ran locally.

---

## 1. What this directory is for

This directory manages the **self-improvement cycle for SPECTRA answers**. The `docs/tsg/` tree covers data, the knowledge graph, and the vector database for five working groups (WGs). This directory covers the cycle that creates, evaluates, and improves answers using those components.

**Why it lives in `answer/` instead of at the repository root**

- Documents for producing and retrieving answers belong with the question-answering capability, including this cycle. The permitted subdirectories of `answer/` are listed under `capability/answer` in `KINDS_BY_PATH` in `scripts/common/common/axis.py`.
- The cycle used to live at the repository root because it was described as operating one level above individual capabilities. In practice its inputs are all outputs of question answering, including audits in `cases/`, scores in `evaluation/`, and reports in `reports/`.
- The cycle improves the question-answering capability. Keeping it there gives the evidence and improvement record one home.

Claude Code or Codex in the active session reads the evidence and writes the proposed improvement. Collection, retrieval, and audit scripts support that decision. Embeddings come from the local encoder in the current model profile. See the [connection guide](../../../common/process/internal_agent_guide.md) for approved agents and the [embedding guide](../../../common/process/internal_embedding_guide.md) for choosing or replacing an embedding model. Confirm each change with the relevant checks and independent review, then regenerate the results and link the evidence.

---

## 2. Directory structure

```
docs/capability/answer/flywheel/
├── README.md                     # This guide
├── process/                      # What to do and in what order
│   ├── flywheel-process.md       # Standard step-by-step process
│   └── audit-tools.md            # Audit tool inventory
├── system-architecture/          # Answer system under improvement
│   └── overview.md               # Retrieval, Feature catalog, Q_CONFIG, Rules, and more
├── lessons/                      # Defect types, rules, and statistics recorded in each cycle
└── cycles/                       # Local records created when you run a cycle
    └── cycle-{NN}-{슬러그}-{날짜}/   # defect-fix-log.md, v{N}-evaluation.md, evolution-validation.md
```

The release provides the process, lessons, and architecture. The development repository's `cycles/` records and work cases are retained separately. Create records for your own cycles as described in [Section 4](#4-starting-a-new-cycle) and keep them locally as described in the [backup guide](../../../common/process/internal_backup_guide.md).

The four subdirectories separate the cycle procedure (`process/`), the answer system being improved (`system-architecture/`), the lessons (`lessons/`), and per-cycle records (`cycles/`). Keep this README as the only document at this level so that future documents go into the appropriate category.

---

## 3. Record of the first three cycles (at the close of Cycle 3)

This section preserves design changes and measurements from development. For cumulative records from later cycles, see `cycles` and `cumulative` in [`lessons/stats.yaml`](../../../../capability/answer/flywheel/lessons/stats.yaml).

<details>
<summary>Measurements from the first three improvement cycles and the architecture at the time</summary>

### Cycle 1 (closed)

- **Input**: 14 defects that a standards engineer identified in answers Q1, Q2, and Q3.
- **Result**: v4.1 addressed all 14. The cycle added six system layers, including Ontology v2.0 and v2.1, SHACL, dictionaries, the Feature catalog, the knowledge graph, and ten audit tools.
- **Next step at the time**: Ask the standards engineer to review v4.1. That called for external input beyond what Claude could do directly.
- Details: cycles/cycle-01-q1-q3-2026-05-11/ (historical reference in the development repository, excluded from the release: `docs/capability/answer/flywheel/cycles/cycle-01-q1-q3-2026-05-11`).

### System status at the close of Cycle 3

- Ontology TTL: **v3.0**. The five entity classes became independent classes rather than Section subclasses. The other v2.0 and v2.1 classes remained in place.
- SHACL shapes: 6 (`pyshacl Conforms: True`). Alignment with v3.0 was deferred.
- Domain dictionaries: BASE plus the five RAN dictionaries, v2.x.0. There were 216 `capability_aliases` entries, with all 12 core entries represented (12/12, 100%).
- Feature catalog: **22 features**, including LTM, CPC, and CPAC added in Cycle 2, across five RAN WGs, for **110 Feature nodes**.
- `system_prompt` rules: **26**. Cycle 1 added Rules 1–24. Cycle 2 added Rule 25 on disjoint features and Rule 26 on quoting source text through `items_extracted`.
- Qdrant chunks with `classType`: 48,374 (RRCParameter 5,973, CapabilityItem 1,926, PerfReq 10,760, ConfTest 29,361, Procedure 354).
- Neo4j v3.0 item-level nodes added in Cycle 3: **30,307 entity nodes** (RRCParameter 5,231, CapabilityItem 86, Procedure 220, PerfReq 20,449, ConfTest 4,211). Neo4j kept the v2.x clause-level nodes, with 110 Feature nodes and 30 `disjointWith` relationships.
- Audit tools: **12**. The reference list is in [audit-tools.md](process/audit-tools.md) §1. Cycle 3 added `audit_entity_coverage` and `audit_script_header`.
- Integration tests: 16/16 PASS.
- `audit_entity_coverage` (Cycle 3): **0 violations** across five RAN WGs (E-01 to E-07).
- Four-layer domain vocabulary audit: 4/4 PASS.
- Documentation consistency audit: 11/11 PASS.

### Cycles 1–3

| Cycle | Dates | Input | Defects | Result |
|---|---|---|---|---|
| cycle-01 | 2026-05-11–15 | 14 issues a standards engineer found in Q1, Q2, and Q3 | 14 (Q1 6, Q2 5, Q3 3) | Ontology v2.0 and v2.1, Rules 1–24, ten audit tools. v4.1 addressed all 14 |
| cycle-02 | 2026-05-19 | Two issues in Q4 LTM Rel-18 (D-A and D-B) | 2 (distinguish mutually exclusive features and quote capability source text) | `feature_catalog` v1.2 (22 features and `disjoint_feature_groups`), Rules 25 and 26, and `items_extracted` counts. No regressions in the v5 answer |
| cycle-03 | 2026-05-22–23 | An internal user question about enforcing a one-to-one entity layer | 1 system-level defect | Ontology v3.0 MAJOR (independent entities), 30,307 entity nodes, and Phase J findings (the v3 entity layer automatically detected unsupported material in v2 prose, and Q4 LTM items went from 28 to 25) |

</details>

---

## 4. Starting a new cycle

When someone reviews your answer, work through these steps.

1. **Follow the steps in [flywheel-process.md](process/flywheel-process.md) §2.** Use the [shared flywheel skill](../../../reference/skills/flywheel-cycle/SKILL.md). The Claude Code instructions are at `.claude/skills/flywheel-cycle/SKILL.md`.
2. Link the feedback to your case and run ID. If you need a cycle record directory, create `cycles/cycle-{NN}-{슬러그}-{날짜}/`, using a short slug and the date. Keep existing lesson IDs and measurements separate from your new local run.
3. At step ⑦, follow its table in `flywheel-process.md`. Update the relevant documents for every changed area and run `python3 scripts/common/data-integrity/audit_docs_consistency.py --strict`.
4. When the cycle ends, update `cycles` in `stats.yaml` according to the procedure. Link the actual regenerated results, checks, and independent review. This README's §3 remains a record of development at the time.

---

## 5. Related documents

**In this directory**

- [flywheel-process.md](process/flywheel-process.md) — The standard procedure for an improvement cycle.
- [audit-tools.md](process/audit-tools.md) — The audit tool inventory.
- [system-architecture/overview.md](system-architecture/overview.md) — The answer system architecture.

**Instructions for using the current release**

- [Getting started guide](../../../common/process/internal_agent_workflow.md) — Choose the installation, data scope, capability, and extension path.
- [User manual](../../../common/process/internal_user_manual.md) — Task packs, approved agents, and how to confirm whether the work is complete.
- [Ontology extension guide](../../../common/process/internal_ontology_guide.md) — Properties, relationships, checks, and regeneration.

<details>
<summary>Operations and memory references from the development repository</summary>

These document names and memory keys preserve historical context. Use the current release instructions above for work on a new PC.

**Other directories**

- `docs/common/process/spectra_operations_rulebook.md` §4.4 — Self-Improvement Flywheel operating rules.
- `docs/common/process/spectra_operations_rulebook.md` §4.4 and `docs/capability/answer/flywheel/lessons/` — The release operating rules and canonical lesson records. Keep past development measurements separate from each PC's build results.
- This directory moved here from `docs/common/`. See the Git history.

**Operating rules that still apply**

- `AGENTS.md` §1.2 — Use a company-approved agent for LLM work and a local model for embeddings.
- `scripts/capability/answer/answer_pipeline/system_prompt.md` Rules 21 and 22 and `docs/common/process/spectra_operations_rulebook.md` §4.3 — Use all four layers of domain vocabulary.
- `docs/capability/answer/flywheel/lessons/taxonomy.yaml` and `process/flywheel-process.md` — A model's self-evaluation is not a ground-truth answer. A single LLM judgement does not settle correctness.

</details>
