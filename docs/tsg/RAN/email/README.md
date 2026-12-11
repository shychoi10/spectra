# SPECTRA 메일 계층 (Email Layer)

3GPP 표준화 과정에서 오간 **메일링 리스트 토론**을 온톨로지 · KG · VDB 로 구축하고, 기존의 **3GPP 문서 데이터**
(TS / TR / CR / TDoc)에 앵커 링크로 연결하는 작업의 문서입니다.

- **문서 계층(D)** (기존) = 구조화된 3GPP 문서. *무엇이* 결정되었는지를 담습니다.
- **메일 계층(E)** (이 폴더) = 메일 본문 텍스트. *왜, 어떻게* 결정되었는지를 담습니다.
- **두 계층의 연결** = 앵커 링크(`ANCHORS`) 하나뿐입니다. 단순 외래키가 아니라 필드 6개를 가진 앵커 객체이며,
  메일 계층에서 문서 계층으로 가는 관계 타입은 이것 하나만 허용됩니다(적재할 때 코드로 검사).

메일 계층은 정형 문서 계층과 함께 SPECTRA의 검색·분석 기능을 확장합니다.

## 사용 흐름

메일 토론을 관련 TS·TR·CR·TDoc에 연결하고, 연결의 건강도와 상태를 점검합니다. 질문에 답할 때는 연결된 토론을 문서 근거와 함께 검색해 답변 입력에 제공합니다. 심의 분석은 토론의 특징과 CR 결과 사이의 관계를 분석합니다. 단계별 구현·측정 범위는 아래 문서 목록과 각 WG 안내에서 확인합니다.

### 메일 본문과 첨부의 처리 범위

E-2는 정규화한 메시지의 `body_original`을 청크로 나누어 검색합니다. 자료 형식별로
어떤 내용이 검색 입력에 들어가는지 구분해 사용하세요.

| 자료 | 현재 처리 | 원문과 함께 확인할 내용 |
|---|---|---|
| 일반 본문 | `text/plain`을 우선 수집하고 인용문·면책 문구를 정리 | 제거한 인용문이 필요하면 `source/messages/`의 원문 메시지 |
| HTML 본문의 표 | `<pre>`가 없으면 `<body>`에서 텍스트를 추출하고, 표의 행과 인접 셀을 개행·탭으로 구분 | 병합 셀, 머리글의 적용 범위, 표와 본문의 대응 |
| 본문에 적힌 수식 | 본문에 남아 있는 수식 문자열을 텍스트로 처리 | 기호·첨자·연산 구조가 HTML이나 이미지에만 표현된 경우의 원문 |
| 첨부 문서·그림 | E-0에서 원본 파일을 보관하고 선별한 첨부를 스레드에 링크 | 문서 내용, 그림·곡선·축·범례, 첨부 안의 표·수식 |

첨부의 보관과 본문 검색은 별도 경로입니다. 위 표의 `source/`는 각 WG의 메일 데이터
루트(`data/corpus/tsg/RAN/email/<WG>/`) 아래 폴더입니다. 첨부를 근거로 사용할 때는
`data/corpus/tsg/RAN/email/<WG>/source/attachments/{archive_code}/{msg_id}/`의 해당
파일을 직접 열어 필요한 내용을 확인하고, 메일 식별자와 파일 경로를 함께 기록합니다. 그림의 의미를 자동으로 분석하거나
첨부 전체를 검색에 포함하는 기능을 확장할 때는 별도의 추출·검색 경로를 추가해야 합니다.

## 설계 범위: 앵커 운영과 심의 분석

메일 계층의 구현 범위는 두 관점을 **모두** 포함합니다(두 관점의 교집합이 아니라 합집합).

- **앵커 운영 동작 4개**: ① 후보 링크 생성 ② 건강도 지표 평가 ③ 상태 전이 ④ 질의 시점 맥락 주입(op4)
- **심의 분석 과업 3개**(Deliberation-to-Provision Provenance Mining): 출처 링킹 · 심의 특성화 · 결과 발견

