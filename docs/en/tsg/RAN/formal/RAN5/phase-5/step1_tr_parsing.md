# Step 1: Parse TR Documents

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-5/step1_tr_parsing.md)

> The current requirements for generation, loading, and claim decisions are defined in the [TR Source Evidence and Claim Record Contract](../../../../build/standards/tr_source_evidence_contract.md). The counts, former generation and linking procedures, and saved CQ results below describe the inputs and checks from an earlier run. Use the shared contract to interpret current claim status and causal links to targets. Saved CQ results do not serve as source evidence decisions or current validation results.

## Overview

Extract metadata, scope, and conclusions from three RAN5 reports (38.903, 38.905, and 38.918). Read the TR-to-TS impact mappings from `tr_impact_mapping.csv` and write the two JSON outputs. The parser is `scripts/tsg/RAN/formal/RAN5/phase-5/tr-parser/01_parse_tr_docs.py`.

## Inputs

| TR | File | Size | Filename version code |
|----|------|------|-----------------------|
| 38.903 | `38903-j20.docx` | 3.0 MB | j20 → 19.2.0 |
| 38.905 | `38905-j30.docx` | 1.9 MB | j30 → 19.3.0 |
| 38.918 | `38918-i40.docx` | 229 KB | i40 → 18.4.0 |

Each directory (`ontology/input/tsg/RAN/formal/TR/RAN5/{TR number}/`) contains one file.

### tr_impact_mapping.csv

The file contains nine rows, eight ExtendSection and one NoChange. The `impactsSection` column is empty in all nine rows.

| TR | impactType | impactsSpec | Summary of impactDescription |
|----|------------|-------------|------------------------------|
| 38.903 | ExtendSection | 38.521-1 | Calculate RF/RRM test tolerances |
| 38.903 | ExtendSection | 38.521-2 | Carrier aggregation and multiband testing |
| 38.903 | ExtendSection | 38.521-3 | Intermodulation and spurious emissions |
| 38.903 | ExtendSection | 38.522 | Uplink MIMO and demodulation |
| 38.903 | ExtendSection | 38.533 | RRM testing |
| 38.905 | ExtendSection | 38.521-1 | Identify key test points |
| 38.905 | ExtendSection | 38.521-2 | Carrier aggregation tests |
| 38.905 | ExtendSection | 38.521-4 | Performance requirements |
| 38.918 | NoChange | (empty) | No direct impact on RAN5 technical specifications |

This CSV is manually authored. The repository does not provide a generator for it.

## Processing Order

1. Read `trNumber` from the directory name.
2. Select the main DOCX as described below.
3. Read `trVersion` and `targetRelease` from the filename version code. When the version or release can be read from the cover, prefer its value.
4. Set `trStatus` to `Draft` if the major version is zero, or `Completed` otherwise.
5. Split sections at level 1 headings.
6. Read `scope` from the “Scope” section and `conclusions` from sections with headings that begin with “Conclusion” or “Recommendation”. Join the first ten paragraphs and limit each property to 800 characters.
7. For `trTitle`, remove the leading text from the cover's `ZT` paragraphs (“3rd Generation Partnership Project;”, “Technical Specification Group Radio Access Network;”, and “NR;”) and join the remaining text before “(Release N)”. Use the title if it is longer than ten characters, truncating to 200 characters. Otherwise try “Study on/of …” in Scope, “technical report for/on …”, and the first Scope sentence (up to 120 characters), in that order. If none yield a title, use `3GPP TR {number}`.
8. Read `RP-NNNNNN` values from Scope and body paragraphs for `studyItemRpNumber` and `workItemRpNumber`. Only consider paragraphs with one RP number and no LS or Liaison marker. A paragraph with SID or Study Item markers only contributes a Study Item candidate. A paragraph with WID or Work Item markers only contributes a Work Item candidate. Paragraphs with both or neither do not qualify. Keep a role's value only if it has one distinct candidate. If the same number qualifies for both roles, leave both empty. Appearance order does not assign a role.
9. Read `referencesTR` from “TR XX.YYY” citations in the “References” section when the cited TR is in the corpus.
10. Generate TRImpact records from `tr_impact_mapping.csv`. When `impactsSpec` is present, the ID is `{TR number}-{specification number}`. Otherwise it is `{TR number}-{impact type}-{zero-based row number}`. Include NoChange rows as TRImpact records.

### Choose the Main DOCX

`select_main_docx_filename` starts with reverse filename order, moves tracked-changes versions (`_rm.`) and annexes back, and moves clean versions (`_cl.`) forward. It excludes cover-only candidates (`docx_pick.prefer_body`) and picks the first file whose cover starts with “3GPP TR XX.YYY VN.x.y”. If none match, it picks the shortest filename among non-presentation, non-cover files. In this RAN5 input, each directory contains just one file.

## Parsing Results

The counts below come from `ontology/output/tsg/RAN/formal/parsed_tr/RAN5/tr_documents.json`.

| TR | trVersion | targetRelease | trStatus | trTitle source | Scope length | Conclusions length |
|----|-----------|---------------|----------|----------------|--------------|--------------------|
| 38.903 | 19.2.0 | Rel-19 | Completed | Cover `ZT` | 725 characters | — |
| 38.905 | 19.3.0 | Rel-19 | Completed | Cover `ZT` | 503 characters | — |
| 38.918 | 18.4.0 | Rel-18 | Completed | “Study on …” in Scope | 139 characters | 751 characters |

None of the three TRs have an RP number, and `referencesTR` is empty because the reports do not cite each other. There are nine TRImpact records.

## Run the Parser

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-5/tr-parser/01_parse_tr_docs.py
```

## Outputs

```
ontology/output/tsg/RAN/formal/parsed_tr/RAN5/
├── tr_documents.json    # Three TechnicalReport records
└── tr_impacts.json      # Nine TRImpact records
```

## Related Documents

- [Phase 5 Overview](README.md)
- [Step 2: Load into Neo4j](step2_neo4j_loading.md)
- [Step 3: Validate the CQs](step3_validation.md)
