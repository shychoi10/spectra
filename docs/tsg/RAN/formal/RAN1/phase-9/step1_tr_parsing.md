# RAN1 Phase-9 Step-1: TR 파싱

`scripts/tsg/RAN/formal/RAN1/phase-9/tr-parser/01_parse_tr_chunks.py`가 최신 입력의 TR 폴더를 읽는다. Phase-5 메타데이터는 `ontology/output/tsg/RAN/formal/parsed_tr/RAN1/tr_metadata.json`의 `technicalReports` 항목에서 `targetRelease`·`trStatus`를 읽어 청크의 `release`·`status`로 매핑한다. 본문의 입력·수식·청크 수는 저장된 측정 기록이다.

## 파일과 절 선택

파서는 Tdoc 초안(`R1-`로 시작)과 `_rm.` 파일을 제외하고, 본문 파일과 별도 Annex 파일을 합친다. 표지 후보와 clean/redline 짝은 공통 `docx_pick`으로 처리한다. `_cl.` 후보 선택, 대소문자 확장자, 중복 절 처리에는 현재 코드의 순서와 제외 규칙이 그대로 적용된다.

Heading 1~7을 읽고 Heading 8·9는 Annex 머리로 처리한다. 절 번호·순서·계층은 공통 `ts_section_number`를 사용한다. Foreword, References, Definitions, Change History를 제외하는 분기가 있으나 References 하위 절의 재진입과 Definitions 상태 해제는 점검 대상이다. void와 container를 제외한 절의 문단·표·캡션·글상자 글을 문서 순서로 합친다. 문단·표 칸의 수식은 공통 `docx_text.chunk_text`, 제목은 `final_text`를 사용한다.

수식 개체·MathType 그림·복합 EMF 판별과 UTF-16 수학 글자 처리는 [공용 수식 판독 계약](../../../../build/standards/extraction_policy.md#shared-equation-text)을 따른다. TR 입력(`ontology/input`) DOCX 45개 중 6개, 수집 원본(`TR/RAN1/source`의 모든 Rel-* 판) DOCX 13개 중 6개 본문 부품에 수식 그림이 관측됐다(지운 자리·글상자 안 포함). 서명 있는 EMF는 TR 입력에 5개(1문서), 수집 원본에 30개(6문서)였고, 그중 각각 3개(1문서)·18개(6문서)가 복합 그림이었다.

제목 스타일(`HEADING_LEVEL_MAP`) 문단이라도 절이 될 수 없는 글(`docx_text.not_heading`)이면 절로 세우지 않는다. 쌍점 꼴 표 제목(`Table 6.6.5.5.2-1: …`)은 `TH`, 그림 제목은 `TF` 로 읽어 표 · 그림에 붙이고, 나머지는 본문 `Normal` 로 읽는다. 정본 = `scripts/tsg/RAN/formal/common/docx_text.py` 의 `heading_styled_role`. RAN1 TR 에서는 이 판정으로 바뀐 청크가 없다.

> 주의: 이 판정은 제목 스타일 문단에만 건다. 모든 문단에 걸면 쌍점 없이 번호만 적은 `TH` 문단(38.212 `Table 4.1-1`)이 본문으로 바뀌어 그 표가 사라진다.

## 청크 생성과 상한

글자 수 ÷ 4 추정치가 10,000 이상이면 목표 2,000, overlap 100으로 문단 경계에서 나눈다. 분할 조각의 50 미만 병합은 현재 `_merge_small_chunks` 규칙을 따른다. 분할하지 않는 작은 절에는 최소 50 조건이 적용되지 않으며 첫 작은 조각도 남을 수 있다.

`generate_chunks` 안에서 각 절의 청크에 `enforce_hard_max`를 적용한다. 이 경로는 저장뿐 아니라 release 파서와 Phase-11이 함께 사용하며, 절별로 처리하므로 조각 순번을 TR 전체에 다시 매기지 않는다. 상한 6,500과 나누기 기준은 현재 구현의 설정이며 이를 바꾸지 않았다. 기본 ID는 `{TR}-{절 번호}-001`, 분할하면 순번이 늘고 상한 분할은 접미 순번을 더한다.

## 출력과 측정 기록

출력은 `vectordb/parsed/tr/RAN1/{TR}/chunks.json`과 `parse_summary.json`이다. 저장된 파일·컬렉션 전수 집계는 아래와 같다. 적재와 파싱의 차이를 함께 보여 주며, 이 표는 재적재 결과가 아니다.

| TR | 파일 청크 | 고유 절 | Qdrant 최신층 | Qdrant release 층 |
|---|---:|---:|---:|---:|
| 38.742 | 58 | 47 | 49 | 0 |
| 38.760-1 | 22 | 20 | 22 | 0 |
| 38.765 | 17 | 17 | 17 | 0 |
| 38.769 | 312 | 290 | 306 | 15 |
| 38.802 | 107 | 75 | 103 | 0 |
| 38.808 | 128 | 105 | 112 | 0 |
| 38.812 | 60 | 49 | 55 | 0 |
| 38.824 | 70 | 56 | 58 | 0 |
| 38.830 | 47 | 47 | 47 | 0 |
| 38.838 | 256 | 228 | 253 | 0 |
| 38.840 | 60 | 34 | 45 | 0 |
| 38.843 | 146 | 112 | 146 | 21 |
| 38.855 | 113 | 113 | 113 | 0 |
| 38.857 | 256 | 200 | 241 | 0 |
| 38.858 | 478 | 424 | 464 | 0 |
| 38.859 | 340 | 210 | 312 | 0 |
| 38.864 | 95 | 70 | 75 | 0 |
| 38.865 | 45 | 32 | 45 | 0 |
| 38.866 | 41 | 41 | 41 | 0 |
| 38.867 | 20 | 20 | 20 | 0 |
| 38.869 | 181 | 156 | 174 | 0 |
| 38.875 | 131 | 100 | 125 | 0 |
| 38.885 | 73 | 73 | 73 | 0 |
| 38.889 | 104 | 66 | 96 | 0 |
| 38.900 | 59 | 50 | 54 | 0 |
| 38.901 | 104 | 91 | 97 | 63 |

중복 청크 ID는 0, 필수 문자열 필드 누락은 0, 빈 본문은 0이다. 입력 디렉토리나 읽을 DOCX가 전혀 없으면 1로 끝난다. 파서 모듈 import로 파싱 로그를 지우지 않으며 실제 실행에서만 로그를 구성한다. 일부 입력의 제외·중복·빈 TR 처리 정책은 현재 코드 그대로다.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-9/tr-parser/01_parse_tr_chunks.py
```

## 관련 문서

- [개요](README.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
