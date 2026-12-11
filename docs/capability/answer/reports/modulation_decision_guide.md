# 기술 Lock-in 권고 보고서 가이드 — 6G Modulation Decision

3GPP RAN1 KG + VDB 데이터를 기반으로 6G 변조 방식의 표준화 합의 수렴도를 분석하고, 선행 설계 Lock-in 시점을 권고하는 보고서의 데이터와 초안을 준비합니다.

BW/SCS 보고서와 같은 분석 단계를 사용하며, 변조 방식의 분류와 성능 주장(Performance Claims) 추출을 별도 생성기에 구현했습니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

> **포지션 추출 결과 확인**: 현재 대화 에이전트가 작성하거나 선택한 CLI가 반환한 원래 포지션 JSON을 파싱한 뒤 기존 근거 검증과 수렴도 계산을 수행합니다. 무효 JSON·누락 필수값은 실패로 남기며, 회사별 객체 추출은 한 번 재시도합니다. 형식상 유효한 빈 배열은 유지하며, 회사의 실제 포지션 부재인지는 원문과 독립 검토로 확인합니다. `--no-llm` 결과의 수렴도·Lock-in 권고는 판단 입력이 미완료인 데이터 초안으로 읽습니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_modulation_decision_report.py` |
| 출력 | `logs/capability/answer/reports/modulation_decision_6g_v{N}_{timestamp}.md` |
| 데이터 소스 | RAN1 Neo4j KG + 로컬 TDoc 청크 + Qdrant의 `ran1_tdoc_chunks`, `ran1_ts_sections`, `ran1_cr_chunks`, `ran1_tr_sections` |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |

---

## 실행 방법

```bash
# 일반 생성 (현재 대화 작업팩 절차로 작성·재개)
"$PY" -B scripts/capability/answer/reports/generate_modulation_decision_report.py

# LLM 없이 (데이터 테이블 + 부록만)
"$PY" -B scripts/capability/answer/reports/generate_modulation_decision_report.py --no-llm

# 최근 N개 미팅으로 범위 제한
"$PY" -B scripts/capability/answer/reports/generate_modulation_decision_report.py --meetings 15
```

**사전 조건** (feature_decision_guide와 동일):
- Neo4j 실행 중 + Qdrant 실행 중
- 서술 작성은 승인 에이전트의 근거 검토를 거쳐 진행합니다. VDB 검색에는 사내 로컬 임베딩 모델을 준비합니다.
- 선택 회의의 KG와 `vectordb/parsed/tdocs/RAN1/<회의>/<TDoc>/chunks.json`, 사용할 유형별 VDB를 준비합니다. 로컬 파일에서 최근 N개 회의를 탐색한 뒤 Agenda `11.4`로 시작하는 문서가 있는 회의를 선택합니다.

보고서 표지와 관련 부록에는 컬렉션별 검색 상태를 표시합니다. 정상 빈 응답은 `성공`, 정상 응답과 실패가 함께 있으면 `부분 실패`, 정상 응답 없이 호출이 실패하면 `실패`, 호출하지 못한 컬렉션은 `미실행`으로 기록합니다. 실제 시도·완료 횟수와 오류 종류를 함께 확인하며, 실패·미실행을 자료 부재로 해석하지 않습니다. 검색 단계가 중단되더라도 Modulation 보고서는 그전에 회수한 VectorDB 근거를 유지하고 KG와 로컬 TDoc으로 계속합니다. BW/SCS 보고서는 같은 상황에서 VectorDB 입력을 비우고 KG와 로컬 TDoc을 사용합니다. 표지의 근거 입력 목록은 각 보고서에 실제 전달된 컬렉션만 표시합니다. 예외 메시지나 접속 자격증명은 기록하지 않습니다.

---

## 변조 방식 분류 체계

6G 변조 방식을 다음 계열로 분류합니다:

| 계열 | 방식 | 설명 |
|:-----|:-----|:-----|
| **GS (Geometric Shaping)** | 1D-NUC | 1차원 비균일 성상도 |
| | 2D-NUC | 2차원 비균일 성상도 |
| | AI-ML NUC | AI/ML 기반 성상도 최적화 |
| | NP-NUC | 비파라메트릭 성상도 |
| **PS (Probabilistic Shaping)** | PAS+CCDM | 확률 진폭 쉐이핑 + CCDM |
| | ESS | Enumerative Sphere Shaping |
| | AC | Arithmetic Coding 기반 |
| **Hybrid** | GS+PS 결합 | 두 계열 혼합 |
| **Higher-QAM** | 4096-QAM 이상 | 고차 QAM 단독 |
| **NR 기준선** | 회수한 TS의 변조 정의 | 적용 release·대역·채널 조건과 함께 비교 |
| **Enhanced-MCS** | MCS 테이블 확장 | 새 변조-코딩 조합 |

---

## 보고서 구조

```
§0 분석 배경
   - 분석 시나리오 (GS vs PS vs Hybrid vs NR-baseline)
   - 핵심 용어 정의 (계열별 방식 목록)
   - 회의 커버리지 표
§1 Lock-in 권고 (LLM 합성)
   - 근거별 설계 권고와 재검토 조건
   - 신뢰도 3계층 표시
