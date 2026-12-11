# RAN1 Phase 9 Step 1 — Parse TRs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-9/step1_tr_parsing.md)

`scripts/tsg/RAN/formal/RAN1/phase-9/tr-parser/01_parse_tr_chunks.py` reads the latest input from each TR directory. In Phase 5 metadata, it reads `targetRelease` and `trStatus` from `technicalReports` in `ontology/output/tsg/RAN/formal/parsed_tr/RAN1/tr_metadata.json` and maps them to chunk fields `release` and `status`. Input, equation, and chunk counts below are stored measurements.

## Choose files and sections

The parser excludes TDoc drafts starting with `R1-` and files with `_rm.` in their names. It joins the body and separately stored Annex files. Shared `docx_pick` handles cover candidates and clean/redline pairs. The current implementation determines processing order and exclusions for `_cl.` candidates, case-insensitive extensions, and duplicate sections.

The parser reads Heading 1 through 7 and treats Heading 8 and 9 as Annex headings. Shared `ts_section_number` determines section numbering, order, and hierarchy. Dedicated branches exclude Foreword, References, Definitions, and Change History. Re-entry below References and clearing the Definitions state are cases to check. Outside void and container sections, the parser combines paragraphs, tables, captions, and text boxes in document order. It reads equations in paragraphs and table cells with shared `docx_text.chunk_text` and headings with `final_text`.

See the [shared equation extraction rules](../../../../build/standards/extraction_policy.md#shared-equation-text) for equation objects, MathType images, compound EMFs, and UTF-16 mathematical characters. Equation images were observed in body parts in six of 45 TR input DOCX files under `ontology/input` and six of 13 collected DOCX files across all Rel-* editions under `TR/RAN1/source`. That includes deleted spans and text boxes. There were five signed EMFs in one input document and 30 in six collected documents. Of those, three in one input document and 18 in six collected documents were compound figures.

A paragraph with a heading style (`HEADING_LEVEL_MAP`) is excluded from the section structure when `docx_text.not_heading` identifies it as non-heading text. A colon-style table caption such as `Table 6.6.5.5.2-1: …` is treated as `TH`. A figure caption is treated as `TF`. They are attached to tables and figures, and the remaining non-heading text is read as `Normal`. The rule comes from `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py`. It did not change any chunks in the observed RAN1 TRs.

> Apply this rule only to heading-style paragraphs. Applying it to every paragraph changes a number-only `TH` paragraph without a colon, such as `Table 4.1-1` in 38.212, into regular text and loses the associated table.

## Chunking and limits

When characters divided by four estimates 10,000 tokens or more, split at paragraph boundaries with a target of 2,000 tokens and 100 of overlap. The current `_merge_small_chunks` rule addresses split parts below 50 tokens. Small unsplit sections are outside that minimum, and a small first part can also remain.

`generate_chunks` calls `enforce_hard_max` for each section. Writing output, parsing historical releases, and Phase 11 all use this path. Because it processes each section separately, chunk positions are not reassigned across the whole TR. The 6,500-token limit and splitting criteria remain as implemented. The default ID is `{TR}-{section number}-001`. Splitting increments the position and splitting again at the cap adds a suffix position.

## Outputs and measurements

Outputs are `vectordb/parsed/tr/RAN1/{TR}/chunks.json` and `parse_summary.json`. The table records exhaustive counts of the files and collection at the time of measurement. It shows differences between parsed and loaded data and does not reflect a reload.

| TR | File chunks | Unique sections | Qdrant latest | Qdrant earlier releases |
|---|---:|---:|---:|---:|
| 38.742 | 58 | 47 | 49 | 0 |
| 38.760-1 | 22 | 20 | 22 | 0 |
| 38.765 | 17 | 17 | 17 | 0 |
| 38.769 | 312 | 290 | 306 | 15 |
| 38.802 | 107 | 75 | 103 | 0 |
| 38.808 | 128 | 105 | 112 | 0 |
| 38.812 | 60 | 49 | 55 | 0 |
| 38.824 | 70 | 56 | 58 | 0 |
| 38.830 | 47 | 47 | 47 | 0 |
| 38.838 | 256 | 228 | 253 | 0 |
| 38.840 | 60 | 34 | 45 | 0 |
| 38.843 | 146 | 112 | 146 | 21 |
| 38.855 | 113 | 113 | 113 | 0 |
| 38.857 | 256 | 200 | 241 | 0 |
| 38.858 | 478 | 424 | 464 | 0 |
| 38.859 | 340 | 210 | 312 | 0 |
| 38.864 | 95 | 70 | 75 | 0 |
| 38.865 | 45 | 32 | 45 | 0 |
| 38.866 | 41 | 41 | 41 | 0 |
| 38.867 | 20 | 20 | 20 | 0 |
| 38.869 | 181 | 156 | 174 | 0 |
| 38.875 | 131 | 100 | 125 | 0 |
| 38.885 | 73 | 73 | 73 | 0 |
| 38.889 | 104 | 66 | 96 | 0 |
| 38.900 | 59 | 50 | 54 | 0 |
| 38.901 | 104 | 91 | 97 | 63 |

The measured files had zero duplicate chunk IDs, zero missing required string fields, and zero empty text bodies. The parser exits 1 when there are no input directories or no readable DOCX files. Logging is set up on execution, not on import, so importing the module does not delete a parse log. Policies for excluded inputs, duplicates, and empty TRs remain as implemented.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-9/tr-parser/01_parse_tr_chunks.py
```

## Related documents

- [Overview](README.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design requirements](design-spec/tdoc_vectordb_specs(TR).md)
