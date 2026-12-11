# RAN5 Phase-7 Step-1: TS 절 파싱

`ts-parser/01_parse_ts_sections.py`가 `TS_SPECS`와 최신 release 선택 규칙으로 입력을 정합니다. 분할 문서는 `body_parts`로 함께 읽고, 사용한 `release`·`sourceFiles`를 규격별 산출물에 기록합니다.

## 절과 본문

공통 절 번호 판별기로 절 계층과 문서 순서를 정하며 반복 번호는 `-dupN`으로 구분합니다. Foreword·References·Change History와 Void·컨테이너 절은 일반 본문 청크에서 제외합니다. 대시 Heading은 ASN.1 정의의 후보입니다. 이어지는 독립 코드·할당문·모듈 정의를 확인해 실제 정의 절을 제외합니다. 표의 값이나 일반 설명문은 정의 절로 제외하지 않고 본문으로 유지합니다.

본문 문단과 표 칸은 수식을 포함한 선형 텍스트로 읽습니다. 제목·표·그림 캡션은 실제 문서 역할을 판별해 연결합니다. OMML·OLE/MathType 수식과 그림·표의 저장·원본 확인 절차는 [추출 정책](../../../../build/standards/extraction_policy.md)을 따릅니다.

## 분할과 산출물

`count_tokens`는 등록 인코더의 토크나이저를 사용합니다. 10,000토큰 이상인 절은 `giantSections`, 그 미만이지만 공통 `HARD_MAX`를 넘는 절은 `hardMaxSections`로 집계하고 분할합니다. 목표 크기는 2,000토큰, 겹침은 100토큰입니다. 분할 전에는 필요한 규격·절 문맥을 포함하고, 분할한 청크별 토큰 수도 다시 계산합니다.

`vectordb/parsed/ts/RAN5/{specNumber}/chunks.json`에는 판본·입력 파일·통계·청크가 들어갑니다. 같은 WG 폴더의 `parse_summary.json`에서 실제 처리 범위를 확인합니다. 청크는 `sectionId`·본문·인코더 기준 `tokenCount`·`chunkIndex`·`totalChunks`를 보존합니다.

RAN5 청크에는 `hasTables`·`hasFigures`·`isAnnex`도 기록합니다. 표·그림 표시는 해당 청크의 본문을 기준으로 계산하며 적재 단계에서도 필수 입력으로 검사합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/ts-parser/01_parse_ts_sections.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/ts-parser/05_parse_release_sections.py
```

두 번째 명령은 `release-aware/release_groups.json`에 최신층 payload 갱신과 과거 본문 추가 계획을 만듭니다. 대상 release를 읽지 못하면 실패하며 기존 계획을 보존합니다. 다음 단계는 [Qdrant 적재](step2_qdrant_loading.md)입니다.
