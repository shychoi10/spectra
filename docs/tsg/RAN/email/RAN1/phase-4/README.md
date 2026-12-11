# E-4: 앵커 건강도 · θ (앵커 관리 기반)

## 목적과 입출력

현재 앵커와 문서 계층을 읽어 SI·CCR·TDS·SCI 지표와 채널별 θ를 계산합니다. 결과 manifest를 E-5의 선별 조건에 사용합니다.

## 처리·검증 조건

지표·θ 계산과 상태 전이 실행을 구분합니다. `01_release_supersession_demo.py`는 release 대체 조건에 맞는 앵커를 `stale`로 표시하고 근거를 기록합니다. 전이 범위와 CQ 조건은 건강도 계약을 따릅니다.

선택한 WG·원문 범위·현재 적재 상태를 먼저 확인합니다. 실행 결과와 측정값은 각 PC의 로컬 기록에 남기고, 해당 실행의 필수 CQ와 결과 파일로 완료 여부를 판정합니다.

## 현재 계약

- [설계·CQ 계약](design-spec/anchor_health_spec.md)
- [공통 구축·검증 절차](../../email_layer_process.md)

## 실행 도구

- [neo4j/01_release_supersession_demo.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/01_release_supersession_demo.py)
- [neo4j/02_tds_release_drift.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/02_tds_release_drift.py)
- [neo4j/03_sci_semantic_cohesion.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/03_sci_semantic_cohesion.py)
- [neo4j/04_ccr_coverage.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/04_ccr_coverage.py)
- [neo4j/05_theta_manifest.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/neo4j/05_theta_manifest.py)
- [verification/cq_probe_anchor_health.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-4/verification/cq_probe_anchor_health.py)

## 단계 연결

[E-0](../phase-0/README.md) · [E-1](../phase-1/README.md) · [E-2](../phase-2/README.md) · [E-3](../phase-3/README.md) · [E-5](../phase-5/README.md)

<!-- 기존 문서 절 링크의 호환 앵커 -->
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
