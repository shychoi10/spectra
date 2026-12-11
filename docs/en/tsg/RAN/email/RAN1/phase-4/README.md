# E-4 — Anchor health and thresholds (θ)

**English** · [한국어](../../../../../../tsg/RAN/email/RAN1/phase-4/README.md)

## Purpose, inputs, and outputs

Read the current anchors and document layer to calculate SI, CCR, TDS, SCI, and a threshold θ for each channel. E-5 uses the resulting manifest to decide which anchors to select.

## Processing and verification

Measure the health metrics and thresholds separately from applying state transitions. `01_release_supersession_demo.py` marks anchors that meet the release supersession conditions as `stale` and records the evidence. Use the health contract to determine the scope of transitions and the CQ criteria.

First, confirm the working group, the scope of original documents, and what has already been loaded. Keep run results and measurements in local records. Check the mandatory CQs and result files from that run to determine whether it is complete.

## Current contracts

- [Design and CQ contract](design-spec/anchor_health_spec.md)
- [Shared build and verification workflow](../../email_layer_process.md)

## Tools

- [neo4j/01_release_supersession_demo.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/01_release_supersession_demo.py)
- [neo4j/02_tds_release_drift.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/02_tds_release_drift.py)
- [neo4j/03_sci_semantic_cohesion.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/03_sci_semantic_cohesion.py)
- [neo4j/04_ccr_coverage.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/04_ccr_coverage.py)
- [neo4j/05_theta_manifest.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/05_theta_manifest.py)
- [verification/cq_probe_anchor_health.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/verification/cq_probe_anchor_health.py)

## Related stages

[E-0](../phase-0/README.md) · [E-1](../phase-1/README.md) · [E-2](../phase-2/README.md) · [E-3](../phase-3/README.md) · [E-5](../phase-5/README.md)

<!-- Compatibility anchors for earlier heading links -->
<a id="개요"></a>
<a id="구축-당시-상태--완료-s0s5"></a>
<a id="최종-통계"></a>
<a id="상태별-앵커-수-상태를-바꾸지-않음"></a>
<a id="건강-지표-4종"></a>
<a id="채널별-θ-4종-코드에-숫자를-직접-적지-않음"></a>
<a id="ccr--7개-클래스에서-앵커가-없는-노드의-비율-cr-채널-추가-후-현재-그래프"></a>
<a id="구축-당시-cq-검사-s4--blocking-1010-pass"></a>
<a id="다시-고정할-때-바뀐-수의-원인"></a>
<a id="step-구성"></a>
<a id="파일-구조"></a>
<a id="문서-구조"></a>
<a id="관련-문서"></a>
<a id="다른-단계"></a>
