# 기술 구현 방향 분석 보고서 가이드 — CSI Port

3GPP RAN1 수십 개 미팅에 걸친 CSI Port 관련 Resolution을 장기 추적하여, 모뎀 구현 착수 가능 여부와 방향을 안내하는 보고서의 데이터와 초안을 준비합니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_csi_port_report.py` |
| 출력 | `logs/capability/answer/reports/csi_port_implementation_{timestamp}.md` |
| 데이터 소스 | Neo4j KG (Phase 1-4) + Qdrant VDB (4개 컬렉션 전부) |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |

---

## 실행 방법

```bash
# 일반 생성 (현재 대화 작업팩 절차로 작성·재개)
"$PY" -B scripts/capability/answer/reports/generate_csi_port_report.py

# LLM 없이 (데이터 규모·부록 생성, §0~§6은 자리표시자)
"$PY" -B scripts/capability/answer/reports/generate_csi_port_report.py --no-llm

# VDB 검색 없이
"$PY" -B scripts/capability/answer/reports/generate_csi_port_report.py --no-vectordb
```

`--no-llm`은 §0~§6에 `(--no-llm 모드)`를 넣고 데이터 규모와 부록을 생성합니다. 확정도 매트릭스는 일반 실행의 §0 합성 과정에서 만듭니다.

일반 실행에서 VectorDB 연결, 로컬 임베딩 또는 검색이 실패하면 오류를 전달하고 보고서 저장 전에 중단합니다. 정상적으로 조회한 결과가 비어 있을 때만 헤더에 `VectorDB 검색 결과 0건`을 기록합니다. KG만 사용할 때는 `--no-vectordb`를 지정하며, 이 경우 헤더에는 검색을 건너뛰었다고 표시합니다.

**사전 조건**:
- Neo4j 실행 및 Phase 1-4 적재 완료
- VDB 검색을 사용하는 실행에서는 Qdrant, Phase 6-9 적재 데이터, 사내 로컬 임베딩 모델을 준비합니다. `--no-vectordb`는 VDB 검색을 건너뜁니다.
- 서술 작성은 승인 에이전트의 근거 검토를 거쳐 진행합니다.

---

## 보고서 구조

```
[헤더]
   - 메타데이터 (생성일, 분석 범위, 데이터 소스)
   - 조회 정렬과 근거 유형별 레이블 설명
   - 데이터 규모 표
용어 정의
   - 18개 핵심 약어 정의 표 (CSI, CRI, O_CPU, CMR/IMR, FD/SD, mTRP/CJT 등)
   - LLM 혼동 방지용 주의사항 포함 (예: O_CPU ≠ Overlapping)
§0 임원 요약 (1페이지)
   - TOP 5 구현 착수 권고 항목
   - 확정도 매트릭스 (한눈에 보기)
§1 구현 시사점 & 권고 (LLM 합성)
   - 각 기능별 "지금 구현 가능 / 대기 / 보류" 레이블
   - 최근 회의 기록을 먼저 검토하고 동일 항목의 적용 범위와 변경 근거 확인
§2 표준화 결정사항 요약
   - 미팅별 주요 Agreement 타임라인
   - 확정도별 분류
§3 기술 상세: 코드북 & 보고 메커니즘
   - Type-I / Type-II 코드북 현황
   - CRI (CSI-RS Resource Indicator) 보고
§4 Spec 변경 이력 (CR 기반)
   - TS 38.211/212/213/214 관련 CR 목록
   - 섹션별 변경 내용
§5 TR 연구의 구현 시사점
   - TR 38.843 AI/ML 연구 결과 중 CSI Port 관련
§6 구현 로드맵 (WBS + 게이트, LLM 합성)
   - Phase별 구현 마일스톤 제안
   - 확정 대기 중인 항목의 의존성 표시
