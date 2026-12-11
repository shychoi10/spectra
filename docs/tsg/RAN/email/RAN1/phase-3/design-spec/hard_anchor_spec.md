# E-3 (hard 앵커) — S1 Spec 계약 (RAN1)

> **역할:** 이 문서는 hard 앵커의 입력과 생성·검증 조건을 정의합니다. 신규 문서 계층 임베딩, θ 산출, relevance 합성, 앵커 필드, LLM 호출 범위와 CQ를 규정하며 구현은 해당 절을 참조합니다.
>
> **설계 근거 = 앵커 운영 4동작 ∪ 심의 마이닝 3과업**(합집합). E-3 = op1-hard / 출처 링킹 과업 implicit citation
> (비정형 심의 → 정형 결정으로의 암묵 링크 복원). SoT 앵커 계약 =
> [phase-1/design-spec/email_ontology_specs(Email_thread).md](../../phase-1/design-spec/email_ontology_specs%28Email_thread%29.md)
> §5.2 · §6.1 · §7.2.
>
> **D 동결 불변식:** 본 계약은 `ontology/schema/tdoc-ontology.ttl`(D 코어)을 **변경하지 않는다**. 신규
> 컬렉션은 D 노드의 *기존 content*를 임베딩할 뿐 D 스키마/TTL을 증축하지 않으며, E 온톨로지는
> `ontology/schema/email-ontology.ttl`로 분리 관리(코어 `owl:imports` 금지). 사용자 결정 "직접 임베딩"은
> 이 content 임베딩을 명시 승인한 것이지 D-freeze 위반이 아니다.

현재 실행은 §2.7의 입력 데이터 변경 시 정합성 유지 규약을 따릅니다. 초기 모집단·분포·point·청크 길이 수치는 해당 구축 당시의 기록이며, 로컬 인코더로 옮긴 뒤의 실행 값은 현행 실행 기록에서 확인합니다.

---

<a id="0-이-spec이-확정하는-것-s0-갈림--결정"></a>

## §0. 이 Spec이 확정하는 것 (S0 설계 대안 → 결정)

S0 §3에서 확인한 핵심 설계 대안 = email→Agreement/Resolution 앵커 아키텍처:
- **(a) 직접 임베딩** — Agreement/Resolution content를 신규 D-side Qdrant 컬렉션으로 임베딩 →
  email-chunk 벡터와 **직접** cosine(hard-case 충실도).
- (b) 전이 도달 — email→Tdoc 앵커 + D-내부 `REFERENCES` 역 전이(신규 임베딩 0).

**결정 = (a) 직접 임베딩**. 근거: 출처 링킹 과업 hard-case의 표적이 바로 비정형 심의 →
*합의/처리 결과*(WHY/HOW)로의 암묵 링크이며, 전이 경로(b)는 email→Tdoc→REFERENCES→Resolution의
2-hop으로 **직접 의미근접성이 소실**(Tdoc가 여러 Resolution에 REFERENCES되면 어느 Resolution이
이 email의 표적인지 판별 불가). 직접 임베딩은 email-chunk↔Resolution-chunk 단일 cosine으로
표적 Resolution을 직접 랭크합니다.

이 결정으로 E-3이 확정하는 계약:
1. 신규 D-side 임베딩 컬렉션 `ran1_resolution_chunks`(§2).
2. hard 앵커 채널 3종 + 메타데이터 앵커 3종(meeting·agenda·cr)의 우선순위·게이트(§1).
3. θ(candidate 편입 하한)를 **측정 분포에서 도출**하는 방법(§3, 하드코딩 금지 §0.1).
4. 약지도 relevance 합성 — semantic 단독 금지, 결정론적 다신호(§4).
5. 앵커 관리객체 6필드 + state=candidate + source_tier never-official(§5).
6. LLM 정책 경계 — 임베딩은 로컬 인코더 전용, 판정/promotion은 E-3 범위 밖(§6).

---

## §1. 채널·타깃 우선순위 (S0 measured)

E-3은 easy 앵커(explicit exact-match, state=active/1.0; E-1·E-2로 이미 닫힘)의 **여집합**을 겨냥한다:
앵커 0 스레드 7,510 + 전 스레드 fine-grained 부재. 채널은 S0 신호밀도 실측으로 우선순위가 갈린다.

