# Phase 0, Step 5. Clean up RAN2 extraction metadata

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/step5_data-cleanup.md)

## Objective

Remove system files and archive metadata that are not parsing inputs.

## Recorded cleanup

The cleanup below covered the RAN2 meeting `derived/` tree from an earlier run.

### Items removed

| Item | Count | Notes |
|------|-------|-------|
| `__MACOSX/` directories | 50 | macOS ZIP archive metadata |
| `.DS_Store` file | 1 | macOS Finder metadata |
| **Total** | **51 items** | |

### Verification after cleanup

```
__MACOSX: 0 ✅
.DS_Store: 0 ✅
Thumbs.db: 0 ✅
```

## Run cleanup

```python
from pathlib import Path
import shutil

# Remove __MACOSX directories
for d in Path("data/corpus/tsg/RAN/formal/meetings/RAN2/derived").rglob("__MACOSX"):
    shutil.rmtree(d)

# Remove .DS_Store files
for f in Path("data/corpus/tsg/RAN/formal/meetings/RAN2/derived").rglob(".DS_Store"):
    f.unlink()
```

## Details

### Why this is needed

3GPP TDoc ZIPs are sometimes recompressed on macOS, which adds `__MACOSX/` directories and `.DS_Store` metadata. These are not DOC, DOCX, or PPT documents, but can create false matches in scans such as `rglob("*.docx")`.

### Scope

- Root directory: `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/`.
- Traversal: recursive `Path.rglob()`.
- Removal: `shutil.rmtree` for directories and `Path.unlink` for files.

## Troubleshooting

The recorded cleanup removed only `__MACOSX` and `.DS_Store`, with no other issues.

### Keep extraction directories clean

Run the cleanup again if Step 6 (DOC to DOCX conversion) or Step 7 (TR download) extracts new archives. All 50 RAN2 `__MACOSX/` directories were found in the first pass, with no later recurrences in the recorded run.

## References

- `docs/tsg/RAN/formal/RAN1/phase-0/step5_data-cleanup.md` for cleanup policy.
- Phase 0 Steps 6 and 7 for handling their output directories.
