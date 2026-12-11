# 표준화 추이 분석 보고서 가이드

3GPP RAN1 복수 미팅의 Neo4j Knowledge Graph + Qdrant VectorDB 데이터를 기반으로 도메인별 기술 추이를 분석하는 보고서의 데이터와 초안을 준비합니다. 페르소나(독자층)별 3가지 보고서를 지원합니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_trend_report.py` |
| 출력 | `trend_report_{range}.md` (strategy) / `meeting_brief_{range}.md` (manager) / `spec_impact_{range}.md` (engineer) |
| 데이터 소스 | Neo4j KG (Phase 1-5) + Qdrant VDB (Phase 6-9) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |

---

## 실행 방법

```bash
# 3개 페르소나 전부 생성
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py

# 특정 페르소나만 생성
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona strategy
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer

# LLM 없이 (데이터 테이블만)
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager --no-llm

# VDB 검색 없이
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --no-vectordb
```

일반 실행에서는 VDB 연결·임베딩·조회가 성공한 뒤 서술 작성과 보고서 저장을 진행합니다.
병렬 조회를 포함해 검색 중 오류나 중단이 발생하면 보고서 묶음을 저장하기 전에 실행이
종료되므로 기존 보고서는 유지됩니다. 정상 조회 결과가 0건이면 제공된 KG 집계로 계속
진행합니다. `--no-vectordb`는 VDB 연결과 로컬 임베딩을 생략하고 서술 작성은 수행합니다.
`--no-llm`은 VDB 검색과 서술 작성을 함께 생략하여 KG 집계 기반의 데이터 초안을 만듭니다.

**사전 조건**:
- Neo4j 실행 중 (`bolt://localhost:7687`, 인증 `neo4j` / `.env` 의 `NEO4J_PASSWORD`)
- Qdrant 실행 중 (`http://localhost:6333`)
- 서술 작성은 승인 에이전트의 근거 검토를 거쳐 진행합니다. VDB 검색에는 사내 로컬 임베딩 모델을 준비합니다.
- Phase 1-5 데이터 적재 완료 (Neo4j)
- Phase 6-9 데이터 적재 완료 (Qdrant: `ran1_tdoc_chunks`, `ran1_ts_sections`, `ran1_cr_chunks`, `ran1_tr_sections`)

---

## 페르소나별 보고서 구조

### strategy — 경영 전략팀 대상

```
§1 핵심 발견 (LLM 합성)
   - 분석 범위 전체 주요 인사이트 + 시사점
§2 기술 동향 (LLM 합성)
   - 도메인별 성장률, 신규 도메인 등장 (Ambient IoT, ISAC, 6G)
   - FFS 수렴 현황
§3 경쟁 구도 (LLM 합성)
   - 상위 5개사 도메인 집중 영역 변화
   - Agreement 참조 Tdoc 지표의 시계열 비교
§4 전략적 시사점 (LLM 합성)
   - 향후 3~4개 미팅 전망 (도메인별)
   - 액션 아이템 포함
부록 A: 상세 데이터 테이블 (도메인별 TDoc/Agreement 건수, 미팅별 추이)
부록 B: 약어 목록
부록 C: "기타" 도메인 구성 (세부 AI별 건수)
부록 D: TR 연구 현황 (TR 번호·제목·기록 상태·대상 Spec·영향 유형)
부록 E: Company 참조 Tdoc 지표 (회의 제출 100건당 Agreement 참조 Tdoc 수)
```

### manager — 표준화 관리자 대상

```
§1 최근 미팅 핵심 (LLM 합성)
   - 선택 범위의 최근 2개 미팅 중심 주요 결정사항
§2 도메인별 브리핑 (LLM 합성)
   - 대표 Agreement 원문에 따른 결정·쟁점 요약
   - 실제 FFS 기록과 제안하는 후속 조치
§3 FFS 추적 대시보드 (Python 생성)
   - 미팅별 Agreement·FFS 건수와 비율
   - 도메인별 FFS 기록 건수와 건수 증감
§4 후속 조치 체크리스트 (LLM 합성)
부록 A: 미팅 활동 테이블 (미팅별 TDoc/Agreement/Conclusion/WA 건수)
부록 B: 도메인별 Agreement 건수표 (도메인 × 미팅 매트릭스)
부록 C: Company 참조 Tdoc 지표 (제출 건수 순 상위 회사)
부록 D: 약어 목록
```

