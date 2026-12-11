# Step 1: TR Parsing and JSON-LD Generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-5/step1_tr_parsing.md)

> Use the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for current generation, loading, and claim verdicts. The build counts, earlier generation and linking procedures, and stored CQ results below describe the inputs and rules at the time. Use the shared contract to interpret current claim status and causal target links. Historical CQ outcomes are separate from adjudication of source evidence and current revalidation.

## Overview

Extract metadata (scope, conclusions, version, and status) from eight TR documents related to RAN2. Combine the results with the TR-to-TS effects CSV to generate JSON-LD instances.

`scope` and `conclusions` join the first ten paragraphs of the relevant section and store up to 800 characters. This stage creates document metadata, including the title, version, RP number, and cited TRs. For the full contents of table cells and exact rendering of figures and equations, open the local source DOCX.

## Stages

| Stage | Operation |
|-------|------|
| 1-1 | Parse TR documents |
| 1-2 | Generate JSON-LD instances |

---

## Stage 1-1: Parse TR documents

### Parsing strategy

The parser uses the document's heading structure to extract these properties.

- **trNumber** from the TR directory name, for example `38744` becomes `38.744`.
- **scope** from the text under “Scope.”
- **conclusions** from the text under “Conclusions,” or null if absent.
- **trVersion** from the cover's first line, in the form `3GPP TR XX.YYY VN.x.y`. If that line cannot be read, decode the filename according to TS 21.801.
- **targetRelease** from `(Release N)` on the cover, falling back to the filename code.
- **trTitle** from the cover title first, then a `Study on/of ...` phrase in Scope, then the same pattern in the first 50 paragraphs, then the first Scope sentence.
- **trStatus** from the version and TR number, as shown in the table below.

### Input

```
ontology/input/tsg/RAN/formal/TR/RAN2/38.xxx/
```

The input contains eight TR documents, all DOCX.

> Before choosing the main DOCX, remove filenames matching `COVER_NAME` in `scripts/tsg/RAN/formal/common/docx_pick.py`. Covers may contain a TR number, which would let them qualify on filename or sort order alone. If all candidates are covers, select from them as usual. `docx_pick.prefer_body` also removes a revision-marked file (suffix `rm`) if its clean counterpart (suffix `cl`) is in the same directory. The marked copy contains deleted text as `w:del`, which could otherwise be mixed into the body. The only such pair in the recorded TR inputs for RAN1–5 and TSG RAN was RAN1 `38760-1-010_rm/_cl`. The RAN3 TS pair `38.475-030 rm/cl` is outside the `Rel-*` directory read by the TS parser.

### Extracted properties

| Property | Extraction rule | Coverage |
|------|----------|---------|
| scope | Text under “Scope” | 8/8 (100%) |
| conclusions | Text under “Conclusions” | 6/8 (75%) |
| trVersion | Cover, falling back to filename code | 8/8 (100%) |
| targetRelease | Cover, falling back to filename code | 8/8 (100%) |
| trStatus | Version and TR number | 8/8 (100%) |
| trTitle | Prefer the cover title | 8/8 (100%) |
| referencesTR | Matches to `TR \d{2}.\d{3}` under “References” where the cited TR is in this corpus | 0/8 (References found in 8/8, zero citations within the corpus) |

The parser scans Scope and all body paragraphs for `RP-NNNNNN` to derive `studyItemRpNumber` and `workItemRpNumber`. It considers paragraphs with exactly one RP number and no LS or Liaison marker. SID or Study Item markers alone indicate a Study Item candidate. WID or Work Item markers alone indicate a Work Item candidate. Both or neither marker groups make the paragraph ineligible. Set a property only when exactly one candidate exists for its role. If both roles select the same number, leave both empty. The order of mentions does not determine their roles.

### Version extraction

The 3GPP filename convention in TS 21.801 uses `{spec}-{code}{y}{z}.docx` for version `{release}.{y}.{z}`. The cover and filename versions agree for all eight TRs in this input.

| TR | Filename code | Version | Release |
|----|-------------|------|---------|
| 38.744 | j01 | 19.0.1 | Rel-19 |
| 38.804 | e00 | 14.0.0 | Rel-14 |
| 38.822 | j00 | 19.0.0 | Rel-19 |
| 38.825 | g00 | 16.0.0 | Rel-16 |
| 38.832 | h00 | 17.0.0 | Rel-17 |
| 38.835 | i01 | 18.0.1 | Rel-18 |
| 38.836 | h00 | 17.0.0 | Rel-17 |
| 38.874 | g00 | 16.0.0 | Rel-16 |

