# ontology/input/: Parser inputs prepared on this computer

**English** · [한국어](../../../../../ontology/input/README.md)

This directory holds locally downloaded documents arranged for the parsers that use it. The source bundle includes only this guide here. Documents, title lists, and TR mappings are produced from freshly downloaded inputs on each installation. Follow the [installation guide](../../../common/process/internal_install_guide.md) for the first build.

Some parsers read from elsewhere. TS structure and section parsers and CR parsers read `data/corpus/` directly. Preparing originals, parsing, loading databases, and passing competency questions are each distinct milestones.

## Authoritative path and stage definitions

[axis.py](../../../../../scripts/common/common/axis.py) defines paths by working group (WG) and document type. [stages.yaml](../../../../../scripts/common/bootstrap/stages.yaml) defines first-build order and input/output dependencies. The [input provenance catalog](../../../../../scripts/common/bootstrap/seeds/input_provenance.json) records whether an existing input is distributed and how new instances are produced. `{WG}`, `{spec}`, and `{Rel-N}` below are path placeholders.

```text
ontology/input/
├── README.md
├── spec_titles.json                         # Titles derived from new TS and TR cover pages
└── tsg/RAN/formal/
    ├── meetings/{WG}/
    │   ├── TDoc_List/                       # TDoc lists for selected meetings
    │   └── Final_Report/                    # Final reports for selected meetings
    └── TR/{WG}/
        ├── {spec}/*.docx                    # Verified latest flat TR inputs
        ├── tr_impact_mapping.csv            # RAN1–5: source assessment and separate review
        ├── tr_workitem_mapping.csv          # RAN1 only: WorkItem mapping from the same procedure
        └── tr_impact_grounded.json          # TSG_RAN only: topical assessment after indexing
```

The tree describes files produced or placed by the initial build. Immediately after installation they have yet to be generated. Incremental work paths such as `TS/{WG}/` and copies left in old development workspaces are separate. File presence alone does not establish provenance or completion.

## Preparation and verification records by input type

Input preparation writes receipts with source and output locations and digests. The shared location is `logs/common/bootstrap/inputs/`. The named files are created by runs on each PC. Follow the stage order and arguments in `stages.yaml`.

| Input | Preparation and checks | Used by | Receipt |
|---|---|---|---|
| `meetings/{WG}/TDoc_List/` and `Final_Report/` | `p0.prepare.meetings` calls `prepare_inputs.py --kind meetings`. Check selected extracted and converted documents. Apply the Phase 10 rules for meeting ownership, list selection, and report editions | Phase 1 TDocs, organizations, and reference classes; Phase 2 decision extraction | `meetings-{WG}.json` records selected originals, outputs, and digests |
| `TR/{WG}/{spec}/*.docx` | `p0.prepare.tr` calls `prepare_inputs.py --kind tr`. Match official download receipt to the latest flat report file and convert DOC inputs as needed | Phase 5 TR structure and Phase 9 TR sections | `tr-{WG}.json` includes original, converted, and output digests, `missing_flat_specs`, `unavailable_specs`, and download records |
| `spec_titles.json` | `p0.prepare.titles` calls `prepare_inputs.py --kind titles --wg common`. Read number, edition, release, and title from the TS and TR covers just collected | Title-consuming generators including Phases 1, 4 and 5 | `titles.json` records selected documents, cover metadata, `missing`, `rejected`, and output digest |
| `tr_impact_mapping.csv` for RAN1–5 and `tr_workitem_mapping.csv` for RAN1 | `p5.prepare.mappings` calls `prepare_tr_mappings.py --mode build`. Validate source-based drafting and independent review through a separate approved CLI call | Phase 5 parser, JSON-LD generation, and loading. RAN5 reads impact CSV from parsing onward | `tr-mappings-{WG}.json` with `status: accepted`, draft, review, and output digests, and coverage. Work files go to `logs/common/bootstrap/tr-evidence/{WG}/` |
| `tr_impact_grounded.json` for TSG_RAN | Run `adjudicate` after `p5.tsgran.impact_evidence` and `cluster`. Check the local vector evidence manifest for TR sections and RAN1–5 TS sections and apply the fixed candidate rules | `p5.tsgran.grounded_jsonld` and impact edge loading | Output `meta.sourceEvidenceManifest`, current manifest and packs in `logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/`, and step logs |

For TR downloads, distinguish absence established against the official listing from a transfer, authorization, or structural error. Check `unavailable_specs` from TR input preparation and `missing` and `rejected` from title preparation, along with downstream gate requirements. Counts and newly created directories are not a completion record.

