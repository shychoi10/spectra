# RAN2 Phase-7: TS 절 본문 검색

RAN2 TS의 절 본문을 파싱하고 `ran2_ts_sections`에 적재합니다. 최신판 본문과 과거 release의 다른 본문을 구분해 검색할 수 있습니다. 대상 규격 목록은 파서의 `TS_SPECS`가 정하며, 실제로 읽은 판본과 파일은 각 규격의 `chunks.json`에 남습니다.

## 단계

| 단계 | 처리 | 안내 |
|---|---|---|
| Step-1 | 최신판 절 파싱과 release별 추가 적재 계획 생성 | [파싱](step1_ts_parsing.md) |
| Step-2 | 로컬 임베딩, 최신판 적재, 과거 release 본문 추가 | [적재](step2_qdrant_loading.md) |
| Step-3 | 선택한 컬렉션의 검색 결과와 CQ 조건 대조 | [검증](step3_validation.md) |

최신판 입력은 `data/corpus/tsg/RAN/formal/TS/RAN2/source/{specNumber}/Rel-{N}/`입니다. 분할 문서는 `body_parts`로 함께 읽습니다. 일반 본문 검색에서 제외한 ASN.1 정의 절과 별도 IE·capability 추출의 관계는 [추출 정책](../../../../build/standards/extraction_policy.md)을 참고합니다.

## 판본과 연결

기본 CQ 검색은 `releaseAware=true` 포인트를 제외합니다. 특정 release를 검색할 때는 `specReleases` 조건을 사용합니다. 최신판을 교체한 뒤에는 release 계획 생성과 추가 적재도 다시 실행해 두 층을 함께 맞춥니다.

Phase-7의 절 ID는 `{specNumber}-{sectionNumber}`, Phase-3의 release별 절 ID는 `{specNumber}-Rel-{N}-{sectionNumber}` 형식입니다. 두 값을 문자열로 직접 조인하는 대신 규격·절 번호·release를 대조합니다.

공통 분류기 `scripts/tsg/RAN/formal/common/classification/classify_procedures.py`는 원문 전체·제목·판본이 검토 기록과 일치하는 개별 절차에 `classType=Procedure`를 부여합니다. 기본 적재와 별도로 실행하며, 현재 PC의 원문에 맞는 검토 기록을 준비한 뒤 조회 결과를 확인하고 적용합니다.

## 실행과 확인

각 Step의 입력과 자원 상태를 확인한 뒤 순서대로 실행합니다. 파서는 파일을, 적재기는 Qdrant를 변경합니다. 현재 PC의 청크 수와 판본은 자신의 파싱 요약·적재 리포트·CQ 결과에서 확인합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/01_parse_ts_sections.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/05_parse_release_sections.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/02_load_release_points.py --resume
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/validation/01_validate_search.py
```

`--resume`은 기존 ID를 건너뛰므로 같은 ID의 본문 변경에는 교체 절차가 필요합니다. 교체 옵션과 백업 시점은 [적재 안내](step2_qdrant_loading.md)에서 확인합니다. 설계 배경은 [설계 문서](design-spec/tdoc_vectordb_specs%28TS%29.md)에 있습니다.