두 관점이 겹치는 곳은 **앵커 링크 생성 = 출처 링킹** 하나뿐입니다. 나머지는 한쪽에만 있습니다.

- **앵커 운영에만 있는 것**: 질의 시점 맥락 주입(op4), 그리고 "두 계층 분리 · 지속적인 건강도 감시 · 맥락 주입"을
  순환 구조로 운영하는 설계. 심의 분석 과업에는 이 부분이 없지만,
  시스템 확장으로서 메일 계층은 이것도 구현합니다.
- **심의 분석에만 있는 것**: 결과 발견(심의 특성 F 로 CR 의 최종 결과 O 를 설명하는 규칙 찾기). 앵커 운영에는
  대응하는 동작이 없습니다.

심의 분석 과업만 기준으로 범위를 잡으면 op4 와 순환 구조가 빠집니다. 그래서 두 관점의 합집합으로 범위를 잡습니다.
상세: [email_layer_plan.md](email_layer_plan.md) §1 · §4,
[email_ontology_specs §0.D](RAN1/phase-1/design-spec/email_ontology_specs%28Email_thread%29.md).

## 문서 목록

| 항목 | 문서 |
|---|---|
| 전체 계획 (RAN1 먼저 → RAN2~5) | [email_layer_plan.md](email_layer_plan.md) |
| 방법론 원문 (Ontology 101) | references/noy_mcguinness_ontology101_2001.pdf (개발 원본의 역사·참고 자료, 배포 제외: `docs/tsg/RAN/email/references/noy_mcguinness_ontology101_2001.pdf`) |
| 수집 방식의 출처 | [collection/README.md](collection/README.md) |
| WG 별 단계 문서 | `RAN1/` … `RAN5/` — WG 마다 `phase-0` ~ `phase-7` |
| 단계 안의 S0~S5 진행 규칙 | [email_layer_process.md](email_layer_process.md) |

### 단계 (RAN1 문서 기준)

| 단계 | 하는 일 | 문서 |
|---|---|---|
| E-0 | 메일 수집 · 정규화 | [phase-0/README.md](RAN1/phase-0/README.md) |
| E-1 | KG 구축 (메일 노드 + 본문 없이 정할 수 있는 easy · contact 앵커) | [phase-1/README.md](RAN1/phase-1/README.md) |
| E-2 | 메일 VDB (청크 임베딩) | [phase-2/README.md](RAN1/phase-2/README.md) |
| E-3 | hard 앵커 (의미검색 3채널 + 규칙 기반 채널) | [phase-3/README.md](RAN1/phase-3/README.md) |
| E-4 | 앵커 건강도 · 상태 전이 기준값 θ | [phase-4/README.md](RAN1/phase-4/README.md) |
| E-5 | 질의 시점 맥락 주입 (op4) | [phase-5/README.md](RAN1/phase-5/README.md) |
| E-6 | 심의 특성화 (F 계산) | phase-6/README.md (현 배포 범위 밖 문서: `docs/tsg/RAN/email/RAN1/phase-6/README.md`) |
| E-7 | 결정 규칙 발견 (F 로 O 를 설명하는 규칙 R) | phase-7/README.md (현 배포 범위 밖 문서: `docs/tsg/RAN/email/RAN1/phase-7/README.md`) |

RAN2~5 도 같은 이름의 `phase-0` ~ `phase-7` 폴더에 각자 직접 측정한 결과를 둡니다.

## 지키는 원칙 (상세는 계획 문서 §1)

- **문서 계층 온톨로지는 그대로 두고 메일 온톨로지를 따로 만든다**: `ontology/schema/tdoc-ontology.ttl` 은 고치지 않고,
  메일 구조는 별도 파일 `ontology/schema/email-ontology.ttl` 에서 관리합니다. Ontology 101 의 Step 2
  "기존 온톨로지 재사용"은 문서 계층의 IRI 를 앵커의 `entity_URI` 로 **참조만** 한다는 뜻이며(편집하지 않음),
  두 계층은 앵커로만 연결됩니다.
