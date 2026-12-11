# Spec·데이터·온톨로지 검증 도구

코드의 정적 검사와 실제 데이터 조회 도구를 모았습니다. 각 도구의 PASS는 아래 표에 명시한
입력·표본·판정 조건에 대한 결과입니다. 전체 상태는 목적에 맞는 검사 결과를 함께 대조해 확인합니다.

## 도구

| 파일 | 실제 검사 범위와 한계 |
|---|---|
| `spec_body_audit.py` | Spec 본문의 모델 사양·내부 경로·운영 상세·변경 이력·분포 통계 등 가이드 위반을 찾습니다. Appendix A와 코드 블록은 제외합니다. 기준은 [Spec 개선 가이드](../../../docs/tsg/build/process/spec_improve_guide.md)입니다. |
| `spec_residue_audit.py` | 다른 WG에서 복사된 핵심 규격·도메인 용어·문서 번호·회의 접두·포트·컬렉션 표기의 잔재를 찾습니다. 비교·예시 문맥을 제외하며 검출 항목은 후속 검토가 필요합니다. |
| `wg_defaults_audit.py` | 파일이 속한 WG와 코드의 기본 WG·포트·컬렉션·회의 접두·문서 경로·TDoc 접두를 대조합니다. 기대값은 `common/axis.py`에서 읽습니다. |
| `check_wg_table_integrity.py` | AST로 다중 WG 조회 표를 찾아 중복 키와 다른 WG를 가리키는 값을 검출합니다. 자기 WG의 기본값 검사와 함께 사용합니다. |
| `audit_tr_impact_grounding.py` | RAN1~5의 `tr_impact_mapping.csv`를 TSG_RAN Phase-5의 근거 수집·판정 모듈로 독립 대조합니다. TR과 기존 최신 TS 절의 주제적 관련성을 측정하며 편집 결과 타입·NoChange를 재현한 결과로 해석하지 않습니다. Neo4j에는 적재하지 않습니다. |
| `audit_extraction_completeness.py` | 선택한 원본 docx의 패턴 출현 수와 Qdrant 청크에 패턴이 포함된 수를 비교합니다. 두 수의 단위와 범위가 달라 비율을 추출 커버리지로 해석할 수 없습니다. docx 읽기 오류를 결과에 남기고, 잘못된 스크롤 응답과 반복 offset은 해당 컬렉션의 조회 오류로 보고합니다. WG 또는 전체 범위를 명시해야 합니다. |
| `check_meeting_folders.py` | 회의 폴더 이름과 수집·압축 해제·변환 단계의 연결을 확인합니다. 기본 범위는 RAN2~5입니다. 중복·미해석 이름·누락 디렉토리가 모두 실패로 처리되는 검사는 아닙니다. |
| `validate_chunk_quality.py` | 공용 청커가 본문을 로컬 토크나이저로 다시 세어 청크 크기 조건을 검사합니다. 필수 컬렉션 조회·scroll·토큰 계수 오류는 실패로 보고하며 ASN.1 조회 실패는 부재와 구별해 `?`로 표시합니다. 큰 청크의 원인 분류는 본문 특징에 따른 추정입니다. |
| `verify_vid_references.py` | WG 전체 Spec에서 본문 참조와 Appendix A 정의의 합집합을 비교합니다. 각 파일 내부의 참조 무결성은 보장하지 않습니다. |
| `parsing_audit.py` | RAN1~5의 Neo4j에 여섯 영역의 쿼리 19개를 실행합니다. HTTP·Cypher·응답 형식 오류는 evidence에 남깁니다. 일부 요약 수치에는 오류와 누락을 구분하지 못하는 한계가 있으며, 중복 키 쿼리는 20개까지 반환합니다. |
| `vdb_audit.py` | RAN1~5의 tdoc·ts·cr·tr 컬렉션을 조회합니다. point 수는 exact count API로 읽고, payload는 앞 500개, 벡터는 앞 10개를 봅니다. 무작위 표본이나 전수 품질 검사는 아닙니다. 조회·응답 형식·표본 계산 오류를 단계별로 남기고 다음 조회와 컬렉션을 계속 처리합니다. 오류가 있으면 종료 코드 1을 반환합니다. |
| `vdb_auxiliary_provenance.py` | `vdb_audit.py --auxiliary-provenance`로 실행합니다. 현재 ASN.1·capability·IE 설명 보조 컬렉션의 모든 payload를 스크롤하고, 원문 표지의 판본·생성 코드로 재현한 본문·실제 Section/Spec·선언된 RRC/Capability FK를 대조합니다. 선별 KG 개체와 전체 원문 표 행을 구분합니다. `--reconcile-references <새 journal>`은 정의표로 오분류된 명시 교차참조만 full preimage 후 메타데이터로 교정하며 본문·ID·벡터를 보존합니다. |
| `vdb_vector_integrity.py` | `vdb_audit.py --all-vectors --out <receipt>`로 실행합니다. 선택한 컬렉션의 모든 dense 벡터 성분·차원·finite/nonzero norm과 실제 고유 ID 수·시작/종료 exact count를 검사합니다. gRPC로 읽기만 하며 최대 두 worker를 사용합니다. 선언된 임베딩 공간 검사와 의미·검색 relevance 평가는 구분합니다. |
| `prescan_corpus_shape.py` | Spec 작성 전에 파일 이름·회의 표기·문서 및 표의 구조를 조사합니다. 합격 판정을 하지 않습니다. 실제 처리 코드에서 규칙을 읽는 항목과 표본 범위가 있으므로 독립적인 전수 본문 검증으로 해석하지 않습니다. |
| `check_failure_identity_retention.py` | AST와 문자열 단서로 실패 항목 목록이 잘리는 코드를 찾습니다. 함수 범위와 이름 추론에 의한 오탐·미탐이 가능합니다. |
| `check_loader_chunk_accounting.py` | 적재 함수마다 건너뛰기 전에 남기는 기록과 수량 비교를 AST로 찾습니다. 다른 함수의 비교문은 해당 적재기의 근거로 사용하지 않습니다. 실제 입력과 적재 결과의 수량 대조는 실행 검증에서 수행합니다. |
| `ontology_verification/validate_ontology.py` | TTL의 구문·버전·구조·문서 참조를 검사합니다. 세부 조건은 [온톨로지 검증 안내](ontology_verification/README.md)에 있습니다. |

