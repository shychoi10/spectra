# 기술 Lock-in 권고 보고서 가이드 — 6G Feature Decision

3GPP RAN1 KG + VDB 데이터를 기반으로 특정 6G 기술 피처의 표준화 합의 수렴도를 분석하고, 선행 설계 Lock-in 시점을 권고하는 보고서의 데이터와 초안을 준비합니다.

현재 구현은 **6G Channel Bandwidth & Subcarrier Spacing** 분석에 특화되어 있으나, 동일 프레임워크를 다른 피처로 확장 가능합니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

> **포지션 추출 결과 확인**: 현재 대화 에이전트가 작성하거나 선택한 CLI가 반환한 원래 포지션 JSON을 파싱한 뒤 기존 근거 검증과 수렴도 계산을 수행합니다. 무효 JSON·누락 필수값은 실패로 남기며, 회사별 객체 추출은 한 번 재시도합니다. 형식상 유효한 빈 배열은 유지하며, 회사의 실제 포지션 부재인지는 원문과 독립 검토로 확인합니다. `--no-llm` 결과의 수렴도·Lock-in 권고는 판단 입력이 미완료인 데이터 초안으로 읽습니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_feature_decision_report.py` |
| 출력 | `logs/capability/answer/reports/feature_decision_6g_v{N}_{timestamp}.md` |
| 데이터 소스 | RAN1 Neo4j KG + 로컬 TDoc 청크 + Qdrant의 `ran1_tdoc_chunks`, `ran1_ts_sections`, `ran1_cr_chunks`, `ran1_tr_sections` |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |

---

## 실행 방법

```bash
# 일반 생성 (현재 대화 작업팩 절차로 작성·재개)
"$PY" -B scripts/capability/answer/reports/generate_feature_decision_report.py

# LLM 없이 (데이터 테이블 + 부록만)
"$PY" -B scripts/capability/answer/reports/generate_feature_decision_report.py --no-llm

# 최근 N개 미팅으로 범위 제한
"$PY" -B scripts/capability/answer/reports/generate_feature_decision_report.py --meetings 15

# 출력 경로 지정
"$PY" -B scripts/capability/answer/reports/generate_feature_decision_report.py --output-dir /path/to/dir
```

**사전 조건**:
- RAN1 Neo4j 실행 중: 연결 주소는 `axis.bolt_uri("RAN1")`, 인증은 실행용 코드 폴더의 `.env`에서 읽습니다.
- Qdrant 실행 중 (`http://localhost:6333`)
- 서술 작성은 승인 에이전트의 근거 검토를 거쳐 진행합니다. VDB 검색에는 사내 로컬 임베딩 모델을 준비합니다.
- 선택 회의의 KG와 `vectordb/parsed/tdocs/RAN1/<회의>/<TDoc>/chunks.json`을 준비합니다. 회의 자동 감지는 이 로컬 파일을 기준으로 합니다.
- 사용할 유형의 Qdrant 컬렉션을 구축합니다. 각 컬렉션의 임베딩 모델은 로컬 레지스트리와 일치해야 합니다.

보고서 표지와 해당 부록에는 컬렉션별 조회 횟수와 `성공`·`부분 실패`·`실패`·`미실행` 상태가 표시됩니다. 정상적으로 조회한 빈 응답과 연결·임베딩·조회 실패를 구분합니다. 검색 요청 중 일부가 실패하면 회수한 근거와 실패 횟수를 함께 남깁니다. 검색 단계 자체가 중단되면 기존 동작대로 VectorDB 입력을 비우고 KG와 로컬 TDoc으로 보고서를 작성합니다. 이 경우 표지의 근거 입력 목록과 검색 상태를 확인한 뒤 필요한 컬렉션을 다시 점검합니다. 실패·미실행 결과는 해당 자료가 없다는 근거로 사용하지 않습니다. 오류 기록에는 예외 종류와 실패 횟수만 포함합니다.

---

## 보고서 구조

