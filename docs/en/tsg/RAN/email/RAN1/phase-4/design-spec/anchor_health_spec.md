# E-4 anchor health and state transitions — RAN1 S1 design contract

**English** · [한국어](../../../../../../../tsg/RAN/email/RAN1/phase-4/design-spec/anchor_health_spec.md)

> This contract defines the inputs, outputs, and checks for anchor health and state
> transitions. It covers release supersession, transition scope, channel-specific θ,
> candidate_score, CCR, SCI, TDS, and competency questions (CQs).
>
> E-4 implements **op2**, monitoring anchor health, and **op3**, managing the
> five-state lifecycle. The design draws on the four anchor operations and three
> deliberation-analysis tasks. Sections §2, §3, and §4 specify θ-independent transitions,
> how to derive promotion thresholds, and how to combine signals. Sections §5–§7 define
> CCR, SCI, and TDS. Derive every θ from measured data before applying it.
> See [the E1 email ontology specification](../../phase-1/design-spec/email_ontology_specs(Email_thread).md)
> §6.1 and §7.2-4 for the anchor contract.
>
> **Frozen D boundary.** Keep `ontology/schema/tdoc-ontology.ttl` unchanged. E-4 writes
> state and transition provenance to ANCHORS properties and produces separate reports.
> It does not extend D nodes, the D schema, or the classes in
> `ontology/schema/email-ontology.ttl`. These operational relationship properties receive
> explicit validation during loading rather than SHACL (Phase-1 specification §6.4),
> preserving both TTL schemas.

Populations, channel distributions, and measurements in this text describe the S1 contract
and its follow-up validation. Read current ratified values from the last applicable record in
[ratified_scope_contract.json](../../../../../../../tsg/RAN/email/RAN1/phase-4/ratified_scope_contract.json). To ratify a new scope, use the
explicit ratification path in the implementation. Do not substitute historical measurements
for the current graph.

---

## §0. Scope and rationale

### §0.1 S0 inputs and corresponding contract sections

| Input from S0 §10 | Contract |
|---|---|
| 1. Define expiry as the basis of SI. | §1 |
| 2. Scope the θ-independent active→stale demonstration. | §2 |
| 3. Define channel-aware promotion. | §3 |
| 4. Combine candidate_score signals for each channel. | §4 |
| 5. Define CCR population and permitted states; separate unmeasurable cases. | §5 |
| 6. Define SCI calculation, applicable channels, and derivation of α. | §6 |
| 7. Define TDS along the release variant axis. | §7 |
| 8. Map metric priorities to S3 implementation order. | §8 |
| 9. Use deterministic output only, with no LLM. | §9 |
| 10. Keep TSG_RAN and RP-WID disconnected. | §10 |

### §0.2 Four adaptations to the baseline op2 and op3 behavior

Keep the baseline relationships, ordering, and precedence from the design. Treat illustrated
constants, thresholds, and implementation choices as examples and derive actual values
from measurements. The following changes follow that distinction.

| ID | Baseline behavior | This contract | Measured reason | Rationale |
|---|---|---|---|---|
| A1 | TDS measures drift by recomputing embeddings over time. | Compare release variants of the same section using 1−cos for adjacent release embeddings. | Re-embedding a static corpus over time gives TDS of zero. Release variants already have 1,894 pairs of stored vectors (S0 §8). | Replace illustrative measurement inputs. |
| A2 | One θ_approve and θ_hold. | Derive thresholds for the three semantic channels; deterministic channels use match_key. | Meeting and agenda each have just one distinct constant relevance, so a global θ would be uninformative (S0 §4). | Derive values rather than copying examples, consistent with tier-specific cutoffs. |
| A3 | SI uses temporal_validity < t_now. | Use a D-side release supersession event rather than raw timestamp comparisons. | temporal_validity means content timestamp for active links (4,870 distinct values) and run_ts for candidates (2 distinct values). A naïve comparison misclassifies all candidates (S0 §2). | Replace the illustrative comparison. |
| A4 | SCI implies computing every pair separately. | Calculate the exact same result with the sum-of-vectors and Gram identities. | A direct calculation would process about 935 million pairs in meeting alone (S0 §7). | Preserve the formula and change only the computation. |

