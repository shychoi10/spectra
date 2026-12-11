# Step 1 competency-question design (email layer E, RAN1 E-1)

**English** · [한국어](../../../../../../tsg/RAN/email/RAN1/phase-1/step1_cq.md)

> **Purpose.** This document explains how gate ③ defines and freezes its set of competency questions
> (CQs). The authoritative frozen dataset is `logs/tsg/RAN/email/RAN1/phase-1/cq_test_dataset.json`.
> It is generated locally during execution and excluded from the release. See the
> [email ontology specification](design-spec/email_ontology_specs(Email_thread).md) for the
> design contract and use the relevant run’s CQ record for results.
>
> The CQ categories below test the structure, participants, and easy anchors of the KG stage.
> For technical changes such as cardinality, classes, or gate procedures, the working session
> compares the source material, current contract, implementation, and consequences under
> [AGENTS.md §3.1](../../../../../reference/AGENTS.md), then verifies the change with actual execution,
> counterexamples, and regression tests.

---

## §1. Competency questions determine the E-1 graph scope

Ontology 101 (Noy & McGuinness), Step 1, uses competency questions to define ontology scope.
The CQs have two roles in the email layer.

1. **Scope contract.** The classes, relationships, and anchor fields required to answer the CQs
   define the graph contract that the loader implements (§3).
2. **Completion gate.** After the E-1 load, every CQ must pass before the next stage starts
   (see the completion gate in §3.5).

The dataset uses the same format as D-layer CQs
(`logs/tsg/RAN/formal/RAN1/phase-1/cq_test_dataset.json`):
`{metadata, questions:[{id, category, question, cypher}]}`. Each E-layer Cypher query returns
`actual`, `expected`, and `pass` columns so the execution result determines the verdict directly.

---

## §2. Verification scope at the graph stage

The three tasks link email deliberations to their effects on specifications.

| Task | Definition | Output | Scope of this KG gate |
|---|---|---|---|
| **Evidence linking** | Recover L ⊆ E×D. | Anchors. Easy anchors match explicit references exactly (`active`, relevance 1.0). Hard anchors use implicit or cross-thread evidence (`candidate`, relevance <1.0). | **Easy only** (E-CQ3) |
| **Characterizing deliberations** | Identify F, such as contention, dissent, coalition, and disputed interpretation. | Node features. `crCategory` is only a weak proxy. | Deferred until the VDB and message bodies are available. |
| **Discovering outcomes** | Learn the relation R: F→O. | O is the lifecycle outcome recorded by structural relationships in D. | Deferred until deliberation features are available. |

E-0 has already extracted `bracket_ids` and `spec_refs`, so the KG can verify easy anchors by
matching explicit signals exactly against D nodes. Hard anchors, deliberation characterization,
and outcome discovery use semantic search over message bodies in Qdrant
(`ran1_email_chunks`, E-2 VDB). Adding these dependencies before they are implemented would
make the KG gate fail for the wrong reason. This gate therefore covers graph structure and
easy anchors. The later stages freeze a distinct CQ set for the deferred tasks rather than
letting those unfinished dependencies obscure regressions.

> **O and F are separate.** O is the lifecycle outcome recorded in the D graph, which is
> distinct from deliberation features F. E does not store O. Its anchors connect deliberations
> to decisions in D. Use `CR.status` and `IS_REVISION_OF` in D to determine the outcome, and
> keep `crCategory` as a feature rather than an outcome.

---

## §3. Graph contract implemented by the loader

The labels, relationships, and anchor fields referenced by the CQ Cypher define the contract
for the loader. The dataset freezes this contract in the `graph_contract` metadata.

### 3.1 E-layer node labels

- `EmailThread`, `EmailMessage`, and `Delegate`, the three structural classes in email-ontology.ttl 1.0.0.

### 3.2 Relationships

| Relationship | Direction | Meaning | Ontology counterpart |
|---|---|---|---|
| `IN_THREAD` | EmailMessage→EmailThread | Canonical message membership | `email:inThread` |
| `SENT_BY` | EmailMessage→Delegate | Sender | `email:sentBy` |
| `ANCHORS` | EmailThread→D node (easy), or Delegate→Contact(D) (`channel='contact'`) | Managed anchor with six fields | Explicit exception checks at load time rather than SHACL |

