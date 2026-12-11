# TSG_RAN Phase 5, Step 1: Parse TRs and generate JSON-LD

**English** · [한국어](../../../../../../tsg/RAN/formal/TSG_RAN/phase-5/step1_tr_parsing.md)

## Purpose

Extract document-level metadata from ten TSG_RAN study TRs, including report number, title, version, release, and status. Serialize it as JSON-LD `TechnicalReport` and `Release` instances. Phase 9 chunks section body text separately.

## Inputs and outputs

| Item | Path |
|---|---|
| Input | `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` (ten converted DOCX documents) |
| Output | `ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/tr_ontology.jsonld` |
| Scripts | Run `scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/01_parse_tr_docs.py` and then `02_generate_tr_jsonld.py` |

## Procedure

1. **01_parse_tr_docs.py** extracts the report number, title, and version from each TR's cover page and determines release and status using the version major or release text in the document.
2. **02_generate_tr_jsonld.py** serializes the extracted metadata as `tdoc:TechnicalReport` and `tdoc:Release` instances with a `TARGET_RELEASE` edge.

> Before choosing a main DOCX, exclude cover-sheet names as defined by `COVER_NAME` in `scripts/tsg/RAN/formal/common/docx_pick.py`. Cover names can include TR numbers and otherwise win filename-based selection. If all candidates are covers, use the ordinary selection. If a clean version ending in `cl` has a tracked-change counterpart ending in `rm` in the same folder, `docx_pick.prefer_body` excludes the marked version. The latter can contain deleted text in `w:del`. The only observed TR pair across RAN1 through RAN5 and TSG RAN is RAN1 `38760-1-010_rm/_cl`. RAN3's TS pair `38.475-030 rm/cl` is outside the `Rel-*` directories read by the TS parser.

## Release and status from the cover page

- Prefer version and release from the cover page. When a field is absent, retain the value read from the filename.
- Use the version major only when neither the cover nor filename provides a release. A positive major yields Rel-major. A draft major of zero does not determine release on its own.
- Among these reports, 38.805 is the only pre-NR TR (Rel-14). The other nine span Rel-15 through Rel-20.

## Output validation

- The ten `TechnicalReport` instances correspond one-to-one with the ten input files.
- There are seven distinct releases, from Rel-14 through Rel-20.
- All ten are approved editions with `trStatus` set to Completed. None is a draft. The selected version of 38.914 is 20.0.0.

## Known output details

The missing spaces in `trTitle` for 38.882 and 38.893 originate at DOCX text-run boundaries. Phase 9 prepends `trTitle` to the embedding input, so the spacing appears there as well. Measuring its impact on retrieval is separate from identifying its origin. See the design decisions in the [phase overview](README.md).
