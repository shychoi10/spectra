# Specification, data, and ontology validation tools

**English** · [한국어](../../../../../../scripts/common/validation/README.md)

This directory contains static checks and tools that inspect local data. A PASS applies to the inputs, sampling scope, and criteria in the table. Combine the checks relevant to the task to assess the full build.

## Tools

| File | What it checks and its limits |
|---|---|
| `spec_body_audit.py` | Finds content outside the design specification's editorial scope, such as model configuration, internal paths, operational detail, change history, and distribution statistics. Excludes Appendix A and code blocks. See the [specification improvement guide](../../../../tsg/build/process/spec_improve_guide.md). |
| `spec_residue_audit.py` | Finds potentially copied WG-specific spec numbers, domain terms, document identifiers, meeting prefixes, ports, and collection names. Excludes comparison and example contexts. Review reported matches. |
| `wg_defaults_audit.py` | Compares the containing WG with defaults for the WG, ports, collections, meeting and TDoc prefixes, and document paths. Expected values come from `common/axis.py`. |
| `check_wg_table_integrity.py` | Reads the AST of multi-WG lookup tables to detect duplicate keys and values pointing to the wrong WG. Pair it with the per-WG defaults audit. |
| `audit_tr_impact_grounding.py` | Independently compares RAN1–5 `tr_impact_mapping.csv` entries using the TSG_RAN Phase 5 evidence and assessment modules. Measures topical relevance to existing latest-edition TS sections, rather than reproducing editorial change types or NoChange. Performs no Neo4j writes. |
| `audit_extraction_completeness.py` | Compares pattern occurrences in selected original DOCX files with the number of Qdrant chunks containing the pattern. The counts have different units and scope, so their ratio is not extraction coverage. Records DOCX read errors and reports malformed scroll responses or repeated offsets as collection query errors. Requires explicit WG or all-WG scope. |
| `check_meeting_folders.py` | Checks meeting folder names and continuity across collection, extraction, and conversion. Defaults to RAN2–5. Some duplicate, unresolved, or missing-directory observations are reported without a failing verdict. |
| `validate_chunk_quality.py` | Uses the shared chunker and local tokenizer to recount body tokens and check chunk size. Required collection, scroll, and token-count errors fail. ASN.1 query failure appears as `?` rather than absence. Causes reported for oversized chunks are inferred from text features. |
| `verify_vid_references.py` | Compares body references with the union of Appendix A definitions across a WG. This does not establish reference integrity within each file. |
| `parsing_audit.py` | Runs 19 queries across six areas against RAN1–5 Neo4j. Evidence records HTTP, Cypher, and response-format errors. Some aggregate values cannot distinguish an error from an absence. Duplicate-key queries return at most 20 results. |
| `vdb_audit.py` | Reads RAN1–5 TDoc, TS, CR, and TR collections. Point counts use the exact count API. The audit reads the first 500 payloads and the first 10 vectors. These are sequential samples rather than random samples or full quality checks. It records query, response, and sample calculation errors per step, continues with later steps and collections, and exits with code 1 if any errors were reported. |
| `vdb_auxiliary_provenance.py` | Run with `vdb_audit.py --auxiliary-provenance`. Scrolls all payloads in current ASN.1, capability, and IE-description auxiliary collections. Checks edition on the original cover, reproducible text, actual Section and Spec targets, and declared RRC and Capability foreign keys. Distinguishes selected KG entities from full source table rows. `--reconcile-references <new journal>` corrects metadata only for explicit cross-references misclassified as definition rows. It records the complete original state and preserves text, ID, and vector. |
| `vdb_vector_integrity.py` | Run with `vdb_audit.py --all-vectors --out <receipt>`. Checks every dense vector's components, dimension, finite nonzero norm, unique ID coverage, and exact start and end counts. Uses read-only gRPC with up to two workers. An embedding-space contract check is separate from semantic retrieval relevance. |
| `prescan_corpus_shape.py` | Surveys files, meeting names, document structures, and table shapes before writing a specification. It does not produce a pass verdict. Some rules come from the parser, and sampling does not independently verify every document body. |
| `check_failure_identity_retention.py` | Uses AST and string cues to find code that truncates failed-item lists. Function scoping and inferred names can lead to false positives and negatives. |
| `check_loader_chunk_accounting.py` | Looks for per-loader skip records and quantity comparisons in the AST. Comparisons in other functions do not count as evidence that a loader checks its own accounting. Compare actual inputs and outputs separately at runtime. |
| `ontology_verification/validate_ontology.py` | Checks TTL syntax, version, structure, and document references. See the [ontology validation guide](ontology_verification/README.md). |

## Regression tests

| File | What it checks |
|---|---|
| `test_meeting_consistency.py` | Distinguishes consistency of meeting `bis` names from ordinary observations of `-e` suffixes. |
| `test_prescan_empty.py` | Ensures an existing but empty `Docs` directory is recorded as empty input for both document and pack scans. |
| `test_loader_chunk_accounting.py` | Checks whether quantity comparisons in another function or unreachable logging can mask an undocumented exclusion. |
| `test_chunk_quality_metadata.py` | Checks body selection for token-metadata correction, original-state capture, scroll termination, and connection cleanup. |
| `test_vdb_auxiliary_provenance.py` | Distinguishes actual source editions and declared foreign keys, and selected KG entities and all source table rows. Checks full original-state capture and text and vector preservation during reference correction. |
| `test_vdb_vector_integrity.py` | Uses local Qdrant responses to test NaN on later pages, zero vectors, wrong dimensions, missing or duplicated IDs, and exact coverage. |

## Usage

```bash
python3 -B scripts/common/validation/verify_vid_references.py --wg RAN1 --strict
python3 -B scripts/common/validation/validate_chunk_quality.py --wg RAN1
python3 -B scripts/common/validation/prescan_corpus_shape.py --help
python3 -B scripts/common/validation/audit_extraction_completeness.py --help
python3 -B scripts/common/validation/spec_residue_audit.py --wg RAN3 --strict
python3 -B scripts/common/validation/wg_defaults_audit.py --wg RAN2 --strict
python3 -B scripts/common/validation/check_wg_table_integrity.py --strict
python3 -B scripts/common/validation/vdb_audit.py --auxiliary-provenance --out /tmp/auxiliary-provenance.json
```

Running `parsing_audit.py` or `vdb_audit.py` queries actual services and saves reports. Record whether a result came from a fresh run or an existing report.

The writer completes a temporary file in the report directory before replacing each report and preserves the existing file's permissions. Multiple reports are not replaced in one transaction.

## TR impact audit outputs

`audit_tr_impact_grounding.py` uses Qdrant and a local GPU. It writes `packs/{WG}/{trNumber}.json` and `_audit_summary.json` under `logs/common/tr-impact-grounding-audit/`. An all-WG run also produces `report.md`. It reuses saved packs when TR titles, encoders, and null model chunk counts match. A body change that keeps the same chunk count is invisible to this cache check. Clear the affected pack and rerun in that case.

## Relation to repository integrity checks

[`data-integrity/`](../data-integrity/README.md) provides repository-wide path, reference, and artifact checks and a combined runner. This directory focuses on specifications and data. Its applicable tools are called from the combined runner. See `run_all_integrity_checks.py` for the current list.