> **`ANCHORS` is the only relationship type across E and D.** The six-field anchor in §3.3
> also represents Delegate–Contact matches, replacing the former property-free foreign key
> (`SAME_AS_CONTACT` / `owl:sameAs`). Sender email addresses are fully masked and the display
> name is the only key, so the loader creates an anchor with `state='provisional'` rather than
> asserting confirmed identity. The `email:Delegate` comment in
> [email-ontology.ttl](../../../../../../../ontology/schema/email-ontology.ttl) defines the contract.
> The loader removes legacy relationships and checks immediately after loading that the
> crossing types are exactly `['ANCHORS']`. A violation raises an exception.

> **hasMessage uses reverse traversal.** `email:hasMessage` is the `owl:inverseOf` of
> `email:inThread`. Neo4j can traverse a single directed relationship in either direction,
> so the loader materializes only `IN_THREAD` and queries hasMessage with
> `(t)<-[:IN_THREAD]-(m)`. This makes the relationship count equal to the `EmailMessage` count
> of 204,236 in the recorded E-CQ1-6 build, without duplicate counting. During RDF export,
> the inverse declaration restores the hasMessage triple.

### 3.3 Six fields on a managed anchor

`entity_URI` (D reference), `context_chunk_id` (E reference, at thread granularity for easy
anchors, with message- or chunk-level refinement in E-2 VDB), `relevance_score`,
`temporal_validity` (thread timestamp), `source_tier` (mail is semi-official, never official),
and `state` (five-value enum).

Check identifier formats against the loader in use. For easy anchors, the current E-1
loader stores `specNumber` in `entity_URI` and the input `threadKey` in `context_chunk_id`
(`ANCHOR_BATCH_CY`). The design URI `email:thread/<key>` is distinct from the stored string.

- **State enum.** `candidate → provisional → active → stale → retired`. An easy seed starts as `active`.
- **Channel, not state, distinguishes easy from contact.** E-4 can legitimately move an
  easy anchor from `active` to `stale`. Easy seeds have no channel, use `relevance_score`
  1.0, and start `active`. A contact seed uses `channel='contact'` and starts `provisional`.
  Its measured relevance of **0.775244** is 238 exactly-one matches divided by 307 delegates
  with a matching name (238 unique plus 69 ambiguous). The build derives the value rather
  than using it as a hard-coded threshold (§0.1). The 1,495 delegates without a name match
  are outside the denominator.
- **Contact anchors remain provisional and are ineligible for promotion.** All 238 matched
  edges have the same relevance of 0.775244. It measures corpus-level confidence, not
  evidence that one individual edge can be promoted. For the contract and evidence,
  see [anchor_health_spec §3–5](../phase-4/design-spec/anchor_health_spec.md).
- **Checks at load time.** These Neo4j relationships are not RDF triples, so SHACL does not
  check them. The loader explicitly rejects violations of the six fields, state enum,
  and relevance range (step1_execution §A.3 and §D).

> **Valid fields do not test lifecycle behavior.** Easy seeds have the required six fields.
> Until op2/op3 health scoring and state transitions are implemented, nothing can demote them,
> so they behave like static foreign keys. The managed-anchor distinction is specified in
> [the design specification, §0.B](design-spec/email_ontology_specs(Email_thread).md).
> The six KG-stage anchor CQs test the shape and correctness of the join. Lifecycle behavior
> is first demonstrated by a structural `active→stale` transition that does not depend on θ
> ([email_ontology_specs §7.2-4-ii](design-spec/email_ontology_specs(Email_thread).md)).
> Dedicated CQs verify that behavior in the later (ii) tier under decision area ⑤.

---

## §4. CQ categories — 18 queries with direct verdicts

### E-CQ1 Structural integrity (7)

Counts must match the input contract. Membership and sender cardinalities are 1..1 for
inThread and sentBy, and 1..* for hasMessage. The loader must preserve membership and unique
thread keys.

