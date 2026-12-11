# Principles for improving the SPECTRA answer prompt

**English** · [한국어](../../../../../../../scripts/capability/answer/answer_pipeline/PROMPT_IMPROVEMENT_PRINCIPLES.md)

> `system_prompt.md` contains the rules that the answering agent executes. These principles are for the maintainers and sessions that improve those rules.

---

## P0. Design rules and checks together

**When changing a rule of behavior, define the corresponding check in the same change. Use blocking checks or structured output for verifiable requirements such as evidence, citations, and required artifacts. For judgments such as tone and readability, name the review procedure and reviewer.** The style review in `system_prompt.md` §0.9 is an example of manual review.

- **Evidence.** A 2026-06-06 regression during RAN2_case_002 followed a change to `system_prompt` that asked for cleaner wording, release locking, and honest gaps without a corresponding structure. It collapsed a case matrix to a single conclusion, omitting conditional cases ① and ②. The traceability instruction also led to fabricated source details: two of three cited TDocs in RAN1_case_002 were absent from the corpus. Structured evidence and tests protect against such regressions.
- **Two layers.** The doctrine layer is `system_prompt.md`. The enforcement layer is a blocking check in `audit_answer.py` or a structured artifact required by `generate_answer.py`. Update both layers for behavior that can be checked automatically. For manual review, link the procedure from the rule.
- **Completion question.** For a new doctrine item, ask what would catch a violation. Distinguish the automated coverage from what a reviewer has to assess.
- **Advisory vs. enforcement.** Warnings do not prevent an invalid artifact from passing. Use a blocking gate for regression prevention, for example when promoting release scope and grounding requirements from advisory checks.
- **Style targets.** Requests for cleaner, shorter, or more definitive answers can improve precision at the expense of recall or encourage unsupported facts. Pair them with case coverage, grounding, or other requirements that safeguard what the answer must retain.
- **Relation to P5.** P5 is a concrete application of P0. P0 also covers question decomposition, verdicts, release locking, the generate–verify–regenerate cycle, and grounding.

## P1. Keep rules domain-neutral

**Write general rules. Keep worked answers from specific evaluation questions out of the rule text.**

- **Why.** A worked solution based on a live evaluation item can reveal the answer, turning a fresh run into a test of the embedded guidance. Examples built around one question do not establish a general solution.
- **What can leak a solution.** A real IE with a release suffix such as `*-r16`, an exact worked specification clause number, a specific feature used as an illustration, a term decomposition matching an evaluation answer, or an evaluation or cycle ID (Qn, D-x, cycle-NN).
- **What to use.** Schematic placeholders (`<spec> §<section>`, `<ieName>`, `-rNN`), general NR facts such as 38.211 being the PHY base, lists of internal terms explicitly identified as prohibited, authoritative file pointers, general WG names, and general release scope rules.
- **Where specific lessons belong.** Store worked examples of defects under `docs/capability/answer/flywheel/lessons/` (patterns, fix recipes, and antipatterns). Keep the rule at the principle level and point to the lesson.
- **Test fairness review.** Use `rg` after editing to identify question-specific tokens and review them in context. A prompt from which an evaluation question can be inferred reveals too much.
- **Automated check (P0).** Run `audit_answer.py --doctrine-scan` for known P1/P3/P7 violation patterns. This is the blocking `doctrine_neutrality` check in `run_all_integrity_checks.py`. It scans for evaluation case IDs (`CP_SW_*`, `CP_modem_*`, `RAN*_case_*`), cycle codes, concrete IE release suffixes, document numbers, and extraneous provenance in headers. It checks declared regular expressions and exceptions. Read the full rule to decide whether it implies a specific evaluation answer.

## P2. Reference the authoritative files

