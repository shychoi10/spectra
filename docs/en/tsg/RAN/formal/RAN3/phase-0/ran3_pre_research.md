# RAN3 preliminary source survey

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-0/ran3_pre_research.md)

> This document records the RAN3 inputs examined during development. Counts, items marked for follow-up, and estimates reflect that survey. See the [Phase 0 guide](README.md) and each phase README for current collection scope and implementation status.

---

## 1. TDoc List (Phase 1)

### 1-1. Basic structure

| Metric | RAN3 |
|--------|------|
| TDocs | 56,939 |
| Meetings | 58 (51 final reports) |
| TDoc prefix | R3- |
| FTP prefix | TSGR3_ |

### 1-2. Spreadsheet columns

| Columns | Files | Notes |
|--------:|------:|-------|
| 31 | 33 | Common standard layout |
| 36 | 22 | Newer layout, adding UICC, ME, RAN, CN and Clauses Affected |
| 32 | 1 | Intermediate layout |
| 12 | 1 | Nonstandard |
| 8 | 1 | Nonstandard (RAN3#107Bis-e, 122 rows) |

- **31 to 36 columns.** Five columns were added in later meetings.
- **Two nonstandard files.** The survey flagged the 8-column (#107Bis-e) and 12-column files and recommended skipping files with fewer than 10 columns.

### 1-3. Filename patterns

| Pattern | Count |
|---------|------:|
| `TDoc_List_Meeting_RAN3#N.xlsx` | 50 |
| `RAN3#N_TDoc_List_...xlsx` | 5 |
| `R3-NNNNNN_attachment_...xlsx` | 2 |
| `3GPPRAN3#N_...xlsx` | 1 |

- **Eight nonstandard filenames.** Meeting number extraction needs multiple regex branches.

### 1-4. Type distribution

| Type | Count | Share |
|------|------:|------:|
| discussion | 17,291 | 30.4% |
| **CR** | **16,223** | **28.5%** |
| other | 10,938 | 19.2% |
| draftCR | 3,117 | 5.5% |
| pCR | 3,064 | 5.4% |
| LS out | 2,856 | 5.0% |
| LS in | 2,056 | 3.6% |
| response | 266 | 0.5% |
| Work Plan | 251 | 0.4% |
| draft TR | 210 | 0.4% |
| report | 195 | 0.3% |
| draft TS | 173 | 0.3% |
| agenda | 60 | 0.1% |
| WID new | 1 | 0.0% |

- **CR (28.5%).** A major output category.
- **discussion (30.4%).** Discussions account for a large share of RAN3 documents.
- **pCR (5.4%).** RAN3 uses pseudo-CRs.

### 1-5. For distribution

| For | Count | Share |
|-----|------:|------:|
| Agreement | 20,651 | 36.3% |
| Discussion | 6,825 | 12.0% |
| Approval | 5,806 | 10.2% |
| Endorsement | 4,160 | 7.3% |
| Decision | 2,800 | 4.9% |
| discussion | 627 | 1.1% |
| - | 600 | 1.1% |
| Information | 170 | 0.3% |

- **Agreement (36.3%).** The largest category.
- **Endorsement (7.3%).** A notable category in RAN3.
- **Decision (4.9%).** The survey flagged whether it needs a separate Resolution type for follow-up.

### 1-6. Release distribution

| Release | Count | Share |
|---------|------:|------:|
| Rel-17 | 9,267 | 16.3% |
| Rel-18 | 9,240 | 16.2% |
| Rel-15 | 8,582 | 15.1% |
| Rel-16 | 8,099 | 14.2% |
| Rel-19 | 7,820 | 13.7% |
| Rel-14 | 2,646 | 4.6% |
| Rel-20 | 837 | 1.5% |
| Rel-13 | 811 | 1.4% |

- Covers Rel-12 through Rel-20.
- **Rel-20.** The newest release in the survey, with 837 records.
- **Rel-13 and earlier.** A small legacy portion.

### 1-7. Status distribution

Most files had a blank Status column. The survey flagged this for separate investigation.

### 1-8. Enum observations

| Enum | Notable RAN3 values | Notes |
|------|---------------------|-------|
| Type | response, Work Plan | Noticeable shares |
| For | Endorsement, Decision | Notable in RAN3 |
| crCategory | Not yet checked | Full scan was needed. |

---

## 2. Final Report (Phase 2)

### 2-1. Resolution types (full survey count)

| Type | Count | Share |
|------|------:|------:|
| **Agreement** | **17,555** | **94.1%** |
| **Conclusion** | **874** | **4.7%** |
| **Working Assumption** | **234** | **1.3%** |
| **Total** | **18,663** | |

- Agreement dominated RAN3 at 94.1%. Conclusion and Working Assumption were less frequent.

### 2-2. Role patterns

| Pattern | Count | Notes |
|---------|------:|-------|
| **Moderator** | **1,703** | Primary role |
| **Rapporteur** | **810** | Supporting role |
| **FL Summary** | **0** | Not observed in RAN3 |

- **Moderator is central in RAN3.**
- **Change over time.** Early meetings #98–#101 had no Moderator matches, which appear later in the series.
- **No FL Summary.** The survey recommended designing Summary and SessionNotes around Moderator roles.

### 2-3. Heading styles

| Style | Characteristics |
|-------|-----------------|
| Normal | More than 90% |
| Heading 2–5 | Standard heading styles |
| toc 2–5 | TOC styles also used |
| Normal5 | Custom style in some reports |
| **Proposal** | **Custom style used in RAN3** |
| FP, TH, TT | Infrequent custom styles |

- **RAN3#121-bis.** No styled headings and 5,305 Normal paragraphs. The survey flagged this report for pattern-based parsing.

### 2-4. Embedded content

| Item | Range | Notes |
|------|-------|-------|
| Tables | 0–5 per document | Few per document |
| Equations | Zero expected | L3 architecture WG |
| Charts | Not checked | Expected to be rare |

---

## 3. TS, TR and CR

### 3-1. TS (24)

| Spec | Series | Notes |
|------|--------|-------|
| 38.401–38.475 | 38.4xx | RAN3 architecture and interfaces |

List: 38.401, 38.410, 38.411, 38.412, 38.413, 38.414, 38.415, 38.420, 38.421, 38.422, 38.423, 38.424, 38.425, 38.455, 38.460, 38.461, 38.462, 38.463, 38.470, 38.471, 38.472, 38.473, 38.474, 38.475.

- **24 RAN3 TS in the 38.4xx series.**
- **One TS per interface.**

### 3-2. TR (12)

38.743, 38.745, 38.760-3, 38.799, 38.801, 38.806, 38.816, 38.821, 38.823, 38.856, 38.879, 38.890.

- **12 RAN3 TRs.**
- **38.760-3.** The filename parser needs to preserve the part number.

### 3-3. CR (3,271)

| Release | Path |
|---------|------|
| Rel-15–Rel-19 | `ontology/input/tsg/RAN/formal/CR/RAN3/Rel-{N}/` |

- **3,271 CRs.**

---

## 4. RAN3 characteristics

### Key characteristics

| Metric | RAN3 |
|--------|------|
| **Domain** | Architecture and interfaces |
| **TDoc prefix** | R3- followed by six digits |
| **CR share** | 28.5% |
| **Resolutions** | About 18,663 |
| **Moderator** | 1,703 |
| **FL Summary** | 0 |
| **TS count** | 24 |
| **TR count** | 12 |
| **Equations** | Zero expected |
| **bis suffix** | Four observed forms |

### Notes by phase

**Phase 1 (TDoc List)**

- Handle the two nonstandard 8- and 12-column files.
- Normalize four bis suffix forms: `bis`, `bis_e`, `bis-e` and `-bis`.
- Recognize the TDoc prefix R3- followed by six digits.
- Consider Endorsement and Decision in the For enum.

**Phase 2 (Final Report)**

- Model Moderator roles.
- Handle report #121-bis separately because it lacks styled headings.
- Retain infrequent Working Assumptions (234 in the survey).
- Examine how reports use the custom Proposal style.

**Phase 3 (TS)**

- Inspect heading styles across 24 TS.
- Use the interface-specific structure: 38.41x NG, 38.42x Xn, 38.46x E1 and 38.47x F1.

**Phase 4 (CR)**

- Handle the 3,271 CRs in the surveyed input.
- Check the cover sheet structure.

**Phase 5 (TR)**

- Handle the 12 TRs in the surveyed input.
- Preserve the part suffix in 38.760-3.
