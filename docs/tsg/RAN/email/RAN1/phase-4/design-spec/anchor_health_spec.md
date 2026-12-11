# E-4 (앵커 건강도·상태 전이) — S1 Spec 계약 (RAN1)

> **역할:** 이 문서는 앵커 건강도와 상태 전이의 입력·출력·검사 조건을 정의합니다. release 대체, 상태 전이 범위, 채널별 θ와 candidate_score, CCR·SCI·TDS 및 CQ 계약을 규정하며 구현은 해당 절을 참조합니다.
>
> **설계 근거 = 앵커 운영 4동작 ∪ 심의 마이닝 3과업**(합집합). E-4 = **op2**(앵커 건강도 지표
> 연속 감시) + **op3**(5상태 lifecycle 전이)이며, 두 동작의 계약은 「건강도 지표를 연속 감시하고
> 상태 머신으로 앵커 링크를 관리한다」다. 지표·전이 계약의 정본은 본 문서 §2(θ-무관 구조적 전이)
> · §3(승격 θ 도출) · §4(candidate_score 결합) · §5~§7(CCR · SCI · TDS)이고, θ 를 전부 데이터에서
> 도출하는 것은 게이트 철학("측정→판정, 임의 임계값 금지")이 요구하는 규칙이다. SoT 앵커 계약 =
> [phase-1/design-spec/email_ontology_specs(Email_thread).md](../../phase-1/design-spec/email_ontology_specs%28Email_thread%29.md)
> §6.1 · §7.2-4.
>
> **D 동결 불변식:** 본 계약은 `ontology/schema/tdoc-ontology.ttl`(D 코어)을 **변경하지 않는다**.
> E-4는 KG의 ANCHORS 엣지 *속성*(state·전이 provenance)과 별도 산출 리포트만 쓰며, D
> 노드·스키마·`ontology/schema/email-ontology.ttl` 클래스 구조를 증축하지 않는다. 앵커 엣지
> 운영 속성은 phase-1 spec §6.4 경계(적재 시 명시적 예외 검사, SHACL 비대상) 안에 있어
> TTL 변경 0.

본문의 모집단·채널별 분포·측정값은 이 S1 계약과 후속 검증 당시의 기록이다.
현재 실행에서 대조할 비준값은 [ratified_scope_contract.json](../ratified_scope_contract.json)의
해당 절을 담은 마지막 기록에서 읽는다. 재비준은 실행 코드의 명시적 비준 경로로 수행하며,
과거 기록의 수치를 현재 그래프의 측정값으로 대신 사용하지 않는다.

---

## §0. 이 Spec이 확정하는 것 + 설계 근거 정합

### §0.1 S0 입력 → 계약 매핑

| S0 §10 | 계약 절 |
|---|---|
| 1 만료 의미론 = SI 전제 | §1 |
| 2 θ-무관 active→stale 데모 스코프 | §2 |
| 3 채널-인지 승격 계약 | §3 |
| 4 candidate_score 채널별 결합 | §4 |
| 5 CCR 모집단·state 범위·측정불능 구분 | §5 |
| 6 SCI 산출 방식·적용 채널·α 도출 | §6 |
| 7 TDS release-변형 축 재정의 | §7 |
| 8 지표 우선순위 = S3 구현 순서 | §8 |
| 9 LLM 경계(결정론 산출까지만) | §9 |
| 10 TSG_RAN / RP-WID 비연결 | §10 |

### §0.2 표준 op2·op3 동작 대비 적응 명시 플래그 (숨기지 않음)

표준 op2·op3 동작은 전이 조건·임계치·지표 산출 상세·보정 규칙을 **계약**(수식·순서·우선순위)
과 **예시**(상수·임계치·구현 수단)로 가른다 — 예시 값은 이식하지 않고 실측으로 도출한다. 본
spec의 적응 4건은 전부 이 범위 안이며, 각각 실측이 강제한 것이다:

| # | 표준 op2·op3 동작 | 본 계약의 적응 | 강제한 실측 | 허용 근거 |
|---|---|---|---|---|
| A1 | TDS = 시간축 재임베딩 드리프트 | **release-변형 축**(같은 절의 인접 release 변형 벡터 간 1−cos) | 정적 코퍼스 → 시간축 재임베딩 TDS 항상 0 퇴화; release-변형 벡터 1,894쌍 기저장(S0 §8) | 예시 수치 비이식 |
| A2 | 단일 θ_approve/θ_hold | **채널-인지 θ**(의미 3채널만 분포 도출; 결정론 2채널은 match_key 경로) | meeting/agenda relevance distinct=1 상수 → 전역 θ 퇴화(S0 §4) | 예시 수치 비이식 + tier-차등 임계 원칙과 같은 계열 |
| A3 | SI = temporal_validity < t_now | **만료 = D-측 release 대체 사건**(시각 원시비교 금지) | temporal_validity 이중 의미론(active=내용시점 4,870 distinct / candidate=run_ts 2 distinct) → naive SI는 candidate 전건 오판(S0 §2) | 예시 수치 비이식 |
| A4 | SCI 전량 pairwise 함의 | **합벡터·Gram 항등식 정확 계산**(수식 불변, 산출 전략만) | meeting 채널 9.35억 쌍 → 전량 나이브 배제(S0 §7) | 수식 변경 아님(산출 상세는 예시 범위) |