```
§0 분석 배경
   - 분석 시나리오 설명
   - 핵심 용어 정의 (BW 옵션, SCS 옵션 목록)
   - 회의 커버리지 표 (미팅 범위 + 데이터 규모)
§1 Lock-in 권고 (LLM 합성)
   - 실제 추출한 대역·파라미터별 권고와 재검토 조건
   - 근거 ID·원문 인용·검증 상태 표시
§2 핵심사 심층 분석 (LLM 합성)
   - 5대 핵심 회사의 포지션 narrative
   - 회사별 합의 수렴 방향 분석
§3 리스크 평가 & 타임라인 (LLM 합성)
   - 시나리오별 확정/미확정 리스크
   - Lock-in 지연 시 구현 영향도
§4 5G NR Baseline (참고)
   - 회수한 TS의 적용 조건과 추출 후보 비교
§5 합의 현황 요약 (1페이지)
   - Decision Matrix: 각 옵션별 수렴도 점수
부록 A: Decision Matrix 상세 + 수렴도 계산 근거
부록 B: Position 목록 (시간 가중치 적용, [VERIFIED]/[UNVERIFIED])
부록 C: Evidence Chain (KG Agreement 출처 연쇄)
부록 D: TDoc 본문 발췌 (VDB: tdoc_chunks)
부록 E: Agreement/Conclusion 원문 (KG 직접 조회)
부록 F: TR 38.760-1 검색 결과 (VDB: tr_sections)
부록 G: 5G NR Spec 원문 발췌 (VDB: ts_sections)
부록 H: CR 변경 본문 발췌 (VDB: cr_chunks)
```

---

## 핵심 분석 알고리즘

### 최근 N개 미팅 자동 감지

로컬 회의 데이터 디렉터리에서 회의 번호의 최근 순으로 상위 N개를 탐색하고, Agenda `11`로 시작하는 TDoc이 있는 회의를 포함합니다. `--meetings N`은 탐색할 회의 수이며, 포함 회의 수는 이보다 작을 수 있습니다. KG의 회의별 질의와 TDoc VDB 검색에도 선택된 회의 범위를 적용합니다. TS·TR·CR 검색은 로컬 컬렉션에서 관련 근거를 회수합니다.

### 시간 가중치 (Time-weighted Position)

포지션에 연결된 근거 TDoc 중 가장 최신 회의의 표시 가중치로 부록 B를 정렬합니다. 이 값은 LLM 합성 입력이나 수렴도 산식의 가중치가 아닙니다:
- 가장 최근 미팅: 가중치 1.0
- N번째 이전 미팅: 가중치 `max(0.3, 1.0 - gap × 0.15)` (decay_rate = 0.15, 최솟값 0.3)
  - 숫자 회의 번호 차이가 1이면 0.85, 2이면 0.70입니다. `#122b`는 `122.5`로 계산하므로 `#122`와의 차이는 0.5입니다. TDoc과 회의의 매핑이 없으면 표시 가중치 0.50을 사용합니다.

### 수렴도 (Convergence Score) 계산

선택 회의의 KG 결정에서 파라미터(채널 대역폭·SCS) 키워드가 본문(`searchContent`)에 있는 항목을 세어 0~1의 규칙 기반 검토 지표를 계산합니다. 수렴도는 해당 입력 범위와 아래 가중 규칙으로 해석합니다.
정본은 `scripts/capability/answer/reports/generate_feature_decision_report.py` 의 `compute_convergence`입니다.

- `agr` = 키워드가 맞는 Agreement 수, `ffs` = 그중 FFS 가 붙은 Agreement 수, `con` = Conclusion 수, `wa` = Working Assumption 수
- `total = agr + con + wa`, 수렴도 = `(agr×1.0 + wa×0.7 − ffs×0.3) / total` 을 0~1 로 자른 값(`total = 0` 이면 0)
- Conclusion은 분모에만 들어갑니다. VDB 검색 결과와 회의 최신성은 수렴도에 쓰지 않습니다.
- Readiness: 수렴도 ≥ `CONVERGENCE_GREEN_MIN`(0.7) 이면 Green, ≥ `CONVERGENCE_YELLOW_MIN`(0.4) 이면 Yellow, 그 아래는 Red

