# Spec 변경 영향 분석 보고서 가이드

CR(Change Request) 기반으로 복수 미팅에 걸친 TS(Technical Specification) 변경 내용을 집계하고, 각 변경의 구현 영향도를 평가하는 보고서입니다.

PHY 구현 담당자가 **어떤 Spec의 어떤 섹션이 바뀌었는지, 구현에 무엇을 반영해야 하는지** 즉시 파악할 수 있도록 구성합니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_trend_report.py --persona engineer` |
| 출력 | `logs/capability/answer/reports/spec_impact_{과거미팅}_{최신미팅}.md` |
| 데이터 소스 | Neo4j KG (Phase 1-5) + Qdrant VDB (`ts_sections`, `cr_chunks`, `tr_sections`) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |

---

## 현재 생성 방식

**초안 준비**: `generate_trend_report.py --persona engineer`로 초안을 준비합니다.

```bash
# Spec 변경 영향 분석 보고서 생성
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer

# LLM 없이 (데이터 테이블만)
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer --no-llm

# VDB 없이 (KG만)
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer --no-vectordb

# 최근 N개 미팅 범위 지정
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer --count 10
```

출력 경로: `logs/capability/answer/reports/spec_impact_{과거미팅}_{최신미팅}.md`

> **참고**: `--persona all` 실행 시 strategy/manager/engineer 3종 보고서를 동시에 생성합니다.

---

## 보고서 구조

```
§1 변경 요약 (LLM 합성)
   - Spec별 변경 영역 + CR 건수 + 영향도 표
   - 기술 도메인별 핵심 변경 1줄 요약
§2 Spec별 변경 상세
   [38.201] 물리 계층 일반 개요
   [38.202] 물리 계층이 제공하는 서비스
   [38.211] 물리 채널 및 변조
   [38.212] 채널 코딩
   [38.213] 물리 계층 절차 (UL 제어)
   [38.214] 물리 계층 절차 (데이터)
   [38.215] 측정 절차
   - 각 Spec: 관련 CR ID + 변경 섹션 번호 + 기술적 설명 + 구현 조치
   - VDB 검색 증거 태그: [VDB-TS:38.XXX-N.N.N], [VDB-CR:38.XXX]
§3 구현 영향 체크리스트
   - 변경 근거와 적용 release·기능 범위
   - 예상 구현 영향과 담당 검토 항목
   - 사용자 제품 조건에 맞춘 우선순위·조치 제안
§4 FFS 주의 항목
   - 구현에 직접 영향 있는 FFS 건수 및 상세
   - 도메인별 FFS 상세 (각 FFS ID + 1줄 요약 + 예상 영향)
부록 A: Spec별 CR 요약과 상세 목록 (절·CR 번호·미팅·제목, Spec당 상위 15건과 나머지 건수)
부록 B: 조회된 TR→Spec 영향 관계·상태·설명
부록 C: 약어 목록
```

---

## 핵심 Neo4j 쿼리 패턴

현행 `generate_trend_report.py`의 절 변경 및 결정 연결 경로를 사용합니다.

### CR과 TS 절의 연결

```cypher
MATCH (cr:Tdoc)-[:MODIFIES_SECTION]->(sec:Section),
      (cr)-[:PRESENTED_AT]->(m:Meeting)
WHERE m.meetingNumber IN $meetings
RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
       cr.tdocNumber AS crNumber,
       cr.title AS crTitle,
       sec.sectionId AS sectionId,
       sec.sectionTitle AS sectionTitle
ORDER BY sec.sectionId, m.meetingNumberInt DESC
```

### Agreement와 TS 절의 연결

```cypher
MATCH (a:Agreement)-[:HAS_DISPOSITION]->
      (:DecisionDisposition {dispositionCode: 'agreed', evidenceStatus: 'source_verified'})
      -[:DISPOSITION_TARGET]->(cr:Tdoc)-[:MODIFIES_SECTION]->(sec:Section),
      (a)-[:MADE_AT]->(m:Meeting)
