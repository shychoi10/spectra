# Step-1: Ontology 구축 (Email Layer E, RAN1) — Ontology 101 + 앵커 모델 적용 계획

> E-1(KG)의 **Step-1(온톨로지 구축)** 상세 계획. **두 기준**을 함께 따른다:
> (1) *방법론* = Ontology 101(원본 SPECTRA와 동일하게 — *어떻게* 짓는가),
> (2) *실질 모델* = **앵커 모델**(이중 계층 분리 + 상태머신 앵커 링크) (*앵커가 무엇인가*).
> 앵커 적재 설계의 정본은 본 문서 §5.2(앵커 = 6필드 관리 객체 + 적재 매핑)다.
> 앵커 운영 4동작의 축 정의는 [email_layer_plan.md](../../../email_layer_plan.md) §1 에 있다.
> 본 문서는 *무엇을 어떤 순서로* 지을지에 대한 **계획**이며, 클래스·속성·CQ·제약의
> **확정은 코퍼스 실측 + 사용자 게이트** 통과 후에만 한다(§0.1 사전지식 미고정).
>
> 상위 개요: [README.md](../README.md) · 입력 계약: [../phase-0/README.md](../../phase-0/README.md).

현재 모델의 구조·앵커 조건은 이 설계와 [E1 안내](../README.md), [KG CQ 설계](../step1_cq.md)를 함께 확인합니다. 질의 시점 주입은 [E5 계약](../../phase-5/design-spec/anchor_injection_spec.md), 원문·메시지 신원은 [VDB 계약](../../phase-2/design-spec/email_vdb_specs.md)을 대조합니다.

---

## §0. 두 근본 기준 — 방법론(Ontology 101) × 실질 모델(앵커 모델)

### 0.A Ontology 101 = *어떻게* 짓는가 (방법론)

Ontology 101 = Noy & McGuinness, *Ontology Development 101* (원본 PDF:
../../references/noy_mcguinness_ontology101_2001.pdf (개발 원본의 역사·참고 자료, 배포 제외: `docs/tsg/RAN/email/references/noy_mcguinness_ontology101_2001.pdf`)).
D층(기존 SPECTRA)이 이 방법론으로 지어졌고, E층은 **같은 방법론으로 짓되, D 온톨로지(`tdoc-ontology.ttl`)는
손대지 않고 별도의 독립 이메일 온톨로지**를 신설한다 — 스키마 독립성이 이 모델의 핵심(§0.B~0.C).

**세 가지 근본 원칙(이 계획 전체를 지배):**
1. **유일 정답 없음** — 후보 스키마를 *데이터·CQ로* 정당화하지, 사전지식으로 확정하지 않는다(§0.1).
2. **반복(iterative)** — draft → CQ 검증 → 수정 루프. E층은 E-0 정규 레코드(이미 풍부한
   draft 스키마)에서 출발해 CQ로 검증·수정한다.
3. **CQ가 범위와 검증을 모두 견인** — CQ = (a) 무엇을 모델링(범위) + (b) 완성됐는지(검증). E층 CQ는
   심의 마이닝 3과업에서 유도한다(§1).

### 0.B 앵커 모델 = 앵커가 *무엇인가* (실질 모델 — 이 layer의 본질)

이 온톨로지가 구현하려는 실질 모델 = **비정형 온톨로지 앵커**. 이 모델의 두 원칙이 E↔D 연결을 규정한다:

- **이중 계층 분리**:
  형식 온톨로지 계층(D = OWL/RDF KG, *구조적 정밀성*) ⊥ 비정형 컨텍스트 계층(E = 벡터 저장소,
  *맥락적 풍부함*). 두 계층은 **스키마 독립** — "비정형 소스의 추가가 온톨로지 스키마를 변경하지
  않는다."
- **앵커 링크 = 관리 객체(Managed Object)**:
  단순 외래키가 **아니다.** 외래키는 존재/비존재 이진 상태뿐이지만, 앵커 링크는 6필드 +
  5상태 상태머신 + 건강도 지표 연동을 내장한다(§5.2).

### 0.C 스키마 독립성: 이메일 온톨로지를 별도로 관리

앵커는 `discussedAtMeeting` 같은 이진 객체 속성과 구분되는 **6필드 관리 객체**다. 상태머신과 easy/hard 구분을 함께 정의한다(§5.2). 이메일의 Thread·Message·Delegate 구조는 별도의 E 온톨로지에 정의하고, D 온톨로지(`tdoc-ontology.ttl`)는 동결한다. 두 계층은 앵커의 데이터 수준 참조로 연결한다.

