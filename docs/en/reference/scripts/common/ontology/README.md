# Ontology loading, classification, and audits

**English** · [한국어](../../../../../../scripts/common/ontology/README.md)

This directory provides shared Phase 3 entity-loader functions and tools for source-based classification, catalogs, RDF, and live graph auditing. Use each tool's input contract, scope, and verification records together.

| File | Role and scope |
|---|---|
| `entity_loader_common.py` | Shared extraction, Cypher, connection, and reporting helpers for WG-specific Phase 3 entity loaders. |
| `rdf_mapping.py` | Shared node identity, core datatype, relationship predicate, and graph mappings for runtime validation and RDF export. Reads the current schema; callers handle database connections and outputs. |
| `load_feature_instances_neo4j.py` | Compatibility entry point for the reviewed Feature declarations and shared transactional loader. It uses the same evidence contract as the regular `phase-3/entity-loader/06_load_features.py` entry point. |
| `validate_feature_catalog.py` | First verifies source digests, exact quotations, and semantic assertions in the reference catalog. `--source-only` runs only this part. Qdrant cross-checks use a section prefix. `--strict` fails on consistency problems including disjoint references. |
| `reconcile_instance_contracts.py` | Compares Feature names and revision edges to the canonical records and reconciles Summary document relations, original CR Pack values, and ASN.1 release suffixes. The default is a dry run. `--apply` records previous values and edge properties and rechecks them in a WG-specific transaction. The ASN.1 rule follows TS 38.331 A.3.1.2. For names without suffixes, preserve the prior release. |

For formal RAN classification, section labels, classType audits, and CQ reruns, see the [shared RAN tools](../../tsg/RAN/formal/common/README.md).

The [RAN classifiers](../../tsg/RAN/formal/common/README.md) `classify_sections.py` and `classify_procedures.py` and this directory's `load_feature_instances_neo4j.py` accept either `--dry-run` or `--apply`, not both. The catalog loader connects to Neo4j even on a dry run. Reported load counts in that case are candidates. Consult the canonical definitions and decision queue before changing classification, graphs, pruning, or failure criteria.

`load_entities` replaces the full extracted snapshot for one entity label. It checks positive integer batch sizes and resolves every source section before writing. When counted inserts and links match the input, it commits relationship replacement and stale-item cleanup together. Run-specific temporary markers distinguish runs started in the same second and are removed before commit. `updatedAt` retains second precision. Procedure candidates that were not selected are kept as SourceUnit nodes under the current classification contract. Stale items under other labels are cleaned up.

Use these auditors and the phase-specific CQs to check graph links. For new builds after editing inputs, generation, or loading, and for restoring an existing build, see the [procedure for restoring your own backup](../../../../common/process/internal_backup_guide.md).

Current source semantics and reconciliation tools:

| File | Contract |
|---|---|
| `feature_grounding.py`, `build_feature_grounding.py`, `load_feature_grounding.py`, and `verify_feature_grounding.py` | Check source hashes, exact quotations, and actual entity links, then load and reverify FeatureAssertion instances and evidence. |
| `procedure_evidence.py` and `reconcile_procedure_sources.py` | Distinguish individual procedures from SourceUnits such as messages and ASN.1 modules on the basis of the original. Preserve matched source relationship identity and properties when updating provenance. |
| `rebind_procedure_presentations.py` | Preserve procedure decisions, versions, and words while restoring subscripts and superscripts verified against original character positions. Update exact quotation locations and chunk and set hashes. `--apply` first verifies the complete actual source set and then writes the canonical manifest. |
| `reconcile_resolution_vectors.py` | Reconcile all Resolution vectors against the current source projection and candidate email links with recovery snapshots, generation checks, and readback. |
| `audit_live_semantics.py` | Check core property roles, inherited disjoint classes, functional object and data properties, asymmetric and irreflexive relationships, and actual Spec and Section editions, keys, and structures across RAN1–5 and TSG_RAN. |
| `audit_formal_jsonld.py` | Parse the current formal JSON-LD as RDF to check declared classes, properties, object IRIs, datatypes, and lexical contracts. `--validate-structure` applies core SHACL and RDFS to each WG's full structural input, including the parsed TS input to the RAN4/5 direct loaders. |
| `canonicalize_formal_instances.py` | Regenerate schema-conformant RDF contexts and references. `--contexts-only` retains the existing `@graph` and updates term bindings. Use `--file` to limit selection. `--write` uses a compressed copy, journal, digest recheck, atomic replacement, and readback, and restores on failure. |
| `jsonld_context.py` | Shared core context, reference IRI, and datatype conversion functions for generators, RDF audits, and mappings. `canonical_document` constructs term bindings for serialization. |
| `reconcile_liaison_references.py` | Verifies liaison references from leading document numbers cross-checked against actual spreadsheet cells, document digests, and quotation evidence. Read-only by default. `--apply` reconciles JSON-LD and Neo4j `REPLY_TO` and `REPLY_IN` via original-state capture, transaction, and readback. |
| `reconcile_tdoc_body_source_metadata.py` | Preserves registered metadata and document cover metadata as separate sources, then projects them onto Phase 6 and 8 retrieval artifacts and Qdrant payloads. Set `--wg` and `--out`. `--apply` or `--resume` uses original document and point snapshots, generation checks, and readback. Text, IDs, order, and vectors are preserved. |
| `review_cq_competency.py` | Classifies CQ validation scope with static rules over current questions and the core schema. Writes input and query digests and potentially overlapping categories to `--out`. Query execution and source-based semantic evaluation are separate. |