Point to the relevant sources rather than copying them into the rules: the theme-by-WG matrix in `cross_wg_retrieval.md`, disjoint and feature declarations in `feature_catalog.yaml`, the chapter map in `spec_chapter_map.yaml`, and the enforced forbidden terms in `audit_answer.py PRIMARY_FORBIDDEN_TERMS`. Duplicated lists can drift and disclose answers.

## P3. Use schematic examples

Prefer domain-neutral placeholders and structural illustrations by layer or operation. Show agents how to recover actual numbers and IE names from chunks rather than embedding them in the rules.

## P4. Separate reader-facing material and internal details

Keep internal terms such as Cypher, Neo4j, Qdrant, chunkId, granularity, ports, Rule N, cycles, and audit tool names out of the primary answer. §0.0 allows the product-neutral labels “vector similarity” and “Knowledge Graph” in the header only. See `audit_answer.py` for the enforced list.

## P5. Update rules and audit together (FR-022)

When adding a condition the software can check, add the corresponding `audit_answer.py` check in the same change. Link the manual review procedure for meaning and style judgments as in P0. This prevents the drift observed in cycles 02–06, when six new requirements had no audit coverage. P5 applies P0 to rule and audit updates.

## P6. Treat rule numbers as stable IDs

`audit_answer.py` (`check_rule_*`) and policy documents refer to rules by number. Keep those IDs stable when adding or removing rules. Organizing by topic can make numbers appear out of order, and some IDs, such as 27, are intentionally unused. Cite rules by number.

## P7. Keep provenance in lessons and history

Keep rule headings focused on the topic. Put dates and defect or cycle labels such as `(D16 — added 2026-05-14)` in the lessons store and Git history.

## P8. Keep general mechanisms out of question-specific prompts

Define release scope (§0.2b), the Operation×Layer grid (§0.2a), and multi-hop search as general mechanisms. Selecting the method in a case prompt (`00_prompt_for_new_session.md`) would shape the answer in advance. The case prompt should provide the question and ask the agent to load and follow the rules. The agent then determines the issue and relevant method starting at §0.1.

---

## Change checklist

0. **Did the change pair verifiable behavior with blocking checks or structured artifacts and link a manual review procedure for style or meaning? (P0)**
1. Did you review question-specific tokens in context? (P1)
2. Do the rules point to authoritative files without copying their data? (P2)
3. Are examples schematic? (P3)
4. Is there an audit check for a new testable rule and a procedure for manual judgments? (P5)
5. Are rule numbers stable and are references by number or section valid? (P6)
6. With the installed Python, did you run `scripts/capability/answer/answer_pipeline/audit_answer.py --doctrine-scan`? After regenerating an answer, also run `--answer <primary> --retrieval-log <log> --strict` with the named answer and ledger, do a manual style review, and check the affected paths. Before running `scripts/common/data-integrity/run_all_integrity_checks.py`, confirm its scope and required services.

## Authoritative references

For P0, see `02_regen_regression_diagnosis.md` and the patterns and antipatterns in the lessons store. For neutrality and audience (P1/P4), see `system_prompt.md §0.5`, `OUTPUT AUDIENCE & ARTIFACT SEPARATION`, and `lessons/` entries such as P-011. For P5, see “Rule↔audit sync policy (FR-022)” in `system_prompt.md`. For P6, see the notes under `## Critical rules` in `system_prompt.md`. This document brings the maintenance principles together.

## Appendix: Why the principles were introduced

> **2026-06-06.** The RAN2_case_002 review found a worked solution for a specific evaluation question in the rules, affecting the fairness of regeneration. The case was moved to the lessons record and the rules were rewritten as general principles.
> **Why P0 was added, 2026-06-06.** The same case exposed a change in answer quality after an instruction to make the answer cleaner. Conditional cases disappeared and citations were fabricated. This led to P0, which pairs rule changes with enforcement. The diagnosis is in `docs/capability/answer/cases/sr_standards_board/RAN2_case/case_002_rrm_pbch_decode_intra_inter_ssb_csirs/02_regen_regression_diagnosis.md`.
