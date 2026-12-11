# RAN3 Phase-3: TS Structure Ontology

본문의 입력·파싱·DB·CQ 수치와 재실행 언급은 저장된 전환·검증 기록이다. 현행 재실행은 아래 실행 순서와 각 Step 문서를 따르고, 실행별 입력 범위와 결과를 함께 기록한다.

## 개요

RAN3 TS(38.4xx)에서 절(Section) 계층, 표(TSTable) · 그림(TSFigure) 정보, 절 사이 교차 참조와 다른 Spec 참조를 뽑아 Knowledge Graph 에 더한다. Phase-1 의 Spec 노드에 절을 이어 붙여, CR 이 바꾸는 Spec 과 그 Spec 의 절을 함께 따라갈 수 있게 한다.

## 목표

- **데이터**: RAN3 TS 24개 — 38.401, 38.410 ~ 38.415, 38.420 ~ 38.425, 38.455, 38.460 ~ 38.463, 38.470 ~ 38.475 (Spec §2.1)
- **핵심 기능**: 절 계층 탐색, 교차 참조 분석, CR ↔ TS 연결
- **검증 질문(CQ)**: 49개 (41개 + Step 8 Entity Layer 용 8개, `logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| TS 원문 (Word), release 별 | `data/corpus/tsg/RAN/formal/TS/RAN3/source/{spec}/Rel-{NN}/` | 대상 스펙 24개 가운데 release 폴더가 있는 23개 × Rel-15 ~ Rel-19 |

같은 `source/` 아래에 참고용 스펙 폴더(25.4xx · 36.4xx · 37.4xx · 29.1xx · 29.4xx)도 있다. 이 폴더들에는 본문 문서가 없어 파서가 (spec, release) 398쌍을 건너뛴다(`parse_summary_release.json` 의 `skipped_spec_releases`). 파서는 `source/{spec}/Rel-{NN}/`에서 release 범위를 정하고, 본문 DOCX는 해당 폴더와 대응하는 `derived/{spec}/Rel-{NN}/`에서 함께 선택한다. 같은 이름이면 `source`를 우선하며, 스펙 폴더 바로 아래 파일은 release 입력으로 읽지 않는다. `ontology/input/tsg/RAN/formal/TS/RAN3/` 은 Phase-11 TS-0 이 새 판을 내려받아 두는 자리이고, Phase-3 파서도 Phase-7 도 읽지 않는다. 지금 이 자리의 24개 폴더 가운데 8개(38.401 · 38.413 · 38.420 · 38.423 · 38.425 · 38.455 · 38.470 · 38.473)는 수집 원본의 최신 release 보다 옛 판이고, 38.475 는 원본에 `Rel-*` 디렉토리가 없어 비교할 판이 없다.

## release-aware 전환

**배경**: 예전 코퍼스는 TS 마다 **최신 버전 하나만** 갖고 있어서, "Rel-15 기준" 질문에도 최신 내용이 섞인 답이 나왔다(데이터 쪽 결함). release-aware 설계는 TS 마다 **release 별 마지막 버전**(Rel-15/16/17/18/19)을 모두 갖는다. 아래 단계는 모두 끝났다.

| 구분 | 내용 |
|------|------|
| **Stage 4 (파서 · 생성 · 검증, 기존 데이터는 그대로 둠)** | 완료. `parse_ts_docx.py` · `generate_ts_jsonld.py` · `validate_ts_jsonld.py` 를 release 별로 처리하도록 바꾸고 실행 · 검증했다(Release Integrity R1~R6 PASS). R6 은 release-aware 전환 WG에 적용하는 검사로, 다른 Spec 참조(referencesSpec)가 JSON-LD 에서 같은 release 의 Spec 노드로만 이어지는지 본다 |
| **지금 파싱 결과** | (spec, release) **115쌍** (23개 스펙 × Rel-15 ~ Rel-19 각 23), Section 16,281 · TSTable 64 · TSFigure 1,924 · 본문이 없는 절(void) 660 · 절 교차 참조(refsSection) 934 · 다른 Spec 참조(refsSpec) 1,059 (`ontology/output/tsg/RAN/formal/parsed_ts/RAN3/parse_summary_release.json`). release-aware JSON-LD 의 수도 같다 |
| **38.475 제외** | 38.475 는 입력이 초안 한 벌(`38.475-030`, v0.3.0)뿐이고 release 폴더가 없어 release-aware 데이터에서 빠졌다. 그래서 스펙은 24개가 아니라 23개다 |
| **새 ID 형식** | `sectionId = {specNumber}-{release}-{sectionNumber}` (예: `38.413-Rel-15-8.2.1`). tableId 는 `38.413-Rel-15-T8.1-1`, figureId 는 `38.401-Rel-15-F5.2-1` 꼴이다. Spec 노드는 (specNumber, release) 쌍마다 하나씩 만들고 `specInRelease` · `specRelease` 속성을 붙인다 |
| **Stage 5 (Neo4j 재적재, 기존 데이터를 지우고 다시 씀)** | 완료. 기록된 값은 release 키를 가진 Section 16,268 (예전 형식 Section 0) · release 와 무관한 Spec 노드 169 + release 별 Spec 노드 115 · IN_RELEASE_OF 115 · **게이트 6/6 PASS** 다. 재적재 전 상태는 저장소 밖의 `ran3-neo4j-PRE-release-aware-2026-06-10.tar.gz` 로 보관했다 |
| **Stage 5 (Qdrant VDB, 이전 전환 실행 관측)** | 완료. 전체를 다시 임베딩하지 않고 필요한 청크만 더했다(재임베딩 체크리스트 0번 「선별 재임베딩 먼저」, `docs/common/process/spectra_operations_rulebook.md` §3.6). `ran3_ts_sections` 의 최신 버전 포인트 **3,662개**는 다시 임베딩하지 않고 `isLatest=true` 와, 본문이 같은 release 목록 `specReleases` 를 payload 에 붙였다(목록을 갱신한 절 묶음 3,061개). 최신 버전과 본문이 다른 과거 release 본문은 **4,011 청크**를 새로 임베딩했다(`isLatest=false`, `releaseAware=true`). 합계 7,673 포인트이고, 당시 Qdrant 에서 센 값과 같았다 |

Neo4j 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)는 Section 을 지우기 전에 CR · TR · entity 에서 Section 으로 가는 관계(기록: `MODIFIES_SECTION` 8,552 · `MODIFIED_BY_CR` 8,552 · `definedInSection` 3,010)를 떠 두었다가 새 Section 에 다시 잇는다. 게이트 7개는 release 와 무관한 Spec 노드의 관계 수 유지 · 예전 형식 Section 0 · release 키 Section 존재 · IN_RELEASE_OF 존재 · 다른 Spec 참조가 모두 release 와 무관한 Spec 노드로 이어짐 · 끊긴 관계 0 · 다시 이은 관계 수가 해석한 수와 같음 이다. 지우기 직전 떠 둔 관계를 `capture.pending.json` 에도 적고, 게이트가 모두 통과하면 지운다. 삭제 뒤에 실행이 끊기면 이 파일이 남고, 다음 실행이 그 관계를 함께 다시 잇는다.

Qdrant 쪽 작업에 쓰는 스크립트와 리포트:

- 절을 release 별로 묶는 스크립트: `scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/05_parse_release_sections.py`. (spec, 절 번호)마다 release 사이의 본문 해시를 비교해, 최신 버전과 본문이 다른 묶음만 새 임베딩 대상으로 고른다
- 적재 스크립트: `scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/02_load_release_points.py`. 적재 전에 컬렉션 snapshot 을 뜬다(`--skip-snapshot` 으로 끌 수 있다). 되돌릴 때는 `releaseAware=true` 포인트를 지우고 snapshot 을 복구한다
- 저장된 적재 검증 기록: vdb_report.json (실행 후 생성·배포 제외: `logs/common/RAN3/release-aware-migration/vdb_report.json`)은 최신층 3,686 · releaseAware 3,484 · 합계 7,170포인트와 계획 청크/고유 포인트 3,484/3,484를 기록한다. 최신층 수 유지 · 합계 일치 · 임베딩 실패 0 · 처리 수지 · releaseAware와 계획의 고유 포인트 수 일치의 5개 게이트가 모두 True다. 위 Stage 5의 3,662 + 4,011 = 7,673은 이전 전환 실행 당시 관측이며, 저장된 검증 기록과 구분한다. 이 대조는 저장 파일을 대상으로 하며 DB를 다시 실행하거나 현재 DB 상태를 측정한 결과가 아니다
- 답변 파이프라인의 기본 검색은 예전처럼 최신 버전만 본다(`releaseAware=true` 포인트를 빼는 필터). 특정 release 를 묻는 질의는 `specReleases` 에 그 release 가 들어 있는 포인트를 찾는다(`scripts/capability/answer/answer_pipeline/catalog_helpers.py`)

참고:

- 전환 당시 Neo4j Section 16,268건과 후속 재파싱·재적재 기록 16,281건을 구분한다. 후속 수치와 관계 수는 [적재 안내](step2_neo4j_loading.md)에, 파싱 요약은 `parse_summary_release.json`에 있다. 각 기록의 실행 시점에 따른 수치다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | TS 원문 파싱 → JSON-LD 생성 → JSON-LD 검증 | [step1_ts_parsing.md](step1_ts_parsing.md) |
| Step-2 | release 별 Spec 노드를 만들어 Phase-1 의 Spec 노드에 잇고, Section · TSTable · TSFigure 노드와 계층 · 교차 참조 관계를 적재 | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 49개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |
| Step-8 | Entity Layer 적재 (아래 「Entity Layer」 절) | — |

TS 마다 최신 버전만 있던 때의 수치(Section 4,044 · TSTable 12 · TSFigure 498 · void 155 · refsSection 119 · refsSpec 202)는 Spec 부록 A.1.1 과 각 Step 문서에 기록으로 남아 있다. 지금 그래프는 위 release-aware 구조다.

## CQ 검증 결과

| 항목 | 값 |
|------|-----|
| CQ 수 | 49 (41 + Step 8 의 8) |
| 결과 | 49/49 PASS (`logs/tsg/RAN/formal/RAN3/phase-3/cq_cypher_results.json`) |

현행 검증기(`validation/01_validate_cq_cypher.py`)는 CQ별 최소 행 수(기본 1)와 `guard_defects`를 함께 검사한다. guard는 식별자·스키마·규격 신원과 CQ에 선언된 `nonzero_columns`·`nonnull_columns` 조건을 확인한다. 아래 저장된 Step 8 CQ에는 값 비교 조건이 선언되지 않아, 집계값 0도 행 수 기준을 충족했다. Step 8 CQ 가운데 세 개가 그렇다.

- P3-S8-CQ03 (Feature → entity 관계): Feature 22개마다 행을 돌려주지만, 결과 파일에 남은 표본 3개는 관계 수가 모두 0 이다.
- P3-S8-CQ06 (핵심 IE 4종 `CodebookConfig-r16` · `LTM-Config-r18` · `BeamFailureRecoveryConfig` · `TCI-State`): RRC IE 라서 RAN3 그래프에는 없다. 표본 3개가 모두 `found=false` 다.
- P3-S8-CQ07 (LTM capability 28개): `ltm_cap_count` 가 0 이다. 데이터셋에는 RAN3 에 CapabilityItem 을 적재하지 않는다는 근거(`absent_by_design`)가 적혀 있다.

이 세 CQ 는 WG 별로 나누지 않고 같이 쓰는 Step 8 CQ 를 그대로 가져온 것이다.

## RAN3 데이터의 특징

| 항목 | 내용 |
|------|------|
| TS 수 | 24 (38.4xx). release-aware 데이터는 38.475 를 뺀 23 |
| 제목(Heading) 깊이 | 1~5 |
| 표 | 적다. 지금 파싱 결과에서 115쌍 전체에 TSTable 64개다 |
| 작은 TS | 최신 release(Rel-19) 파싱 결과의 23개 중 13개가 Section 3~12개다. 38.463은 E1 Application Protocol(E1AP) 규격이며, Rel-17 이후 본문 이관으로 Rel-19에는 4개 Section이 남는다 |
| ASN.1 | Qdrant `ran3_ts_asn1_chunks` 의 ASN.1 청크 4,640개는 38.473 (F1AP) 1,830 · 38.423 (XnAP) 1,522 · 38.413 (NGAP) 1,288 의 세 스펙에서 나왔다 |
| 다른 Spec 참조 | 절 번호 없이 TS 번호만 적은 참조를 `referencesSpec` 으로 남긴다. JSON-LD 에서는 같은 release 의 Spec 노드로 잇고, Neo4j 적재 때는 release 를 떼어 release 와 무관한 Spec 노드에 `REFERENCES_SPEC` 으로 잇는다 |

## 검증 결과 해석

| 항목 | 내용 |
|------|------|
| 38.475 의 Neo4j · Qdrant 불일치 | Neo4j 에는 38.475 의 절이 없지만, Qdrant `ran3_ts_sections` 에는 초안에서 만든 최신 버전 포인트 26개가 남아 있다 |
| entity 재적재 때 절 연결 | 아래 절에서 release 해소·관계 교체 규칙과 기존 적재 결과를 설명한다. |
| Step 8 CQ 의 PASS | 위 「CQ 검증 결과」 대로, P3-S8-CQ03 · CQ06 · CQ07 은 저장된 실행에서 집계값 0인 행도 PASS로 기록됐다 |

### Entity 재적재의 절 해소와 관계 교체

다음 수치는 기존 재적재 검증의 기록이다. 여기서 추출·적재 결과는 해당 실행을 가리키며, 이번 문서 정리에서는 DB를 재실행하지 않았다.

entity 적재 공통 코드(`scripts/common/ontology/entity_loader_common.py`)는 Qdrant payload 의 release 없는 `sectionId`(예: `38.423-9.3.5`)를 `SectionResolver` 로 Neo4j 의 release 키 Section ID 로 바꾼 뒤 `definedInSection` 을 잇는다. 그 절 번호를 가진 가장 높은 release 의 Section 을 고르며, 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)가 release 를 정하지 않을 때 쓰는 규칙과 같다. 적재 보고서의 `links.definedInSection` 에 보낸 행 수(`requested`) · 실제로 이어진 수(`linked`) · 풀지 못한 수(`unresolved`)가 남는다. 청크의 release 가 아니라 가장 높은 release 의 절에 잇는 것이 한계다. RRCParameter 의 ASN.1 덩어리 ID 는 절 번호가 아니므로, RRCParameter 는 덩어리 payload 의 `tsSectionNumber`(ASN.1 파서가 TS 제목에서 기록한 절 번호)로 `{spec}-{절 번호}` 를 만들어 같은 규칙으로 푼다.

이전 적재가 만들었지만 이번 추출에 없는 같은 클래스 노드는 지우고 `pruned` 로 센다. RAN3 Neo4j 에 다시 적재한 결과는 RRCParameter 4,640 · Procedure 67 이 모두 이어졌다(`unresolved` 0).

같은 이름이 여러 절에 나올 때 대표 절을 고르는 추출기(CapabilityItem · PerformanceRequirement)는 Qdrant가 검색 결과를 반환하는 순서가 아니라 문서 순서(`document_order`)로 고른다. 적재할 때는 그 라벨 item 노드의 기존 `definedInSection` 간선을 모두 지운 뒤 다시 잇고, 지우기 · 적재 · 낡은 노드 정리를 한 트랜잭션으로 묶는다. 지운 간선 수는 `links.definedInSection` 의 `edges_replaced` 에 남는다. 그래서 다시 적재한 뒤 옛 절에 남는 낡은 간선은 0개다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN3/phase-3/
├── README.md                                    # 이 문서
├── step1_ts_parsing.md                          # Step-1 상세
├── step2_neo4j_loading.md                       # Step-2 상세
└── step3_validation.md                          # Step-3 상세

scripts/tsg/RAN/formal/RAN3/phase-3/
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
├── parsed_ts/RAN3/
│   ├── ts_{spec}_Rel-{NN}.json                  # (spec, release) 115쌍
│   └── parse_summary_release.json
└── instances/phase-3/RAN3/
    └── release-aware/                           # sections · ts_tables · ts_figures · spec_extensions

logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.json    # CQ 데이터셋 (49개)
logs/tsg/RAN/formal/RAN3/phase-3/cq_cypher_results.json  # CQ Cypher 검증 결과
```

`logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.dq_candidates.json` 은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/generate_candidates.py` 가 만든다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-3

# Step-1: 파싱 → JSON-LD 생성 → 검증
python3 ts-parser/parse_ts_docx.py
python3 ts-parser/generate_ts_jsonld.py
python3 ts-parser/validate_ts_jsonld.py

# Step-2: Neo4j 적재 (RAN3 Neo4j 7689 가 떠 있어야 한다. --dry-run 은 쓰지 않고 바뀔 수만 센다)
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

WG 별로 나뉘지 않는 Feature 카탈로그(`ontology/config/feature_catalog.yaml`, Feature 22개)에는 RAN3 TS 를 가리키는 항목이 없다. 이 카탈로그가 가리키는 TS 는 38.133 · 38.211 · 38.213 · 38.214 · 38.300 · 38.306 · 38.321 · 38.331 이고 38.4xx 는 하나도 없다.

예전 기록에는 `ran3_ts_asn1_chunks` 의 청크 2,995개(F1AP 1,166 · NGAP 931 · XnAP 898)를 `classType=RRCParameter` 로 분류했다고 적혀 있다. 지금 이 컬렉션은 4,640개(38.413 1,288 · 38.423 1,522 · 38.473 1,830)이고 payload 에 `classType` 값은 없다. 38.463 은 0 이다. 코퍼스의 Rel-17 이후 판은 E1AP 본문을 TS 37.483 으로 옮기고 참조 한 줄만 남겼다.

## Entity Layer (Step 8, 정규 단계)

`ontology/schema/tdoc-ontology.ttl` 3.0.0 부터 entity 클래스 5개(`RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, `ConformanceTest`)는 더 이상 Section 의 하위 클래스가 아니고 독립 클래스다. 4단 모델(Tdoc → Section → Entity → Feature) 가운데 entity 적재는 Phase-3 의 정규 단계(Step 8)가 맡는다.

