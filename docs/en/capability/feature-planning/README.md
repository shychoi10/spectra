# SPECTRA Feature Planning

**English** · [한국어](../../../capability/feature-planning/README.md)

> **Input:** One 3GPP feature keyword, such as LTM or NR-NTN RACHless.
> **Output:** One planning package explaining what must change at each layer to implement the feature, with supporting standards evidence.

This directory contains documents for feature planning. The [capability documentation index](../README.md) covers other workflows. Directory axes and kinds are declared in [`axis.py`](../../../../scripts/common/common/axis.py), in `FUNCTIONAL_AXES["capability"]` and `KINDS_BY_PATH["capability"]`.

This guide explains the goals, layout, execution, and improvement process, with links to the detailed standards. Read [section 2 on file placement](#2-where-each-file-belongs) before making a file. When a reviewer finds an issue in a result, start with [section 6 on improvements](#6-improve-the-workflow-after-feedback).

**For a first run, follow [section 7 of the user manual](../../common/process/internal_user_manual.md#7-start-feature-planning).** Confirm your setup, data, and approved agent, then prepare a task pack for your feature with a fresh case ID. In an environment verified with a single TS, use the manual's PUSCH example. For a feature such as LTM that spans specifications and meetings, build the work scope it needs first.

Use the steps, gates, and layout rules here when operating or extending feature planning. Scripts collect supporting material and prepare a document structure. Claude Code or Codex reads the actual sources and writes its assessment to `synthesis.json`. The [extension workflow](../../common/process/internal_agent_workflow.md#7-develop-your-own-features-from-the-provided-examples) explains how to evolve a topic into new properties, relationships, extraction rules, and analysis.

---

## 1. What the workflow produces

SPECTRA provides three example workflows using the same KG and VDB. This one handles **feature planning**.

| Workflow | Input | Output | Location |
|---|---|---|---|
| Q&A | One question | An answer with evidence and review records | `docs/capability/answer/cases/` |
| **Feature planning (this directory)** | **One feature keyword** | **One planning package across layers** | `docs/capability/feature-planning/` |
| Reports | A meeting, technical topic, or specification scope | A report in the selected format | `docs/capability/answer/reports/` |

Board Q&A answers questions where the target clause is already identified. Feature planning covers the earlier discovery process. When you have not formulated the questions yet, it helps find the clauses and specifications you need to examine so an implementation does not overlook applicable material.

The workflow distinguishes three needs and their outputs.

- **M1. Radar — What should we examine?** Distinguish meeting topics that need action from those that warrant review. Use the Work Item code as the organizing key. Candidate metrics include contribution counts over time, participating companies, the number of related WGs, and coverage in conformance tests. The intended output is a candidate feature scorecard.
- **M2. Requirements — What does the standard require us to implement?** Prepare material for a Software Specification, rather than a Design document. Gather standards by layer, inter-layer messages (RRC, MAC CE, DCI, F1AP and XnAP), UE capability items, RF and RRM requirement values, and conformance test cases with standards evidence. The output is a requirements map and evidence list.
- **M3. Impact — What changes in our architecture?** Assess implementation change, verifiability, and standards conformance. Standards data can show which CR changes a specific clause. Mapping that clause to a module in the organization's own source code needs inputs beyond SPECTRA's corpus, as described in section 5.

The current pipeline **retrieves and links standards evidence for M2 and M3 and creates the structure of the planning package**. The synthesizing agent reads the retrieved originals and records requirements and implementation judgments in `synthesis.json`. The renderer incorporates them into the document. M1 currently links candidates by Work Item code. The candidate scorecard is left to subsequent work.

---

## 2. Where each file belongs

The top level contains **this README and three directories**.

| Location | Contents | Reference |
|---|---|---|
| `README.md` | Tracks the workflow as a whole and links to detailed references | — |
| `steps/` | Stage procedures and rules, overall process, terminology, and machine-readable settings | [`steps/process.md`](steps/process.md) |
| `cases/` | Results, one folder for each feature | `cases/<FEATURE>_probe/README.md` |
| `flywheel/` | Improvement records, feedback, cycle records, lessons, and status assessments | [`flywheel/process/improvement_loop.md`](flywheel/process/improvement_loop.md) |

Use the table below to locate new files. If the file type is missing, **update the table before deciding where to put the file**.

| File or artifact | Location |
|---|---|
| Case artifacts produced with the four core files in section 4 | `cases/<FEATURE>_probe/` |
| Case description and outputs | `cases/<FEATURE>_probe/README.md` |
| Standalone HTML view of a case | `cases/<FEATURE>_probe/ui/`, retained and removed with its case |
| One page for browsing multiple cases | `cases/index.html` |
| Procedures and rules by stage | `steps/step_N_*.md` |
| Overall pipeline and gate checklist | `steps/process.md` |
| Human-readable terminology | `steps/glossary.md` |
| Machine-readable layer axes, collection rules, evidence-recording rules, and display terms | `steps/layer_axis_map.yaml` |
| Reviewed Korean terms used in generated prose | `steps/translation_lexicon.yaml` |
| Original feedback, root causes, and records by improvement cycle | `flywheel/cycles/fp-cycle-NN/` |
| Lessons, including rules, patterns, fixes, metrics, and rule inventories | `flywheel/lessons/*.yaml` |
| Improvement procedure | `flywheel/process/improvement_loop.md` |
| Workflow assessment covering current capabilities, gaps, and inputs needed from the organization | `flywheel/audits/current_state_assessment.md` |
| Regenerable intermediate results | `logs/capability/feature-planning/` outside this directory and excluded from Git |
| One-time notes | Keep durable information in one of the locations above |

Adding files ad hoc makes it hard to distinguish reference material from one-off notes after a few improvement cycles. The [`check_feature_docs_layout.py`](../../../../scripts/capability/feature-planning/check_feature_docs_layout.py) check compares the first table in the canonical layout document with the actual directory in both directions. Undeclared items fail `layout.root_undeclared`. Declared items that are missing fail `layout.declaration_resolves`. A new location requires updating the table first, so file placement follows a recorded decision.

Pipeline code lives under [`scripts/capability/feature-planning/`](../../reference/scripts/capability/feature-planning/README.md). It is shared across RAN1–RAN5 and does not follow the per-WG layout `{tree}/RAN/formal/RAN{N}/`. Follow [`naming_conventions.md`](../../common/standards/naming_conventions.md): kebab-case for directories, snake_case for documents, and uppercase for 3GPP acronyms. Use `__version__`, docstring changelogs, or Git history instead of putting dates, versions, or `_FINAL` in filenames.

---

The tables above cover **this directory**. Intermediate results go under `logs/capability/feature-planning/`, and checks and pipeline modules under `scripts/capability/feature-planning/`. See [section 10](#10-layout-for-generated-logs-and-pipeline-code) for the rules in those two directories.

## 3. Pipeline — Steps 0–6

A case goes through eight separately run processes. Each stage passes data to the next through its saved log files. As a result, you can resume at the stage that was interrupted with `--resume-step`.

| Step | Module | Role |
|---|---|---|
| 0 | `feature_resolve.py` | Resolve the feature keyword, link it to a Work Item, and determine Release scope |
| 1 | `layer_sweep.py` | Record a census, lexical retrieval, and semantic search across declared layers and specifications |
| 2 | `cross_layer_join.py` | Connect retrieved provisions into messages and flows across layers |
| 3 | `wi_activity.py` | Count Work Item contributions and CRs over time |
| 4 | `study_web.py` | Find decision context and open issues in TRs and TDocs and list points that need evidence outside the SPECTRA corpus |
| 5a | `bounds_probe.py` | Recheck constraints and boundary values in the corpus before using them in the plan |
| 5b | `definition_sites.py` | Find clauses defining control messages, such as RRC IEs and MAC CEs |
| 6 | `synthesize.py` | Create case artifacts as described in section 4 |

To create a case, set `CASE_ID` and `CASE_DIR` for your work. Use the existing case directory when continuing a case.

```bash
CASE_ID='my_feature_probe'
CASE_DIR="docs/capability/feature-planning/cases/$CASE_ID"
python3 scripts/capability/feature-planning/run_case.py \
    --feature LTM --case-id "$CASE_ID" \
    --case-dir "$CASE_DIR"
```

- `CASE_ID` is the `case_id` in `retrieval_log.json`. It must be a nonempty single path component. A case directory must be supplied through `--case-dir` or discovered through a unique `case_id` declaration. Resolve duplicate declarations across directories before running.
- `--resume-step N` starts at stage N, while `--stop-step N` runs through stage N. A resume reuses the feature saved at Step 0. Start at Step 0 for a new feature. Each stage proves success by updating its output in the current run. Step 6 also checks that the four core files exist and checks their sizes.
- `--close` checks the four core files and the pending synthesis status, then records the SHA-256 hash of `01_feature_plan.md` in `retrieval_log.json`. Link judgments about the source and independent review through their validation and review records.
- **The pipeline does not choose a case directory arbitrarily.** It looks for the folder whose `retrieval_log.json` declares the `case_id`. If no matching declaration exists, it falls back to the older `cases/<case_id>/` convention and prints a `[NOTE]`. Specify `--case-dir` for the first run because a new case has no declaration yet.
- **The pipeline does not perform web searches.** If Step 4 lists missing evidence outside the corpus, the working session searches for it, writes `step4_web_intake.json`, and reruns Step 4. A case can be completed without additional web evidence, with those items marked open in the main document.

Stage rules run from [`steps/step_0_feature_resolution.md`](steps/step_0_feature_resolution.md) through [`steps/step_5_synthesis.md`](steps/step_5_synthesis.md); the complete procedure is in [`steps/process.md`](steps/process.md). Scripts read layer axes, collection and evidence-recording rules, and display terms from [`steps/layer_axis_map.yaml`](../../../capability/feature-planning/steps/layer_axis_map.yaml). [`steps/glossary.md`](steps/glossary.md) explains them for readers. If they differ, follow the YAML.

---

## 4. Case artifacts

Use one case folder per feature. Rebuild inside that folder rather than creating a new directory for each version. Folder names with version history would force dependent code to follow each new name.

The four core files are as follows.

```
cases/<FEATURE>_probe/
├── 00_feature_scope.md    Feature definition, linked Work Item, Release and corpus scope
├── 01_feature_plan.md     Plan by role, procedure, layer requirements, cross-layer messages, implementation prerequisites, and CR impact
├── 02_evidence_ledger.md  Evidence by claim, with a chunkId and quoted original text for each claim
└── retrieval_log.json    Record of the actual pipeline run, formatted as specified in steps/process.md §3.1
```

The same folder also contains these files.

| File | Produced by | Contents |
|---|---|---|
| `synthesis.json` | Working session | Prose inputs. `synthesize.py` inserts them into the corresponding parts of the main document. To change the text, update this file and regenerate |
| `01_feature_plan/` | `plan_split.py`, called by `synthesize.py` | Reader files split at headings in `01_feature_plan.md`. Concatenating them in order yields the same UTF-8 text. This comparison treats CRLF and LF equivalently. `check_feature_reader_contract.py` verifies the result |
| `ui/` | `build_feature_ui.py`, run separately | Web view for a case. The same script generates `cases/index.html` for browsing multiple cases |
| `README.md` | Working session | What the case investigated and produced |

- `01_feature_plan.md` organizes chapters **by role first, device or network**, then by layer so owners can focus on their responsibilities. Retrieval still runs by layer. Organizing the document by retrieval order would require each reader to determine which paragraphs belong to them.
- Lead each layer section with a **reader-facing evidence status**. `audience_vocabulary.verdict_surface` in `steps/layer_axis_map.yaml` defines the display wording: evidence found, evidence not found with the reason, or no evidence found in normative text when only non-normative sources were available. Programmatic values (`recovered`, `absent`, `out_of_corpus`, `inconclusive`) stay in `retrieval_log.json`.
- Every retrieval result in `retrieval_log.json` needs a `disposition` of `used` or `dropped` and a reason. An unexplained dropped result causes a blocking failure.
- **Update results by changing their inputs and regenerating.** Change the judgment in `synthesis.json` and relevant stage retrieval inputs, then regenerate the main plan, scope, and ledger together. Back up your case and intermediate retrieval records locally **before regeneration**. Use [section 1 of the backup guide](../../common/process/internal_backup_guide.md#1-what-belongs-in-the-backup) to pair them with source versions, configuration, originals, and databases from the same point in time. Keep one current result set in the active case folder and personal artifacts separate from the source history shared via Git.

---

## 5. What the corpus can answer

| Category | Examples | What SPECTRA can answer |
|---|---|---|
| Standards information | Which clause specifies a behavior, what a CR changes, and who is driving the work | Available from materials loaded into Qdrant and Neo4j |
| Organization-specific information | Which module implements a clause, who owns it, and how much code needs to change | Requires separate input about the organization's implementation |

Treat organization-specific facts as **separate user-provided input**. M3 is complete once the standards result is mapped to internal modules. Without a module list, stop at the standards evidence and leave implementation impact open. Substituting guesses for missing internal facts violates `AGENTS.md` §0.5.

---

## 6. Improve the workflow after feedback

Use the feedback to identify what a correct fix must cover. See [`flywheel/process/improvement_loop.md`](flywheel/process/improvement_loop.md) for the procedure and [`flywheel/lessons/`](flywheel/lessons/README.md) for its rules, patterns, and fixes.

1. **When introducing a rule, add the check that enforces it.** Writing the requirement alone allows the same issue to return in the next cycle. Add a check in the same cycle that actually fails on violating input.
2. **Look for all occurrences of the defect, not only the one reported.** Name the defect class after fixing the example and run the same check on other places it could occur.
3. **Fix results by regenerating them.** Feedback becomes new input and the corrected result comes from a fresh generation, as in section 4.

Each checker reports its individual check names. A `[FAIL] blocking <checker>/<check>` line identifies the rule that failed.

Do not duplicate the checker list here. The table in [`steps/process.md`](steps/process.md) §4 is the reference for which checkers exist and what they check. `contract.gate_rows_documented` in `check_feature_flywheel_store.py` verifies that table entries and programmatic check names match in both directions. A copied list here would go stale and could be mistaken for complete.

Checker names follow these rules.

- Case checker files use `scripts/capability/feature-planning/check_feature_<NAME>.py`.
- A checker reports a blocking tag of the form `FEATURE-<NAME>`. Uppercase the filename suffix and replace underscores with hyphens. For example, `check_feature_span_provenance.py` reports `FEATURE-SPAN-PROVENANCE`.
- The aggregate case audit is the exception. `audit_feature_plan.py` reports `FEATURE-PLAN-AUDIT`.
- Regression scripts in the same directory use `test_*.py` and confirm that checkers fail where expected. Find the tests for a checker through imports instead of keeping a separate pairing list. For example, run `rg -l -F 'check_feature_<NAME>' scripts/capability/feature-planning/ -g 'test_*.py'`.

**Keep `test_*.py` files that are run as scripts.** Reference counts from other modules alone do not establish that a test is unused. These tests verify that invalid inputs actually cause the checker to fail. Review test execution records alongside the checker PASS results.

See [`steps/process.md`](steps/process.md) §4.1 for all check items and their failure conditions. **When changing a checker, update that table in the same improvement cycle.** `contract.gate_rows_documented` in `check_feature_flywheel_store.py` compares the programmatic and documented check names.

Case checkers default to all cases under `cases/`. Pass `--case-dir` to check one folder. Since earlier versions are not retained under `cases/`, a whole-directory check should pass. A failure is an issue with a current case.

Replace `CASE_DIR` below with a case folder that already exists.

```bash
CASE_DIR='docs/capability/feature-planning/cases/my_feature_probe'
python3 scripts/capability/feature-planning/check_feature_layer_coverage.py \
    --case-dir "$CASE_DIR"
```

---

## 7. Check current progress

This section explains **where to look for status**. Use run and check results to see the number of cases and lessons. Check the current status in your new case and local run records. Included lessons and measurements are from development. Original work cases and cycle-by-cycle artifacts are outside the distribution.

| What to check | Where |
|---|---|
| How far a feature progressed | `cases/<FEATURE>_probe/README.md` |
| What your improvement cycle addresses | Feedback, causes, and fix records from your own run under `flywheel/cycles/fp-cycle-NN/`. See the [operations tool guide](../../reference/scripts/capability/feature-planning/README.md) for setup |
| Accumulated rules, patterns, fixes, and earlier development cycles | `flywheel/lessons/stats.yaml` and validation results. Verify a new PC's completion in the actual case record |
| The current case's source coverage and internal inputs | `00_feature_scope.md` in the case and section 5 here. For design background, see the initial development assessment in `flywheel/audits/current_state_assessment.md` |
| Where to resume an interrupted session | The case's `retrieval_log.json` and `synthesis.json`, intermediate logs, and task pack for its `case_id`. Use the [resume guidance](../../common/process/internal_agent_workflow.md#6-connect-scope-changes-failures-and-the-next-session) to connect the inputs, last successful stage, and next work |

After finishing a cycle, write `defect-fix-log.md`, note in one line in the case README what was incorporated, and check whether any changed rule affects section 2 or 6 of this guide.

---

## 8. Design rationale and retrieval coverage

The [retrieval design assessment](flywheel/audits/current_state_assessment.md) explains retrieval by layer, Work Item activity aggregates, CR impact analysis, and links to organization-specific inputs. Check the case's actual run output for source coverage, retrieval time, and counts.

- Retrieval by axis follows the queries and census in [Step 1](steps/step_1_layer_sweep.md) and the `layer_axis_map.yaml` configuration.
- Work Item activity and CR impact use the population, distinct key, and coverage definitions in [Step 3](steps/step_3_wi_activity.md).
- Distinguish document type and normative evidence according to the original materials verified.
- Follow §4 of the [full procedure](steps/process.md) to check feature planning results.

---

## 9. Related standards and references

- [`spec_chapter_map.yaml`](../../../tsg/build/standards/spec_chapter_map.yaml) maps specifications, WGs, and roles. It is the basis of the layer map.
- [`spec_registry.py`](../../../../scripts/capability/answer/answer_pipeline/spec_registry.py) reads the YAML.
- [`feature_catalog.yaml`](../../../../ontology/config/feature_catalog.yaml) is the starting point for feature keywords. Check `curation_metadata.validation_status` and supporting evidence for current verification status. Step 0 rechecks Work Item links against the local KG. See the [catalog guide](../../reference/ontology/config/FEATURE_CATALOG_README.md) for extending the entries.
- [`system_prompt.md`](../../reference/scripts/capability/answer/answer_pipeline/system_prompt.md) defines answer-writing rules. This track follows the same principles of supporting claims with evidence and avoiding overstatement.
- The [answer improvement records](../answer/flywheel/README.md) link defects to rules and checks. This workflow numbers its items separately with the `FP-` prefix.
- CP_SW_team Q&A cases are historical reference materials from the original development checkout and outside the distribution (`docs/capability/answer/cases/CP_SW_team`). They include LTM cases `case_010` and `case_011`, and NTN RACHless case `case_013`.

---

## 10. Layout for generated logs and pipeline code

Section 2 covers the layout of the documentation directory. The next two tables govern pipeline code and intermediate results. [`check_feature_byproduct_layout.py`](../../../../scripts/capability/feature-planning/check_feature_byproduct_layout.py) compares declared patterns with the actual directories. This section is for maintainers operating or extending feature planning.

<details>
<summary>Why the layout check was introduced</summary>

In a past run, 332 MB of logs from deleted versions remained and were hard to distinguish from current case logs. The team extended layout checks to the code and log directories in response. The original record is in section 11 of `flywheel/cycles/fp-cycle-07/evolution-validation.md`, an excluded development reference (`docs/capability/feature-planning/flywheel/cycles/fp-cycle-07/evolution-validation.md`).

</details>

Both tables use the same format. **Code spans in the first column** are file or directory name patterns. A trailing `/` denotes a directory, and `*` follows fnmatch rules. **Code spans in the last column** identify what the checker reads to validate the pattern. Keeping the inputs declared in the table avoids ambiguity between files the checker cannot read and files that are absent.

### 10.1 Log tree — `logs/capability/feature-planning/`

| Name pattern | Contents | What the checker reads |
|---|---|---|
| `<case_id>/` | Intermediate results for one case from Steps 0–6. The directory uses the case's declared ID | `case_id` in `cases/<case_id>/retrieval_log.json` |
| `fp-span-gate-fixture-*/` | Temporary fixture for testing a checker, removed after the test | [`scripts/capability/feature-planning/test_span_provenance_gate.py`](../../../../scripts/capability/feature-planning/test_span_provenance_gate.py) |

This tree is **one level deep**. The pipeline writes to and reads from `logs/capability/feature-planning/<case_id>/` using `log_dir` and `log_dir_ro` in `planning_common.py`. The case's `retrieval_log.json` defines valid IDs. Defining case IDs independently in two places would allow them to drift.

The check runs **in one direction**. A log directory without a declaration in a `retrieval_log.json` file fails `logs.case_id_declared`. A declared case with no logs does not fail because logs are excluded from Git and can be regenerated.

The second table row is **a fixture, not a case**. The checker finds logs relative to the repository root, so the test creates its fixture inside the actual log tree and removes it afterwards. The fixture has no case declaration. Allowing one explicit pattern in the table is a narrow rule like those in section 10.2, rather than turning the check off. Other undeclared directory names still fail, and removing the row also makes the fixture fail. `test_byproduct_layout_gate.py` checks both scenarios.

An absent log root is **SKIP**, not FAIL (`artifact.logs_root`), because a fresh Git checkout may not have a local log directory. SKIP records that the log tree was not checked, not that it passed. A file at that path instead of a directory is a failure.

### 10.2 Code tree — `scripts/capability/feature-planning/`

| Name pattern | Contents | What the checker reads |
|---|---|---|
| `check_feature_*.py` | Case-directory checkers. Exit 1 on a blocking failure | [`scripts/common/data-integrity/run_all_integrity_checks.py`](../../../../scripts/common/data-integrity/run_all_integrity_checks.py) |
| `test_*.py` | Regression tests confirming that bad inputs cause checkers to fail | No check condition of its own, as described below |
| `*.py` | Pipeline modules other than checkers and tests | Checked by `scripts.module_reachable` |
| `README.md` | Major tools and entry points by role | No separate check. Use `ls -1` for the current file list |
| `__pycache__/` | Python bytecode cache, outside Git | — |

Each pattern has its own condition.

**Register checkers in the run list** (`scripts.gate_registered`). The aggregate run only includes checkers registered in `run_all_integrity_checks.py`. Check both that a file exists and that the run list includes it.

**Run regression scripts directly to verify failure handling.** The `test_*.py` files in section 6 are exempt from `scripts.module_reachable` and are retained even if other modules do not import them.

**Keep a known entry point for every remaining module** (`scripts.module_reachable`). A module needs either an import from another module in the same directory or an executable `__main__` block. It fails the check if it has neither.

The code directory's [`README.md`](../../reference/scripts/capability/feature-planning/README.md) describes the entry points for pipeline code, shared modules, web views, operations tools, and checkers. Inspect the directory itself for a complete file list. This planning guide defines layout and output requirements; the code README explains tool roles and usage.

**Keep other files out of this directory** (`scripts.entry_declared`). A top-level item that does not match one of the five patterns fails, including any other `.md`, intermediate `.json`, or subdirectory. Put documentation in the location defined in section 2 and regenerable results in the log tree from section 10.1.

If you need a new pattern, **update the table first**. Record the permitted names, purpose, and validation criteria together.
