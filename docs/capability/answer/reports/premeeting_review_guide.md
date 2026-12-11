# Pre-Meeting TDoc 사전 검토 보고서 가이드

3GPP RAN1 미팅 전 FTP에 올라온 TDoc들을 기존 Agreement/결정 사항과 대조하여
충돌 가능성이 있는 TDoc을 식별하고, 표준팀의 대응 전략 검토에 사용할 데이터와 초안을 준비합니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_premeeting_review.py` |
| 출력 | `logs/capability/answer/reports/premeeting_review_{meeting}_{timestamp}.md` |
| 데이터 소스 | Neo4j KG (Phase 1-5) + Qdrant VDB (Phase 6-9) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |
| 실행 시간 | 사내 환경에서 조회·초안 생성·에이전트 작성 단계를 각각 측정 |

---

## 실행 방법

```bash
# 일반 생성 (현재 대화 작업팩 작성·재개, VectorDB + Samsung 포커스)
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --focus-company Samsung

# LLM 없이 (데이터 테이블 + 충돌 감지만)
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --no-llm

# VectorDB 없이 (KG 데이터만)
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --no-vectordb

# 최소 실행 (데이터 구조 검증용)
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --no-llm --no-vectordb
```

일반 VDB 실행에서는 연결·임베딩·조회가 모두 성공한 입력으로 충돌 점수를 계산합니다.
이 단계에서 오류나 중단이 발생하면 점수 계산과 보고서 저장 전에 실행이 종료되므로 기존
보고서는 유지됩니다. 정상 조회의 검색 결과가 0건인 경우에는 해당 결과로 계속 진행합니다.
`--no-vectordb`는 사용자가 VDB 검색을 생략한 실행입니다. 이때 W5(VDB 증거 수)는 0이며,
보고서의 점수를 비교할 때는 VDB 사용 여부와 입력 범위를 함께 확인합니다.
`--no-llm`만 지정한 실행에서는 점수 계산에 필요한 VDB 검색을 수행합니다.

`--focus-company`의 기본값은 `Samsung`입니다. 다른 회사 이름을 지정하면 해당 회사의
TDoc 선택, 도메인별 리스크 가산점(+0.03), 에이전트의 대응 권고, 회사별 상세 표에 함께
반영됩니다. 회사 이름은 대소문자를 구분하지 않는 부분 일치로 찾으므로, 보고서에서 선택된
회사명과 TDoc 목록을 확인합니다.

```bash
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --focus-company "회사 이름"
```

**사전 조건**:
- 레지스트리에 등록된 RAN1 Neo4j 파티션 실행 및 실행용 코드 폴더 `.env`의 인증 설정
- Qdrant 실행 중 (`http://localhost:6333`) — VDB 사용 시
- 서술 작성은 승인 에이전트의 근거 검토를 거쳐 진행합니다. VDB 검색에는 사내 로컬 임베딩 모델을 준비합니다.
- Phase 1-5 KG 데이터 적재 완료
- Phase 6-9 VDB 컬렉션 적재 완료 (VDB 사용 시)

---

## 보고서 구조 (6섹션 + 3부록)

```
§1 Executive Summary (LLM 합성)          ← TOP-3 리스크 도메인 + 핵심 대응 포인트
§2 대상 TDoc 현황                         ← 건수, 회사별, Agenda별 통계
§3 충돌 분석 (핵심 섹션)                   ← 도메인별 기존 Agreement 대비 충돌 후보
  3.1~3.N 도메인별: 현황 → 주의사항 → FFS → 대응 권고
§4 Spec 영향 분석                         ← 어떤 TS Section/CR이 영향받는지
§5 회사별 포지션 분석                      ← 주요 회사 영향도 스코어
§6 대응 권고 및 Action Items (LLM 합성)   ← 플레이북(🟦) + 모니터링(🟨) + 체크리스트
부록 A: 충돌 후보 TDoc-Agreement 상세
부록 B: VectorDB 검색 증거
부록 C: 약어 목록
```

---

