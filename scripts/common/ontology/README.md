# 온톨로지 적재·분류·감사

Phase-3 엔티티 적재의 공통 함수와 원문 분류·카탈로그·RDF·실제 그래프 감사 도구를 둡니다.
각 도구의 입력·반영 범위와 검증 기록을 함께 확인할 수 있습니다.

| 파일 | 역할과 사용 범위 |
|---|---|
| `entity_loader_common.py` | 각 WG phase-3 엔티티 적재기가 사용하는 추출·Cypher·연결·보고 공통 함수입니다. |
| `rdf_mapping.py` | 운영 검증기와 RDF exporter가 함께 쓰는 노드 식별자·core 데이터형·관계 predicate와 그래프 변환 함수입니다. 현행 스키마를 읽으며 DB 연결과 산출물 쓰기는 호출자에서 수행합니다. |
| `load_feature_instances_neo4j.py` | 원문 검수된 Feature 정본과 공통 트랜잭션 적재기를 호출하는 호환 진입점입니다. 정규 `phase-3/entity-loader/06_load_features.py`와 같은 근거 계약을 사용합니다. |
| `validate_feature_catalog.py` | 정본의 원문 SHA·정확한 인용·의미 assertion을 먼저 검증하며, `--source-only`는 이 경로를 실행합니다. Qdrant 교차 대조의 section 조회는 prefix 범위를 사용합니다. `--strict`는 disjoint 참조를 포함한 정합 오류를 실패로 처리합니다. |
| `reconcile_instance_contracts.py` | Feature 이름과 개정 간선을 정본에 대조하고, Summary의 문서 관계·CR Pack 원값 보존·ASN.1 접미사의 release 해석을 정합화합니다. 기본은 dry-run이며 `--apply`는 변경 전 값·간선 속성을 기록하고 WG별 트랜잭션에서 재검사한 뒤 반영합니다. ASN.1 규칙의 근거는 TS 38.331 A.3.1.2이며, 접미사가 없는 이름의 release는 원값을 유지합니다. |

RAN 정형 전용 분류·절 라벨·classType 감사와 CQ 재실행 도구는 [RAN 정형 공용 도구 안내](../../tsg/RAN/formal/common/README.md)에서 찾습니다.

[RAN 분류 도구](../../tsg/RAN/formal/common/README.md)의 `classify_sections.py`·`classify_procedures.py`와
이 폴더의 `load_feature_instances_neo4j.py`에서는 `--dry-run`과 `--apply`를 함께 사용할 수 없습니다.
카탈로그 적재기의 dry-run도 Neo4j 연결을 열며, 표시하는 적재 수는 후보 수입니다.
실제 분류·관계·prune·실패 기준을 바꾸려면 해당 정본과 결정 큐를 먼저 대조해야 합니다.

`load_entities`는 해당 entity 라벨의 전체 추출 스냅샷을 교체합니다. 양의 정수 배치 크기와
모든 원문 절의 해석을 쓰기 전에 확인하고, 적재·연결 수가 입력 수와 같을 때 관계 교체와
오래된 item 정리를 한 트랜잭션으로 확정합니다. 실행별 임시 표식은 같은 초에 연속 실행해도
교체 범위를 구별하며, commit 전에 제거합니다. `updatedAt`은 초 단위 시각을 유지합니다.
Procedure의 미선정 항목은 현행 분류 계약에 따라 SourceUnit으로 보존하며, 다른 라벨의 낡은 item은 정리합니다.

현재 그래프 연결은 위 감사 도구와 해당 단계의 CQ로 확인합니다. 입력·생성·적재 코드를 수정한 뒤 새 DB에 구축하거나, 기존 구축본을 복구할 때는 [자신이 보관한 백업의 복원 절차](../../../docs/common/process/internal_backup_guide.md)를 따릅니다.

현재 원문 의미 검수·정합화 도구:

