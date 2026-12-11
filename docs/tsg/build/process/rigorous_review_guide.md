# WG 전체 엄밀 검수 가이드 (Rigorous Review Guide)

> 전수의 단위: 문서·코드·CQ 파일은 전체 원문을 읽고, 수량은 대상 전체를 집계한다. 개별 본문의 의미·원본 자료와의 대응을 표본으로 검증할 때는 모집단·선정 방법·크기·관측 범위를 별도로 기록한다. 저장된 수량과 실제 서비스 재측정은 구분하고, DB·모델 실행은 해당 작업의 승인 범위에서 수행한다.


> 한 WG의 Phase 0~11 구현 완료 후, 다음 WG로 넘어가기 전 수행하는 **최종 품질 게이트**.
> 필수 검수 방법은 **전체 파일 통독과 증거 기반 대조**다. 키워드 검색은 위치를 찾는 데 사용하며, 파일을 읽고 근거를 대조하는 절차를 대신할 수 없다.

---

## 적용 대상

- 한 WG(RAN1~RAN5)의 Phase 0~11 구현과 CQ 검증이 모두 완료된 시점
- 다음 WG로 넘어가기 전 또는 기능 인수·운영 전달 전
- 이전에 완료 선언한 WG를 재검수할 때

이 절차는 구축한 WG 전체의 인수 검수에 사용한다. 첫 설치의 소량 검증은
[설치 안내](../../../common/process/internal_install_guide.md)의 범위와 명령을 따른다.
검수에 필요한 DB·모델은 현재 단계에 해당하는 것만 순차 실행하며, 실행 전후 자원을 확인한다.

## 필수 적용 원칙

| # | 필수 원칙 | 완료 확인 |
|---|------|-----------|
| 1 | **전체 통독** — 파일을 처음부터 끝까지 읽는다 | 검색 결과와 별도로 전체 원문의 검수 기록을 남긴다 |
| 2 | **증거 기반** — 발견 사항은 file:line + 원문 인용 | 요약과 함께 해당 위치와 원문을 제시한다 |
| 3 | **4중 교차 참조** — Spec ↔ 구현 ↔ docs ↔ 인스턴스 | 네 대상의 대응을 모두 확인한다 |
| 4 | **수치 전수 대조** — 현재 상태를 설명하는 수치는 재집계하고, 과거 관측은 당시 근거와 대조 | 입력 범위·판본·시점·집계 방법과 서비스 재실행 여부를 기록한다 |
| 5 | **Phase/파일/CQ 전수 검사** | 유사한 파일도 각각 검수 대상에 포함한다 |
| 6 | **5개 영역 완료** | 한 영역이라도 빠지면 검수 미완료로 기록한다 |

완료 여부는 아래 5개 영역의 검수 기록과 근거로 판단한다. 한 영역이라도 누락되면 검수 미완료로 기록한다.

---

## 5개 검수 영역

각 Phase마다 **5영역 전부**를 순서대로 수행. 하나라도 빠지면 Phase 검수 미완료.

### 영역 1: Spec 통독

**목적**: Spec이 요구하는 내용을 구조화된 체크리스트로 추출. 이후 영역 2~5의 대조 기준.

**대상**: `docs/tsg/RAN/formal/{WG}/phase-{N}/design-spec/*.md` 전체 파일

**수행 방법**:
1. **파일 목록 수집** — `ls docs/tsg/RAN/formal/{WG}/phase-{N}/design-spec/` 전수 목록. 파일 누락 0건 확인.
2. **각 파일 처음부터 끝까지 읽기** — 스크롤/건너뛰기 금지. 줄 번호 인지 상태로 통독.
3. **요구사항 추출** — 다음 항목을 빠짐없이 기록:
   - Step 목록 (N단계)
   - 입력/출력 데이터 경로
   - 스키마 정의 (노드/관계/속성/청크 구조)
   - 수치 목표 (Appendix A: P{N}-V{NN})
   - 파서 전략 (A/B/C/D, chunk 크기, 토큰 한도)
   - CQ 목록 + 카테고리 + 기대 결과
