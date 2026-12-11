# SPECTRA Email Layer 구축 플랜 (RAN1 우선 → RAN2~5)

> **기록 시점**: 아래 완료·CQ·측정 수치는 최초 구축과 당시 재검증 이력입니다. 현재 보관된 E-6 후속 S4 결과와 최초 F 표본의 차이는 각 WG의 E-6 README에서 구분합니다: RAN1 (현 배포 범위 밖 문서: `docs/tsg/RAN/email/RAN1/phase-6/README.md`) · RAN2 (현 배포 범위 밖 문서: `docs/tsg/RAN/email/RAN2/phase-6/README.md`) · RAN3 (현 배포 범위 밖 문서: `docs/tsg/RAN/email/RAN3/phase-6/README.md`) · RAN4 (현 배포 범위 밖 문서: `docs/tsg/RAN/email/RAN4/phase-6/README.md`) · RAN5 (현 배포 범위 밖 문서: `docs/tsg/RAN/email/RAN5/phase-6/README.md`). 이후 검사 상태는 해당 정본을 따르며, 이 요약의 최초 CQ 수치를 현재 검사 결과로 사용하지 않습니다.

> 본 문서는 *무엇을 어떤 순서·구조로* 구축할지에 대한 플랜이며, 구현·스키마 확정은 각 E-단계에서 실측 근거로 진행한다. E층 단계 체계(E-0~E-7)의 정의·근거는 §4가 SoT.

---

## §0. 한 줄 정의

SPECTRA의 **비정형(unstructured) 심의 layer** — 3GPP 이메일 심의 코퍼스 **E**를
온톨로지·KG·VDB로 구축하고, 기존 형식 결정 layer **D**(TS/TR/CR/TDoc)에 **anchor**로
연결하여, "*무엇이* 결정되었나(D)"에 "*왜 / 어떻게* 결정되었나(E)"를 보탠다.


## 최초 구축 검증 요약

E-0~E-7의 실행 산출물은 RAN1~5의 `measured_results` 문서에 보존되어 있다(`{RAN1..RAN5}/phase-3~7/step*_measured_results.md`). 아래 결과는 최초 구축·당시 재검증 기록이며 후속 검사와 구분한다.

| 기능 | 당시 검증 기록 |
|---|---|
| E-4 앵커 건강도 | 10/10 PASS |
| E-5 맥락 추가 | RAN1 7/7 PASS |
| E-6 심의 특성 분석 | 6축. RAN1/2/3/5 FAIL 0, RAN4 CQ-6-5 FAIL |
| E-7 결과 발견 | WG별 증분 판별력(lift)을 별도로 측정. CQ-7 Tier-A 6/6 PASS |

TSG_RAN plenary E-layer는 구축 대상에서 제외한다(EP-1 RP-WID 미수집, AGENTS.md §0.4의 영구 결정).

---

## §1. 위치·정합 원칙 (시스템 위상)

이메일 계층은 기존 SPECTRA 문서 온톨로지와 같은 수준에 놓이는 독립 계층입니다. 운영과 검증은 각 계층의 계약을 따릅니다.

**설계 범위는 앵커 운영 동작 네 가지와 심의 분석 과제 세 가지를 합한 것입니다.** 같은 시스템을 두 관점으로 나눈 것으로,
앵커로 이메일과 문서 엔티티를 연결하는 동작은 논의 근거를 규격 조항까지 추적하는 과제와 겹칩니다. 앵커 운영에는
**질의 시점 맥락 주입(op4)**과 이메일·문서 계층의 분리, 지속 점검, 맥락 주입을 잇는 운영 흐름도 포함됩니다.
반면 **결과 발견**은 심의 특징 F와 생애주기 결과 O의 관계를 찾는 별도 분석 과제입니다. §4의 E-4(op2·op3),
E-5(op4), E-7(결과 발견)은 이 두 관점을 모두 반영합니다. 자세한 기준은 [README의 설계 근거](README.md)와
[이메일 온톨로지 설계 계약 §0.D](RAN1/phase-1/design-spec/email_ontology_specs%28Email_thread%29.md)을 참고하세요.

| 축 | 원칙 | 위치 |
|---|---|---|
| **온톨로지(TBox)** | D 동결 + **별도 `email-ontology.ttl` 신설**(Ontology 101 Step 2 = 참조·재사용이지 D 편집 아님) | `ontology/schema/email-ontology.ttl` + `ontology/schema/email-ontology-shapes.ttl` (D `tdoc-ontology.ttl` 미변경) |
| **KG(ABox)** | E 인스턴스를 기존 5 RAN Neo4j에 가산 | Neo4j RAN1~5 (7687~7691) |
| **VDB** | thread/message/discussion 청크를 가산 | Qdrant(6333), WG-prefix 컬렉션 |
| **docs** | 계획·step 문서만 | `docs/tsg/RAN/email/RAN{N}/phase-*/` |
| **원본 메일 자료** | `data/`의 메일 단위별 원본·처리 결과 보관 | raw → `data/corpus/tsg/RAN/email/{단위}/source/`, processed → `data/corpus/tsg/RAN/email/{단위}/derived/ (messages/ · threads/ 직하)`; 단위 = RAN1~5 + TSG_RAN |

