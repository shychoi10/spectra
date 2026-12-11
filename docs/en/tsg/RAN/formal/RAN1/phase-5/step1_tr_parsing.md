# Step 1: TR Parsing and JSON-LD Generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-5/step1_tr_parsing.md)

> Use the [TR source evidence and claim contract](../../../../build/standards/tr_source_evidence_contract.md) for current generation, loading, and claim verdicts. The build counts, earlier generation and linking procedures, and stored CQ results below describe the inputs and rules at the time. Use the shared contract to interpret current claim status and causal target links. Historical CQ outcomes are separate from adjudication of source evidence and current revalidation.

## Overview

Extract metadata, Scope, and Conclusions from the DOCX files of 26 RAN1 technical reports (TRs) with `01_parse_tr_docs.py`. Combine the results with TR-to-TS effects from `tr_impact_mapping.csv` to build JSON-LD with `02_generate_tr_jsonld.py`. Validate that result with `03_validate_jsonld.py`. All three scripts are under `scripts/tsg/RAN/formal/RAN1/phase-5/tr-parser/`.

## Inputs

| Input | Location | Size |
|------|------|------|
| TR DOCX files | `ontology/input/tsg/RAN/formal/TR/RAN1/{TR number}/*.docx` | 26 directories and 45 DOCX files |
| TR-to-TS effects | `ontology/input/tsg/RAN/formal/TR/RAN1/tr_impact_mapping.csv` | 37 rows |
| TR-to-Work Item mapping | `ontology/input/tsg/RAN/formal/TR/RAN1/tr_workitem_mapping.csv` | 26 rows, read in Step 2 |

The two CSV inputs were prepared manually. The repository does not include a generator for them.

## 01: Parse the TR documents

### Processing order

1. Read `trNumber` from the directory name.
2. Select the main DOCX as described below.
3. Derive `trVersion` from the encoded filename, for example `j00` becomes 19.0.0. If the filename does not yield a version or yields 0.0.0, read the first cover line, which follows the form “3GPP TR XX.YYY VN.x.y.” This cover text is not available in python-docx's paragraph list, so the parser reads XML directly from the DOCX ZIP.
4. Set `trStatus` from the version. Major version 0 is `Draft`. When the minor and patch numbers are both 0, the status is `Completed`. Otherwise it is `Living`.
5. Derive `targetRelease` from “(Release N)” on the cover, falling back to `Rel-NN` in Scope or Introduction.
6. Split the text at Heading 1. A heading starting with a number and containing “Scope” supplies `scope`. A heading including “Conclusion” supplies `conclusions`. Each property joins the first ten paragraphs and retains up to 800 characters.
7. Build `trTitle` by joining the cover paragraphs up to “(Release N)”, omitting boilerplate headings such as “3rd Generation Partnership Project”, “Technical Specification Group”, “Technical Report”, and “3GPP TR.” If the cover provides no title, look for “Study on …” in Introduction or Scope, then in the first 50 paragraphs, then fall back to Scope keywords.
8. Derive `studyItemRpNumber` and `workItemRpNumber` from `RP-NNNNN[N]` candidates in the References paragraphs. When a role has no candidates there, look in Scope and Introduction. Only paragraphs with one RP number and no LS or Liaison marker qualify. SID or Study Item markers alone indicate a Study Item candidate. WID or Work Item markers alone indicate a Work Item candidate. Both or neither marker groups make the paragraph ineligible. Set a property only when exactly one candidate exists for its role. Leave both properties empty if both roles select the same number. The order of mentions does not determine roles.
9. Read `referencesTR` from citations in References of the form “3GPP TR XX.YYY” or “TR XX.YYY,” retaining the numbers of TRs present in this corpus.

### Select the main DOCX

`select_main_docx` removes cover files through `prefer_body` in `scripts/tsg/RAN/formal/common/docx_pick.py`. If both a clean copy (suffix `cl`) and its revision-marked counterpart (suffix `rm`) are present, the revision-marked copy is excluded. It can contain deleted sentences as `w:del`, which would otherwise be included in text extraction. Pick a non-Annex file matching the TR number if available. Otherwise, choose the shortest filename among non-Annex files that do not follow `R*-`.

Among the recorded inputs, only TR 38.760-1 had a clean and a revision-marked copy. The code selects `38760-1-010_cl.docx`, which is also the `sourceFile` in the saved `tr_metadata.json`. Parsing the two versions produced only differences in `sourceFile` and `paragraphCount`. Their Neo4j properties were identical.

### Parsing results

Counts were read from `ontology/output/tsg/RAN/formal/parsed_tr/RAN1/tr_metadata.json`.

| Item | Value |
|------|-----|
| TR | 26 |
| trStatus | 19 Completed, six Living, one Draft (38.760-1) |
| trTitle | 26, all from the cover |
| targetRelease | 26 |
| scope | 26 |
| conclusions | 21 (missing for 38.760-1, 38.802, 38.867, 38.900, and 38.901) |
| studyItemRpNumber | 24 |
| workItemRpNumber | 1 |
| referencesTR | 13 TRs, 25 citations |

