# Step 1: Building the RAN1 email ontology — Ontology 101 and the anchor model

**English** · [한국어](../../../../../../../tsg/RAN/email/RAN1/phase-1/design-spec/email_ontology_specs(Email_thread).md)

> This E-1 knowledge graph design plan combines two elements. **Ontology 101** specifies
> the design process, as it did for the formal SPECTRA ontology. The **anchor model**
> specifies how two independent layers connect through links with managed states.
> §5.2 is the design reference for the six-field anchor and its loader mapping.
> See [email_layer_plan.md](../../../email_layer_plan.md) §1 for the four operations that
> manage and use anchors. This document describes what to build and in what order.
> Class, property, CQ, and constraint proposals become final only after inspecting the
> corpus and passing the user review gate (§0.1).
>
> Stage overview: [README.md](../README.md). Input contract:
> [../phase-0/README.md](../../phase-0/README.md).

Read this design with the [E1 guide](../README.md) and the [KG CQ design](../step1_cq.md) for
the current model and anchor conditions. See the [E5 contract](../../phase-5/design-spec/anchor_injection_spec.md)
for query-time context and the [VDB contract](../../phase-2/design-spec/email_vdb_specs.md)
for source and message identity.

---

## §0. Two building blocks — Ontology 101 and the anchor model

### 0.A Ontology 101 as the design method

Ontology 101 refers to Noy and McGuinness, *Ontology Development 101*. The reference PDF
(`../../references/noy_mcguinness_ontology101_2001.pdf`, from the development archive at
`docs/tsg/RAN/email/references/noy_mcguinness_ontology101_2001.pdf`) is excluded from the release.
The formal D layer follows this method, and E uses the same method to build a separate
email ontology while leaving `tdoc-ontology.ttl` unchanged. Schema independence is a
property of the model (§0.B–0.C).

**Three design principles**

1. **Multiple valid designs.** Evaluate candidate schemas against the data and CQs rather
   than treating domain assumptions as final (§0.1).
2. **Iterative design.** Start with the draft schema in normalized E-0 records, test it
   against the CQs, and revise it.
3. **CQs specify scope and completion.** They determine what to model and how to validate
   it. Derive the E-layer CQs from the three deliberation-analysis tasks (§1).

### 0.B The anchor model and its managed links

This ontology represents anchors for unstructured evidence. Two principles govern
connections between E and D.

- **Independent layers.** The formal D layer is an OWL/RDF knowledge graph with explicit
  structure. The unstructured E context layer uses a vector store to retain the richness
  of source text. The schemas remain independent, so adding an unstructured source
  leaves the formal ontology schema unchanged.
- **Anchor links are managed objects.** A foreign key either exists or does not.
  An anchor link has six fields, a five-state lifecycle, and connections to health
  metrics (§5.2).

### 0.C Schema independence and the separate email ontology

An anchor has six fields and is distinct from a binary object property such as
`discussedAtMeeting`. It has a lifecycle and separates easy and hard matches (§5.2).
The separate E ontology defines the Thread, Message, and Delegate structure. The D
ontology remains unchanged, and anchor data carries references between the layers.

| Element | Storage | Anchor model contract |
|---|---|---|
| Formal **D ontology** | Frozen `ontology/schema/tdoc-ontology.ttl` | Email additions leave the formal-layer schema unchanged. |
| E message **body** (`body_original`) | **Qdrant** (`ran{N}_email_chunks`) | Retains the unstructured source of truth. |
| E **structure** (Thread/Message/Delegate) | Separate `ontology/schema/email-ontology.ttl` with its own namespace, version, and SHACL, plus Neo4j labels | Add classes for E tasks while preserving D schema independence. |
| **Anchor link** (E↔D) | **Managed Neo4j relationship**. `entity_URI` stores a string identifier for a D entity. | Data-level ABox references connect instances without coupling TBoxes. |

**Cross-layer references.** The E ontology defines a separate email graph for deliberation
network analysis. The managed anchor object carries ABox references to the unchanged D
`tdoc-ontology.ttl`. Do not use `owl:imports tdoc-ontology.ttl`, which would bring D classes
into E’s logical closure. Resolve the string in an anchor’s `entity_URI` at query time.