The baseline exception for promoting an informal anchor to active requires a matching
official or semi-official active link on the same entity. The email corpus has only
semi-official and informal tiers (§6.1), so require a semi-official active link for
the email case. This preserves the tier rule without adopting illustrative constants
such as CCR 0.3 (§0.1).

---

## §1. State-specific temporal_validity and the expiry rule for SI

**S0 §2 measurements.** The field means the thread’s latest_date for active links
(the content timestamp, 4,870 distinct values) and the creation run_ts for candidate
links (provenance, 2 distinct values).

1. **Preserve temporal_validity.** A rewrite is unnecessary for the 651,777 candidate
   edges after the E-3 deterministic cr channel was added. Interpret active values as
   content timestamps eligible for expiry checks, and candidate values as creation
   provenance. If candidate-to-provisional state writes are implemented (decision
   area ⑤), write the content timestamp as part of that promotion contract.
2. **Determine expiry by D-side release supersession only (§2).** Do not compare the
   stored timestamp with the wall clock via `temporal_validity < t_now`. For candidate
   links, a past run_ts would misclassify them all as expired (S0 §2), and wall-clock
   expiry is uninformative for a static corpus.
3. **SI (A3).** SI = |{a : a.state = stale}| / |applicable population|.
   Report cases where expiry can be decided separately from those lacking evidence
   (§2). Insufficient evidence does not establish the absence of expiry.
4. **Record transitions separately.** Add `stale_basis` for the reason code,
   `stale_evidence` for structured evidence, and `state_changed_run` for run provenance.
   Retain all six contract fields. Only `state` changes according to §2 (CQ-4-1).

---

## §2. Structural active→stale demonstration without θ

Phase-1 specification §7.2-4 (ii) defines the first E-4 output. Using evidence of
superseding D releases to demonstrate the expiry branch of active→stale distinguishes
an anchor from a static foreign key (§0.B), without introducing θ.

### §2.1 Scope of the measurement

- **Decidable:** 11 of the 70 anchored Spec hubs have `IN_RELEASE_OF` variants,
  totaling 45 variants (S0 §3). Report the other **59 hubs as lacking evidence**,
  rather than concluding they were not expired (§0.6). Active anchors outside the
  Spec channel are outside the demonstration, with zero transitions.
- Do not use Tdoc `TARGET_RELEASE` as direct evidence of supersession, as proposed
  in S0 alternative (b). The measured total was 83,659 edges, 83,633 from Tdoc and 26
  from TechnicalReport. The S0 count of 83,006 summed only the four leading label
  combinations, corrected by the full S2 measurement. The relation names the TDoc’s
  target release, not the date when an anchored Spec was superseded. It can only
  serve as aggregate input to derive release-era boundaries under §2.2.

### §2.2 Deterministic expiry predicate

- **Derive each release-era boundary in two steps.** S2 observed Tdoc-to-Meeting
  `PRESENTED_AT` in 123,678 edges and no MADE_AT. The keys on the 60 Meeting nodes
  were canonicalMeetingNumber, id, meetingNumber, meetingNumberInt, and workingGroup,
  with no timestamp. `Tdoc.reservationDate` provides a date for every Tdoc with
  TARGET_RELEASE, but values mix ISO 8601, `M/D/YYYY h:MM:SS AM|PM`, and
  `DD/MM/YYYY HH:MM:SS`, including a spurious 1902 date. Cypher `min()` would sort
  the strings lexicographically rather than temporally.
  - ① Choose the **boundary meeting** `M_r` as the minimum `meetingNumberInt`
    of Meetings with a `PRESENTED_AT` edge from a Tdoc that targets release r.
    This integer axis covered 83,633/83,633 observations. The measured results were
    Rel-16→92, Rel-17→95, Rel-18→108, Rel-19→116, and Rel-20→122. Rel-8–15
    were left-censored at meeting 84, the first in the corpus, except Rel-10 at 86
    with only two target relationships.
  - ② Set `era_start(r)` to the **lower median** of the deterministically parsed
    reservationDate values for all Tdocs `PRESENTED_AT` M_r. Unlike the minimum,
    the median is robust to outlier dates without a new threshold (§0.1).
    Measurements showed that AM/PM examples with 30 as the second component must
    be month/day/year, while zero-padded 24-hour examples with 31 as the first
    component must be day/month/year. Drop and count unparseable values. The seven
    measured boundary meetings parsed at 100%, with one format within each meeting.
  - A sanity check confirmed strict date order beyond the left-censored area:
    `2018-03-08` (92) < `2018-11-02` (95) < `2022-02-11` (108) <
    `2024-03-07` (116) < `2025-09-04` (122). The demonstration only uses R_max
    eras Rel-19 and Rel-20, outside the censored range.