§2.2의 회사 지표는 제출 Tdoc 수와 그 회사 Tdoc을 직접 참조한 서로 다른 Agreement 수를 함께 보여줍니다. 제출 100건당 참조 Agreement 수는 `100 × 참조 Agreement 수 / 제출 Tdoc 수`이며 100을 넘을 수 있습니다. 영향도는 기존식 `제출 Tdoc 수 × 1.0 + 참조 Agreement 수 × 2.0`을 회사별 최댓값으로 정규화합니다. 두 지표는 기고문 채택률과 구분합니다.

## 데이터 흐름

```
Phase 1-5 KG (Neo4j)          Phase 6-9 VDB (Qdrant)
┌─────────────────┐           ┌─────────────────┐
│ TDoc 메타데이터  │           │ TDoc 본문 chunks │ (Phase-6)
│ Agreement 원문   │           │ TS Section chunks│ (Phase-7)
│ Section 계층     │           │ CR 변경 chunks   │ (Phase-8)
│ CR→Section 관계  │           │ TR Section chunks│ (Phase-9)
│ TR→Spec 관계     │           └────────┬────────┘
└────────┬────────┘                     │
         │                              │
         ▼                              ▼
┌─────────────────────────────────────────────┐
│  [1/5] Neo4j 데이터 추출                     │
│  fetch_*() 함수 9개 → data dict              │
├─────────────────────────────────────────────┤
│  [2/5] VectorDB 시맨틱 검색                  │
│  run_vdb_searches() → vdb_results dict       │
├─────────────────────────────────────────────┤
│  [3/5] 충돌 감지 분석                        │
│  detect_conflicts() → conflicts list         │
│  - 도메인 분류 → Agreement 매칭 → 리스크 스코어│
├─────────────────────────────────────────────┤
│  [4/5] LLM 합성                              │
│  synthesize_*() → 도메인별 한국어 분석 텍스트   │
│  → 후처리 파이프라인 (4단계)                   │
├─────────────────────────────────────────────┤
│  [5/5] 보고서 생성                           │
│  build_report() → Markdown 파일              │
└─────────────────────────────────────────────┘
```

---

## 기술 도메인 매핑

Agenda Item 번호 기반 자동 분류 (`DOMAIN_MAP`):

| 도메인 | Prefix | Related Maintenance | 설명 |
|:-------|:-------|:-------------------|:-----|
| AI/ML 기반 CSI 압축 | `10.1` | `8.1.` | AI/ML CSI 피드백, 데이터 수집, 모델 페어링 |
| SRS/CSI 개선 | `10.2` | — | SRS 전송 개선, 초기 SRS/CSI 트리거링 |
| Ambient IoT (R2D/D2R) | `10.3` | — | Rel-20 R2D/D2R 평가 시나리오 |
| NR ISAC | `10.5` | — | 통합 센싱 및 통신 성능 지표 |
| NTN 비지상 네트워크 | `10.6`, `8.11` | — | GNSS-resilient, NR-NTN/IoT-NTN 유지보수 |
| 6G 무선 인터페이스 | `11.` | — | 6GR 설계 방향, 파형, SCS |
| MIMO/빔관리 | `8.2`, `8.4` | — | 빔 관리, CSI 개선, mTRP, 3TX Codebook |
| **Rel-19 Maintenance 및 기타** | *(나머지 전부)* | — | catch-all 도메인 |

**매칭 규칙**: 긴 prefix부터 매칭 (예: `8.11`이 `8.1`보다 우선)

**catch-all 2단계 재분류** (v1.3+):
1. TDoc 제목 키워드로 알려진 도메인에 매칭 시도
2. 실패 시 `agendaDescription` 기반 하위 그룹핑 (예: `AI: Further NR coverage enhancements`)

---

## Neo4j / Qdrant 쿼리 목록

### Neo4j 쿼리