표준 동작의 예외 규칙 중 informal→active 승격 조건("같은 엔티티에 official/semi-official
active 링크 실재")은 email 코퍼스에 official 티어가 없으므로(§6.1: semi-official|informal만)
**semi-official active 링크 실재**로 사상한다 — 티어 구조 보존, 상수 이식 없음. 표준 동작의 예시
수치(CCR 0.3 등)는 절대 이식하지 않는다(§0.1).

---

## §1. temporal_validity 이중 의미론 해소 + 만료 의미론 (SI 전제)

**실측(S0 §2):** 같은 필드가 상태에 따라 다른 의미 — active = 스레드 latest_date(내용
시점, distinct 4,870) / candidate = 생성 런 run_ts(provenance, distinct 2).

**계약:**
1. **temporal_validity는 재기입하지 않는다**(651,777 엣지 파괴적 재작성 불요 — E-3
   결정론 cr 채널 증설 후 candidate 총계). 대신 의미를
   상태별로 명문화: active = *내용 시점*(만료 술어의 입력) / candidate = *생성 provenance*.
   향후 candidate→provisional 승격 쓰기(결정 영역 ⑤) 시 내용 시점으로 재기입하는 것을
   승격 계약의 일부로 예약한다.
2. **만료 판정은 시각 원시비교(`temporal_validity < t_now`)를 절대 사용하지 않는다.**
   만료 = **D-측 release 대체 사건**(§2 술어)으로만 판정. 근거: naive 비교는 candidate
   전건(run_ts=과거)을 즉시 만료로 오판(S0 §2)하고, 정적 코퍼스에서 벽시계 만료는
   의미가 없다.
3. **SI 정의(적응 A3):** SI = |{a : a.state = stale}| / |적용 모집단|. 만료 사건이
   판정 가능한 모집단과 판정 불능(근거 미발견) 집합을 **분리 보고**(§2 스코프) — 판정
   불능을 "만료 아님"으로 판정하지 않는다.
4. E-4 전이 쓰기는 신규 엣지 속성으로 기록: `stale_basis`(사유 코드) ·
   `stale_evidence`(구조화 근거) · `state_changed_run`(런 provenance). 기존 6 계약
   필드는 유지하며 그중 `state`만 §2의 술어에 따라 전이한다(무결성 CQ-4-1).

---

## §2. θ-무관 active→stale 구조적 전이 데모 (스코프·술어·기록)

phase-1 spec §7.2-4 (ii) = E-4 최초 산출물: active→stale 1분기(만료)를 D-측 release
대체 신호로 실증 — "앵커 ≠ 외래키"(phase-1 spec §0.B)의 가장 이른 데모, θ 미도입.

### §2.1 스코프 (정직)

- **판정 가능 = anchored Spec 허브 70 중 `IN_RELEASE_OF` 변형 보유 11 허브**(변형 45개;
  S0 §3). 나머지 **59 허브 = "판정 근거 미발견"으로 명시 보고**(만료 아님 단정 금지,
  §0.6). Spec 채널 외 active 앵커는 이번 데모 범위 밖(전이 0).
- S0 설계 대안 (b)의 Tdoc-측 `TARGET_RELEASE`(총 83,659 엣지 = Tdoc-발 83,633 +
  TechnicalReport-발 26; S0의 83,006은 상위 4개 라벨 조합만 합산한 점검 결과로,
  S2 전수 재측정에서 정정)를 **대체 신호로 채택하지 않는다**
  — TARGET_RELEASE는 *Tdoc의 표적 release*이지 anchored Spec의 *대체 사건*이 아니어서
  대체신호로 쓰면 false-join. 단 §2.2의 **release-시대 경계 도출용 집계 입력**으로만
  사용한다(직접 신호 아님).

### §2.2 만료 술어 (결정론 · θ 없음)

- **release-시대 경계(데이터 도출, 2단계):** S2 라이브 프로브 실측 결과가 설계를
  고정한다 — Tdoc→Meeting 관계는 `PRESENTED_AT`(123,678 엣지; MADE_AT 부재)이고,
  Meeting 노드(60)에는 시점 속성이 없다(keys 전수 = canonicalMeetingNumber/id/
  meetingNumber/meetingNumberInt/workingGroup). 유일한 날짜축 = `Tdoc.reservationDate`
  (TARGET_RELEASE Tdoc 결측 0)이나, 이질 문자열 3클래스(ISO 8601 / `M/D/YYYY h:MM:SS
  AM|PM` / `DD/MM/YYYY HH:MM:SS`) + junk 값("1902-06-22") 혼재로 Cypher `min()` =
  사전식 비교 = 시간적으로 무의미. 따라서 2단계로 도출한다:
  - ① **경계 회의** `M_r` = release r을 표적하는 Tdoc들이 `PRESENTED_AT`으로 연결된
    Meeting의 최소 `meetingNumberInt`(오염 없는 정수축; 커버리지 83,633/83,633).
    실측 = Rel-16→92 · Rel-17→95 · Rel-18→108 · Rel-19→116 · Rel-20→122
    (Rel-8~15는 코퍼스 시작 회의 84에 좌측검열, Rel-10만 86 — 표적 엣지 n=2 극소).
  - ② `era_start(r)` = M_r에 PRESENTED_AT된 **전체** Tdoc의 reservationDate를
    형식클래스별 결정론 파싱 후 **median(하위 중앙값)** — min은 junk 날짜에 취약,
    median은 임계값 도입 없이 이상치 내성(§0.1). 클래스 규칙은 실측 표본이 고정:
    AM/PM 클래스는 "11/30/2025 … PM"(월 30 불가) → M/D/Y, 24h 제로패딩 클래스는
    "31/07/2025 09:21:33"(월 31 불가) → D/M/Y. 비파싱 값은 제외 + 카운트 보고
    (경계 회의 7곳 실측 파싱률 100%, 각 회의 내부 단일 클래스).
  - sanity 검사(실측 통과): 좌측검열 영역 밖(Rel-16~20)에서 경계 날짜 엄격 단조 —
    `2018-03-08`(92) < `2018-11-02`(95) < `2022-02-11`(108) < `2024-03-07`(116) <
    `2025-09-04`(122). 데모가 실제 쓰는 R_max 시대는 Rel-19/20뿐이라 검열 영역은 무해.
- **술어:** active 앵커 a(thread→허브 h)에 대해, h의 최신 release 변형 R_max(h)
  (`IN_RELEASE_OF` 변형의 `specRelease` "Rel-NN" 숫자부 순 — 앵커 허브 변형 45/45 보유
  실측)와 비교하여 `temporal_validity(a) < era_start(R_max(h))` 이면 stale — 스레드가
  R_max 작업 개시 *이전에* 종료 = 심의 문맥이 대체 이후 상태를 반영할 수 없음.
  비교는 **datetime 파싱 + UTC 정규화 값**으로만 한다(사전식 문자열 비교 금지):
  temporal_validity는 offset 혼재 실측(+00:00/+08:00/+09:00), reservationDate는 offset
  무표기 → UTC 간주. 이는 계산을 재현하기 위한 시간대 가정이다. 개별 앵커가 경계에
  가까우면 시간대 해석에 따라 비교 결과가 달라질 수 있으므로, 영향은 원출처의 시간대와
  해당 앵커의 경계까지의 간격을 대조해 확인한다. 경계-회의 집계의 오연결은 M_r과
  era_start를 바꿀 수 있으며, 영향 방향은 선택된 회의와 날짜를 함께 대조한다.
  median은 회의 내부 일부 junk 날짜에 대한 내성을 제공한다.
- 11 허브에서 전이 0건이 나와도 그것은 실측 결과(전 스레드가 최신 시대 이후)이지 실패가
  아니다 — 수치 그대로 기록.

### §2.3 기록·멱등 계약

- 전이 쓰기 = 해당 엣지에 `state:'stale'` + `stale_basis:'release_supersession'` +
  `stale_evidence`(허브 specNumber·R_max·era_start 값·도출 경로) + `state_changed_run`.
  temporal_validity·relevance 등 기존 필드 불변.
- 멱등: 술어가 결정론이므로 재실행 시 동일 집합 재산출(속성 SET, 엣지 생성/삭제 0).
  보존 감사: active + stale(신규) = 9,234(엣지 이동이지 삭제 아님, CQ-4-3).

---

## §3. 채널-인지 승격 계약 (θ_approve · θ_hold 도출 방법)

**실측(S0 §4):** 의미 3채널은 연속 분포(tdoc p50 0.70137 / resolution p50 0.66735 /
section p50 0.60304), 결정론 2채널은 상수(meeting 0.145841 · agenda 0.183778, distinct
1) → 전역 단일 θ는 퇴화(적응 A2). S0 이후 E-3이 결정론 cr 채널(상수 0.000425, distinct
1)을 증설해 결정론 채널은 3개가 되었고, 같은 논거(상수 분포 → θ 부적용)가 그대로
적용된다(E-3 spec §4.2).

1. **θ_approve/θ_hold는 의미 3채널(tdoc/resolution/section)에만 채널별로 도출**한다.
   도출 방법(E-3 §3 선례 준용 — 방법만 고정, 값은 S4 산출·S5 기록):
   - 채널별 relevance 분포를 **corroborated-true 부분집합 vs 나머지**(가용 boolean 신호
     기준, §4)로 이분해 히스토그램 수집.
   - **θ_approve = 두 분포의 교차 경계**(교차점 위 = corroborated-계열 우세) — 결정이론적
     동등우도 경계, 임의 상수 없음. 분포가 이봉이면 valley와 비교해 높은 쪽(E-3 §3 규칙).
   - **θ_hold = corroborated-true 분포의 하위 support 경계**(관측된 boolean 게이트가
     true인 링크의 분포 경계이며, 원문 대조로 확정한 정답 경계와는 구분한다) — E-3 잡음 바닥(채널 min ≈ 0.615468/0.605066/0.544488)과의 정합을 함께
     기록.
   - 정확한 조작 규칙은 S4에서 실측 히스토그램과 함께 확정·기록한다(수치 사전 고정
     금지, §0.1).
2. **결정론 3채널(meeting/agenda/cr)은 θ 경로에서 제외**하고 별도 경로: 신뢰 근거 =
   match_key 결정론 자체(회의·AI·CR-인용 태그의 실재 대조). 승격 근거 = match_key
   재검증(타깃 노드 실재 + 태그 일치 재계산) — relevance 비교 아님. 재계산식:
   meeting = 타깃 `canonicalMeetingNumber` / agenda = `RAN1#<회의>/AI <안건>` 문자열 /
   cr = 타깃 :CR의 `toUpper(tdocNumber)`(인용면 대괄호 ID의 대문자 정규화 일치,
   E-3 spec §4.2).
3. **θ_drift** = §7 정의를 충족하는 인접 변형 쌍의 실측 분포에서 도출(상위 분위 또는 이봉 valley, S4 확정).
4. **적용 경계(§9와 짝):** 도출된 θ로 후보 엣지의 would-be 전이를 **manifest(리포트)로만
   산출**하고, θ-기반 자동 상태 쓰기는 결정 영역 ⑤(phase-1 spec §7.2-4 (iii))로 이연.
   본 사이클의 상태 쓰기는 §2 θ-무관 데모뿐.
5. **contact 채널 = 승격 대상에서 제외(provisional 고정 — 결정, 누락 아님):** 위 채널 열거(의미
   3 + 결정론 3)는 contact 채널(Delegate→Contact reconcile 앵커)을 포함하지 않는다. 이는 계약상
   의도된 제외다. contact 앵커(라이브 실측 238, 전건 `state=provisional`)는 승격 경로를 **갖지
   않고** provisional에 머문다. 근거 삼중: (i) easy 활성 조건(채널 seed=active·relevance=1.0·exact
   match) 미충족 — contact seed는 provisional; (ii) 의미/결정론 승격 채널(SEM_CHANNELS 3 · 결정론
   match_key 3) 어디에도 속하지 않아 §3.1~2·§4 판정식의 정의역 밖; (iii) reconcile 신호가 약해
   per-edge 승격을 정당화하지 못한다 — sender 이메일 100% 마스킹, display-name 단독 exactly-1 매칭이고,
   238개 contact 앵커의 `relevance_score`가 **전건 단일 상수 0.775244**(라이브 DISTINCT=1)라는
   사실 자체가 이 값이 corpus-수준 reconcile 신뢰도이지 엣지별 판별 신호가 **아님**을 실증한다.
   승격을 원하면 별도 결정 영역에서 채널별 per-edge 신호를 신설해야 하며, 그 전까지 contact는
   조용히 버리지 않고 provisional로 **명시 보존**한다(부재 단정 금지). E-CQ2-5(프로퍼티 없는 FK 재생성 감지)와
   짝: contact 정합은 오직 이 ANCHORS 경로로만 존재한다.

---

## §4. candidate_score 결합 계약 (가중합 기각 → 게이트형)

**실측(S0 §5):** corroboration 타입 = boolean 3종(cbm/cmm/cbtd) + double 1종(cso).
채널별 가용성 상이 — resolution·section은 cbm 전건 false(정의상 신호 부재), section은
cmm 필드 자체 부재. 결정론 2채널은 corr 필드 없이 match_key 보유.

1. **스칼라 가중합 기각(근거 명시):** 라벨(ground truth 링크) 부재 상태에서 가중치
   도출은 (i) 임의 상수 도입(§0.1 위반) 또는 (ii) corroboration 신호를 라벨 삼아 자기
   자신을 가중하는 순환뿐이다. E-3 spec §4의 "가중은 E-4에서 데이터 도출" 위임의 데이터-
   도출 결과 = **"도출 불가, 게이트형 채택"**. 스칼라 융합은 라벨 확보 시(사용자 주석
   또는 별도 결정 영역) 재개 가능 — known limitation으로 기록하고 조용히 버리지 않는다.
2. **게이트형 candidate_score(결정론):** 채널별로
   - 연속 성분 = `relevance_score`(그대로, 재계산 없음).
   - corroboration 게이트 = **채널 가용 boolean 신호의 논리합**: tdoc = cbm ∨ cmm ∨
     cbtd / resolution = cmm ∨ cbtd / section = cbtd. cso(double)는 게이트에서 제외하고
     분포 기록만(경계 없인 게이트 불가, 경계 신설 = 임의 상수).
   - 승격 후보 manifest 판정 = `relevance ≥ θ_approve(채널) ∧ 게이트 true` / 보류 =
     `θ_hold ≤ relevance < θ_approve ∨ (relevance ≥ θ_approve ∧ 게이트 false)` /
     retire 후보 = `relevance < θ_hold`. §3-4대로 manifest 전용(상태 쓰기 없음).
3. informal 티어 승격 예외(§0.2): manifest에서 informal 앵커의 승격
   후보 표기는 같은 엔티티에 semi-official active 링크 실재 여부를 함께 기록한다.

---

## §5. CCR 계약

**실측(S0 §6):** naive(전 state) CCR 6클래스 — Tdoc 0.814169 / Resolution 0.625455 /
Section 0.526383 / Meeting 0.033333 / AgendaItem 0.931977 / Spec 0.448819.

1. **이중 티어 보고(정의 선택이 아니라 둘 다):**
   - `CCR_naive` = 전 state 앵커 기준(위 표의 재현).
   - `CCR_confirmed` = active(+향후 provisional) 앵커만 커버로 인정 — candidate는 승인
     전이므로 커버 주장에 넣지 않는 보수 티어.
   두 값 모두 클래스별 분자·분모와 함께 기록, 단일 대표값 금지.
2. **측정불능 분리(부재 단정 금지):** Section은 (spec, 절) 996쌍 중 **미임베딩 171쌍**이
   후보 생성 자체가 불가했던 커버리지 공백 — 이들의 isolated는 "관련 이메일 없음"이
   아니라 측정 불능이므로 **분모에서 분리 집계**(측정가능 분모 + 불능 건수 병기).
   AgendaItem 0.931977도 같은 주의 문구를 계약으로 명시(앵커 부재 ≠ 심의 부재).
3. 산출은 KG read-only 집계(결정론), S5에 클래스×티어 표로 기록.
4. **CR 클래스 편입 — 7클래스 재계약(E-3 결정론 cr 채널 증설의 하류):** 위 실측 문단은
   S0 시점 6클래스 기록으로 보존한다. cr 채널 증설 후 CCR 대상은 **7클래스**다:
   - **CR:** population 10,715 · covered_naive 4,382 · isolated 6,333 ·
     CCR_naive 0.591041 · covered_confirmed 0 (당시 라이브 재측정, confirmed는 커버된 노드 수).
   - **CR/Tdoc 비서로소(집계 원칙):** CR 10,715 중 10,671이 `:CR:Tdoc` 이중 라벨
     (CR-전용 44) — 클래스 집계는 라벨별 독립이며 클래스 간 합산 금지.
   - **Tdoc naive 이동의 전량 귀속:** cr 앵커가 이중 라벨 노드에 연결되어 Tdoc
     covered_naive 22,875→26,929(+4,054) · CCR_naive 0.815042→0.782263(동점 재동결
     후 동결 계약치 기준)로 이동. 이동분 +4,054 = "cr 채널로만 커버된 Tdoc" 수와 정확
     일치(read-only 프로브 재측정) — 의미·easy 채널 커버는 불변, confirmed 티어는 전
     클래스 불변(cr 앵커는 전건 candidate).

---

## §6. SCI 계약

**실측(S0 §7):** 전량 나이브 pairwise는 meeting 채널 935,337,158쌍으로 배제. 의미
3채널 합 34,844,255쌍 + easy(active+stale) 3,947,815쌍은 계산 가능 규모.

1. **적용 채널 = 의미 3채널 + easy(active+stale)만.** 결정론 3채널(meeting/agenda/cr)은
   제외 — co-location·인용 링크이지 의미 링크가 아니므로 의미 응집(cosine)의 대상이
   아님(S0 §7; cr는 채널 증설 후 같은 논거로 제외). 비용은 부차 근거.
2. **산출 = 전량 정확 계산(적응 A4 — 수식 불변, 전략만):** 단위벡터 v_i(저장 벡터,
   `ran1_email_chunks`에서 context_chunk_id로 검색)에 대해
   - 쌍별 cosine 평균 μ = (‖Σv‖² − n) / (n(n−1)) — 합벡터 항등식, O(n·d).
   - 쌍별 cosine 제곱합 = (‖G‖_F² − n) / 2, G = VVᵀ(엔티티별 n×n Gram, BLAS) →
     σ² = E[s²] − μ². 현재 구현은 n이 벡터 차원 d보다 크면 항등식 ‖VVᵀ‖_F² =
     ‖VᵀV‖_F²에 따라 d×d 행렬을 사용합니다. 다음 값은 초기 검증 당시의 측정 기록입니다:
     채널 최대 n = 3,012, 총 3,880만 쌍. 당시 해당 입력의 처리가 가능함을 확인했습니다.
   - SCI(e) = μ − α·σ² (표준 동작 수식 그대로).
   근사(표본/centroid)는 채택하지 않으며, S3 실측 런타임이 불허일 때만 결정론 seed
   표본(CQ-3-9 선례)으로 후퇴하고 그 사실을 기록한다.
3. **α 도출(하드코딩 금지):** 엔티티별 (μ, σ²) 실측 분포에서 두 항의 산포를 등화하는
   척도 정규화(α = 산포비)로 도출 — 방법 고정, 값은 S4 산출·S5 기록. μ·σ² 원시값도
   함께 저장해 α 재도출이 항상 가능하게 한다.
4. 오탐 방지 규칙(복수 주기 연속 위반 시만 보정 큐)은 정적 1회 산출에서는
   "연속 주기" 개념이 없으므로 manifest에 위반 여부만 표기하고 보정 큐 자체를 만들지
   않는다(자동 보정 = 결정 영역 ⑤ 쪽).

---

## §7. TDS 계약 (release-변형 축 — 적응 A1)

**실측(S0 §8 + S3 스크립트 ②):** `ran1_ts_sections` 2,070 point · (spec, 절, chunkIndex)
그룹 1,032 · 다중 release-변형 그룹 509 · 변형 쌍 C(n,2) 합 1,894(그중 §7-1 정의의
인접 쌍 실측 1,038) · payload `specReleases`+`isLatest` 보유.

1. **정의:** TDS(절 그룹) = release 순서로 정렬한 인접 변형 벡터 쌍의 1−cos 수열.
   그룹 크기 2(쌍 1개)는 단일값 그대로, ≥3은 수열과 평균을 함께 기록 — 표준 동작의 이동평균
   (시간 스텝)을 release 스텝으로 사상하되 쌍 1개짜리에 가짜 평균을 만들지 않는다.
   release 간 대응이 깨진 쌍 — 재분할 하위 청크(`_v2Split`)의 로컬 재번호 chunkIndex
   끝점, 동일 release-span 중복 변형 끝점 — 은 정의의 전제(release 변형 간 쌍) 미충족으로
   분포 기저에서 제외하되 원값·사유는 산출물에 전량 기록한다.
2. **입력 = 저장 벡터만**(Qdrant 기저장 벡터 — 인접 쌍 실측 1,038, 분포 기저 1,013),
   신규 임베딩 0, 재임베딩 0(§3.6).
3. **anchored 교집합(S0 미측정 잔여):** section 채널 candidate가 앵커된 절과 다중-변형
   509그룹의 교집합을 S3에서 sectionId 대조로 산출 — 교집합 앵커의 TDS가 θ_drift
   (§3-3) 이상이면 stale-검토 manifest에 등재(상태 쓰기 아님, §3-4).
4. Spec 허브 대상 active 앵커에는 절-수준 TDS를 직접 적용하지 않는다(허브는 절이 아님)
   — 허브 만료는 §2 술어 전담. 축 혼용 금지.

---

## §8. 우선순위 → S3 구현 순서

표준 동작의 지표 우선순위 **SI > TDS · SCI > CCR · TDS > CCR** 를 구현 순서로 그대로 사상한다:

1. §2 θ-무관 만료 데모 + SI(만료 계열 최우선)
2. §7 TDS(release-변형 축 + anchored 교집합)
3. §6 SCI(정확 계산 + α 도출)
4. §5 CCR(마지막)
5. §3·§4 θ 도출 + 승격 manifest(지표 산출 완료 후 — θ_drift가 TDS 분포를 요구)

---

## §9. 상태머신 (A) 전용 · LLM 0 · 결정 영역 경계

1. **두 상태머신 혼동 금지(불변):** E-4 = (A) 앵커 신뢰도 lifecycle 전용. (B) 심의 결과
   lifecycle(FFS→consensus→resolved)은 E-6(심의 특성화 과업) — 본 spec 어디에도 (B) 판정 없음.
2. **LLM·임베딩 호출 0:** E-4 산출 전부 결정론(저장 벡터 + KG 집계). OpenRouter 임베딩
   호출조차 없음(E-3과 달리 신규 임베딩 자체가 0). 판정 LLM 0.
3. **결정 영역 ⑤ 경계(선재 — 억지 신설 아님):** θ-기반 자동 상태 전이 쓰기와 promotion
   판정(LLM 여부 불문)은 phase-1 spec §7.2-4 (iii)이 이미 결정 영역으로 지정. E-4는
   θ 도출값 + 승격/보류/retire **manifest**까지 산출하고 멈춘다. 이번 사이클의 상태
   쓰기는 §2 θ-무관 구조적 전이뿐(이는 (ii)로 승인된 범위).

---

## §10. D-TTL 동결 · E-온톨로지 경계 · EP-1

- `ontology/schema/tdoc-ontology.ttl` 변경 0. `ontology/schema/email-ontology.ttl` 변경 0(엣지 운영
  속성 = phase-1 spec §6.4 경계 내, SHACL 비대상). Qdrant 컬렉션 변경 0(point 추가·삭제·
  재임베딩 없음 — E-4는 읽기 + KG 엣지 속성 쓰기만).
- **TSG_RAN 경계:** plenary 스레드 ↔ RP-WID 비연결 유지(EP-1). 본 spec = RAN1이라 직접
  무관하나, cross-RAN 확장 시에도 건강도·전이 계산이 RP-WID를 타깃으로 만들지 않는다.
  본 절은 경계 확인일 뿐 재론이 아니다.
- **RAN 독립(§5.3):** RAN2~5는 각 WG의 KG·컬렉션·입력과 비준 계약을 기준으로 독립 산출합니다.
  반복되는 입력 검사와 수치 계산은 공통 모듈로 재사용할 수 있습니다. WG별 진입점에서 설정을
  전달하며, 다른 WG의 측정값이나 임계값을 복사해 완료 기준으로 사용하지 않습니다.

---

## §11. S4 결과 검수 CQ 설계 (100% PASS 게이트)

S3 구현 후 아래 CQ 전부 PASS여야 E-4 (해당 범위) 닫힘(FAIL 합리화·결과파일 없는 PASS
금지). self-judging 결과 JSON + 직접 재측정 대조.

| CQ | 검사 | PASS 기준 |
|---|---|---|
| CQ-4-1 | 필드 계약 무결성 | 전이 후에도 6 계약 필드 100% 완비 · source_tier≠official · stale 엣지에 stale_basis/stale_evidence/state_changed_run 완비 |
| CQ-4-2 | θ-무관 stale 정합 | stale 엣지 전수: 허브 ∈ §2.1 스코프 11 · §2.2 술어 재계산 일치 · 스코프 밖 stale 0 |
| CQ-4-3 | 보존 감사 | active + stale = 9,234(원 active 총량) · candidate 651,777 상태 변경 0 · E-4 자신에 의한 엣지 생성/삭제 0(cr 증설 전 기록 대비 Δ는 rels·anchors·candidate에만 정확히 E-3 cr +128,732로 귀속) |
| CQ-4-4 | SI 계약 준수 | SI 재계산 일치 + naive 시각비교 사용 흔적 0 + 판정불능 59 허브 분리 보고 존재 |
| CQ-4-5 | TDS 재현 | 쌍 재계산 일치(저장 벡터) · 신규 임베딩 0(컬렉션 point 수 불변: ran1_ts_sections 2,070 등) |
| CQ-4-6 | SCI 재현 | Gram-항등식 산출 ↔ 결정론 seed 직접 pairwise 표본 대조 일치(수치 오차 한계 내) · α 도출 기록 존재 |
| CQ-4-7 | CCR 정합 | 7클래스(CR 편입, §5-4) × 2티어 재계산 일치 + 측정불능 분리(Section 171쌍·AgendaItem 주의) 명시 |
| CQ-4-8 | θ 도출 근거 | θ_approve/θ_hold(채널별)·θ_drift가 실측 분포+방법 기록에서 도출(하드코딩 0) |
| CQ-4-9 | LLM·임베딩 0 | 실행 로그에 OpenRouter/LLM 호출 0 · Qdrant 쓰기 0 |
| CQ-4-10 | 채널-인지 준수 | meeting/agenda/cr 앵커에 θ 적용 0 · manifest에 결정론 채널 match_key 재검증 경로 기록 |

- KG 전이 외 부작용 0: Neo4j 노드 수·엣지 수 전후 동일(속성만 변경), Qdrant 전 컬렉션
  point 수 전후 동일.

---

## §12. S2(Spec 검증) 준비 + 설계 결정 해소 (공학 기본값)

**S2 = E-3 선례의 E-scoped 항목 준용**(H·V·D·X, 맹목 복사 아님): H = 앵커 운영 ∪ 심의 마이닝 정합(§0)
· V = 전 계약이 실측·재현 가능(§1~§7 수치 전부 S0 산출물 소급 가능) · D = 만료 술어·
θ 방법·게이트형 결합·정확 계산(§1~§6) · X = RAN 독립·EP-1(§10).

**설계 결정(아키텍처·실측이 강제 → 근거와 함께 해소; 억지 사용자 결정 영역 없음):**
1. **θ-무관 데모 스코프 = 11/70 정직 스코프 + era-경계만 TARGET_RELEASE 집계 활용**
   (해소). (b)안(TARGET_RELEASE 직접 대체신호) 기각 근거 = Tdoc 표적 release ≠ Spec
   대체 사건(false-join 위험). 미커버 59 = 판정 근거 미발견 명시.
2. **SCI = 전량 정확 계산**(해소). 결정론 채널 제외 후 총 3,880만 쌍은 BLAS 정확 계산
   가능 실측 규모 → 근사 불필요. fallback(결정론 표본)은 실측 런타임 불허 시에만.
3. **candidate_score = 게이트형**(해소). 라벨 부재에서 가중합 = 임의 상수 또는 순환
   (§4-1). 스칼라 융합은 라벨 확보 시 재개 가능한 known limitation.
4. **CCR = 이중 티어 병기**(해소). naive/confirmed 중 하나를 고르는 문제가 아니라 둘 다
   라벨 붙여 보고 — 단일 대표값이 오히려 §2.2 정직 원칙 위반.
5. **결정론 채널 SCI 제외**(해소). 의미 응집의 대상이 아님(개념 근거) + 9.35억 쌍(비용
   근거).

다섯 결정 모두 비가역·외부·정책 영역이 아니라 실측과 §0.1(임의 상수 금지)이 강제하는
공학 기본값이므로 여기서 해소한다. 사용자가 다르게 판단하면 S2/S3 착수 전 정정 가능.
**상태 쓰기 있는 유일한 산출 = §2 데모**이며 이는 phase-1 spec §7.2-4 (ii)로 이미
승인된 범위다.

---

## Changelog
- E-4 S1: 앵커 건강도·상태 전이 spec 최초 작성 — S0 §10 10개 measured 입력을 계약으로
  확정(만료 의미론 · θ-무관 전이 술어 · 채널-인지 θ · 게이트형 candidate_score ·
  CCR/SCI/TDS 산출 계약 · 지표 우선순위 구현 순서 · LLM 0 · CQ 게이트), 표준 동작 대비 적응
  4건(A1~A4) 명시 플래그.
- E-4 S2: 검증 프로브가 강제한 측정 정정 — §2.2 era_start 재설계(라이브 KG의 Tdoc→
  Meeting 관계 = PRESENTED_AT 123,678이고 MADE_AT 부재, Meeting 시점 속성 부재 keys
  실측 → 경계 회의 meetingNumberInt + reservationDate 형식클래스 결정론 파싱 median의
  2단계 도출로 교체; 파싱 규약 3클래스·경계 7곳 파싱률 100%·Rel-16~20 엄격 단조 실측
  포함), §2.1 TARGET_RELEASE 83,006 → 83,659 정정(S0 프로브의 LIMIT 4 상위합
  실행 산출물), 비교 연산 규약(datetime UTC 정규화, 사전식 비교 금지)과 R_max 정렬 근거
  (specRelease 숫자부, 45/45 보유) 명시. 근거 =
  logs/tsg/RAN/email/RAN1/phase-4/verification/e4_s2_probe_output.txt.
- E-4 S3(스크립트 ②): §7 실측 라벨 정정 — S0 §8의 1,894는 그룹당 C(n,2) 전체 쌍 합이고
  §7-1 정의(인접 쌍)의 실측은 1,038(구분 병기). §7-1에 well-defined 기저 제외 규칙 명문화:
  38.211-6.3.3.2에서 latest 재분할(`_v2Split`)이 oversized 원본 3벌을 각각 1..k로 독립
  재번호해 (그룹, release-span) 충돌 4그룹 발생(내용은 상이한 표/산문 — 중복 적재 아님),
  해당 끝점 쌍 25건 제외 후 분포 기저 1,013. 근거 =
  logs/tsg/RAN/email/RAN1/phase-4/s3_tds_stats.json (스크립트 ② 산출).
- E-4 하류 재계약(E-3 결정론 cr 채널 증설): candidate 523,045→651,777(anchors_total
  532,517→661,249 · rels 1,789,217→1,917,949 — Δ 전량 cr +128,732) 반영. §1-1 총계
  문면, §3 결정론 2→3채널(cr 재계산식 = 타깃 :CR `toUpper(tdocNumber)` · 상수
  0.000425), §5-4 CCR 7클래스 편입(CR 10,715/4,382/CCR_naive 0.591041/confirmed 0 ·
  CR/Tdoc 이중 라벨 10,671 비서로소 · Tdoc naive +4,054 이동의 전량 cr-귀속 프로브
  증명), §6-1 SCI 제외 논거의 cr 확장, §11 CQ-4-3/-7/-10 문면 재계약. θ·TDS·SCI·
  corroboration 계약치는 의미 채널 전용 입력이라 불변. 근거 = E-3
  step3_measured_results.md §4.2 + read-only 재측정 프로브.