- **Predicate.** For an active anchor a from a thread to hub h, find its latest variant
  R_max(h) by the numeric part of `specRelease` in `Rel-NN` format over
  `IN_RELEASE_OF` variants. All 45 measured variants have the property.
  Mark the anchor stale when `temporal_validity(a) < era_start(R_max(h))`.
  The thread ended before work on the replacing release began, so its context cannot
  represent the updated state. Compare parsed datetimes normalized to UTC. The measured
  temporal_validity offsets are +00:00, +08:00, and +09:00. Treat offset-free reservationDate
  as UTC for reproducibility. Near a boundary, verify the source timezone and the distance
  to the boundary because the assumption can change the result. Incorrect joins in the
  boundary meeting aggregation can change M_r and era_start. Compare both the selected
  meeting and the chosen date to determine the impact. The median reduces sensitivity to
  bad dates within the meeting.
- Zero transitions among the 11 hubs would indicate that all measured threads end after
  the latest eras. Record the result as measured rather than treating zero as a failure.

### §2.3 Transition logging and idempotency

- For a transition, set `state:'stale'`, `stale_basis:'release_supersession'`,
  `stale_evidence` (hub specNumber, R_max, era_start, and derivation), and
  `state_changed_run` on the edge. Preserve temporal_validity, relevance, and the
  other existing fields.
- The deterministic predicate recomputes the same set on rerun. SET only properties
  without creating or deleting edges. Confirm active plus newly stale equals the
  original **9,234** edges (CQ-4-3).

---

## §3. Channel-aware promotion: deriving θ_approve and θ_hold

**S0 §4 measurements.** Tdoc, resolution, and section had continuous relevance
distributions with p50 values 0.70137, 0.66735, and 0.60304 respectively. Meeting and
agenda each had one constant value, 0.145841 and 0.183778. A single global θ would
therefore be uninformative (A2). The later E-3 deterministic cr channel has one
constant score of 0.000425 and follows the same exclusion rule (§4.2 of the E-3 specification).

1. **Derive θ_approve and θ_hold for each of tdoc, resolution, and section only.**
   Follow the derivation method from E-3 §3. S4 derives the values and S5 records them.
   - Split relevance into links with a true corroboration flag and the remainder.
     Build histograms using the available Boolean signals (§4).
   - **θ_approve** is the crossing point of the distributions. Above it, corroborated
     observations dominate. It is an equal-likelihood decision boundary, with no
     arbitrary constant. For bimodal distributions, choose the higher of the crossing
     point and the valley (E-3 §3).
   - **θ_hold** is the lower support boundary of the corroborated distribution. It
     represents observed positives in Boolean signals, distinct from truth confirmed
     against the original evidence. Record how it relates to the E-3 noise floors
     (observed minima about 0.615468, 0.605066, and 0.544488 by channel).
   - Freeze the exact operational rule in S4 with observed histograms rather than
     choosing values in advance (§0.1).
2. **Meeting, agenda, and cr do not use θ.** Trust follows from their deterministic
   match_key for meeting, agenda item, or CR citation. Reverify the target node and exact
   normalized tag instead of comparing relevance. For meeting, recalculate from the
   target `canonicalMeetingNumber`. For agenda, use the `RAN1#<meeting>/AI <agenda item>`
   string. For cr, recompute `toUpper(tdocNumber)` on the :CR target and compare with
   the uppercased bracketed ID in the citation (E-3 §4.2).
