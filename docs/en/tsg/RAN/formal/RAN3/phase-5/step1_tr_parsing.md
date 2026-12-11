# Step 1: Parse TR and generate JSON-LD

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-5/step1_tr_parsing.md)

> The [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) governs current generation, load and claim decisions. This page preserves build counts, earlier generation and linking procedures, and saved CQ outcomes with their original inputs and criteria. Apply the shared contract to interpret current claim status and links to causal targets. Earlier CQ outcomes do not replace evidence adjudication or a current rerun.

## Overview

Extract scope, conclusions, version and status from 12 RAN3 TR documents. Combine the metadata with the TR-to-TS impact mapping CSV to generate JSON-LD instances.

## Stages

| Stage | Task |
|-------|------|
| 1-1 | Parse TR documents |
| 1-2 | Generate JSON-LD instances |

---

## Stage 1-1: Parse TR documents

### Parsing strategy

Use the heading structure and cover metadata to extract the following properties:

- **trNumber.** Read the TR directory name. Normalize `38743` to `38.743` and preserve an already formatted number such as `38.760-3`.
- **scope.** Read the body under Scope.
- **conclusions.** Read the body under Conclusions, or store null if absent.
- **trVersion.** Prefer the first cover line in the form `3GPP TR XX.YYY VN.x.y`. Fall back to the filename code under the TS 21.801 convention.
- **targetRelease.** Prefer the cover's `(Release N)`. Fall back to the decoded filename. If the cover provides both version and release, prefer the pair.
- **trTitle.** Prefer the cover title. If absent, look in the text for the study title, such as a Scope sentence beginning with `Study on` or `Study of`.
- **trStatus.** Infer from the version using the rules below.

### Input

```
ontology/input/tsg/RAN/formal/TR/RAN3/38.xxx/
```

The input contains 12 DOCX documents.

### Extracted properties

| Property | Extraction method | Coverage |
|----------|-------------------|----------|
| scope | Body under Scope | 12/12 (100%) |
| conclusions | Body under Conclusions | 10/12 (absent in 38.801 and 38.821) |
| trVersion | Cover, then filename code | 12/12 (100%) |
| targetRelease | Cover, then filename code | 12/12 (100%) |
| trStatus | Version-based classification | 12/12 (100%) |
| trTitle | Prefer the cover title | 12/12 (100%) |
| referencesTR | TRs matching `TR \d{2}.\d{3}` in References and present in this corpus | 2/12 (38.806 and 38.816 reference 38.801) |

For `studyItemRpNumber` and `workItemRpNumber`, search Scope and all body paragraphs for `RP-NNNNNN`. A candidate paragraph must contain exactly one RP number and no LS or Liaison marker. An SID or Study Item marker alone qualifies it as a study item. A WID or Work Item marker alone qualifies it as a work item. Both or neither do not qualify. Record a number only when the role has one unique candidate. Leave both empty if the same number qualifies for both roles. Position within the document does not determine the role.

### Choose the main DOCX

`select_main_docx()` first looks for a file whose first cover line has the form `3GPP TR XX.YYY VN.x.y`. Otherwise it chooses the shortest name among candidates after excluding covers and filenames containing `presentation`. Of the current inputs, only 38.760-3 has multiple files in its TR directory.

> Exclude cover filenames recognized by `COVER_NAME` in `scripts/tsg/RAN/formal/common/docx_pick.py` before choosing the body. A cover filename can contain the TR number, so number or order alone can select it incorrectly. If all candidates are covers, keep them eligible. In the 38.760-3 directory, `R3-262009_TR38.760-3 (cover page).docx` is a cover and the selected body remains `Draft_38.760-3 V0.5.1.docx`. If a clean copy (`cl` suffix) and a tracked-changes copy (`rm` suffix) coexist, exclude the latter from body candidates via `docx_pick.prefer_body`. The tracked copy can contain deleted text in `w:del`, which would otherwise be read. In TR inputs across RAN1–5 and TSG RAN, only the RAN1 pair `38760-1-010_rm/_cl` matches this pattern. The RAN3 TS pair `38.475-030 rm/cl` is outside a `Rel-*` directory and is not read by the TS parser.

### trStatus rules

| Condition | trStatus | Applicable TR |
|-----------|----------|---------------|
| Major version is 0 | Draft | 38.760-3 (0.5.1) |
| Otherwise | Completed | Remaining 11 |

The recorded RAN3 inputs contain no living TR, so the parser has no Living branch for this WG.

### Output

`ontology/output/tsg/RAN/formal/parsed_tr/RAN3/tr_documents.json`

---

## Stage 1-2: Generate JSON-LD instances

### Input

- `ontology/output/tsg/RAN/formal/parsed_tr/RAN3/tr_documents.json`
- `ontology/input/tsg/RAN/formal/TR/RAN3/tr_impact_mapping.csv` (19 rows)

### TR-to-TS impact mapping CSV

The CSV is manually authored. Only some TRs had an Impact section, preventing automatic extraction from those documents at the time. TSG_RAN applies deterministic rules in `05_adjudicate_grounded_impact.py` to corpus evidence for the same type of relationship, making no runtime LLM calls during adjudication.

| impactType | Count | Meaning |
|------------|------:|---------|
| ExtendSection | 14 | Extend an existing TS section. |
| NewTS | 4 | Create a new TS. |
| NoChange | 1 | No impact (38.856). |

All 19 rows have an empty `impactsSection` field, so TRImpact has no affectedSection.

The generator identifies the affected row and stops if it finds any of the following defects. Skipping or overwriting a row could silently omit an impact record.

- More fields than the header, for example an unquoted comma inside a description. Otherwise the description could be truncated at the comma.
- Empty `impactsSpec` on a row other than NoChange.
- Duplicate `trImpactId`. The loader merges on `trImpactId`, so those rows would collapse into one.

### Identifier patterns

| Class | Pattern | Example |
|-------|---------|---------|
| TechnicalReport | `tr:{trNumber}` | `tr:38.743` |
| TRImpact | `impact:{trNumber}-{specNumber}` | `impact:38.743-38.423` |

### Generation results

| Instance class | Count |
|----------------|------:|
| TechnicalReport | 12 |
| TRImpact | 18 (excludes one NoChange row) |
| **Total** | **30** |

### Output

- `ontology/output/tsg/RAN/formal/instances/phase-5/RAN3/tr_ontology.jsonld`

## Scripts

| Script | Purpose | Order |
|--------|---------|------:|
| `scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/01_parse_tr_docs.py` | Parse TR documents | 1 |
| `scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/02_generate_tr_jsonld.py` | Generate JSON-LD | 2 |

## Run

```bash
# 1. Parse TR documents
python scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/01_parse_tr_docs.py

# 2. Generate JSON-LD
python scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/02_generate_tr_jsonld.py
```

## Change history

| Date | Change |
|------|--------|
| 2026-04-06 | Parsed 12 TRs with 83% Scope and 67% Conclusions coverage in the initial pass. |
| 2026-04-06 | Authored the 19-row TR-to-TS impact CSV. |
| 2026-04-06 | Generated 30 JSON-LD instances. |
