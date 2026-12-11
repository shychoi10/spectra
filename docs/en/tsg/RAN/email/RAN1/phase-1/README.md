# E-1: Build the email knowledge graph and add easy and contact anchors

**English** · [한국어](../../../../../../tsg/RAN/email/RAN1/phase-1/README.md)

## Purpose, inputs, and outputs

Read the normalized records in `threads.jsonl` and load `EmailThread`, `EmailMessage`, `Delegate`, and their relationships into Neo4j. E-2 uses the message bodies as vector database input.

## Processing and validation

The easy channel adds `ANCHORS` relationships to existing `Spec` nodes, and the contact channel adds them to existing `Contact` nodes. The loader finds targets with `MATCH`. E-1 does not create nodes in the document layer. A `Delegate` to `Contact` match is also an anchor and uses `channel='contact'`.

The shared `load_email_kg()` checks the list of relationship types crossing from the email layer (E) to the document layer (D) immediately after loading. If the list is not `['ANCHORS']`, it raises `ValueError`. Anchor fields and states follow the ontology contract.

Before starting, confirm the chosen working group, source scope, and existing graph state. Save execution results and measurements in the local records on the PC where the build ran. Use the required competency questions (CQs) and result files for that run to decide whether the build is complete.

## Current contract

- [Design and CQ contract](design-spec/email_ontology_specs(Email_thread).md)
- [KG CQ design](step1_cq.md)
- [Shared build and validation procedure](../../email_layer_process.md)

## Execution tools

- [neo4j/01_load_email_kg.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-1/neo4j/01_load_email_kg.py)
- [validation/01_validate_email_cq.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-1/validation/01_validate_email_cq.py)

## Related stages

[E-0](../phase-0/README.md) · [E-2](../phase-2/README.md) · [E-3](../phase-3/README.md) · [E-4](../phase-4/README.md) · [E-5](../phase-5/README.md)

<!-- Compatibility anchors for older section links -->
<a id="개요"></a>
<a id="구축-기록--완료-s0s5"></a>
<a id="최종-통계"></a>
<a id="앵커-범위--계획과-실제의-차이"></a>
<a id="cq-검사-s4"></a>
<a id="입력의-한계-e-0-에서-이어받음"></a>
<a id="step-구성"></a>
<a id="파일-구조"></a>
<a id="문서-구조"></a>
<a id="관련-문서"></a>
<a id="다른-단계"></a>
