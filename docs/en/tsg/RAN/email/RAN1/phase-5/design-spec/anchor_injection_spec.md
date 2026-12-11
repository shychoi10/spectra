# E-5 query-time email context — RAN1 S1 design contract

**English** · [한국어](../../../../../../../tsg/RAN/email/RAN1/phase-5/design-spec/anchor_injection_spec.md)

> This contract specifies where the answer pipeline adds email context, how it looks up
> anchors, which states and channels it includes, how it orders results, and how it
> fetches and cites evidence. It also defines the provenance and CQ checks.
>
> The design draws on the four anchor operations and three email-analysis tasks.
> E-5 implements op4, which retrieves context at query time by following graph
> relationships. It follows the separation of the data layers and lifecycle monitoring.
> Sections §1–§6 define op4, and [email_layer_plan.md](../../../email_layer_plan.md) §1
> and §4 describe its place in the build. See
> [the E1 email ontology specification](../../phase-1/design-spec/email_ontology_specs(Email_thread).md)
> §6 and `ontology/schema/email-ontology.ttl` lines 70–92 for the six anchor fields.
> The E-4 [anchor health specification](../../phase-4/design-spec/anchor_health_spec.md)
> §3 and §4 and `scripts/tsg/RAN/email/RAN1/phase-4/neo4j/05_theta_manifest.py`
> define the source of θ.
>
> **Read-only boundary.** The D core `ontology/schema/tdoc-ontology.ttl` and E schema
> `ontology/schema/email-ontology.ttl` remain unchanged. E-5 reads `ANCHORS` relationships
> and email chunk payloads into the answer retrieval log without writing nodes,
> relationships, or schemas. E-3 creates anchors and E-4 manages state transitions.

---

## §0. Scope and design rationale

### §0.1 Mapping from S0 inputs

| S0 §8 input | Contract |
|---|---|
| 1. Add context after retrieval and before synthesis, with no added LLM call. | §1 |
| 2. Select only active easy anchors and qualifying candidate hard semantic anchors. | §3 |
| 3. Join by chunkId and fetch by payload filter. | §2 and §5 |
| 4. Reuse θ from the E-4 manifest without hard-coding it. | §3.3 |
| 5. Document the four adaptations. | §0.2 |
| 6. Label semi-official context and separate it from D normative citations. | §6 |
| 7. Implement four required gate changes. | §7 |
| 8. Keep the lookup read-only without transitions or anchor creation. | §9 |
| 9. In S2, confirm θ output format, top-k, recency, and citation scheme. | §12 |
| 10. Keep TSG_RAN and RP-WID disconnected (EP-1). | §10 |

### §0.2 Four adaptations of the baseline op4 operation

The baseline distinguishes the required order and formulas from illustrative constants and
implementation choices. This contract derives its values from measurements. The table
identifies adaptations supported by measurements or architecture.

| ID | Baseline operation | Adaptation | Evidence or architecture | Basis |
|---|---|---|---|---|
| B1 | Step 1 uses entities from a formal query result. | Assemble entities from D retrieval records and catalog lookups. | D uses Neo4j and Qdrant rather than an RDF triplestore, so SPARQL is not used. | Keep schemas independent (Phase-1 specification §0.C) and do not reuse illustrative values. |
| B2 | Step 2 selects `active` only, optionally including provisional links. | Easy is active-only. Hard semantic channels admit `candidate` with relevance ≥ θ_approve. | There were zero active hard anchors in S0 §2. Promotion was deferred pending authorization for LLM use. Selecting only active links would omit message-level deliberations. | Expand optional inclusion and derive the cutoff from data. |
| B3 | Steps 3–4 return unstructured sources directly, with minimal model generation. | Inject original chunks with source_tier and chunkId labels. Check deterministic retrieval and provenance through grounding and citation gates. | The design records a Claude-direct D answer synthesis route (§0.6), rather than a plain no-LLM return. | Verify citations at synthesis while preserving the retrieved evidence and deterministic selection. |
| B4 | Step 3 sorts on `state>tier>relevance>recency`. | Preserve the rule. With a uniform semi-official tier and easy relevance fixed at 1.0, only state, hard relevance, and recency distinguish results. | Single tier and constant easy relevance were observed in S0 §2. | The comparator is unchanged; tied keys are documented. |