| 파일 | 계약 |
|---|---|
| `feature_grounding.py` · `build_feature_grounding.py` · `load_feature_grounding.py` · `verify_feature_grounding.py` | 원문 SHA·정확한 인용·실제 엔티티 연결을 확인하고 FeatureAssertion과 evidence를 적재·재검증합니다. |
| `procedure_evidence.py` · `reconcile_procedure_sources.py` | 개별 절차와 메시지·ASN.1 모듈 등 SourceUnit을 원문 기준으로 구분합니다. 판정 provenance를 갱신할 때 일치하는 출처 관계의 신원·속성을 보존합니다. |
| `rebind_procedure_presentations.py` | 원문 문자 위치와 대조한 첨자 표시를 복구할 때 기존 절차 판정·판본·단어를 보존하며 정확한 인용 위치와 청크/집합 SHA를 갱신합니다. `--apply`는 실제 전체 source set을 먼저 검증하고 정본 manifest를 게시합니다. |
| `reconcile_resolution_vectors.py` | 전체 Resolution 벡터의 현행 source projection과 이메일 후보 연결을 복구 사본·generation fence·readback으로 정합화합니다. |
| `audit_live_semantics.py` | RAN1~5 및 TSG_RAN 전체 관계·데이터 속성의 core 역할, 상속된 disjoint class, functional 객체/데이터 값, asymmetric/irreflexive 관계, 실제 Spec/Section의 판본·키·필수 구조를 검사합니다. |
| `audit_formal_jsonld.py` | 현행 formal JSON-LD 전체의 선언된 클래스·속성·객체 IRI·datatype·lexical 계약을 표준 RDF 파싱으로 검사합니다. `--validate-structure`는 RAN4/5의 정식 direct-loader parsed TS 기저 입력까지 포함해 WG별 구조 closure에 core SHACL/RDFS를 적용합니다. |
| `canonicalize_formal_instances.py` | 스키마에 맞는 RDF context와 참조를 재생성합니다. `--contexts-only`는 원래 `@graph`를 보존하고 term binding만 갱신합니다. `--file`로 대상 파일을 선택하며, `--write`는 원본 압축 사본·저널·원본 SHA 재검사·atomic 교체·readback을 적용하고 실패 시 복구합니다. |
| `jsonld_context.py` | JSON-LD 생성 코드·RDF 감사기·공용 RDF mapping이 공유하는 core context·참조 IRI·datatype 변환 함수입니다. `canonical_document`로 직렬화할 문서의 binding을 구성합니다. |
| `reconcile_liaison_references.py` | 실제 spreadsheet 셀과 문서 SHA·인용을 대조한 선두 문서 번호로 liaison 참조를 확인합니다. 기본 실행은 읽기 조회이며, `--apply`는 JSON-LD와 Neo4j의 `REPLY_TO`·`REPLY_IN`을 preimage·트랜잭션·readback으로 정합화합니다. |
| `reconcile_tdoc_body_source_metadata.py` | 등록 정보와 실제 원문 표지 정보를 각 provenance로 보존해 Phase-6/8 검색 산출물과 Qdrant payload에 투영합니다. `--wg`와 `--out`을 지정하며, `--apply` 또는 `--resume`은 원문·point preimage와 generation fence·readback을 사용합니다. 본문·ID·순서·벡터는 보존합니다. |
| `review_cq_competency.py` | 현행 CQ와 core 스키마의 정적 규칙으로 질의의 검증 범위를 분류합니다. `--out`에 입력·질의 SHA와 중첩 가능한 분류를 기록하며, 실제 질의 실행과 원문 의미 평가는 별도 절차로 다룹니다. |

결정의 대상별 승인·철회·부분 채택은 `scripts/tsg/RAN/formal/common/decision_disposition.py`의 원문 계약을 따릅니다. TR의 반영·논의·권고 구분은 [TR 원문 근거 계약](../../../docs/tsg/build/standards/tr_source_evidence_contract.md)을 따릅니다.

