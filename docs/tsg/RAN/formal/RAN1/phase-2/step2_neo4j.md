# Step-2: Neo4j Loading

## 개요

JSON-LD 인스턴스를 Neo4j에 적재하고 Phase-1 데이터와 관계를 생성한다. Resolution, Role, Embedded Content 3종류의 로더를 순서대로 실행한다.

## Stage

| Stage | 내용 | 상태 |
|----------|------|------|
| 2-1 | Resolution 노드 적재 | ✅ 완료 |
| 2-2 | Summary/SessionNotes 노드 적재 | ✅ 완료 |
| 2-3 | Figure/Table/Chart 노드 적재 | ✅ 완료 |
| 2-4 | 관계 생성 | ✅ 완료 |

## 노드

아래 수량과 관계 수는 기존 적재·검증 기록이다. 재실행한 입력 범위와 결과는 해당 실행 로그로 대조한다.

| 노드 | 수량 |
|------|------|
| Resolution (총계) | 25,856 |
| - Agreement | 22,094 |
| - Conclusion | 2,824 |
| - WorkingAssumption | 938 |
| Summary | 3,710 |
| SessionNotes | 721 |
| Figure | 1,411 |
| Table | 1,518 |
| Chart | 1 |

### Resolution 속성 (Spec §3.1, §7)

| 속성 | 설명 |
|------|------|
| `resolutionId` | 고유 식별자 (예: AGR-112-8.1-001) |
| `content` | 본문 (`[EQUATION]` 마커, **검색용**) |
| `contentWithEquations` | 본문 (`$LaTeX$` 인라인, **답변/렌더링용**) |
| `sequence` | 같은 Agenda 내 순서 |
| `sessionContext` | 세션 정보 |
| `note` | 부가 설명 |
| `hasFFS` / `hasTBD` | Agreement/WA: 해당 결의 본문의 FFS/TBD 표지. 현재 해소 여부는 후속 결정과 대조 |
| `hasConsensus` | Conclusion: 지정된 부정 합의 패턴에 따른 규칙 판정 |

### Figure 파일 경로

`Figure.filePath`는 대표 파일의 저장소 루트 기준 상대경로다. 같은 그림의 추가 미디어 부품과
그리기 XML은 선택 속성 `moreFilePaths`의 문자열 목록으로 적재한다. Step-1의 JSON
`more_file_paths`가 JSON-LD의 `moreFilePaths`로 전달되며, 추가 파일이 없으면 Neo4j에는 빈
목록을 저장한다. 기존 `figureId`와 대표 `filePath`는 유지한다.

## 관계

| 관계 | 설명 | 수량 |
|------|------|------|
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | 25,856 |
| `MADE_AT` | Resolution → Meeting | 25,856 |
| `REFERENCES` | Resolution → Tdoc | 4,344 (참조가 있는 결정 2,962개 · TDoc 3,540개) |
| `PRESENTED_AT` | Summary/SessionNotes → Meeting | 4,432 (Summary 3,711 · SessionNotes 721). Summary 하나(R1-2007482)는 Phase-1 TDoc 목록의 RAN1#102-e 와 회의록의 RAN1#103-e 두 회의에 이어진다 |
| `MODERATED_BY` | Summary → Company | 3,710 (Summary 전부) |
| `CHAIRED_BY` | SessionNotes → Company | 721 |
| `HAS_FIGURE` | Resolution → Figure | 1,297 (그림 1,297개 · 결정 392개, 그림마다 결정 하나) |
| `HAS_TABLE` | Resolution → Table | 1,281 |
| `HAS_CHART` | Resolution → Chart | 1 |
| `CONTAINED_IN` | Figure/Table/Chart → Meeting | 2,930 (Figure 1,411 · Table 1,518 · Chart 1) |
| `RELATED_TO` | Tdoc/CR → WorkItem | 82,295 (패치로 복구) |
| `TARGET_RELEASE` | Tdoc → Release | 87,067 (패치로 복구. TR → Release 26건은 Phase-5) |
| `IS_REVISION_OF` | Tdoc → Tdoc | 11,433 (패치로 복구) |
| `REVISED_TO` | Tdoc → Tdoc | 11,433 (패치로 복구) |
| `CC_TO` | LS → WorkingGroup | 3,086 (패치로 복구) |
| `ORIGINAL_LS` | LS → LS | 0 (대상 LS가 스코프 밖) |
| `REPLY_IN` | Tdoc → Tdoc | 466 |

