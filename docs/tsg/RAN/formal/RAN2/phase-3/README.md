# RAN2 Phase-3: TS Structure Ontology

본문의 입력·파싱·DB·CQ 수치와 재실행 언급은 저장된 전환·검증 기록이다. 현행 재실행은 아래 실행 순서와 각 Step 문서를 따르고, 실행별 입력 범위와 결과를 함께 기록한다.

## 개요

RAN2 TS 14개에서 절(Section) 계층, 표(TSTable) · 그림(TSFigure) 정보, 절 사이 교차 참조를 뽑아 Knowledge Graph 에 더한다. Phase-1 의 Spec 노드에 절을 이어 붙여, CR 이 바꾸는 Spec 과 그 Spec 의 절을 함께 따라갈 수 있게 한다.

## 목표

- **데이터**: RAN2 TS 14개 — 37.324, 38.300, 38.304, 38.305, 38.306, 38.314, 38.321, 38.322, 38.323, 38.331, 38.340, 38.351, 38.355, 38.391
- **핵심 기능**: 절 계층 탐색, 교차 참조 분석, CR ↔ TS 연결
- **검증 질문(CQ)**: 49개 (41개 + Step 8 Entity Layer 용 8개, `logs/tsg/RAN/formal/RAN2/phase-3/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| TS 본문 (Word), release 별 | `data/corpus/tsg/RAN/formal/TS/RAN2/{source,derived}/{spec}/Rel-{NN}/` | 저장된 전환 기록: 스펙 폴더 31개 가운데 본문 문서가 있는 14개, (spec, release) 59쌍 |

저장된 전환 기록에서 나머지 17개 스펙 폴더(34.109 · 36.3xx · 37.320 · 37.340 · 37.355)는 본문 문서가 없어 (spec, release) 85쌍을 건너뛰었다(`parse_summary_release.json` 의 `skipped_spec_releases`). 현행 파서는 `source/{spec}/Rel-{NN}/`을 기준으로 같은 위치의 `derived` DOCX도 함께 선택하며, 같은 이름의 DOCX가 두 슬롯에 있으면 source 배포본을 우선한다(`ts_release_slots.body_parts`). 스펙 폴더 바로 아래의 파일은 읽지 않는다. `ontology/input/tsg/RAN/formal/TS/RAN2/` 은 Phase-11 TS-0 이 새 판을 내려받아 두는 자리이고, Phase-3 파서도 Phase-7 도 읽지 않는다. 지금 이 자리의 14개 폴더 가운데 9개(38.300 · 38.304 · 38.305 · 38.306 · 38.321 · 38.322 · 38.323 · 38.331 · 38.355)는 수집 원본의 최신 release 보다 옛 판이다.

## release-aware 전환

**배경**: 예전 코퍼스는 TS 마다 **최신 버전 하나만** 갖고 있어서, "Rel-15 기준" 질문에도 최신 내용이 섞인 답이 나왔다(데이터 쪽 결함). release-aware 설계는 TS 마다 **release 별 마지막 버전**(Rel-15/16/17/18/19)을 모두 갖는다. 아래 단계는 모두 끝났다.

| 구분 | 내용 |
|------|------|
| **Stage 4 (파서 · 생성 · 검증, 기존 데이터는 그대로 둠)** | 완료. `parse_ts_docx.py` · `generate_ts_jsonld.py` · `validate_ts_jsonld.py` 를 release 별로 처리하도록 바꾸고 실행 · 검증했다(Release Integrity R1~R6 PASS). R6 은 다른 Spec 참조(referencesSpec)가 같은 release 의 Spec 노드로만 이어지는지 본다 |
| **지금 파싱 결과** | (spec, release) **59쌍** (Rel-15 9 · Rel-16 11 · Rel-17 12 · Rel-18 13 · Rel-19 14), Section 14,420 · TSTable 900 · TSFigure 1,969 · 본문이 없는 절(void) 170 · 절 교차 참조(refsSection) 4,471 · 다른 Spec 참조(refsSpec) 2,539 (`ontology/output/tsg/RAN/formal/parsed_ts/RAN2/parse_summary_release.json`) |
| **새 ID 형식** | `sectionId = {specNumber}-{release}-{sectionNumber}` (예: `38.331-Rel-15-5.1.3.2`). tableId · figureId 도 같은 형식이다. Spec 노드는 (specNumber, release) 쌍마다 하나씩 만들고 `specInRelease` · `specRelease` 속성을 붙인다 |
| **Stage 5 (Neo4j 재적재, 기존 데이터를 지우고 다시 씀)** | 완료. 기록된 값은 release 키를 가진 Section 14,420 (예전 형식 Section 0) · release 와 무관한 Spec 노드 131 + release 별 Spec 노드 59 · IN_RELEASE_OF 59 · **게이트 6/6 PASS** 다. 재적재 전 상태는 저장소 밖의 `ran2-neo4j-PRE-release-aware-2026-06-10.tar.gz` 로 보관했다 |
| **Stage 5 (Qdrant VDB, 이전 전환 실행 관측)** | 완료. 전체를 다시 임베딩하지 않고 필요한 청크만 더했다(재임베딩 체크리스트 0번, `docs/common/process/spectra_operations_rulebook.md` §3.6). `ran2_ts_sections` 의 기존 최신 버전 포인트 **2,504개**는 그대로 두고(`isLatest=true`, `specReleases` payload 만 갱신), 최신 버전과 내용이 다른 과거 release 본문 **2,604 청크**를 새로 임베딩했다(`releaseAware=true`). 합계 5,108 포인트이고, 당시 Qdrant 에서 센 값과 같았다 |

Qdrant 쪽 작업에 쓰는 스크립트와 리포트:

- 절 단위로 release 를 묶는 스크립트: `scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/05_parse_release_sections.py` (입력 해시로 바뀐 절만 고른다)
- 적재 스크립트: `scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/02_load_release_points.py` (적재 전에 snapshot 을 뜬다)
- 저장된 적재 검증 기록: vdb_report.json (실행 후 생성·배포 제외: `logs/common/RAN2/release-aware-migration/vdb_report.json`)은 최신층 2,573 · releaseAware 2,244 · 합계 4,817포인트와 계획 청크/고유 포인트 2,244/2,244를 기록한다. 최신층 수 유지 · 합계 일치 · 임베딩 실패 0 · 처리 수지 · releaseAware와 계획의 고유 포인트 수 일치의 5개 게이트가 모두 True다. 위 Stage 5의 2,504 + 2,604 = 5,108은 이전 전환 실행 당시 관측이며, 저장된 검증 기록과 구분한다. 이 대조는 저장 파일을 대상으로 하며 DB를 다시 실행하거나 현재 DB 상태를 측정한 결과가 아니다
- 기본 검색은 예전처럼 최신 버전만 본다(`releaseAware` 포인트를 빼는 필터). 특정 release 를 묻는 질의는 `specReleases` 필터를 쓴다

참고:

- Stage 5 의 Neo4j Section 수는 그래프 실측 14,420 으로 `parse_summary_release.json` 과 같다. `step3_validation.md` 변경 이력의 14,397 은 그 행을 적을 때의 값이다.
- `parse_summary_release.json` 은 release-aware JSON-LD(`ontology/output/tsg/RAN/formal/instances/phase-3/RAN2/release-aware/`)보다 나중에 다시 만들어졌다. 예전 기록의 void 는 173 이었다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | TS 원문 파싱 → JSON-LD 생성 → JSON-LD 검증 | [step1_ts_parsing.md](step1_ts_parsing.md) |
| Step-2 | Section · TSTable · TSFigure 노드 적재 → 계층 · 교차 참조 관계 생성 → Phase-1 Spec 노드에 절 연결(`HAS_SECTION`) | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 49개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |
| Step-8 | Entity Layer 적재 (아래 「Entity Layer」 절) | — |

TS 마다 최신 버전만 있던 때의 수치(Section 3,835 · TSTable 254 · TSFigure 545 등)는 각 Step 문서에 기록으로 남아 있다. 지금 그래프는 위 release-aware 구조다.

## CQ 검증 결과

| 항목 | 값 |
|------|-----|
| CQ 수 | 49 (41 + Step 8 의 8) |
| 결과 | 49/49 PASS (`logs/tsg/RAN/formal/RAN2/phase-3/cq_cypher_results.json`) |

release-aware 전환 뒤에는 질의 방식만 바꿨다. 특정 절을 바로 찾는 CQ 는 같은 절 번호의 가장 최신 release 를 고르고, CR 을 거치는 CQ 는 CR → release 무관 Spec → `IN_RELEASE_OF` → 최신 release Spec 순서로 따라간다. 무엇을 묻는지는 바뀌지 않았다.

## RAN2 데이터의 특징

| 항목 | 내용 |
|------|------|
| TS 수 | 14 (38.3xx + 37.324) |
| 제목(Heading) 깊이 | 1~7 (지금 파싱 결과에 7단계 절이 14개 있다) |
| ASN.1 | 38.331 에 9,681줄. 절에는 포함되지만 본문은 저장하지 않는다 |
| 제목으로 보지 않는 스타일 | `TH`, `NO`, `ZA` · `ZB` · `ZT` · `ZU` |
| Spec 번호 축약 표기 | TDoc List 엑셀에는 38.300 이 `38.3`, 38.340 이 `38.34` 로 적힌 경우가 있어 원래 번호로 맞춘다 |

## 검증 결과 해석

| 항목 | 내용 |
|------|------|
| TSFigure 수 | TS 마다 최신 버전만 있던 때 TSFigure 는 545개로, 착수 전 조사의 702개보다 적었다. 그림 캡션 형식이 조사 때 쓴 패턴과 달라서다 |
| entity 재적재 때 절 연결 | 아래 절에서 release 해소·관계 교체 규칙과 기존 적재 결과를 설명한다. |
| Step 8 CQ 의 PASS | 현행 검증기는 guard 결함이 없고 결과 행이 선언된 `expected_min_rows` 이상이면 PASS로 센다(기본값 1). guard는 CQ에 선언된 값 조건도 확인한다. P3-S8-CQ07은 LTM capability 28개를 묻고, 저장된 결과는 25개를 PASS로 기록했다. 이 CQ에는 최소 28개를 대조하는 값 조건이 선언되지 않았다 |

### Entity 재적재의 절 해소와 관계 교체

다음 수치는 기존 재적재 검증의 기록이다. 여기서 추출·적재 결과는 해당 실행을 가리키며, 이번 문서 정리에서는 DB를 재실행하지 않았다.

entity 적재 공통 코드(`scripts/common/ontology/entity_loader_common.py`)는 Qdrant payload 의 release 없는 `sectionId`를 `SectionResolver` 로 Neo4j 의 release 키 Section ID 로 바꾼 뒤 `definedInSection` 을 잇는다. 그 절 번호를 가진 가장 높은 release 의 Section 을 고르며, 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)가 release 를 정하지 않을 때 쓰는 규칙과 같다. 적재 보고서의 `links.definedInSection` 에 보낸 행 수(`requested`) · 실제로 이어진 수(`linked`) · 풀지 못한 수(`unresolved`)가 남는다. 청크의 release 가 아니라 가장 높은 release 의 절에 잇는 것이 한계다. RRCParameter 의 ASN.1 덩어리 ID(`38.331-asn1-<IE>`)는 절 번호가 아니므로, RRCParameter 는 덩어리 payload 의 `tsSectionNumber`(ASN.1 파서가 TS 제목에서 기록한 절 번호)로 `{spec}-{절 번호}` 를 만들어 같은 규칙으로 푼다.

이전 적재가 만들었지만 이번 추출에 없는 같은 클래스 노드는 지우고 `pruned` 로 센다. RAN2 Neo4j 에 다시 적재한 결과는 RRCParameter 3,067 · CapabilityItem 107 · Procedure 85 가 모두 이어졌다(`unresolved` 0).

같은 이름이 여러 절에 나올 때 대표 절을 고르는 추출기(CapabilityItem · PerformanceRequirement)는 Qdrant가 검색 결과를 반환하는 순서가 아니라 문서 순서(`document_order`)로 고른다. 적재할 때는 그 라벨 item 노드의 기존 `definedInSection` 간선을 모두 지운 뒤 다시 잇고, 지우기 · 적재 · 낡은 노드 정리를 한 트랜잭션으로 묶는다. 지운 간선 수는 `links.definedInSection` 의 `edges_replaced` 에 남는다. 그래서 다시 적재한 뒤 옛 절에 남는 낡은 간선은 0개다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN2/phase-3/
├── README.md                                    # 이 문서
├── step1_ts_parsing.md                          # Step-1 상세
├── step2_neo4j_loading.md                       # Step-2 상세
└── step3_validation.md                          # Step-3 상세

scripts/tsg/RAN/formal/RAN2/phase-3/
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
├── parsed_ts/RAN2/
│   ├── ts_{spec}_Rel-{NN}.json                  # (spec, release) 59쌍
│   └── parse_summary_release.json
└── instances/phase-3/RAN2/
    └── release-aware/                           # sections · ts_tables · ts_figures · spec_extensions

logs/tsg/RAN/formal/RAN2/phase-3/cq_test_dataset.json    # CQ 데이터셋 (49개)
logs/tsg/RAN/formal/RAN2/phase-3/cq_cypher_results.json  # CQ Cypher 검증 결과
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

예전 기록에는 이 밖에 아래 분류가 적혀 있다.

- 38.331 IE 를 RRCParameter 로 분류한 청크 2,255개 (capability 묶음 19개를 자동으로 나눔)
- 38.306 §4.x 를 CapabilityItem 으로 분류한 청크 210개 (Per-UE 92 · Per-Band 60 · Per-BC 37 · Per-FeatureSet 21)와 Neo4j 의 CapabilityItem 노드 97개

지금 RAN2 TS Qdrant 컬렉션(`ran2_ts_sections` · `ran2_ts_asn1_chunks` · `ran2_ts_capabilities` · `ran2_ts_ie_descriptions`)의 payload 에는 이 분류 값(`classType`)이 없어 청크 수를 다시 셀 수 없다. 지금 RAN2 Neo4j 의 CapabilityItem 노드는 entity 적재기가 만든 107개다.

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
Step 3: 전체 CQ 49개 검증
```

### RAN2 에 적용되는 범위

- 어떤 entity 클래스를 다루는지는 Spec 의 Step 8 §2 표를 따른다(5 RAN 이 같은 schema 를 쓰고, 인스턴스는 데이터에 따라 다르다).
- RAN2 에서 다루지 않는 entity 클래스도 같은 디렉토리에 적재 스크립트를 둔다(5 RAN 구조를 맞추기 위해). 실행하면 0건을 적재하고 건너뛴 이유(skipped_reason)를 보고한다.

### Phase-11 과의 연계

- 새 TS release 를 적재할 때 Phase-11 의 TS 파이프라인(`scripts/tsg/RAN/formal/RAN2/phase-11/pipelines/ts_pipeline.py` → `tasks/ts_entity.py`)이 TS-1(KG) · TS-2(VDB) 다음에 entity-loader 를 자동으로 실행한다.
- Phase-3 에서 Step 8 을 한 번에 실행하는 진입점: `scripts/tsg/RAN/formal/RAN2/phase-3/entity-loader/99_run_all.py`
- 실행 순서: Step 8 적재기는 Phase-7 이 만드는 Qdrant 컬렉션(`ran2_ts_sections`, `ran2_ts_asn1_chunks`)을 읽고 컬렉션이 없으면 exit 1 로 멈춘다. 그래서 처음부터 구축할 때는 Phase-7 적재 뒤에 Step 8 과 Phase-3 CQ 를 실행한다(bootstrap `scripts/common/bootstrap/stages.yaml` 의 `p3.entities` · `p3.cq` 가 Phase-7 단계 뒤에 있다).

### CQ

`logs/tsg/RAN/formal/RAN2/phase-3/cq_test_dataset.json` 에 Step 8 용 CQ 8개(P3-S8-CQ01~CQ08)를 더했다(entity 개수 / definedInSection 연결 / Feature 관계 / disjointWith / granularity 분포 / 핵심 IE 기준값 / LTM capability 28개 / Feature 22개 대조). RAN2 결과는 RRCParameter 3,067 · CapabilityItem 107 · Procedure 85 이고 셋 다 `definedInSection` 연결률 100% 다.

### 검사

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN2` 가 E-01~E-07 항목을 검사한다.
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
