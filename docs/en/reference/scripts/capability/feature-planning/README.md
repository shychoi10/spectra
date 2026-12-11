# Feature planning tools

**English** · [한국어](../../../../../../scripts/capability/feature-planning/README.md)

Start with a feature, gather evidence from the knowledge graph (KG) and
vector database (VDB), and produce an implementation plan. Follow the
[user manual](../../../../common/process/internal_user_manual.md) for
installation and the first input file. The [pipeline procedure](../../../../capability/feature-planning/steps/process.md)
defines the contract for every step.

`run_case.py` runs Step 0 (interpretation), 1 (layer research), 2 (cross-layer
links), 3 (work-item activity), 4 (study and web evidence), 5a (constraint
review), 5b (definition locations), and 6 (synthesis). An approved agent
resolves flagged decisions and web evidence gaps against actual sources, then
regenerates using `synthesis.json`. Both 5a and 5b use resume step number 5.

Reflect maintenance changes in `synthesis.json`, then rerun the needed
evidence lookup and rendering in Step 6. `--close --evidence-workflow` records
hashes linking the final render and the reviewed execution record. See the
[user manual](../../../../common/process/internal_user_manual.md#evidence-workflows)
for the required input and review procedure.

From the working source directory where the data was built, use the absolute
`$PY` path set up in the installation guide and user manual. The first example
uses PUSCH in TS 38.211 from the smoke run. For LTM and other features, build
the specifications and meetings they require in a suitable work scope.

```bash
"$PY" -B scripts/capability/feature-planning/run_case.py --feature "PUSCH physical resource mapping" --case-id first_pusch --case-dir docs/capability/feature-planning/cases/first_pusch
```

After synthesis, source comparison, the applicable checks, and an independent
review, record the content hash, generate the UI, and run the final audit in
that order.

```bash
"$PY" -B scripts/capability/feature-planning/run_case.py --case-id first_pusch --case-dir docs/capability/feature-planning/cases/first_pusch --close
"$PY" -B scripts/capability/feature-planning/build_feature_ui.py --case-dir docs/capability/feature-planning/cases/first_pusch
"$PY" -B scripts/capability/feature-planning/audit_feature_plan.py --case-dir docs/capability/feature-planning/cases/first_pusch
```

Add `--no-index` to the UI command only to preserve an existing full index.
`--close` records the content hash and the UI checks it against the content.
An audit before closing is diagnostic and may report a missing hash or UI
failure. Final acceptance uses the last audit shown above. After changing
content, complete the necessary review and rerun closing, UI generation, and
the final audit. Use `promote_case.py` for a new version. For a comparison
of actual previous and current versions, follow `evaluate_evolution.py --help`
and the flywheel skill. Record command completion and task-pack preparation
separately from acceptance of the content.

`check_feature_*` and `audit_feature_plan.py` evaluate meaning, citations,
audience, layer coverage, decisions, and the UI contract. The full suite is
registered in `scripts/common/data-integrity/run_all_integrity_checks.py`.
Use `--strict` to receive a nonzero exit code on failure. Run the relevant
`test_*` synthetic and mutation cases when changing their contracts, and
report them separately from actual retrieval and planning review.

## Flywheel store in the distribution

`prepare_flywheel_distribution.py` preserves the lesson IDs, references,
enforcement flags, historical states, and metrics. It represents excluded
private cases by categories, hashes, counts, and minimal historical metadata.
The records are distinct from new execution and completion evidence. Each
new installation starts with an empty local cycle. The first feature run
creates the operation directories after cloning. To check the store independently:

```bash
"$PY" -B scripts/capability/feature-planning/prepare_flywheel_distribution.py --prepare-runtime .
"$PY" -B scripts/capability/feature-planning/check_feature_flywheel_store.py
```

Append actual feedback with
`--target-root . --append-cycle <new_fp-cycle_ID> --feedback <UTF8_file_in_repo> --name <review_name>`.
A new record is an open cycle, not an accepted quality decision or a completed
improvement. The tool rejects tampered or incomplete records and attempts to
overwrite an existing ID. `test_flywheel_distribution.py` and
`test_flywheel_store_gate.py` check creation and tamper rejection. Research
manuscripts, private case contents, and development-history replay are outside
the runtime inputs of this release.
