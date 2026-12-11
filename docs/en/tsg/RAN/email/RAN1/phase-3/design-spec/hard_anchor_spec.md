# E-3 hard anchors — RAN1 S1 design contract

**English** · [한국어](../../../../../../../tsg/RAN/email/RAN1/phase-3/design-spec/hard_anchor_spec.md)

> This document defines the inputs, generation rules, and validation for hard anchors.
> It covers document-layer embeddings, θ derivation, relevance, anchor fields, the
> model-call boundary, and competency questions (CQs).
>
> E-3 implements the hard path of op1, recovering implicit links between unstructured
> email deliberation and formal decisions. Its design uses the four anchor operations
> and the three deliberation-analysis tasks. The anchor contract is in
> [the E1 email ontology specification](../../phase-1/design-spec/email_ontology_specs(Email_thread).md)
> §5.2, §6.1, and §7.2.
>
> **Frozen D boundary.** Keep `ontology/schema/tdoc-ontology.ttl` unchanged.
> The new collection embeds only existing content from D nodes. It does not extend
> the D schema or TTL. Keep the E ontology separate in `ontology/schema/email-ontology.ttl`
> without `owl:imports` of the core. Approval to embed existing content directly
> does not change this schema boundary.

Current runs follow the input-generation consistency checks in §2.7. The original
populations, distributions, point counts, and chunk lengths describe that build.
Use current run records for measurements after the move to the local encoder.

---

<a id="0-이-spec이-확정하는-것-s0-갈림--결정"></a>

## §0. Design decision and contract scope

S0 §3 considered two ways to anchor email to Agreement or Resolution.

- **(a) Direct embedding.** Embed Agreement and Resolution content in a new D-side
  Qdrant collection. Compare email chunk vectors directly to it with cosine similarity.
- **(b) Indirect reachability.** Anchor email to TDoc and traverse D’s `REFERENCES`
  relationships in reverse, with no new embedding.

**Decision: direct embedding.** Recovering the reasoning around a formal outcome requires
identifying the specific agreement or disposition. An indirect email→Tdoc→REFERENCES→Resolution
path cannot distinguish among several Resolutions that reference the same TDoc. Direct
email-to-Resolution chunk cosine similarity ranks the intended target in one comparison.

1. A D-side embedding collection, `ran1_resolution_chunks` (§2).
2. Priorities and gates for three hard semantic channels and three metadata channels:
   meeting, agenda, and cr (§1).
3. Derive θ, the candidate admission floor, from measured distributions without
   hard-coding (§3 and §0.1).
4. Use multiple deterministic weak-supervision signals rather than semantic similarity
   alone (§4).
5. Require the six anchor fields, `state=candidate`, and a non-official source tier (§5).
6. Use a local encoder for embedding. Keep judgments and promotion outside E-3 (§6).

---

## §1. Channel and target priority from S0 measurements

E-3 targets the work left after easy explicit exact-match anchors
(`state=active`, relevance 1.0) in E-1 and E-2. The baseline had 7,510 threads without
anchors and no fine-grained anchors for any thread. Use the S0 signal distributions to
prioritize channels.

| Channel | Target collection | S0 best-hit distribution | Priority | Method |
|---|---|---|---|---|
| Email→**Tdoc** | ran1_tdoc_chunks (889,534 points) | Median 0.678, p90 0.816 | **PRIMARY** | Semantic search |
| Email→**Resolution** | New `ran1_resolution_chunks` (§2) | Median 0.608 measured in S4, s4_theta_derivation.json `signal.resolution.hist.stats.median` | **CORE** | Semantic search |
| Email→**Section** | ran1_ts_sections (2,070 points, 825/996 spec-section pairs = 82.8%) | Median 0.485, p90 0.587 | SECONDARY | Semantic search, θ, and stoplist |
| Email→**Meeting** | Neo4j (60 nodes) | — | Auxiliary | Deterministic metadata match on bracketId meeting tag |
| Email→**AgendaItem** | Neo4j (6,439 nodes) | — | Auxiliary | Deterministic metadata match on agenda tag |
| Email→**CR** | Neo4j (10,715 nodes) | — | Auxiliary | Deterministic citation match of bracketId TDoc number to CR.tdocNumber |

