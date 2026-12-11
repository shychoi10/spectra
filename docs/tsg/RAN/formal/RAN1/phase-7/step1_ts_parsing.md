# Step-1: TS 절 파싱과 청크 생성

수집 원본의 최신 release 본문을 읽어 `vectordb/parsed/ts/RAN1/{specNumber}/chunks.json`을 만든다. 입력의 절 구조와 청크 본문을 함께 보존하며, release별 추가 본문 계획은 별도 스크립트가 만든다.

## 입력 선택

대상은 38.201·38.202·38.211·38.212·38.213·38.214·38.215·38.291이다. `ts_release_slots.latest_release`로 `data/corpus/tsg/RAN/formal/TS/RAN1/source/{specNumber}/`에서 가장 높은 본문 release를 고르고, 분할 문서는 `body_parts`로 함께 읽는다. 대응하는 `derived/{specNumber}/Rel-{N}/`의 변환 DOCX도 함께 고려하며 같은 파일명은 source가 우선한다. 실제 입력은 산출물의 `sourceFiles`에서 확인한다.

입력은 수집 원본에서 선택한다. 입력을 찾지 못하거나 청크를 얻지 못한 TS가 있으면 실패로 종료하고 기존 전체 요약을 보존한다. 그 전에 정상 처리한 TS의 청크 파일은 저장될 수 있다.

## 절과 본문 처리

Phase-3와 같은 `scripts/tsg/RAN/formal/common/ts_section_number.py`로 절 번호·문서 순서·상위 절을 정한다. 같은 절 번호가 반복되면 sectionId에 `-dupN`을 붙인다. Foreword·References·Change History는 파싱 과정에서 제외한다. 이후 Void와 본문 없는 컨테이너 절을 청크 대상에서 제외한다.

본문 문단·표·캡션은 문서 순서대로 `blocks`에 담는다. 절 제목 인식에는 `docx_text.final_text`를 쓰고, 검색 본문과 표·그림 캡션에는 문서 스타일에 결속한 `ts_search_renderer`를 쓴다. 본문 문단과 표 칸의 수식·글상자 글도 해당 읽기 경로로 포함한다.

수식 개체·MathType 그림·복합 EMF 판별과 UTF-16 수학 글자 처리는 [공용 수식 판독 계약](../../../../build/standards/extraction_policy.md#shared-equation-text)을 따른다. 수집 원본(`TS/RAN1/source`의 모든 Rel-* 판) TS DOCX 38개 가운데 23개의 본문 부품에 수식 그림이 관측됐다(지운 자리·글상자 안 포함). 같은 수집 원본에 서명 있는 EMF는 없었다.

제목 문단에서 본문으로 떼어 낸 `lead`는 `ts_search_renderer.fragment`로 원문 위치와 검색용 표기를 대조해 넣는다. 실제 원문 표기에 결속할 수 없는 조각은 오류로 알린다. 해당 문장의 수는 이번 검토에서 측정하지 않았다.

제목 스타일(`HEADING_LEVEL_MAP`) 문단이라도 절이 될 수 없는 글(`docx_text.not_heading`)이면 절로 세우지 않는다. 쌍점 꼴 표 제목(`Table 6.6.5.5.2-1: …`)은 `TH`, 그림 제목은 `TF` 로 읽어 표 · 그림에 붙이고, 나머지는 본문 `Normal` 로 읽는다. 정본 = `scripts/tsg/RAN/formal/common/docx_text.py` 의 `heading_styled_role`. RAN1 에서는 이 판정으로 바뀐 절 본문이 없다.

> 주의: 이 판정은 제목 스타일 문단에만 건다. 모든 문단에 걸면 쌍점 없이 번호만 적은 `TH` 문단(38.212 `Table 4.1-1`)이 본문으로 바뀌어 그 표가 사라진다.

## 분할과 토큰 수

| 조건 | 처리 |
|------|------|
| 실제 인코더 토큰 수가 10,000 이상 | 공용 분할 함수로 나눔; `giantSections`에 집계 |
| 실제 토큰 수가 10,000 미만이며 HARD_MAX 초과 | 같은 함수로 나눔; `hardMaxSections`에 집계 |
| 두 조건 모두 해당하지 않음 | 절 본문을 한 청크로 저장 |

공용 분할 함수 `split_giant_section_v2`를 목표 2,000토큰·겹침 100토큰·공용 HARD_MAX로 호출한다. 분할 청크는 같은 sectionId를 유지하고 chunkIndex·totalChunks로 구분한다. 현행 파서의 `tokenCount`는 공용 `count_tokens`가 실제 로컬 인코더 토크나이저로 센 값이다. 토크나이저를 사용할 수 없으면 오류를 알린다. 적재 전 인코더 한도 처리는 `embed_local`이 담당한다.

Spec §3.2의 설계 임계값과 현행 실행의 실제 토큰 상한을 구분한다. 실행은 위 표와 공용 HARD_MAX를 따른다.

## 저장 형식과 기록된 집계

`chunks.json`은 배열을 감싼 dict이다.

| 필드 | 내용 |
|------|------|
| specNumber | TS 번호 |
| release / sourceFiles | 실제로 읽은 판과 입력 파일 |
| parseDate | 저장 시각 |
| stats | 절 제외·분할·청크 수 집계 |
| chunks | chunkId·sectionId·절 번호·제목·계층·본문·측정한 tokenCount |

전체 집계는 `vectordb/parsed/ts/RAN1/parse_summary.json`에 있다. 문서에 기록된 기존 파일의 집계는 전체 절 981, Void 9, 컨테이너 150, 청크 대상 822, 당시 어림 10K 분할 17, 실제 상한 분할 28, 청크 1,169개다. TS별 집계는 [README](README.md)에 있다. 이 저장 기록은 현행 토큰 계산으로 다시 파싱한 결과와 구분하며, 이번 검토에서는 파서를 새로 실행하지 않았다.

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/05_parse_release_sections.py
```

두 번째 명령은 `vectordb/parsed/ts/RAN1/release-aware/release_groups.json`에 최신판 payload 갱신 묶음과 추가 임베딩 묶음을 저장한다. 저장된 계획의 집계는 최신판 822묶음·추가 861묶음·추가 청크 1,363개다. 선택한 release의 파싱 실패나 빈 전체 계획·중복 chunkId를 발견하면 실패로 종료하고 기존 계획을 보존한다.

## 관련 문서

- [README](README.md)
- [적재](step2_qdrant_loading.md)
- [설계](design-spec/tdoc_vectordb_specs%28TS%29.md)