`REFERENCES` 는 결정 본문(`content`)에 적힌 TDoc 번호에서 뽑는다. 결정 본문은 다음 결정 표시나 다음 TDoc 항목 앞에서 끊는다(예외 조건은 `scripts/tsg/RAN/formal/common/decision_marks.py` 머리말). 예전 파싱은 결정 본문에 뒤따르는 TDoc 항목까지 붙여 그 번호들도 참조로 잡았기 때문에 수가 훨씬 많았다(19,454). Phase-1 TDoc 에 없는 번호는 잇지 않으므로 JSON-LD 의 참조 4,405건 중 4,344건만 간선이 된다.

> 주의: 초기 번호 패턴 `R\d-\d{7}` 은 `R1- 2004871` 처럼 하이픈 뒤에 공백이 끼거나 다른 하이픈 문자를 쓴 번호를 놓쳤다(당시 결정 16개에서 16건, 예: `AGR-101-e-7.2.3-001` 의 R1-2004871). 현행 [Step-1 파서](step1_parsing.md)는 공용 `decision_marks.tdoc_ids`로 이 번호들을 정규화하고, 로더는 JSON-LD의 `references` 값을 Phase-1 `tdocNumber`와 대조해 잇는다.

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/01_load_decisions.py` | Resolution 노드 및 관계 적재 | 1번째 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/02_load_roles.py` | Summary/SessionNotes 노드 및 관계 적재 | 2번째 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/03_load_embedded.py` | Figure/Table/Chart 노드 및 관계 적재 | 3번째 |

## 실행 방법

```bash
# Resolution 적재
python3 scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/01_load_decisions.py

# Role 적재
python3 scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/02_load_roles.py

