# Domain vocabulary generation and validation

**English** · [한국어](../../../../../../../scripts/tsg/RAN/domain-vocab/README.md)

Regenerate the domain dictionary from each WG's curated base and new
Phase-3, Phase-4, and Phase-5 outputs. WG results are written to
`ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json`.
`curated_vocabulary.py` checks the source and identity of the curated WG base,
global base, and keywords. Use the bootstrap `--fresh` path to generate a
dictionary locally from your inputs.

| Order | Tool | Input and role |
|---|---|---|
| 01 | `01_extract_section_domains.py` | Extracts domain mappings from Phase-3 section titles and hierarchy |
| 02 | `02_extract_cr_domains.py` | Uses Phase-4 CR text and the modifiesSection index |
| 03 | `03_extract_tr_domains.py` | Extracts new domains from Phase-5 TR and TRImpact |
| 04 | `04_merge_domain_synonyms.py --fresh` | Merges explicitly maintained configuration with current extraction results |
| 05 | `05_validate_mapping.py` | Runs the original reference and mapping coverage checks |
| 08 | `08_merge_wg_synonyms.py` | Combines selected WG results while retaining their provenance |

Prepare the previous phases for the selected WG. Bootstrap uses the order and
input/output contracts in `stages.yaml`. To manually regenerate one WG:

```bash
python3 -B scripts/tsg/RAN/domain-vocab/01_extract_section_domains.py --wg RAN1
python3 -B scripts/tsg/RAN/domain-vocab/02_extract_cr_domains.py --wg RAN1
python3 -B scripts/tsg/RAN/domain-vocab/03_extract_tr_domains.py --wg RAN1
python3 -B scripts/tsg/RAN/domain-vocab/04_merge_domain_synonyms.py --wg RAN1 --fresh
python3 -B scripts/tsg/RAN/domain-vocab/05_validate_mapping.py --wg RAN1
python3 -B scripts/tsg/RAN/domain-vocab/08_merge_wg_synonyms.py --wgs RAN1
```

If you change the curated base or keywords, transfer and back up personal edits
from the old output in the maintained configuration first. Then run step 04
with `--fresh`. That option does not load past manual edits from the output.
`run_pipeline.py --wg RAN1` incrementally merges with the existing output and
preserves those edits. Use the regeneration path to apply changes to the base.
To combine multiple WGs, use `--wgs RAN1 RAN2` or pass
`--scope-file logs/common/bootstrap/scope.json` to use the bootstrap scope.
All selected WG outputs are required.

`phase3_sections.py` shares section keys. `domain_utils.py` shares string
matching, synonym expansion, and keyword boundary logic.
`audit_capability_mapping_coverage.py --strict` checks L4 key terms and lookup
status, distinct from measuring mapping accuracy.
`apply_base_to_ran.py` defaults to a dry run. The explicit `--apply` option
applies only the declared groups.

Steps 01 through 05, step 08, and the base-group update all use the same JSON
write function. It serializes and synchronizes a temporary file before replacing
one destination. Failure before replacement preserves the previous content and
permissions and removes the temporary file. The function does not combine
multiple files or WGs into one transaction. On interruption, rerun from the
interrupted stage.

Operational regressions are covered by `test_fresh_domain_vocabulary.py`,
`test_extract_section_domains.py`, `test_merge_wg_synonyms.py`,
`test_domain_utils.py`, `test_audit_capability_mapping_coverage.py`, and
`test_apply_base_to_ran.py`. Synthetic fixtures are separate from acceptance of
the full dictionaries and builds. Record the selected inputs, CQ results,
and outputs for each actual run.
