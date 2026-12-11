# RAN2 Phase 6 — Search TDoc text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-6/README.md)

This phase parses RAN2 meeting contributions (TDocs) and loads them into `ran2_tdoc_chunks`. Text search uses company, meeting, release, and agenda information from the Phase 1 KG. Each PC builds the original documents and database for its selected scope. Check your own parse, load, and validation outputs for current status.

## Steps and inputs

| Step | Operation | Guide |
|---|---|---|
| Step 1 | Parse DOCX and DOCM text, extract tables, figures, and equations, and create chunks | [Parsing](step1_parsing.md) |
| Step 2 | Add KG metadata, embed locally, and load Qdrant | [Loading](step2_loading.md) |
| Step 3 | Check originals, text, search results, filters, and KG links | [Validation](step3_validation.md) |

Choose documents under `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/<meeting>/Docs/<TDoc number>/`. Complete Phase 1 KG loading for those documents first. If KG links or required metadata are missing, inspect parsing errors and address the earlier stages as needed.

Use RAN2 script paths for these RAN2 entry points. The shared endpoint check validates the Neo4j address. It refuses an environment variable pointing at a registered port for a different WG before connecting. If supplying a custom address, verify the WG served by that database.

## Start by checking one document

Start with the resource check and small smoke test in the [installation guide](../../../../../common/process/internal_install_guide.md). For one real TDoc, follow the [selective execution in Step 1](step1_parsing.md#parse-and-enrich-one-tdoc). `--tdoc` selects the document number and `--meetings` selects the original meeting directory. Subsequent enrichment uses the parsed meeting ID in `--meeting`.

Complete parsing and enrichment scripts 03–07 before Step 2. Parser selection does not automatically narrow the loader's overall scope. Check the smoke test worktree and load scope before writing. Use `--recreate` when a collection replacement and its backup have been planned.

## How RAN2 documents are read

- Large documents such as Running CRs with more than 10,000 paragraphs use direct XML parsing. Start with one worker and check memory.
- A cover sheet bundled with a specification draft is handled through body selection. Nested ZIP directories, DOC and DOCX copies, and duplicate documents from the same meeting use shared selection rules.
- The parser records exclusions for folders with numbers assigned by a different WG. It retains valid attachment suffixes as distinct identifiers.
- Compare `bis` and electronic meeting spelling in original directories with parsed meeting IDs. Step 1 has examples.

See the [shared processing contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures) for body selection and preservation of tables, figures, and equations.

## Outputs and completion checks

Per-document outputs are under `vectordb/parsed/tdocs/RAN2/<meetingId>/<tdocNumber>/`. Check `chunks.json`, `figures/index.json`, `tables/index.json`, and `equations.json` against the original. The [component guide](../../../../../common/process/internal_components.md#document-assets) describes what each asset captures and how to open the necessary original.

Validation checks required fields and files, search CQs, metadata filters, and KG links separately. An empty check set or `UNVERIFIED` does not show completion. Use CQs and run records for your own inputs and editions instead of historical counts from another PC.

TDoc chunk document types are separate from TS body classifications `RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`. Prepare source evidence for Features with the [review input guide](../../../../../reference/ontology/config/README.md).

## Related documents

- [Design background](design-spec/tdoc_vectordb_specs(Tdoc).md)
- [Add a new meeting](../phase-10/README.md)
- [Check source elements](../../../../../common/process/internal_user_manual.md#source-assets)
- [Update and re-embed](../../../../../common/process/internal_update_guide.md)