The informal-to-active promotion exceptional case belongs to E-4 op3. E-5 reads state and
relevance without modifying or recomputing them. Lifecycle monitoring in op2 and op3 owns
those updates. Do not adopt illustrative weights such as w₁–w₄ or state_weight 1.0/0.6/0.2.
The four-key lexicographic ordering in §4 needs no weighted sum.

---

## §1. Integration point and timing

**§1.1 Single integration point.** Inside `scripts/capability/answer/answer_pipeline/generate_answer.py`,
`build_v3_retrieval_log(q, out_path, question_text="")` (line 101 in the design baseline) adds
two sibling blocks, `_deliberation_context` for hard chunks and `_deliberation_threads` for easy threads.
The blocks are added after the D results are assembled into the v3 log and before the log is
written to out_path. See §9.3 for separate budgets and §5.1 and §5.1b for schema details.
`generate_answer.py` assembles existing retrieval records and catalog lookups.
`retrieve.py` provides vocabulary and catalog lookup helpers. Merge E context at that same
assembly point.

**§1.2 Query-time only.** Do not pre-inject search context or prepare the context cache during
the build. For each query, follow email anchors from that query’s D results. With the same
inputs, §4 defines repeatable ordering and excludes nondeterministic reranking.

**§1.3 Zero added LLM calls.** Reverse lookup, θ filtering, ordering, and fetch are deterministic.
The design reuses the existing §0.6 synthesis path, to which E-5 supplies
`_deliberation_context` as additional input.

**§1.4 Isolated degradation.** With no E anchors, `_deliberation_context: []` leaves
D-only answering available (§11, CQ-5.7). If Neo4j or Qdrant is unavailable, emit
`{"status":"unavailable", ...}` for the affected context block and keep D answering available.
Hard Qdrant fetch and easy Neo4j lookup fail independently, and the direct-channel results
are preserved. If the shared manifest or Neo4j driver is unavailable, include diagnostics in
both reverse-lookup blocks.

---

## §2. Reverse lookup from D to E

**§2.1 Direction.** Starting with the formal results, follow **incoming ANCHORS** for each
returned D entity. In `(email:EmailThread|EmailMessage)-[a:ANCHORS]->(d:D entity)`,
find a and email from d.

**§2.2 D keys.** Eligible identifiers include Tdoc (tdocNumber), Resolution, TS/TR Section,
and Spec or Feature entity_URI. Hard anchors link EmailMessage to Tdoc, Resolution, or Section.
Easy anchors link EmailThread to Spec. Follow only D nodes present in the actual results.

**§2.3 Chunk join.** Hard `context_chunk_id` equals Qdrant `ran1_email_chunks.chunkId`.
Its current form is `{sha1(threadKey)[:16]}#{sha1(msg_id)[:12]}#{chunkIndex}`
([email_vdb_specs.md](../../phase-2/design-spec/email_vdb_specs.md) §5.1).
`fd8c06009edd83c5#5#3` is a measured example from a collection loaded using the old
positional key. Fetch original `text`, `subject`, `sentDate`, `senderKey`, and
`roundNum` by filtering on payload `chunkId`, not Qdrant’s point ID (S0 §3).

**§2.4 One-hop scope.** The baseline allows one- or multi-hop lookups. RAN1 E-5 follows only
ANCHORS directly attached to the D result. Expanding through neighboring D nodes may
inflate the context and dilute relevance, so it is a later design decision (§12).
One hop already covers the representative flow that directly retrieves three anchors
for an R1 entity.

---

## §3. Selection by state, channel, and θ

**§3.1 Easy channel (NULL, EmailThread→Spec).** Include only `active` links.
Exclude `stale` and `retired`. All easy links have relevance 1.0, so that key does not
distinguish them (§0.2 B4).

**§3.2 Hard channel (EmailMessage→D).**

- **Three semantic channels (tdoc, resolution, section).** Include `candidate` when
  `relevance_score ≥ θ_approve[channel]` (§3.3). In the S0 §2 measurements, no hard
  links were active. This is the available route for message-level context (§0.2 B2).
  Candidates are labeled **provisional deliberation**, not normative evidence (§6.2).
