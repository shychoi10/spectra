# phase-10: New meeting update

이 문서는 초기 설계와 이후의 검토 기록을 함께 보존합니다. §3.0·§3.4의 Task 4 독립 실행·적재 생략 설명은 당시 설계와 실행 상태에 관한 기록입니다. 현재 전체 실행은 Task 1~4를 순서대로 수행하며, Task 4에서 대상 회의의 파싱·보강·재청킹·적재를 실행합니다. 현재 사용 절차는 [Phase-10 안내](../README.md)와 [회의 파이프라인](../step4_meeting-pipeline.md)을 따릅니다. 아래 기준 수치와 구현 검토 결과는 각 기록 당시의 환경에 해당합니다.

## Step-0 배경

### 0.1 문제 정의

| 단계 | 역할 | 한계 |
| --- | --- | --- |
| Phase-0 | 3GPP FTP에서 회의 문서 수집·변환 | 수동 실행. 다음 단계와 연결 없음 |
| Phase-1 | TDoc 메타데이터 → KG 적재 | 수동 실행. Phase-0 완료 후 별도 트리거 |
| Phase-2 | 회의 결의사항 → KG 적재 | Phase-1 완료 여부를 수동으로 확인 후 실행 |
| Phase-6 | TDoc 원문 → VDB 적재 | Phase-1 완료 여부를 수동으로 확인 후 실행 |
| **Phase-10** | **위 4단계를 단일 파이프라인으로 조율** | - |

> Phase-10은 Phase-0·1·2·6(Meeting 파이프라인)을 조율한다. Phase-3~5(TS·CR·TR 온톨로지)와 Phase-7~9(TS·CR·TR VDB)는 Meeting 단위 증분 업데이트와 직접적인 실행 의존성이 없으므로 Phase-11에서 별도 정의한다.

### 0.2 해결하는 문제

| 현재 상태 | Phase-10 추가로 해결 |
| --- | --- |
| 새 회의 추가 시 Phase-0·1·2·6 스크립트를 순서에 맞춰 수동 실행 | 단일 파이프라인으로 Task 1~4를 순차 자동 실행 |
| 중간 실패 시 복구 기준 불명확 | Task 단위 실패·재실행 기준 명세 |
| 설정값이 각 스크립트에 분산·하드코딩 | 설정 항목을 단일 체계로 관리 |
| 처리 이력 추적 수단 없음 | 상태 정보로 처리 이력 추적 |
| 재실행 시 중복 적재 위험 | 멱등 적재 메커니즘으로 재실행 안전성 보장 |

### 0.3 전체 아키텍처

```
Phase-10 초기 설계

Task 1: 원시 데이터 수집·파싱 (Phase-0)
   |
   +-------------------------------------------------+
   |                                                 |
   v                                                 v
Task 2: TDoc 메타데이터 적재 (Phase-1)               Task 4: TDoc 벡터 검색 반영 (Phase-6)
   |                                                 |
   v                                                 v
Task 3: 결의사항 적재 (Phase-2)                      Qdrant: ran2_tdoc_chunks
   |
   v
Neo4j (KG)




```

> 초기 설계의 의존성 요약 (J-1 대응 개정): Task 1→2→3 (순차). **Task 4는 Task 1 완료 후 실행 가능 (Task 2와 병렬)**. Task 3과 Task 4는 서로 독립적이다. 당시 RAN2 실측은 Task 4가 Phase-6 공용 파이프라인으로 Task 2 이전 선행 완료 상태이며, 이는 "Task 1 → Task 4 → Task 2" 경로가 유효함을 의미한다 (§3.4 Known Limitation 참조).

> **다이어그램 표기 주의**: §2.4의 `WG TDoc VDB`와 §0.5의 `Neo4j KG URI`는 논리 설정 이름이다. 그림의 RAN2 설정에서는 전자가 실제 컬렉션 `ran2_tdoc_chunks`로 연결된다. 당시 RAN2 설정은 Appendix A를 참조한다.

### 0.4 전제 조건

