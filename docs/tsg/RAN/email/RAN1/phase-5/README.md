# E-5: 맥락 주입 (질의할 때 심의 맥락을 함께 넣기)

## 목적과 입출력

질의 시점에 앵커와 원문 청크를 조회해 이메일 문맥을 답변 파이프라인에 전달합니다. hard 청크 `_deliberation_context`, easy 스레드 포인터 `_deliberation_threads`, 직접 검색 `_deliberation_direct`를 구분합니다.

## 처리·검증 조건

hard 채널의 상태·채널·θ와 tier 조건, easy 포인터 처리, 직접 채널의 검색 범위·상한은 각 계약을 따릅니다. 인용 가능한 원문 청크와 스레드 포인터를 구분하고 조회 실패를 해당 블록의 진단에 기록합니다. 역조인 주입과 직접 검색은 각각의 manifest·CQ로 확인합니다.

선택한 WG·원문 범위·현재 적재 상태를 먼저 확인합니다. 실행 결과와 측정값은 각 PC의 로컬 기록에 남기고, 해당 실행의 필수 CQ와 결과 파일로 완료 여부를 판정합니다.

## 현재 계약

- [설계·CQ 계약](design-spec/anchor_injection_spec.md)
- [직접 검색 채널 계약](design-spec/direct_query_channel_spec.md)
- [공통 구축·검증 절차](../../email_layer_process.md)

## 실행 도구

- [neo4j/01_injection_manifest.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/neo4j/01_injection_manifest.py)
- [qdrant/01_direct_channel_theta.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/qdrant/01_direct_channel_theta.py)
- [validation/01_validate_injection_cq.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/validation/01_validate_injection_cq.py)
- [validation/02_validate_direct_channel_cq.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/validation/02_validate_direct_channel_cq.py)

## 단계 연결

[E-0](../phase-0/README.md) · [E-1](../phase-1/README.md) · [E-2](../phase-2/README.md) · [E-3](../phase-3/README.md) · [E-4](../phase-4/README.md)

<!-- 기존 문서 절 링크의 호환 앵커 -->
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
