# 미팅 기술 분석 보고서 가이드

3GPP RAN1 미팅의 Neo4j Knowledge Graph 데이터를 기반으로 한국어 기술 분석 보고서의 데이터와 초안을 준비합니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_meeting_report.py` |
| 출력 | `logs/capability/answer/reports/meeting_report_{meeting}.md` |
| 데이터 소스 | Neo4j KG (Phase 1-4) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 / `--analysis-json`: 저장 자료와 검토한 분석 재렌더 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |

---

## 실행 방법

```bash
# 일반 생성 (현재 대화 작업팩 절차로 작성·재개)
"$PY" -B scripts/capability/answer/reports/generate_meeting_report.py "RAN1#122"

# LLM 없이 (데이터 테이블 + 부록만)
"$PY" -B scripts/capability/answer/reports/generate_meeting_report.py "RAN1#122" --no-llm
```

**사전 조건**:
- Neo4j 실행 중 (`bolt://localhost:7687`, 인증 `neo4j` / `.env` 의 `NEO4J_PASSWORD`)
- 서술 작성은 승인 에이전트가 조회된 KG 근거를 검토한 뒤 진행합니다.
- Phase 1-4 데이터 적재 완료

### 분석 검토와 재렌더

일반 생성이 끝나면 출력 폴더 아래 고유한 `analysis-*` 폴더에 `source_data.json`과
`analysis.json`을 함께 저장하고, 콘솔에 분석 JSON 경로를 표시합니다. 현재 대화
에이전트는 이 자료를 읽고 `analysis.json`의 `domain_syntheses.*.llm_text`와
`llm_sections` 본문을 검토합니다. 검토 중에는 분석 JSON에 연결된 자료 파일과 SHA256, 회의 번호, 도메인별
집계값·의제 목록을 그대로 유지합니다. 이 정보로 분석과 원본 자료의 대응을
확인하며, 완성 보고서는 생성기를 통해 만듭니다.

```bash
# 콘솔에 출력된 실제 analysis-* 경로를 지정합니다.
ANALYSIS="logs/capability/answer/reports/analysis-<식별자>/analysis.json"
"$PY" -B scripts/capability/answer/reports/generate_meeting_report.py "RAN1#122" \
  --analysis-json "$ANALYSIS" \
  --output-dir logs/capability/answer/reports/reviewed-ran1-122
```

분석 JSON과 자료는 현재 실행용 코드 폴더 안에 둡니다. 출력은 새 디렉터리를 지정합니다.
재렌더는 저장 자료의 정확한 SHA256과 회의·도메인 구성을 대조하고, 각 분석의
원래 검사와 최종 보고서 검사를 실행합니다. 이 모드의 DB 재조회와 신규 에이전트
호출은 각각 0회이며, `render_provenance.json`에 입력·생성기·출력 SHA256과 실행
모드를 남깁니다. 생성된 본문에서 원문 인용, 일정, 집계 단위를 확인하고 독립
검토 결과와 함께 완료 여부를 확인합니다. 검사 요약의 지적도 해당 원문 문맥에 따라 확인합니다.

---

## 보고서 구조

```
1. 개요 (Executive Summary)           ← LLM 한국어 합성
2. 미팅 현황
   2.1 Tdoc 통계 (상태별 동적 집계)
   2.2 회사별 기고 현황 (Top 15)
   2.3 Resolution 총괄
   2.4 Agenda Item별 Resolution 분포
   2.5 Spec 영향 분석
   2.6 의제 기반 보고서 분류별 Resolution 분포
3. 기술 주제별 상세 분석              ← LLM 도메인별 한국어 합성 (8개)
   3.1 AI/ML 기반 CSI 압축
   3.2 SRS/CSI 개선
   3.3 Ambient IoT (R2D/D2R)
   3.4 NR ISAC
   3.5 NTN 비지상 네트워크
   3.6 6G 무선 인터페이스
   3.7 MIMO/빔관리
   3.8 Rel-19 Maintenance 및 기타
4. 회사 동향 분석
   4.1 기여도 분석 (제출 Tdoc 100건당 참조 Agreement 수)
   4.2 FL/Moderator 활동
   4.3 경쟁 구도 분석                 ← LLM 한국어 합성
5. 기술 동향 및 전략적 제언            ← LLM 한국어 합성
부록 A: Agreement 원문 색인 (contentWithEquations → Unicode 변환)
부록 B: Conclusion/WA 원문 색인
부록 C: 수식 색인 (Agreement/Conclusion/WA 중 수식 포함 항목 전수)
부록 D: 약어 목록 (보고서 내 사용 약어 및 풀네임)
```

