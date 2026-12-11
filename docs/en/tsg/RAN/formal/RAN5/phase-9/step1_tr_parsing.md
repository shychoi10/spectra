# RAN5 Phase 9, Step 1 — Parse TR sections

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-9/step1_tr_parsing.md)

`tr-parser/01_parse_tr_sections.py` reads the latest body text from `ontology/input/tsg/RAN/formal/TR/RAN5/`. The default files are `38903-j20.docx` for 38.903, `38905-j30.docx` for 38.905, and `38918-i40.docx` for 38.918. If the default filename is absent, the parser uses another revision only when exactly one candidate exists. Multiple candidates cause failure before parsing. If all files are missing, it fails before accessing Neo4j. Individual missing files appear in the processing summary.

The parser checks metadata in a Neo4j read transaction. It reads Heading 1–9, interpreting Heading 8 as an annex and Heading 9 as level 9. It excludes Foreword, References, and Change History, and retains Definitions and Introduction as body text.

## Body text and splitting

The parser reads paragraphs, tables, and captions in document order and includes linear text for OMML and OLE equations. See the [extraction policy](../../../../build/standards/extraction_policy.md) for figure, table, and equation storage and source verification.

The parser estimates section size as `len(text)//4`. It splits sections estimated at 10,000 tokens or more into chunks targeting 2,000 tokens with an overlap of 100 tokens, and checks the shared encoder’s `HARD_MAX` of 6,500 tokens. It excludes original sections estimated below 50 tokens. The minimum length of split fragments is a separate rule, and the hard limit is checked with actual token counts, not the estimate.

The specification-level `chunks.json` files and parsing summary are saved under `vectordb/parsed/tr/RAN5/`. Each file is replaced atomically. The set of files is not published as a single transaction. If the run fails, check which run produced each file.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/tr-parser/01_parse_tr_sections.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/tr-parser/02_parse_release_chunks.py
```

The second command builds `release-aware/release_groups.json` by matching collected release material to the version inventory. If it cannot read a target input, it fails and preserves the previous plan. The next step is [loading into Qdrant](step2_qdrant_loading.md).