### 0.D Four anchor operations and what E-1 implements

The four operations in [email_layer_plan.md](../../../email_layer_plan.md) §1 can operate
without generating or updating an ontology schema. E-1 covers initial state assignment.
Decision area ⑤ defers monitoring and automatic updates to later implementation.

| Anchor operation | E-1 coverage |
|---|---|
| 1. Generate candidate links (candidate_score) | **Partial.** Generate easy matches deterministically. Add hard candidates after E-2 (§7.2). |
| 2. Evaluate health metrics (coverage, drift, consistency, and staleness) | **Deferred** to decision area ⑤, including operation of automatic transitions. |
| 3. Change link state using threshold θ | **Initial state only.** Easy starts `active` and hard starts `candidate`. Defer automatic θ transitions (§7.2-4). Derive θ instead of hard-coding it (§0.1). |
| 4. Inject context at query time | **Represented in the design.** Step 3 retrieval injects context ordered by state, source_tier, and relevance (§8). |

Of the three distinctions from a foreign key in §0.B, the lifecycle state and
`temporal_validity` both have fields in the E-1 output. Recomputing relevance dynamically
belongs to operation 2 and is deferred with the four health metrics. The E-1 build
loads initial values. The table distinguishes future operations.

### Mapping the seven Ontology 101 steps to E-1

| Ontology 101 step | Section | E-1 step |
|---|---|---|
| 1. Domain, scope, and CQs | §1 | Step 1 (start) |
| 2. Reuse existing ontologies | §2 | Step 1 |
| 3. Enumerate terms | §3 | Step 1 |
| 4. Define classes and hierarchy | §4 | Step 1 |
| 5. Define properties, including managed anchors | §5 | Step 1 |
| 6. Define constraints (facets) | §6 | Step 1 |
| 7. Create instances (ABox) | §7 | Step 1, materialized in Neo4j in **Step 2** |
| CQ validation | §9 | **Step 2** CQ gate and **Step 3** query serving |

---

## §1. [Step 1] Define the domain, scope, and competency questions

### 1.1 Domain

The subject is **email deliberation** during 3GPP standardization. D explains what was
decided, and E supplies context on why or how the decision was reached.

### 1.2 Scope

- **In scope:** Thread and message structure, participants, time spans, message volume,
  and anchors to D outputs. There are two anchor types (§5.2).
  - **Easy.** Match TDoc, meeting, agenda item, and specification numbers explicitly
    cited in text to Tdoc, Meeting, AgendaItem, Spec, or Release by exact matching.
    Use `state=active` and `relevance≈1.0`.
  - **Hard.** When emails omit TDoc identifiers, use semantic search and weak
    supervision to propose links to TS section text, Agreement, Resolution, or FFS.
    Start with `state=candidate`. This is the principal evidence-linking task.
- **Other layers.** Decision outcomes belong to D (O⊥F, where the features of
  deliberation characterization remain separate from outcomes). Keep message bodies
  out of the KG and store them in **Qdrant**, the unstructured source of truth (§5.3).

### 1.3 Candidate competency questions — freeze at user gate ③

Derive CQs from the three deliberation-analysis tasks. Step 1 designs an E-layer set
corresponding to D’s 25 CQs. Freeze the number and content after user review.

| Deliberation-analysis task | Example E-layer questions |
|---|---|
| **Provenance Linking** | Which thread preceded the decision for TDoc R1-xxxxxxx (easy anchor)? Which thread discusses a given section of TS 38.213 without naming the TDoc (hard anchor)? |
| **Deliberation Characterization** | Which participants exchanged how many messages, and over what period, just before a RAN1 #90 agreement? What issues occur in threads with 11 or more messages? |
| **Discovery** | Which threads and companies discussed a given Release or WI most actively? |

> Competency questions define completion in the §9 validation gate, following Ontology 101
> principle 3.
>
> **Match CQs to the stage that can answer them.** Step 2 can check easy anchors and E
> structure in the KG. Hard-anchor CQs such as finding threads that discuss a section
> without a TDoc reference need E chunks loaded into Qdrant (E-2 VDB). Freeze separate
> sets in decision area ③. Requiring the hard-anchor set to pass at the KG stage
> would make that stage depend on work that runs later.

