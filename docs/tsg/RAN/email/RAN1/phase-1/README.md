# E-1: KG 구축 (메일 노드 적재 + easy · contact 앵커)

## 목적과 입출력

`threads.jsonl`의 정규 레코드를 읽어 `EmailThread`·`EmailMessage`·`Delegate`와 관계를 Neo4j에 적재합니다. 메시지 본문은 E-2의 VDB 입력으로 사용합니다.

## 처리·검증 조건

easy 채널은 기존 `Spec` 노드에, contact 채널은 기존 `Contact` 노드에 `ANCHORS` 관계를 연결합니다. 대상 노드는 `MATCH`로 찾으며, E-1에서 문서 계층 노드를 새로 만들지 않습니다. `Delegate`와 `Contact`의 대응도 `channel='contact'`인 앵커로 관리합니다.

공통 `load_email_kg()`는 적재 직후 메일 계층(E)에서 문서 계층(D)으로 향하는 관계 타입 목록을 검사합니다. 목록이 `['ANCHORS']`와 다르면 `ValueError`로 중단합니다. 앵커의 필드와 상태는 온톨로지 계약을 따릅니다.

선택한 WG·원문 범위·현재 적재 상태를 먼저 확인합니다. 실행 결과와 측정값은 각 PC의 로컬 기록에 남기고, 해당 실행의 필수 CQ와 결과 파일로 완료 여부를 판정합니다.

## 현재 계약

- [설계·CQ 계약](design-spec/email_ontology_specs%28Email_thread%29.md)
- [KG CQ 설계](step1_cq.md)
- [공통 구축·검증 절차](../../email_layer_process.md)

## 실행 도구

- [neo4j/01_load_email_kg.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-1/neo4j/01_load_email_kg.py)
- [validation/01_validate_email_cq.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-1/validation/01_validate_email_cq.py)

## 단계 연결

[E-0](../phase-0/README.md) · [E-2](../phase-2/README.md) · [E-3](../phase-3/README.md) · [E-4](../phase-4/README.md) · [E-5](../phase-5/README.md)

<!-- 기존 문서 절 링크의 호환 앵커 -->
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