- **Three deterministic channels (agenda, meeting, cr).** The agenda and meeting scores
  range from 0.15 to 0.18, and the later cr score is 0.000425. They represent structural
  or citation matches via match_key (E-3 specification §4.2). Explicitly exclude them
  from deliberation context even though the semantic cutoff would drop them. Structural
  navigation is a future design decision (§12).

**§3.3 Derive θ from data.** Reuse the channel-specific values emitted by E-4
`05_theta_manifest.py`; do not recompute the cutoff or hard-code relevance thresholds
(§11 CQ-5.2). Read `theta.approve.<channel>.theta` from
`logs/tsg/RAN/email/RAN1/phase-4/s3_theta_manifest.json` (S2 decision,
[current email design and CQ contract](anchor_injection_spec.md) §7-i).

**§3.4 Top-k.** Derive the per-entity chunk cap from the incoming ANCHORS fan-out
distribution and available context budget (S2 measurements, §12-ii).
The baseline’s top-two example is illustrative. After ordering (§4), take the first k
and record any discarded items in the retrieval log (§11 CQ-5.5).

---

## §4. Deterministic four-key order

**§4.1 Lexicographic order, not a weighted sum.** Compare the following keys in order.
This avoids introducing arbitrary coefficients (§0.2).

1. **state** — `active` before `candidate` (easy active before hard candidate).
   §3 has already excluded retired and stale entries.
2. **source_tier** — `semi-official` before `informal`. The measured corpus has only
   semi-official entries, so this key did not distinguish them (B4).
3. **relevance_score** — Higher scores first. This distinguishes hard semantic results.
   Easy results all score 1.0.
4. **Temporal recency** — Newer first, using the recency field in §5.1 and §12-iii.

**§4.2 Reproducibility.** Identical questions, retrieval results, anchors, and manifests
must produce the same order. Break ties by chunkId lexicographically, without random or
time-dependent reranking.

**§4.3 No transplanted weights.** The example state_weight 1.0/0.6/0.2 and w₁–w₄ are not
inputs (§0.2). Lexicographic ordering avoids tuning the weights or adding arbitrary constants.

---

## §5. Fetch original evidence and record it in the retrieval log

**§5.1 Hard chunks in `_deliberation_context`.** After selection, ordering, and top-k
for tdoc, resolution, and section, record each chunk with actual provenance (§0.6).

| Field | Source | Purpose |
|---|---|---|
| `deliberation_chunkId` | ANCHORS.context_chunk_id (equal to ran1_email_chunks.chunkId) | E citation key (§6.3) |
| `citation` | Derived as `deliberation=<deliberation_chunkId>` | Citation token for the answer (§6.3) |
| `d_entity` | D anchor target identifier (tdocNumber/resolution/section/entity_URI) | Identifies the D decision for which this is context. |
| `channel` | ANCHORS.channel (tdoc/resolution/section) | Deliberation type, kept out of answer prose (§6.4). |
| `source_tier` | ANCHORS.source_tier (semi-official) | Distinguishes normative from non-normative evidence (§6.1). |
| `state` | ANCHORS.state (candidate) | Provisional status (§6.2). |
| `relevance_score` | ANCHORS.relevance_score (rounded to six decimal places) | Ordering and traceability, kept out of answer prose (§6.4). |
| `text` | ran1_email_chunks.text in the payload | Original deliberation text for quotation (B3). |
| `subject` / `sentDate` / `senderKey` / `roundNum` | ran1_email_chunks payload | Context, recency, and audit. `roundNum` is nullable and usually absent. It is unnecessary for joins or ordering and is used only to audit a known round. |
| `provenance` | Set during record assembly | Label for an actual retrieved item (§5.4). |

**§5.1b Easy threads in `_deliberation_threads`.** Easy EmailThread→Spec anchors use
state=active and channel IS NULL. They carry no chunk evidence and no relevance ranking
(§0.2 B4), so record separate thread pointers under `_deliberation_threads` (§9.3).
A thread can be described in prose as email discussion context, without a chunk citation (§6.3).