3. **Derive θ_drift** from the measured distribution of adjacent release-variant pairs
   satisfying §7, using an upper quantile or a valley in a bimodal distribution once S4
   confirms it.
4. **Write hypothetical decisions only.** Under §9, use the derived θ to report which
   candidates would change state in a manifest. Automatic θ-based writes belong to
   decision area ⑤ (Phase-1 §7.2-4 (iii)). §2 is this cycle’s only state-writing path.
5. **Leave the contact channel provisional.** Contact anchors link Delegate and Contact,
   and are intentionally outside the three semantic and three deterministic promotion
   channels. All 238 measured anchors remain `state=provisional`. They fail the easy
   seed requirement of an active exact match with relevance 1.0, and they do not qualify
   for SEM_CHANNELS or match_key conditions under §3.1–2 and §4. Sender addresses are
   fully masked, and reconciliation uses a unique display-name match only.
   All 238 links share `relevance_score` 0.775244 (one distinct value), so that number
   measures corpus-level reconciliation confidence rather than edge-specific evidence.
   A future promotion design needs a new channel-specific signal for individual links.
   Preserve provisional links explicitly in the meantime. E-CQ2-5 checks reintroduced
   property-free foreign keys so these matches remain connected only through ANCHORS.

---

## §4. Gate-based candidate_score combination

**S0 §5 measurements.** Corroboration has three Boolean values (cbm, cmm, cbtd) and a
double (cso). Availability varies by channel. cbm is always false for resolution and section
because that signal is unavailable, and section has no cmm field. The two deterministic
channels at S0 store match_key rather than corroboration fields.

1. **Use a gate instead of a weighted sum.** Without labeled correct links, fitting a
   scalar weighting would introduce arbitrary constants or circularly fit corroboration
   to itself. E-3 §4 deferred the derivation to E-4. The available evidence supports
   a gate, not scalar weights. Revisit fusion after acquiring user annotations or
   another separately approved source of labels.
2. **Combine candidates deterministically by channel.**
   - Keep `relevance_score` as the continuous input without recalculation.
   - Use the logical OR of the available Boolean signals as the corroboration gate.
     For tdoc use cbm ∨ cmm ∨ cbtd, for resolution cmm ∨ cbtd, and for section cbtd.
     Record the cso distribution but do not gate on it without a justified boundary.
   - Write a **promotion candidate** to the manifest when
     `relevance ≥ θ_approve(channel) ∧ gate true`. Mark **hold** when
     `θ_hold ≤ relevance < θ_approve ∨ (relevance ≥ θ_approve ∧ gate false)`.
     Mark **retirement candidate** when `relevance < θ_hold`. None of these writes
     changes an edge state (§3-4).
3. **Informal tier exception.** Record whether there is a semi-official active link
   to the same entity when nominating an informal candidate for promotion (§0.2).

---

## §5. CCR

**S0 §6 measurements.** CCR over all states was Tdoc 0.814169, Resolution 0.625455,
Section 0.526383, Meeting 0.033333, AgendaItem 0.931977, and Spec 0.448819.

1. **Report both tiers.** `CCR_naive` uses anchors in all states, reproducing the
   baseline. `CCR_confirmed` counts active anchors and potentially provisional anchors
   in future work. It excludes candidates awaiting approval. For each class, report
   both values’ numerators and denominators instead of one headline value.
2. **Separate unmeasurable cases from uncovered cases.** Among 996 (spec, section)
   pairs, 171 were not embedded and could not generate candidates. An isolated value
   in these inputs does not imply relevant email was absent. Report the eligible
   denominator and the unmeasurable count separately. Apply the same interpretation
   caution to AgendaItem coverage of 0.931977.