| 함수 | 데이터 | 사용 위치 |
|:-----|:-------|:---------|
| `fetch_meeting_info()` | 미팅 기본 정보 (번호, WG) | 표지 |
| `fetch_tdocs_for_meeting()` | 이번 미팅 전체 TDoc 목록 | §2, §3, §5 |
| `fetch_prior_agreements()` | 회의 번호 기준 이전 5범위의 Agreement | §3 충돌 분석 |
| `fetch_company_breakdown()` | 회사별 TDoc 건수 | §2, §5 |
| `fetch_agenda_resolution_counts()` | Agenda별 Resolution 분포 | §2 |
| `fetch_section_cr_history()` | Section별 CR 이력 (번호 기준 이전 5범위, 최대 500행) | §4 이력과 Hot Section 집계 |
| `fetch_open_ffs_items()` | 회의 번호 기준 이전 5범위의 FFS 표시 Agreement (최대 100행) | §3 FFS 연계 |
| `fetch_agenda_desc_lookup()` | Agenda 설명 텍스트 | 도메인 분류 |
| `fetch_tdoc_references()` | 이번 미팅 Agreement→TDoc 참조 | 추출 데이터의 `tdocReferences` |

### Qdrant VDB 검색

기본 실행의 `run_vdb_searches()`는 도메인별로 아래 세 컬렉션을 조회합니다.

| 컬렉션 | 용도 |
|:-------|:-----|
| `ran1_ts_sections` (Phase-7) | 관련 TS Section 증거 |
| `ran1_cr_chunks` (Phase-8) | 관련 CR 변경 증거 |
| `ran1_tr_sections` (Phase-9) | 관련 TR Section 증거 |

기본 실행에서 전달하는 제출 TDoc 정보는 제목·회사·상태 등 메타데이터입니다.
충돌 검토에서는 메타데이터와 원문 본문의 근거 범위를 구분합니다. 본문에 있는 파라미터 값이나
변경 제안은 해당 TDoc 원문을 추가로 확인합니다.

---

## 리스크 스코어링 (5축)

`_compute_risk_score()` — v1.4에서 도입된 다차원 리스크 스코어:

| 축 | 가중치 | 정규화 | 의미 |
|:---|:------:|:-------|:-----|
| W1: 기존 합의 건수 | 0.30 | min(count, 30) / 30 | 과거 Agreement가 많을수록 충돌 영역 넓음 |
| W2: 최근 비율 | 0.25 | recent / max(total, 1) | 대상 회의와 번호 차이가 2 이내인 과거 Agreement 비율 |
| W3: FFS 기록 | 0.15 | min(count, 5) / 5 | 조회한 과거 FFS 기록의 건수 |
| W4: TDoc 활동 | 0.15 | min(count, 20) / 20 | 이번 미팅 TDoc 건수 |
| W5: VDB 증거 | 0.15 | min(count, 10) / 10 | 시맨틱 검색 관련 증거 수 |

**보너스**: `--focus-company`로 선택한 회사의 TDoc이 해당 도메인에 포함되면 +0.03.
이 스코어는 검토 순서를 정하는 가중 지표이며, 실제 충돌이 발생할 확률과 구분합니다.
FFS 입력은 위 조회 범위의 기록입니다. 현재 해결 여부는 원 FFS와 후속 결정의
대상·조건을 연결한 근거로 확인합니다.

**분류 기준**:
- 🔴 **HIGH**: score >= 0.65
- 🟡 **MEDIUM**: score >= 0.30
- 🟢 **LOW**: score < 0.30

---

## 충돌 감지 알고리즘

`detect_conflicts()` 핵심 흐름:

```
1. TDoc 도메인 분류
   └─ classify_agenda_item() → named domain 또는 catch-all
   └─ v1.6: named domain TDoc도 content 키워드 체크 → 다른 도메인이면 재분류

2. catch-all TDoc 재분류 (v1.3)
   └─ 1단계: 제목 키워드 → 알려진 도메인으로 이동
   └─ 2단계: agendaDescription 기반 하위 그룹핑

3. Agreement 도메인 분류 — _classify_agreement_domain() 3단계:
   └─ (a) content 키워드 매칭 → domain 후보
   └─ (b) agenda 교차검증: agenda가 다른 named domain이면 agenda 우선
   └─ (c) v1.7 핵심: catch-all agenda일 때 domain prefix 역검증
       → domain의 prefix에 agenda가 안 속하면 키워드 불신뢰 → 다음 단계로

4. TDoc-Agreement 매칭
   └─ exact: 같은 도메인 내 매칭
   └─ fuzzy: agendaDescription 유사도 (v1.6: 임계값 4, 불용어 20개)

5. 리스크 스코어 산출 → HIGH/MEDIUM/LOW 분류 → 스코어 내림차순 정렬
```

