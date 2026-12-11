# RAN5 Phase-1: Knowledge Graph Construction

## 개요

3GPP RAN5의 TDoc 목록과 원문 표지·회의 보고서의 검증된 보완 기록으로 Knowledge Graph를 만든다. 문서 사이 관계(수정본, LS 회신), 회사별 기고, 회의 결과를 추적할 수 있게 한다. RAN5 는 단말 적합성 시험(conformance test) 규격(38.5xx 등)을 다루는 WG 라서, 엑셀 기준선에서 TDoc의 85.8%가 시험 규격을 고치는 CR이었다.

## 목표

- **사용자**: 표준화 엔지니어
- **핵심 기능**: TDoc 검색, 문서 사이 관계 추적, 회사별 기고 분석, 회의 이력 조회
- **검증 질문(Competency Questions, CQ)**: 25개 (`logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 형태 | 경로 |
|------|------|------|
| TDoc List (엑셀) | 정형 | `ontology/input/tsg/RAN/formal/meetings/RAN5/TDoc_List/` (.xlsx 38개) |
| 원문 보완 기록 | CR 표지·회의 보고서, 원본 ZIP·SHA와 인용 위치 | `ontology/input/tsg/RAN/formal/meetings/RAN5/tdoc_source_supplements.json` |
| 신원 교정 기록 | 원래 값·정본 값·원문 SHA와 보고서 전체 항목 | `ontology/input/tsg/RAN/formal/meetings/RAN5/tdoc_source_identity_corrections.json` |

파일은 38개이고 회의는 37개(#76~#112)다. 파일 형식은 네 가지이고, 열 이름이 서로 다르다.

| 형식 | 파일 수 | 해당 회의 | 열 이름 처리 |
|------|------|------|------|
| `TDoc_List_Meeting_RAN5#N.xlsx` (31열) | 18 | #76~#90, #92-e, #93-e, #96-e | 표준 이름 그대로 |
| `TDoc_List_Meeting_RAN5#N.xlsx` · `TDoc_List_TSGR5_..._{도시}.xlsx` (36열) | 10 | #98(Athens), #101~#104, #106, #107, #109, #111, #112 | 표준 이름 그대로 |
| `TdocList_master_local_R5#N_....xlsx` (41열) | 8 | #91-e, #94-e, #95-e, #97, #98, #99, #100, #105 | `Tdoc` · `Doc-type` · `Decision` · `CRnbr` 같은 이름을 `COLUMN_NAME_MAP_41` 로 표준 이름에 맞춘다 |
| `tdocList_3GU_format_MMexport_{날짜}.xlsx` | 2 | #108, #110 | `COLUMN_NAME_MAP_3GU` 로 맞춘다 |

- 3GU 형식 파일은 이름에 회의 번호가 없다. 내보낸 날짜로 회의를 정하며(`2025-09-05` → #108, `2026-02-23` → #110), 이 대응은 `jsonld/meeting_id.py` 의 `_3GU_DATE_TO_MEETING` 에 적혀 있다.
- 열 이름 대응표(`COLUMN_NAME_MAP_41` · `COLUMN_NAME_MAP_3GU`)는 `01_company_normalization.py` · `02_reference_classes.py` · `03_tdoc_instances.py` 세 파일에 같은 내용으로 따로 들어 있다. 지금 세 벌은 내용이 같다.
- #98 만 목록이 두 벌이다(`TDoc_List_TSGR5_98_Athens.xlsx` · `TdocList_master_local_R5#98_1003.xlsx`). 파일은 이름 순서로 읽으므로 Athens 파일이 먼저 읽힌다.

같은 회의의 두 목록은 열 단위로 합친다. 한쪽만 비어 있으면 값이 있는 쪽을 쓰고, 한쪽이 `available` 이고 다른 쪽이 결정된 상태면 결정된 상태를 쓰고, 둘 다 실제 값인데 서로 다르면 먼저 읽힌 값을 남긴다. 지금 합친 내역은 빈 칸 채움 26,986칸(24개 열), `available` → 결정 2건(`R5-231172` · `R5-231173` 이 `reserved` 로), 서로 다른 값 1,214건이다. 서로 다른 값은 모두 master_local 쪽 값이 버려진 것이고, `Reservation date` 615건과 `TSG CR Pack` 513건이 대부분이다. 다른 회의끼리 TDoc 번호가 겹치는 경우는 없다. 합친 내역은 출력 폴더의 `duplicate_input_merge.txt` 에 남는다.

워크북은 첫 시트만 읽는다. 열이 10개보다 적은 파일은 TDoc 목록이 아닌 것으로 보고 건너뛰고 `skipped_non_tdoc_files.txt` 에 적는데, 지금 그런 파일은 없어서 이 파일도 만들어지지 않는다.

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | 회사 이름 정규화 → 참조 클래스 생성 → TDoc 인스턴스 생성 → JSON-LD 검증 | `jsonld/01_company_normalization.py` ~ `04_validation.py` | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Neo4j 적재, 그리고 CQ 25개를 Cypher 로 직접 실행해 검증 (LLM 없음) | `neo4j/01_load_kg.py`, `validation/01_validate_cq_cypher.py` | [step2_database.md](step2_database.md) |

자연어 질의 응답은 `scripts/capability/answer/answer_pipeline/` 이 맡는다.

## 원문 보완과 신원 검증

선택회의의 원문으로 확인한 CR 7건을 정본에 보완하여 TDoc 65,382건(Tdoc 8,750·CR 56,094·LS 538)을 유지한다. 7건의 원문 처분은 agreed 5건과 revised 2건이다. 표지와 보고서가 일치하는 기존 CR 신원 14건, 누락된 중간 수정본에 연결되는 기존 문서 4건의 직접 개정 계보도 원문에 정렬한다. `R5-180582 → R5-181570 → R5-181607`과 `R5-196130 → R5-197472 → R5-197473`은 각각 세 문서의 개별성을 보존하며, `R5-181607`의 실제 CR revision은 2다.

`common/tdoc_source_supplements.py`와 `common/tdoc_source_identity_corrections.py`는 원문 SHA·accepted Word block·CR 표지·보고서 전체 항목을 함께 검증한다. `03_tdoc_instances.py`와 독립 count predictor가 같은 선택회의 원문 기록을 적용하므로 재생성 및 입력 자료 기준 예상 건수가 일치한다. Company·Meeting·Spec·Release·WorkItem은 기존 정본 식별자로 해소하고, 예약일·연락처 등 행정 메타데이터는 원문에 명시된 범위로 유지한다. 예약일은 Spec Step 6 §9.1의 선택 속성이다.

실제 증분 정합화의 파일·노드·관계 preimage와 정확한 readback은 파일·노드·관계 대조 기록 (실행 후 생성·배포 제외: `logs/common/RAN5/verification/ontology-system-review/phase1_source_reconciliation.json`)에, 원문 판독과 재생성 검증은 검수 기록 (실행 후 생성·배포 제외: `logs/common/RAN5/verification/ontology-system-review/phase1_source_review.md`)에 연결된다. 증분 복구 도구는 `scripts/tsg/RAN/formal/common/reconcile_tdoc_source_supplements.py`이며, 기존 CR의 본문·CR Pack 등 다른 Phase의 속성과 관계를 함께 보존한다.

## 기존 엑셀 스냅샷의 특징

다음 특징과 기준선 표는 원문 7건 보완 전 스냅샷의 측정값을 보존한다. 현행 원문 기반 계수와 정합화 범위는 위 절과 연결된 변경 전 상태·적재 후 조회 기록을 따른다.

- **TDoc 번호**: `R5-` 뒤에 6자리(`R5-NNNNNN`)다.
- **질의 용어와 범위**: 시험 질의에는 "test case" · "test tolerance" · "Test Point" · "signalling" 같은 적합성 시험 용어를 쓴다. Phase-1 Spec 77개는 34 · 36 · 37 · 38 · 51 시리즈에 걸친다. 회의 결론의 클래스와 수치는 [Phase-2 README](../phase-2/README.md) 를 따른다.
- **bis 회의가 없다**: #86~#96 은 전자회의라 회의 번호(`meetingNumber`)에 `-e` 가 붙고(`RAN5#91-e`), `canonicalMeetingNumber` 는 그것을 뺀 값(`RAN5#91`)이다. 파일 이름에서 회의 id 를 뽑는 규칙은 `jsonld/meeting_id.py` 한 곳에만 있다. 적재기가 Tdoc 과 Meeting 을 `MATCH` 로 잇기 때문에, 규칙이 두 곳에서 다른 답을 내면 오류 없이 연결만 빠진다.
- **CR 비중이 매우 높다**: TDoc 65,375건 가운데 CR 클래스(유형이 CR · draftCR · pCR)가 56,087건(85.8%)이다. 유형별로는 CR 54,094 · pCR 1,959 · draftCR 34 다. CR 분류(`crCategory`)는 F 53,926건(99.7%)이 거의 전부이고, B 113 · A 60 · D 5 가 있다. CR 이 고치는 규격(`modifies`)은 38.523-1(8,344건, 14.9%) · 38.533(6,517) · 38.521-1(5,195) · 38.508-1(5,139) · 38.521-3(2,910) 순으로 많다.
- **여러 회사가 함께 낸 TDoc**: 이 엑셀 기준선의 JSON-LD 에서 `submittedBy` 에 회사가 둘 이상 들어 있는 TDoc 이 18,050건으로 전체의 27.6% 다.
- **Company의 최소 기고 수는 설정한다**: `01_company_normalization.py --min-company-tdocs`의 기본값은 10이며 소량 검증은 1을 쓸 수 있다. 당시 기본값 기준선에서는 정규화한 회사 430개 가운데 기고 10건 이상인 188개가 Company 가 되었다. 그보다 적게 기고한 회사를 가리키는 `submittedBy` 값 595개(id 250개)는 가리킬 노드가 없다. Source 칸의 역할 표기(`Moderator (…)` · `Rapporteur` 등)는 `submitter_roles.py` 가 떼어 내므로, 칸을 나눌 때 생기던 조각 id(`INC_` · `LTD` 등)는 남아 있지 않다. 검증 리포트는 이를 오류가 아닌 참고사항으로 세고, Neo4j 적재는 `MATCH` 로 회사를 찾으므로 이 값들은 `SUBMITTED_BY` 관계가 되지 않는다.
- **회사 이름 정규화에 LLM 을 쓰지 않는다**: `01_company_normalization.py` 는 괄호 안 쉼표 보호, 역할 표기(`Moderator (…)` 등) 분리, 대소문자 정리, 별칭 사전으로만 정규화한다(Spec Step 7 §9.2 의 4단계 「별칭 사전 적용」).
- **한 속성에 값이 여럿인 TDoc**: `revisedTo` 1건, `replyTo` 29건, `replyIn` 3건이다.
- **담당자(`hasContact`)가 없는 TDoc 이 4,856건이다**(CR 4,400 · Tdoc 413 · LS 43). Spec Step 6 §9.2 는 Tdoc 의 필수 관계로 `presentedAt` 하나만 두므로 위반이 아니다. `04_validation.py` 도 `hasContact` 를 필수로 보지 않는다.
- **올린 날짜(`uploadedDate`)가 없는 TDoc 이 18,455건이다**: 41열 파일 7개 회의(#91-e · #94-e · #95-e · #97 · #99 · #100 · #105)와 3GU 형식 2개 회의(#108 · #110)는 TDoc 전부에 이 값이 없고(16,730건), 나머지 1,725건은 여러 회의에 흩어져 있다. 41열 파일은 올린 날짜 대신 올렸는지 여부(`Available`)만 적는다.
- **For 열이 빈 TDoc 이 787건이다**: 값이 있는 TDoc 은 모두 Spec Step 6 §8.3 의 8가지 값 가운데 하나다.
- **열 이름과 값이 어긋나면 멈춘다**: TDoc List 를 열 이름으로 읽기 때문에, 본문에 열이 하나 더 끼어 값이 한 칸씩 밀려도 오류가 나지 않는다. 그래서 `02_reference_classes.py` 와 `03_tdoc_instances.py` 는 날짜 열(`Reservation date` · `Uploaded`)에 날짜가 아닌 값이, 참조 열(`Is revision of` · `Revised to` · `Reply to` · `Reply in` · `Original LS`)에 날짜가 들어 있으면 멈춘다(`tdoc_list_binding.py`). 지금 RAN5 에는 본문에 열이 더 낀 파일이 선언돼 있지 않다.
- **주의 (날짜 칸의 글 꼴)**: 날짜 칸은 회의마다 목록 파일을 내보낸 곳의 지역 설정을 따라 글로 적혀 있기도 하다. 12시간 꼴(`9/28/2025 11:21:22 PM`)은 월이 먼저이고 24시간 빗금 꼴(`19/07/2024 09:44:47`)은 일이 먼저이므로, `03_tdoc_instances.py` 의 `safe_datetime` 이 두 꼴을 각각의 순서로 읽어 ISO 로 바꾼다. 날짜 없이 시각만 든 칸(`00:00:00`, 엑셀 값 0)은 날짜가 없으므로 값을 두지 않는다. 글을 그대로 두면 ISO 값과 섞여 날짜 비교와 정렬이 틀린다.
- **Neo4j**: 컨테이너 `neo4j-tdoc-ran5`, 포트 7478(HTTP) / 7691(Bolt)

## 엑셀 기준선 수치

다음 표는 원문 보완 전 JSON-LD 및 당시 Neo4j 측정값을 보존한 기준선이다. 현행 TDoc 계수는 위 원문 보완 절을 따른다.

| 항목 | 값 |
|------|-----|
| TDoc List 파일 | 38개 (회의 37개) |
| JSON-LD TDoc | 65,375건 = Tdoc 8,750 + CR 56,087 + LS 538 |
| JSON-LD 참조 클래스 | Meeting 37 · Release 13 · Company 188 · Contact 327 · WorkItem 407 · AgendaItem 9,246 · Spec 77 · WorkingGroup 152 |
| JSON-LD 검증 | 인스턴스 수 · 필수 속성 · 내부 참조 PASS, Enum 값 WARN(`releaseName` 의 `Rel-20` · `Rel-21`). 판정 범위는 아래 「검증 범위와 해석」 |
| CQ Cypher 검증 | 25/25 PASS (`cq_cypher_results.json`. 결과 파일에 데이터셋 해시가 없어 지금 데이터셋으로 돌린 결과인지는 파일 시각으로만 알 수 있다. 결과 파일이 데이터셋보다 나중에 만들어졌다) |
| Neo4j 노드 · 관계 | 247,121 · 1,488,988 |
| Neo4j TDoc | `:Tdoc` 65,375 · `:CR` 59,672 · `:LS` 538 · `:Meeting` 37 · `:Company` 188 |
| Neo4j 주요 관계 | `SUBMITTED_BY` 87,869 · `RELATED_TO` 76,128 · `PRESENTED_AT` 65,375 · `BELONGS_TO` 63,396 · `TARGET_RELEASE` 61,224 · `HAS_CONTACT` 60,519 · `MODIFIES` 59,672 · `IS_REVISION_OF` 18,359 · `REVISED_TO` 18,359 · `REPLY_TO` 69 · `REPLY_IN` 69 · `ORIGINAL_LS` 0 |

참고:

- `:CR` 59,672 는 JSON-LD 의 CR 56,087 에, Phase-4 만 만든 CR 노드 3,585개(`_createdBy='phase-4-backfill'`, `:Tdoc` 라벨이 없다)를 더한 값이다.
- `:Company` 188 · WorkItem 407 · WorkingGroup 152 는 JSON-LD 의 수와 같다.
- `MODIFIES` 59,672 는 `:CR` 노드마다 하나씩이다(JSON-LD 의 CR 56,087 + `phase-4-backfill` 3,585).
- Spec 노드 169 는 릴리스 구분 없는 Spec(`specRelease` 없음) 93 과 release 키 변형 76 이고, 릴리스 구분 없는 노드 93 은 JSON-LD 의 77 에 Phase-4 가 동적으로 더한 Spec 16(`_dynamic`)을 더한 값이다. AgendaItem 9,248 은 9,246 에 Phase-2 가 보탠 2개(#94 의 6.6.8.2 · 5.3.40.1)를 더한 값이다. `TARGET_RELEASE` 61,224 가운데 3개는 Phase-5 의 TR 에서 나온 관계다.
- `IS_REVISION_OF` 와 `REVISED_TO`, `REPLY_TO` 와 `REPLY_IN` 의 수가 같은 것은 적재기(`01_load_kg.py` 의 4.16 단계)가 한쪽만 있는 관계에 반대 방향 관계를 채워 넣기 때문이다.
- `ORIGINAL_LS` 가 0 인 것은 `originalLS` 값 279개가 모두 다른 WG 문서(211개)나 3GPP 밖 문서(68개)를 가리키기 때문이다. Spec Step 7 §8.2 대로 이런 문서는 TDoc 노드를 만들지 않는다.
- Neo4j 의 노드 수는 Phase-1 만의 값이 아니다. Phase-2~11 적재와 Phase-10/11 의 증분 적재가 같은 DB 에 쌓인다.

## 검증 범위와 해석

- **없는 대상을 가리키는 참조를 세지 않는다**: 검증기는 `tdoc:R` · `tdoc:S` · `tdoc:C` 로 시작하는 참조를 다른 회의나 WG 의 문서로 보고 통과시킨다. 그래서 `R5-` 로 시작하지만 JSON-LD 에 없는 TDoc 을 가리키는 `replyTo` 값 12개도 오류로 세지 않는다. 이 가운데 8개는 번호가 온전하고(서로 다른 번호 7개, `R5-172980` 등), 3개는 RAN5 번호와 3GPP 밖 문서 번호가 한 값으로 붙어 있고, 1개는 번호 뒤에 제목이 붙어 있다(`R5-193685 LS on New GSMA PRD ...`). `isRevisionOf` · `revisedTo` 에도 TSG 문서(`RP-221300` · `RP-230602`)를 가리키는 값이 하나씩 있다. Spec Step 7 §8.1 대로 이런 값은 Neo4j 관계가 되지 않는다.
- **한 칸에 번호가 둘 적힌 `Reply to`**: `R5-192831 / R4-1902819` · `C1-172873/S4-170708` · `R1-1907993 (R2-1908160)` 처럼 칸이 TDoc 번호와 구분 부호로만 이루어지면 `03_tdoc_instances.py` 가 번호마다 참조 하나로 나눈다. 그래서 `replyTo` 가 있는 TDoc 126건의 참조는 155개이고, 그 가운데 67개가 RAN5 문서로 이어진다. 문서 제목처럼 글이 섞인 값(`R5-193685 LS on New GSMA PRD ...` 등)은 제목 속 번호가 답변 대상인지 알 수 없어 칸 전체를 하나의 id 로 둔다. 3GPP 밖 문서 번호가 섞인 값(`R5-184116 / CAG-18-335` 등)도 나누지 않는다.
- **참조 클래스 보고와 신원 검증**: 검증 리포트 1절의 Meeting · Release · Company 등 8개 클래스는 예상값 0과 「(실측: N)」으로 수를 보고한다. 현행 `04_validation.py`는 Tdoc · CR · LS 기대수를 `phase1_count_contract`로 읽고, 별도로 `verify_jsonld_identities`를 호출해 원본 자료의 식별 정보와 출력을 대조한다.
- **Release 목록이 Spec 안에서 서로 다르다**: 데이터에는 `Rel-20`(TDoc 23건)과 `Rel-21`(TDoc 1건, `R5-264018`)이 있다. Spec Step 6 §8.6 은 Rel-8~19 만 적었고, 부록 A 의 P1-V09 는 데이터대로 Rel-21 까지 적었다. `04_validation.py` 는 §8.6 을 따르므로 두 값이 Enum WARN 이 된다. 당시 WARN은 `KNOWN_WARN_AXES`에 선언돼 있었다. 현행 종료 판정은 [Step-1의 WARN 선언 대조](step1_ontology.md#검증-stage-d)를 따른다.
- **검증 리포트 5절 제목이 결과와 맞지 않는다**: 제목은 「일부 검증 실패」인데, 표에서 PASS 가 아닌 항목은 Enum 값 WARN 하나뿐이다.
- **CQ PASS의 범위**: `01_validate_cq_cypher.py`는 최소 행 수(기본 1)와 공통 `cq_anchor_guard`의 질의 계약을 함께 확인한다. 선언한 `nonnull_columns`는 모든 반환 행에서 해당 열이 있고 값이 null이 아닌지, `nonzero_columns`는 해당 열의 값이 결과 전체에서 모두 0인지 확인한다. 질문의 의미와 원문 정합성은 반환값·집계 모집단을 대조해 판단한다. 당시 CQ6-3(「CR 비율은?」)의 CR 59,672에는 `:Tdoc`가 아닌 Phase-4 CR 3,585개가 포함돼 분자와 분모의 모집단을 함께 해석해야 한다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN5/phase-1/
├── README.md                                    # 이 문서
├── step1_ontology.md                            # Step-1 상세
├── step2_database.md                            # Step-2 상세 (CQ 검증 포함)
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Spec

scripts/tsg/RAN/formal/RAN5/phase-1/
├── jsonld/                                      # JSON-LD 생성
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # 파일 이름에서 회의 id 를 뽑는다 (02 · 03 공용)
│   ├── submitter_roles.py                       # Source 칸의 역할 표기를 떼어 낸다 (01 · 03 공용)
│   └── tdoc_list_binding.py                     # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다 (01 · 02 · 03 공용)
├── neo4j/                                       # Neo4j 적재
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/intermediate/tsg/RAN/formal/RAN5/phase-1/
├── company_raw.json                             # Source 열에서 뽑은 회사 이름과 기고 수
├── company_aliases.json                         # 정규화한 회사 430개
└── company_aliases_significant.json             # 그중 기고 10건 이상인 188개

ontology/output/tsg/RAN/formal/instances/phase-1/RAN5/   # JSON-LD 9개 + 처리 기록 1개, 약 58.9 MiB
logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json     # CQ 데이터셋 (25개)
logs/tsg/RAN/formal/RAN5/phase-1/cq_cypher_results.json   # CQ Cypher 검증 결과
logs/tsg/RAN/formal/RAN5/phase-1/VALIDATION_REPORT.md     # JSON-LD 검증 리포트
```

출력 폴더의 처리 기록 `duplicate_input_merge.txt` 는 `03_tdoc_instances.py` 가 실행할 때마다 다시 쓴다.

`logs/tsg/RAN/formal/RAN5/phase-1/` 의 `cq_test_dataset.dq_candidates.json` 과 `cq_test_dataset.dq_tier4_candidates.json` 은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-1

# Step-1: JSON-LD 생성과 검증
python3 jsonld/01_company_normalization.py
python3 jsonld/02_reference_classes.py
python3 jsonld/03_tdoc_instances.py
python3 jsonld/04_validation.py

# Step-2: Neo4j 기동과 적재
docker compose --env-file ../../../../../../.env -f neo4j/docker-compose.yml up -d   # 비밀번호는 저장소 루트 .env 에서 읽는다
python3 neo4j/01_load_kg.py

# Step-2: CQ 검증 (Neo4j 7691 이 떠 있어야 한다)
python3 validation/01_validate_cq_cypher.py
```

## 관련 문서

- [Step-1: 온톨로지 구축](step1_ontology.md)
- [Step-2: Database 구축과 CQ 검증](step2_database.md)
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