### 포지션 병합과 Confidence 재산출

디스크와 VDB 추출 응답은 공통 생성 경로를 사용하며, 전달한 근거 TDoc ID를 중복 제거해 보존합니다. 같은 `(회사, 파라미터, 값, 대역, 입장)`의 항목은 근거 TDoc과 인용을 합칩니다. 대역 표기는 `_normalize_band`로 통일합니다.

검증할 때 이전 V/U 마커와 `matched_tdocs`를 초기화하고, 같은 수치·단위가 실제 출현한 TDoc을 `matched_tdocs`에 기록합니다. `_recalculate_confidence()`는 이 확인 결과와 회의 매핑으로 레이블을 다시 계산합니다. 레이블은 정확도 확률을 뜻하지 않습니다.

- `high`: 수치·단위 출현이 확인된 `matched_tdocs`가 서로 다른 회의 2개 이상에 연결됨
- `medium`: 수치·단위가 확인된 일반 추출로, 확인된 회의 수가 high 기준보다 작음
- `low`: N/A, 수치·단위 미확인 또는 TR만을 근거로 한 추출

자동 V/VERIFIED는 선호 수치와 같은 단위의 값이 원문에 출현했음을 표시합니다.
대역별 항목을 먼저 분리한 뒤 각 값을 따로 확인하므로, 한 값의 확인 결과가 다른 대역 값에 복사되지 않습니다. 소수 값도 숫자와 단위를 유지합니다.
회사·대역·stance·quantity 역할이 그 Position을 지지하는지는 인용 원문과 함께 별도로 검토합니다.

Lock-in의 대역별 최다 지지값은 `propose`·`support`·`prefer`를 대상으로 값·대역별 회사 수를 셉니다. 같은 회사의 반복 제안·지지는 한 번 집계하고, 최다 회사 수가 같은 값은 모두 제시합니다. 부록 A.1은 `ALL_TRACKED`의 추적 회사에 같은 집계 기준을 적용합니다. FFS·분석·합의 항목과 개별 입장은 부록 B의 전체 목록에서 확인합니다.

§4의 비교 표는 회수한 TS 절과 실제 추출 후보를 나란히 표시합니다. 값이 없는 입력에는 빈 상태를 표시합니다. 시나리오는 관측 근거와 조건부 해석을 구분하며, 설계 마감일·확률·재설계 비용은 연결된 원문이나 사용자가 제공한 조건으로 검토합니다.

회사별 활동량은 선택 회의의 6G TDoc 집합에서 회사별 distinct 문서 수로 계산합니다.
별칭과 중복 조회 행은 같은 회사·TDoc 한 건으로 합치며 공동 제출 문서는 각 제출 회사에 한 건씩 셉니다.
이 수는 제출 활동량이며 특정 파라미터에 대한 찬성표와 구분합니다.

### 회의 정보 자동 부착

TDoc 번호(`R1-XXXXXXX`)에서 해당 미팅 번호를 자동으로 조회하여 부록 B에 `R1-XXXXXXX (RAN1#XXXx)` 형식으로 표시합니다.

---

## VDB 검색 전략

각 피처 파라미터(BW 옵션, SCS 옵션 등)에 대해 컬렉션별로 분리된 쿼리 목록을 실행합니다.

**내부 구조**: `PARAMETERS` 딕셔너리에 파라미터별 쿼리를 중첩 구조로 정의합니다.