---

## §2. [Step 2] Reuse existing ontologies by reference

Ontology 101’s second step is to consider reusing existing ontologies. Reuse here means
referencing D entity IRIs in anchor `entity_URI` fields at the data level and adopting
external standard vocabularies such as FOAF and DCMI Terms in the email ontology.
The E classes belong to `ontology/schema/email-ontology.ttl` with their own namespace
and version. D’s `tdoc-ontology.ttl` remains unchanged (§0.C).

### 2.1 Existing D anchor targets

The design inspected the D TTL (`tdoc-ontology.ttl`, then 33 classes) for node types
that `entity_URI` can reference. It adds no D classes.

- **Easy anchor targets:** `Meeting`, `AgendaItem`, `Spec`, `Release`, `Tdoc`, and `WorkItem`.
- **Hard anchor targets:** `Section` (TS section text), `Agreement`, and `Resolution`
  for deliberations that omit the TDoc number.
- **Participant reconciliation targets:** `Contact` (⊑`foaf:Person`) and `Company`.
  These allow matching an E sender represented as a Delegate.

### 2.2 External vocabulary for the separate email ontology

- The email ontology may import or reference `foaf:Person` for participants,
  `dcterms` for message and thread dates, and the candidate `prov:Entity` if evidence
  supports it (§4). These choices are independent of D TTL imports.

### 2.3 Independent semantic versioning

- Keep `tdoc-ontology.ttl` unchanged. At the design baseline its
  `owl:versionInfo "4.1.0"` remains the same when email support is added (§9 gate).
- Start `email-ontology.ttl` at `owl:versionInfo "1.0.0"` with its own versionIRI
  and priorVersion chain. Manage its semantic version independently from D 4.x (§4.2).
- Keep separate email SHACL shapes in `ontology/schema/email-ontology-shapes.ttl` (§6.4)
  and leave `tdoc-ontology-shapes.ttl` unchanged.

---

## §3. [Step 3] Enumerate terms from the corpus and the six anchor fields

Use the normalized records observed in `corpus/tsg/RAN/email/RAN1/threads.jsonl` (schema
1.0.0) as the primary E vocabulary, alongside the six anchor fields.

- **Thread level (18 keys):** `thread_key`, `wg`, `subject`, `total_messages`, `earliest_date`,
  `latest_date`, `participants`, `participant_count`, `archive_codes`, `bracket_ids`,
  `spec_refs`, `meeting_anchors`, `spec_anchors`, `participant_keys`, `overmerge_suspect`,
  `overmerge_signals`, `messages_in`, and `dedup_removed`.
- **Per message (10 keys):** `index`, `msg_id`, `archive_code`, `date_str`, `date_parsed`,
  `sender_raw`, `subject`, `round_num`, `body_original`, and `body_original_len`, with
  optional `duplicate_archive_codes`.
- **Six anchor fields:** `entity_URI`, `context_chunk_id`, `relevance_score`,
  `temporal_validity`, `source_tier`, and `state` (§5.2).

Use `meeting_anchors`, `spec_anchors`, `bracket_ids`, and `spec_refs` as seeds for easy
anchors. Embed `body_original` into Qdrant for semantic search when finding hard anchors.

---

## §4. [Step 4] Candidate classes and hierarchy

> These are design candidates (§0.1). Corpus measurements and user review determine which
> to adopt in decision area ①.

### 4.1 E classes in the separate email ontology

| Candidate class | Meaning | Observed scale | Status |
|---|---|---|---|
| `EmailThread` | One normalized deliberation thread | 12,387 | Recommended |
| `EmailMessage` | One email message | 204,236 | Recommended, matching the schema instead of using a generic `Message` |
| `Delegate` | Sender parsed from `sender_raw`, eligible for reconciliation to a `Contact` | To measure | Recommended |
| `EmailDiscussion` | Semantic unit within a thread, such as a change of topic | Not measured | Deferred until data and semantic analysis support it |

### 4.2 Recommended implementation: managed relationship, not OWL class

An anchor is a managed object with six fields represented as edge properties. The
design considered two implementations.

