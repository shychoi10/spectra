# Step-1: TS 절 파싱과 청크 생성

입력은 `data/corpus/tsg/RAN/formal/TS/RAN3/source/{specNumber}/`입니다. `ts_release_slots.latest_release`가 최신 release를 선택하고, 분할 문서는 `body_parts`로 함께 읽습니다. 처리 대상은 파서의 `TS_SPECS`, 실제 입력은 `chunks.json`의 `sourceFiles`로 확인합니다.

## 절과 본문을 읽는 기준

Phase-3와 공용 `ts_section_number.py`를 사용해 절 번호·상위 절·문서 순서를 정합니다. 반복 절 번호에는 `-dupN`을 붙입니다. Foreword·References·Change History와 Void·컨테이너 절을 제외합니다. 대시로 시작하는 Heading은 ASN.1 정의 절로 분류해 본문 컬렉션에서 제외합니다.

문단·표·캡션은 문서 순서대로 `blocks`에 저장합니다. 본문과 표 칸은 `docx_text.chunk_text`, 제목과 캡션은 `final_text`로 읽습니다. 제목 스타일이 잘못 적용된 표·그림 캡션은 공통 `heading_styled_role` 판정으로 바로잡습니다. 일반 문단 전체를 제목 판정에 넣지는 않습니다.

| 요소 | 파싱 결과와 확인 방법 |
|---|---|
| 표 | 칸의 텍스트와 문서 내 순서를 보존합니다. 병합 구조·배치는 같은 판본의 원본을 열어 확인합니다. |
| OMML 수식 | 본문과 표 칸에서 선형 텍스트로 읽습니다. 제목에서 분리된 `lead`는 같은 수식 처리 경로를 사용하지 않습니다. |
| Equation Editor·MathType 개체 | `Equation Native` 스트림이나 미리보기에서 읽을 수 있는 수식 텍스트를 반영합니다. |
| WMF·EMF 수식 그림 | 수식으로 식별되고 판독 가능한 그림의 텍스트를 반영합니다. 복합 도식은 그림으로 보존합니다. |
| 그림·차트·판독되지 않은 수식 | 관련 경로·표시를 이용해 원본을 확인합니다. 이미지의 의미와 수식의 2차원 배치는 원본 확인이 필요합니다. |

공통 판독은 `docx_text.open_document`·`zip_part` 경로에서 적용합니다. 별도 라이브러리로 직접 연 문서는 같은 주석 정보를 갖지 않을 수 있습니다. 원본 확인 절차는 [사용 안내](../../../../../common/process/internal_user_manual.md#source-assets)를 따릅니다.

## 분할 기준

| 조건 | 처리 |
|---|---|
| 인코더 토큰 수가 10,000 이상 | 공통 분할 함수로 나누고 `giantSections`에 기록 |
| 10,000 미만이지만 인코더 토큰이 HARD_MAX 초과 | 같은 함수로 나누고 `hardMaxSections`에 기록 |
| 두 조건 모두 해당하지 않음 | 절 본문을 한 청크로 저장 |

`split_giant_section_v2`를 목표 2,000토큰·겹침 100토큰·공통 HARD_MAX로 호출합니다. 분할 청크는 같은 `sectionId`와 서로 다른 `chunkIndex`를 사용합니다. `count_tokens`와 `tokenCount`는 등록 인코더의 토크나이저를 사용합니다.

## 산출물과 실패 처리

규격별 `vectordb/parsed/ts/RAN3/{specNumber}/chunks.json`에 규격·release·원본·통계·청크를 저장합니다. 전체 요약은 같은 WG 폴더의 `parse_summary.json`입니다. 각 파일은 임시 파일을 완성한 후 교체하며, 규격별 파일과 전체 요약을 하나의 트랜잭션으로 묶지는 않습니다.

`05_parse_release_sections.py`는 `release-aware/release_groups.json`에 최신판 payload 갱신과 추가 임베딩 계획을 저장합니다. 선택한 release를 읽지 못하면 실패를 보고하고 기존 계획을 보존합니다.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/05_parse_release_sections.py
```

다음 단계는 [임베딩·적재](step2_qdrant_loading.md)입니다.
