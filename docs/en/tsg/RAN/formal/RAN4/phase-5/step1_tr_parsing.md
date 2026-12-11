# Step 1: Parse TRs and Generate JSON-LD

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-5/step1_tr_parsing.md)

> The current requirements for generation, loading, and claim decisions are defined in the [TR Source Evidence and Claim Record Contract](../../../../build/standards/tr_source_evidence_contract.md). The counts, former generation and linking procedures, and saved CQ results below describe the inputs and checks from an earlier run. Use the shared contract to interpret current claim status and causal links to targets. Saved CQ results do not serve as source evidence decisions or current validation results.

## Overview

Extract metadata from 100 RAN4 TR documents and combine it with mappings from TRs to affected technical specifications to generate JSON-LD instances.

## Stage 1-1: Parse TR Documents

**Script**: `scripts/tsg/RAN/formal/RAN4/phase-5/tr-parser/01_parse_tr_docs.py`

| Item | Value |
|------|-------|
| Input | `ontology/input/tsg/RAN/formal/TR/RAN4/{38.NNN[-XX[-YY]]}/*.docx` (100 files) |
| Output | `ontology/output/tsg/RAN/formal/parsed_tr/RAN4/tr_documents.json` |
| Scope extracted | 100/100 |
| Conclusions extracted | 14/100 |
| studyItemRpNumber and workItemRpNumber | 53/100 and 18/100 |
| TR references (`referencesTR`) | 33 references from 26 TRs. Loading skips three self-references, leaving 30 `REFERENCES_TR` edges in Neo4j. |

### Choose the Main DOCX

When a directory contains more than one DOCX, `select_main_docx_filename` selects the main document. It starts with reverse filename order, moves tracked-changes versions (`_rm.`) and annexes back, and moves clean versions (`_cl.`) forward. If body candidates remain, it excludes cover-only files. It picks the first file whose cover starts with “3GPP TR XX.YYY VN.x.y”. If none match, it picks the shortest filename among candidates that are neither cover files nor named with “presentation”.

### Extracted Properties

| Property | Source | Method |
|----------|--------|--------|
| trNumber | Directory name | Examples are 38.803 and 38.716-01-01. When the directory name has no period, reformat its first five digits as `NN.NNN`. |
| trVersion | First cover line, then filename | Prefer the cover pattern “3GPP TR XX.YYY VN.x.y”. Otherwise decode the filename version code. The first character gives the release and the second and third give the minor and patch versions. Each digit or letter from 0–9 and a–z maps to 0–35. For example, `38803-e40.docx` becomes 14.4.0 and `fc0` becomes 15.12.0. Read `word/document.xml` directly because python-docx can omit text embedded in frames. |
| targetRelease | Filename, then cover | Map the first character of the filename version code (`a`–`j` to Rel-10–Rel-19). If the code is missing or the character is unmapped, use the “(Release N)” line on the cover. |
| trTitle | Cover | In the first 15 cover paragraphs, skip metadata lines such as “3GPP TR”, “Technical Report”, “3rd Generation Partnership Project”, and “Technical Specification Group”. Collect the following title lines up to a marker such as “The present document has been”, “(Release N)”, or “3GPP”. If the cover has no title, try “Study on/of …” in Scope, then “technical report for/on …”, then the first Scope sentence longer than 20 characters, and finally “3GPP TR {number}”. |
| trStatus | trVersion and report number | Major version 0 is Draft. Reports in `LIVING_TRS` are Living, and the rest are Completed. |
| scope | Level 1 heading “Scope” | Join the first ten paragraphs and limit the text to 800 characters. |
| conclusions | Level 1 headings beginning “Conclusion” or “Recommendation” | Join the first ten paragraphs and limit the text to 800 characters. Use null when absent. |
| studyItemRpNumber and workItemRpNumber | Scope and all body paragraphs | Consider only paragraphs with one RP number and no LS or Liaison marker. A paragraph must contain only the markers for the intended role (SID or Study Item, or WID or Work Item). Paragraphs with both or neither do not qualify. Keep a role's value only if it has one distinct candidate. If the same number qualifies for both roles, leave both empty. Appearance order does not assign a role. |
| referencesTR | Level 1 heading “References” | Include bibliography items whose leading citation identifier is “[3GPP] TR XX.YYY[-NN[-NN]]” and points to a report in the corpus. A TR number in a contribution title does not become a TR reference. |

### Multipart Reports

| Series | Parts | Example trNumber values |
|--------|-------|-------------------------|
| 38.716 | 5 | 38.716-01-01, 38.716-02-00, ... |
| 38.717 | 7 | 38.717-01-01, 38.717-05-01, ... |
| 38.718 | 4 | 38.718-00-02, 38.718-01-01, ... |
| 38.719 | 4 | 38.719-00-00, 38.719-03-01, ... |
| 38.817 | 2 | 38.817-01, 38.817-02 |

## Stage 1-2: Analyze TR-to-TS Impacts

**Input**: `ontology/input/tsg/RAN/formal/TR/RAN4/tr_impact_mapping.csv`

| Impact Type | Count | Primary targets |
|-------------|-------|-----------------|
| NewTS | 4 | 38.101-1/2/3, 38.104 |
| ExtendSection | 64 | 38.101-1 (47), 38.101-2 (10) |
| NoChange | 37 | 20 band-combination TRs numbered 38.716–38.719 and 17 other TRs |

## Stage 1-3: Generate JSON-LD

**Script**: `scripts/tsg/RAN/formal/RAN4/phase-5/tr-parser/02_generate_tr_jsonld.py`

| Item | Value |
|------|-------|
| TechnicalReport nodes | 100 |
| TRImpact nodes | 68 |
| Total nodes | 168 |
| Output | `ontology/output/tsg/RAN/formal/instances/phase-5/RAN4/tr_ontology.jsonld` |

The generator identifies the row and stops for any of the following CSV issues. Skipping or overwriting a row could otherwise discard a mapping without a separate error.

- A row has more columns than the header, for example because a description contains an unquoted comma that truncates the parsed value.
- A row has an empty `impactsSpec` and its type is not NoChange.
- A row duplicates an earlier `trImpactId`. The loader uses that key with `MERGE`, which would collapse the two rows.
