# RAN4 Phase 7: Search TS clause text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-7/README.md)

This phase parses RAN4 TS clauses into `ran4_ts_sections`. The parser's `TS_SPECS` defines its scope. The `chunks.json` for each specification records the actual input version and file. Compare the selected specifications with what you need before building.

| Step | Action | Guide |
|---|---|---|
| Step 1 | Parse the latest release and plan older release additions | [Parsing](step1_ts_parsing.md) |
| Step 2 | Embed locally and load current and historical release points | [Loading](step2_qdrant_loading.md) |
| Step 3 | Validate search results against competency queries (CQs) | [Validation](step3_validation.md) |

The input is `data/corpus/tsg/RAN/formal/TS/RAN4/source/{specNumber}/Rel-{N}/`. The parser preserves clause numbers, duplicate numbers, and versions. Search targets the latest layer by default. Use a `specReleases` filter to search a specific release.

Phase 7 clause IDs and Phase 3 release-specific clause IDs use different formats. Match by specification, clause number, and release. A classifier driven by a separate specification list assigns RF performance requirements (`PerformanceRequirement`) and conformance tests (`ConformanceTest`) using `classType`. Assess this classification scope separately from ordinary text loading.

## Running the phase

Check inputs and resources before each step. Interpret parsing summaries, load reports, and CQ results within the scope built on your PC.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/ts-parser/01_parse_ts_sections.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/ts-parser/05_parse_release_sections.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/qdrant/02_load_release_points.py --resume
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/validation/01_validate_search.py
```

See the [loading guide](step2_qdrant_loading.md) before changing text for an existing ID or replacing a collection. For the design rationale, see [the design specification](design-spec/tdoc_vectordb_specs(TS).md).
