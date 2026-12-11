# Phase-0 — Collecting 3GPP documents

**English** · [한국어](../../../../tsg/build/phase-0/README.md)

Phase-0 downloads official documents for 3GPP RAN working groups (WGs) and prepares them for parsing. This guide covers collection methods and issues common to all WGs. For WG-specific details, see the corresponding Phase-0 guide under `docs/tsg/RAN/formal/RAN{N}/phase-0/`.

- **Working groups**: RAN1–5
- **Releases**: Rel-15 and later by default. TS and TR versions come from the official archive. CR releases come from the official Portal release list. See below for selection options and latest-version TR collection.
- **Document types**: Meeting records, change requests (CRs), technical specifications (TSs), and technical reports (TRs)

To determine how many files were collected and how much space they occupy, measure `data/` on your machine.

## Collection steps

| Step | Task | Details |
|---|---|---|
| Step 1 | Download meeting documents, including contributions, discussion records, and decisions, as well as the meeting minutes. | [step_1_meetings.md](step_1_meetings.md) |
| Step 2 | Download ZIP files of CRs approved by the TSG. | [step_2_change_requests.md](step_2_change_requests.md) |
| Step 3 | Download the final TS version for each release in the WG and extract it directly into folders by TS number and Release. | [step_3_specs_download.md](step_3_specs_download.md) |
| Step 4 | Extract meeting document and CR archives into document files. | [step_4_extraction.md](step_4_extraction.md) |
| Step 6 | Verify DOC/DOCX conversion and distinguish published originals from converted copies. | [Shared DOC→DOCX verification and original preservation](#doc-conversion) |
| Step 7 | Download the latest TR versions in the WG mapping and replace local originals with verified versions. | [Shared latest-version TR collection behavior](#tr-download) |

**How Step 2 searches for CRs.** It used to find CRs by Work Item number for each Release, which left out many CRs outside the chosen Work Item. It now searches by each TS in the WG mapping, without a Work Item filter. Rather than using a fixed list of FTP addresses, it reads the download link on the Portal page for each TSG TDoc. See the Step 2 guide for details.

<a id="doc-conversion"></a>

## Shared DOC→DOCX verification and original preservation

Each WG's `phase-0/transform/01_transform_doc_to_docx.py` handles DOC and DOCX in the meeting and CR `derived` directories. The output naming and the detection of originally published files follow `conversion_target`, `is_own_derivative`, and `nested_member_names` in the [conversion implementation](../../../../../scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py). See each WG's Step-6 guide for reproduction commands, measured counts, and WG-specific recovery cases.

The original verification for each WG counted documents with no converted copy of their own. The current unconverted-candidate count relies on the ledger, filenames, and initial byte signatures below. To confirm conversion and successful parsing, verify the actual output and run the parser that consumes it.

Extraction and conversion write to the same directory, so the original `.doc` stays in place after conversion. Earlier instructions about counting and comparing two directory trees predate the current single-directory layout. The check is unchanged: the number of `.doc` files without a converted copy must be zero. If a same-name `.docx` already exists and our converter did not create it, it is a separate original shipped alongside the `.doc` in the archive. Store the converted copy as `X.doc.docx`. The presence of an original does not count as successful conversion.

### Cleaning up older converted copies

For files produced under older naming rules, compare archive membership and file bytes before cleanup.

- If a converted `X.doc` overwrote the archive's `X.docx`, restore the original from the ZIP. When both `X.docx` and `X.doc.docx` remain after restoration, recheck which version the Phase-6 parser selects. See the paired-version rule in Phase-6 Step-1.
- If an older converted copy `X.docx` was never shipped and has a companion `X.doc.docx`, the current output target is `X.docx`. Remove the redundant `X.doc.docx` created under the former signature-based naming rule.

Earlier runs could use the same name for a published original and a converted copy, or use a generator signature to choose the conversion output name. The current naming check alone cannot distinguish those states. Compare the files with the original archive as described above.

### Identifying originals in nested ZIP files

The converter follows a directory's corresponding `<folder>.zip` member into the inner ZIP from the outer ZIP (`nested_member_names`). It treats a directory without a matching archive as an ordinary folder inside the ZIP.

Suppose `Y.zip` from a published ZIP was extracted to `Y/` and the intermediate ZIP was not kept in the output directory. The outer archive's member list alone cannot verify which files in `Y/` were originally published. Older versions could misidentify an original inner `X.docx` as a converted copy and overwrite it when converting the sibling `X.doc`.

### Unconverted candidates and the conversion-debt check

For an unconverted candidate, `logs/common/data-axis-restructure/unconvertible_doc.tsv` records the symptom, notes, path, and bytes. `scripts/common/data-integrity/record_unconvertible_reasons.py --write` appends entries it can explain using observed byte signatures and prior conversion records. `NASCA`, `%TSD-`, internal CFB names, and a uniform byte distribution are observations. They cannot by themselves establish a DRM cause, encryption format, or whether conversion is impossible. Budget overruns and failure messages describe earlier conversion runs, not current retry results.

`scripts/common/data-integrity/check_doc_conversion_debt.py` compares paths in the ledger with candidates that the filename and initial byte signatures do not exclude. A sibling filename or a `PK` signature by itself does not establish conversion, valid OOXML, or successful parsing. The tool also does not verify the ledger's cause column. By default, it checks declarations from the tools that consume the inputs, newly unexplained paths, ledger mismatches, and the existing baseline. `--list` only lists items and is distinct from the default blocking check. Prior WG diagnoses and success or failure counts are retained as historical run records.

### Older converted copies of DRM wrappers and follow-up cleanup

The two converters (Phase-0 `01_transform_doc_to_docx.py` and Phase-10 `03_transform_meeting.py`) remove a sibling `.docx` as an older conversion only when it satisfies **both** the current `is_own_derivative` check and the LibreOffice signature check (`is_libreoffice_output`). This decision is handled by `stale_drm_derivatives`. Deletion is irreversible, which is why both checks are required.

The converter leaves existing parse outputs in place. After removing an older converted copy, remove the affected TDoc directory in `vectordb/parsed/tdocs/` and the associated points in the TDoc collection. Verify the remaining outputs with `scripts/common/data-integrity/check_parsed_content_legibility.py` for the parsed tree and `scripts/common/data-integrity/check_vdb_tree_parity.py` for tree-to-collection parity.

Before `is_drm_wrapped` was introduced, the converters could pass a DRM wrapper with a `NASCA` or `%TSD-` signature to LibreOffice. That produced a `.docx` containing wrapper bytes interpreted as UTF-16 (for example, `㰣⌠乁千…` represents `<## NASCA DRM FILE - VER1.00 ##>`). The current converter skips wrapped files, but an older `.docx` left behind can still be copied as though it were a separate original and reach the Phase-6 parser. Follow the cleanup above for those files.

<a id="tr-download"></a>

## Shared latest-version TR collection behavior

[update_tr.py](../../../../../scripts/tsg/RAN/formal/common/phase-0/update_tr.py) reads each WG's TR list from `data/inventory/RAN/wg_spec_mapping.json`. For retrieved versions, attachment cases, and locations of parser input copies, see that WG's `phase-0/step7_tr-download.md`.

- **Latest versions and verified absences.** Confirm the specification directory exists in a successful parent listing from the official archive and compare body ZIPs in the directory by version code. Exclude `_attachments.zip` from body version candidates and downloads. Count a specification as `absent_verified` only when the parent listing confirms its absence. HTTP 403 or 404, a login page, and a truncated or structurally changed listing are verification failures. The process returns exit code 1 if any such failure occurs.
- **Skipping a verified unchanged version.** A filename and CRC match are necessary but not sufficient for `unchanged_verified`. The URL, SHA256, and size must also match the record of the prior verified download. The contents of every extracted ZIP member must also match. Download it again if the evidence is missing or the extracted files differ.
- **Replacing versions while keeping the originals.** Verify the new ZIP's CRC and the presence of a `.doc` or `.docx` body before extracting to a temporary location in the original folder and moving the files into place. Restore the previous files if replacement fails. On success, retain the previous ZIP, body, and other files in `source/{TR}/.history/`. These original versions are separate from run-log cleanup.
- **What `--dry-run` writes.** It runs HTTP queries but does not download the latest-version ZIP or replace the original files. It writes the actual listing HTML and lookup and hash-verification JSON under `logs/common/bootstrap/inputs/tr-http/`. It also writes the selection list and per-specification decisions to `logs/common/bootstrap/inputs/tr-download-{WG}.json`. This option is not a write-free check.

Release-specific collection via `download_ts_releases.py --doc-type TR` is separate from the latest-version route. It uses `source/{TR}/Rel-N/` under the same specification. The rules above for absence decisions and verification records apply to latest-version collection, not to other collectors.

## Directory layout

```
docs/tsg/build/phase-0/
├── README.md                       # This document
├── step_1_meetings.md              # Step 1 details
├── step_2_change_requests.md       # Step 2 details
├── step_3_specs_download.md        # Step 3 details
├── step_4_extraction.md            # Step 4 details
├── wg_report_naming_patterns.md    # WG differences in names, folder suffixes, and version labels
└── zero_byte_archive_losses.md     # Empty ZIP distribution and historical recheck results
```

Code and records are stored in the following locations. Use `ls` to inspect the files currently present.

- WG-specific collection code: `scripts/tsg/RAN/formal/RAN{N}/phase-0/` (`meetings/`, `change-requests/`, `extract/`, and `transform/`; RAN1 also has `TR/`).
- Shared collection code: `scripts/tsg/RAN/formal/common/phase-0/`
- Run records: `logs/tsg/RAN/formal/RAN{N}/phase-0/`
- Downloaded documents: `data/corpus/tsg/RAN/formal/{document type}/{WG}/`. Keep downloads in `source/` and extracted or converted outputs in `derived/`.
- Download inventories: `data/inventory/`

## Tools

- Python 3 — `requests` and `beautifulsoup4` for reading web pages, and `csv` and `json` for data processing.
- `aria2c` for downloading multiple files.
- Files are stored on the local disk.

---

## Common issues

### Empty listings from the 3GPP Portal

- **Symptom:** `crawl_by_spec.py` returns zero results for every WG. The HTTP response is 200, but the table contains no data rows.
- **Prior investigation:** Empty responses appeared after several thousand requests during CR collection across all WGs. The Specifications page also lacked data, so an IP-based restriction was considered at the time. In a new run, record the status and listing content, then check for access restrictions, authentication issues, or site problems.
- **Alternative for comparison:** Use the 3GPP CRDB file (FTP `Information/Databases/Change_Request/CRDB_YYYYMMDD.zip`) to cross-check results.
- **Request policy:** Wait at least 3 seconds between requests and collect one WG at a time. `crawl_by_spec.py` and the CR `02_generate_download_list.py` send one request at a time with a 3-second pause between requests.

### aria2c misinterprets a `#` in a URL

- **Symptom:** Files with `#` in the name, such as a TDoc List, fail to download.
- **Cause:** aria2c interprets `#` as the start of the HTTP fragment, ending the path at that point.
- **Resolution:** For RAN1–5, `collect_urls.py` encodes `#` as `%23` in the URL.
- **Affected files:** TDoc Lists for all WGs (`TDoc_List_Meeting_{WG}#{N}.xlsx`).

### Missing files after transfer from another machine

- **Symptom:** The transferred dataset lacked files with `#` in their names, recent meeting documents, and some CR ZIPs.
- **Resolution:** Compare filenames with the FTP listing one by one and re-download the missing files.
- **Follow-up:** After transferring a dataset, reconcile it against the FTP originals by filename.