`RRCParameter` 는 이름과 달리 RRC IE 뿐 아니라 NGAP(38.413) · XnAP(38.423) · F1AP(38.473) · E1AP(38.463) 같은 인터페이스 프로토콜의 ASN.1 IE 도 담는다. 클래스 이름은 그대로이고, TTL 의 label(「ASN.1 IE (RRC + interface IE)」)과 설명이 인터페이스 IE 까지 포함한다.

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

### RAN3 에 적용되는 범위

- RAN3 에서 실제로 만드는 entity 는 둘이다. `RRCParameter` 는 `ran3_ts_asn1_chunks` 에서, `Procedure` 는 `ran3_ts_sections` 의 38.401 · 38.413 · 38.423 · 38.463 · 38.473 절에서 뽑는다(`entity_loader_common.py` 의 RAN3 설정). 지금 그래프의 `definedInSection` 은 RRCParameter 4,640 · Procedure 67 이다.
- RAN3 에서 다루지 않는 entity 클래스(CapabilityItem · PerformanceRequirement · ConformanceTest)도 5 RAN 의 디렉토리 구조를 맞추려고 적재 스크립트를 둔다. 실행하면 0건을 적재하고 건너뛴 이유(`skipped_reason`)를 보고한다.

### Phase-11 과의 연계