- **Recommended: Neo4j relationship properties** on `(E)-[:ANCHORS {six fields}]->(D)`.
  Neo4j natively supports edge properties. This preserves schema independence without
  adding an `AnchorLink` class to a TBox. Runtime logic manages the lifecycle using
  the `state` property.
- **Alternative: an OWL reification class `AnchorLink`.** Consider it only if the
  design needs SHACL inference or formal representation. Keep it in the separate email
  ontology, never in D. Promoting the managed object to a formal class adds complexity,
  so adopt it only if the data warrants it (decision area ①).

### 4.3 Class hierarchy and disjointness

- Follow the D v3.0 entity layer’s pattern of independent classes and a shallow
  hierarchy rather than unnecessary `subClassOf` relationships.
- Consider `EmailThread ⊥ EmailMessage` because the classes represent different
  levels. Confirm with data. Treat `EmailDiscussion` as a potential semantic unit
  until data supports representing it as a class.

---

## §5. [Step 5] Specify properties and the managed anchor object

### 5.1 Internal E structure properties

- `hasMessage` (EmailThread→EmailMessage) and its inverse
  `inThread` (EmailMessage→EmailThread).
- `sentBy` (EmailMessage→**Delegate**) and the design meanings of `sameAs`
  (Delegate→**Contact**, reconciliation) and `worksFor` (Delegate→**Company**).
  Avoid duplicate Contact nodes. Match against the existing 1,000 and keep unmatched
  senders as new Delegate instances. Identity resolution is a separate question for
  decision area ②.
- `repliesTo` (EmailMessage→EmailMessage) is an unimplemented heuristic. Missing
  In-Reply-To/References chains and sparse `round_num` make them poor signals for
  a parent pointer. The primary structure is time order plus thread membership.

> **Implementation decision — keep one bridge between E and D (E⊥D).** The loader
> materializes neither `sameAs` nor `worksFor` as a direct object-property relationship.
> In the measured RAN1 Neo4j graph, Delegate nodes had only outgoing `ANCHORS`
> (238, all provisional). It had zero property-free `SAME_AS_*` or `WORKS_FOR`
> relationships, zero relationships of any type from Delegate to Company, and zero
> non-ANCHORS relationships from Delegate to Contact. A direct edge to a Contact or
> Company would create a second bridge that bypasses the managed anchor and breaks
> structural independence. Reconcile Delegate and Contact using a contact-channel
> `ANCHORS` edge, whose meaning is `sameAs`. Keep `worksFor` only as a TBox declaration
> in email-ontology.ttl, with an empty ABox. Its range `foaf:Organization` is external
> vocabulary and does not couple the core schemas. **E-CQ2-5** checks the invariant:
> `MATCH (d:Delegate)-[r]->(c:Contact) WHERE type(r)<>'ANCHORS'` must yield zero
> ([step1_cq.md](../step1_cq.md) §4).

### 5.2 Anchor link L ⊆ E×D — six fields and a lifecycle

The managed object carries the following data when its relationship is loaded.

| Field | Mapping across E and D |
|---|---|
| `entity_URI` | Neo4j identifier of the target D entity (Tdoc, Section, Agreement, Resolution, Meeting, and others) |
| `context_chunk_id` | Originating chunk ID in E’s Qdrant, representing a message or thread chunk |
| `relevance_score` | Relevance, exactly `1.0` for easy and a semantic similarity score for hard |
| `temporal_validity` | Validity period used to track staleness |
| `source_tier` | `semi-official` or `informal` for email (§6.1) |
| `state` | One of the five lifecycle states (§6.1) |

- **Easy path.** Use `meeting_anchors`, `spec_anchors`, `bracket_ids` (TDoc numbers),
  and `spec_refs` as seeds. Match existing D nodes exactly and load
  `ANCHORS {state=active, relevance=1.0}`.
- **Hard path.** For email without TDoc identifiers, use Qdrant semantic search and
  weak supervision to find candidate `Section`, `Agreement`, and `Resolution`
  targets. Load `ANCHORS {state=candidate}` and let the managed lifecycle (A)
  determine promotion (§6.1 and §7.2).

