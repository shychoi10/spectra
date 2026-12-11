# RAN5 Phase-3: TS Structure Ontology

본문의 입력·파싱·DB·CQ 수치와 재실행 언급은 저장된 전환·검증 기록이다. 현행 재실행은 아래 실행 순서와 각 Step 문서를 따르고, 실행별 입력 범위와 결과를 함께 기록한다.

현재 참조 기준은 [참조 정정 후 확인 범위](#참조-정정-후-확인-범위)의 파싱·DB 대조 기록입니다. 그 기록의 절 참조는 78,912쌍, TS 38.533 대상 참조는 20,476개입니다. 아래 이전 단계 표의 79,042·20,492는 정정 전 관측값으로 읽습니다. 이 문서 편집에서는 DB나 파서를 다시 실행하지 않았습니다.

## 개요

RAN5 TS(38.5xx)에서 절(Section) 계층, 표(TSTable) · 그림(TSFigure) 정보, 절 사이 교차 참조와 다른 Spec 참조를 뽑아 Knowledge Graph 에 더한다. Phase-1 의 Spec 노드에 절을 이어 붙여, CR 이 바꾸는 Spec 과 그 Spec 의 절을 함께 따라갈 수 있게 한다.

RAN5 TS 는 단말(UE) 적합성 시험 규격이다. 시험 조건과 파라미터를 표로 적는 문서가 많아 표가 많고(Section 84,103 · TSTable 59,488), 한 release 가 Word 파일 여러 개(최대 11개)로 나뉜 TS 가 있다. 중간 JSON-LD 를 만들지 않는다. 파서가 만든 JSON 을 Neo4j 에 바로 적재한다.

## 목표

- **데이터**: RAN5 TS 15개 — 38.508-1, 38.508-2, 38.509, 38.521-1 ~ 38.521-5, 38.522, 38.523-1 ~ 38.523-3, 38.533, 38.551, 38.561
- **핵심 기능**: 적합성 시험 절 탐색, 시험 표 검색, 절 · 부록 · 다른 TS 참조 추적, CR ↔ TS 연결
- **검증 질문(CQ)**: 49개 (41개 + Step 8 Entity Layer 용 8개, `logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| TS 원문 (Word), release 별 | `data/corpus/tsg/RAN/formal/TS/RAN5/source/{spec}/Rel-{NN}/` | 대상 스펙 15개, (spec, release) 66쌍 |

TS 마다 갖고 있는 release 는 다음과 같다(release 별 스펙 수: Rel-15 12 · Rel-16 12 · Rel-17 15 · Rel-18 15 · Rel-19 12).

| release | 스펙 |
|------|------|
| Rel-15 ~ Rel-19 | 38.508-1, 38.508-2, 38.521-1 ~ 38.521-4, 38.522, 38.523-1, 38.523-2, 38.533 (10개) |
| Rel-15 ~ Rel-18 | 38.509, 38.523-3 (2개) |
| Rel-17 ~ Rel-19 | 38.521-5, 38.561 (2개) |
| Rel-17 ~ Rel-18 | 38.551 (1개) |

위 10개 스펙의 Rel-15 는 `source/` 에 `.doc` 와 `.zip` 만 있다. 파서는 이를 Word(`.docx`)로 바꾼 사본이 있는 `data/corpus/tsg/RAN/formal/TS/RAN5/derived/{spec}/Rel-15/` 를 읽는다. 두 폴더를 함께 읽고, 같은 이름의 파일이 양쪽에 있으면 `source/` 쪽을 쓴다(`scripts/tsg/RAN/formal/common/phase-0/ts_release_slots.py`). `derived/{spec}/` 바로 아래에 있는 파일들은 Phase-3 가 읽지 않는다.

같은 `source/` 아래에 참고용 스펙 폴더 38개(34.xxx · 36.xxx · 37.xxx)도 있다. 이 폴더들에는 release 폴더만 있고 본문 문서가 없어 파서가 (spec, release) 117쌍을 건너뛴다(`parse_summary_release.json` 의 `skipped_spec_releases`). 대상에서 빠진 스펙(`excluded_specs`)은 없다.

파서는 `source/{spec}/Rel-{NN}/` 와 DOCX fallback인 `derived/{spec}/Rel-{NN}/` 를 함께 읽고, 스펙 폴더 바로 아래에 놓인 파일은 읽지 않는다. `ontology/input/tsg/RAN/formal/TS/RAN5/` 은 Phase-11 TS-0 이 새 판을 내려받아 두는 자리이고, Phase-3 파서도 Phase-7 도 읽지 않는다. 지금 이 자리의 15개 폴더(Word 파일 55개) 가운데 8개(38.508-1 · 38.509 · 38.521-1 · 38.521-4 · 38.522 · 38.523-1 · 38.533 · 38.561)는 수집 원본의 최신 release 보다 옛 판이다.

## release-aware 전환

**배경**: 예전 코퍼스는 TS 마다 **최신 버전 하나만** 갖고 있어서, "Rel-15 기준" 질문에도 최신 내용이 섞인 답이 나왔다(데이터 쪽 결함). release-aware 설계는 TS 마다 **release 별 마지막 버전**(Rel-15/16/17/18/19)을 모두 갖는다. 아래 단계는 모두 끝났다.

| 구분 | 내용 |
|------|------|
| **Stage 4 (파서 · 검증, 기존 데이터는 그대로 둠)** | 완료. `parse_ts_docx.py` 를 release 별로 처리하도록 바꾸었다. JSON-LD 단계가 없으므로 release 무결성은 `validate_release_integrity.py` 가 파서 JSON 을 직접 읽어 검사한다(R1 ~ R6). 이 문서를 쓰면서 지금 파서 JSON 에 다시 돌린 결과 모든 항목이 PASS 였다. R6 에서는 다른 Spec 참조 22,409개가 모두 코퍼스의 대상 TS 로 풀렸다(같은 release 22,350 · 그보다 앞선 가장 가까운 release 59) |
| **지금 파싱 결과** | (spec, release) **66쌍**, Section 84,103 · TSTable 59,488 · TSFigure 2,151 · 본문이 없는 절(void) 752 · 절 교차 참조(refsSection) 79,042 · 다른 Spec 참조(refsSpec) 22,409 · 파싱 경고 4,866 (`ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json`) |
| **새 ID 형식** | `sectionId = {specNumber}-{release}-{sectionNumber}` (예: `38.508-1-Rel-15-4.9.9`). tableId · figureId 도 같은 꼴이다. Spec 노드는 (specNumber, release) 쌍마다 하나씩 만들고 `specInRelease` · `specRelease` 속성을 붙인다 |
| **Stage 5 (Neo4j 재적재, 기존 데이터를 지우고 다시 씀)** | 완료. 전환 당시 Neo4j 관측값은 아래 표에 있다 |
| **Stage 5 (Qdrant VDB, 이전 전환 실행 관측)** | 완료. 전체를 다시 임베딩하지 않고 필요한 청크만 더했다(재임베딩 체크리스트 0번 「선별 재임베딩 먼저」, `docs/common/process/spectra_operations_rulebook.md` §3.6). `ran5_ts_sections` 의 최신 버전 포인트 **29,748개**는 다시 임베딩하지 않고 `isLatest=true` 와, 본문이 같은 release 목록 `specReleases` 를 payload 에 붙였다(목록을 갱신한 절 묶음 28,407개). 최신 버전과 본문이 다른 release 본문은 **8,300 포인트**를 새로 임베딩했다(`isLatest=false`, `releaseAware=true`). 합계 38,048 포인트이고, 당시 Qdrant 에서 센 값과 같았다 |

전환 당시 Neo4j(7691) 관측값(참조 정정 후 수치는 문서 말미 참조):

| 항목 | 값 |
|------|-----|
| Section | 84,103 (모두 release 키, 예전 형식 0). 이 가운데 81,965개는 `ConformanceTest` 라벨을 함께 가진다(아래 「RAN5 데이터의 특징」) |
| TSTable / TSFigure | 59,488 / 2,151 (모두 절에 붙음) |
| Spec 노드 | release 와 무관한 Spec 91 + release 별 Spec 76 (TS 66 + Phase-5 가 만든 TR 10, 38.903 · 38.905 의 Rel-15 ~ Rel-19) |
| `IN_RELEASE_OF` | 76 |
| `BELONGS_TO_SPEC` | 84,103 |
| `HAS_SECTION` (level-1) / `HAS_SUB_SECTION` · `PARENT_SECTION` | 717 / 83,386 |
| `CONTAINS_TABLE` · `TABLE_IN_SECTION` | 59,488 |
| `CONTAINS_FIGURE` · `FIGURE_IN_SECTION` | 2,151 |
| `REFERENCES_SECTION` · `REFERENCED_BY_SECTION` | 79,042 (같은 TS 안 46,869 · 다른 TS 로 32,173 · 다른 release 의 절로 가는 참조 0) |
| `REFERENCES_SPEC` | 22,409 (모두 release 와 무관한 Spec 노드로) |

Section 의 ID 집합 · 절 제목 · 표가 붙은 절은 지금 파싱 결과와 모두 같다. Section 으로 들어오는 관계에는 이 밖에 Phase-4 가 만든 `MODIFIES_SECTION` 38,142 · entity 의 `definedInSection` 3,766 · Email Layer 의 `ANCHORS` 2,276 이 있다. Feature 의 `HAS_COMPONENT_SECTION` 과 `IMPACTS_SECTION` 은 0 이다.

Neo4j 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)는 Section 을 지우기 전에 CR · TR · entity · Feature 에서 Section 으로 가는 관계(`MODIFIES_SECTION` · `MODIFIED_BY_CR` · `IMPACTS_SECTION` · `SECTION_IMPACTED_BY` · `HAS_COMPONENT_SECTION` · `definedInSection`)를 메모리에 기록했다가 새 Section 에 다시 잇는다. CR 의 관계는 그 CR 이 대상으로 하는 release 의 절에, 나머지는 최신 release 의 절에 잇는다. 그 release 에 같은 번호의 절이 없으면 앞 release 를, 그것도 없으면 뒤 release 를 찾고, 끝내 없으면 버린다. 지운 뒤에는 적재 스크립트를 다시 돌리고, release 키 Section 에 `ConformanceTest` 라벨을 다시 붙인다. 게이트 9개는 release 와 무관한 Spec 노드의 관계 수 유지 · 예전 형식 Section 0 · release 키 Section 존재 · IN_RELEASE_OF 존재 · 다른 Spec 참조가 모두 release 와 무관한 Spec 노드로 이어짐 · ConformanceTest 라벨 복구 · 절이 아닌 ConformanceTest 노드 수 유지 · 끊긴 관계 0 · 다시 이은 관계 수가 해석한 수와 같음 이다. 지우기 직전 기록한 관계를 `capture.pending.json` 에도 적고, 게이트가 모두 통과하면 지운다. 삭제 뒤에 실행이 끊기면 이 파일이 남고, 다음 실행이 그 관계를 함께 다시 잇는다. 스크립트 머리말의 수(ConformanceTest 라벨 33,047 · MODIFIES_SECTION 31,600)는 재적재 전 그래프의 값이라 지금 값과 다르다.

Qdrant 쪽 작업에 쓰는 스크립트와 리포트:

- 절을 release 별로 묶는 스크립트: `scripts/tsg/RAN/formal/RAN5/phase-7/ts-parser/05_parse_release_sections.py`. (spec, 절 번호)마다 release 사이의 본문 해시를 비교해, 최신 버전과 본문이 다른 묶음만 새 임베딩 대상으로 고른다. 결과는 `vectordb/parsed/ts/RAN5/release-aware/release_groups.json` 이다
- 적재 스크립트: `scripts/tsg/RAN/formal/RAN5/phase-7/qdrant/02_load_release_points.py`. 적재 전에 컬렉션 snapshot 을 뜬다(`--skip-snapshot` 으로 건너뛸 수 있다). point id 를 chunkId 의 해시로 만들기 때문에 chunkId 가 같은 청크는 하나로 덮어쓴다
- 이전 전환 실행 기록: 당시 4개 게이트가 통과했고 계획 청크 8,301개 · 적재 포인트 8,300개였다. 당시 `release_groups.json` 에서 `38.533-Rel-19-14.4.4.1.4.3-001` 이 두 번 나와 하나로 덮어써진 것으로 기록했다. 위 Stage 5의 29,748 + 8,300 = 38,048도 당시 관측이다
- 저장된 적재 검증 기록: vdb_report.json (실행 후 생성·배포 제외: `logs/common/RAN5/release-aware-migration/vdb_report.json`)은 최신층 31,250 · releaseAware 7,441 · 합계 38,691포인트와 계획 청크/고유 포인트 7,441/7,441을 기록한다. 최신층 수 유지 · 합계 일치 · 임베딩 실패 0 · 계획·처리·실패 청크 수의 일치 · releaseAware와 계획의 고유 포인트 수 일치의 5개 게이트가 모두 True다. 이 대조는 저장 파일을 대상으로 하며 DB를 다시 실행하거나 현재 DB 상태를 측정한 결과가 아니다
- 답변 파이프라인의 기본 검색은 예전처럼 최신 버전만 본다(`releaseAware=true` 포인트를 빼는 필터). 특정 release 를 묻는 질의는 `specReleases` 에 그 release 가 들어 있는 포인트를 찾는다(`scripts/capability/answer/answer_pipeline/catalog_helpers.py`)

참고:

- 파싱 경고 4,866건의 내용은 다음과 같다.
  - 절 번호로 읽을 수 없는 제목 2,766: 대시와 탭으로 시작하는 제목 스타일 줄 2,645(38.508-1 의 `– SIB1` 꼴이 2,610) · 번호를 범위로 적은 제목 110(`5 to 13 Void` · `4.3.1.1.1.67 – 4.3.1.1.1.69 FFS` 꼴, 38.508-1 이 86) · 그 밖에 `NOTE` · `Editor's Note` 줄과 번호를 잘못 적은 줄(`5.3.3.1.3..3`) 11. 파서는 이런 줄을 절로 인식하지 않고 경고만 남긴다. 그 아래 본문은 앞 절에 붙는다.
  - 중복 표 ID 를 접미사로 가른 기록 698 · 본문 스타일로 적힌 절 제목을 절로 인식한 기록 698 · 중복 그림 ID 447 · 중복 절 ID 228 · 절 번호 복구 27 · 부록 제목을 다음 문단에서 가져온 기록 2.
  - 본문 스타일 제목은 문서 순서로 다음 번호임이 확인될 때만 절로 인식한다. 중복 절 ID 가 나오면 뒤따르는 본문을 이미 있는 같은 번호의 절에 붙인다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | TS 원문 파싱(분할 파일 병합) → 파서 JSON 의 release 무결성 검사 | [step1_ts_parsing.md](step1_ts_parsing.md) |
| Step-2 | 파서 JSON 을 바로 읽어 release 별 Spec 노드를 만들어 Phase-1 의 Spec 노드에 잇고, Section · TSTable · TSFigure 노드와 계층 · 교차 참조 관계를 적재한 뒤 `ConformanceTest` 라벨을 붙임 | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 49개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |
| Step-8 | Entity Layer 적재 (아래 「Entity Layer」 절) | — |

TS 마다 최신 버전만 있던 때의 수치(Section 33,948 · TSTable 25,911 · TSFigure 924 · void 223 · refsSection 14,709 · refsSpec 3,531 · 경고 2,117, 처음 파싱했을 때 Section 10,349)는 Step 문서에 기록으로 남아 있다. 지금 그래프는 위 release-aware 구조다.

## CQ 검증 결과

| 항목 | 값 |
|------|-----|
| CQ 수 | 49 — TS 구조 탐색 16 · TS 사이 참조 8 · CR 연결 6 · Resolution 연결 4 · 통합 분석 7 · Step 8 의 8 |
| 결과 | 49/49 PASS (`logs/tsg/RAN/formal/RAN5/phase-3/cq_cypher_results.json`) |

Resolution 연결 4개(CQ4-1 ~ CQ4-4)는 결론이 다루는 Tdoc(`ABOUT_TDOC`)과 결론 본문에 적힌 Tdoc(`REFERENCES`)을 함께 따라 CR 에 닿는다(`[:ABOUT_TDOC|REFERENCES]`). 행 수는 CQ4-1 9 · CQ4-2 5 · CQ4-3 6 · CQ4-4 1(결론 18건 · CR 19건)이다. 경로와 기준 Spec 을 고르는 규칙은 [step3_validation.md](step3_validation.md) 의 CQ4 절에 있다.

이 문서를 쓰면서 49개 Cypher 를 지금 Neo4j 에 읽기 전용으로 다시 돌렸다. 모든 CQ 의 행 수가 결과 파일에 적힌 값과 같았다. 데이터셋 메타데이터의 `total_cqs` 는 아직 41 이다(Step 8 의 8개를 더하기 전 값). release-aware 전환 때 sectionId 를 직접 적어 두었던 CQ1-2 · 1-3 · 1-5 · 1-6 · 1-12 · 2-1 과 CQ3-2 를 고쳐 썼다는 기록이 메타데이터에 있다.

현행 검증기(`validation/01_validate_cq_cypher.py`)는 CQ별 최소 행 수(기본 1)와 `guard_defects`를 함께 검사한다. guard는 식별자·스키마·규격 신원과 CQ에 선언된 `nonzero_columns`·`nonnull_columns` 조건을 확인한다. 아래 저장된 CQ의 행 수 허용과 값 비교 조건은 항목별로 구분한다.

- CQ2-8 (38.521-1 → 38.533 절 참조): 0행을 돌려준다. 데이터셋에 0행을 허용하는 표시(`allow_zero`)가 있고, 그 근거로 적힌 절 수(1,179 · 3,065)는 최신 버전만 있던 때의 값이다.
- P3-S8-CQ03 (Feature → RRCParameter · CapabilityItem · Procedure 관계): Feature 22개마다 한 행씩 22행을 돌려주지만, 관계 수가 모두 0 이다(RAN5 그래프에 세 클래스의 노드가 없다).
- P3-S8-CQ06 (RRC IE 6개 `CodebookConfig-r16` · `LTM-Config-r18` · `BeamFailureRecoveryConfig` · `TCI-State` · `TCI-UL-State-r17` · `RadioLinkMonitoringConfig`): IE 마다 한 행씩 6행을 돌려주지만, RAN5 그래프에 RRCParameter 노드가 없으므로 모두 `found=false` 다.
- P3-S8-CQ07 (LTM capability 28개): 이름이 `ltm-` 로 시작하는 item 단위 CapabilityItem 을 세어 한 행을 돌려주고, `ltm_cap_count` 가 0 이다.

데이터셋에는 P3-S8-CQ03 · CQ06 · CQ07 마다 RAN5 에는 그 클래스가 없는 것이 설계라는 선언(`absent_by_design`)과 근거(UE 적합성 시험 TS 본문에는 IE 정의나 protocol procedure 가 없다, Spec §2)가 적혀 있다. 값이 0 인 것이 기대한 결과이지만, 이 세 CQ에는 해당 값의 자동 비교 조건이 선언되지 않았다.

## RAN5 데이터의 특징

| 항목 | 내용 |
|------|------|
| TS 수 | 15 (38.5xx), (spec, release) 66쌍 |
| 분할 파일 | 한 release 가 Word 파일 여러 개로 나뉜 TS 가 있다. 38.523-1 은 Rel-18 · Rel-19 가 11개, Rel-17 이 8개이고, Rel-18 · Rel-19 에서 38.533 은 10개, 38.521-1 은 7개, 38.508-1 은 5개, 38.521-2 는 4개, 38.521-4 는 3개다. 이름에 `cover` 가 든 표지 파일은 본문으로 읽지 않고 버전만 가져온다. 파서는 나머지 파일을 이름 순서로 읽으며 절 번호 차례와 중복 ID 검사를 파일 사이에 이어서 하고, 다 읽은 뒤 파일 단위로 첫 절 번호 순으로 늘어놓는다 |
| 가장 큰 TS | 38.533. 다섯 release 를 합해 Section 25,146 (전체의 30%), Rel-19 하나만 Section 12,671 · TSTable 9,017 이다. 그다음은 38.523-1 (Section 22,181) 이다 |
| 제목 깊이 | level 1 ~ 10 (level 5 25,143 · level 6 24,392 가 가장 많다). level 7 이상인 절 13,688개 가운데 38.523-1 이 6,862, 38.521-4 가 2,954 다 |
| 제목 스타일 | 문서 앞의 목차 스타일(`toc N`)은 건너뛴다. `Heading 1` ~ `Heading 7` 과 부록을 뜻하는 `Heading 8`(level 1 로 읽음) 외에 `Heading 3 Specs` · `Heading 2.Head2A.2` 같은 비표준 스타일도 절 제목으로 읽는다 |
| 요구사항 본문이 없는 release | 12개 스펙의 (spec, release) 28쌍은 실제 요구사항 대신 다음 release의 같은 규격을 참조하는 안내와 Void 절만 담고 있다. 이 28쌍의 절은 모두 170개다. 요구사항을 확인할 때는 원문의 판본 참조 안내에 따라 해당 release의 본문을 대조한다 |
| `ConformanceTest` 라벨 | 적재 스크립트가 10개 스펙(38.508-1 · 38.508-2 · 38.509 · 38.521-1 ~ 38.521-4 · 38.523-1 · 38.523-3 · 38.533)의 모든 절에 붙인다(81,965개, `scripts/tsg/RAN/formal/common/classification/add_neo4j_section_labels.py` 의 `PLAN["RAN5"]`). 38.521-5 · 38.522 · 38.523-2 · 38.551 · 38.561 의 절에는 붙지 않는다. 이 라벨이 붙은 절은 `granularity` 가 `section` 이고, 아래 Entity Layer 의 item 단위 ConformanceTest 노드(`granularity` 가 `item`)와는 다른 노드다 |
| 다른 Spec 참조 | 절 번호 없이 TS 번호만 적은 참조를 `referencesSpec` 으로 남긴다(파서 JSON 에는 TS 번호만 있다). Neo4j 적재 때는 release 를 따지지 않고 release 와 무관한 Spec 노드에 `REFERENCES_SPEC` 으로 잇는다 |

## 검증 결과 해석

| 항목 | 내용 |
|------|------|
| entity 재적재 때 절 연결 | entity 적재 공통 코드(`scripts/common/ontology/entity_loader_common.py`)는 Qdrant payload 의 release 없는 `sectionId`(예: `38.533-7.5.1.6.4.1`)를 `SectionResolver` 로 Neo4j 의 release 키 Section ID 로 바꾼 뒤 `definedInSection` 을 잇는다. 그 절 번호를 가진 가장 높은 release 의 Section 을 고르며, 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)가 release 를 정하지 않을 때 쓰는 규칙과 같다. 적재 보고서의 `links.definedInSection` 에 보낸 행 수(`requested`) · 실제로 이어진 수(`linked`) · 풀지 못한 수(`unresolved`)가 남는다. 추출에 사용한 청크의 release 가 아니라 가장 높은 release 의 절에 잇는 것이 한계다. 지금 추출기로 낸 ConformanceTest 3,766 키는 모두 풀려 절에 이어졌다(적재 보고서 `linked` 3,766 · `unresolved` 0). 적재가 끝나면 이번 실행이 건드리지 않은 item 노드를 지우므로, 예전 추출기가 낸 노드 가운데 지금 추출기가 내지 않는 1,001개는 다시 적재할 때 지워졌다(보고서 `pruned`). 주의: 같은 이름이 여러 절에 나올 때 대표 절을 고르는 추출기(CapabilityItem · PerformanceRequirement)는 Qdrant 가 포인트를 반환하는 순서가 아니라 문서 순서(`document_order`)로 고른다. 적재할 때는 그 라벨 item 노드의 기존 `definedInSection` 간선을 모두 지운 뒤 다시 잇고, 지우기 · 적재 · 낡은 노드 정리를 한 트랜잭션으로 묶는다. 지운 간선 수는 `links.definedInSection` 의 `edges_replaced` 에 남는다. 그래서 다시 적재한 뒤 옛 절에 남는 낡은 간선은 0개다 |
| 요구사항 본문이 없는 release | 위 「RAN5 데이터의 특징」 대로 28쌍은 다음 release 문서를 가리키는 문장만 있다. 그 release 를 지정한 질의는 그래프에서 Scope · References · General · Void 절만 찾는다 |
| 대시로 시작하는 제목 | 38.508-1 의 `– SIB1` 꼴 제목 줄 2,610개는 절이 되지 않고, 그 아래 본문이 앞 절에 붙는다 |
| 번호를 범위로 적은 제목 | 위 경고 110건과 달리 절이 된 범위 제목도 있다. 범위의 첫 번호를 절 번호로, 나머지를 제목으로 읽은 절이 59개다(예: 38.533 Rel-19 의 절 `4.5.3.8` 은 제목이 `to 4.5.3.10` 이고, 38.521-1 Rel-17 의 `Annex A to J: Void` 는 제목이 `to J: Void` 인 절 `A` 가 된다) |
| 데이터 품질 CQ 후보의 기준값 | 아래 Tier 2 표는 참조 정정 전 기준값과 당시 관측값을 보존한다. 현행 기준값·판정은 문서 말미 참조 |
| CQ 의 PASS | 위 「CQ 검증 결과」 대로, CQ2-8 은 0행이어도, P3-S8-CQ03 · CQ06 · CQ07 은 저장된 실행에서 집계값 0인 행도 PASS로 기록됐다 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN5/phase-3/
├── README.md                                    # 이 문서
├── step1_ts_parsing.md                          # Step-1 상세
├── step2_neo4j_loading.md                       # Step-2 상세
└── step3_validation.md                          # Step-3 상세

scripts/tsg/RAN/formal/RAN5/phase-3/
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

ontology/output/tsg/RAN/formal/parsed_ts/RAN5/
├── ts_{spec}_Rel-{NN}.json                      # (spec, release) 66쌍
└── parse_summary_release.json

logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.json                     # CQ 데이터셋 (49개)
logs/tsg/RAN/formal/RAN5/phase-3/cq_cypher_results.json                   # CQ Cypher 검증 결과
logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.dq_candidates.json       # 데이터 품질 CQ 후보 (Tier 1)
logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.dq_tier2_candidates.json # 데이터 품질 CQ 후보 (Tier 2)
logs/common/RAN5/release-aware-migration/vdb_report.json                  # Qdrant release-aware 적재 리포트
```

`ontology/output/tsg/RAN/formal/instances/phase-3/` 에는 RAN5 폴더가 없다(JSON-LD 를 만들지 않으므로).

데이터 품질 CQ 후보 두 파일의 아래 표는 참조 정정 전 검토 기록이다. 현행 기준 수치와 후속 검사 결과는 [참조 정정 후 확인 범위](#참조-정정-후-확인-범위)를 따른다.

| 후보 | 만드는 스크립트 | 당시 검사 | 당시 관측값 |
|------|------|------|------|
| CQ-RAN5-P3-DQ-01 | `scripts/common/cq/data-quality/generate_candidates.py` | Section 총수가 기준값 84,103 의 ±5%(79,897 ~ 88,308) 안인가 | 84,103, 범위 안 |
| CQ-RAN5-P3-DQ-T2-02 | `scripts/common/cq/data-quality/generate_tier2.py` | `REFERENCES_SECTION` 총수가 기준값 42,706 의 ±5%(40,570 ~ 44,841) 안인가 | 79,042, 범위 밖 |
| CQ-RAN5-P3-DQ-T2-03 | `scripts/common/cq/data-quality/generate_tier2.py` | 38.533 의 절로 가는 절 참조가 기준값 16,157 의 ±10%(14,541 ~ 17,772) 안인가 | 20,492, 범위 밖 |

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-3

# Step-1: 파싱 → release 무결성 검사
python3 ts-parser/parse_ts_docx.py
python3 ts-parser/validate_release_integrity.py

# Step-2: Neo4j 적재 (RAN5 Neo4j 7691 이 떠 있어야 한다. --dry-run 은 쓰지 않고 바뀔 수만 센다)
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
| 38.508-1 | 4 (237) |
| 38.521-1 | 6 (143) · 7 (190) |
| 38.521-4 | 6 (113) |
| 38.523-1 | 6 (119) |
| 38.533 | 6 (94) · 8 (36) |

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

### RAN5 에 적용되는 범위

- RAN5 에서 실제로 만드는 entity 는 `ConformanceTest` 하나다(`entity_loader_common.py` 의 RAN5 설정). `ran5_ts_sections` 에서 8개 스펙(38.508-1 · 38.509 · 38.521-1 ~ 38.521-4 · 38.523-1 · 38.533)을 읽고, 바로 아래에 「Test purpose」 절(38.523-1 은 「Test Purpose (TP)」)을 둔 절 하나를 시험 항목 하나로 보아 `{spec} §{절 번호}` 를 `testCaseId` 로 쓴다. 절 번호 범위로 고르면 Test purpose · Test description 같은 하위 절이 저마다 시험 항목으로 세어지고 §9 이후의 시험 항목(38.523-1 · 38.533)이 빠진다. 38.508-1(공통 시험 환경)과 38.509(특수 시험 기능)에는 시험 항목 구조가 없어 나오는 것이 없다.
- 지금 item 단위 노드는 ConformanceTest 3,766 (38.533 1,152 · 38.523-1 1,098 · 38.521-1 516 · 38.521-3 454 · 38.521-4 330 · 38.521-2 216)이고, 모두 `definedInSection` 으로 절에 이어져 있다.
- RAN5 에서 다루지 않는 entity 클래스(RRCParameter · CapabilityItem · Procedure · PerformanceRequirement)도 적재 스크립트를 둔다. 실행하면 0건을 적재하고 건너뛴 이유(`skipped_reason`)를 보고한다.
- Feature 노드는 22개다(WG 구분 없이 하나로 쓰는 카탈로그 `ontology/config/feature_catalog.yaml`). RAN5 에는 Feature 끼리의 관계(`disjointWith` 12 · `REPLACED_BY` 3)만 있고, 절로 가는 `HAS_COMPONENT_SECTION` 은 없다.

### Phase-11 과의 연계

- 새 TS release 를 적재할 때 Phase-11 의 TS 파이프라인(`scripts/tsg/RAN/formal/RAN5/phase-11/pipelines/ts_pipeline.py` → `tasks/ts_entity.py`)이 TS-1(KG) · TS-2(VDB) 다음에 entity-loader 를 자동으로 실행한다. 절 연결은 위 「검증 결과 해석」의 release 해소·관계 교체 규칙을 따른다.
- Phase-3 에서 Step 8 을 한 번에 실행하는 진입점: `scripts/tsg/RAN/formal/RAN5/phase-3/entity-loader/99_run_all.py`
- 실행 순서: Step 8 적재기는 Phase-7 이 만드는 Qdrant 컬렉션(`ran5_ts_sections`)을 읽고 컬렉션이 없으면 exit 1 로 멈춘다. 그래서 처음부터 구축할 때는 Phase-7 적재 뒤에 Step 8 과 Phase-3 CQ 를 실행한다(bootstrap `scripts/common/bootstrap/stages.yaml` 의 `p3.entities` · `p3.cq` 가 Phase-7 단계 뒤에 있다).

### CQ

`logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.json` 에 Step 8 용 CQ 8개(P3-S8-CQ01~CQ08)를 더했다(entity 개수 / definedInSection 연결 / Feature 관계 / disjointWith / granularity 분포 / 핵심 IE 기준값 / LTM capability 28개 / Feature 22개 대조). CQ03 · CQ06 · CQ07 의 PASS 는 위 「CQ 검증 결과」 를 본다.

### 검사

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN5` 가 E-01~E-07 항목을 검사한다.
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


## 참조 정정 후 확인 범위

본문의 통계와 CQ 표는 종전 실행 기록으로 보존합니다. 정정 후 파싱 결과는 TS 15종의 66개 spec-release입니다. 본문 입력이 없어 건너뛴 117개 spec-release는 이 결과에 포함되지 않으며, 제외 규격은 0개입니다. Section 84,103개, Void 752개, Table 59,488개, Figure 2,151개, 절 참조 78,912개, 규격 참조 22,409개와 파싱 경고 4,866건을 native release validator가 종료 코드 0으로 확인했습니다. 파싱 요약 (실행 후 생성·배포 제외: `ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json`)과 [native release 검증기](../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/validate_release_integrity.py).

참조 전용 DB 반영은 `committed_and_verified`로 완료됐습니다. 별도 사후 native dry run은 종료 코드 0이며, 파싱 JSON과 DB의 절 참조 쌍이 일치합니다. 실제 절 참조는 78,912쌍이고 TS 38.533으로 향하는 참조는 20,476개입니다. 원래 Tier2 생성기의 집계 질의로 별도 읽은 값도 두 수치와 일치합니다. 검증 범위 안의 Section 84,103개와 다른 관계 479,969개의 지문, 보존 참조의 ID와 속성은 변하지 않았습니다. DB 집계 보고서 (실행 후 생성·배포 제외: `logs/common/data-integrity/baseline_drift_report.json`)와 [참조 전용 적재기](../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/neo4j/01_load_ts_structure.py).

실측에 따라 RAN5 P3 Tier2 두 항목의 기준 수치와 NOTES를 갱신했습니다. 허용 비율, 기존 날짜 메타데이터와 과거 NOTES는 보존했으며 다른 WG 기준선이나 전역 기준선을 갱신하지 않았습니다. [기준선 생성기](../../../../../../scripts/common/cq/data-quality/generate_tier2.py)와 RAN5 P3 Tier2 입력 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.dq_tier2_candidates.json`). 이는 검사 통과 결과와 별개입니다. 후속 native 검사 네 개는 모두 종료 코드 0으로 완료됐습니다. 기준선 드리프트 검사는 85개를 평가해 모두 범위 안이며 drift 0개와 skip 0개입니다. Tier1과 Tier2 생성기의 verify-only 검사도 각각 종료 코드 0이고, 공통 데이터 품질 CQ는 PASS 85개, NO_DATA 0개, FAIL 0개입니다. 기준선 드리프트 결과 (실행 후 생성·배포 제외: `logs/common/data-integrity/baseline_drift_report.json`)와 공통 데이터 품질 CQ 결과 (실행 후 생성·배포 제외: `logs/common/cq-data-quality/last_run_results.json`).

본문의 과거 P3 CQ 49/49를 이번 정정의 현행 판정으로 재사용하지 않습니다. 전체 무결성 검사는 이번 파싱 결과 및 기준선 채택 이후 다시 실행하지 않았으며, 종전 기본 모드 12개 실패와 엄격 모드 13개 실패가 모두 해소됐다는 주장은 하지 않습니다. 변경 참조와 연결된 201개 문맥의 수동 검토는 코퍼스 전체 인용 재현율이나 모든 미변경 참조의 의미적 정확성을 증명하지 않습니다.
