# Phase-0, Step-6: Data Transformation — DOC→DOCX (RAN4)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-0/step6_data-transformation.md)

## Objective

Convert `.doc` files to `.docx` with LibreOffice in headless mode and copy existing `.docx` files to `derived/`. The resulting files feed the parsers for meeting reports, change requests, and contribution text. Phase 1 reads separately prepared TDoc List spreadsheets.

## Historical Conversion Status

The earlier run processed 168,052 of 168,390 inputs (99.80%), with 338 unconverted. Follow the shared validation procedure to determine whether your current inputs are complete.

### Meeting TDocs

| Item | Count |
|------|-------|
| DOC files to convert | 37,871 |
| DOCX files to copy | 109,905 |
| Total files | 147,776 |

### Change Requests

| Item | Count |
|------|-------|
| DOC files to convert | 1,472 |
| DOCX files to copy | 19,142 |
| Total files | 20,614 |

> About 26% of meeting inputs in that run were `.doc` files (37,871 of 147,776).

## Run the Converter

```bash
# Convert meeting and CR documents
python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --workers 4

# Convert meeting documents only
python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --target meetings --workers 4

# Convert CR documents only
python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --target change-requests --workers 4
```

## Technical Notes

- **Headless LibreOffice**: `soffice --headless --convert-to docx`
- **Separate profiles**: Use `-env:UserInstallation=file:///tmp/lo_RAN4_*/` to prevent file-lock conflicts during parallel conversion.
- **Timeout**: `SPECTRA_DOC_CONVERT_TIMEOUT` sets the per-file time limit in seconds (default: 600). If it expires, `killpg` terminates the process group.
- **Resume**: Skip an existing nonempty output after checking its ZIP CRC and XML. A failed check is recorded as an error.
- **Extension case**: Process `.DOC` and `.DOCX` using `suffix.lower()`.
- **Exit status**: An error, timeout, unconverted document, or missing output slot returns exit code 1.

## Output

```

## Conversion behavior

- **LibreOffice headless**: `soffice --headless --convert-to docx`
- **Separate profiles.** `-env:UserInstallation=file:///tmp/lo_RAN4_*/` prevents profile lock conflicts during parallel conversion.
- **Timeout.** The per-file budget is `SPECTRA_DOC_CONVERT_TIMEOUT` seconds (600 by default). On timeout, `killpg` terminates the process group.
- **Resume.** Skip a nonempty converted file only after it passes ZIP CRC and XML validation. An existing file that fails validation is logged as an error.
- **Letter case.** Extension matching uses `suffix.lower()` and accepts both `.DOC` and `.DOCX`.
- **Exit status.** Return exit code 1 for processing errors, timeouts, unconverted documents, or missing output slots.

## Output

```

## Validation

Follow the [shared DOC-to-DOCX validation and original-file preservation procedure](../../../../build/phase-0/README.md#doc-conversion) for checking conversions, identifying source formats, and maintaining the ledger of unconverted files. This page records the commands, historical measurements, and WG-specific findings.

**WG-specific findings and recovery**

For this WG's meeting documents and change requests, the earlier check found that extracted file sizes matched the corresponding entries in nested ZIP archives and that all expected extraction directories existed.

The ledger for this WG recorded 17 encrypted CFB files without a `WordDocument` marker, 17 zero-byte files, 7 conversions over budget, 3 files with a NASCA marker, 3 files with an even byte distribution and no recognizable header, and 2 files with a TSD marker. The three files without a recognizable header were R4-2218615, R4-2218616, and R4-2218619 from TSGR4_105. They matched their ZIP entries byte for byte, so extraction did not cause the damage. Among the zero-byte files, R4-2120213, R4-2404168, and R4-1814144 were already empty in the distributed ZIP archives.

> A conversion timeout describes that run, not a property of the document. Meeting contribution R4-2114538 (`.doc`) was listed as over budget, but an identical copy in the CR track had converted successfully. For a timed-out document, first check whether another track has a conversion of the same bytes (compare the SHA-256 of the originals). If it does, copy the conversion to the meeting track, clear the resolved entry from the ledger, and rerun Phase 6 for only that TDoc (`03 --meetings <folder> --resume`, followed by 04, 05, 06, 07, metadata, and `qdrant/02_load_qdrant.py --tdocs`). This was the only match found across the ledger.

No old conversions were found next to the five DRM-wrapped meeting files for this WG.

## Troubleshooting

### Issue: LibreOffice profile conflicts

- **Symptom**: Conversions are unusually slow with multiple workers.
- **Cause**: The `soffice` processes share the same profile (`~/.config/libreoffice/`) and wait for its lock.
- **Resolution**: Give each worker a separate profile using `-env:UserInstallation=file:///tmp/lo_RAN4_*/`.
- **Practice**: Always use separate profiles for parallel LibreOffice conversions. This practice was applied to the scripts for every WG.

### Issue: Uppercase DOC extensions

- **Background**: Some TDocs use the uppercase `.DOC` extension.
- **Response**: Normalize the extension with `file_path.suffix.lower()`.
- **Scale**: The RAN4 meeting inputs included 144 files with an uppercase `.DOC` extension.

## Historical Conversion Results

| Inputs | Converted | Copied | Errors | Timeouts | Time |
|--------|-----------|--------|--------|----------|------|
| Meetings | 37,534 | 109,905 | 282 | 55 | 464 min |
| CR | 1,471 | 19,142 | 0 | 1 | 11 min |

**Conversion rate**: 168,052 of 168,390 inputs = **99.80%** (338 unconverted, including additional conversions for meeting #117).
