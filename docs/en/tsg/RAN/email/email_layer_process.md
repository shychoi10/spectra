# Email Layer E — Build and verification workflow

**English** · [한국어](../../../../tsg/RAN/email/email_layer_process.md)

This document covers input checks, design, implementation, verification, and run records for the email layer. Choose the working group (WG) and input scope first, then check the WG's configuration and build status. Each stage's design contract and competency questions (CQs) define its inputs, outputs, and completion criteria. Use the records for that run to establish the result.

## §1. Shared work cycle (S0–S5)

| Stage | Work | Outputs and conditions to check |
|---|---|---|
| S0: Inspect input | Check input formats, identifiers, and what is already loaded for the selected scope. | Input scope, field semantics, omissions, duplicates, and lookup date |
| S1: Write the design spec | Define classes, relationships, payloads, anchors, and failure conditions before implementation. | The WG contract under `phase-*/design-spec/` |
| S2: Verify the design spec | Check input-to-schema mappings, cardinality, reference and state rules, and CQs. | Conditions reviewed, evidence, and scope |
| S3: Implement and run | Run the collector, loader, embedder, and anchor processor according to the contract. | Actual outputs, idempotence, and conditions for resuming after interruption |
| S4: Verify results | Check identifiers, counts, and references across input, KG, and VDB, and run the stage's CQs. | All required CQs pass, with result files |
| S5: Record the run | Preserve scope, time, configuration, artifacts, and check results. | Local records under `logs/tsg/RAN/email/RAN{N}/phase-*/` for the WG and stage |

Manage run records according to the [record-keeping standard](../../../common/standards/record_keeping_standard.md). The current design documents hold inputs, behavior, and verification conditions. Keep measurements in the corresponding run records.

## §2. Pipeline stages and current contracts

The entry points below are for RAN1. Check the chosen WG's configuration and input readiness before following its contract.

| Stage | Scope | Design and operations entry points |
|---|---|---|
| E-0: Collect and normalize | Prepare normalized records from original email and verify message identities and thread relationships. | [E-0](RAN1/phase-0/README.md) |
| E-1: KG | Load email-layer nodes and relationships and the easy and contact anchors. | [Ontology contract](RAN1/phase-1/design-spec/email_ontology_specs(Email_thread).md), [CQ design](RAN1/phase-1/step1_cq.md) |
| E-2: VDB | Create body chunks and embeddings tied to message and thread identities. | [VDB contract](RAN1/phase-2/design-spec/email_vdb_specs.md) |
| E-3: Hard anchors | Link message chunks to evidence in the document layer. | [Hard anchor contract](RAN1/phase-3/design-spec/hard_anchor_spec.md) |
| E-4: Health and state transitions | Manage anchor confidence, state, and transition conditions. | [E-4](RAN1/phase-4/README.md) |
| E-5: Query-time context injection | Attach email context that meets the requirements to query results. | [Injection contract](RAN1/phase-5/design-spec/anchor_injection_spec.md) |

Follow the input dependencies and prerequisites in each stage's contract. For incremental collection, reloading, or verification, use that stage's operations procedure and record the input scope.

<a id="3-현재-위치--다음에-잡을-디테일"></a>

## §3. Run acceptance checklist

- Confirm the chosen WG, input paths, processing scope, and configuration.
- Reconcile message, thread, and chunk IDs and KG-to-VDB references.
- Check anchors against the target, channel, field, and state rules in the contract.
- Apply thresholds supported by the stage's manifest and evidence.
- Label email context with its `source_tier` and distinguish it from evidence verified directly in a specification.
- At query time, use the contract's selection, join, and citation rules to attach context as part of the read path.
- Check result files for a PASS on every mandatory CQ. Record a zero-count, missing, failed, or unexecuted result with its reason and scope.
- Judge completion from the required check results and outputs of the current run.

For model and embedding settings, use the [embedding guide](../../../common/process/internal_embedding_guide.md) and the stage execution contract together.
