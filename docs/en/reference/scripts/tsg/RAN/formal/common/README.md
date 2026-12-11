# Shared Tools for the Formal RAN Pipeline

**English** · [한국어](../../../../../../../../scripts/tsg/RAN/formal/common/README.md)

Find the modules, operations tools, and regression tests shared by the working group
pipelines. This page lists files in this folder and links to the classification tools
and phase-specific tools below. For inputs, options, and scope, see the source
docstrings and CLI arguments. Follow the linked design and operations guides for
the corresponding workflows.

## Working Group Entry Points and Shared Implementations

Start at the existing `formal/{WG}/phase-{N}/` entry points. For algorithms used by
multiple working groups, the entry point invokes a shared module and explicitly
supplies WG-specific paths, configuration, and input rules. When adding a WG or
changing shared behavior, review those policies and the positive and negative
regression tests together.

| Shared implementation | Shared behavior | Configuration and rules supplied by each WG |
|---|---|---|
| [cr_download.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-0/cr_download.py) | Run CR downloads, confirm completion, and clean up temporary inputs | Empty lists, source listings, and downloader configuration |
| [date_columns.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-1/date_columns.py) | Normalize dates in meeting listings | Input files and WG execution paths |
| [submitter_role_rules.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-1/submitter_role_rules.py) | Separate submitter role markers from company names | Public functions and extraction callers used by the WG |
| [equation_conversion.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-2/equation_conversion.py) | Convert Word equations | Extraction paths that call the shared converter |
| [ts_part_parser.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-3/ts_part_parser.py) | Read TS body parts in order | Heading and caption parsing and clause boundaries |
| [cr_section_index.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-4/cr_section_index.py) | Index clauses by version and find the clauses targeted by a CR | CR input format and WG loading procedure |
| [minutes_recognizer_common.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-10/minutes_recognizer_common.py) | Read filenames and contents of meeting minutes | Interpretation of draft status by WG |
| [phase11_ftp.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-11/phase11_ftp.py) | Look up versions, download ZIPs, copy files, and compute SHAs | RAN2 ZIP filename matching and document number matching for other WGs |
| [phase11_collection.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-11/phase11_collection.py) | Collect TS and TR files and record the state after change detection | Scanners, pinned ZIPs, and TR impact source checks |
| [phase11_cr_collection.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-11/phase11_cr_collection.py) | Collect CRs by meeting and record file verification | WG-specific meeting identifiers, settings, and state files |
| [phase11_cr_kg.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-11/phase11_cr_kg.py) | Parse and generate CRs, then run structural checks, SHACL checks, and KG loading in order | Parser, generator, loader, and runtime environment for each WG |
| [phase11_cr_vdb.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-11/phase11_cr_vdb.py), [phase11_ts_entity.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-11/phase11_ts_entity.py) | Incremental CR vector loading and TS entity loading | WG-specific scripts, environment variables, and scope |
| [phase11_state.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-11/phase11_state.py) | TS, CR, and TR state transitions and checks for conflicting writes | Default state files and storage hooks by WG |

Formal sources and email share the Qdrant retry implementation in
[`qdrant_retry.py`](../../../../../../../../scripts/common/common/qdrant_retry.py). The WG-specific
`_with_retry` functions keep their existing call paths and pass the allowed wait
and timing functions. Email-specific engines live under `email/common/phase-{N}/`,
separately from the formal pipeline.

Phase-10 ZIP extraction resumes through
[`archive_resume.py`](../../../../../../../../scripts/common/common/archive_resume.py). It first
compares existing files with those in the archive and reports a conflict while
preserving the existing output. If extraction stops while adding missing files,
the next run repeats the comparison. WG entry points supply the rules for
extracting archives, cleaning up incomplete extraction, and excluding paths.

## Operations Tools

| File | Role |
|---|---|
| [replay_formal_cqs_readonly.py](../../../../../../../../scripts/tsg/RAN/formal/common/replay_formal_cqs_readonly.py) | Run Phase-1 to Phase-5 competency questions (CQs) against a real Neo4j instance for all five WGs, using read-only transactions and rolling each one back. Record execution errors, guard failures, and declared minimum-result checks in `--out`. |
| [build_decision_dispositions.py](../../../../../../../../scripts/tsg/RAN/formal/common/build_decision_dispositions.py) | Build disposition records for each target using meeting-minute decisions and source material. |
| [reconcile_decision_dispositions.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_decision_dispositions.py) | Plan, apply, and journal reconciliation of the KG against documented dispositions. |
| [prune_stale_backfill.py](../../../../../../../../scripts/tsg/RAN/formal/common/prune_stale_backfill.py) | Reconcile backfilled TDocs whose evidence has disappeared with nodes that carry the canonical TDoc numbers. |
| [reconcile_tdoc_source_classification.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_tdoc_source_classification.py) | Propose CR document classification corrections based on source evidence. |
| [reconcile_tdoc_source_metadata.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_tdoc_source_metadata.py) | Apply verified document identities to metadata in parsed, graph, and vector outputs. |
| [reconcile_tdoc_source_supplements.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_tdoc_source_supplements.py) | Reconcile Phase-1 against a supplemental source list and record the execution. |
| [reconcile_tdoc_revisions.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_tdoc_revisions.py) | Reconcile direct revision predecessors and original claims using reviewed XLSX evidence, with a plan, before and after copies, and exact verification after writing. |
| [tdoc_supplement_vectors.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_supplement_vectors.py) | Build and reconcile search outputs for supplemental documents. |
| [review_tr_impact_sources.py](../../../../../../../../scripts/tsg/RAN/formal/common/review_tr_impact_sources.py) | Prepare source evidence assessments for individual claims in TR mappings. |
| [reconcile_tr_impact_evidence.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_tr_impact_evidence.py) | Reconcile TR claims and findings against source evidence assessments. |
| [reconcile_tr_source_identity.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_tr_source_identity.py) | Reconcile identifying information in TR titles and vector sources. |
| [reconcile_pptx_search_text.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_pptx_search_text.py) | Correct selected search text against source slides, preserve before and after copies, generate local embeddings, and roll back changes made by the run. |
| [prepare_ts_source_context_split.py](../../../../../../../../scripts/tsg/RAN/formal/common/prepare_ts_source_context_split.py) | Prepare and validate TS split candidates with source table cells, headers, conditions, notes, and coordinates. |
| [publish_ts_source_context_plan.py](../../../../../../../../scripts/tsg/RAN/formal/common/publish_ts_source_context_plan.py) | For validated split candidates, record and check the version, source SHA, and complete parent text, then publish a configuration for normal regeneration. |
| [ts_hierarchy_repair.py](../../../../../../../../scripts/tsg/RAN/formal/common/ts_hierarchy_repair.py) | Repair selected missing TS parent and child structures using reviewed source headings and complete before and after copies. |
| [backfill_section_spec_number.py](../../../../../../../../scripts/tsg/RAN/formal/common/backfill_section_spec_number.py) | Fill empty `Section.specNumber` values in an existing graph from the owning Spec. The default is a read-only plan. With `--apply`, journal first, then write per Spec in a transaction and verify again. See `scripts/common/common/section_spec_number.py` for the definition. |
| [cr_cq_gold.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_cq_gold.py) | Build CR retrieval CQ reference answers and decision rules, along with WG-specific answer sets. |
| [cr_hybrid_search.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_hybrid_search.py) | Provide the CR lexical retrieval cache and its single-collection build CLI. |

