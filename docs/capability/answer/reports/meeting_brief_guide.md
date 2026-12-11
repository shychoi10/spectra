# 미팅 브리핑 보고서 가이드

복수 미팅의 핵심 결정사항과 FFS(Further Study) 기록을 도메인별로 요약하는 보고서입니다.

표준화 관리자/프로젝트 리드가 **최근 미팅들에서 무슨 일이 있었는지 빠르게 파악**하기 위한 문서입니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_trend_report.py --persona manager` |
| 출력 | `logs/capability/answer/reports/meeting_brief_{과거미팅}_{최신미팅}.md` |
| 데이터 소스 | Neo4j KG (Phase 1-5) + Qdrant VDB (`tdoc_chunks`, `cr_chunks`) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |

---

## 현재 생성 방식

**초안 준비**: `generate_trend_report.py --persona manager`로 초안을 준비합니다.

```bash
# 미팅 브리핑 보고서 생성
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager

# LLM 없이 (데이터 테이블만)
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager --no-llm

# VDB 없이 (KG만)
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager --no-vectordb

# 최근 N개 미팅 범위 지정
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager --count 10
```

출력 경로: `logs/capability/answer/reports/meeting_brief_{과거미팅}_{최신미팅}.md`

> **참고**: `--persona all` 실행 시 strategy/manager/engineer 3종 보고서를 동시에 생성합니다.

---

## 보고서 구조

```
헤더 메타데이터
  - 분석 범위: RAN1#XXXb ~ RAN1#XXXb (N개 미팅)
  - 생성일, 대상 독자, 보고서 유형

§1 최근 미팅 핵심 (최근 2개 미팅에 집중)
   - 도메인별 가장 중요한 합의 3-7건 나열
   - 각 합의: AGR-ID 인용 + 기술 설명 + 후속 검토 사항

§2 도메인별 브리핑 (전체 분석 범위 누적)
   - 각 도메인: "분석 범위 FFS 기록 N건"
   - 최신 합의 요약 (AGR-ID 인용)
   - 후속 확인이 필요한 FFS 기록의 주요 쟁점

§3 FFS 추적 대시보드
   - 미팅별 Agreement·FFS 건수와 비율
   - 도메인별 FFS 기록 건수와 건수 증감

§4 후속 조치 체크리스트
   - 다음 미팅 전 모니터링 필요 항목
   - 내부 검토 권장 사항

부록 A: 미팅별 활동 테이블 (TDoc 건수, Agreement/Conclusion/WA 건수)
부록 B: 도메인별 Agreement 건수표 (미팅 × 도메인 매트릭스)
부록 C: Company 참조 Tdoc 지표 (회의 제출 100건당 Agreement 참조 Tdoc 수)
부록 D: 약어 목록
```

---

## 핵심 Neo4j 쿼리 패턴

### 실행 코드의 회의·의제 집계

`generate_trend_report.py`의 `fetch_meeting_overview`와 `fetch_domain_resolutions`가
사용하는 경로입니다. `WITH`로 각 집계를 닫아 Tdoc·Resolution의 곱집계를 피합니다.

```cypher
MATCH (m:Meeting) WHERE m.meetingNumber IN $meetings
WITH m ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC
OPTIONAL MATCH (t:Tdoc)-[:PRESENTED_AT]->(m)
WITH m, count(DISTINCT t) AS tdocTotal
OPTIONAL MATCH (a:Agreement)-[:MADE_AT]->(m)
WITH m, tdocTotal, count(DISTINCT a) AS agrCount
OPTIONAL MATCH (c:Conclusion)-[:MADE_AT]->(m)
WITH m, tdocTotal, agrCount, count(DISTINCT c) AS conCount
OPTIONAL MATCH (wa:WorkingAssumption)-[:MADE_AT]->(m)
WITH m, tdocTotal, agrCount, conCount, count(DISTINCT wa) AS waCount
OPTIONAL MATCH (aFFS:Agreement {hasFFS: true})-[:MADE_AT]->(m)
RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
       tdocTotal, agrCount, conCount, waCount,
       count(DISTINCT aFFS) AS ffsCount
ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC
```

```cypher
MATCH (res:Resolution)-[:MADE_AT]->(m:Meeting)
WHERE m.meetingNumber IN $meetings
OPTIONAL MATCH (res)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
       coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
       sum(CASE WHEN 'Agreement' IN labels(res) THEN 1 ELSE 0 END) AS agrCount,
       sum(CASE WHEN 'Conclusion' IN labels(res) THEN 1 ELSE 0 END) AS conCount
ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC, agendaNumber
```

FFS 현황은 `hasFFS`를 사용합니다. 상태의 시간상 승계·해소는 각 원문과 대응 기록으로 확인합니다.

## FFS 후속 상태를 검토하는 기준

생성기는 각 회의의 `hasFFS` 표시를 집계합니다. 개별 쟁점의 후속 상태는
원 FFS와 후속 결정의 주체·대상·조건을 연결한 근거를 바탕으로 검토합니다.
아래 표는 그 검토에 사용하는 기준입니다.

| 상태 | 의미 | 다음 조치 |
|:-----|:-----|:---------|
| **해소됨** | 같은 쟁점을 해결한 후속 결정과 적용 조건 확인 | 근거를 남기고 체크리스트 갱신 |
| **진행 중** | 같은 쟁점의 후속 논의와 남은 조건 확인 | 다음 미팅 결과 확인 |
| **반복 논의** | 같은 쟁점이 여러 회의에서 이어짐 | 쟁점과 회사별 근거 비교 |
| **범위 내 첫 관찰** | 선택한 분석 범위에서 처음 회수한 FFS | 이전 기록을 확인하고 모니터링 목록에 추가 |

---

## 도메인별 브리핑 작성 기준

각 도메인 섹션은 다음 정보를 포함합니다:

1. **FFS 기록 헤더**: `"도메인명 (분석 범위 FFS 기록 N건)"`
2. **최신 합의 요약** (최근 2개 미팅 위주):
   - 각 합의: `[AGR-XXXb-N.N.N-NNN]` 인용 + 기술적 의미 설명
3. **FFS 쟁점과 후속 확인** (있는 경우):
   - `[AGR-XXX-N.N.N-NNN]` 인용 + 쟁점 내용 + 구현 영향
   - 현재 미해결 여부는 연결된 후속 결정의 확인 결과와 함께 제시

**작성 원칙**:
- AGR ID는 반드시 인용 (`[AGR-XXXXXX]` 형식)
- FFS가 기록된 회의와 쟁점을 밝히고, 현재 상태는 연결해 확인한 후속 근거에 따라 설명
- VDB 검색 증거는 `[VDB-CR:38.XXX-CRxxxx]` 형식으로 인용 (선택적)

---

## 실행 파라미터 상세

`generate_trend_report.py`의 manager 페르소나 관련 파라미터:

| 파라미터 | 기본값 | 설명 |
|:--------|:------|:-----|
| `--persona manager` | — | 미팅 브리핑 보고서 선택 |
| `--count N` | 10 | 분석할 최근 미팅 수 |
| `--no-llm` | — | LLM 합성 건너뜀 (테이블만 생성) |
| `--no-vectordb` | — | VDB 검색 건너뜀 (KG만 사용) |
| `--output-dir PATH` | `logs/capability/answer/reports/` | 출력 경로 (실행 시 생성) |

---

## 관련 문서

- 단일 미팅 상세 분석: `docs/capability/answer/reports/meeting_report_guide.md`
- 보고서 카탈로그: `docs/capability/answer/reports/report_catalog.md`
- Cypher 쿼리 표준: `docs/capability/answer/standards/query_standards.md`
