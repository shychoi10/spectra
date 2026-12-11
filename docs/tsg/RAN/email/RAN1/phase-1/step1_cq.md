# Step-1 CQ 설계 근거 (Email Layer E, RAN1 E-1)

> **역할:** 게이트 ③(CQ 세트 설계·동결)의 *근거·유도* 문서. 동결 데이터셋 =
> `logs/tsg/RAN/email/RAN1/phase-1/cq_test_dataset.json` (실행 후 생성·배포 제외: `logs/tsg/RAN/email/RAN1/phase-1/cq_test_dataset.json`)(SSoT).
> 설계 계약은 [email_ontology_specs](design-spec/email_ontology_specs%28Email_thread%29.md)를 따릅니다. 실행별 결과는 해당 실행의 CQ 기록으로 확인합니다.
>
> 아래 카테고리별 CQ와 판정 조건으로 KG-stage의 구조·참여자·easy 앵커를 검사합니다.
> 현행 기술적 변경(카디널리티·클래스·게이트 절차)은 [AGENTS.md §3.1](../../../../../../AGENTS.md)에 따라
> 작업 세션이 원문·현행 계약·실행 코드의 근거와 영향을 대조해 직접 판단하고, 실행·반례·회귀 검사로 검증한다.

---

## §1. CQ가 E-1(KG) 범위를 구동한다 (Ontology 101 원칙)

Ontology 101(Noy & McGuinness) Step-1 = **역량 질문(Competency Question)이 온톨로지 범위를
결정**한다. E층에서 CQ는 두 역할을 겸한다:

1. **범위 계약** — 어떤 클래스·관계·앵커 필드가 있어야 CQ에 답할 수 있는가 → 로더가 구현해야 할
   **그래프 계약**을 정의(§3).
2. **완료 게이트** — E-1 KG 적재 후 CQ 100% PASS라야 다음 단계 착수(§3.5 완료 게이트).

D층 CQ 관행(`logs/tsg/RAN/formal/RAN1/phase-1/cq_test_dataset.json`)과 **동일 포맷**
(`{metadata, questions:[{id, category, question, cypher}]}`)을 따르되, E층은 각 CQ를
**self-judging**(Cypher가 `actual`/`expected`/`pass` 컬럼 반환)으로 만들어 게이트 판정을
결정적으로 한다.

---

## §2. 심의 마이닝 3과업 축 → KG-stage 게이트 대상 계층화

심의 마이닝 프레이밍(심의 → 규격 반영의 출처 마이닝)의 과업군:

| 과업 | 정의 | 산출 | 본 세트(KG-stage) |
|---|---|---|---|
| **출처 링킹 과업** | L ⊆ E×D 복원 | 앵커(easy=명시 인용 정확 일치→active/relevance 1.0; hard=암묵·cross-thread→candidate/relevance<1.0) | **easy만 게이트**(E-CQ3) |
| **심의 특성화 과업** | 심의 특성 F(대립·이견·연합·해석 다툼) | 노드 특성(crCategory=약한 proxy) | **deferred**(VDB·본문 필요) |
| **결과 발견 과업** | 규칙 R: F→O | O=생애주기 결과(=D 구조 엣지, ground truth) | **deferred**(심의 특성화 선행) |

**계층화 근거:** easy 앵커는 E-0가 이미 추출한 명시 신호(`bracket_ids`·`spec_refs`)를
D 노드에 정확 일치로 조인 → **KG만으로 결정적 검증 가능**. 반면 hard 앵커·심의 특성화/결과 발견 과업은
이메일 **본문 의미검색**(Qdrant `ran1_email_chunks`, E-2 VDB)이 있어야 하므로, 지금 게이트에
넣으면 미구현 의존성에 게이트가 걸린다. 따라서 **구조 + easy-앵커만 KG-stage 게이트**,
hard/semantic·심의 특성화/결과 발견 CQ는 문서화하되 E-2(VDB)-후 별도 동결(회귀 마스킹 방지).

