# RAN4 Phase 9, Step 1 — Parse TR sections

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-9/step1_tr_parsing.md)

`tr-parser/01_parse_tr_chunks.py` reads the latest body text from `ontology/input/tsg/RAN/formal/TR/RAN4/`. RAN4 excludes drafts and `_rm` files, selects files using `docx_pick`, and reads both the body and annexes. It uses metadata from Phase 5’s `tr_documents.json`. It reads Heading 1–7 and Heading 8–9 in annexes and excludes Foreword, References, Definitions, Change History, Void, and container sections.

## Body text and splitting

The parser reads paragraphs, tables, and captions in document order and includes linear text for OMML and OLE equations. See the [extraction policy](../../../../build/standards/extraction_policy.md) for figure, table, and equation storage and source verification.

The parser estimates section size as `len(text)//4`. It splits sections estimated at 10,000 tokens or more into chunks targeting 2,000 tokens with an overlap of 100 tokens, and checks the shared encoder’s `HARD_MAX` of 6,500 tokens. The parser treats the exclusion of a short original section separately from the minimum length for a fragment created by splitting.

The specification-level `chunks.json` files and parsing summary are saved under `vectordb/parsed/tr/RAN4/`. Each file is replaced atomically. The set of files is not published as a single transaction. If the run fails, check which run produced each file.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/tr-parser/01_parse_tr_chunks.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/tr-parser/02_parse_release_chunks.py
```

The second command builds `release-aware/release_groups.json` by matching collected release material to the version inventory. If it cannot read a target input, it fails and preserves the previous plan. The next step is [loading into Qdrant](step2_qdrant_loading.md).