---

## LLM 합성 파이프라인

### 합성 함수

| 함수 | 서술 작성 대상 | 역할 |
|:-----|:--------:|:-----|
| `synthesize_executive_summary()` | 요약 | §1 TOP-3 리스크 + 핵심 대응 |
| `synthesize_conflict_analysis()` | 도메인별 분석 | §3 도메인별 충돌 분석 |
| `synthesize_recommendations()` | 대응 권고 | §6 대응 권고 + Action Items |

### 충돌 등급 체계

§3에서 사용하는 증거 등급:

| 등급 | 의미 | 충돌유형 택1 |
|:-----|:-----|:-----------|
| **[A] 직접 충돌** | Agreement를 명시적으로 변경/폐기 | `Spec-text-conflict` / `Procedure-conflict` / `Parameter-range-conflict` |
| **[B] 해석 리스크** | 기존 합의 범위 확장/모호화 | `Scope-expansion` / `Terminology-ambiguity` / `Implicit-override` |
| **[C] 주제 인접** | 직접 충돌은 없으나 인접 | (태그 없음) |

기본 입력의 TDoc 메타데이터로는 [B]/[C] 후보를 검토하고 원문 확인 대상을 정합니다.
[A] 직접 충돌을 판단할 때는 제안 TDoc 본문과 해당 Agreement 원문을 함께 대조합니다.

### 후처리 파이프라인 (4단계)

LLM 출력 텍스트에 순차 적용:

```
1. latex_to_readable()       — 지원 수식의 표시용 텍스트 변환, 미지원 수식 원문 유지
2. _fix_llm_heading_level()  — Markdown heading 레벨 표준화
3. _remove_meta_statements() — LLM 메타 발화 제거 ("이 분석은...", "요약하면...")
4. _fix_conflict_grade()     — [A] 등급 판정 규칙 위반 자동 교정 (v1.7 R22)
```