문서 목록 밖 실제 CR과 원문으로 판정한 신원은 `scripts/tsg/RAN/formal/common/tdoc_source_supplements.py` 및 `tdoc_source_identity_corrections.py`가 검증합니다. 같은 디렉토리의 `reconcile_tdoc_source_supplements.py`는 선택한 Phase-1 문서·관계를 증분 반영하고, `tdoc_supplement_vectors.py --wg RAN5 [--apply]`는 일반 Phase-6/8 파서를 재사용해 검색 산출물을 동기화합니다. 이 도구들은 원문 SHA·정확한 표지·전체 회의록 entry·실제 endpoint를 검사하며, 복구 사본과 적용 후 readback을 보존합니다. `--apply`를 생략하면 반영 전 계획만 기록합니다. 정식 생산 경로에서 다시 사용하는 도구와 검증 기록은 유지하고, 일회용 탐색 파일은 정리합니다.

원문 자체의 문서 종류는 `tdoc_source_classification.py`가 검증하는 표지·문서 번호·CR 번호·전체 report entry로 판정합니다. 문서 종류와 해당 회의의 승인 처분은 각각의 원문 계약을 따릅니다. 일반 문서 보완은 `tdoc_document_supplements.py`가 Word·공식 spreadsheet·presentation의 실제 신원을 검사합니다. Phase-6의 Word 파서는 Word 원문에 적용하며, native workbook의 변환본은 원본 SHA와 별도 lineage를 유지합니다.


## 회귀 시험

각 시험은 아래 공통 함수와 생성 코드·적재기의 계약을 대조합니다. 서비스 조회와 실제 데이터 감사는 위 운영 도구에서 수행합니다.

| 파일 | 시험 대상 |
|---|---|
| `test_audit_formal_jsonld.py` · `test_audit_live_semantics.py` · `test_canonicalize_formal_instances.py` · `test_jsonld_context.py` | RDF 선언·IRI·datatype, 상속된 disjoint class, context 정규화, 실제 적재기의 참조 해석과 원문 보존·동시 변경 방어를 검사합니다. |
| `test_procedure_evidence.py` · `test_native_word_conversion.py` | 특정 판본과 연결된 절차·SourceUnit 분류, 원문 변경·누락·중복 검출과 native Word 복구의 XML·텍스트·산출물 간 일치를 검사합니다. |
| `test_rebind_procedure_presentations.py` | 정확한 인용·판본·본문 preimage를 검증하며 단어 변경·잘못된 위치·별도 판본 분할에서 기존 판정의 재사용을 차단합니다. |
| `test_reconcile_procedure_sources.py` | Procedure·SourceUnit의 일치하는 출처 관계를 보존하고, 대상·관계 종류·동시 변경을 구별하는 갱신 경계를 검사합니다. |
| `test_feature_grounding.py` · `test_load_feature_grounding.py` · `test_reconcile_instance_contracts.py` | Feature 원문 근거·실제 관계·RDF 신원, 검증 범위와 적재 전 차단, 문서 참조·release·이름 정합화 계약을 검사합니다. |
| `test_resolution_vectors.py` · `test_tdoc_supplement_vectors.py` | 정확한 본문을 기준으로 한 벡터 재사용, 완전한 generation 이후의 정리, 원문·벡터·추가 lineage 보존과 readback을 검사합니다. |
| `test_tdoc_body_source_metadata.py` · `test_tdoc_source_metadata.py` · `test_tdoc_source_classification.py` · `test_tdoc_reference_fields.py` | 등록 정보와 원문 표지 정보의 분리, 문서 종류·판정 근거, source overlay와 liaison 참조의 공통 문법을 검사합니다. |
| `test_reconcile_tdoc_source_metadata.py` · `test_tdoc_classified_views.py` · `test_tdoc_reconciliation_batches.py` · `test_tdoc_source_extensions.py` | 스트리밍·재개 시 원문과 알 수 없는 필드 보존, 고유 신원·endpoint, 복구 계획의 SHA fence와 배치 readback을 검사합니다. |