3. Use deterministic, read-only KG aggregation. Record a class-by-tier table in S5.
4. **Add CR as the seventh class after adding the deterministic cr channel in E-3.**
   Preserve S0’s six-class measurement as historical.
   - **CR:** population 10,715, covered_naive 4,382, isolated 6,333,
     CCR_naive 0.591041, covered_confirmed 0 (number of confirmed-covered nodes).
   - **CR and Tdoc can overlap.** Of 10,715 CR nodes, 10,671 carry both `:CR:Tdoc` labels
     and 44 are CR only. Aggregate labels independently and do not sum across classes.
   - **Account for the Tdoc coverage change.** cr anchors can target dual-labeled nodes.
     Measured Tdoc covered_naive changed from 22,875 to 26,929 (+4,054) and CCR_naive
     from 0.815042 to 0.782263 at the refrozen contract following the tie change.
     The +4,054 exactly equals the number of Tdoc nodes covered only by cr, confirmed
     with a read-only probe. Semantic and easy coverage was unchanged. The confirmed tier
     was unchanged across all classes because every cr anchor is candidate.

---

## §6. SCI

**S0 §7 measurements.** A direct pairwise calculation for the meeting channel would
use 935,337,158 pairs and is excluded. The three semantic channels total 34,844,255
pairs and easy active and stale links total 3,947,815, which is a feasible scale.

1. **Use tdoc, resolution, section, and easy active and stale only.** Meeting,
   agenda, and cr describe colocation or citation, not semantic links. Exclude them from
   cosine cohesion irrespective of cost (S0 §7 and the later cr addition).
2. **Compute all applicable pairs exactly with identities (A4).** Retrieve stored
   unit vectors v_i from `ran1_email_chunks` by context_chunk_id.
   - Mean pairwise cosine μ = (‖Σv‖² − n) / (n(n−1)), using the sum-of-vectors
     identity in O(n·d).
   - Sum of squared pairwise cosine = (‖G‖_F² − n) / 2 for G = VVᵀ, the entity’s
     n×n Gram matrix computed with BLAS. Then σ² = E[s²] − μ². If n exceeds
     vector dimension d, the implementation uses the d×d matrix with
     ‖VVᵀ‖_F² = ‖VᵀV‖_F². Early verification handled a maximum n of 3,012
     and about 38.8 million pairs.
   - SCI(e) = μ − α·σ², keeping the baseline formula.
   Do not use approximate samples or centroids in the regular path. If measured S3
   runtime is prohibitive, use a deterministic seeded sample as in CQ-3-9 and report
   the fallback.
3. **Derive α.** Balance the scales of μ and σ² using a dispersion ratio measured
   across entities. S4 derives the value and S5 records it. Retain raw μ and σ² so
   α can be recomputed.
4. A single static calculation has no notion of consecutive monitoring cycles. Record
   flags in the manifest but do not create a correction queue here. Automatic correction
   requiring repeated violations belongs to decision area ⑤.

---

## §7. TDS on release variants (A1)

**S0 §8 and S3 script ② measurements.** `ran1_ts_sections` held 2,070 points in 1,032
(spec, section, chunkIndex) groups. Of these, 509 groups had multiple release variants.
There were 1,894 total C(n,2) pairs, including 1,038 adjacent pairs according to §7-1.
Payloads include `specReleases` and `isLatest`.

1. **Definition.** For a section group, TDS is the sequence of 1−cos dissimilarities for
   adjacent variant vectors ordered by release. Keep a singleton value when there are
   two variants; for three or more, record the sequence and its mean. Map the baseline
   time-step average to release steps without adding a redundant average for a single pair.
   Pairs without a valid cross-release correspondence include endpoints from locally
   renumbered split chunks (`_v2Split`) and duplicate variants sharing a release span.
   Exclude them from the base distribution and record every original value and reason.
2. **Use stored vectors only.** The stored-vector measurements found 1,038 adjacent pairs
   and a valid distribution of 1,013. No new embedding or re-embedding is performed (§3.6).
3. **Check the anchored intersection.** In S3, compare sectionId of sections with
   section-channel candidates against the 509 groups with release variants. S0 did not
   measure this intersection. For an anchor in the intersection with TDS ≥ θ_drift
   (§3-3), add a stale review entry to the manifest, without writing the state (§3-4).
4. Spec hubs are not sections. Apply §2 expiry to active Spec hub anchors, keeping
   section-level TDS separate.

---

## §8. S3 implementation order

The baseline metric precedence is SI > TDS, SCI > CCR, and TDS > CCR. The implementation
uses this order:

