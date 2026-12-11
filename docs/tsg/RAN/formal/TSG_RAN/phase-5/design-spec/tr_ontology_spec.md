# phase-5: TSG_RAN TR Ontology — 공유 온톨로지 재사용 + TR 메타데이터 적재 (TR)

이 문서의 건수는 개발 당시 입력과 측정 결과입니다. 각 PC에서는 선택한 TR로
구축하며, 현재 입력·실행 절차는 [Phase-5 안내](../README.md)를 따릅니다.

## Step 1: Domain과 Scope 결정

### 1.1 Domain

**TSG_RAN Plenary study Technical Report(TR, 38.8xx/38.9xx) 문서의 release/status 메타데이터**를 NR 5 WG(RAN1~5)와 동급의 6번째 타깃으로 KG에 적재한다.

### 1.2 Scope (RAN1~5와의 결정적 차이)

기존 공유 온톨로지(`ontology/schema/tdoc-ontology.ttl`)의 `TechnicalReport`/`Release` 클래스와 `TARGET_RELEASE` 관계를 재사용한다. 이 문서는 **공유 스키마의 적용 범위, 생성할 인스턴스, 근거 기반 TRImpact 후보 판정 규칙**을 정의한다. 절 본문은 Phase-9 Qdrant가 보관한다.

> RAN1~5는 Phase-1~11 전체를 갖는 WG이지만, TSG_RAN은 **Phase-5(TR→KG 메타데이터) + Phase-9(TR 본문→VDB)만** 구축한다. 12-phase WG가 아니다.

### 1.3 데이터 소스

| 단계 | 경로 | 산출 |
| --- | --- | --- |
| source | `data/corpus/tsg/RAN/formal/TR/TSG_RAN/source` | 원본 20 (zip 10 · doc 3 · docx 7) |
| derived | `data/corpus/tsg/RAN/formal/TR/TSG_RAN/derived` | 해제본 13 (doc 3 · docx 10) |
| parse 입력 | `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` | docx 10 |

---

## Step 2: 인스턴스화 엔티티 (공유 온톨로지의 subset)

Neo4j 인스턴스(컨테이너 `neo4j-tdoc-tsgran`, bolt 7692)에 생성되는 노드/관계는 다음으로 **한정**된다(전부 공유 온톨로지 재사용, 신규 스키마 없음).

| 요소 | 출처 클래스/관계 | 인스턴스 수 (저장된 실측) |
| --- | --- | --- |
| `TechnicalReport` | 공유 온톨로지 클래스 | 10 |
| `Release` | 공유 온톨로지 클래스 | 7 (Rel-14~20) |
| `TARGET_RELEASE` (TR→Release) | 공유 온톨로지 관계 | 10 |
| `TRImpact` | 공유 온톨로지 클래스 (grounded, §3.2) | 121 |
| `Spec` (추상 허브) | 공유 온톨로지 클래스 (specNumber-only) | 45 |
| `HAS_TR_IMPACT`/`IMPACT_OF_TR` (TR↔TRImpact) | 공유 온톨로지 관계 | 121 / 121 |
| `CANDIDATE_IMPACTS_SPEC` (TRImpact→Spec) | 공유 온톨로지 후보 관계 | 121 |

- 핵심 속성: `trNumber`(예 `38.811`), `trTitle`, `trVersion`, `trStatus`, `scope` · `conclusions`. release 는 속성이 아니라 `TARGET_RELEASE` 관계로 잇는다.
- `trNumber`가 KG↔VDB join 키다(아래 §4).

---

## Step 3: Section 생략 + grounded TRImpact (근거 명시)

### 3.1 Section 노드 미생성

절 본문 텍스트는 **Qdrant `tsgran_tr_sections`**(Phase-9)에 적재되므로, KG에는 `Section` 노드를 만들지 않는다. KG↔VDB 조인은 절 단위가 아니라 **TR-number 단위**로 이뤄진다. (RAN1~5는 TS에 한해 Section 노드를 KG에 두지만, 본 타깃은 TR 본문을 VDB 단일 저장소로 둔다.)

### 3.2 grounded TRImpact 레이어 (고정 규칙·corpus 근거)

`HAS_TR_IMPACT`/`CANDIDATE_IMPACTS_SPEC`/`TRImpact`는 corpus 근거에 고정 규칙을 적용해 **생성한다.** 후보 생성 경로는 의미검색(임베딩만) → `05_adjudicate_grounded_impact.py`의 manifest·원본 팩 해시 확인 및 규칙 판정 → 스크립트 적재다. 판정 시 런타임 LLM 호출은 0이다.

**두-홉 corpus grounding ([AGENTS.md §0.5](../../../../../../../AGENTS.md)):**