- **Tdoc is the primary semantic channel.** The high-signal, large corpus supports
  finding explicitly cited TDoc numbers for validation and discovering related TDocs
  that the email did not cite.
- **Resolution is the core implicit-link channel.** The new embeddings (§2)
  directly connect email to the decision relevant to its reasoning or background.
- **Section is secondary.** The S5 inventory grouped 3,942 Section nodes into 996
  distinct (spec, sectionNumber) pairs, of which 825 (82.8%) were embedded. The
  remaining 171 could not generate semantic anchors. Under §8 and §0.6, distinguish
  unembedded sections from evidence of no anchor. Generic sections such as abbreviations
  and rate matching attract unrelated matches near 0.42, so use θ and a noise-section
  stoplist (§3).
- **Meeting and AgendaItem are deterministic auxiliary channels.** These nodes are
  not rich text embedding targets. Match the email metadata, such as the
  `[RAN1#90bis]` bracketId meeting tag or an agenda item tag.
- **CR is a deterministic citation channel.** Normalize TDoc numbers such as
  `R[1-5]-\d{6,7}` in the email payload’s `bracketIds` to uppercase and compare
  exactly with CR.tdocNumber. The measured keys were 10,715/10,715 distinct,
  zero ambiguous, zero null, and all carried the R1- prefix (EP-1).
  E-6 S0 found 4,211 distinct cited CRs but only 313 anchored, revealing existing
  citation evidence lost without a channel. E-6 uses the channel to determine
  whether a (thread, CR) edge exists, not to rank by relevance (§4.2).
  Local evidence: `logs/tsg/RAN/email/RAN1/phase-3/verification/cr_channel_s1_probe{,_addendum}.json`.

---

## §2. D-side embedding collection `ran1_resolution_chunks`

### §2.1 Measured population, including the S0 §3 correction

- The distinct embedding population is **24,710 Resolution nodes**.
  In Neo4j, every Agreement is also labeled Resolution. Breakdown: 21,058
  `AGR-` (all dual-labeled), 2,703 `CON-` (Conclusion), and 949 `WA-`
  (Working Assumption). There are zero Agreement-only nodes.
- Use one collection and distinguish Agreement through the `isAgreement`
  payload flag (§2.4). Two collections would embed the same 21,058 nodes twice.
- Content totals **14,256,210 characters**, with average 576.9 and maximum 29,178.
  There were 36 records over 8,000, 14 over 12,000, and zero over 30,000 characters.

### §2.2 Stable identifiers across reloads

- The **anchor entity_URI foreign key is `resolutionId`**. It is derived from content,
  reproducible after a reload, and was non-null and distinct across all 24,710 nodes.
  Agreement nodes have no `agreementId` or `id` property. Neo4j internal elementId
  is unstable across reloads and unsuitable as a persistent key.
- Set `chunkId = resolutionId + "#" + str(i)` for a zero-based chunk index i.
  Single-chunk nodes use `#0`.
- Set `point_id = int(md5(chunkId).hexdigest()[:16], 16)` as in E-2 and the
  shared D convention.

### §2.3 Reuse the chunker, encoder, and parameters

Use the E-2 and D shared embedding conventions rather than introducing a separate
chunker or encoder.

- Use `split_giant_section_v2(target=2000, overlap=100, hard_max=7500)` and
  `count_tokens` from `scripts/common/common/chunker.py` with the
  `BAAI/bge-m3` tokenizer. Most nodes average 577 characters, about 152 tokens,
  and fit in one chunk. S5’s one multi-chunk record and max tokenLen of 7,016 were
  measured in the historical remote space. The §2.7 projection recalculates counts
  and lengths for the current local model. Splitting uses encoder tokens, not characters.
- Use locally encoded `BAAI/bge-m3` vectors (1024 dimensions, Cosine). The documented
  embedding execution uses the host GPU (§2.3).
- BATCH is 64 with GPU microbatches of 4. Local embedding has no per-token fee
  (`est_cost_usd` 0.0).

<a id="24-payload-스키마-앵커cq가-소비"></a>
### §2.4 Payload used by anchor generation and CQ validation

