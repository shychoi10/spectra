# Collecting RAN change requests

**English** · [한국어](../../../../../../../../scripts/common/corpus-collection/docs/tsg_ran/change-requests.md)

This guide explains what the scripts in `src/scripts/change-requests/` do and in what order to run them from SPECTRA's `scripts/common/corpus-collection/` project. See [how to verify the current collection scope](../cleanup-guide.md) for historical collection figures. Use the tools below to check your own installation.

## Run order

Run these commands from the collection project's root. They write original and derived files, so check the intended machine and paths first.

| Script | Input and action | Output |
|---|---|---|
| `01_crawl_portal_ran.py` | Uses POST requests to search the Portal for the 37 and 38 series in `spec_master_list.csv`. Reads TSG-approved rows and keeps those with a `target_release` of Rel-15 or later. | `data/data_raw/change-requests/portal_data_all_ran.json` |
| `02_classify_and_distribute_ran.py` | Assigns Portal rows to RAN1–5 by WG TDoc prefix, then explicit specification mapping, then specification series. | `data/data_raw/change-requests/tsg_ran/{WG}/{release}/metadata/cr_list.csv`. Unclassified rows go to `logs/change-requests/classify_unresolved_*.json`. |
| `03_generate_download_list_ran.py` | Resolves the WG and TSG Portal URLs in the classified CSVs to FTP redirect URLs. | `logs/change-requests/tsg_ran/{WG}/aria2c_input_{wg,tsg}.txt` |
| `04_download_with_aria2c_ran.py` | Downloads the generated lists with aria2c. | `wg_docs/` and `TSG/` directories per release |
| `03b_generate_missing_download_list.py` | Compares TDocs in the Portal JSON with the stems of nonempty ZIPs on disk and resolves missing URLs. | `aria2c_input_missing_{wg,tsg}.txt` and `logs/change-requests/missing_audit_report_*.json` |
| `04b_download_missing.py` | Downloads the missing files listed for aria2c. | The per-release paths named in the lists |
| `verify_pipeline_integrity.py` | Checks classification counts, possible truncation at 3,000 rows per specification, and freshness of source files. | `logs/change-requests/pipeline_integrity_*.json` |

```bash
python3 -B src/scripts/change-requests/01_crawl_portal_ran.py
python3 -B src/scripts/change-requests/02_classify_and_distribute_ran.py
python3 -B src/scripts/change-requests/03_generate_download_list_ran.py
python3 -B src/scripts/change-requests/04_download_with_aria2c_ran.py
python3 -B src/scripts/change-requests/03b_generate_missing_download_list.py
python3 -B src/scripts/change-requests/04b_download_missing.py
python3 -B src/scripts/change-requests/verify_pipeline_integrity.py
```

## Scope and failure handling

The release filters in `01` and `03b` cover Rel-15 onward. For each WG, `03` discovers existing `Rel-N` directories where N is at least 15 and processes them in numeric order. All three tools have no upper release limit. The scope of `03` depends on the directories and input CSVs on disk.

`01` can fill gaps from missing pages using rows from the previous JSON. It also retains previous rows when a request for a specification fails. In full mode, it refuses to replace the source JSON if the new total is less than 95% of the previous total. That threshold and the union with existing rows do not establish that the current Portal inventory is complete. Individual request failures produce exit code 1.

JSON, CSV, and aria2c lists are written to temporary files in the same directory before replacement. Each file is replaced atomically. Updates across multiple WG and release files are not a single transaction.

`03` returns exit code 1 if URL resolution fails and skips releases without input CSVs. `03b` compares release, document type, and TDoc number separately. It counts a ZIP as present if its entry list is readable and has at least one entry. That check does not calculate the CRC of the contents. If a list has no resolved URLs, `03b` atomically replaces that list with an empty file. URL resolution failures appear in the report under `ftp_failed` and produce exit code 1. Check the new report and exit status together.

The integrity checker compares row counts, pagination limits, and file timestamps. For individual CRs, check each source document and ZIP contents separately. Record collection, classification, download, and validation results separately.

## Original files and extraction

Original ZIPs go to `data/data_raw/change-requests/tsg_ran/{WG}/{release}/{wg_docs,TSG}/`. For extraction, see [the operations guide](../cleanup-guide.md) §10 and `src/scripts/extract/`. Collection rules are in [COLLECTION_RULES.md](../../COLLECTION_RULES.md).
