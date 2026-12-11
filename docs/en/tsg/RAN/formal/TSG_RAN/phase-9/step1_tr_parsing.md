# TSG_RAN Phase 9, Step 1: Parse and chunk TRs

**English** · [한국어](../../../../../../tsg/RAN/formal/TSG_RAN/phase-9/step1_tr_parsing.md)

## Purpose

Extract section body text from the ten TR DOCX files and split it into JSON chunks for the vector index. Phase 5 Step 1 works at the document metadata level, while this step processes section text.

## Inputs and outputs

| Item | Path |
|---|---|
| Input | `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` (ten converted DOCX files) |
| Output | `vectordb/parsed/tr/TSG_RAN/{trNumber}/chunks.json` and `parse_summary.json` |
| Script | `scripts/tsg/RAN/formal/TSG_RAN/phase-9/tr-parser/01_parse_tr_chunks.py` |

> Before selecting the main DOCX, exclude cover names matched by `COVER_NAME` in `scripts/tsg/RAN/formal/common/docx_pick.py`. When all candidates are covers, retain them for selection. With both a clean `cl` and a marked `rm` copy in one folder, `docx_pick.prefer_body` excludes the marked copy because its `w:del` elements can expose deleted text as body text. Exclude `RP-` files, which are TSG RAN meeting drafts. The recorded input contained one DOCX per TR directory, so the rules did not alter the selected files.

> Equation Editor 3.0 and MathType may store formulas as OLE objects (`w:object`) rather than OMML. Ordinary text extraction omits these formulas. `docx_text.chunk_text` inserts the linear representation read by `ole_equation` from the native equation (MTEF) stream or preview. Detection checks for an `Equation Native` stream in addition to the `Equation.` ProgID because converted files may have a blank or `Unknown` ProgID (`ole_equation.annotate`). The annotation is applied when opening a document through `docx_text.open_document` or reading parts through `docx_text.zip_part`; otherwise these objects remain `[EQUATION]`. Some MathType formulas exist only as WMF or EMF drawings inside `w:drawing` or `w:pict`. Their bytes can include MathType or Design Science signatures. `ole_equation.annotate_pictures` annotates suitable drawings with the output of `preview_math` just like an equation object. It excludes units containing a text box or OLE object, and standalone chart, canvas, or shape groups. One of the ten recorded TRs had such a picture in a body part, counting deleted runs and text boxes. A signature alone does not establish that an image is a standalone formula. An EMF containing entire pages or document fragments can include the same markers. Examples of composite content include EMF+ drawing text or shapes directly, containing a bitmap, containing another composite EMF, or drawing outer alphanumeric content not represented by the embedded WMF or EMF. `docx_text.equation_image_data` keeps `metafile_text.composite` results as `[FIGURE]`. The selected TR input contained no EMF with those signatures. Unicode outside the basic multilingual plane, such as mathematical 𝑃 (D835 DC43), uses surrogate pairs in EMF `EMR_EXTTEXTOUTW` records. `metafile_text` decodes each UTF-16 record together, and `_pair_dx` combines spacing for each pair. Decoding halves independently can break UTF-8 serialization and split the displayed glyph.

> A paragraph in `HEADING_LEVEL_MAP` still needs actual heading content. `docx_text.not_heading` identifies exceptions. A table caption such as `Table 6.6.5.5.2-1: …` becomes `TH` and a figure caption becomes `TF`; attach them to the corresponding assets. Other paragraphs become `Normal`. The shared rule is `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py`. `_chunk_boxed` reads text boxes from body and table-cell paragraphs. `_put_box` attaches text boxes at headings to the section body, rather than to its title. Cover text boxes before the first heading, such as title, keywords, address, and copyright, are outside any section. Only the covers of 38.805, 38.807, and 38.811 contained text boxes in this partition, and no captions used heading styles, so these rules did not change the recorded chunks. Missing input directories or zero main DOCX files cause exit code 1 while preserving existing output.

## Chunking rules

- Rebuild the section tree from heading numbers and document order. Exclude Container and Void sections without body text.
- Split a section exceeding 10,000 tokens into chunks of about 2,000 tokens with about 100 tokens of overlap (`SPLIT_OVERLAP`). The chunk count can exceed the eligible section count.
- Each chunk includes `chunkId`, `trSectionId` (`{trNumber}-{sectionNumber}`), `trNumber`, `sectionNumber`, `sectionTitle`, `level`, `release`, `status`, `isAnnex`, `sourceFile`, `chunkIndex`, `totalChunks`, `text`, and `tokenCount`.

## Hierarchy and document order

Like the Phase 3 and 7 parsers, this parser uses `scripts/tsg/RAN/formal/common/ts_section_number.py` for number grammar, hierarchy, and order.

- **Parent.** `build_hierarchy` finds the nearest existing numeric ancestor. Heading style is used only for unnumbered sections, such as Introduction, and those without a numeric ancestor.
- **Recover numbers.** Accept an otherwise invalid numbered heading only if the document sequence confirms it is the next section. `HeadingSequence.recover` logs `Recovered section number`.
- **Promote body-style headings.** A paragraph in number-tab-title form becomes a heading only when the sequence supports it. `HeadingSequence.promote` logs `Promoted non-heading paragraph`. In two ambiguous cases it also checks the next numbered paragraph. A single-component number for the chapter after the previous section's chapter requires a child, such as 7.1 following 7. A space-separated number and title requires a child or the next sibling of the number or one of its ancestors, such as 11.3.2 after 11.3.1.7. A child-only rule would miss leaf sections such as 38.104 §11.3.1.7. A number with a trailing period before the tab is a list marker, not a heading. Some RAN5 test procedures in 38.533 and 38.521-1 otherwise satisfy the order and child evidence.
- **Annex headings.** A paragraph with Heading 8 or 9 can use annex header form, such as `Annex A (informative): Change history`, or ordinary annex numbering, such as A.1 followed by a tab and title. Otherwise it does not open a section. A heading ending in `Annex G (normative):` can take an immediately following title paragraph. Exclude that paragraph from the body and log `Annex title from next paragraph`. Do not borrow numbered paragraphs, annex headings, or TH, TF, or TOC styles. Apply exclusion rules such as Change History and References to the recovered title. See `split_annex_heading` and `HeadingSequence.take_annex_title`.
- **Duplicate headings.** Attach following text to the section with the duplicate number, not to the immediately preceding section. This produces the warning `Duplicate section ID`.
- **Excluded sections still determine order.** Definitions, Change History, and References affect numbering even when excluded from chunks.
- **Structural processing.** `parse_tr_for_vectordb` resolves hierarchy and Void status. The main entry point does not run a separate structural pass.

## Recorded parse summary (parse_summary.json)

| Metric | Value |
|---|---|
| TRs processed | 10 |
| Total sections | 616 |
| Excluded (9 Void and 116 Container) | 125 |
| Eligible sections | 491 |
| Large sections | 1 (38.811) |
| **Total chunks** | **506** |
| uniqueChunkIds | 506 (zero duplicates) |

See the parsing results table in the [phase overview](README.md) for the breakdown by TR.

## trSectionId format

Use `{trNumber}-{sectionNumber}`, for example `38.811-4.7`, `38.811-4.2.1`, `38.848-Introduction`, `38.882-A.2` (annex), and `38.893-6.2`. Under prefix matching, `38.811` matches all `38.811-...` sections. `38.811-7` matches descendants such as `38.811-7.1` and `38.811-7.3`. CQ recall uses this convention.