1. §2, θ-independent expiry demonstration and SI first.
2. §7, release-variant TDS and the anchor intersection.
3. §6, exact SCI calculation and derivation of α.
4. §5, CCR.
5. §3 and §4, derive θ and produce the promotion manifest after calculating the metrics.
   θ_drift depends on the TDS distribution.

---

## §9. Anchor lifecycle only, without model calls

1. **Keep the two state machines distinct.** E-4 covers anchor lifecycle (A).
   E-6 deliberation characterization covers deliberation outcomes (B) such as
   FFS, consensus, and resolved. E-4 makes no judgments under (B).
2. **No LLM or embedding calls.** Use stored vectors and deterministic KG aggregation.
   E-4 does not create new embeddings, including via OpenRouter, and does not use an LLM
   for judgments.
3. **Decision area ⑤.** Phase-1 specification §7.2-4 (iii) already reserves
   θ-based automatic state writes and promotion decisions, regardless of LLM use.
   This cycle stops at the derived θ and promotion, hold, or retirement **manifest**.
   The only state-writing path is §2’s earlier structural demonstration approved under (ii).

---

## §10. Frozen D TTL, E ontology boundary, and EP-1

- Keep `ontology/schema/tdoc-ontology.ttl` and `ontology/schema/email-ontology.ttl`
  unchanged. The relationship properties are within Phase-1 §6.4’s operational
  validation boundary, outside SHACL. Keep all Qdrant points and embeddings unchanged.
  E-4 reads data and updates only KG edge properties.
- **TSG_RAN boundary.** Keep plenary threads and RP-WID disconnected (EP-1).
  While this is a RAN1 specification, future cross-RAN calculations must continue
  to exclude RP-WID from health and transition targets.
- **WG independence (§5.3).** RAN2–5 use their own KG, collections, input data, and
  ratified scope. Share input validation and numeric routines through common modules
  and pass settings from WG entry points. Never use another WG’s measured values
  or thresholds as completion criteria.

---

## §11. S4 competency-question gate

After completing S3, require every CQ for the applicable E-4 scope to pass. Check the
JSON results with direct remeasurements. A missing result file or failed check
cannot count as a pass.

| CQ | Check | PASS criterion |
|---|---|---|
| CQ-4-1 | Field integrity | 100% of transitioned edges retain the six required fields. source_tier is not official, and stale has stale_basis, stale_evidence, and state_changed_run. |
| CQ-4-2 | θ-independent staleness | Every stale edge has a hub within the 11 in §2.1 and agrees with the §2.2 predicate. No stale edges outside scope. |
| CQ-4-3 | Conservation | Active + stale equals the original 9,234. Zero state changes for the 651,777 candidates and zero edges created or deleted by E-4. The difference from before the cr addition is entirely E-3 cr +128,732 in relationships, anchors, and candidates. |
| CQ-4-4 | SI | Independent recalculation agrees, there is no naïve timestamp comparison, and all 59 undecidable hubs are reported separately. |
| CQ-4-5 | TDS | Recomputing pairs from stored vectors agrees. No new embeddings and collection counts are unchanged (including ran1_ts_sections 2,070). |
| CQ-4-6 | SCI | Gram-based results match a deterministic pairwise sample within numeric tolerance. The derivation of α is recorded. |
| CQ-4-7 | CCR | Recalculation matches for seven classes (including CR under §5-4) and two tiers. Section’s 171 unmeasurable pairs and the AgendaItem caution are recorded separately. |
| CQ-4-8 | Threshold evidence | θ_approve and θ_hold by channel and θ_drift come from recorded distributions and a reproducible method without hard-coding. |
| CQ-4-9 | No models or embedding changes | No OpenRouter or LLM calls in logs, and zero Qdrant writes. |
| CQ-4-10 | Channel-aware checks | No θ on meeting, agenda, or cr. The manifest records deterministic match_key reverification. |

- Side-effect check. Neo4j node and edge counts and all Qdrant point counts must stay
  unchanged before and after the transitions. Only edge properties change.

---

## §12. S2 verification and resolved design choices