부록 A: Agreement 전체 목록 (KG 직접 조회)
부록 B: CR 변경 상세 (KG 직접 조회)
부록 C: TS 조문 원문 (VDB: ts_sections)
부록 D: CR 변경 본문 (VDB: cr_chunks)
부록 E: TR 원문 발췌 (VDB: tr_sections)
부록 F: TDoc 원문 발췌 (VDB: tdoc_chunks)
부록 G: Conclusion/WA 전체 목록 (KG 직접 조회)
```

---

## 확정도 라벨 체계

각 CSI Port 기능 항목을 다음 5단계로 분류합니다:

| 라벨 | 의미 | 구현 착수 |
|:-----|:-----|:---------|
| **확정** | Agreement이며 `hasFFS` 표시가 없음 | 해당 판본·기능 범위와 승인 근거를 확인한 뒤 착수 판단 |
| **부분확정** | 핵심은 결정, 세부 파라미터 FFS | 기본 구조 착수, 파라미터 대기 |
| **방향확정** | 방향성 합의, 상세 미결 | 아키텍처 설계 착수, 구현 대기 |
| **논의중** | 활발히 논의 중, 아직 합의 없음 | 관찰만, 착수 보류 |
| **잠정가정** | Working assumption 상태 | 리스크 감수 후 착수 가능 |

위 라벨은 `compute_confidence_level()`이 기록 유형과 `hasFFS`·`hasConsensus`로 붙이는
분류입니다. 최근 회의 기록부터 검토하고, 같은 항목의 결정이 달라지면 적용 release·판본·
기능 범위와 후속 승인 근거를 연결해 판단합니다. 변경 이력과 근거는 §2에 명시합니다.

---

## CSI Port 필터링 (Agreement 검색)

Neo4j에서 CSI Port 관련 Agreement를 추출하는 정규식:

```python
CSI_PORT_REGEX = (
    r'(?i).*(128|64|48)[-\s]*(CSI[-\s]?RS)?\s*port.*'   # 포트 수 + CSI-RS 기반
    r'|.*port.*(128|64|48).*'                             # 역순 포트 수 매칭
    r'|.*CSI[-\s]?RS.*port.*'                             # CSI-RS port 직접 언급
    r'|.*Type[-\s]?(I|II).*codebook.*'                    # Type-I/II 코드북
    r'|.*CRI[-\s]based.*CSI.*'                            # CRI 기반 CSI
    r'|.*codebook.*refin.*'                               # 코드북 정제/개선
    r'|.*CSI.*overhead.*'                                 # CSI 오버헤드
)
```

---

## VDB 검색 쿼리

컬렉션별로 최적화된 쿼리 세트를 사용합니다. 총 **12번의 VDB 쿼리** 수행.

```python
# TDoc 원문 (tdoc_chunks) — 5개 쿼리
VDB_QUERIES = {
    "codebook_type1":  "CSI-RS port Type-I codebook SP MP 128-port 64-port precoding refinement",
    "codebook_type2":  "Type-II codebook Doppler CSI feedback overhead CRI reporting 128 port",
    "cri_reporting":   "CRI based CSI reporting PUCCH multiplexing resource indicator overhead",
    "port_config":     "CSI-RS port configuration 48 64 128 antenna port mapping resource",
    "implementation":  "CSI port implementation complexity modem codebook UE capability",
}

# TS 조문 (ts_sections) — 3개 쿼리
TS_CSI_QUERIES = [
    "CSI reporting codebook Type-I Type-II configuration",
    "CSI-RS resource configuration port mapping antenna",
    "PMI codebook selection CRI CSI-RS 128 port",
]

# CR 변경 본문 (cr_chunks) — 2개 쿼리
CR_QUERIES = [
    "CSI port codebook Type-I Type-II refinement change",
    "CRI based CSI reporting overhead port extension",
]

# TR 연구 (tr_sections) — 2개 쿼리
TR_QUERIES = [
    "CSI codebook MIMO evaluation port extension performance",
    "MIMO enhancement CSI feedback overhead codebook comparison",
]
```

---

## 개발 당시 기술 컨텍스트 (Type-I / II 코드북)

아래는 보고서 설계에 사용한 참고 항목입니다. 보고서 작성 시에는 대상 release·판본의 표준 조문과 해당 항목의 후속 회의 근거를 연결해 현재 적용 내용을 확인합니다.

### Type-I 코드북
- 단일 패널 및 멀티 패널 지원
- CSI-RS 최대 32 포트
- Rel-15/16 기반, 비교적 안정적

### Type-II 코드북
- 고정밀 빔포밍 (FD-MIMO)
- `typeII-FePortSelection-r19`: TS 38.214 V19.3.0 §5.2.2.2.9a의 48/64 포트 코드북
- AI/ML 기반 CSI 압축 연구(TR 38.843)와 연동

### 구현 주의사항
- `typeII-FePortSelection-r19`의 파라미터(`paramCombination-r19`)에 기록된 FFS와 후속 합의를 함께 확인하고, 구현 착수 판단에는 대상 판본에서 확인한 상태를 사용합니다.
- 48/64 포트 집합 CSI-RS 리소스 매핑 방식이 Rel-19에서 변경됨 (TS 38.214 §5.2.2.2.9a)

---

## 유사 보고서로 확장하는 방법

다른 Rel-19/20 기능(예: HARQ 확장, NTN PRACH, AI/ML 빔 관리)의 구현 방향 분석 보고서를 만들려면:

1. `CSI_PORT_REGEX` → 해당 기능의 Agreement 필터 정규식으로 교체
2. `VDB_QUERIES` (dict, 5개) → 해당 기능 관련 기술 용어로 교체 (tdoc_chunks 범용 쿼리)
3. `TS_CSI_QUERIES` (list, 3개) → ts_sections 전용 쿼리로 교체
4. `CR_QUERIES` (list, 2개) → cr_chunks 전용 쿼리로 교체
5. `TR_QUERIES` (list, 2개) → tr_sections 전용 쿼리로 교체
6. §3의 기술 상세 섹션 제목 수정
7. 부록 구성은 동일하게 재사용 가능

---

## 관련 문서

- Lock-in 권고 사례: `docs/capability/answer/reports/feature_decision_guide.md`
- 보고서 카탈로그: `docs/capability/answer/reports/report_catalog.md`
