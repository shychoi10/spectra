# RAN3 Phase-7: Build the TS text vector database

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-7/README.md)

This phase chunks RAN3 TS clauses and loads them into `ran3_ts_sections`. It supports both latest-edition and release-specific search. Use the chosen source documents, parsed artifacts, and retrieval checks from the run to verify the build.

## Inputs and execution order

| Order | Script | Action | Details |
|---|---|---|---|
| 1 | `ts-parser/01_parse_ts_sections.py` | Parse the latest release and generate chunks | [Parsing](step1_ts_parsing.md) |
| 2 | `ts-parser/05_parse_release_sections.py` | Compare releases and plan additional points | [Parsing](step1_ts_parsing.md) |
| 3 | `qdrant/01_load_qdrant.py` | Embed and load the latest edition | [Loading](step2_qdrant_loading.md) |
| 4 | `qdrant/02_load_release_points.py` | Add release metadata to the latest points and load earlier release text | [Loading](step2_qdrant_loading.md) |
| 5 | `validation/01_validate_search.py` | Run CQ retrieval and save decisions | [Validation](step3_validation.md) |

Select specifications and releases under `data/corpus/tsg/RAN/formal/TS/RAN3/source/{specNumber}/Rel-{N}/`. The parser looks for DOCX body candidates there and in the corresponding `derived/{specNumber}/Rel-{N}/`. When the same DOCX filename appears in both, it favors the source file. Shared `ts_release_slots` distinguishes cover and clean copies from body parts. The latest edition is the highest-numbered release with a body candidate. The latest-edition parser uses its `TS_SPECS` list. Each `chunks.json` records actual inputs in `release` and `sourceFiles`. Phase-11 collection and Phase-7 parsing have separate scope settings. Check both when changing scope.

## Verify the build

- Use `vectordb/parsed/ts/RAN3/parse_summary.json` to see which specifications, sections, and chunks were processed or excluded.
- Use each specification's `chunks.json` for source paths, text, and chunk IDs. For tables, figures, and equations, follow [the source inspection guide](../../../../../common/process/internal_user_manual.md#source-assets).
- Compare processed counts and gates in `release-aware/release_groups.json` and the release-load report.
- Retrieval results are saved to `logs/tsg/RAN/formal/RAN3/phase-7/cq_search_results.json`. Use expected clauses and editions from the actual build scope.

`--resume` skips points by ID. To update text behind an unchanged ID, select the affected scope and reload it. Earlier counts and PASS results are separate from this machine's current build result.

Phase-7 `sectionId` and Phase-3 release-specific clause IDs use different formats. Check KG links with the shared check that considers specification, clause, and release together.

The shared classifier `scripts/tsg/RAN/formal/common/classification/classify_procedures.py` assigns `classType=Procedure` to individual procedures whose complete source text, title, and edition agree with the review record. Run it separately from the default load. Prepare a review record matching the source on your machine, and inspect the read results before applying it.

## Run

Run from the repository root. For a first install, start with the small verification and scope selection in the [installation guide](../../../../../common/process/internal_install_guide.md).

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/05_parse_release_sections.py
python3 scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/02_load_release_points.py --resume
python3 scripts/tsg/RAN/formal/RAN3/phase-7/validation/01_validate_search.py
```

Before using `--recreate`, check your backup and replacement scope. After replacing the latest edition, rerun the release load to align the text for all selected editions. Collection replacement spans several nontransactional operations.

## Related documents

- [Design](design-spec/tdoc_vectordb_specs(TS).md)
- [Update guide](../../../../../common/process/internal_update_guide.md)