> O ⊥ F 불변식(생애주기 결과 = D 구조 ground truth ≠ 심의 특성): E층은 결과(O)를 **저장하지
> 않는다**. 앵커는 E 심의를 D 결정에 잇기만 하고, 결과 판정은 D의 CR.status·IS_REVISION_OF에
> 있다. crCategory를 결과로 승격 금지.

---

## §3. 그래프 계약 (CQ가 정의 = 로더가 구현)

CQ의 Cypher가 참조하는 라벨·엣지·앵커 필드 = 로더가 구현해야 할 계약. 데이터셋 metadata
`graph_contract`에 동결.

### 3.1 라벨 (E 노드)
- `EmailThread` · `EmailMessage` · `Delegate` (email-ontology.ttl 1.0.0의 3 구조 클래스).

### 3.2 엣지
| 엣지 | 방향 | 의미 | 온톨로지 대응 |
|---|---|---|---|
| `IN_THREAD` | EmailMessage→EmailThread | 메시지 소속(canonical) | `email:inThread` |
| `SENT_BY` | EmailMessage→Delegate | 발신자 | `email:sentBy` |
| `ANCHORS` | EmailThread→D 노드 (easy) · Delegate→Contact(D) (`channel='contact'`) | 앵커 관리객체(6필드) | (SHACL 비대상, 적재 시 명시적 예외 검사) |

> **E→D를 건너는 엣지 타입은 `ANCHORS` 하나뿐이다**(§3.3 앵커 관리객체 — 모든 E→D 연결은 앵커로만 관리된다). Delegate↔Contact
> 대응도 예외가 아니다 — 프로퍼티 없는 FK(`SAME_AS_CONTACT`, `owl:sameAs`)였던 것을 `channel='contact'`
> 앵커로 흡수했다. 표시명이 유일한 키(발신자 메일 100% 마스킹)이므로 확정된 동일성이 아니라
> **`state='provisional'`** 로 민팅한다([email-ontology.ttl](../../../../../../ontology/schema/email-ontology.ttl) `email:Delegate`
> 주석 = 정본). 로더는 레거시 엣지를 삭제하고 E→D crossing 타입이 `['ANCHORS']` 단일임을 적재 직후
> 검사하고 위반 시 예외를 발생시킨다.

> **hasMessage = 역방향 순회.** `email:hasMessage`는 `email:inThread`의 `owl:inverseOf`.
> Neo4j property graph에서 방향 엣지는 양방향 순회 가능하므로 **`IN_THREAD` 단일 엣지만
> materialize**하고 `(t)<-[:IN_THREAD]-(m)`로 hasMessage를 조회한다. 이로써 불변식
> **IN_THREAD 엣지 수 = EmailMessage 수 = 204,236**(E-CQ1-6)이 깔끔히 성립(이중 엣지로 인한
> 카운트 모호성 제거). RDF export 시 inverseOf 선언이 hasMessage triple을 복원.

### 3.3 앵커 관리객체 6필드
`entity_URI`(D 참조) · `context_chunk_id`(E 참조; easy는 스레드 단위,
message/chunk-level 정밀화는 E-2(VDB)) · `relevance_score` · `temporal_validity`
(스레드 시간) · `source_tier`(mail=semi-official, **never official**) · `state`(5-상태 enum).

식별자 표기는 사용하는 로더와 함께 확인합니다. 현재 E-1 로더의 easy 앵커는 `entity_URI`에 `specNumber`, `context_chunk_id`에 입력의 `threadKey`를 저장합니다(`ANCHOR_BATCH_CY`). 설계상 URI 표기 `email:thread/<key>`와 저장 문자열을 구분합니다.

- **상태 enum:** `candidate → provisional → active → stale → retired`. easy seed = `active`.
- **channel = easy/contact 판별자**(상태 아님 — E-4가 easy를 active→stale로 정당하게 옮기므로
  상태로는 갈리지 않는다). easy = channel 없음 · `relevance_score` 1.0 · seed `active`.
  contact = `channel='contact'` · seed `provisional` · `relevance_score` **0.775244**(실측) =
  exactly-1 매칭 238 / 이름이 매칭된 Delegate 307(238+모호 69) — **빌드타임 도출이며 하드코딩된
  임계값이 아니다**(§0.1). 무매칭 1,495는 이름 매칭 자체가 없으므로 분모에 들지 않는다.
