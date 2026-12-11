# Choose the scope for data collection

**English** · [한국어](../../../../tsg/build/standards/data_collection_scope.md)

Set the source types, specifications and Releases, or meetings and date range you need for your first question or work result. Set a resource budget too. A WG is an area of interest, distinct from the actual download list. Begin with what you can do using existing materials. If you need more, first consider the smallest supported work build. Record the selected scope and the files actually processed, then verify the KG, vector database, and retrieval for that scope.

With `--build-mode full`, meeting filters apply to meeting documents, TDocs, and their derived outputs. For TS, TR, CR, and email, the build processes all materials of those types for the selected WGs.

`--build-mode bounded` downloads, parses, loads, and validates selected TS/TR, TDocs, final meeting reports, CRs, and emails for RAN1–RAN5. It records both the selection criteria and the actual file hashes. For TS/TR, explicitly list each WG with `--scope` and select a document with `--document WG:KIND:SPEC:Release`. You can combine TS and TR documents from multiple WGs, with one Release per WG, source type, and specification. When all selections use one type and Release, use the existing `--data-kind TS` or `--data-kind TR` with `--spec WG:NUMBER` and `--release N`. `--document` is a separate selection method from `--spec` and `--release`. A selected TR build uses verified originals to populate document-level KG information, including title and Release, and a full-text VDB. Text chunks include the clause text, table cells, captions, and linear equation text handled by the existing parser. Check the contents of figures against the original images. Impact, WorkItem, and decision assessments follow the separate evidence and approval requirements of the full-build path.

For meeting TDocs, run a separate build with `--data-kind tdoc` and a meeting-number range or an exact meeting folder. An ordinary meeting number can also match a bis meeting or an electronic meeting. Check the actual folder names, including `-e`, `_e`, and bis variants, in the preview. Treat referenced originals from other meetings or specifications as a separate collection scope.

For final meeting reports, run a separate build with `--data-kind meetings` and meeting filters. This build covers official listing metadata and decisions from the reports. TDoc full text is a separate selection. Use `--cr-pack WG:Release:OFFICIAL_ZIP_URL` to select CRs and `--mail-message WG:archive_code:msg_id` to select email. The selected-scope checks verify CR documents and text and the standalone email graph and text. To verify changes to TS clauses, cross-document email links, or whole-scope CQs, prepare the required prerequisite inputs. Build TDocs, final reports, CRs, and email in separate environments by source type, with fresh source copies, fresh data locations, and empty databases.

For a new full build, review the actual collection volume and explicitly select `--build-mode full`. The smoke test on fixed meetings, TDocs, and emails is distinct from a bounded work build for a period you choose. If the desired small scope is not supported, consider narrowing it, using existing data, or implementing the missing path. Resume prior runs with their recorded scope and plan additions separately.

Before installing, use `--preview` to check the selected scope and current resources. Use `--plan` with the same selection to prepare the environment and initial inputs. `--min-free-gb`, `--max-new-gb`, and `--min-memory-gb` set headroom and growth limits for the run. The [installation guide](../../../common/process/internal_install_guide.md#52-select-the-data-for-your-work) has scope examples and explains how to prepare a new source copy and separate empty databases.

| Source material | Build path | Update path |
| --- | --- | --- |
| Selected RAN1–RAN5 TS/TR documents | Originals, KG, and VDB in the bounded specification path | Build new specifications or Releases with fresh source and data paths and independent databases |
| Selected RAN1–RAN5 meeting TDocs | Phases 0, 1, and 6 in the bounded meeting path | Use the dedicated meeting append runner in the update guide for a completed TDoc build |
| Selected RAN1–RAN5 final meeting reports | Listing metadata, decision KG, and VDB in the bounded meeting report path | Build additional meetings with fresh source and data paths and independent databases |
| Selected RAN1–RAN5 CR packs | WG- and Release-specific document and body-text KG and VDB in the bounded CR path | Build additional packs with fresh source and data paths and independent databases |
| Selected RAN1–RAN5 email messages | Separate email KG and full-text VDB in the bounded email path | Build additional messages with fresh source and data paths and independent databases |
| RAN1–RAN5 meeting contributions and reports in a full build | Phases 0, 1, 2, and 6 | Add new meetings with Phase 10 |
| TS, CR, and TR in a full build | Source-specific paths in Phases 3–9 | Update versions with Phase 11 |
| Email | Email collection, messages, threads, relationships, and vector retrieval | Update separately from the official meeting path |

Start by verifying a small build with the representative materials in the [installation guide](../../../common/process/internal_install_guide.md). Then select your actual work scope and build it against separate empty databases. Download metrics from the development PC and historical collection exclusions do not establish that a new PC's build is complete.

The [component guide](../../../common/process/internal_components.md) distinguishes the TSG_RAN TR path and supported development scope by WG and source type. For a topic such as CA, choose materials, WGs, and versions with your agent. If you need a new source type, extend collection, parsing, schemas, retrieval, and validation together. Follow the [agent workflow](../../../common/process/internal_agent_workflow.md) and [ontology guide](../../../common/process/internal_ontology_guide.md).

Apply the [extraction policy](extraction_policy.md) and [re-embedding policy](reembedding_policy.md) when extracting text or rebuilding embeddings. When you change the collection scope, update the selections, configuration, documentation, and validation scope together.