Reuse the applicable H, V, D, and X checks from E-3. H checks consistency with anchor
operations and deliberation tasks (§0). V checks that measurements in §1–§7 are reproducible
and traceable to S0 artifacts. D checks the expiry predicate, θ method, gate-based
combination, and exact calculations (§1–§6). X checks WG independence and EP-1 (§10).

The implementation and measurements resolved the following engineering defaults:

1. **Scope the θ-independent demonstration to 11 of 70 hubs.** Aggregate TARGET_RELEASE
   to derive era boundaries, not direct supersession events. A TDoc target release does not
   prove a Spec was superseded. Report the other 59 hubs separately as unmeasurable.
2. **Compute SCI exactly.** After excluding deterministic channels, BLAS handled about
   38.8 million pairs. Only fall back to deterministic sampling if runtime measurements
   make exact computation impractical.
3. **Gate candidate_score.** Without labels, weights would be arbitrary or circular
   (§4-1). Revisit scalar fusion when appropriate labels exist.
4. **Report both CCR tiers.** A single number would obscure the difference between
   naive and confirmed coverage and the limits described in §2.2.
5. **Exclude deterministic channels from SCI.** They are not measures of semantic
   cohesion, and the meeting channel alone has about 935 million pairs.

All five decisions are reversible engineering defaults supported by observed data and
the rule against arbitrary constants (§0.1). The user could revise them before S2/S3.
The only state-changing output is §2, already scoped under Phase-1 §7.2-4 (ii).

---

## Changelog

- **E-4 S1:** Defined the ten measured S0 §10 inputs as a contract covering expiry, the
  θ-independent transition predicate, channel-aware θ, candidate_score gates, CCR/SCI/TDS,
  implementation order, absence of LLM calls, and the CQ gate. Documented adaptations A1–A4.
- **E-4 S2:** Reworked era_start (§2.2) after live checks found 123,678 PRESENTED_AT
  relationships from Tdoc to Meeting, no MADE_AT, and no meeting timestamp. The two-stage
  method now uses the boundary meetingNumberInt and the median parsed reservationDate.
  Documented three formats, 100% parsing coverage over seven boundary meetings, strict
  Rel-16–20 monotonicity, and UTC datetime comparison instead of string comparison.
  Corrected 83,006 TARGET_RELEASE edges to 83,659 (§2.1) because the S0 count used
  LIMIT 4 and only totaled leading combinations. Defined R_max by the numeric portion
  of specRelease, present on all 45 variants. Local evidence:
  `logs/tsg/RAN/email/RAN1/phase-4/verification/e4_s2_probe_output.txt`.
- **E-4 S3, script ②:** Clarified that §7’s 1,894 pairs are all C(n,2) group pairs and
  1,038 are adjacent. Defined which cases are excluded from a valid distribution.
  For 38.211-6.3.3.2, `_v2Split` independently renumbered each of three oversized originals
  from 1 to k, causing four collisions in (group, release-span). The text was different
  tables and prose, rather than duplicate loading. Excluding 25 endpoint pairs left 1,013
  pairs in the distribution. Local evidence:
  `logs/tsg/RAN/email/RAN1/phase-4/s3_tds_stats.json` from script ②.
- **Updated after E-3 added cr:** Candidates changed from 523,045 to 651,777, anchors_total
  from 532,517 to 661,249, and rels from 1,789,217 to 1,917,949, all from the cr addition
  of 128,732. Updated §1-1 counts and §3 from two to three deterministic channels, with
  `:CR` `toUpper(tdocNumber)` for cr matching and constant 0.000425. §5-4 added CR
  to CCR: 10,715/4,382/CCR_naive 0.591041/confirmed 0, and 10,671 dual-label CR/Tdoc nodes.
  A read-only probe attributed the Tdoc increase of 4,054 entirely to cr. §6-1 extends the
  SCI exclusion to cr and §11 updates CQ-4-3, CQ-4-7, and CQ-4-10. θ, TDS, SCI, and
  corroboration still use semantic-channel inputs and did not change. Evidence:
  E-3 step3_measured_results.md §4.2 and the read-only remeasurement.
