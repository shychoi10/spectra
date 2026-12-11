# RAN3 Phase-1: Knowledge Graph Construction

## 개요

3GPP RAN3 의 TDoc 목록(TDoc List 엑셀)에 담긴 메타데이터로 Knowledge Graph 를 만든다. 문서 사이 관계(수정본, LS 회신), 회사별 기고, 회의 결과를 추적할 수 있게 한다.

## 목표

- **사용자**: 표준화 엔지니어
- **핵심 기능**: TDoc 검색, 문서 사이 관계 추적, 회사별 기고 분석, 회의 이력 조회
- **검증 질문(Competency Questions, CQ)**: 25개 (`logs/tsg/RAN/formal/RAN3/phase-1/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 형태 | 경로 |
|------|------|------|
| TDoc List (엑셀) | 정형 | `ontology/input/tsg/RAN/formal/meetings/RAN3/TDoc_List/` (파일 63개: .xlsx 56 + .xlsm 7) |

파일은 63개지만 같은 회의의 목록이 두 벌인 경우가 3건(#121, #125bis, #129bis) 있어 회의는 60개가 된다. 뒤에 읽힌 파일의 행이 모두 이미 들어온 TDoc 과 겹치면, 새 TDoc 을 만들지 않고 비어 있던 칸만 채운다. 합친 내역은 출력 폴더의 `duplicate_input_merge.txt` 에, 건너뛴 파일과 시트는 `skipped_non_tdoc_files.txt` 에 남는다.

파일 이름에 회의 번호가 없는 파일이 2개 있다. `R3-232502_attachment_TDoc_List_v20230508.xlsx` 와 `R3-235002_attachment_Tdoc_list_v27Sep.xlsx` 는 어떤 TDoc 에 첨부로 올라온 목록이라 이름이 회의가 아니라 그 TDoc 번호를 말한다. `jsonld/meeting_id.py` 의 `FILENAME_MEETING_BINDINGS` 가 파일 안의 TDoc 번호를 KG 와 대조해 확인한 회의(#119bis-e, #121)에 이 두 파일을 묶는다. 두 파일 모두 지금은 36개 열이라 건너뛰지 않는다.

한 워크북에 시트가 여럿이면 이름이 TDoc List 를 가리키는 시트를 읽는다. 다른 시트가 그 시트의 TDoc 을 모두 담고 더 담으면 그 시트도 이어서 읽고, 그렇지 않은 시트에만 있는 TDoc 은 읽지 않고 `skipped_non_tdoc_files.txt` 에 적는다.

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | 회사 이름 정규화 → 참조 클래스 생성 → TDoc 인스턴스 생성 → JSON-LD 검증 | `jsonld/01_company_normalization.py` ~ `04_validation.py` | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Neo4j 적재 | `neo4j/01_load_kg.py` | [step2_database.md](step2_database.md) |
| Step-3 | CQ 25개를 Cypher 로 직접 실행해 검증 (LLM 없음) | `validation/01_validate_cq_cypher.py` | [step3_query-interface.md](step3_query-interface.md) |

## RAN3 데이터의 특징

- **TDoc 번호**: `R3-` 뒤에 6자리 (`R3-NNNNNN`)
- **bis 회의 표기**: 파일 이름에 `Bis` · `-bis` · `bis_e` 처럼 섞여 있는 표기를 소문자 `bis` 로 맞춘다. 회의 번호(`meetingNumber`)는 `RAN3#107bis-e` 처럼 전자회의 표시를 남기고, `canonicalMeetingNumber` 는 `RAN3#107bis` 처럼 그것까지 뺀다(Spec §1.6, §6.1).
- **여러 회사가 함께 낸 TDoc**: Source 열에 회사가 여럿 적힌 TDoc 이 많다. `step1_ontology.md` 는 정규화 전 Source 값 기준으로 37.0% 라고 적었고, 지금 JSON-LD 에서 `submittedBy` 에 회사가 둘 이상 들어 있는 TDoc 은 16,553건(27.3%)이다.
- **Company 생성 기준은 `--min-company-tdocs`로 지정한다(기본 10건)**: 기존 기본값 산출물의 Company 는 188개이고, 그보다 적게 기고한 회사를 가리키는 `submittedBy` 값 1,844개는 가리킬 노드가 없다. 검증 리포트는 이를 오류가 아닌 참고사항으로 세고, Neo4j 적재는 `MATCH` 로 회사를 찾으므로 이 값들은 `SUBMITTED_BY` 관계가 되지 않는다.
- **CR 비중이 높다**: TDoc 유형 가운데 CR · draftCR · pCR 이 24,004건(39.6%)이다.
- **For 열 값의 대소문자가 섞여 있다**: 표준 값 외에 `-` 713건, `discussion` 694건, `approval` 9건, `Endorsment` 1건이 있다.
- **열 이름과 값이 어긋나면 멈춘다**: TDoc List 를 열 이름으로 읽기 때문에, 본문에 열이 하나 더 끼어 값이 한 칸씩 밀려도 오류가 나지 않는다. 그래서 `02_reference_classes.py` 와 `03_tdoc_instances.py` 는 날짜 열(`Reservation date` · `Uploaded`)에 날짜가 아닌 값이, 참조 열(`Is revision of` · `Revised to` · `Reply to` · `Reply in` · `Original LS`)에 날짜가 들어 있으면 멈춘다(`tdoc_list_binding.py`). `TDoc_List_Meeting_RAN3#95Bis_05-05-2017.xlsm` 은 헤더가 31칸인데 본문이 32칸이어서, `For` 열 바로 앞에 낀 빈 열을 빼고 읽는다. 빼기 전에 그 열이 정말 비어 있는지 확인하고, 비어 있지 않으면 멈춘다.
- **주의 (날짜 칸의 글 꼴)**: 날짜 칸은 회의마다 목록 파일을 내보낸 곳의 지역 설정을 따라 글로 적혀 있기도 하다. 12시간 꼴(`9/28/2025 11:21:22 PM`)은 월이 먼저이고 24시간 빗금 꼴(`19/07/2024 09:44:47`)은 일이 먼저이므로, `03_tdoc_instances.py` 의 `safe_datetime` 이 두 꼴을 각각의 순서로 읽어 ISO 로 바꾼다. 날짜 없이 시각만 든 칸(`00:00:00`, 엑셀 값 0)은 날짜가 없으므로 값을 두지 않는다. 글을 그대로 두면 ISO 값과 섞여 날짜 비교와 정렬이 틀린다.
- **주의 (일과 월이 이미 뒤바뀐 날짜 열)**: 엑셀 날짜 값으로 든 칸인데도 일과 월이 뒤바뀐 `Reservation date` 열이 네 파일에 있다(`3GPPRAN3#123-bis_TDoc_List_Meeting_v2024-04-23.xlsx` · `RAN3#125bis_TDoc_List_Meeting_EOMv8.xlsx` · `TDoc_List_Meeting_RAN3#129bis_EOM_v04.xlsx` · `TDoc_List_TSGR3_131-bis.xlsx`). 일이 12 이하인 칸만 뒤바뀌어 회의 기간의 10월 1일이 1월 10일로 든다. 값의 형이 날짜라 `safe_datetime` 의 글 꼴 판별로는 걸리지 않고, 같은 회의의 다른 판본과 합칠 때도 같은 순간으로 견주어져 어긋남으로 드러나지 않는다. 그래서 `03_tdoc_instances.py` 는 판본을 합치기 전에 `date_swap.py` 로 열 단위 판정을 해서 바로잡고, 바로잡은 열을 `swapped_date_columns.txt` 에 남긴다. 판정 규칙은 `date_swap.py` 의 docstring 에 있다. 129bis 는 파일 이름 순서상 먼저 읽히는 다른 판본(`TDoc_List_Meeting_RAN3#129-bis.xlsx`)의 값이 남아 있어서 고치기 전에도 KG 값이 맞았다.
- **주의 (날짜 값과 날짜 글이 일과 월만 다를 때)**: 같은 회의의 두 판본, 또는 한 워크북의 두 시트가 한 TDoc 의 날짜를 한쪽은 엑셀 날짜 값으로, 다른 쪽은 글로 들고 있는데 둘이 일과 월만 다른 일이 있다. `TDoc_List_Meeting_RAN3#129_EOMv5.xlsx` 는 `TDoc_List` 시트의 날짜 값이 `R3-255001` 의 예약일 7월 5일을 5월 7일로 들고, `Final_All TDocs` 시트의 글(`7/5/2025 8:31:43 PM`)은 바르다. 이 워크북에서 그런 칸은 `R3-255001` 부터 `R3-255169` 사이의 `Reservation date` 59칸이다. 글은 두 꼴의 지역 설정으로 읽기가 하나로 정해지지만, 날짜 값은 그 글을 다른 지역 설정으로 읽어 저장한 흔적일 수 있다. 그래서 `03_tdoc_instances.py` 는 판본을 열 단위로 합칠 때 `_swap_text_side` 로 이런 짝을 먼저 찾아 글 쪽을 남기고, 남긴 값과 버린 값을 `duplicate_input_merge.txt` 의 「날짜 값과 날짜 글이 일과 월만 달라 글 쪽을 남김」 절에 적는다. 판정 규칙은 `_swap_text_side` 의 docstring 에 있다.
- **주의 (고치지 못한 날짜 칸)**: `TDoc_List_Meeting_RAN3#127-bis_EOMv5.1.xlsx` 의 `R3-251501` 부터 `R3-251531` 까지 31칸은 `Reservation date` 가 아래 표의 원래 읽기로 읽힌다. 이 값은 같은 행의 `Uploaded` 보다 늦고 워크북의 저장 시각(아래 표)보다도 늦으므로 있을 수 없는 값이다. 그러나 열 단위 판정으로는 일과 월을 바꿔야 하는지 가릴 수 없다. 이 열에서 일이 12 이하인 칸 대부분이 원래 읽기로 일이 13 이상인 칸들이 정하는 날짜 범위(아래 표의 범위 시작부터 범위 끝)에 들고, 바꾼 3월 9일도 그 범위 밖이기 때문이다. 다른 판본도 입력에 없어 `_swap_text_side` 가 견줄 글도 없다. 그래서 이 31칸은 읽은 값 그대로 KG 에 들어가 있고, 알려진 잔여로 남긴다.

위 경고에서 사용하는 날짜의 원본과 비교 관계는 다음과 같다. 원래 읽기의 모순을 확인했어도 바꾼 읽기를 채택할 근거가 없으므로, 31칸을 고치지 못했다는 판정은 유지한다.

| 날짜 값 | 원본과 열 | 비교 관계 및 판정 |
|---------|-----------|------------------|
| 2025-09-03 | `TDoc_List_Meeting_RAN3#127-bis_EOMv5.1.xlsx` 의 `R3-251501` 부터 `R3-251531` 까지, `Reservation date` 원래 읽기 | 같은 행의 `Uploaded` 및 워크북 저장 시각보다 늦은 모순된 값이며, 교정 근거가 없어 KG 에 원값 유지 |
| 2025-04-18 | 같은 워크북의 저장 시각 | 원래 읽기와 비교한 저장 시각 |
| 2025-03-16 | 같은 날짜 열에서 일이 13 이상인 칸들이 정하는 범위 | 범위 시작이며 모호한 칸 대부분은 원래 읽기로 이 범위 안에 있음 |
| 2025-04-15 | 같은 날짜 열과 범위 | 범위 끝이며 바꾼 3월 9일도 범위 밖이라 열 단위 교정 근거가 되지 않음 |
- **Neo4j**: 컨테이너 `neo4j-tdoc-ran3`, 포트 7476(HTTP) / 7689(Bolt)

## 주요 수치

JSON-LD 수치는 지금 디스크의 출력 파일과 `logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md` 에서 확인한 값이다.

| 항목 | 값 |
|------|-----|
| TDoc List 파일 | 63개 (회의 60개) |
| JSON-LD TDoc | 60,566건 = Tdoc 31,399 + CR 24,004 + LS 5,163 |
| JSON-LD 참조 클래스 | Meeting 60 · Release 13 · Company 188 · Contact 425 · WorkItem 570 · AgendaItem 4,200 · Spec 129 · WorkingGroup 242 |
| Neo4j TDoc 노드 | 60,568건 (Spec 부록 A 의 P1-V01. RAN3 Neo4j 에서 센 값이라 JSON-LD 검증의 기대값으로 쓰지 않는다) |
| JSON-LD 검증 | 클래스별 인스턴스 수와 합계 · 필수 속성 PASS, 내부 참조 · Enum 값 WARN. 실제 건수는 아래 「알려진 한계」 |
| CQ Cypher 검증 | 25/25 PASS (`cq_cypher_results.json`, dataset_hash `ea0e3864d11090bb` 가 지금 데이터셋과 같다) |
| Neo4j 전체 노드 · 관계 | 152,221 · 791,453 (같은 DB 의 모든 Phase 를 합친 값, P1-V12 · P1-V13) |

참고:

- Neo4j 의 TDoc 번호가 있는 노드는 60,568건으로 JSON-LD 보다 2건 많다. 늘어난 2건은 JSON-LD 에 없고 Phase-6 이 회의 문서에서 되살려 넣은 노드다(`_createdBy` 가 `phase-6-backfill`). `Tdoc` 레이블 노드는 모두 60,877건인데, 나머지 309건은 TDoc 번호가 없는 `Summary` 노드다. baseline_snapshot_2026-09-15.md (개발 원본의 역사·참고 자료, 배포 제외: `docs/common/baselines/baseline_snapshot_2026-09-15.md`) 의 `tdoc_absence_accounting` 표는 그 시점 적재본을 60,575건으로 적었다. 그때 있던 `R3-185310-1` · `R3_230984`(정규 번호 노드가 따로 있는 옛 이름)와 `R3-252796`(근거가 되는 파싱 산출도 Phase-1 목록 행도 없는 노드)은 `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` 가 지웠다. 같은 `phase-6-backfill` 노드 가운데 RAN3 TDoc 번호 뒤에 첨부 문서 번호가 꼬리로 붙은 이름 노드 4건(`R3-237153_attach_S2-2311681` · `R3-237154_attach_S2-2311522` · `R3-237154_attach_S2-2311523` · `R3-237156_attach_S5-237084`)도 지웠다. 옛 이름 노드가 다시 생기는지는 `scripts/common/data-integrity/check_kg_tdoc_identity.py` 가, 꼬리 이름 노드가 다시 생기는지는 `scripts/common/data-integrity/check_tdoc_number_issuer.py` 가 본다.
- `MATCH (c:CR)` 는 지금 24,028건이다. TDoc 이면서 CR 인 노드 24,004(Phase-1 의 CR 24,004 와 같다. type `other` 이면서 CR 레이블을 단 TDoc 은 0건이다)와 `Tdoc` 레이블이 없는 CR 노드 24 를 더한 값이다. 같은 baseline 문서 §3 의 24,397 은 Phase-4 만 만든 CR 노드가 389 였던 때의 값이다.
- Neo4j 의 노드 수는 Phase-1 만의 값이 아니다. Phase-2~5 적재, Phase-10/11 의 증분 적재, 고아 노드 복구가 같은 DB 에 쌓인다.

## 알려진 한계

- **담당자(`hasContact`)가 없는 TDoc**: Tdoc 2,136 · CR 2,875 · LS 797, 모두 5,808건이다. Spec §9.2 는 Tdoc 의 필수 관계로 `presentedAt` 하나만 두고, `hasContact` 는 0..* 로 정해 비어 있어도 된다. `04_validation.py` 도 Tdoc 의 필수 관계로 `presentedAt` 만 검사하므로 검증 리포트(`logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md`)의 필수 속성은 PASS 이고, 리포트에는 이 건수가 나오지 않는다. 위 수는 `tdocs.jsonld` 에서 센 값이다.
- **없는 대상을 가리키는 참조**: `hasContact` 11개 · `replyTo` 1개다(예: `tdoc:contact/0`). `relatedTo` 는 모두 WorkItem 인스턴스로 이어진다. `replyIn` 의 없는 대상 참조는 0개다. 이와 별도로 3GPP 밖 문서를 가리키는 `replyTo` 17개 · `originalLS` 43개와 Company 인스턴스가 없는 저빈도 회사를 가리키는 `submittedBy` 1,844개는 검증 리포트의 참고사항에 따로 적힌다.
- **For 열의 정의되지 않은 값**: 위 「RAN3 데이터의 특징」의 `-` · `discussion` · `approval` · `Endorsment` 는 표준 값으로 바꾸지 않고 그대로 들어간다.
- **TDoc Status 의 정의되지 않은 값**: 10가지, 모두 88건이다. Spec §8.2 가 RAN3 고유 값으로 둔 `endorsed (BL)`(469건)은 `04_validation.py` 의 status 열거에 들어 있어 여기서 빠진다. 많은 것부터 `replied to` 35 · `Noted` 18 · `Endorsed` 17 · `Agreed` 5 · `partially approved` 4, 그리고 `Endorsed (BL)` · `technically endorsed` · `Technically endorsed` · `endorsed (IL)` 각 2 · `Email Approval` 1 이다. 검증 리포트에는 앞의 5가지만 있다. `04_validation.py` 가 Enum 항목마다 많은 순서로 5가지만 적고, 나머지를 버렸다는 표시를 남기지 않기 때문이다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN3/phase-1/
├── README.md                                    # 이 문서
├── step1_ontology.md                            # Step-1 상세
├── step2_database.md                            # Step-2 상세
├── step3_query-interface.md                     # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Spec

scripts/tsg/RAN/formal/RAN3/phase-1/
├── jsonld/                                      # JSON-LD 생성
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # 파일 이름에서 회의 id 를 뽑는다
│   ├── submitter_roles.py                       # Source 칸의 역할 표기를 떼어 낸다 (01 · 03 공용)
│   ├── date_swap.py                             # 날짜 열의 일·월 뒤바뀜을 열 단위로 판정한다 (03 사용)
│   └── tdoc_list_binding.py                     # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다
├── neo4j/                                       # Neo4j 적재
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/intermediate/tsg/RAN/formal/RAN3/phase-1/company_aliases_significant.json   # 정규화한 회사 188개
ontology/output/tsg/RAN/formal/instances/phase-1/RAN3/   # JSON-LD 9개 + 처리 기록, 약 49 MB
logs/tsg/RAN/formal/RAN3/phase-1/cq_test_dataset.json     # CQ 데이터셋 (25개)
logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json   # CQ Cypher 검증 결과
logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md     # JSON-LD 검증 리포트
```

출력 폴더의 처리 기록 `duplicate_input_merge.txt` 와 `skipped_non_tdoc_files.txt` 는 `03_tdoc_instances.py` 가 실행할 때마다 다시 쓴다.

`logs/tsg/RAN/formal/RAN3/phase-1/` 의 `cq_test_dataset.dq_*candidates.json` 3개는 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-1

# Step-1: JSON-LD 생성과 검증
python3 jsonld/01_company_normalization.py
python3 jsonld/02_reference_classes.py
python3 jsonld/03_tdoc_instances.py
python3 jsonld/04_validation.py

# Step-2: Neo4j 기동과 적재
docker compose --env-file ../../../../../../.env -f neo4j/docker-compose.yml up -d   # 비밀번호는 저장소 루트 .env 에서 읽는다
python3 neo4j/01_load_kg.py

# Step-3: CQ 검증 (Neo4j 7689 가 떠 있어야 한다)
python3 validation/01_validate_cq_cypher.py
```

## 관련 문서

- [Step-1: 온톨로지 구축](step1_ontology.md)
- [Step-2: Database 구축](step2_database.md)
- [Step-3: CQ 검증](step3_query-interface.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md)
- [착수 전 조사](../phase-0/ran3_pre_research.md)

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