수식 표시의 지원 구문과 원문 보존 기준은 [미팅 보고서 가이드](meeting_report_guide.md#수식의-표시용-텍스트-변환-부록용)를 따릅니다.

---

<a id="a-등급-가드레일"></a>

## [A] 등급 판정 규칙

### 문제

승인 에이전트가 작성한 [A] 등급 서술은 AGR ID 인용과 대조합니다. 아래 후처리는 등급·인용 형식을 검사하며, 인용 원문이 결론을 뒷받침하는지는 별도로 확인합니다.

### 해법: 프롬프트 + 코드 후처리 2중 방어

**프롬프트의 판정 규칙** (v1.7 R20) — LLM에게 규칙 전달:
1. 구체적 AGR ID (AGR-XXX-...) 인용 필수
2. 충돌유형은 3개만 허용 (`Spec-text-conflict` / `Procedure-conflict` / `Parameter-range-conflict`)
3. "가능성", "잠재적" 등 불확실 표현이 있으면 [A] 불가

**코드 후처리** `_fix_conflict_grade()` (v1.7 R22) — 결정론적 교정:

| 규칙 | 감지 조건 | 교정 |
|:-----|:---------|:-----|
| [B] 전용 유형 | `[A/Scope-expansion]`, `[A/Terminology-ambiguity]`, `[A/Implicit-override]` | → `[B/...]` |
| 불확실 표현 | 같은 번호 항목 블록 내 불확실 표현 존재 | → `[B/...]` |
| AGR ID 미인용 | 같은 번호 항목 블록 내 `AGR-\d+-...` 패턴 없음 | → `[B/...]` |

**불확실 표현 패턴** (`_UNCERTAIN_PHRASES`):
```
가능성 | 잠재적 | 간접적 | 미칠 수 있 | 변경될 수 있 | 이어질 수 있 |
야기할 수 있 | 유발할 수 있 | 영향을 미칠 | 않으나 | 않지만 | 아니지만 |
불분명 | 모호 | 불확실 | 확인이 필요 | 만약 | 할 수 있
```

**운영 기준**: 프롬프트에는 작성 규칙을 전달하고, 후처리로 형식을 검사한 뒤 승인 에이전트가 원문과 결론을 대조합니다.

---

## 버전 이력

| 버전 | 주요 변경 |
|:-----|:---------|
| **v1.3** | catch-all 재분류, heading 통일, VDB 인용 확대 |
| **v1.4** | 5축 리스크 스코어, 시간축 Agreement 분류, [A/B/C] 등급, P0-P3, Hot Section |
| **v1.5** | 도메인별 회사 TDoc 매핑, 기간 라벨, 충돌유형 태그, 대응 플레이북 |
| **v1.6** | agenda 교차검증, content 재분류, fuzzy 불용어, [A] 작성 규칙, 모드 분기 |
| **v1.7** | catch-all prefix 역검증, [A] 충돌유형 검사, 후처리 교정 |
| **현재 운영 경로** | `--focus-company`를 분석·스코어·프롬프트·상세 표에 반영, 메타데이터와 원문 검토 범위 구분 |

### 개선 목록 상세 (R1~R22)

| # | 변경 | 카테고리 |
|:--|:-----|:---------|
| R1 | 다차원 리스크 스코어 (5축 가중) | 스코어링 |
| R2 | 시간축 Agreement 분류 (최근/중기/초기) | 데이터 구조 |
| R3 | LLM 충돌 증거 등급 [A]/[B]/[C] | 프롬프트 |
| R4 | Samsung TDoc P0-P3 우선순위 분류 | 데이터 구조 |
| R5 | Hot Section 분석 (대상 회의와 번호 차이 3 이내인 과거 CR 2건+) | 분석 |
| R6 | 회사 영향도 스코어 | 스코어링 |
| R7 | Executive Summary 리스크 스코어 반영 | 프롬프트 |
| R8 | 도메인별 Samsung TDoc 매핑 (오연결 방지) | 프롬프트 |
| R9 | TDoc/Agreement 기간 라벨 명확화 | 프롬프트 |
| R10 | 충돌유형 태그 추가 (Spec-text-conflict 등) | 프롬프트 |
| R11 | Hot Section에 TDoc 번호 포함 | 데이터 |
| R12 | 삼성 3줄 플레이북 (지킬/열어줄/대안) | 프롬프트 |
| R13 | Agreement 도메인 agenda 교차검증 | 도메인 분류 |
| R14 | named domain TDoc content 재분류 | 도메인 분류 |
| R15 | fuzzy matching 불용어 확대 + 임계값 상향 | 매칭 |
| R16 | [A] 등급 AGR ID 필수 인용 규칙 | 프롬프트 |
| R17 | 플레이북 vs 모니터링 모드 분기 | 프롬프트 |
| R18 | Executive Summary TOP-3 리스크 구조 | 프롬프트 |
| R19 | catch-all agenda prefix 역검증 (NTN fix) | 도메인 분류 |
| R20 | [A] 충돌유형 교차검증 강화 | 프롬프트 |
| R21 | §6 [A/B/C] 금지 + 모니터링 차별화 | 프롬프트 |
| R22 | `_fix_conflict_grade()` 후처리 자동 교정 | 코드 후처리 |

---

## 품질 검토 기준

| 축 | 평가 내용 | 배점 |
|:---|:---------|:----:|
| 구성/가독성 | 보고서 구조, 흐름, 시각적 명확성 | /10 |
| 리스크 스코어링 | 5축 스코어 정확성, HIGH/MEDIUM/LOW 분류 타당성 | /10 |
| 기술 정확성 | 도메인 분류 정확, [A/B/C] 등급 적절, NTN 등 false positive 없음 | /10 |
| 의사결정 지원력 | 구체적 TDoc/AGR 인용, 실행 가능한 권고, 플레이북 품질 | /10 |
| 종합 | 위 4축 가중 평균 | /10 |

평가할 때는 사용한 회의·DB 범위, 원문 ID, 생성 파일, 평가자와 판정 근거를 함께
기록합니다. 입력 범위가 같은 산출물을 비교하고, 점수와 근거를 함께 검토합니다.

---

## 검증 체크리스트

보고서를 생성한 뒤 아래 항목을 확인합니다.

### 1. [A] 등급 전수 조사

```bash
REPORT="logs/capability/answer/reports/premeeting_review_RAN1_122b_YYYYMMDD_HHMMSS.md"  # 실제 생성 파일 경로로 변경
rg -n '\[A/' "$REPORT"
```

- 각 `[A]` 항목의 Agreement 원문과 제안의 충돌 조건을 대조하고, 인용 형식 검사와 의미 검토를 함께 기록합니다.
- 과거 L124 재현 예제의 `[A]` 0건은 해당 fixture의 관측값입니다. 새 회의의 기대 개수는 실행 근거로 판단합니다.

### 2. Agenda와 도메인 분류 대조

```bash
rg -n 'AGR-.*-9\.12' "$REPORT"
```

- 위 검색은 기존 `9.12.x` 분류 사례를 찾아보는 예입니다. 대상 회의의 Agenda 설명과 현재 `DOMAIN_MAP`을 기준으로 분류를 확인합니다.
- 검색된 Agreement가 NTN 도메인에 들어 있다면 원문 주제, Agenda 번호, `_classify_agreement_domain()`의 prefix 검사를 함께 대조합니다.

### 3. §6 권고 섹션 충돌 태그 금지

```bash
awk '/^## 6\./,0' "$REPORT" | rg '\[A/|\[B/|\[C\]'
```

- **기대**: 0건 ([A/B/C] 태그는 §3에서만 사용)

### 4. 모니터링 도메인 차별화

```bash
rg -n '경쟁사 동향' "$REPORT"
```

- 검색된 문장은 구체적인 TDoc·회사·FFS 등 해당 도메인의 근거를 담는지 확인합니다.
- 🟨 도메인별로 검토할 기술 이슈와 후속 확인 대상을 명시합니다.

### 5. 도메인 분류 정상 확인

`--no-llm` 모드로 실행한 뒤 각 도메인의 TDoc·Agreement 건수를 해당 자료와 대조합니다.
특히 catch-all("AI: ...") 도메인에 다른 도메인의 TDoc이 포함되었는지 제목과 Agenda 설명을 확인합니다.

---

## 주의사항 & 교훈 (Lessons Learned)

### 🔴 NTN catch-all Agreement false positive

**문제**: agenda 9.12.x(CA switching, MCE)가 catch-all로 분류된 후, Agreement content에 NTN 키워드가 있어 NTN 도메인으로 잘못 분류됨.

**근본 원인**: `_classify_agreement_domain()`에서 catch-all agenda의 content 키워드를 무조건 신뢰. NTN domain의 prefix(`10.6`, `8.11`)에 `9.12.x`가 속하는지 역검증 없음.

**해법** (v1.7 R19): `_agenda_in_domain()` 헬퍼 추가. catch-all agenda일 때, 키워드로 도출된 domain의 prefix에 해당 agenda가 실제로 속하는지 확인. 안 속하면 키워드 불신뢰.

**교훈**: 키워드 매칭은 false positive 위험이 높다. 특히 3GPP 기술 용어는 여러 도메인에 걸쳐 사용되므로, 반드시 agenda prefix라는 구조적 단서로 교차검증해야 한다.

### [A] 등급 인용 검증

**검사 대상**: [A] 등급 서술의 AGR ID와 원문 인용.

**확인 방법**: `_fix_conflict_grade()`의 등급·인용 형식 검사와 실제 Agreement 본문 대조를 함께 수행합니다.

**후처리** (v1.7 R22): `_fix_conflict_grade()`는 규칙에 맞춰 등급을 교정합니다. 기술적 결론의 정확성은 연결된 근거로 검토합니다.

**완료 확인 기준**: 등급·인용 형식 검사 결과와 원문 근거를 함께 보존합니다. 사내 신규 데이터에 대한 품질 평가는 별도로 수행합니다.

### 🟡 모니터링 도메인 획일성

**문제**: 삼성 TDoc이 없는 🟨 도메인 6개 모두 "경쟁사 동향을 면밀히 주시" 같은 동일 패턴.

**근본 원인**: LLM에 도메인별 차별화 컨텍스트(TDoc 건수, 주요 회사, FFS 건수)를 전달하지 않음.

**해법** (v1.7 R21): `_get_top_companies()` 헬퍼로 도메인별 주요 회사 추출, 프롬프트에 구체적 수치 주입. 프롬프트에 "각 도메인은 서로 다른 기술 이슈 필수" 규칙 추가.

### 🟡 fuzzy matching false positive

**문제**: fuzzy 매칭으로 연관 없는 TDoc-Agreement가 매칭됨.

**해법** (v1.6 R15): 불용어 8→20개 확대, fuzzy 임계값 3→4 상향.

**교훈**: fuzzy matching은 편리하지만, 3GPP 문서 제목에 공통 키워드가 많아 false positive가 빈번하다. 불용어 목록과 임계값을 보수적으로 설정해야 한다.

### 🟡 MIMO 도메인 A-IoT TDoc 혼입

**문제**: Ambient IoT TDoc이 제목 키워드("R2D")로 MIMO 도메인에 잘못 분류.

**해법** (v1.6 R14): named domain TDoc도 content 키워드 체크 → 다른 named domain이면 재분류.

**교훈**: named domain이라도 agenda 분류를 무조건 신뢰하면 안 된다. content 기반 교차검증 필요.

### 작성·검토 시 확인할 사항

- **구성/가독성**: 보고서의 제목 구조와 표·인용 위치를 확인합니다.
- **기술 정확성**: 등급·인용 후처리 결과를 확인하고 원문과 기술적 결론을 대조합니다.
- **의사결정 지원력**: 회사별 포지션·시점·반대 근거가 작성 컨텍스트와 보고서에 연결되는지 확인합니다.

사내 환경에서 작성 품질과 소요 시간을 별도로 측정합니다.

---

## 다른 미팅 적용 가이드

### 미팅 번호만 변경하면 되는 경우

같은 RAN1 미팅(예: RAN1#123)이라면:
```bash
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#123 --focus-company Samsung
```

**전제**: 해당 미팅의 TDoc이 Phase-1 KG에 적재되어 있어야 함.

### DOMAIN_MAP 업데이트가 필요한 경우

Agenda 구조가 변경될 때 (예: 새로운 Study Item 추가):

1. `scripts/capability/answer/reports/generate_meeting_report.py`의 `DOMAIN_MAP` 수정
   - 새 prefix 추가 또는 기존 prefix 변경
2. `generate_premeeting_review.py`는 같은 `DOMAIN_MAP`을 import하므로 자동 반영
3. `--no-llm` 모드로 도메인 분류 결과 확인
4. catch-all로 남은 TDoc의 제목과 Agenda 설명을 검토하고, 반복되는 새 주제에 맞춰 `DOMAIN_MAP` 보강

### 새 미팅 적용 시 체크포인트

1. `--no-llm --no-vectordb` 모드로 데이터 추출 정상 확인
2. 도메인별 TDoc/Agreement 건수가 상식적 범위인지 확인
3. catch-all 도메인 비율 확인 (높으면 DOMAIN_MAP 보강)
4. 전체 생성 후 검증 체크리스트 5개 항목 수행

---

## 관련 문서

| 문서 | 경로 |
|:-----|:-----|
| 미팅 보고서 생성기 가이드 | `docs/capability/answer/reports/meeting_report_guide.md` |
| 보고서 카탈로그 | `docs/capability/answer/reports/report_catalog.md` |
| Phase-1 Spec (TDoc 온톨로지) | `docs/tsg/RAN/formal/RAN1/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md` |
| Phase-2 Spec (Final Report) | `docs/tsg/RAN/formal/RAN1/phase-2/design-spec/tdoc_ontology_specs(Final_report).md` |
| Phase-3 Spec (TS) | `docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md` |
| Phase-4 Spec (CR) | `docs/tsg/RAN/formal/RAN1/phase-4/design-spec/tdoc_ontology_specs(CR).md` |
| Phase-5 Spec (TR) | `docs/tsg/RAN/formal/RAN1/phase-5/design-spec/tdoc_ontology_specs(TR).md` |
| Phase-7 Spec (TS VectorDB) | `docs/tsg/RAN/formal/RAN1/phase-7/design-spec/tdoc_vectordb_specs(TS).md` |
| Phase-8 Spec (CR VectorDB) | `docs/tsg/RAN/formal/RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md` |
| Phase-9 Spec (TR VectorDB) | `docs/tsg/RAN/formal/RAN1/phase-9/design-spec/tdoc_vectordb_specs(TR).md` |