4. **내부 일관성 검증**:
   - Appendix A 수치 vs 본문 수치 동일한가
   - Step N에서 언급한 산출물이 Step N+1 입력과 매칭되는가
   - 예시 인스턴스(TDoc/CR/TR 번호)가 실제 해당 WG 범위인가
   - 이전 WG 도메인 잔류 0건 (R3-/RAN3# 등)

**산출물**: `{phase-N}_spec_checklist.md` — Step별/수치별/스키마별 체크리스트

**금지 사항**:
- grep으로 키워드 찾고 "없음" 결론
- Spec 파일 일부만 읽고 "공통 구조니까 OK"
- Appendix A만 읽고 본문 생략

---

### 영역 2: 구현(스크립트) 검수

**목적**: 스크립트가 Spec 요구사항을 **빠짐없이 + 정확히 + 과하지 않게** 구현했는지 검증.

**대상**:
- `scripts/tsg/RAN/formal/{WG}/phase-{N}/` 전체
- Python 파일 전수

**수행 방법**:
1. **파일 목록 수집** — `find scripts/tsg/RAN/formal/{WG}/phase-{N} -name "*.py"` 전수. 누락 0건.
2. **각 파일 처음부터 끝까지 읽기** — import 블록까지 포함.
3. **체크리스트 대조** — 영역 1에서 만든 Spec 체크리스트의 각 항목에 대해:
   - `[구현O]` 해당 Spec 요구사항을 구현한 코드의 file:line + 원문 인용
   - `[미구현]` Spec에 있는데 코드에 없음 → 이슈 기록
   - `[과잉]` Spec에 없는데 코드에 있음 → Spec-out-of-scope 기록
4. **각 스크립트별 5항목 확인**:
   | 항목 | 확인 내용 |
   |------|----------|
   | 입력 | Spec에 명시된 입력 경로 사용? 파일 존재 여부 체크? |
   | 출력 | Spec에 명시된 출력 경로? 스키마 일치? |
   | 에러 처리 | 예외 처리 범위 + 로깅 |
   | 엣지케이스 | 빈 입력/대용량/중복/Unicode 처리 |
   | 의존성 | 환경변수/포트/password 하드코딩 여부 |
5. **Hidden issue 탐색**:
   - 하드코딩된 경로/포트/ID
   - 중복 로직 (DRY 위반)
   - Dead code / 주석 처리된 코드 블록
   - TODO/FIXME/XXX 마커
   - 이전 WG 잔류 (R3- 패턴, 7689 포트 등)

**산출물**: `{phase-N}_impl_review.md` — 체크리스트 대조 결과 + 이슈 목록

**금지 사항**:
- `grep import` 만으로 "의존성 OK" 판단
- 함수 시그니처만 보고 "기능 OK" 판단
- 한 파일만 읽고 "나머지도 비슷할 것" 추론

---

### 영역 3: Docs 검수

**목적**: docs가 주장하는 **모든 수치와 경로**가 실제와 일치하는지 검증.

**대상**:
- `docs/tsg/RAN/formal/{WG}/phase-{N}/README.md`
- `docs/tsg/RAN/formal/{WG}/phase-{N}/step*.md` 전체
- Spec이 아닌 일반 docs (Spec은 영역 1)

**수행 방법**:
1. **파일 목록 수집** — `find docs/tsg/RAN/formal/{WG}/phase-{N} -name "*.md" -not -path "*design-spec*"` 전수.
2. **각 파일 처음부터 끝까지 읽기**.
3. **수치 추출** — docs에 나오는 **모든 숫자**를 표로 기록:
   - 노드/관계 수, 청크 수, 포인트 수
   - CQ PASS/FAIL/WARN 카운트
   - 파일 수, 회의 수, TS/TR 수
4. **실측 대조** — 각 수치를:
   - Neo4j/Qdrant: 직접 쿼리로 재계산
   - 파일 수: `find` + `wc` 재계산
   - CQ: logs/tsg/RAN/formal/{WG}/phase-{N}/cq_*_results.json에서 읽기
5. **경로 검증** — docs에 나오는 모든 파일/디렉토리 경로:
   - 실제 존재 여부 확인
   - 언급된 스크립트 실행 가능성
6. **일관성 검증**:
   - README 수치 vs step*.md 수치
   - step 간 입력/출력 연결 정합성
   - 이전 WG 도메인 잔류 0건
   - 실제 CQ 결과 파일의 수치와 일치 (교훈 28)

**산출물**: `{phase-N}_docs_review.md` — 모든 수치/경로 대조표 + 불일치 목록

**금지 사항**:
- docs 수치를 "과거에 검증했을 것"으로 신뢰
- 주요 수치만 확인하고 부수 수치 생략
- 경로 일부만 샘플링

---

### 영역 4: 인스턴스(데이터) 검수

**목적**: Neo4j/Qdrant의 전체 대상·건수·식별자·필수 속성 제약을 Spec과 대조한다. 본문 의미와 원본 자료별 대응을 표본으로 검증한 경우에는 그 범위를 별도로 기록한다.

**대상**:
- Neo4j: 해당 WG의 모든 노드 라벨/관계 타입
- Qdrant: 해당 WG에 실제 구축한 기본 컬렉션(tdoc_chunks, ts_sections, cr_chunks, tr_sections)과 추가·시험 컬렉션

**수행 방법**:

#### Neo4j (Phase 1~5)
1. **전수 조회**:
   ```cypher
   MATCH (n) RETURN labels(n) AS labels, count(*) AS cnt ORDER BY cnt DESC
   MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS cnt ORDER BY cnt DESC
   ```
2. **각 라벨의 속성 확인** — 필수 속성 제약은 전체를 집계하고, 개별 값·원문 대응은 모집단과 선정 근거를 기록한 표본으로 확인한다.
3. **고아 노드** — 관계 0개 노드 탐색
4. **WG 접두사 일관성**:
   ```cypher
   MATCH (t:Tdoc) WHERE NOT t.tdocNumber STARTS WITH $tdocPrefix RETURN t LIMIT 5
   MATCH (m:Meeting) WHERE NOT m.canonicalMeetingNumber STARTS WITH $meetingPrefix RETURN m LIMIT 5
   ```
   선택한 WG의 레지스트리 값으로 파라미터를 지정한다. RAN1은 각각 `R1-`과 `RAN1#`이다.
5. **필수 속성 null 체크** — Spec에 "required" 속성이 실제 null 비율

#### Qdrant (Phase 6~9)
1. **컬렉션 전수 조회**: `get_collections()` 결과를 선택한 구축 범위·레지스트리와 대조한다. 기본 계열 외에 파생 본문·이메일·시험 컬렉션도 실제 사용하는 경우 포함한다.
2. **포인트 수 vs 파싱 결과 수** — `vectordb/parsed/{tdocs,ts,cr,tr}/{WG}/`와 대조
3. **payload 필드 완전성**:
   - 해당 컬렉션 명세가 요구하는 필드·형식·빈값 허용 조건을 고정하고, 전체 대상의 위반 건수를 집계한다.
   - TDoc·TS·CR·TR의 서로 다른 식별자와 payload 계약을 각각 적용한다.
4. **벡터 정상성** — 선택한 모델의 차원·유한값·영벡터 조건을 확인하고, 전체 점검과 표본 점검의 범위를 구분해 기록한다.
5. **Alias 현황** — Phase 10/11이 기대하는 네이밍(`{wg}_*`)과 실제 컬렉션/alias 매칭

#### Phase 10~11 (Update Pipeline)
- 마지막 실행 로그 확인
- state 파일 정상성
- Neo4j+Qdrant 양쪽 정합성

**산출물**: `{phase-N}_instance_review.md`
- 노드/관계/포인트 수 실측표
- 이슈 목록 (고아, 빈값, 이전 WG 잔류, 네이밍 불일치)

**금지 사항**:
- 노드 수만 확인하고 payload 내용 미확인
- 컬렉션 존재만 확인하고 포인트 수 생략
- "예전에 PASS였으니 OK" 판단

---

### 영역 5: CQ 검수

**목적**: CQ 데이터셋이 유효하고, 결과 파일이 존재하며, 보고 수치가 실측과 일치하는지 검증.

**대상**:
- CQ 데이터셋: `logs/tsg/RAN/formal/{WG}/phase-{N}/cq_test_dataset.json`
- CQ 결과: `logs/tsg/RAN/formal/{WG}/phase-{N}/cq_*_results.json`

**수행 방법**:
1. **CQ 데이터셋 전수 읽기** — 모든 CQ의 내용을 읽고:
   - 검색어/Cypher가 구체적인가 (placeholder 금지)
   - expected 값이 **검색 결과에서 복사된 순환검증**은 아닌가 (교훈 29)
   - `selection_method` 필드 존재 (권장)
   - 이전 WG TDoc/미팅 번호 잔류 0건
2. **결과 파일 존재 확인** — 모든 CQ 결과 JSON 파일의 존재 (교훈 28)
3. **결과 vs docs 대조** — 결과 파일의 PASS/FAIL/WARN/SKIP/DEFER 카운트가 docs 주장과 일치
4. **FAIL/WARN/SKIP/DEFER 개별 분석**:
   - FAIL: 원인 분석 + 수정 여부 + 현재 PASS인지 재실행
   - WARN: 합리화 금지 (교훈 25) — 원인 분석 + 수정
   - SKIP: 건너뛴 근거 확인 (기술적 한계인지 실행 누락인지)
   - DEFER: 실행 가능한지 재검토 — 실제 실행해서 결과 확정
5. **CQ 실제 실행** — 현재 DB 상태에서 전수 재실행하여 100% PASS 확인

**산출물**: `{phase-N}_cq_review.md`
- CQ 전수 목록 + 각 현재 상태
- FAIL/WARN/SKIP/DEFER 이력 및 처리
- 최종 PASS율

**금지 사항**:
- FAIL을 "다른 WG도 비슷"으로 합리화 (교훈 25)
- DEFER를 "나중에"로 미루기
- 결과 파일 없이 "PASS"로 보고 (교훈 28)
- CQ 재실행 없이 docs 수치 신뢰

---

## 실행 순서

### Phase 단위 순차 진행

실행 의존성은 `scripts/common/bootstrap/stages.yaml`과 해당 WG 명세를 따른다. Phase-3의 구조 파싱·적재와 달리 entity 적재·CQ는 Phase-7 컬렉션에 의존하므로 Phase-7 이후에 검수한다. 각 Phase의 5영역과 의존 단계 대조가 모두 끝난 시점에 완료를 판정한다.

각 Phase 내 순서:
1. 영역 1 (Spec 통독) → 체크리스트 생성
2. 영역 2 (구현 검수) → 체크리스트 대조
3. 영역 3 (Docs 검수) → 수치/경로 대조
4. 영역 4 (인스턴스 검수) → 실측 대조
5. 영역 5 (CQ 검수) → 재실행 + 100% PASS 확인
6. Phase 검수 리포트 작성

### 컨텍스트 관리 (대형 파일 대응)

> **직접 통독과 작업 분담**: 기본 지침은 [AGENTS.md §0.2·§3.7](../../../../AGENTS.md)을 따른다. 사용자가 다중 에이전트 분담을 명시한 작업은 그 지시 범위에서 번호별 담당을 정하고, 각 담당자가 맡은 파일 전문을 직접 읽는다. 원문 구간·파일 해시·교정 후 재독·검증 근거를 기록하고, 취합자는 각 보고와 실제 산출물의 대응을 대조한다.

- **대형 파일**: 작은 연속 구간으로 나눠 처음부터 끝까지 읽고, 각 구간의 시작·끝을 기록한다.
- **Phase 간 컨텍스트 분리**: 각 Phase 완료 시 메인 컨텍스트에 요약만 남기고, 원본 파일 내용·findings는 리포트 파일에 저장.

---

## 산출물 구조

```
logs/common/{WG}/verification/full-review/
├── phase-0/
│   ├── spec_checklist.md
│   ├── impl_review.md
│   ├── docs_review.md
│   ├── instance_review.md
│   └── cq_review.md
├── phase-1/...
├── ...
├── phase-11/...
├── summary.md              # 전 Phase 종합 요약
└── action_items.md         # 수정 필요 사항 목록 (우선순위 표시)
```

### Phase별 리포트 양식

각 `phase-{N}/*_review.md`는 다음 구조:

```markdown
# Phase {N} - {영역} 검수 리포트

## 검수 대상 파일
- file_path_1 (N lines)
- file_path_2 (M lines)
- ...

## Spec 체크리스트 대조 (영역 1 산출물 기반)
| # | Spec 요구사항 | 구현 위치 | 상태 |
|---|--------------|-----------|------|
| 1 | ... | scripts/tsg/RAN/formal/{WG}/phase-N/... | ✅ |
| 2 | ... | - | ❌ 미구현 |

## 발견 사항 (증거 포함)
### 이슈 #1: {제목}
- **위치**: `file_path:line_no`
- **원문**:
  ```
  {실제 코드/텍스트 인용}
  ```
- **문제**: {구체 설명}
- **영향**: {검색/파싱/CQ에 미치는 영향}
- **수정 제안**: {구체 제안}

## 수치 대조 (해당 시)
| 항목 | Docs | 실측 | 일치 |
|------|------|------|------|
| ... | 889,576 | 879,749 | ❌ |

## 결론
- 검수 결과: {PASS / ISSUES 있음}
- 미해결 이슈: N건 (→ action_items.md 참조)
```

### summary.md 양식

```markdown
# {WG} 전체 엄밀 검수 요약

## 검수 일시
{YYYY-MM-DD} ~ {YYYY-MM-DD}

## Phase별 결과 요약
| Phase | 영역1 | 영역2 | 영역3 | 영역4 | 영역5 | 이슈 수 |
|-------|-------|-------|-------|-------|-------|---------|
| 0     | ✅    | ✅    | ⚠️    | ✅    | ✅    | 2       |
| 1     | ...   | ...   | ...   | ...   | ...   | ...     |

## 전체 이슈 통계
- Critical (Spec 위반, 데이터 오류): N건
- High (CQ FAIL, 구현 미스매치): M건
- Medium (docs 수치 불일치): K건
- Low (주석/스타일): L건

## 주요 발견 사항 Top 10
{우선순위 순으로}

## action_items.md 참조
```

### action_items.md 양식

```markdown
# {WG} 검수 Action Items

## Priority: Critical
- [ ] #001 Phase N: {이슈 요약} (file:line)
  - 담당: 사용자/Claude
  - 수정 방향: {구체 제안}

## Priority: High
- [ ] ...

## Priority: Medium
- [ ] ...

## Priority: Low
- [ ] ...
```

---

## 엄밀성 자가 검증

검수 리포트 작성 후, 다음 질문에 답할 수 있어야 한다:

1. **실제로 파일을 끝까지 읽었는가?** — 각 파일의 마지막 줄 번호를 댈 수 있는가
2. **모든 수치의 근거를 대조했는가?** — 현재 재집계와 과거 기록 대조를 구분하고, 검증하지 못한 항목은 남겨 두었는가
3. **증거를 제시했는가?** — "OK" "정상"만 적혀 있으면 불합격. file:line + 원문 인용 필수.
4. **이전 WG 잔류를 전수 확인했는가?** — 한 파일이라도 샘플링했으면 불합격
5. **FAIL/WARN/SKIP/DEFER를 전부 분석했는가?** — 하나라도 "기타"로 뭉뚱그렸으면 불합격
6. **Action items가 구체적인가?** — "개선 필요"만 있으면 불합격. file:line + 수정 제안 필수.

하나라도 No면 해당 Phase 검수 미완료. 재수행.

---

## 관련 문서

- `docs/tsg/build/process/multi_wg_verification_guide.md` — Phase 검증과 WG별 구조·결과 비교
- `docs/tsg/build/standards/cq_validation_workflow.md` — CQ 설계/검증 워크플로우
- `CLAUDE.md` — 공통 실행·검증 규칙. 재임베딩의 상세 절차는 [재임베딩 정책](../standards/reembedding_policy.md)을 따른다.

---

## 이력

- 2026-04-15: 최초 작성 (RAN1 검수 중 기존 가이드 부족 발견). 교훈 31("근거 없는 재임베딩 금지") 직후 작성.
