# 그래프의 누락된 연결 검사와 복구

**범위**: 5 WG × Phase 0~11 모든 노드 타입 orphan/placeholder 사고 종합
**당시 복구 결과**: 14,454 → 0 orphan (100%) + 22,117 PRESENTED_AT 관계 + 12 Meeting 노드 추가
**당시 검증**: 75 CQ PASS (회귀 0건)

## 현재 RAN1 참조 무결성 판정

RAN1의 `CQ-RAN1-P1-DQ-01`과 `CQ-RAN1-P1-DQ-T4-04`는 관계 없는 노드의 원시 건수와
그중 backfill 마커 보유·recovery 마커 제외 건수를 계속 보고한다. 판정은 문항의 `evaluation`
선언에 따라 [공유 평가자](../../../../scripts/common/cq/data-quality/reference_integrity.py)가
source, 현재 canonical 생성 규칙과 실행별 생성 결과, 각 생성기가 관리하는 속성, 예상 연결을 대조해 수행한다.
이 근거로 설명한 노드와 설명되지 않는 결함을 나누며, 설명되지 않는 결함이 0건이고
source·generation 검증도 완료된 경우 PASS다. 라벨이나 `_createdBy` 표지 하나만으로
정상으로 분류하지 않는다. source 부재·변조, canonical 불일치, 중복 신원, 예상 연결 누락은
각각 실제 진단으로 보고한다.
source가 요구하는 각 참조 ID는 현재 그래프에 정확히 한 개씩 존재하고 선언된 label과 일치해야 한다.

이는 CQ의 정의·형식을 개선한 것이다. 과거 baseline 72와 그 수치 상한 79, backfill orphan
0건 기록은 당시 관측으로 보존한다. RAN1 두 문항의 현재 판정에는 참조 무결성 계약을 적용하며,
다른 WG의 수치 기준값과 `ACKNOWLEDGED_STALE` 선언은 그대로 따른다.
아래 패턴 카탈로그와 처리 이력의 수치는 각 수리 당시의 기록이다.

---

## 1. 발견된 모든 orphan 패턴 카탈로그

### 패턴 A: phase-6-backfill placeholder Tdoc (14,454건, 4 WG)

**증상**: VDB는 있지만 KG에 노드 없는 Tdoc → Phase-6에서 placeholder 생성. `_createdBy='phase-6-backfill'` + 모든 속성 빈 값.

**WG별 분포**:
| WG | placeholder | 비율 |
|---|---:|---:|
| RAN1 | 1 | 0.001% |
| RAN2 | 2,244 | 1.87% |
| **RAN3** | **8,682** | **14.85%** ⚠️ |
| RAN4 | 3,527 | 2.11% |

당시 Phase 완료 집계와 별도로 placeholder의 실제 연결 상태를 확인하면서 이 결함을 발견했다.

#### Root Cause — 5가지 세부 원인

| # | 단계 | 결함 | 영향 |
|---|---|---|---|
| 1 | **Phase-1 정규식 dash 미인식** | `RAN3#`만 인식, `RAN3-103` (dash) 미인식 → 미팅 ID `None` → 통째 skip | RAN3 ~3,161 |
| 2 | **Phase-1 정규식 false positive** | `[-_]?(e)?`이 `RAN3#127_EOM_v5.xlsx`의 `EOM`의 `e` 잘못 매칭 | RAN3 ~2,038 |
| 3 | **Phase-0 Participant List 다운로드** | 3GPP가 `TDoc_List_Meeting_RAN3#101Bis.xlsx` 이름으로 Participant List 게시 | RAN3 2,299 |
| 4 | **Phase-0 일부 미팅 xlsx 부재** | RAN3#107-e, #119bis-e 등 본 미팅 xlsx 없음 | RAN3 ~3,198 |
| 5 | **Phase-6 RAN5 convert_meeting_id Electronic 무시** | `TSGR5_86_Electronic` → `RAN5#86` (KG는 `RAN5#86-e`로 추가됨) | 4 WG 27 미팅 명명 불일치 |