- **자료 배치 방식**: 원본 mailbox는 `{단위}/source/`, 정리한 threads/messages는
  `{단위}/derived/`, 정규화 레코드는 단위 루트에 보관한다. 수집 문서는
  `docs/tsg/RAN/email/collection/`에서 관리한다.
- **단위 = WG RAN1~5 + TSG_RAN**: WG 레벨(`tsg_ran/RAN{N}`)과 plenary 레벨(`plenary/TSG_RAN`)을
  모두 포함한다. TSG_RAN은 `data/`의 **TR 타입에 이미 존재하는 6번째 단위**(`TR/TSG_RAN`)와 평행하게
  `email/TSG_RAN` 단위로 둔다. ※ 이 plenary 심의 이메일은 **RP-WID 문서가 아니다**(§0.4의 EP-1
  미수집 대상은 RP-WID이며, plenary 심의 이메일과 별개) — anchor/적재 시 RP-WID 수집과 연결 금지.
- **WG별 입력·판정 유지**: 입력 형식과 판정 조건은 각 WG 진입점에서 정의합니다.
  입력·출력 계약이 같은 처리는 공통 모듈에서 재사용하고, 변경 뒤에는 각 WG의 정상 입력과 반례를 검증합니다.
- **anchor = 두 layer를 잇는 관리 객체**(entity_URI string 브리지): E 구조 클래스는 **별도
  `email-ontology.ttl`**에 두고 D `tdoc-ontology.ttl`은 손대지 않는다 — 스키마 독립성(step1 §0.C).
  물리적으로는 같은 Neo4j(7687)에 ABox가 공존하나, 논리적으로 두 TBox는 분리다.

---

## §2. 왜 별도 layer인가 — 비정형 vs 형식

| | **D층 (기존)** | **E층 (본 layer)** |
|---|---|---|
| 데이터 | 구조화 문서 (TS/TR/CR/TDoc) | **비정형** 이메일 심의 텍스트 |
| 답하는 질문 | *무엇이* 결정 (outcome) | *왜 / 어떻게* (deliberation) |
| 구조 | 절·표·필드 고정 스키마 | 자유 산문 + 인용·스레드 구조 |
| 그라운딩 | 절 번호·V-number | 메시지·스레드·discussion 코드 |

- E는 비정형이므로 **구조 복원(스레드·인용·discussion 경계)** 자체가 작업의 일부다.
- D와 E의 연결고리 = **anchor** (message-level FK + discussion-level semantic).

---

## §3. Ontology 101 7-step 적용 계획 (RAN1 기준)

원본 SPECTRA 온톨로지([docs/tsg/RAN/formal/RAN1/phase-1/step1_ontology.md](../formal/RAN1/phase-1/step1_ontology.md))와
동일하게 Ontology 101 7단계를 따른다. 아래는 *계획*이며, Step 1·3·4·5는 RAN1 E-1에서
코퍼스 실측으로 확정한다.

| Step | 내용 | 본 layer 적용(계획) |
|---|---|---|
| 1. 도메인·범위 + CQ | 무엇에 답할 온톨로지인가 | CQ 범위 = **앵커 운영 4동작 ∪ 심의 마이닝 3과업**(교집합 아님 §1): easy/hard 앵커(op1·출처 링킹 과업) + 심의 특징(심의 특성화 과업) + F→O 발견(결과 발견 과업) + 상태 전이·질의 시점 주입(op2~op4) — 실제 CQ 열거 = E-1 산출 |
| 2. 재사용 | 기존 온톨로지 **참조·재사용** | D IRI를 앵커 `entity_URI`로 **참조**(D 편집 X) + 외부 어휘(foaf/dcterms)를 신규 `email-ontology.ttl`이 import → D `tdoc-ontology.ttl` **동결**, 별도 `email-ontology.ttl` **신설** |
| 3. 용어 enumerate | 중요 용어 수집 | thread/message/quote/discussion-code/sender/date 등 — 코퍼스 실측 |
| 4. 클래스·계층 | 클래스 정의 | **후보(잠정)**: `EmailThread` · `EmailMessage` · `Delegate`(+`EmailDiscussion` 보류) — 별도 `email-ontology.ttl`에, E-1에서 데이터로 확정 |
| 5. 속성 | 관계·데이터 속성 | message↔thread, quote/reply 구조, **anchor 관계**(E→D) — E-1 확정 |
| 6. 제약 | cardinality/enum | reflector masking·결측 현황 반영하여 E-1 확정 |
| 7. 인스턴스 | ABox 생성 | E-1 KG 적재 = 인스턴스 생성 단계 |