## 02: Generate JSON-LD

### tr_impact_mapping.csv

The columns are `trNumber,impactType,impactsSpec,impactsSection,impactDescription`. These rows illustrate the historical input format.

```csv
38.769,NewTS,38.291,,Ambient IoT - new TS 38.291 for air interface design for devices operating at about 1 µW and at no more than a few hundred µW.
38.889,NewSection,38.211,16,NR-U (Unlicensed) - add Section 16 (Physical layer procedures for NR-U) to 38.211
38.901,NoChange,,,Channel Model - channel model reference with no TS changes (living document)
```

| impactType | Rows | TRs |
|------------|------|------|
| NewTS | 1 | 1 |
| NewSection | 15 | 6 |
| ExtendSection | 13 | 10 |
| NoChange | 8 | 8 |

The CSV contains 25 of the 26 TRs. It has no row for 38.857.

### Generation rules

- Create one TechnicalReport per TR with ID `tr:{TR number}`.
- Create one TRImpact for each row other than the eight NoChange rows. Its ID is `trimpact:{TR number}-{specification number}`, with `-S{clause number}` appended when a clause is specified.
- Copy the CSV clause number to `affectedSection`.
- Add `impactsSection` only when the number can be resolved to the latest Release section for the same specification and number in the Phase 3 release-aware `sections.jsonld`. Otherwise, omit the property and report the count in the terminal and `generation_metadata.json`.
- If the affected specification is not in Phase 1, generate a Spec entry in `spec_section_dynamic.jsonld`. The recorded inputs required no new Spec, so the file was absent.

The generator identifies the offending CSV row and stops when any of the following conditions hold. Skipping or replacing such a row could silently drop an effect record.

- A row has more columns than the header, as when commas in a description are not quoted. Reading it in the ordinary way would truncate the description before the comma.
- `impactsSpec` is empty in a row other than NoChange.
- The same `trImpactId` appears multiple times. These records would collapse into one because the loader uses `MERGE` by `trImpactId`.

### Generation results

| File | Content | Count |
|------|------|-----|
| `technical_reports.jsonld` | TechnicalReport | 26 |
| `tr_impacts.jsonld` | TRImpact (15 NewSection, 13 ExtendSection, one NewTS) | 29 |
| `generation_metadata.json` | Generation counts | |

Of the 28 TRImpact records with clause numbers, 21 were resolved to release-aware sections. The seven unresolved links were TR 38.889 to §16 of 38.211, 38.212, and 38.214, TR 38.875 to 38.213 §8.9, TR 38.869 to 38.211 §17, TR 38.765 to 38.211 §18, and TR 38.867 to 38.211 §19.

The 21 matches resolve manually recorded clause numbers. They do not by themselves verify that the topics match. In the historical output, TR 38.864 (energy saving) pointed to 38.213 §8 (“Random access procedure”), and TR 38.875 (RedCap) pointed to 38.212 §5.5 (“Code block concatenation”). There is no check in this stage that independently matches the section title and description.

## 03: Check JSON-LD

- Check JSON-LD syntax.
- Check required properties and ID prefixes. TechnicalReport needs `trNumber`, `trVersion`, `trTitle`, and `trStatus`. TRImpact needs `trImpactId`, `impactType`, `impactOfTR`, and `impactsSpec`. The `@id` prefixes are `tr:` and `trimpact:`.
- Check enumerated fields. An `impactType` outside NewTS, NewSection, and ExtendSection is an error. A `trStatus` outside Draft, Completed, and Living is a warning. The parser returns `Unknown` when it cannot read a version.
- Check relationships. `impactOfTR` pointing to an absent TR is an error. `impactsSpec` pointing to neither a Phase 1 Spec nor a dynamically generated Spec produces a warning.

## Run

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-5/tr-parser/01_parse_tr_docs.py
python3 scripts/tsg/RAN/formal/RAN1/phase-5/tr-parser/02_generate_tr_jsonld.py
python3 scripts/tsg/RAN/formal/RAN1/phase-5/tr-parser/03_validate_jsonld.py
```

## Outputs

```
ontology/output/tsg/RAN/formal/parsed_tr/RAN1/
└── tr_metadata.json              # Step 01 output

ontology/output/tsg/RAN/formal/instances/phase-5/RAN1/
├── technical_reports.jsonld      # 26 TechnicalReport instances
├── tr_impacts.jsonld             # 29 TRImpact instances
├── generation_metadata.json      # Generation counts
└── spec_section_dynamic.jsonld   # Dynamic Spec data, when needed
```

## Related documentation

- [Overview](README.md)
- [TR Ontology Spec](design-spec/tdoc_ontology_specs(TR).md)
- [Step 2: Neo4j Loading](step2_neo4j_loading.md)
- [Step 3: CQ Validation](step3_validation.md)