- **contact 앵커는 provisional에 머문다(승격 슬레이트 제외 — 결정):** relevance 0.775244가 238건
  **전건 단일 상수**라는 사실이 이 값은 corpus-수준 신뢰도이지 per-edge 승격 신호가 아님을 실증
  → 승격 계약의 정의역 밖. 계약·근거 = [anchor_health_spec §3-5](../phase-4/design-spec/anchor_health_spec.md).
- SHACL 비대상(RDF triple 아닌 Neo4j 엣지) → 6필드·enum·relevance 범위는 **적재 시 명시적 예외
  검사**로 강제(step1_execution §A.3·§D).

> 🔴 **형태 ⊋ 거동(형태 충족 ≠ 거동 충족):** easy seed 앵커는 6필드 *형태*를 갖추나,
> op2/op3(건강도·상태 전이) 미착수 동안 아무것도 이를 **격하하지 못한다** → 거동상 정적 외래키
> (앵커 ≠ 외래키 = 관리 객체 규율, [design-spec §0.B](design-spec/email_ontology_specs%28Email_thread%29.md)). 즉 이 KG-stage
> CQ 6건은 앵커의 **형태·조인 정확성**만 게이트하고 *거동*(생애주기)은 게이트하지 않는다. 외래키→앵커
> 승격의 최초 실증 = θ-무관 구조적 `active→stale` 전이([email_ontology_specs §7.2-4-ii](design-spec/email_ontology_specs%28Email_thread%29.md)),
> 이는 별도 후속 단계(결정 영역 ⑤ 아래 (ii) 계층)로 분리된 CQ에서 검증한다.

---

## §4. CQ 카테고리 (18건, 전부 self-judging)

### E-CQ1 구조 무결성 (7) — 적재 완전성·카디널리티
스레드/메시지 카운트가 입력 계약과 일치, 소속·발신 카디널리티(inThread 1..1, sentBy 1..1,
hasMessage 1..*), 멤버십 보존, threadKey 유일성.

| id | 불변식 | 목표 |
|---|---|---|
| E-CQ1-1 | EmailThread 수 = manifest threads | =12,387 |
| E-CQ1-2 | EmailMessage 수 = manifest messages_out | =204,236 |
| E-CQ1-3 | 고아 메시지(IN_THREAD 없음) | =0 |
| E-CQ1-4 | 발신자 ≠1개 메시지 | =0 |
| E-CQ1-5 | 빈 스레드(소속 메시지 0) | =0 |
| E-CQ1-6 | IN_THREAD 엣지 수 = 메시지 수 | 일치 |
| E-CQ1-7 | distinct threadKey | =12,387 |

### E-CQ2 참여자 정체성 (5) — Delegate·reconcile
마스킹 하 유일 식별키(표시명)·안정 id 필수, Contact reconcile 보수성(0..1)·타깃 무결성,
그리고 **앵커를 거치지 않는 FK의 재도입 감지**(E→D 경계 = ANCHORS 단일 불변식의 회귀 가드).

| id | 불변식 | 목표 |
|---|---|---|
| E-CQ2-1 | nameSurface 결측 Delegate | =0 |
| E-CQ2-2 | delegateId 결측 Delegate | =0 |
| E-CQ2-3 | contact 채널 앵커 >1인 Delegate | =0 |
| E-CQ2-4 | contact 채널 앵커 타깃 비-Contact | =0 |
| E-CQ2-5 | Delegate→Contact 교차 중 비-ANCHORS 타입 | =0 |