| Field | Source | Purpose |
|---|---|---|
| `d_entity` | Spec.specNumber | Identifies the specification discussed. |
| `channel` | Constant `"thread"` | Easy thread-level marker, kept out of answer prose (§6.4). |
| `state` | ANCHORS.state (active) | Established thread link (§6.2). |
| `source_tier` | ANCHORS.source_tier (semi-official) | Distinguishes normative from non-normative evidence (§6.1). |
| `relevance_score` | Constant `1.0` (§0.2 B4) | Traceability rather than ranking. §4.1 defines recency order. |
| `threadKey` / `subject` / `latestDate` | EmailThread payload | Thread identity, context, and recency. |
| `provenance` | Set during record assembly | Neo4j-only thread lookup, without a chunk citation (§5.4). |

**§5.2 Recency input.** Use the email payload’s `sentDate` for the fourth key in §4.1.
S2 confirmed that ANCHORS has no creation timestamp
([current email design and CQ contract](anchor_injection_spec.md) §7-iii).
`temporal_validity` has a state-specific meaning (E-4 S0 §2) and is not a sorting input.

**§5.3 Log placement and grounding traversal.** Put `_deliberation_context` and
`_deliberation_threads` at the v3 log’s top level. Include hard `deliberation_chunkId`
values in the grounding traversal under §7.2, otherwise legitimate citations will fail.
Easy thread pointers contain no chunk citations and stay out of that traversal (§6.3).

**§5.4 Actual retrieval (§0.6).** Each hard record must come from a real Neo4j reverse
lookup and Qdrant payload fetch. Drop an ID without a payload and do not manufacture one.
No evidence is assembled manually from docx, zipfile, or grep. Record the real
`deliberation_chunkId`, channel, and relevance. Easy records derive from Neo4j alone
(EmailThread→Spec, active) with actual threadKey and latestDate. E logs demonstrate §0.6
provenance via Qdrant score-bearing hits for hard evidence and Neo4j reverse lookups for easy.

Deduplicate requested IDs and fetch all pages via `next_page_offset`. Inconsistent payloads
for one `chunkId`, empty source text, or identity mismatches produce an `unavailable`
diagnostic in the hard block. Drop IDs not found and list them as missing. Preserve the
source string exactly, including whitespace. Hard and easy record assembly applies the tiers
in CQ-5.3. This checks the identity, original text, and tier of a citation. Synthesis and content
review separately determine whether that source supports each interpretation.

---

## §6. Evidence tiers and citation format

**§6.1 Separate normative and non-normative evidence.** Label E email context as
semi-official, distinct from the TS/TR/CR normative material in D. Present D decisions
(what happened) separately from E deliberation (the background or why). Discuss E as
deliberation or discussion context rather than as a decision (op4 Step 4).

**§6.2 Provisional status.** A hard candidate anchor has not been promoted. Mark its
context as provisional and expose the status to the asker in natural language.
Only active easy links are established thread connections.

**§6.3 Separate citation schemes.** Cite hard `_deliberation_context` chunks using
`deliberation=<chunkId>`, separate from D’s normative `chunkId=<...>` citations. The email
identifier contains `#`, excluded by the existing pattern `chunkId=([A-Za-z0-9._\-]+)`.
Different schemes keep D and E grounding and audit paths independent (§7.2 and §7.3).
Use the original value form `{sha1(threadKey)[:16]}#{sha1(msg_id)[:12]}#{chunkIndex}`.
Easy `_deliberation_threads` has no chunk; describe thread-level background in prose.
It carries less support for a why claim than a chunk citation and does not enter grounding
traversal or audit round-trip for a chunk.

**§6.4 Keep internal fields out of answer prose (§4).** Do not expose channel, state,
source_tier, or relevance_score from either block. Say in natural language when email
discussion is provisional, and attach `deliberation=<chunkId>` only for hard evidence.
Present easy context in prose. Audit Rule 32c checks internal schema exposure (§7.3).

---

## §7. Four required changes to guidance and executable gates

Under §0.5, each policy change has a corresponding executable check. S3 implements the
pairs together to prevent regressions.

**§7.1 Email context rules in system_prompt.md.** Near the Document Lifecycle Trace
anchor (line 674 at the design baseline), explain that `_deliberation_context` contains
source email about the background or why of a D decision. Define semi-official as
non-normative (§6.1), give the `deliberation=<chunkId>` syntax (§6.3), separate what (D)
from why (E), and mark candidate context provisional (§6.2). With no E anchors,
answer from D without inventing email evidence.

**§7.2 Include E in the grounding validator.** In `generate_answer.py`:

- `post_validate` (lines 291–302 at the design baseline) includes **v2_base and
  _deliberation_context** in the log passed to validate_grounding. Add the
  `_deliberation_context` chunk IDs to the retrieved set instead of checking v2_base alone.
- `validate_grounding` (line 186) extracts `deliberation=<chunkId>` independently and
  reports citations absent from `_deliberation_context` in `missing_deliberation_ids`.
  Keep the existing normative D `chunkId=` route unchanged (§6.3).

**§7.3 Add an E-specific audit to audit_answer.py.** Checks paired with §0.5 must confirm:

- Each E citation resolves to an injected chunk, as in §7.2.
- No E context is presented as normative (§6.1). A `deliberation=` citation alone cannot
  support a statement asserting a decision.
- The injected email tier label is present and does not claim `official` status. Email is
  labeled semi-official for this path.
- The gate remains independent of example literals, including θ and channel names.
  Derive the ban list from data (§0.5), consistent with `_TTT_BAN_CONTEXT_ANCHORS` guards.

**§7.4 Enforce actual retrieval (§0.6).** When an answer includes E context, the
retrieval log must contain real Neo4j and Qdrant provenance (§5.4). Evidence manually
collected with docx, grep, or zipfile, missing chunkId, or missing relevance disqualifies
the SPECTRA answer label. Semantic probe evidence supplies hard-channel hits with a score.

---

## §8. S3 implementation order for query-time context

The order implements op4 in small steps that can each be checked. Partial implementation
must preserve D answer behavior (§1.4).

1. **Reverse lookup (§2).** Follow one incoming ANCHORS hop from D results to
   collect context_chunk_id values, then verify join integrity (CQ-5.1).
2. **Selection and θ (§3).** Keep active easy links and hard semantic candidates with
   relevance ≥ θ_approve from the manifest. CQ-5.2 verifies there is no hard-coded threshold.
3. **Ordering and top-k (§4 and §3.4).** Use four-key lexicographic order and derive k
   from fan-out. CQ-5.5 tests reproducibility.
4. **Fetch and integration (§5).** Fetch by payload chunkId and populate
   `_deliberation_context`. Verify actual retrieval with CQ-5.6.
5. **Citation and grounding (§6.3 and §7.2).** Extract `deliberation=` and include it
   in grounding traversal. Check round-trip with CQ-5.4.
6. **Prompt and audit pair (§7.1 and §7.3).** Add the system prompt section and E audit
   gate. Verify actual retrieval and the separation of normative material via CQ-5.6 and CQ-5.3.

Steps 1–4 cover the data path, and steps 5–6 cover the gates. Until both are implemented,
valid E citations can be flagged incorrectly. Complete both before passing S4.

---

## §9. No added model calls or state changes

**§9.1 No added LLM calls.** Reverse lookup, selection, ordering, and fetch are
deterministic (§1.3). The design uses the existing Claude-direct synthesis
(§0.6), with no automatic OpenRouter or Gemini (§1.2). Reuse stored relevance and
vectors in read-only mode, without re-embedding.

**§9.2 Read-only states and anchors.** E-5 reads ANCHORS.state. E-3 owns creation;
E-4 owns transitions such as candidate-to-active and relevance recalculation.
E-5 can include hard candidates without promoting them. Promotion was deferred
pending authorization for LLM use.

<a id="e5-change-review"></a>

**§9.3 Current technical review and historical decisions.** Follow
[AGENTS.md §3.1](../../../../../../reference/AGENTS.md) when reviewing later changes.
Compare source materials, specification, measurements, affected scope, execution,
counterexamples, and regressions. These items were identified for user review at the
time. The record changes neither θ, cap, or state scope, nor historical checks or approvals.

- Open questions were multi-hop expansion (§2.4), structural navigation for agenda and
  meeting channels (§3.2), a weighted-sum alternative (§4), and inclusion of states beyond
  candidate, such as provisional.
- **Top-k decision: separate budgets.** The user selected hard chunk context
  (`_deliberation_context`, global_topk p99) and easy thread context
  (`_deliberation_threads`, per-Spec p50 cap) in separate blocks to prevent either
  from consuming the other’s budget. Both caps are data-derived (§3.4 and CQ-5.2).
  Their settings remain T1 tunables.
