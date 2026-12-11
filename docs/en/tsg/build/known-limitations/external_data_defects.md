# External Data Defects (KL)

**English** · [한국어](../../../../tsg/build/known-limitations/external_data_defects.md)

**Status.** Classification of limitations in the source materials.<br>
**Scope.** Previous observations of unreadable 3GPP files, report publication status, and self-references. The sections below describe the evidence and how the system handles each case.

---

## 1. Classification criteria

Classify a case as KL when all three conditions hold.

1. The official file or listing is unreadable, incomplete, or internally inconsistent.
2. Downloading and parsing the same source again reproduces the observation.
3. Preserving the source faithfully means recording the condition. Resolving it requires another source document or a correction to the publication.

The total is **35 cases**: six Phase-0 cases, 18 RAN4 chairman report drafts, and 11 self-referencing documents.

---

## 2. Six Phase-0 cases

| # | Item | Source condition |
|:-:|------|------------------|
| 1 | RAN1 R1-1903457 | ZIP protected by a 3GPP password |
| 2 | RAN3 R3-204262 | Corrupted FTP file of 222 bytes |
| 3 | RAN4 R4-2404168 | Empty FTP file |
| 4 | RAN4 R4-2120213 | Empty FTP file |
| 5 | RAN4 R4-1814144 | Empty FTP file |
| 6 | RAN4 TR 38.818 | Unpublished by 3GPP (draft v4.0.0) |

---

## 3. Draft or skeleton RAN4 chairman reports

### 3.1 Classification

An earlier FTP inspection found **draft or skeleton files**. The category means that the inspection did not find a final report for the meetings and locations listed below. It describes the publishing status and file contents, not the authors' progress.

### 3.2 Affected meetings (18)

The 18 cases are the meetings with numeric counts for active decisions and `not_treated`. RAN4#108bis is an additional reference row noting an absent `parsed_reports` output. It is outside this count and the total of 35 in §1.

| Meeting | Active decisions | not_treated count | Note |
|---------|:-:|:-:|------|
| RAN4#99 | 0 | 0 | Empty report |
| RAN4#103 | 0 | 2,574 | Draft |
| RAN4#106 | 0 | 0 | Empty report |
| RAN4#107 | 0 | 2,660 | Draft |
| RAN4#108 | 0 | 2,775 | Draft |
| RAN4#108bis | (No parsed_reports output) | - | Bis meeting |
| RAN4#109 | 0 | 2,898 | Draft |
| RAN4#110 | 0 | 2,829 | Draft |
| RAN4#110bis | 0 | 1,857 | Draft |
| RAN4#111 | 0 | 2,722 | Draft |
| RAN4#112 | 0 | 2,386 | Draft |
| RAN4#112bis | 0 | 1,631 | Draft |
| RAN4#113 | 0 | 2,216 | Draft |
| RAN4#114 | 0 | 2,195 | Draft |
| RAN4#114bis | 0 | 1,570 | Draft |
| RAN4#115 | 0 | 2,525 | Draft |
| RAN4#116 | 0 | 2,581 | Draft |
| RAN4#116bis | 0 | 1,525 | Draft |
| RAN4#117 | 0 | 2,248 | Draft (only skeleton on FTP) |

### 3.3 Evidence from the earlier inspection

These observations describe the files available when inspected. The observation time was not recorded here, so check FTP for current availability.

1. **3GPP FTP inspection.**
   - The RAN4#117 `/Report/` directory contained only `Skeleton Report_RAN4#117_v1.docx`.
   - The RAN4#107 `/Reports/` directory contained only `Draft_MeetingReport_*.docx` files.
2. **MD5 comparison.** Local `Final_Report_RAN4-117.docx` matched the published `Skeleton Report_RAN4#117_v1.docx` (bcaf866360...).
3. **Content analysis.** Entries marked `not treated` predominated across the 18 meetings. The analysis found zero decisions marked agreed, noted, approved, or endorsed.

### 3.4 System handling

1. **Neo4j Meeting tag.** Set `_chairman_report_status='draft'` for the 18 meetings.
2. **Conditional RAN4 Phase-10 CQ-K3 pass.** Treat draft meetings as not applicable.
   ```text
   if m._chairman_report_status == 'draft':
       return PASS, detail="N/A: 3GPP did not publish finalized chairman report"
   ```
