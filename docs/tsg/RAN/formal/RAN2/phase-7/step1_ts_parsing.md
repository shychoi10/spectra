# RAN2 Phase-7 Step-1: TS 절 파싱

`ts-parser/01_parse_ts_sections.py`가 파서의 `TS_SPECS`에 있는 규격을 읽습니다. `ts_release_slots.latest_release`로 최신 release를 고르고, 여러 본문 파일은 `body_parts`로 함께 읽습니다. 실제 입력 판본·파일은 규격별 `chunks.json`의 `release`·`sourceFiles`에 기록합니다.

## 절과 본문

공통 `ts_section_number.py`로 절 번호·상위 절·문서 순서를 정하고, 반복 절 번호는 `-dupN`으로 구분합니다. Foreword·References·Change History, Void·컨테이너 절과 대시 Heading으로 표시된 ASN.1 정의 절은 일반 본문 청크에서 제외합니다.

문단·표·캡션은 문서 순서대로 처리합니다. 절 제목은 `docx_text.final_text`로 인식하고, 검색 본문·표 셀·캡션은 문서 스타일을 반영하는 `ts_search_renderer`로 읽습니다. 캡션에도 OMML·수식 개체의 선형 텍스트를 포함합니다. 표 제목이 Heading 스타일로 저장된 경우에는 `heading_styled_role`로 실제 역할을 판별합니다. 이 판별을 모든 표 문단에 일괄 적용하는 방식은 사용하지 않습니다.

OMML·OLE/MathType 수식과 그림·표의 처리 방식, 원본을 다시 확인하는 절차는 [추출 정책](../../../../build/standards/extraction_policy.md)을 따릅니다. 그림 경로와 수식 표시는 원본 확인에 사용하며, 그림의 모든 의미를 텍스트로 변환했다는 뜻은 아닙니다.

## 분할과 산출물

| 조건 | 처리 |
|---|---|
| 인코더 토큰 수가 10,000 이상 | 분할하고 `giantSections`에 집계 |
| 10,000 미만이지만 `HARD_MAX` 초과 | 분할하고 `hardMaxSections`에 집계 |
| 나머지 절 | 절 본문 한 청크 |

분할은 `split_giant_section_v2`를 목표 2,000토큰·겹침 100토큰·공통 `HARD_MAX`로 호출합니다. `count_tokens`와 `tokenCount`는 등록 인코더의 토크나이저를 사용합니다. 분할 청크는 같은 `sectionId`와 서로 다른 `chunkIndex`를 갖습니다.

`vectordb/parsed/ts/RAN2/{specNumber}/chunks.json`에는 판본·입력 파일·통계·청크를, 같은 WG 폴더의 `parse_summary.json`에는 전체 요약을 저장합니다. 자신의 입력 범위가 요약과 일치하는지 확인합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/01_parse_ts_sections.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/05_parse_release_sections.py
```

두 번째 명령은 `release-aware/release_groups.json`에 최신층 payload 갱신과 과거 본문 추가 계획을 만듭니다. 대상 release를 읽지 못하면 실패하며 기존 계획을 보존합니다. 다음 단계는 [Qdrant 적재](step2_qdrant_loading.md)입니다.
