# scripts/common/llm_quality/ — 검색 품질 검증용 공용 모듈

검색 · CQ 품질 검증에서 여러 스크립트가 함께 쓰는 모듈을 둔다. 이 폴더의 **모든** 파일을 아래 표에
적으며, 파일을 추가·이동·삭제할 때 목록을 함께 갱신한다.

파일의 보존 기준은 `docs/common/standards/record_keeping_standard.md` §1.1을 따른다.
각 파일에는 실제 재실행 용도를 적어야 하며, 해당 용도가 없는 파일은 §2 Q4의 정리 기준을 따른다.

## 파일 목록

| 파일 | 역할과 주요 호출부 |
|---|---|
| `__init__.py` | `llm_quality.X` 형식의 패키지 import를 위한 초기화 파일이다 |
| `reranker_module.py` | WG별 TS·CR·TR 검색 검증기와 공용 formal 검색 도구, `cq/data-quality/llm_relevance_eval.py`가 사용하는 재순위(rerank) 모듈이다. `top_k=None`은 전체 결과, `top_k=0`은 모델을 불러오지 않고 빈 결과를 반환한다 |
| `cache_utils.py` | RAN1·RAN2·RAN3의 `phase-1/validation/01_validate_cq_cypher.py`가 `get_cache_metadata_with_hash`를 사용한다. 데이터셋 해시 생성·캐시 대조 함수를 제공한다 |
| `test_cache_sync.py` | 임시 데이터셋과 캐시로 SHA가 다른 캐시·누락 캐시·손상 입력의 실패 판정과 같은 입력의 SYNCED 판정을 검사하는 독립 오프라인 시험이다 |
| `validate_cache_sync.py` | CQ 캐시(`cq_cypher_results.json`)와 기준 데이터셋(`cq_test_dataset.json`)의 내용·해시를 대조하는 수동 검사다. 축에 등록된 TSG의 formal 분기에서 대상을 찾으며, 검사 대상 0건은 종료 코드 2로 처리한다 |

🔴 `validate_cache_sync.py` 는 검사 실행기(`data-integrity/run_all_integrity_checks.py`)에 들어 있지 않다.
수동 실행 결과에는 사용한 환경과 종료 코드를 기록한다. 실행기 편입 등 기술 판단과 검증은
[AGENTS.md §3.1](../../../AGENTS.md)의 위임 범위를 따르며, 검사 의미와 영향 범위를 확인한다.

## 이 폴더에 두지 않는 것

- LLM 을 실제로 호출하는 코드는 두지 않는다. LLM 판정은 대화 세션이 직접 하며, 모델을 부를 수 있는 범위는 AGENTS.md §1.2 가 정한다.
- 임베딩 공간 정의는 `../common/embedding_registry.py` 에 있다.