See the [Disposition Contract](../../../../../../tsg/build/standards/decision_disposition_contract.md)
for the design of target-level dispositions, and the
[CQ Validation Workflow](../../../../../../tsg/build/standards/cq_validation_workflow.md)
for the CQ procedure.

## Classification Tools

[classification/](../../../../../../../../scripts/tsg/RAN/formal/common/classification) holds classification rules for formal RAN data
by working group. Each tool sets Qdrant search metadata and Neo4j clause labels
according to its source and target specification rules.

| File | Role and scope |
|---|---|
| [audit_classtype_coverage.py](../../../../../../../../scripts/tsg/RAN/formal/common/classification/audit_classtype_coverage.py) | Read the Qdrant classType distribution and Neo4j entity label counts. `--strict` checks for a drop from the pinned baseline. Some missing-data or connection issues are reported without failing the check. |
| [classify_sections.py](../../../../../../../../scripts/tsg/RAN/formal/common/classification/classify_sections.py) | Set classType for RAN4 performance requirements and RAN5 conformance tests from a list of specNumber values. Read-only without `--apply`. |
| [classify_procedures.py](../../../../../../../../scripts/tsg/RAN/formal/common/classification/classify_procedures.py) | Match search metadata to the complete source chunks, titles, and versions of reviewed procedures in selected RAN1–3 specifications. The default and `--dry-run` are read-only. With `--apply`, preserve the full pre-change state and journal, recheck the source unit, verify the exact written results, and guard recovery of changes made by this run. |
| [add_neo4j_section_labels.py](../../../../../../../../scripts/tsg/RAN/formal/common/classification/add_neo4j_section_labels.py) | Set Neo4j clause labels. The RAN5 release-aware migration also uses this file's `PLAN`. |

Run the Procedure regression tests in
`scripts/tsg/RAN/formal/common/classification/test_classify_procedures.py`.
They use the canonical source decisions and the same evaluation conditions.

`classification/test_section_label_cli.py` uses test doubles to check conflicting
options, lazy credential lookup, and connection cleanup after errors in the
standalone labeling CLI.

## Shared Modules

### Reading Documents, Figures, and Equations

| File | Role |
|---|---|
| [docx_text.py](../../../../../../../../scripts/tsg/RAN/formal/common/docx_text.py) | Read Word paragraphs, tables, equations, and document parts. |
| [docx_search_styles.py](../../../../../../../../scripts/tsg/RAN/formal/common/docx_search_styles.py) | Resolve inherited Word styles and explicit subscript and superscript roles for search. |
| [docx_search_fragments.py](../../../../../../../../scripts/tsg/RAN/formal/common/docx_search_fragments.py) | Check retrieved content against recovered Word fragments for original characters, equations, and script roles. |
| [native_word_conversion.py](../../../../../../../../scripts/tsg/RAN/formal/common/native_word_conversion.py) | Verify Word conversion and recovered tracked changes using OOXML structures, actual text, and conversion records. |
| [pptx_search_text.py](../../../../../../../../scripts/tsg/RAN/formal/common/pptx_search_text.py) | Read editable text and equations and explicit character and script roles from source slides as search blocks. |
| [doc_fields.py](../../../../../../../../scripts/tsg/RAN/formal/common/doc_fields.py) | Handle Word fields and text differences introduced by LibreOffice conversion. |
| [docx_pick.py](../../../../../../../../scripts/tsg/RAN/formal/common/docx_pick.py) | Distinguish cover, tracked-change, and main-body candidates in the same folder. |
| [caption.py](../../../../../../../../scripts/tsg/RAN/formal/common/caption.py) | Read table and figure captions in minutes and TDocs. |
| [docx_figures.py](../../../../../../../../scripts/tsg/RAN/formal/common/docx_figures.py) | Read TDoc figure objects and pair figure and table captions. |
| [symbol_fonts.py](../../../../../../../../scripts/tsg/RAN/formal/common/symbol_fonts.py) | Translate symbol-font characters to Unicode. |
| [ole_cfb.py](../../../../../../../../scripts/tsg/RAN/formal/common/ole_cfb.py) | Read named streams from OLE compound files. |
| [mtef.py](../../../../../../../../scripts/tsg/RAN/formal/common/mtef.py) | Parse MathType equation streams into record trees. |
| [mtef_linear.py](../../../../../../../../scripts/tsg/RAN/formal/common/mtef_linear.py) | Convert MTEF equation trees to linear equation text. |
| [ole_equation.py](../../../../../../../../scripts/tsg/RAN/formal/common/ole_equation.py) | Convert OLE equation objects to equation text for chunk bodies. |
| [metafile_text.py](../../../../../../../../scripts/tsg/RAN/formal/common/metafile_text.py) | Read text from WMF and EMF previews and compare it with extracted equations. |
| [preview_math.py](../../../../../../../../scripts/tsg/RAN/formal/common/preview_math.py) | Read equations in OLE preview images as linear text. |
| [glyph_width.py](../../../../../../../../scripts/tsg/RAN/formal/common/glyph_width.py) | Provide glyph widths for preview parsing and an entry point for font input checks. |

