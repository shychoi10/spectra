# Step 3: Specification downloads

**English** · [한국어](../../../../tsg/build/phase-0/step_3_specs_download.md)

Download TS documents for RAN1 through RAN5 by release from the official 3GPP archive. The shared collector also supports TR in the same release-specific layout. See `docs/tsg/RAN/formal/RAN{N}/phase-0/step3_specifications-download.md` for WG-specific specification lists and earlier collection records.

## Collection scope

- **Specifications.** The WG-specific `TS` or `TR` list in `data/inventory/RAN/wg_spec_mapping.json`. The default is the whole mapping for that WG and type. Use `--specs` for a subset.
- **Versions.** By default, select the highest (minor, patch) version in the archive for each release from Rel-15 upward. For this tool, that is the release's final version. Later runs may choose a different version as the archive is updated.
- **FTP path.** `https://www.3gpp.org/ftp/Specs/archive/{series}_series/{spec}/`. The first number determines the series (37.324 uses `37_series`).

## Version selection rules

The three characters at the end of the basename (`j30` in `38214-j30.zip`) encode `{major}{minor}{patch}` in base 36. Here `f` is 15, `g` is 16, `h` is 17, `i` is 18, and `j` is 19.

1. Group listed ZIPs by major version.
2. Select the greatest (minor, patch) pair in each group as that release's final version.
3. The default selects major versions 15 and higher. Use `--min-release` and `--max-release` for an inclusive interval, or `--releases` for a discrete selection.

If the selected interval has no matching version, the tool records `no_matching_release`. With explicit `--releases`, every selected specification must have all requested releases. Missing releases are recorded and cause exit 1. Explicit requests also fail if the official parent listing confirms that the specification itself is absent.

## Collect selected specifications and releases

This first example previews Rel-17 through Rel-19 for two specifications. `--dry-run` accesses official listings over HTTP and writes verification records. It does not download or extract ZIPs or write the download CSV.

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py \
  --wg RAN1 --doc-type TS --specs 38.211 38.214 \
  --min-release 17 --max-release 19 --dry-run
```

Review the list, then remove `--dry-run` to download the selected sources. To select separated releases, list them explicitly.

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py \
  --wg RAN1 --doc-type TS --specs 38.211 --releases 17 19
```

| Option | Meaning |
|---|---|
| `--doc-type TS` or `TR` | Selects the corresponding document type from the WG mapping. Defaults to `TS`. |
| `--specs NUMBER ...` | Selects distinct specification numbers from the WG and document-type mapping. Omit to select the whole mapping. |
| `--min-release N` | Minimum major version within the interval. Defaults to 15. |
| `--max-release N` | Maximum major version within the interval. Unbounded by default. |
| `--releases N ...` | Select only the specified major versions. Use separately from `--min-release` and `--max-release`. |
| `--dry-run` | Check the official listing and selected versions and write a separate run record. |

Release arguments use integer `17`, not `Rel-17`. The current three-character base-36 filenames support major versions 1 through 35. CR Portal release codes are a separate system. Invalid WGs, specification numbers, repeated conditions, and reversed intervals are rejected before HTTP access.

