# scripts/common/llm_quality/ — Shared retrieval quality checks

**English** · [한국어](../../../../../../scripts/common/llm_quality/README.md)

This directory contains shared modules for retrieval and competency question
(CQ) quality checks. Update the complete file list below whenever adding,
moving, or removing a file.

Follow the retention criteria in §1.1 of
`docs/common/standards/record_keeping_standard.md`. Identify a concrete repeat
use for each file. Files without one follow the cleanup rules in §2, Q4.

## File list

| File | Role and consumers |
|---|---|
| `__init__.py` | Initializes the package for imports of the form `llm_quality.X` |
| `reranker_module.py` | Reranks results for WG-specific TS, CR, and TR search checks, shared formal search tools, and `cq/data-quality/llm_relevance_eval.py`. `top_k=None` returns all results. `top_k=0` returns an empty result without loading a model |
| `cache_utils.py` | Provides dataset hashing and cache comparison helpers. RAN1, RAN2, and RAN3 use `get_cache_metadata_with_hash` in `phase-1/validation/01_validate_cq_cypher.py` |
| `test_cache_sync.py` | Standalone offline tests with temporary datasets and caches. Checks rejection of differing hashes, missing cache, and malformed input, and `SYNCED` when inputs match |
| `validate_cache_sync.py` | Manually compares CQ cache (`cq_cypher_results.json`) content and hashes with the reference dataset (`cq_test_dataset.json`). Locates targets in the formal branches of registered TSGs and returns exit code 2 if no targets are found |

Run `validate_cache_sync.py` separately from
`data-integrity/run_all_integrity_checks.py` and record the environment and
exit code. Follow [AGENTS.md §3.1](../../../AGENTS.md) when deciding whether
to add it to the runner, including a check of its meaning and impact.

## What belongs elsewhere

- The current agent session performs the LLM judgments. AGENTS.md §1.2
  governs when calls to a model are permitted.
- Embedding spaces are defined in `../common/embedding_registry.py`.