3. **Meetings with a final report.** Set `_chairman_report_status='final'` (37 meetings).

### 3.5 Updating after a final report is published

- Check the official FTP `/Reports/` or `/Report/` directory for the new report and preserve the downloaded file.
- Reparse and reload that report, then compare its extracted decisions with the document.
- Update the Meeting's report status based on the comparison and run Phase-10 validation.

These are maintenance steps. The current Phase-10 path has no verified automatic execution of the previously proposed separate watcher.

---

## 4. Self-referencing documents (11)

### 4.1 Classification

A published TDoc list can name a document as its own previous revision, next revision, or original liaison statement. Self-revision is inconsistent, but a fresh download and parse reproduce the published entry. The parser preserves it as a self-loop in the knowledge graph.

### 4.2 Documents and source fields

| WG | TDoc | Meeting | Self-reference in the source TDoc list | Self-loop relationships |
|----|------|---------|---------------------------------------|-------------------------|
| RAN1 | R1-2106341 | RAN1#105-e | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN2 | R2-1806413 | RAN2#101bis | `Original LS` | `ORIGINAL_LS` (1) |
| RAN2 | R2-2302049 | RAN2#121 | `Original LS` | `ORIGINAL_LS` (1) |
| RAN4 | R4-1811916 | RAN4#88 | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-1915604 | RAN4#93 | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-1915869 | RAN4#93 | `Is revision of` (`Revised to` includes self and R4-1915915) | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2114749 | RAN4#100-e | `Is revision of` (`Revised to` includes self and R4-2115049) | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2115019 | RAN4#100-e | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2115045 | RAN4#100-e | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2220446 | RAN4#105 | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2314484 | RAN4#108 | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |

RAN3 and RAN5 had zero cases. All 11 entries were verified in the source spreadsheet rows under `ontology/input/tsg/RAN/formal/meetings/{WG}/TDoc_List/`. The three later additions (R2-1806413, R4-1811916, R4-2220446) were checked against `TDoc_List_Meeting_RAN2#101-Bis.xlsx`, `TDoc_List_TSGR4_88.xlsx`, and `TDoc_List_TSGR4_105.xlsx`, respectively.

### 4.3 Count documents rather than edges

The `data_quality_self_loop` CQ formerly counted **edges** with `MATCH (n)-[r]->(n) WITH count(r)`. The source issue applies to a **document**. One document can have one or two self-reference fields, so an edge count can exceed the threshold without any increase in affected documents.

The earlier record expected the RAN4 count of six edges to become 12 after reload because the six known documents each had two edges. The reload measured **16 edges on eight documents**. The four additional edges came from two new entries, R4-1811916 and R4-2220446. The change of ten edges therefore did not directly indicate which two documents were newly counted.

The CQ now counts documents with `WITH count(DISTINCT n)`. These counts match §4.2: RAN1 1, RAN2 2, RAN3 0, RAN4 8, and RAN5 0. The reviewer can compare an increased count directly against the document inventory. This change keeps the same classification and aligns the counting unit with the list.

### 4.4 System handling

Keep source relationships so the graph represents the published list. Pin the measured document count as the baseline using the inventory in §4.2.

---

## 5. Report status and CQ interpretation

Set the status using the file and FTP path inspected. Preserve `not treated` as the item's recorded status. It is distinct from an approved resolution.

RAN4 Phase-10 CQ-K3 in `post_validate.py` returns `passed=True` with an N/A note when `_chairman_report_status='draft'`. The summary counts this as PASS for status handling, which is distinct from validating resolution extraction against a final report. With no draft tag or with a final report, run the ordinary resolution-count check. Apply this distinction to the table below and saved validation results.

---

## 6. Affected competency questions

| CQ | Scope | Draft report handling |
|----|-------|-----------------------|
| Phase-10 CQ-K3 (resolution count) | Incremental Phase-10 processing | Draft → N/A (`passed=True`) |
| Resolution CQs in other phases | Phase-2 CQs | Unaffected (validation primarily uses final reports) |

---

## 7. Validation

These are recorded results from the earlier RAN4#117 `post_validate` rerun, not a new service run for this wording revision.

- BEFORE: 12/13 PASS, CQ-K3 FAIL
- AFTER: **13/13 PASS** (CQ-K3 PASS with the N/A note)
- Zero regressions