<a id="tdoc-body-figures"></a>

#### Shared Rules for TDoc Body Text and Figures

These rules cover preservation of the References body in Phase-6 and the
figure indexing performed by scripts 03 and 04. WG-specific diagnostics,
measurements, and reparsing records belong in each WG's Step 1.

> The References region, except for Spec §1.3, denotes a contribution's own references. A proposal may reproduce Spec clause 2 (References) as part of the text it proposes to change. The identical heading would normally cause the proposal text to be excluded. `_keep_inserted_references` releases the region marker in two cases. ① If a line consists entirely of inserted or moved-in tracked changes (`w:ins` or `w:moveTo`), keep that line and the region heading. Skip other lines as `references_unchanged` without closing the previous clause (RAN3 R3-182672 inserted the whole clause, while R3-182974 inserted one reference to TS 24.501). ② If a region contains the standard opening sentence of Spec clause 2, keep the entire region even without tracked changes (RAN3 R3-174308). CR bodies after the cover form already include their references and are unaffected. The fast path (`_fast_layout`) receives ElementTree nodes. It checks for insertions by descending into each paragraph.

> A group (`wpg` or `v:group`), canvas, or multi-image VML object can draw several parts as one figure unit (R3-161354 has a group with 97 parts). The index puts the first part in `filePath` and later parts in `moreFilePaths` in document order. Single-part entries omit `moreFilePaths`. Scripts 03 and 04 both create index entries with `docx_figures.index_entry`. Separate key definitions would cause 04 to reject all documents as having stale indexes.

> Charts, SmartArt, ink, OLE objects with no preview (such as Visio or Mscgen), and groups or canvases drawn with shapes can lack image parts. Keeping just those parts would leave `filePath` empty and omit the drawing from Phase-6 outputs. For units without an image part, keep the paired `mc:Fallback` image first, then available content parts such as chart XML, SmartArt data, ink XML, and OLE objects. If a group, canvas, or VML group has no part at all, save the unit's XML under `media/drawings/drawing{n}.xml`. Figures with an image part keep their existing `filePath` and append content parts to `moreFilePaths`. Externally linked images and images with no relationship target (`NULL`) leave `filePath` empty because the document contains no content to save. Chart XML includes the plotted values (`c:numCache` and `c:strCache`), while the associated source workbook stays in the original document. `docx_figures.figures` implements this rule.

<a id="tdoc-figure-captions"></a>

- **Figure Caption Pairing**

    `figureNumber` and `caption` in `figures/index.json` come from pairing a figure
    unit with a figure-caption paragraph. All five WGs use the same implementation.
    The caption pairing section of the module docstring in
    `scripts/tsg/RAN/formal/common/docx_figures.py` is authoritative. This section
    summarizes the behavior and expected results for synthetic layouts.

    1. One caption can own several immediately adjacent figure units as a composite figure. A figure unit belongs to at most one caption.
    2. If candidates appear on both sides, choose the preceding units. In a run of alternating captions and figures starting with a caption and ending with a figure, captions prefer the following units if there are at least two captions.
    3. Every unit is resolved. Unmatched units are indexed with empty `figureNumber` and `caption`.
    4. Pairing uses document order. Image filenames and media sequence numbers (`imageN`) do not influence it.
    5. A unit placed after caption text within the same paragraph ordinarily belongs to that caption under rules 1–4. Move it to the next caption only when all three conditions hold. The next caption has no unit, the previous caption has at least one other unit, and there is no paragraph with text between the two captions. This covers captions that appear below their figures when the next figure was appended to the previous caption paragraph.

    The regression test `scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py`
    verifies these synthetic layouts and must exit with status 0.

    | Layout | Document order | Expected pairing | Uncaptioned |
    | --- | --- | --- | --- |
    | No logo | Image A · Figure 1 | Figure 1 → A | None |
    | Separate logo | Logo · Text · Image A · Figure 1 | Figure 1 → A | Logo |
    | Adjacent images | Image A · Image B · Figure 1 | Figure 1 → A, B (composite) | None |
    | Image, text, caption, image | Image A · Text · Figure 1 · Image B | Figure 1 → A | B |
    | Image, caption, image | Image A · Figure 1 · Image B | Figure 1 → A | B |
    | Media names swapped | Logo · Text · Image A · Figure 1 · Image B · Figure 2, then swap the two parts' filenames | Figure 1 → A, Figure 2 → B (same for the copy) | Logo |
    | Captions above images (rule 2 exception) | Figure 1 · Image A · Figure 2 · Image B | Figure 1 → A, Figure 2 → B | None |
    | Image after caption text, next caption empty (rule 5) | Image A · [Figure 1 text · Image B] · Figure 2 | Figure 1 → A, Figure 2 → B | None |
    | Image after caption text, next caption owns an image (rule 5 leaves it) | [Figure 1 text · Image A] · Figure 2 · Image B | Figure 1 → A, Figure 2 → B | None |
    | Image after caption text, no next caption (no destination under rule 5) | Image A · [Figure 1 text · Image B] | Figure 1 → A, B | None |
    | Image after caption text is the caption's only image (rule 5 leaves it) | [Figure 1 text · Image A] · Figure 2 | Figure 1 → A (Figure 2 has no image) | None |
    | Image after caption text, body text before the next caption (rule 5 leaves it) | Image A · [Figure 1 text · Image B] · Text · Figure 2 | Figure 1 → A, B | None |

    `[…]` denotes a single paragraph with an image after the caption text.

### Meeting-Minute Decisions and Dispositions by Target

