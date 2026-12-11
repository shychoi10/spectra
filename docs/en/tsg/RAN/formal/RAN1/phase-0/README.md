# RAN1 Phase-0: Data Collection & Preparation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-0/README.md)

## Goal

Download RAN1 documents from 3GPP and prepare them for parsing.

- Download the originals: meeting documents, change requests (CRs), technical specifications (TSs), and technical reports (TRs).
- Extract ZIP archives.
- Remove files that are unnecessary for parsing and convert legacy formats such as DOC to DOCX.

## Data sources

- **Meeting documents:** 3GPP FTP. Phase 0 downloaded TSGR1_84 through TSGR1_123, covering 63 directories including electronic meeting and bis variants. Phase 1 loaded 60 Meeting nodes into the knowledge graph.
- **CRs:** 3GPP Portal and FTP (Rel-15 through Rel-19).
- **TSs:** 3GPP FTP. Version j30 for 38.211–214 and 38.291, j20 for 38.215, and j00 for 38.201 and 38.202.
- **TRs:** 3GPP FTP. 26 reports in the 38.7xx–38.9xx series.

---

## Steps

These figures come from the recorded Phase 0 run. The number of files on disk increased when Phase 10 collected newer meetings. Step 3 below uses the counts for the current method, which downloads the final version for each release. See the [disk measurements](#%EC%A7%80%EA%B8%88-%EB%94%94%EC%8A%A4%ED%81%AC-%ED%98%84%ED%99%A9) for the counts after further collection. Recheck the scope and counts for your own run.

| Step | Task | Recorded result |
|------|------|-----------------|
| **[Step-1](step1_meetings-download.md)** | Download meeting documents | 63 meetings, 121,284 files |
| **[Step-2](step2_change-requests-download.md)** | Download CRs | 1,845 CRs, 640 files, 81.9% of the target items |
| **[Step-3](step3_specifications-download.md)** | Download TSs | 8 TSs, 36 release-specific versions |
| **[Step-4](step4_extraction.md)** | Extract ZIP archives | 119,743 ZIP archives targeted, 126,028 files extracted |
| **[Step-5](step5_data-cleanup.md)** | Clean up files before parsing | Removed 156 MB across 60 meetings |
| **[Step-6](step6_data-transformation.md)** | Convert file formats (such as DOC to DOCX) | Finished conversion and cleanup |
| **[Step-7](step7_tr-download.md)** | Download and prepare TRs | 26 TRs, 104 MB, 45 DOCX files |

---

## Recorded results in detail

### Download (Steps 1–3)

**Meeting documents** (Step 1)
- 63 meeting directories (TSGR1_84 through TSGR1_123, including electronic meeting and bis variants)
- 121,284 files
- About two hours with aria2c

**CRs** (Step 2)
- Collected 1,845 CRs across five releases, Rel-15 through Rel-19.
- Downloaded 640 TSG TDoc ZIP files. For Tier 1, this covered 1,476 of the 1,803 target CRs (81.9%).
- Covered all eight target specifications (38.201–202, 38.211–215, and 38.291).
- Took about six minutes with parallel URL collection and aria2c.

**TSs** (Step 3)
- Eight specifications (Tier 1: 38.211–215, Tier 2: 38.201–202, Tier 4: 38.291)
- 9.2 MB
- Versions: j30 (38.211–214 and 38.291), j20 (38.215), j00 (38.201 and 38.202)
- About two minutes with Python requests

**TRs** (Step 7)
- 26 reports (38.7xx–38.9xx)
- 104 MB of ZIP files, 45 DOCX files after conversion
- Selected the latest version of each report from FTP.
- Used Python requests.

### Extraction (Step 4)

- Step 4 targeted 119,743 meeting ZIP archives out of the 121,284 meeting files collected. The 640 CR ZIP files and 8 TS ZIP files come from separate records for their respective collection steps. The current Step 3 downloader handles TS extraction.
- The meeting archives produced 126,028 files totaling 42 GB.
- The final summary recorded 119,728 of 119,743 ZIP archives (99.9875%). The [Step 4 count reconciliation](step4_extraction.md#overall-results) distinguishes the original validation report's categories from the current success criteria.

| Material | Processing result |
|----------|-------------------|
| Meeting documents | 119,743 ZIP archives produced 126,028 files (42 GB) |
| CRs | 640 ZIP archives yielded about 3,258 DOCX files after conversion |
| TSs | 8 ZIP archives yielded 8 files (9.2 MB) |

### Cleanup before parsing (Step 5)

| Removed | Size |
|---------|------|
| System metadata (`__MACOSX`, `.DS_Store`) | 40 MB |
| Archived minutes (Archive directories and Draft versions) | 106 MB |
| Temporary files (`.tmp`, empty directories) | Less than 1 MB |
| **Total** | **156 MB** |

After cleanup, none of the 60 meetings had Archive directories or duplicate drafts. The expected directory structure was present in 59 of the 60 meetings (98.3%).

---

<a id="지금-디스크-현황"></a>

## Disk measurements after further collection

These figures were measured under `data/corpus/tsg/RAN/formal/` when this document was updated (`find -type f`, `du -sh`). Run the same commands to confirm the actual input scope and counts for your run.

| Material | Originals (`source/`) | Prepared files (`derived/`) |
|----------|--------------------------|-------------------------------|
| Meeting documents (`meetings/RAN1/`) | 69 meeting directories (TSGR1_84 through TSGR1_127) plus `meeting_list.txt`, 126,463 files, 34G | 66 meeting directories, 155,930 files, 50G |
| CRs (`change-requests/RAN1/`) | 3,057 files, 457M | 3,861 files, 331M |
| TSs (`TS/RAN1/`) | 15 specification directories (8 targets plus 36.201, 36.211–214, 36.216, and 37.213) plus `metadata/`, 124 files | 8 specification directories, 14 files |
| TRs (`TR/RAN1/`) | 112 files | 26 TR directories, 88 files |

The source directories for individual TSs contain the latest ZIP alongside `Rel-15` through `Rel-19` subdirectories. `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py` downloads the release-specific versions.

File formats under `meetings/RAN1/derived/` at the time of the measurement:

| Format | Count | Share | Parsing |
|--------|-------|-------|---------|
| DOCX | 122,947 | 78.8% | Primary input |
| DOC | 23,371 | 15.0% | Primary input |
| PPTX / PPT | 4,204 / 871 | 3.3% | Optional |
| XLSX | 2,920 | 1.9% | Optional |
| ZIP | 716 | 0.5% | Skipped |
| PDF | 284 | 0.2% | Supplemental |
| Other (TXT, XLS, CSV, XLSM, DOCM, and so on) | 617 | 0.4% | Skipped |

---

## Directory layout

```
data/corpus/tsg/RAN/formal/         # source / derived sit below the WG directory
├── meetings/RAN1/
│   ├── source/                # Step 1: downloaded originals
│   │   └── TSGR1_XXX/
│   │       ├── Docs/          (ZIP)
│   │       └── Report/        (ZIP)
│   └── derived/               # Step 4: extracted files (Step 5 cleans them up)
│       └── TSGR1_XXX/
│           ├── Docs/
│           │   └── R1-XXXXXXX/
│           │       └── *.doc(x)
│           └── Report/
│               └── Final_Minutes_*/
├── change-requests/RAN1/
│   ├── source/                # Rel-XX/TSG/ (ZIP)
│   └── derived/
│       └── Rel-XX/TSG/
│           └── RP-XXXXXX/
│               └── 38.21X_CR*.doc(x)
├── TS/RAN1/
│   ├── source/                # 38.21X/ (latest ZIP and Rel-XX/)
│   └── derived/
│       └── 38.21X/
│           └── 382XX-j30.docx  # j30 for 38.211–214 and 38.291, j20 for 38.215, j00 for 38.201 and 38.202
└── TR/RAN1/                   # Step 7
    ├── source/                # 38.XXX/ (ZIP)
    └── derived/
        └── 38.XXX/
            └── 38XXX-*.docx
```

---

## Where to find documentation and scripts

Each step has three related components:

1. **Step documentation** (`stepN_*.md` in this directory). Use these files as the reference for downloading, extracting, and cleaning up inputs, as well as for performance and troubleshooting.
2. **Scripts** (under `meetings/`, `change-requests/`, `extract/`, `transform/`, and `TR/` in `scripts/tsg/RAN/formal/RAN1/phase-0/`). Scripts for multistep jobs use numbered filename prefixes from 01 through 06.
3. **Run logs** (under `logs/tsg/RAN/formal/RAN1/phase-0/`). The recorded workspace retained only `transform/` and `ts-cover/`.

---

## Workflow

### Download (Steps 1–3)

```
1. List inputs   → 2. Download             → 3. Verify
   (FTP/Portal)     (aria2c/requests)          (checksums)
```

### Extract archives (Step 4)

```
1. Find ZIPs → 2. Extract → 3. Verify counts → 4. Clean up metadata
   (find)       (unzip)      (count)             (metadata)
```

### Clean up (Step 5)

```
1. Inspect → 2. Classify candidates → 3. Remove → 4. Verify
   (find)     (safe to remove?)       (rm -rf)    (check)
```

---

## Required tools

```bash
sudo apt install -y aria2 python3-requests python3-bs4
pip3 install requests beautifulsoup4
```

- **aria2c:** Download many files at once (Steps 1–2).
- **Python requests:** Download smaller sets of files (Step 3).
- **BeautifulSoup4:** Read 3GPP Portal HTML (Step 2).
- **Python zipfile:** Extract ZIP files (Step 4). The extractor falls back to 7z for unsupported compression methods and libarchive for files with a RAR signature. Use the shared bootstrap and `doctor.py` to install and check these helper tools.

---

## Recorded runtimes

| Step | Task | Volume processed | Time | Method | Success rate |
|------|------|------------------|------|--------|--------------|
| 1 | Download meeting documents | 121,284 files | Two hours | aria2c | 100% |
| 2 | Download CRs | 640 files | One to two hours | Portal + aria2c | 100% |
| 3 | Download TSs | Eight specifications | 1.5 minutes | requests | 100% |
| 4 | Extract archives | 119,743 meeting ZIP archives | Two to three minutes | unzip (8 threads) | 99.9875% |
| 5 | Clean up | More than 5,000 files | About 10 minutes | rm + find | 100% |
| 6 | Convert formats | 116,952 DOCX and 4,174 PPTX files | One to two hours | LibreOffice (8 workers) | About 99% |
| 7 | Download, extract, and convert TRs | 26 reports | Under five minutes | requests + LibreOffice | 100% |

Steps 1–7 took about five to six hours in total.

---

## Related documentation

### Project documentation
- **Project rules:** [CLAUDE.md](../../../../../reference/CLAUDE.md)
- **Documentation index:** [README.md](../../../../../README.md)

### Phase 0 step guides
- [Step-1: Download meeting documents](step1_meetings-download.md)
- [Step-2: Download CRs](step2_change-requests-download.md)
- [Step-3: Download TSs](step3_specifications-download.md)
- [Step-4: Extract ZIP archives](step4_extraction.md)
- [Step-5: Clean up files before parsing](step5_data-cleanup.md)
- [Step-6: Convert file formats](step6_data-transformation.md)
- [Step-7: Download and prepare TRs](step7_tr-download.md)

### Other phases
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology Extension](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: TDoc VectorDB](../phase-6/README.md)
- [Phase-7: TS Section VectorDB](../phase-7/README.md)
- [Phase-8: CR VectorDB](../phase-8/README.md)
- [Phase-9: TR Section VectorDB](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)

## Issues affecting multiple steps

### aria2c could not download URLs containing `#`
- **Symptom:** Files with URLs containing `#` did not download.
- **Cause:** aria2c interpreted `#` as the start of a URL fragment instead of treating it as part of the filename and using `%23`.
- **Recorded fix:** The RAN1 URL collector percent-encoded the `#` in filenames. The current `collect_urls.py` delegates URL collection and list validation to the shared `scripts/tsg/RAN/formal/common/phase-0/meeting_urls.py`.
- **What to check:** Percent-encode filename `#` characters in URLs passed to aria2c.

### Filenames containing `#` were skipped during workspace transfer
- **Symptom:** Files such as `TDoc_List_Meeting_RAN1#100.xlsx` did not transfer.
- **Cause:** The transfer tool interpreted `#` as a special character.
- **Fix:** Compared filenames one by one against the FTP listing and downloaded the missing files again.
- **What to check:** After a transfer, compare the destination listing against the FTP source. Pay particular attention to filenames containing `#`.

### Extracted files were mixed into the source directory
- **Symptom:** Under `data/corpus/tsg/RAN/formal/meetings/RAN1/source/`, the TSG folders contained 115 extracted directories alongside the original archives.
- **Cause:** The extraction script unpacked archives directly in the source directory.
- **Fix:** Removed the 115 extracted directories and kept the ZIP archives in the source directory.
- **What to check:** Keep originals in `source/` and extract into `derived/`.

### Cross-checking CRs with CRDB when the Portal is unavailable
- **Symptom:** The 3GPP Portal blocked the client's IP address, preventing CR collection.
- **Cause:** 3GPP Portal access restrictions.
- **Fix:** Cross-check the CR CSV against `Information/Databases/Change_Request/CRDB_YYYYMMDD.zip` on FTP.
- **What to check:** Use the CRDB ZIP as an additional source to avoid relying solely on the Portal.

---

### External resources
- 3GPP FTP: `ftp://ftp.3gpp.org/` (`https://www.3gpp.org/ftp/` over HTTPS)
- 3GPP Portal CR search: `https://portal.3gpp.org/ChangeRequests.aspx`