---

## 기술 도메인 매핑

Agenda Item 번호 기반 자동 분류 (DOMAIN_MAP):

| 도메인 | Prefix | 관련 Maintenance |
|:-------|:-------|:----------------|
| AI/ML 기반 CSI 압축 | `10.1` | `8.1.` |
| SRS/CSI 개선 | `10.2` | — |
| Ambient IoT (R2D/D2R) | `10.3` | — |
| NR ISAC | `10.5` | — |
| NTN 비지상 네트워크 | `10.6`, `8.11` | — |
| 6G 무선 인터페이스 | `11.` | — |
| MIMO/빔관리 | `8.2`, `8.4` | — |
| Rel-19 Maintenance 및 기타 | 나머지 전부 | — |

매칭 규칙: 긴 prefix부터 매칭 (예: `8.11`이 `8.1`보다 우선)

---

## Neo4j 쿼리 목록

| 함수 | 데이터 | 사용 위치 |
|:-----|:-------|:---------|
| `fetch_meeting_info()` | 미팅 기본 정보 | 표지 |
| `fetch_tdoc_stats()` | Tdoc 상태별 동적 집계 + 회사별 Top 15 | 섹션 2.1, 2.2 |
| `fetch_resolutions()` | Agreement/Conclusion/WA 전수 | 섹션 2.3-2.6, 3, 부록 A/B |
| `fetch_company_contribution()` | 회사별 제출 Tdoc 수와 서로 다른 참조 Agreement 수 | 섹션 4.1 |
| `fetch_moderator_analysis()` | FL/Moderator Summary 담당 회사 | 섹션 4.2 |
| `fetch_referenced_tdocs()` | Agreement→Tdoc 참조 관계 | 부록 A |
| `fetch_spec_mentions()` | TS Spec 언급 빈도 | 섹션 2.5 |
| `fetch_agenda_item_stats()` | AI별 Resolution 분포 | 섹션 2.4 |

회사별 참조 Agreement는 해당 회사의 Tdoc을 직접 참조한 서로 다른 Agreement
수입니다. 하나의 Agreement가 같은 회사의 여러 Tdoc을 참조해도 한 건으로
집계합니다. 제출 Tdoc 100건당 지표는 이 수를 제출 Tdoc 수로 나누고 100을
곱하며, 100을 넘을 수 있습니다. 이 지표는 직접 참조 활동을 설명합니다.

섹션 2.6은 의제 `11.*`를 6G (Rel-21+), `10.*`를 Rel-20, 나머지를 Rel-19로
묶는 보고서 분류입니다. 개별 기고문에 명시된 표준 버전은 원문에서 별도로 확인합니다.

---

## 수식의 표시용 텍스트 변환 (부록용)

부록은 `contentWithEquations`가 있으면 이 필드를, 없으면 `content`를 사용합니다.
`latex_to_readable()`은 본문 속 LaTeX 수식에서 지원하는 기호와 구문을 표시용
텍스트로 바꿉니다. 수식을 조판하는 렌더러와는 구분하며, 변환하기 어려운 수식은
LaTeX 원문을 유지해 해당 원문과 대조할 수 있도록 합니다.

### 주요 변환 (`_latex_inner_convert`)