| File | Role |
|---|---|
| [agenda_number.py](../../../../../../../../scripts/tsg/RAN/formal/common/agenda_number.py) | Read agenda numbers from tables of contents, headings, and paragraphs. |
| [agenda_retention.py](../../../../../../../../scripts/tsg/RAN/formal/common/agenda_retention.py) | Preserve canonical Phase-1 agenda items during Phase-2 reconciliation. Abort the transaction if the canonical generation changes in the meantime. |
| [agenda_source_supplements.py](../../../../../../../../scripts/tsg/RAN/formal/common/agenda_source_supplements.py) | Use source tables of contents and headings to supplement Phase-1 references for agenda items found in minutes but absent from the TDoc listing. |
| [report_decision_identity.py](../../../../../../../../scripts/tsg/RAN/formal/common/report_decision_identity.py) | Preserve Resolution and disposition IDs for the same decision event while correcting its agenda placement. |
| [role_agenda_evidence.py](../../../../../../../../scripts/tsg/RAN/formal/common/role_agenda_evidence.py) | Serialize source positions from minutes and report agenda placement as EvidenceAssertion and EvidenceFragment. |
| [decision_marks.py](../../../../../../../../scripts/tsg/RAN/formal/common/decision_marks.py) | Read decision markers and body boundaries in meeting minutes. |
| [decision_boxes.py](../../../../../../../../scripts/tsg/RAN/formal/common/decision_boxes.py) | Read decision markers inside table boxes. |
| [decision_disposition.py](../../../../../../../../scripts/tsg/RAN/formal/common/decision_disposition.py) | Build and verify meeting dispositions by target and their source evidence. |
| [document_decision_source.py](../../../../../../../../scripts/tsg/RAN/formal/common/document_decision_source.py) | Read explicit disposition events written in individual document entries. |
| [document_decision_storage.py](../../../../../../../../scripts/tsg/RAN/formal/common/document_decision_storage.py) | Verify document disposition event identifiers and source evidence, then serialize and load them. |
| [tsg_cr_decision.py](../../../../../../../../scripts/tsg/RAN/formal/common/tsg_cr_decision.py) | Read the disposition of each CR from the TSG RAN TDoc listing. |

### TDoc Identity and Source Supplements

| File | Role |
|---|---|
| [contact_scope.py](../../../../../../../../scripts/tsg/RAN/formal/common/contact_scope.py) | Align the scope of TDocs and Contact references exported in Phase-1. |
| [phase1_count_contract.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase1_count_contract.py) | Derive expected Phase-1 counts and identities from selected meeting sources and save them with input hashes. |
| [tdoc_copy_owner.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_copy_owner.py) | Distinguish TDoc numbers and ownership when files have identical bytes. |
| [tdoc_reference_fields.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_reference_fields.py) | Read explicit predecessor identities from liaison fields. |
| [tdoc_document_supplements.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_document_supplements.py) | Validate supplemental document identities against source material. |
| [tdoc_source_supplements.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_source_supplements.py) | Read and validate the supplemental list of documents identified in sources but absent from the XLSX. |
| [tdoc_source_identity_corrections.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_source_identity_corrections.py) | Read and apply separately verified corrections to CR identities. |
| [tdoc_source_metadata.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_source_metadata.py) | Project the resolved identities of CR source material into document metadata. |
| [tdoc_body_source_metadata.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_body_source_metadata.py) | Distinguish registration metadata from the actual cover, verify source bytes and identity evidence, and project them into each retrieval view. |
| [tdoc_revision_evidence.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_revision_evidence.py) | Distinguish registered revision claims in the XLSX from reviewed direct predecessor links and connect them to source evidence, RDF, and validation before loading. |
| [tdoc_native_cr_sources.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_native_cr_sources.py) | Validate CR sources outside the original CR pack population as full-text inputs against XML, covers, source ZIPs, and exact minute rows. |
| [tdoc_source_classification.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_source_classification.py) | Validate and apply source-backed classifications for selected CR documents. |
| [tdoc_classification_views.py](../../../../../../../../scripts/tsg/RAN/formal/common/tdoc_classification_views.py) | Connect verified CR sources and identity corrections with explicit body recovery to Phases 4 and 8. |
| [reconcile_tdoc_classified_views.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_tdoc_classified_views.py) | Verify source and contract SHAs and current text and vectors, then add only missing CR bodies to canonical and locally embedded search outputs. |
| [reconcile_tdoc_source_extensions.py](../../../../../../../../scripts/tsg/RAN/formal/common/reconcile_tdoc_source_extensions.py) | Reparse reasons, change summaries, and consequences if a CR is not approved, and project the same values into Phase-4 JSON-LD and the KG. |

The classification, metadata, and body reconciliation CLIs accept `--targets-file`
to select an incremental scope from a repository JSON array of TDoc numbers.
They verify the complete input list's SHA and the selected documents' source SHAs.
The default processes the complete source list for selected meetings. Document
classification, CR identity, and report disposition are applied separately on
their respective evidence.

`tdoc_native_cr_sources.json` is a separate list for recovering document bodies.
Each row preserves the identity on the actual cover and body, the assigned CR form,
the official ZIP member, and the exact Annex row's SHA, position, and excerpt.
`reconcile_tdoc_source_metadata.py` creates missing Phase-4 records.
`reconcile_tdoc_source_extensions.py` projects reasons, summaries, and consequences
of nonapproval into JSON-LD and the KG. First run
`reconcile_tdoc_classified_views.py` in its default mode to record the actual chunks,
local encoder, and plan for new points. Then pass `--apply` with the same verification
record to add missing bodies while retaining existing text, IDs, and vectors.
Evidence status in this process is separate from document approval. Preserve ambiguous
or unstated revision letters together with their source and status.

### CR Inputs, Forms, and Change Text

