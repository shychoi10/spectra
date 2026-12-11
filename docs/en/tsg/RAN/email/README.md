# SPECTRA email layer

**English** · [한국어](../../../../tsg/RAN/email/README.md)

This documentation covers building an ontology, knowledge graph (KG), and vector database (VDB) from **mailing-list conversations** in the 3GPP standardization process. Anchor links connect the conversations to the existing **3GPP document data**, including TS, TR, CR, and TDoc.

- The **document layer (D)** holds structured 3GPP documents and records *what* was decided.
- The **email layer (E)** holds message bodies and captures *why and how* decisions were reached.
- A single relationship type, the **anchor link** (`ANCHORS`), connects the email layer to the document layer. An anchor has six fields, not just a foreign key. The loader enforces `ANCHORS` as the only E-to-D relationship type.

The email layer complements the structured document layer in SPECTRA retrieval and analysis.

## How the email layer is used

Connect mailing-list discussions to relevant TS, TR, CR, and TDoc material, then check the health and state of those links. When answering a question, retrieve relevant discussion with the document evidence and include both in the answer inputs. Deliberation analysis examines how features of a discussion relate to CR outcomes. Consult the document index and WG guides below for stage implementation and measurement scope.

### Email body and attachment coverage

E-2 chunks the normalized message's `body_original` for retrieval. Check which content is searchable for each source form.

| Material | Current processing | What to verify against the original |
|---|---|---|
| Plain text body | Prefer `text/plain` and remove quoted replies and disclaimer boilerplate | Open the original message in `source/messages/` if you need removed quoted text |
| HTML body tables | If there is no `<pre>` block, extract text from `<body>` using line breaks and tabs to distinguish table rows and adjacent cells | Merged cells, what the headings apply to, and how the table relates to surrounding text |
| Equations in the body | Treat the equation string remaining in the body as text | Open the original when symbols, subscripts, or operation structure appear only in HTML or an image |
| Attached documents and images | E-0 stores original files and links selected attachments to the thread | Document content, figures, curves, axes, legends, and tables and equations in the attachment |

Attachment preservation and body retrieval use separate paths. `source/` above sits under each WG's email data root, `data/corpus/tsg/RAN/email/<WG>/`. If an attachment supports a claim, open the file directly under `data/corpus/tsg/RAN/email/<WG>/source/attachments/{archive_code}/{msg_id}/` and record the email identifier and file path. Automated figure interpretation or full attachment retrieval would need separate extraction and search paths.

## Design scope: anchor operations and deliberation analysis

The email layer covers both perspectives, taking their **union**, not only the part they share.

- **Four anchor operations.** Create candidate links, assess health metrics, transition state, and inject context at query time (op4).
- **Three deliberation analysis tasks** (Deliberation-to-Provision Provenance Mining). Link sources, characterize deliberation, and discover outcomes.

Anchor generation and source linking are the only overlap. The other operations are unique to their respective perspectives.

- **Anchor operations only.** Query-time context injection (op4), and a cycle that keeps the layers separate, monitors anchor health continuously, and injects context. The email layer includes this functionality as a system extension in addition to deliberation analysis.
- **Deliberation analysis only.** Outcome discovery seeks rules that explain a CR outcome `O` using deliberation features `F`. It has no counterpart in anchor operations.

Both perspectives are needed to include the monitoring cycle and op4. See [email_layer_plan.md](email_layer_plan.md) sections 1 and 4 and the [email ontology specifications, section 0.D](RAN1/phase-1/design-spec/email_ontology_specs(Email_thread).md).

## Document index

| Topic | Document |
|---|---|
| Overall plan, starting with RAN1 and extending to RAN2–RAN5 | [email_layer_plan.md](email_layer_plan.md) |
| Ontology 101 methodology reference | `references/noy_mcguinness_ontology101_2001.pdf` in the original development materials. This historical reference is excluded from the distribution: `docs/tsg/RAN/email/references/noy_mcguinness_ontology101_2001.pdf` |
| Sources for collection methods | [collection/README.md](collection/README.md) |
| Stage documentation per WG | `RAN1/` through `RAN5/`, with `phase-0` to `phase-7` for each WG |
| S0–S5 workflow within a stage | [email_layer_process.md](email_layer_process.md) |

### Stages, using RAN1 as the reference

