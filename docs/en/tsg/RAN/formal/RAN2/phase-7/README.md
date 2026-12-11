# RAN2 Phase 7 — Search TS section text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-7/README.md)

Phase 7 parses RAN2 TS sections and loads them into `ran2_ts_sections`. You can search the latest text separately from text that differs across earlier releases. The parser's `TS_SPECS` lists the supported specifications. Each specification's `chunks.json` records the edition and files actually read.

## Steps

| Step | Operation | Guide |
|---|---|---|
| Step 1 | Parse sections from the latest edition and plan additional loading by release | [Parsing](step1_ts_parsing.md) |
| Step 2 | Embed locally, load the latest edition, and add text from earlier releases | [Loading](step2_qdrant_loading.md) |
| Step 3 | Compare search results from the selected collection with CQ requirements | [Validation](step3_validation.md) |

The input for the latest edition is `data/corpus/tsg/RAN/formal/TS/RAN2/source/{specNumber}/Rel-{N}/`. The parser reads documents split across multiple files together through `body_parts`. See the [extraction policy](../../../../build/standards/extraction_policy.md) for how ASN.1 definition sections omitted from general text search relate to separate IE and capability extraction.

## Editions and links

By default, CQ search excludes points marked `releaseAware=true`. To search a particular release, filter on `specReleases`. After replacing the latest edition, regenerate the release plan and rerun the additional load to align both layers.

Phase 7 section IDs use `{specNumber}-{sectionNumber}`. Phase 3 release-specific section IDs use `{specNumber}-Rel-{N}-{sectionNumber}`. Match the specification, section number, and release instead of joining on ID strings directly.

The shared classifier `scripts/tsg/RAN/formal/common/classification/classify_procedures.py` sets `classType=Procedure` for individual procedures whose complete text, title, and edition match their review records. Run it separately from the main load. Prepare review records that match the documents on your PC, review the lookup results, then apply the classifications.

## Run and check

Check each step's inputs and available resources, then run the steps in order. The parser writes files and the loader changes Qdrant. Check the chunk count and editions on your PC in the parse summary, load report, and CQ results.

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/01_parse_ts_sections.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/05_parse_release_sections.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/02_load_release_points.py --resume
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/validation/01_validate_search.py
```

`--resume` skips existing IDs. If text has changed under the same ID, use the replacement procedure. See the [loading guide](step2_qdrant_loading.md) for replacement options and when to take a backup. The [design specification](design-spec/tdoc_vectordb_specs(TS).md) explains the rationale.