```python
PARAMETERS = {
    "channel_bandwidth": {
        "label": "Channel Bandwidth",           # 보고서 표시명
        "search_queries": [                     # → tdoc_chunks (Phase-6)
            "6G channel bandwidth options MHz",
            "carrier bandwidth 6G NR numerology",
        ],
        "tr_queries": [                         # → tr_sections (Phase-9)
            "channel bandwidth 6G study",
        ],
        "cr_queries": [                         # → cr_chunks (Phase-8)
            "bandwidth CR change request 6G",
        ],
        "value_patterns": [                     # 값 추출 정규식 (Agreement 텍스트에서)
            r'(\d+)\s*MHz.*?(?:channel\s+)?bandwidth',
            r'bandwidth.*?(\d+)\s*MHz',
        ],
        "candidate_values": [                   # 후보 옵션 목록
            "100MHz", "200MHz", "400MHz", "800MHz"
        ],
    },
    "subcarrier_spacing": { ... },             # 동일 구조
}

BASELINE_QUERIES = {                           # → ts_sections (Phase-7), 파라미터 키별 dict
    "channel_bandwidth": [
        "channel bandwidth definition NR operating band",
        "NR channel bandwidth SCS 5G",
    ],
    "subcarrier_spacing": [
        "subcarrier spacing supported values NR numerology",
        "subcarrier spacing 15 30 60 kHz",
    ],
}
```

**검색 흐름**:
1. `PARAMETERS[param]["search_queries"]` → `tdoc_chunks` 검색
2. `PARAMETERS[param]["tr_queries"]` → `tr_sections` 검색
3. `PARAMETERS[param]["cr_queries"]` → `cr_chunks` 검색
4. `BASELINE_QUERIES[param]` → `ts_sections` 검색 (5G NR 기준선 조회용)

> **`value_patterns`**: Agreement 원문에서 수치를 추출하는 정규식입니다. 새 피처에 적용할 때는 해당 수치 형식에 맞게 교체합니다.
> **`candidate_values`**: Agreement 정규식으로 얻은 값의 허용 목록이자 LLM에 제공하는 후보 목록입니다. LLM이 추출한 Position은 별도의 원문 출현 대조와 독립 검토로 확인합니다.

검색 컬렉션: `tdoc_chunks` (Phase-6), `ts_sections` (Phase-7), `cr_chunks` (Phase-8), `tr_sections` (Phase-9)

위 이름은 유형의 약칭입니다. 현재 스크립트의 실제 컬렉션 이름에는 `ran1_` 접두사가 붙습니다. TR 검색은 보고서에 명시한 `38.760-1`로 한정합니다.

---

## 다른 피처로 확장하는 방법

현재 생성기는 BW/SCS용 구현 예시입니다. 다른 피처로 확장할 때는 검색 설정과 함께 아래 운영 경로를 수정하고 작은 합성 입력으로 연결을 확인합니다.

1. **검색 범위**: `WG`, 실제 컬렉션 이름, `TDOC_PARSED_BASE`, WorkItem·Agenda·TR 필터와 회의 감지 조건을 정합니다.
2. **검색·추출 설정**: `PARAMETERS`, `BASELINE_QUERIES`, 디스크 분류용 `_TITLE_KW_*`·`_BODY_KW_*`, `PARAM_CLASSIFY_KEYWORDS`를 함께 맞춥니다.
3. **데이터 계약과 검증**: 현재 JSON 계약은 `bw-scs-object`·`bw-scs-array`, 값 검증은 MHz/kHz/GHz 수량입니다. 범주형 피처에는 해당 타입·파서·검증 함수를 준비합니다.
4. **집계와 렌더링**: BW/SCS 키를 직접 사용하는 분기·표·수렴도·프롬프트를 새 피처에 맞춥니다. 입력에 없는 값이나 일정이 표에 자동으로 생기지 않는지 확인합니다.
5. **작은 회귀 검증**: 원문이 있는 값/없는 값, 여러 대역, 상충 입장, 빈 검색 결과로 생성 결과를 확인합니다. 기존 기준은 `test_report_source_metadata.py`에서 볼 수 있습니다.

`generate_modulation_decision_report.py`가 이 확장의 대표적인 예시입니다.

---

## 관련 문서

- 보고서 출력: 실행 시 생성되는 `logs/capability/answer/reports/`에서 결과를 확인합니다.
- 변조 방식 확장 사례: `docs/capability/answer/reports/modulation_decision_guide.md`
- 보고서 카탈로그: `docs/capability/answer/reports/report_catalog.md`