| Field | Source or value | Purpose |
|---|---|---|
| `resolutionId` | Neo4j resolutionId | Anchor entity_URI foreign key and KEYWORD index |
| `chunkId` | `resolutionId#i` | Chunk identity |
| `isAgreement` | Whether the prefix is AGR- (dual label) | Distinguishes Agreement, Conclusion, and WA. The implementation uses a BOOL index rather than KEYWORD. |
| `resolutionType` | AGR / CON / WA / DOC | Filter by type. DOC denotes current source records with `resolutionScope=document_disposition`. |
| `text` | Resolution.content chunk | Original text for embedding and spot checks |
| `charLen` / `tokenLen` | Chunk lengths | Check multi-chunk cases and quality. |
| `resolutionScope` | Scope of the source Resolution | Preserve scope values such as document_disposition. |

### §2.5 Cost and point estimate using S3 `--estimate`

- Sampling with shared `count_tokens` measured 0.2640 tokens per character, yielding
  an estimate of 3,763,234 tokens.
- Local embedding has zero service cost. **$0.0753** was an estimate when the remote
  encoder cost $0.02 per million tokens.
- S5 measured **24,713** points, 24,710 plus three extra chunks from one multi-chunk record
  (resolution_embed_run.log), within the estimate of 24,710–24,830. The approximation
  that all records over 8,000 characters would be split did not match the measured run.
  The actual rule is the 7,500-token hard_max in §2.3.

### §2.6 Idempotency

- The deterministic md5-based point_id allows an upsert to overwrite the same point
  for the same inputs without duplicates.
- For changed or deleted content, use §2.7’s whole-generation reconciliation to verify
  which vectors are reused or recalculated and which stale points are removed.

<a id="27-현행-원천-generation-정합화"></a>
### §2.7 Reconcile changes in input generation

The five WG entry points `qdrant/01_load_resolution_chunks.py` use the common implementation
in `scripts/common/common/resolution_vectors.py`. `--estimate` calculates the full expected
projection of the current KG. Loading follows this contract:

1. Validate Resolution IDs, text, Agreement classification, and collection vector-space declaration.
2. Save complete payloads and vectors from points to change or remove in a compressed journal.
3. Reuse vectors for byte-identical text and encode new text with the pinned local encoder.
4. Verify every expected point’s identity, text, and lengths. Confirm that the input
   is still the same KG generation before removing stale points.
5. Check the final complete identifier set and text. Record whether a repeat run would change zero points.

Execution records under `logs/common/RAN1/verification/ontology-system-review/resolution-vectors/`
contain the input SHA, pre-change backup SHA, and complete comparison. The §2.1 and §2.5 figures
reflect the archived build. Use execution records to confirm the current population.
After updating the source Resolution text, run the common entry point with
`--anchors-only --apply` to rerun all email chunks against the current Resolution vectors.
It applies E-3 top-k, tie-breaking, and the measured Resolution threshold policy, then
replaces the candidate links and scores in WG-specific transactions. Preserve the old links
and input payload and vector hashes before replacement. Other channels are untouched.
The cutoff is a retrieval setting, not an answer-accuracy measure.
Regression coverage is in `scripts/common/ontology/test_resolution_vectors.py`.

---

## §3. Derive θ for candidate selection

θ is the channel-specific **candidate admission floor**. A best-hit cosine below θ is
noise for this retrieval rule and remains outside the candidate set. The method is fixed
here, while S4 derives the values from measured data and S5 records them (§0.1).

1. During the complete S4 candidate-generation pass, collect best-hit score histograms
   for Tdoc, Resolution, and Section.
2. **Negative control.** Search each email chunk against topically mismatched targets,
   for example by shuffling meetings or subjects, to estimate the noise-floor distribution
   for each channel. Section’s generic abbreviations or rate matching hits near 0.42
   are examples of this background.
3. **Set channel θ to the p95 of the measured noise floor.** This percentile describes
   the tail of the control distribution, and does not estimate candidate precision
   or the posterior probability that a surviving hit is noise. If the signal distribution
   is bimodal, choose the higher of this value and the valley between the peaks.
4. Derive θ_Tdoc, θ_Resolution, and θ_Section separately. S0 already measured different
   channel medians, including 0.678 for Tdoc and 0.485 for Section.

