# Phase 0, Step 5 — Clean up RAN4 data

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-0/step5_data-cleanup.md)

## Objective

Remove system files and metadata that the parser does not need.

## Cleanup status

These are the earlier cleanup results for the RAN4 meeting `derived/` tree.

### Items checked

| Item | Count | Notes |
|------|------|------|
| `__MACOSX/` directories | 0 | None |
| `.DS_Store` files | 28 | macOS Finder metadata |
| **Total** | **28 items** | |

### Verification after cleanup

```
__MACOSX: 0 ✅
.DS_Store: 0 ✅
Thumbs.db: 0 ✅
```

## Example

```python
from pathlib import Path
import shutil

# Delete __MACOSX directories
for d in Path("data/corpus/tsg/RAN/formal/meetings/RAN4/derived").rglob("__MACOSX"):
    shutil.rmtree(d)

# Delete .DS_Store files
for f in Path("data/corpus/tsg/RAN/formal/meetings/RAN4/derived").rglob(".DS_Store"):
    f.unlink()
```

## Troubleshooting

The recorded cleanup covered only `__MACOSX/` and `.DS_Store`, with no other issues noted.