# Embedded Content 적재
python3 scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/03_load_embedded.py
```

## 핵심 설계 결정

### content vs contentWithEquations (Spec §8)

Neo4j에 두 필드 모두 적재. 검색과 답변 생성에서 각각 다른 필드를 사용:

```cypher
// Spec §8: WHERE=content (검색), RETURN=COALESCE(contentWithEquations, content) (답변)
MATCH (r:Agreement)
WHERE r.content CONTAINS 'processing time'
RETURN r.resolutionId, COALESCE(r.contentWithEquations, r.content)
```

### Summary/SessionNotes 중복 방지

Summary와 SessionNotes는 기존 Phase-1 Tdoc 노드에 라벨을 추가하는 방식. Two-pass 접근:

1. Phase-1 TDoc을 `t.tdocNumber = $tdocNumber`로 찾고 `SET t:Summary`처럼 역할 라벨을 추가합니다.
2. 매칭 실패 시에만 새 노드 CREATE

<a id="재적재-시-옛-노드--간선-회수"></a>
### 재적재 시 옛 노드 · 간선 제거

`01_load_decisions.py` 는 JSON-LD 에 없는 Resolution 노드를, `03_load_embedded.py` 는 JSON-LD 에 없는 Figure · Table · Chart 노드를 DETACH DELETE 한다(`cleanup_stale_nodes`). 표 신원(`TBL-100-001`)도 회의와 순번으로 지으므로 파서가 표를 덜 읽거나 회의 신원 표기가 바뀌면 옛 노드가 남아 같은 표가 두 회의에 걸린다.

재실행 시 JSON-LD 가 더 이상 선언하지 않는 **간선**도 제거한다(`reclaim_stale_edges` 함수).
노드 정리는 사라진 신원만 본다. 결정 신원(`AGR-112-7.2-001`)은 의제와 순번으로 짓기 때문에, 파서가 결정을 하나 더 읽거나 덜 읽으면 같은 신원이 다른 결정을 가리키게 되고 노드는 새 내용으로 덮이지만 옛 결정의 `REFERENCES` 등은 `MERGE` 가 지우지 않아 그대로 남는다.

- 이 적재기가 쓰는 관계는 `MERGE` 할 때마다 이번 실행의 표식(`_run`)을 받는다.
- 모두 붙인 뒤 `OWNED_EDGES` 에 적힌 (출발 라벨, 관계) 중 표식이 다른 간선을 지운다. 붙일지 말지의 규칙을 다시 쓰지 않으므로 두 규칙이 어긋날 자리가 없다.
- 제거는 backfill AgendaItem 고아 정리 전에 수행한다 — 옛 간선이 빠진 뒤에야 고아가 된 AgendaItem 이 보인다.
- 로더는 인자 없이 JSON-LD 전체를 적재하므로 한 번의 실행이 선언 전체다. 일부만 싣는 호출을 새로 만들면 이 전제가 깨진다.
- 제거 대상: `01` = Resolution → `MADE_AT` · `RESOLUTION_BELONGS_TO` · `REFERENCES` / `03` = Resolution → `HAS_FIGURE` · `HAS_TABLE` · `HAS_CHART`, Figure · Table · Chart → `CONTAINED_IN` / `02_load_roles.py` 는 Summary · SessionNotes 의 `MODERATED_BY` · `CHAIRED_BY` 를 같은 방식으로 이미 제거한다.
- `02_load_roles.py` 는 입력이 더 이상 선언하지 않는 Tdoc 의 `Summary` · `SessionNotes` 라벨과 그 라벨에 딸린 속성도 제거한다(`reclaim_role_labels`). 라벨은 `SET` 으로만 붙으므로, 파서가 어떤 TDoc 을 더 이상 Summary 로 읽지 않아도 옛 라벨이 남아 수를 부풀린다.

> 주의: 사회자 · 의장 회사는 `CompanyResolver` 가 세 단계로 찾는다. ① 입력의 회사 URI 가 Phase-1 `Company.id` 와 같으면 그 노드 ② 아니면 URI 에서 복원한 이름이 `companyName` · `aliases` 중 하나와만 맞을 때 그 노드 ③ 아니면 그 역할 문서의 `SUBMITTED_BY` 회사가 하나뿐일 때 그 회사. 셋 다 실패하면 잇지 않고 실행 끝에 목록으로 찍는다. ① 만 쓰던 때는 이름에 `/` 가 든 회사(URI 로 바뀌며 `_` 가 됨)이거나, 보고서 원문이 `Moderator (Sumsung)` 처럼 오타나 사람 이름을 적은 Summary 이면 회사 연결이 누락되었다. 사회자는 보통 그 요약 문서를 낸 회사이므로 ③ 을 마지막에 둔다.

### Meeting 연결

JSON-LD 의 `madeAt` 값은 Phase-1 `Meeting.id` 와 같은 형식이라 변환하지 않고 그대로 찾는다(`-e` 표기도 그대로 둔다). 결정 하나는 회의 하나에만 이어지고, Phase-1 에 없는 회의는 만들지 않는다:

```
JSON-LD: madeAt = "tdoc:meeting/RAN1_100-e" → Neo4j: MATCH (m:Meeting {id: "tdoc:meeting/RAN1_100-e"})
```

## Bug Fix 이력

### Meeting ID 형식 불일치 (2026-01-22)

e-meeting에 `-e` 접미사가 붙어 매칭 실패. `STARTS WITH` 매칭으로 해결:

```cypher
MATCH (m:Meeting) WHERE ANY(num IN m.meetingNumber
  WHERE num = r.meetingNum OR num STARTS WITH r.meetingNum + '-')
```

| 관계 | Before | After |
|------|--------|-------|
| MADE_AT (Resolution) | 68.2% (16,629) | 100%+ (24,646) |
| PRESENTED_AT (Summary) | 50.4% (1,698) | 100% (3,370) |
| PRESENTED_AT (SessionNotes) | 60.3% (399) | 100% (662) |

### Meeting ID underscore → hash 변환 (2026-01-27)

> 지금 로더는 이 변환을 쓰지 않는다. `madeAt` 을 Phase-1 `Meeting.id` 와 그대로 견준다(위 「Meeting 연결」 절, `01_load_decisions.py` 의 `create_resolution_relationships`).

Phase-2 JSON-LD의 underscore 형식(`RAN1_100`)을 Phase-1의 hash 형식(`RAN1#100`)으로 변환:

```text
"canonicalMeetingNum": r["madeAt"].replace("tdoc:meeting/", "").replace("_", "#")
```

### canonicalMeetingNumber 속성 (2026-01-26)

COVID-era e-meeting 처리를 위한 속성. RAN1#100(대면, COVID 중단)과 RAN1#100-e(e-meeting 연속)가 동일한 `canonicalMeetingNumber = 'RAN1#100'`을 공유.

Spec Section 5.6에 명시: 두 Meeting 노드 모두 유지, Resolution은 **두 Meeting 모두에 연결됨** (246개 MADE_AT 관계).