1. **Stage A (`03`, `04`는 별도 진단)** — 각 TR의 자체 impact/conclusion 절을 의미검색으로 검색하고(score-bearing), 그 절 텍스트를 5개 `ran{N}_ts_sections` 컬렉션(cross-WG, `isLatest`)에 다시 질의해 후보 TS 절(cosine score + chunkId)을 결정적으로 집계한다(cutoff 없음).
2. **Stage B (`05`, 고정 규칙)** — 판정 점수는 03 이 적은 z = (cosine − 귀무 평균) / 귀무 표준편차 다. 귀무는 질의 × 컬렉션마다 그 컬렉션의 결정적 isLatest 표본(id 순 앞 1,000)에 대한 코사인 분포다 — 코사인의 기준선이 질의마다 다르므로 고정 하한은 TR 사이에서 공정하지 않다. (wg,spec) 클러스터별 최상위 non-generic 절을 기준 절(anchor)로 선택해 `(convergence≥2 distinct driving TR impact 절 & z≥Φ⁻¹(1−1/√M)) OR anchor.z≥Φ⁻¹(1−1/M)`일 때 주제 관련 후보를 채택한다. M 은 한 질의가 훑는 isLatest 청크 수(팩의 `method.nullModel.familySize`)다. 두 기준은 후보를 선택하는 고정 휴리스틱이며, 다중 절의 상관과 전체 검색의 오류율은 별도 교정·검증 대상이다. Scope/General/Abbreviations/Definitions/References/Introduction/Foreword/Void/Editor's note 등 generic-framing 절은 anchor에서 배제(content 절은 배제 안 함). framing 절 점수를 귀무로 쓰지 않는 까닭: Scope 절은 연구 주제를 요약하므로 내용 절보다 높게 매칭된다(AUC 0.45). 승인 전(Draft) TR 은 대상 spec 의 corpus 판본이 모두 연구 release 보다 앞서면 판정하지 않는다 — 지금 입력 TR 은 10종 모두 승인 판본(`trStatus` = Completed)이라 이 조건에 걸리는 TR 이 없다. 38.914 도 20.0.0 판본으로 판정 대상이다.
3. **Stage C (`06`/`neo4j/02`)** — 엣지를 기존 TRImpact 스키마로 직렬화하고(provenance=`sourceTrSectionId`/`targetChunkId`/`cosineScore`/`confidence`는 `impactDescription`에 보존하고, `evidencePath`/`evidenceSha256`/`evidenceLocator`로 원시 mapping 행을 식별), 7692에 Phase-3 Spec 노드가 없으므로 영향 spec마다 규격 번호만 저장한 Spec 노드(`specNumber`-only, v4.1 hybrid 허브 설계 정합)를 MERGE한 뒤 적재한다.

**`impactType` = `TopicalCandidate`** — Stage A의 두 번째 홉이 *기존* 최신 TS 절과 매칭되므로 주제 관련성을 검색 점수로 평가하며, 신설/개정 같은 편집 결과(NewTS/NewSection/ExtendSection)는 관찰 불가다. 따라서 SHACL enum을 강제하지 않고 free-string으로 정직하게 표기한다(과장 금지, §0.5). `impactsSection`은 7692에 Section 노드가 없고 정확한 편집지점이 미증명이라 생성하지 않으며(undetermined), anchor 절 문자열은 `affectedSection`에 보존한다.

실측 산출: TRImpact 121(10 TR) / 규격 번호만 저장한 Spec 노드 45 / `CANDIDATE_IMPACTS_SPEC` 121 / orphan 0. 판정 규칙·점수 하한의 측정 근거와 TR별 관계는 `logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/_adjudication_report.md` (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/_adjudication_report.md`)에 기록한다.

RAN1~5의 185개 원래 주장은 원문 근거별로 검토하며, 인과 반영을 확인한 주장에는 확정 관계를, 나머지에는 후보와 판정 근거를 연결한다. TSG_RAN의 121개는 `evidenceStatus=pending`, `assessmentMethod=two_hop_topical_candidate_pending_source_disposition`인 검색 후보로 보존한다. 각 후보의 SHA와 JSON pointer는 기존 검색 점수·대상·설명을 그대로 추적한다.

**기존 후보 정합화:** `06_generate_grounded_jsonld.py --qualify-archived-candidates`는 저장된 mapping의 후보에 원시 mapping SHA를 기록해 후보 JSON-LD로 재직렬화한다. 새 검색 실행은 기본 경로에서 완료된 manifest와 전수 팩 SHA를 확인한다. `02_load_grounded_impact.py`는 현재 mapping과 JSON-LD의 전수 동일성을 확인하고, 복구 preimage를 기록한 뒤 단일 트랜잭션으로 소유 관계를 갱신한다. 원문 채택 검증을 통과한 인과 주장만 core의 `IMPACTS_SPEC`/역관계를 사용한다. 입력 SHA·변경 전 상태·재조회 결과 기록은 `logs/common/TSG_RAN/verification/ontology-system-review/topical_reconciliation.json`이다.

---

## Step 4: release/status 도출 규칙 (cover-page aware)

- 표지에서 읽은 판본과 Release를 우선합니다. 표지에 해당 값이 없으면 파일명에서 읽은 값을 유지합니다.
- 표지와 파일명 모두에서 Release를 찾지 못했을 때 판본의 major가 양수이면 Release로 보완합니다. major가 0인 초안은 판본만으로 Release를 정하지 않습니다.
- 실측 매핑: 38.805=Rel-14(유일 pre-NR) / 38.811=Rel-15 / 38.807=Rel-16 / 38.845=Rel-17 / 38.848·38.882·38.893=Rel-18 / 38.912·38.913=Rel-19 / **38.914=Rel-20(6G)**. 입력 10종 모두 승인 판본이라 Draft 는 0이다.

---

## Step 5: 검증 (Phase-9에서 수행)

- KG↔VDB 교차검증: Neo4j `TechnicalReport.trNumber` 집합(10) == Qdrant distinct `trNumber` 집합(10), 대칭차 0 → `scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py`.
- 본 spec의 인스턴스 수치는 당시 cypher-shell 직접 측정 기록이다. 상세 [../README.md](../README.md), [../step2_neo4j_loading.md](../step2_neo4j_loading.md).
