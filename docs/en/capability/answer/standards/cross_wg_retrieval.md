# Cross-WG retrieval policy

**English** · [한국어](../../../../capability/answer/standards/cross_wg_retrieval.md)

> When a technical question spans specifications from multiple working groups (WGs), search the specifications from every WG relevant to the answer. This is the canonical retrieval policy referenced by `CLAUDE.md` and Rule 23 in the system prompt.

## Required scope by technical topic

| Theme | RAN1 PHY | RAN2 MAC/RRC | RAN4 RRM performance requirements |
|---|---|---|---|
| BFD/BFR | 38.213 §5/§6 | 38.321 §5.17 / 38.331 / 38.306 | **38.133 §8.5** |
| Codebook (Type-II) | 38.214 §5.2.2.2 | 38.331 CodebookConfig / 38.306 | **38.133 §9** |
| TCI / beam | 38.214 §5.1.5 | 38.321 §5.18 / 38.331 / 38.306 | **38.133 §8** |
| Mobility (HO/LTM/CHO) | 38.213 §21 / 38.214 §5.2.4 | 38.300 §9.2 / 38.321 / 38.331 / 38.306 | **38.133 §6** |

## Rules

1. **Use one specification-to-collection mapping.** Retrieval, answer generation, the catalog, and validation share `spec_registry.collection_for_spec(spec, kind)`. `retrieve.get_collection_for_spec` delegates to it. The `wg` field of `spec_chapter_map.yaml` takes precedence. Keep mappings in the registry rather than duplicating them in modules.
2. **Seed thematic searches with specifications from at least two WGs.** `test_retrieve.TestCrossWGRetrieval.test_feature_seeds_reference_only_registered_specs_and_span_wgs` checks the entire Feature catalog without hard-coding questions or specification numbers. A seed from one WG does not meet the requirement.
3. **Register each new specification** in `spec_chapter_map.yaml` with its `wg` and `role`. For an unregistered specification, the only fallback is `wg_number_block`. If that cannot resolve it either, record a catalog defect.
4. **Follow system prompt Rule 23.** Cite relevant clauses of RAN4 38.133 that you retrieved. If the text was unavailable, state that directly, for example, “38.133 §X was not directly retrieved for this analysis.”

## Previous failure and measured verification

In Q3, a standards engineer noted that the answer omitted 38.133 §8.5.1, the introduction. That search did not cover the RAN4 specification. At the time, the code hard-coded specification-to-collection mappings and the question's search seeds omitted other WGs (D16).

After the fix, retrieval from `ran4_ts_sections` returned 200 clauses for Q1 (38.133 §9), 200 for Q2 (§8), 127 for Q3 (§8.5, the area cited in the feedback), and 200 for Q4 (§6). All 11 integration tests passed in that run.