> 클래스/속성 후보는 **잠정**이다. 실제 확정은 코퍼스 실측(E-0/1) 근거로만 한다 —
> 사전지식으로 스키마를 미리 확정하지 않는다.

---

## §4. E층 자체 단계 구조 (E-0~E-7) — canonical Phase 강제 매핑 폐기

D층 canonical Phase-0~11(§5.5) 중 **10개는 D 문서타입 이름 그 자체**(Resolution/TS/CR/TR/TDoc)라
E층에 대응 개념이 없고, 반대로 **E층의 존재 이유인 앵커 운영 op1~op4·심의 특성화·결과 발견 과업은 canonical Phase에
대응 칸이 하나도 없다**. D와 E의 **완전 분리**(증축 아님)가 앵커 운영 축의 핵심이므로, E층을 정본
phase 번호에 억지로 대응시키지 않고 **자기 도메인 단계(E-0~E-7)** 를 둔다. canonical에서 재사용하는 것은
phase *번호/이름*이 아니라 **프로세스 규율**(완료 게이트 100% PASS · 측정 근거 · self-judging CQ ·
RAN별 독립)뿐이다. 8단계는 **공통 ingest(수집·KG·VDB) + 앵커 운영 4동작 + 심의 마이닝 3과업**에서 도출했다
(§1 앵커 운영 ∪ 심의 마이닝 합집합).

| E 단계 | 내용 | 근거 | 상태 |
|---|---|---|---|
| **E-0** 수집·정규화 | Download→Extract→Cleanup→Transformation Step (`source→derived→단위 루트` 배치; 각 단계 내부는 Step→Stage 위계) | 공통 ingest | RAN1 전 Step 완료 ✅ (정규화 무결성 게이트 5/5 PASS) · RAN2~5 실행됨(measured_results 존재, 직접측정) · TSG_RAN 미구축(§0.4) |
| **E-1** KG | 별도 `email-ontology.ttl` 신설(Ontology 101 7-step, D 동결) + Neo4j ABox(E 인스턴스) + **easy 앵커**(본문 불요 = KG-stage) | 공통 + op1(easy)/출처 링킹 과업(easy) | 실행됨 (5 WG measured_results 존재, 직접측정) · TSG_RAN 미구축 |
| **E-2** VDB | thread/message 본문 청킹·임베딩 → Qdrant 가산 (hard 링크·심의 특성화의 본문 전제) | 공통 ingest | 실행됨 (email 청크 Qdrant `ran{N}_email_chunks`, 직접측정) · TSG_RAN 미구축 |
| **E-3** hard 앵커 링킹 | 암묵·cross-thread 링크 L⊆E×D (state=candidate, relevance<1.0), 의미검색 선행 | op1 hard / 출처 링킹 과업 implicit | 실행됨 (θ 측정분포 도출, recall gap 실측 4,211 vs anchored 313) |
| **E-4** 앵커 건강도·상태 전이 | 건강도 지표(CCR/TDS/SCI/SI) 산출 + 상태머신 전이(θ=데이터-도출, 하드코딩 금지) — FK→앵커 승격 완성 | op2·op3 | ✅ CQ 10/10 PASS (SI=0.896852·active+stale=9,234, RAN1 직접측정) |
| **E-5** 질의 시점 맥락 주입 | 앵커 경유 E 심의 맥락을 D 답변 합성에 주입(retrieve.py + Claude-direct) — **앵커 운영 headline**, 닫힌 루프 세 번째 축 | op4 (심의 마이닝 축 밖) | ✅ CQ 7/7 PASS (θ_approve 실측·EX1/EX2 e2e 검증, RAN1) |
| **E-6** 심의 특성화 | E 심의 특징 F(대립·이견·연합·해석 다툼, Claude-direct grounded) — **O⊥F 유지**(outcome는 E-측에 두지 않음) | 심의 특성화 과업 | ✅ 실행 5 WG (축=6; RAN1/2/3/5 FAIL 0·RAN4만 CQ-6-5 정직 FAIL, 직접측정) |
| **E-7** 발견 | 규칙 R: F→O(심의 특징 → 생애주기 결과) | 결과 발견 과업 (앵커 운영 대응 없음) | ✅ 실행 5 WG (증분 판별력 lift per-WG 상이·CQ-7 Tier-A 6/6 PASS, 직접측정) |

