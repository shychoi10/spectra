# SPECTRA email layer build plan — RAN1 first, then RAN2–5

**English** · [한국어](../../../../tsg/RAN/email/email_layer_plan.md)

> **Historical figures.** Completion, CQ, and measurement results below are from the original build and its verification at the time. Each WG's E-6 README distinguishes later S4 results from the first F sample. The five paths are `docs/tsg/RAN/email/RAN1/phase-6/README.md`, `docs/tsg/RAN/email/RAN2/phase-6/README.md`, `docs/tsg/RAN/email/RAN3/phase-6/README.md`, `docs/tsg/RAN/email/RAN4/phase-6/README.md`, and `docs/tsg/RAN/email/RAN5/phase-6/README.md`. These E-6 guides are outside the current source release. Use the canonical records to determine later check status rather than treating the initial CQ figures here as current results.

> The plan defines what to build, in which order and structure. Implementation and schema decisions are made in each E stage using measured evidence. §4 defines E-0 through E-7 and their dependencies.

---

## §0. What the email layer does

SPECTRA's **unstructured deliberation layer** models the 3GPP email discussion corpus **E** in an ontology, knowledge graph (KG), and vector database (VDB). Anchors link it to the existing formal-decision layer **D** (TS/TR/CR/TDoc), pairing evidence of *what* was decided with context for *why* and *how* the decision was reached.

## Initial build verification

Build artifacts from E-0 through E-7 are documented in the RAN1–5 `measured_results` files (`{RAN1..RAN5}/phase-3~7/step*_measured_results.md`). These results describe the first build and verification at the time, distinct from subsequent checks.

| Function | Verification recorded at the time |
|---|---|
| E-4 anchor health | 10/10 PASS |
| E-5 context enrichment | RAN1 7/7 PASS |
| E-6 deliberation characterization | 6 dimensions. RAN1/2/3/5: 0 failures. RAN4: CQ-6-5 failed. |
| E-7 outcome discovery | Incremental predictive lift measured separately for each WG. CQ-7 Tier-A: 6/6 PASS. |

The E-layer build excludes the TSG_RAN plenary (EP-1 excludes RP-WID collection; see the standing decision in AGENTS.md §0.4).

---

## §1. System placement and design principles

The email layer is a system extension at the same level as the original SPECTRA ontology build. It is a standalone layer with its own operation and verification contracts.

**Design scope combines four anchor operations and three deliberation-analysis tasks.** These are two views of the same system. Anchor linking overlaps with the task of tracing evidence from discussion to a provision. Anchor operations also include **query-time context injection (op4)** and the feedback loop that links two-layer separation, continuous monitoring, and injection. The analysis tasks also include **outcome discovery**, which links deliberation features F to lifecycle outcomes O and has no corresponding anchor operation. The E-stage table in §4 accounts for both views, including E-4 (op2 and op3), E-5 (op4), and E-7 (outcome discovery). See the [design rationale in the README](README.md) and [email ontology spec §0.D](RAN1/phase-1/design-spec/email_ontology_specs(Email_thread).md).

| Axis | Principle | Location |
|---|---|---|
| **Ontology (TBox)** | Keep D fixed and create a separate `email-ontology.ttl`. Ontology 101 Step 2 references and reuses D without editing it. | `ontology/schema/email-ontology.ttl` and `ontology/schema/email-ontology-shapes.ttl`. D's `tdoc-ontology.ttl` stays unchanged. |
| **KG (ABox)** | Add E instances to the existing Neo4j instances for the five RAN WGs. | Neo4j RAN1–5 (7687–7691) |
| **VDB** | Add thread, message, and discussion chunks. | Qdrant (6333), collections prefixed by WG |
| **Documentation** | Keep plans and stage guides here. | `docs/tsg/RAN/email/RAN{N}/phase-*/` |
| **Original email** | Store original and processed email by unit under `data/`. | Originals: `data/corpus/tsg/RAN/email/{unit}/source/`. Processed files: the `messages/` and `threads/` directories under `data/corpus/tsg/RAN/email/{unit}/derived/`. Units are RAN1–5 and TSG_RAN. |

- **Data layout:** Keep the original mailbox in `{unit}/source/`, processed threads and messages in `{unit}/derived/`, and normalized records under the unit's root. Keep collection documentation under `docs/tsg/RAN/email/collection/`.
- **Units:** RAN1–5 and TSG_RAN include both the WG level (`tsg_ran/RAN{N}`) and plenary (`plenary/TSG_RAN`). `email/TSG_RAN` parallels the sixth TR unit (`TR/TSG_RAN`) under `data/`. Plenary email is distinct from RP-WID documents excluded under EP-1 (§0.4). Do not connect the two during anchoring or loading.
- **Preserve WG-specific input and decision rules.** Each WG entry point defines input formats and decision conditions. Share code when the input and output contracts agree. Verify both normal and negative cases for each WG after making changes.
- **Anchors connect the layers.** Keep E classes in the separate `email-ontology.ttl`, preserve D's `tdoc-ontology.ttl`, and use an entity_URI string as the cross-layer bridge (schema independence, Step 1 §0.C). The ABoxes can coexist in the same Neo4j instance (7687), while the TBoxes remain logically separate.

