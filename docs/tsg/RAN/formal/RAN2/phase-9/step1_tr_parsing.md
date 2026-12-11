# RAN2 Phase-9 Step-1: TR 파싱

`scripts/tsg/RAN/formal/RAN2/phase-9/tr-parser/01_parse_tr_chunks.py`가 최신 입력의 TR 폴더를 읽는다. 메타데이터는 Phase-5 `tr_documents.json`의 `targetRelease`와 `trStatus`를 `release`와 `status`로 옮긴다.

## 파일과 절 선택

단일 본문 DOCX를 고르며 별도 Annex 병합은 구현하지 않는다. 확장자가 대소문자 구분 없이 `.docx`인 일반 파일을 이름순으로 정렬하고, `R2-`로 시작하는 TDoc 초안을 제외한다. 공통 `docx_pick`은 본문 후보가 남는 경우 표지를 제외하고, 같은 이름의 정리판(`cl`)이 있는 수정 표시판(`rm`)을 제외한다. 짝이 없는 수정 표시판은 후보에 남긴다. 남은 후보 중 이름에 `_cl.`이 있는 파일을 우선하며, 그런 파일이 없으면 첫 번째 파일을 고른다.

Heading 1~7을 인식하며 Heading 8·9는 Annex 머리로 처리한다. 절 번호·순서·계층은 공통 `ts_section_number`를 쓴다. Introduction은 번호 없는 절로 포함하며, Foreword·References·Definitions·Change History 제외 분기가 있다. References 하위 절 재진입과 Definitions의 level-1 상태 해제는 점검 대상이다.

void와 container를 제외한 절의 문단·표·캡션·글상자 글을 문서 순서로 합친다. 수식은 본문·표 칸의 `docx_text.chunk_text`, 제목의 `final_text`를 사용한다.

공통 OLE·MathType 수식 판독, 수식 그림과 복합 EMF의 구분, UTF-16 대리 쌍 처리는 [공용 수식 추출 기준](../../../../build/standards/extraction_policy.md#shared-equation-text)을 따른다. 개발 당시 점검한 TR 입력(`ontology/input`) DOCX 8개와 수집 원본(`TR/RAN2/source`) DOCX 11개에는 OLE 없이 담긴 MathType 수식 그림이 없었고, MathType 서명이 있는 EMF도 없었다. 이 관측은 당시 RAN2 표본의 결과다.

제목 스타일(`HEADING_LEVEL_MAP`) 문단이라도 절이 될 수 없는 글(`docx_text.not_heading`)이면 절로 세우지 않는다. 쌍점 꼴 표 제목(`Table 6.6.5.5.2-1: …`)은 `TH`, 그림 제목은 `TF` 로 읽어 표 · 그림에 붙이고, 나머지는 본문 `Normal` 로 읽는다. 판정은 `scripts/tsg/RAN/formal/common/docx_text.py` 의 `heading_styled_role`을 사용한다. 개발 당시 RAN2 TR 표본에서는 이 판정으로 바뀐 청크가 없었다.

> 주의: 이 판정은 제목 스타일 문단에만 건다. 모든 문단에 걸면 쌍점 없이 번호만 적은 `TH` 문단(38.212 `Table 4.1-1`)이 본문으로 바뀌어 그 표가 사라진다.

## 청크와 상한

글자 수 ÷ 4 추정치 10,000 이상이면 목표 2,000·overlap 100으로 문단 경계에서 나눈다. 작은 조각 병합은 현재 규칙을 유지하며 분할하지 않는 작은 절에는 최소 50이 적용되지 않는다.

`generate_chunks`에서 절별로 `enforce_hard_max`를 적용해 상한 6,500을 지킨다. 저장·release 생성·Phase-11이 이 함수를 함께 쓴다. 조각 순번은 절별로 관리한다.

## 출력과 실측

출력은 `vectordb/parsed/tr/RAN2/{TR}/chunks.json`과 `parse_summary.json`이다.

아래 표는 개발 당시 관측값이다. 현재 PC의 결과는 자신이 선택한 입력과 파싱 산출물·DB를 대조해 확인한다.

| TR | 파일 청크 | 고유 절 | Qdrant 최신층 | Qdrant release 층 |
|---|---:|---:|---:|---:|
| 38.744 | 45 | 45 | 45 | 0 |
| 38.804 | 79 | 79 | 79 | 0 |
| 38.822 | 273 | 159 | 268 | 8 |
| 38.825 | 50 | 50 | 50 | 0 |
| 38.832 | 28 | 28 | 28 | 0 |
| 38.835 | 64 | 50 | 65 | 0 |
| 38.836 | 64 | 64 | 64 | 0 |
| 38.874 | 93 | 93 | 93 | 0 |

당시 표본에서 중복 ID·빈 본문·필수 문자열 필드 누락은 0이었다. 현재 실행은 입력 디렉토리나 읽을 DOCX가 전혀 없으면 종료 코드 1로 끝난다. 로그는 import 시점이 아니라 실제 실행에서 구성한다.

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-9/tr-parser/01_parse_tr_chunks.py
```

## 관련 문서

- [개요](README.md)
- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
