# RAN4 Phase 9: Search TR clause text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-9/README.md)

This phase parses the content of technical reports into clauses in `ran4_tr_sections`, using metadata and source files from Phase 5. Check the specification, clause, and version together when reviewing search results.

| Step | Action | Guide |
|---|---|---|
| Step 1 | Parse the latest TR text and plan additions by release | [Parsing](step1_tr_parsing.md) |
| Step 2 | Embed locally and load current and historical releases | [Loading](step2_qdrant_loading.md) |
| Step 3 | Validate search CQs and knowledge graph links | [Validation](step3_validation.md) |

The latest-version input is `ontology/input/tsg/RAN/formal/TR/RAN4/`. RAN4 uses `trSectionId` and `parentTrSectionId` as the clause identity payload fields. Follow parser rules for draft and replacement files.

## Run order

The following commands change local files and Qdrant. Confirm inputs, the target collection, and resources before running them, and check each stage's result.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/tr-parser/01_parse_tr_chunks.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/tr-parser/02_parse_release_chunks.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/qdrant/02_load_release_points.py --resume
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/validation/01_validate_search.py
```

The primary loader reads the latest version only. If you replace the current collection with `--recreate`, it removes older release points too. Regenerate the release plan and load those points again. See [the loading guide](step2_qdrant_loading.md) for resume, replacement, and backup procedures.

Use the local execution summaries, reports, and CQ results for chunk counts and search outcomes. For the design rationale, see [the design specification](design-spec/tdoc_vectordb_specs(TR).md).