> **E-CQ2-5 근거 — doctrine ↔ enforcement 짝(§0.5).** "E→D 경계를 건너는 엣지는 `ANCHORS`
> 단일"(§3.2·§3.3)을 로더는 E→D 전체 교차 관계 타입을 명시적 예외 검사로 확인합니다. 이 CQ는 그중 Delegate→Contact 범위를 검사합니다. 로더를 거치지
> 않는 경로(수기 Cypher·미래 파이프라인·부분 재적재)로 프로퍼티 없는 FK가 다시 생기면
> 적재 시 검사는 그 변경 시점에 실행되지 않습니다 → **동결 CQ 게이트에서 Delegate→Contact 범위를 검사해** 재적재마다
> 재검증한다. 리터럴 타입명(`SAME_AS_CONTACT`)이 아니라 **`type(r) <> 'ANCHORS'`** 로 판정 →
> 흡수했던 그 한 이름뿐 아니라 `owl:sameAs` 등 *임의* 비-ANCHORS 교차 엣지를 포괄(teaching-to-the-test
> 회피, §0.5). Delegate→Contact 교차는 정의상 ANCHORS만 정당하므로(둘은 E·D 각각) 위반은 곧 0.

### E-CQ3 easy 앵커 (6) — 출처 링킹 과업 easy subset + 앵커 관리객체 규율
앵커 형성, 6필드 완비, source_tier never official, easy relevance=1.0, D 조인 무결성, 상태 enum.

| id | 불변식 | 목표 |
|---|---|---|
| E-CQ3-1 | active easy 앵커 형성 | >0 |
| E-CQ3-2 | 6필드 중 결측 앵커 | =0 |
| E-CQ3-3 | source_tier='official' 앵커 | =0 |
| E-CQ3-4 | active 앵커 relevance ≠1.0 | =0 |
| E-CQ3-5 | 앵커 타깃이 E/미라벨(비-D) | =0 |
| E-CQ3-6 | state가 5-enum 밖 | =0 |

---

## §5. magic-number 배제 (§0.1)

임의 임계값 없음. 각 목표의 성격:
- **입력 계약 실측:** 12,387(threads)·204,236(messages_out) = E-0 정규화 무결성 게이트
  5/5 PASS 산출 manifest의 실측치. 임의 수가 아니라 **적재해야 할 입력의 카운트**.
- **불변식(=0 / >0):** 카디널리티·무결성·enum 위반은 정의상 0, 앵커 형성은 정의상 >0.
  데이터 분포에서 도출한 임계값이 아니므로 magic-number 아님.
- **easy relevance = 1.0:** 명시 인용 정확 일치의 정의값(hard의 semantic score와 대비). θ
  임계값 아님(θ는 상태 전이용 = op2/op3 = E-4, E-2(VDB) 이후 deferred, 하드코딩 금지).

---

## §6. deferred CQ (E-2 이후 별도 동결)

지금 게이트하지 **않는다**(미구현 의존성에 게이트 걸림 방지·회귀 마스킹 방지):
- **hard/semantic 앵커** — email→Section/Agreement/Resolution 암묵 링크, state=candidate,
  relevance<1.0. Qdrant `ran1_email_chunks` 의미검색 필요.
- **심의 특성화 과업** — contention/dissent/coalition/interpretation-contestation.
  본문·의미 특성 필요.
- **결과 발견 과업** — F→O 규칙. 심의 특성화 선행.
- **앵커 상태 전이(op2/op3, θ) = E-4** — health-metric·θ 임계값. 데이터-도출 필수(하드코딩 금지),
  op4 query-time injection(**E-5**)과 함께 이후 단계.

각 항목은 E-2(VDB) 착수 시 동일 원칙(measured·invariant·self-judging)으로 설계·동결.

---

## §7. 게이트 운영

- **KG-stage 완료 = 18/18 PASS**(§3.5 완료 게이트). FAIL 합리화·결과 없는 PASS 금지(§2.1).
- 실행 = 로더 적재 후 각 CQ Cypher를 RAN1 7687에 실행하고 `pass` 컬럼이 모두 true인지 확인합니다. 결과와 대상 범위·실행 시점을 해당 실행의 CQ 기록에 남깁니다.
- KG↔입력 카운트 대조(E-CQ1-1/2)로 적재 완전성, E-CQ3-5로 D 조인 무결성 회귀 감지.
