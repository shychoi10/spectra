# 작업 5: Orchestrator + Validation

RAN2 Meeting Pipeline의 사전 연결·벡터 공간 검사와 사후 CQ를 설명합니다. 실제 라이브 CQ는 이번 검토에서 실행하지 않았습니다.

## 사전 검사

V-0은 설정한 DB 대상이 하위 적재기의 실제 대상과 같은지 먼저 대조합니다. V-1은 Neo4j에 `RETURN 1`을 보내고 Qdrant의 `get_collections()` 호출 성공 여부를 확인합니다. 특정 TDoc 컬렉션의 존재 여부를 검사하는 단계는 아닙니다. Neo4j 검사는 READ 세션의 `execute_read` 콜백 안에서 결과를 읽습니다. 미리보기는 V-1 연결 검사를 생략합니다.

V-2는 회의 식별자 형식과 현재 설정 범위 #93~#135를 검사합니다. V-3는 단일 Task 실행 시 상태 파일의 선행 Task 완료 여부를 검사합니다. 구현의 Task 4 선행 조건은 Task 1·2이며, Spec §3.0·§3.4의 Task 1 조건과 구분합니다. V-3는 구현의 두 Task 완료를 검사합니다.

V-4는 실행에 Task 4가 포함될 때 Qdrant의 실제 벡터 차원과 컬렉션에 선언된 인코더 차원을 견줍니다. 컬렉션 부재는 기존 정책대로 통과하고, 접근 실패·JSON 오류·잘못된 응답 구조·차원 변환 실패는 거절합니다. 같은 차원만으로 모델 동일성을 증명하지는 않습니다. 이전 점검의 GET 응답은 `ran2_tdoc_chunks` 1,138,334개 포인트, 1024차원, Cosine이었습니다.

## CQ와 기록 순서

시나리오 A·C는 사전 검사 → Task 1~4 → CQ·결과 저장 → 검증기 종료 → 완료 상태·성공 이력 순서로 실행합니다. CQ가 한 개 이상이고 모두 통과해야 완료로 기록하며, CQ FAIL·ERROR는 `partial`과 종료 코드 1로 전달합니다.

| CQ | 구현에서 확인하는 것 | 남은 기준 문제 |
|---|---|---|
| K1·K2 | Meeting 존재·TDoc 수 | K2는 양수 여부이며 Spec의 Task 1 개수 일치와 다릅니다 |
| K2a | Phase-1 참조 노드 개수 | WorkingGroup 노드는 집계하지 않습니다 |
| K3·K3a·K3b | 결의·요약·삽입 콘텐츠 수 | Spec은 RAN2 K3a·K3b를 제외하지만 구현은 조회 결과가 있으면 개수와 관계없이 통과시킵니다. 결과 행이 없으면 실패합니다 |
| K4 | TDoc와 Meeting 연결 | 대상 후보 범위와 연결 누락 기준은 그대로입니다 |
| K5·K6 | 중복 | 노드 수 대신 매칭된 경로 수를 세는 문제를 남겼습니다 |
| V1·V2 | 포인트 수·필수 메타데이터 | meetingId 필터는 그 키가 없는 포인트를 숨깁니다 |
| V3 | KG-only·VDB-only 키와 디스크 근거 집계 | 실제 교차 CQ는 다시 실행하지 않았습니다 |
| V4 | chunkId 중복 | chunkId 누락·공백·형식 오류와 중복은 실패합니다. 조회 결과가 빈 경우는 통과할 수 있습니다 |

CQ Cypher 원문과 판정식은 변경하지 않았습니다. 쿼리는 READ 세션의 `execute_read` 안에서 결과를 모두 읽어 반환하며, 문서 파일을 읽은 핸들은 닫습니다. 한 쿼리 그룹의 목록 생성 도중 예외가 나면 그 그룹에서 앞서 계산한 개별 결과는 보고서에 추가되지 않고, 해당 그룹 전체의 실패 항목이 기록됩니다.

## 이전 점검의 실행 기록

`logs/tsg/RAN/formal/RAN2/phase-10/update_history.json`을 끝까지 직접 읽었습니다. 26건은 success 24건·partial 2건, 시나리오 B 24건·A 2건이고, CQ는 모두 N/A입니다. 로그 디렉토리에는 이 파일만 있어 기존 `pipeline.log`나 `validation_report.json`을 다시 확인할 수 없습니다.

과거 12/13 PASS와 CQ-V3 후행 공백 2건 FAIL 주장은 이 기록으로 입증되지 않습니다. 기존 문서의 결의 53개·CQ 예상 수치도 이번 실측 결과로 사용하지 않습니다. Phase-6의 수정이나 실제 payload에 남은 공백 여부를 여기서 검증 완료로 처리하지 않습니다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN2/phase-10
python3 -m pipelines.meeting_pipeline RAN2#135 --validate-only
python3 -m pipelines.meeting_pipeline RAN2#135 --validate-only --dry-run
python3 -m pipelines.meeting_pipeline RAN2#135
```

기본 설정 디렉토리는 이 Phase의 `config/`입니다. `--config`에는 절대 경로나 Phase 기준 디렉토리를 전달합니다. 검증 전용 미리보기는 DB 읽기를 수행하지만 검증 리포트와 로그 디렉토리를 만들지 않습니다.

임시 자료와 가짜 클라이언트의 회귀 검사 39개 및 목록 탐색 2개 검사를 통과했고 공통 벡터 공간 검사도 120/120 통과했습니다. 실제 다운로드·변환·적재·라이브 CQ는 실행하지 않았습니다.
