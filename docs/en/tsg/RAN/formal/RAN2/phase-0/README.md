# RAN2 Phase-0: Data Collection & Preparation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-0/README.md)

## Purpose

Download original 3GPP RAN2 data and prepare it for parsing.

- Download meeting materials, change requests (CRs), technical specifications (TSs), and
  technical reports (TRs).
- Extract ZIP archives.
- Remove unnecessary files from the parsing inputs and convert legacy DOC files to DOCX.

## Sources

- **Meetings:** 3GPP FTP, `tsg_ran/WG2_RL2/TSGR2_{N}/`.
- **CRs:** 3GPP Portal CR lists and TSG meeting ZIPs from FTP, Releases 15–19.
- **TSs:** 14 specifications from 3GPP FTP, in the 38.3xx series plus 37.324.
- **TRs:** Eight reports from 3GPP FTP.

---

## Steps and recorded results

These counts come from each step's first run. The development environment added meetings
through Phase 10 later, which increased the file counts. Step 3 counts the final version
selected for each release. Later measurements appear under “Disk inventory from the original
development environment.”

| Step | Work | Recorded result |
|---|---|---|
| **[Step-1](step1_meetings-download.md)** | Download meeting materials | 60 meetings, 116,774 files |
| **[Step-2](step2_change-requests-download.md)** | Collect CR lists and download TSG ZIPs | 4,469 CRs, 621 TSG ZIPs |
| **[Step-3](step3_specifications-download.md)** | Download TSs | 14 TSs, 59 release-specific versions |
| **[Step-4](step4_extraction.md)** | Extract ZIPs | 119,413 meeting files and 8,407 CR files |
| **[Step-5](step5_data-cleanup.md)** | Remove unnecessary files | 51 items |
| **[Step-6](step6_data-transformation.md)** | Convert DOC to DOCX | 118,416 meeting files (43,508 DOC and 74,908 DOCX), 8,407 CR files (1,557 DOC and 6,850 DOCX) |
| **[Step-7](step7_tr-download.md)** | Download TRs | Eight TRs |

The CR counts refer to different records. Step 2 counted 4,469 rows in the downloaded CR CSV
(1,052 for Rel-15, 1,099 for Rel-16, 1,084 for Rel-17, 964 for Rel-18, and 270 for Rel-19).
At the same point the CR database had 4,477 entries, eight more. The preliminary survey's
9,065 entries (2,012 for Rel-15, 2,473 for Rel-16, 2,209 for Rel-17, 1,865 for Rel-18, and 506
for Rel-19) came from the Portal's per-release totals and count a different population.

**Preliminary survey:** [ran2_pre_research.md](ran2_pre_research.md) records the data observed
when Phase 0 started. Phase 1 design cites that record, so keep it rather than overwriting it
with new counts.

---

## Disk inventory from the original development environment

These observations come from the original development PC. To obtain counts for another PC,
check the selected collection scope and its run results. Paths below are relative to
`data/corpus/tsg/RAN/formal/`. The `source` directory holds downloads. The `derived` directory
holds extracted and converted files.

| Area | source | derived |
|---|---|---|
| Meetings `meetings/RAN2/` | 63 meeting folders (TSGR2_93–TSGR2_134, including bis and electronic meetings) and `meeting_list.txt`, 120,853 files, 15G | 61 meeting folders, 167,460 files, 26G |
| CRs `change-requests/RAN2/` | 20,323 files, 4.1G | 10,628 files, 1.6G |
| TSs `TS/RAN2/` | 31 spec folders (14 targets and reference specs 34.109, thirteen 36.3xx specs, 37.320, 37.340, and 37.355) and `metadata/` | 14 target specs |
| TRs `TR/RAN2/` | 25 TR folders and `metadata/`, 79 files | Eight target reports |

The derived meeting files included 122,583 DOCX (73.2%), 43,745 DOC (26.1%), 564 XLSX, 145 PPTX,
131 XLS, 121 ZIP, and 39 PDF.

---

## RAN2 overview

| Item | Description |
|---|---|
| **Area** | Layer 2 and Layer 3 protocols and radio resource control (RRC) |
| **TS series** | 38.3xx plus 37.324 |
| **TDoc identifier** | `R2-` followed by seven digits (`R2-NNNNNNN`) |
| **FTP path** | `tsg_ran/WG2_RL2/TSGR2_{N}/` |

## RAN2 data characteristics

1. **Meeting report names.** The ZIP is named for its TDoc number (`R2-NNNNNNN.zip`).
2. **Bis meetings.** Folder names use lowercase, as in `TSGR2_93bis`. Documents mix
   `BIS`, `Bis`, and `bis`.
3. **Electronic meetings.** Names use `-e`, `_e`, and `bis-e`, for example `TSGR2_109_e`,
   `TSGR2_110-e`, and `TSGR2_109bis-e`.
4. **TS series.** 38.3xx plus 37.324.

## Considerations for later phases

These observations come from the preliminary survey.

### TDoc List (Phase 1)

- **Alternate headers.** Three early XLSM files use `TDoc #`, `CR #`, `Spec #`,
  `CR revision #`, and `Agenda item #` rather than the standard names. Map them to the
  standard 31 columns.
- **Column counts.** Three early files have 32 columns, 37 files from the middle period have
  31, and 18 later files have 36. The five additional columns are UICC, ME, RAN, CN, and
  Clauses Affected.
- **Values in the wrong column.** The Release column contains TDoc numbers in #93-BIS (12%),
  #95-BIS (9%), and #96 (100%). Filter out values that do not start with `Rel-`.

### Meeting reports (Phase 2)

- **Moderator and FL Summary are rare.** The survey of all 58 reports found one Moderator and
  no FL Summary. “Rapporteur” occurs 26–117 times per report.
- **Charts and equations.** The survey found no charts. It found 28 OMML `m:oMath` and
  seven `m:oMathPara` elements across six reports, and four equation OLE objects without
  a ProgID in RAN2#95. Two equations occurred in decision text. Convert OMML to LaTeX
  with the same rules as RAN1.
- **Headings and body styles.** In addition to standard `Heading 1` through `Heading 6`
  and `Heading 9`, files use `MiniHeading`, `SubHeading`, `Agreement`, and
  `AgreementsBox`. Body styles include `Doc-text2` and `Doc-title`.

### TS, TR, and CR

- **TS headings.** Files use 3GPP-specific style codes such as `ZA`, `ZB`, `ZT`, and `ZU`.
- **CR share of 24.1%.** This is the percentage of TDoc List items classified as CRs.
  Specifications such as 38.331 (RRC) draw many CRs.
- **9,065 CRs.** This is the Portal's per-release total, explained under “Steps and recorded
  results.”

---

## Other phases

- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)

See each phase's README for its status.
