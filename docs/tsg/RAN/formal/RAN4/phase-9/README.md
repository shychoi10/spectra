# RAN4 Phase-9: TR 절 본문 검색

TR의 연구·검토 본문을 절 단위로 파싱해 `ran4_tr_sections`에 적재합니다. Phase-5가 제공하는 TR 메타데이터와 원문을 사용하며, 검색 결과의 규격·절·판본을 함께 확인합니다.

| 단계 | 처리 | 안내 |
|---|---|---|
| Step-1 | 최신판 TR 본문과 release별 추가 계획 생성 | [파싱](step1_tr_parsing.md) |
| Step-2 | 로컬 임베딩과 최신·과거 release 적재 | [적재](step2_qdrant_loading.md) |
| Step-3 | 검색 CQ와 KG 연결 검사 | [검증](step3_validation.md) |

최신판 입력은 `ontology/input/tsg/RAN/formal/TR/RAN4/`입니다. RAN4의 TR 절 식별 payload는 `trSectionId`·`parentTrSectionId`입니다. 초안·교체 파일의 선택은 파서의 규칙을 따릅니다.

## 실행 순서

다음 명령은 로컬 파일과 Qdrant를 변경합니다. 입력·대상 컬렉션·자원을 확인한 뒤 단계별 결과를 확인합니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/tr-parser/01_parse_tr_chunks.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/tr-parser/02_parse_release_chunks.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/qdrant/02_load_release_points.py --resume
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/validation/01_validate_search.py
```

기본 적재기는 최신판만 읽습니다. `--recreate`로 최신판을 교체하면 과거 release 포인트도 정리되므로 release 계획 생성·추가 적재를 다시 실행합니다. [적재 안내](step2_qdrant_loading.md)에서 재개·교체·백업 범위를 확인합니다.

각 PC의 청크 수와 검색 판정은 해당 실행의 요약·리포트·CQ 결과에서 확인합니다. 설계 배경은 [설계 문서](design-spec/tdoc_vectordb_specs%28TR%29.md)에 있습니다.
