# 작업 5: 사후 CQ

`validation/post_validate.py`는 TS 11개·CR 7개·TR 10개, 합계 28개 CQ를 제공합니다. 설계의 멱등성 CQ 5개는 별도 구현 대상입니다. CR-K1은 CRPack에 실린 CR을 모수로 판정하고, CR-K2의 값은 관계가 있는 CR 수/영향 절이 있는 CR 수입니다. RAN4 검증기는 RAN1과 갈라져 SKIP 상태가 없었고 CR-K1·K3 쿼리가 적재에 없는 `TDoc` 라벨과 `MADE_AT` 관계를 썼으므로, RAN1 구현에 맞추고 WG별 문구·회의 예시만 남겼습니다. Neo4j 조회는 READ 세션의 읽기 트랜잭션 안에서 결과를 목록으로 만든 뒤 반환하며, 종료 시 Neo4j·Qdrant 연결을 닫습니다.

| CQ | 실제 확인 내용 |
|---|---|
| TS-C1 | 입력 DOCX 존재 |
| TS-C2 | 로컬 DOCX 파일명 표본을 기록하고 SKIP; FTP 판 비교에는 수집 시점의 버전 목록 필요 |
| TS-K1 | spec의 Section 수 > 0 |
| TS-K2 | level 1이 아닌 Section의 부모 관계 누락 수 = 0 |
| TS-K3 | sectionId 중복 수 = 0 |
| TS-K4·K5 | spec 접두사의 Table·Figure 관계 누락 수 = 0 |
| TS-V1 | spec의 포인트 수 > 0 |
| TS-V2 | 처음 10포인트의 sectionId·specNumber 누락 수 = 0 |
| TS-V3 | 처음 100포인트의 sectionId가 exact 또는 어느 release 변형에 존재하는지; ID가 없으면 SKIP |
| TS-E1 | 대상 TS item 엔터티의 필수 정의 연결과 연결 대상 Section·TS를 확인합니다. CapabilityItem·Procedure는 정의 연결이 필요하고 복수 절을 허용합니다. 나머지 세 클래스는 연결이 선택이며, Section 존재는 TS-K1과 함께 확인합니다 |
| CR-C1 | 전체 CR 입력의 DOC·DOCX 파일 수 > 0 |
| CR-C2 | 로컬 TSG 폴더 수를 기록하고 SKIP; 회의별 커버리지 비교에는 수집 대상 목록 필요 |
| CR-K1 | CRPack에 실린 CR 가운데 reasonForChange가 있는 CR이 있으면 PASS; 대상 회의 CR이 실린 CRPack이 없으면 SKIP; 값은 속성이 있는 CR 수/CRPack CR 수 |
| CR-K3 | CRPack 수를 보여 주지만 고정 SKIP |
| CR-K2 | clausesAffected 대상이 없거나 관계가 하나라도 있으면 PASS; 값은 MODIFIES_SECTION이 있는 CR 수/clausesAffected가 있는 CR 수 |
| CR-V1·V2 | 전체 CR 컬렉션 포인트 존재·처음 10포인트 tdocNumber 확인 |
| TR-C1 | 입력 DOCX·DOC 존재 |
| TR-C2 | 로컬 DOCX·DOC 파일명 표본을 기록하고 SKIP; FTP 판 비교에는 수집 시점의 버전 목록 필요 |
| TR-C3 | 신규 감지 로그 확인을 구현하지 않아 고정 SKIP |
| TR-K1·K4 | TR 노드 필수 속성·노드 수 ≤ 1 |
| TR-K2·K3 | TRImpact·impactsSpec 수를 보여 주지만 고정 SKIP |
| TR-V1·V2 | 해당 TR 포인트 존재·처음 10포인트 필수 메타데이터 |
| TR-V3 | 포인트가 있는데 KG의 TR 노드가 없으면 FAIL. 절별 대조는 아닙니다 |

CQ 결과는 표의 조회 범위와 함께 해석합니다. TS 포인트 수는 spec 기준으로 합산하고 orphan 확인은 어느 release의 일치도 허용합니다. CR의 회의별 KG 조회는 `coalesce(m.canonicalMeetingNumber, m.meetingNumber)`를 전달한 회의 문자열과 비교합니다. 빈 표본의 메타데이터 누락 수는 0이므로 포인트 존재 CQ와 함께 확인합니다.

## 실행 연동

