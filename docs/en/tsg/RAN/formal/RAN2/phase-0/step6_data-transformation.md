# Phase 0, Step 6. Prepare DOCX inputs for RAN2

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/step6_data-transformation.md)

## Objective

Convert `.doc` files to `.docx` using headless LibreOffice and copy existing `.docx` files into `derived/`. Later stages use these inputs to parse meeting reports, CRs, and contributions. Phase 1 reads separately prepared TDoc List spreadsheets.

## Recorded conversion results

The counts describe an earlier input. The final table separates the 16 unconverted files. Use the shared verification procedure to check the current input.

### Meeting TDocs

| Item | Count |
|------|-------|
| .doc files to convert | 43,508 |
| .docx files to copy | 74,908 |
| Total | 118,416 |

### Change Requests

| Item | Count |
|------|-------|
| .doc files to convert | 1,557 |
| .docx files to copy | 6,850 |
| Total | 8,407 |

## Run conversion

```bash
# Convert meetings and CRs
python3 scripts/tsg/RAN/formal/RAN2/phase-0/transform/01_transform_doc_to_docx.py --workers 4

# Meetings only
python3 scripts/tsg/RAN/formal/RAN2/phase-0/transform/01_transform_doc_to_docx.py --target meetings --workers 4

# CRs only
python3 scripts/tsg/RAN/formal/RAN2/phase-0/transform/01_transform_doc_to_docx.py --target change-requests --workers 4
```

## Conversion behavior

- **Headless LibreOffice.** Use `soffice --headless --convert-to docx`.
- **Separate profiles.** `-env:UserInstallation=file:///tmp/lo_RAN2_*/` prevents lock contention among workers.
- **Timeout.** `SPECTRA_DOC_CONVERT_TIMEOUT` sets a per-file time limit, 600 seconds by default. On timeout, the converter terminates the process group with `killpg`.
- **Resume.** An existing nonempty conversion is reused only if it passes ZIP CRC and XML validation. Invalid output is reported as an error.
- **Extensions.** `suffix.lower()` accepts both lowercase and uppercase `.DOC` and `.DOCX` names.
- **Exit status.** The converter checks the DOC/DOCX input and positive worker count for the selected slots. A processing error, timeout, unconverted document, or missing slot yields exit code 1.

## Output

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN2/derived/
│   ├── TSGR2_93/Docs/{R2-NNNNNNN}/{file}.docx
│   ...
│   └── TSGR2_132/
└── change-requests/RAN2/derived/
    ├── Rel-15/TSG/{RP-NNNNNN}/{file}.docx
    ...
    └── Rel-19/
```

## Verify results

Use the [shared DOC-to-DOCX verification and source preservation procedures](../../../../build/phase-0/README.md#doc-conversion) for conversion checks, original format detection, and management of unconverted records. This page retains the reproducible commands and observations specific to RAN2.

**RAN2 diagnosis and recovery history**

No RAN2 meeting or Change Request nested ZIP in the recorded check had a size mismatch between archive members and extracted files, and none lacked an extraction directory.

The ledger recorded 12 entries with NASCA signatures, 6 encrypted CFB entries without a `WordDocument` signature, 4 TSD signatures, and one zero-byte file.

Of the 16 DRM-wrapped meeting inputs, only R2-1708441 had old converted output. Its converted `.docx` file and associated parsing directory were removed.

## Troubleshooting

### LibreOffice profile contention

- **Symptom.** With eight workers, conversion slowed to about 40 files per minute.
- **Cause.** All `soffice` processes shared the `~/.config/libreoffice/` profile and waited on its lock.
- **Resolution.** Use `-env:UserInstallation=file:///tmp/lo_RAN2_*/` to create a separate profile for each worker. On restart, resume skips validated existing conversions.
- **Result.** Throughput rose to about 250 files per minute, roughly six times higher.
- **Practice.** Use separate profiles for parallel LibreOffice. The WG scripts all apply this pattern.

### Uppercase .DOC extensions

- **Background.** Some meeting TDocs use uppercase `.DOC`.
- **Handling.** Match extensions without case sensitivity using `file_path.suffix.lower()`.
- **Observation.** The recorded RAN2 input contained uppercase .DOC files.

## Conversion totals

| Scope | Converted | Copied | Skipped | Errors | Timeouts | Duration |
|-------|-----------|--------|---------|--------|----------|----------|
| Meetings | 41,494 | 72,660 | 4,245 | 4 | 12 | 401 minutes |
| CR | 1,557 | 6,850 | 0 | 0 | 0 | 12 minutes |

**Recorded completion rate.** 126,806 / 126,822 = **99.99%**. The remaining 16 consisted of 4 errors and 12 timeouts.