---

## §2. Why use a separate layer for unstructured discussions?

| | **D: Formal decisions** | **E: Email discussions** |
|---|---|---|
| Data | Structured documents (TS/TR/CR/TDoc) | Unstructured deliberation text |
| Question answered | *What* was decided? | *Why* and *how* was it decided? |
| Structure | Fixed schemas for sections, tables, and fields | Prose with quotations and thread structure |
| Evidence identifiers | Clause numbers and version numbers | Message, thread, and discussion codes |

- Extracting E includes recovering structures such as threads, quotations, and discussion boundaries.
- The D/E anchor combines a message-level foreign key and discussion-level semantic evidence.

---

## §3. Applying Ontology 101's seven steps to RAN1

The email layer follows the same Ontology 101 steps as the [original SPECTRA ontology](../formal/RAN1/phase-1/step1_ontology.md). Steps 1, 3, 4, and 5 below are plans finalized using measured corpus evidence in RAN1 E-1.

| Step | Goal | Plan for this layer |
|---|---|---|
| 1. Scope and CQ | Define what questions the ontology should answer. | Cover all four anchor operations and all three analysis tasks (§1): easy and hard anchors (op1 and evidence linking), deliberation features (characterization), F→O (outcome discovery), state transitions, and query-time injection (op2–op4). The actual CQ list is an E-1 output. |
| 2. Reuse | Reference and reuse an existing ontology. | The anchor's `entity_URI` references a D IRI without changing D. A separate `email-ontology.ttl` imports external vocabularies such as foaf and dcterms. Freeze D's `tdoc-ontology.ttl`. |
| 3. Enumerate terms | Collect the relevant terms. | Identify thread, message, quote, discussion code, sender, date, and similar terms from corpus measurements. |
| 4. Define class hierarchy | Establish classes. | Provisional candidates in the separate `email-ontology.ttl`: `EmailThread`, `EmailMessage`, `Delegate`. Defer `EmailDiscussion` and finalize the class set from E-1 observations. |
| 5. Define properties | Establish relationship and data properties. | E-1 defines message–thread links, quote and reply structures, and cross-layer anchors (E→D). |
| 6. Set constraints | Establish cardinalities and enums. | E-1 sets requirements that reflect reflector masking and missing fields. |
| 7. Create instances | Build the ABox. | E-1 KG loading creates the instances. |

> Class and property candidates are provisional. Finalize them from E-0 and E-1 evidence rather than from assumptions.

---

## §4. E-0 through E-7 use their own stage sequence

Ten of the document layer's canonical Phase-0 through Phase-11 stages (§5.5) are named around D document types such as Resolution, TS, CR, TR, and TDoc. Those have no direct E equivalents. The D phases also have no independent slots for anchor operations op1–op4, deliberation characterization, or outcome discovery. To keep the layers separate, the email domain uses **E-0 through E-7** rather than forcing a mapping to the document phase numbers.

Preserve the shared process rules: 100% passes in the applicable completion gates, measured evidence, self-judging CQs, and independence by RAN WG. The eight stages come from shared ingestion (collection, KG, and VDB), four anchor operations, and three analysis tasks (§1).

| E stage | Work | Design basis | Historical status |
|---|---|---|---|
| **E-0: Collect and normalize** | Download, extract, clean up, and transform. Store data in `source`, then `derived`, then the unit root. Each step has stages. | Shared ingestion | All RAN1 steps complete (normalization integrity: 5/5 PASS). RAN2–5 ran with measured_results records. TSG_RAN not built (§0.4). |
| **E-1: KG** | Create a separate `email-ontology.ttl` (Ontology 101 seven steps, D unchanged). Populate the Neo4j ABox with E instances and **easy anchors**, which require no body text. | Shared ingestion, easy op1, and explicit evidence linking | Ran for five WGs, with measured_results records. TSG_RAN not built. |
| **E-2: VDB** | Chunk and embed thread and message text, then load Qdrant. Hard links and deliberation characterization use this text. | Shared ingestion | Email chunks loaded in Qdrant `ran{N}_email_chunks`, directly measured. TSG_RAN not built. |
| **E-3: Hard anchors** | Create implicit, cross-thread links L⊆E×D (state=candidate, relevance<1.0) after semantic search. | Hard op1 and implicit evidence linking | Ran with θ derived from the observed distribution. Recall gap measured as 4,211 versus 313 anchored. |
| **E-4: Anchor health and state transitions** | Calculate CCR/TDS/SCI/SI and apply state transitions with θ derived from data. This gives anchors managed behavior beyond foreign keys. | op2 and op3 | CQs: 10/10 PASS. RAN1 measured SI=0.896852 and active+stale=9,234. |
| **E-5: Query-time context injection** | Use anchors to add E deliberation context to D answer synthesis (retrieve.py and a direct Claude session), completing the third part of the anchor feedback loop. | op4, specific to anchor operations | CQs: 7/7 PASS in RAN1. Measured θ_approve and verified EX1/EX2 end to end. |
| **E-6: Deliberation characterization** | Describe E features F such as conflict, disagreements, coalitions, and disputes over interpretation, grounded directly in a Claude session. Maintain **O⊥F** by keeping outcome labels out of E. | Deliberation characterization | Ran for five WGs across 6 dimensions. RAN1/2/3/5 had 0 failures; RAN4 failed CQ-6-5. Directly measured. |
| **E-7: Outcome discovery** | Derive rules R: F→O, linking deliberation features to lifecycle outcomes. | Outcome discovery, separate from anchor operations | Ran for five WGs. Incremental lift differed by WG, with CQ-7 Tier-A 6/6 PASS. Directly measured. |

