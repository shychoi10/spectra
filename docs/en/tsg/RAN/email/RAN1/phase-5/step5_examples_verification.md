# E-5 verification — Two examples through the end-to-end pipeline

**English** · [한국어](../../../../../../tsg/RAN/email/RAN1/phase-5/step5_examples_verification.md)

> **Embedding space.** The measurements and judgments below come from the 1536-dimensional
> remote embedding space used before the migration. The current space uses the local
> `BAAI/bge-m3` encoder (1024 dimensions). Stage D revalidation covers remeasurement.

This document records the measurements for each stage. The pipeline configuration in §3.4 and the D-side results in §4 refer to runs before the S6 direct channel was added. Section 3.1b covers the later direct-channel measurements. Read the scores, quality labels, and PASS results in the context of the inputs and embedding space used for each run. See the [E5 README](README.md) and the [direct-channel contract](design-spec/direct_query_channel_spec.md) for the current execution contract. The p99 and exceedance rate calculated from the null sample describe that sample. Estimating the false positive rate for the full corpus or for future questions requires independent samples.

> **Scope.** Two example questions (EX1 and EX2) went through the SPECTRA answer pipeline
> with Qdrant semantic search and Neo4j. The test measured whether the email layer held the
> evidence, linked it to the relevant documents, and supplied it as answer input. It assembled
> no evidence by hand.
>
> **Separation of E and D (E⊥D).** E holds unstructured deliberations and D holds structured
> records. `ANCHORS` is the only relationship that crosses the boundary. This verification
> measured two retrieval paths.
>
> 1. **Reverse lookup from D entities** (hard/easy, [anchor_injection_spec.md](design-spec/anchor_injection_spec.md)).
>    The question reaches E through D search results. The D results bound what this path can
>    retrieve from E.
> 2. **Direct retrieval from the question to E** (S6, [direct_query_channel_spec.md](design-spec/direct_query_channel_spec.md)).
>    The question is embedded and searched in Qdrant against `ran1_email_chunks` without going
>    through D (Neo4j). This path adds no new structural join. `ANCHORS` remains the only
>    relationship between the layers, and D search results do not limit direct E retrieval.

## 1. Examples under test

The table identifies EX1 and EX2 and their expected evidence.

| ID | Point under discussion | Expected deliberation thread (chunk) | Anchored D entities |
|---|---|---|---|
| **EX1** | Numerology alignment for RAR and PUSCH during PDCCH-ordered random access when the SCell uses a different TAG in UL CA. A reading of the latest 38.213 gives n=3, while the TDoc reading gives n=2. | `a9d87f5997377b41#8#0` (CATT comments on PUSCH Tproc,2 in 38.213/38.214) | TDoc `R1-1808380` · Resolution `WA-94-7.1.3.3-002` · 38.213 §6.4 |
| **EX2** | Increasing Rel-16 PDSCH DMRS type B across slots and reconciling its LTE CRS collision rate, including whether collisions occur in MBSFN subframes. | `c7077a53e6dfb836#15#0` (draft CR `[99-NR-NR_unlic-Core-211]`, shifting DMRS in 7.4.1.1.2) | TDoc `R1-2006862` · Resolution `AGR-99-7.2.2.1.2-012` |

<a id="2-방법-3층-손합성-0--실제-인프라"></a>

## 2. Method — Three checks on the running infrastructure

1. **Check A — Evidence exists in E.** Search `ran1_email_chunks` using vector similarity with the
   then-current remote encoder `openai/text-embedding-3-small` and no keyword filter. Check whether
   search returns the expected deliberation threads among the higher-scoring results.
2. **Anchor check.** Verify that `ANCHORS` links the expected chunks to the expected D entities.
   Check the `channel/state/relevance` fields against the hard reverse-lookup filter
   (`state=candidate` and `relevance ≥ θ_approve[channel]`).
3. **Check B — End to end.** In **B-1 (context injection in isolation)**, supply a v3_log containing
   the expected D entities to `deliberation_context.build_deliberation_context` and check the
   reverse-lookup results. In **B-2 (full pipeline)**, send the natural-language question to
   `generate_answer.build_v3_retrieval_log`. Let it run the D-side feature search and inject context
   so the check reflects the pipeline as configured.

Live θ_approve thresholds from `s3_injection_manifest.json` (`hard.theta_approve`) were **0.721758**
for tdoc, **0.684751** for resolution, and **0.861503** for section.

## 3. Measurements

### 3.1 Check A — Semantic search confirms that E holds evidence for both examples

