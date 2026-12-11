# Cypher 쿼리 표준 (Query Standards)

> **핵심 원칙**: 모든 시간 기반 정렬은 **최신 우선 (DESC)**


---

## 1. 정렬 표준 (Ordering Standard)

### 1.1 기본 원칙: 최신 우선

| 정렬 대상 | 표준 | 예시 |
|----------|------|------|
| 회의 번호 | `DESC` | `ORDER BY m.meetingNumberInt DESC` |
| 문서 번호 | `DESC` | `ORDER BY t.tdocNumber DESC` |
| CR 번호 | `DESC` | `ORDER BY cr.tdocNumber DESC` |
| 날짜 | `DESC` | `ORDER BY n.date DESC` |

### 1.2 근거

- **조회 목적**: 별도 요청이 없으면 최근 회의와 문서를 먼저 확인
- **해석 기준**: 표시 순서와 규범의 적용 범위를 구분하고, 결정의 효력은 해당 판본·release·승인 근거로 확인
- **일관성**: 모든 쿼리에서 동일한 정렬 순서 유지

### 1.3 예외 허용 조건

**ASC (오래된 순)를 사용할 수 있는 경우**:

| 예외 조건 | 질문 예시 |
|----------|----------|
| "오래된 순" 명시 | "가장 오래된 합의부터 보여줘" |
| "역사" / "히스토리" 명시 | "기술 발전 역사를 보고 싶어" |
| "처음부터" 명시 | "처음 합의된 내용부터 시간순으로" |
| "초기" 명시 | "초기 논의 내용을 보여줘" |

**주의**: "시간순"이라는 표현만으로는 ASC를 사용하지 않음.
"시간순"의 기본 해석은 "최신부터 시간 순서대로" (DESC)임.

---

## 2. 코드 표준

### 2.1 주석 필수

모든 `ORDER BY` 문에는 정렬 방향 주석 필수:

```cypher
// ★ 최신 우선 원칙: 명시적 요청 없으면 항상 DESC (최신 회의 먼저)
ORDER BY m.meetingNumberInt DESC
```

### 2.2 위반 패턴 (금지)

```cypher
// ❌ 금지: ASC 사용 시 명확한 근거 없음
ORDER BY m.meetingNumberInt ASC

// ❌ 금지: 주석 없이 정렬
ORDER BY m.meetingNumberInt DESC
```

### 2.3 올바른 패턴

```cypher
// ✅ 권장: 최신 우선 + 주석
// ★ 최신 우선 원칙
ORDER BY m.meetingNumberInt DESC

// ✅ 허용: 예외 사유 명시된 ASC
// ★ 예외: 질문에서 "역사" 명시됨
ORDER BY m.meetingNumberInt ASC
```

### 2.4 집계는 `WITH` 로 끊고 정렬 키를 함께 내보낸다

집계가 있는 `RETURN` 뒤의 `ORDER BY` 는 그 `RETURN` 이 내보낸 값만 볼 수 있다. 집계 전 변수(`m`)의 속성으로 정렬하면 Neo4j 가 거절한다.

```
SyntaxError: In a WITH/RETURN with DISTINCT or an aggregation,
it is not possible to access variables declared before the WITH/RETURN
```

```cypher
// ❌ 집계 후 원본 변수 접근
RETURN m.meetingNumber AS meeting, count(a) AS cnt
ORDER BY m.meetingNumberInt DESC

// ✅ WITH 로 집계하고 정렬 키를 내보낸다
WITH m, collect(DISTINCT a) AS agreements
RETURN m.meetingNumber AS meeting,
       m.meetingNumberInt AS meetingOrder,
       size(agreements) AS agreementCount
// ★ 최신 우선 원칙
ORDER BY meetingOrder DESC
```

### 2.5 집계와 함께 대표 ID 를 내보낸다

건수만 돌려주면 답변이 근거 ID 를 인용할 수 없다. 집계 옆에 대표 ID 몇 개를 함께 내보낸다.

```cypher
// ❌ 집계만
RETURN m.meetingNumber AS meeting, count(a) AS agreementCount

// ✅ 집계 + 대표 ID
WITH m, collect(DISTINCT a) AS agreements
RETURN m.meetingNumber AS meeting,
       size(agreements) AS agreementCount,
       [agr IN agreements | agr.resolutionId][..5] AS sampleAgreements
```

### 2.6 종합 Step 은 앞 Step 의 조건을 좁히지 않는다

여러 Step 으로 된 워크플로우 CQ 의 종합 · 요약 Step 에서 조건을 앞 Step 보다 좁게 걸면 결과가 1~2건으로 줄어 인용할 근거가 모자란다. 앞 Step 과 같은 넓이의 조건을 쓴다.

```cypher
// ❌ 앞 Step 보다 좁은 조건
WHERE a.content =~ '(?i).*CSI.?port.*'
  AND a.content =~ '(?i).*(128|64).*'

// ✅ 앞 Step 과 같은 넓이
WHERE a.content =~ '(?i).*(CSI|port|128|64).*'
  AND (a.content CONTAINS 'port' OR a.content CONTAINS 'CSI')
```

---

## 3. 검증 프로세스

### 3.1 Pre-flight 검증

워크플로우 CQ 는 `scripts/common/cq/workflow/validate_workflow_cq.py` 가 검사한다. Cypher 에 `ORDER BY ... ASC` 가 있고 그 Step 의 질문에 아래 허용 키워드가 없으면 정렬 경고를 붙인다. 경고가 붙은 Step 은 건수 판정이 PASS 여도 검증 리포트의 「수정 필요 항목」에 실린다. 절차는 [`cq_validation_workflow.md`](../../../tsg/build/standards/cq_validation_workflow.md).

### 3.2 허용 키워드

다음 키워드가 질문에 있으면 ASC 허용(대소문자 무시):
- "오래된", "역사", "히스토리", "history", "처음", "초기", "시작", "발전 과정", "earliest", "oldest", "first"

---

## 4. 적용 범위

### 4.1 해당 스크립트

| 쿼리가 있는 곳 | 실행하는 스크립트 | 정렬 자동 검사 |
|----------|------|------|
| 워크플로우 CQ: `scripts/common/cq/workflow/workflow_cypher_queries.py` | `scripts/common/cq/workflow/validate_workflow_cq.py` | 있음 (§3.1) |
| Phase별 CQ: 각 phase 의 `cq_test_dataset*.json` | `scripts/tsg/RAN/formal/RAN{N}/phase-*/validation/` 의 CQ 검증 스크립트 | 없음 |

### 4.2 신규 쿼리 작성 시

1. `ORDER BY` 사용 시 **DESC 기본**
2. 주석으로 정렬 원칙 명시
3. ASC 필요 시 질문에서 예외 근거 확인
4. Pre-flight 검증 통과 확인

---

## 5. 참조

- [CLAUDE.md](../../../../CLAUDE.md) - 프로젝트 가이드
- [naming_conventions.md](../../../common/standards/naming_conventions.md) - 명명 규칙

---

**변경 이력**

| 날짜 | 버전 | 변경 내용 |
|------|------|----------|
| 2026-02-06 | v1.0 | 초기 작성 - 최신 우선 원칙 정립 |