> **TSG_RAN boundary.** Plenary email anchors and RP-WID collection remain separate
> (§0.4 EP-1). Do not add a link between them when anchoring.

### 5.3 Data properties

- `EmailThread`: `threadKey`, `subject`, `totalMessages`, `earliestDate`,
  `latestDate`, `participantCount`, and advisory `overmergeSuspect`.
- `EmailMessage`: `messageId`, `archiveCode`, `sentDate`, `subject`, `roundNum`,
  and `messageIndex`. The index records ordering within a thread by UTC timestamp,
  then msg_id, then the cleaned file path. It is not identity. The node identity
  key is `sha1(threadKey)[:16] + "#" + sha1(msg_id)[:12]`
  ([email_vdb_specs.md](../../phase-2/design-spec/email_vdb_specs.md) §5.1).
- `Delegate`: derive `delegateId` and `nameSurface` from the display name in
  `sender_raw`. `companySurface` is optional and reserved for when an extraction
  contract for company names exists. E-0 and E-1 leave it unset. Define source
  selection, namesake handling, company changes, and validation before using it.
- **Message body (`body_original`):** store in Qdrant rather than the KG. It remains
  the unstructured source of truth, matching D’s section-text pattern (decision area ④).

---

## §6. [Step 6] Candidate constraints for masking, missing data, and anchors

### 6.1 Anchor constraints and lifecycle

- For `state`, the five values are `candidate`, `provisional`, `active`, `stale`,
  and `retired`. See [anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md)
  §2 and §3 for transitions. Easy starts `active` and hard starts `candidate`.
- `relevance_score` is an xsd:float in `0.0..1.0`. `source_tier` is
  `semi-official` or `informal` for email, never `official`. `temporal_validity`
  records the validity period for staleness checks.
- **Keep the lifecycles distinct.** (A) The anchor link moves from `candidate` through
  `retired` via a relationship property. (B) The deliberation outcome moves from FFS
  through consensus to resolved and concerns node content in deliberation analysis.
  This section specifies (A).
