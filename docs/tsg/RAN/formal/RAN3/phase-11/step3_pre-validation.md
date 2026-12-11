# 작업 3: V-0~V-7 사전 검사

`validation/pre_check.py`의 `run_pre_checks`가 아래 검사 결과를 모읍니다. 실패가 있으면 CLI는 Task 실행 전에 종료 코드 1로 끝납니다.

| 검사 | 현재 구현 |
|---|---|
| V-0 | 전체 실행과 DB 반영 Task의 사용자 지정 연결·등록 컬렉션을 검증한 뒤 하위 적재기에 전달합니다. Task 0 수집 전용은 이 검사를 생략합니다 |
| V-1 | Neo4j 연결과 Qdrant 컬렉션 목록 조회; 검사 후 연결을 닫습니다 |
| V-2 | 명시 대상의 TS 범위·회의 ID·TR 번호 형식 |
| V-3 | 단독 Task와 대상이 있을 때 직전 Task의 상태 완료를 검사합니다. Task 0·1은 직접 선행 Task가 없습니다. TS-3은 번호를 생략해도 설정 범위를 확정하여 대상별 TS-2 완료를 검사합니다 |
| V-4 | CR·TR에 TS-1 완료가 하나라도 있는지; CR에 Phase-10 처리 회의가 있는지 |
| V-5 | VDB Task가 포함되면 컬렉션 실제 차원과 인코더 선언 비교 |
| V-6 | TR 실행에 매핑 CSV 존재 |
| V-7 | 수집 실행의 TS·TR FTP 접근, CR 수집기 파일 존재와 TSG FTP 접근 |

V-4는 관련 TS 전부의 최신 완료와 해당 회의의 Phase-10 Task 2 완료를 확인하지 않습니다. Phase-10 상태 조회 오류는 V-4 FAIL로 보고합니다. CR V-7은 수집기 파일과 TSG FTP 접근을 검사하며, Portal CSV 생성·갱신은 CR-0에서 수행합니다. RAN3 설계 R-V4-SOFT는 최소 TS-1 하나를 허용하지만 `missing_section_warnings`·5% PARTIAL·`--strict-section-binding`은 현재 구현에 없습니다. 이 승격 기준은 임의로 구현하지 않았습니다.

## DB 대상 설정

Phase-11의 Neo4j URI·계정·비밀번호와 Qdrant 호스트·포트는 설정에서 읽어 하위 적재기에도 전달합니다. Neo4j는 `bolt`·`neo4j` 계열 URI와 `neo4j` 데이터베이스 이름을 사용합니다. 다른 WG의 기본 로컬 Neo4j 포트로 연결하는 설정은 localhost·loopback 주소 표기가 달라도 거절합니다. 사용자 지정 원격 주소는 해당 WG의 DB인지 확인한 뒤 사용합니다.

Qdrant 컬렉션은 `qdrant.collections`에서 지정하고 로컬 임베딩 레지스트리에 등록합니다. 새 이름의 컬렉션을 사용할 수 있으며, 다른 WG·자료 유형에 예약된 기본 이름은 재사용할 수 없습니다. Task 0에서 V-0를 생략하더라도 V-1의 Neo4j·Qdrant 연결 검사는 수행합니다.

## 벡터 차원

V-5는 전체 실행·`--auto`·`--task 2`에서 검사합니다. `scripts/common/common/embedding_registry.py`의 컬렉션별 선언과 Qdrant 응답의 단일 벡터 차원을 비교합니다. 같은 차원이 같은 모델이라는 증거는 아닙니다.

404는 비교할 컬렉션이 없는 상태로 통과합니다. 그 밖의 HTTP 오류·연결 실패·미선언 컬렉션·이름 붙은 벡터 설정·차원 불일치는 실패입니다. 잘못된 JSON 구조·차원 값도 예외로 실행을 끊는 대신 실패 결과로 돌려줍니다. 사용자 지정 컬렉션의 등록과 다른 자료용 기본 컬렉션 침범 여부는 V-0에서 먼저 검사합니다.

공통 `scripts/tsg/RAN/formal/common/phase-11/test_embedding_space_gate.py`가 가짜 응답으로 차원 검사와 오류 분기를 확인합니다. 기존 검토의 375/375 통과 기록은 당시 합성 시험 결과입니다. 당시 컬렉션 읽기 조회 값은 [README](README.md)에 있습니다.