| 무엇 | 어디에 | 앵커 모델 정합 |
|---|---|---|
| D **형식 온톨로지** | `ontology/schema/tdoc-ontology.ttl` **동결(불변)** | 형식 계층 — 이메일 추가로 **스키마 미변경** |
| E **본문**(`body_original`) | **Qdrant**(`ran{N}_email_chunks`) | 비정형 SoT 그대로 |
| E **구조**(Thread/Message/Delegate) | **별도** `ontology/schema/email-ontology.ttl`(독립 네임스페이스·버전·SHACL) + Neo4j 라벨 | task-driven 확장이나 **D를 건드리지 않음** → 스키마 독립성 보존 |
| **앵커 링크**(E↔D) | **Neo4j 엣지의 관리 객체**(`entity_URI` = D 식별자 *문자열* 참조) | 관리 객체 그대로 — ABox 데이터-수준 연결(TBox 결합 아님) |

**이메일 그래프와 계층 간 참조 범위:** 심의 네트워크 분석을 위해 E 측 그래프 구조를 별도 이메일 온톨로지로 정의한다. D `tdoc-ontology.ttl`은 유지하며, 두 계층 사이의 연결은 앵커 관리 객체(ABox)가 담당한다. `owl:imports tdoc-ontology.ttl`은 금지한다. import하면 D 클래스가 E의 논리적 폐포에 포함되기 때문이다. D 참조는 앵커의 `entity_URI` 문자열 필드로 질의 시점에 해소한다.

### 0.D 앵커 운영 4동작과 E-1 구현 범위

앵커 운영 축의 본체 = 4개 동작([email_layer_plan.md](../../../email_layer_plan.md) §1),
전부 "온톨로지 스키마 생성·갱신 없이" 수행. E-1은 그중 **seed 수준만** 구현하고 모니터링 능력은
결정 영역 ⑤의 후속 구현으로 분리한다.

| 앵커 운영 동작 | E-1 커버리지 |
|---|---|
| 동작1 후보 링크 생성(candidate_score) | **부분** — easy=결정적 생성 / hard candidate=E-2에서 추가(§7.2) |
| 동작2 건강도 지표 평가(커버리지·드리프트·일관성·노후화 4종) | **deferred → 결정 영역 ⑤**(자동 전이 운영 능력) |
| 동작3 상태 전이(θ 임계치) | **seed만**(easy=active, hard=candidate); θ 자동 전이 deferred(§7.2-4, θ 임의 고정 금지 §0.1) |
| 동작4 질의 시점 맥락 주입 | **반영** — Step-3 retrieve가 state·source_tier·relevance 정렬 주입(§8) |

→ FK-구별 3축(§0.B)도 E-1
산출물에선 **상태머신·temporal_validity 2축만 실제 활성**; "관련도 동적 재산출"은 동작2·건강도 4종과
함께 deferred(seed relevance만). E-1 구현 범위는 초기값 적재이며, 후속 동작의 구현 범위는 위 표로 구분한다.

### 7단계 ↔ E-1 Step 매핑

| Ontology 101 단계 | 본 문서 절 | E-1 Step |
|---|---|---|
| 1. 도메인·범위 + CQ | §1 | Step-1 (시작) |
| 2. 기존 온톨로지 재사용 | §2 | Step-1 |
| 3. 용어 enumerate | §3 | Step-1 |
| 4. 클래스·계층 | §4 | Step-1 |
| 5. 속성(+앵커 관리 객체) | §5 | Step-1 |
| 6. 제약(facet) | §6 | Step-1 |
| 7. 인스턴스 생성(ABox) | §7 | Step-1 → **Step-2** Neo4j가 실현 |
| (CQ 검증) | §9 | **Step-2** CQ 게이트 / **Step-3** 쿼리 서빙 |

---

## §1. [Step 1] 도메인·범위 결정 + Competency Questions

### 1.1 도메인
3GPP 표준화의 **이메일 심의(deliberation)** — D층이 답하는 "*무엇이* 결정되었나"에
E층이 "*왜 / 어떻게* 그 결정에 이르렀나"를 보탠다.

### 1.2 범위 (scope boundary)
- **답한다**: 스레드/메시지 단위 심의 구조, 참여자·기간·메시지량, 그리고 **D층 산출물로의 앵커 링크**.
  앵커는 두 종류다(§5.2):
  - **easy**: 본문에 인용된 tdoc#/회의·AI/Spec 번호 → Tdoc/Meeting/AgendaItem/Spec/Release로 **결정적**
    exact-match (`state=active`, `relevance≈1.0`).
  - **hard**: tdoc# 미인용 심의(메일 → **TS Section** 본문, 메일 → **Agreement/Resolution/FFS**) →
    **의미검색·약지도 링킹**으로 후보 앵커 (`state=candidate`). ← 출처 링킹 과업의 본체.
