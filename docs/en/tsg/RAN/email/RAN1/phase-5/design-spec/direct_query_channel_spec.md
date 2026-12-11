# E-5 — S6 contract for direct question-to-email retrieval (RAN1)

**English** · [한국어](../../../../../../../tsg/RAN/email/RAN1/phase-5/design-spec/direct_query_channel_spec.md)

For installation and operation, use the local encoder and the manifest for that run as described in the [E5 README](../README.md). The θ_E of 0.558519 and the two example ranks, 3 and 106 in §7.1, came from the pre-migration embedding space. Recompute thresholds and ranks for each embedding space and input set. The recorded quality labels apply to those examples in that run.

> **Role.** This document specifies the direct semantic question-to-email channel, S6 in E-5. It adds a channel alongside the hard and easy channels in [anchor_injection_spec.md](anchor_injection_spec.md) (S1, with its CQ-5.1 through CQ-5.7 contract). The additional channel leaves the S1–S5 hard and easy checks intact. It defines integration point and timing, the E⊥D invariant, local embedding, the answer-independent θ_E gate, the retrieval cap, output and retrieval log fields, measured verification, LLM and change boundaries, blocking S6 CQs, and failure handling. The `_deliberation_direct` implementation in deliberation_context.py references this contract as `# Spec §X.Y`.
>
> **Why add a direct channel?** The S1 hard and easy channels start from D entities in Neo4j and use a reverse ANCHORS join to fetch E email chunks. Their access to E is therefore bounded by the recall of question-to-D-entity search. If that upstream search misses the D entity linked to a relevant email, the reverse join cannot retrieve the email. See the measured examples in [step5_examples_verification.md](../step5_examples_verification.md). The direct channel embeds the question and searches `ran1_email_chunks`, then uses θ_E to select deliberation chunks. This makes email retrieval independent of finding the relevant D entity first.
>
> **Separation invariant (E⊥D).** The two layers have distinct structures, with ANCHORS as the only cross-layer edge type. The direct path operates without structural joins, queries only E vectors in Qdrant, and makes no D reads or writes. It creates no graph nodes, edges, or properties.
>
> **Frozen schemas.** Preserve D's `ontology/schema/tdoc-ontology.ttl` and E's `ontology/schema/email-ontology.ttl`. The channel reads `ran1_email_chunks` payloads and vectors and contributes results to the answer retrieval log. TTL changes and KG writes are both zero.

---

## §0. Scope and existing contracts

### §0.1 Dependencies