**Section stoplist.** For low-information sections that attract unrelated hits despite θ,
including headings about abbreviations, definitions, references, or rate matching, use
a stoplist derived by counting frequent false hits in S4. Freeze the measured list in S5
rather than hard-coding titles in advance.

**Coverage reporting.** In S5, semantic anchoring was possible for 825/996 Section pairs
(82.8%) by spec and sectionNumber. Report the 171 unembedded pairs as unavailable for
candidate generation (step3_measured_results.md §6), not as confirmed cases with no anchor.

---

## §4. Weakly supervised relevance using deterministic signals

**S0 §4 evidence.** Of 99 chunks whose bracketId contained a TDoc reference, semantic top-5
returned the cited TDoc for only 16.2%. The top semantic hit was often a different but
related TDoc, such as a summary or report. Use candidate rather than active hard seeds,
and store deterministic corroboration rather than treating the semantic score as conclusive.

**E-3 candidate relevance.**

- `relevance_score = semantic best-hit cosine` in [0,1], with only hits at or above the
  channel θ retained. It is the primary candidate signal, and hard relevance is less
  than 1.0, distinguishing it from easy relevance (§5).
- Preserve corroboration as structured data (§5 `corroboration`), not a weighted scalar.
  Arbitrary weights would violate §0.1. Any later data-derived combination for promotion
  belongs to E-4.

**Rule-based corroboration without an LLM.**

| Signal | Definition | What it supports |
|---|---|---|
| `bracketId_match` | A TDoc number in the email bracketIds matches the tdocNumber of a semantic top-k hit. | Strong citation recovery check |
| `meeting_match` | An email meeting tag (bracketId `[RANx#nn]`) matches the target’s MADE_AT Meeting. | Meeting and time alignment |
| `subject_overlap` | Jaccard similarity between normalized subject tokens and target title/content tokens. | Topical alignment |
| `bracketId_tdoc_direct` | A cited TDoc number exists as a Tdoc node, independently of the easy path and across threads. | Citation lookup |

Calculate the signals by matching the email metadata that E-1/E-2 extracted
(bracketIds, meetingAnchors, subject) to the target payload. A rule-based comparison
does not need an LLM or OpenRouter judgment (§6).

### §4.1 Total ordering for tied best hits

**Measured problem.** The same document can be resubmitted under different TDoc identifiers.
For example, the records `R1-2001755-002` and `R1-2004081-002` had the same vector
SHA prefix `c8cd403fb7f2` and title, including the typo. Identical vectors produced bitwise
identical best-hit scores (top1−top2 = 0.0), with two to five hits in tied groups.
Scores alone did not define an order. Relying on `hits[0]` (Qdrant response order)
changed 11 of 684 surviving anchors (1.6%) in a 500-chunk sample. The population rate
was not measured. Determinism therefore requires a rule-based total order.

**Tied group.** Include only hits with the score exactly equal to the best score.
Every observed nondeterministic case had a gap of 0.0. Scores in the same response
do not require a floating-point round-trip, so `==` suffices. A tolerance could reorder
different scores, which would violate the semantic-first priority in §1.

**Selection keys, stopping at the first difference:**

1. `bracketId_match` — True first, when the email bracketIds cite this hit’s tdocNumber.
2. `meeting_match` — True first, when the hit’s meeting matches the email meeting tag.
3. `subject_overlap` — descending subject-to-title Jaccard similarity, with N/A last.
4. `entity_URI` — ascending lexicographic order to break remaining ties.
5. Qdrant **point id** — distinguishes different chunks of the same entity_URI. It
   completes the formal order without changing the resulting anchor.

**Check ①: test that the order resolves all measured ties.** A total order requires
a unique minimum `tiebreak_key` in any tied group. One key collision would make
`min()` depend on input order again. On the CQ-3-9 sample of 500 chunks (SEED 1729)
and three channels (tdoc/resolution/section), 79 tied groups had zero key collisions.
The first separating keys were bracket 5, meeting 2, subject 3, `entity_URI` 65,
and point id 4. Without the fourth key, 65 of 79 groups would remain unresolved.
The probe `scripts/tsg/RAN/email/RAN1/phase-3/verification/e3_tiebreak_totalorder_probe.py`
has no graph writes and assembles signals through the same path as the generator’s
`run()`. This verifies the observed sample only. S4 checks repeatability separately
with CQ-3-9’s zero missing/unexpected criterion and measures the population tie rate.