> 지금 로더는 `Meeting.id` 가 같은 회의 하나에만 `MADE_AT` 을 잇는다(위 「Meeting 연결」 절). 두 회의 모두에 잇는다는 이 절과 설계 Spec 의 서술은 지금 코드와 다르다.

### Summary/SessionNotes 중복 노드 수정 (2026-01-29)

기존 Phase-1 Tdoc과 중복 생성되던 문제 해결. `MERGE` 대신 two-pass 방식(MATCH + conditional CREATE) 적용.

### Company 고아 노드 정리 (2026-01-30)

5개 Company 고아 노드 발견 및 삭제:

| 노드 | 원인 | 관계 수 |
|------|------|---------|
| `Pengcheng Laboratory` | case 중복 (소문자 `laboratory`가 정상) | 0 |
| `WI rapporteur (X)` × 4 | 역할이 회사명으로 잘못 파싱 | 0 |

예방: `01_company_normalization.py`에 WI/SI/SWI 역할 패턴, case-insensitive dedup 추가.

### WorkItem RELATED_TO 관계 누락 (2026-01-31)

**근본 원인**: `03_tdoc_instances.py`의 JSON-LD 키 불일치 버그.

| 비교 항목 | relatedTo (버그) | 다른 OP들 (정상) |
|-----------|------------------|------------------|
| JSON-LD 키 | `"tdoc:relatedTo"` | `"submittedBy"`, `"belongsTo"` 등 |
| 01_load_kg.py | `item['relatedTo']` | `item['submittedBy']` 등 |
| 결과 | **null** (키 불일치) | 정상 매칭 |

모든 Object Property 키는 접두사 없이 (`"submittedBy"`, `"hasContact"`, `"belongsTo"` 등) 저장되지만,
`relatedTo`만 `"tdoc:relatedTo"`로 저장되어 Neo4j 로더에서 매칭 실패. 419개 WorkItem 노드가 고아 상태.

**영향 범위**: 74,259개 Tdoc의 WorkItem 연결 전부 누락

**수정 내용**:

1. `scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/03_tdoc_instances.py` line 326: `"tdoc:relatedTo"` → `"relatedTo"` (향후 재생성 대비)
2. `scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/01_load_kg.py` line 170: `coalesce(item['relatedTo'], item['tdoc:relatedTo'])` (양쪽 키 호환)
3. 당시 적재본에는 별도 패치를 적용했다. 현행 생성·적재 코드는 재적재 시 같은 관계를 만든다.

**패치 결과**:

| 항목 | Before | After |
|------|--------|-------|
| RELATED_TO 관계 | 0 | 78,101 |
| 연결된 WorkItem | 0/419 | 419/419 |
| CR→WorkItem | 0 | 11,368 |
| 고아 WorkItem | 419 | 0 |

**검증 (CQ 경로 확인)**:

| 패턴 | WorkItem | CR | 대상 |
|------|----------|-----|------|
| WorkItem→CR→Spec (CQ 3-5) | 204 | 10,530 | 50 Spec |
| WorkItem→CR←Resolution (CQ 4-4) | 119 | 2,771 | 1,264 Resolution |

### JSON-LD 키 불일치 6개 OP 관계 누락 (2026-02-02)

**근본 원인**: `03_tdoc_instances.py`의 `relatedTo` 버그(2026-01-31)와 동일 패턴. 6개 Object Property 키에 `"tdoc:"` 접두사가 붙어 `01_load_kg.py`에서 매칭 실패.

| OP 키 (버그) | 관계 유형 | JSON-LD 데이터 | 유실된 관계 |
|:---|:---|---:|---:|
| `tdoc:targetRelease` | TARGET_RELEASE | 82,626 | 82,626 |
| `tdoc:isRevisionOf` | IS_REVISION_OF | 11,810 | 11,810 |
| `tdoc:revisedTo` | REVISED_TO | 11,457 | 11,457 |
| `tdoc:ccTo` | CC_TO | 2,956 | 2,956 |
| `tdoc:originalLS` | ORIGINAL_LS | 1,818 | 1,818 |
| `tdoc:replyIn` | REPLY_IN | 192 | 192 |
| **합계** | | **110,859** | **110,859** |

**영향 범위**:
- Release 13개 노드 전부 고아 상태
- WorkingGroup 30개 노드 고아 상태 (CC_TO 누락)
- Tdoc revision chain 완전 단절

**수정 내용**:

