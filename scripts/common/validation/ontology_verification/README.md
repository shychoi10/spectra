# 온톨로지 검증 모듈

TTL 파일의 구문·버전·구조·문서 참조를 검사하고, `--data`를 지정하면 실제 RDF 인스턴스에 RDFS 추론과 로컬 SHACL을 실행합니다. 결과에는 실행한 검사와 인스턴스 focus 범위가 기록됩니다.

## 검사 항목

| 항목 | 구현한 검사 |
|---|---|
| `syntax` | rdflib가 TTL을 파싱할 수 있는지 확인하고 클래스·객체 속성·데이터 속성 수를 셉니다. 클래스와 속성이 모두 없는 입력은 실패합니다. |
| `version_sync` | TTL의 `owl:versionInfo`와 `ontology/README.md`의 해당 스키마 표 행을 비교합니다. 루트 `progress.md`가 있으면 그 버전도 읽습니다. 대상 행이나 버전이 없거나 값이 다르면 실패합니다. |
| `structure` | 객체·데이터 속성의 domain과 객체 속성 range를 전체 IRI로 확인합니다. union/intersection 구성원과 RDF 목록도 검사하고, FOAF 같은 외부 클래스 참조를 허용합니다. 일부 XSD range를 확인하며, 역관계의 반대 방향 선언·class label 누락·미참조 클래스는 경고로 기록합니다. |
| `doc_consistency` | Spec에서 찾은 클래스 이름이 TTL에 있는지와 Phase 표기를 검사합니다. TTL에만 있고 문서에 없는 클래스는 별도 결과에 남깁니다. 요소 개수 비교 함수는 현재 비활성화되어 있습니다. |
| `shacl` | `--data`의 실제 RDF를 대상 TTL·shapes로 검증합니다. RDFS 추론을 적용하고 입력의 고유 focus 수·shape별 focus 수·위반 보고서를 기록합니다. 빈 입력과 focus 0은 실패입니다. |

정적 문서 검사는 클래스 지역 이름을 사용하고, 구조 검사의 일부 경고도 지역 이름으로 표시합니다. `rdfs:comment` 존재 검사는 별도 대상입니다. 실제 인스턴스에 도달했는지는 `shacl` 결과의 입력 triple 수와 focus 수로 확인합니다.

## 사용

```bash
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --verbose
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --json
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --check syntax
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --check syntax --report --output /tmp/ontology-check.md
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --ttl path/to/custom.ttl
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py \
  --check shacl --data path/to/instances.ttl --json
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py \
  --check shacl --data path/to/instances.jsonld \
  --required-class 'https://w3id.org/spectra#Procedure' --json
```

기본 TTL은 `ontology/schema/tdoc-ontology.ttl`입니다. 단일 항목 실행은 해당 항목의 결과를 출력합니다. JSON 또는 보고서 출력과 `--verbose`를 함께 지정하면 상세 콘솔 출력을 섞지 않습니다.

`--check shacl`에는 `--data`가 필수입니다. 전체 검사에 `--data`를 더하면 정적 네 검사와 SHACL을 함께 실행합니다.
`--data`를 사용할 때는 전체 검사 또는 `--check shacl`을 선택합니다. `--shapes`와 `--required-class`도 `--data`와 함께 사용합니다.
shapes의 기본 위치는 대상 TTL과 같은 폴더의 `<이름>-shapes.ttl`이며, `--shapes`로 다른 파일을 지정할 수 있습니다. `--required-class`는 반복 지정할 수 있고, 각 IRI에 대응하는 targetClass shape와 해당 타입의 입력 인스턴스가 있어야 통과합니다.

focus 수는 입력의 명시적 타입·클래스 상속과 shapes의 관계 타깃에서 계산합니다. 스키마 자체를 인스턴스 수에 포함하지 않습니다. 정형 shapes의 targetClass는 Feature·다섯 spec-body entity·Spec·Section, EvidenceAssertion·EvidenceFragment·DecisionDisposition·FeatureAssertion·TRImpact입니다. Tdoc·CR·Meeting 중심의 입력을 검토할 때는 해당 단계의 JSON-LD·CQ 검사도 함께 사용합니다. 이메일은 `--ttl ontology/schema/email-ontology.ttl`을 지정하면 그 shapes를 사용합니다. OWL imports의 원격 다운로드는 사용하지 않고 선택한 로컬 파일로 검증합니다.

주장 제약은 승인 대상·처분, Feature 관계의 주어·술어·목적어, TR 반영 상태와 실제 인과 간선을 검사합니다. `source_verified` 주장은 검토 방법과 원문 경로·SHA-256·위치·인용문을 갖추며, 복수 문헌은 `hasEvidence`로 각각의 EvidenceFragment에 연결합니다. SHACL 통과와 원문 의미 대조 결과는 각각 기록합니다. 후자는 해당 주장 생산·적재 모듈의 파일 해시·구간 재검증과 도메인 관계 검토가 담당합니다.

`--json --output`은 JSON을 저장합니다. `--report`의 기본 저장 위치는 `logs/common/validation/ontology_verification_report.md`이며 `--output`으로 바꿀 수 있습니다. 저장할 부모 디렉토리를 준비하고, 같은 디렉토리의 임시 파일을 완성한 뒤 교체합니다. 기존 보고서를 보존하는 시험과 새 TTL 검증은 서로 다른 실행입니다.

JSON의 전체 실행 결과에는 `checks`와 `summary`가 있고, 단일 항목 결과에는 `check`와 `result`가 있습니다. 이전 출력 예시의 클래스 수·버전·PASS 수를 현재 실행 결과로 옮기지 않습니다.

## 종료 상태

검사 결과에 실패가 있으면 종료 코드 1, 실패가 없으면 0입니다. 경고만 있는 결과는 종료 코드 0입니다. SHACL 입력 읽기·파싱·엔진 예외는 실패 결과의 `issues`에 기록합니다. 다른 정적 검사에서 발생한 예외의 변환 범위는 각 검사기를 따릅니다.

## 구성과 변경

실행기는 `validate_ontology.py`, 검사기는 `checkers/syntax.py`, `version_sync.py`, `structure.py`, `doc_consistency.py`, `instances.py`입니다. 검사기 패키지는 상대 import를 사용합니다.

의미·범위 회귀 검사는 다음 명령으로 실행합니다. 공유 식별자와 결정 기록의 플래그에 의한 타입 보존, Feature 구성 범위, 근거가 있는 ASN.1 지원 목록, Spec 허브·Release·키 무결성, 빈 focus 거부와 CLI 종료 상태를 확인합니다.

```bash
python3 -B -m unittest discover -s scripts/common/validation/ontology_verification -p 'test_*.py' -v
```

새 검사 항목을 추가하려면 판정 조건을 먼저 정하고, 결과 자료형과 실행기의 등록·출력·종료 상태를 함께 맞춥니다. 기준이나 온톨로지 의미를 바꾸는 결정은 이 정리 작업에서 집행하지 않습니다.