| Stage | Role | Document |
|---|---|---|
| E-0 | Collect and normalize email | [phase-0/README.md](RAN1/phase-0/README.md) |
| E-1 | Build the KG with email nodes and easy and contact anchors that can be established without the body text | [phase-1/README.md](RAN1/phase-1/README.md) |
| E-2 | Embed email chunks and build the VDB | [phase-2/README.md](RAN1/phase-2/README.md) |
| E-3 | Build hard anchors with three semantic-search channels and a rule-based channel | [phase-3/README.md](RAN1/phase-3/README.md) |
| E-4 | Check anchor health and use gate threshold θ to transition state | [phase-4/README.md](RAN1/phase-4/README.md) |
| E-5 | Inject context at query time (op4) | [phase-5/README.md](RAN1/phase-5/README.md) |
| E-6 | Characterize deliberation by calculating `F` | `phase-6/README.md` is outside the current distribution: `docs/tsg/RAN/email/RAN1/phase-6/README.md` |
| E-7 | Discover decision rules `R` that explain `O` using `F` | `phase-7/README.md` is outside the current distribution: `docs/tsg/RAN/email/RAN1/phase-7/README.md` |

RAN2–RAN5 keep their own measured results in identically named `phase-0` through `phase-7` directories.

## Design rules

See section 1 of the plan for details.

- **Maintain an independent email ontology.** Keep `ontology/schema/tdoc-ontology.ttl` unchanged and maintain email structure in `ontology/schema/email-ontology.ttl`. In Ontology 101 step 2, reuse means referencing a document-layer IRI as the anchor's `entity_URI`, without editing that ontology. Anchors alone connect the layers.
- **Follow the existing layout for code and outputs.** Keep TTL under `ontology/`, use WG-prefixed Qdrant collections on port 6333, and keep only planning and stage documentation in `docs/`.
- **Keep original email in the email data tree.** Originals go under `data/corpus/tsg/RAN/email/{unit}/source/` and derived outputs under `data/corpus/tsg/RAN/email/{unit}/derived/`. The six units are RAN1–RAN5 and **TSG_RAN**, the same partition structure as TR data under `data/`. TSG_RAN is the RAN plenary mailing list, not RP-WID. See [collection/](collection/README.md) for collection documentation.
- **Preserve WG-specific input interpretation.** Each WG entry point defines its own source format and decision criteria. Shared modules handle operations that use the same input and output contracts.

> Verify results for each selected WG, input scope, and embedding space. Keep CQs and artifacts in the PC's local run records. When expanding the original data or changing the embedding model, rerun CQs for the affected stages. Follow the stage documents above and section 4 of the plan for E-0 through E-7 inputs, outputs, and checks.

## WG entry points and shared implementation

Use the entry point under `scripts/tsg/RAN/email/{WG}/phase-{N}/` for the WG you are building. Shared modules below cover common procedures. The entry points pass the collection, document number prefix, input paths, and WG-specific decision criteria. E-1 and E-2 require E-0 normalized output whose `wg` equals the selected WG. They reject missing WG metadata or mixed-WG inputs before loading.

| Stage | Shared implementation | Shared responsibilities |
|---|---|---|
| E-1 | [email_kg_loader.py](../../../../../scripts/tsg/RAN/email/common/phase-1/email_kg_loader.py) | Load email KG and block writes in dry runs |
| E-2 | [email_chunk_loader.py](../../../../../scripts/tsg/RAN/email/common/phase-2/email_chunk_loader.py) | Validate chunks and vectors before loading collections |
| E-3 | [semantic_anchors.py](../../../../../scripts/tsg/RAN/email/common/phase-3/semantic_anchors.py), [anchor_statistics.py](../../../../../scripts/tsg/RAN/email/common/phase-3/anchor_statistics.py) | Generate semantic anchor candidates and compute score distributions |
| E-4 | [tds_engine.py](../../../../../scripts/tsg/RAN/email/common/phase-4/tds_engine.py) | Compute anchor state and distribution metrics |
| E-5 | [email_injection_build.py](../../../../../scripts/tsg/RAN/email/common/phase-5/email_injection_build.py) | Prepare context injection inputs and outputs |

Apply common changes in these modules. Update WG differences in the corresponding entry point settings or decision functions. E-5 list and manifest generation remain responsibilities of individual entry points. After making changes, run the `scripts/tsg/RAN/email/common/phase-{N}/test_*.py` regression tests sequentially and cover both expected and rejected inputs.