**Cause 1 상세** (`scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/03_tdoc_instances.py:122`):
```python
# Before
match = re.search(r'RAN3#(\d+)[-_]?(bis|BIS|Bis)?(?:[-_]?(e))?', filename)
# After (2026-04-25 v1, 2026-04-27 v2)
match = re.search(r'RAN3[#\-_](\d+)(?:[-_]?(bis|BIS|Bis))?(?:[-_](e))?(?=[^A-Za-z0-9]|$)', filename)
```
v2 핵심: `(?=[^A-Za-z0-9]|$)` — space/dot/dash/underscore/end 모두 허용 (v1은 space 제외 → false negative 9건).

**Cause 5 상세** (`scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/parse_tdoc_lib.py:1378`):
```python
# Before — Electronic 키워드 무시
if wg == "RAN5":
    m = re.match(r'_?(\d+[a-z]*(?:bis)?)', suffix)
    return f"{wg}#{m.group(1)}"  # TSGR5_86_Electronic → RAN5#86

# After — Electronic 인식
if wg == "RAN5":
    m = re.match(r'_?(\d+[a-z]*(?:bis)?)(.*)$', suffix)
    if m:
        meeting_num = m.group(1)
        location = m.group(2) or ""
        if 'electronic' in location.lower():
            return f"{wg}#{meeting_num}-e"  # TSGR5_86_Electronic → RAN5#86-e
        return f"{wg}#{meeting_num}"
```

#### 검출

```cypher
MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' AND NOT (t)--() RETURN count(t)
```

#### 처리 (Recovery 3 Round)

**Round 1: VDB metadata 기반 PRESENTED_AT 복원** (12,039)
- VDB payload `meetingId` 100% 보유 → KG Meeting과 매칭
- 마커: `recoveredBy='phase-6-backfill-recovery'`

