# RAN5 Phase-4 Step-3: CQ Validation

## 개요

15개 Competency Question을 Cypher로 직접 검증한다. 현재 검증기는 CQ별 `expected_min_rows`와 `guard_defects`를 적용하며, 모든 CQ가 PASS이면 CLI 0, 나머지는 1을 반환한다. 쿼리 오류는 ERROR로 기록한다. 아래 표의 15/15와 KG 수치는 당시 실행 기록을 보존한다.

## CQ 데이터셋

`logs/tsg/RAN/formal/RAN5/phase-4/cq_test_dataset.json`

## CQ 결과

| CQ | 카테고리 | 질문 | 결과 | rows |
|----|---------|------|------|------|
| CQ1-1 | 변경 근거 | 특정 CR의 변경 이유(reasonForChange)는? | ✅ PASS | 1 |
| CQ1-2 | 변경 근거 | 특정 CR의 변경 요약(summaryOfChange)은? | ✅ PASS | 1 |
| CQ1-3 | 변경 근거 | 특정 CR의 미승인 영향(consequencesIfNotApproved)은? | ✅ PASS | 1 |
| CQ2-1 | Cross-Spec | 특정 CR이 영향주는 다른 Spec 목록은? | ✅ PASS | 1 |
| CQ2-2 | Cross-Spec | 특정 Spec을 수정하는 CR 중 다른 Spec에도 영향주는 CR은? | ✅ PASS | 10 |
| CQ2-3 | Cross-Spec | 특정 Spec을 영향 받는 Spec으로 참조하는 CR 목록은? | ✅ PASS | 10 |
| CQ2-4 | Cross-Spec | Cross-Spec 영향이 가장 많은 CR Top 10은? | ✅ PASS | 10 |
| CQ3-1 | CR Pack | 특정 CR Pack에 포함된 CR 목록과 변경 요약은? | ✅ PASS | 10 |
| CQ3-2 | CR Pack | 특정 Work Item 관련 CR이 속한 Pack 목록은? | ✅ PASS | 10 |
| CQ3-3 | CR Pack | 특정 TSG 회의(RAN#111)에 제출된 CR Pack 목록은? | ✅ PASS | 10 |
| CQ4-1 | 연계 분석 | 특정 Section을 수정하는 CR의 변경 이유 목록은? | ✅ PASS | 7 |
| CQ4-2 | 연계 분석 | 특정 Conclusion이 다루거나 참조하는 CR의 변경 이유와 요약은? | ✅ PASS | 3 |
| CQ4-3 | 연계 분석 | 특정 Work Item 관련 CR이 수정하는 Section 목록은? | ✅ PASS | 10 |
| CQ4-4 | 연계 분석 | 특정 회사의 CR이 영향주는 다른 Spec 목록은? | ✅ PASS | 10 |
| CQ4-5 | 연계 분석 | 특정 회의에서 Conclusion이 다루거나 참조하는 CR의 변경 요약 목록은? | ✅ PASS | 1 |

**합계: 15/15 PASS**

CQ4-2 · CQ4-5 는 결론이 다루는 Tdoc(`ABOUT_TDOC`)과 결론 본문에 적힌 Tdoc(`REFERENCES`)을 함께 따라 CR 에 닿고(`[:ABOUT_TDOC|REFERENCES]`), CR 의 개정 사슬(`REVISED_TO*0..`)에서 변경 이유 · 요약이 있는 Tdoc 을 낸다. 두 관계의 차이는 [Phase-2 Step-3](../phase-2/step3_validation.md) 의 「주의」에 있다. CQ4-5 의 회의는 RAN5#94-e 이고, 결과는 R5-221411 과 그 개정본 R5-222025 한 행이다.

## Neo4j 검증 (port 7691)

| 항목 | 수치 |
|------|------|
| CRPack 노드 | 1,430 |
| CR with reasonForChange | 29,420 |
| BELONGS_TO_CR_PACK | 29,438 |
| HAS_CR | 29,438 |
| AFFECTS_CORE_SPEC | 88 |
| AFFECTS_TEST_SPEC | 6,292 |
| AFFECTS_OM_SPEC | 1 |
| MODIFIES_SECTION | 38,324 |
| MODIFIED_BY_CR | 38,324 |
| Spec 총 수 | 169 (허브 93 = Phase-1 등 77 + Phase-4 동적 16, release-키 변형 76) |