- 새 TS release 를 적재할 때 Phase-11 의 TS 파이프라인(`scripts/tsg/RAN/formal/RAN3/phase-11/pipelines/ts_pipeline.py` → `tasks/ts_entity.py`)이 TS-1(KG) · TS-2(VDB) 다음에 entity-loader 를 자동으로 실행한다.
- Phase-3 에서 Step 8 을 한 번에 실행하는 진입점: `scripts/tsg/RAN/formal/RAN3/phase-3/entity-loader/99_run_all.py`
- 실행 순서: Step 8 적재기는 Phase-7 이 만드는 Qdrant 컬렉션(`ran3_ts_sections`, `ran3_ts_asn1_chunks`)을 읽고 컬렉션이 없으면 exit 1 로 멈춘다. 그래서 처음부터 구축할 때는 Phase-7 적재 뒤에 Step 8 과 Phase-3 CQ 를 실행한다(bootstrap `scripts/common/bootstrap/stages.yaml` 의 `p3.entities` · `p3.cq` 가 Phase-7 단계 뒤에 있다).

### CQ

`logs/tsg/RAN/formal/RAN3/phase-3/cq_test_dataset.json` 에 Step 8 용 CQ 8개(P3-S8-CQ01~CQ08)를 더했다(entity 개수 / definedInSection 연결 / Feature 관계 / disjointWith / granularity 분포 / 핵심 IE 기준값 / LTM capability 28개 / Feature 22개 대조). RAN3 결과는 RRCParameter 4,640 · Procedure 67 이고 둘 다 `definedInSection` 연결률 100% 다. CQ03 · CQ06 · CQ07 의 PASS 는 위 「CQ 검증 결과」 를 본다.

### 검사

- `scripts/common/data-integrity/audit_entity_coverage.py --ran RAN3` 가 E-01~E-07 항목을 검사한다.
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
