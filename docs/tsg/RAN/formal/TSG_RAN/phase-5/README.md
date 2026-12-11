# TSG_RAN Phase-5: TR Ontology Construction

## 개요

TSG_RAN 총회(plenary)가 직접 만드는 연구 보고서(study Technical Report) 10종(38.8xx · 38.9xx)에서 문서 정보를 뽑아 TSG_RAN 전용 Neo4j(bolt **7692**, 컨테이너 `neo4j-tdoc-tsgran`)에 넣는다. 인스턴스와 스크립트는 TSG_RAN 만 따로 쓴다.

> 이 Phase 가 다루는 것은 TSG_RAN 의 **TR**(연구 보고서)이다. TSG_RAN 총회의 작업 항목 문서(RP-WID)와는 다른 문서다.

## 범위

TSG_RAN 은 Phase-5 와 Phase-9 두 단계만 만든다.

- **Phase-5(이 문서)**: TR 문서 정보 → Neo4j (`TechnicalReport` · `Release` · `TRImpact` · 영향받은 `Spec`).
- **Phase-9**: TR 절 본문 → Qdrant(`tsgran_tr_sections`), 검색 검증, Neo4j 와 Qdrant 의 TR 목록 대조. [Phase-9 README](../phase-9/README.md) 참조.

주요 산출물:

- `TRImpact`는 TR 절과 TS 절의 의미검색 근거를 연결한 **주제 관련 후보**다. 원문 반영 검증을 거친 인과 주장은 별도로 구분한다(아래 「TR 관련 TS 후보 판정」).
- TR 절 본문은 Phase-9 Qdrant 가 보관하며, Neo4j 와 Qdrant 는 `trNumber` 로 잇는다.

## 데이터 소스

| 단계 | 경로 | 내용 |
|------|------|------|
| 원본 | `data/corpus/tsg/RAN/formal/TR/TSG_RAN/source/{trNumber}/` | TR 10종, 파일 20개 (zip 10 · doc 3 · docx 7) |
| 압축 해제 · 변환 | `data/corpus/tsg/RAN/formal/TR/TSG_RAN/derived/{trNumber}/` | 파일 13개 (doc 3 · docx 10) |
| 파서 입력 | `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` | TR 마다 docx 1개, 모두 10개 |

파서 입력의 판본은 38.805 `e00` · 38.807 `g10` · 38.811 `f40` · 38.845 `h00` · 38.848 / 38.882 / 38.893 `i00` · 38.912 / 38.913 `j00` · 38.914 `k00` 이다.

## 작업 단계

```
TSG_RAN Phase-5: TR Ontology Construction
├── Step-1: TR 파싱과 JSON-LD 생성
│   ├── 1-1: TR 문서 정보 파싱 (표지의 판본 번호로 release 판정)
│   └── 1-2: TechnicalReport JSON-LD 생성
│
├── Step-2: Neo4j 적재 (bolt 7692)
│   ├── 2-1: TechnicalReport 노드
│   └── 2-2: Release 노드 + TARGET_RELEASE 관계
│
└── Step-3: TR 관련 TS 후보 판정 (TRImpact)
    ├── A: TR 의 영향 · 결론 절을 의미검색으로 찾고, 그 절로 다시 TS 절을 찾는다
    ├── B: 후보 TS 마다 채택 여부 판정
    └── C: TRImpact 와 영향받은 Spec 을 JSON-LD 로 만들어 Neo4j 7692 에 적재
```

## 문서 구조

```
docs/tsg/RAN/formal/TSG_RAN/phase-5/
├── README.md                  # 이 문서
├── step1_tr_parsing.md        # Step-1 상세 (문서 정보 파싱 + JSON-LD)
├── step2_neo4j_loading.md     # Step-2 상세 (Neo4j 7692 적재)
└── design-spec/
    └── tr_ontology_spec.md    # 설계 문서 (공용 온톨로지 재사용 · 만드는 범위 · TRImpact 판정 규칙)

scripts/tsg/RAN/formal/TSG_RAN/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py             # TR 문서 정보 파싱
│   ├── 02_generate_tr_jsonld.py        # TechnicalReport JSON-LD
│   ├── 03_build_impact_evidence.py     # Stage A: TR 절 → TS 절 의미검색
│   ├── 04_cluster_impact_candidates.py # Stage A: 후보를 spec 별로 모음
│   ├── 05_adjudicate_grounded_impact.py# Stage B: 채택 여부 판정
│   └── 06_generate_grounded_jsonld.py  # Stage C: TRImpact · Spec JSON-LD
└── neo4j/
    ├── 01_load_tr_ontology.py          # TechnicalReport · Release 적재
    ├── 02_load_grounded_impact.py      # TRImpact · Spec 적재
    └── docker-compose.yml              # neo4j-tdoc-tsgran (bolt 7692 / http 7479)

ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/
├── tr_ontology.jsonld          # TechnicalReport 10개
└── tr_grounded_impact.jsonld   # TRImpact + 영향받은 Spec
```

