# Domain vocabulary and authored configuration

**English** · [한국어](../../../../../ontology/config/README.md)

Declare domain terms, synonyms, and extraction keywords in the maintained
configuration. Generate WG dictionaries using the inputs acquired on each
machine. Choose the file for the change you want to make.

| Authored configuration | What to change |
|---|---|
| `domain_synonyms_base.json` | Definitions and terms in shared `synonyms` groups |
| `tsg/RAN/formal/<WG>/domain_synonyms_base.json` | WG-specific `synonyms` and `metadata.global_groups` selecting shared groups |
| `tsg/RAN/formal/<WG>/domain_keywords.json` | Extraction rules, including `section_domain_keywords`, `text_domain_keywords`, and `new_domain_keywords` |
| `block_keyword_mapping.json` | Domain mapping for the block report |
| `feature_catalog.yaml` and `feature_catalog_schema.yaml` | Feature catalog and entry contract. See the [catalog guide](FEATURE_CATALOG_README.md) |

Keep `metadata.source_boundary` in the WG base at `curated-v1`. For aliases
approved against source evidence, check the matching provenance and SHA contract.
Record the domain meaning and origin of each entry in authored configuration.
Create private review inputs with source quotations under the local,
Git-excluded paths described in the installation guide.

A fresh installation starts with an empty split plan in
`ts_source_context_splits.json.gz`. Ordinary TS parsing uses the downloaded
documents. When you register a separate splitting review for a specific
version, check the source SHA, provenance, and tokens for that version.
Keep personal review plans containing source text on the local machine.

`domain_synonyms.json`, `domain_synonyms_merged.json`, `section_domain_mapping.json`,
`cr_domain_index.json`, and `tr_new_domains.json` are regenerated on each PC.
Apply configuration changes using the prerequisites and steps 01, 02, 03,
04 with `--fresh`, 05, and 08 in the [vocabulary tools guide](../../scripts/tsg/RAN/domain-vocab/README.md).
Transfer older hand-edits to authored configuration and back them up first.
Check the new outputs, source records, and validation results for the selected WGs.

Answer retrieval, domain utilities, and meeting and trend reports use the
dictionary for term context and classification. Rerun those consumers and
check how the changed terms appear in actual questions, retrieval, and reports.
The semantic probe embeds the query it is given, so also prepare the query terms
you intend to use. A vocabulary change alone needs no re-embedding. If you change
chunks, vector payloads, or the model, follow the [embedding guide](../../../common/process/internal_embedding_guide.md).

For new properties and relationships, see the
[ontology guide](../../../common/process/internal_ontology_guide.md#extend-properties-and-relationships).
For a new analysis or skill, see the
[agent workflow](../../../common/process/internal_agent_workflow.md#7-develop-your-own-features-from-the-provided-examples).
