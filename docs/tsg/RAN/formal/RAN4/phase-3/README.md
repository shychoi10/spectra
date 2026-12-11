# RAN4 Phase-3: TS Structure Ontology

본문의 입력·파싱·DB·CQ 수치와 재실행 언급은 저장된 전환·검증 기록이다. 현행 재실행은 아래 실행 순서와 각 Step 문서를 따르고, 실행별 입력 범위와 결과를 함께 기록한다.

## 개요

RAN4 TS(38.1xx)에서 절(Section) 계층, 표(TSTable) · 그림(TSFigure) 정보, 절 사이 교차 참조와 다른 Spec 참조를 뽑아 Knowledge Graph 에 더한다. Phase-1 의 Spec 노드에 절을 이어 붙여, CR 이 바꾸는 Spec 과 그 Spec 의 절을 함께 따라갈 수 있게 한다.

RAN4 TS 는 RF · RRM 요구사항과 시험 조건을 표로 적는 문서가 대부분이라 표가 많고, 38.133 처럼 한 release 가 Word 파일 여러 개(최대 21개)로 나뉜 TS 가 있다. 중간 JSON-LD 를 만들지 않는다. 파서가 만든 JSON 을 Neo4j 에 바로 적재한다.

## 목표

- **데이터**: RAN4 TS 28개 — 38.101-1 ~ 38.101-5, 38.104, 38.106, 38.108, 38.113, 38.114, 38.115-1, 38.115-2, 38.124, 38.133, 38.141-1, 38.141-2, 38.151, 38.161, 38.171, 38.174, 38.175, 38.176-1, 38.176-2, 38.181, 38.191, 38.194, 38.195, 38.307
- **핵심 기능**: 절 계층 탐색, 교차 참조 분석, CR ↔ TS 연결
- **검증 질문(CQ)**: 49개 (41개 + Step 8 Entity Layer 용 8개, `logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| TS 본문 (Word), release 별 | `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/Rel-{NN}/` 및 대응 `derived/{spec}/Rel-{NN}/` | 저장된 기준은 스펙 28개, (spec, release) 106쌍 |

TS 마다 갖고 있는 release 는 다음과 같다(release 별 스펙 수: Rel-15 12 · Rel-16 16 · Rel-17 25 · Rel-18 25 · Rel-19 28).

| release | 스펙 |
|------|------|
| Rel-15 ~ Rel-19 | 38.101-1 ~ 38.101-4, 38.104, 38.113, 38.124, 38.133, 38.141-1, 38.141-2, 38.171, 38.307 (12개) |
| Rel-16 ~ Rel-19 | 38.174, 38.175, 38.176-1, 38.176-2 (4개) |
| Rel-17 ~ Rel-19 | 38.101-5, 38.106, 38.108, 38.114, 38.115-1, 38.115-2, 38.151, 38.161, 38.181 (9개) |
| Rel-19 만 | 38.191, 38.194, 38.195 (3개) |

같은 `source/` 아래에 참고용 스펙 폴더 76개(25.xxx · 34.124 · 36.xxx · 37.xxx)도 있다. 이 폴더들에는 release 폴더만 있고 본문 문서가 없어 파서가 (spec, release) 371쌍을 건너뛴다(`parse_summary_release.json` 의 `skipped_spec_releases`).

38.173 은 대상에서 빠진다. `source/38.173/` 에는 release 폴더가 없고 `R4-1900391 TR38.173 n48 Skeleton .doc` 와 `38173-001.zip` 만 있다. 파일 이름대로 TR 38.173 의 초안 틀(skeleton)이다(`excluded_specs`).

파서는 `source/{spec}/Rel-{NN}/`을 기준으로 대응 `derived/{spec}/Rel-{NN}/`의 변환 DOCX도 함께 고른다. 같은 이름의 DOCX가 양쪽에 있으면 source 배포본을 우선하며, 스펙 폴더 바로 아래에 놓인 파일은 읽지 않는다(`source/38.195/` 바로 아래의 `RP-260419` v1.0.0 초안 파일들도 읽지 않는다). `ontology/input/tsg/RAN/formal/TS/RAN4/` 은 Phase-11 TS-0 이 새 판을 내려받아 두는 자리이고, Phase-3 파서도 Phase-7 도 읽지 않는다. 지금 이 자리의 29개 폴더(Word 파일 65개) 가운데 21개는 수집 원본의 최신 release 보다 옛 판이다. 20개(38.101-1 · 38.101-2 · 38.101-3 · 38.101-4 · 38.101-5 · 38.104 · 38.106 · 38.108 · 38.113 · 38.115-1 · 38.115-2 · 38.141-1 · 38.141-2 · 38.151 · 38.161 · 38.176-2 · 38.181 · 38.191 · 38.194 · 38.307)는 파일 이름의 버전 코드가 원본보다 낮고, 38.195 는 v1.0.0 초안만 있어 원본 `Rel-19/` 의 19.0.0 보다 앞선 판이다. 38.173 은 초안 틀만 있어 비교할 판이 없다.

## release-aware 전환

**배경**: 예전 코퍼스는 TS 마다 **최신 버전 하나만** 갖고 있어서, "Rel-15 기준" 질문에도 최신 내용이 섞인 답이 나왔다(데이터 쪽 결함). release-aware 설계는 TS 마다 **release 별 마지막 버전**(Rel-15/16/17/18/19)을 모두 갖는다. 아래 단계는 모두 끝났다.

| 구분 | 내용 |
|------|------|
| **Stage 4 (파서 · 검증, 기존 데이터는 그대로 둠)** | 완료. `parse_ts_docx.py` 를 release 별로 처리하도록 바꾸었다. JSON-LD 단계가 없으므로 release 무결성은 `validate_release_integrity.py` 가 파서 JSON 을 직접 읽어 검사한다(R1 ~ R6). 이 문서를 쓰면서 지금 파서 JSON 에 다시 돌린 결과 모든 항목이 PASS 였다 |
| **지금 파싱 결과** | (spec, release) **106쌍**, Section 77,895 · TSTable 45,389 · TSFigure 3,042 · 본문이 없는 절(void) 2,077 · 절 교차 참조(refsSection) 61,629 · 다른 Spec 참조(refsSpec) 8,864 · 파싱 경고 1,566 (`ontology/output/tsg/RAN/formal/parsed_ts/RAN4/parse_summary_release.json`) |
| **38.173 제외** | 위 「입력 데이터」 대로 release 폴더가 없어 빠졌다. 그래서 대상 폴더는 29개지만 데이터가 있는 스펙은 28개다 |
| **새 ID 형식** | `sectionId = {specNumber}-{release}-{sectionNumber}` (예: `38.133-Rel-18-9.2.1`, 번호에 하이픈이 있는 스펙은 `38.101-1-Rel-15-6.2.4`). tableId · figureId 도 같은 꼴이다. Spec 노드는 (specNumber, release) 쌍마다 하나씩 만들고 `specInRelease` · `specRelease` 속성을 붙인다 |
| **Stage 5 (Neo4j 재적재, 기존 데이터를 지우고 다시 씀)** | 완료. 재적재 전 상태는 저장소 밖의 `ran4-neo4j-PRE-release-aware-2026-06-10.tar.gz` 로 보관했다. 지금 Neo4j 의 수는 아래 표에 있다 |
| **Stage 5 (Qdrant VDB, 이전 전환 실행 관측)** | 완료. 전체를 다시 임베딩하지 않고 필요한 청크만 더했다(재임베딩 체크리스트 0번 「선별 재임베딩 먼저」, `docs/common/process/spectra_operations_rulebook.md` §3.6). `ran4_ts_sections` 의 최신 버전 포인트 **16,615개**는 다시 임베딩하지 않고 `isLatest=true` 와, 본문이 같은 release 목록 `specReleases` 를 payload 에 붙였다(목록을 갱신한 절 묶음 15,925개). 최신 버전과 본문이 다른 과거 release 본문은 **11,535 포인트**를 새로 임베딩했다(`isLatest=false`, `releaseAware=true`). 합계 28,150 포인트이고, 당시 Qdrant 에서 센 값과 같았다 |

지금 Neo4j(7690)에서 센 값:

| 항목 | 값 |
|------|-----|
| Section | 77,895 (모두 release 키, 예전 형식 0) |
| TSTable / TSFigure | 45,389 / 3,042 (모두 절에 붙음) |
| Spec 노드 | release 와 무관한 Spec 373 + release 별 Spec 124 (TS 106 + Phase-5 가 만든 TR 18) |
| `IN_RELEASE_OF` | 124 |
| `BELONGS_TO_SPEC` | 77,895 |
| `HAS_SECTION` (level-1) / `HAS_SUB_SECTION` · `PARENT_SECTION` | 1,740 / 76,155 |
| `CONTAINS_TABLE` · `TABLE_IN_SECTION` | 45,389 |
| `CONTAINS_FIGURE` · `FIGURE_IN_SECTION` | 3,042 |
| `REFERENCES_SECTION` · `REFERENCED_BY_SECTION` | 61,629 (같은 TS 안 52,611 · 다른 TS 로 9,018 · 다른 release 의 절로 가는 참조 0) |
| `REFERENCES_SPEC` | 8,864 (모두 release 와 무관한 Spec 노드로) |

Section 의 ID 집합 · 절 제목 · 표가 붙은 절은 지금 파싱 결과와 모두 같다. Section 으로 들어오는 관계에는 이 밖에 CR 의 `MODIFIES_SECTION` 37,857 · entity 의 `definedInSection` 396 · Email Layer 의 `ANCHORS` 10,099 · Feature 의 `HAS_COMPONENT_SECTION` 1 이 있다.

Neo4j 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)는 Section 을 지우기 전에 CR · TR · entity · Feature 에서 Section 으로 가는 관계(`MODIFIES_SECTION` · `MODIFIED_BY_CR` · `IMPACTS_SECTION` · `SECTION_IMPACTED_BY` · `HAS_COMPONENT_SECTION` · `definedInSection`)를 메모리에 기록했다가 새 Section 에 다시 잇는다. 게이트 7개는 release 와 무관한 Spec 노드의 관계 수 유지 · 예전 형식 Section 0 · release 키 Section 존재 · IN_RELEASE_OF 존재 · 다른 Spec 참조가 모두 release 와 무관한 Spec 노드로 이어짐 · 끊긴 관계 0 · 다시 이은 관계 수가 해석한 수와 같음 이다. 지우기 직전 기록한 관계를 `capture.pending.json` 에도 적고, 게이트가 모두 통과하면 지운다. 삭제 뒤에 실행이 끊기면 이 파일이 남고, 다음 실행이 그 관계를 함께 다시 잇는다. 스크립트가 남기는 기록(`capture.json` · `coverage_summary.json`)은 지금 `logs/common/RAN4/release-aware-migration/` 에 없다.

Qdrant 쪽 작업에 쓰는 스크립트와 리포트:

- 절을 release 별로 묶는 스크립트: `scripts/tsg/RAN/formal/RAN4/phase-7/ts-parser/05_parse_release_sections.py`. (spec, 절 번호)마다 release 사이의 본문 해시를 비교해, 최신 버전과 본문이 다른 묶음만 새 임베딩 대상으로 고른다. 결과는 `vectordb/parsed/ts/RAN4/release-aware/release_groups.json` 이다
- 적재 스크립트: `scripts/tsg/RAN/formal/RAN4/phase-7/qdrant/02_load_release_points.py`. 적재 전에 컬렉션 snapshot 을 뜬다(`--skip-snapshot` 으로 건너뛸 수 있다). point id 를 chunkId 의 해시로 만들기 때문에 chunkId 가 같은 청크는 하나로 덮어쓴다
- 이전 전환 실행 기록: 당시 4개 게이트가 통과했고 계획 청크 11,538개 · 적재 포인트 11,535개였다. 위 Stage 5의 16,615 + 11,535 = 28,150도 당시 관측이다
- 저장된 적재 검증 기록: vdb_report.json (실행 후 생성·배포 제외: `logs/common/RAN4/release-aware-migration/vdb_report.json`)은 최신층 17,481 · releaseAware 11,111 · 합계 28,592포인트와 계획 청크/고유 포인트 11,111/11,111을 기록한다. 최신층 수 유지 · 합계 일치 · 임베딩 실패 0 · 계획·처리·실패 청크 수의 일치 · releaseAware와 계획의 고유 포인트 수 일치의 5개 게이트가 모두 True다. 이 대조는 저장 파일을 대상으로 하며 DB를 다시 실행하거나 현재 DB 상태를 측정한 결과가 아니다
- 답변 파이프라인의 기본 검색은 예전처럼 최신 버전만 본다(`releaseAware=true` 포인트를 빼는 필터). 특정 release 를 묻는 질의는 `specReleases` 에 그 release 가 들어 있는 포인트를 찾는다(`scripts/capability/answer/answer_pipeline/catalog_helpers.py`)

참고:

- 파싱 경고 1,566건의 내용은 본문 스타일로 적힌 절 제목을 절로 인식한 기록 1,182 · 중복 표 ID 를 접미사로 가른 기록 257 · 중복 절 ID 101 · 중복 그림 ID 14 · 절 번호 복구 9 · 부록 제목을 다음 문단에서 가져온 기록 3 이다. 첫 번째 기록은 지금 작업 트리의 파서에 새로 들어간 처리(문서 순서로 다음 번호임이 확인될 때만 절로 인식함)가 남긴다. 그래서 예전 문서의 경고 수(382)와 크게 다르다.
- 중복 절 ID 가 나오면 지금 파서는 뒤따르는 본문을 이미 있는 같은 번호의 절에 붙인다. 예전 기록에는 이때 뒤 본문을 버렸다고 적혀 있다.
- 이전 파서 재실행 관측에서 `release_groups.json` 의 임베딩 대상은 11,534개(chunkId 기준 11,531개)로 당시 적재본과 달랐다. 같은 chunkId를 두 번 가진 청크 3개는 38.133 Rel-17 부록 절(`A.7.3.2.2.2.2.2` · `A.7.6.1.2.2` · `A.7.6.3.3.3`)이었다. 이 기록은 위 저장된 적재 검증 기록의 계획 수와 구분한다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | TS 원문 파싱(분할 파일 병합, 뒤 파일의 표지 건너뜀) → 파서 JSON 의 release 무결성 검사 | [step1_ts_parsing.md](step1_ts_parsing.md) |
| Step-2 | 파서 JSON 을 바로 읽어 release 별 Spec 노드를 만들어 Phase-1 의 Spec 노드에 잇고, Section · TSTable · TSFigure 노드와 계층 · 교차 참조 관계를 적재 | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 49개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |
| Step-8 | Entity Layer 적재 (아래 「Entity Layer」 절) | — |

TS 마다 최신 버전만 있던 때의 수치(Word 파일 60 · Section 22,374 · TSTable 13,190 · TSFigure 854 · void 544 · refsSection 10,436 · refsSpec 1,737 · 경고 118)는 Step 문서에 기록으로 남아 있다. 지금 그래프는 위 release-aware 구조다.

## CQ 검증 결과

| 항목 | 값 |
|------|-----|
| CQ 수 | 49 — TS 구조 탐색 16 · TS 사이 참조 8 · CR 연결 8 · Resolution 연결 4 · 통합 분석 5 · Step 8 의 8 |
| 결과 | 49/49 PASS (`logs/tsg/RAN/formal/RAN4/phase-3/cq_cypher_results.json`) |

현행 검증기(`validation/01_validate_cq_cypher.py`)는 CQ별 최소 행 수(기본 1)와 `guard_defects`를 함께 검사한다. guard는 식별자·스키마·규격 신원과 CQ에 선언된 `nonzero_columns`·`nonnull_columns` 조건을 확인한다. 아래 저장된 Step 8 CQ에는 값 비교 조건이 선언되지 않아, 집계값 0도 행 수 기준을 충족했다. Step 8 CQ 가운데 세 개가 그렇다.

- P3-S8-CQ03 (Feature → RRCParameter · CapabilityItem · Procedure 관계): Feature 22개마다 한 행씩 22행을 돌려주지만, 관계 수가 모두 0 이다(관계 수 내림차순으로 정렬한 첫 행이 0 이고, RAN4 그래프에 세 클래스의 노드가 없다).
- P3-S8-CQ06 (RRC IE 6개 `CodebookConfig-r16` · `LTM-Config-r18` · `BeamFailureRecoveryConfig` · `TCI-State` · `TCI-UL-State-r17` · `RadioLinkMonitoringConfig`): IE 마다 한 행씩 6행을 돌려주지만, RAN4 그래프에 RRCParameter 노드가 없으므로 모두 `found=false` 다.
- P3-S8-CQ07 (LTM capability 28개): 한 행을 돌려주고 `ltm_cap_count` 가 0 이다.

데이터셋에는 이 세 CQ 마다 RAN4 에는 그 클래스가 없는 것이 설계라는 선언(`absent_by_design`)과 근거(RAN4 TS 본문은 성능 · 시험 요구라 IE · capability · protocol procedure 가 없다, Spec §2)가 적혀 있다. 값이 0 인 것이 기대한 결과이지만, 이 세 CQ에는 해당 값의 자동 비교 조건이 선언되지 않았다. Step 8 CQ 는 다섯 RAN 의 Phase-3 데이터셋에 같은 Cypher 로 들어 있다.

## RAN4 데이터의 특징

| 항목 | 내용 |
|------|------|
| TS 수 | 28 (38.1xx), (spec, release) 106쌍 |
| 분할 파일 | 한 release 가 Word 파일 여러 개로 나뉜 TS 가 있다. 38.133 은 Rel-18 · Rel-19 가 21개, Rel-17 이 16개이고, 38.101-1 은 Rel-18 · Rel-19 가 7개, 38.101-3 · 38.101-4 는 3개다. 파서가 파일을 차례로 이어 붙이고 뒤 파일의 표지는 건너뛴다 |
| 가장 큰 TS | 38.133. 다섯 release 를 합해 Section 33,606 (전체의 43%), Rel-19 하나만 Section 11,108 · TSTable 7,130 이다 |
| 표 | 많다. Section 77,895 에 TSTable 45,389 이다 |
| 제목 깊이 | level 1 ~ 8. level 7 · 8 인 절 2,641개 가운데 2,097개가 38.133 의 부록(Annex A) 절이다 |
| 비표준 제목 스타일 | 38.101-5 · 38.133 · 38.195 는 `Header 5/6/7` 같은 비표준 스타일로 절 제목을 적어 파서가 따로 처리한다. 절 제목을 본문 스타일로 적은 문단도 있어, 문서 순서로 다음 번호임이 확인되면 절로 인식한다(위 경고 1,182건) |
| 다른 Spec 참조 | 절 번호 없이 TS 번호만 적은 참조를 `referencesSpec` 으로 남긴다(파서 JSON 에는 TS 번호만 있다). 무결성 검사(R6)에서는 8,864개 모두 같은 release 의 대상 TS 가 코퍼스에 있었다. Neo4j 적재 때는 release 를 따지지 않고 release 와 무관한 Spec 노드에 `REFERENCES_SPEC` 으로 잇는다 |

## 검증 결과 해석

| 항목 | 내용 |
|------|------|
| entity 재적재 때 절 연결 | 아래 절에서 release 해소·관계 교체 규칙과 기존 적재 결과를 설명한다. |
| PerformanceRequirement 이름 | 예전 추출기가 낸 item 단위 PerformanceRequirement 20,449개 가운데 19,697개가 이중 연결(DC) 밴드 조합 이름이었다(38.101-3 의 EN-DC 조합 `DC_1A_n1A` 꼴 19,276 · 38.101-1 의 NR-DC 조합 `DC_n1A-n3A` 꼴 421). 요구사항 변수 이름(38.133 의 `TSMTC_intra` · `T_GNSS` 등)을 찾는 정규식 `PERF_REQ_VAR_RE`(`entity_loader_common.py`)의 `D_?[A-Z]...` 부분이 밴드 조합 이름에도 맞기 때문이다. 38.133 에서 뽑은 671개에도 `DL-PRS-RxHoppingTotalBandwidth-r18` 같은 RRC IE 이름이 14개 섞여 있다. 추출 코드는 이제 이름 모양에 더해 본문이 그 기호에 값이나 한계를 주는 자리(`= …`, `within …`, `is defined in …` 등)에서만 기호를 받는다. 지금 `ran4_ts_sections` 로 다시 뽑으면 189개(38.133 184 · 38.101-4 4 · 38.101-3 1)이고 밴드 조합 이름과 RRC IE 이름은 없다. 그래프도 이 189개로 다시 적재했다 |
| Step 8 CQ 의 PASS | 위 「CQ 검증 결과」 대로, P3-S8-CQ03 · CQ06 · CQ07 은 저장된 실행에서 집계값 0인 행도 PASS로 기록됐다 |

### Entity 재적재의 절 해소와 관계 교체

다음 수치는 기존 재적재 검증의 기록이다. 여기서 추출·적재 결과는 해당 실행을 가리키며, 이번 문서 정리에서는 DB를 재실행하지 않았다.

entity 적재 공통 코드(`scripts/common/ontology/entity_loader_common.py`)는 Qdrant payload 의 release 없는 `sectionId`를 `SectionResolver` 로 Neo4j 의 release 키 Section ID 로 바꾼 뒤 `definedInSection` 을 잇는다. 그 절 번호를 가진 가장 높은 release 의 Section 을 고르며, 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)가 release 를 정하지 않을 때 쓰는 규칙과 같다. 적재 보고서의 `links.definedInSection` 에 보낸 행 수(`requested`) · 실제로 이어진 수(`linked`) · 풀지 못한 수(`unresolved`)가 남는다. 청크의 release 가 아니라 가장 높은 release 의 절에 잇는 것이 한계다.

지금 추출기로 낸 ConformanceTest 207 키와 PerformanceRequirement 189 키는 모두 풀려 절에 이어졌다(적재 보고서 `linked` 207 · 189, `unresolved` 0). 적재가 끝나면 이번 실행이 건드리지 않은 같은 라벨의 item 노드를 지우므로, 지금 추출기가 내지 않는 예전 노드(PerformanceRequirement 20,279 · ConformanceTest 1,126)는 다시 적재할 때 지워졌다(보고서 `pruned`).

같은 이름이 여러 절에 나올 때 대표 절을 고르는 추출기(CapabilityItem · PerformanceRequirement)는 Qdrant가 검색 결과를 반환하는 순서가 아니라 문서 순서(`document_order`)로 고른다. 적재할 때는 그 라벨 item 노드의 기존 `definedInSection` 간선을 모두 지운 뒤 다시 잇고, 지우기 · 적재 · 낡은 노드 정리를 한 트랜잭션으로 묶는다. 지운 간선 수는 `links.definedInSection` 의 `edges_replaced` 에 남는다. 그래서 다시 적재한 뒤 옛 절에 남는 낡은 간선은 0개다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN4/phase-3/
├── README.md                                    # 이 문서
├── step1_ts_parsing.md                          # Step-1 상세
├── step2_neo4j_loading.md                       # Step-2 상세
└── step3_validation.md                          # Step-3 상세

scripts/tsg/RAN/formal/RAN4/phase-3/
├── ts-parser/
│   ├── parse_ts_docx.py                         # TS 원문 파싱 (release 별)
│   └── validate_release_integrity.py            # 파서 JSON 의 release 무결성 검사 (R1~R6)
├── neo4j/
│   ├── 01_load_ts_structure.py                  # Neo4j 적재 (파서 JSON 을 바로 읽음)
│   └── migrate_to_release_aware.py              # release-aware 재적재 (Stage 5)
├── entity-loader/                               # Step 8 Entity Layer 적재
│   ├── 01_load_rrc_parameters.py
│   ├── 02_load_capability_items.py
│   ├── 03_load_procedures.py
│   ├── 04_load_performance_requirements.py
│   ├── 05_load_conformance_tests.py
│   ├── 06_load_features.py
│   └── 99_run_all.py                            # 01~06 을 차례로 실행
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_ts/RAN4/
├── ts_{spec}_Rel-{NN}.json                      # (spec, release) 106쌍
└── parse_summary_release.json

logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.json    # CQ 데이터셋 (49개)
logs/tsg/RAN/formal/RAN4/phase-3/cq_cypher_results.json  # CQ Cypher 검증 결과
logs/common/RAN4/release-aware-migration/vdb_report.json # Qdrant release-aware 적재 리포트
```

`ontology/output/tsg/RAN/formal/instances/phase-3/` 에는 RAN4 폴더가 없다(JSON-LD 를 만들지 않으므로).

`logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.dq_candidates.json` 은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/generate_candidates.py` 가 만든다. 후보는 Section 총수가 기준값 76,704 의 ±5%(72,868 ~ 80,539) 안에 있는가 하나이고, 지금 Section 77,895 는 이 범위 안이다. 데이터셋에 합치지 않은 후보이며, 메타데이터가 가리키는 `logs/cross-phase/...` 경로는 지금 없다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-3

# Step-1: 파싱 → release 무결성 검사
python3 ts-parser/parse_ts_docx.py
python3 ts-parser/validate_release_integrity.py

# Step-2: Neo4j 적재 (RAN4 Neo4j 7690 이 떠 있어야 한다. --dry-run 은 쓰지 않고 바뀔 수만 센다)
python3 neo4j/01_load_ts_structure.py

# Phase-7 Qdrant 적재 뒤 Step-8: Entity Layer 적재 (--dry-run 가능)
python3 entity-loader/99_run_all.py

# Step-3: entity를 포함한 전체 CQ 검증
python3 validation/01_validate_cq_cypher.py
```

## Feature 카탈로그와 검토된 구성 관계

답변 검색과 기능 기획은 공통 `ontology/config/feature_catalog.yaml`에서 기능 이름·검색어·관련
규격 절을 읽는다. 답변 검색 모듈 `scripts/capability/answer/answer_pipeline/retrieve.py`는
이 정보로 IE 접두어·규격 절·capability 검색 패턴을 도출한다(`feature_to_retrieval_seeds`).

Step 8의 `06_load_features.py`는 공통 `scripts/common/ontology/load_feature_grounding.py`에
위임한다. 각 PC의 `ontology/config/feature_grounding_assertions.json`에 기록한 원문 위치·SHA·
인용·판정 방법과 실제 대상 노드를 대조해 Feature 구성 관계를 적재한다. 검토 입력이 없거나
`awaiting_local_review`인 빈 양식이면 `--dry-run`은 검토 대기를 알리고, 실제 실행도
`mode: not_applied`로 반환한다. 기본 절·본문 구축과 Feature 관계 검토의 완료 여부를 각각 확인한다.

개인 카탈로그와 검토 입력을 준비하는 절차는
[Feature 카탈로그 안내](../../../../../../ontology/config/FEATURE_CATALOG_README.md)와
[온톨로지 가이드](../../../../../common/process/internal_ontology_guide.md#개인-원문에서-검토-입력-만들기)를 따른다.

### 이전 후보 추출 기록

이전 개발 환경의 후보 추출 기록은 다음과 같다. 이 표는 각 PC에서 새로 실행한 설치나 검증의 결과와 구분한다.

| 스펙 | 절 번호 앞부분 (절 수) |
|------|------|
| 38.133 | 4 (208) · 5 (198) · 6 (154) · 9 (168) |
| 38.101-1 | 4 (3) · 6 (290) |
| 38.101-2 | 4 (3) |
| 38.104 | 4 (11) · 9 (63) |
| 38.141-1 | 5 (1) |

## Entity Layer (Step 8, 정규 단계)

`ontology/schema/tdoc-ontology.ttl` 3.0.0 부터 entity 클래스 5개(`RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, `ConformanceTest`)는 더 이상 Section 의 하위 클래스가 아니고 독립 클래스다. 4단 모델(Tdoc → Section → Entity → Feature) 가운데 entity 적재는 Phase-3 의 정규 단계(Step 8)가 맡는다.

### 정규 실행 순서 (Phase-3 전체)

```
Step 1: TS docx → parse → 파서 JSON
Step 2: 파서 JSON → Neo4j Section/Table/Figure
Phase-7: TS Section Qdrant 적재
Step 8: Entity Layer 적재
   ├─ 01_load_rrc_parameters.py
   ├─ 02_load_capability_items.py
   ├─ 03_load_procedures.py
   ├─ 04_load_performance_requirements.py
   ├─ 05_load_conformance_tests.py
   ├─ 06_load_features.py
   └─ 99_run_all.py            (orchestrator)
Step 3: 전체 CQ 49개 검증
```

### RAN4 에 적용되는 범위

- RAN4 에서 실제로 만드는 entity 는 둘이다(`entity_loader_common.py` 의 RAN4 설정). `PerformanceRequirement` 는 `ran4_ts_sections` 의 38.133 · 38.101-1 ~ 38.101-5 · 38.104 절에서, `ConformanceTest` 는 기지국 시험 TS(38.141-1 · 38.141-2 · 38.181) 절에서 뽑는다.
- 지금 item 단위 노드는 PerformanceRequirement 189 (38.133 184 · 38.101-4 4 · 38.101-3 1) · ConformanceTest 207 (38.141-2 75 · 38.141-1 69 · 38.181 63)이고, 모두 `definedInSection` 으로 절에 이어져 있다. ConformanceTest 는 바로 아래에 「Test purpose」 절을 둔 절 하나를 시험 항목 하나로 센다. 그 아래의 Test purpose · Test description 같은 하위 절은 따로 세지 않는다.
- 이와 별도로 Section 노드 일부에 클래스 라벨이 함께 붙어 있다(Section + PerformanceRequirement 50,467 · Section + ConformanceTest 10,146). TTL 3.0.0 이전의 절 단위 분류이며, 적재 스크립트가 붙일 때 `granularity = 'section'` 을 함께 둔다. item 단위 노드는 `granularity = 'item'` 이라 두 층위를 속성으로 가를 수 있다.
- RAN4 에서 다루지 않는 entity 클래스(RRCParameter · CapabilityItem · Procedure)도 5 RAN 의 디렉토리 구조를 맞추려고 적재 스크립트를 둔다. 실행하면 0건을 적재하고 건너뛴 이유(`skipped_reason`)를 보고한다.
- Feature 노드는 22개다(WG 별로 나뉘지 않는 한 파일인 카탈로그 `ontology/config/feature_catalog.yaml`). RAN4 에는 Feature 끼리의 관계(`disjointWith` · `REPLACED_BY`)와 38.133 Rel-19 §6 으로 가는 `HAS_COMPONENT_SECTION` 1개만 있다.

### Phase-11 과의 연계

- 새 TS release 를 적재할 때 Phase-11 의 TS 파이프라인(`scripts/tsg/RAN/formal/RAN4/phase-11/pipelines/ts_pipeline.py` → `tasks/ts_entity.py`)이 TS-1(KG) · TS-2(VDB) 다음에 entity-loader 를 자동으로 실행한다. 절 연결은 위 「Entity 재적재의 절 해소와 관계 교체」 규칙을 따른다.
- Phase-3 에서 Step 8 을 한 번에 실행하는 진입점: `scripts/tsg/RAN/formal/RAN4/phase-3/entity-loader/99_run_all.py`
- 실행 순서: Step 8 적재기는 Phase-7 이 만드는 Qdrant 컬렉션(`ran4_ts_sections`)을 읽고 컬렉션이 없으면 exit 1 로 멈춘다. 그래서 처음부터 구축할 때는 Phase-7 적재 뒤에 Step 8 과 Phase-3 CQ 를 실행한다(bootstrap `scripts/common/bootstrap/stages.yaml` 의 `p3.entities` · `p3.cq` 가 Phase-7 단계 뒤에 있다).

### CQ

`logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.json` 에 Step 8 용 CQ 8개(P3-S8-CQ01~CQ08)를 더했다(entity 개수 / definedInSection 연결 / Feature 관계 / disjointWith / granularity 분포 / 핵심 IE 기준값 / LTM capability 28개 / Feature 22개 대조). CQ03 · CQ06 · CQ07 의 PASS 는 위 「CQ 검증 결과」 를 본다.

### 검사

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN4` 가 E-01~E-07 항목을 검사한다.
- `run_all_integrity_checks.py` 는 이 검사를 `--ran` 없이, 곧 RAN 전체를 대상으로 실행한다.

## 관련 문서

- [Step-1: TS 파싱](step1_ts_parsing.md)
- [Step-2: Neo4j 적재](step2_neo4j_loading.md)
- [Step-3: CQ 검증](step3_validation.md)
- [Phase-3 Spec — 배포용 온톨로지 구축 안내](../../../../../common/process/internal_ontology_guide.md) ([정형 스키마](../../../../../../ontology/schema/tdoc-ontology.ttl))

### 다른 Phase

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