- **Two causes for `active→stale`**, documented in
  [anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §1–2.
  (i) Expiry of `temporal_validity` is structural and independent of θ. A superseding
  D-side Spec release drives it, with no embedding or LLM. (ii) `TDS ≥ θ_drift` depends
  on θ. Apply (i) before (ii), since SI takes priority over TDS
  ([anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §8).
  E-1 demonstrates only (i) (§7.2-4-ii); the later θ path belongs to decision area ⑤.

### 6.2 Candidate cardinalities of E structure

| Property | Candidate cardinality | Observed basis |
|---|---|---|
| `hasMessage` (Thread→Message) | 1..* | 36% of threads had one message; minimum one. |
| `inThread` (Message→Thread) | 1..1 | Every message belongs to one normalized thread; 12,387 thread boundaries were stable. |
| `sentBy` (Message→Delegate) | 1..1 | sender_raw present for 100% of messages; one sender per message. |
| `sameAs` (Delegate→Contact) | 0..1 | Only when reconciliation succeeds. Masking and namesakes mean ambiguous participants stay separate. |
| `ANCHORS` (E→D) | 0..* | Easy was 87.9%. Unmatched records qualify for hard-candidate search rather than being ruled out as unanchored. |

### 6.3 Masking and partial records

- Email addresses were **100% masked** (`[log in to unmask]`) with zero observed leaks.
  The normalized display name is the only identity key. Respondents with the same name
  are a known limitation, with no automatic merge or split. This constrains
  `sameAs` cardinality and the participant key contract (decision area ②).
- **36** messages had empty bodies (0.0176%). Preserve their nodes because metadata
  and anchors may be valid. Preserve the **13** `overmerge_suspect` advisory values
  as data properties rather than forcibly splitting those records.

### 6.4 SHACL synchronization and how anchor facets are validated

- Maintain the E structure-class constraints (EmailThread/EmailMessage/Delegate)
  in `ontology/schema/email-ontology-shapes.ttl` and check it against
  `email-ontology.ttl` for zero drift. Keep `tdoc-ontology-shapes.ttl` unchanged.
- **Anchor facets use loader checks.** With the recommended Neo4j relationship-property
  design (§4.2), SHACL tests RDF instances rather than Neo4j edge properties.
  The loader explicitly raises on invalid `state`, `relevance`, or `source_tier`
  values or ranges. SHACL synchronization covers the E structure classes. Anchor
  facets would fall under SHACL if the reification alternative in §4.2 were adopted.
  Decide the tradeoff between formal SHACL validation and schema independence in
  decision area ①.

---

## §7. [Step 7] Create ABox instances — deterministic easy and weakly supervised hard anchors

Ontology 101’s seventh step creates instances. Rich normalized E records allow minimal use
of LLM synthesis. Handle anchor creation in two parts, easy and hard (§5.2).

### 7.1 Measured scale and E-0 input contract

- **12,387 EmailThread** and **204,236 EmailMessage** instances (204,239 messages_in
  minus three duplicates).
- Input in the design run was `data/corpus/tsg/RAN/email/RAN1/threads.jsonl`,
  schema 1.0.0, with the E-0 normalization gate passing 5/5 checks.

### 7.2 Pipeline

1. **Deterministic structural parsing.** Map threads.jsonl records to
   EmailThread, EmailMessage, and Delegate nodes and data properties (§5.3).
2. **Deterministic easy anchors.** Exact-match the seeds to existing RAN1 Neo4j node
   keys without an LLM. Load `ANCHORS {state=active, relevance=1.0, source_tier}`.
   Pass unmatched records to hard-candidate search rather than concluding that they
   have no anchor.
3. **Weakly supervised hard anchors.** After message bodies are loaded in E-2 VDB,
   combine Qdrant semantic search with weak-supervision signals for `Section`,
   `Agreement`, and `Resolution`, then load `ANCHORS {state=candidate, relevance=score}`.
   E-1 Steps 1 and 2 end at the easy anchors, and hard anchors are added after E-2.
   Embed locally with `BAAI/bge-m3` (§1.2). When judgments or synthesis of
   weak-supervision rules use Claude directly, first obtain explicit permission
   (§1.2 and §critical_no_auto_openrouter) and document possible evaluator bias.
4. **Lifecycle (A) in three implementation stages.**
   - **(i) Initial state.** The E-1 loader assigns only seed values (`active` for
     easy, `candidate` for hard).
   - **(ii) Structural transition demonstration, independent of θ.** The first
     `active→stale` branch relies on expiry of `temporal_validity` without θ, an
     embedding, or an LLM
     ([anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §1–2).
     A superseding D-side Spec release replaces the target section with a later
     Rel-NN and drives expiry. This demonstrates automatic demotion and distinguishes
     the anchor from a static foreign key. SI takes priority over TDS
     ([anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §8),
     so the temporal branch comes first and provides the earliest demonstration of op2/op3.
   - **(iii) Automatic θ-based transitions.** Monitoring and thresholds based on
     the four health metrics (CCR/TDS/SCI/SI) are deferred to decision area ⑤.
     Derive θ from observed distributions rather than arbitrary values
     ([anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §0.2).
5. **Compare with the input.** Match node counts to the 12,387 and 204,236 source
   counts for this measured scope, and record the easy/hard counts and state distribution.

---

## §8. From Step 1 to Steps 2, 3, and 4

Follow the formal D Phase-1 layout
([../../../../formal/RAN1/phase-1/README.md](../../../../formal/RAN1/phase-1/README.md)).

| Step | Work | E-layer application | Ontology 101 and anchor rationale |
|---|---|---|---|
| **Step 1: Ontology** | §1–§7 of this document | Separate email TBox with D frozen, plus ABox design for easy anchors | Seven steps plus the anchor model |
| **Step 2: Database** | Neo4j load and CQ gate | Add the E ABox to **RAN1 Neo4j (7687)**; require a 100% CQ pass rate | Ontology 101 instance creation and CQs |
| **Step 3: Query interface** | Query serving | Reuse the existing `retrieve.py` path (Qdrant and Neo4j) with Claude direct for E nodes and anchors | Serve CQs and inject context at query time (op4) |
| **Step 4: Agent integration** | Integrated use | Answers draw on D and E via cross-layer anchors | Downstream |

> **Step 3 applies op4**, described in
> [anchor_injection_spec.md](../../phase-5/design-spec/anchor_injection_spec.md).
> Starting with formal query results, follow anchors and inject unstructured source
> context ordered by state, source_tier, and relevance. The design reuses the
> `retrieve.py` and Claude-direct route for querying E nodes and anchors.

---

## §9. Completion and verification gates

1. **100% CQ pass rate.** Use Cypher results for every frozen §1.3 CQ in scope. Advance
   after they all pass, with result files for each. The KG gate includes easy and
   structure CQs only. Hard-anchor CQs run after E-2 (§1.3).
2. **Match ABox counts to the input.** In the recorded scope, the counts must match
   exactly, 12,387 EmailThread and 204,236 EmailMessage. If a tolerance is applicable,
   state its magnitude and provide evidence.
3. **Check anchor integrity.** (a) Verify all six fields on every ANCHORS relationship.
   (b) Record easy and hard counts and the distribution of states. (c) Send unmatched
   records to hard-candidate search rather than assuming zero possible anchors.
4. **Check participant reconciliation.** Record the Delegate-to-Contact `sameAs` match
   rate and unresolved remainder after the cap. Avoid merging ambiguous identities.
5. **Keep the two lifecycles separate.** Verify that anchor (A) and deliberation
   outcome (B) states never mix (§6.1).
6. **Verify KG/VDB symmetry.** After hard anchors exist, the symmetric difference
   between thread and message chunks and their KG nodes and anchors must be zero.
7. **Check ontology and shape drift.** The `email-ontology.ttl` TBox and
   `email-ontology-shapes.ttl` must stay in sync (§6.4). Also verify that both
   `tdoc-ontology.ttl` and `tdoc-ontology-shapes.ttl` are byte-for-byte unchanged,
   preserving the frozen D schema (§0.C).
8. **Check the TSG_RAN boundary.** Plenary E anchors stay separate from RP-WID (§0.4 EP-1).

---

## §10. Five design decisions for user review before implementation

This plan describes the decisions that preceded executing E-1: adding
`email-ontology.ttl`, `config/email/RAN{N}/`, the Neo4j ABox, and the frozen CQ set.
Meaning changes follow §3.1.

| # | Decision area | Key questions | Recommended design candidate |
|---|---|---|---|
| ① | **Separate email ontology, frozen D, and anchor representation** | Use a namespace and versionInfo 1.0.0 for Thread, Message, and Delegate in `email-ontology.ttl`? Defer `EmailDiscussion`? Leave `tdoc-ontology.ttl` byte-for-byte unchanged? Use a Neo4j managed relationship or an OWL `AnchorLink` reification on the email side only? | Separate `email-ontology.ttl` (`email:` prefix, `owl:versionInfo "1.0.0"`, no `owl:imports`). Use Thread, Message, and Delegate; defer EmailDiscussion. Freeze `tdoc-ontology.ttl`. Use a managed Neo4j anchor with an entity_URI string. Keep optional future reification in E. |
| ② | **Participant identity reconciliation** | Match E Delegate senders to D `Contact` nodes? How should identical display names be handled? | Reconcile `Delegate` to `Contact` conservatively according to the `sameAs` meaning. Keep ambiguous identities separate. Verify the Contact cap of 1,000 at build time. |
| ③ | **CQ set design** | How many questions should be frozen, what should they check, and how should easy and hard anchor CQs be balanced? | Use the three deliberation-analysis tasks and separate easy from hard questions. Review the number and wording before freezing them. |
| ④ | **Bodies in Qdrant** | Store message bodies only in Qdrant? When can hard-anchor semantic search start? | Keep the unstructured source of truth in Qdrant and add hard anchors after E-2. |
| ⑤ | **Scope of anchor lifecycle (A)** | Seed states only (active/candidate), or also automatic health-based transitions with a monitoring agent and θ? | E-1 assigns seed states only. Automatic transitions are a later capability. Derive θ rather than setting it arbitrarily (§0.1). |

> Confirm class, property, constraint, CQ, and anchor-state candidates against the
> data (§0.1). Do not treat the proposed values as implementation inputs before the
> five decisions are confirmed.
