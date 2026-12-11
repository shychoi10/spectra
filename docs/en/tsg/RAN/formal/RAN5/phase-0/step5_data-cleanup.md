# Phase 0, Step 5 — Clean up RAN5 data

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-0/step5_data-cleanup.md)

## Objective

Remove system files and metadata that the parser does not need.

## Cleanup status

These are the earlier cleanup results for the RAN5 meeting `derived/` tree.

### Items checked

| Item | Count | Notes |
|------|------|------|
| `__MACOSX/` directories | 59 | macOS metadata added to ZIP archives |
| `.DS_Store` files | 21 | macOS Finder metadata |
| **Total** | **80 items** | |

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

# Limit cleanup to extracted and converted outputs.
derived = Path("data/corpus/tsg/RAN/formal/meetings/RAN5/derived")

# Delete __MACOSX directories
for d in derived.rglob("__MACOSX"):
    shutil.rmtree(d)

# Delete .DS_Store files
for f in derived.rglob(".DS_Store"):
    f.unlink()
```

## Troubleshooting

The recorded cleanup covered only `__MACOSX/` and `.DS_Store`. Before repeating it, verify the destination path and the role of the files being removed.
