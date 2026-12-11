# scripts/common/ — 공용 도구 전체 목록

여러 TSG나 기능에서 함께 사용하는 모듈·검사 도구·데이터 구축 실행기를 두는 폴더다.
아래 표는 이 폴더의 **모든** 항목과 역할을 안내한다. 파일·폴더를 추가하거나 이동할 때 목록을 함께 갱신한다.

**폴더 구분 규칙**은 `docs/common/standards/directory_structure_guide.md` §1·§3 에 있다. 이 폴더는
`scripts/` 바로 아래에 둔다. 실행 로그는 각 PC의 로컬 작업 경로에 생성한다.

## 여기에 두는 기준

`axis.FUNCTIONAL_AXES["common"]`은 **두 가지 이상의 작업에서 함께 사용하는가**를 공용 도구의
구분 기준으로 삼는다. 특정 기능이나 TSG에서만 사용하는 도구는 해당 기능 폴더 또는
`scripts/tsg/{TSG}/…`에 둔다.

## A. 공용 기반 — 다른 폴더가 import 하는 모듈

| 폴더 | 내용 |
|---|---|
| `common/` | **폴더 구조의 기준 `axis.py`**와 청크·임베딩·자격증명·파일 입출력·전송 설정을 공유하는 모듈 및 독립 시험. 파일별 역할과 보존 이유는 [공용 모듈 목록](common/README.md)에 둔다. |
| `llm_quality/` | 검색 결과 재정렬, 캐시 해시 계산, 캐시 동기화 확인 도구. 실행 방법과 검사 범위는 [검색 품질 도구 안내](llm_quality/README.md)에 둔다. |

## B. 검사 · 감사 — 저장소의 데이터와 문서가 맞는지 확인하는 도구

| 폴더 | 내용 |
|---|---|
| `data-integrity/` | 데이터·코드·경로의 무결성 검사 모음. 통합 실행 대상은 `run_all_integrity_checks.py`에서 확인한다. |
| `validation/` | Spec·코드 일관성, 데이터·온톨로지·VDB·KG 검증과 TR 영향 근거 감사. 도구별 범위와 실행 방법은 [검증 안내](validation/README.md)에 둔다. 온톨로지 검증은 하위 패키지 `ontology_verification/`를 사용한다. |
| `cq/` | CQ 실행 도구 — `workflow/` · `data-quality/`(후보 · tier2~4 질문 생성 · 검색 결과 관련성 평가 · `run_all`) |

## C. 데이터를 만드는 파이프라인

| 폴더 | 내용 |
|---|---|
| `corpus-collection/` | 독립 수집 하위 프로젝트다. 이메일 스레드 생성기 `08_build_threads.py`는 `check_derived_slot_accountability.py`의 생산자 표에서 사용하고, `bootstrap/stages.yaml`은 CR 원본의 생산 경로로 이 하위 프로젝트를 기록한다. 원본 수집과 재생성 경로를 제공하므로 유지한다. 원문·로그·예약 실행은 각 PC에서 설정합니다. 규칙은 자체 `COLLECTION_RULES.md`와 저장소 상위 규칙을 함께 따른다. |
| `ontology/` | 온톨로지 공통 적재·원문 근거·RDF 매핑·감사. 범위와 보존 이유는 [온톨로지 도구 안내](ontology/README.md)에 둔다. WG별 classType 분류·절 라벨은 [RAN 공용 분류 안내](../tsg/RAN/formal/common/README.md#분류-도구)에서 찾는다. |
| `bootstrap/` | 환경 준비·자료 수집·Phase 순차 실행·설치 점검·사내 배포 준비를 담당한다. `stages.yaml`이 기존 Phase 스크립트를 부르는 순서를 정하며, 실행기와 검사기가 같은 단계 해석을 쓴다. 모든 RAN WG와 TSG RAN에 걸치므로 여기 둔다. 파일별 역할과 보존 이유는 [구축 실행기 안내](bootstrap/README.md)에 둔다. |

## D. 실행 환경 관리

| 폴더 | 내용 |
|---|---|
| `infra/` | `provision_neo4j_instance.py`와 `qdrant/docker-compose.yml`로 Neo4j·Qdrant 실행 환경을 구성한다. Neo4j 프로비저너는 WG별 포트·마운트·권한·접속 상태를 확인하고, 설정과 다르면 적재를 시작하기 전에 중단한다. |

## 여기 없는 것과 그 위치

- 특정 TSG · WG 에 매인 도구 → `scripts/tsg/{TSG}/…`
- 질의응답 기능 파이프라인 → `scripts/capability/answer/`
- feature 기획 기능 파이프라인 → `scripts/capability/feature-planning/`

## 자체 README 가 있는 폴더

`bootstrap/` · `common/` · `corpus-collection/` · `cq/` · `data-integrity/` · `llm_quality/` ·
`ontology/` · `validation/`(그 아래 `ontology_verification/` 도 따로 있다)는 자체
`README.md` 가 있다. 이 문서는 *무엇이 있는가*를 적고, 각 폴더의 README 는 *그 안에서 어떻게 쓰는가*와
**파일별 보존 이유**를 적는다. [record_keeping_standard.md](../../docs/common/standards/record_keeping_standard.md)
§1.1 이 보존 이유를 적도록 요구한다.

자체 README 가 없는 폴더(`cq/data-quality` · `cq/workflow` · `infra/` ·
`validation/ontology_verification/checkers`)는 **상위 폴더 문서의 해당 행이 보존 이유를 대신한다.** 둘 중
어느 쪽에든 이유가 적혀 있으면 되고, 어디에도 없으면 §1.1 위반이다.
