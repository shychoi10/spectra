# RAN5 Phase-9 Step-1: TR 절 파싱

`tr-parser/01_parse_tr_sections.py`가 `ontology/input/tsg/RAN/formal/TR/RAN5/`에서 최신판 본문을 읽습니다. RAN5 기본 파일은 38.903의 `38903-j20.docx`, 38.905의 `38905-j30.docx`, 38.918의 `38918-i40.docx`입니다. 기본 이름이 없으면 다른 revision 후보가 정확히 하나인 경우에만 사용합니다. 후보가 여러 개면 파싱 전에 실패합니다. 전체 대상 파일이 없으면 Neo4j 접근 전에 실패하며 일부 누락은 처리 요약에서 확인합니다.

메타데이터는 Neo4j의 읽기 트랜잭션으로 확인합니다. Heading 1~9를 읽으며 Heading 8은 Annex, Heading 9는 level 9로 처리합니다. Foreword·References·Change History를 제외하고 Definitions·Introduction은 본문에 포함합니다.

## 본문·분할

문단·표·캡션을 문서 순서대로 읽고 OMML·OLE 수식의 선형 표현을 본문에 포함합니다. 그림·표·수식의 저장 방식과 원본 확인은 [추출 정책](../../../../build/standards/extraction_policy.md)을 따릅니다.

절 크기 분류에는 `len(text)//4` 어림값을 사용합니다. 10,000 이상인 절은 목표 2,000토큰·겹침 100토큰으로 분할하고, 공통 인코더의 `HARD_MAX` 6,500토큰도 확인합니다. 어림값 50 미만인 절을 제외합니다. 분할 조각의 최소 길이는 별도 조건이며, 실제 토큰 상한 검사는 어림값과 구분합니다.

규격별 `chunks.json`과 파싱 요약은 `vectordb/parsed/tr/RAN5/`에 저장합니다. 각 파일은 원자적으로 교체하며, 여러 파일 전체를 하나의 트랜잭션으로 게시하는 방식은 아닙니다. 실패 시 파일별 실행 범위를 대조합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/tr-parser/01_parse_tr_sections.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/tr-parser/02_parse_release_chunks.py
```

두 번째 명령은 수집한 release 자료와 판본 목록을 대조해 `release-aware/release_groups.json`을 만듭니다. 대상 입력을 읽지 못하면 기존 계획을 보존하고 실패합니다. 다음 단계는 [Qdrant 적재](step2_qdrant_loading.md)입니다.
