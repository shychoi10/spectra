# Scope boundary between P6 and P8

**English** · [한국어](../../../../tsg/build/known-limitations/p6_p8_scope_boundary.md)

> A RAN4 Phase-8 CQ originally expected a meeting-folder Draft CR. P8 does not
> load that class of input, and the document was absent from the historical
> `ontology/input/tsg/RAN/formal/CR/RAN4/` input directory.

## Summary

| Phase | Scope | Input path | Filename format |
|---|---|---|---|
| P6 TDoc VDB | Submitted meeting TDocs that meet the parser's input rules (discussion, CR, draft CR, LS, or report) | `data/corpus/tsg/RAN/formal/meetings/{WG}/derived/{meeting}/Docs/` | `R4-2522805 ....docx` (free-form) |
| P8 CR VDB | CRs selected as Phase-4 inputs from CR packs | `data/corpus/tsg/RAN/formal/change-requests/{WG}/derived/Rel-*/TSG/RP-*/` | `38133_CR6278_(Rel-19)_R4-2522251.docx` (standard format) |

## Distinction in the 3GPP workflow

This is the usual path of an approved CR. For actual P8 scope, use the input and provenance contracts below.

```
[1] Submit a Draft CR as a meeting TDoc  ← loaded in P6
    ↓ Review and approval
[2] Bundle CRs approved at the meeting into a CR pack
    ↓ RP approval process
[3] Formal CR included in the CR pack    ← loaded in P8
```

**P6** targets documents submitted to meetings. The appropriate parser can process both CRs and Draft CRs. The standard Word parsing path checks DOCX or DOCM input, the WG document number, the KG identity, and ownership. Submission alone does not guarantee that a document loads. The WG's Phase-6 input contract governs additional formats. To find a Draft CR, query P6 (`ran4_tdoc_chunks`). Before applying a filter, inspect the actual payload `type`: it favors the value from the document list, which can differ from the body parser's label.

**P8** processes CR-pack documents by linking them to Phase-4 input records. These records take precedence for identification. When a record is absent, the parser uses the filename pattern `{specNumber}_CR{crNumber}_(Rel-N)_R4-XXX`. Input scope and provenance determine selection. A filename match cannot establish approval. The historical collection described in the [CR collection guide](../phase-0/step_2_change_requests.md#data-layout) includes packs of unapproved CRs, and extraction covers all ZIPs under `TSG/`. Inclusion in a pack therefore cannot establish approval by itself.

## Why the loaders are separate

| Possible consolidation | Tradeoff |
|---|---|
| Extend the P8 parser to meeting folders | Would require handling overlapping document identities and provenance with P6, plus validating CR numbers and versions |
| Process CR packs in P6 | P6 is scoped to meetings. CR packs are collections drawn from RP plenary documents |

The current design distinguishes the inputs and provenance of submitted meeting documents from those of CR packs. Each phase follows its own specification and implementation contract.

## Selecting expected TDocs for CQs

Use these rules for `expected_tdocs` when preparing a CQ dataset.

- **P6 (TDoc CQs)**. Select meeting submissions that meet the WG's input requirements and are actually loaded (discussion, CR, draft CR, LS, or report).
- **P8 (CR CQs)**. Select only TDocs present in an actual CR pack under `data/corpus/tsg/RAN/formal/change-requests/RAN4/derived/`.
  - A Draft CR that is only in a meeting folder belongs to P6. Confirm each P8 expectation with the actual pack input and the Phase-4 record.
  - Use a TDoc that can be traced through a Phase-4 record or the fallback identity path in `parse_filename()`.

## References

- P8 identity and filename handling in `identity()` and `parse_filename()` of [01_parse_cr_chunks.py](../../../../../scripts/tsg/RAN/formal/RAN4/phase-8/cr-parser/01_parse_cr_chunks.py).
- P6 table-text extraction fix in `_fast_load_table_texts()` of [scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/parse_tdoc_lib.py](../../../../../scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/parse_tdoc_lib.py).
