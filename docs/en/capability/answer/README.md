# Standards Q&A with SPECTRA

**English** · [한국어](../../../capability/answer/README.md)

Find standards, meeting, and email evidence relevant to your question in your local knowledge graph (KG) and vector database (VDB). An approved agent reads the evidence and writes the answer. The answer includes retrieval records, a ledger linking claims to evidence, and review results, so you can check which sources and versions it uses.

If this is your first run, select your installation and data scope with the [agent workflow](../../common/process/internal_agent_workflow.md). Then follow [sections 4–6 of the user manual](../../common/process/internal_user_manual.md#4-create-the-first-question-file-and-task-pack) to prepare a question file, create a task pack, run your approved agent, and check completion. Assign a fresh ID to each question and keep the results as a [local case](cases/README.md).

SPECTRA includes three example workflows: **Q&A, feature planning, and reports**. Learn the retrieval and review practices below, then use the [guide to developing your own workflows](../../common/process/internal_agent_workflow.md#7-develop-your-own-features-from-the-provided-examples) to add question types, analysis workflows, or skills.

| Document type | Location | Contents |
|---|---|---|
| Standards | [`standards/`](../../../capability/answer/standards) | Retrieval and quality standards listed below |
| Report guides | [`reports/`](reports/report_catalog.md) | Writing guides and generation code for each report type |
| Local question cases | [`cases/`](cases/README.md) | Starter instructions for connecting questions, answers, audit ledgers, and retrieval records. Each PC creates its own cases |
| Improvement cycle | [`flywheel/`](flywheel/README.md) | How to use feedback to improve retrieval, rules, and checks, with lessons already learned |

See the [capability documentation index](../README.md) for the organization of related work. Keep personal questions, answers, originals, and retrieval evidence locally. The [backup guide](../../common/process/internal_backup_guide.md) covers preservation and recovery.

For answer-writing rules, follow [`system_prompt.md`](../../reference/scripts/capability/answer/answer_pipeline/system_prompt.md) §0 and [`flywheel/lessons/taxonomy.yaml`](../../../capability/answer/flywheel/lessons/taxonomy.yaml).

To maintain an existing answer or diagnose an applicability condition, follow the source linking, review, and revision procedure in [section 6.1 of the user manual](../../common/process/internal_user_manual.md#evidence-workflows).

<details>
<summary>How cases and evaluations were organized in the development checkout</summary>

The development environment kept real question cases in `sr_standards_board/` (`RAN1_case/` and `RAN2_case/`), `CP_modem_team/`, and `CP_SW_team/`. The `evaluation/` directory held questions, different WGs' answers and assessments, and feedback under `answers/`, `evaluations/`, `questions/`, and `feedback/`. The distribution provides instructions for creating fresh cases and excludes those development questions, answers, and evaluation files.

</details>

## standards/ — Q&A standards

| File | Contents |
|---|---|
| [`query_standards.md`](standards/query_standards.md) | Cypher query standards, including newest-first descending sorts where appropriate |
| [`cross_wg_retrieval.md`](standards/cross_wg_retrieval.md) | Cross-WG retrieval policy using the topic/WG matrix and the collection's `wg` field |
| [`english_canonical_retrieval.md`](standards/english_canonical_retrieval.md) | Policy for mapping search terms to canonical English forms |
| [`wg_decision_pattern_comparison.md`](standards/wg_decision_pattern_comparison.md) | Comparison of decision-making across five WGs |
| [`answer_regression_patterns.yaml`](../../../capability/answer/standards/answer_regression_patterns.yaml) | Patterns for detecting answer regressions |

## reports/ — Report writing guides

The [report catalog](reports/report_catalog.md) lists the guides and generation scope for each type. Generation code is under [`scripts/capability/answer/reports/`](../../../../scripts/capability/answer/reports). Runs write results under `logs/capability/answer/reports/`.

## Related capability — Feature planning

The [feature planning guide](../feature-planning/README.md) explains how to find clauses and build an implementation plan from a feature keyword.

## Related documents in other directories

- [`spec_chapter_map.yaml`](../../../tsg/build/standards/spec_chapter_map.yaml) lists specifications to start a cross-WG search.
- [`known-limitations/`](../../tsg/build/known-limitations/README.md) records data-loading limitations identified during builds.