| Example | Chunk | Semantic similarity | Description |
|---|---|---|---|
| EX1 | `6fa5e6ee0a6b55c4#80#0` | 0.6721 | 38.213 Clause 9 Rel-16 TP |
| EX1 | `a9d87f5997377b41#8#0` | **0.6678** | **Expected evidence — CATT comments on PUSCH Tproc,2 in 38.213/38.214** |
| EX1 | `0171719f825b7655#106#8` | 0.6662 | 38.214 PDCCH-ordered PRACH |
| EX2 | `5452775cecf74e62#6#0` | 0.6606 | Agreement on shifted DMRS in MBSFN |
| EX2 | `c7077a53e6dfb836#15#0` | **0.6497** | **Expected evidence — draft CR on shifting DMRS in 7.4.1.1.2** |
| EX2 | `4a5441ac49fa86bb#23#0` | 0.6481 | TP on two overlapping CRS patterns |

The expected chunks and their `ANCHORS` relationships were present in E.

> **Correction — Avoiding answer leakage.** The EX1 score of **0.6678** for
> `a9d87f5997377b41#8#0` came from a probe that used terms found in the expected evidence
> but absent from the question. These included the identifier **38.214** and a request for
> the document editors to follow up. The probe was EX2 in `direct_channel_probes.json`.
> The result confirms that the chunk exists, but it does not establish that an ordinary
> search would find it. Embedding only the question produces **0.6412**. Use §3.1a for the
> assessment based solely on question wording.

<a id="31a-정답-블라인드-재검증--일반-기전-회수-가능성-teaching-to-the-test-0"></a>
### 3.1a Retest using only question wording

Two direct-E probes used only terminology from the question. The first embedded the full question
and examined the top 20 results. The second used three to four short concept phrases drawn from
the question, with at least two term decompositions per Rules 29 and 30. The background comparison
against 800 random chunks produced p50 0.351, p90 0.4904, p99 0.5645, **max 0.6299**, and mean 0.334.

| Example | Expected chunk | Full-question probe | Concept probes | Relative to background max (0.6299) | Result |
|---|---|---|---|---|---|
| **EX2** | `c7077a53e6dfb836#15#0` | **Rank 3 / 0.6457** (top 20) | Rank 6 / 0.6174 (P1), rank 9 (P2) | 0.6457 > 0.6299 | Retrieved |
| **EX1** | `a9d87f5997377b41#8#0` | **0.6412, outside top 20** (rank-20 score 0.6662) | Outside top 10 in all four probes | 0.6412 > 0.6299, but outside top 20 | See §3.1b |

For **EX2**, the full question alone retrieved the expected deliberation at **rank 3**. For
**EX1**, at least 20 unrelated or adjacent chunks ranked above the expected chunk, although its
0.6412 similarity was above the highest background score. The question and the evidence use
different concepts, a timing slot n and PUSCH preparation time Tproc,2 respectively, so relating
them requires domain reasoning. The exploratory top-20 cutoff is not the production cutoff.
EX1 was included with the `marginal` label when the live channel used the θ_E score floor and
the same cap of 128 as the D-side configuration (§3.1b).

**Measured E→D→E recovery attempt for EX1.** Looking up all `ANCHORS` from the chunks returned
by EX1 probes that used only question wording yielded zero links to either expected D entity
(`R1-1808380`, `WA-94-7.1.3.3-002`). Chunk `dd34cddc81c165d9#51#0`, with a score of 0.5348 below
the relevant score band, happened to refer to the bare section number `6.4`. Its actual anchors
(`AGR-97-7.2.13.2-003` and `R1-1903007`) were unrelated to EX1, so the attempt recovered no
expected evidence.

### 3.1b Evidence selected with the θ_E floor and limit_cap

The top-20 cutoff in §3.1a served exploration. S6 direct retrieval from the question to E instead
uses a threshold derived from background data and a safety cap.

- **θ_E = 0.558519**, the **p99** of the null distribution. The measurement used cosine similarity
  for two questions against 5,000 random non-answer chunks each, for 10,000 pairs. It excluded
  the expected evidence chunks and scrolled in deterministic point-ID order. The exceedance rate
  in the sample was at most 1%. Background pairs, rather than the expected hits from the two
  examples, determine the threshold.
- **`limit_cap = 128`**, reused from D-side `s3_injection_manifest.json#hard.global_topk_p99`.
  The threshold is the primary selector and the cap bounds the result size. Neither is tuned
  to the expected answers.
- **Quality labels.** `unresolved` is below θ_E or outside the cap. An included result ranked
  85th or lower (rank ≥ ⌊2·cap/3⌋ = 85) is `marginal`. An included result with a
  better rank is `clean`.

Both questions ran through `generate_answer.build_v3_retrieval_log`, the real pipeline entry point
rather than a test fixture. The table reports the rank of each expected chunk in
`_deliberation_direct`.

