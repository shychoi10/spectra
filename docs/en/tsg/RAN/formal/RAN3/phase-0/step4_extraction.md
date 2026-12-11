# Phase 0, Step 4: Extract downloaded RAN3 ZIPs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/step4_extraction.md)

## Objective

Extract individual documents from downloaded archives.

## Historical extraction results

These counts describe the original inputs investigated. Use the extractor and `check_unextracted_inputs.py` for the current scope.

### Meetings

| Item | Value |
|------|-----|
| Input TDoc ZIPs under `source/<meeting>/Docs/*.zip` | 59,188 |
| Files in the `derived/` meeting tree, including inner ZIPs and meeting-level files | 87,878 |
| Nested ZIPs | Recursively extracted |
| Zero-byte ZIPs | Five upstream 3GPP FTP inputs |

### Change requests

| Item | Value |
|------|-----|
| TSG ZIPs under `source/Rel-*/TSG/*.zip` | 682 ZIPs and 682 extracted folders |
| `derived/` files after conversion | 6,911 files (`.docx` 5,223 and `.doc` 1,688), 870 MB |

Follow the [shared extraction contract](../../../../build/phase-0/step_4_extraction.md#archive-extraction-contract) for CR scope, paths, resumption, and failures. RAN3 commands and historical observations follow.

## Commands

```bash
# Extract RAN3 meetings
python3 scripts/tsg/RAN/formal/RAN3/phase-0/extract/extract_meetings.py --workers 8

# Extract RAN3 CRs. Source and derived are set in the script. Only --workers and --dest are arguments.
python3 scripts/tsg/RAN/formal/RAN3/phase-0/extract/extract_crs.py --workers 8
```

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN3/derived/
├── TSGR3_91/
│   ├── Docs/{R3-NNNNNN}/{files...}
│   └── Report/{files...}
...
└── TSGR3_130/

data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/
├── Rel-15/TSG/{RP-NNNNNN}/{files...}
...
└── Rel-19/TSG/{RP-NNNNNN}/{files...}
```

## Technical details

- Extract inner ZIPs recursively to `max_depth=10`.
- Five zero-byte ZIPs remained empty when re-downloaded at the time. Classify them by source condition.
- Reuse previously extracted folders while checking their nested ZIPs again.

Applying this rule to three meeting TDoc folders with pending nested ZIPs created eight folders and did not change any selected document. In the resulting recorded state, all 57 nested ZIPs in TDoc folders had been extracted into folders with matching names.

The truncated archives matched the remote version in size and last 64 bytes at the time of comparison. A one-off repair that accepted 7z exit 2 had left two truncated documents (`TSGR3_95` / `R3-170839` and `TSGR3_107bis_e` / `R3-202631`). They were removed because the current extractor could not reproduce them. One Deflate64 ZIP rejected by `zipfile` but extracted by 7z with exit 0 was re-extracted in an empty directory. Its outputs matched byte for byte. `scripts/common/data-integrity/check_unextracted_inputs.py` categorizes the removed items as damaged.

No inspected meeting or CR inputs for this WG began with a RAR signature.

> `TSGR3_120` / `R3-233368.zip` and `TSGR3_121` / `R3-234637.zip` are DRM-encrypted files with the header `<## NASCA DRM FILE - VER1.00 ##>`, rather than ZIPs. Without the key, they cannot be decoded. `check_unextracted_inputs.py` classifies them as non-ZIP inputs.

## Troubleshooting

### Five zero-byte archives

- **Symptom.** Extraction reports `File is not a zip file`.
- **Verified condition.** Fresh `curl` downloads at the time were also zero bytes. The upload-side cause was not established by that check.
- **Scale and handling.** Five out of 59,188 meeting TDoc ZIPs (0.008%). No documents could be extracted from those inputs. Classify them by source condition and recheck when the archive changes.
- **IDs.** `R3-201241` and `R3-201352` in `TSGR3_107_e`. `R3-204134`, `R3-204174`, and `R3-204258` in `TSGR3_108-e`.
- **Takeaway.** Use FTP HEAD to verify upstream size for an empty ZIP.

> The 222-byte `R3-204262.zip` in `TSGR3_108-e` is a valid, nonempty ZIP. Its inner DOCX, `R3-204262 was R3-203541 TP for TS36.423.docx`, is zero bytes. Extraction succeeds and leaves one empty document.