### trStatus rules

`infer_tr_status()` applies the rules in this order, independent of whether Conclusions is present.

| Condition | trStatus | TRs |
|------|----------|---------|
| Major version is 0 | Draft | None |
| TR number is 38.744 | Living | 38.744 |
| Otherwise | Completed | 38.804, 38.822, 38.825, 38.832, 38.835, 38.836, 38.874 |

### Design decision for TRs without Conclusions

TR 38.804 (Study on New Radio Access Technology Radio Interface Protocol Aspects) and 38.822 (NR UE feature list) have no Conclusions section. In RAN1, most of the 26 TRs had one. In this RAN2 input, two of eight (25%) did not. Spec §6 defines cardinality 0..1 for conclusions.

### Output

`ontology/output/tsg/RAN/formal/parsed_tr/RAN2/tr_documents.json`

---

## Stage 1-2: Generate JSON-LD instances

### Inputs

- `ontology/output/tsg/RAN/formal/parsed_tr/RAN2/tr_documents.json`
- `ontology/input/tsg/RAN/formal/TR/RAN2/tr_impact_mapping.csv` (15 rows)

### TR-to-TS effects CSV

The CSV was authored manually. An Impact section was present in only three of eight TRs, so those effects could not be fully extracted automatically from the documents at the time. TSG_RAN creates corresponding relations by applying the deterministic rules in `05_adjudicate_grounded_impact.py` to corpus evidence, with zero runtime LLM calls during adjudication.

| impactType | Rows | Description |
|------------|------|------|
| ExtendSection | 10 | Extends an existing TS section |
| NewTS | 4 | Creates a new TS (38.804 to 38.300, 38.321, 38.306, and 38.331) |
| NoChange | 1 | No effect (38.832, no target TS) |

All 15 rows have an empty `impactsSection` field, so TRImpact does not contain affectedSection.

The generator identifies the offending CSV row and stops when any of the following conditions hold. Skipping or replacing such a row could silently drop an effect record.

- A row has more columns than the header, as when commas in a description are not quoted. Reading it in the ordinary way would truncate the description before the comma.
- `impactsSpec` is empty in a row other than NoChange.
- The same `trImpactId` appears multiple times. These records would collapse into one because the loader uses `MERGE` by `trImpactId`.

An earlier input contained a record with extra columns because commas inside the description were not quoted. The current generator explicitly rejects such a row. When preparing a CSV locally, enclose the entire description in quotes if it includes commas. If an earlier load left a description truncated, fix the input and rerun generation and loading.

### ID patterns

| Class | Pattern | Example |
|--------|------|------|
| TechnicalReport | `tr:{trNumber}` | `tr:38.744` |
| TRImpact | `impact:{trNumber}-{specNumber}` | `impact:38.744-38.331` |

### Generation results

| Instance type | Count |
|----------|------|
| TechnicalReport | 8 |
| TRImpact | 14 (one NoChange excluded) |
| **Total** | **22** |

### Output

- `ontology/output/tsg/RAN/formal/instances/phase-5/RAN2/tr_ontology.jsonld`

## Scripts

| Script | Purpose | Order |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN2/phase-5/tr-parser/01_parse_tr_docs.py` | Parse TR documents | First |
| `scripts/tsg/RAN/formal/RAN2/phase-5/tr-parser/02_generate_tr_jsonld.py` | Generate JSON-LD | Second |

## Run

```bash
# 1. Parse TR documents
python scripts/tsg/RAN/formal/RAN2/phase-5/tr-parser/01_parse_tr_docs.py

# 2. Generate JSON-LD
python scripts/tsg/RAN/formal/RAN2/phase-5/tr-parser/02_generate_tr_jsonld.py
```

## Change history

| Date | Change |
|------|----------|
| 2026-04-02 | Parsed eight TRs (scope 100%, conclusions 75%) |
| 2026-04-02 | Authored the TR-to-TS effects CSV (15 rows) |
| 2026-04-02 | Generated 22 JSON-LD instances |
