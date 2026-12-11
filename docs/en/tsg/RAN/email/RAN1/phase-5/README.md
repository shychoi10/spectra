# E-5 — Adding deliberation context at query time

**English** · [한국어](../../../../../../tsg/RAN/email/RAN1/phase-5/README.md)

## Purpose, inputs, and outputs

Look up anchors and original chunks when a query runs, then pass relevant email context to the answer pipeline. The outputs distinguish hard-anchor chunks in `_deliberation_context`, easy-anchor thread pointers in `_deliberation_threads`, and direct search results in `_deliberation_direct`.

## Processing and verification

Follow the contracts for hard-anchor states, channels, θ, and evidence tiers, as well as easy-anchor pointers and direct-search scope and caps. Distinguish citable chunks containing original text from pointers to threads. Record lookup failures in the affected output block's diagnostics. Verify both reverse-join enrichment and direct search against their respective manifests and CQs.

First, confirm the working group, the scope of original documents, and what has already been loaded. Keep run results and measurements in local records. Check the mandatory CQs and result files from that run to determine whether it is complete.

## Current contracts

- [Design and CQ contract](design-spec/anchor_injection_spec.md)
- [Direct search channel contract](design-spec/direct_query_channel_spec.md)
- [Shared build and verification workflow](../../email_layer_process.md)

## Tools

- [neo4j/01_injection_manifest.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/neo4j/01_injection_manifest.py)
- [qdrant/01_direct_channel_theta.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/qdrant/01_direct_channel_theta.py)
- [validation/01_validate_injection_cq.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/validation/01_validate_injection_cq.py)
- [validation/02_validate_direct_channel_cq.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/validation/02_validate_direct_channel_cq.py)

## Related stages

[E-0](../phase-0/README.md) · [E-1](../phase-1/README.md) · [E-2](../phase-2/README.md) · [E-3](../phase-3/README.md) · [E-4](../phase-4/README.md)

<!-- Compatibility anchors for earlier heading links -->
<a id="개요"></a>
<a id="상태--s0s5-완료---s6-은-로컬-공간에서-다시-계산한-뒤-45-cq-511-fail"></a>
<a id="최종-통계"></a>
<a id="주입-대상-앵커-전체-읽기만-함--주입-파라미터는-e-4-와-차이-0"></a>
<a id="θ_approve--hard-채널-조건-e-4-값을-그대로-씀-코드에-숫자를-직접-적지-않음"></a>
<a id="top-k--상한-점수-순위가-있는지에-따라-방법이-다름"></a>
<a id="주-시험-표본의-실제-주입량-cq-51"></a>
<a id="cq-검사-s4--blocking-77-pass"></a>
<a id="cq-검사-s6-질문메일-직접-채널--원격-공간-55-로컬-공간-45"></a>
<a id="s6--로컬-공간에서-다시-계산한-결과"></a>
<a id="알려진-한계"></a>
<a id="step-구성"></a>
<a id="파일-구조"></a>
<a id="문서-구조"></a>
<a id="관련-문서"></a>
<a id="다른-단계"></a>
