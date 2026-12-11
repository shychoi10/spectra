# RAN3 Phase-8 Step-1: CR 파싱

`cr-parser/01_parse_cr_chunks.py`가 `data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/`의 CR DOCX를 읽습니다. 표지·폴더 첨부·CR 서식이 없는 문서를 구분하고, Phase-4에 파일이 기록돼 있으면 그 파일을 우선합니다. 선택한 CR의 변환본이 없거나 문서를 열 수 없으면 실패를 보고하고 기존 최종 출력을 유지합니다.

## 메타데이터와 본문

`ontology/output/tsg/RAN/formal/parsed_cr/RAN3/`의 `cover_sheets.json`·`cr_documents.json`에서 메타데이터를 가져옵니다. `title`·`work_item`은 표지 값을 우선하고, `clauses_affected`는 `cr_documents.json` 값을 우선합니다. 원본 `.doc`의 제목·작업 항목 보완은 Phase-4에서 수행합니다.

양식 표 다음의 문단·표를 문서 순서대로 읽습니다. 본문 경계는 키워드와 표 구조로 판별합니다. 공통 `docx_text`가 글상자와 수식을 읽고 삭제 글은 `[DEL]…[/DEL]`로 표시합니다.

| 요소 | 파싱 기준 |
|---|---|
| 표·수식 | 표 칸의 텍스트, OMML 수식, 판독 가능한 OLE·MathType 수식 텍스트를 반영 |
| 일반 그림·복합 도식 | 본문 텍스트와 구분하며 같은 판본의 원본으로 내용·배치 확인 |
| 제목 | styleId의 이름·개요 수준·상속 관계를 해석해 절 판별 |
| 변경 표지 | 변경 구간의 시작·끝·생략을 알리는 표지와 실제 본문을 구분 |
| 변경 추적 | 표시 없는 절을 제외하되, 관련 절·직접 서식 변경·첫 제목 앞 본문 등 예외 보존 |
| 변환 XML·숨김 글 | 공통 XML 복구 경로를 사용하며 숨김 서식 이력은 본문에서 제외 |

삭제 표시에는 수식 안에서 삭제한 문자와 구조도 포함됩니다. 선형 텍스트만으로 수식의 2차원 배치나 그림의 의미를 확인하기 어려우면 [원본 활용 안내](../../../../../common/process/internal_user_manual.md#source-assets)를 따릅니다. 이미지의 위치 표지와 그림 제목은 서로 다른 정보입니다.

## 청크 분할

| 전략 | 어림 토큰 기준 | 생성 형태 |
|---|---|---|
| A | 본문 100 미만 | header에 본문 포함 |
| B | 본문 2,000 미만 | header와 body 1개 |
| C | 긴 본문·제목 2개 이상 | 절별 body |
| D | 그 밖의 긴 본문 | 목표 2,000·겹침 목표 200으로 분할 |

마지막에는 실제 인코더로 6,500토큰 상한을 적용합니다. CR별 header·body를 따로 처리하고 각 조각의 CR·규격 접두 문구와 최종 `Part i/N`을 유지합니다. 짧은 조각의 병합은 절 분할의 어림값과 상한 분할의 실제 토큰 기준에서 각각 수행하므로 모든 청크의 최소 길이를 보장하는 규칙은 아닙니다.

`sectionIds`는 Phase-4와 같은 `cr_clause.clause_candidates`로 읽습니다. 제외한 변경 없는 절과 CR이 아닌 입력의 분류는 통계에 남깁니다.

## 실행과 출력

```bash
python3 -B scripts/tsg/RAN/formal/RAN3/phase-8/cr-parser/01_parse_cr_chunks.py
```

RAN3 파서는 순차 처리합니다. 출력은 `vectordb/parsed/cr/RAN3/ran3_cr_chunks.json`·`parse_stats.json`입니다. 입력·청크가 없거나 선택한 CR 처리가 실패하면 오류를 보고합니다. 결과를 확인한 뒤 [적재](step2_qdrant_loading.md)로 진행합니다. 두 출력 파일은 각각 교체되며 하나의 트랜잭션으로 묶이지 않습니다.

- [단계 안내](README.md)
- [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)
