# Repository integrity and repair tools in `scripts/common/data-integrity/`

**English** · [한국어](../../../../../../scripts/common/data-integrity/README.md)

**Tools here enforce and restore invariants for repository data, documentation, and code.**

There are five kinds of tools. The **runner** invokes registered **checks**. **Tests** verify that a check detects real defects. **Repair and measurement tools** address or quantify issues found by checks. **Shared modules** support several checks.

## A. Runner — Where to see what runs

The runner invokes only checks registered in its code. It does not discover the entire `scripts/common/validation/` directory or every `test_*.py` automatically. Build gates and unit tests each have their own invocation instructions.

`--release --list` lists the synthetic and static release regression checks. `--release` compares the manifest's `files` and `generated_files`, runs the checks sequentially, and ties the result to the same candidate SHA. A separate small build tests the real model, database, and downloads.

`--with-cq` adds CQ regressions that query the live knowledge graph. `--with-parity` adds parsed-tree-to-vector identity comparison and chunk name checks. Confirm that the intended database and scope are available before using either.

| File | Purpose |
|---|---|
| `run_all_integrity_checks.py` | **Authoritative list** of what runs. Some registered checks are in `../validation/` and `scripts/capability/feature-planning/`. |

**Read the runner for the list and count.** A second list can drift when only one is updated. See [AGENTS.md](../../../AGENTS.md) §5.2.

When the check list is consistent, the default run summarizes failures and returns exit code 0. `--strict` returns code 1 on a failure or timeout. If the header list differs from the registered order, all modes return code 1 while still running the registered checks.

The registered `detect_baseline_drift.py` compares baseline Cypher expectations with measurements from the knowledge graph. §5.2 forbids automatic baseline updates. The check reports differences for a maintainer to evaluate and does not change the values.

## B. Check tests — `test_*.py`

The `test_*.py` files include `unittest.TestCase` suites and standalone `main()` tests. `python3 -B -m unittest discover -s scripts/common/data-integrity -p 'test_*.py'` discovers the former. Run each standalone test with `python3 -B <file path>`. A successful import or discovery does not execute a standalone scenario. Files are named for the tools they test. List them with `ls scripts/common/data-integrity/test_*.py`.

Tests include a valid input and **several deliberately defective inputs**. They confirm that each defective input actually produces a failure. A passing example alone is not proof that the check can detect a defect.

`test_audit_domain_vocab_4_layer.py` uses synthetic vocabulary audit results to check mixed valid and invalid L4 cases, coverage and alias conditions, and strict exit status. It does not run a live vocabulary audit or answer pipeline.

`check_resident_rule_pointers.py` checks file and section references in `AGENTS.md`. Passing `CLAUDE.md` selects the same canonical file via `@AGENTS.md`, with the body of `CLAUDE.md` used for older repositories that lack `AGENTS.md`. `test_check_resident_rule_pointers.py` covers missing imports, broken references and sections, reading conditions, and repeated rule text with synthetic inputs. Download instructions and ordinary line wraps are accepted. It does not observe whether a live agent has read the documents.

`test_check_absolute_paths.py` uses temporary Git repositories to test path violations, exclusions, and the number of inspected texts. With no text inspected, binary exclusions alone give `SKIP` and exit 0. An unreadable tracked item gives `ERROR` and exit 2. This test does not count violations in the actual repository.

`test_corpus_bundle_loss_gate.py` creates a temporary corpus and baseline from `main()`. Importing it alone neither loads the parser nor runs a scenario. A broken link in either the meeting or CR branch must fail both ordinary checks and freeze. The test also verifies that old baseline bytes and the absence of a new baseline are preserved.

`test_check_compose_bind_paths.py` uses temporary YAML and paths to test present and missing bind sources, discovery scope, and parse failures. Zero inspected binds yield `SKIP` and exit 0, without a statement about path existence. The test does not inspect Docker or live mounts.

`test_check_common_hub_consumers.py` examines callers, public symbols, and observation status with synthetic hubs. A missing hub or any unparseable hub declaration prevents a verdict. Parse failures in potential callers are listed by name. The test does not count live repository consumers.

`test_check_chunk_name_uniqueness.py` uses a loader's pure ID function and synthetic chunks to find duplicates and missing names. The missing count is not capped at the 20 displayed examples. With no chunks across the requested scope, empty rows are `SKIP` and the check fails.

`test_check_wg_example_fidelity.py` covers WG example mismatches, valid cross-WG references, and observation status. With no readable WG scripts, it returns `SKIP` and exit 0 without endorsing the examples. A non-directory check path fails.

`test_check_config_knob_liveness.py` checks direct and helper-mediated consumption and unused fields and keys. With no configuration files read within the target scope, it fails without a verdict. Configuration from another TSG or only from Phase 11 cannot stand in for Phase 10 observations.

`test_archive_format_mismatch_gate.py` creates synthetic inputs and a temporary baseline in `main()`. Importing the module alone cannot execute the scenario.

