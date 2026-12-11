# Domain vocabulary integration policy

**English** · [한국어](../../../../tsg/RAN/domain-vocab/integration_policy.md)

The statuses and counts below come from the development baseline. To verify vocabulary integration on your PC, apply the same four checks to the built WGs, dictionaries, and actual search input. Record the outcome locally.

> This policy defines how domain terms enter the answer pipeline. The canonical agent rules and Rules 21 and 22 of the system prompt refer here. Check dictionary mappings, code calls, retrieval context, and answer behavior together.

## Four checks required to confirm integration

| Layer | Requirement | Implementation or recorded result | Verification |
|---|---|---|---|
| **L1 code** | Use active dictionary terms and synonyms to build the actual snapshot | `generate_answer` calls `build_vocab_snapshot`, which supplies `_activated_groups` and `_expanded_queries` | `test_retrieve.py` and inspection of the real call path |
| **L2 model context** | Attach `_domain_vocab` to the retrieval log | `generate_answer.build_v3_retrieval_log` | `test_retrieve.py` |
| **L3 system prompt** | Require vocabulary consultation | `system_prompt.md`, Rules 21 and 22 and §0.4 item 1 | Text search |
| **L4 dictionary data** | Include at least 50% of critical terms in `ts_terms` and verify capability aliases | The base dictionary and five WG dictionaries contained all 12 critical terms in the recorded run. Rerun the audit for current versions. | `audit_capability_mapping_coverage.py` |

## Rules

1. **All four checks must pass before claiming vocabulary integration.** A change to one layer is not evidence that the full pipeline uses the dictionary.
2. **For a new answer pipeline, check all four layers.** Inspect the L1 call, L2 context, L3 prompt, and L4 dictionary entries in that order.
3. **Keep implementation and call sites together.** Include a function definition and its active caller in the same change. Run `check_dead_code.py --strict`.
4. **Add an integration regression test.** For vocabulary changes, add a case to `test_retrieve.py`.
5. **Check false substring matches.** A simple `term.lower() in q_lower` can match “CE” inside “procedure” or “AR” inside “parameter”. Use a regular expression with word boundaries.

## Stage 2: Measurements after extending the dictionary

These counts were measured on the versions in use at the time. For the current dictionary, run `python3 -B scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --strict`. The tool counts exact `ts_terms` matches for critical terms and counts aliases. Verify each alias's meaning using the document and mapping rules. To confirm use in an answer, check the actual run's context alongside the answer.

- **Coverage and alias counts.** In the recorded audit, base v1.1.0 and RAN1–5 v2.2.0 covered all 12 critical terms (100%), meeting the ≥50% gate. They had 175 `ts_terms` in base, 729 in RAN1, about 400 per WG in RAN2–5, and 36 `capability_aliases`.
  - Agents can extend the dictionary beyond the 12 critical entries, including sets of hundreds of information elements, under [AGENTS.md §3.1](../../../reference/AGENTS.md). Compare extracted candidates with the original document, mapping rules, and provenance. Include entries backed by independent review, integration tests, and regression tests. Record who reviewed what. Report human review only when someone actually performed it. Keep this extension work separate from passing the coverage gate.

## Related references

- Dictionaries: `ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json` and `ontology/config/domain_synonyms_base.json`.
- Regeneration and validation: `scripts/tsg/RAN/domain-vocab/README.md`. Configuration: `ontology/config/README.md`.
- System prompt: Rules 21 and 22, §0.4 item 1, and §0 audience guidance. When an alias is missing, use familiar domain wording instead of internal field names.
- Canonical answer behavior: `scripts/capability/answer/answer_pipeline/system_prompt.md`, under “Domain vocabulary consultation discipline” and Rules 21 and 22.