Use the evidence contract in `scripts/tsg/RAN/formal/common/decision_disposition.py` to assess approval, withdrawal, and partial adoption per target. For TR implementation, discussion, and recommendations use the [TR source evidence contract](../../../../tsg/build/standards/tr_source_evidence_contract.md).

`scripts/tsg/RAN/formal/common/tdoc_source_supplements.py` and `tdoc_source_identity_corrections.py` verify CRs absent from document lists and document identities established by originals. In the same directory, `reconcile_tdoc_source_supplements.py` applies selected Phase 1 document and relationship changes incrementally. `tdoc_supplement_vectors.py --wg RAN5 [--apply]` reuses Phase 6 and 8 parsers to synchronize the search outputs. These tools check source digest, exact cover, whole report entry, and actual endpoint. They preserve recovery copies and verify the applied result. Without `--apply` they record planned changes only. Retain the tools and verification records reused by the normal production workflow, and clean up one-off exploration files.

`tdoc_source_classification.py` determines original document type from evidence such as cover text, document and CR number, and the whole report entry. Type and disposition at a meeting follow separate evidence contracts. `tdoc_document_supplements.py` verifies the actual identities of Word files, official spreadsheets, and presentations. Phase 6 Word parsing applies to Word originals. Converted native workbooks retain the original digest and separate provenance.

## Regression tests

The tests check shared helpers and generator and loader contracts. The operational tools above perform live service queries and data audits.

| File | What it checks |
|---|---|
| `test_audit_formal_jsonld.py`, `test_audit_live_semantics.py`, `test_canonicalize_formal_instances.py`, and `test_jsonld_context.py` | RDF declarations, IRI and datatype rules, inherited disjointness, context normalization, actual loader reference resolution, source preservation, and concurrent-change protection. |
| `test_procedure_evidence.py` and `test_native_word_conversion.py` | Edition-linked Procedure and SourceUnit classification, detection of changed, missing, or duplicated document evidence, and correspondence among recovered Word XML, text, and outputs. |
| `test_rebind_procedure_presentations.py` | Exact quotation, edition, and original body checks to prevent reuse of a decision with changed words, incorrect offsets, or a separate edition split. |
| `test_reconcile_procedure_sources.py` | Preservation of matching Procedure and SourceUnit source relations and update boundaries for targets, relation kinds, and concurrent changes. |
| `test_feature_grounding.py`, `test_load_feature_grounding.py`, and `test_reconcile_instance_contracts.py` | Feature source evidence, actual relationship and RDF identity, validation scope and pre-load safeguards, and reconciliation of document references, releases, and names. |
| `test_resolution_vectors.py` and `test_tdoc_supplement_vectors.py` | Vector reuse only for matching text, cleanup after a complete generation, preservation of documents, vectors and extended provenance, and readback. |
| `test_tdoc_body_source_metadata.py`, `test_tdoc_source_metadata.py`, `test_tdoc_source_classification.py`, and `test_tdoc_reference_fields.py` | Separation of registered and cover metadata, document types and dispositions, source overlays, and shared liaison reference syntax. |
| `test_reconcile_tdoc_source_metadata.py`, `test_tdoc_classified_views.py`, `test_tdoc_reconciliation_batches.py`, and `test_tdoc_source_extensions.py` | Original and unknown-field preservation during streaming and resume, unique identity and endpoints, digest checks for recovery plans, and batch readback. |
