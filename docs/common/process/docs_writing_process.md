# docs 작성 프로세스

문서 작성 시 단일 정본·참조·실측 근거를 유지하는 절차다. 공통 문체 기준은
[standards README](../standards/README.md#문서-문체-기준)를 따른다.

아래 WG 간 독립성·Phase 배치·README/Step 템플릿·Spec 대조·VDB 검증 절차는
`docs/tsg/{TSG}/formal/{WG}/phase-{N}/`의 구축 문서에 적용한다. 공통·역량·발행 문서는
[디렉토리 구조 가이드](../standards/directory_structure_guide.md)와 해당 축의 작성·보존 계약에
맞춰 배치하며, WG Phase 템플릿을 일괄 적용하지 않는다.

## 원칙

1. **다른 WG 문서는 구조와 설명 수준을 참고한다.** RAN1 문서의 목차·단계 배치·판단 근거와 예외 설명을 검토하되, 대상 WG의 원문·요구사항에 맞게 작성한다. 각 문서의 완성도는 해당 WG의 구현·운영에 필요한 설명과 실제 근거로 확인한다.
2. **문서 독립성 원칙 (WG 간 참조 금지)** — 각 WG의 docs(README, step1~3, Spec 등)는 **해당 WG 데이터만으로 완결**되어야 한다.
   - 다른 WG의 실측 수치를 대상 WG의 설명에 가져오지 않는다(예: "RAN1은 993, RAN4는 22,374").
   - "RAN1 대비 차이", "RAN4 vs RAN5" 같은 비교표 대신 대상 WG의 설계 근거를 설명한다.
   - 수치는 대상 WG의 Neo4j에서 검증한다.
   - WG 간 비교가 필요하면 `logs/common/verification/`의 별도 검증 보고서에 기록한다.
   - **이유**: 구현자/운영자가 해당 WG 문서만 보고도 완전히 이해·구현·검증할 수 있어야 한다. 다른 WG 수치가 잔존하면 그 WG 문서와의 동기화 부담이 생기고 읽는 이에게 혼란을 준다.
3. **상세 설명의 기준 문서를 정한다.** 기술 설명은 해당 `docs/` 문서에서 관리하고 README에는 요약과 링크를 둔다.
4. **중복 설명은 링크로 연결한다.** 같은 규칙을 여러 파일에 복사하지 않고 기준 문서를 참조한다.
5. **WG Phase 문서는 해당 Phase 폴더 안에** — `docs/tsg/{TSG}/formal/{WG}/phase-{N}/`에 배치한다. 여러 WG가 함께 쓰는 구축 절차는 `docs/tsg/build/`, 두 작업 이상이 쓰는 공통 절차는 `docs/common/`의 배치 기준을 따른다.

---

## docs 디렉토리 구조

```
docs/tsg/RAN/formal/{WG}/phase-{N}/
├── README.md                    # Phase 개요, Step 트리, 현재 상태, 스크립트 실행법
├── design-spec/
│   └── {spec_name}.md          # Spec 정의 (일반 Markdown 문서)
├── step1_{name}.md             # Step-1 상세 가이드
├── step2_{name}.md             # Step-2 상세 가이드
└── step3_{name}.md             # Step-3 상세 가이드
```

## README.md 표준 구조

```markdown
# Phase-N: {Phase 이름}

## 개요
한 문장으로 Phase 목적 설명.

## 목표
- 핵심 기능, 타겟 사용자, CQ 참조

## 데이터 소스
| 소스 | 형태 | 용도 |

## 해당 WG 고유 특성
각 WG의 TDoc 패턴, 미팅 구조, 스키마 특이사항 등을 서술한다.
(다른 WG와의 비교 테이블 금지 — 문서 독립성 원칙)

## Step 구조
트리 형태 (Stage 포함, 상태 이모지)

## 검증 레벨 (Phase-6~9)
| Level | 이름 | 검증 내용 | 상태 |

## 현재 상태
| 지표 | 값 |

## 미해결 사항 (있는 경우)
| 항목 | 영향 | 처리 방안 |

## 스크립트
실행 명령어 (환경변수 포함)

## 문서 구조
디렉토리 트리
```

## step별 .md 표준 구조

```markdown
# Phase-N Step-M: {Step 이름}

## 개요
한 문장.

## Stage 구조
트리.

## 데이터 흐름
입력 → 처리 → 출력.

## Stage M-1: {이름}
### 입력
### 처리
### 출력
### 검증

(Stage 반복)

## 결과
수치 테이블.
```

## 수치 기재 규칙

- **실측값만 기재** — 추정치, 미측정 값 금지
- **결과 파일 경로와 JSON 키 명시** — 프로젝트 루트 기준 상대 경로 + JSON 키 경로를 기재한다. 저장소 밖의 결과와 과거 실행 기록은 [경로 표준](../standards/path_standard.md)의 예외 기준을 따른다.
   - ✅ 올바른 예: "(`logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json:summary.passed`)"
   - ✅ 올바른 예: "(`ontology/output/tsg/RAN/formal/parsed_ts/RAN3/parse_summary.json:total_sections`)"
   - ❌ 금지: "(파싱 로그 기준)", "(Neo4j 기준)", "(measured)"
- **결과 파일이 없으면 수치 기재 금지** — '미검증', '결과 파일 부재'로 표기. 추정치/짐작 금지.
- **Appendix A 참조** — Spec의 기준 수치와 실측값 대조 기재
- **타임스탬프** — 수치 옆에 측정 시점 기재 (큰 변동이 있을 때)

> **근거**: 교훈 28 (CQ 결과 파일 없이 PASS 보고 13건). 결과 파일 경로를 강제하지 않으면 "있을 것이다" 추정이 docs에 잔존하여 후속 검증 무력화.

---

## spec ↔ docs 정합성 검증 (필수)

docs 작성 후 다음 정합성 확인. 한 항목이라도 불일치이면 docs 수정 (단, spec이 sed-copy로 잘못 기재되었으면 spec 재작성 후 재대조).

| 영역 | 검증 |
|---|---|
| Appendix A 수치 | spec Appendix A 값 == README/step3 보고 수치 (전수 대조). spec에 "미측정"만 표기되어 있으면 구현 완료 후 실측치로 spec Appendix A 갱신 후 docs 작성. |
| 클래스/관계 수 | spec Step 4/5 정의 수 == docs 클래스/관계 표 |
| CQ 수 | spec CQ 정의 수 == docs CQ 결과 수 (PASS+FAIL+WARN+DEFER 합) |
| 다른 WG 내용이 남아 있는지 자동 검사 | `python3 scripts/common/validation/spec_residue_audit.py --wg RAN{N} --phase {P} --strict`를 실행한다. 이 명령은 `docs/tsg/RAN/formal/RAN{N}/phase-{P}/design-spec/**/*.md`에서 CORE_SPEC/DOMAIN_TERM/TDOC_PREFIX/TSGR_FOLDER/NEO4J_PORT/QDRANT_COLL 6종을 검사한다. 대응하는 영어 설계 문서는 별도로 읽고 대조한다. CLI에서 WG와 Phase를 지정한다. |
| 자동 검사 뒤 문서 통독 | 비교·참고 문맥과 코드 블록은 위 검사에서 제외된다. README·step 문서, 숫자만 남은 통계와 비교 서술도 별도로 읽고 원본 자료·현재 구현과 대조한다. 자동 검사 결과 0건과 문서 전체 검토 완료를 구분해 기록한다. |

> **근거**: F5 (RAN3 phase-1 EXPECTED_TOTAL=116614 RAN2 값이 spec/docs 모두에 잔존했어도 현재 docs 가이드로는 검출 불가). spec ↔ docs 정합성 검증이 필수 단계로 명시되어야 함.

> **불일치 발견 시 처리**: spec이 권위. 단, spec이 sed-copy로 잘못 기재되었으면 spec 재작성 → 재대조 → docs 수정. 임의 수치 끼워 맞추기 절대 금지.

---

## VDB Phase (6~9) 구현 검증 절차

> Phase-6~9는 Qdrant VectorDB를 사용한다. 구현 완료 후 docs 작성 전에 아래 검증을 수행한다.

### 3중 수치 대조 (필수)

파싱 결과 ↔ Qdrant ↔ docs 간 수치 일치 확인:

| 대조 항목 | 소스 A | 소스 B | 허용 오차 |
|----------|--------|--------|----------|
| 파싱 수 | chunks.json 파일 수 / parse_summary.json | docs step1 수치 | 0 |
| 적재 수 | Qdrant collection point_count | docs step2 수치 | 0 |
| CQ 결과 | cq_search_results.json | docs step3 수치 | 0 |
| 파싱→적재 차이 | chunks 수 - Qdrant 포인트 수 | docs에 사유 기재 | 임베딩 실패분 명시 |

### Qdrant 인스턴스 검증 (4레벨)

| Level | 이름 | 검증 내용 | 성공 기준 |
|-------|------|----------|----------|
| L1 | 무결성 | 빈 청크(0tok) 비율, 미달(1-99tok) 비율, 초과(2K+) 비율 | 빈 청크 < 1% |
| L2 | 검색 품질 | 의미검색 top-10의 주제 관련성, CQ별 노이즈 쿼리 점수 | 해당 모델·CQ에 선언된 기준을 적용하고, `UNVERIFIED_LABELS` 항목은 원문 대조 결과를 기록 |
| L3 | 메타 필터 | 모든 필터링용 필드의 정확성 (specNumber, category 등) | 100% |
| L4 | KG 정합성 | tdocNumber → Neo4j 매칭, sectionId → Phase-3/7 매칭 | 매칭 가능분 100% |

### CQ 2-Tier 검증 (Phase-6 이후 표준)

| Tier | 범위 | 목적 | 예시 |
|------|------|------|------|
| Scoped | 단일 미팅 필터 | PoC 회귀 테스트 | meetingId=RAN2#130 |
| Full-scope | 전체 미팅 | 실사용 품질 검증 | 필터 없음 |

### docs 기재 시 필수 포함 항목

docs step3_validation.md에 반드시 포함:
1. **CQ 테스트 수 / PASS / FAIL / DEFER** (정확한 수치)
2. **FAIL 원인 분석** (각 건별 사유. "한국어 cross-lingual 한계" 등)
3. **메타 필터 결과** (필터별 100% 또는 실패 건수)
4. **파싱→적재 차이 사유** (임베딩 실패 N건 등)

---

## 본문 수치 갱신 정책

### 정본 기준

- **현재 통계**: 대상 WG·회의·규격 범위와 코드·입력 판본을 명시한 해당 PC의 실행·측정 결과를 기준으로 합니다.
- **자동 검사 기준값**: 각 검사 도구가 실제로 읽는 CQ JSON의 판정 조건 또는 도구별 기준값 JSON을 확인합니다. 파일별 용도와 갱신 절차는 [기준값 안내](../baselines/README.md)를 따릅니다.
- **과거 스냅샷**: `baseline_snapshot_YYYY-MM-DD.md` 형식의 Markdown은 당시 측정값과 기준값 변경 이력입니다. 현재 통계로 재사용할 때는 범위·판본·측정 시점을 먼저 대조합니다. 개발 PC의 과거 스냅샷과 개인 기준값 JSON은 소스 배포에서 제외합니다. 각 PC에서는 자신의 데이터 범위에 맞춰 측정 기록·기준값을 관리합니다.
- **기준값 차이 검증 도구**: `scripts/common/data-integrity/detect_baseline_drift.py`는 CQ JSON의 판정 조건을 실제 KG 측정·검증 결과와 대조합니다.

### 갱신할 값과 보존할 기록

| docs 위치 | 정책 |
|---|---|
| **README "주요 통계" 표 / "현재" 표시** | 해당 범위·판본의 현재 측정 결과로 갱신 |
| **Phase 완료 시점 기록** ("Phase-N 완료 시점 X") | 당시 측정 시점과 값을 보존 |
| **기준값과 측정값이 다른 영역** (예: RAN5 Section 10,349 → 33,948) | 과거 기록의 시점과 값을 보존하고, 현재 측정값·차이의 원인·검증 근거를 별도로 연결 |
| **재실행 시 자동 갱신되는 산출물 카운트** | 그대로 (다음 재실행 때 자동 정정) |

### 과거 갱신 사례 (RAN1 docs 22건)

- 122,257 → 123,677 (TDoc, phase-1/step1, step2)
- 113,436 → 115,984 (Qdrant unique, phase-6/step1, step2 + phase-7/8/9 README)
- 866,000 → 889,396 (TDoc 청크, phase-6 + phase-7/9)

### 갱신 시 의무

1. 대상 범위·코드·입력 판본이 일치하는 현재 실행·측정 결과를 확인한다. 과거 스냅샷은 당시 이력으로 구분하고, 자동 검사 기준값은 해당 도구가 읽는 CQ JSON 또는 기준값 JSON과 대조한다.
2. 각 WG 문서에서 수치의 의미와 측정 시점을 대조해 현재 통계만 갱신한다. Phase 완료 시점의 값은 보존한다.
3. Spec 본문 의미 변경(cardinality/관계·클래스/CQ·게이트)과 형식/prose/측정값/파일명 정정은 5 WG 공통 [AGENTS.md §3.1](../../../AGENTS.md)의 기술적 판단 위임·정합화·검증 의무를 따른다.
4. 다섯 WG의 전체 운영 데이터를 대조할 때는 `detect_baseline_drift.py`와
   `scripts/common/cq/data-quality/run_all.py`를 실행하고 drift, FAIL, NO_DATA가 모두 0인지 확인합니다.
   선택 구축에서는 [설치 안내](internal_install_guide.md)의 해당 자료별 검증과 선택 범위의 CQ로 수치를 확인합니다.

### Appendix A·baseline 갱신 판단

- **RAN1을 포함한 5 WG spec Appendix A 갱신**: 원문·현행 계약·해당 WG 실측을 대조해 에이전트가 갱신 여부와 범위를 결정한다. Phase 완료 시점의 수치는 보존하고, 현재 수치는 입력 판본·출처·실행 결과와 연결한다.
- **5 WG VDB 재임베딩 후 baseline 갱신 시점**: 입력·청크 신원, KG·VDB 실측과 기존 회귀 기준을 대조해 에이전트가 결정한다. drift 원인과 변경 영향을 규명하고 실제 재검증을 마친 근거로 갱신한다.
- **RAN5 Section drift 처리**: 시점 보존 + drift 명시 (이미 docs 갱신 완료)

Appendix A·baseline을 검사 통과에 맞춰 자동 갱신하거나 기준을 완화하는 것은 금지한다.
원문 근거·실행 결과·입력 신원이 부족한 항목은 보충할 증거와 재개 조건을 기록하고 보류한다.