**Check ②: test that corroboration selects the supported hit.** Of the 11 overwrites
observed, meeting resolved two, bracket resolved two, and subject resolved two.
For example, an email reference to `[R1-2108265]` accompanied a tie in which the
faulty code chose the uncited `R1-2108264` (bracket_hit True versus False,
subject Jaccard 0.2632 versus 0.2273). The checked rule recovered `R1-2108265`.

**Relationship to §4.** The rule uses corroboration only as a selection order within
exact ties. `relevance_score` remains the raw best-hit cosine. No weight raises or lowers
the score, and hits with unequal scores cannot change order. Later scalar fusion for
promotion remains separate E-4 work under §4.

### §4.2 Relevance constants for meeting, agenda, and cr

Deterministic channels do not perform semantic search and have no continuous relevance
distribution. The rule documents the existing meeting and agenda practice from S4-b
(Phase-3 README, step3_measured_results.md §4) and the new cr channel.

- **Derive the constant** using `relevance_score = round(agree/total, 6)`,
  the proportion of full-run S3 results that agree with the top-ranked semantic tdoc
  hit for that channel. Compute it from measurements rather than hard-coding it (§0.1).
  If `total==0` or `agree==0`, report the channel as unsupported and continue other
  channels. Clamp a value of 1.0 to 0.9999 to stay in the hard relevance range.
- **Measured constants:** meeting **0.145841** (33,503/229,722), agenda **0.183778**
  (1,799/9,789), and cr **0.000425** (11/25,894).
- **Interpreting cr.** Meeting and agenda check top-hit membership in a meeting
  (a set-level match). cr checks top-hit identity of a specific document, a stricter
  comparison. The lower rate does not indicate less precise citation matching.
  The deterministic foreign key was unique and unambiguous. E-6 uses cr to check
  existence of a (thread, CR) edge. E-5 hard context uses only the three semantic
  channels (θ_approve in anchor_injection_spec.md), so this constant does not affect
  their inclusion or promotion. Do not substitute a different value because it
  appears more plausible.
- **Stored evidence.** Deterministic links retain `match_key`, the matched string,
  instead of the `corroboration` structure. This is the preexisting meeting/agenda
  convention. θ applies only to semantic channels (E-4 CQ-4-10 now includes cr).

## §5. Six-field hard anchor and its state

Phase-1 §5.2 defines the authoritative anchor contract. E-3 hard links form
`L ⊆ E × D`. Semantic scoring comes first. A seed has `state=candidate` and
`relevance_score<1.0` in anchor lifecycle (A).

| Field | E-3 hard value |
|---|---|
| `entity_URI` | Target D Neo4j identity: Tdoc(tdocNumber), **Resolution(resolutionId)**, Section(sectionId), Meeting, AgendaItem, or CR(tdocNumber as stored, observed uppercase). |
| `context_chunk_id` | Source E Qdrant chunkId in `ran1_email_chunks`. |
| `relevance_score` | Raw best-hit cosine at or above θ and **<1.0** for semantic channels. Use the §4.2 constant for deterministic channels. Keep corroboration separate. |
| `temporal_validity` | Staleness window for E-4. E-3 records only creation metadata. |
| `source_tier` | **Email is semi-official or informal, never official.** Enforce this during the build. |
| `state` | **candidate** for every hard seed, distinct from active easy anchors. |
| `corroboration` | Structured §4 deterministic signals, such as bracketId_match, meeting_match, and subject_overlap. |

