# 도메인 용어와 수동 설정

업무 용어·동의어·추출 키워드를 선언하고, 각 PC에서 받은 자료와 함께 WG별 사전을 생성합니다.
먼저 바꾸려는 대상에 맞는 설정 파일을 고릅니다.

| 직접 편집하는 설정 파일 | 바꾸는 내용 |
|---|---|
| `domain_synonyms_base.json` | 공통 `synonyms` 그룹의 정의·용어 |
| `tsg/RAN/formal/<WG>/domain_synonyms_base.json` | WG별 `synonyms`와 사용할 공통 그룹 `metadata.global_groups` |
| `tsg/RAN/formal/<WG>/domain_keywords.json` | `section_domain_keywords`·`text_domain_keywords`·`new_domain_keywords` 등 추출 기준 |
| `block_keyword_mapping.json` | 블록 리포트의 도메인 매핑 |
| `feature_catalog.yaml`·`feature_catalog_schema.yaml` | 기능 카탈로그와 항목 계약; [카탈로그 안내](FEATURE_CATALOG_README.md) 참조 |

WG base의 `metadata.source_boundary`는 `curated-v1`을 유지합니다. 원문 근거로 승인된 별칭은
해당 provenance·SHA 계약을 함께 확인합니다. 직접 편집한 설정에는 업무상 의미와 자료 출처를 기록합니다.
원문 인용을 담는 개인 검토 입력은 설치 안내의 로컬 입력·Git 제외 경로에서 생성합니다.

`ts_source_context_splits.json.gz`는 새 PC에서 빈 출처 분할 계획으로 시작합니다.
일반 TS 파싱은 내려받은 원문으로 진행하며, 개별 판본의 추가 분할 검토를 등록하면
그 판본의 원문 SHA와 출처·토큰 검사를 함께 적용합니다. 원문이 담긴 개인 계획은 로컬에 보관합니다.

`domain_synonyms.json`·`domain_synonyms_merged.json`·`section_domain_mapping.json`·
`cr_domain_index.json`·`tr_new_domains.json`은 각 PC의 자료에서 재생성하는 산출물입니다.
직접 편집한 설정의 변경은 [어휘 도구 안내](../../scripts/tsg/RAN/domain-vocab/README.md)의
선행 입력·01→02→03→04 `--fresh`→05→08 순서로 반영합니다. 기존 출력에 직접 편집한 내용은
먼저 직접 편집하는 설정 파일로 옮기고 백업합니다. 새 생성 결과와 선택 WG의 출처·검사를 확인합니다.

답변 검색·도메인 도구·회의 및 추이 리포트는 사전을 읽어 용어 맥락·분류에 사용합니다.
최신 사전은 이를 사용하는 도구를 새로 실행해 확인하고, 변경한 용어가 실제 질문·검색·리포트에
어떻게 사용되는지 대조합니다. 의미검색 probe는 전달받은 query를 임베딩하므로 원하는
검색어도 함께 설계합니다. 어휘 변경만으로 기존 벡터를 다시 만들 필요는 없으며,
chunk·벡터 payload·모델을 바꾸면 [임베딩 안내](../../docs/common/process/internal_embedding_guide.md)를 따릅니다.

새 속성·관계는 [온톨로지 안내](../../docs/common/process/internal_ontology_guide.md#사용자-속성관계-확장하기),
개인 분석·스킬은 [에이전트 작업 안내](../../docs/common/process/internal_agent_workflow.md#7-제공된-예시에서-자신의-기능으로-발전시킨다)에서 이어갑니다.
