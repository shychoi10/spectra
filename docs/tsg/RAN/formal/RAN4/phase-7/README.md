# RAN4 Phase-7: TS 절 본문 검색

RAN4 TS의 절 본문을 파싱해 `ran4_ts_sections`에 적재합니다. 대상 규격은 파서의 `TS_SPECS`가 정하며 실제 입력 판본·파일은 규격별 `chunks.json`에 남습니다. 자신의 업무 범위와 대상 규격을 먼저 대조합니다.

| 단계 | 처리 | 안내 |
|---|---|---|
| Step-1 | 최신 release의 본문 파싱과 과거 release 추가 계획 생성 | [파싱](step1_ts_parsing.md) |
| Step-2 | 로컬 임베딩과 최신·과거 release 포인트 적재 | [적재](step2_qdrant_loading.md) |
| Step-3 | 검색 결과와 CQ 조건 대조 | [검증](step3_validation.md) |

입력은 `data/corpus/tsg/RAN/formal/TS/RAN4/source/{specNumber}/Rel-{N}/`입니다. 절 번호·중복 번호·판본을 함께 보존하며, 기본 검색은 최신층을 사용합니다. 특정 release의 조회에는 `specReleases` 필터가 필요합니다.

Phase-7 절 ID와 Phase-3 release별 절 ID는 형식이 다릅니다. 규격·절 번호·release를 대조해 연결합니다. 규격 목록 기반의 별도 분류기는 `classType`에 RF 성능 요구사항(`PerformanceRequirement`)과 적합성 시험(`ConformanceTest`)을 부여합니다. 일반 본문 적재와 구분해 필요한 분류 범위를 검토합니다.

## 실행

각 단계의 입력과 자원 상태를 확인한 뒤 실행합니다. 파싱 요약·적재 리포트·CQ 결과는 자신의 PC에서 생성한 범위를 기준으로 확인합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/ts-parser/01_parse_ts_sections.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/ts-parser/05_parse_release_sections.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/qdrant/02_load_release_points.py --resume
python3 -B scripts/tsg/RAN/formal/RAN4/phase-7/validation/01_validate_search.py
```

기존 ID의 본문 변경과 컬렉션 교체는 [적재 안내](step2_qdrant_loading.md)를 따릅니다. 설계 배경은 [설계 문서](design-spec/tdoc_vectordb_specs%28TS%29.md)에 있습니다.
