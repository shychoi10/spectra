# Phase 0, Step 6: Convert RAN3 DOC files to DOCX

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/step6_data-transformation.md)

## Objective

Use LibreOffice headless to convert `.doc` to `.docx`, and copy existing `.docx` unchanged into `derived/`. Downstream parsers use these files for reports, CRs, and contribution bodies. Phase 1 reads separately prepared TDoc List spreadsheets.

## Historical conversion results

The tables describe the earlier input scope. The final table records the 14 unconverted files separately. Check current results with the shared verification procedure.

### Meeting TDocs

| Item | Count |
|------|-----|
| `.doc` inputs to convert | 25,921 |
| `.docx` inputs to copy | 32,188 |
| Total files | 58,109 |

### Change requests

| Item | Count |
|------|-----|
| `.doc` inputs to convert | 1,552 |
| `.docx` inputs to copy | 2,967 |
| Total files | 4,519 |

## Commands

```bash
# Convert meetings and CRs
python3 scripts/tsg/RAN/formal/RAN3/phase-0/transform/01_transform_doc_to_docx.py --workers 4

# Meetings only
python3 scripts/tsg/RAN/formal/RAN3/phase-0/transform/01_transform_doc_to_docx.py --target meetings --workers 4

# Change requests only
python3 scripts/tsg/RAN/formal/RAN3/phase-0/transform/01_transform_doc_to_docx.py --target change-requests --workers 4
```

## Technical details

- **LibreOffice headless:** `soffice --headless --convert-to docx`.
- **Separate profiles:** `-env:UserInstallation=file:///tmp/lo_RAN3_*/` avoids lock contention across workers.
- **Timeout:** `SPECTRA_DOC_CONVERT_TIMEOUT` seconds per file, defaulting to 600. A timeout terminates the process group with `killpg`.
- **Resume:** Reuse nonempty conversions after ZIP CRC and XML validation. Record existing files that fail validation as errors.
- **Case handling:** `suffix.lower()` accepts uppercase `.DOC` and `.DOCX` as well.
- **Exit status:** Check DOC and DOCX inputs for selected slots and require a positive worker count. Processing errors, timeouts, unconverted documents, or missing slots return exit 1.

## Output

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN3/derived/
│   ├── TSGR3_91/Docs/{R3-NNNNNN}/{file}.docx
│   ...
│   └── TSGR3_130/
└── change-requests/RAN3/derived/
    ├── Rel-15/TSG/{RP-NNNNNN}/{file}.docx
    ...
    └── Rel-19/
```

## Validation

Use the [shared conversion verification and source-preservation procedure](../../../../build/phase-0/README.md#doc-conversion) to validate conversions, identify source formats, and maintain the ledger of unconverted inputs. This page keeps reproducible commands, historical measurements, and WG-specific findings.

**WG-specific diagnosis and recovery**

The recorded check found no size mismatches between nested ZIP members and extracted files and no missing extraction directories in RAN3 meetings and CRs.

The ledger recorded seven NASCA markers, three zero-byte inputs, and two encrypted CFBs without a `WordDocument` marker. R3-204262 was already empty inside the distributed ZIP.

The seven meeting inputs with DRM wrappers had no older conversion alongside them.

## Troubleshooting

### LibreOffice profile contention

- **Symptom.** Conversion slows abnormally with several workers.
- **Cause.** All `soffice` processes used `~/.config/libreoffice/` and waited for the same lock.
- **Fix.** `-env:UserInstallation=file:///tmp/lo_RAN3_*/` assigns profiles per worker.
- **Takeaway.** The WG scripts use separate profiles for parallel LibreOffice processes.

### Uppercase `.DOC` and `.DOCX` extensions

- **Context.** Some original TDocs had uppercase extensions.
- **Handling.** Use `file_path.suffix.lower()` for case-insensitive matching.
- **Historical count.** 45 `.DOC` and 230 `.DOCX` files, or 275 total.

## Conversion results

| Target | Converted | Copied | Errors | Timeouts | Time |
|------|------|------|------|---------|------|
| Meetings | 25,907 | 32,188 | 11 | 3 | 264 minutes |
| CR | 1,552 | 2,967 | 0 | 0 | 16 minutes |

**Recorded completion rate:** 62,614 / 62,628 = **99.98%**, with 14 unconverted files.

### Convert `.doc` and `.rtf` reports

- **Symptom.** The final report inputs included four `.doc` and two `.rtf` files.
- **Cause.** Earlier meetings (#91–#98) used `.doc` reports, while #97 and #121-bis included `.rtf` reports.
- **Fix.** Produce `.docx` with LibreOffice headless and validate the results. Preserve the original bytes in `source/` under the shared rules.
- **Takeaway.** Prepare consistent formats before placing copies in `ontology/input`.