1. `scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/03_tdoc_instances.py`: 6개 키에서 `"tdoc:"` 접두사 제거
2. `scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/01_load_kg.py`: 6개 키에 `coalesce(item['key'], item['tdoc:key'])` 적용
3. 당시 적재본에는 별도 패치를 적용했다. 현행 생성·적재 코드는 재적재 시 같은 관계를 만든다.

**패치 결과**:

| 관계 유형 | Before | After | 비고 |
|:---|---:|---:|:---|
| TARGET_RELEASE | 0 | 82,626 | Release 고아 13→0 |
| IS_REVISION_OF | 0 | 11,243 | 95.2% (일부 대상 스코프 밖) |
| REVISED_TO | 0 | 11,092 | 96.8% (일부 대상 스코프 밖) |
| CC_TO | 0 | 2,956 | WG 고아 30→0 |
| ORIGINAL_LS | 0 | 0 | 대상 LS가 타 WG 소속 |
| REPLY_IN | 0 | 38 | 대상 Tdoc 대부분 스코프 밖 |
| **합계** | **0** | **107,955** | |

**참고**: ORIGINAL_LS(0%)와 REPLY_IN(19.8%)의 낮은 매칭률은 버그가 아닌 데이터 스코프 한계. LS의 original/reply 대상이 타 WG(RAN2, RAN3 등) 문서이므로 RAN1 전용 DB에서 매칭 불가.

### PRESENTED_AT 관계 누락 (2026-02-02)

**근본 원인**: `02_load_roles.py`의 Meeting URI 변환 버그. `replace("-", "#")`를 사용했으나 실제 JSON-LD 데이터는 underscore 형식(`RAN1_100b`)이므로 `replace("_", "#")`가 올바른 변환.

```text
# 버그 (당시 02_load_roles.py):
meeting_num = s["meeting"].replace("tdoc:meeting/", "").replace("-", "#")
# 입력: tdoc:meeting/RAN1_100b → RAN1_100b (변환 안 됨!)

# 정상 (01_load_decisions.py line 87):
"canonicalMeetingNum": r["madeAt"].replace("tdoc:meeting/", "").replace("_", "#")
# 입력: tdoc:meeting/RAN1_100  → RAN1#100 (정상)
```

**영향 범위**: Summary 3,370 + SessionNotes 662 = 4,032개 PRESENTED_AT 관계 전부 누락

**수정 내용**:

1. `scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/02_load_roles.py`: `replace("-", "#")` → `replace("_", "#")`. 현행 로더는 정규화 표기를 직접 조합하는 대신 생성기가 기록한 `Meeting.id`로 관계를 연결한다. 아래 코드 블록은 초기 수정 기록이다.
2. 당시 적재본에는 별도 패치를 적용했다. 현행 생성·적재 코드는 재적재 시 같은 관계를 만든다.

**패치 결과**:

| 항목 | Before | After |
|------|--------|-------|
| Summary PRESENTED_AT | 0 | 3,370 |
| SessionNotes PRESENTED_AT | 0 | 662 |
| 합계 | 0 | 4,032 |
| 미연결 Summary | 3,370 | 0 |
| 미연결 SessionNotes | 662 | 0 |

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-01-22 | 초기 적재 (스키마 충돌로 중복 발생) |
| 2026-01-22 | 스키마 충돌 해결 (decisionId → resolutionId) |
| 2026-01-22 | Meeting ID 형식 불일치 수정 (STARTS WITH 매칭) |
| 2026-01-22 | 관계 100% 연결 완료 |
| 2026-01-26 | canonicalMeetingNumber 속성 추가 (Spec §5.6, §7.3.1) |
| 2026-01-27 | Meeting ID 형식 변환 버그 수정 (underscore → hash) |
| 2026-01-29 | **contentWithEquations, sequence 속성 Neo4j 적재 (Spec §3.1, §8)** |
| 2026-01-29 | **Summary/SessionNotes 중복 노드 수정 (two-pass 방식)** |
| 2026-01-29 | **03_load_embedded.py 추가 (Figure/Table/Chart 적재)** |
| 2026-01-30 | **Company 고아 노드 정리 및 예방 조치** |
| 2026-01-31 | **WorkItem RELATED_TO 관계 복구 (78,101개, 고아 419→0)** |
| 2026-02-02 | **6개 OP 키 불일치 관계 일괄 복구 (+107,955개, Release/WG 고아 해소)** |
| 2026-02-02 | **PRESENTED_AT 관계 복구 (+4,032개, Meeting URI 변환 버그 수정)** |
