# Phase-0, Step-6: Data Transformation — DOC→DOCX (RAN5)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-0/step6_data-transformation.md)

## Objective

Convert legacy Word documents in `derived/` to `.docx` with LibreOffice in headless mode. Existing DOCX files stay in the same location for the later parsing stages.

## Historical Conversion Status

The counts, conversion results, and recovery notes below describe an earlier run. The command examples and technical notes describe the current options and exit conditions.

### Meeting TDocs

| Item | Count |
|------|-------|
| DOC files to convert | 23,078 |
| DOCX files to copy | 37,579 |
| Total files | 60,657 |

### Change Requests

| Item | Count |
|------|-------|
| DOC files to convert | 9,838 |
| DOCX files to copy | 24,303 |
| Total files | 34,141 |

In that run, 28.8% of the CR inputs were `.doc` files (9,838 of 34,141).

## Run the Converter

```bash
# Convert meeting and CR documents
python3 scripts/tsg/RAN/formal/RAN5/phase-0/transform/01_transform_doc_to_docx.py --workers 4

# Convert meeting documents only
python3 scripts/tsg/RAN/formal/RAN5/phase-0/transform/01_transform_doc_to_docx.py --target meetings --workers 4

# Convert CR documents only
python3 scripts/tsg/RAN/formal/RAN5/phase-0/transform/01_transform_doc_to_docx.py --target change-requests --workers 4
```

## Technical Notes

- **Headless LibreOffice**: `soffice --headless --convert-to docx`
- **Separate profiles**: Create a temporary directory for each conversion process and pass it as `-env:UserInstallation=file://{profile_dir}`.
- **Timeout**: `SPECTRA_DOC_CONVERT_TIMEOUT` sets the per-file time limit in seconds (default: 600). If it expires, `killpg` terminates the process group.
- **Resume**: Skip an existing nonempty DOCX after checking its ZIP CRC and XML. A failed check is recorded as an error. Use the shared validation procedure to verify correspondence to the original.
- **Extension case**: Process `.DOC` and `.DOCX` using `suffix.lower()`.
- **Exit status**: The script exits with code 1 if it counts any errors, timeouts, unconverted DOC files, or missing output slots.

## Output

```

## Conversion behavior

- **LibreOffice headless**: `soffice --headless --convert-to docx`
- **Separate profiles.** Create a temporary directory for each conversion call and pass it as `-env:UserInstallation=file://{profile_dir}`.
- **Timeout.** The per-file budget is `SPECTRA_DOC_CONVERT_TIMEOUT` seconds (600 by default). On timeout, `killpg` terminates the process group.
- **Resume.** Skip nonempty existing output after it passes DOCX ZIP CRC and XML validation. A failure is logged as an error. Use the shared verification procedure to check that output matches the original.
- **Letter case.** Extension matching uses `suffix.lower()` and accepts both `.DOC` and `.DOCX`.
- **Exit status.** Return exit code 1 for errors, timeouts, unconverted DOC files, or missing output slots.

## Output

```

## Validation

Follow the [shared DOC-to-DOCX validation and original-file preservation procedure](../../../../build/phase-0/README.md#doc-conversion) for checking conversions, identifying source formats, and maintaining the ledger of unconverted files. This page records the commands, historical measurements, and WG-specific findings.

**WG-specific findings and recovery**

In this WG's meeting documents, the earlier recovery restored overwritten originals at ten locations under `TSGR5_84_Ljubljana` and at `R5-201325` under `TSGR5_87_Electronic`. It removed obsolete `X.doc.docx` files at four locations under `TSGR5_87` (`R5-201764`, `R5-201766`, `R5-201768`, and `R5-201770`).

For `R5-215434` under `TSGR5_92_Electronic` and `R5-252974` under `TSGR5__107_Malta`, the recovery restored overwritten originals (`38.533 … TT.docx`) from the nested ZIP archives and reconverted each `.doc` to `X.doc.docx`. For `R5-245196` under `TSGR5__104_Maastricht`, the nested archive (`38.533 5.4.1.1+7.4.1.1 TT_V1.zip.zip`) had not yet been extracted. The recovery removed one trailing `.zip` from the directory name according to the extractor's naming rule and converted the `.doc`. The records did not establish why the archive had remained unextracted.

The ledger recorded 45 conversions over budget (28 meeting documents and 17 CRs), 10 encrypted CFB files without a `WordDocument` marker, and one zero-byte file.

The earlier investigation found no DRM-wrapped documents.

## Troubleshooting

### Issue: LibreOffice profile conflicts

- **Symptom**: Conversions are unusually slow with multiple workers.
- **Cause**: The `soffice` processes share the same profile (`~/.config/libreoffice/`) and wait for its lock.
- **Resolution**: Pass an independent temporary profile to `-env:UserInstallation` for each conversion and clean it up when the process exits.
- **Practice**: Use an independent profile for each conversion running in parallel.

### Issue: High share of CR inputs in DOC format (9,838 files)

- **Background**: The earlier RAN5 CR input included 9,838 `.doc` files.
- **Effect**: Conversions took longer. DOC files accounted for 28.8% of the CR inputs.
- **Response**: Use parallel workers and resume after a stopped run.
- **Practice**: Set the processing budget based on the number of files and measured conversion times for your inputs.

### Issue: Uppercase DOC extensions

- **Background**: Some TDocs use the uppercase `.DOC` extension.
- **Response**: Normalize the extension with `file_path.suffix.lower()`.

## Historical Conversion Results

| Inputs | Converted | Copied | Errors | Timeouts | Time |
|--------|-----------|--------|--------|----------|------|
| Meetings | 22,841 | 37,579 | 2 | 235 | 318 min |
| CR | 9,802 | 24,303 | 0 | 36 | 103 min |

**Totals from the table**: 94,525 of 94,798 inputs were converted or copied (**99.71%**), with 273 errors or timeouts (2 + 235 + 36). A separate summary from that run reported 94,510 of 94,798 (99.70%) and 288 unconverted files, a difference of 15 from this table.

### Issue: RAN5 conformance testing conversion timeouts

- **Symptom**: The DOC-to-DOCX step recorded 271 timeouts (235 meeting documents and 36 CRs).
- **Run conditions**: Earlier documentation noted a 60-second budget. The current default is 600 seconds per file.
- **Response**: Timeouts affected 271 of 94,798 inputs (0.29%). Preserve the ledger and original files, then rerun those inputs to verify the outcome.
- **Diagnosis**: Compare file size, table structure, and converter health against the logs for those inputs.