| Input | Canonical source | Use in this contract |
|---|---|---|
| Threshold derivation from measured distributions | E-4 `05_theta_manifest.py` and [anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §§3–4 | Derive θ_E as the p99 of an answer-independent null distribution (§4). |
| Retrieval cap input | Local `logs/tsg/RAN/email/RAN1/phase-5/s3_injection_manifest.json`, field `#hard.global_topk_p99`, generated after execution and excluded from release | Reuse the cap with no new arbitrary value (§5). |
| Embedding route | `scripts/capability/answer/answer_pipeline/board_semantic_probe.py` (`load_env`, `embed`) | Embed the question locally with bge-m3 (§3). |
| Result handoff | `deliberation_context.py`, function `build_deliberation_context(v3_log, question_text)` | The direct channel is the first to consume `question_text` (§1). |
| Output manifest | Local `logs/tsg/RAN/email/RAN1/phase-5/s6_direct_channel_manifest.json`, generated after execution and excluded from release | Canonical θ_E, limit_cap, and verification values. Load them here rather than setting literals in code. |
| Probe records | Local `logs/tsg/RAN/email/RAN1/phase-5/verification/direct_channel_probes.json`, generated after execution and excluded from release | Verbatim questions and relevant chunks for two motivating examples, used only for verification rather than threshold derivation. |

### §0.2 Relationship to S1 hard and easy retrieval

Alongside S1's hard tier (`_deliberation_context`) and easy tier (`_deliberation_threads`), return an independent third tier, `_deliberation_direct`. Each tier has its own cap, so one tier cannot reduce another's retrieval budget. The first pass of S1's S4 gate for CQ-5.1 through CQ-5.7 is a historical run record. Recheck later changes to shared code against the S1 contract and its regression tests. The hard channel uses the existing ANCHORS reverse join from D to E, while the new channel searches E directly from the question. Neither creates a new cross-layer join.

---

## §1. Channel integration and timing

**§1.1 Integration point.** `build_deliberation_context(v3_log, question_text)` is called by generate_answer.py's `build_v3_retrieval_log`. It creates the `_deliberation_direct` tier before loading the D manifest and assembling hard and easy results, then adds the tier to the returned dictionary. Keep direct results if D entities are empty or D assembly fails. The return key automatically reaches generate_answer.py.

**§1.2 Timing.** Run after retrieval and before synthesis, alongside the hard and easy channels. Answer synthesis (§0.6, direct Claude session) can use `_deliberation_direct` alongside the other two tiers.

**§1.3 Input.** Use the verbatim natural-language `question_text`. An empty string makes the channel inactive and returns an empty array. D and the hard and easy channels remain available (§10).

---

## §2. E⊥D contract

**§2.1 Structural joins.** Create no new graph join between E and D. ANCHORS remains the only E×D edge type. The question is embedded and searched against Qdrant `ran1_email_chunks`, then matched chunks are returned. The path uses no D (Neo4j) node, edge, or Cypher query.

**§2.2 Independent retrieval.** Hard retrieval follows question, D entity, ANCHORS, then E. Direct retrieval goes from the question to E. This demonstrates that E can be searched without first retrieving its corresponding D entity.

**§2.3 Read only.** The channel writes to neither graph. It does not recompute or transition ANCHORS.state or relevance, which belong to E-3 anchor generation and E-4 transitions.

---

## §3. Local bge-m3 embedding

**§3.1 One embedding per question.** Run `board_semantic_probe.load_env()` before `embed(question_text)`. Use exactly one embedding per question from the local 1024-dimensional `BAAI/bge-m3`. AGENTS.md §1.2 requires local embeddings. This channel makes zero chat or synthesis LLM calls; the answer pipeline (§0.6) owns synthesis.

**§3.2 Reproducibility conditions.** Compare runs using the same encoder, manifest, corpus, and index. Within a process, `_EMBED_CACHE` reuses vectors by encoder key and question. Sort returned valid hits by descending score and ascending chunkId. Caching and sort order do not guarantee identical search after index changes or when ties affect which candidates come back at the retrieval boundary.

---

## §4. Deriving θ_E without tuning on answer chunks

**§4.1 Definition.** θ_E is the **p99** of an answer-independent null distribution: cosine similarity between a fixed set of questions and sampled random chunks that are not answers. On the same sample, the CQ checks the fraction scoring at or above θ_E against the 1% ceiling. Use a separate independent sample to estimate false positive rates (FPR) for an entire corpus or future queries.

**§4.2 Keep verification separate from derivation.** Fix the derivation rule (null p99) before inspecting answer chunk scores. Exclude answer chunks from the null sample and use their scores only for verification (§7). Collect the null sample with a deterministic scroll in point ID order, independent of a random-number generator.

**§4.3 Manifest loading.** Load θ_E from `#theta_E.value` in the locally generated `logs/tsg/RAN/email/RAN1/phase-5/s6_direct_channel_manifest.json`, which is excluded from release. CQ-5.9 checks the implementation AST for in-code float threshold literals (§9). Derive or recompute the value through the manifest update route using [01_direct_channel_theta.py](../../../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/qdrant/01_direct_channel_theta.py), leaving it out of code constants.

**§4.4 Retrieval gate.** Send `score_threshold = θ_E` to Qdrant `/points/query`. Qdrant excludes chunks below θ_E during search.

---

## §5. Retrieval cap

**§5.1 Value and provenance.** Reuse `limit_cap` from `#hard.global_topk_p99` in the D-side `logs/tsg/RAN/email/RAN1/phase-5/s3_injection_manifest.json`, generated locally and excluded from release. The value comes from the D-side ANCHORS fan-out p99, without tuning for the inclusion of any answer.

**§5.2 Bound the amount of context.** First select candidate chunks with θ_E (§4.4), then apply limit_cap. When more chunks than that pass the threshold, inject the top limit_cap only. The actual lower similarity bound in that case is the score of the chunk at rank limit_cap (`effective_floor`).

**§5.3 Manifest loading.** Load limit_cap from the manifest, under the same no-hardcoding rule as §4.3.

---

## §6. Injection records and retrieval log schema

**§6.1 `_deliberation_direct` array.** Add records in the following format for chunks passing θ_E and limit_cap. Use observed values from actual hits as provenance (§0.6).

| Field | Value | Provenance |
|---|---|---|
| `direct_chunkId` | Qdrant hit `chunkId` from the payload (`<sha1(threadKey)[:16]>#<sha1(msg_id)[:12]>#<chunkIndex>`, [email_vdb_specs.md](../../phase-2/design-spec/email_vdb_specs.md) §5.1) | Actual Qdrant hit |
| `score` | Cosine similarity between the question embedding and the chunk vector | Retrieved score (§0.6) |
| `channel` | Fixed value `"direct_question"` | Channel identifier |
| `source_tier` | `"semi-official"`, because email represents deliberation rather than normative text | S1 §6 |
| `text` | Verbatim chunk text from the payload | Text fidelity |

**§6.2 Citations.** Cite a direct-channel chunk as `direct=<chunkId>`, distinct from the hard-channel `deliberation=<chunkId>`. This keeps the D, E, and direct verification paths distinct. The source_tier=semi-official label separates email from normative citations (§0.6).

**§6.3 Record retrieval scope.** Record `theta_E`, `limit_cap`, `injected`, `cap_binds`, and `effective_floor` in `_deliberation_meta.direct`. `cap_binds` flags possible truncation when the returned point count reaches or exceeds the cap. The response does not expose the total number of chunks beyond the cap or below θ_E, so it cannot establish an exact exclusion count.

**§6.4 Ordering and text fidelity.** Sort valid received chunks by descending score, breaking ties by ascending lexical chunkId. See §3.2 for reproducibility conditions. Require nonempty string IDs and bodies, and preserve body text exactly. For identical IDs with identical payloads, keep one chunk and its highest score. Conflicting payloads for an ID, an invalid response structure, and empty text make the channel unavailable. This check is separate from whether the text supports the answer.

---

## §7. Verification with parameters independent of the answers

> The two examples have different measured outcomes: EX2 is clean and EX1 is marginal. “Resolvable” has a narrow retrieval meaning here: the target chunk appears in the injected set (within the top limit_cap) and is reachable directly from the question. Whether synthesis uses it to produce a correct answer is a separate test (§0.8 and §2.2).

**§7.1 Observed results.** These were recorded in a manifest with θ_E=0.558519 and limit_cap=128. Refer to the manifest for the actual values in a new run.

| Example | Target cosine | Rank | Count above θ_E | Effective floor (score at cap) | Cap binds | Quality |
|---|---|---|---|---|---|---|
| **EX2** (DMRS type B / lte-CRS-ToMatchAround / MBSFN) | 0.645698 | **3**/128 | 231 | 0.572706 | Yes | **clean** |
| **EX1** (UL CA cross-numerology RAR timing) | 0.641211 | **106**/128 | **>2048** | 0.637177 | Yes | **marginal** |

**§7.2 What retrieval reached.**

- **EX2 is clean.** The target chunk was near the top of the injected set at rank 3/128. It directly addressed the question by explaining the applicability to non-MBSFN subframes and the condition for DMRS type B. Direct retrieval reached relevant evidence missed by the D-side reverse join.
- **EX1 is marginal.** The target chunk was present but low in the injected set at rank 106/128. More than 2048 chunks passed θ_E, so the cap of 128 was restrictive. The target barely cleared the effective floor of 0.637177. The chunk described a related TS 38.213 CR comment about cross-numerology SCS selection and Tproc,2 PUSCH preparation time. It did not explicitly resolve the n=2/n=3 RAR slot count. This establishes recovered reachability rather than a direct answer.

**§7.3 Derivation independence.** Both gate parameters were derived independently of the answer chunks: θ_E from null p99, and limit_cap from D-side fan-out p99. The answer chunks were excluded from the null sample.

**§7.4 What the new channel adds.** With D-side retrieval alone, neither target was reached from the question. The direct channel surfaced EX2 clearly and EX1 marginally. Report those outcomes separately rather than classifying both as resolved or dismissing EX1 altogether (§0.8).

---

## §8. LLM, graph state, and change boundaries

**§8.1 Model calls.** Run one local embedding per question (§1.2). This channel makes zero additional chat or synthesis calls (§3.1). The remaining steps apply deterministic query, threshold, sort, and result-assembly rules subject to §3.2.

**§8.2 Graph state.** The channel does not read or write ANCHORS, the D graph, or the E graph. Its read path uses E vectors and payloads in Qdrant. KG writes and TTL changes are both zero.

**§8.3 Reviewing changes.** Use the [E-5 change review process](anchor_injection_spec.md#e5-change-review). Compare changes in implementation, manifest loading, retrieval-log schema, and CQ gates or their bug fixes against this contract. To change the FPR target (currently ≤1%), the θ_E derivation, the limit_cap policy, or add an E×D route beyond question-to-E, record evidence, affected scope, run results, negative cases, and regression results.

---

## §9. Blocking S6 CQ gate

All CQs below must pass before E-5 S6 can be considered active and complete. Confirm each result using the live database or actual outputs and preserve the result file. This gate is separate from S1 S4's CQ-5.1 through CQ-5.7 and leaves those checks unchanged. The validator is `scripts/tsg/RAN/email/RAN1/phase-5/validation/02_validate_direct_channel_cq.py`.

| CQ | Check | PASS criteria | Contract |
|---|---|---|---|
| CQ-5.8 | Answer-independent θ_E floor | Recompute null p99 using question and random non-answer chunk pairs. It matches manifest θ_E within tolerance, excludes target chunks, and meets FPR≤1% on the checked sample. | §4 |
| CQ-5.9 | No literals in code, load from manifest | AST scan finds no float threshold literals in (0,1) in the channel code. θ_E and limit_cap both load from the S6 manifest. | §4.3 and §5.3 |
| CQ-5.10 | E⊥D separation | The direct route uses no Neo4j, Cypher, or D-entity traversal. It only reads `ran1_email_chunks`, writes no ANCHORS or other graph data, and creates no structural join. | §2 |
| CQ-5.11 | Observed quality for EX2 and EX1 | Measure that both target chunks appear in `_deliberation_direct`. EX2 meets rank≤cap and score≥θ_E with clean support, while EX1 is present at a low rank and marginal. Quality labels match the manifest. | §7 |
| CQ-5.12 | §1.2 and failure handling | One embedding and zero chat calls per question. If the local encoder or Qdrant is unavailable, return `_deliberation_direct=[]` without crashing or fabricating E context. | §3.1 and §10 |

Record the measurements in `step5_measured_results.md` (the S5 extension) or the applicable new result file, with paths to each CQ result.

---

## §10. Safe behavior when the channel is unavailable

**§10.1 Local encoder, Qdrant, or manifest failure.** If the local encoder cannot run, return `_deliberation_direct = []`. The answer can still use D and the hard and easy channels. If Qdrant is unavailable, return the same empty array and report `_deliberation_meta.direct.status = "unavailable"` with a reason. A missing or invalid manifest also makes the channel explicitly unavailable rather than manufacturing a threshold.

Environment initialization, encoder initialization, and embedding errors use the same unavailable diagnostic and leave hard and easy retrieval running. Read `_deliberation_meta.direct` for the diagnosis and distinguish a blank question by `status="inactive"`.

**§10.2 Empty question.** `question_text == ""` leaves the direct channel inactive (§1.3). Hard and easy retrieval continue unchanged.

**§10.3 Output integrity.** Return an empty array and the unavailable marker on failure. Do not synthesize a substitute chunk or answer.

---

## Changelog

- **1.0.0** — Initial E-5 S6 question-to-email contract. Added `_deliberation_direct` alongside S1 hard and easy retrieval, preserving CQ-5.1 through CQ-5.7. The route preserves E⊥D with zero new joins, while making E directly searchable without D. ANCHORS stays the only cross-layer edge. θ_E is an answer-independent null p99 (FPR≤1% on the checked sample) loaded from a manifest, and limit_cap reuses the D-side global_topk_p99. Use one local embedding per question (§1.2) and zero chat calls. Historical checks found EX2 clean at rank 3/128 and EX1 marginal at rank 106/128 against more than 2048 eligible chunks. Five blocking S6 CQs cover CQ-5.8 through CQ-5.12. There are zero schema edits or KG writes. The manifest is s6_direct_channel_manifest.json, the derivation script is 01_direct_channel_theta.py, and the probes are direct_channel_probes.json.
