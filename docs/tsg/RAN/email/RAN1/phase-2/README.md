# E-2: 메일 VDB 구축 (메일 청크 임베딩)

## 목적과 입출력

정규 메시지 본문을 청크로 나누고 로컬 임베딩을 생성하여 `ran1_email_chunks`에 적재합니다. 청크의 메시지·참여자 식별자를 KG와 연결합니다.

## 처리·검증 조건

CQ는 원문 커버리지, 외래키, point·청크 수, 토큰 한도, 벡터 설정과 앵커 신호 상속을 검사합니다. CQ7의 역포함 조건과 빈 본문 예외는 VDB 계약 §9를 따릅니다. CQ8은 분포 기록용입니다.

선택한 WG·원문 범위·현재 적재 상태를 먼저 확인합니다. 실행 결과와 측정값은 각 PC의 로컬 기록에 남기고, 해당 실행의 필수 CQ와 결과 파일로 완료 여부를 판정합니다.

## 현재 계약

- [설계·CQ 계약](design-spec/email_vdb_specs.md)
- [공통 구축·검증 절차](../../email_layer_process.md)

## 실행 도구

- [qdrant/01_load_email_chunks.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-2/qdrant/01_load_email_chunks.py)
- [qdrant/02_refresh_spec_anchor_payload.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-2/qdrant/02_refresh_spec_anchor_payload.py)
- [validation/01_validate_email_vdb_cq.py](../../../../../../scripts/tsg/RAN/email/RAN1/phase-2/validation/01_validate_email_vdb_cq.py)

## 단계 연결

[E-0](../phase-0/README.md) · [E-1](../phase-1/README.md) · [E-3](../phase-3/README.md) · [E-4](../phase-4/README.md) · [E-5](../phase-5/README.md)

<!-- 기존 문서 절 링크의 호환 앵커 -->
<a id="개요"></a>
<a id="구축-기록--완료-s0s5"></a>
<a id="최종-통계"></a>
<a id="로컬-이관-당시-측정값--baaibge-m31024-dim-공간"></a>
<a id="cq-검사-s4"></a>
<a id="step-구성"></a>
<a id="파일-구조"></a>
<a id="문서-구조"></a>
<a id="관련-문서"></a>
<a id="다른-단계"></a>
