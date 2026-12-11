# RAN1 Phase-1: Knowledge Graph Construction

## 개요

3GPP RAN1 의 TDoc 목록(TDoc List 엑셀)에 담긴 메타데이터로 Knowledge Graph 를 만든다.

## 목표

- **사용자**: 표준화 엔지니어
- **핵심 기능**: TDoc 검색, 문서 사이 관계 추적, 회사별 기고 분석, 이력 조회
- **검증 질문(Competency Questions, CQ)**: 25개 ([Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md) 에 정의)

## 입력 데이터

| 입력 | 형태 | 경로 |
|------|------|------|
| TDoc List (엑셀) | 정형 | `ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/` (파일 62개, RAN1#84 ~ #124bis) |

당시 입력에서는 파일 하나가 회의 하나였고 `duplicate_input_merge.txt` 가 비어 있었다. 이후 입력의 중복 여부는 해당 실행의 처리 기록으로 확인한다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | 온톨로지 설계(Spec) → 데이터 검증 → JSON-LD 인스턴스 생성 → Spec 대비 검증 | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Neo4j 적재 방식 두 가지(n10s 플러그인, 직접 Cypher)를 비교해 직접 Cypher 로 정함 → CQ 25개 Cypher 검증 | [step2_database.md](step2_database.md) |

CQ 검증은 Step-2 에서 수행하고, 자연어 질의 응답은 `scripts/capability/answer/answer_pipeline/` 이 맡는다.

## RAN1 데이터의 특징

- TDoc 번호: `R1-YYNNNNN` (예: `R1-2500001`)
- 회의 id 는 파일 이름의 bis 표기(`b`)와 온라인 회의 표기(`-e`)를 그대로 남긴다(예: `RAN1_100b-e`). `-e` 를 뗀 회의 번호는 `canonicalMeetingNumber` 에 따로 둔다.
- RAN1#100 은 목록 파일이 `_100`(146건)과 `_100_e`(1,340건) 두 개라 회의 노드도 `RAN1_100` · `RAN1_100-e` 두 개다. 두 노드의 `canonicalMeetingNumber` 는 모두 `RAN1#100` 이다. 주의: 두 노드는 같은 회의의 중복이 아니다. 아테네 대면 회의가 취소되고 전자회의로 대체되었고(전자회의 최종 회의록의 "Main facts summary"), `_100` 목록의 146건(`R1-2000001` 부터 `R1-2000146`)은 `TDoc Status` 가 전부 `withdrawn` 이다. 전자회의 목록은 `R1-2000147` 부터 시작하고, 전자회의의 최종 목록과 회의록에는 146건의 번호가 하나도 나오지 않는다. 146건 가운데 85건은 제목과 제출처가 같은 문서가 전자회의 목록에 새 번호로 다시 올라 있다(예: `R1-2000003` → `R1-2000151`). 그래서 두 노드를 합치지 않는다. `check_meeting_consistency.py` 는 Tdoc 이 모두 withdrawn 인 회의 노드를 열리지 않은 회의로 보고 중복 계수에서 뺀다.
- `revisedTo` · `replyTo` 는 값이 여러 개일 수 있어 개수 제약(cardinality)을 `0..*` 로 둔다.
- Company 노드는 별칭까지 합친 기고 수가 `--min-company-tdocs` 이상인 회사를 대상으로 만든다(`jsonld/01_company_normalization.py`, 기본 10건·소량 검증은 1건).
- AgendaItem 은 회의와 안건 번호를 묶은 키로 중복을 없앤다. 파일 이름에서 회의를 알 수 없는 안건 파일과 Spec 칸 값이 잘못된 행은 멈추지 않고 건너뛴다(`jsonld/02_reference_classes.py`).
- 열 이름과 값이 어긋나면 멈춘다. TDoc List 를 열 이름으로 읽기 때문에, 본문에 열이 하나 더 끼어 값이 한 칸씩 밀려도 오류가 나지 않는다. 그래서 `02_reference_classes.py` 와 `03_tdoc_instances.py` 는 날짜 열(`Reservation date` · `Uploaded`)에 날짜가 아닌 값이, 참조 열(`Is revision of` · `Revised to` · `Reply to` · `Reply in` · `Original LS`)에 날짜가 들어 있으면 멈춘다(`tdoc_list_binding.py`).
- 주의: 날짜 칸은 회의마다 목록 파일을 내보낸 곳의 지역 설정을 따라 글로 적혀 있기도 하다. 12시간 꼴(`9/28/2025 11:21:22 PM`)은 월이 먼저이고 24시간 빗금 꼴(`19/07/2024 09:44:47`)은 일이 먼저이므로, `03_tdoc_instances.py` 의 `safe_datetime` 이 두 꼴을 각각의 순서로 읽어 ISO 로 바꾼다. 날짜 없이 시각만 든 칸(`00:00:00`, 엑셀 값 0)은 날짜가 없으므로 값을 두지 않는다. 글을 그대로 두면 ISO 값과 섞여 날짜 비교와 정렬이 틀린다.
- 주의: 엑셀 날짜 값인데도 일과 월이 뒤바뀌었을 수 있는 칸이 남아 있다. `03_tdoc_instances.py` 는 판본을 합치기 전에 `date_swap.py` 로 날짜 열을 열 단위로 판정하지만(규칙은 `date_swap.py` 의 docstring), RAN1 에서는 그 규칙에 걸리는 열이 없어 바꾼 열이 없다(`swapped_date_columns.txt` 가 생기지 않는다). 열마다 일이 12 이하인 칸 가운데 원래 읽기로 그 열의 날짜 범위에 드는 칸이 있거나 어느 읽기로도 들지 않는 칸이 있어서 열을 통째로 바꾸지 않고, 범위 밖 칸만 행 단위로 따로 고치는 규칙은 없기 때문이다. 그런 칸은 읽은 값 그대로 KG 에 들어가 있다. 예를 들면 `TDoc_List_TSGR1_100_e.xlsx` 의 `Uploaded` 에는 원래 읽기로는 일이 13 이상인 칸들이 정하는 범위(아래 표의 범위 시작부터 범위 끝) 밖이고 바꾼 읽기로는 안에 드는 칸이 131개 있다. 이 가운데 `R1-2001482` · `R1-2001483` 은 원래 읽기(아래 표)만 같은 행의 `Reservation date`(아래 표의 예약일)와 어긋나지 않는다. 바꾼 읽기(아래 표)는 예약보다 앞서기 때문이다. `TDoc_List_TSGR1_97.xlsx` 에는 같은 성질의 칸이 `Reservation date` · `Uploaded` 에 19개씩, `TDoc_List_TSGR1_98.xlsx` 에는 하나씩 있다. `TDoc_List_TSGR1_88.xlsx` 의 `R1-1704021` 은 두 날짜 열이 모두 아래 표의 같은 날짜로 읽히고, 번호 앞뒤 TDoc 의 예약일(3월 30일 · 4월 2일)로도 어느 읽기가 맞는지 정해지지 않는다.

위 경고에서 사용하는 날짜의 원본과 비교 관계는 다음과 같다. 날짜 값은 원자료와 판정의 근거이며 문서 수정 시점을 뜻하지 않는다.

| 날짜 값 | 원본과 열 | 비교 관계 및 판정 |
|---------|-----------|------------------|
| 2020-02-13 | `TDoc_List_TSGR1_100_e.xlsx` 의 `Uploaded` | 일이 13 이상인 칸들이 정하는 범위 시작 |
| 2020-03-18 | 같은 파일과 열 | 위 범위의 끝 |
| 2020-11-03 | 같은 파일의 `R1-2001482` · `R1-2001483`, `Uploaded` 원래 읽기 | 아래 예약일보다 뒤여서 예약과 어긋나지 않는 읽기 |
| 2020-03-15 | 같은 두 TDoc 의 `Reservation date` | 원래 읽기와 바꾼 읽기를 비교할 예약일 |
| 2020-03-11 | 같은 두 TDoc 의 `Uploaded` 바꾼 읽기 | 예약보다 앞서므로 이 두 행의 읽기로 채택하지 않음 |
| 2017-03-04 | `TDoc_List_TSGR1_88.xlsx` 의 `R1-1704021`, `Reservation date` · `Uploaded` | 두 열이 같은 값이며 번호 앞뒤 TDoc 의 예약일로도 어느 읽기가 맞는지 미확정 |
- Neo4j: 컨테이너 `neo4j-tdoc`, 포트 7474(HTTP) / 7687(Bolt)

## 주요 수치 기록

JSON-LD 수치는 문서 갱신 당시 디스크의 출력 파일과 `logs/tsg/RAN/formal/RAN1/phase-1/VALIDATION_REPORT.md` 에서 확인한 값이다. 당시 검증 리포트의 클래스별 예상 수와 실제 수는 모두 같았다. 아래 DB 수치도 해당 측정 시점의 기록이며, 이후 적재 결과는 실행 로그와 검증 결과로 확인한다.

| 항목 | 값 |
|------|-----|
| TDoc List 파일 | 62개 (회의 62개) |
| JSON-LD TDoc | 127,149건 = Tdoc 109,902 + CR 10,820 + LS 6,427 (Spec 의 P1-V01 과 같다) |
| JSON-LD 참조 클래스 | Meeting 62 · Release 13 · Company 225 · Contact 1,048 · WorkItem 429 · AgendaItem 6,562 · Spec 76 · WorkingGroup 140 |
| JSON-LD 합계 | 135,704건 |
| CQ Cypher 검증 | 25/25 PASS (`cq_cypher_results.json`, dataset_hash `1307eca3d5a43145`) |
| Neo4j TDoc 노드 | 127,150건 = Tdoc 109,903 + CR 10,820 + LS 6,427 (RAN1 Neo4j 에서 센 값) |
| Neo4j 전체 노드 · 관계 | 390,043 · 1,882,323 (같은 DB 의 모든 Phase 를 합친 값) |

참고:

- Neo4j 의 TDoc 노드가 JSON-LD 보다 1건 많다. 늘어난 1건은 `R1-1706795` 로, JSON-LD 에는 없고 Phase-6 이 회의 문서에서 복구한 노드다(`_createdBy` 가 `phase-6-backfill`). baseline_snapshot_2026-09-15.md (개발 원본의 역사·참고 자료, 배포 제외: `docs/common/baselines/baseline_snapshot_2026-09-15.md`) 의 `tdoc_absence_accounting` 표도 적재본을 127,150건으로 적었다.
- 당시 Neo4j 의 Company 노드는 226개로 JSON-LD(225개)보다 1개 많았다. 회사 정규화가 바뀌어 JSON-LD 에서 빠진 회사 노드(`tdoc:company/Huawei__HiSilicon`)가 DB 에 남아 있었다. 적재기는 MERGE 로 더하기만 하고 노드를 지우지 않기 때문이다. 이 노드에는 당시 `SUBMITTED_BY` 간선이 1개 들어왔다. 그 Tdoc 의 `submittedBy` 가 Company 인스턴스가 없는 저빈도 회사를 가리키는데, 같은 id 의 옛 노드가 DB 에 남아 있어 적재기가 그 노드에 간선을 이었다.
- Neo4j 의 노드 수와 관계 수는 Phase-1 만의 값이 아니다. Phase-2~5 적재, Phase-10/11 의 증분 적재, 고아 노드 복구가 같은 DB 에 쌓인다.
- `step1_ontology.md` 의 Stage 1-2(데이터 검증)와 `step2_database.md` 의 수치(59개 회의 · 123,677 등)는 JSON-LD 를 다시 만들기 전 기록이다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN1/phase-1/
├── README.md                                    # 이 문서
├── step1_ontology.md                            # Step-1 상세
├── step2_database.md                            # Step-2 상세
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Spec

ontology/schema/tdoc-ontology.ttl                # 온톨로지 스키마 (Turtle)

scripts/tsg/RAN/formal/RAN1/phase-1/
├── jsonld/                                      # JSON-LD 생성
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # 파일 이름에서 회의 id 를 뽑는다
│   ├── submitter_roles.py                       # Source 칸의 역할 표기를 떼어 낸다
│   └── tdoc_list_binding.py                     # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다
├── neo4j/                                       # Neo4j 적재
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/   # JSON-LD 9개 + 처리 기록 1개, 약 86 MiB
logs/tsg/RAN/formal/RAN1/phase-1/cq_test_dataset.json     # CQ 데이터셋 (25개)
logs/tsg/RAN/formal/RAN1/phase-1/cq_cypher_results.json   # CQ Cypher 검증 결과
logs/tsg/RAN/formal/RAN1/phase-1/VALIDATION_REPORT.md     # JSON-LD 검증 리포트
```

## 관련 문서

- [Step-1: 온톨로지 구축](step1_ontology.md)
- [Step-2: Database 구축](step2_database.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md)

### 다른 Phase

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