| 구문 | 표시 방식 | 예시 |
|:-----|:----------|:-----|
| 그리스 문자·연산자 | 대응하는 Unicode 기호 | `\alpha` → `α`, `\leq` → `≤` |
| 수학 함수 | 함수 이름 유지 | `\log_{10}` → `log_(10)`, `\sin^{2}` → `sin²` |
| 분수 | 분자·분모를 각각 괄호로 묶음 | `\frac{a+b}{c+d}` → `((a+b)/(c+d))` |
| 중첩 분수 | 안쪽 분수의 괄호 구조 유지 | `\frac{a}{\frac{b+c}{d+e}}` → `((a)/(((b+c)/(d+e))))` |
| 위첨자·아래첨자 | 단일 기호 또는 괄호로 묶은 첨자 | `^{2}` → `²`, `_{sb}` → `_(sb)` |
| 취소선 | 삭제된 내용임을 명시 | `\sout{old}` → `[삭제: old]` |
| 윗줄 | 적용 대상을 명시 | `\overline{x}` → `overline(x)` |
| 지원하는 단순 서식 | 내부 텍스트 또는 기호로 표시 | `\text{PDCCH}` → `PDCCH`, `\sqrt{x}` → `√(x)` |
| matrix·cases 등 지원 환경 | 행·열 구분을 텍스트로 표시 | 행 구분은 ` ; `, 공백을 포함한 ` & ` 열 구분은 `, ` |

분수는 중괄호를 해석해 분자와 분모의 연산 순서를 보존합니다. 위첨자와
아래첨자도 중첩 중괄호를 처리합니다. 단순 서식 치환으로 해석할 수 없는 중첩
인자, `\hat`·`\binom` 등 미지원 명령, 미처리 이스케이프가 있는 수식은 전체
LaTeX 원문을 유지합니다. 예를 들어 `\sqrt{a_{1}}`은 일부만 바꾸지 않고 그대로
표시합니다. 지원 범위를 넓힐 때는 원문 의미를 유지하는 변환과 합성 회귀 검사를
함께 추가합니다.

### `_OPERATOR_MAP` 주요 매핑

| LaTeX | Unicode | 비고 |
|:------|:--------|:-----|
| `\circ` | `°` | 도 기호 |
| `\degree` | `°` | 도 기호 |
| `\times` | `×` | — |
| `\leq`/`\geq` | `≤`/`≥` | — |
| `\infty` | `∞` | — |
| `\pm` | `±` | — |

### 추가 후처리 (`latex_to_readable`)

| 처리 | 예시 |
|:-----|:-----|
| TDoc 번호 분리 | `R1-2506497FL...` → `R1-2506497 — FL...` |
| omitted text 통일 | `<omitted text>` → `[...]` |
| TDoc 번호 내부의 탭 복원 | `R1-2\t507297` → `R1-2507297` |
| 일반 탭을 공백으로 표시 | `1\t2` → `1 2`로 표시해 인접한 값의 구분 유지 |

---

## LLM 프롬프트 규칙

4개 LLM 프롬프트(도메인 합성, Executive, 경쟁, 전략)에 공통으로 적용되는 규칙:

### 약어 확장 규칙
- **확실한 것만 풀어쓰기**: 풀네임을 모르는 약어는 절대 추측 금지, 그대로 유지
- 프롬프트에 알려진 약어 목록 명시 (RMa, UMi, UMa, InH, PDCCH, SRS, CSI, BWP, DCI, NMSE, SGCS)
- v3.5 감사에서 SGCS가 2가지 다른 가짜 풀네임으로 환각된 사례 방지

### 경어체 통일
- 모든 문장을 `-습니다/-입니다` 경어체로 통일
- 비경어(`-다/-한다/-였다/-했다`) 금지

### 상투적인 도입 문구 금지
- "다음은 ... 보고서입니다" 같은 메타 서술로 시작 금지 → 바로 본론

### 경쟁 분석 데이터 정확성 (경쟁 프롬프트 전용)
- 위 데이터에 명시된 수치만 사용
- FL/Moderator 건수 0이 아닌 회사를 "활동 없음"으로 서술 금지

---

## 환각 검사 후처리

