# 여러 WG에 걸친 검색 정책 (Cross-WG Retrieval)

> 한 기술 주제에 관한 질문이 여러 WG의 규격에 걸치면, 답변 작성 시 관련 WG의 규격을 모두 검색해야 한다. 이 문서는 해당 검색 정책의 정본이며, `CLAUDE.md`와 `system_prompt` Rule 23이 참조한다.

## 기술 주제별 필수 검색 범위

| Theme | RAN1 PHY | RAN2 MAC/RRC | RAN4 RRM perf req |
|---|---|---|---|
| BFD/BFR | 38.213 §5/§6 | 38.321 §5.17 / 38.331 / 38.306 | **38.133 §8.5** |
| Codebook (Type-II) | 38.214 §5.2.2.2 | 38.331 CodebookConfig / 38.306 | **38.133 §9** |
| TCI / beam | 38.214 §5.1.5 | 38.321 §5.18 / 38.331 / 38.306 | **38.133 §8** |
| Mobility (HO/LTM/CHO) | 38.213 §21 / 38.214 §5.2.4 | 38.300 §9.2 / 38.321 / 38.331 / 38.306 | **38.133 §6** |

## 규칙

1. **spec→collection 매핑은 단일 진입점**: `spec_registry.collection_for_spec(spec, kind)` (retrieve·generate_answer·catalog·validate 가 공유; `retrieve.get_collection_for_spec` 는 이 함수로 위임). `spec_chapter_map.yaml` 의 `wg` 필드가 1차 기준. 모듈 안 spec 번호 매핑 사본 금지.
2. **thematic retrieval seed 는 최소 2 WG spec 포함**: `test_retrieve.TestCrossWGRetrieval.test_feature_seeds_reference_only_registered_specs_and_span_wgs` 가 강제 (질문·spec 번호 리터럴 없이 Feature catalog 전수로 검사). 한 WG의 규격만 포함한 시드는 이 조건을 충족하지 않는다.
3. **새 spec 추가 시 `spec_chapter_map.yaml` 등록 의무** (`wg` + `role`). 미등록 spec 은 번호-block 규칙(`wg_number_block`)으로만 해석되며, 그것도 불가하면 catalog 결함으로 취급한다.
4. **system_prompt Rule 23 인지**: 답변 작성 시 RAN4 38.133의 관련 절을 회수했으면 인용하고, 본문을 회수하지 못했으면 "38.133 §X was not directly retrieved for this analysis"처럼 회수 여부를 밝힙니다.

## 기존 결함과 수정 후 검증 기록

Q3 표준 엔지니어 피드백의 "38.133 §8.5.1 Introduction 누락"은 RAN4 규격을 검색하지 않은 사례였다. 당시 규격→컬렉션 매핑을 코드에 고정하고 질문별 검색 시드에 다른 WG를 포함하지 않은 것이 원인이었다(D16).

수정 후 `ran4_ts_sections`의 회수 절 수는 Q1 38.133 §9 = 200 / Q2 §8 = 200 / Q3 §8.5 = 127(피드백 지적 영역) / Q4 §6 = 200이었다. 당시 통합 테스트는 11/11 PASS였다.
