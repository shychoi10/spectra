# RAN2 Phase-8 Step-1: CR 파싱

`scripts/tsg/RAN/formal/RAN2/phase-8/cr-parser/01_parse_cr_chunks.py`는
`data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/`의 CR DOCX를 읽어
변경 이유·요약과 변경 본문을 검색용 청크로 만듭니다.

## 입력과 메타데이터

표지는 공통 `cr_inputs.without_covers`로 제외하고 TDoc 번호로 중복을 제거합니다.
Phase 4가 기록한 파일이 있으면 그 파일을 우선합니다. 메타데이터는
`ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cover_sheets.json`과
`cr_documents.json`에서 읽습니다.

`title`과 `work_item`은 표지 값을 먼저 사용하고, 비어 있을 때 CR 기록으로 보완합니다.
`clauses_affected`는 CR 기록을 우선합니다. 원본 `.doc`의 Title·Work item을 다시
읽어 보완하는 처리는 Phase 4가 담당합니다.

입력 문서가 CR 본문인지, 표지·첨부·CR 서식이 없는 문서인지 구분한 결과는 처리
통계에 남습니다. 변환되지 않은 문서나 식별하지 못한 입력이 있으면 원본과 Phase 4
기록을 확인해 입력 범위를 먼저 정리하세요.

## 본문·표·수식 처리

Word XML에서 CR 양식 표 뒤의 문단과 표를 순서대로 읽습니다. 양식과 본문의 경계는
키워드와 표 구조로 판별합니다. 표 내용은 텍스트로 읽으므로, 셀 병합·열 제목·단위가
해석에 필요한 경우 원본 표도 대조합니다.

공통 `docx_text`는 글상자와 수식, 삭제된 글을 처리합니다.

- OMML 수식은 기호·첨자·분수 등의 구조를 선형 텍스트로 변환합니다.
- Equation Editor·MathType OLE 수식은 `Equation Native` 스트림이나 미리보기에서
  읽은 텍스트를 사용합니다. MathType 서명이 있는 WMF·EMF도 수식 그림인지
  판별합니다. 여러 도형·본문을 합친 그림은 수식 한 개로 취급하지 않습니다.
- 삭제된 글과 수식의 삭제 구간은 `[DEL]…[/DEL]`로 표시합니다. 삭제 상태를
  유지하면서 분할하고, 청크 경계에서 잘린 표시를 정리합니다.

이 처리는 원본의 이차원 배치나 일반 그림의 내용을 모두 복원하는 기능과는 구분합니다.
청크 본문에는 일반 그림의 위치 표지를 일괄 삽입하지 않습니다. 그림·표·수식을 답변의
근거로 사용할 때는 [원본 요소 확인 절차](../../../../../common/process/internal_user_manual.md#source-assets)에
따라 같은 문서·판본의 요소를 확인하세요.

제목은 styleId의 숫자를 직접 해석하지 않고 Word 스타일의 이름·개요 수준·상속 정보를
함께 사용해 판별합니다. 숨김 서식 이력은 본문에서 제외합니다. 손상된 XML을 보정해
읽는 경우에는 보정 전후 텍스트의 보존 여부를 확인합니다.

## 변경 구간과 청크 분할

변경 추적이 있는 CR은 표시가 없는 절을 제외한 뒤 전략을 선택합니다. 변경 추적이
없는 CR, 표지의 Clauses affected에 지정한 절과 그 상하위 절, 직접 밑줄·취소선을
지정한 절, 첫 제목 앞의 글은 보존합니다. 제외한 절은 `parse_stats.json`의
`unchangedSectionsOmitted`에 기록합니다.

| 전략 | 조건 | 청크 구성 |
|---|---|---|
| A | 본문 100토큰 미만 | header에 본문 포함 |
| B | 본문 2,000토큰 미만 | header와 body 한 개 |
| C | 긴 본문에 제목이 두 개 이상 | 절별 body |
| D | 그 밖의 긴 본문 | 목표 2,000토큰, 겹침 목표 200토큰 |

전략 선택과 초기 분할은 글자 수로 토큰 수를 추정합니다. 저장 전에는 실제
토크나이저로 6,500토큰 상한을 적용하고 `tokenCount`를 기록합니다. 각 조각에 CR·규격
표시를 다시 붙이고, `Part i/N`과 청크 순번을 최종 분할 결과에 맞춥니다.

짧은 조각은 원문에서 연속된 구간임을 확인하고 이웃 조각과 합칩니다. 합친 결과가
상한을 넘거나 원문 위치를 확인할 수 없으면 그대로 남을 수 있으므로, 50토큰은 모든
출력의 최소 길이를 보장하는 값이 아닙니다. 변경 시작·끝·생략을 알리는 안내 문구는
본문에서 제외하되 실제 변경 내용과 구분합니다.

청크 ID는 TDoc 번호·유형·조각 번호를 사용합니다. `sectionIds`는 Clauses affected에서
`cr_clause.clause_candidates`로 얻은 절 번호를 `{spec}-{절}` 형태로 저장합니다.
ASN.1 정의명은 이 절 번호 목록에 포함하지 않습니다.

## 실행과 실패 처리

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-8/cr-parser/01_parse_cr_chunks.py --workers 4
```

`--workers N`의 기본값은 8입니다. PC 메모리를 확인하고 작업 규모에 맞춰 줄이거나
`--sequential`로 순차 실행하세요. Phase 4의 큰 메타데이터 사전은 워커 초기화 때 한 번
전달합니다. 워커 풀이 비정상 종료하면 미완료 문서만 더 적은 워커로 재시도하고,
워커 한 개에서도 실패하면 종료 코드 1로 끝납니다.

`--resume`은 기존 header에 있는 TDoc을 건너뜁니다. 같은 TDoc의 원본을 수정한 뒤에는
재개 옵션만으로 변경 내용이 반영됐다고 판단하지 않습니다.

파싱 오류가 남거나 입력·청크가 비어 있으면 정상 결과로 게시하지 않습니다. 각 결과
파일은 임시 파일을 작성한 뒤 교체합니다. 청크 파일과 통계 파일을 함께 교체하는
단일 트랜잭션은 아니므로, 실행 종료 상태와 두 파일의 내용을 함께 확인하세요.

| 출력 | 경로 |
|---|---|
| 청크 | `vectordb/parsed/cr/RAN2/ran2_cr_chunks.json` |
| 통계 | `vectordb/parsed/cr/RAN2/parse_stats.json` |

다음 단계는 [적재](step2_qdrant_loading.md)와 [검증](step3_validation.md)입니다.
상세 기준은 [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)를 참고하세요.