LLM 출력의 환각을 규칙 기반으로 자동 검사·수정하는 후처리 시스템입니다. 추가 LLM 호출 없이 정규식 + 사전 대조만으로 동작합니다.

### 파이프라인

```
main()
  ├─ extract_all()                          Neo4j 데이터 추출
  ├─ _build_acronym_dict(data)              약어 사전 구축
  ├─ generate_domain_syntheses(data, acr)   각 LLM 호출 후 per-call 검사
  │    └─ validate_llm_output() 호출
  ├─ generate_llm_sections(data, acr)       각 LLM 호출 후 per-call 검사
  │    └─ validate_llm_output() 호출
  ├─ build_report()
  ├─ validate_final_report()                 조립 후 최종 sweep
  └─ _print_validation_summary()             결과 요약 출력
```

### 약어 사전 구축 (`_build_acronym_dict`)

3가지 소스에서 약어→풀네임 매핑을 구축합니다:

| 우선순위 | 소스 | 설명 | 항목 수 |
|:--------|:-----|:-----|-------:|
| 1 (최우선) | 하드코딩 | 프롬프트 화이트리스트 + 표준 3GPP 약어 | ~40개 |
| 2 | 원문 추출 | Resolution `searchContent`에서 `ACRONYM(Full Name)` 패턴 추출 | 가변 |
| 3 (최하위) | `RAN1/domain_synonyms.json` | 대문자 키 (MIMO, CSI 등) | ~15개 |

- 하드코딩 항목은 원문 추출로 override 불가
- `searchContent` 사용 (`content`는 LaTeX 포함이라 거짓 양성 위험)
- Resolution ID 패턴 (`AGR-`, `CON-`, `WA-`) 자동 제외

### 검사 유형 (4종)

| 검사 | 심각도 | 자동 수정 | 설명 |
|:-----|:-------|:---------|:-----|
| 약어 환각 | CRITICAL | O | 약어사전 대조 → 오류 풀네임 교체 또는 미지 약어 확장 제거 |
| 수치 정확도 | CRITICAL | X (경고만) | context별 ground truth 대조 (Agreement 건수, FL/Moderator 등) |
| 수식 아티팩트 | MAJOR | O | `_()^()` 등 빈 첨자 패턴 자동 제거 |
| 경어체 혼용 | MINOR | X (경고만) | 비경어 종결 (`-한다.`, `-된다.`) 감지 |

### 검사 시점 (2단계)

1. **Per-call 검사**: 각 LLM 호출 직후 `validate_llm_output()` 실행
   - 도메인 합성: Resolution ID 존재 여부 검증
   - Executive: 글로벌 수치 (Agreement/Conclusion/WA/Tdoc 건수) 대조
   - 경쟁: FL/Moderator "없음" 주장 vs 실제 데이터 대조
   - 전략: Spec 영향 건수 대조
2. **최종 sweep**: 보고서 조립 후 `validate_final_report()` 실행
   - 수식 아티팩트 전체 sweep
   - 잔여 LaTeX (`$...$`) 감지
   - 약어 일관성 (동일 약어가 다른 풀네임으로 사용)
   - 헤딩 구조 검증

### LLM 실패 응답 처리

기본 `session` 실행은 응답 대기 시 종료 코드 4로 멈추고 작업팩 작성 후 같은 명령으로 재개합니다. 입력 검증 오류는 종료 코드 2로 중단되며, 선택한 승인 CLI의 오류도 예외로 전파됩니다. `--no-llm`은 미완료 데이터 초안을 생성하며 최종 서술 검사를 생략합니다. 검증기에는 과거 `"(LLM 호출 실패: ...)"`·`"(LLM 합성 비활성화: ...)"` 마커를 검사에서 제외하는 호환 규칙이 남아 있습니다.

### 콘솔 출력 예시

