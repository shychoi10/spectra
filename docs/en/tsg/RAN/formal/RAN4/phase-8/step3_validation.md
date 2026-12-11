# RAN4 Phase 8, Step 3: Validate parsing, search, and graph links

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-8/step3_validation.md)

`validation/01_validate_search.py` checks parsing output, competency-query search, and knowledge graph links. CQ inputs and results are under `logs/tsg/RAN/formal/RAN4/phase-8/`. Prepare CQs for the selected input scope and preserve previous results before running the validator.

## CQs and parsing

Use `criteria_gold` to record the scope supported by the original files and whether the labels have been reviewed. Distinguish `strict` from `lenient` criteria and record the size of the expected set and how the sample was chosen. Unreviewed labels, missing expected sets, or criteria created after viewing results do not qualify as a PASS. Keep the expected clauses and pass criteria fixed during evaluation.

The results record hits, filters, and the basis of each CQ decision. The parsing checks separately report input readability, required fields, body text, and token distributions. Distinguish sample-based statistics from checks of all files.

## Graph checks and completion

K1–K5 check graph links among TDocs, specifications, and affected clauses. The clause check selects the longest matching specification-number prefix first, then checks exact clauses and subordinate clauses with the correct delimiter. Matching counts alone does not establish the meaning of the relationships.

Completion requires parsing status OK, at least one evaluated CQ with all CQs passing, and at least one executed graph check with all graph checks passing. `SKIP`, `PARTIAL`, and pending labels do not count as PASS. Record `--skip-kg` runs as having skipped graph validation.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-8/validation/01_validate_search.py
```

For a failure, compare the originals, identifiers, body text, filters, and expected set. Fix the cause and validate the same scope again. In the next review, check the citations and versions in the generated answers as well. See the [design specification](design-spec/tdoc_vectordb_specs(CR).md) for rationale.