| ID | Invariant | Expected |
|---|---|---|
| E-CQ1-1 | EmailThread count equals manifest threads | =12,387 |
| E-CQ1-2 | EmailMessage count equals manifest messages_out | =204,236 |
| E-CQ1-3 | Orphan messages without IN_THREAD | =0 |
| E-CQ1-4 | Messages with other than one sender | =0 |
| E-CQ1-5 | Empty threads with no member messages | =0 |
| E-CQ1-6 | IN_THREAD count equals message count | Equal |
| E-CQ1-7 | Distinct threadKey values | =12,387 |

### E-CQ2 Participant identity (5)

Require a display name and stable ID in the masked archive. A delegate may match at most one
Contact (0..1), and the target must have the correct label. Check for reintroduced foreign keys
that bypass the anchor relationship between E and D.

| ID | Invariant | Expected |
|---|---|---|
| E-CQ2-1 | Delegate without nameSurface | =0 |
| E-CQ2-2 | Delegate without delegateId | =0 |
| E-CQ2-3 | Delegate with more than one contact anchor | =0 |
| E-CQ2-4 | Contact-channel anchor targeting a node other than Contact | =0 |
| E-CQ2-5 | Delegate→Contact relationships other than ANCHORS | =0 |

> **Why E-CQ2-5 runs separately.** The loader enforces the full E-to-D boundary at load time
> (§3.2 and §3.3). This CQ checks the Delegate-to-Contact portion again. Manual Cypher, a future
> pipeline, or a partial reload could add a property-free foreign key without invoking the
> loader’s check. A frozen CQ provides a regression check at each reload. It tests
> `type(r) <> 'ANCHORS'` rather than matching only the old literal type `SAME_AS_CONTACT`.
> This covers `owl:sameAs` and all other invalid crossing types. Because Delegate and Contact
> belong to E and D respectively, that count must be zero.

### E-CQ3 Easy anchors (6)

Check anchor creation, all six fields, `source_tier` other than official, easy relevance 1.0,
joins to D targets, and the state enum.

| ID | Invariant | Expected |
|---|---|---|
| E-CQ3-1 | Active easy anchors exist | >0 |
| E-CQ3-2 | Anchors missing any required field | =0 |
| E-CQ3-3 | Anchors with source_tier='official' | =0 |
| E-CQ3-4 | Active anchors with relevance other than 1.0 | =0 |
| E-CQ3-5 | Anchors targeting an E node or an unlabeled non-D node | =0 |
| E-CQ3-6 | Anchors with a state outside the five-value enum | =0 |

---

## §5. Where expected values come from

- **Measured input contract.** 12,387 threads and 204,236 messages_out were reported in the
  manifest when the E-0 normalization gate passed 5/5 checks. These are input counts for
  that load.
- **Structural invariants (=0 or >0).** Cardinality, integrity, and enum violations must be
  absent and anchors must exist. These limits come from the data contract rather than a
  fitted distribution.
- **Easy relevance = 1.0.** This is the defined score for an exact match of an explicit
  reference, unlike the semantic score on a hard anchor. It is separate from the θ
  thresholds that op2/op3 use for E-4 state transitions after E-2. Derive those thresholds
  from data rather than hard-coding them.

---

## §6. CQs frozen separately after E-2

The following checks apply after their required inputs exist so later work cannot hide
regressions in the KG stage.

- **Hard and semantic anchors.** Implicit links from email to Section, Agreement, or
  Resolution, with `state=candidate` and relevance <1.0. They require semantic search over
  Qdrant `ran1_email_chunks`.
- **Deliberation characterization.** Contention, dissent, coalition, and contested
  interpretation require message bodies and semantic features.
- **Outcome discovery.** F→O rules require deliberation features first.
- **Anchor state transitions (op2/op3, θ) in E-4.** Derive health metrics and θ thresholds
  from data. E-5 likewise defers query-time context injection (op4) to a later stage.

At the start of E-2 (VDB), design and freeze each applicable set using measured values,
explicit invariants, and queries that return their own verdicts.

---

## §7. Running the gate

- **Completion requires 18/18 PASS** (the §3.5 completion gate). Failed checks and checks
  without results do not count as passes (see §2.1).
- After loading, run each CQ’s Cypher against RAN1 on port 7687 and verify that every
  `pass` value is true. Save the result, target scope, and execution time in that run’s CQ record.
- Compare the graph and input counts with E-CQ1-1/2 to catch incomplete loads, and use E-CQ3-5
  to detect regressions in D-side join integrity.
