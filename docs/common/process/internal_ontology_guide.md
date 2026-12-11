# 원문에서 로컬 온톨로지를 구축하는 방법

SPECTRA는 각 PC에서 공식 원문을 받고, 구조를 추출해 지식 그래프와 의미 검색 저장소를 만듭니다.
그래프의 항목·관계와 검색한 본문을 원문까지 추적하는 것이 구축의 핵심입니다.
이 문서는 **구축 경로를 이해하고, 자신의 업무에 필요한 속성·관계를 추가하는 방법**을 설명합니다.
첫 설치 명령은 [사내 설치 안내](internal_install_guide.md), 단계 순서는
[stages.yaml](../../../scripts/common/bootstrap/stages.yaml)이 기준입니다.

아래 명령은 현재 구축에 사용하는 저장소 루트에서 실행합니다. `PY`는 설치 안내에서
지정한 설치 Python의 절대 경로를 유지하세요. 소량 검증의 `source_only_work_root`에도
같은 `PY`를 사용합니다. 새 터미널에서는 [설치 안내 5.1절](internal_install_guide.md#51-공식-ts-한-개로-처음-검증한다)의
작업 폴더·Python 준비 절차를 따르세요.

| 지금 필요한 작업 | 바로 읽을 곳 |
|---|---|
| 원문에서 KG·Vector DB가 만들어지는 과정 이해 | 아래의 구축 경로와 온톨로지 정의 |
| 자신의 원문으로 관계 검토 자료 준비 | [개인 원문에서 검토 입력 만들기](#개인-원문에서-검토-입력-만들기) |
| 새 속성·관계를 만들고 작은 예제로 확인 | [사용자 속성·관계 확장하기](#사용자-속성관계-확장하기) |
| 새 TR의 반영 근거를 검토해 갱신 | [TR 영향 입력과 근거를 갱신하기](#tr-영향-입력과-근거를-갱신하기) |

## 먼저 이해할 용어

| 용어 | SPECTRA에서의 의미 | 예시 |
|---|---|---|
| 원문 | 공식 사이트에서 받은 자료 | 회의 ZIP, TS·TR 문서, CR, 이메일 |
| 파싱 | 원문에서 항목·구조·식별자를 추출하는 처리 | 문서 메타데이터, 규격의 절·표·참조 추출 |
| 온톨로지 | 항목의 종류·속성·관계를 정의한 설계 | TDoc·Meeting·Section과 그 연결 |
| 인스턴스 | 원문에서 얻은 구체적인 항목 | 특정 회의, 기고문 한 건, 특정 버전의 절 |
| JSON-LD | 파싱한 항목과 관계를 적는 구조화 파일 형식 | 그래프 적재 전 검증하는 중간 산출물 |
| RDF | 주어·관계·대상의 세 요소로 지식을 표현하는 방식 | 문서와 회의의 관계를 나타내는 진술(triple) |
| IRI | 항목·속성·관계를 식별하는 이름 | 클래스나 관계를 가리키는 식별자 |
| KG | 인스턴스와 관계를 저장한 지식 그래프 | Neo4j의 노드와 관계 |
| 임베딩 | 원문 구간의 의미를 표현하는 수치 벡터 | 로컬 bge-m3가 만든 1024차원 벡터 |
| VDB | 벡터와 원문 식별자를 저장한 의미 검색 저장소 | Qdrant 컬렉션 |
| payload | 벡터와 함께 저장하는 본문·출처 등의 필드 | 문서·절 식별자, 원문 본문 |
| SHACL | 그래프 데이터의 구조·속성 제약을 표현하는 규칙 | 필수 속성·관계·값 유형 확인 |
| CQ | 구축한 지식으로 답할 수 있어야 하는 검증 질문 | 특정 회의·문서·관계에 관한 질의와 판정 조건 |
| 검토 단언 | 원문과 대조한 관계·판정 및 그 검토 기록 | “이 Feature가 이 Procedure를 사용한다”는 주장과 근거 |
| 실행 기록(receipt) | 사용한 입력과 실행 결과를 확인할 수 있는 기록 | 파일 경로·SHA-256·검사 결과·적재 범위 |

SHA-256은 파일 내용을 식별하고 변경 여부를 대조하는 해시값입니다.

온톨로지 정의는 코드와 함께 전달합니다. Neo4j·Qdrant의 실제 데이터는 설치 PC가 받은 원문에서
생성합니다. 동일한 코드라도 선택한 WG·회의·규격 버전·수집 시점에 따라 생성 범위가 달라지므로
선택 범위와 출처 기록을 함께 보관합니다.

## 구축 경로

```mermaid
flowchart TD
  A["회의 목록·WG 규격 매핑"] --> B["공개 원문 다운로드"]
  B --> C["압축 해제·문서 변환"]
  C --> D["자료 파싱"]
  D --> I["그래프 적재 입력"]
  I --> E["Neo4j 관계 그래프"]
  D --> J["검색용 본문 청크"]
  J --> F["로컬 bge-m3 임베딩"]
  F --> G["Qdrant 의미검색"]
  E --> H["승인 에이전트의 근거 조회"]
  G --> H
```

같은 원문에서 그래프와 벡터를 만들고, 두 저장소의 근거를 함께 조회합니다.

원문 유형은 회의 TDoc·최종 보고서, TS, TR, CR, 이메일입니다. 회의 문서와 목록은 Phase 0의
수집·압축 해제·변환을 거쳐 구축 입력으로 준비합니다. TS 파서는 `data/corpus`의 다운로드·변환
산출물을 읽습니다. TR 입력은 해당 원문을 규격별 입력에 연결하는 준비 단계를 거칩니다.
기존 PC의 파싱 결과·KG·벡터 파일을 이 경로의 입력으로 사용하지 않습니다.

### WG별 적재 입력과 판본 범위

RAN1~3의 TS와 RAN1~4의 TR은 JSON-LD를 생성해 적재합니다. RAN4·RAN5의 TS는
release가 명시된 `parsed_ts` JSON을, RAN5의 TR·CR은 각각 `parsed_tr`·`parsed_cr` JSON을
직접 적재합니다. 중간 파일 형식은 달라도 모두 실제 로더 입력을 검사한 뒤 구축합니다.

| 대상 | 실제 적재 입력 | 구축 SHACL에서 읽는 자료 |
|---|---|---|
| RAN1~3 TS·RAN1~4 TR | 생성한 JSON-LD | 해당 JSON-LD |
| RAN4·RAN5 TS·RAN5 TR·CR | `parsed_ts`·`parsed_tr`·`parsed_cr` JSON | 같은 입력에서 구성한 검사용 RDF |
| 공통 Spec 허브 연결 검사 | Phase 1의 `specs.jsonld`·`releases.jsonld`와 Phase 3 입력 | 규격·Release별로 연결한 RDF |

RAN4·RAN5 TS는 기존 `p3.release_integrity`가 절·표·그림의 식별자, 참조와 판본 정합성을 대조합니다.
공통 SHACL 게이트는 같은 `parsed_ts` 입력에서 검사용 RDF를 구성하여 실제 로더가 다루는
절 계층·규격 소속·참조·표·그림의 양방향 관계를 표현합니다. 이 RDF에는 아래의 문서 내 값·
Spec 허브 연결 프로필을 적용합니다. 검사 결과의 `files`와 `profile`에서 입력 경로와
적용 프로필을 확인할 수 있습니다. 전체 교차파일 SHACL 감사나 실제 DB 그래프와의
일치 검사는 별도로 수행합니다.

TR의 과거 release별 확장 경로는 현재 RAN1·RAN2·RAN4·RAN5에 제공됩니다. RAN3 TR은
최신 문서 경로를 사용합니다. RAN3의 과거 TR까지 확장하려면 release 원문의 선택·절 식별자,
그래프 적재·벡터 payload와 release 검색 필터를 함께 구현하고 작은 판본 비교 예제로 확인합니다.
CQ 파일은 검증 질문의 정의이며, 각 PC의 구축·질의 결과는 실제 실행한 WG·범위의 결과로 확인합니다.

### 그래프와 벡터는 어떻게 연결되나요?

예를 들어 규격의 특정 절에 관한 질문을 받으면 Qdrant에서 관련 원문 구간을 찾고, 그 구간의
문서·절 식별자를 사용해 Neo4j의 구조와 관계를 조회합니다. 승인 에이전트는 원문 구간과 절·버전·
조건을 대조해 결과를 작성하고, 검색·인용 근거를 실행 기록에 남깁니다. 이 예시는 처리 방식의 설명이며
실제로 질문을 실행하고 결과를 확인하는 절차는 [사용자 매뉴얼](internal_user_manual.md)을 따릅니다.

Qdrant payload의 식별자와 Neo4j의 식별자가 연결점입니다. 그래프만 준비하면 관계 조회가 가능하고,
벡터만 준비하면 관련 구간 검색이 가능하지만, SPECTRA 답변 절차는 두 저장소의 실제 근거 조회를
함께 사용합니다. 구축 완료를 볼 때도 노드 수와 벡터 수뿐 아니라 각 단계의 검증 결과를 확인합니다.

## 온톨로지 정의의 위치와 의미

정형 자료의 정의는 [tdoc-ontology.ttl](../../../ontology/schema/tdoc-ontology.ttl), 구조 제약은
[tdoc-ontology-shapes.ttl](../../../ontology/schema/tdoc-ontology-shapes.ttl)에 있습니다.
이메일은 [email-ontology.ttl](../../../ontology/schema/email-ontology.ttl)과
[email-ontology-shapes.ttl](../../../ontology/schema/email-ontology-shapes.ttl)을 사용합니다.
세부 속성과 관계는 이 파일들과 해당 WG·Phase 설계에서 확인합니다.

구축 단계에서는 입력 구조 검사, SHACL 검사와 단계별 CQ를 실행합니다.
`p4.jsonld.validate`·`p5.jsonld.validate`는 RAN1~RAN5에서 실제 CR·TR 적재 입력을
자료와 대조합니다. WG별 JSON-LD와 RAN5의 직접 JSON 경로를 구분하여, 선택 문서의
누락·선택 범위 밖 자료의 포함·중복 식별자, CRPack·절·규격의 양방향 참조, TR 영향 목록·원문 근거를
확인합니다. RAN1에서는 기존 상세 검사도 이어서 실행합니다. 이 구조 검사는 적재 전에
수행하며, 선택한 자료에서 실제 검색이 가능한지는 해당 WG의 후속 CQ로 확인합니다.

정형 자료의
`p1.shacl`·`p3.shacl`·`p4.shacl`·`p5.shacl`은 선택 WG의 실제 적재 입력을 작은 배치로 읽습니다.
검사 결과는 해당 WG·Phase 로그의 `shacl-local-values.json`에 저장합니다.

> **SHACL 결과를 읽을 때:** 구축 게이트는 문서 내 값 제약과 Spec 허브·Release 연결을
> 검사합니다. 다른 클래스까지 포함한 교차파일 관계·논리·SPARQL 제약은 아래의
> `validate_ontology.py --check shacl`로 별도 확인합니다. 두 검사 결과를 구분해 기록하세요.

정형 자료의 구축 SHACL은 **문서 내 값 제약**과 **Spec 허브 연결 계약**을 검사합니다.
로컬 shapes의 필수 필드·허용값·자료형·관계 식별자(IRI) 조건을 적용하고, 스키마에 선언한 속성의 자료형도 확인합니다.
배치 기본값은 250개 항목입니다. 결과에는 적용한 profile, 입력 파일과 검사 대상 수,
교차파일 감사에서 확인할 제약의 종류·건수를 기록합니다. Phase 4의 Section 문서는 기존 절의
`modifiedByCR` 관계를 갱신하는 부분 문서이므로, 소속 규격의 필수 여부는 완전한 절 입력을
읽는 Phase 3에서 확인합니다. 새로 보완한 문서·회의·조직 등 핵심 클래스의 shape는
IRI 식별자와 제공된 식별 속성의 자료형을 검사합니다. 각 생성 도구가 제공하는 메타데이터 범위는
기존 파서·적재 계약을 따릅니다.

`p3.shacl`은 별도로 Phase 1의 실제 `specs.jsonld`·`releases.jsonld`와 Phase 3의
Spec 변형을 연결합니다. 선택 TS의 규격·Release 대상이 Phase 1 산출물에 준비되어 있어야
합니다. 연결 대상이 빠졌다면 선택 범위와 reference 생성 결과를 확인하고 다시 구축합니다.
검사기는 생성 RDF의 식별자·타입·규격 메타데이터를 임시 SQLite에 저장한 뒤, Spec 하나와
그 허브·Release만 작은 RDF 묶음으로 읽습니다. 원문이나 DB에서 대상을 보충하지 않습니다.
원본 `SpecHybridShape`·`InReleaseOfHubTargetShape`의 `sh:class`·`sh:xone`·중첩 규칙과
SPARQL 조건을 그대로 실행하여 허브 부재·다른 클래스·역할 혼합·규격 번호 불일치·Release
이름 불일치를 차단합니다. `(specNumber, specRelease)` 중복은 묶음 전체의 임시 인덱스로
확인합니다. 결과의 `connected_spec_hubs`에는 적용 shape와 검사한 Spec·변형 수가 기록됩니다.
임시 인덱스는 정상 종료와 실패 시 모두 정리합니다.

소량 smoke도 TS 표지에서 읽은 규격·Release를 Phase 1의 실제 reference 생성 함수에 넣고,
정규 JSON-LD를 게시한 뒤 공용 운영 적재 함수를 호출합니다. Phase 3 적재 직후
`graph-contract` 단계가 실제 DB의 허브·Release 식별자와 연결을 다시 확인합니다.
회의 목록 파싱은 별도 범위이며, Spec·Release를 검증 DB에 수동 Cypher로 보충하는 절차는 사용하지 않습니다.

다른 클래스의 교차파일 관계·논리 조건·SPARQL 제약까지 대조하려면 연결된 RDF 입력을
준비해 [온톨로지 검증기](../../../scripts/common/validation/ontology_verification/README.md)를 실행합니다.
아래 `SPECTRA_RDF_DATA`에는 같은 WG·판본의 관계 대상까지 포함한 실제 RDF 파일 경로를 넣습니다.

```bash
SPECTRA_RDF_DATA=''  # 연결된 RDF 입력의 경로
"$PY" -B scripts/common/validation/ontology_verification/validate_ontology.py \
  --check shacl --data "$SPECTRA_RDF_DATA"
```

이 전체 SHACL 검사는 로컬 스키마와 shapes, RDFS 추론을 사용하고 입력 진술 수와 규칙별
검사 대상 수를 기록합니다. 정형 구축의 `document-local-values`·`connected-spec-hubs` 통과와 전체 SHACL 통과는
결과에 각각 구분해 남깁니다. 빈 입력이나 검사 대상 0건은 입력 준비 상태를 확인하도록 실패 처리합니다.

이메일은 정규화 직후 `email.p0.shacl`이 스레드별로 메시지·발신자까지 포함한 RDF를 구성하고,
이메일 구조 shapes 전체를 실행합니다. 속성과 식별자는 실제 E-1 적재기와 공통 변환 함수를
사용합니다. 결과는 해당 WG의 이메일 Phase 0 로그 `shacl-structure.json`에 저장합니다.
메일과 정형 자료를 잇는 `ANCHORS`의 속성·상태 조건은 E-1 적재기와 이메일 CQ에서 확인합니다.

`email:companySurface`는 발신자 소속의 원문 표기를 보존하는 선택 속성입니다. 기본 E0·E1
경로는 발신자 원문(`sender_raw`)을 보존하며, 회사 표기를 따로 추출해 이 속성에 적재하지는
않습니다. 업무에서 이 속성을 사용하려면 확인된 원문 표기와 추출 규칙을 정하고 정규화·적재·
SHACL·CQ를 함께 확장합니다. 아래 [사용자 속성·관계 확장 절차](#사용자-속성관계-확장하기)를
따라 E0 정규화, 해당 WG의 E1 로더와 이메일 CQ를 함께 수정하세요. 주소의 도메인만으로
회사를 추정해 채우지 않습니다.

| 지식의 축 | 연결하는 내용 |
|---|---|
| 회의·기고문 | 회의, 의제, TDoc·CR·LS, 제출 조직·연락처 |
| 회의 결정 | 보고서에서 추출한 결정과 관련 문서·의제 |
| 규격 구조와 문서 정보 | TS의 판본·절 계층·표·그림·참조, TR의 문서 번호·제목·Release. TR 본문은 VDB로 검색 |
| 변경 요청 | CR과 대상 규격·회의·관련 원문 |
| 이메일 | 메시지·스레드·참여자와 관련 문서 식별 |
| 도메인·Feature | 규격 절과 도메인 엔터티·기능 구성의 근거 연결 |

**전체 통합 구축의 이메일 경로**는 정형 자료의 Spec·Contact를 먼저 구축한 뒤 진행합니다. E-1은 원문 메시지의
필수 필드·중복 ID·발신자와 기존 Contact의 이름 연결을 사전 검사하고, 확인된 입력으로
노드·관계를 적재합니다. 발신자와 연결되는 Contact가 0건이면 필요한 회의 자료와 이름을
확인합니다. E-2는 입력 본문과 임베딩 결과의 건수를 대조한 뒤 벡터를 적재합니다.
규격 앵커를 갱신할 때도 스레드별 대상 점의 식별정보를 대조하며, 새 스레드의 앵커 자료를
먼저 준비합니다. 각 단계의 성공 여부는 선택한 원문 범위의 검사 결과로 확인합니다.

**선택 메시지의 제한 구축은 별도의 메일 전용(E-only) 경로**입니다. 정형 자료의 Spec·Contact
없이 선택 메시지의 본문·발신자·스레드 정보를 독립 KG·VDB에 구축하며, 정형 문서 그래프는 빈 상태로
유지합니다. 이 경로의 선택 조건과 검사는
[설치 안내 5.2절](internal_install_guide.md#52-실제-업무용-구축-범위를-선택한다)을 따릅니다.

도메인 엔터티에는 `RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`,
`ConformanceTest`가 있으며, `Feature`의 구성 근거를 연결합니다. 엔터티와 규격 절은
`definedInSection`·`hasEntity` 관계로 연결합니다. Feature의 `usesIE`, `hasCapability`,
`hasProcedure`, `hasPerfRequirement`, `hasConformanceTest`와 같은 관계는
[운영 규칙서](spectra_operations_rulebook.md) §4와 해당 설계의 의미를 따릅니다.
관계가 가질 수 있는 대상 수(cardinality)·클래스·속성을 바꾸려면 아래의 스키마 확장 절차를 따릅니다.

### 관계를 확정할 때 남기는 근거

핵심 관계의 검토 기록에는 `EvidenceAssertion`과 `EvidenceFragment`를 사용합니다.
결정의 문서별 처분은 `DecisionDisposition`, Feature 구성·인코딩 관계는
`FeatureAssertion`, TR의 반영 주장은 `TRImpact`로 기록합니다. 검토 상태와 방법,
원문 파일의 SHA-256·정확한 위치·인용문을 함께 기록하고, 데이터를 생성·적재할 때 다시 대조합니다.
원문 표지와 공식 규격의 식별정보가 다른 경우에는 자신의 PC에서 공식 아카이브·등록 정보와
다운로드한 원문을 대조해 검토합니다.
[원문 식별정보 검토 양식](../../../ontology/config/tr_source_identity_resolutions.example.json)을
바탕으로 실제 원문 SHA·공식 관측·본문 근거를 로컬 `tr_source_identity_resolutions.json`에
기록합니다. 배포하는 양식의 `resolutions`는 빈 목록이며, 원문이 바뀌면 다시 검토합니다.

**RAN1의 보고 의제.** TDoc 등록 의제 `belongsTo`와 보고서에서 다룬 의제
`reportedUnderAgenda`는 각각의 원문 문맥을 보존합니다. 최초 구축에서는 선택 보고서의
검증된 상위 의제를 준비한 뒤 기대 건수를 확정합니다. 보고 의제와 근거 단언·조각은
역할 적재 단계에서 한 트랜잭션으로 연결합니다.
의제가 미확정인 후보는 실제 대상이 있으면 검토 상태의 근거로 저장합니다. 대상이 아직 없는
후보는 `role_agenda_evidence.jsonld`에 원문 위치·인용·SHA와 함께 보존하고, 적재 결과의
`deferredIds`·`deferredReason`·`evidenceArtifactSha256`로 확인합니다. 확정된 주장만 실제
`REPORTED_UNDER_AGENDA` 관계를 생성하며, 확정 대상의 누락이나 중복은 적재 전에 확인합니다.
이 설계는 [PROV-O의 qualified 관계 패턴](https://www.w3.org/TR/prov-o/#description-qualified-terms)을
참고한 응용 주장 모델입니다. `assertionPredicateIRI`는 검토하는 관계의 IRI를 나타내는
리터럴이며, 원문 검증을 마친 주장의 실제 관계는 적재기가 별도로 생성합니다.

**RAN2의 capability 원문 행.** `p7.aux`는 선택한 TS 38.306 원문으로 행 입력을 준비합니다.
최초 실행은 표지 판본·실제 절 소유자·물리 표와 행·열 위치를 대조해
`ontology/input/tsg/RAN/formal/TS/RAN2/capability_source_rows.json`을 자동 생성합니다.
표의 공동 정의는 전체 행을 보존하고 각 원문 이름을 `capability.members`로 연결합니다.
행 뒤 NOTE의 적용 범위는 배포하는
[`capability_source_note_scopes.json`](../../../ontology/config/tsg/RAN/formal/RAN2/capability_source_note_scopes.json)의
원문 SHA·표 XML SHA·NOTE 본문의 SHA-256·물리 행과 원문 이름으로 고정합니다. 이 설정은 TS 38.306
Rel-19의 검토된 판본에 적용되며, 새 판본의 다중 행 NOTE는 해당 원문을 검토해 범위 설정을
추가한 뒤 구축합니다. 설정도 실행 기록에 경로·SHA로 남겨 같은 입력을 재검증합니다.
이 기록과 실제 원문을 다시 대조한 뒤 빈 capability 컬렉션을 생성·적재하며, 같은 입력의
재개에서는 기존 본문 벡터를 재사용합니다. 기존 기록과 선택 판본이 다르면 검토를 요청하고
기존 자료를 보존합니다. 실패 시 이번 작업의 벡터 포인트와 파일을 복원하며, 최초 생성한 빈
컬렉션의 유지 여부는 실행 기록의 `createdEmptyCollectionRetained`로 확인합니다.

**Feature의 구성 관계.** 카탈로그의 공통 개념과 원문으로 검증한 단언은 각각 확인합니다.
`load_feature_grounding.py --wg RAN1 --apply`는 해당 그래프에서 관계의 양 끝에 있는 실제 노드와
사용 가능한 근거를 대조한 단언을 적재합니다. 실행 기록의 `resolutionScope`,
`sourceFragmentsValidated`, `sourceValidatedAssertions`, `scopeExcludedAssertions`에서
이번 검증·적재 범위를 확인합니다. 범위 밖 단언은 사유와 누락 근거 경로를 남기며,
선택 WG 원문의 누락이나 사용한 원문의 SHA·인용 불일치는 실패로 처리합니다.
기본 카탈로그에 제공하는 Feature 22개의 정의와 이번에 원문 검증을 마친 단언의 범위를 각각 기록합니다.
개인 카탈로그를 만들 때는 `ontology/config/feature_catalog.yaml`의 항목과 아래의 로컬 검토 입력을
함께 갱신합니다. 적재기는 현재 카탈로그의 항목 수를 기준으로 그래프를 확인하며, 각 항목의
정의와 관계는 자신의 원문에서 검토한 근거와 일치해야 합니다.
`build_feature_grounding.py`는 기본 카탈로그의 검토된 원문 위치를 사용하는 전용 생성기입니다.
개인 카탈로그는 아래 양식으로 로컬 검토 입력을 준비한 뒤 적재·검증합니다.
기존 그래프에 이번 검증 범위 밖의 Feature 단언이 있으면 쓰기 전에 중단합니다.
그 단언의 검토 원문을 복원하거나 별도 빈 그래프에서 선택 범위를 준비합니다.
인자 없는 전체 적재·`verify_feature_grounding.py`는 모든 WG와 전체 검토 원문을 사용하는
별도의 완료 확인 경로입니다. 실제 구축 범위와 선행 입력은 [설치 안내 5.2절](internal_install_guide.md#52-실제-업무용-구축-범위를-선택한다)을 따릅니다.

### 개인 원문에서 검토 입력 만들기

원문 본문·파싱 인스턴스와 출처 검토 결과는 각 PC에서 만듭니다. `ontology/config/`에 제공하는
다음 `.example.json`은 **빈 입력 양식**입니다. 실제 검토 입력을 만들 때는 `.example`을 뺀 로컬
경로를 사용하며, 배포용 `.gitignore`가 이 경로를 제외합니다.

| 예시 양식 | 자기 AI와 준비할 입력 |
|---|---|
| `feature_grounding_assertions.example.json` | 선택한 원문에서 기능 구성 관계를 검토하고, 실제 노드·판본·위치·SHA·정확한 인용을 가진 단언을 작성 |
| `procedure_source_assessments.example.json` | 자신의 절과 원문을 대조해 문서 역할·실제 절차 여부와 근거를 평가 |
| `ts_source_context_scopes.example.json` | 자신의 TS 문단·표·절의 역할과 범위를 검토 |
| `tr_source_identity_resolutions.example.json` | 표지와 공식 식별정보가 다를 때 공식 자료를 대조해 예외를 기록 |
| `tsg/RAN/email/common/e5_direct_channel_questions.example.json` | 자기 메일 원문에서 검증할 질문과 메시지·본문 SHA·인용·판정 근거를 준비 |

AI에게 “내가 받은 [원문·판본]을 대조해 [관계/절차/질문]을 판단하고, 확인한 사실과 인용으로
검토 입력을 작성해줘. 원문으로 판단할 수 없는 항목은 검토 대기로 남겨줘. 작성한 입력은 해당
적재기·검증기로 스키마·원문 SHA·인용·관계 양 끝 노드를 검사하고 결과를 보고해줘”라고 요청합니다.
빈 양식은 기존 개발 PC의 검토 결과를 포함하지 않습니다.
개인 검토 입력을 준비하는 동안 Feature 확정 관계와 Procedure 정밀 유형은 검토 대기로
표시합니다. 기본 절·본문 구축의 완료 여부와 이러한 검토 기능의 완료 여부를 각각 확인합니다.
검토 입력을 채운 뒤 해당 생성·적재·CQ를 다시 수행하고, 이 PC의 실제 결과로 완료를 확인합니다.
기존 원문 인용을 포함하는 카탈로그 변경 이력 `feature_catalog_evidence.json`도 로컬 자료입니다.

**Procedure 검토 초안.** 이 PC에서 만든 작은 청크 파일로 시작할 수 있습니다. 입력은 실제
`chunkId`·본문·규격·절·제목과 판본을 가진 JSON 청크 목록 또는 `{"chunks": [...]}`입니다.

```bash
"$PY" -B scripts/common/ontology/procedure_evidence.py \
  --wg RAN1 --input "my-local-chunks.json" --release Rel-19 \
  --output logs/common/bootstrap/my-procedure-review-draft.json
```

`my-local-chunks.json`을 실제 경로로 바꾸고 `--release`는 해당 원문의 판본에 맞춥니다.
이 명령은 기존 파일을 보존하며 새 초안의 `unitKind`·`verdict`를 `pending`으로 둡니다.
AI가 실제 원문을 검토해 역할·절차 판정·검토 방법과 이유를 작성한 뒤 로컬
`procedure_source_assessments.json`에 반영하고 엔터티 적재·관련 CQ로 확인합니다.
개별 절차로 확정할 때는 `unitKind`를 `individual_protocol_procedure`, `verdict`를
`confirmed_procedure`로 설정합니다. 다른 문서 역할로 분류할 때는 해당 `unitKind`와
`reclassify_source_unit` 판정을 함께 기록합니다. 적재기는 중복 검토 항목, 빈 인용·판정 이유,
원문 청크와 다른 SHA·판본·인용 위치를 검사합니다. 새 원문과 검토 당시 청크가 달라지면
해당 항목은 다시 검토 대기로 남습니다.

**RAN1의 E5 직접 질의 채널 검수.** 자신의 원문 메일로 질문 JSON을 작성합니다.
`--question-digest`가 출력한 SHA를 `provenance.questions_sha256`에 기록한 뒤
`--check-review`로 원문 검사를 실행합니다.

```bash
"$PY" -B scripts/tsg/RAN/email/common/phase-5/prepare_direct_channel_probes.py \
  --question-digest ontology/config/tsg/RAN/email/common/e5_direct_channel_questions.json
"$PY" -B scripts/tsg/RAN/email/common/phase-5/prepare_direct_channel_probes.py --check-review
```

각 질문에는 메시지·스레드 식별정보, 실제 본문 SHA와 정확한 인용을 연결합니다. `--check-review`의
`local_review_source_verified`는 원문 입력 검사 결과이며, 벡터 측정과 CQ는 그 뒤에 수행합니다.
질문·기대 판정을 측정 전에 고정하고 실제 CQ 결과를 기록합니다. 새 검토 입력은 bootstrap의
실행 식별정보에 포함하므로, 전체 실행 전에 E0 수신·정규화와 검토를 마칩니다.

### 그래프·벡터와 검토 근거를 함께 유지하기

Resolution 벡터 채널은 현재 그래프의 식별자·본문을 기준으로 동기화합니다.
`"$PY" -B scripts/common/ontology/reconcile_resolution_vectors.py`는 다섯 WG의 전량 차이를
읽기 전용으로 산출하고, `--apply`는 교체할 payload·벡터를 먼저 보관한 뒤 반영합니다.
실제 본문이 같은 벡터는 같은 컬렉션 공간에서 재사용하고, 새 본문은 선언된 로컬 인코더로
계산합니다. 현재 그래프의 모든 대상 청크를 확인한 다음 이전 세대의 벡터 포인트를 정리하고,
변경 전후 기준 데이터의 해시·외래키·본문 일치 결과를 실행별 기록에 남깁니다.
본문 세대(generation)가 갱신된 뒤 같은 실행기에 `--anchors-only --apply`를 주면 전체 이메일
청크를 다시 검색해 Resolution 후보 연결과 코사인 점수를 갱신합니다. 기존 E-3의
동점 해소 순서와 측정된 절단 정책을 재사용하고, 이전 연결 전체와 입력 generation
해시를 보존한 뒤 WG별 트랜잭션에서 대상·개수·속성을 대조합니다.

`"$PY" -B scripts/common/ontology/audit_live_semantics.py --output <결과경로>`는
RAN1~5와 TSG_RAN 전체 간선·데이터 속성의 클래스 역할과 functional 대상 수를 읽기 전용으로 검사합니다.
원문 단위 `SourceUnit`은 메시지 정의·ASN.1 모듈·절차 모음 등의 문서 역할을 표현하며,
`sourceUnitInSection`으로 일치하는 원문 절에 연결합니다.

검토된 관계는 원문 판본과 함께 유지합니다. Phase-11의 TS 교체와 이전 release 이행 도구는
`ts_source_bindings.py`로 해당 절에 연결된 검토 주장·개별 엔터티의 근거를 먼저 확인합니다.
이미 검토 근거가 연결된 판본을 교체할 때는 원문을 먼저 재평가합니다. 이 검사로 같은 절 번호에
새 판본의 의미가 자동 승계되는 일을 방지합니다. SourceUnit·후보 영향·주장 대상 관계도
외부 관계 보존 목록에 포함합니다.

## 구축 파일과 데이터의 위치

| 위치 | 역할 |
|---|---|
| `scripts/common/bootstrap/seeds/` | 회의 목록·WG 규격 매핑의 추적 사본 |
| `data/corpus/` | 이 컴퓨터에서 받은 원문과 변환 결과 |
| `ontology/input/` | 파서가 읽는 구축 입력 |
| `ontology/output/` | 파서가 만든 구조화 인스턴스와 적재 입력 |
| Neo4j named volume | 문서·절·TDoc·회사·회의 등 인스턴스와 관계 |
| Qdrant named volume | 로컬 임베딩과 원문 식별자를 담은 payload |
| `logs/common/bootstrap/` | 구축 실행 시 생성하는 범위·단계 상태·검증 기록 |

WG·문서 유형·Phase·DB 포트·import 경로는
[axis.py](../../../scripts/common/common/axis.py)의 선언을 사용합니다. 새 기능에서 경로를 다시
조합하기 전에 축 레지스트리의 함수를 확인합니다. 그래프 스키마와 cardinality를 변경하는 작업은
설치 설정과 별개이며, 기존 온톨로지의 의미를 유지한 채 구축합니다.

## 범위와 첫 구축

최초 구축의 WG·회의 선택 문법, 자료 유형별 적용 범위, WG 선행 입력과 CQ 조건은
[설치 안내 5.2절](internal_install_guide.md#52-실제-업무용-구축-범위를-선택한다)을 따릅니다.
선택한 원문이 KG·VDB의 근거 범위를 정하므로, 같은 안내의 빈 데이터·독립 DB 조건에서
구축하고 단계별 검증 결과로 완료를 확인합니다. 현재 소스의 추가 통합 조건은
[최종 완료 확인 조건](internal_deployment_readiness.md#최신-작업-소스의-최종-인수-조건)을 확인합니다.
기존 DB의 회의·판본 추가는 [갱신 안내](internal_update_guide.md)를 따릅니다.

## 사용자 속성·관계 확장하기

자신의 목적에 맞게 원문 범위, 검색 방식, 그래프의 표현을 각각 확장할 수 있습니다.
먼저 무엇을 바꾸려는지 고릅니다.

| 원하는 변화 | 바꿀 대상 |
|---|---|
| 더 많은 회의·규격을 분석 | 수집·갱신 범위 |
| 익숙한 용어·별칭으로 검색 | 수동 용어·동의어 설정 |
| 같은 자료로 새로운 질문·보고서 작성 | 조회·분석·출력 코드 |
| 새 종류의 사실을 반복해서 저장·조회 | 스키마와 값 생성·적재·검증 코드 |

회의·규격을 더 받는 작업은 [갱신 안내](internal_update_guide.md), 질문·작성 방식은
[에이전트 작업 안내](internal_agent_workflow.md)를 따릅니다. 관심 용어·동의어는
`ontology/config/tsg/RAN/formal/<WG>/domain_synonyms_base.json`과 `domain_keywords.json`,
공통 용어는 `ontology/config/domain_synonyms_base.json`에서 관리합니다.
[수동 설정](../../../ontology/config/README.md)에서 변경 대상을 고르고
[어휘 도구 안내](../../../scripts/tsg/RAN/domain-vocab/README.md)에 따라 재생성·검증합니다.
새 종류의 사실을 저장하려면 아래처럼 스키마와 그 사실을 만드는 코드를 함께 확장합니다.

### 작은 예시: 문서별 업무 태그와 검토 선행 문서

예제는 TDoc에 `engineeringTag` 문자열 하나와 `reviewDependsOn` 관계를 더합니다.
관계 방향은 **검토할 문서 → 먼저 검토할 문서**, 대상 수는 0개 이상입니다.
두 값은 개인 업무 분류이며, 3GPP의 승인·규범적 의존성을 뜻하는 관계와 구분합니다.
아래 이름은 확장 방법을 설명하는 예제입니다. 제공된 작은 시험은 임시 스키마에 이 정의를 추가합니다.
실제 업무에 채택할 때는 별도 Git 브랜치에서 의미·출처·허용값·적용 WG를 먼저 정합니다.

```mermaid
flowchart TD
  A["TDoc A<br/>engineeringTag =<br/>beam-management"] -->|reviewDependsOn| B["TDoc B<br/>먼저 검토할 문서"]
```

위 그림의 태그는 문서의 속성이고 화살표는 문서 간 관계입니다. 이제 같은 의미를
스키마·입력·적재기·검사에 반영합니다.

```turtle
tdoc:engineeringTag a owl:DatatypeProperty ;
    rdfs:domain tdoc:Tdoc ; rdfs:range xsd:string .
tdoc:reviewDependsOn a owl:ObjectProperty ;
    rdfs:domain tdoc:Tdoc ; rdfs:range tdoc:Tdoc .
```

<a id="schema-version-management"></a>

핵심 스키마에 호환 가능한 속성·관계를 추가하면 MINOR 버전을 올리고, core·shapes의
`owl:versionInfo`, `owl:versionIRI`, `owl:priorVersion`과 shapes의 import를 함께 갱신합니다.
이 안내의 스키마 버전·변경 설명에도 의미와 영향 범위를 기록합니다.
domain·range와 cardinality는 원문 의미와 기존 데이터에 맞춰 정합니다.
RDFS의 domain·range는 타입 추론 규칙이므로 실제 필수값·대상 존재·개수는 SHACL과
적재 전 검사로 검증합니다.

| 바꿀 곳 | 현재 실제 경로와 역할 |
|---|---|
| 의미·제약 | `ontology/schema/tdoc-ontology.ttl`, `tdoc-ontology-shapes.ttl`: 새 속성과 관계, 문자열 유형·최대 1개, 대상 TDoc의 식별정보·자기 참조 조건 |
| 원문/사용자 입력 → 인스턴스 | RAN1 예: `scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/03_tdoc_instances.py`의 `create_tdoc_instance()`: 새 필드를 원본 행 또는 별도 추적 가능한 업무 입력에서 생성 |
| JSON-LD 의미 바인딩 | `scripts/common/ontology/jsonld_context.py`: core TTL에서 자료형과 ObjectProperty를 읽는 `canonical_document()` 사용 |
| Neo4j 적재 | 해당 WG `phase-1/neo4j/01_load_kg.py`: 속성 SET과 `REVIEW_DEPENDS_ON`의 대상 조회·MERGE·이전 관계 정리 |
| RDF 검수 | `scripts/common/ontology/rdf_mapping.py`: 선언한 문자열 자료형과 `REVIEW_DEPENDS_ON` → `reviewDependsOn` 술어 매핑 |
| 실제 질문·회귀 | 해당 WG `phase-1/validation/01_validate_cq_cypher.py`, `phase-10/validation/post_validate.py`와 해당 Phase Spec·README |

**공용 코드는 TTL 선언을 읽어 JSON-LD/RDF의 자료형과 관계를 연결합니다.
실제 값을 만드는 처리와 Neo4j 적재는 WG별 코드에서 구현합니다.** 예를 들어 생성 코드가 다음 필드를 내보내면
공용 context는 `reviewDependsOn` 값을 문자열 설명 대신 IRI 참조로 확장합니다.

```json
{
  "@id": "tdoc:R1-fixture-A", "@type": "Tdoc",
  "tdoc:tdocNumber": "R1-fixture-A",
  "engineeringTag": "beam-management",
  "reviewDependsOn": ["tdoc:R1-fixture-B"]
}
```

적재기의 기존 TDoc `SET`에는 `t.engineeringTag = item['engineeringTag']`를 추가하고,
관계 입력은 `_reviewDependsOn = item['reviewDependsOn']`처럼 보관한 뒤 양 끝을
기존 `id`로 조회해 `REVIEW_DEPENDS_ON`을 생성합니다. 원문 TDoc 자체는 기존 식별정보를
유지합니다. 새 입력의 문서·관계 대상이 모두 존재하는지 먼저 검증하고, 해당 문서가 소유한
이전 `REVIEW_DEPENDS_ON`을 새 대상 집합과 맞추는 처리를 같은 트랜잭션으로 구현합니다.
대상 누락 시 중단하고, 같은 입력을 두 번 적용한 결과와 입력에서 관계를 제거한 결과도
검사합니다. 기존의 다른 관계 유형은 각 관계를 만드는 코드가 계속 관리합니다.
여러 WG를 지원할 때는 대상 WG의 생성 코드·적재기·검증기에 같은 의미와 제약을 적용하고,
각 WG 경로와 입력 필드 차이를 확인합니다.

### 실행할 수 있는 작은 확장 검증

저장소의 [확장 회귀 시험](../../../scripts/common/ontology/test_schema_extension.py)은 실제 core를
임시 파일에 확장하고 두 개의 합성 TDoc으로 JSON-LD, RDF projection, 기존 shapes와
새 SHACL을 실행합니다. 실제 DB·다운로드·기본 TTL은 변경하지 않고 임시 파일은 종료 시
정리합니다. 첫 실행은 설치 가상환경의 Python으로 다음과 같이 수행합니다.
설치 배포본의 루트에서 실행합니다. 아래는 CPU 설치 예시이며 GPU 설치는 `.venv`를 사용합니다.
소량 검증의 실행용 코드 폴더에서는 최초 배포본 가상환경의 절대 경로를 `PY`에 유지합니다.

```bash
PY="${PY:-$PWD/scripts/common/bootstrap/.venv-cpu/bin/python}"
"$PY" -B -m unittest discover -s scripts/common/ontology -p test_schema_extension.py -v
"$PY" -B -m unittest discover -s scripts/common/ontology -p test_jsonld_context.py -v
"$PY" -B -m unittest discover -s scripts/common/validation/ontology_verification -p test_ontology_semantics.py -v
```

확장 시험은 올바른 문자열·IRI와 안정된 식별정보를 확인하고, 여러 태그·잘못된 자료형·문자열
관계·식별정보 없는 대상·자기 참조를 거부합니다. 실제 확장에서는 생성 입력과 Neo4j 적재의
실패/재실행 시험을 더한 뒤, 별도 작은 DB에서 해당 CQ와 다음 조회를 확인합니다.

```cypher
MATCH (t:Tdoc)-[:REVIEW_DEPENDS_ON]->(prior:Tdoc)
RETURN t.tdocNumber, t.engineeringTag, prior.tdocNumber
```

실제 생성 RDF의 SHACL 검증은 다음 명령으로 수행합니다. `SPECTRA_RDF_DATA`에는 자신이
생성한 JSON-LD 또는 Turtle 파일의 경로를 입력합니다. 새 TDoc shape는
`tdoc-ontology-shapes.ttl`에 포함되어 있어야 합니다.

```bash
SPECTRA_RDF_DATA=''  # 검증할 RDF 파일 경로 입력
: "${SPECTRA_RDF_DATA:?RDF 파일 경로를 입력하세요}"
"$PY" -B scripts/common/validation/ontology_verification/validate_ontology.py \
  --check shacl --data "$SPECTRA_RDF_DATA" \
  --required-class 'https://w3id.org/spectra#Tdoc' --json
```

통과 범위는 focus 수·위반 결과와 함께
기록합니다. RDF 내보내기는 원래 식별자를 URL 인코딩하여 공백·밑줄이나 `/`·문자열 `%2F`를
서로 다른 대상으로 유지합니다. 이전 코드로 만든 RDF가 있다면 같은 내보내기 버전으로
전체를 다시 생성한 뒤 관계와 SHACL을 확인합니다. 원문에 명시된 사실의 새 관계는 기존
`EvidenceAssertion`·`EvidenceFragment`의 원문 경로,
SHA-256·위치·인용·검토 상태를 보존합니다. 업무 분류는 그 값을 정한 입력과 적용 이력을
보관해 원문 사실과 구별합니다.

작은 검증과 해당 WG CQ를 통과한 변경은 [백업](internal_backup_guide.md)한 자신의 구축본에
해당 생성·적재 작업만 다시 적용하고 실제 질문으로 확인합니다. 순수 KG 속성·관계 변경은
그 영향만 반영하고, 검색 본문·payload·청크 경계를 바꾸는 변경은 별도로 영향 청크와 참조를
식별해 [재임베딩 정책](../../tsg/build/standards/reembedding_policy.md)에 따라 처리합니다.

## TR 영향 입력과 근거를 갱신하기

새 TR의 입력은 WG별 `ontology/input/tsg/RAN/formal/TR/<WG>/tr_impact_mapping.csv`와
같은 폴더의 `tr_impact_evidence.json`으로 연결합니다. CSV의 `trNumber`, `impactType`,
`impactsSpec`, `impactsSection`, `impactDescription`을 실제 TR·TS의 판본과 대조합니다.
설명에 쉼표가 있으면 CSV 따옴표를 보존합니다. 입력의 판정 의미는
[근거 검증 구현](../../../scripts/tsg/RAN/formal/common/tr_impact_evidence.py)이 기준입니다.

근거 JSON의 `schema: 1`, `wg`, `claims`에서 CSV의 TR·영향 유형·대상 규격·절과 정확히
일치하는 `claim`을 연결합니다. 검토된 인과 주장에는 다음 항목을 갖춥니다.

| 항목 | 작성·확인할 내용 |
|---|---|
| `status: "verified"` | 원문 검토를 마친 판정 상태 |
| `incorporationEvidence` | 원문의 `path`·`sha256`·`locator`·`quote` |
| `reviewExplanation`·`verifiedImpactDescription` | 판정 이유와 원문으로 검토한 범위의 영향 설명 |
| `verifiedImpactScope`·`scopeAssessment` | 검토한 반영 작업. `scopeAssessment`의 `scope`·`explanation`·`evidence`도 작성 |

판본을 특정하는 절 대상은 그 판본의 대상 검증 기록도 함께 확인합니다. 승인 CR을 근거로 한
주장은 해당 문서의 승인 처분 근거를 보관합니다. 기존 절의 변경은 `existing_section_change`,
기존 정의의 재사용은 `published_definition_reuse`로 구분합니다. 이 값은 검토한 원문과
일치해야 하며 [작은 시험의 `fixture()`](../../../scripts/tsg/RAN/formal/common/test_tr_impact_evidence.py)가
최소 정상 JSON 구조를 보여줍니다.

승인 에이전트로 CSV를 생성하는 `prepare_tr_mappings.py`에서는 변경 영향의 작성 결과에
`scopeAssessment`를 명시합니다. `scope`와 `explanation`, 그리고 해당 영향의 `evidence`에
포함된 직접 원문 근거를 함께 적습니다. `NewTS`는 `new_specification`, `NewSection`은
`new_section`, `ExtendSection`은 기존 절 변경 또는 원문에서 확인한 정의·분석 재사용 범위로
구분합니다. 독립 검토자는 각 변경 영향의 작업 범위까지 원문과 대조한 뒤 해당 `checks`의
`scope_supported: true`로 수용합니다. 생성 도구는 이 판정을 후속 단계에서 사용하는 `verifiedImpactScope`와
`scopeAssessment`로 옮기며, 근거의 `path`·`sha256`·`locator`·`quote`를 다시 검사할 수 있는
`sourceEvidence` 목록으로 저장합니다. 작성 단계의 원래 근거 객체는 `sourceQuoteEvidence`와
인수 기록에 연결된 `claims.json`에 보존합니다. 타입 이름만으로 작업 범위를 채우지 않습니다.

이 필드가 없는 이전 로컬 작성·검토 결과는 `scopeAssessment.scope/explanation/evidence` 또는
`checks.scope_supported` 오류로 다시 검토할 대상을 알려줍니다. 기존 `pack.json`·원문·인수 기록을
보존하고, 해당 팩 폴더의 `claims.json`·`review.json`을 별도 로컬 경로로 옮겨 보관한 뒤 같은 원문으로
작성과 독립 검토를 다시 실행합니다. 원문을 다시 내려받거나 기존 실행 기록의 상태만 바꿀 필요는 없습니다.

이 CSV 생성 경로에서 작성·검토한 `NoChange`는 사용 단계에서 `pending` 후보로 유지됩니다.
`NoChange`를 `source_verified`로 기록하려면 별도로 명시적인 변경 없음 근거
(`incorporationEvidence.kind: "explicit_no_change"`), 검토 범위 `boundedScope`,
`verifiedImpactScope: "explicit_no_change"`와 그 근거를 담은 `scopeAssessment`를 검토해야 합니다.
검색 결과가 없다는 이유로 변경 없음 판정을 확정하지 않습니다.

검토 중인 대응은 `pending`과 후보 대상을 유지하며, 원문에서 검증한 반영만 정식 영향으로
적재합니다. 새 판본마다 파일 해시·인용·판정 범위를 다시 대조합니다.

근거 검증의 작은 정상·반례 시험은 다음과 같습니다. 이후 실제 TR 갱신은
[Phase-11 갱신 절차](internal_update_guide.md#4-crtr-갱신)의 검토·적재·CQ 순서로 실행합니다.

```bash
"$PY" -B -m unittest discover -s scripts/tsg/RAN/formal/common \
  -p test_tr_impact_evidence.py -k test_stale_source_and_invented_quote_are_rejected -v
```

이 명령은 임시 원문·근거 JSON으로 정상 인과 주장, 과장한 설명, 변경된 원문 해시와
원문에 없는 인용을 검사합니다. 같은 시험 파일의 전체 실행에는 기존 구축본의 출처를
대조하는 항목도 있으므로, 첫 설치의 작은 검증에서는 위의 명시 항목을 선택합니다.

준비 단계는 원문→입력 매핑과 SHA-256 기록을 남겨 출처를 확인할 수 있게 합니다.
초기 JSON-LD의 기대 건수는 선택 회의의 원본 목록과 정규화 규칙에서 먼저 계산합니다.
Meeting·회사·Contact·TDoc/CR/LS를 포함한 11개 클래스의 기대 식별정보를 생성 전에 확정하고,
생성 결과의 건수·식별정보·필수 속성·참조·허용값(enum)을 기존 검증기로 대조합니다.
검증 중 원문이나 결과가 바뀌면 중단하므로, 이전 PC의 총 건수를 새 설치의 정답으로 사용하지 않습니다.
부족한 원문, 아직 생성 경로가 확정되지 않은 정형 매핑, `stages.yaml`의 `open`은 검증 항목으로
유지합니다. 실제 실행으로 해결한 항목을 완료로 바꿉니다. 구축 경로별 완료 확인 순서는
[배포 점검 안내](internal_deployment_readiness.md)를 따릅니다.

## 무엇을 검증하나요?

| 검사 | 확인하는 것 | 다음 단계에서 확인할 것 |
|---|---|---|
| 소스·단계 그래프 검사 | 포함 파일·SHA·의존·인자·입출력 순서 | 이 PC의 환경과 실제 원문 |
| 다운로드 기록 | 출처·길이·압축 무결성·파일 SHA | 원문에서 추출한 내용 |
| JSON-LD·스키마 검사 | 기대 식별정보·필수 속성·관계·값 조건 | 적재 결과와 CQ |
| 원래 CQ | 해당 단계의 질의·판정 기준 | 실제 의미 검색과 기능 결과 |
| 벡터 구축 검사 | 모델 식별정보·차원·payload·적재 결과 | 질문에 대한 근거 조회 |
| 기능 감사·독립 검토·최종 해시 기록 | 실제 검색과 작성 결과의 근거·완료 조건 | 회사 PC에서의 사용 결과 |

원문에서 뽑은 데이터의 형태가 맞는지와, 질문에 대한 해석이 맞는지는 서로 다른 검사입니다.
각 단계는 원래 검증 절차와 판정 기준을 실행하고 그 결과를 기록합니다. 실행 코드와 출력 위치는
단계 계획·각 Phase README·실행 상태 파일에서 확인합니다.

## 재개와 유지보수

실행기는 범위·코드·입력·모델·저장소의 식별정보를 확인하고 단계 상태를 기록합니다.
완료 산출물이 해당 기준과 검증을 충족하면 자동 재개에서 그 단계를 재사용합니다.
원문·모델·코드를 바꾸면 변경 영향을 확인하고 필요한 단계를 다시 실행합니다.
완료 상태는 실행기의 검증 결과에 따라 갱신합니다.
새 범위의 최초 구축과 기존 DB에 자료를 추가하는 갱신은 각각의 절차를 따릅니다.

결과 확인은 단계 exit code, 입력·출력 기록, 그래프·벡터의 실제 조회를 함께 사용합니다.
설치 환경 점검, 소스 패키지 검증, 빈 환경 구축, 최종 질의응답 검증은 각각 기록합니다.
현재 개발 PC의 검증 통과를 새 사내 PC의 구축 완료로 대신 기록하지 않습니다.

완성한 로컬 저장소로 답변·기획을 수행하는 절차는 [사용자 매뉴얼](internal_user_manual.md)에
있습니다. 기능별 세부 파서·관계·검사 규칙은 선별된 `docs/tsg/RAN/`과 해당 Phase README를 따릅니다.

TS 청크의 `tokenCount`는 공용 인코더 토크나이저의 실측값을 사용합니다. 자신의 구축본에서
본문이 있는 청크의 0값을 실제 발견했을 때는 해당 WG부터 변경 계획을 확인합니다.

```bash
WG=RAN1
"$PY" -B scripts/common/validation/validate_chunk_quality.py --wg "$WG" --repair-zero-token-counts
```

계획의 대상·건수와 복구 백업을 확인한 뒤 같은 명령에 `--apply`를 더해 payload를
수정합니다. 본문·벡터·포인트 식별정보는 유지하고 변경 전 payload와 적용 후 재조회 결과를
기록합니다. 이 PC에서 생성한 보고서와 preimage 경로는 명령의 JSON 출력으로 확인합니다.