- The implementation lane covers joins, filtering, ordering, fetch, the θ manifest
  loader, retrieval log fields, gate code, and fixes that preserve this contract.

---

## §10. Frozen D TTL, E ontology boundary, and EP-1

**§10.1 Frozen D core.** Keep `ontology/schema/tdoc-ontology.ttl` unchanged. E-5 only
reads D nodes, relationships, and schema.

**§10.2 E ontology boundary.** Keep `ontology/schema/email-ontology.ttl` unchanged.
E-5 reads ANCHORS properties state, source_tier, relevance, channel, and context_chunk_id,
along with email chunk payload. It adds no class or property. Phase-1 §6.4 places these
runtime anchor properties under operational validation rather than SHACL.

**§10.3 EP-1.** TSG_RAN plenary RP-WID collection is excluded by project decision.
RAN1 E-5 does not inject RP-WID anchors and targets only the RAN1 corpus.

---

## §11. S4 competency-question gate

E-5 S4 must pass every CQ below before E-6. A failed check or a check without a result
file is not a pass. Use live DB results or execution artifacts rather than LLM verdicts.

| CQ | Subject | PASS criterion | Contract |
|---|---|---|---|
| CQ-5.1 | Reverse-lookup integrity | For sampled D entities with anchors, injected entries match exactly the anchors that satisfy state and relevance ≥ θ, with zero extras or omissions. | §2 and §3 |
| CQ-5.2 | Data-derived θ | The injection threshold matches E-4 manifest θ_approve[channel]. AST or grep confirms there is no threshold literal in code. | §3.3 |
| CQ-5.3 | Normative separation | All injected chunks have source_tier ∈ {semi-official, informal}. None is official or used as a normative citation. | §6.1 |
| CQ-5.4 | Grounding round-trip | An injected chunk cited through `deliberation=` produces no false alarm. An email chunk that was not injected is correctly flagged. | §7.2 and §6.3 |
| CQ-5.5 | Determinism and logged truncation | Two identical questions produce the same order in `_deliberation_context` and `_deliberation_threads`. Log top-k drops. | §4 and §3.4 |
| CQ-5.6 | Actual retrieval (§0.6) | Hard contains Qdrant hits with `deliberation_chunkId`, channel, and relevance. Easy contains Neo4j reverse joins with threadKey and latestDate. Neither is assembled from docx, grep, or zipfile. | §5.4 and §7.4 |
| CQ-5.7 | Empty or unavailable paths | With zero anchors, both blocks are `[]` and a D-only answer is available without a crash or fabricated E. Unavailable infrastructure yields an unavailable diagnostic. | §1.4 |

Retain measurements and CQ result paths in the local execution records. The CQ runner
uses these criteria and the current validation module.

---

## §12. What S2 confirmed after S1

The following verification items passed from S1 to S2. See the
[S2 verification and current CQ contract](anchor_injection_spec.md) §7 and the
document history for the recorded decisions.

- **(i) θ manifest output.** Verify that `05_theta_manifest.py` writes machine-readable
  θ_approve[channel] and confirm the path, which S0 §7 did not measure.
  If it only reports, arrange for export in S3 rather than adding literals (§3.3).
- **(ii) Top-k derivation.** Measure the ANCHORS fan-out per D entity and combine it
  with the context budget to derive k. Do not reuse the sample top-two value (§3.4).
- **(iii) Recency field.** Choose between email sentDate and anchor creation timestamp
  (corr_*/run_ts) for the fourth key. Avoid the dual meaning of temporal_validity (§5.2).
- **(iv) Channel-to-threshold mapping.** Confirm that the three semantic channels
  tdoc, resolution, and section each have a θ_approve value in the manifest, and
  that θ naturally excludes the two deterministic channels in the baseline (§3.2).
- **(v) Citation scheme.** Choose `deliberation=<chunkId>` or extend the
  chunkId regex to include `#`. Separate schemes were recommended to keep D and E
  validation independent (§6.3).
- **(vi) Gate insertion points.** Confirm the system_prompt.md location near line 674,
  the new audit_answer.py checks, and post_validate’s grounding merge near line 302 (§7).

Keep contract checks, evidence, and scope in local verification records.

---

## Change history

Check the contract against the running implementation. Git history and local execution records
retain the change history and supporting evidence.
