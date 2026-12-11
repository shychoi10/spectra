# RAN1 Phase-3: TS Structure Ontology

## 개요

RAN1 TS 8개에서 절(Section) 계층, 표(TSTable) · 그림(TSFigure) 정보, 절 사이 교차 참조를 뽑아 Knowledge Graph 에 더한다. Phase-1 의 Spec 노드에 절을 이어 붙여, CR 이 바꾸는 Spec 과 그 절, Resolution 과 관련 절을 함께 따라갈 수 있게 한다.

## 목표

- **데이터**: RAN1 TS 8개 — 38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, 38.291
- **핵심 기능**: 절 계층 탐색, 교차 참조 분석, CR ↔ TS 연결, Resolution ↔ TS 연결, 키워드 검색
- **검증 질문(CQ)**: 53개 (45개 + Step 8 Entity Layer 용 8개, `logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| TS 원문 (Word), release 별 | `data/corpus/tsg/RAN/formal/TS/RAN1/source/{spec}/Rel-{NN}/` | 스펙 폴더 15개 가운데 본문 문서가 풀려 있는 8개, (spec, release) 36쌍 |
| Phase-1 KG | Neo4j | Spec · Tdoc · Meeting · Company 연결 |
| Phase-2 KG | Neo4j | Resolution 연결 |

같은 `source/` 아래 나머지 7개 스펙 폴더(36.201 · 36.211 · 36.212 · 36.213 · 36.214 · 36.216 · 37.213)에는 zip 만 있고 풀린 본문 문서가 없어, 파서가 (spec, release) 35쌍을 건너뛴다(`parse_summary_release.json` 의 `skipped_spec_releases`). 파서는 `source/{spec}/Rel-{NN}/`로 규격·Release 범위를 정하고, 본문 후보는 그 폴더와 대응하는 `derived/{spec}/Rel-{NN}/`에서 함께 찾는다(`ts_release_slots.body_parts`). 같은 이름의 DOCX가 양쪽에 있으면 `source`를 우선하며, 스펙 폴더 바로 아래에 놓인 파일은 Release별 입력에 포함하지 않는다. `ontology/input/tsg/RAN/formal/TS/RAN1/` 은 Phase-11 TS-0 이 새 판을 내려받아 두는 자리이고, Phase-3 파서도 Phase-7 도 읽지 않는다. 지금 이 자리의 8개 폴더는 수집 원본의 최신 release 와 같은 판이다.

## release-aware 전환

이 절과 아래 수치 표는 기존 전환·검증 기록을 보존한다. 현행 실행 절차는 각 Step 문서를 따르며, 재실행한 입력 범위와 결과를 해당 로그에 기록한다.

**배경**: 예전 코퍼스는 TS 마다 **최신 버전 하나만** 갖고 있어서, "Rel-15 기준" 질문에도 최신 내용이 섞인 답이 나왔다(데이터 쪽 결함). release-aware 설계는 TS 마다 **release 별 마지막 버전**(Rel-15/16/17/18/19)을 모두 갖는다. 아래 단계는 모두 끝났다.

| 구분 | 내용 |
|------|------|
| **Stage 4 (파서 · 생성 · 검증, 기존 데이터는 그대로 둠)** | 완료. `parse_ts_docx.py` · `generate_ts_jsonld.py` · `validate_ts_jsonld.py` 를 release 별로 처리하도록 바꾸고 실행 · 검증했다(Release Integrity R1~R5 PASS, Spec Appendix A.1.3 의 P3-R10). RAN1 파서는 다른 Spec 참조(referencesSpec)를 만들지 않으므로, 그것을 보는 R6 은 적용하지 않는다 |
| **지금 파싱 결과** | (spec, release) **36쌍** (Rel-15 7 · Rel-16 7 · Rel-17 7 · Rel-18 7 · Rel-19 8. 38.291 은 Rel-19 하나뿐이다), Section 3,949 · TSTable 2,376 · TSFigure 50 · 본문이 없는 절(void) 37 · 절 교차 참조 5,613 · level-1 절 346 (`ontology/output/tsg/RAN/formal/parsed_ts/RAN1/parse_summary_release.json` 과 release-aware JSON-LD 에서 센 값) |
| **새 ID 형식** | `sectionId = {specNumber}-{release}-{sectionNumber}` (예: `38.214-Rel-15-5.1.3.2`). tableId · figureId 도 같은 형식이다. Spec 노드는 (specNumber, release) 쌍마다 하나씩 만들고 `specInRelease` · `specRelease` · `specVersion` 속성을 붙인다 |
| **Stage 5 (Neo4j 재적재, 기존 데이터를 지우고 다시 씀)** | 완료. 기록된 값은 release 키를 가진 Section 3,949 (예전 형식 Section 0) · release 와 무관한 Spec 노드 83 + release 별 Spec 노드 36 · IN_RELEASE_OF 36 · **게이트 5/5 PASS** 다(`step2_neo4j_loading.md`). 재적재 전 상태는 저장소 밖의 `ran1-neo4j-PRE-release-aware-2026-06-10.tar.gz` 로 보관했다 |
| **Stage 5 (Qdrant VDB, 이전 전환 실행 관측)** | 완료. 전체를 다시 임베딩하지 않고 필요한 청크만 더했다(재임베딩 체크리스트 0번, `docs/common/process/spectra_operations_rulebook.md` §3.6). `ran1_ts_sections` 의 기존 최신 버전 포인트 **994개**는 그대로 두고(`isLatest=true`, `specReleases` payload 만 갱신), 최신 버전과 내용이 다른 과거 release 본문 **1,057 청크**를 새로 임베딩했다(`releaseAware=true`). 합계 2,051 포인트이고, 당시 Qdrant 에서 센 값과 같았다 |

Qdrant 쪽 작업에 쓰는 스크립트와 리포트:

- 절 단위로 release 를 묶는 스크립트: `scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/05_parse_release_sections.py` (입력 해시로 바뀐 절만 고른다)
- 적재 스크립트: `scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/02_load_release_points.py` (적재 전에 snapshot 을 뜬다)
- 저장된 적재 기록: vdb_report.json (실행 후 생성·배포 제외: `logs/common/RAN1/release-aware-migration/vdb_report.json`)은 최신층 1,171 · releaseAware 1,377 · 합계 2,548포인트와 계획 청크/고유 포인트 1,377/1,377을 기록한다. 최신층 수 유지 · 합계 일치 · 임베딩 실패 0 · 처리 수지 · releaseAware와 계획의 고유 포인트 수 일치의 5개 게이트가 모두 True다. 위 Stage 5의 994 + 1,057 = 2,051은 이전 전환 실행 당시 관측이며, 저장된 적재 기록과 구분한다. 이 대조는 저장 파일을 대상으로 하며 DB를 다시 실행하거나 현재 DB 상태를 측정한 결과가 아니다
- 기본 검색은 예전처럼 최신 버전만 본다(`releaseAware` 포인트를 빼는 필터). 특정 release 를 묻는 질의는 `specReleases` 필터를 쓴다

참고:

- 지금 RAN1 Neo4j 에서 센 Section 3,949 · TSTable 2,376 · TSFigure 50 · 본문이 없는 절 37 은 위 파싱 결과와 같다. Spec 노드는 그 뒤 Phase-4 · 5 가 더한 것까지 쳐서 release 와 무관한 노드 84 + release 별 노드 45(TS 36 + Phase-5 TR 9) · IN_RELEASE_OF 45 다.
- `parse_summary_release.json` 과 release-aware JSON-LD 의 수치는 같다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | TS 원문 파싱 → JSON-LD 생성 → JSON-LD 검증 | [step1_ts_parsing.md](step1_ts_parsing.md) |
| Step-2 | 인덱스 생성 → Section · TSTable · TSFigure 노드 적재 → 계층 · 교차 참조 관계 생성 → Phase-1 Spec 노드에 level-1 절 연결(`hasSection`) | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 53개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |
| Step-8 | Entity Layer 적재 (아래 「Entity Layer」 절) | — |

`step3_validation.md` 에 적힌 LLM 자연어 답변 리포트는 생성 스크립트와 결과 파일이 모두 저장소에 없으므로 검증 근거로 쓰지 않는다. TS 마다 최신 버전만 있던 때의 수치(Section 1,003 · TSTable 680 · TSFigure 13 · 교차 참조 938 등)는 Spec Appendix A.1.1 과 각 Step 문서에 기록으로 남아 있다. 지금 그래프는 위 release-aware 구조다.

## 기존 CQ 검증 결과

| 분류 | CQ 수 | 결과 |
|----------|--------|------|
| TS_구조탐색 | 8 | 8/8 PASS |
| TS_참조분석 | 7 | 7/7 PASS |
| CR_TS_변경추적 | 8 | 8/8 PASS |
| Resolution_TS_의사결정 | 7 | 7/7 PASS |
| 기술_키워드검색 | 7 | 7/7 PASS |
| 통합분석 | 8 | 8/8 PASS |
| Step 8 (CQ_Step8_*) | 8 | 8/8 PASS |
| **합계** | **53** | **53/53 PASS** (`logs/tsg/RAN/formal/RAN1/phase-3/cq_cypher_results.json`) |

release-aware 전환 뒤에는 질의 방식만 바꿨다. 절을 다루는 CQ(CQ002 · 003 · 009 · 010 · 015)는 같은 절 번호 가운데 가장 최신 release 의 절을 고른다. 무엇을 묻는지는 바뀌지 않았다.

## RAN1 데이터의 특징

| 항목 | 내용 |
|------|------|
| TS 수 | 8 (38.2xx) |
| 제목(Heading) 스타일 | `Heading 1` ~ `Heading 6` · `H6` 과 부록 제목(`Heading 8` · `Heading 9`)을 절 제목으로 읽는다 |
| 제목으로 승격 | 제목 스타일이 아니어도 절 번호 순서에 맞는 문단은 제목으로 올리고 경고를 남긴다(`TH` · `TF` · 목차 스타일은 제외) |
| 계층 | 부모는 번호상 가장 가까운 조상 절이다. 원문은 같은 깊이의 절에 다른 제목 스타일을 쓰기도 해서 스타일 단계로는 부모를 정하지 않고, 번호가 없는 제목과 조상이 하나도 없는 절만 스타일 단계로 정한다(`scripts/tsg/RAN/formal/common/ts_section_number.py` 의 `build_hierarchy`). 부모를 정한 뒤 `level` 을 트리 깊이로 다시 매긴다. 지금 결과는 부모가 있는 절 3,603 · level-1 절 346 이다 |
| 교차 참조 | 본문의 절 참조를 찾아 `referencesSection` 과 역방향 `referencedBySection` 을 함께 만든다. 다른 문서의 절 인용(`clause N of [n]`)은 References 절의 `[n]` 이 가리키는 TS 로 풀고, 참조는 같은 release 안에서만 잇는다. 5,613개 가운데 3,781개는 같은 TS, 1,832개는 파싱한 다른 TS 의 절을 가리킨다 |
| 본문이 없는 절 | 제목이 Void 이거나 본문이 "Void" 뿐인 절에 `isVoid: true` 를 붙여 CQ 에서 걸러 낼 수 있게 한다 |

## 검증 결과 해석

| 항목 | 내용 |
|------|------|
| entity 재적재 때 절 연결 | release 없는 sectionId를 해당 절 번호의 가장 높은 release로 해소한다. 상세 처리·검증은 아래 설명을 따른다 |
| Step 8 CQ 의 PASS | 검증 스크립트(`validation/01_validate_cq_cypher.py`)는 CQ 에 붙은 guard 검사에 걸리지 않고 결과 행이 하나라도 있으면 PASS 로 센다. P3-S8-CQ07은 LTM capability 28개를 묻는다. 기존 RAN1 결과는 0개였으며 당시 PASS로 집계됐다. 현재 데이터셋도 이 CQ에 최소 28개 대조를 선언하지 않으므로 결과 값을 질문의 기준과 함께 확인한다. 개수를 세는 질의는 값이 0 이어도 행이 하나 나오기 때문이다 |

### Entity 재적재의 절 해소와 관계 교체

다음 수치는 기존 재적재 검증의 기록이다. 여기서 추출·적재 결과는 해당 실행을 가리키며, 이번 문서 정리에서는 DB를 재실행하지 않았다.

entity 적재 공통 코드(`scripts/common/ontology/entity_loader_common.py`)는 Qdrant payload 의 release 없는 `sectionId`(예: `38.211-5.3.2`)를 `SectionResolver` 로 Neo4j 의 release 키 Section ID 로 바꾼 뒤 `definedInSection` 을 잇는다. 그 절 번호를 가진 가장 높은 release 의 Section 을 고르며, 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)가 release 를 정하지 않을 때 쓰는 규칙과 같다. 적재 보고서의 `links.definedInSection` 에 보낸 행 수(`requested`) · 실제로 이어진 수(`linked`) · 풀지 못한 수(`unresolved`)가 남는다. 청크의 release 가 아니라 가장 높은 release 의 절에 잇는 것이 한계다.

이전 적재가 만들었지만 이번 추출에 없는 같은 클래스 노드는 지우고 `pruned` 로 센다. RAN1 Neo4j 에 다시 적재한 결과는 Procedure 81개 모두 이어졌다(`unresolved` 0).

같은 이름이 여러 절에 나올 때 대표 절을 고르는 추출기(CapabilityItem · PerformanceRequirement)는 Qdrant가 검색 결과를 반환하는 순서가 아니라 문서 순서(`document_order`)로 고른다. 적재할 때는 그 라벨 item 노드의 기존 `definedInSection` 간선을 모두 지운 뒤 다시 잇고, 지우기 · 적재 · 낡은 노드 정리를 한 트랜잭션으로 묶는다. 지운 간선 수는 `links.definedInSection` 의 `edges_replaced` 에 남는다. 그래서 다시 적재한 뒤 옛 절에 남는 낡은 간선은 0개다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN1/phase-3/
├── README.md                                    # 이 문서
├── step1_ts_parsing.md                          # Step-1 상세
├── step2_neo4j_loading.md                       # Step-2 상세
└── step3_validation.md                          # Step-3 상세

scripts/tsg/RAN/formal/RAN1/phase-3/
├── ts-parser/
│   ├── parse_ts_docx.py                         # TS 원문 파싱
│   ├── generate_ts_jsonld.py                    # JSON-LD 생성
│   └── validate_ts_jsonld.py                    # JSON-LD 검증
├── neo4j/
│   ├── 01_load_ts_structure.py                  # Neo4j 적재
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

ontology/output/tsg/RAN/formal/
├── parsed_ts/RAN1/
│   ├── ts_{spec}_Rel-{NN}.json                  # (spec, release) 36쌍
│   └── parse_summary_release.json
└── instances/phase-3/RAN1/
    └── release-aware/                           # sections · ts_tables · ts_figures · spec_extensions

logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json    # CQ 데이터셋 (53개)
logs/tsg/RAN/formal/RAN1/phase-3/cq_cypher_results.json  # CQ Cypher 검증 결과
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

## Entity Layer (Step 8, 정규 단계)

`ontology/schema/tdoc-ontology.ttl` 3.0.0 부터 entity 클래스 5개(`RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, `ConformanceTest`)는 더 이상 Section 의 하위 클래스가 아니고 독립 클래스다. 4단 모델(Tdoc → Section → Entity → Feature) 가운데 entity 적재는 Phase-3 의 정규 단계(Step 8)가 맡는다.

