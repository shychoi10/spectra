# E-3: Build hard anchors from semantic and rule-based channels

**English** · [한국어](../../../../../../tsg/RAN/email/RAN1/phase-3/README.md)

## Purpose, inputs, and outputs

Connect email chunks to document-layer evidence through a hard anchor in `candidate` state. Use three semantic retrieval channels (TDoc, resolution, and section) and three rule-based channels (meeting, agenda, and CR).

## Processing and validation

The hard-anchor contract defines channel scoring, threshold θ, sorting, referential integrity, and CQ conditions. This phase uses document-layer nodes and collections as references and creates anchors for email.

Check the selected WG, input scope, and current loading status before running. Keep execution results and measurements in each PC's local records. Verify completion with the required CQs and result files for that run.

## Current contracts

- [Design and CQ contract](design-spec/hard_anchor_spec.md)
- [Shared build and validation process](../../email_layer_process.md)

## Tools

- [qdrant/01_load_resolution_chunks.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/qdrant/01_load_resolution_chunks.py)
- [neo4j/01_generate_hard_anchors.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/neo4j/01_generate_hard_anchors.py)
- [neo4j/02_derive_theta_prune.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/neo4j/02_derive_theta_prune.py)
- [neo4j/03_generate_deterministic_anchors.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/neo4j/03_generate_deterministic_anchors.py)
- [neo4j/04_generate_cr_anchors.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/neo4j/04_generate_cr_anchors.py)
- [validation/01_validate_hard_anchor_cq.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/validation/01_validate_hard_anchor_cq.py)

## Related phases

[E-0](../phase-0/README.md), [E-1](../phase-1/README.md), [E-2](../phase-2/README.md), [E-4](../phase-4/README.md), and [E-5](../phase-5/README.md)

<!-- Compatibility anchors for links to older sections -->
<a id="개요"></a>
<a id="구축-당시-상태--완료-s0s5"></a>
<a id="최종-통계"></a>
<a id="의미검색-채널-연속적인-값-θ-로-자름"></a>
<a id="규칙-기반-채널-상수-하나"></a>
<a id="candidate-합계"></a>
<a id="구축-당시-cq-검사-s4--blocking-1010-pass"></a>
<a id="알려진-한계--section-임베딩-커버리지"></a>
<a id="step-구성"></a>
<a id="파일-구조"></a>
<a id="문서-구조"></a>
<a id="관련-문서"></a>
<a id="다른-단계"></a>
