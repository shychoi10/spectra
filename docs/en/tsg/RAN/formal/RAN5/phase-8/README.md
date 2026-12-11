# RAN5 Phase 8: Search CR change text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-8/README.md)

This phase separates the reasons and summary in the CR form from the actual changes and loads them into `ran5_cr_chunks`. It uses document and CR identities from Phase 4. Prepare the metadata and DOCX conversions for the selected scope before parsing the text.

| Step | Action | Guide |
|---|---|---|
| Step 1 | Parse CR forms and change text into chunks | [Parsing](step1_cr_parsing.md) |
| Step 2 | Embed locally and load into Qdrant | [Loading](step2_qdrant_loading.md) |
| Step 3 | Validate parsing output, search CQs, and knowledge graph links | [Validation](step3_validation.md) |

RAN5 uses both CR documents and CRPack metadata. A general `body` selection includes `body_section` chunks that contain the change text organized by clause.

## Running the phase and checking results

The parser writes `vectordb/parsed/cr/RAN5/ran5_cr_chunks.json` and records statistics in `logs/tsg/RAN/formal/RAN5/phase-8/parse_stats.json`. It writes each file atomically. Replacing all output files is not one transaction.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/cr-parser/01_parse_cr_chunks.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/validation/01_validate_search.py
```

Before replacing an existing database, confirm the [backup procedure](../../../../../common/process/internal_backup_guide.md) and the load scope. Verify the input CR's tables, figures, and equations against the originals using [the extraction policy](../../../../build/standards/extraction_policy.md).

For the design rationale, see [the design specification](design-spec/tdoc_vectordb_specs(CR).md).