- KG(Neo4j, port 7688)에 Phase-1~5 데이터가 적재되어 있어야 한다
- VDB(Qdrant)에 Phase-6~9 데이터가 적재되어 있어야 한다 (WG TDoc VDB 등)
- Phase-10은 **최초 전체 구축**을 담당하지 않는다. 새 회의 데이터의 **증분 추가**만 담당한다
- 기존 회의 데이터(RAN2#93~#132)는 이미 KG·VDB에 반영되어 있다고 전제한다

### 0.5 의존성

| 의존 대상 | 필수 여부 | 용도 |
| --- | --- | --- |
| Neo4j (Neo4j KG URI) | 런타임 필수 | Task 2: Phase-1 노드·관계 적재 / Task 3: Phase-2 노드·관계 적재 |
| Qdrant (Qdrant) | 런타임 필수 | Task 4: TDoc 청크 포인트 적재 (WG TDoc VDB) |
| Phase-1 tdocNumber 체계 (R2-\d{7}) | 설계 필수 | Task 2·4의 KG-VDB 연결 키 |
| Phase-3~5, Phase-7~9 | 없음 | Phase-10 직접 의존성 없음 |

### 0.6 Phase-11과의 관계

| 항목 | Phase-10 (본 Spec) | Phase-11 (별도 Spec) |
| --- | --- | --- |
| 파이프라인 대상 | Meeting (TDoc 중심) | TS·CR·TR |
| Task 수 | 4개 | 별도 정의 |
| 설정 관리 체계 | 정의 (본 Spec) | 확장·재사용 |
| 멱등 적재 메커니즘 | 정의 (본 Spec) | 재사용 가능 |
| KG 연결 키 | tdocNumber (R2-) | sectionId (TS), tdocNumber (CR), trNumber (TR) |

---

### 0.7 용어 정의

**기존 용어 (Phase-1~6에서 정의됨)**

| 용어 | 정의 | 참조 |
| --- | --- | --- |
| **TDoc** | Technical Document. 3GPP 회의 제출 문서 | Phase-1 Tdoc 클래스 |
| **tdocNumber** | TDoc 고유 식별자 (예: R2-2500001) | Phase-1 Tdoc.tdocNumber |
| **Meeting** | 3GPP 회의 단위 (예: RAN2#131bis) | Phase-1 Meeting 클래스 |
| **회의 식별자** | 특정 회의를 고유하게 지정하는 정규화된 값 (예: RAN2#131bis). `-e` 접미사가 제거된 형식 | Phase-1 Meeting.canonicalMeetingNumber |
| **Resolution** | 회의 결의사항. Agreement·Conclusion·WorkingAssumption의 총칭 | Phase-2 |
| **청크 (Chunk)** | 문서를 검색 단위로 나눈 조각 | Phase-6 |
| **임베딩 (Embedding)** | 텍스트를 벡터로 변환한 것 | Phase-6 |

**Phase-10 신규 용어**

| 용어 | 정의 | 예시 |
| --- | --- | --- |
| **파이프라인** | 새 회의 데이터를 KG·VDB에 반영하는 Task들의 순차 실행 흐름 | Task 1→2→3·4 |
| **Task** | 파이프라인의 독립 실행 단위. Phase-1~9 Step-Stage 위계와 무관한 Phase-10 전용 용어 | Task 1: 원시 데이터 수집·파싱 |
| **증분 업데이트** | 기존 데이터를 보존하면서 새 회의 데이터만 추가하는 방식 | RAN2#132 완료 후 RAN2#131bis 추가 |
| **멱등 적재** | 동일 데이터를 재실행해도 중복 없이 동일 결과를 보장하는 적재 요건 | 동일 회의를 2회 실행해도 노드·포인트 수 불변 |
| **설정 항목** | 파이프라인 실행에 필요한 값 중, 환경이나 운영 정책에 따라 달라지는 값 | KG 연결 정보, 처리 대상 회의 범위 |
| **상태 정보** | 파이프라인이 추적하는 실행 이력 | 마지막 처리 완료 회의: RAN2#132 |
| **운영자** | 파이프라인을 실행·감시·복구하는 주체 | 데이터 엔지니어 |

> **Task vs Step/Stage 위계 차이 (B-08)**: Phase-10은 "**Step-0~5**" 구조(Spec 목차)와 "**Task 1~4**"(파이프라인 실행 단위)를 **둘 다** 가진다.
> - **Step**: Spec 문서 자체의 작성 순서 (Step-0 Overview → Step-5 요약)
> - **Task**: 운영 파이프라인이 실행하는 단위 (Task 1→2→3·4)
>
> 대응 표:
>
> | Spec Step | 다루는 Task | 요약 |
> | --- | --- | --- |
> | Step-0 | 전체 | 개요/전제/의존성 (§0.1~§0.7) |
> | Step-1 | Task 1~4 정의 | §1 신규 회의 감지 요건 |
> | Step-2 | Task 설정 입력 | §2 설정 파일 스키마 |
> | Step-3 | Task별 개별 명세 | §3.1~§3.4 각 Task 입력·출력·성공 기준 |
> | Step-4 | 실행 제어 | §4 재실행/부분실패 복구 |
> | Step-5 | 결과 보고 | §5 상태 파일/리포트 |

---

### 0.8 개요

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | 새 RAN2 회의 데이터를 KG·VDB에 단일 파이프라인으로 증분 반영 |
| 타겟 사용자 | 파이프라인 운영자 |
| 기존 자산 | Neo4j (Phase-1~5 KG, port 7688), Qdrant (Phase-6~9 VDB) |
| 신규 정의 | Meeting 파이프라인 (Task 1~4), 설정 관리 체계 |
| 처리 단위 | 회의 1개 (예: RAN2#131bis) |
| Phase-11 관계 | 설정 관리 체계를 Phase-11에서 확장·재사용 |

---

### 0.9 Spec 단계 정의

| Step | 이름 | 핵심 질문 | 산출물 |
| --- | --- | --- | --- |
| Step-0 | 배경 | 왜 필요한가? | 문제 정의, 아키텍처, 의존성, 용어 |
| Step-1 | 목표와 범위 | 누가 언제 실행하는가? | 운영 목표, 운영 시나리오, 포함/제외 범위 |
| Step-2 | 설정 관리 체계 | 무엇을 설정으로 관리하는가? | 설정 항목 분류, 상태 정보, 변경 감지 요건 |
| Step-3 | Task 상세 정의 | 각 Task가 무엇을 보장하는가? | Task별 입력·출력·실패 처리, 멱등 메커니즘 |
| Step-4 | 실행 제어 요건 | 파이프라인을 어떻게 제어하는가? | 실행 제어, 결과 관측, 이상 상황 제어 |
| Step-5 | 검증 | 완료 후 상태가 올바른가? | 성공 기준, CQ, 엣지 케이스 |

---

### 0.10 제약사항 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| TS·CR·TR 파이프라인 | Phase-11 범위 |
| 최초 전체 구축 | Phase-0~9에서 완료 |
| 데이터 삭제·롤백 | 증분 추가 전용 설계 |
| 스케줄링·자동화 트리거 | 운영자 수동 실행 전제 |
| KG·VDB 스키마 변경 | Phase-1~9 Spec 범위 |
| 멀티 회의 동시 처리 | 복잡도 증가. 향후 확장 가능 |

---

## Step-1 목표와 범위

### 1.1 운영 목표

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | 새 RAN2 회의 데이터를 단일 파이프라인으로 KG·VDB에 증분 반영 |
| 타겟 사용자 | 파이프라인 운영자 |
| 처리 단위 | 회의 1개 (예: RAN2#131bis) |
| 처리 주기 | 3GPP RAN2 회의 종료 후 (통상 분기 1~2회) |

| # | 운영 목표 | 확인 수단 |
| --- | --- | --- |
| O-1 | 새 회의 데이터를 KG·VDB에 누락 없이 반영 | Task별 노드·포인트 수 검증 (§5.2) |
| O-2 | 실패 시 원인을 파악하고 해당 Task만 재실행 가능 | Task 단위 독립 실행 (§4.1, §5.5) |
| O-3 | 동일 회의를 재실행해도 KG·VDB 상태 불변 | 멱등 재실행 검증 (§5.4) |
| O-4 | 실행 결과를 수치로 확인 가능 | Task별 처리 결과 리포트 (§4.2) |

---

### 1.2 운영 시나리오

---

### 시나리오 A: 새 회의 데이터 추가

3GPP RAN2 회의가 종료된 후 해당 회의 데이터를 KG·VDB에 반영한다.

| 항목 | 내용 |
| --- | --- |
| 전제 | 대상 회의의 Final Report가 3GPP FTP에 게시됨 |
| 실행 | `python -m pipelines.meeting_pipeline RAN2#131bis` |
| 결과 | Task 1~4 순차 실행 → KG·VDB에 회의 데이터 반영 |

**A-1: 최초 실행** — Task 1(수집)→2(KG TDoc)→3(KG Resolution)→4(VDB TDoc) 전체 수행

**A-2: 멱등 재실행** — 동일 회의를 재실행. MERGE/upsert로 중복 없이 완료

---

### 시나리오 B: 특정 Task 재실행

Task 실패 후 해당 Task만 복구 실행한다.

| 항목 | 내용 |
| --- | --- |
| 전제 | Task 1·2 완료 후 Task 3 실패 |
| 실행 | `python -m pipelines.meeting_pipeline RAN2#131bis --task 3` |
| 결과 | Task 3만 재실행. Task 1·2·4 상태 불변 |

---

### 시나리오 C: 전체 자동 실행

미처리 회의를 자동 감지하여 순차 처리한다.

| 항목 | 내용 |
| --- | --- |
| 전제 | 새 회의 데이터가 FTP에 게시됨 |
| 실행 | `python -m pipelines.meeting_pipeline --auto` |
| 결과 | 변경 감지 → 미처리 회의 식별 → 시나리오 A 순차 실행 |

---

### 1.3 포함/제외 범위

| 범주 | 포함 | 제외 |
| --- | --- | --- |
| 데이터 소스 | 3GPP FTP RAN2 회의 문서 | 다른 WG |
| 적재 대상 | Neo4j (TDoc KG, Resolution KG) + Qdrant (TDoc VDB) | TS·CR·TR 파이프라인 (Phase-11) |
| 실행 모드 | 단일 회의 / 특정 Task / 자동 감지 | 멀티 회의 동시 처리 |
| 회의 범위 | RAN2#93 이후 (meeting_range.start=93) | #92 이전 |

---

## Step-2 설정 관리 체계

### 2.1 설정 항목 분류

| 분류 | 설명 | 예시 | 변경 주기 |
| --- | --- | --- | --- |
| **범위** | 파이프라인 처리 대상 경계 | wg=RAN2, meeting_range | 연 1~2회 |
| **환경** | 인프라 연결 정보 | Neo4j URI, Qdrant host, FTP URL | 환경 변경 시 |
| **실행 파라미터** | 특정 실행 시 지정 값 | 대상 회의 식별자, 실행 Task | 매 실행 |

---

### 2.2 상태 정보 분류

| 항목 | 설명 | 기록 주체 |
| --- | --- | --- |
| processed_meetings | 처리 완료 회의 목록 (규모 [P10-V01]) | 파이프라인 자동 |
| meeting_details | 회의별 Task 결과·시간·실패 정보 | 파이프라인 자동 |
| last_updated | 마지막 상태 변경 시각 | 파이프라인 자동 |

상태는 공용 원자적 JSON 쓰기로 게시한다. 저장 중 오류·중단이 전달되면 같은
`StateManager` 객체가 실제 상태 파일을 다시 읽어 다음 조회·재시도의 기준으로 삼는다.
파일 교체 뒤 중단된 경우에도 게시된 내용과 메모리의 상태를 맞춘다.

---

### 2.3 변경 감지 요건

시나리오 C(자동 실행)에서 미처리 회의를 감지하는 요건이다.

| ID | 요건 | 설명 |
| --- | --- | --- |
| D-1 | FTP 스캔 | `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/` 하위 `TSGR2_*` 디렉토리 목록. 파일·디렉터리 분류를 확인한 폴더를 후보로 삼는다. 목록 조회나 루트 항목 분류에 실패하면 오류를 전달하고 시나리오 C는 종료 코드 1로 중단한다. 정상 조회 결과가 비었을 때는 신규 대상 없음으로 종료한다 |
| D-2 | 미처리 필터 | FTP 회의 목록 − processed_meetings = 미처리 |
| D-3 | 범위 필터 | meeting_range 내 회의만 대상 |
| D-4 | 정렬 | 오래된 회의부터 순차 처리 |
| D-5 | 완료 판단 | 회의록 폴더(`Report/`·`Reports/`)와 그 한 단계 아래 하위 폴더의 파일 이름을 `core/minutes_recognizer.py` 로 판정한다(아래 표). 처리 단계에서 회의록 DOCX 를 고를 때는 다른 회의 `Docs/` 에 TDoc 으로 제출된 회의록도 후보로 삼되 이 회의 TDoc 을 50% 이상 덮어야 채택하고, TDoc 포함률이 33%~96% 사이면 INFO 로그에 `[재측정 신호]` 를 남기고 그대로 채택한다. 이 신호는 거절 게이트가 아니며 실행 로그를 보고 재측정을 판단하는 것은 운영자의 몫이다 |

**RAN2 Report 파일명 패턴**:

| Report/ 내용 | 판정 | 파이프라인 |
| --- | --- | --- |
| 확정본(이름에 final 만 있음) 또는 공개본(draft·final 표시가 없거나 둘 다 있음, Tdoc 번호 이름 `R2-\d{7}` 포함) | **COMPLETE** | 처리 가능 |
| 이름에 draft 만 있는 회의록만 존재 | **DRAFT** | 처리 대상 제외, 다음 실행 시 재판정 |
| 회의록 폴더 없음, 또는 Skeleton·TDoc_List 등 회의록이 아닌 것으로 아는 파일만 존재 | **NOT_READY** | 처리 대상 제외 |
| 회의록 후보 없이 알아보지 못하는 이름의 파일 존재 | **UNRECOGNIZED** | 처리 대상 제외 |
| 보관 폴더(`History/`·`Archive/`)의 회의록 | 같은 규칙으로 판정하되 같은 순위 안에서만 보관 폴더 밖 파일보다 뒤에 둠 | 보관 폴더에만 있어도 COMPLETE 가능 |

> RAN2 고유: RAN1은 `Final_Minutes_report_RAN1#*` 패턴이 표준이나, RAN2는 `R2-\d{7}` 형식(TDoc 번호만)의 회의록도 존재한다. 완료 판단은 파일 이름만 보며 ZIP 내부를 열지 않는다. `TDoc_List_*` 는 회의록이 아닌 것으로 아는 이름이라 판정에 쓰지 않는다.

로컬 판본 비교의 저장 시각은 `docProps/core.xml`에서 Dublin Core terms namespace의
`modified` 요소를 읽는다. XML prefix 표기에 관계없이 같은 namespace를 따르며,
원격 이름 후보에 붙이는 보관 표지는 후보와 같은 개수로 전달한다.
자동 감지에서 원격 목록을 조회한 HTTP 세션은 정상·오류·중단 경로에서 닫는다.

---

### 2.4 설정 항목 전체 목록

| 설정 키 | 타입 | 설정 예 | 설명 |
| --- | --- | --- | --- |
| scope.wg | String | "RAN2" | 작업 그룹 |
| scope.meeting_range.start | Integer | 93 | 처리 범위 시작 |
| scope.meeting_range.end | Integer | 135 | 처리 범위 끝 (운영자 수동 갱신) |
| neo4j.uri | String | "Neo4j KG URI" | KG 연결 |
| neo4j.user | String | "neo4j" | KG 인증 |
| neo4j.password_env | String | "NEO4J_PASSWORD" | 환경변수 참조 |
| qdrant.host | String | "localhost" | VDB 호스트 |
| qdrant.port | Integer | 6333 | VDB 포트 |
| qdrant.collections.tdoc | String | "WG TDoc VDB" | Phase-6 컬렉션 (실제 키명·값은 Appendix A 참조) |
| ftp.base_url | String | "https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/" | FTP 경로 |
| paths.source | String | "(미팅 수집 원본 경로)" | 수집 원본 |
| paths.derived | String | "(미팅 처리 산출물 경로)" | 처리 산출물 |
| paths.logs | String | "(Phase-10 로그 경로)" | 로그 |

---

### 2.5 RAN2 주요 설정 요약

| 항목 | RAN2 |
| --- | --- |
| scope.wg | RAN2 |
| scope.meeting_range | 93~135 |
| neo4j.uri | Neo4j KG URI |
| qdrant.collections.tdoc | WG TDoc VDB (실제 키명·값은 Appendix A) |
| ftp.base_url | WG2_RL2/ |
| paths.* | meetings/RAN2 |
| TDoc 접두사 | R2- |
| e-meeting 접미사 | `-e`, `_e`, `bis-e` |

---

## Step-3 Task 상세 정의

### 3.0 전체 흐름 및 의존성

```
Task 1 (수집·파싱) ------------------+
  ↓                                  |
Task 2 (TDoc KG)                     |
  ↓                                  ↓
Task 3 (결의사항 KG)                 Task 4 (TDoc VDB)

```

| 규칙 | 설명 |
| --- | --- |
| Task 1 → Task 2 | Task 2는 Task 1 완료 후에만 실행 가능 |
| Task 2 → Task 3 | Task 3은 Task 2 완료 후에만 실행 가능 |
| Task 1 → Task 4 | **Task 4는 Task 1 완료 후 실행 가능 (Task 2 대기 불필요)**. J-1 대응 개정 — tdocNumber 식별은 Task 1 산출물 메타 또는 TDoc List로 충분. Phase-6 공용 파이프라인이 Task 2 이전 선행 완료할 수 있음을 허용 |
| Task 2 ⊥ Task 4 | Task 2와 Task 4는 독립. 병렬 실행 또는 역순 실행 모두 허용 |
| Task 3 ⊥ Task 4 | Task 3과 Task 4는 서로 독립. 한쪽 실패가 다른 쪽에 영향 없음 |

---

### 3.1 Task 1: 원시 데이터 수집·파싱

| 항목 | 내용 |
| --- | --- |
| 역할 | Phase-0의 수집 역할을 새 회의에 대해 수행 |
| 입력 | 회의 식별자 (예: RAN2#131bis) |
| 처리 | FTP 다운로드(Docs + Report) → ZIP 해제 → DOC→DOCX 변환 |
| 출력 | 미팅 변환 데이터 디렉토리 내 `TSGR2_{meeting}/` 하위 DOCX |
| 성공 기준 | 변환 완료 파일 수 > 0 ([P10-V02]) |
| 실패 처리 | 전체 중단. 파이프라인 상태에 실패 기록 |

**RAN2 고유 사항**:
- FTP 경로: `WG2_RL2/TSGR2_{number}/`
- FTP 디렉토리명 변종: `TSGR2_{n}` · `TSGR2_{n}bis` · `TSGR2_{n}-e` · `TSGR2_{n}_e` · `TSGR2_{n}bis-e`
- 회의 식별자는 두 형태이며 용도가 다르다 — **보유형**(개최 형식 표시를 남긴 이름. `TSGR2_109_e` → `RAN2#109-e`, `Meeting.meetingNumber`)과 **정본형**(표시를 지운 이름. `TSGR2_109_e` → `RAN2#109`, `Meeting.canonicalMeetingNumber`). 이 파이프라인이 처리 이력과 견주는 것은 **정본형**이며 구현은 `core/config_loader.normalize_meeting_id` 한 벌이다(규칙 정본 `docs/tsg/build/standards/meeting_id_normalization.md` §3.2)
- Report ZIP이 `R2-\d{7}.zip` 형식일 수 있음 (RAN1의 `Final_Minutes_*` 패턴 외)
- 수집 입력 파일은 임시 파일의 flush/fsync 뒤 원자적으로 교체한다. CLI 종료 경로는 HTTP 세션을 닫고, 목록 접근·입력 게시 오류를 호출자에게 전달한다.
- 새 아카이브 목적지의 해제가 실패하거나 중단되면 부분 산출물을 정리한다. 재실행은 원본에서 다시 해제하고, 성공한 기존 해제 폴더는 보존한다.
- 변환기와 Task 1의 건너뛰기 판정은 DOCX/PPTX 본문 파트·XML·CRC를 함께 확인한다. PPT는 격리한 임시 출력에서 검증 후 게시하고, 기존 산출물의 검증 오류는 파일을 보존하면서 실패로 전달한다.
- TDoc_List 승격은 Phase-1이 승격 이름으로 TDoc을 읽는 후보를 선택한다. 읽히는 후보가 생기면 입력을 준비하고, 후보를 읽지 못한 실행은 기존 입력을 보존하며 실패를 전달한다.

---

### 3.2 Task 2: TDoc 메타데이터 KG 반영

| 항목 | 내용 |
| --- | --- |
| 역할 | Phase-1의 KG 적재를 증분 수행 |
| 입력 | Task 1 산출물 + TDoc_List (XLSX) |
| 처리 | JSON-LD 생성 → Neo4j MERGE (Neo4j KG URI) |
| 출력 | Tdoc, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup 노드 |
| 성공 기준 | 대상 회의의 TDoc 노드 수 = TDoc_List 파싱 성공 수 ([P10-V03]) |
| 멱등 메커니즘 | MERGE on tdocNumber — 재실행 시 기존 노드 갱신, 신규 노드 없음 |

---

### 3.3 Task 3: 결의사항 KG 반영

| 항목 | 내용 |
| --- | --- |
| 역할 | Phase-2의 KG 적재를 증분 수행 |
| 입력 | Task 1 산출물 (Final Report DOCX) |
| 처리 | Report 파싱 → Resolution 추출 → Neo4j MERGE (Neo4j KG URI) |
| 출력 | Agreement, Conclusion, WorkingAssumption, Table 노드 + 관계 |
| 성공 기준 | 대상 회의에 연결된 Resolution 노드 수 > 0 |
| 멱등 메커니즘 | MERGE on resolutionId — 재실행 시 기존 노드 갱신 |

**RAN2 Phase-2 고유 사항**:
- Summary/SessionNotes/Figure/Chart 제외 (RAN2 Phase-2 Spec에서 제외된 클래스)
- CQ-K3a, CQ-K3b는 해당하지 않음

---

### 3.4 Task 4: TDoc 벡터 검색 반영

| 항목 | 내용 |
| --- | --- |
| 역할 | Phase-6의 VDB 적재를 증분 수행 |
| 입력 (정식 설계) | Task 1 산출물 (DOCX 원문). tdocNumber 식별은 Task 1 산출물 메타 또는 TDoc List로 충분 |
| 입력 의존성 (개정) | **Task 2 결과(tdocNumber)에 강한 의존 없음.** Task 4는 Task 1 + TDoc List만으로 독립 실행 가능. Task 2와 Task 4는 병렬 관계 (Task 3 ⊥ Task 4와 동일) |
| 처리 | DOCX 파싱 → 청킹 → 임베딩 → Qdrant upsert (WG TDoc VDB) |
| 출력 | WG TDoc VDB 컬렉션에 포인트 추가 ([P10-V05]) |
| 성공 기준 (정식) | 대상 회의 meetingId 필터 포인트 수 > 0 |
| 멱등 메커니즘 | chunkId 기반 upsert — 동일 ID 재적재 시 덮어쓰기 |
| **당시 제한 사항 (Known Limitation)** | RAN2 Phase-10에서는 Task 4 독립 스크립트가 미분리된 상태로, RAN2#131bis 적재는 Phase-6 공용 파이프라인으로 **Task 2 이전(선행)** 완료함. 파이프라인 실행 시에는 Task 4를 **스킵하고 Phase-6 완료분의 대상 회의 포인트 수를 검증만 수행**했다. 이전 기록의 25,972는 Appendix A에 실측하지 않은 것으로 표시한 P10-V05의 검증값이 아니다. 향후 Phase-10 복원 시에는 "성공 기준"을 기준으로 새 스크립트를 추가한다. |
| **의존 방향 일관성 (J-1 대응)** | 기존 Spec 서술("입력: Task 1 + Task 2 결과")은 Task 2 선행을 암시했으나, RAN2 실행 현황은 Task 4가 Phase-6 파이프라인으로 Task 2 **이전** 완료된 상태이다. 이 Spec 개정은 Task 4를 **Task 1에만 의존하는 독립 경로**로 재선언하여 Spec ↔ 실측 흐름 불일치를 해소한다. §0.3 의존성 요약과 §3.0 표에 이 설계를 반영한다. |

---

### 3.5 멱등 적재 메커니즘

| 계층 | 메커니즘 | 효과 |
| --- | --- | --- |
| **KG (Task 2·3)** | Cypher MERGE on 고유 키 | 노드 존재 시 속성 갱신, 미존재 시 생성 |
| **VDB (Task 4)** | chunkId 기반 Qdrant upsert | 포인트 존재 시 벡터·페이로드 갱신, 미존재 시 생성 |
| **전체** | 상태 파일에 회의별 Task 결과 기록 | 재실행 시 결과 비교 가능 |

---

## Step-4 실행 제어 요건

### 4.1 실행 제어

| 모드 | CLI | 동작 |
| --- | --- | --- |
| 단일 회의 | `python -m pipelines.meeting_pipeline RAN2#131bis` | Task 1~4 순차 실행 |
| 특정 Task | `python -m pipelines.meeting_pipeline RAN2#131bis --task 3` | 지정 Task만 실행 |
| 자동 감지 | `python -m pipelines.meeting_pipeline --auto` | D-1~D-5 감지 → 순차 처리 |
| 검증 모드 | `python -m pipelines.meeting_pipeline RAN2#131bis --dry-run` | 실제 적재 없이 사전 검사만 |
| CQ 검증만 | `python -m pipelines.meeting_pipeline RAN2#131bis --validate-only` | §5.3 CQ만 실행 |

**사전 검사 (Pre-check)**:

| ID | 검사 | 실패 시 |
| --- | --- | --- |
| V-1 | Neo4j (7688) + Qdrant (6333) 연결 확인 | 실행 거부 |
| V-2 | 회의 식별자가 meeting_range 내인지 | 실행 거부 + 유효 범위 안내 |
| V-3 | 선행 Task 완료 여부 (--task 모드) | 실행 거부 + 선행 Task 안내 |
| V-4 | Task 4 포함 시, TDoc 컬렉션 이름에 선언된 인코더 차원과 Qdrant 의 그 컬렉션 실제 벡터 차원 일치 (컬렉션이 아직 없으면 기록 후 통과) | 실행 거부 (선언 없음 · 차원 불일치 · Qdrant 접근 불가) |

V-4의 컬렉션 설정 조회는 정상 응답과 HTTP 오류 응답의 본문 자원을 모두 닫는다.

> **V-4 의 의미 변경**: V-4 는 상태 정보에 기록된 임베딩 모델 버전과 현재 설정 버전을 대조하지 않는다. 그 기록은 VDB 에 실제로 실린 벡터를 증명하지 못하고, Task 4 가 성공한 뒤에만 갱신되므로 한 번 어긋나면 Task 4 를 포함한 모든 실행이 V-4 에서 멈추는 교착을 만든다. V-4 는 TDoc 컬렉션 이름에 선언된 인코더의 차원과 VDB 에 있는 해당 컬렉션의 실제 벡터 차원을 대조한다. 차원 일치는 같은 모델이라는 증명이 아니다. 모델이 같다는 것은 Task 4 가 같은 선언으로 인코더를 고르는 데 기댄다.

---

### 4.2 결과 관측

파이프라인 실행 결과를 운영자가 확인할 수 있는 수단이다.

| 수단 | 형태 | 내용 |
| --- | --- | --- |
| Task별 메트릭 | 콘솔 출력 (`##METRICS##` 마커) | 노드/포인트 수, 처리 시간 |
| 파이프라인 로그 | Phase-10 로그 디렉토리 내 pipeline.log | 전체 실행 이력 |
| 검증 리포트 | Phase-10 로그 디렉토리 내 validation_report.json | CQ 실행 결과 |
| 상태 파일 | 기본 설정은 `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json` (외부 설정은 해당 설정 파일과 같은 디렉토리의 상태 파일) | 처리 이력 |

**Task별 메트릭 예시**:

| Task | 메트릭 |
| --- | --- |
| Task 1 | transformed_files (변환 파일 수) |
| Task 2 | total_nodes, total_relationships |
| Task 3 | agreements, conclusions, working_assumptions, tables |
| Task 4 | upserted_points, skipped_points, collection_total |

---

### 4.3 이상 상황 제어

| 상황 | 대응 |
| --- | --- |
| Task 실패 | 파이프라인 중단. 실패 Task와 원인 기록. 후속 Task 미실행 (단, Task 3·4는 독립) |
| 네트워크 오류 | 재시도 없음. 실패 기록 후 운영자에게 보고 |
| 임베딩 API 오류 | Task 4 실패 처리. 부분 적재 상태 기록 |
| 디스크 부족 | Task 1 실패. 원시 데이터 정리 안내 |

---

## Step-5 검증

### 5.1 검증 목표

파이프라인 실행 후 KG·VDB 상태가 올바른지 확인한다.

| 차원 | 내용 |
| --- | --- |
| 완전성 | 대상 회의의 TDoc·Resolution이 KG에 모두 반영되었는가 |
| 무결성 | 중복 노드·포인트가 없는가 |
| 연결성 | KG-VDB 간 tdocNumber 키가 일치하는가 |
| 멱등성 | 재실행 시 상태 변화가 없는가 |

---

### 5.2 성공 기준

| 항목 | 기준 |
| --- | --- |
| Task 1 | 변환 파일 수 > 0 |
| Task 2 | 대상 회의 TDoc 노드 수 = TDoc_List 파싱 수 |
| Task 3 | 대상 회의 Resolution 노드 수 > 0 |
| Task 4 | 대상 회의 meetingId 필터 포인트 수 > 0 |
| CQ | 전체 CQ 전수 PASS (§5.3 목록 참조). 실측 PASS율 [P10-V06] |
| 멱등성 | 재실행 전후 KG 노드 수, VDB 포인트 수 동일 |
| E2E 소요시간 | 회의 규모에 따라 가변 (RAN2#131bis 기준 [P10-V07]) |

---

### 5.3 검증 쿼리 (CQ)

**KG 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-K1 | 대상 회의 Meeting 노드 존재 확인 | canonicalMeetingNumber = 대상 회의인 노드 1개 |
| CQ-K2 | 대상 회의 TDoc 수 확인 | Meeting 노드에 연결된 TDoc 노드 수 = Task 1 파싱 성공 수 |
| CQ-K2a | 대상 회의 Phase-1 기타 노드 확인 | Company·Contact·WorkItem·AgendaItem·Release·Spec·WorkingGroup 노드 적재됨 |
| CQ-K3 | 대상 회의 Resolution 수 확인 | Meeting 노드에 연결된 Resolution 노드 수 > 0 (실측 [P10-V04]) |
| CQ-K4 | TDoc → Meeting 관계 무결성 | 대상 회의 TDoc 노드 전체에 presentedAt 관계 존재 |
| CQ-K5 | 중복 노드 없음 | 동일 tdocNumber를 가진 TDoc 노드가 2개 이상 없음 |
| CQ-K6 | Resolution 중복 없음 | 동일 resolutionId를 가진 Resolution 노드가 2개 이상 없음 |

**VDB 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-V1 | 대상 회의 포인트 수 확인 | VDB 의 `meetingId` 는 파싱 산출 디렉토리 이름을 그대로 받아 적은 값이라 개최 형식 표시가 남아 있을 수 있다. KG 의 `canonicalMeetingNumber`(표시를 지운 정본형)와 같다고 가정하고 한 값으로 필터를 걸면 표시가 붙은 회의는 한 점도 걸리지 않고, 그 0 이 "적재되지 않았다"로 적힌다. 필터 값은 파싱 산출 트리에서 실제 이름을 찾아 쓰고(`phase-10/validation/post_validate._vdb_meeting_names`), 그렇게 걸린 포인트 수 > 0 |
| CQ-V2 | 필수 메타데이터 무결성 | 대상 회의 포인트 전체에 tdocNumber·meetingId가 공백을 제외한 문자열로 존재 |
| CQ-V3 | KG·VDB 연결 키와 미적재 사유 집계 | 양방향으로 잰다. VDB 에만 있는 tdocNumber 는 0 이어야 하고, KG 에만 있는 것은 잴 수 있는 이유(미제출·미변환·파서범위밖·남의문서사본·읽기불가·빈본문)로 문서별로 분류·집계한다. 이유가 붙지 않는 잔여가 있거나 분류할 코퍼스 트리가 없으면 FAIL. 두 수가 같아야 하는 관계가 아니다 — 미제출·파서범위밖·남의문서사본 문서는 애초에 VDB 에 있을 수 없다 |
| CQ-V4 | 중복 포인트 없음 | 동일 chunkId 포인트 2개 이상 없음 |

> 초기 설계에서는 RAN2 Phase-2에서 Summary·SessionNotes, Figure·Chart 클래스를 정의하지 않으므로 관련 CQ(CQ-K3a, CQ-K3b)는 제외한다. 초기 CQ 목록은 위 KG/VDB 검증 표, 현행 동작은 아래 구현 검토를 참조한다.

사후 검증 종료 시 KG·VDB 클라이언트를 모두 정리한다. 조회나 정리 중 오류·중단이
발생해도 각 클라이언트의 종료를 시도한다. 클라이언트 참조는 종료 시도 전에 초기화한다.
KG-only의 빈본문 분류는 유효한 청크 목록과 문자열 본문을 읽은 뒤 수행한다.
파싱 산출의 형식 오류는 미해명 사유에 기록한다.

---

### 5.4 멱등성 검증

| 단계 | 행동 | 기대 결과 |
| --- | --- | --- |
| 1 | 신규 회의를 처음 실행 (A-1) | §5.2 성공 기준 충족. KG 노드 수, VDB 포인트 수 기록 |
| 2 | 동일 회의를 재실행 (A-2) | 파이프라인 정상 완료 |
| 3 | 재실행 후 KG 노드 수 비교 | 1단계와 동일 |
| 4 | 재실행 후 VDB 포인트 수 비교 | 1단계와 동일 |
| 5 | §5.3 CQ 전체 재실행 | 1단계와 동일한 결과 |

---

### 5.5 부분 실패 후 재실행 검증

| 단계 | 행동 | 기대 결과 |
| --- | --- | --- |
| 1 | Task 3 실패 상황 재현 | 파이프라인 Task 3에서 중단. 실패 이력 기록 |
| 2 | Task 4를 단독 실행 | Task 4 정상 완료. Task 3 상태 불변 |
| 3 | Task 3 단독 재실행 | Task 3 정상 완료. CQ-K3 충족 |
| 4 | §5.3 CQ 전체 실행 | 모든 CQ 충족 |

---

### 5.6 엣지 케이스

| 케이스 | 상황 | 기대 동작 |
| --- | --- | --- |
| E-1 | 범위 설정 밖 회의 식별자 지정 | V-2에서 실행 거부 |
| E-2 | Task 1 수집 중 일부 TDoc 파일 접근 불가 | 해당 TDoc 건너뜀. 나머지 정상 진행 |
| E-3 | 자동 감지 시 미처리 회의가 없음 | 실행 대상 없음 보고. 정상 종료 |
| E-4 | TDoc 컬렉션의 실제 벡터 차원이 선언된 인코더 차원과 다름 | V-4에서 실행 거부 |
| E-5 | Task 2 완료 전에 Task 3 단독 실행 시도 | V-3에서 실행 거부 |
| E-6 | 검증 모드 실행 후 실제 상태 변경 없음 | KG·VDB 상태 불변 |
| E-7 | 자동 감지 시 복수의 미처리 회의 | 오래된 회의부터 순차 처리 |

---

## Appendix A: 기준 수치

> **실측값 기입 (P10-V05·V06 은 미측정)** (RAN2#131bis 기준; 감사 반영으로 Task 4 / CQ 관련 P10-V05~V07 재서술)

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P10-V01 | 처리 완료 회의 수 | 57 (56 기존 + 1 증분) | RAN2#131bis 추가 |
| P10-V02 | Task 1 변환 파일 수 | 1,154 | 이미 Phase-0에서 변환됨 (스킵) |
| P10-V03 | Task 2 TDoc 노드 수 | 1,142 | CQ-K2 검증 |
| P10-V04 | Task 3 Resolution 수 | 53 (Table 3 포함) | CQ-K3 검증 |
| P10-V05 | Task 4 VDB 포인트 수 | 실측 N/A | **Task 4 경로 오류로 실패** (`FileNotFoundError: scripts/phase-6/RAN2/tdoc-parser`). 당시 Phase-6 RAN2 tdoc-parser가 분리되어 있지 않던 구조적 제약. 이후 `scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/` 분리 완료 + `meeting_pipeline.py:557` 경로를 `scripts/tsg/RAN/formal/{wg}/phase-6/tdoc-parser` 로 교정하여 근본 원인은 해소. 인프라(Neo4j 7688, Qdrant 6333) 복구 후 `--task 4` 재실행으로 실측 수치 확정 필요. `update_history.json` 엔트리 2건 모두 `status: partial`. |
| P10-V06 | CQ PASS율 | 실측 N/A | Task 4 실패로 Post-validation 진입 못 함. `update_history.json` 엔트리 2건 모두 `cq_result: "N/A"`. 과거 "12/13 PASS, CQ-V3 FAIL (tdocNumber 후행공백 2건)" 문구는 CQ 미실행 상태에서 작성된 것으로 실증 근거 없음. 인프라 복구 + Task 4 재실행 + Qdrant 실측 후 CQ 결과 재확정 필요. |
| P10-V07 | E2E 소요시간 | 실측 기준 1회차 46s (Task 1만) / 2회차 132s (Task 1~3 + Task 4 실패) | Task 1 스킵 경유(Phase-0 완료), Task 2 ~65s, Task 3 ~10s. Task 4 는 실패로 실행 시간 측정 불가. 전체 E2E 는 Task 4 재실행 후 확정 필요. |


## 구현 직접 검토와 기존 기준의 차이

원래 설계·Appendix 검증 기록은 보존했습니다. 이 절의 과거 직접 검토는 운영 파이프라인을 실행한 결과가 아닙니다. 당시 상태 파일에는 완료 이력 56개·상세 상태 9개, 실행 이력 26건이 있었으며 모두 CQ N/A였습니다. 당시 회의별 로그는 남아 있지 않았습니다. 당시 Qdrant GET으로는 1,138,334개 포인트와 1024차원을 확인했습니다.

Task 4의 선행 조건은 §3.0·§3.4에서 Task 1만 정하지만 구현은 Task 1·2를 요구합니다. §3.0의 독립 실행 설명과 §5.5의 Task 3 실패 시 중단 절차도 서로 다릅니다. §3.4의 기존 적재 생략 설명은 현재 구현의 파싱·보강·재청크·적재 호출과 다릅니다. 현재 검증기는 CQ-K3a·K3b도 실행하며 조회 결과가 있으면 0건도 통과합니다. 결과 행이 없으면 실패합니다. CQ-K2는 파싱 수와의 일치 대신 대상 회의 TDoc이 1건 이상인지 검사합니다. 전체 완료는 Task 1~4와 CQ 통과 뒤에 기록하도록 수정했습니다.

일반 버그 수정은 상태·이력의 임시 파일 교체, 미리보기의 파일 보존, subprocess 오류 출력, 경로 검사, Report/Reports 처리와 목록 탐색, 입력 복사 부모 준비, 내용 변경 시 목록 캐시 갱신, 공유 inode 보존, PPT 성공 조건, READ 트랜잭션과 응답 오류 처리입니다. 임시 자료·가짜 클라이언트로 39개 회귀 검사와 목록 탐색 2개 검사를 통과했고 공통 벡터 공간 검사 120/120도 통과했습니다. 실제 다운로드·변환·KG/VDB 적재·라이브 CQ는 실행하지 않았습니다.


## 완료 판정과 재시도

시나리오 A·C는 Task 1~4와 CQ를 차례로 실행합니다. CQ 결과가 한 개 이상이고 모두 통과하며 결과 파일 저장과 검증기 종료까지 마치면 회의를 완료로 기록합니다. CQ 실패나 오류는 실행 이력에 `partial`로 남기고 종료 코드 1을 반환합니다. Task 완료 내역은 보존하며, 해당 회의는 다음 자동 감지에서 다시 처리할 수 있습니다.

FTP 목록 조회 실패는 종료 코드 1로 전달하며, 정상 빈 목록과 구분합니다. 기존 완료 회의를 재처리할 때는 이전 완료 표시를 해제하고 상세 상태를 반영합니다. RAN1~5에 공통 합성 회귀 검사 14개를 적용했습니다(`scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py`). CQ 질의와 항목별 통과 조건은 그대로 사용합니다.