```
=== 환각 검사 결과 ===
  [CRITICAL] 약어 환각: 오류 풀네임 교체: SGCS(Spectral Gain...) → SGCS(Squared Generalized Cosine Similarity) → 자동 수정
  [MAJOR] 수식 아티팩트: 빈 첨자 제거: '_()^()' → 자동 수정
  [MINOR] 경어체 혼용: 비경어 종결 감지: '...한다.'
  총 CRITICAL 1, MAJOR 1, MINOR 1 — 자동 수정 2건
```

---

## LLM 헤딩 계층 보정

LLM 출력이 보고서 구조와 충돌하지 않도록 후처리합니다 (`_fix_llm_heading_level`):

1. LLM이 삽입한 `## ...` 타이틀 제거 (키워드 매칭: 미팅, 분석, 보고서, Summary 등)
2. 남은 `##` → `###`, `###` → `####` 로 한 단계 내림
3. 모든 LLM 출력 삽입 지점 4곳에 적용 (섹션 1, 3, 4.3, 5)

---

## 부록 A Content 기반 Dedup

동일 내용의 Agreement가 다른 AI에 중복 등장하는 경우, 첫 출현만 본문 표시하고 이후는 참조 표시합니다.

- 키: `content.strip()` (변환 후 전체 본문에서 앞뒤 공백 제거)
- 표시: `**AGR-xxx** *(= AGR-yyy 와 동일)*`
- KG 데이터 미변경 (표시만 변경)
- 총 건수는 dedup 전 원본 건수 유지

---

## 부록 C 수식 색인

수식을 포함한 Resolution(Agreement/Conclusion/WorkingAssumption)을 한 곳에 모아 참조할 수 있는 색인입니다.

- **감지 기준**: Greek 문자(`αβγ...`), 첨자(`₀₁²³`), LaTeX 블록과 원문으로 유지한 명령(`\hat{x}` 등), 수학 기호(`≤≥±∞∫`)
- **소스**: `contentWithEquations` 필드 우선 사용 (fallback: `content`)
- **변환**: `latex_to_readable()` 적용 후 `_has_formula()` 판정
- **출력**: `> 수식을 포함한 Resolution N건` + 각 항목의 ID, AI, 본문

### 기존 실행의 검증 기록

| 미팅 | 수식 포함 Resolution |
|------|:-------------------:|
| RAN1#122 | 34건 |
| RAN1#122b | 20건 |

---

## 버전 이력