### 정규 실행 순서 (Phase-3 전체)

```
Step 1: TS docx → parse → JSON-LD
Step 2: JSON-LD → Neo4j Section/Table/Figure
Phase-7: TS Section Qdrant 적재
Step 8: Entity Layer 적재
   ├─ 01_load_rrc_parameters.py
   ├─ 02_load_capability_items.py
   ├─ 03_load_procedures.py
   ├─ 04_load_performance_requirements.py
   ├─ 05_load_conformance_tests.py
   ├─ 06_load_features.py
   └─ 99_run_all.py            (orchestrator)
Step 3: 전체 CQ 53개 검증
```

### RAN1 에 적용되는 범위

- 어떤 entity 클래스를 다루는지는 Spec 의 Step 8 §2 표를 따른다(5 RAN 이 같은 schema 를 쓰고, 인스턴스는 데이터에 따라 다르다).
- RAN1 에서 다루지 않는 entity 클래스도 같은 디렉토리에 적재 스크립트를 둔다(5 RAN 구조를 맞추기 위해). 실행하면 0건을 적재하고 건너뛴 이유(skipped_reason)를 보고한다.

### Phase-11 과의 연계

- 새 TS release 를 적재할 때 Phase-11 의 TS 파이프라인(`scripts/tsg/RAN/formal/RAN1/phase-11/pipelines/ts_pipeline.py` → `tasks/ts_entity.py`)이 entity-loader 를 자동으로 실행한다. Phase-10 (새 미팅 적재)은 entity-loader 를 실행하지 않는다.
- Phase-3 에서 Step 8 을 한 번에 실행하는 진입점: `scripts/tsg/RAN/formal/RAN1/phase-3/entity-loader/99_run_all.py`
- 실행 순서: Step 8 적재기는 Phase-7 이 만드는 Qdrant 컬렉션(`ran1_ts_sections`)을 읽고 컬렉션이 없으면 exit 1 로 멈춘다. 그래서 처음부터 구축할 때는 Phase-7 적재 뒤에 Step 8 과 Phase-3 CQ 를 실행한다(bootstrap `scripts/common/bootstrap/stages.yaml` 의 `p3.entities` · `p3.cq` 가 Phase-7 단계 뒤에 있다).

### CQ

`logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json` 에 Step 8 용 CQ 8개(P3-S8-CQ01~CQ08)를 더했다(entity 개수 / definedInSection 연결 / Feature 관계 / disjointWith / granularity 분포 / 핵심 IE 기준값 / LTM capability 28개 / Feature 22개 대조). RAN1 결과에서 적재된 entity 는 Procedure 81개이고, 81개 모두 `definedInSection` 으로 절에 이어져 있다. Feature 는 22개다.

### 검사

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN1` 이 E-01~E-07 항목을 검사한다.
- 이 검사는 `run_all_integrity_checks.py` 가 함께 실행한다.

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