- **안 답한다(범위 밖)**: 결정 *결과(outcome)* 자체 = D층 소관(O⊥F, 심의 특성화 과업 feature는 E에 outcome을
  두지 않음). 메시지 *본문*은 KG 비적재 → **Qdrant**(비정형 SoT, §5.3).

### 1.3 Competency Questions (후보 — 동결은 사용자 게이트 ③)
CQ는 심의 마이닝 3과업에서 유도한다. D층 25 CQ에 상응하는 E층 CQ 세트를 Step-1에서 설계하되, **개수·문항
동결은 사용자 확인 후**. 후보 축:

| 심의 마이닝 과업 | E층 CQ 후보(예시) |
|---|---|
| **Provenance Linking** | "TDoc R1-xxxxxxx 결정에 앞선 심의 스레드는?(easy 앵커)" / "TS 38.213 *특정 절*을 tdoc# 없이 논한 스레드는?(hard 앵커)" |
| **Deliberation Characterization** | "RAN1#90 합의 직전 심의 메시지 수·기간·참여자는?" / "가장 긴(11+) 스레드의 쟁점 분포는?" |
| **Discovery** | "특정 Release/WI를 가장 활발히 논의한 스레드·회사는?" |

> CQ는 §9 검증 게이트의 기준 — CQ가 곧 "완성 정의"(Ontology 101 원칙 3).
>
> 🔴 **CQ 단계 정합(긴장 해소):** easy 앵커·E 구조 CQ는 **Step-2 KG 게이트**에서 검증 가능하나,
> hard 앵커 CQ(예: "tdoc# 없이 특정 절을 논한 스레드")는 **Qdrant E 청크 적재(E-2 VDB) 이후**에야
> 응답 가능 → CQ 세트를 **단계로 계층화**(easy·구조 = Step-2 게이트 / hard = E-2 후 게이트). 동결
> (결정 영역 ③) 시 이 계층을 반영 — KG 단계에서 hard CQ를 100% PASS 요구하면 단계-의존성에 막힌다.

---

## §2. [Step 2] 기존 온톨로지 재사용(참조) — D 동결 + 별도 이메일 온톨로지 신설

Ontology 101 2단계 = "consider reusing existing ontologies." **재사용 = D 온톨로지를 편집·증축하는
것이 아니라, (a) D의 엔티티 IRI를 앵커의 `entity_URI`로 *참조*(데이터 수준)하고 (b) 외부 표준 어휘
(foaf/dcterms)를 신규 이메일 온톨로지가 재사용**하는 것이다. E 구조 클래스는 D `tdoc-ontology.ttl`이
아니라 **별도 `ontology/schema/email-ontology.ttl`(독립 네임스페이스·버전)** 에 정의한다(§0.C, 스키마 독립성).

