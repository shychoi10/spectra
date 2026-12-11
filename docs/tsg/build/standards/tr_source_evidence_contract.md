# TR 원문 근거와 주장 기록

이 문서는 새 PC에서 TR 영향 관계를 구축할 때 적용하는 운영 기준이다. 사용자가 내려받은 원문과 검토 입력을 기준으로 주장을 검증하고, 출처와 판정 범위를 함께 보존한다.

## 주장과 검증된 관계

- `TRImpact`는 원래 주장을 보존한다. `NoChange`도 주장 기록에 포함하며, 보고서의 `Completed` 상태와 TS 반영 여부는 별도로 확인한다.
- `EvidenceAssertion`과 `EvidenceFragment`는 판정 방법, 원문 위치·SHA256·인용을 연결한다. 실제 원문과 검토 입력은 각 PC에서 준비한다.
- `source_verified`인 `NewTS`·`NewSection`·`ExtendSection`만 `impactsSpec`·`impactsSection` 및 역관계를 생성한다. 후보는 `candidateImpactsSpec`·`candidateImpactsSection`으로 구분한다.
- `impactType`은 원래 제안 종류이고 `verifiedImpactScope`는 근거가 지지하는 범위다. 새 규격·새 절·기존 절 변경은 각각 `new_specification`·`new_section`·`existing_section_change`로 구분한다. 정의·분석 재사용은 해당 근거 범위로 조회한다.
- `NoChange` 검증에는 변경이 없음을 뒷받침하는 명시적 근거 또는 명시된 규칙과 완결된 범위 근거, 판정 범위·검토 방법이 필요하다. 검증 범위는 `explicit_no_change`다.
- `scopeAssessment`에는 작업 범위·설명·현재 원문 근거를 연결한다. `pending`·`rejected`에 검증 범위를 자동으로 채우지 않는다.
- 논의·권고 근거는 `discussesSpec`·`recommendsChangeToSpec`으로 구분한다. 실제 반영 관계로 승격할 때는 해당 반영을 지지하는 원문을 확인한다.

## 입력과 갱신

WG별 입력은 `ontology/input/tsg/RAN/formal/TR/{WG}/tr_impact_evidence.json`이다. [빈 신원 판정 양식](../../../../ontology/config/tr_source_identity_resolutions.example.json)과 [설치 안내](../../../common/process/internal_install_guide.md)를 따라 자신의 원문 SHA와 공식 자료를 대조한 검토 입력을 준비한다.

생성·적재 때 현재 원문 바이트의 SHA256과 인용을 다시 확인한다. 원문이 바뀌면 새 의미 판정이 필요하다. 원문에서 추가 발견한 주장(source-discovery)은 실제 발견 기록과 입력 행의 주장 식별자(claim identity)가 일치해야 한다. 원래 입력 주장과 추가 발견 주장의 대상 수(분모)를 따로 기록한다. `Agreed CR` 판정은 해당 문서를 승인한 회의록 처분의 `approvalEvidence`를 요구한다.

`reconcile_tr_impact_evidence.py`와 `reconcile_tr_source_identity.py`는 기본 읽기 전용이다. `--apply`는 변경 전 노드·관계·벡터 payload와 필요한 전체 벡터를 새 복구 기록에 보존하고, 상태가 바뀌지 않았는지 확인한 뒤 반영한다. [갱신 안내](../../../common/process/internal_update_guide.md)에 따라 선택 범위의 결과와 검증 기록을 남긴다.
