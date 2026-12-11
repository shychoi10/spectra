# docs/tsg/build/known-limitations/ — 원본 제약과 평가·운영 방침

이 폴더에는 데이터 구축에서 확인한 원본 제약, 평가 조건과 운영 결정을 적는다.
각 문서는 다음 세 가지를 함께 설명한다.

1. 확인한 입력·출력과 조사 범위.
2. 시도한 처리 방법과 그 결과.
3. 현재 적용 방법과 다시 검토할 조건.

한계가 걸리는 범위에 따라 적는 곳이 다르다.

| 한계가 걸리는 범위 | 적는 곳 |
|---|---|
| 한 WG 의 한 Phase | 그 Phase 의 문서 폴더. 예: RAN5 Phase-4 의 CR 필드가 없는 문제는 [`../../RAN/formal/RAN5/phase-4/known_limit.md`](../../RAN/formal/RAN5/phase-4/known_limit.md) |
| 데이터 구축 전체 | 이 폴더 |
| 두 가지 이상의 작업 | `docs/common/` |
| 질의응답 | `docs/capability/answer/` |

같은 `docs/tsg/build/` 아래 다른 폴더와는 이렇게 나눈다. `../standards/` 는 산출물의 모양을,
`../process/`는 작업 순서를, `../improvement-plans/`는 앞으로 바꿀 것을 적는다. 이 폴더는 확인한
제약과 운영 결정을 다룬다.

이 폴더의 파일은 모두 아래 표에 적는다. 표에 없는 파일이 폴더에 있으면 표를 고쳐야 한다.

## 문서 목록

| 파일 | 다루는 내용 | 적용 방법 |
|---|---|---|
| `README.md` | (이 안내 문서) | — |
| [`vdb_semantic_search_evaluation.md`](vdb_semantic_search_evaluation.md) | Phase-6/8의 기대 문서 선정과 본문 검색 평가 조건 | 기존 수치를 선정 조건과 함께 보존하고 새 평가는 정답·근거를 독립적으로 고정한다 |
| [`p6_p8_scope_boundary.md`](p6_p8_scope_boundary.md) | Phase-6(TDoc VectorDB)과 Phase-8(CR VectorDB)이 적재하는 문서의 범위가 서로 나뉘어 있다 | 경계를 없애지 않고, 각 Phase 의 적재 범위를 유지한다 |
| [`reranker_decision.md`](reranker_decision.md) | 검색 결과 재정렬의 과거 비교에서 개선 1건·회귀 22건 기록 | 과거 비교와 현행 설정을 구분한다. 현재 Phase-8은 켜짐, Phase-7/9는 꺼짐이다 |
| [`external_data_defects.md`](external_data_defects.md) | 3GPP 가 낸 원본 데이터 자체의 결함 35건 — Phase-0 수집 6건(암호화 · 손상 · 빈 파일 · 미발행), RAN4 의장 보고서 초안 18건, 문서 목록에서 자기 자신을 개정 원본으로 적은 문서 11건 | 원본 상태와 자기참조 표기를 보존하고 목록으로 관리한다. draft 보고서는 해당 CQ에서 N/A로 처리한다. |

## 이 폴더에 두지 않는 것

- 아직 시도하지 않았거나 고칠 계획이 있는 것 → [`../improvement-plans/`](../improvement-plans/)
- 한 WG 의 한 Phase 에만 걸리는 한계 → 그 Phase 의 문서 폴더
- 두 가지 이상의 작업에 걸리는 한계 → `docs/common/`