**Round 2: 누락 Meeting 노드 추가 + alias 매핑** (2,415)
- 4 Meeting 신규 (RAN3#107-e, #119bis-e, RAN4#101-bis-e, RAN4#80Bis)
- alias 정규화 (RAN3#128→#128-e, RAN3#129→#129-e)
- 마커: `recoveredBy='phase-6-backfill-recovery-round2'`

**Round 3: RAN4 *Bis 미팅 8개 추가** (7,663)
- RAN4#78Bis, #82Bis, #84Bis, #86Bis, #88Bis, #90Bis, #92Bis, #94_eBis
- 마커: `recoveredBy='phase-6-backfill-recovery-round3'`

**최종**:
| WG | placeholder Before | After | 누적 PRESENTED_AT 복원 |
|---|---:|---:|---:|
| RAN1 | 1 | **0** | 1 |
| RAN2 | 2,244 | **0** | 2,244 |
| RAN3 | 8,682 | **0** | 8,682 |
| RAN4 | 3,527 | **0** | 11,190 (정상 Tdoc 7,663 포함) |
| **합계** | **14,454** | **0** | **22,117** |

#### 알려진 위험

🟡 **RAN4 Round 3 새 7,663건 정합성**: 도메인 표본 24건은 시기와 도메인이 모두 맞았다(각 미팅 시기와 Tdoc prefix 일치). 나머지 7,639건은 이 표본으로 확인하지 않았다
🟡 **alias 매핑 정합성**: KG `-e` suffix와 VDB 단순 형식이 같은 미팅인지 0.014% 의심

#### 재발 방지

- **당시 75 CQ baseline** — 현재 실행 문항과 판정은 `run_all.py`의 tier 선언·생성기 및 개별 평가 계약을 따른다.
- **Phase-1 column 검증 5 WG 일괄 적용** (Participant List 즉시 raise)
- **Phase-1 정규식 v2 RAN3/RAN4** (dash + 단어 경계)
- **Phase-6 RAN1~5 Electronic 인식 일괄 적용**
- **게이트 3종**: validate_tdoc_list_xlsx.py / check_meeting_consistency.py / detect_backfill_patterns.py
- **회의에 연결되지 않은 Tdoc**: check_meeting_extractor_parity.py 가 5 WG 전부를 blocking 으로 센다

#### 현재 검사와 복구 대상 추적

`check_meeting_extractor_parity.py`는 5 WG의 회의에 연결되지 않은 Tdoc을 blocking으로
검사한다. `detect_backfill_patterns.py`는 backfill placeholder와 orphan 분포를 보고하며,
조회 실패는 종료 코드에 반영한다. 현재 구축본의 값은 각 검사를 실행해 확인한다.

기존 구축본의 `_createdBy`·`recoveredBy` 표지와 당시 처리 기록을 함께 보면 복구 대상을 추적할 수 있다.
회의 이름은 해당 WG의 `phase-1/jsonld/meeting_id.py` 정규화 규칙과 대조한다.

#### 복구 관계를 되돌릴 때

위 마커는 당시 처리 범위를 식별하는 단서다. 되돌릴 대상 노드·관계의 ID와 현재 연결을 먼저 조회하고, 해당 구축본의 백업 및 실행 기록과 대조해 대상 목록을 확정한다. 이후 추가된 연결도 함께 확인하고 확정한 목록에만 변경을 적용한다.

---

### 패턴 B: 누락 미팅으로 인한 placeholder (RAN4 *Bis 8개, RAN3 #107-e/#119bis-e)

**증상**: KG에 Meeting 노드 자체가 없어 Tdoc placeholder가 PRESENTED_AT 못 맺음.

**Root Cause**:
1. Phase-0 xlsx 자체 부재 (RAN3#107-e, RAN3#119bis-e — TDoc_List 파일 없음)
2. Phase-1 정규식 누락 (RAN4 *Bis — 정상 xlsx 있는데 정규식 false positive로 다른 미팅으로 적재)

**검출**:
```cypher
MATCH (m:Meeting) WHERE NOT (m)--() RETURN m.meetingNumber
```
또는 `check_meeting_consistency.py` (Phase-1↔Phase-6 미팅 일치)

**처리**: Meeting 노드를 추가하고 PRESENTED_AT을 복원했다.
`check_meeting_extractor_parity.py`는 회의에 연결되지 않은 Tdoc을 검사해 같은 결함의 재발을 보고한다.

**재발 방지**:
- `validate_tdoc_list_xlsx.py`: Phase-0 xlsx 분류 검증
- `check_meeting_consistency.py`: Phase-6 후 미팅 일치 검증
- Phase-1 정규식 v2 (5 WG 모두): 단어 경계 + dash 형식 지원

---

### 패턴 C: KG-VDB 명명 불일치 (alias 가능 27건)

**증상**: VDB는 단순 명명 (`RAN3#128`), KG는 suffix 추가 (`RAN3#128-e`). 같은 미팅이지만 다른 이름.

**Root Cause**:
- Phase-1 명명 정책: xlsx 파일명에 `-e` 있으면 추가
- Phase-6 RAN5 코드: `convert_meeting_id`에서 `Electronic` 키워드 무시 → 단순 명명
- 결과: KG에 `RAN5#86-e`, VDB에 `RAN5#86` 같은 미팅에 다른 이름

**검출**:
```bash
python3 scripts/common/data-integrity/check_meeting_consistency.py
```

**처리**: 개최 형식을 포함한 ID는 `Meeting.meetingNumber`와 VDB `payload.meetingId`에
저장한다. 비교용으로 정규화한 ID는 `Meeting.canonicalMeetingNumber`에 저장한다
(`docs/tsg/build/standards/meeting_id_normalization.md` §3.2). 대조는 양쪽을 정본형으로 정규화한
뒤에 한다. 정규화해도 일치하지 않으면 그것은 표기 차이가 아니라 실제 결손이다.

**재발 방지**:
- Phase-6 RAN1~5 `convert_meeting_id` Electronic 인식 일괄 적용
- `check_meeting_consistency.py`: 양쪽을 정본형으로 정규화해 대조(검사 C)하고,
  정본 필드가 규칙과 어긋난 노드(검사 A)와 한 회의가 두 노드로 중복 생성된 경우(검사 B)를
  따로 집계한다. 두 결과에 맞춰 속성 교정과 중복 노드 정리를 구분한다.

---

### 패턴 D: Spec 콤마 다중값 placeholder (RAN3 37건, RAN5 1건)

**증상**: `Spec.specNumber`에 콤마로 구분된 다중값 (예: `38.423, 36.423`). 어떤 노드도 참조 안 함 (rel=0).

**Root Cause**: Phase-1 Spec 노드 생성 시 단일 specNumber만 받아야 하는데, CR/Tdoc의 "여러 spec에 영향" 표시가 그대로 콤마 string으로 저장됨.

**검출**:
```cypher
MATCH (s:Spec)
WHERE s.specNumber CONTAINS ',' OR s.specNumber = '-' OR s.specNumber IS NULL OR s.specNumber = ''
OPTIONAL MATCH (s)-[r]-()
RETURN elementId(s) AS elementId, s.specNumber AS specNumber, count(r) AS relationships
```

**처리**: 관계가 0개인 노드도 원문과 생성 규칙을 대조한다. 잘못 생성된 노드로 확인한
`elementId`만 `$confirmedElementIds` 목록에 넣고, 같은 DB에서 삭제 직전에 다시 조회한다.
다음 명령은 그 목록에 있는 노드 중 잘못된 번호와 연결 부재 조건을 모두 만족하는 대상만 삭제한다.
```cypher
MATCH (s:Spec)
WHERE elementId(s) IN $confirmedElementIds
  AND (s.specNumber CONTAINS ',' OR s.specNumber = '-' OR s.specNumber IS NULL OR s.specNumber = '')
  AND NOT (s)--()
DELETE s
```

**재발 방지**: 현재 RAN3·RAN5의 Phase-1 `02_reference_classes.py`는
`normalize_spec_list()`로 복수 규격 번호를 분리·정규화하고, `generate_specs()`에서
번호별 `Spec` 인스턴스를 생성한다. 재생성·적재 후 위 조회로 잘못된 번호와 연결 상태를 확인한다.

---

### 패턴 E: Meeting 중복 명명 orphan (RAN3 4건)

**증상**: 같은 미팅이 다른 표기로 KG에 중복 생성. 한쪽은 정상 (Tdoc 보유), 다른쪽은 orphan.

**예시**:
- `RAN3#121-bis` (orphan, 0 Tdoc) vs `RAN3#121bis` (1011 Tdoc) — 같은 미팅
- `RAN3#123-bis` (orphan) vs `RAN3#123bis` (743 Tdoc)

**Root Cause**: Phase-1 reference_classes.py가 동일 미팅의 다른 표기 (`-bis` vs `bis`)를 별개 노드로 생성. 정규화 부재.

**검출**:
```cypher
MATCH (m1:Meeting), (m2:Meeting)
WHERE m1.meetingNumber <> m2.meetingNumber
  AND replace(m1.meetingNumber, '-', '') = replace(m2.meetingNumber, '-', '')
RETURN m1.meetingNumber, m2.meetingNumber
```

또는 단순 orphan 검출:
```cypher
MATCH (m:Meeting) WHERE NOT (m)--() RETURN m.meetingNumber
```

**처리**: orphan 측 안전 삭제 (정상 노드에 모든 데이터 매핑됨 확인 후)

**재발 방지**:
- 현재 RAN3의 Phase-1 `meeting_id.py`는 `extract_meeting_from_filename()`에서
  `-bis`·`bis`를 `bis`로 통일하고, `canonical_meeting_id()`에서 정본형을 만든다.
  `02_reference_classes.py`는 이 두 함수를 사용해 `Meeting` 인스턴스를 생성한다.
- `check_meeting_consistency.py`와 해당 데이터 품질 CQ로 중복 및 정규화 불일치를 확인한다.

---

### 패턴 F: CR orphan + Tdoc 별도 존재 (2건)

**증상**: 같은 tdocNumber로 Tdoc 노드는 정상 (관계 多), CR 노드는 orphan (관계 0). VDB cr_chunks에도 청크 부재.

**예시**: R2-1805402, R3-186101

**Root Cause**: Phase-4 backfill이 CR placeholder 생성 시 reasonForChange/summaryOfChange는 채웠으나 Meeting/CRPack/Spec 관계 못 맺음.

**검출**:
```cypher
MATCH (c:CR)
WHERE c._createdBy='phase-4-backfill' AND NOT (c)--()
RETURN c.tdocNumber
```

**처리**: 동일 tdocNumber Tdoc 노드의 미팅 정보를 CR 노드에 PRESENTED_AT으로 복제
```cypher
MATCH (t:Tdoc {tdocNumber: 'X'})-[:PRESENTED_AT]->(m:Meeting),
      (c:CR {tdocNumber: 'X'})
WHERE NOT (c)-[:PRESENTED_AT]->(m)
CREATE (c)-[:PRESENTED_AT {recoveredBy:'cr-orphan-recovery'}]->(m)
```

**재발 방지**: Phase-4 backfill 정책 변경 (placeholder 생성 시 관계 동시 생성 보장)

---

### 패턴 G: 참조 안 된 entity (Spec/Company/Contact 등 ~200건)

**증상**: 정상 적재된 노드인데 어떤 다른 노드도 참조 안 함.

**예시**: Spec 38.808, 38.857 (study spec) 등

**Root Cause**: 정상 패턴 — 정의되었으나 활용 안 된 entity. 데이터 품질 문제 아님.

**처리**: 그대로 둠 (정상)

**현재 RAN1 구분 방법**: source에서 실제 신원을 재구성하고 현재 canonical 생성 결과의
소유 속성과 예상 연결을 대조한다. 예상 연결이 없는 source-backed 참조 노드도 원시 건수에
포함해 보고한다. 속성·표지는 진단 단서이며, 정상 판정의 근거는 위 공유 평가자의 실제 대조다.

---

## 2. 종합 검출 명령

### 일상 검수 (선언된 데이터 품질 CQ)
```bash
python3 scripts/common/cq/data-quality/run_all.py
# 실행 대상은 run_all.py의 선언과 생성기 문항을 따른다.
```

### 상세 backfill 분석
```bash
python3 scripts/common/data-integrity/detect_backfill_patterns.py
# 모든 _createdBy 마커 + orphan 분포
```

### Phase-0 xlsx 검증 (수집 직후)
```bash
python3 scripts/common/data-integrity/validate_tdoc_list_xlsx.py --strict
# Participant List 등 잘못된 xlsx 즉시 차단
```

### Phase-6 후 미팅 일치
```bash
python3 scripts/common/data-integrity/check_meeting_consistency.py --strict
# KG↔VDB 미팅 일치성 검증 (KG 부재 미팅 즉시 발견)
```

---

## 3. 즉시 실행 cypher (긴급 점검용)

### 모든 노드 타입 orphan 카운트
```cypher
MATCH (n) WHERE NOT (n)--()
RETURN labels(n)[0] AS label, count(n) AS c
ORDER BY c DESC
```

### backfill 마커 + orphan
```cypher
MATCH (n)
WHERE n._createdBy IS NOT NULL
  AND n._createdBy CONTAINS 'backfill'
  AND NOT n._createdBy CONTAINS 'recovery'
  AND NOT (n)--()
RETURN labels(n)[0], n._createdBy, count(n)
ORDER BY count(n) DESC
```

### 식별자 필드 결손
```cypher
MATCH (s:Spec) WHERE s.specNumber IS NULL OR s.specNumber = '' OR s.specNumber CONTAINS ',' RETURN count(s);
MATCH (m:Meeting) WHERE m.meetingNumber IS NULL OR m.meetingNumber = '' RETURN count(m);
MATCH (n:CR) WHERE n.tdocNumber IS NULL OR n.tdocNumber = '' RETURN count(n);
```

---

## 4. 우선순위 처리 매트릭스

| 발견 시 | 처리 |
|---|---|
| Tdoc orphan + `_createdBy='phase-6-backfill'` | `check_meeting_extractor_parity.py` 로 어느 회의가 비어 있는지 특정 → 그 회의의 입력·파싱 트리부터 본다 |
| Meeting orphan | `check_meeting_consistency.py` → 중복 또는 부재 미팅 식별 |
| Spec/Section 콤마 다중값 + rel=0 | 원문·생성 규칙과 대조하고, 잘못 생성된 고립 노드로 확인된 대상만 정리 |
| CR orphan + Tdoc 노드 동일 tdocNumber 존재 | WG·회의·원문 신원을 대조한 뒤 필요한 관계 복원 |
| Company/Contact orphan | RAN1은 source·canonical·예상 연결을 대조해 참조 노드 또는 결함으로 분류 |
| 새 backfill 마커 발견 | 즉시 분석. Phase-N의 backfill 정책 점검 |

---

## 5. 재발 방지 코드 위치

| 도구 | 위치 | 트리거 |
|---|---|---|
| Phase-0 xlsx validator | `scripts/common/data-integrity/validate_tdoc_list_xlsx.py` | 데이터 수집 후 |
| Phase-1 column 검증 (5 WG) | `scripts/tsg/RAN/formal/RAN{1~5}/phase-1/jsonld/03_tdoc_instances.py` | Phase-1 적재 시 자동 (Participant List → ValueError raise) |
| Phase-6 Electronic 인식 (5 WG) | `scripts/tsg/RAN/formal/RAN{1~5}/phase-6/tdoc-parser/parse_tdoc_lib.py` | Phase-6 적재 시 자동 |
| Meeting 일치 검증 | `scripts/common/data-integrity/check_meeting_consistency.py` | Phase-6 후 |
| CQ 회귀 감지 | `scripts/common/cq/data-quality/run_all.py` | 적재 후 또는 정기 점검 시 실행 |
| backfill 패턴 검출 | `scripts/common/data-integrity/detect_backfill_patterns.py` | 무결성 점검 또는 정기 점검 시 실행 |
| 회의에 연결되지 않은 Tdoc | `scripts/common/data-integrity/check_meeting_extractor_parity.py` | 무결성 묶음 (5 WG · blocking) |

---

## 6. 후속 작업에 적용할 기준

후속 Phase·WG 작업에서는 이 문서의 사례와 [회의 ID 정규화 규칙](../standards/meeting_id_normalization.md)을 확인한다. 적재 후 연결·식별자·원문 근거를 검증하고, 새 결함은 재현 입력과 검사 항목을 함께 남긴다.

---

## 7. 처리 이력 요약 (2026-04-25~27)

| 영역 | 처리 |
|---|---|
| Tdoc placeholder 14,454 | 0 (recovery 100%) |
| CR placeholder orphan 2 | 0 (Tdoc 정보 복제) |
| RAN3 Spec 콤마 37 | 삭제 |
| RAN5 Spec '-' 1 | 삭제 |
| RAN3 Meeting 중복 4 | 삭제 (정상 노드 별도 존재) |
| **5 WG 모든 노드 타입 orphan** | **0** |
| **5 WG 9개 식별자 필드 결손** | **0** |
| 회귀 감지 CQ | **75** (Tier 1+2+3+4) |

---

## 8. 같은 사고 다시 안 만들려면 — 체크리스트

### 새 Phase 추가 시
- [ ] 적재 코드에 식별자 필드 NULL 검증 추가
- [ ] backfill placeholder 생성 시 ALARM (silent 금지) 또는 임계값 적용
- [ ] Phase 적재 후 `run_all.py` 실행 → 선언된 전체 CQ의 실제 판정 확인

### 새 WG 추가 시
- [ ] xlsx validator 실행 (`validate_tdoc_list_xlsx.py`)
- [ ] Phase-1 정규식이 그 WG 패턴 cover하는지 테스트
- [ ] Phase-6 폴더 명명 규칙 확인 (Electronic/bis 등)
- [ ] 적재 후 `check_meeting_consistency.py` 실행

### 정기 (월간)
- [ ] `run_all.py`로 선언된 전체 CQ 회귀 감지
- [ ] `detect_backfill_patterns.py` 새 패턴 발견
- [ ] 진짜 orphan 사례 시 본 가이드 §1에 패턴 추가