WHERE m.meetingNumber IN $meetings
OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
       a.resolutionId AS resolutionId,
       a.content AS content,
       a.hasFFS AS hasFFS,
       coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
       cr.tdocNumber AS crNumber,
       sec.sectionId AS sectionId,
       sec.sectionTitle AS sectionTitle
ORDER BY sec.sectionId, m.meetingNumberInt DESC
```

## 구현 영향도 분류 기준

| 영향도 | 색상 | 기준 |
|:-------|:-----|:-----|
| 매우 높음 | 🔴 | 새로운 코드북 구조 도입 / DCI 포맷 비트 변경 |
| 높음 | 🟠 | 기존 절차 로직 변경 / 새 물리 채널 추가 |
| 중간 | 🟡 | 파라미터 범위 변경 / 측정 항목 추가 |
| 낮음 | 🟢 | 편집 수정 / 명확화 / 선택적 기능 |

**분류 가이드라인**: 아래 예시를 해당 변경의 실제 내용과 제품 조건에 맞춰 적용합니다.
구현 필수 여부는 적용 release·기능·승인된 CR을 확인해 판단합니다.
- 새 코드북 타입 → 🔴 (하드웨어 변경 가능성)
- DCI 필드 비트 변경 → 🔴 (DCI 디코더 필수 수정)
- 새 물리 채널 신호 → 🟠 (신호 처리 로직 추가)
- 파라미터 값 범위 → 🟡 (설정값 범위 확장)
- 문서 편집/오류 수정 → 수정된 조건·수치·절차를 대조해 구현 영향 확인

---

## VDB 활용

Qdrant VDB를 통해 관련 TS 섹션 원문, CR 내용, TR 연구 결과를 검색하여 근거로 첨부합니다:

| 컬렉션 | 검색 의도 예시 |
|---|---|
| `ran1_ts_sections` | MIMO Phase 5 CSI-RS port mapping |
| `ran1_cr_chunks` | HARQ process number DCI format extension |
| `ran1_tr_sections` | CSI overhead reduction simulation results |

실제 호출과 필터는 `generate_trend_report.py`의 `_fetch_vdb_engineer()`와
`VectorDBClient`를 따릅니다.

검색 결과는 본문에 `[VDB-TS:38.214-5.2.2.2.9a]`, `[VDB-CR:38.212]`, `[VDB-TR:38.843]` 태그로 인용합니다.

---

## 내부 생성 로직 참고

스크립트가 내부적으로 수행하는 처리 흐름:

1. **Neo4j 쿼리**: 미팅 범위의 CR→Section 및 검증된 채택 결정→CR→Section 연결 조회
2. **Spec별 분류**: 반환된 `sectionId`의 규격·절을 기준으로 그룹핑
3. **변경 상세 합성**: LLM이 CR ID + 섹션 + 기술 설명 + 구현 조치를 한국어로 합성
4. **영향도 분류**: 위 기준표 적용 (코드북 구조 → 🔴, 파라미터 범위 → 🟡 등)
5. **FFS 추출**: FFS 키워드 포함 Resolution 별도 집계
6. **VDB 보강**: ts_sections, cr_chunks, tr_sections에서 관련 원문 검색하여 `[VDB-TS:...]` 태그로 인용

---

## 실행 파라미터 상세

`generate_trend_report.py`의 engineer 페르소나 관련 파라미터:

| 파라미터 | 기본값 | 설명 |
|:--------|:------|:-----|
| `--persona engineer` | — | Spec 변경 영향 분석 보고서 선택 |
| `--count N` | 10 | 분석할 최근 미팅 수 |
| `--no-llm` | — | LLM 합성 건너뜀 (테이블만 생성) |
| `--no-vectordb` | — | VDB 검색 건너뜀 (KG만 사용) |
| `--output-dir PATH` | `logs/capability/answer/reports/` | 출력 경로 (실행 시 생성) |

---

## 관련 문서

- Engineer 페르소나 추이 보고서: `docs/capability/answer/reports/trend_report_guide.md`
- 보고서 카탈로그: `docs/capability/answer/reports/report_catalog.md`
- Cypher 쿼리 표준: `docs/capability/answer/standards/query_standards.md`