### Initial-build inputs outside this directory

| Type | Actual input and phase | Records to check first |
|---|---|---|
| TS structure and sections | `data/corpus/tsg/RAN/formal/TS/{WG}/source/{spec}/{Rel-N}/` and converted documents feed the Phase 3 structural parser and Phase 7 section and release parsers | `spec-archive-TS-{WG}.json`, TS conversion and cover checks, and parser step logs |
| CR | `data/corpus/tsg/RAN/formal/change-requests/{WG}/derived/Rel-*/TSG/…`. [cr_inputs.py](../../../../../scripts/tsg/RAN/formal/common/cr_inputs.py) shares document selection and missing-conversion handling across Phases 4 and 8 | `cr-{WG}-{release}.json`, official release and HTTP records, download, extraction, conversion, and parser logs |
| Meeting TDoc body | `data/corpus/tsg/RAN/formal/meetings/{WG}/derived/{meeting}/Docs/` feeds the Phase 6 body parser | Download and file verification records in `logs/tsg/RAN/formal/{WG}/phase-0/urls/`, and step logs |

The legacy development directory `ontology/input/tsg/RAN/formal/CR/{WG}/` is a historical copy. A first build uses the CR `derived` location above and does not populate or copy the old directory. Do not count copies as current parser inputs. Manage document retention and legacy assets separately.

## Distinguish prepared inputs from a validated build

`prepare_inputs.py` stages files and verifies provenance. Parsing, JSON-LD checks, loading, and CQs still run in their respective stages. TR CSVs become `accepted` only after quotations, source hashes, complete coverage, and independent review pass. Unresolved evidence remains unresolved. TSG_RAN's `TopicalCandidate` records topical relevance grounded in documents. The RAN1–5 CSV assessments address actual editorial outcomes.

Phase 1's [prepare_phase1_counts.py](../../../../../scripts/common/bootstrap/prepare_phase1_counts.py) derives expected identities and counts from selected TDocs and normalization rules. It records them with document and rule hashes under `logs/common/bootstrap/formal-p1-contracts/{WG}/expected-counts.json`. Counts from an earlier development database or JSON-LD export are not targets for a fresh build.

A competency question (CQ) checks whether the built knowledge base can answer a particular question. [materialize_formal_cq.py](../../../../../scripts/common/bootstrap/materialize_formal_cq.py) prepares validator inputs while preserving CQ definitions and question and assessment contract digests. `definitions_ready` in `formal-cq-{WG}.json` means questions are prepared. Only a later run against the new database and collections establishes whether they passed.

Review the plan, stage state, and `logs/common/bootstrap/steps/` along with the gate results for your selected WG and meeting scope. The [installation guide](../../../common/process/internal_install_guide.md) covers resume, partial execution, and meetings required by CQs.

## Read-only inspection of paths and contracts

Run from the repository root. Set `PY` to the virtual environment prepared by `install.sh --plan`. The following commands show CLI help and stage dependencies without downloading, parsing, or loading.

```bash
PY=scripts/common/bootstrap/.venv/bin/python
"$PY" -B scripts/common/bootstrap/prepare_inputs.py --help
"$PY" -B scripts/common/bootstrap/prepare_tr_mappings.py --help
"$PY" -B scripts/common/bootstrap/check_input_stage_order.py
```

Use `rg` to locate producers and actual read paths. Distinguish `source`, `derived`, generated outputs, and execution records when interpreting matches.

```bash
rg -n 'p0[.]prepare|p5[.]prepare[.]mappings|p5[.]tsgran' scripts/common/bootstrap/stages.yaml
rg -n 'ontology.*input|ontology_input|SOURCE_DIR|RAW_DIR' \
  scripts/common/bootstrap/prepare_inputs.py scripts/tsg/RAN/formal/common/cr_inputs.py \
  scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser
```

## What to preserve during operation

Keep downloaded and converted originals and their receipts while work is active, because resume checks compare their provenance and hashes. Regenerate files with their producer and validator instead of editing documents, CSVs, or JSON to mark a stage complete. Investigate conflicts with unmanaged files while keeping originals and receipts.

Distinguish macOS sidecar files, Word locks, incomplete downloads, and zero-byte documents from valid parser inputs. [check_corpus_extraction_residue.py](../../../../../scripts/common/data-integrity/check_corpus_extraction_residue.py) inspects `data/corpus/**/derived/`. Use the input preparation receipts and downstream parsers and gates to establish readiness for this directory. Before cleaning, check actual consumers and retention requirements. Do not treat originals or active receipts as disposable scratch files.
