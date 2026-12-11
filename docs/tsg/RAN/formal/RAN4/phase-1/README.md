# RAN4 Phase-1: Knowledge Graph Construction

## 개요

3GPP RAN4 의 TDoc 목록(TDoc List 엑셀)에 담긴 메타데이터로 Knowledge Graph 를 만든다. 문서 사이 관계(수정본, LS 회신), 회사별 기고, 회의 결과를 추적할 수 있게 한다.

## 목표

- **사용자**: 표준화 엔지니어
- **핵심 기능**: TDoc 검색, 문서 사이 관계 추적, 회사별 기고 분석, 회의 이력 조회
- **검증 질문(Competency Questions, CQ)**: 25개 (`logs/tsg/RAN/formal/RAN4/phase-1/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 형태 | 경로 |
|------|------|------|
| TDoc List (엑셀) | 정형 | `ontology/input/tsg/RAN/formal/meetings/RAN4/TDoc_List/` (파일 65개: .xlsx 55 + .xlsm 10) |

파일은 65개이고 회의는 61개다. 차이 4개는 다음과 같다.

- `TDoc_List_Meeting.xlsx` 는 이름에 회의 번호가 없어 건너뛴다(TDoc 2,885건). 내용이 `TDoc_List_Meeting_RAN4#94-e.xlsx` 와 같은 파일이라 #94-e 는 그쪽에서 읽힌다.
- #114bis · #115 · #117 은 목록이 두 벌씩 있다. 뒤에 읽힌 파일(`TDoc_List_Meeting_RAN4#114-BIS.xlsx` 2,194행, `TDoc_List_Meeting_RAN4#115.xlsx` 3,621행, `TDoc_List_TSGR4_117.xlsx` 3,242행)의 행은 모두 이미 들어온 TDoc 이라 새 TDoc 을 만들지 않는다.

같은 회의의 두 목록은 열 단위로 합친다. 한쪽만 비어 있으면 값이 있는 쪽을 쓰고, 한쪽이 `available` 이고 다른 쪽이 결정된 상태면 결정된 상태를 쓰고, 둘 다 실제 값인데 서로 다르면 먼저 읽힌 값을 남긴다. 파일은 이름 순서로 읽으므로 #114bis 와 #115 는 `R4-` 로 시작하는 파일의 값이 남는다. 지금 합친 내역은 빈 칸 채움 100건(`TSG CR Pack` 82건이 대부분), `available` → 결정 1건, 서로 다른 값 44건(그중 38건이 #115 의 `Contact ID`)이다. 합친 내역은 출력 폴더의 `duplicate_input_merge.txt` 에, 건너뛴 파일은 `skipped_non_tdoc_files.txt` 에 남는다.

이름이 `R4-2105177 TDoc_List_Meeting_RAN4#98-bis-e 7.1 7.3-7.6, 7.16 first round.xlsx` 처럼 TDoc 번호와 의제 번호가 붙은 파일이 5개 있다(#98bis-e · #99-e · #101-e · #101bis-e · #102-e). 이 회의들에는 이 파일이 유일한 목록이고, 행 수(2,970~4,044)가 앞뒤 회의의 전체 목록과 비슷해 전체 목록으로 읽는다.

워크북은 첫 시트만 읽는다. 열이 10개보다 적은 파일은 TDoc 목록이 아닌 것으로 보고 건너뛰는데, 지금 그런 파일은 없다.

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | 회사 이름 정규화 → 참조 클래스 생성 → TDoc 인스턴스 생성 → JSON-LD 검증 | `jsonld/01_company_normalization.py` ~ `04_validation.py` | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Neo4j 적재 | `neo4j/01_load_kg.py` | [step2_database.md](step2_database.md) |
| Step-3 | CQ 25개를 Cypher 로 직접 실행해 검증 (LLM 없음) | `validation/01_validate_cq_cypher.py` | [step3_query-interface.md](step3_query-interface.md) |

## RAN4 데이터의 특징

- **TDoc 번호**: `R4-` 뒤에 7자리(`R4-NNNNNNN`)다. #78~#80bis 만 6자리(`R4-16NNNN`)다.
- **열 이름이 회의마다 다르다**: 초기 목록은 `TDoc #` · `Tdoc` · `Spec #` · `CR #` 처럼 적었다. `03_tdoc_instances.py` 의 `COLUMN_NAME_MAP` 이 이를 표준 이름(`TDoc` · `Spec` · `CR` 등)으로 바꾼다.
- **bis 회의 표기**: 파일 이름의 `-BIS` · `-bis` · `-bis-e` 를 소문자 `bis` 로 맞춘다. 회의 번호(`meetingNumber`)는 `RAN4#98bis-e` 처럼 전자회의 표시를 남기고, `canonicalMeetingNumber` 는 `RAN4#98bis` 처럼 그것까지 뺀다. 파일 이름에서 회의 id 를 뽑는 규칙은 `jsonld/meeting_id.py` 한 곳에만 있다. 적재기가 Tdoc 과 Meeting 을 `MATCH` 로 잇기 때문에, 규칙이 두 곳에서 다른 답을 내면 오류 없이 연결만 빠진다. 규칙 자체는 [meeting_id_normalization.md](../../../../build/standards/meeting_id_normalization.md) §3 에 정해져 있다.
- **여러 회사가 함께 낸 TDoc**: `submittedBy` 에 회사가 둘 이상 들어 있는 TDoc 이 39,284건으로 전체의 22.5% 다.
- **Company 최소 기고 수는 설정할 수 있다**: `01_company_normalization.py --min-company-tdocs`의 기본값은 10이다(소량 검증은 1). 아래 저장 자료는 기본 기준을 사용한 Company 301개다. 그보다 적게 기고한 회사를 가리키는 `submittedBy` 값 1,637개(서로 다른 값 604개)는 JSON-LD 에 가리킬 인스턴스가 없다. 검증 리포트는 이를 오류가 아닌 참고사항으로 센다. Neo4j 적재는 `MATCH` 로 회사를 찾으므로 이 값들은 대개 `SUBMITTED_BY` 관계가 되지 않지만, 예전 적재가 남긴 같은 id 의 Company 노드가 DB 에 있으면 그 노드에 관계가 생긴다(아래 「참고」의 Company 항목).
- **CR 비중이 높다**: TDoc 유형 가운데 CR 36,625 · draftCR 25,191 · pCR 15,585, 모두 77,401건(44.3%)이다.
- **For 열 값의 대소문자가 섞여 있다**: 표준 값 외에 `discussion` 368건, `-` 170건, `approval` 69건, `agreement` 5건, `approved` 1건, `information` 1건이 있다.
- **한 속성에 값이 여럿인 TDoc**: `revisedTo` 26건, `replyTo` 154건, `replyIn` 83건, `originalLS` 3건이다.
- **열 이름과 값이 어긋나면 멈춘다**: TDoc List 를 열 이름으로 읽기 때문에, 본문에 열이 하나 더 끼어 값이 한 칸씩 밀려도 오류가 나지 않는다. 그래서 `02_reference_classes.py` 와 `03_tdoc_instances.py` 는 날짜 열(`Reservation date` · `Uploaded`)에 날짜가 아닌 값이, 참조 열(`Is revision of` · `Revised to` · `Reply to` · `Reply in` · `Original LS`)에 날짜가 들어 있으면 멈춘다(`tdoc_list_binding.py`).
- **주의 (날짜 칸의 글 꼴)**: 날짜 칸은 회의마다 목록 파일을 내보낸 곳의 지역 설정을 따라 글로 적혀 있기도 하다. 12시간 꼴(`9/28/2025 11:21:22 PM`)은 월이 먼저이고 24시간 빗금 꼴(`19/07/2024 09:44:47`)은 일이 먼저이므로, `03_tdoc_instances.py` 의 `safe_datetime` 이 두 꼴을 각각의 순서로 읽어 ISO 로 바꾼다. 날짜 없이 시각만 든 칸(`00:00:00`, 엑셀 값 0)은 날짜가 없으므로 값을 두지 않는다. 글을 그대로 두면 ISO 값과 섞여 날짜 비교와 정렬이 틀린다.
- **Neo4j**: 컨테이너 `neo4j-tdoc-ran4`, 포트 7477(HTTP) / 7690(Bolt)

## 주요 수치

아래 수치는 기존 검토에서 확인한 JSON-LD 출력·`logs/tsg/RAN/formal/RAN4/phase-1/VALIDATION_REPORT.md`와 7690 Neo4j 조회의 스냅샷이다. 이번 문서 정리에서 서비스를 다시 조회한 값은 아니다.

| 항목 | 값 |
|------|-----|
| TDoc List 파일 | 65개 (회의 61개) |
| JSON-LD TDoc | 174,739건 = Tdoc 92,031 + CR 77,401 + LS 5,307 |
| JSON-LD 참조 클래스 | Meeting 61 · Release 14 · Company 301 · Contact 887 · WorkItem 1,284 · AgendaItem 20,680 · Spec 334 · WorkingGroup 262 |
| JSON-LD 검증 | 클래스별 인스턴스 수와 합계 PASS, 필수 속성 · 내부 참조 · Enum 값 WARN. 실제 건수는 아래 「알려진 한계」 |
| CQ Cypher 검증 | 25/25 PASS (`cq_cypher_results.json`). 데이터셋의 CQ 는 Spec Step 1 §3 의 CQ 와 다르고, 8개는 행 수로 실패할 수 없는 집계 질의다. 상세는 [step3_query-interface.md](step3_query-interface.md) |
| Neo4j 노드 · 관계 | 507,705 · 3,129,918 (같은 DB 의 모든 Phase 를 합친 값) |
| Neo4j TDoc | `:Tdoc` 174,742 · `:CR` 77,906 · `:LS` 5,307 · `:Meeting` 61 · `:Company` 302 |

참고:

- Neo4j 의 `:Tdoc` 174,742 는 JSON-LD 의 174,739 에 JSON-LD 에 없는 노드 3개(`R4-168898` · `R4-2107370` · `R4-2203353`, `_createdBy='phase-6-backfill'`, Phase-6 이 VectorDB 에는 있으나 KG 에 없던 TDoc 을 노드로 만든 것. [orphan_detection_guide.md](../../../../build/process/orphan_detection_guide.md) 패턴 A)를 더한 값이다. 잘못된 번호로 정규 번호 노드와 함께 존재하던 4개(`R4-1913478.` · `R4-2103133x` · `R4‑2114488`(하이픈이 ASCII 가 아니다) · `R4-166772 CR Cat-M1 PRACH test cases for TDD in Enhanced Coverage`)는 `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` 가 지웠고, 다시 생기는지는 `scripts/common/data-integrity/check_kg_tdoc_identity.py` 가 본다.
- `:CR` 77,906 은 TDoc List 기준 CR 77,401 에, Phase-4 가 CR 문서를 읽고 `:CR` 라벨을 붙인 Tdoc 501(TDoc List 유형은 모두 `other`)과, Phase-4 만 만든 CR 노드 4(`R4-1801044` · `R4-1801083` · `R4-1808635` · `R4-1809527`, `_createdBy='phase-4-backfill'`)를 더한 값이다.
- `:Company` 302 는 JSON-LD 의 301 에, 지금 JSON-LD 에 없는 노드 1개(`tdoc:company/UE_RF`)를 더한 값이다. 예전 적재가 만든 노드이고, 적재기는 노드를 지우지 않으므로 남아 있다. 이 노드는 `SUBMITTED_BY` 관계 4개를 가진다. 그 4개 TDoc 의 `submittedBy` 가 기고 10건 미만이라 JSON-LD 에서는 Company 가 없는 회사를 가리키는데, 적재기의 `MATCH` 가 남아 있는 같은 id 의 노드를 찾기 때문이다.
- Neo4j 의 노드 수는 Phase-1 만의 값이 아니다. Phase-2~11 적재와 Phase-10/11 의 증분 적재가 같은 DB 에 쌓인다.

## 알려진 한계

- **담당자(`hasContact`)가 없는 TDoc**: Tdoc 1,017 · CR 1,149 · LS 138, 모두 2,304건이다. Spec Step 6 §9.2 는 Tdoc 의 필수 관계로 `presentedAt` 하나만 두고, `hasContact`(0..*) 와 `belongsTo`(0..1) 는 비어 있어도 된다. `04_validation.py` 도 이에 맞춰 두 속성을 필수 검사에서 뺐다. 그래서 검증 리포트의 필수 속성 WARN 26건은 모두 아래 `Void` 13행의 상태 누락 13건과 예약일 누락 13건이다. 두 속성을 필수로 검사하던 때의 WARN 은 2,343건(`hasContact` 2,304 + 상태 13 + 예약일 13 + `belongsTo` 13)이었다.
- **상태 · 예약일 · 의제가 없는 TDoc 13건**: #82bis 목록에서 제목이 `Void`(11) · `void`(2) 인 행이다. 제목이 `Void` 인 TDoc 은 모두 577건이고, 나머지 564건은 이 값들이 채워져 있다.
- **없는 대상을 가리키는 참조**: `revisedTo` 1개다(`R4-166514` → `tdoc:166660`, `R4-` 가 빠졌다). 검증기는 `tdoc:R` · `tdoc:S` · `tdoc:C` 로 시작하는 참조를 다른 회의나 WG 의 문서로 보고 통과시킨다. 그래서 `R4-` 로 시작하지만 JSON-LD 에 없는 TDoc 을 가리키는 값(`replyTo` 23 · `isRevisionOf` 11 · `replyIn` 4 · `revisedTo` 3)도 오류로 세지 않는다.
- **정의되지 않은 Enum 값**: 표준 값으로 바꾸지 않고 그대로 들어간다.
  - type: `WID revised` 846 · `WID new` 498 · `SID new` 51 · `SID revised` 3 · `ToR` 1. 이 가운데 `WID new` 는 Spec Step 6 §8.1 에 있는 값인데 `04_validation.py` 의 type 열거에 빠져 있다. 나머지 넷은 Spec §8.1 에도 없다. 또 `TS or TR cover` 17건은 `04_validation.py` 열거에 있어 WARN 이 아니지만 Spec §8.1 에는 없고, 열거에만 있는 `CR pack` · `WI summary` 도 Spec §8.1 에 없다. Spec §8.1 의 14가지는 RAN3 Spec 과 같은 목록이다
  - status: `Endorsed` 28 · `replied to` 7 · `Return to` 3 · `conditionally approved` 1 · `Endorseed` 1 · `??????` 1
  - for: 위 「RAN4 데이터의 특징」의 6가지
  - releaseName: `Rel-21` 1

  검증 리포트에는 status 의 `??????` 와 for 의 `information` 이 없다. `04_validation.py` 가 Enum 항목마다 많은 순서로 5가지만 적고, 나머지를 버렸다는 표시를 남기지 않기 때문이다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN4/phase-1/
├── README.md                                    # 이 문서
├── step1_ontology.md                            # Step-1 상세
├── step2_database.md                            # Step-2 상세
├── step3_query-interface.md                     # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Spec (1,754줄)

scripts/tsg/RAN/formal/RAN4/phase-1/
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

ontology/intermediate/tsg/RAN/formal/RAN4/phase-1/company_aliases_significant.json   # 정규화한 회사 301개
ontology/output/tsg/RAN/formal/instances/phase-1/RAN4/   # JSON-LD 9개 + 처리 기록 2개, 약 136.6 MiB
logs/tsg/RAN/formal/RAN4/phase-1/cq_test_dataset.json     # CQ 데이터셋 (25개)
logs/tsg/RAN/formal/RAN4/phase-1/cq_cypher_results.json   # CQ Cypher 검증 결과
logs/tsg/RAN/formal/RAN4/phase-1/VALIDATION_REPORT.md     # JSON-LD 검증 리포트
```

출력 폴더의 처리 기록 `duplicate_input_merge.txt` 와 `skipped_non_tdoc_files.txt` 는 `03_tdoc_instances.py` 가 실행할 때마다 다시 쓴다.

`logs/tsg/RAN/formal/RAN4/phase-1/` 의 `cq_test_dataset.dq_*candidates.json` 3개는 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-1

# Step-1: JSON-LD 생성과 검증
python3 jsonld/01_company_normalization.py
python3 jsonld/02_reference_classes.py
python3 jsonld/03_tdoc_instances.py
python3 jsonld/04_validation.py

# Step-2: Neo4j 기동과 적재
docker compose --env-file ../../../../../../.env -f neo4j/docker-compose.yml up -d   # 비밀번호는 저장소 루트 .env 에서 읽는다
python3 neo4j/01_load_kg.py

# Step-3: CQ 검증 (Neo4j 7690 이 떠 있어야 한다)
python3 validation/01_validate_cq_cypher.py
```

## 관련 문서

- [Step-1: 온톨로지 구축](step1_ontology.md)
- [Step-2: Database 구축](step2_database.md)
- [Step-3: CQ 검증](step3_query-interface.md)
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
