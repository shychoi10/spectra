# Phase 0, Step 4. Extract downloaded archives for RAN2

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/step4_extraction.md)

## Objective

Extract downloaded ZIPs into individual documents.

## Recorded extraction results

These counts describe an earlier extraction. Check current inputs with the extractor and `check_unextracted_inputs.py`.

### Meetings

| Item | Count |
|------|-------|
| Input TDoc ZIPs in `source/<meeting>/Docs/*.zip` | 120,670 |
| Files in the meeting `derived/` tree, including nested ZIPs and meeting-level files | 167,459 |
| Nested ZIPs | Extracted recursively |
| Zero-byte ZIPs | 5, also zero bytes in the 3GPP archive |

### Change Requests

| Item | Count |
|------|-------|
| TSG ZIPs in `source/Rel-*/TSG/*.zip` | 922 ZIPs, 922 extracted folders |
| Files under `derived/` after conversion | 11,322 files (9,675 `.docx`, 1,624 `.doc`, 23 `.zip`), 1,771 MB |

See the [shared archive extraction contract](../../../../build/phase-0/step_4_extraction.md#archive-extraction-contract) for CR scope, placement, reruns, and error handling. The commands and earlier observations below are specific to RAN2.

## Run extraction

```bash
# Extract RAN2 meeting archives
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_meetings.py --workers 8

# Extract RAN2 CR archives. The script defines source/derived. Only --workers and --dest are accepted.
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_crs.py --workers 8
```

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN2/derived/
├── TSGR2_93/
│   ├── Docs/{R2-NNNNNNN}/{files...}
│   └── Report/{files...}
...
└── TSGR2_132/

data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/
├── Rel-15/TSG/{RP-NNNNNN}/{files...}
...
└── Rel-19/TSG/{RP-NNNNNN}/{files...}
```

## Extraction behavior

- Extract nested ZIPs recursively, with `max_depth=10`.
- Classify zero-byte items by the state of the original archive. Five were confirmed to be empty in the remote downloads at the time.
- On resume, skip already extracted ZIPs and recheck any nested archives under their output directories.

A rerun found one TDoc directory with an unextracted nested ZIP. It added one directory without changing document selection for any TDoc. At the time of the check, all 93 nested ZIPs in TDoc directories were extracted to same-name directories.

The truncated RAN2 archives matched the remote editions in size and their final 64 bytes at the time of comparison. A prior one-off recovery that accepted 7z exit 2 had left two partial documents, TSGR2_98 R2-1705945 and TSGR2_99bis R2-1712010. Those outputs were removed because the current extractor could not reproduce them from the same inputs. One ZIP rejected by `zipfile` did extract with 7z exit 0. A clean extraction with the current tool produced byte-identical output. `scripts/common/data-integrity/check_unextracted_inputs.py` counts the removed entries as corrupt.

One RAN2 contribution, TSGR2_103bis R2-1814205, used RAR 4.x. Re-extracting it with libarchive produced the same bytes as the older tool.

> **Truncated head.** `TSGR2_109_e` R2-2000293.zip contains only the tail of a ZIP. It is 220,366 bytes, but its end-of-central-directory record says one member and a central-directory offset of 2,317,348 bytes. The beginning of the original archive, about 2.3 MB, is absent. A fresh download had the same bytes. The checker classifies it as a non-ZIP.

Name decoding issues affected 91 outer ZIP entries, including 20 converted `.docx` counterparts, and two nested ZIP entries. The latter were R2-157109 in R2-161959 and R2-161855, with the Chinese filename marker “副本.” Each file was moved to its original filename after its bytes were compared with the corresponding ZIP member.

## Troubleshooting

### Five zero-byte ZIPs in the 3GPP archive

- **Symptom.** ZIPs from five meetings were empty and extraction returned “File is not a zip file.”
- **Confirmed state.** A direct `curl` download at the time returned the same empty files. Establishing why the upload was empty would require separate evidence.
- **Scope and handling.** Five of 120,670 TDoc archives (0.004%) were empty. They could not produce documents from that input and were classified by source state. The affected IDs were R2-1701317, R2-2301086, R2-2301087, R2-2301090, and R2-1806156. Recheck them if the remote originals change.
- **Practice.** Confirm zero-byte ZIPs at the source with a HEAD request and the Content-Length.