## 회귀 시험

| 파일 | 시험 대상 |
|---|---|
| `test_meeting_consistency.py` | 회의 이름의 bis 표기 일관성과 일반 `-e` 접미사 관측을 구분합니다. |
| `test_prescan_empty.py` | 존재하지만 비어 있는 `Docs` 디렉토리를 문서·pack 조사 모두의 빈 입력으로 기록하는지 검사합니다. |
| `test_loader_chunk_accounting.py` | 다른 함수의 비교나 실행될 수 없는 기록문으로 미기록 제외가 통과하는지 검사합니다. |
| `test_chunk_quality_metadata.py` | 토큰 메타데이터 교정의 본문 선택·preimage 저장·scroll 종료·연결 정리를 검사합니다. |
| `test_vdb_auxiliary_provenance.py` | 실제 원문 판본과 선언된 FK, 선택된 KG 개체와 전체 원문 표의 범위를 구분하고, 참조 교정의 전체 preimage·본문·벡터 보존을 검사합니다. |
| `test_vdb_vector_integrity.py` | 로컬 Qdrant 응답 fixture로 뒤쪽 페이지·성분의 NaN, 영벡터·차원 오류, 누락·중복 ID와 exact coverage를 검사합니다. |

## 사용

```bash
python3 -B scripts/common/validation/verify_vid_references.py --wg RAN1 --strict
python3 -B scripts/common/validation/validate_chunk_quality.py --wg RAN1
python3 -B scripts/common/validation/prescan_corpus_shape.py --help
python3 -B scripts/common/validation/audit_extraction_completeness.py --help
python3 -B scripts/common/validation/spec_residue_audit.py --wg RAN3 --strict
python3 -B scripts/common/validation/wg_defaults_audit.py --wg RAN2 --strict
python3 -B scripts/common/validation/check_wg_table_integrity.py --strict
python3 -B scripts/common/validation/vdb_audit.py --auxiliary-provenance --out /tmp/auxiliary-provenance.json
```

`parsing_audit.py`와 `vdb_audit.py`의 직접 실행은 실제 서비스를 조회하고 보고서를 저장합니다. 기존 보고서를 읽은 것과 새로 감사를 실행한 것은 구분해서 기록해야 합니다.

보고서 저장은 같은 디렉토리의 임시 파일을 완성한 뒤 교체합니다. 기존 파일의 권한은 유지합니다. 여러 보고서가 한꺼번에 교체되는 트랜잭션은 아닙니다.

## TR 영향 감사의 출력

`audit_tr_impact_grounding.py`는 Qdrant와 로컬 GPU를 사용하며,
`logs/common/tr-impact-grounding-audit/`에 `packs/{WG}/{trNumber}.json`과 `_audit_summary.json`을 씁니다.
전체 WG를 실행하면 `report.md`도 생성합니다. 팩의 TR 제목·컬렉션별 인코더·귀무 모형의 청크 수가
현재 입력과 일치하면 재사용합니다. 청크 수를 유지한 본문 변경은 이 캐시 조건으로 구분하지 못하므로,
그 경우 해당 팩을 비우고 다시 실행합니다.

## 저장소 무결성 검사와의 관계

[`data-integrity/`](../data-integrity/README.md)는 저장소 전체의 경로·참조·산출물 계약을 검사하고
전체 검사 실행기를 제공합니다. 이 폴더는 Spec·데이터 자체를 대조하는 도구를 모으며, 일부 도구는
그 실행기가 호출합니다. 현재 실행 목록은 `run_all_integrity_checks.py`에서 확인합니다.