| 채널 | 타깃 컬렉션 | S0 best-hit 분포 | 우선순위 | 방식 |
|---|---|---|---|---|
| email→**Tdoc** | ran1_tdoc_chunks (889,534 pt) | median 0.678 / p90 0.816 | **PRIMARY** | 의미검색 |
| email→**Resolution** | `ran1_resolution_chunks` (신규, §2) | median 0.608 (S4 실측, s4_theta_derivation.json `signal.resolution.hist.stats.median`) | **CORE** | 의미검색 |
| email→**Section** | ran1_ts_sections (2,070 pt · (spec,절) 825/996쌍 = 82.8%) | median 0.485 / p90 0.587 | SECONDARY | 의미검색 + θ + stoplist |
| email→**Meeting** | (Neo4j 60 노드) | — | 보조 | 결정론적 메타(bracketId 회의태그) |
| email→**AgendaItem** | (Neo4j 6,439 노드) | — | 보조 | 결정론적 메타(agenda 태그) |
| email→**CR** | (Neo4j 10,715 노드) | — | 보조 | 결정론적 인용면 매칭(bracketId tdoc# = CR.tdocNumber) |

- **Tdoc = PRIMARY**: 고신호·대형 코퍼스. 두 역할 동시 — bracketIds의 tdoc# 검색(validation) +
  인용되지 않은 인접 TDoc 검색(discovery = 출처 링킹 과업 목적).
- **Resolution = CORE**: hard-case 핵심(WHY/HOW). 신규 임베딩(§2)으로 직접 의미앵커.
- **Section = SECONDARY**: 저신호(median 0.485). 커버리지 갭(S5 실측) = Section 노드 3,942개는
  (spec, sectionNumber) 기준 996 distinct 쌍으로 접히고 임베딩된 쌍은 825/996 = 82.8% →
  미임베딩 171쌍은 **의미앵커 불가(known limitation)**, 이를 "앵커 0"으로
  단정 금지(§8 게이트·§0.6 no-ungrounded-absence). generic attractor("Abbreviations"/"Rate matching"
  ~0.42) 열화 → θ + noise-section stoplist 필수(§3).
- **Meeting/AgendaItem = 보조 결정론 채널**: content-rich가 아니므로 임베딩 대상 아님. email
  metadata(bracketId 회의태그 `[RAN1#90bis]`, agenda item 태그)의 **결정론적** 매칭으로 후보 생성.
- **CR = 보조 결정론 채널(인용면)**: email 청크 payload `bracketIds`의 TDoc 번호 표기
  (`R[1-5]-\d{6,7}`, 대문자 정규화)을 CR.tdocNumber와 정확 매칭. FK 적격성 실측 = distinct
  10,715/10,715 · 모호 0 · null 0 · prefix 전건 R1-(EP-1 정합). 동기 = E-6 S0 recall 실측(email
  인용 distinct CR 4,211 ≫ anchored 313) — 인용 신호가 실재하는데 채널이 없어 버려지던 것을 복원.
  용도 = E-6 (thread, CR) 조인의 **엣지 존재**(relevance 랭킹 아님, §4.2). 출처 =
  `logs/tsg/RAN/email/RAN1/phase-3/verification/cr_channel_s1_probe{,_addendum}.json`.

---

## §2. 신규 D-side 임베딩 컬렉션 `ran1_resolution_chunks` (계약)

### §2.1 모집단 (라이브 실측 — S0 §3 정정 반영)

- **distinct 임베딩 모집단 = 24,710 Resolution 노드**(상위집합 하나). Neo4j에서
  **Agreement ⊂ Resolution**(dual-label): 모든 Agreement 노드는 Resolution 라벨도 보유.
  분해: `AGR-` 21,058(Agreement 동시보유 전부) · `CON-` 2,703(Conclusion) · `WA-` 949(Working
  Assumption). Agreement-only = 0 · dual = 21,058.
- 두 라벨을 **별개 컬렉션으로 임베딩 금지**(공유 21,058 이중 임베딩). 단일 컬렉션 + Agreement 여부는
  payload 플래그(`isAgreement`)로 구분(§2.4).
- content 총량 = 14,256,210자 · avg 576.9 · max 29,178 · >8,000자 36 · >12,000자 14 · >30,000자 0.

### §2.2 안정 FK / 식별자 (재적재 재현)

- **anchor entity_URI FK = `resolutionId`**(distinct 24,710, non-null, content-derived, 재적재 재현).
  Agreement엔 `agreementId`/`id` 속성 없음 → Neo4j-internal elementId는 재적재 불안정하므로
  **영속 FK로 사용 금지**. 모든 앵커의 Resolution 지목은 resolutionId로 한다.
- `chunkId = resolutionId + "#" + str(i)`(i = 0-기반 청크 순번). 단일청크 노드는 `#0`.
- `point_id = int(md5(chunkId).hexdigest()[:16], 16)`(D 공통 규약, E-2와 동일 함수).

### §2.3 청킹·모델·파라미터 (기준 B 재사용 — 신규 chunker 금지)

D-side 임베딩은 E-2/D와 **정확히 같은 파라미터**를 재사용한다(신규 청커·모델 도입 금지):
- 청커 = `scripts/common/common/chunker.py`의 `split_giant_section_v2(target=2000,
  overlap=100, hard_max=7500)` + `count_tokens`(임베딩 인코더 `BAAI/bge-m3` 의 토크나이저). 대부분 노드(avg 577자 ≈ 152토큰)는
  단일청크입니다. S5의 다청크 1건·최대 tokenLen 7,016은 초기 원격 공간에서 측정한 기록입니다. 현행 로컬 청크 수와 길이는 §2.7의 projection에서 다시 계산합니다(분할 기준은 자수가 아니라 인코더 토큰 수).
- 모델 = `BAAI/bge-m3`(1024-dim, Cosine). 임베딩 = 이 호스트 GPU 의 로컬 인코더(§2.3).
- BATCH = 64(로컬 인코더, GPU 미세배치 4). 로컬 임베딩이라 토큰당 비용이 없다(`est_cost_usd` 0.0).

<a id="24-payload-스키마-앵커cq가-소비"></a>
### §2.4 payload 스키마 (앵커 생성·CQ 검증에 사용)

| 필드 | 값/출처 | 용도 |
|---|---|---|
| `resolutionId` | Neo4j resolutionId | anchor entity_URI FK · KEYWORD index |
| `chunkId` | `resolutionId#i` | 청크 식별 |
| `isAgreement` | AGR- prefix(dual-label) 여부 | Agreement/Conclusion/WA 구분 · BOOL index(bool 필드 — 구현에서 KEYWORD 대신 실제 채택) |
| `resolutionType` | AGR / CON / WA / DOC | 분해 필터. 현행 DOC는 `resolutionScope=document_disposition`인 원본 기록에 사용 |
| `text` | Resolution.content 청크 | 임베딩 원문 · 검증 spot-check |
| `charLen` / `tokenLen` | 청크 길이 | 다청크·품질 감사 |
| `resolutionScope` | 원본 Resolution의 범위 값 | 현행 document_disposition 등 원본의 범위 값 보존 |

### §2.5 비용·point 추정 (S3 `--estimate`로 확정)

- 토큰 = 공유 `count_tokens` 표본 실측 0.2640 tok/char → 전체 추정 3,763,234토큰.
- 임베딩 비용: 로컬 인코더라 0. **$0.0753** 은 이관 전 원격 임베딩(@ $0.02/1M) 때의 추정이다.
- point 수 실측(S5) = **24,713** = 24,710 + 다청크 overflow 3(다청크 1건,
  resolution_embed_run.log) — 사전 추정 구간(24,710~24,830) 안. 추정 근거였던 ">8,000자 =
  다청크" 가정은 실측과 다름(분할 기준 = hard_max 7,500토큰, §2.3).

### §2.6 idempotency

- 재실행 안전: point_id = md5(chunkId) 결정론 → 동일 입력 동일 point(upsert 덮어씀, 중복 0).
- 현행 content 변경·제거 시 §2.7의 전체 generation 정합화로 기존 벡터 재사용과 신규 계산·잔여 point 정리를 함께 검증합니다.


<a id="27-현행-원천-generation-정합화"></a>
### §2.7 현행 입력 데이터 변경 시 정합성 유지

5WG의 `qdrant/01_load_resolution_chunks.py`는 공통
`scripts/common/common/resolution_vectors.py`를 실행한다. `--estimate`는 현행 KG의
전체 예상 projection을 산출하고, 적재 실행은 다음 계약을 적용한다.

1. Resolution ID·본문·Agreement 구분과 컬렉션의 선언된 벡터 공간을 검증한다.
2. 변경·제거할 point의 payload와 vector 전체를 먼저 압축 저널에 보존한다.
3. 바이트가 같은 본문의 기존 벡터를 재사용하며 새 본문은 고정된 로컬 인코더로 계산한다.
4. 예상 point 전부의 식별자·본문·길이를 검증하고 같은 KG generation임을 확인한 뒤 잔여 point를 정리한다.
5. 최종 전체 집합과 본문을 다시 대조하고 재실행의 변경 예정 건수가 0인지 기록한다.

실행 기록은 `logs/common/RAN1/verification/ontology-system-review/resolution-vectors/`에
입력 데이터 SHA, 이전 상태 백업 SHA, 전체 대조 결과를 함께 저장한다. §2.1과 §2.5의
수치는 해당 보관 실행의 측정값이며, 현행 모집단은 실행 기록으로 확인한다.
원본 본문이 갱신된 후 공통 실행기에 `--anchors-only --apply`를 주면 전체 이메일
청크를 현행 Resolution 벡터에 다시 질의한다. E-3의 top-k·동점 해소 규칙과 기존에
측정한 Resolution 절단 정책을 적용하여 후보 연결과 점수를 WG별 트랜잭션으로 교체한다.
이전 연결 전체와 입력 payload·vector 해시는 교체 전에 보관하며, 해당 실행은 다른
채널의 연결을 수정하지 않는다. 절단 정책은 검색 운용 조건이고 정답 정확도 측정과 구별한다.
회귀 검증은 `scripts/common/ontology/test_resolution_vectors.py`가 담당한다.

---

## §3. θ 도출 방법 (candidate 편입 하한 — 측정 분포 도출, 하드코딩 금지)

θ = 채널별 **candidate 편입 하한**(best-hit cosine이 θ 미만이면 후보로도 등록하지 않음 = 잡음 절단).
θ는 임의 상수가 아니라 **측정된 분포에서 도출**하며(§0.1), 본 절은 *방법*만 고정하고 *값*은 S4에서
산출·S5에서 기록한다.

**도출 절차(재현 가능):**
1. S4 candidate 생성 전수 pass에서 채널별(Tdoc/Resolution/Section) best-hit score 히스토그램 수집.
2. **음성 대조(negative control)**: 각 채널에서 email chunk를 *주제 불일치* 타깃(예: 회의·주제
   셔플)과 검색해 **잡음 바닥 분포**를 추정. Section의 generic attractor("Abbreviations"/"Rate
   matching" ~0.42)는 이 잡음 바닥의 실증 표본.
3. **θ_채널 = 잡음 바닥 분포의 상위 분위(p95)** 로 설정하는
   검색 절단 경계입니다. 이 분위수는 측정한 대조군의 꼬리 비율을 나타내며, 통과 후보의 정확도나 순수 잡음일 사후확률을 보장하는 값은 아닙니다. 신호 분포가 이봉형(bimodal)이면 두 봉 사이 골(valley)과 비교해 **더 높은 쪽** 채택.
4. 값은 채널별로 다르다(S0 실측이 이미 시사: Tdoc median 0.678 ≫ Section median 0.485). θ_Tdoc,
   θ_Resolution, θ_Section 각각 도출.

**Section noise-section stoplist**: θ 절단 후에도 generic attractor가 통과하면 후보 오염 →
Section 타깃 중 **저정보 절**(제목이 "Abbreviations"/"Definitions"/"References"/"Rate matching"
류 generic)을 stoplist로 제외. stoplist는 measured attractor(S4에서 high-frequency false-hit
Section을 집계)로 구성 — 사전 하드코딩 목록 금지, S4 집계 후 확정·S5 기록.

**커버리지 정직 표기**(S5 실측): Section 채널은 (spec, sectionNumber) 쌍 기준 825/996(82.8%)만
앵커 가능. 미임베딩 171쌍은 후보 산출 불가 = known limitation으로 명시
(step3_measured_results.md §6), "앵커 0"으로 단정 금지.

---

## §4. 약지도 relevance 합성 (결정론적 다신호 — semantic 단독 금지)

**측정 근거(S0 §4)**: bracketId에 tdoc#가 있는 chunk 99건 중 semantic top-5가 그 tdoc#를 찾은
것은 16.2%뿐 — semantic top-hit는 자주 *다른*(topically-adjacent, 흔히 summary/report) tdoc.
이 실측 잡음이 두 가지를 강제한다: (i) hard seed는 promotion 대상 **candidate**(active 아님),
(ii) semantic score **단독** 앵커 금지 → 결정론적 corroboration 신호를 **함께 저장**.

**E-3 candidate의 relevance_score 정의:**
- `relevance_score = semantic best-hit cosine`(θ_채널 이상만 등록, [0,1]). 이것이 candidate의 1차
  신뢰 프록시이며 **1.0 미만**(easy=1.0의 여집합, §5).
- **corroboration 신호는 스칼라로 접지 않고 구조화 필드로 저장**(§5 `corroboration`): 임의 가중치로
  하나의 점수에 접으면 §0.1 위반(가중치 = 임의 임계값). 스칼라 결합(가중 합산)은 promotion 판정이
  일어나는 **E-4로 이연**(가중치는 E-4에서 데이터 도출).

**결정론적 corroboration 신호(LLM 0, 전부 규칙 기반):**
| 신호 | 정의 | 의미 |
|---|---|---|
| `bracketId_match` | email bracketIds의 tdoc#가 semantic top-k hit의 tdocNumber와 일치 | validation-recovery(강) |
| `meeting_match` | email 회의태그(bracketId `[RANx#nn]`)가 타깃의 MADE_AT Meeting과 일치 | 시간·회의 정합 |
| `subject_overlap` | 정규화 subject 토큰과 타깃 title/content 토큰 Jaccard | 주제 근접 보강 |
| `bracketId_tdoc_direct` | bracketId tdoc#가 Tdoc 노드로 직접 존재(easy와 별개, cross-thread hard) | 인용-검색 |

- 이 신호들은 email metadata(E-1/E-2에서 이미 추출·payload 상속: bracketIds·meetingAnchors·
  subject)와 타깃 payload의 **결정론적 대조**로 계산 → LLM/OpenRouter 판정 불요(§6).

### §4.1 동점 best-hit 선택 규칙 (전순서 — 재실행 결정론의 필요조건)

**측정 근거**: D 코퍼스는 **동일 문서가 서로 다른 Tdoc 번호로 재제출된 사례**를 포함한다(실측:
`R1-2001755-002` ↔ `R1-2004081-002`, 임베딩 벡터 sha 동일 `c8cd403fb7f2`, 제목 오타까지 동일).
같은 벡터 → 같은 코사인 → best-hit 점수가 **비트 단위로 동일**(top1−top2 격차 = 0.0; 근사-동점이
아니므로 부동소수 허용오차로 흡수되지 않음). 동점군 크기 실측 2~5. 점수만으로는 순서가 정해지지
않으므로 `hits[0]`(Qdrant 반환순)에 의존하면 **재실행 시 다른 앵커가 생성**된다 — 500-청크 표본
684 생존 앵커 중 11건(1.6%)이 실제로 뒤집혔다(전 모집단 비율은 미측정). 이는 앵커 운영·심의 마이닝이 주장하는
"LLM 0 = 결정론적 corroboration"의 반례이므로 규칙 기반 **전순서**가 필요조건이다.

**동점군 정의 = best score와 정확히 같은(비트 동일) hit 전부.** 허용오차를 두지 않는 이유: 관측된
비결정론은 전부 격차 0.0이었고(근사-동점 아님), 같은 응답 안의 점수는 부동소수 왕복을 거치지
않으므로 `==`로 충분하다. 반대로 허용오차를 두면 *점수가 실제로 다른* hit의 순위까지 규칙이
뒤집게 되어 semantic-first 원칙(§1)을 침범한다 — 결정론에 필요한 최소 개입만 한다.

**선택 순서**(앞 키에서 갈리면 즉시 확정):
1. `bracketId_match` — 그 hit의 tdocNumber가 email bracketIds에 인용되어 있는가 (True 우선)
2. `meeting_match` — 그 hit의 회의가 email 회의태그와 일치하는가 (True 우선)
3. `subject_overlap` — subject↔title Jaccard **내림차순** (N/A = 최후순)
4. `entity_URI` **사전순 오름차순** — 위 신호가 전부 동률일 때의 tie-break(전순서 보장)
5. Qdrant **point id** — 같은 entity_URI를 가리키는 서로 다른 청크가 동점군에 함께 든 경우
   (앵커 산출 내용은 동일하므로 선택이 결과를 바꾸지 않으나, 전순서를 형식적으로 닫는다)

**측정 근거 ① — 전순서가 실제로 닫히는가(반증 시험)**: 규칙이 "전순서"라는 주장은 동점군 안에서
`tiebreak_key`가 **유일 최소**를 갖는다는 반증 가능한 형태로 시험했다. 키가 동률인 쌍이 하나라도
있으면 `min()`이 다시 입력 순서에 의존하므로 규칙은 무효가 된다. CQ-3-9와 동일한 seeded 500 청크
(SEED 1729) × 3 채널(tdoc/resolution/section)에서 **동점군 79개, 키 충돌 0건** — 반증되지 않았다.
갈라진 자리 분포는 bracket 5 / meeting 2 / subject 3 / `entity_URI` 65 / point id 4로, **79건 중
65건이 4단계 사전순까지 내려간다**. 즉 4단계는 형식적 장식이 아니라 동점 해소에 필요한 단계이며, 그것이
없으면 65건이 비결정론으로 남는다. 검증 스크립트(그래프 쓰기 없음, 신호 입력은 생성 스크립트의
`run()`과 동일 경로로 구성 = 재유도 동치) =
`scripts/tsg/RAN/email/RAN1/phase-3/verification/e3_tiebreak_totalorder_probe.py`. 이 시험은 표본 위에서 전순서가 닫힘을 보일 뿐이며, **재실행
결정론(CQ-3-9 missing/unexpected = 0)과 전 모집단 동점률은 S4 게이트에서 별도로 측정한다.**

**측정 근거 ② — 신호가 방향을 갖는다는 증거**: 뒤집힌 11건 중 corroboration이 실제로 갈라준 것은
meeting 2 / bracket 2 / subject 2건이며, 갈라준 자리에서 **인용된 쪽**을 고른다 — 예: 메일이
`[R1-2108265]`를 인용했는데 결함 코드는 인용되지 않은 `R1-2108264`를 골랐다(bracket_hit
True/False, subject Jaccard 0.2632 vs 0.2273). 같은 사례를 규칙 적용 후 재유도하면 `R1-2108265`가
선택된다(위 반증 시험에서 확인) — 결함 동작의 정확한 역방향이다.

**§4 "스칼라 폴딩 금지"와의 관계(위반 아님)**: 이 규칙은 corroboration 신호를 **선택 순서**로만
쓴다. `relevance_score`는 여전히 **가공되지 않은 best-hit 코사인**이며 신호가 점수를 올리거나
내리지 않는다. 금지 대상은 임의 가중치로 신호를 하나의 신뢰도 스칼라에 접는 것(= 임의 임계값,
§0.1)이고, 여기서는 가중치가 없다 — 사전식(lexicographic) 우선순위이며 **동점일 때만** 발동하므로
점수가 다른 hit 사이의 순위는 어떤 경우에도 바꾸지 않는다. 신호→신뢰도 스칼라 결합은 §4대로 E-4에
남는다.

### §4.2 결정론 보조 채널 relevance 상수 (meeting·agenda·cr)

결정론 채널은 의미검색이 없어 연속 relevance 분포가 존재하지 않는다. 본 절은 그 상수의 도출
규칙을 성문화한다 — meeting·agenda는 S4-b 구현·실측 기록(phase-3 README·
step3_measured_results.md §4)에 이미 존재하던 관행이며, spec 규정은 cr 채널 신설과 함께 여기서
처음 명문화한다.

- **도출 규칙**: `relevance_score = round(agree/total, 6)` — S3 전량 런 corroboration 동의율
  (top-1 의미 tdoc 채널과의 채널별 동의)에서 도출. 임의 상수·하드코딩 금지(§0.1). 생성 스크립트는
  실측 통계에서 재도출한다. `total==0` 또는 `agree==0`이면 그 채널을 미지원으로 기록하고 나머지 채널을 계속 처리한다. 동의율 1.0은 hard 점수 범위를 유지하도록 0.9999로 클램프한다.
- **실측 상수**: meeting **0.145841**(33,503/229,722) · agenda **0.183778**(1,799/9,789) ·
  cr **0.000425**(11/25,894).
- **cr 상수 해석(대체 금지)**: meeting·agenda의 동의는 top-1의 *회의 소속* 대조(집합 수준)인 반면
  cr의 동의는 top-1의 *문서 동일성* 대조(개체 수준)로 구조적으로 더 엄격하다 — 낮은 값은 측정의
  엄격성이지 인용 정밀도의 결함이 아니다(인용 매칭 자체는 FK 유일·모호 0의 결정론). cr 채널의
  목적은 E-6 (thread, CR) 조인의 **엣지 존재**이며, E-5 hard 주입은 의미 3채널로 한정되므로
  (anchor_injection_spec.md의 θ_approve 채널 목록) 상수 크기가 주입·승격에 영향을 주지 않는다.
  "더 그럴듯한 숫자"로의 대체는 §0.1 위반.
- **관리객체 차이**: 결정론 채널 엣지는 `corroboration` 구조 대신 `match_key`(일치한 문자열)를
  기록한다(meeting·agenda 기존 관행과 동일). θ는 의미 채널 전용 — θ ∩ 결정론 채널 = ∅
  (E-4 CQ-4-10, cr 포함 확장).

## §5. 앵커 관리객체 (hard-path 6필드) + 상태

SoT = phase-1 spec §5.2. hard 앵커 = `L ⊆ E × D`, 의미검색 우선, **state=candidate /
relevance_score<1.0**. E-3은 상태머신 (A)의 candidate seed만 생성한다.

| 필드 | E-3 hard 값 |
|---|---|
| `entity_URI` | 타깃 D Neo4j id — Tdoc(tdocNumber) · **Resolution(resolutionId)** · Section(sectionId) · Meeting · AgendaItem · CR(tdocNumber, 노드 저장값 그대로 — 대문자 정규형 실측) |
| `context_chunk_id` | source E Qdrant chunk id(`ran1_email_chunks`의 chunkId) |
| `relevance_score` | semantic best-hit cosine(θ 이상, **<1.0**); 결정론 채널은 §4.2 상수; corroboration은 별도 필드 |
| `temporal_validity` | staleness 창(E-4에서 사용; E-3은 생성 시점 메타만 기입) |
| `source_tier` | **mail = semi-official \| informal, 결코 official 아님** — 빌드타임 assert |
| `state` | **candidate**(hard seed 전부); easy=active와 배타 |
| `corroboration` | §4 결정론 신호 구조화(bracketId_match/meeting_match/subject_overlap/…) |

**저장 스키마(S2 확정 — phase-1 spec §4.2 엣지 권고의 hard-path 구체화)**: hard 앵커 =
`(:EmailMessage {id = source 청크 payload.messageId})-[:ANCHORS {state:'candidate',
6필드+corroboration}]->(D 노드)` — S3·S4 구현의 실제 MERGE 매칭 속성명은 `id`(값 = payload
messageId; KG 실측 `id`·`messageId` 둘 다 204,236/204,236 non-null로 동일 값 보유). E측
endpoint는 **EmailMessage 노드**(청크가 아니라 메시지 — KG에 청크 노드 없음)이며, 청크 granularity는
`context_chunk_id` 엣지 프로퍼티로 보존한다. 스레드 수준 집계는 기존 `IN_THREAD`(204,236 실측)로
유도 가능하므로 별도 스레드-엣지를 만들지 않는다. easy 앵커(E-1, 스레드 수준·context_chunk_id 없음)
와 MERGE 키가 겹치지 않으므로 충돌 없음. MERGE 키 = `(context_chunk_id, entity_URI)`(§7).

**두 상태머신 혼동 금지(§6.1)**: (A) 앵커 신뢰도 lifecycle candidate→provisional→active→stale→
retired ≠ (B) 심의 결과 lifecycle FFS→consensus→resolved(노드 *내용* = 심의 특성화 과업 = E-6). E-3은
(A)의 candidate seed만. active→stale 전이(temporal expiry / TDS≥θ_drift)와 promotion
(candidate→active)은 **E-4**(본 스테이지 범위 밖).

**앵커 6필드 무결성(빌드타임 assert)**: 모든 hard 앵커는 6필드 완비 + source_tier≠official +
state=candidate + relevance<1.0 + entity_URI가 실재 D 노드 + context_chunk_id가 실재 email 청크.
위반 시 로더 abort(§8 CQ가 재검증).

---

## §6. LLM 정책 경계 (E-3 범위 확정)

- **허용(명시 승인 불요)**: Qdrant 임베딩 = 이 호스트 GPU 의 로컬 `BAAI/bge-m3`(§2.3). 대상은 신규
  `ran1_resolution_chunks` 임베딩 + email chunk 의미검색. 결정론적 corroboration 신호 계산(규칙 기반).
- **E-3 범위 밖(별도 명시 허락 필수)**: candidate→active **promotion 판정**, 약지도 신호의 스칼라
  가중 결합, 심의결과 특성화(심의 특성화 과업) — 전부 E-4+ 이며 LLM 개입 시 Claude-direct + 사용자 명시
  허락(critical_no_auto_openrouter). **E-3은 판정 LLM 호출 0**: 임베딩 + 결정론 신호로 candidate
  seed만 산출.

---

## §7. 멱등성 · RAN 독립 · 스크립트 헤더

- **멱등성**: (a) 임베더 point_id = `int(md5(chunkId)[:16],16)`(§2.2) → 재실행 시 동일 point upsert,
  중복 0. (b) hard 앵커 seed는 `(context_chunk_id, entity_URI)` 쌍이 키 → MERGE(비-CREATE)로 재실행
  중복 0. 재실행이 KG/VDB를 파괴하지 않음(§3.5 idempotent 게이트).
- **재실행 결정론**: 멱등 MERGE는 *같은 키가 다시 나왔을 때* 중복을 막을 뿐, **키 자체가 재현된다는
  보장이 아니다**. 동점 best-hit에서 `entity_URI`가 흔들리면 MERGE 키가 바뀌어 재실행이 새 앵커를
  덧붙인다 → §4.1 전순서가 멱등성의 **전제**다(둘은 별개 계약).
- **Step R — 재실행 전제 리셋(`00_reset_hard_anchors.py`, 정식 선행 스텝)**: 위 "키 재현 무보장"의
  운영 귀결. hard 채널(`tdoc`/`resolution`/`section`/`meeting`/`agenda`)의 S3~S4를 재실행하기 전
  **반드시** 이 스텝으로 기존 hard 앵커를 비운다 — 그렇지 않으면 stale 키가 잔존해 θ 오염·CQ
  이상(상태 스냅샷 불변식 위반)을 낳는다. 보존 대상: easy(exact-match, 재생성 대상 아님)·contact
  (reconcile, provisional 고정 — [anchor_health_spec §3-5](../../phase-4/design-spec/anchor_health_spec.md)).
  BATCH 삭제로 `channel ∈ HARD_CHANNELS` 앵커만 제거하고 easy·contact은 손대지 않는다. 첫 빌드에는
  불요, 재실행 시에만 게이트. phase-3 README "Step R" 항목과 짝.
- **cr 채널 키-선점 보존(ON CREATE SET)**: CR 노드 10,671/10,715가 :Tdoc 이중라벨이라 의미 tdoc
  채널 엣지가 같은 `(context_chunk_id, entity_URI)` 키를 이미 점유한 페어가 실측 **11건** 존재.
  cr 생성기는 MERGE + **ON CREATE SET**만 사용해 기존 의미 엣지를 덮지 않는다(의미 우선 보존 —
  연속 relevance·corroboration이 상수보다 정보량 우위). 같은 키가 *다른 타깃*으로 이중 생성될
  경로는 없음 — CR.tdocNumber를 공유하는 별도 :Tdoc 노드 0/0 · 전역 tdocNumber 중복 0 실측
  (endpoint 동일성). 출처 = `cr_channel_s1_probe{,_addendum}.json`.
- **RAN 독립**(§5.3): 본 spec = RAN1. RAN2~5는 각자 `ran{N}_resolution_chunks` + 자기 Neo4j(포트
  7688~7691)로 **독립** 스크립트(sed 카피 금지, RAN1=품질 벤치마크). 공유되는 것은 chunker/모델/
  point_id 규약(D 공유 param)뿐, 데이터·컬렉션·앵커는 RAN별.
- **스크립트 헤더**(§4.2): 신규 스크립트 2종(Resolution 임베더 + hard 앵커 생성기)은 shebang →
  docstring(첫 줄 `<filename> — <목적>`, 필드 `Spec:`(본 문서)·`Ontology:`(email-ontology.ttl D-freeze)·
  `Cycle:`(E-3)·`배경:`·`사용:`·`LLM 호출:`(임베딩만/판정 0)) → `from __future__` → `__version__` →
  import. `audit_script_header.py --new-only --strict` 통과. 파일명 `_vN` 접미사 금지.

---

## §8. S4 결과 검수 CQ 설계 (100% PASS 게이트)

S3 구현 후 아래 CQ가 **전부 PASS**여야 E-3 닫힘(§3.5 FAIL 합리화·결과파일 없는 PASS 금지). CQ는
self-judging(결과 JSON 산출) + 직접 재측정 대조.

| CQ | 검사 | PASS 기준 |
|---|---|---|
| CQ-3-1 | Resolution 임베딩 모집단 = distinct resolutionId | point의 **distinct resolutionId** == Neo4j distinct Resolution(=24,710, 정확 일치). point *총수*는 24,710+다청크 overflow → 별도 기록형(수치+근거 명시), 판정 기준 아님 |
| CQ-3-2 | 이중라벨 payload 플래그 정합 | `isAgreement=true` point의 **distinct resolutionId** == Neo4j Agreement∩Resolution(=21,058). point *수* 기준 금지 — 다청크 overflow(S5 실측 1건·3 point)가 point 수와 distinct를 어긋나게 하므로 distinct 기준(S2 당시 "다청크 36건" 추정은 실측과 다름) |
| CQ-3-3 | 임베딩 무결성 | dim = 공간 선언의 차원(`BAAI/bge-m3` 1024)/Cosine · embed_failed 0 · max_token≤7,500 |
| CQ-3-4 | hard 앵커 6필드 무결성 | 모든 앵커 6필드 완비 · source_tier≠official · state=candidate · relevance<1.0 |
| CQ-3-5 | entity_URI 실재 | 모든 앵커 entity_URI가 실재 D 노드(dangling 0) — 채널별 exact 조건, cr = `t:CR AND t.tdocNumber = entity_URI`(저장값 그대로) |
| CQ-3-6 | context_chunk_id 실재 | 모든 앵커 source가 실재 `ran1_email_chunks` 청크(orphan 0) |
| CQ-3-7 | easy/hard 배타 | 판별자 = **channel 유무**(hard=channel 보유, easy=channel 없음): channel 보유 앵커 중 easy-전용 표식(relevance 1.0·E-1 endpoint) 침범 0 + easy 총수 **보존**. 상태 열거·특정 상태 총수 스냅샷 금지 — E-4가 easy를 active→stale로 정당히 옮기고 contact 앵커가 provisional로 존재하므로 스냅샷은 설계상 노후한다(E-CQ3-5와 동류) |
| CQ-3-8 | θ 도출 근거 존재 | 각 채널 θ가 측정 분포+음성대조에서 도출된 기록 존재(하드코딩 아님) |
| CQ-3-9 | corroboration 결정론 | corroboration 신호가 규칙 기반 재계산과 일치(LLM 0) + **best-hit 선택 자체가 재현**(§4.1 전순서 — 동점군에서 표본 재유도 시 missing/unexpected 0) |
| CQ-3-10 | 커버리지 정직 | Section 미임베딩 171쌍(825/996 = 82.8%, S5 실측) = known limitation 기록(앵커-부재 단정 아님) |

- KG↔VDB 대칭: distinct resolutionId(VDB) == distinct Resolution(KG) — 대칭차 0(±multi-chunk overflow는
  수치+근거 명시).

---

## §9. TSG_RAN / RP-WID 비연결 (EP-1 경계)

- 본 spec = RAN1. cross-RAN 확장 시에도 **TSG_RAN plenary 스레드 ↔ RP-WID 비연결**(§0.4 EP-1). hard
  앵커 entity_URI는 수집된 D 코퍼스(TS/TR/CR/TDoc/Resolution/Meeting/AgendaItem)에만 접속; plenary
  이메일이 RP-WID를 참조해도 앵커 타깃으로 만들지 않음(미수집 = 타깃 부재). 이 경계는 능동적으로
  재론하지 않으며 본 절은 경계 *확인*일 뿐이다.

---

## §10. S2(Spec 검증) 준비 + 설계 결정

**S2 = 24항목 E-scoped 준용**(H1~H4·V1~V7·V8·D1~D9·X1~X3, 맹목 복사 아님). 본 spec이 각 항목에
대응하는 근거:
- H(고수준): 신규 컬렉션·앵커 아키텍처가 D-freeze·앵커 운영 ∪ 심의 마이닝 근거와 정합(§0·헤더). H1~H3 = E-native
  대조 벤치마크 부재는 E-2 선례대로 의도적 scope-out 후보.
- V(검증가능성): 모집단(§2.1)·FK(§2.2)·재사용 param(§2.3)·CQ(§8) 전부 측정·재현 가능.
- D(설계): θ 데이터-도출(§3)·약지도 결정론(§4)·앵커 6필드(§5)·LLM 경계(§6)·멱등(§7).
- X(교차): RAN 독립(§7)·EP-1 경계(§9).

**설계 결정(아키텍처가 강제 → 근거와 함께 해소; 억지 사용자 결정 영역 만들지 않음):**
1. **θ 산출 시점 = 전량 생성 후 S4 절단**(해소). 근거: θ는 데이터-도출(§0.1, S4 산출, 하드코딩 금지)
   이므로 논리적으로 **θ 확정 전에는 절단 불가** — S3에서 candidate seed를 θ *없이* 전량 생성하고
   relevance_score(best-hit cosine)만 기록, S4에서 채널별 θ를 도출해 절단·후보 확정. S3 시점 θ 적용은
   θ를 S3 전에 고정해야 하므로 §0.1 위반. 이 결정은 선택이 아니라 데이터-도출-θ 원칙이 **강제**함.
2. **Section 채널 E-3 포함 = 포함(낮은 신뢰 candidate)**(해소). 근거: E-3 전 앵커는 구조적으로
   candidate/relevance<1.0이며 relevance_score 자체가 신뢰도를 표현(§5). Section의 낮은 신호(median
   0.485)는 θ(음성대조 잡음바닥 p95)+stoplist를 통과한 것만 후보로 남으므로 "낮은 신뢰"이지 "잡음"이
   아님 — 채널 전체를 scope-out하면 커버리지 손실(§3 known limitation과 별개의 능동적 배제). candidate
   아키텍처가 낮은 신뢰 포함을 안전하게 만들며, E-4(promotion/건강도)는 새 채널 발견이 아니라 승격
   판정이므로 Section을 E-4로 이연할 근거 없음. 따라서 θ+stoplist로 **낮은 신뢰 candidate로 포함**.

두 결정 모두 비가역·외부·정책 영역이 아니라 데이터-도출-θ 원칙과 candidate 아키텍처가 강제하는
공학적 기본값이므로 여기서 해소한다. 사용자가 다르게 판단하면 S2/S3 착수 전 정정 가능.

---

## Changelog
- E-3 S1: hard 앵커 spec 최초 작성 — 직접 임베딩(신규 `ran1_resolution_chunks`) 결정 반영, θ 데이터-
  도출 방법·약지도 결정론 계약·앵커 6필드·LLM 경계·CQ 게이트 확정.
- E-3 S2: 검증 반영 — CQ-3-1/CQ-3-2 검사식 측정단위 정정(point 수 → distinct resolutionId; 다청크
  36건 중 AGR- 34건 실측이 강제) + §5 앵커 저장 스키마 확정(EmailMessage.messageId endpoint,
  context_chunk_id 엣지 프로퍼티 보존, IN_THREAD 유도).
- E-3 S5: 실측 반영 정정 — Section 커버리지를 (spec, sectionNumber) 쌍 단위로 정정(825/996 =
  82.8%·미임베딩 171쌍; 구 표기 2,070/3,942 ≈53%·1,872는 노드 단위 추정), 다청크 실측 1건·point
  24,713(overflow 3)·최대 청크 tokenLen 7,016 반영(§1·§2.3·§2.5·§3·§8 CQ-3-2/CQ-3-10),
  isAgreement 인덱스 BOOL 실제 채택 명기(§2.4), Resolution 채널 S4 실측 median 기입(§1),
  §5 EmailMessage 매칭 속성명 `id` 정정(값 = payload messageId; KG 실측 id·messageId 둘 다
  204,236 non-null), §1·§3 게이트 절 번호 교차참조 정정(§9→§8). 출처: resolution_embed_run.log ·
  theta_prune_run.log · cq_anchor_results.json · step3_measured_results.md.
- E-3 게이트 재실행 반증 반영: §4.1 신설 — 동점 best-hit 전순서 선택 규칙(bracket → meeting →
  subject Jaccard → entity_URI 사전순). 근거 = 재제출 동일문서로 인한 비트-동일 코사인 동점에서
  `hits[0]` 의존이 재실행 비결정론을 만든다는 실측(표본 684 중 11건 뒤집힘, 벡터 sha 동일 확인).
  §7에 "멱등 MERGE ≠ 키 재현" 전제 명시, §8 CQ-3-7을 상태 스냅샷 → 보존 불변식(판별자 = channel
  유무)으로, CQ-3-9에 선택 재현 조건 추가. 출처: `logs/tsg/RAN/email/RAN1/phase-3/verification/`.
- E-3 §4.1 전순서 반증 시험 실측 반영: seeded 500 청크 × 3 채널에서 동점군 79개·`tiebreak_key`
  충돌 0건(전순서 미반증), 갈라진 자리 bracket 5 / meeting 2 / subject 3 / `entity_URI` 65 /
  point id 4 → 4단계 사전순이 79건 중 65건을 결정하는 동점 해소에 중요한 단계임을 명기. 출처:
  `scripts/tsg/RAN/email/RAN1/phase-3/verification/e3_tiebreak_totalorder_probe.py`.
- A-1 처분(E-6 S0 recall 격차) 반영 — 결정론 `cr` 채널 신설: §1 채널표·불릿에 email→CR 추가(FK
  적격성 실측 distinct 10,715/10,715 · 모호 0 · prefix 전건 R1-), §4.2 신설 — 결정론 보조 채널
  relevance 상수 규칙 성문화(round(agree/total, 6) · 0<rel<1 ABORT; meeting·agenda 관행은 종전
  README·실측 기록에만 있었고 spec 규정 부재) + cr 상수 0.000425(11/25,894) 채택 근거(문서-동일성
  대조의 구조적 엄격성 · 용도 = E-6 엣지-존재 조인 · E-5 미주입), §5 entity_URI에 CR(tdocNumber
  저장값)·relevance_score 결정론 분기, §7 cr 키-선점 보존(ON CREATE SET — 의미 tdoc 충돌 11건
  보존 · endpoint 동일성 0/0), §8 CQ-3-5 채널별 exact 조건 명시, §0 결정론 채널 2종→3종. 출처:
  `logs/tsg/RAN/email/RAN1/phase-3/verification/cr_channel_s1_probe{,_addendum}.json` ·
  `logs/tsg/RAN/email/RAN1/phase-6/s0_cr_anchor_recall.json`.