§2 핵심사 심층 분석 (LLM 합성)
   - 5대 핵심 회사의 변조 방식 포지션
   - 계열별 지지 회사 분포
§3 리스크 평가 & 타임라인 (LLM 합성)
   - 복잡도 vs 성능 리스크
   - GS/PS 미결 시 구현 영향도
§4 5G NR Modulation Baseline (참고)
   - 실제 회수한 TS와 추출 기법 비교
§5 합의 현황 요약
부록 A: Decision Matrix (기법별 지지 현황·성능 주장과 전체 주제 수렴도)
부록 B: Position 목록 (시간 가중치 적용, 회사별 GS/PS stance)
부록 C: Performance Claims 요약 (TDoc 원문에서 성능 수치 추출)
부록 D: Evidence Chain (증거 연쇄)
부록 E: TDoc 본문 발췌 (VDB: tdoc_chunks)
부록 F: Agreement/Conclusion 원문 (KG 직접 조회)
부록 G: TR 검색 결과 (VDB: tr_sections)
부록 H: 5G NR Spec 원문 발췌 (VDB: ts_sections)
```

---

## feature_decision_guide와의 차이점

| 항목 | feature_decision | modulation_decision |
|:-----|:----------------|:-------------------|
| 기술 분류 | 단순 옵션 목록 | GS/PS/Hybrid 계열 트리 구조 |
| 추가 부록 | 부록 A~H | 부록 C (Performance Claims) 추가; 부록 D~H 순서 상이 |
| VDB 소스 | tdoc, **cr**, ts, tr (4개 전부) | tdoc, **cr**, ts, tr (4개 전부) |
| 복잡도 | 중간 | 높음 (계열 간 혼합 포지션 처리) |

### 성능 주장 추출과 검토

승인 에이전트가 TDoc·TR·Agreement 발췌에서 `technique_stances[].performance_claims`와 `evidence_quote`를 JSON으로 추출합니다. 부록 C는 이 필드를 표로 정리합니다. 성능 수치의 의미·측정 조건·회사 귀속은 인용 원문과 함께 확인합니다.

인용이 없는 주장에는 `[UNQUOTED]`를 표시합니다. 자동 V/U 표시는 Primary 기법명의 원문 출현 대조입니다. 개별 성능 수치나 회사의 stance를 검증한 점수와 구분합니다.

회사별 Primary 입장이 상충하면 요약은 `neutral`로 두고 기법별 입장·인용·성능 주장을 보존합니다. 부록 B에서도 해당 회사를 표시하며, 같은 기법의 지지와 반대가 함께 있으면 두 표시를 모두 보여 줍니다.

---

## VDB 검색 전략

유형별 질의 목록은 `MODULATION_SEARCH_QUERIES`, `MODULATION_TR_QUERIES`, `MODULATION_CR_QUERIES`, `MODULATION_BASELINE_QUERIES`입니다. 디스크 청크는 제목·본문 키워드로 고른 뒤 회사별로 묶어 추출합니다.

**디스크 본문 필터 (`_BODY_KW_MOD`)의 예**: `modulation`, `constellation`, `shaping`, `NUC`, `non-uniform`, `probabilistic`, `geometric`, `QAM`, `CCDM`, `PAS`, `PAPR`, `MCS table`, `spectral efficiency`. 정확한 목록은 스크립트의 상수를 기준으로 조정합니다.

**KG 필터 (`MODULATION_KG_KEYWORDS`)**:
- Neo4j에서 관련 원문을 넓게 조회합니다. 수렴도와 부록은 `MODULATION_STRICT_KEYWORDS`와 Agenda 조건으로 범위를 좁힙니다.

**수행 방식**: 포지션 추출 함수(disk 청크, VDB 청크, TR 결과)에 검색 결과를 파라미터로 전달하며, 별도의 단일 VDB_QUERIES 딕셔너리가 없음.

**검색 컬렉션**: `tdoc_chunks` (Phase-6), `ts_sections` (Phase-7), `cr_chunks` (Phase-8), `tr_sections` (Phase-9)

실제 컬렉션 이름에는 `ran1_` 접두사가 붙습니다. TR 본문은 보고서가 인용하는 `38.760-1`로 한정합니다. 수렴도는 Agreement·FFS 건수에 따른 규칙 기반 지표이며 발생 확률과 구분합니다. 날짜·비용·성능은 원문과 사용자 조건을 근거로 해석합니다.

다른 피처로 확장할 때는 [BW/SCS 가이드의 확장 절차](feature_decision_guide.md#다른-피처로-확장하는-방법)를 따라 검색 범위·JSON 계약·검증 함수·집계·보고서 출력을 함께 맞춥니다. 작은 합성 입력으로 여러 기법, 상충 입장, 빈 결과의 보존 여부를 확인합니다.

---

## 관련 문서

- 보고서 출력: 실행 시 생성되는 `logs/capability/answer/reports/`에서 결과를 확인합니다.
- BW/SCS Lock-in 사례: `docs/capability/answer/reports/feature_decision_guide.md`
- 보고서 카탈로그: `docs/capability/answer/reports/report_catalog.md`