| File | Role |
|---|---|
| [cr_inputs.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_inputs.py) | Collect CR parser inputs from Phase-0 output slots. |
| [cr_other_wg.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_other_wg.py) | Identify CRs filed under another WG as inputs for the issuing WG. |
| [cr_identity.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_identity.py) | Read the specification, CR, and TDoc identities from Phase-4 records. |
| [cr_number_sheet.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_number_sheet.py) | Align CR numbers using TSG CR sheets and Phase-4 records. |
| [cr_form.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_form.py) | Read specification numbers and CR cover fields from filenames and forms. |
| [cr_form_slot.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_form_slot.py) | Read the CR form's reason, summary, nonapproval consequences, and affected clauses. |
| [cr_cover_cell.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_cover_cell.py) | Extract change text continued inside cells of the CR cover table. |
| [cr_clause.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_clause.py) | Read affected-clause numbers and candidates from Clauses affected. |
| [cr_revision_marks.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_revision_marks.py) | Identify changed spans of the CR body using tracked changes. |
| [cr_del_state.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_del_state.py) | Handle deletion states and source-span evidence in the CR change body. |
| [cr_attachments.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_attachments.py) | Distinguish CR text, attachments, and continued text in CR packs. |
| [cr_backfill_form.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_backfill_form.py) | Fill backfill node titles and references from CR form values. |
| [cr_word_title.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_word_title.py) | Read CR titles and work items against original Word field display. |
| [cr_text_encoding.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_text_encoding.py) | Handle known character encoding variations in copies of CR paragraphs. |
| [cr_unopenable.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_unopenable.py) | Match file hashes to the verified list of documents that cannot be opened. |
| [cr_split_pieces.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_split_pieces.py) | Join small CR chunks by their source spans. |

### CR Search Integration and Scoring

| File | Role |
|---|---|
| [cr_search_adapter.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_search_adapter.py) | Connect shared CR retrieval to existing callers and score provenance. |
| [cr_search_policy.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_search_policy.py) | Resolve the source population and linear rank fusion policy. |
| [cr_search_legacy.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_search_legacy.py) | Provide the original retrieval route for filters outside the lexical cache scope. |
| [cr_tdoc_ranking.py](../../../../../../../../scripts/tsg/RAN/formal/common/cr_tdoc_ranking.py) | Aggregate chunk results into a TDoc ranking and compare it with CQ reference answers. |

<a id="cr-search-contract"></a>

#### Shared CR Search Contract

The Phase-8 validators for all five WGs use this contract in `SearchClient.search`
and `criteria_gold`. See each WG's validation guide for measurements, failures,
and run outputs. This section describes the implementation and operating conditions
for rank fusion. Assess search quality with the WG's actual CQ results.

> Direct `SearchClient.search` keeps the original chunk-level `top_k` return contract and may return several chunks for one TDoc. Normal mode retains the original dense chunk ranking. Rerank mode retains the original candidate scope and `rerank_only` cross-encoder (CE) chunk ranking. Output fields and score rounding stay the same. `criteria_gold` uses a separate TDoc search API to evaluate the shared fused ranking of distinct TDocs. Both APIs pass the query and filters unchanged and identify their retrieval unit.
>
> Criteria TDoc search computes a BM25F lexical ranking over titles and cover summaries of all source documents that match the filter. Title weight is 16 and cover summary weight is 1. Break ties in BM25F rank using the best actual initial dense candidate score and then TDoc ID. Q is the size of the union of `termScores` keys in the full filtered population. M is the size of the union of `titleTf` and `headerTf` keys in the same population. The neural rank weight shared by a query is `0.5 × (Q − M)` when M is positive and 1 when M is zero. The RRF constant is 60. Normal mode fuses the rank of each document's best actual cosine among the initial candidates. Rerank mode uses the stable ranking by each document's best actual CE score across those candidate chunks.
>
> CE for direct retrieval and cache-supported criteria TDoc filters preserves native document selection order, the first 2,000 characters of selected text, a maximum length of 512, and fp32. Each client's private predict proxy explicitly uses batch 8. The original native predict call specified no batch argument, so its default is not a separate measurement. Keep the scope of bitwise comparison of explicit batch 1 diagnostic scalars and batch 8 distinct. Link operating results to the native CQ outputs actually produced with batch 8.
>
> The output `score` is the actual CE score in rerank mode or actual cosine in normal mode. Criteria fusion scores live separately in `rank_score` and `rank_score_kind`. If a selected TDoc is absent from the first candidate set, retrieve its actual Qdrant chunks under the full filter plus TDoc condition and get the raw score for display. This leaves the selected document order and original fusion inputs unchanged. Direct search adds `score_kind` and route tracing to the original chunk output.
>
> For supported filters, both APIs look for lexical evidence in titles and cover summaries of all eligible sources, and in the body, original cover, and metadata of the same actual chunk meeting every filter. If there is no evidence, return an empty result before embedding, Qdrant lookup, or CE, and record the query, filters, and cache generation. Direct chunk retrieval also tracks the number of eligible and matching documents. Explicitly build the read-only cache with the source SHA and reuse it for the client's lifetime. For metadata filters outside the supported scope, each API uses its original native filtered retrieval and traces the decision with `search_policy`, `fallback_reason`, and `unsupported_filter_fields`. Direct chunk retrieval on that path also uses private batch 8 for CE. The native call for the criteria TDoc compatibility path stays unchanged.

<a id="cr-cache-first-build"></a>

#### Prepare the CR Search Cache on a Personal PC

Phase-8 search uses local CR chunks and a lexical cache of the same generation.
Collect and parse the selected CRs and load them into Qdrant first. Then use the
commands below to build the cache and its registration file (`source_manifest.json`).
This is a separate CLI step. Bootstrap and search calls do not create the cache.

This is a RAN1 example in WSL2. `--collection` and `cr_source` must match
`collection_name` and `chunks_path` in the search client. Change both for a different
WG. Run from the repository root with `$PY` set to the absolute interpreter path
prepared in the installation guide.

```bash
export SPECTRA_CR_SEARCH_CACHE="$HOME/.cache/spectra/cr_search/ran1-first"
cr_source="vectordb/parsed/cr/RAN1/ran1_cr_chunks.json"
cr_builder="scripts/tsg/RAN/formal/common/cr_hybrid_search.py"
cr_source_sha=$(sha256sum "$cr_source" | cut -d ' ' -f 1)
cr_code_sha=$(sha256sum "$cr_builder" | cut -d ' ' -f 1)
"$PY" -B "$cr_builder" \
  --build-mode local-small \
  --collection ran1_cr_chunks \
  --source "$cr_source" --source-sha256 "$cr_source_sha" \
  --expected-code-sha256 "$cr_code_sha" \
  --cache-root "$SPECTRA_CR_SEARCH_CACHE" \
  --write-source-manifest "$SPECTRA_CR_SEARCH_CACHE/source_manifest.json" \
  --receipt "$SPECTRA_CR_SEARCH_CACHE/first-build.json"
```