- **Numbers express dependencies, not equivalence to D phases.** E-3 follows E-2, E-7 follows E-6, and easy anchors are part of E-1 because they do not require message text.
- **Incremental operation uses the same stages.** The daily ETSI collector runs E-0 again in operational mode, applying the incremental-update concept from canonical Phase-10 and Phase-11 independently of email stage numbering.
- Each stage must pass its **completion gate** before the next one. E-0 uses normalization integrity, E-1 and later require 100% passes for the applicable CQs, as described in §5.
- Raw ingestion remains separate from derived features (F). Each F requires provenance and a citation; do not fabricate observations.
- **Documentation layout:** WG-level E-0–E-7 guides are located under `docs/tsg/RAN/email/RAN{1..5}/phase-{0..7}/`. Stage meanings and dependencies follow §4.

---

## §5. Start with RAN1, verify it, then extend

1. **Complete the RAN1 build first.** Start with E-0 and build through cross-layer anchoring using §4.
2. **Pass each stage gate** following the original §3.5 principle. Require 100% of applicable checks for completion (normalization integrity for E-0 and CQs from E-1 onward), KG/VDB symmetry, and anchor consistency. Use result files to support every PASS and report failures directly.
3. **Check each WG's assumptions.** Before extending to RAN2–5, check message volume, discussion-code frequency, and anchor criteria. Reuse shared modules where the contracts agree and preserve per-WG interpretation and decisions in their respective entry points.
4. **Extend only after verifying RAN1**, in order from RAN2 through RAN5.

---

## §6. Roadmap recorded at the start of E-1

> This was the expected sequence at the start of E-1. See the status summary above and each WG's `step*_measured_results.md` for execution records.

E-0 passed all 5/5 normalization integrity gates. E-1 gates ① and ③ were complete: the separate `email-ontology.ttl` and SHACL were created, and 17 KG-stage CQs were fixed. The remaining plan at that point was as follows.

1. **Neo4j ABox loader (finish E-1).** Load 12,387 EmailThread and 204,236 EmailMessage instances, Delegate instances, E-internal edges, and **easy anchors** (state=active, relevance=1.0, source_tier=semi-official). Join existing D nodes using MATCH rather than CREATE, with idempotent UNWIND/MERGE. Enforce the six anchor fields, enum values, and the rule that email anchors are never official at build time. Completion gate: 17/17 CQs pass.
2. **Read-only hard-case signal survey.** Measure how much evidence explaining lifecycle stability or instability is reachable only by hard links. Establish whether E-3 hard anchors, E-4 anchor operations (op2 and op3), and E-7 outcome discovery are needed. This measurement changes no code or data. See [email_ontology_specs(Email_thread).md](RAN1/phase-1/design-spec/email_ontology_specs(Email_thread).md) for evidence and method.
3. **Hard anchors (E-3, hard op1, and implicit evidence linking).** Create implicit email-to-Section/Agreement/Resolution links with state=candidate and relevance<1.0. First run semantic search in Qdrant `ran1_email_chunks` after E-2 builds the VDB.
4. **Close the anchor operation loop with op2 and op3 (E-4) and op4 (E-5).** Calculate CCR/TDS/SCI/SI, transition using θ derived from data, and add context at query time. The earliest structural demonstration could be independent of θ: temporal_validity expiration or a release supersession on the D side. These are the first branches in anchor_health_spec §1 and §2 and email_ontology_specs §7.2-4-ii. They demonstrate behavior beyond a foreign key.
5. **Build E-2 VDB and fix the deferred CQs.** Chunk threads and messages and load Qdrant. Fix separate hard/semantic, characterization, and outcome discovery CQs using the same measured, invariant, and self-judging criteria, so that changes in one check cannot mask a regression in another (step1_cq §6).

> The planned classes, properties, E-stage boundaries, and CQs all require confirmation against measured evidence before implementation. Treat the plan as a proposal rather than an implementation contract.
