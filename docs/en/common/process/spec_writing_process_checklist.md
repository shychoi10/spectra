# Checklist for carrying pre-scan findings into a Spec

**English** · [한국어](../../../common/process/spec_writing_process_checklist.md)

Use this checklist to verify that the design document (Spec) addresses the findings from a Phase's preliminary research.

## How to use it

1. Record each finding from the preliminary research in the table.
2. Identify the Step where the Spec addresses it.
3. For an excluded finding, write the reason so it is distinguishable from an omission.
4. Review the record as part of the [Spec's three validation axes](spec_writing_process.md#three-validation-axes).

## Template

Record the six fields after the row number. Choose the reference and target WGs for the task. Assign a status based on checked evidence: `미검토` (not reviewed), `반영·검증 완료` (incorporated and verified), or `제외(사유)` (excluded with reason).

| # | Finding | Reference WG's characteristic | Target WG's characteristic | Location in the Spec | Change and supporting evidence | Status |
|---|---|---|---|---|---|---|
| 1 | Document characteristic investigated | Comparison result | How the target WG differs | Step and section | Implementation and validation evidence paths | Not reviewed |

## Review notes

- Design classes and relationships from the target WG's original documents and requirements.
- Provide design and validation for relevant characteristics even if the reference WG lacks them.
- Record where each finding is addressed or why it was excluded.

## History

The tables below have four fields after the row number, as captured in the original reviews. Use the current template for new research. Read measurements and statuses below as historical results.

### Phase-3 (2026-03-31)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | Heading 1–8, excluding TH/NO/ZA/ZB/ZT/ZU | Heading 1–6 | Step 5 §3.1 mapping table | ✅ |
| 2 | 9,681 ASN.1 lines (38.331) | None | Step 1 §2.2 and Step 7 §4.1 | ✅ |
| 3 | 14 TSs (38.3xx and 37.324) | 8 (38.2xx) | Step 1 §1.4 and Step 7 §2 | ✅ |
| 4 | **99% TS-only references** | None | **Step 5 referencesSpec** | ✅ (added later) |
| 5 | 110 Void entries | 9 | Step 7 §4.1 | ✅ |
| 6 | Shorthand mapping from 38.300 to 38.3 | None | Implemented in the loader | ✅ |

### Phase-4 (2026-04-01)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **Heading 4 predominates and there are no Heading1 styles without a space** | Uses Heading1 | Step 7 §3.1 redesigned heading mapping | ✅ |
| 2 | 3,038 CRs for 38.331 (33.5%) | 38.214 most common | Step 1 §1.6 and Step 7 §5 | ✅ |
| 3 | 1,558 .doc files (17%) | Similar | Step 1 §1.4 and Step 7 §3.6 | ✅ |
| 4 | 29 distinct specifications | ~15 | Step 1 §1.6 | ✅ |
| 5 | crRevision 32.7% | 5.2% | Step 2 §4.1 note | ✅ |
| 6 | 766 cover sheets | Similar | Step 1 §1.4 and Step 7 §4 | ✅ |
| 7 | 9,065 CRs (2.8 times as many) | 3,258 | Step 1 §1.6 | ✅ |
| 8 | ASN.1 in 10% of CRs | None | Step 1 §1.6, Step 2 §2.2, and Step 7 §3.5 | ✅ |

### Phase-5 (2026-04-02)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **8 TRs** (RAN1: 26), all .docx | 26 | Step 1 §1.4 and §1.6 | ✅ |
| 2 | **Two TRs without Conclusions** (38.804, 38.822) | Present in almost all | Step 6 §4 conclusions cardinality 0..1 and Step 7 §6.3 trStatus rules | ✅ |
| 3 | **Impact section in only 3 of 8** | Present in most | Step 7 §7 manual TRImpact CSV mapping | ✅ |
| 4 | **New TRImpact CSV** (14 entries, one NoChange) | 37 rows | Step 7 §2 data source and §7.2 mapping | ✅ |
| 5 | **No cross-TR references** | 25 | Step 1 §1.6 and CQ5 note permitting zero | ✅ |
| 6 | **Version from text in 2 of 8, file-name code in the rest** | From text | Step 7 §6.1 trVersion conversion rule | ✅ |
| 7 | **Release range Rel-14–19** (38.804 is Rel-14) | Rel-15–18 | Step 1 §1.6 and Step 7 §2.1 Release column | ✅ |
| 8 | **Uncommon Heading 8 or 9** (11 entries) | Similar | Step 7 parser in the vector database Phase, not in the KG | ✅ (outside Phase-5) |

### RAN3 Phase-2 (2026-04-04)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **Three Resolution kinds** (Agreement, Conclusion, WA) coexist with Decision | Agreement only | Step 1 §1.1 and §1.7 rationale for excluding Decision | ✅ |
| 2 | **Many structured Moderator entries** (one in RAN2) | Summary class | Step 1 §1.6 and Step 4 §4.2 include Summary | ✅ |
| 3 | **810 Rapporteur entries**, difficult to structure | — | Step 1 §1.6 and Step 3 §3.2 exclusion rationale | ✅ |
| 4 | **Report without headings** (#121-bis, 5,305 Normal entries only) | None | Step 7 §4.7 special handling | ✅ |
| 5 | **Six-digit TDoc IDs** (R3-\d{6}) | Seven digits | Step 7 §4.1 pattern | ✅ |
| 6 | **Three bis variants** (bis/Bis, bis-e, -bis) | b | Step 1 §1.6 and Step 7 §3.2, §4.1 | ✅ (removed bis_e, added case-insensitive matching) |
| 7 | **Heading styles**: Heading 2–5, toc 2–5, Proposal/Normal5/FP/TH/TT | Heading 1–4 | Step 7 §4.7 mapping table | ✅ |
| 8 | **Few tables** (0–5 per document), no formulas or charts | Many | Step 1 §1.6 and Step 3 §3.5 | ✅ |
| 9 | **No structured SessionNotes pattern** | Present | Step 1 §1.6 exclusion rationale | ✅ |
| 10 | **madeAt cardinality 1** (no special COVID case) | 1..* | Step 6 §4.1 | ✅ |

### RAN3 Phase-3 (2026-04-06)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **24 TSs** (38.4xx, separate TSs for each interface) | 8 | Step 1 §1.6 and Step 7 §2 | ✅ |
| 2 | **14 small TSs (58%)**, fewer than 50 headings | 0 | Step 1 §1.6 and Step 7 §2.1 | ✅ |
| 3 | **Maximum heading depth of 5** (no Heading 6 or 7) | 1–6 | Step 5 §3.1 levels 1–5 | ✅ |
| 4 | **Only 12 table captions** | ~300 | Step 1 §1.6 and Step 3 §3.3 | ✅ |
| 5 | **ASN.1 in three TSs, using PL style without producing sections** | None | Step 7 §4.1 ASN.1 handling | ✅ |
| 6 | **532 figure captions** | ~200 | Step 1 §1.6 | ✅ |
| 7 | **Heading 8 indicates an annex (28)** | Similar | Step 5 §3.1 level=1 | ✅ |
| 8 | **Unusual 38.475 file name** ("38.475-030 cl.docx") | None | Step 7 §2.1 | ✅ |
| 9 | **34 Void by title, 155 by parser including body** | 9 | Appendix A P3-V05 | ✅ |
| 10 | **Heading 9 unused** (zero in TSs) | None | Step 5 mapping table | ✅ |

### RAN3 Phase-4 (2026-04-06)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **All 3,271 CRs are .docx** (zero .doc) | ~45% .doc | Step 1 §1.6 | ✅ |
| 2 | **58% concentrated in three protocol TSs** (38.473/423/413) | Distributed | Step 1 §1.6 and Step 7 §8 | ✅ |
| 3 | **Heading 2–4** (CR Form structure) | Heading1 | Step 7 §4.1 | ✅ |
| 4 | **CR-Form in all sampled documents** (10/10) | All | Step 7 §4 | ✅ |
| 5 | **Six-digit TDoc IDs** (R3-\d{6}) | Seven digits | Step 7 §4.2 | ✅ |
| 6 | **27.4% cross-spec** (RAN2 20.1%) | Lower | Step 1 §1.6 | ✅ |

### RAN3 Phase-5 (2026-04-06)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **12 TRs** | 26 | Step 1 §1.6 | ✅ |
| 2 | **All Completed**, zero Living or Draft | Mixed | Step 1 §1.6 | ✅ |
| 3 | **No headings in 38.745** (presentation) | No case | Step 1 §1.6 | ✅ |
| 4 | **Hyphenated TR number 38.760-3** | None | Step 1 §1.6 | ✅ |
| 5 | **10 Heading 9 entries** | None | Handled by the parser | ✅ |
| 6 | **19 manually written CSV impact rows** | 37 rows | Step 7 and the CSV file | ✅ |
| 7 | **Scope in 10 of 12 and Conclusions in 8 of 12** | Most | Appendix A P5-V04/V05 | ✅ |
| 8 | **No cross-TR references** | 25 | CQ5 permits zero | ✅ |

### RAN3 Phase-6 (2026-04-06)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **~58,894 TDocs** (.doc and .docx) | ~123,676 | Step-0 §0.6 | ✅ |
| 2 | **44% .doc** (25,961) | ~18% | Step-0 §0.6 | ✅ |
| 3 | **57 meetings** (#91–#130 including bis and e) | 63 | Step-0 §0.6 | ✅ |
| 4 | **TSGR3_{N} folders** | TSGR1_{N} | Step-0 §0.6 | ✅ |
| 5 | **R3-\d{6} (six digits)** | R1-\d{7} | Step-0 §0.6 | ✅ |
| 6 | **Three bis variants** (bis/Bis/-bis) | b | Step-0 §0.6 | ✅ |
| 7 | **NGAP/XnAP/F1AP interface domain** | Physical layer | Step-0 §0.2 | ✅ |
| 8 | **Qdrant collection: ran3_tdoc_chunks** | tdoc_chunks | Step-0 §0.3 | ✅ |
| 9 | **233 uppercase .DOCX extensions** | Not reported | §0.6 | ✅ |

### RAN3 Phase-7 (2026-04-08)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **4,071 sections** (Phase-3 counted 4,044, a parser difference) | 993 | Step-0 §0.6 | ✅ |
| 2 | **13 giant sections** (>10K tokens, IE/PDU Definition) | 17 | Step-0 §0.6 and §3 splitting rules | ✅ |
| 3 | **82% of sections below 100 tokens** (empty ASN.1 PL body) | Unknown | §3 short-section handling | ✅ |
| 4 | **713 Void sections**, based on body | Unknown | §2 Void exclusion | ✅ |
| 5 | **86,832-token maximum** (38.473 §9.4.5 IE Definition) | Unknown | §3 giant-section splitting | ✅ |
| 6 | **24 TSs** (38.4xx) | 8 | §2 data sources | ✅ |
| 7 | **Unusual file name for 38.475** | None | §2.1 | ✅ |
| 8 | **Qdrant collection: ran3_ts_sections** | ts_sections | §0.3 | ✅ |

### RAN3 Phase-8 (2026-04-08)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **3,271 CRs** (all .docx) | ~3,258 | §0.6 | ✅ |
| 2 | **Heading 3–4 predominate** (zero Heading1) | Heading1 | §4 parser strategy | ✅ |
| 3 | **70% change bodies** (30 samples) | Most | §2 scope | ✅ |
| 4 | **Median of 1,649 body tokens** | Unknown | §3 chunking | ✅ |
| 5 | **30% above 2K tokens** (large CRs) | Unknown | §3 splitting | ✅ |
| 6 | **Qdrant: ran3_cr_chunks** | cr_chunks | §0.3 | ✅ |

### RAN3 Phase-9 (2026-04-08)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **12 TRs and 715 sections** | 26 TRs | §0.6 | ✅ |
| 2 | **One giant section** (38.821) | Unknown | §3 splitting | ✅ |
| 3 | **No headings in 38.745** (presentation) | No case | §2 exclusion | ✅ |
| 4 | **Mean of 220 tokens per section** | Unknown | §3 chunking | ✅ |
| 5 | **Qdrant: ran3_tr_sections** | tr_sections | §0.3 | ✅ |

### RAN3 Phase-10 (2026-04-08)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **Orchestration pipeline** (P0+P1+P2+P6) | Same | §0.3 | ✅ |
| 2 | **RAN3 config** (port 7689, TSGR3, four Qdrant collections) | 7687/TSGR1 | phase-10/config/ | ✅ |
| 3 | **57 existing meetings** (incremental_state) | 63 | State JSON | ✅ |
| 4 | **Phase-2 includes Summary** | None | Task 3 | ✅ |

### RAN3 Phase-11 (2026-04-08)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **Three pipelines** (24 TSs, 3,271 CRs, 12 TRs) | Same structure | §0.3 | ✅ |
| 2 | **Shared configuration** (extends Phase-10) | Same | phase-11/config/ | ✅ |
| 3 | **Neo4j 7689** | 7687 | Throughout | ✅ |
| 4 | **Four Qdrant collections** (ran3_ prefix) | RAN1 prefix | Throughout | ✅ |

### RAN4 Phase-1 (2026-04-08)

| # | Finding | RAN1 | Spec coverage | Status |
|---|---|---|---|---|
| 1 | **159,390 TDocs** (three times as many as RAN1) | ~50K | Step 1 §1.4 | ✅ |
| 2 | **“other” is the most frequent Type at 33%**, rather than discussion | discussion | Step 3 Enum | ✅ |
| 3 | **154 pCRs** (almost none in RAN1) | 0 | Step 3 Enum | ✅ |
| 4 | **R4-\d{7} (seven digits)** | R1-\d{7} | Step 7 §4.1 | ✅ |
| 5 | **Six bis variants** (Bis/bis/-bis-e/bis-e/_eBis/bis_e) | b | Step 7 meeting numbering | ✅ |
| 6 | **Electronic meeting suffixes -e and _e** (16) | None | Step 7 meeting numbering | ✅ |
| 7 | **10 .xlsm files** with macros | 0 | Step 7 parser | ✅ |
| 8 | **Three files without headers** (cover sheets) | 0 | Step 7 skips them | ✅ |
| 9 | **58 meetings** | 59 | Step 1 §1.4 | ✅ |
| 10 | **29 TSs including subparts** | 8 | Step 2 references | ✅ |

### RAN4 Phases 2–6 (2026-04-09 to 2026-04-14)

The historical record reported completion of the parallel work without recording an itemized checklist. The report alone does not pass the current D8 check. When redesigning or revalidating a Phase, compare each Spec's Appendix A, Step documents, and locally retained pre-scan results with the original sources and complete the current template. Leave any item whose evidence cannot be confirmed as `미검토` (not reviewed).

### RAN5 Phases 1–7 (2026-04-12 to 2026-04-16)

The historical record reported completion of the parallel work without recording an itemized checklist. The current D8 check requires a separate comparison using the template above. Compare originals and retained pre-scan results to verify that each Phase's Spec, implementation, and checks address RAN5 characteristics such as conformance testing. Mark only confirmed items `반영·검증 완료` (incorporated and verified). The historical completion report does not replace that comparison.