`local-small` is for a small build with a source file at most 32 MiB and no more
than 10,000 chunks. It publishes only a validated cache for the complete input.
Crossing a limit records a build failure and leaves partial caches unpublished.
The SQLite page cache is set to 16 MiB, independent of overall process memory
including Python. For a small test, narrow the collection scope first and use the
same scope for Qdrant and the parsed file.

The default `bounded-unit` mode retains the large-build requirements. Pass the
exact user systemd service name with `--unit`. It checks that the service has
Nice=19, MemoryMax at most 12 GiB, and at least 20 GiB available RAM.
`local-small` does not require a systemd service.

The registration file records the collection name and source file SHA256. Search
reads `source_manifest.json` from `SPECTRA_CR_SEARCH_CACHE` or uses a different file
if the configuration supplies `search_manifest_path`. To use multiple collections,
build each cache and list each collection and its exact `sourceSha256` in
`collections`. `--write-source-manifest` only creates a new file, preserving
existing files. The `--receipt` run record contains the paths and SHAs of the cache
and new registration file.

After adding a meeting or changing parsed output, update Qdrant from the same
outputs and rebuild the cache using the new source SHA. Use new names for the cache
root and run record to keep the previous generation while switching. A changed
builder also needs a cache tied to the new code SHA. Use the new
`SPECTRA_CR_SEARCH_CACHE` value in the shell that runs search. If only the embedding
model changes and the parsed file and cache code stay the same, reuse the lexical
cache and switch Qdrant's model separately.

### TS Structure and TR Source Evidence

| File | Role |
|---|---|
| [ts_section_number.py](../../../../../../../../scripts/tsg/RAN/formal/common/ts_section_number.py) | Read clause numbers and structure from TS headings. |
| [ts_citation.py](../../../../../../../../scripts/tsg/RAN/formal/common/ts_citation.py) | Resolve citations in TS text into target documents and clauses. |
| [ts_source_bindings.py](../../../../../../../../scripts/tsg/RAN/formal/common/ts_source_bindings.py) | Detect source reviews bound to the current version before replacing a Section and prevent automatic rebinding. |
| [ts_structure_reconcile.py](../../../../../../../../scripts/tsg/RAN/formal/common/ts_structure_reconcile.py) | Reconcile KG structure owned by Phase-3 with inputs and provide a CLI for filling missing clauses. |
| [tr_impact_evidence.py](../../../../../../../../scripts/tsg/RAN/formal/common/tr_impact_evidence.py) | Verify that TR impact claims match their source assessments, excerpts, and hashes. |
| [tr_source_identity.py](../../../../../../../../scripts/tsg/RAN/formal/common/tr_source_identity.py) | Interpret recorded source identity corrections for TRs. |
| [tr_bibliographic_references.py](../../../../../../../../scripts/tsg/RAN/formal/common/tr_bibliographic_references.py) | Read TR IDs actually cited in references separately from TR mentions in contribution titles. |

<a id="ts-version-selection"></a>
#### TS Edition Selection and Version

The five Phase-3 WG parsers take the release from the spec-release directory and
set `specVersion` by applying `cover_version()` to the document selected by
`_find_doc()` in [ts_cover_metadata.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py). The three
numeric components of `3GPP TS NN.NNN V x.y.z` are kept as read, or `unknown` if the
version cannot be read.

