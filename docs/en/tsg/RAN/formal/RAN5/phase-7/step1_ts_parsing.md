# RAN5 Phase 7, Step 1 — Parse TS sections

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-7/step1_ts_parsing.md)

`ts-parser/01_parse_ts_sections.py` selects inputs using `TS_SPECS` and the latest-release selection rule. For multi-part documents, the parser reads all `body_parts` together and records the `release` and `sourceFiles` used in the output for that specification.

## Sections and body text

The shared clause-number detector identifies the section hierarchy and document order. The parser distinguishes repeated numbers with `-dupN`. It excludes Foreword, References, Change History, Void, and container sections from general body chunks. Dash headings are candidates for ASN.1 definitions. The parser checks the standalone code, assignments, and module definitions that follow the heading, then excludes sections identified as definitions. It keeps table values and ordinary explanatory text in the body.

The parser reads body paragraphs and table cells as linear text, including equations. It identifies the role of document titles and table and figure captions before associating them with content. The [extraction policy](../../../../build/standards/extraction_policy.md) describes how OMML and OLE/MathType equations, figures, and tables are stored and how to check the original documents.

## Splitting and output files

`count_tokens` uses the registered encoder’s tokenizer. Sections of at least 10,000 tokens are counted under `giantSections`. Those shorter than 10,000 tokens but above the shared `HARD_MAX` are counted under `hardMaxSections`. The parser splits both groups, targeting 2,000 tokens and an overlap of 100 tokens. It includes the necessary specification and section context before splitting and recalculates the token count for each resulting chunk.

`vectordb/parsed/ts/RAN5/{specNumber}/chunks.json` contains the version, input files, statistics, and chunks. Check `parse_summary.json` in the same WG directory for the scope actually processed. Chunks retain `sectionId`, body text, `tokenCount` based on the encoder, `chunkIndex`, and `totalChunks`.

RAN5 chunks also include `hasTables`, `hasFigures`, and `isAnnex`. Table and figure flags describe the body of each individual chunk. The loader requires these fields.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/ts-parser/01_parse_ts_sections.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/ts-parser/05_parse_release_sections.py
```

The second command writes a plan to `release-aware/release_groups.json` for updating the latest-layer payload and adding historical body text. If it cannot read a target release, it fails and preserves the previous plan. The next step is [loading into Qdrant](step2_qdrant_loading.md).
