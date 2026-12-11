# Extend the Feature catalog for your work

**English** · [한국어](../../../../../ontology/config/FEATURE_CATALOG_README.md)

`feature_catalog.yaml` defines shared Features, aliases, specification mappings, and groups of terms that could be confused. The fields are described in `feature_catalog_schema.yaml`. The conditions implemented in `scripts/common/ontology/validate_feature_catalog.py` govern validation. Answer retrieval (`retrieve.py`), answer auditing (`audit_answer.py`), and the feature-planning tools use the catalog.

## Adding an entry and its supporting evidence

1. Define the feature, its aliases, and the relevant specifications and versions. Compare it with existing entries for overlap.
2. Check the definition, composition relationships, and their locations in your source documents. Use the current YAML format to write the entry.
3. Prepare the local originals and review manifest. Follow the current `--help` output of `validate_feature_catalog.py` and run the existing checks for definitions and relationships. `--source-only --strict` checks source inputs. The regular `--strict` check also verifies live Qdrant references.
4. Follow [Prepare review inputs from your own documents](../../../common/process/internal_ontology_guide.md#prepare-review-inputs-from-your-own-sources) to create local assertions for relationships you intend to add to the graph. Include the actual endpoints, version, location, SHA, and quotation.
5. Compare Feature generation, loading, and competency queries (CQs) with the actual search and planning results. Check the same evidence requirements when updating to a newer version.

The catalog's `curation_metadata` describes the status of manually written definitions. For relationships confirmed on a particular PC, its review inputs and source verification results provide the evidence. Keep `feature_catalog_evidence.json` and `feature_grounding_assertions.json` local and outside Git because they contain source quotations.

When the review manifest is missing or the blank template still says `awaiting_local_review`, `--source-only --strict` can finish with zero assertions or evidence items. This means the review is pending. Complete the local review inputs and run the check again.

For the selected WG, review the plan first and then add `--apply`.

```bash
python3 scripts/common/ontology/load_feature_grounding.py --wg RAN1
python3 scripts/common/ontology/load_feature_grounding.py --wg RAN1 --apply
```

The plan performs no DB writes. With a prepared manifest, it looks up the original documents and target nodes. While review is pending, `--apply` also returns `mode: not_applied`. Once review is complete, check `sourceValidatedAssertions`, `sourceFragmentsValidated`, and `scopeExcludedAssertions` for the actual scope of validation and application. Substitute the WG you built for the example.

The shared generator `build_feature_grounding.py` uses preset source documents, versions, and entry order. To generate a new entry automatically, extend the source and entry mappings and the validation together. For individual assertions, start from the blank template above and use the ontology guide's selected-WG loading procedure, execution records, and CQs.

For terminology changes, see [manually maintained settings](README.md). For new classes, properties, or relationships, see [ontology extension examples](../../../common/process/internal_ontology_guide.md#extend-properties-and-relationships). To connect a new analysis or skill, follow [the agent workflow](../../../common/process/internal_agent_workflow.md#7-develop-your-own-features-from-the-provided-examples).