**Storage mapping confirmed in S2** (Phase-1 §4.2). The hard relationship is
`(:EmailMessage {id = source chunk payload.messageId})-[:ANCHORS {state:'candidate', six fields + corroboration}]->(D node)`.
S3 and S4 match on `id`, whose value is payload messageId. The recorded KG run had matching
non-null `id` and `messageId` fields for 204,236/204,236 nodes. The E endpoint is the
EmailMessage node. Chunks are not KG nodes, and their granularity is preserved in the edge
property `context_chunk_id`. Existing `IN_THREAD` edges (204,236 measured) support thread
aggregation with no separate edge. Hard MERGE keys do not conflict with E-1 thread-level
easy anchors, which do not have this chunk key. The MERGE key is
`(context_chunk_id, entity_URI)` (§7).

**Separate lifecycles (§6.1).** (A) tracks anchor confidence from candidate through
provisional, active, stale, and retired. (B) tracks outcomes from FFS through consensus
and resolved as part of E-6 deliberation characterization. E-3 creates candidate
seeds for (A). E-4 owns promotion and active→stale transitions based on temporal
expiry or TDS ≥ θ_drift.

**Build-time integrity.** Require all six fields, a source_tier other than official,
state=candidate, relevance<1.0, a real D node for entity_URI, and a real email chunk
for context_chunk_id. The loader aborts on violations, and §8 CQs verify again.

---

## §6. Model-call boundary

- **E-3 input processing.** The local `BAAI/bge-m3` encoder on the host (§2.3)
  embeds `ran1_resolution_chunks` and supports email-chunk semantic search.
  Calculate corroboration using deterministic rules. The E-3 scope requires no
  separate approval for those local operations.
- **Outside E-3.** Candidate-to-active promotion, scalar weighting of weak signals,
  and outcome characterization belong to E-4 or later. The design requires explicit
  user authorization for Claude-direct model involvement
  (critical_no_auto_openrouter). E-3 itself uses no LLM judgments, only embedding
  and deterministic signals to produce candidate seeds.

---

## §7. Idempotency, WG independence, and script headers

- **Idempotency.** The embedding point_id `int(md5(chunkId)[:16],16)` (§2.2 convention)
  upserts the same point for the same chunk. A hard seed uses the
  `(context_chunk_id, entity_URI)` key and MERGE rather than CREATE, preventing
  duplicate edges when rerun on the same keys (§3.5).
- **Repeatable keys.** MERGE guards against duplication for keys it receives, but
  cannot ensure the keys repeat. A different tied best-hit entity_URI produces
  a new key and may add an anchor. §4.1’s total order is therefore required in
  addition to idempotent writes.
- **Step R, required reset for a rerun.** Before rerunning S3–S4 for the applicable
  hard channels (tdoc, resolution, section, meeting, and agenda), run
  `00_reset_hard_anchors.py` as a prerequisite. Stale keys would otherwise bias θ
  and break CQ snapshot expectations. Batch-delete only anchors with
  `channel ∈ HARD_CHANNELS`. Keep easy exact matches and provisional contact
  reconciliation anchors ([anchor health contract §3-5](../../phase-4/design-spec/anchor_health_spec.md)).
  The first build does not need the reset. See Step R in the Phase-3 README.
- **Preserve a key already held by a semantic anchor.** 10,671 of 10,715 CR nodes
  also carry the Tdoc label. The measured semantic tdoc edges already used the same
  `(context_chunk_id, entity_URI)` key for **11** pairs. The cr generator uses MERGE
  with **ON CREATE SET** only, preserving existing semantic scores and corroboration
  rather than replacing them with a constant. The probe found zero separate :Tdoc
  nodes sharing an eligible CR.tdocNumber and zero duplicate global tdocNumber values.
  The endpoint is the same, not a second target. Evidence:
  `cr_channel_s1_probe{,_addendum}.json`.
- **WG independence (§5.3).** This specification covers RAN1. RAN2–5 use their own
  `ran{N}_resolution_chunks`, Neo4j instances (ports 7688–7691), and WG-specific
  entry points. RAN1 is a quality reference rather than a template to copy mechanically.
  Share the chunker, encoder, and point_id convention while keeping data, collections,
  and anchors WG-specific.
- **Script headers (§4.2).** For new Resolution embedding and hard-anchor scripts,
  use shebang, docstring (first line `<filename> — <purpose>`, followed by
  `Spec:`, `Ontology:`, `Cycle:`, `배경:`, `사용:`, and `LLM 호출:` for embedding
  only and no judgments), `from __future__`, `__version__`, and imports.
  Run `audit_script_header.py --new-only --strict`. Do not use an `_vN` filename suffix.