| 버전 | 날짜 | 주요 변경 |
|:-----|:-----|:---------|
| v2.0 | 2026-02-09 | 초기 버전 (14섹션, 영어 원문 나열, `content` 필드 사용) |
| v3.0 | 2026-02-10 | 구조 전면 개편 (7섹션+부록, LLM 한국어 합성, `contentWithEquations` 적용) |
| v3.1 | 2026-02-10 | LaTeX 변환 개선 (matrix/cases, 이스케이프 문자, Tdoc 분리, omitted text) |
| v3.2 | 2026-02-10 | 헤딩 계층 역전 수정 (LLM `###`→`####` 강제), 중복 `##` 타이틀 제거, LLM 프롬프트 헤딩 규칙 강화 |
| v3.3 | 2026-02-11 | 중첩 중괄호 수식 수정, 행렬 열 구분자 `&`→`,`, 부록 A content 기반 dedup, Tdoc 상태 동적 집계, footer 버전 통일 |
| v3.4 | 2026-02-11 | `_match_brace()` 스택 기반 중첩 처리, `_process_frac`/`_process_subscripts`/`_process_superscripts` 추가 |
| v3.5 | 2026-02-11 | step 11.5 `\` 경계 아티팩트 정리, `\sum`/`\prod` 단순화, LaTeX 공백 명령 처리 |
| v3.6 | 2026-02-12 | `\circ`→`°` 매핑, `\log` 등 수학함수 보존(step 7.5), `\sout`/`\overline` 처리, LLM 약어환각 방지, 경어체 통일, 데이터 정확성 규칙 |
| v3.7 | 2026-02-12 | 환각 검사 후처리 시스템 (약어 사전 자동 검증, 수치 정확도 대조, 수식 아티팩트 제거, 경어체 검사), per-call + 최종 sweep 2단계 검증 |
| v3.8 | 2026-02-12 | `\varphi`/`\varepsilon` 등 Greek 변종 추가, `\lceil`/`\lfloor`/`\rightarrow` 등 연산자 매핑 확장, 수식 뒤 공백 삽입, tracked-changes brace 아티팩트 제거, 환각 검사 하이픈 정규화 |
| v3.9 | 2026-02-12 | 부록 C 수식 색인 추가, Phase-2 파서 임베딩 테이블 수정 반영 (Agreement content에 pipe-delimited 테이블 포함) |
| v3.10 | 2026-02-27 | Bold→Heading 자동 변환, 도메인 소제목 번호 금지, Executive 헤딩 레벨 수정(####→###), 반영률 주석 추가, 경쟁 분석 반영률 해석 가이드 |

---

## 기존 실행의 검증 기록

### 데이터 완전성 (Neo4j 전수 대조) — v3.5

| 검증 항목 | RAN1#122 | RAN1#122b |
|----------|----------|-----------|
| Agreement ID 1:1 | 296/296 PASS | 287/287 PASS |
| Conclusion ID 1:1 | 27/27 PASS | 32/32 PASS |
| WA ID 1:1 | 2/2 PASS | 3/3 PASS |
| Tdoc 총 건수 | 1593=1593 PASS | 1563=1563 PASS |
| AI 목록 전수 | 50/50 PASS | 28/28 PASS |
| 부록A AI별 건수 | 48 AI 전수 일치 | 27 AI 전수 일치 |
| Tdoc 상태 행 합계 | 1593=1593 PASS | 1563=1563 PASS |

### v3.5 감사 결과 (수정 전)

| 심각도 | 건수 | 주요 내용 |
|:-------|-----:|:---------|
| CRITICAL | 3 | SGCS 약어 환각(LLM), Xiaomi FL/Moderator 데이터 모순(LLM), 빈 수식 `_()_()^()` |
| MAJOR | 7 | 도(°) 기호 미매핑, `\log` 함수 소실, 빈 변수 괄호, FFS 불일치, 헤딩 위반, 전략 섹션 누락 |
| MINOR | 13 | LLM 포뮬러 텍스트, 경어/비경어 혼용, 헤딩 번호 불일치 등 |

### v3.6 수정 내용

| 이슈 | 수정 | 효과 |
|:-----|:-----|:-----|
| `\circ` 미매핑 → `{^ }` | `_OPERATOR_MAP`에 `\circ`→`°` 추가 | 도(°) 기호 정상 출력 |
| `\log` 소실 → `_(10)` | step 7.5 수학함수 보존 | `\log_{10}` → `log_(10)` |
| SGCS 약어 환각 | 프롬프트에 "모르면 추측 금지" + 알려진 약어 목록 | 환각 방지 |
| 데이터 모순 (FL/Moderator) | 경쟁 프롬프트에 데이터 정확성 규칙 | 수치 일치 |
| 경어/비경어 혼용 | 4개 프롬프트 경어체 통일 규칙 | 문체 일관성 |
| 포뮬러 텍스트 | 메타 서술 금지 규칙 | 바로 본론 |

---

## KG 활용 현황 및 확장 가능성

아래 활용 범위는 기존 구현을 분석한 기록입니다. 사내 신규 DB의 실제 스키마와 조회 범위는 실행 완료를 확인할 때 다시 대조합니다.

### 향후 확장 후보

| 우선순위 | 데이터 | 가치 | 난이도 |
|:--------|:-------|:-----|:------|
| 1 | LS (Liaison Statement) | 타 WG 연계 분석 | EASY |
| 2 | CR + CR→Section | Spec 섹션별 변경 추적 | EASY |
| 3 | Cross-Meeting 비교 | 회차 간 트렌드 분석 | MEDIUM |
| 4 | WorkItem 기반 도메인 | 하드코딩 DOMAIN_MAP 대체 | MEDIUM |
| 5 | SessionNotes | Session Chair 정보 | EASY |
