# scripts/common/cq/ — Build and run competency questions

**English** · [한국어](../../../../../../scripts/common/cq/README.md)

Use these tools to create and run competency questions (CQs) that check the loaded graph and detect changes in baseline values.

There are two subdirectories. `data-quality/` defines CQs for conditions that the graph must continue to satisfy and flags regressions. `workflow/` runs and validates CQs designed for specific workflows.

## A. Runner — which CQs are executed

| File | Role |
|---|---|
| `data-quality/run_all.py` | Runs all selected candidate tiers, classifies results as PASS, NO_DATA, or FAIL, and writes `logs/common/cq-data-quality/last_run_results.json`. Exits with code **1** if any result is FAIL or NO_DATA, or if it ran zero CQs |

`CANDIDATE_TIERS` in `run_all.py` lists the tiers to run. The baseline drift check in `scripts/common/data-integrity/detect_baseline_drift.py` uses the same list.

## B. Candidate generators — why they are kept

The generators write candidate datasets under the untracked `logs/` directory. Each tier preserves the question definitions and their baseline evidence so you can rebuild local datasets and investigate changes.

| File | What it produces or checks |
|---|---|
| `data-quality/emitted_gates.py` | Shared comparison and writing code for the four generators. Checks the question arrays and unique IDs first, then compares literal CQs and files on disk in both directions. Changing Cypher or a typed evaluation declaration, or dropping a disk-only CQ, requires `--rebaseline`. Preserves human-authored `baseline_note` values and reports ambiguous structures before any write |
| `data-quality/test_emitted_gates.py` | Uses temporary candidate files to verify that duplicates and ambiguous inputs stop before writes, and that normal generation preserves evidence |
| `data-quality/generate_candidates.py` | Tier 1 regression candidates. Compares numerical baselines against the actual DB and checks RAN1 orphan references with the shared evaluator. Proceeds to file comparison when no blocking issue remains. `--verify-only` runs in the `dq_baseline_generator` step of `run_all_integrity_checks.py` |
| `data-quality/generate_tier2.py` | Tier 2 schema usage candidates. `NOTES` holds evidence for baseline changes |
| `data-quality/generate_tier3.py` | Tier 3 checks for zero disconnected Tdoc nodes created temporarily by Phase-6 backfill, the number of Tdocs marked for backfill, and any remaining recovery markers. `NOTES` holds evidence for baseline changes |
| `data-quality/generate_tier4.py` | Tier 4 checks for missing identifier fields, orphan Meeting nodes, missing Meeting IDs, and nonstandard prefixes. RAN1 uses the shared reference integrity contract for backfill orphans, and other WGs retain the zero-count gate |
| `data-quality/reference_integrity.py` | Typed evaluation declarations and a read-only reference integrity evaluator for the two RAN1 orphan checks. Reports raw counts and distinguishes explained references from defects by checking actual inputs, the current canonical generation, owned properties, and expected links |

The two RAN1 questions `CQ-RAN1-P1-DQ-01` and `CQ-RAN1-P1-DQ-T4-04` use the `source_grounded_reference_integrity` contract in `evaluation`. Cypher returns raw counts for all orphans and backfill orphans. PASS requires zero unexplained defects and zero input generation errors. Generator prechecks, the runner, and the drift check use the same evaluator. Each expected AgendaItem or Spec identity must occur exactly once in the current graph and have the declared label. For selected orphans, the evaluator also compares properties owned by the generator and expected links against the canonical definition. It preserves historical baseline counts, candidate provenance, and the existing gates for other WGs.

All four generators accept `--verify-only` for read-only comparison and `--rebaseline` to explicitly approve a gate change or CQ removal. Measured values do not automatically replace literals, so the baseline retains its value for regression detection.

## C. Retrieval relevance evaluation

An approved agent session judges the retrieved results. The evaluator calculates metrics from those judgments.

| File | Role |
|---|---|
| `data-quality/llm_relevance_eval.py` | Evaluates retrieval relevance (NDCG@10) for Phase-6/7/8/9 CQs across all five WGs. The Claude session itself assigns scores from 1 to 5. The script searches, creates the prompts for judgment, and calculates NDCG without calling a separate LLM. It normalizes dataset keys (`questions`/`cqs`, `question`/`query`, `search_query`/`query`, `filters`/`filter`) and payload text fields. Any failed search stops quality evaluation and exits with code 1 without overwriting `cq_ndcg_results.json`, including in prompt-only mode. Judgments use a SHA-256 `fingerprint` of the entire prompt rather than a rank. A judgment follows the corresponding result if only rank changes. An unjudged result, such as a new document or changed text, stops evaluation |

`embed_query_local` computes query embeddings locally. Keep the judgment prompts with the score table to trace each score to its result.

## D. Workflow prechecks

| File | Role |
|---|---|
| `workflow/workflow_cypher_queries.py` | Cypher for each step of the workflow CQs (WF-NA-01 through WF-NA-10, 43 steps). Question text is in `logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json`. Each (workflow, step) key must correspond one-to-one |
| `workflow/validate_workflow_cq.py` | Checks workflow CQs during design against the RAN1 KG. Zero rows produce FAIL. One or two produce WARN. Suggests broadening queries with domain synonyms and warns on ASC sorting. AGENTS.md §5.1 defaults to a descending time sort. Use ASC only when the question calls for oldest first, history, or a sequence from the beginning. Mismatched question and Cypher keys exit with code 2 before connecting. Overwrites `logs/common/cq-workflow/cq_validation_report.md` and exits with code 1 on FAIL or ERROR. `run_all.py` skips this design-only check |

## Regression tests

| File | What it exercises |
|---|---|
| `data-quality/test_candidate_scope.py` | Refusing missing required candidate files and drift in Cypher or typed evaluation declarations before a service query, and limiting the shared contract to the two RAN1 questions |
| `data-quality/test_reference_integrity.py` | Validating actual inputs, canonical identities, owned properties, expected final links, and the current generation. Detects tampering, omissions, and failed queries while preserving raw orphan counts |
| `data-quality/test_relevance_summary.py` | Connecting the evaluator to offline retrieval and judgments, and separating NDCG rank scores, absolute judgments, and evidence for model replacement |
| `workflow/test_workflow_queries.py` | Preserving executable clauses in suggested query changes, checking abbreviation boundaries, and returning release identities for CRs and Sections linked to meeting decisions |

## Usage

```bash
# Run regression checks. Exit code 1 indicates FAIL or NO_DATA.
python3 scripts/common/cq/data-quality/run_all.py

# Compare candidate definitions against files by tier without writes.
python3 scripts/common/cq/data-quality/generate_candidates.py --verify-only
python3 scripts/common/cq/data-quality/generate_tier4.py --verify-only

# Check the workflow CQ design.
python3 scripts/common/cq/workflow/validate_workflow_cq.py --help
```