### 2.1 참조할 기존 D 노드 (앵커 *대상* — D 스키마 미변경)
실측 D TTL(`tdoc-ontology.ttl`, 33 클래스)의 노드를 앵커 `entity_URI`가 *가리키는 대상*으로
참조한다(D 클래스 추가·수정 없음):
- **easy 앵커 대상**: `Meeting` · `AgendaItem` · `Spec` · `Release` · `Tdoc` · `WorkItem`.
- **hard 앵커 대상**: `Section`(TS 절 본문) · `Agreement` · `Resolution` (tdoc# 미인용 심의가 향하는 곳).
- **참여자 reconcile 대상**: `Contact`(⊑`foaf:Person`) · `Company` — E의 발신자(Delegate)를 여기로 해소.

### 2.2 신규 이메일 온톨로지가 재사용할 외부 어휘
- 신규 `email-ontology.ttl`이 자체적으로 import/참조: `foaf:Person`(참여자), `dcterms` 날짜
  (메시지·스레드 일자), `prov:Entity`(후보 — §4에서 데이터로 판단). D TTL의 import와 독립.

### 2.3 독립 SemVer (온톨로지마다 별도)
- **D `tdoc-ontology.ttl` = 변경 없음** → 버전 불변(현 `owl:versionInfo "4.1.0"` 유지). 이메일 작업이
  D 버전을 올리지 않는 것 자체가 스키마 독립성의 증거(§9 게이트).
- **신규 `email-ontology.ttl` = 자체 버전 시작**(`owl:versionInfo "1.0.0"`, 자체 versionIRI·priorVersion
  체인). D의 4.x와 독립적으로 SemVer 관리(§4.2 표준).
- 신규 이메일 온톨로지 전용 SHACL = **별도** `ontology/schema/email-ontology-shapes.ttl`(§6.4). D의
  `tdoc-ontology-shapes.ttl`은 미변경.

---

## §3. [Step 3] 중요 용어 enumerate (코퍼스 실측 + 앵커 6필드 어휘)

E층 용어의 1차 기준은 실제로 확인한 정규 레코드 스키마다(`corpus/tsg/RAN/email/RAN1/threads.jsonl`,
schema 1.0.0) + 앵커 6필드 어휘.

- **Thread-level(18키)**: `thread_key` `wg` `subject` `total_messages` `earliest_date`
  `latest_date` `participants` `participant_count` `archive_codes` `bracket_ids` `spec_refs`
  + `meeting_anchors` `spec_anchors` `participant_keys` `overmerge_suspect` `overmerge_signals`
  `messages_in` `dedup_removed`.
- **Per-message(10키)**: `index` `msg_id` `archive_code` `date_str` `date_parsed` `sender_raw`
  `subject` `round_num` `body_original` `body_original_len` (+선택 `duplicate_archive_codes`).
- **앵커 6필드 어휘**: `entity_URI` `context_chunk_id` `relevance_score` `temporal_validity`
  `source_tier` `state` (§5.2).

`meeting_anchors`/`spec_anchors`/`bracket_ids`/`spec_refs` = easy 앵커 **씨앗**; `body_original` =
hard 앵커의 의미검색 **입력**(Qdrant 임베딩).

---

## §4. [Step 4] 클래스 + 계층 정의 (후보 — 데이터·게이트 확정)

> 아래는 **잠정 후보**(§0.1). 확정 = 코퍼스 실측 + 사용자 확인(결정 영역 ①).

### 4.1 별도 이메일 온톨로지의 E 구조 클래스 후보 (task-driven, §0.C — D 미변경)
| 후보 클래스 | 의미 | 실측 규모 | 상태 |
|---|---|---|---|
| `EmailThread` | 한 심의 스레드(정규 단위) | 12,387 | 확정 후보 |
| `EmailMessage` | 개별 이메일 메시지 | 204,236 | 확정 후보 (스키마 정합 명명 — 일반 `Message` 회피) |
| `Delegate` | 발신자(`sender_raw` 파싱) — `Contact`로 reconcile | (측정 대상) | 확정 후보 |
| `EmailDiscussion` | 스레드 하위 의미 단위(주제 전환) | (미측정) | **보류** — 데이터·의미분석 후 |

### 4.2 앵커 링크의 형태 = 관리 객체 (OWL 클래스 아님 — 권고)
앵커는 *엣지 속성으로 표현되는 6개 필드*를 갖는 관리 객체다. 두 후보:
- **(권고) Neo4j 엣지 프로퍼티**: `(E)-[:ANCHORS {6필드}]->(D)`. Neo4j가 엣지 속성을 네이티브 지원 →
  TBox에 `AnchorLink` 클래스 신설 불필요 = **스키마 독립성 보존**. 상태머신 = `state` 프로퍼티 위
  운영 로직.
- **(대안) OWL reification 클래스 `AnchorLink`**: SHACL 추론·정형 표현이 필요할 때만, **별도 이메일
  온톨로지에** 둔다(D TTL에는 절대 넣지 않음). 관리 객체를 정형 클래스로 승격 = 복잡도↑ → 데이터가
  요구할 때만 채택(결정 영역 ①).

### 4.3 계층·disjoint
- D층 v3.0 entity layer 선례 = **독립 클래스 패턴**(subClassOf 남용 X). E 구조 클래스도 **얕은 계층**.
- `EmailThread ⊥ EmailMessage`(다른 입도) 후보 — 데이터로 확인. `EmailDiscussion`은 의미 단위라
  **데이터 없이 클래스화 금지**.

---

## §5. [Step 5] 속성 정의 — 앵커 관리 객체가 이 layer의 핵심

### 5.1 E 내부 구조 속성 (task-driven 투영)
- `hasMessage`(EmailThread→EmailMessage) + 역 `inThread`(EmailMessage→EmailThread).
- `sentBy`(EmailMessage→**Delegate**) → `sameAs`(Delegate→**Contact**, reconcile) +
  `worksFor`(Delegate→**Company**). 신규 `Contact` 중복 생성 금지(기존 1,000에 매칭; cap 잔여=신규
  Delegate, "누가 누군지" 해소 하위문제 — 결정 영역 ②).
- `repliesTo`(EmailMessage→EmailMessage) = **휴리스틱/보류**. 근거: 헤더 체인(In-Reply-To/References)
  부재, `round_num` 커버리지 낮음 → 부모 포인터 주신호 부적합. 1차 구조 = 시간순 + 스레드 멤버십.

> 🔴 **실현 결정 — E⊥D 단일 브리지 보존(sameAs·worksFor 직접 엣지 비-materialize):** 위 `sameAs`
> (Delegate→Contact reconcile)·`worksFor`(Delegate→Company)는 **직접 객체속성 엣지로 적재하지 않는다**.
> 라이브 실측(Neo4j RAN1)상 `Delegate` 노드의 유일한 나가는 관계 타입 = `ANCHORS`(238, 전건
> provisional) — `SAME_AS_*`/`WORKS_FOR` 등 프로퍼티 없는 직접 교차 엣지 0건(`WORKS_FOR`=0 ·
> `Delegate→Company` 임의타입=0 · `Delegate→Contact` 비-ANCHORS=0). 근거: delegate–contact 정합이나
> delegate–company를 직접 엣지로 생성하면 ANCHORS 외 **두 번째 E→D 연결(앵커를 거치지 않는 FK)**이 생겨 두 계층의
> 구조적 독립이 깨진다. 따라서 delegate–contact reconcile은 **contact-채널 ANCHORS 경로로만** 실현하고
> (`sameAs`는 그 앵커의 의미), `worksFor`는 email-ontology.ttl **TBox 선언만 유지·ABox 공집합**
> (range=foaf:Organization 외부어휘라 core 스키마와 무결합). 이 불변식의 enforcement 짝 = **E-CQ2-5**
> (`MATCH (d:Delegate)-[r]->(c:Contact) WHERE type(r)<>'ANCHORS'` → 0, [step1_cq.md](../step1_cq.md) §4).

### 5.2 🔴 앵커 링크 `L ⊆ E×D` = 6필드 관리 객체 (+ 상태머신)
앵커는 평범한 객체 속성이 **아니라** 6개 필드를 갖는 관리 객체다
(적재 매핑 = 아래 표):

| 앵커 필드 | E↔D 적재 의미 |
|---|---|
| `entity_URI` | 앵커 *대상* D 엔티티의 Neo4j 식별자(Tdoc/Section/Agreement/Resolution/Meeting/…) |
| `context_chunk_id` | 앵커 *출발* E 측 Qdrant 청크 id(메시지/스레드 청크) |
| `relevance_score` | 의미 관련도 (easy=exact `1.0`, hard=의미검색 점수) |
| `temporal_validity` | 링크 유효 기간(노후화 관리) |
| `source_tier` | 메일 = `semi-official`/`informal` (§6.1) |
| `state` | 5상태 (§6.1) |

- **easy 경로**: `meeting_anchors`/`spec_anchors`/`bracket_ids`(tdoc#)/`spec_refs` 씨앗 → 기존 D 노드
  exact-match → `ANCHORS {state=active, relevance=1.0}`.
- **hard 경로**: tdoc# 미인용 → 본문 Qdrant 의미검색 + 약지도 → `Section`/`Agreement`/`Resolution`로
  `ANCHORS {state=candidate}` → (A) 상태머신으로 승격(§6.1·§7.2).

> 🔴 **TSG_RAN 경계**: plenary 스레드의 앵커는 **RP-WID 수집과 비연결**(§0.4 EP-1). 앵커 시 연결 금지.

### 5.3 데이터 속성 (값)
- `EmailThread`: `threadKey`·`subject`·`totalMessages`·`earliestDate`·`latestDate`·
  `participantCount`·`overmergeSuspect`(advisory).
- `EmailMessage`: `messageId`·`archiveCode`·`sentDate`·`subject`·`roundNum`·`messageIndex`.
  `messageIndex` 는 스레드 안 정렬 위치(UTC 발송 시각 → msg_id → 정제 파일 경로 순)이고 신원이 아니다.
  노드 신원 키는 `sha1(threadKey)[:16] + "#" + sha1(msg_id)[:12]`
  ([email_vdb_specs.md](../../phase-2/design-spec/email_vdb_specs.md) §5.1).
- `Delegate`: `sender_raw`의 표시명에서 `delegateId`·`nameSurface`를 만듭니다.
  `companySurface`는 원본 자료에서 회사명을 추출하는 규약을 추가할 때 사용할 선택 속성입니다. 현재 E-0/E-1은
  회사명을 채우지 않으며, 회사명을 추출할 자료·동명이인·회사 변경 처리와 검증 규약을 정한 뒤 연결합니다.
- **본문(`body_original`)은 KG 비적재 → Qdrant**(비정형 SoT; D층 절 텍스트 패턴과 동일, 결정 영역 ④).

---

## §6. [Step 6] 제약(facet) 정의 (후보 — 마스킹·결측·앵커 현실 반영)

### 6.1 앵커 상태·값 제약 (상태머신)
- `state` enum = `candidate` | `provisional` | `active` | `stale` | `retired`
  (5상태 상태머신 — 전이 계약은 [anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §2·§3).
  easy seed=`active`, hard seed=`candidate`.
- `relevance_score` = `0.0..1.0` (xsd:float). `source_tier` enum = `semi-official` | `informal`
  (메일은 `official` 미사용). `temporal_validity` = 기간(노후화 관리).
- 🔴 **두 상태머신 혼동 금지**:
  (A) 앵커 링크 생애주기(`candidate→…→retired`, *링크 엣지* 프로퍼티) ⊥
  (B) 심의 결과 생애주기(FFS→consensus→resolved, *노드 내용* = 심의 특성화 과업). 본 절은 (A)만.
- **`active→stale` 전이 = 두 분기**
  ([anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §1·§2):
  (i) `temporal_validity 만료` = **θ-무관 구조적** 분기(D측 Spec release supersession 구동, 임베딩·LLM
  불요), (ii) `TDS ≥ θ_drift` = **θ-기반** 분기. 지표 우선순위상 (i)>(ii)
  (SI>TDS, [anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §8). E-1
  데모는 **(i)만**(§7.2-4-ii); (ii)는 결정 영역 ⑤(θ 미도입).

### 6.2 E 구조 cardinality 후보
| 속성 | cardinality 후보 | 근거(실측) |
|---|---|---|
| `hasMessage` (Thread→Message) | 1..* | 단일메시지 스레드 36% → 최소 1 |
| `inThread` (Message→Thread) | 1..1 | 모든 메시지 = 정확히 한 정규 스레드(경계 불변 12,387) |
| `sentBy` (Message→Delegate) | 1..1 | sender_raw 100% 존재(메시지당 발신자 1) |
| `sameAs` (Delegate→Contact) | 0..1 | reconcile 성공 시만; 이메일 마스킹·동명이인 → 불확실 시 미병합 |
| `ANCHORS` (E→D) | 0..* | easy 87.9%/hard는 후보 — 미발견은 **앵커 0이 아니라 hard candidate 탐색 대상** |

### 6.3 마스킹·결측 현실
- 이메일 **100% 마스킹**(`[log in to unmask]`, leaks 0 실측) → 식별키 = 정규화 표시명 단독.
  `동명이인 = known limitation`(자동 병합/분할 안 함). `sameAs` cardinality·참여자 키 규약(결정 영역 ②) 직접 제약.
- empty_body **36건**(0.0176%) → 빈 본문 메시지도 노드 보존(메타·앵커 유효). `overmerge_suspect` **13**
  (advisory) → 데이터 속성 보존, hard-split 안 함.

### 6.4 SHACL 동기화 + 앵커 facet 검증 경로 (긴장 해소)
- E **구조 클래스**(EmailThread/EmailMessage/Delegate) TBox 제약은 **별도**
  `ontology/schema/email-ontology-shapes.ttl`에 반영, `email-ontology.ttl`↔email-shapes drift 0 유지(정합
  게이트). D의 `tdoc-ontology-shapes.ttl`은 **미변경**.
- 🔴 **앵커 facet 검증 경로 정합**: 앵커를 Neo4j 엣지 프로퍼티로 두면(§4.2 권고) `state`/`relevance`/
  `source_tier` enum·범위는 **SHACL 비대상**(SHACL = RDF ABox 인스턴스 제약 검증, Neo4j 엣지 프로퍼티는 RDF 트리플
  아님) → 적재 스크립트의 **운영 검증(명시적 예외 검사)** 으로 강제한다. SHACL 동기는 E 구조 클래스에
  한한다. 앵커를 OWL reification(§4.2 대안)으로 갈 때만 facet이 SHACL 대상이 됨 — 이 검증-경로
  trade-off가 **결정 영역 ① 의 일부**(SHACL 정형 검증 필요 ↔ 스키마 독립성 보존).

---

## §7. [Step 7] 인스턴스 생성 (ABox) — easy 결정적 / hard 약지도

Ontology 101 7단계 = 인스턴스 생성. E ABox는 정규 레코드가 풍부하므로 LLM 합성 최소화, 단 앵커는
**easy/hard 2단**으로 분리한다(§5.2).

### 7.1 실측 규모 (입력 = E-0 산출 = SSoT 계약)
- **EmailThread 12,387** + **EmailMessage 204,236**(messages_in 204,239 − dedup 3).
- 입력: `data/corpus/tsg/RAN/email/RAN1/threads.jsonl`(schema 1.0.0, 정규화 무결성 게이트 5/5 PASS).

### 7.2 파이프라인
1. **결정적 구조 파싱** — threads.jsonl → EmailThread/EmailMessage/Delegate 노드 + 데이터 속성(§5.3).
   순수 매핑.
2. **easy 앵커 (결정적, LLM 불요)** — 씨앗을 기존 RAN1 Neo4j 노드 키와 exact-match →
   `ANCHORS {state=active, relevance=1.0, source_tier}`. 🔴 **매칭 실패 = 앵커 0이 아니다** — 다음 단계
   hard 후보로 넘어간다.
3. **hard 앵커 (약지도 — VDB 의존)** — 본문 Qdrant 의미검색 + 약지도 신호로 `Section`/`Agreement`/
   `Resolution` 후보 산출 → `ANCHORS {state=candidate, relevance=점수}`. **E 본문이 Qdrant에 적재된
   후**(E-2 VDB)에 실행 → Step-1/2(KG)에서는 easy 앵커까지, hard 앵커는 E-2에서 추가(단계 순서
   정직 명시). 임베딩 = 로컬 `BAAI/bge-m3`(§1.2); **판정·약지도 룰 합성 = Claude-direct +
   명시 허락 후**(§1.2/§critical_no_auto_openrouter, self-bias 명시).
4. **상태머신 (A) 범위 — 3단계 분리**:
   - **(i) seed 상태** — E-1 로더는 씨앗만 부여(easy=`active`, hard=`candidate`). 형태만 적재.
   - **(ii) θ-무관 구조적 전이 데모** — `active→stale` **첫 분기**
     ([anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §1·§2)는 `temporal_validity
     만료`로 θ·임베딩·LLM 전부 불요. D측 Spec release supersession(앵커 대상 절이 상위 Rel-NN로 대체)이
     만료를 구동 → 앵커가 정적 외래키와 달리 **자동 격하**됨을 구조적으로 실증(앵커≠외래키의 조기 실증).
     지표 우선순위상 SI>TDS([anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §8)라
     이 시간축 분기가 앞선다. 이것이 op2/op3의 **가장 이른 데모**(θ 미도입).
   - **(iii) θ-기반 자동 전이** — 건강도 4종(CCR/TDS/SCI/SI)+θ 기반 전이(모니터링 에이전트)는
     **후속 운영 능력으로 분리**(결정 영역 ⑤). θ는 임의로 고정하지 않고 실측 분포에서 도출
     ([anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §0.2 적응 조정).
5. **원본 대조** — 노드 수 = 입력 수(12,387 / 204,236), 앵커 easy/hard 카운트·state 분포 기록.

---

## §8. Step-1 → Step-2/3/4 흐름

D층 canonical Phase-1 Step 구조([../../../../formal/RAN1/phase-1/README.md](../../../../formal/RAN1/phase-1/README.md))를 따른다.

| Step | 내용 | E층 적용 | Ontology 101 / 앵커 모델 근거 |
|---|---|---|---|
| **Step-1** 온톨로지 구축 | 본 문서 §1~§7 | 별도 email TBox 신설(D 동결) + ABox(easy 앵커) | 7단계 + 앵커 모델 |
| **Step-2** Database 구축 | Neo4j 적재 + CQ 게이트 | E ABox를 **RAN1 Neo4j(7687)** 가산 + CQ 100% PASS | 7단계 ABox + 1단계 CQ |
| **Step-3** Query Interface | 질의 서빙 | 신규 인터페이스 X — 기존 `retrieve.py`(Qdrant+Neo4j)+Claude-direct가 E 노드·앵커 조회 | 1단계 CQ 서빙 + **질의 시점 맥락 주입(op4)** |
| **Step-4** Agent 연동 | 통합 활용 | D+E 통합 답변(앵커 경유 cross-layer) | (downstream) |

> 🔴 **Step-3 = 질의 시점 맥락 주입(op4)**([anchor_injection_spec.md](../../phase-5/design-spec/anchor_injection_spec.md)):
> 정형 질의 결과에서 출발 → 앵커 추적 → 비정형 원본을 **state·source_tier·relevance 기준 정렬**해 주입.
> E층의 질의는 기존 `retrieve.py`와 Claude-direct로 E 노드·앵커를 함께 읽는 경로를 사용한다.

---

## §9. 검증·게이트 (CQ가 완성 기준)

1. **CQ 100% PASS** — §1.3 CQ 세트(동결 후) 전부 Cypher 응답. FAIL 합리화·결과파일 없는 PASS 금지.
   **CQ 100% PASS 전 다음 단계 금지.** 단 **hard 앵커 의존 CQ는 E-2 후 게이트**(§1.3 CQ 단계
   정합) — KG 단계 게이트는 easy·구조 CQ에 한해 100% 요구(단계-계층 PASS).
2. **ABox 카운트 = 입력** — EmailThread 12,387 / EmailMessage 204,236 정확 일치(±는 수치+근거 명시).
3. **앵커 무결성** — (a) 모든 ANCHORS 엣지가 6필드 보유, (b) easy/hard 카운트·state 분포 기록,
   (c) 🔴 **미매칭을 "앵커 0"으로 단정 금지** — hard 후보 탐색 대상으로 분류(앵커 모델 정합).
4. **참여자 reconcile** — Delegate→Contact `sameAs` 매칭율·미해소 잔여(cap 효과) 기록. 불확실 시 미병합.
5. **두 상태머신 분리** — 앵커 (A) ⊥ 심의결과 (B) 혼입 0(§6.1).
6. **KG↔VDB 대칭** — (hard 앵커 단계 이후) thread/message 청크 ↔ KG 노드·앵커 대칭차 0.
7. **email-ontology.ttl ↔ email-SHACL drift 0** — 신규 `email-ontology.ttl` TBox가 별도
   `email-ontology-shapes.ttl`과 동기(§6.4), baseline drift 검출. 🔴 **D 동결 불변식** —
   `tdoc-ontology.ttl`·`tdoc-ontology-shapes.ttl`을 1바이트도 변경하지 않았음(스키마 독립성, §0.C).
8. 🔴 **TSG_RAN 경계** — plenary E 앵커가 RP-WID와 비연결 확인(§0.4 EP-1).

---

## §10. 사용자 확인 결정 영역 (실행 전 게이트 — 5건, 본 계획은 실행 X)

E-1 **실행**(별도 `email-ontology.ttl` 신설 + `config/email/RAN{N}/` + Neo4j ABox + CQ 동결)은
아래 **사용자 확인 후** 착수(§3.1 의미 변경 = 사용자 결정 영역). 본 문서는 **계획 수립까지**.

| # | 결정 영역 | 핵심 질문 | 본 계획의 후보(권고) |
|---|---|---|---|
| ① | **별도 email 온톨로지 범위 + D 동결 불변식 + 앵커 형태** | 신규 `email-ontology.ttl`(자체 namespace·versionInfo 1.0.0)에 E 구조 클래스(Thread/Message/Delegate) 확정? `EmailDiscussion` 보류? `tdoc-ontology.ttl` 동결(무변경) 확인? 앵커 = Neo4j 엣지 관리 객체 vs OWL `AnchorLink` reification(둘 다 **email 측**, D TTL 미포함)? | 별도 `email-ontology.ttl` 신설(`email:` prefix·`owl:versionInfo "1.0.0"`·`owl:imports` 없음) · Thread/Message/Delegate 채택 · EmailDiscussion 보류 · **D 동결**(`tdoc-ontology.ttl` 1바이트 무변경) · 앵커=**Neo4j 엣지 관리 객체**(entity_URI string 브리지, 스키마 독립성 보존), OWL reification 필요 시 **email 측**에만 |
| ② | **참여자 정체성 병합** | E 발신자 Delegate를 기존 D `Contact`에 reconcile? 표시명 동명이인 한계 처리? | `Delegate`-`sameAs`→`Contact` **보수적 reconcile**(불확실 시 미병합), Contact=1,000 cap 빌드타임 검증 |
| ③ | **CQ 세트 설계** | 몇 개·어떤 CQ 동결? easy/hard 앵커 CQ 비율? | 심의 마이닝 3과업축 + easy/hard 앵커 구분 후보 → 개수·문항 사용자 동결 |
| ④ | **본문→Qdrant** | 메시지 본문 KG 비적재·Qdrant 전용? hard 앵커 의미검색 시점? | KG 비적재 + Qdrant 전용(비정형 SoT) 권고; hard 앵커 = E-2에서 추가 |
| ⑤ | **앵커 상태머신 (A) 구현 범위** | seed 상태(active/candidate)만? 건강도 지표 자동 전이(모니터링 에이전트·θ)까지? | E-1 = **seed 상태만**, 자동 전이는 후속 운영 능력으로 분리(θ 임의 고정 금지, §0.1) |

> 본 계획의 클래스·속성·제약·CQ·앵커 상태는 **전부 실측 확정 대상**(§0.1). 후보를 구현에 그대로
> 적용하지 않는다. 실행 착수 = 위 5 게이트 사용자 확인 후.
