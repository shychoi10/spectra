# E-3: hard 앵커 (의미검색 3채널 + 규칙 기반 채널)

## 목적과 입출력

메일 청크와 문서 계층의 근거를 `candidate` 상태의 hard 앵커로 연결합니다. tdoc·resolution·section 의미검색 채널과 meeting·agenda·cr 규칙 기반 채널을 구분합니다.

## 처리·검증 조건

채널별 점수·θ 산출·정렬·참조 무결성과 CQ 조건은 hard 앵커 계약을 따릅니다. 문서 계층의 노드와 컬렉션은 참조 대상으로 사용하며 이메일 앵커를 생성합니다.

선택한 WG·원문 범위·현재 적재 상태를 먼저 확인합니다. 실행 결과와 측정값은 각 PC의 로컬 기록에 남기고, 해당 실행의 필수 CQ와 결과 파일로 완료 여부를 판정합니다.

## 현재 계약

- [설계·CQ 계약](design-spec/hard_anchor_spec.md)
- [공통 구축·검증 절차](../../email_layer_process.md)

## 실행 도구

- [qdrant/01_load_resolution_chunks.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/qdrant/01_load_resolution_chunks.py)
- [neo4j/01_generate_hard_anchors.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/neo4j/01_generate_hard_anchors.py)
- [neo4j/02_derive_theta_prune.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/neo4j/02_derive_theta_prune.py)
- [neo4j/03_generate_deterministic_anchors.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/neo4j/03_generate_deterministic_anchors.py)
- [neo4j/04_generate_cr_anchors.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/neo4j/04_generate_cr_anchors.py)
- [validation/01_validate_hard_anchor_cq.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-3/validation/01_validate_hard_anchor_cq.py)

## 단계 연결

[E-0](../phase-0/README.md) · [E-1](../phase-1/README.md) · [E-2](../phase-2/README.md) · [E-4](../phase-4/README.md) · [E-5](../phase-5/README.md)

<!-- 기존 문서 절 링크의 호환 앵커 -->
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