실행된 Task의 CQ만 선택합니다. TS-3 단독 실행은 선택한 규격마다 TS-K1·TS-E1을 실행합니다. 전체 TS 실행에서는 기존 TS-K1에 TS-E1을 추가합니다. 실행기는 WG 전체 엔터티 입력을 재대조하지만 이 사후 CQ는 선택한 규격의 원문 절·정의 연결을 확인합니다. Feature의 검토 근거·assertion 검증은 Feature 적재기의 별도 계약을 따릅니다. TS·TR `ALL`은 파이프라인이 처리·수집 결과의 개별 번호로 풀어 검증합니다. TS 검증기에 `ALL`이 직접 전달되면 SKIP 결과를 반환합니다. CR은 전체 실행 이력과 회의별 수집 기록을 함께 사용하지만 CQ 자체의 일부 범위는 전체입니다.

사후 CQ는 SKIP 이외의 결과가 한 개 이상이고 그 결과가 모두 PASS여야 완료 조건을 충족합니다. 전체 실행은 보고서 저장과 검증기 종료까지 성공한 대상을 `completed`로 기록합니다. 단독 Task의 성공은 해당 Task의 기록과 CQ 결과를 뜻하며 전체 완료 상태로 바꾸지 않습니다. SKIP은 별도로 집계하며, 전체 SKIP이면 해당 대상의 완료를 보류합니다. TS·TR 자동 수집에서 실제 비교한 규격이 한 건 이상이고 모두 같은 판본이면 `NO_CHANGES`, 검사 대상 자체가 0건이면 `NO_TARGETS`로 기록합니다. 두 경우 모두 이번 CQ·전체 완료 기록을 새로 쓰지 않습니다.

TS·TR은 대상별로 판정하므로 여러 대상을 함께 실행해도 통과한 대상의 완료 기록을 유지합니다. CR은 기존 전체 범위 CQ를 한 번 실행해 맡은 회의의 완료를 판정합니다.

CQ 실행·보고서 저장·검증기 종료 예외는 완료를 보류하고 `ERROR: ...`를 기록합니다. 빈 CQ 결과나 명시적 FAIL도 완료를 보류합니다. Task 성공 후 CQ 판정에서 완료 후보 전체가 보류되면 FAILED, 일부만 완료되면 PARTIAL로 끝납니다. 최종 PARTIAL·FAILED는 종료 코드 1입니다.

보고서 요약은 `총 N건: X PASS / Y FAIL` 형식이며, SKIP이 있으면 ` / Z SKIP`을 덧붙입니다.

## 기존 검토의 실행 기록

기존 검토에서 `update_history.json`은 30건이고 개별 `validation_report.json`은 없습니다. TS-1 NO_DATA와 5/5 PASS, TR-1 NO_DATA와 4/4 PASS, CR-1 FAILED와 3/3 PASS가 함께 있는 이력은 과거 저장 값이며 현재 CQ 재측정이 아닙니다. 과거 89/89 PASS와 Neo4j 수치·오류 원인을 이번 검토에서 새로 확인했다고 처리하지 않습니다. 당시 CR-K1·K3 쿼리는 적재에 없는 `TDoc` 라벨과 `MADE_AT` 관계를 썼고 두 CQ는 값과 무관하게 PASS였으므로, 그 시기의 두 CQ 기록은 실제 대상을 본 값이 아닙니다.

읽기 트랜잭션·결과 반환과 JSON 저장·dry-run 경로를 시험했습니다. 당시 상태 파일 저장을 막고 실행 전후 해시를 비교하는 조건에서 사전 검증 V-1부터 V-7까지와 사후 CQ를 Neo4j·Qdrant에 실행한 기록은 다음과 같습니다. 상태 파일 해시는 실행 전후 같았습니다. 사후 CQ는 KG에 있는 TS·TR 키 전부와 CR 전체 범위를 대상으로 했으며 CR 전체 7개 CQ(SKIP 1)는 FAIL 0입니다. TS는 29개 대상 290개 CQ에서 FAIL 2·SKIP 1이며 FAIL은 둘 다 38.173의 TS-K1·TS-V1입니다. TR은 100개 대상 1,000개 CQ에서 FAIL 1·SKIP 300이며 FAIL은 38.763의 TR-V1입니다. 38.173은 TS_SPECS에 없고 원본에 Rel-* 디렉토리가 없으며([Phase-7](../phase-7/README.md)), 38.763은 TR 파일·컬렉션 범위 밖입니다([Phase-9](../phase-9/README.md)). 둘 다 적재 결함이 아니라 KG 키 목록과 적재 범위의 불일치입니다. 최근 회의 RAN4#119의 CR CQ는 모두 PASS이고 CR-K1은 379/379, CR-K2는 220/411입니다. 다른 Phase의 CQ 회귀와 두 번의 실제 적재를 비교한 멱등성 검증은 수행하지 않았습니다.