---

## §8. S4 competency-question gate

After S3, E-3 completion requires all CQs to pass (§3.5). Results must include
self-evaluating JSON outputs and comparisons from direct remeasurement. A failure
or missing result is not a pass.

| CQ | Check | PASS criterion |
|---|---|---|
| CQ-3-1 | Resolution embedding population | Distinct VDB resolutionId count exactly matches Neo4j Resolution (24,710 in the recorded scope). Point totals include multi-chunk overflow and are recorded separately with reasons. |
| CQ-3-2 | Dual-label payload flag | Distinct resolutionId with `isAgreement=true` matches Agreement∩Resolution (21,058). Count distinct IDs, not points. S5 measured one multi-chunk record with three extra points, differing from the S2 estimate of 36 records. |
| CQ-3-3 | Embedding integrity | Dimension matches the declared space (`BAAI/bge-m3` 1024) with Cosine, embed_failed = 0, and max_token ≤ 7,500. |
| CQ-3-4 | Six hard anchor fields | All six fields exist, source_tier is not official, state is candidate, and relevance <1.0. |
| CQ-3-5 | Valid entity_URI | Every target is a real D node, with no dangling references. Use exact predicates for each channel. For cr, use `t:CR AND t.tdocNumber = entity_URI` as stored. |
| CQ-3-6 | Valid context_chunk_id | Every anchor’s source is a real chunk in `ran1_email_chunks`, with zero orphans. |
| CQ-3-7 | Separate easy and hard | Distinguish them by channel presence: hard has a channel and easy does not. No channel-bearing hard link has an easy-only signature (relevance 1.0 and E-1 endpoint), and the easy count is preserved. State snapshots age out because E-4 can make easy stale and contact anchors are provisional. Use invariants instead, as in E-CQ3-5. |
| CQ-3-8 | Evidence for θ | Each channel has a derivation record from the measured distribution and negative controls, with no hard-coded θ. |
| CQ-3-9 | Deterministic corroboration and selection | Rule-based recomputation agrees without LLM use, and the best hit repeats under §4.1’s total order (zero missing/unexpected for the tie-group rederivation sample). |
| CQ-3-10 | Coverage interpretation | Report that 171 pairs were unembedded (825/996, 82.8% in S5) and leave anchor absence unproven for them. |

- For KG/VDB symmetry, distinct resolutionId in VDB equals distinct Resolution in KG,
  with zero symmetric difference. Record the count and cause of any extra chunks per entity.

---

## §9. Keep TSG_RAN plenary and RP-WID separate (EP-1)

- This contract covers RAN1. Extensions to other WGs must also keep TSG_RAN plenary
  email and RP-WID disconnected (§0.4 EP-1). Hard entity_URI keys target only collected
  D data: TS, TR, CR, TDoc, Resolution, Meeting, and AgendaItem. Even if a plenary
  email references RP-WID, the RP-WID node has not been collected as an anchor target.

---

## §10. Prepare S2 and record the design decisions

Adapt the 24 E-scoped S2 checks (H1–H4, V1–V7, V8, D1–D9, X1–X3) rather than copying them
without context. This specification provides evidence as follows:

- **H (high-level):** The new collection and anchors preserve the frozen D boundary
  and support anchor operations and deliberation analysis (§0 and introduction).
  As in E-2, H1–H3 identify the absence of an E-specific comparison benchmark as a
  candidate exclusion from this scope.
- **V (verification):** Population (§2.1), key (§2.2), shared parameters (§2.3),
  and CQs (§8) are measurable and reproducible.
- **D (design):** θ is data-derived (§3). Weak supervision is deterministic (§4),
  with six anchor fields (§5), a model-call boundary (§6), and idempotency (§7).
- **X (cross-cutting):** WG independence (§7) and EP-1 (§9).

Two engineering decisions follow from the evidence and architecture:

1. **Generate before deriving θ; prune in S4.** Since θ derives from the data (§0.1),
   S3 generates the complete candidate set with raw best-hit relevance and no cutoff.
   S4 measures a cutoff for each channel, prunes, and finalizes the candidates.
   Applying θ in S3 would require choosing it before measuring the needed distribution.