`test_check_unextracted_inputs.py` uses temporary ZIPs to test refusal to check or freeze without observations and handling of the existing backlog. With zero observed input identities, it fails before reading or writing a baseline. If inputs exist, it continues to print pending conversions without affecting the exit code.

`test_check_source_slot_purity.py` checks candidate selection based on generator information and the presence of a correspondingly named `.doc` file, along with minimum coverage. Zero observed inputs fail even with a nonpositive test threshold.

`test_check_derived_slot_accountability.py` checks matched names, declared inputs, and minimum coverage. The check fails when no names were inspected, even with a nonpositive test threshold or enough slots. Name and path presence do not demonstrate provenance or reproducibility.

`test_check_embedding_space_declaration.py` checks missing declarations, dimension mismatch, and `SKIP` when comparison was unavailable using mocked responses. Named multi-vector configurations also need declarations. Matching dimensions alone do not establish the model or vector space used to load the collection.

`test_check_corpus_extraction_residue.py` uses synthetic directories to check residue detection, output, and failure with no targets. Counts `__MACOSX` and its descendants as one case and continues through other directories. The check does not remove files.

`test_record_unconvertible_reasons.py` verifies that unclassified files remain unrecorded, failed positive controls abort, and reason records cover the intended scope. Relative paths in statistics are read from the project root. Absolute paths inside the root use the equivalent key. Paths outside it retain their original spelling.

`test_doc_conversion_debt_gate.py` uses synthetic names, initial bytes, and reason-record paths to check candidate filtering, unexplained and stale cases, and count reconciliation. A matching basename with a different extension or the first two `PK` bytes do not establish successful conversion or a valid ZIP or OOXML file. Finding a reason record does not validate the explanation. A header read failure does not remove the candidate. Synthetic open and read errors exercise refusal to measure or freeze unexplained inputs and preservation of the baseline. Candidates with existing reasons follow the normal policy.

## C. Checks outside the runner — Reasons for retaining them

Under [record_keeping_standard.md](../../../../common/standards/record_keeping_standard.md) §1.1, remove one-time tools with `git rm` after their work is done unless a documented use justifies retaining them. The checks below are independent of the runner and list their reuse cases.

| File | Why it is kept |
|---|---|
| `audit_docs_consistency.py` | Supplementary audit for missing keywords in designated files after ontology, vocabulary, or feature catalog changes. Checks whether any `any_of` entry is present for each file. It does not inspect change history, semantic consistency, or live graph values. Run it during relevant changes. |
| `audit_domain_vocab_4_layer.py` | Checks strings and rule numbers across code, context, and prompts, and dictionary audit coverage when merging vocabulary. Dictionary read errors remain failures. Passing it does not prove live invocation, model delivery, answer integration, or correct aliases. |

## D. Repair and measurement tools — Reasons for retaining them

**A check reports the discrepancy. These tools measure or address it.** Retain them for reuse as long as the paired checks run.

| File | Paired check | Why it is kept |
|---|---|---|
| `dedupe_source_slot.py` | `check_source_slot_purity` | Hard-links only source files whose full hashes match in the current run, preserving lookup paths. Replaces links from unique temporary directories. `test_dedupe_source_slot.py` covers existing temporary names, replacement failures, and overlapping runs. Reusable as the corpus grows. The purity check flags some derived candidates and does not prove the source identity or safety of all writes. |
| `measure_encoder_token_budget.py` | `check_embedding_token_budget` | The check determines whether **code** counts tokens with the same rules as the limit. The measurement tool tests whether the **corpus** fits. Keep the measurement code with the results so that disputed figures can be reproduced and investigated. |
| `record_unconvertible_reasons.py` | `check_doc_conversion_debt` | Reduce unresolved cases by converting documents or documenting verified reasons they cannot be converted. Guessed reasons would mask the remaining problem. The tool records file signatures and available conversion history, skipping cases outside its rules. Filename byte sequences do not establish actual OLE streams, integrity, damage causes, or impossibility of conversion. |
| `recover_mislabeled_archives.py` | `check_archive_format_mismatch` | Inspects misnamed source archives and copies recoverable 7z inputs into the derived slot with `--apply`. Check and repair share `survey()` and `SURVEY_BUCKETS`. Keep for future collections. |
| `validate_tdoc_list_xlsx.py` | — | Distinguishes Phase 0 TDoc lists from participant list workbooks. CI can run it with `--strict`. Reuse it whenever a new WG is collected. |

## E. Shared modules

| File | Purpose |
|---|---|
| `source_slot.py` | **Code that writes to `source` uses this module.** It writes to a fresh inode to preserve other paths sharing the old one. Each call creates a unique temporary directory next to its destination to isolate existing temporary files and concurrent writes. `test_source_slot.py` covers hard-linked old temporary names and overlapping writes. The development checkout keeps the excluded development checks for the aria2c guard and temporary names. |