### engineer — 모뎀 엔지니어 대상

```
§1 변경 요약 (LLM 합성)
   - Spec별 변경 영향 요약 + 구현 착수 권고
§2 Spec별 변경 상세 (LLM 합성)
   - 변경된 TS 섹션 목록 (CR 기반)
   - 구현 영향도 (높음/중간/낮음) 분류
§3 구현 영향 체크리스트 (LLM 합성)
   - 도메인별 체크리스트 + VDB 근거 태그
§4 FFS 주의 항목 (LLM 합성)
   - 회의별 FFS 기록과 확인된 후속 결정, 구현 검토 제안
부록 A: Spec별 CR 요약과 섹션 참조 목록 (섹션·CR 번호·미팅·제목, Spec당 최대 15행 및 나머지 참조 건수)
부록 B: TR 연구 영향 (실제 조회된 TR→Spec 관계·상태·설명)
부록 C: 약어 목록
```

---

## 데이터 소스 세부

### Neo4j 주요 쿼리

| 함수 | 목적 |
|:-----|:-----|
| `fetch_target_meetings()` | 분석 범위 내 미팅 목록 |
| `fetch_domain_resolutions()` | 미팅별 × Agenda별 Agreement·Conclusion·WA 건수 |
| `fetch_ffs_trend()` | 미팅별 FFS 표시 Agreement 건수 |
| `fetch_company_reflections()` | 회사별 회의 제출 Tdoc 수와 Agreement 참조 Tdoc 수 |
| `fetch_cr_section_mapping()` | CR → TS 섹션 변경 매트릭스 |
| `fetch_tr_spec_impact()` | 확인된 TR→Spec 영향 관계 (Phase-5) |

여러 회의를 합산한 회사 지표는 회의별 분자와 분모를 각각 더해 계산합니다. 분자는 해당 회의 Agreement가 직접 참조한 서로 다른 회사 Tdoc 수이며, 분모는 해당 회사의 회의 제출 Tdoc 수입니다. 원 쿼리는 참조 Tdoc의 제출 회의를 제한하지 않으므로 제출 100건당 값이 100을 넘을 수 있습니다. `aggregate_company_reflections()`는 기존 집계식 `100 × 참조 Tdoc 수 / 제출 Tdoc 수`를 사용합니다. 참조 관계는 채택 여부 판정과 구분합니다.

Spec별 요약은 동일 `resolutionId`의 Agreement·FFS와 동일 `crNumber`의 CR을 각 Spec에서 한 번씩 셉니다. 부록의 상세 목록은 CR과 섹션의 참조 관계를 최대 15행 보여주므로, 여러 섹션을 가리키는 CR은 여러 행에 나타납니다.

### Qdrant VDB 검색

| 컬렉션 | 활용 목적 |
|:-------|:---------|
| `ran1_tdoc_chunks` (Phase-6) | 도메인별 TDoc 핵심 기술 내용 |
| `ran1_ts_sections` (Phase-7) | TS Spec 변경 근거 섹션 |
| `ran1_cr_chunks` (Phase-8) | CR 변경 내용 원문 |
| `ran1_tr_sections` (Phase-9) | TR 연구 결과 |

VDB 출처는 본문에 `[VDB-TS:38.214-5.2.2]`, `[VDB-CR:38.212]`, `[VDB-TR:38.843]` 형식으로 태그됩니다.

---

## 기술 도메인 매핑

추이 생성기의 시대별 prefix 테이블을 사용합니다. Meeting Report의 DOMAIN_MAP과 별도입니다. 지원 범위를 벗어난 회의의 8.x 분류는 시대 매핑 확인 대상으로 남깁니다:

같은 8.x 번호도 회의 시대에 따라 도메인이 달라집니다. 실제 기준은 스크립트의 `_build_prefix_table()`, `_PREFIX_8X_REL19`, `_PREFIX_8X_REL20`과 공통 prefix 테이블입니다. 번호는 구획 경계로 비교하므로 `9.2`는 `9.2.1`을 포함하고 `9.20`과 구분합니다.

`기타` 항목은 `ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json`의 용어와 Agreement 본문을 대조해 보완 분류합니다. 이 보완은 Agreement 상세를 읽은 실행에서 적용됩니다. 새 회의를 추가할 때는 해당 회의 Agenda와 시대별 매핑을 함께 확인하세요.

---

## 해석과 품질 확인

- 보고서는 Neo4j에 적재된 최근 N개 회의를 분석합니다. `--count 3`처럼 범위를 조정하고 출력 헤더의 실제 회의를 확인하세요.
- Agreement 표본은 요청한 개수 안에서 최신 회의 기록을 먼저 고르고 FFS 기록과 나머지 표본을 보충합니다. 보고서 본문의 표본과 부록의 전체 집계 범위를 구분하세요.
- FFS 비율은 해당 회의 Agreement 중 FFS 표시가 있는 비율입니다. 분모가 없는 회의는 자료 없음으로 처리합니다. 후속 해결 여부는 연결된 후속 결정과 함께 확인하세요.
- 단계 분류는 선택 회의의 성장률·활동 변동·FFS 비율에 적용한 규칙의 결과입니다. WI 종료와 개별 FFS 해결은 연결된 원문으로 확인합니다. HHI는 회사별 기고 집계 비중의 집중도이며, 기고량 상관은 선택 회의의 활동량 관계입니다.
- VDB 검색은 유형별 실제 컬렉션의 출처 태그를 전달합니다. Manager의 TDoc 검색은 최신 회의로 제한하며, TS·TR·CR 검색은 해당 로컬 컬렉션 범위에서 수행합니다.
- 현재 TS 발췌는 조문 확인에 활용합니다. 변경 전후나 연구 결과 반영 주장은 실제 CR·비교 자료·연결된 원문으로 확인하세요.
- 약어·문체·형식 검사와 응답 절삭 감지는 검토를 돕습니다. 반복 종결어와 후속 조치 문구는 WARN으로 표시하여 검토자가 문맥을 판단합니다. 실제 인용 내용과 기술적 판단은 원문 대조로 확인하세요.
- 출력 크기는 입력과 승인 에이전트 응답에 따라 달라집니다. 각 페르소나에 고정된 파일 크기 상한은 적용하지 않습니다.
- 선택한 페르소나의 보고서를 모두 조립한 뒤 한 묶음으로 저장합니다. 교체 중 오류나 중단이 발생하면 기존 파일을 복원합니다.

새 워킹그룹에 적용할 때는 회의 선택 쿼리, 도메인 매핑·동의어, VDB 컬렉션·검색 필터와 각 페르소나의 입력을 함께 조정하세요. 먼저 소수 회의로 집계·표본·인용 출처가 의도한 범위인지 확인한 뒤 범위를 넓힙니다.

---

## 버전 이력

| 버전 | 주요 변경사항 |
|:-----|:------------|
| v4.6 | 단어 제한 2~3x 확대, max_tokens 재조정, VDB 검색 limit 확대 (2→3) |
| v4.5 | Company 참조 Tdoc 지표 부록 E 추가, VDB 병렬 검색 |
| v4.4 | VDB 태그 자동 교정, Spec×도메인 매트릭스 zero-sum 필터 |
| v4.3 | Phase-5 통합 (TR→Spec 영향 분석) |
| v4.2 | Manager 반복 문구 제거, 약어 환각 감소 |
| v4.1 | VDB 출처 태그 명시 ([VDB-TS:...] 형식 도입) |

---

## 관련 문서

- 보고서 카탈로그: `docs/capability/answer/reports/report_catalog.md`
- 도메인 매핑 상세: `docs/tsg/RAN/domain-vocab/`