- **번호 = 의존 순서지 canonical과의 강제 평행 아님**: E-3은 E-2, E-7은 E-6 선행. easy 앵커는 별도 단계가 아니라 **E-1에 포함**(KG-stage, 본문 불요).
- **증분 운영은 별도 단계 아님**: 매일 도는 ETSI 수집 cron = **E-0 재실행 운영모드**(canonical Phase-10/11의 "증분" 개념을 직교로 흡수).
- 각 단계는 **완료 게이트**(E-0=정규화 무결성 / E-1+=CQ 100% PASS 등, §5) 통과 후 다음으로.
- raw-ingest layer ⊥ derived-feature(F) layer: F는 provenance-stamp + citation, 날조 0.
- **docs 디렉토리**: 현재 `docs/tsg/RAN/email/RAN{1..5}/phase-{0..7}/`가 WG별 E-0~E-7 문서의 물리 위치다. 단계의 의미와 의존 순서는 본 §4를 따른다.

---

## §5. RAN1 우선 + 검증 게이트 + 확장

1. **RAN1 단독 구축 완료**: 수집(E-0)부터 anchor 연결까지 RAN1만 먼저 완성(E-단계 구조는 §4).
2. **검증 게이트**(원본 §3.5 준용): 각 E-단계 완료 게이트(E-0=정규화 무결성 / E-1+=CQ) 100% PASS·KG↔VDB 대칭·anchor 정합 확인.
   FAIL 합리화·결과파일 없는 PASS 금지.
3. **WG별 조건 확인**: RAN2~5를 확장할 때는 메시지량·discussion 코드 빈도·앵커 판정 조건을 먼저 확인합니다.
   계약이 같은 처리는 공통 모듈을 사용하고, WG마다 다른 입력 해석과 판정 조건은 해당 진입점에 유지합니다.
4. **확장**: RAN1 검증 완료 후에만 RAN2 → … → RAN5.

---

## §6. 착수 당시 로드맵 (기록)

> 아래 순서는 E-1 착수 시점의 계획이다. 실행 상태는 맨 위 상태 줄과 각 WG 의 `step*_measured_results.md` 가 정본이다.

E-0(정규화 무결성 게이트 5/5 PASS) · E-1 게이트 ①③(별도 `email-ontology.ttl`+SHACL
신설, KG-stage CQ 17건 동결) 완료. 이후(괄호 = §4 E-단계):

1. **Neo4j ABox 로더**(E-1 마무리) — EmailThread 12,387 + EmailMessage 204,236 + Delegate +
   E-내부 엣지 + **easy 앵커**(state=active, relevance=1.0, source_tier=semi-official). MATCH(비-CREATE)
   로 D 노드 조인, UNWIND/MERGE idempotent, 앵커 6필드·enum·never-official 빌드타임 assert. 게이트 = CQ 17/17 PASS.
2. **(read-only) hard-case 신호 밀도 예비조사** — (불)안정을 설명하는 심의가 **hard 링크로만** 닿는
   비율을 실측해, hard 앵커(E-3)·앵커 대수(E-4 op2/op3)·결과 발견 과업(E-7)가 실제로 load-bearing 인지 **필요성 사전 검토(de-risk)**.
   코드·데이터 변경 0(순수 측정). 근거·방법 = [email_ontology_specs(Email_thread).md](RAN1/phase-1/design-spec/email_ontology_specs%28Email_thread%29.md).
3. **hard 앵커 링킹**(E-3; op1 hard subset / 출처 링킹 과업 implicit) — email→Section/Agreement/Resolution
   암묵 링크, state=candidate, relevance<1.0. Qdrant `ran1_email_chunks` 의미검색 선행(E-2 VDB 후).
4. **op2·op3(E-4) + op4(E-5) = 앵커 운영 닫힌 루프** — 건강도 지표(CCR/TDS/SCI/SI) + 상태머신 전이(θ=데이터-도출,
   하드코딩 금지) + 질의 시점 맥락 주입. **가장 이른 실증 = θ-무관 구조적 전이**(temporal_validity 만료,
   D측 release supersession 구동 = anchor_health_spec §1·§2 의 첫 분기, email_ontology_specs §7.2-4-ii) → 앵커≠외래키 조기 실증.
5. **E-2 VDB + deferred CQ 동결** — thread/message 청킹 → Qdrant 가산 후 hard/semantic·심의 특성화·결과 발견 CQ를
   동일 원칙(measured·invariant·self-judging)으로 별도 동결(회귀 마스킹 방지, step1_cq §6).

> 본 플랜의 클래스·속성·E-단계 경계·CQ는 모두 **실측 확정 대상**이다.
> 계획서의 후보를 구현에 그대로 적용하지 않는다.