## 주요 수치

아래 수치와 적재 이력은 저장된 실행 기록의 관측이다. 현재 저장소의 실제 내용은 적재기 검증과 Phase-9 교차검증으로 대조한다.

디스크의 TRImpact JSON-LD 와 Neo4j 7692 의 TRImpact · Spec 은 같은 집합이다. 적재기 `02_load_grounded_impact.py` 의 verify 가 두 쪽의 TRImpact 집합과 Spec 집합이 같은지 검사한다. 앞선 판정 결과로 적재한 TRImpact 가운데 지금 디스크에 없는 18개와, 그것들에만 이어졌던 규격 번호만 저장한 Spec 노드 3개(38.101-2 · 38.101-3 · 38.521-3)는 지우고 다시 적재했다. 지우기 전 상태는 `logs/tsg/RAN/formal/TSG_RAN/phase-5/trimpact-reload/neo4j_layer_before_reload.json` 에 남겼다.

| 항목 | 값 |
|------|-----|
| TechnicalReport | 10 |
| Release | 7 (Rel-14 ~ Rel-20) |
| TARGET_RELEASE | 10 |
| Draft 상태 TR (`trStatus`) | 0 |
| Section 노드 | 0 (만들지 않음, 절 본문은 Phase-9 Qdrant) |
| TRImpact | 121 (TR 10종 모두) |
| 영향받은 Spec | 45 (RAN1 4 · RAN2 6 · RAN3 9 · RAN4 17 · RAN5 9) |
| Spec 과 이어지지 않은 TRImpact | 0 |

TR 별 TRImpact 수:

| TR | TRImpact |
|----|-----|
| 38.805 | 12 |
| 38.807 | 12 |
| 38.811 | 32 |
| 38.845 | 15 |
| 38.848 | 10 |
| 38.882 | 8 |
| 38.893 | 7 |
| 38.912 | 9 |
| 38.913 | 5 |
| 38.914 | 11 |

### TR 목록

| TR | 판본 | Release | 상태 | 주제 |
|----|------|---------|------|------|
| 38.805 | 14.0.0 | Rel-14 | Completed | NR 60 GHz 비면허 대역 (수집 TR 중 Rel-14 판본) |
| 38.811 | 15.4.0 | Rel-15 | Completed | NR 비지상망(NTN) 지원 |
| 38.807 | 16.1.0 | Rel-16 | Completed | 52.6 GHz 초과 NR 요구사항 |
| 38.845 | 17.0.0 | Rel-17 | Completed | 커버리지 안 · 일부 · 밖 NR 측위 사용 사례 |
| 38.848 | 18.0.0 | Rel-18 | Completed | RAN 의 Ambient IoT |
| 38.882 | 18.0.0 | Rel-18 | Completed | NR NTN 에서 망이 확인한 단말 위치 |
| 38.893 | 18.0.0 | Rel-18 | Completed | NR 대역 안 지역별 부분 대역 단말 지원 |
| 38.912 | 19.0.0 | Rel-19 | Completed | NR 접속 기술 |
| 38.913 | 19.0.0 | Rel-19 | Completed | 차세대 접속 기술 시나리오와 요구사항 |
| 38.914 | 20.0.0 | Rel-20 | Completed | 6G 시나리오와 요구사항 |

## 핵심 설계 결정

### TR 관련 TS 후보 판정 (TRImpact)

TRImpact 도 사람이 손으로 만들지 않는다. 「이 TR 이 어느 TS 의 어느 절과 관련되는가」는 판단이 필요한 일이지만, 그 판단은 corpus에서 검색한 절과 검색 점수를 입력으로 삼는다. 검색은 스크립트(임베딩만 사용)가, 판정 규칙 적용은 `05_adjudicate_grounded_impact.py` 가, 적재는 스크립트가 맡는다.