| Example | Expected chunk | Score | Clears θ_E (0.5585) | Measured rank / 128 | Quality label | Included |
|---|---|---|---|---|---|---|
| **EX2** | `c7077a53e6dfb836#15#0` | 0.645698 | Yes | **Rank 3** | `clean` | Yes |
| **EX1** | `a9d87f5997377b41#8#0` | 0.641211 | Yes | **Rank 106** | `marginal` | Yes |

The live gate included both expected chunks in `_deliberation_direct`. EX2 was `clean` at rank 3
and EX1 was `marginal` at rank 106. The exploratory top-20 cutoff in §3.1a would omit EX1,
whereas the measured θ_E floor and 128 cap included it without using the expected answer to set
the threshold.

> **What inclusion verifies.** `admit` and `resolvable` indicate that the expected chunk met
> rank ≤ cap and score ≥ θ_E and made it into the context. Answer synthesis still requires
> separate verification. EX1 at rank 106 is qualitatively different from EX2 at rank 3.
> The `marginal` label denotes the low retrieval rank for EX1, and the domain reasoning
> step identified in §3.1a still applies.

Supporting outputs are `s6_direct_channel_manifest.json` (θ_E null distribution, provenance, and
example ranks), `cq_direct_channel_results.json` (blocking checks CQ-5.8–5.12, **5/5 PASS**),
and `verification/e2e_direct_channel_result.json` (ranks in the real pipeline and evidence of E⊥D).

<a id="32-다리-실측--정답-앵커가-θ_approve를-통과-측정"></a>

### 3.2 Expected anchors measured against θ_approve

| Example and chunk | Channel | Target D entity | State | Relevance | θ | Result |
|---|---|---|---|---|---|---|
| EX2 `c7077a53e6dfb836#15#0` | resolution | AGR-99-7.2.2.1.2-012 | candidate | 0.7180612 | 0.684751 | PASS |
| EX2 `c7077a53e6dfb836#15#0` | tdoc | R1-2006862 | candidate | 0.7519847 | 0.721758 | PASS |
| EX1 `a9d87f5997377b41#8#0` | resolution | WA-94-7.1.3.3-002 | candidate | 0.78865653 | 0.684751 | PASS |
| EX1 `a9d87f5997377b41#8#0` | tdoc | R1-1808380 | candidate | 0.8340799 | 0.721758 | PASS |
| EX1 `a9d87f5997377b41#8#0` | section | 6.4 | candidate | 0.7364207 | 0.861503 | FAIL (section only) |

The expected TDoc and resolution `ANCHORS` passed the hard filter. Although the EX1 section
anchor fell below θ, the TDoc and resolution anchors still made its evidence retrievable.

<a id="33-검증-b-1--주입-격리-정답-d-엔티티를-먹이면-실제-코드가-정답-이메일-표면화"></a>

### 3.3 Check B-1 — Context returned when the expected D entities are supplied

| Example | D entities supplied | Hard context items | Expected chunk returned | Metadata |
|---|---|---|---|---|
| EX2 | tdoc R1-2006862, resolution AGR-99-7.2.2.1.2-012 | **2** | Both `c7077a53e6dfb836#15#0` | candidates_after_theta=2 · qdrant_missing=[] |
| EX1 | section 38.213 §6.4, tdoc R1-1808380, resolution WA-94-7.1.3.3-002 | **111** | Top result was `a9d87f5997377b41#8#0` | candidates_after_theta=334 · kept_after_topk=111 · per_channel_truncated{resolution:223} |

With the expected D entities, `build_deliberation_context` retrieved the expected email in both
examples end to end and supplied its citation (`deliberation=<chunkId>`). The resolution channel
had substantial fan-out in EX1, with one expected item among the 111 results.

### 3.4 Check B-2 — Natural-language questions through reverse lookup before S6

| Example | D-side search results | Hard | Easy | Outcome |
|---|---|---|---|---|
| EX1 | Catalog section_enums=0. `_extract_d_entities` returned zero sections, specs, TDocs, and resolutions. | [] | [] | No E context |
| EX2 | Selected the unrelated feature Beam Failure Detection/Recovery. It returned 15 sections and three specs (38.213/38.133/38.321), no TDocs, and no resolutions. | candidates_after_theta **0** | 677 candidates and 54 context items, all unrelated RAN1 #113–125 Rel-18/19 maintenance threads | No expected email in context |

Before S6, this configuration returned neither expected deliberation through reverse lookup.
The upstream D-side semantic search did not route the questions to the expected D sections,
TDocs, or resolutions.

<a id="4-판정-두-독해--하나로-뭉개지-않음"></a>

## 4. What the measurements verify

- **Did E hold, link, and supply the evidence for both examples?** Yes. The expected chunks
  were present (§3.1), their anchors cleared the relevant thresholds (§3.2), and injecting the
  expected D entities retrieved the relevant email through the real code (§3.3).
