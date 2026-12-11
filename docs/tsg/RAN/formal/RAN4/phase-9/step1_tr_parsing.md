# RAN4 Phase-9 Step-1: TR 절 파싱

`tr-parser/01_parse_tr_chunks.py`가 `ontology/input/tsg/RAN/formal/TR/RAN4/`에서 최신판 본문을 읽습니다. RAN4는 초안·`_rm` 파일을 제외하고 `docx_pick` 규칙으로 파일을 선택하며 본문과 Annex를 함께 읽습니다. Phase-5의 `tr_documents.json` 메타데이터를 사용합니다. 제목 스타일 Heading 1~7과 Annex의 Heading 8~9를 읽고 Foreword·References·Definitions·Change History, Void·컨테이너 절을 제외합니다.

## 본문·분할

문단·표·캡션을 문서 순서대로 읽고 OMML·OLE 수식의 선형 표현을 본문에 포함합니다. 그림·표·수식의 저장 방식과 원본 확인은 [추출 정책](../../../../build/standards/extraction_policy.md)을 따릅니다.

절 크기 분류에는 `len(text)//4` 어림값을 사용합니다. 10,000 이상인 절은 목표 2,000토큰·겹침 100토큰으로 분할하고, 공통 인코더의 `HARD_MAX` 6,500토큰도 확인합니다. 원문이 짧은 절의 제외와 분할 부산물의 최소 길이 조건은 서로 구분합니다.

규격별 `chunks.json`과 파싱 요약은 `vectordb/parsed/tr/RAN4/`에 저장합니다. 각 파일은 원자적으로 교체하며, 여러 파일 전체를 하나의 트랜잭션으로 게시하는 방식은 아닙니다. 실패 시 파일별 실행 범위를 대조합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/tr-parser/01_parse_tr_chunks.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/tr-parser/02_parse_release_chunks.py
```

두 번째 명령은 수집한 release 자료와 판본 목록을 대조해 `release-aware/release_groups.json`을 만듭니다. 대상 입력을 읽지 못하면 기존 계획을 보존하고 실패합니다. 다음 단계는 [Qdrant 적재](step2_qdrant_loading.md)입니다.