1. **Stage A** — TR마다 영향·결론을 다루는 절을 의미검색으로 찾는다(점수 포함). 그 절 텍스트로 다시 5개 `ran{N}_ts_sections` 컬렉션의 최신 판본(`isLatest`)을 검색해 후보 TS 절(코사인 점수 + chunkId)을 얻는다.
2. **Stage B** — 점수는 코사인 그대로가 아니라 z 점수로 쓴다. 03 이 질의 · 컬렉션마다 ID 순 앞 1,000개 최신 판본 청크를 결정적으로 골라 코사인 평균과 표준편차를 재고 후보마다 z 를 적는다. 질의마다 코사인 기준선이 0.48~0.53 으로 달라, 코사인에 고정 하한을 두면 기준선이 낮은 TR 의 후보가 떨어지기 때문이다.
   - spec 마다 Scope · General · References 같은 틀 절을 뺀 가장 높은 절을 대표 절로 삼는다.
   - 다음 둘 중 하나를 만족해야 채택한다. M 은 한 질의가 훑는 최신 판본 청크 수이며, 저장된 실행에서는 53,523이었다.
     - 서로 다른 TR 절 2개 이상에서 해당 spec의 후보 절을 찾고, 각 후보의 z가 Φ⁻¹(1−1/√M) 이상이다. 해당 실행의 하한은 2.6258이었다.
     - 대표 절의 z ≥ Φ⁻¹(1−1/M). 해당 실행의 하한은 4.1232였다.
   - 상태가 Draft 인 TR 은 후보 spec 의 corpus 판본이 모두 그 TR 의 release 보다 앞서면 판정하지 않는다. 기록된 입력 10종은 모두 Completed여서 이 규칙에 걸린 TR 은 없었다.
3. **Stage C** — 채택한 결과를 기존 TRImpact 스키마로 만든다. 근거(TR 절 → TS 절, 코사인, z, 수렴 수)는 새 속성 없이 `impactDescription` 에 적는다. 7692 에는 Phase-3 Spec 노드가 없어서 영향받은 spec 마다 번호만 가진 Spec 노드를 MERGE 한 뒤 연결한다.

`impactType` 은 모두 **`TopicalCandidate`** 다. 찾은 것은 *이미 있는* 최신 TS 절과의 주제 관련성뿐이고, 그 TR 때문에 TS 가 새로 생겼는지 · 절이 늘었는지는 이 방법으로 알 수 없기 때문이다. 같은 이유로 `impactsSection` 은 만들지 않는다. 판정 기록은 `logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/_adjudication_report.md` (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/_adjudication_report.md`) 에 있다.

### Neo4j 와 Qdrant 는 trNumber 로 잇는다

TR 절 본문은 Phase-9 Qdrant(`tsgran_tr_sections`)에 있고, Neo4j 에는 문서 단위 `TechnicalReport` 만 둔다. 두 곳의 `trNumber` 집합(10종)이 같은지는 `scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py` 로 확인한다. 저장된 대조 기록에서 두 집합은 같았다.

### 표지 판본 번호로 release 판정

표지에 「(Release N)」 줄이 없고 파일명 코드로도 release 를 못 읽으면 판본 번호의 첫 자리(major)를 release 로 본다. major 가 0 이면 아직 승인 전이라 상태를 Draft 로 두고, 그 외는 Completed 로 둔다. 지금 입력 10종은 모두 major 가 1 이상이다.

### trTitle 띄어쓰기 누락 (38.882 / 38.893)

38.882 의 「verifiedUE」, 38.893 의 「subsetsof」는 원본 docx 에서 글자 묶음(text run) 경계에 공백이 없어서 생긴 것이다. Phase-9 임베딩 입력은 `trTitle` 접두부도 포함하므로 검색 표현에 반영된다. 실제 검색 품질에 미치는 크기는 별도 측정 대상이다. 공백을 추측해 넣으면 「NR」 · 「5G」 · camelCase 이름을 망가뜨릴 수 있어 넣지 않는다.

## 관련 문서

- [설계 문서: TR Ontology](design-spec/tr_ontology_spec.md)
- [Step-1: TR Parsing](step1_tr_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [Phase-9: TR Section VectorDB + 검증](../phase-9/README.md)

현재 121개 TopicalCandidate는 `CANDIDATE_IMPACTS_SPEC`으로 45개 Spec 노드에 연결되며, `evidenceStatus=pending`과 원시 mapping의 SHA·JSON pointer를 갖는다. 검색 후보의 원래 점수와 provenance를 보존하고, core 7의 확정 인과 관계는 원문 반영 검증을 거친 주장에 사용한다. 현재 후보·원문 해시·적재 결과의 대조 기록: `logs/common/TSG_RAN/verification/ontology-system-review/topical_reconciliation.json`.