- **코드와 결과물의 위치는 기존 구조와 같게**: TTL 은 `ontology/`, VDB 는 Qdrant(6333)의 WG 접두어 컬렉션,
  docs 에는 계획 · 단계 문서만 둡니다.
- **원본 메일 데이터**: `data/` 구조 안의 `email` 종류에 보관합니다.
  원본은 `data/corpus/tsg/RAN/email/{단위}/source/`, 처리 결과는 `data/corpus/tsg/RAN/email/{단위}/derived/` 입니다.
  단위는 RAN1~5 와 **TSG_RAN** 6개입니다(`data/` 의 TR 데이터 단위 구성과 같음. TSG_RAN 은 RAN 총회 메일링
  리스트이며 RP-WID 가 아님). 수집 문서는 [collection/](collection/) 에 있습니다.
- **WG별 입력 해석 유지**: 원문 형식과 판정 조건은 각 WG 진입점에 정의하고,
  같은 입력·출력 계약을 가진 처리는 공통 모듈에서 재사용합니다.

> 단계별 실행 결과는 선택한 WG·입력 범위·벡터 공간별로 확인합니다. CQ와 산출물은 각 PC의 로컬 실행 기록에 보존합니다.
> 원문 범위를 늘리거나 임베딩 모델을 바꾸면 영향을 받는 단계의 CQ를 다시 실행해 현재 상태를 확인합니다.
> E-0~E-7의 처리 범위와 입력·출력·검사 조건은 위 단계별 문서와 계획 문서 §4를 따릅니다.

## WG별 진입점과 공통 구현

실행할 때는 해당 WG의 `scripts/tsg/RAN/email/{WG}/phase-{N}/` 진입점을 사용합니다.
여러 WG가 같은 절차를 수행하는 부분은 아래 공통 모듈에 두고, 컬렉션·문서 번호
접두사·입력 경로와 WG별 판정 조건은 진입점에서 전달합니다.
E-1과 E-2는 선택 WG와 같은 `wg` 값을 가진 E-0 정규화 산출물을 사용하며, WG가 누락되거나 서로 다른 WG가 섞인 입력은 적재 전에 거절합니다.

| 단계 | 공통 구현 | 공유하는 처리 |
|---|---|---|
| E-1 | [email_kg_loader.py](../../../../scripts/tsg/RAN/email/common/phase-1/email_kg_loader.py) | 메일 KG 적재와 dry-run 쓰기 차단 |
| E-2 | [email_chunk_loader.py](../../../../scripts/tsg/RAN/email/common/phase-2/email_chunk_loader.py) | 청크·벡터 사전 검사와 컬렉션 적재 |
| E-3 | [semantic_anchors.py](../../../../scripts/tsg/RAN/email/common/phase-3/semantic_anchors.py), [anchor_statistics.py](../../../../scripts/tsg/RAN/email/common/phase-3/anchor_statistics.py) | 의미 앵커 후보 생성과 점수 분포 계산 |
| E-4 | [tds_engine.py](../../../../scripts/tsg/RAN/email/common/phase-4/tds_engine.py) | 앵커 상태·분포 지표 계산 |
| E-5 | [email_injection_build.py](../../../../scripts/tsg/RAN/email/common/phase-5/email_injection_build.py) | 맥락 주입 입력과 출력 자료 구성 |

공통 처리의 변경은 이 모듈에 반영하고, WG마다 다른 조건은 해당 진입점의 설정이나
판정 함수에서 수정합니다. E-5의 목록 생성과 manifest 생성은 각 진입점의 역할을
유지합니다. 변경 뒤에는 `scripts/tsg/RAN/email/common/phase-{N}/test_*.py` 회귀 검사를 순차
실행해 정상 입력과 거절해야 할 입력을 함께 확인하세요.
