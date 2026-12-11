# Phase 0, Step 5: Clean RAN3 derived files

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/step5_data-cleanup.md)

## Objective

Remove system files and metadata that are not parser inputs.

## Cleanup status

This record covers an earlier cleanup of RAN3 meeting material under `derived/`.

### Items inspected

| Item | Count | Notes |
|------|------|------|
| `__MACOSX/` directories | 0 | None present |
| `.DS_Store` files | 4 | macOS Finder metadata |
| **Total** | **4 items** | |

### Check after cleanup

```
__MACOSX: 0
.DS_Store: 0
Thumbs.db: 0
```

## Procedure

```python
from pathlib import Path
import shutil

# Remove __MACOSX directories
for d in Path("data/corpus/tsg/RAN/formal/meetings/RAN3/derived").rglob("__MACOSX"):
    shutil.rmtree(d)

# Remove .DS_Store files
for f in Path("data/corpus/tsg/RAN/formal/meetings/RAN3/derived").rglob(".DS_Store"):
    f.unlink()
```

## Details

### RAN3 observations

Few RAN3 archives had been repacked on macOS. The inspected tree had no `__MACOSX/` directories and had four `.DS_Store` files at the top level or near meeting roots. The historical RAN2 cleanup found 50 `__MACOSX` directories.

### Scope

- Root is `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/`.
- `Path.rglob()` walks recursively.
- Record the count before cleanup and recount afterward to verify zero.

## Troubleshooting

The recorded pass found no other issues. It targeted only `__MACOSX` and `.DS_Store`.

### Check subsequent inputs

Repeat the recursive search after Step 6 (DOC to DOCX) and Step 7 (TR downloads) to check for new system files. The RAN3 follow-up found none.

## References

- `docs/tsg/RAN/formal/RAN1/phase-0/step5_data-cleanup.md` — cleanup policy
- `docs/tsg/RAN/formal/RAN2/phase-0/step5_data-cleanup.md` — adjacent WG example
