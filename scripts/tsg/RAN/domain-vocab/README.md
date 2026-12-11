# 도메인 어휘 생성과 검증

WG 수동 base와 새 Phase-3/4/5 산출물에서 도메인 사전을 재생성합니다. WG별 결과는 `ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json`에 생성됩니다. `curated_vocabulary.py`가 수동 base·global base·keywords의 출처와 신원을 확인합니다. 이전 개발 DB의 파생 사전을 초기 입력으로 복사하는 대신 bootstrap의 `--fresh` 경로를 사용합니다.

| 순서 | 도구 | 입력과 역할 |
|---|---|---|
| 01 | `01_extract_section_domains.py` | Phase-3 Section 제목·계층의 도메인 매핑 |
| 02 | `02_extract_cr_domains.py` | Phase-4 CR 본문과 modifiesSection 인덱스 |
| 03 | `03_extract_tr_domains.py` | Phase-5 TR·TRImpact의 새 도메인 |
| 04 | `04_merge_domain_synonyms.py --fresh` | 직접 편집한 설정과 이번 추출 결과 병합 |
| 05 | `05_validate_mapping.py` | 참조·매핑 커버리지의 원래 검증 |
| 08 | `08_merge_wg_synonyms.py` | 명시한 WG 결과의 출처를 유지한 통합 |

실행 전 해당 WG의 선행 Phase 산출물을 준비합니다. bootstrap은 `stages.yaml`의 순서·입출력 계약을 사용합니다. 단일 WG의 수동 재생성 예는 다음과 같습니다.

```bash
python3 -B scripts/tsg/RAN/domain-vocab/01_extract_section_domains.py --wg RAN1
python3 -B scripts/tsg/RAN/domain-vocab/02_extract_cr_domains.py --wg RAN1
python3 -B scripts/tsg/RAN/domain-vocab/03_extract_tr_domains.py --wg RAN1
python3 -B scripts/tsg/RAN/domain-vocab/04_merge_domain_synonyms.py --wg RAN1 --fresh
python3 -B scripts/tsg/RAN/domain-vocab/05_validate_mapping.py --wg RAN1
python3 -B scripts/tsg/RAN/domain-vocab/08_merge_wg_synonyms.py --wgs RAN1
```

수동 base·keywords를 바꾼 경우 기존 출력의 개인 편집을 먼저 직접 편집하는 설정 파일로 옮겨 백업한 뒤 위 `04 --fresh` 경로로 반영합니다. `--fresh`는 기존 출력의 손편집을 입력으로 읽지 않습니다. `run_pipeline.py --wg RAN1`은 기존 출력 기반의 증분 병합으로 그 손편집을 보존하며, 새 base 변경을 반영할 때는 위 재생성 경로를 선택합니다. 여러 WG 통합은 `--wgs RAN1 RAN2` 또는 bootstrap의 `--scope-file logs/common/bootstrap/scope.json`을 사용하며 명시한 WG의 결과가 모두 필요합니다.

`phase3_sections.py`는 절 키, `domain_utils.py`는 문자 검색·동의어 확장·키워드 경계를 공유합니다. `audit_capability_mapping_coverage.py --strict`는 L4 핵심 용어·읽기 상태를 검사하며 매핑 정확도 판정과 구분합니다. `apply_base_to_ran.py`는 기본 dry-run, 명시 `--apply`에서 선언된 그룹만 반영합니다.

01~05·08과 BASE 그룹 반영은 같은 JSON 저장 함수를 사용합니다. 직렬화·임시 파일 쓰기·동기화를 마친 뒤 파일 하나를 교체하며, 교체 전에 실패하면 기존 내용과 권한을 보존하고 임시 파일을 정리합니다. 파일 여러 개나 WG 여러 개를 하나의 트랜잭션으로 처리하는 방식은 아니므로, 중간에 중단되면 해당 단계부터 다시 실행합니다.

운영 회귀는 `test_fresh_domain_vocabulary.py`, `test_extract_section_domains.py`, `test_merge_wg_synonyms.py`, `test_domain_utils.py`, `test_audit_capability_mapping_coverage.py`, `test_apply_base_to_ran.py`를 사용합니다. 합성 fixture 결과는 실제 전체 사전 정확도·전체 WG 구축 인수와 구분합니다. 실제 선택 입력·CQ·산출물의 결과는 해당 실행 기록에 남깁니다.