These options are for the **standalone source collector**. For a complete path from selected RAN1–RAN5 TS and TR sources to the knowledge graph and Vector DB, use installer `--build-mode bounded`. Set each WG with `--scope` and choose documents with `--document WG:KIND:SPEC:RELEASE`. This supports TS and TR across multiple WGs and individual releases per specification. Choose one release per WG, document type, and specification. For stages up to conversion, graph, or vector ingestion, select the appropriate cutoff with `--until` in [installation guide §5.2](../../../common/process/internal_install_guide.md#52-select-the-data-for-your-work).

Full bootstrap uses `--build-mode full` to collect and validate the entire mapping for the chosen WG. Standalone partial downloads and full-build input contracts serve different roles. When connecting a new WG or document type, design input mappings, parsers, loaders, and CQ coverage together. See the [ontology extension guide](../../../common/process/internal_ontology_guide.md).

## Processing order

| Order | Script under `scripts/tsg/RAN/formal/common/phase-0/` | Purpose |
|---|---|---|
| 1 | `download_ts_releases.py --wg RAN{N} --doc-type TS` | Downloads and extracts the final ZIP for each release. Skips files already received without deletion. Records `ExistsUnusable` if an existing ZIP is empty, is not ZIP format, or lacks a `.doc` or `.docx` body, and `OtherFinalPresent` if a different final ZIP is already in the release folder. Such cases fail without a download. Failure rows do not replace metadata for existing downloads. Unsuccessful downloads or extractions cause exit 1. |
| 2 | `transform_ts_doc_to_docx.py --wg RAN{N}` | Converts versions distributed only as `.doc` to `.docx` with LibreOffice and writes to the `derived` slot. Conversion failures cause exit 1. |
| 3 | `ts_cover_metadata.py --wg RAN{N}` | Reads `(Release N)` and `3GPP TS … V x.y.z` from the title page and compares them to the release directory. Reads `_cover.docx` for multipart distributions. |

Converted `.doc` files belong in `derived` rather than `source` because they are not the distributed 3GPP bytes. Downstream parsers read both slots through `ts_release_slots.release_docx()`, preferring `source` for duplicate names.

In `scripts/common/bootstrap/stages.yaml`, the corresponding order is `p0.ts.download`, `p0.ts.transform`, then `p0.ts.cover_metadata`.

## Storage layout

```
data/corpus/tsg/RAN/formal/TS/{WG}/
├── source/
│   ├── {spec}/
│   │   ├── Rel-15/   # final ZIP and extracted .docx or .doc
│   │   ├── ...
│   │   └── Rel-19/
│   └── metadata/release_download_metadata.csv
└── derived/
    └── {spec}/{Rel-N}/   # .docx converted from .doc
```

- Download metadata columns are `spec, release, version, version_code, filename, status, size_kb, timestamp`. Merge on (spec, release).
- Title-page comparison results are in `logs/tsg/RAN/formal/{WG}/phase-0/ts-cover/release_cover_verification.csv`. States are `MATCH`, `MISMATCH_RELEASE`, `MISMATCH_VERSION_MAJOR`, `NO_COVER`, `NO_FILE`, and `DEFERRED_DOC`.

## Run results and records

Collection counts depend on the local mapping and release selection and the state of the official archive. Read the console counts for downloads, existing files, official archive absences, and failures, plus the following records.

- Default full live run — `logs/common/bootstrap/inputs/spec-archive-{TS|TR}-{WG}.json`
- Selected specification or release runs and all dry runs — `spec-archive-{TS|TR}-{WG}-selection-{SHA256}.json` in the same directory
- HTTP evidence — archive HTML and request records under `logs/common/bootstrap/inputs/tr-http/`
- Metadata for received versions — `release_download_metadata.csv` as described above

The selection record's SHA-256 covers sorted specification numbers, release conditions, and dry-run status. The same selection uses the same path. Partial and dry runs preserve earlier full-run records. The console and JSON `receipt_path` report the actual path. The CSV merges existing (spec, release) rows and atomically replaces the completed file.

JSON `complete` means this run met its collection conditions. Check later parsing, loading, and CQ results for ontology and Vector DB completion. Verify the actual specification, version, and release from the cover in `release_cover_verification.csv`.

### Release-specific and latest-version TR layouts

`download_ts_releases.py --doc-type TR` retains versions under `TR/{WG}/source/{spec}/Rel-N/`. Full bootstrap separately runs `update_tr.py --wg {WG}` to write the latest flat version to `TR/{WG}/source/{spec}/`. TR input promotion verifies the full mapping record for that latest-version layout.

`update_tr.py` also accepts `--specs NUMBER ...` and `--dry-run`. A full live run records `tr-download-{WG}.json`, and partial or dry runs record `tr-download-{WG}-selection-{SHA256}.json`. Check the console and `receipt_path` for the actual location. Partial records preserve the bytes of existing full collection records and cannot promote full TR input.

## Main issues

### Filenames for specification subparts

- **Symptom.** Some specifications with hyphens, such as 38.101-1, had no ZIP match.
- **Cause.** Hyphens were normalized on only one side of the comparison with FTP names like `38101-1-j31.zip`.
- **Current behavior.** `update_tr.inspect_archive()` removes `.` and `-` from both the specification number and archive name. `fetch_zip_list()` uses the validated result and reads the version code after the final `-` in the filename.

### Specification parent number missing from FTP

- Keep exact subpart numbers in the mapping. The shared validator first selects the exact `{spec}/` from an official parent listing returned with HTTP 200. It uses `{spec}-1/` as a compatibility path only if a parent number was requested and that child is actually listed. If only other subparts exist, it fails and requests an exact mapping. A 403 or 404 is reported as an error, not assumed to mean absence. Only an absence confirmed from the official parent listing becomes `absent_verified`.

## Next step

The Phase 3 TS parser (`scripts/tsg/RAN/formal/RAN{N}/phase-3/ts-parser/parse_ts_docx.py`) uses `ts_release_slots.release_scope()` to select (specification, release) pairs with a `.docx` body.

## References

- 3GPP Specifications — https://www.3gpp.org/specifications-technologies/specifications-by-series
- 3GPP FTP — https://www.3gpp.org/ftp/Specs/
