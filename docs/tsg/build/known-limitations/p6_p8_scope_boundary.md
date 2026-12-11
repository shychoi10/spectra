# P6 ↔ P8 범위 경계

> 배경: RAN4 Phase-8 CQ가 meeting dir의 Draft CR을 expected로 지정했으나 P8 아키텍처상 적재 대상 아님 (`ontology/input/tsg/RAN/formal/CR/RAN4/`에 없음)

## 요약

| Phase | 대상 | 입력 경로 | 파일명 형식 |
|-------|------|----------|-----------|
| P6 TDoc VDB | 파서의 입력 조건을 만족하는 회의 제출 TDoc (discussion/CR/draftCR/LS/report) | `data/corpus/tsg/RAN/formal/meetings/{WG}/derived/{meeting}/Docs/` | `R4-2522805 ....docx` (자유 형식) |
| P8 CR VDB | CR-pack에서 Phase-4 입력으로 선택한 CR | `data/corpus/tsg/RAN/formal/change-requests/{WG}/derived/Rel-*/TSG/RP-*/` | `38133_CR6278_(Rel-19)_R4-2522251.docx` (표준 형식) |

## 3GPP 워크플로우 기준 구분

다음은 승인 CR의 일반적인 흐름이다. 실제 P8 입력 범위는 아래 입력·출처 계약으로 확인한다.

```
[1] meeting에 draftCR tdoc 제출     ← P6 적재
    ↓ 검토/승인
[2] 해당 회의에서 승인된 CR만 CR-pack 번들로 취합
    ↓ RP 승인 절차
[3] CR-pack에 포함된 formal CR        ← P8 적재
```

**P6**: 회의에 제출된 문서를 대상으로 하며, CR과 Draft CR도 해당 유형의 파서로 처리한다.
기본 Word 파싱 경로는 DOCX/DOCM 입력, WG 문서 번호, KG 식별자와 문서 소유권을 확인한다.
따라서 회의에 제출됐다는 사실만으로 모든 파일이 적재되는 것은 아니다. 다른 입력 형식의 보충
처리는 해당 WG의 Phase-6 입력 계약을 따른다.
Draft CR을 찾을 때는 P6(`ran4_tdoc_chunks`)를 조회한다. `type`은 문서 목록에서 가져온 유형을 우선 사용하므로,
먼저 해당 문서의 실제 payload 값을 확인하고 필터를 지정한다. 본문 파서의 분류 이름과 구분한다.

**P8**: CR-pack에서 온 문서를 Phase-4 입력 기록과 연결해 처리한다. 식별자는 Phase-4 기록을 우선 사용하며,
기록이 없는 파일은 `{specNumber}_CR{crNumber}_(Rel-N)_R4-XXX` 파일명 패턴으로 읽는다.
입력 범위와 출처 기록이 문서 선택의 기준이며, 파일명 일치만으로 승인 상태를 판정하지 않는다.
[CR 수집 안내](../phase-0/step_2_change_requests.md#데이터-위치)에 기록된 기존 수집본에는 미승인 CR의 묶음도 있으며,
압축 해제는 `TSG/`의 ZIP 전체를 대상으로 한다. CR-pack에 있다는 사실만으로 승인 상태를 확정하지 않는다.

## 왜 통합하지 않는가

| 통합 방식 | 단점 |
|----------|------|
| P8 parser를 meeting dir까지 확장 | P6와 중복되는 문서의 식별·출처 관리와 CR 번호·판본 검증이 추가로 필요 |
| P6에서 CR-pack 처리 | P6 범위가 meeting 단위로 한정됨. CR-pack은 RP 총회 문서에서 수집한 묶음 |

현 분리는 회의 제출 문서와 CR-pack의 입력·출처를 구분하며, 각 Phase의 명세와 구현 계약을 따른다.

## CQ 데이터셋 expected_tdocs 선정 규칙

CQ 데이터셋 작성 시 expected_tdocs 선정 기준:

- **P6 (TDoc CQ)**: 해당 WG의 입력 조건을 만족하고 실제 적재한 회의 제출 TDoc에서 선정한다
  (discussion/CR/draftCR/LS/report).
- **P8 (CR CQ)**: `data/corpus/tsg/RAN/formal/change-requests/RAN4/derived/` 하위 CR-pack에 실제 존재하는 tdoc만 선정
  - 회의 폴더에만 있는 Draft CR은 P6 범위이며, P8 기대값은 실제 CR-pack 입력과 Phase-4 기록으로 확인한다
  - Phase-4 기록 또는 `parse_filename()`의 대체 식별 경로로 추적되는 tdoc을 사용한다

## 참고

- P8 식별자·파일명 처리: [01_parse_cr_chunks.py](../../../../scripts/tsg/RAN/formal/RAN4/phase-8/cr-parser/01_parse_cr_chunks.py)의 `identity()`·`parse_filename()`
- P6 CR 테이블 본문 추출 버그 수정 기록: [scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/parse_tdoc_lib.py](../../../../scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser/parse_tdoc_lib.py) `_fast_load_table_texts()`
