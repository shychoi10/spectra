# RAN5 Phase-8: CR 변경 본문 검색

CR 양식의 변경 이유·요약과 실제 변경 본문을 구분해 `ran5_cr_chunks`에 적재합니다. Phase-4의 문서·CR 식별 결과를 사용하므로, 본문 파싱 전에 해당 범위의 메타데이터와 DOCX 변환을 완료합니다.

| 단계 | 처리 | 안내 |
|---|---|---|
| Step-1 | CR 양식·변경 본문 파싱과 청크 생성 | [파싱](step1_cr_parsing.md) |
| Step-2 | 로컬 임베딩과 Qdrant 적재 | [적재](step2_qdrant_loading.md) |
| Step-3 | 파싱 산출·검색 CQ·KG 연결 검사 | [검증](step3_validation.md) |

RAN5는 CR 문서와 CRPack 메타데이터를 사용하며, 본문의 절별 청크인 `body_section`을 일반 `body` 선택에도 포함합니다.

## 실행과 결과

파서는 `vectordb/parsed/cr/RAN5/ran5_cr_chunks.json`을 생성하고 통계는 `logs/tsg/RAN/formal/RAN5/phase-8/parse_stats.json`에 기록합니다. 각 파일을 원자적으로 저장하며, 여러 결과 파일 전체를 하나의 트랜잭션으로 교체하는 방식은 아닙니다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/cr-parser/01_parse_cr_chunks.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/validation/01_validate_search.py
```

기존 DB를 교체할 때는 [백업](../../../../../common/process/internal_backup_guide.md)과 적재 범위를 먼저 확인합니다. 입력한 CR의 표·그림·수식은 [추출 정책](../../../../build/standards/extraction_policy.md)에 따라 원문과 대조합니다.

설계 배경은 [설계 문서](design-spec/tdoc_vectordb_specs%28CR%29.md)에 있습니다.
