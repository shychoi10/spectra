# Data build documentation in `docs/tsg/build/`

**English** · [한국어](../../../tsg/build/README.md)

This directory holds standards, plans, and review procedures for loading 3GPP TS, TR, CR, and TDoc sources into the Neo4j knowledge graph and Qdrant vector database.

**Why this directory is beside `RAN/` under `docs/tsg/`.** Loading rules apply across TSGs. Chunking standards, for example, do not vary by TSG. `axis.TSG_HEADS` therefore places `build/` alongside TSG directories such as `RAN/`. The location conveys the relationship without extra qualifiers in the name.

**`build` is a layout head, not a TSG.** It is outside `axis.VALID_TSGS`. Build paths use `tree_path(..., head="build")`, and `tree_parse` returns the name under `head` rather than `tsg`. A TSG loop must count only real TSGs.

**How to decide where a document belongs.** Place rules specific to ingestion here. Use `docs/capability/answer/` for question answering, `docs/capability/feature-planning/` for feature planning, `docs/publication/` for audiences outside the repository, and `docs/common/` for rules shared across workflows.

This directory explains **how to load data** through standards, procedures, and plans. WG-specific *results* belong under `docs/tsg/{TSG}/formal/{WG}/phase-{N}/`.

**Each subdirectory serves a distinct purpose.** This makes it possible to choose a single home for each document.

| Subdirectory | Question it answers |
|---|---|
| `phase-0/` | **Which collection step** is this, in Phase and Step order? |
| `standards/` | **What form** should the result take? |
| `process/` | **In what order and by what method** should the work proceed? |
| `improvement-plans/` | **What should change** next? |
| `known-limitations/` | What source constraints, evaluation conditions, and operating decisions have been recorded? |

Count all files from the repository root as follows.

```bash
find docs/tsg/build -type f | wc -l
```

## `standards/` — Build standards

| File | Contents |
|---|---|
| `chunking_standards.md` | Vector chunking policy, including the `HARD_MAX` of 6,500 tokens and splitting very long paragraphs |
| `extraction_policy.md` | Document extraction policy, ZIP and DOCX checks, and P7-V13/V14/V15 |
| [`decision_disposition_contract.md`](standards/decision_disposition_contract.md) | Dispositions by meeting decision target, source evidence, and generation and ingestion contracts |
| [`tr_source_evidence_contract.md`](standards/tr_source_evidence_contract.md) | TR claims, verification scope, source files, hash records, and generation and ingestion contracts |
| `reembedding_policy.md` | When to embed again, prioritizing affected content and keeping a full rebuild as the last resort |
| `meeting_id_normalization.md` | Meeting ID normalization across `_e`, `-e`, and `_Electronic` variants |
| `data_collection_scope.md` | Collection coverage, including the TSG_RAN Plenary collection decision in §2.1 |
| `cq_validation_workflow.md` | Four CQ validation steps from design and preflight through correction and revalidation |
| `spec_chapter_map.yaml` | Authoritative mapping from specifications to `wg`, `role`, and chapters. Search also uses it, but the data build owns its production. |

## `improvement-plans/` — Planned ingestion changes

Keep plans here when their rules apply **only to ingestion**. Changes to the whole repository layout or shared code span multiple workflows and belong in `../../common/improvement-plans/` (`docs/common/improvement-plans` in the development checkout, historical references excluded from deployment).

| File | Status as recorded at the top of the document |
|---|---|
| [release-aware-redesign-plan.md](improvement-plans/release-aware-redesign-plan.md) | Design and earlier run evidence for release-aware TS. Collection, parsing, and additive loading scripts cite it under `Spec:`. |
| `tr-release-aware-plan.md` | Release-specific TR expansion with earlier run and validation evidence. Retained because runnable scripts cite it as `Spec:` in their docstrings. |

Follow the [update guide](../../common/process/internal_update_guide.md) to build or update a release-specific TS corpus.

List scripts that cite `tr-release-aware-plan.md` under `Spec:` with this command.

```bash
rg -l 'Spec:.*tr-release-aware-plan' scripts
```

## `phase-0/` — Shared source collection guides

Phase 0 **collects** source files. Its procedures are shared across WGs and maintained here. WG-specific run records are in `docs/tsg/{TSG}/formal/{WG}/phase-0/`. Their parent references point back here, as do the opening notes of `meeting_id_normalization.md` and the RAN1 through RAN5 Phase 0 documents.

| File | Contents |
|---|---|
| `README.md` | Overview of collection in Steps 1 through 4 |
| `step_1_meetings.md` | Meeting lists and reports |
| `step_2_change_requests.md` | CR collection |
| `step_3_specs_download.md` | TS and TR downloads |
| `step_4_extraction.md` | Archive unpacking, text extraction, and known issues |
| `wg_report_naming_patterns.md` | WG report name patterns, FTP layout, and TDoc numbering |
| `zero_byte_archive_losses.md` | Investigation of zero-byte TDoc ZIPs in the 3GPP archive and evidence that they could not be downloaded again |

## `process/` — Workflow procedures

[`process/README.md`](process/README.md) indexes the procedures. Start by onboarding a new WG (`new_wg_onboarding_guide.md`), compare across WGs (`multi_wg_verification_guide.md`), review the work before closing it (`rigorous_review_guide.md`), and apply the [post-build audit and release criteria](process/post_audit_process.md). Additional guides cover updating figures in build specifications (`spec_improve_guide.md`) and finding and recovering orphans (`orphan_detection_guide.md`).

## `known-limitations/` — Source constraints, evaluation, and operations

Record verified source constraints, the scope of earlier evaluations, and adopted operating policies here. [`known-limitations/README.md`](known-limitations/README.md) indexes the documents and explains how to handle each issue.

## Related documentation

- `docs/common/standards/` contains repository-wide naming, versioning, and record-keeping standards.
- `docs/common/baselines/` holds baseline snapshots used for regression comparisons.
- `scripts/common/` contains executable scripts. See `docs/common/standards/directory_structure_guide.md` §2 for layout.