`_find_doc()` uses `release_docx()` from
[ts_release_slots.py](../../../../../../../../scripts/tsg/RAN/formal/common/phase-0/ts_release_slots.py) to look at original and derived
DOCX slots. It chooses the `_cover` document, then the last single-body document
with no underscore, then the first split document. Without DOCX it returns the
original DOC, in which case DOCX cover parsing supplies no value. Body part
selection follows the [TS Body Selection Contract](../../../../../../tsg/build/standards/extraction_policy.md#ts-body-parts).

The same tool's separate `verify_wg()` check compares the directory release with
`(Release N)` on the cover and the major version. This check and the parser's
version assignment are separate. The parser does not substitute a filename-derived
version for `specVersion`. Each WG's design spec describes the input scope,
unreadable-cover checks, and historical observations.

### Shared Input, Execution, and Validation

| File | Role |
|---|---|
| [json_stream.py](../../../../../../../../scripts/tsg/RAN/formal/common/json_stream.py) | Stream entries from top-level arrays in large JSON files. |
| [pool_run.py](../../../../../../../../scripts/tsg/RAN/formal/common/pool_run.py) | Process items in a worker pool and handle worker failures. |
| [meeting_slot.py](../../../../../../../../scripts/tsg/RAN/formal/common/meeting_slot.py) | Initialize table, figure, and chart extraction slots for each meeting. |
| [section_index_guard.py](../../../../../../../../scripts/tsg/RAN/formal/common/section_index_guard.py) | Compare the clause indexes read by Phases 4 and 5 with Phase-3 parser counts. |
| [cq_anchor_guard.py](../../../../../../../../scripts/tsg/RAN/formal/common/cq_anchor_guard.py) | Check fixed IDs, schema and specification identities, and document roles used by formal CQs. |

## Regression Tests

This table identifies what each file verifies. See the individual source for
its entry point and fixtures.

| File | Contract tested |
|---|---|
| [test_audit_safety_contracts.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_audit_safety_contracts.py) | Conversion, deletion, and citation handling |
| [test_backfill_prune_preimage.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_backfill_prune_preimage.py) | Match between the saved pre-change copy and node and relationship state just before deletion |
| [test_cq_anchor_literals.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_cq_anchor_literals.py) | Fixed string literals and query parameters in CQs |
| [test_cq_document_roles.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_cq_document_roles.py) | Source roles of Summary documents and Resolution decisions |
| [test_cr_search_local_cache.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_cr_search_local_cache.py) | Small-cache input limits, complete publication, registration file preservation, and first use by the actual retrieval adapter |
| [test_attachment_accounting.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_attachment_accounting.py) | Shared relationship accounting and distinct states in WG loaders |
| [test_decision_disposition.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_decision_disposition.py) | Agreement of target, revision, and modality in disposition records |
| [test_decision_mark_confirmation.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_decision_mark_confirmation.py) | Separation of negative or conditional confirmations of working assumptions from explicit agreement |
| [test_document_decision_source.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_document_decision_source.py) | Document entry boundaries and explicit dispositions |
| [test_document_decision_storage.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_document_decision_storage.py) | Document disposition identity and conflicting sources |
| [test_docx_figures_caption_pairing.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py) | Pairing of figures and captions |
| [test_embedding_cardinality.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_embedding_cardinality.py) | Match between number of embeddings and replacement targets |
| [test_input_contracts.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_input_contracts.py) | Damaged inputs, split chunks, strings, and propagation of failure status |
| [test_json_stream_boundary.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_json_stream_boundary.py) | Duplicate keys, truncated input, and streaming JSON |
| [test_load_failure_contract.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_load_failure_contract.py) | Phase-1 batch failures and empty source references |
| [test_metadata_input_binding.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_metadata_input_binding.py) | SHA comparison of parsed inputs and pre-change copies in metadata projection, and rejection of concurrent edits |
| [test_normalization_gate_contract.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_normalization_gate_contract.py) | Match between email threads and normalization reports |
| [test_pptx_repair_vectors.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_pptx_repair_vectors.py) | Count, dimensions, finiteness, and normalization of embeddings when correcting slide search text |
| [test_recovered_ts_sections.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_recovered_ts_sections.py) | TS heading recovery and differences in source ownership |
| [test_residual_generation_contracts.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_residual_generation_contracts.py) | Source preservation and CQ contract after generation or serialization failure |
| [test_review_label_contract.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_review_label_contract.py) | Distinction among review labels, filters, and retrieval quality decisions |
| [test_semantic_validation_contracts.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_semantic_validation_contracts.py) | Comparison between validation scope and stored data |
| [test_target_routing.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_target_routing.py) | Target selection for migrations, automatic collection, and WG handling |
| [test_tdoc_source_supplements.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tdoc_source_supplements.py) | Identity, revision, and provenance of supplemental documents |
| [test_tr_cq_semantics.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tr_cq_semantics.py) | Explicit claims in TR sources and scope of causal queries |
| [test_tr_impact_evidence.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tr_impact_evidence.py) | TRImpact sources, excerpts, assessments, and claim promotion |
| [test_tr_identity_readback.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tr_identity_readback.py) | Preservation of all points, unknown fields, and vectors after correcting TR identity metadata |
| [test_tr_evidence_snapshot.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tr_evidence_snapshot.py) | Match among TR excerpts, the manifest, and bytes read, along with replacement of evidence links |
| [test_supplement_artifact_snapshot.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_supplement_artifact_snapshot.py) | Streamed additions to CR chunks, bytes used for recovery, and preservation of concurrent edits |
| [test_tsg_ran_search_gate.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tsg_ran_search_gate.py) | TSG_RAN retrieval verdict and bootstrap exit status |
| [test_validation_gate_exit.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_validation_gate_exit.py) | Validation report verdict and CLI exit status |
| [test_agenda_source_supplements.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_agenda_source_supplements.py) | Agenda supplements from selected sources and tables of contents, with rejection of ambiguous titles and different parents |
| [test_docx_search_fragments.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_docx_search_fragments.py) | Original characters, scripts, and equations in recovered spans, and rejection of ambiguous matches |
| [test_docx_search_styles.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_docx_search_styles.py) | Style inheritance, direct baseline settings, symbol fonts, and rejection of cycles in used styles |
| [test_docx_search_text.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_docx_search_text.py) | Preservation of characters, spaces, scripts, and tracked-change roles in Word search text |
| [test_ran1_role_agenda_contract.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ran1_role_agenda_contract.py) | Agenda identity per table-of-contents parent, registration and report placement of shared TDocs, and preservation of decision IDs |
| [test_ran1_role_evidence_loader.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ran1_role_evidence_loader.py) | Actual source excerpts, generation, endpoint, and pending evidence, with validation before loading |
| [test_ran2_annex_identity_corrections.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ran2_annex_identity_corrections.py) | Individual checks of original cover, exact Annex row, document ID, and revision |
| [test_tdoc_native_cr_sources.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tdoc_native_cr_sources.py) | CR body ownership, original cover, Annex row, and source SHA checks |
| [test_tdoc_revision_evidence.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tdoc_revision_evidence.py) | Separation of direct predecessors from registered claims, branches, contradictions, and preserved evidence |
| [test_tr_bibliographic_references.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tr_bibliographic_references.py) | Distinction among direct TR citations in references, contribution titles, and corpus boundaries |
| [test_tr_source_review.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tr_source_review.py) | Source generations, failed-write recovery, and preservation of external changes when replacing multiple WG assessments |
| [test_ts_caption_coherence.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ts_caption_coherence.py) | Comparison of source clause, version, and sparse IDs for captions, with rejection of body differences |
| [test_ts_hierarchy_repair.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ts_hierarchy_repair.py) | Allowed changes to parents, depth, and inverse links, with preservation of external properties and relationships |
| [test_ts_repair_plan_binding.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ts_repair_plan_binding.py) | Match between parsed TS repair and context split plans and recorded SHAs during concurrent editing |
| [test_ts_search_presentation.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ts_search_presentation.py) | Source characters, repeated headers, and chunk boundaries in search text, with rejection of ambiguous renderings |
| [test_ts_search_renderer.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ts_search_renderer.py) | Script roles, equations, clause identity, and parallel style isolation in the five WGs' actual parsers |
| [test_ts_source_context_publication.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ts_source_context_publication.py) | Split child ID collisions, intra-clause order, full parent match, and retention of neighboring fields |
| [test_ts_source_context_split.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_ts_source_context_split.py) | Split context from source rows, cells, headers, conditions, and notes, with rejection of ambiguous evidence |
| [test_tsg_cr_decision_rows.py](../../../../../../../../scripts/tsg/RAN/formal/common/test_tsg_cr_decision_rows.py) | Match between the chosen disposition and CR ID when a CR sheet has duplicate rows |

## Subtools by Phase

| Folder | Role and guide |
|---|---|
| [phase-0/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-0) | CR, TS, and TR collection and conversion, release slots, and collection regression tests. See the [Shared Collection Guide](../../../../../../tsg/build/phase-0/README.md). |
| [phase-1/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-1) | Shared normalization of date columns and submitter roles |
| [phase-2/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-2) | Shared Word equation conversion |
| [phase-3/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-3) | TS body processing with WG-specific heading and caption policies |
| [phase-4/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-4) | CR clause lookup by version and regression tests for form boundaries |
| [phase-6/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-6) | Regression tests for document selection, package handling, and TDoc copy ownership |
| [phase-7/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-7) | Generators, runners, and regression tests for ASN.1, IE description, and Capability auxiliary collections and P1.2 splits. See the operating contract below. |
| [phase-8/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-8) | Direct CR counts and regression tests |
| [phase-10/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-10) | Shared minutes recognition and WG entry point generation, with regression tests for collection, duplicate folders, and state resumption |
| [phase-11/](../../../../../../../../scripts/tsg/RAN/formal/common/phase-11) | Shared incremental collection, state, and some loading, with regression tests for embedding spaces, run-state paths, and TS scope recovery |

### Phase-0 CR Download Lists and File Checks

`phase-0/cr_download_lists.py` uses `list --wg RAN2` to verify TSG TDoc URLs in the
CR list. Use `verify --wg RAN2` to check for release files and aria2 control files.
Each WG's `02_generate_download_list.py` and `04_verify_downloads.py` use the same
implementation. It reuses successful lookups within one run while keeping download
paths separate by release. The existing `03_download_with_aria2c.py` checks archive
format and CRC. See the [Shared CR Guide](../../../../../../tsg/build/phase-0/step_2_change_requests.md)
for collection and failure behavior, and `phase-0/test_cr_download_lists.py`
for synthetic regressions.

### Phase-7 Auxiliary Collections

| Phase | Final scripts |
|---|---|
| P1.1 | `apply_p1_to_wg.py` + `p1_1b_extract_ie_descriptions.py` + `p1_1c_extract_capability_rows.py` |
| P1.2 and P2 | `scripts/common/common/chunker.py` (`split_giant_section_v2` and `enforce_hard_max`) |
| Phase-7 auxiliaries | `run_phase7_auxiliary.py` (grouped P7-V13/14/15 normalization. Select at most one of `--asn1-only`, `--descriptions-only`, and `--capabilities-only`.) |

Pass `--wg` to `apply_p1_to_wg.py`. It applies changes by default. Add `--dry-run`
to preview only, or `--skip-p12`, `--skip-p11`, or `--skip-reindex` to skip
individual operations. A P1.2 split size validation failure stops the run before
backup or overwrite begins. P1.2 reindexing and IE description loading use
`sync_collection()` to prepare embeddings for changed and new text before writing
points. For unchanged text, only the payload changes. The default preserves
points outside the input list. The selected-specification P1.2 replacement removes
only points absent from that specification's inputs. Use `prune=True` in a
separate call with the full input to synchronize deletions. This path uses the
retry function and call wait limits in `apply_p1_to_wg.py`. Changes completed
before a DB write failure remain.

For Capability, `p1_1c_extract_capability_rows.py` checks the source table row
manifest and `native_chunks()`, then invokes `reconcile_capability_source_rows.py`.
This dedicated path checks the collection against source rows and allows deletion
of only the initial points selected in advance. It verifies the complete result
after writing. On error, it attempts to restore pre-write versions of the points
and outputs changed by that run. If recovery also fails, use the saved recovery
material and state records to investigate.

Both paths stop before writing points if the number of input texts and returned
vectors differ. See each tool's contract for concurrent writers and forced
termination.

`reconcile_ie_description_math.py` is a maintenance tool to recover equations in
previously loaded IE descriptions. For new builds, use the current auxiliary
collection generators. `test_embedding_preflight.py`,
`test_ie_description_semantics.py`, `test_p12_validation.py`, and
`test_phase7_exclusive_selection.py` cover embedding prerequisites, extraction
semantics, checks before writing, and auxiliary step selection.

Use the following tools to reconcile TS text presentation and version scope.

| File | Contract |
|---|---|
| `ts_search_renderer.py` | Preserves scripts inherited from DOCX styles and complete equations in search text. Each document has an isolated style context. |
| `ts_caption_coherence.py` | Compares headings of main-collection and P1.2 chunks sharing the same source version and existing body with exact source candidates. |
| `phase-7/reconcile_ts_search_presentation.py` | Corrects selected text in the same source group using canonical before and after copies, source and code SHAs, resumable local embedding, and complete verification after writing. |
| `phase-7/reconcile_ts_source_scopes.py` | Reconciles clause boundaries merged across source groups whose actual scripts and caption versions differ, using explicit versions, IDs, and canonical publication order. |
| `ts_source_context_split.py` | Annotates child chunks of long tables with actual row and column headers, conditions, notes, and source coordinates. |
| `ts_source_context_publication.py` | Checks the full text and SHA of the reviewed source clause and selects context preservation before normal splitting. Full regeneration follows the new-generation and foreign-key reconciliation contract. |
| `phase-7/reconcile_ts_source_context_split.py` | Applies splits with verified source coordinates, using a full pre-change copy, journal, readback, and recovery of its own changes. |
| `phase-7/reconcile_ts_chunk_metadata.py` | Reconciles actual tokenizer counts plus payload and canonical metadata for the reviewed clause hierarchy while preserving text, IDs, and vectors. |

Use `rebind_procedure_presentations.py` from the
[Source Review Binding Tools](../../../../common/ontology/README.md) to update
Procedure citations and SHAs after text corrections. Splitting a source group by
version takes a separate source review, distinct from existing decisions on sources
whose presentation alone changed.

Run these commands from the repository root using the `$PY` defined in the
installation guide.

```bash
"$PY" -B scripts/tsg/RAN/formal/common/phase-7/apply_p1_to_wg.py --wg RAN2 --dry-run
"$PY" -B scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py --wg RAN2
```

See the [TSG Scripts Guide](../../../README.md) for the wider organization and the
[Directory Layout Guide](../../../../../../common/standards/directory_structure_guide.md)
for file placement conventions.