- **Did natural-language questions retrieve the expected context through the D-entity reverse
  lookup?** No, in the measured pre-S6 configuration. The upstream search missed the expected
  D entities, leaving reverse-looked-up E context (`_deliberation_context` and
  `_deliberation_threads`) empty for EX1 or unrelated for EX2 (§3.4). This result pertains to
  reverse lookup. Direct retrieval (`_deliberation_direct`) operates independently of D search.

The [anchor injection specification](design-spec/anchor_injection_spec.md) describes the
reverse lookup from D entities. On this path, what E can retrieve is bounded by what D retrieves,
so the upstream D-side semantic search limits recall.

- **Did direct E semantic search retrieve the expected deliberations from the questions?** Yes
  for both examples at the measured gate, with different evidence ranks (§3.1b). Direct retrieval
  does not go through the D-entity reverse lookup. With θ_E=0.5585 and `limit_cap=128`, neither
  tuned to the expected answers, both chunks were included in `_deliberation_direct`.
  **EX2 was `clean` at rank 3, and EX1 was `marginal` at rank 106.** This confirms evidence
  inclusion, with a separate check needed to establish answer synthesis. The exploratory
  top-20 cutoff in §3.1a does not describe the live gate. Direct retrieval preserves E⊥D
  because it adds no structural join and `ANCHORS` remains the only relationship between layers.

## 5. Decisions recorded with the evidence

1. **Assess inclusion for each retrieval path separately.** Direct email search included the
   evidence chunks for EX2 (rank 3) and EX1 (rank 106). The coverage of reverse lookup and
   the final answer synthesis are separate verification targets.
2. **Avoid tuning to the examples.** Do not manually change `domain_vocab` for these two
   questions, force D-side retrieval to pass them, or present manually assembled evidence as
   a SPECTRA result. See [[feedback_fixes_must_generalize]] and §0.6.
3. **Use direct retrieval from the question to E to supplement reverse lookup.** S6 uses the
   data-derived **θ_E = 0.558519** from §3.1 rather than an arbitrary threshold or one tuned to the
   two expected hits. It is the p99 of 10,000 cosine similarities between questions and random
   non-answer chunks, with the expected chunks excluded and an exceedance rate of at most 1% in
   the sample. Its safety cap, **`limit_cap = 128`**, reuses D-side `global_topk_p99`.
   CQ-5.8–5.12 returned **5/5 PASS** (`cq_direct_channel_results.json`), and the real pipeline ranks
   are recorded in `verification/e2e_direct_channel_result.json`.
4. **Keep the `marginal` and `clean` labels distinct.** With the θ_E floor and cap of 128,
   EX1 (score 0.641211) was `marginal` at rank 106, and EX2 was `clean` at rank 3 (§3.1b).
   The exploratory cutoff at 20 in §3.1a did not determine the live result. The live gate did not
   use answer wording or tune the threshold for these two examples. Evidence inclusion identifies
   a context item for the model, with answer synthesis assessed separately. The need for domain
   reasoning in §3.1a still explains the low rank of EX1. Search improvements for these questions
   were deferred until after E-7 F→O.

<a id="6-재현-실제-인프라-손합성-0"></a>

## 6. Reproduction on the running infrastructure

Checks A and A′ used the then-current remote `openai/text-embedding-3-small` encoder to search
`ran1_email_chunks` without a keyword filter (`filter null`). The Check A probe for EX1 used
answer wording. The rerun in §3.1a replaced it with question-only probes. A′ measured the top 20
for the entire question, three to four short concept phrases drawn from the question, and the
similarity distribution for 800 background chunks. Use these settings to interpret the historical
measurements, and use the current local encoder policy for new runs.

To reproduce reverse lookup, use `generate_answer.build_v3_retrieval_log` for natural-language
ingress and `deliberation_context.build_deliberation_context` for isolated context injection with
the D entities supplied directly. The [answer pipeline guide](../../../../../reference/scripts/capability/answer/README.md)
points to the canonical execution code.

- For the direct channel in §3.1b (S6), `01_direct_channel_theta.py` derives θ_E and writes
  `s6_direct_channel_manifest.json` (null distribution, provenance, and example ranks).
  `02_validate_direct_channel_cq.py` runs CQ-5.8–5.12 and writes
  `cq_direct_channel_results.json` (5/5 PASS). The end-to-end ranks come from
  `verification/e2e_direct_channel_result.json` (`generate_answer.build_v3_retrieval_log`
  to `_deliberation_direct`). EX2 was `clean` at rank 3, and EX1 was `marginal` at rank 106.
  The path did not use D. See the design specification `design-spec/direct_query_channel_spec.md`.

> The reported numbers come from the measured outputs named above. The workflow did not assemble
> evidence by opening corpus DOCX files directly or using grep or zipfile (§0.6).