2. **Include Section as a lower-confidence candidate channel.** All E-3 anchors are
   candidates with relevance below 1.0, which can express different levels of evidence
   (§5). For Section (median 0.485), retain only results that pass θ from the negative-control
   p95 and the stoplist (§3). Excluding the whole channel would reduce coverage beyond the
   known unembedded pairs. E-4 promotes existing candidates rather than discovering
   an omitted channel, so keeping the surviving candidates in E-3 is appropriate.

These decisions are reversible engineering defaults based on measured θ and the candidate
architecture, not new decisions about irreversible, external, or policy actions. Before
starting S2/S3, revise either default if the user chooses a different design.

---

## Changelog

- **E-3 S1:** Recorded the decision to embed Resolution directly in
  `ran1_resolution_chunks`. Defined data-derived θ, deterministic weak supervision,
  six anchor fields, the LLM boundary, and CQ gates.
- **E-3 S2:** Updated CQ-3-1 and CQ-3-2 to count distinct resolutionId instead of
  points after measuring 36 multi-chunk cases, 34 AGR-. Confirmed §5’s
  EmailMessage.messageId endpoint, `context_chunk_id` edge property, and IN_THREAD
  aggregation.
- **E-3 S5:** Corrected Section coverage to the (spec, sectionNumber) unit
  (825/996 = 82.8%, 171 unembedded), replacing the node-based estimate of
  2,070/3,942 ≈53% and 1,872 unembedded. Recorded one multi-chunk record, 24,713
  points including three extra, and max tokenLen 7,016 (§1, §2.3, §2.5, §3,
  CQ-3-2 and CQ-3-10). Documented the BOOL index on isAgreement (§2.4),
  the measured S4 Resolution median (§1), and the corrected EmailMessage match
  field `id` (§5), whose value is payload messageId. Both fields were non-null
  for 204,236 nodes. Corrected gate sections from §9 to §8 in §1 and §3.
  Evidence: resolution_embed_run.log, theta_prune_run.log, cq_anchor_results.json,
  and step3_measured_results.md.
- **Gate replay counterexample:** Added §4.1’s order of bracket, meeting, subject
  Jaccard, and lexicographic entity_URI. Bitwise ties from resubmitted documents
  with identical vector SHAs made `hits[0]` nondeterministic, changing 11 of 684
  sampled surviving anchors. §7 distinguishes idempotent MERGE from key
  reproducibility. CQ-3-7 checks preservation rather than state snapshots, and
  CQ-3-9 checks target selection repeatability. Local evidence:
  `logs/tsg/RAN/email/RAN1/phase-3/verification/`.
- **Total-order test:** Verified 79 tied groups and zero `tiebreak_key` collisions
  across 500 seeded chunks and three channels. First differentiating keys were
  bracket 5, meeting 2, subject 3, `entity_URI` 65, and point id 4. This demonstrates
  the importance of lexicographic order as the fourth key for the sample.
  Evidence: `scripts/tsg/RAN/email/RAN1/phase-3/verification/e3_tiebreak_totalorder_probe.py`.
- **A-1 disposition after the E-6 S0 recall gap:** Added deterministic cr to §1
  (10,715/10,715 keys distinct, zero ambiguities, all R1-). §4.2 recorded the
  auxiliary relevance rule `round(agree/total, 6)`, including the historical
  restriction to 0<rel<1, which had been documented in the README and measurements
  but not in the specification. cr’s constant 0.000425 (11/25,894) uses a stricter
  document-identity comparison. Its E-6 role is edge existence, not E-5 context.
  §5 added CR tdocNumber as stored and the deterministic relevance case. §7 preserves
  11 preexisting semantic tdoc keys with ON CREATE SET and confirmed zero duplicate
  endpoints. §8 CQ-3-5 specifies channel-dependent matches, and §0 updates two
  deterministic channels to three. Local evidence:
  `logs/tsg/RAN/email/RAN1/phase-3/verification/cr_channel_s1_probe{,_addendum}.json`
  and `logs/tsg/RAN/email/RAN1/phase-6/s0_cr_anchor_recall.json`.
