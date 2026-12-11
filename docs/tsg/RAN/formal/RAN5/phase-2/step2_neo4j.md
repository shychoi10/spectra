# Step-2: Neo4j Loading

## 개요

Step-1에서 생성한 JSON-LD 인스턴스(Conclusion 87, Table 0, Figure 0, Discussion 11,726)를 **Phase-1 RAN5 KG (Neo4j, bolt://localhost:7691)**에 확장 적재한다. 현행 RAN5 파서는 Resolution 계열 중 Conclusion만 생성한다. 현재 산출물은 Conclusion 87건, Agreement/WorkingAssumption 0건이다. 또한 RAN5 고유 자산으로 Tdoc 노드에 `discussionText` 속성을 추가한다.

아래 완료 상태와 수치는 기존 적재 실행의 기록이다. 재실행은 해당 JSON-LD와 Phase-1 KG의 대응을 확인한 뒤 수행한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | Conclusion 노드 생성 (87) | ✅ 완료 |
| 2-2 | Table 노드 생성 (0) | ✅ 완료 |
| 2-2b | Figure 노드 생성 (0) | ✅ 완료 |
| 2-3 | 관계 생성 (MADE_AT, RESOLUTION_BELONGS_TO, REFERENCES, ABOUT_TDOC, CONTAINED_IN) | ✅ 완료 |
| 2-4 | discussionText 속성 업데이트 (RAN5 고유) | ✅ 완료 |
| 2-5 | CQ 16개 Cypher 검증 | ✅ 16/16 PASS |

## 데이터 소스

| 파일 | 경로 | 인스턴스 수 |
|------|------|-------------|
| Conclusions | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/resolutions_conclusions.jsonld` | 87 |
| Tables | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/tables.jsonld` | 0 |
| Figures | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/figures.jsonld` | 0 |
| Discussions | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/discussions.jsonld` | 11,726 |

## Neo4j 스키마 확장

### 신규 노드 라벨

| 라벨 | 속성 | 수 |
|------|------|-----|
| `Resolution:Conclusion` | resolutionId, content, sequence, hasConsensus, hasFFS, hasTBD, sessionContext, note | 87 |
| `Table` | tableId, caption, tableNumber, filePath | 0 |
| `Figure` | figureId, caption, figureNumber, filePath, moreFilePaths | 0 |

`Figure.filePath`는 대표 파일의 저장소 루트 기준 상대경로다. 같은 그림의 추가 미디어 부품과
그리기 XML은 선택 속성 `moreFilePaths`의 문자열 목록으로 적재한다. Step-1의 JSON
`more_file_paths`가 JSON-LD의 `moreFilePaths`로 전달되며, 추가 파일이 없으면 Neo4j에는 빈
목록을 저장한다. 기존 `figureId`와 대표 `filePath`는 유지한다.

### 속성 업데이트 (RAN5 고유)

| 대상 | 속성 | 설명 | 적재 수 |
|------|------|------|-----|
| `Tdoc` | `discussionText` | Final Report에서 추출한 50자 초과 토의 텍스트 | 11,720 |

### 신규 관계

| 관계 | 시작 | 끝 | 수 |
|------|------|-----|-----|
| `MADE_AT` | Conclusion | Meeting | 87 |
| `RESOLUTION_BELONGS_TO` | Conclusion | AgendaItem | 87 |
| `REFERENCES` | Conclusion | Tdoc | 4 |
| `ABOUT_TDOC` | Conclusion | Tdoc | 87 |
| `CONTAINED_IN` | Table | Meeting | 0 |
| `HAS_FIGURE` | Conclusion | Figure | 0 |
| `CONTAINED_IN` | Figure | Meeting | 0 |

## RAN5 Phase-2에서 생성되는 요소

현행 RAN5 추출기는 Resolution 계열 중 **Conclusion만** 생성하며, Agreement·Working assumption 표지는 Conclusion 본문의 종료 경계로 사용한다. 현재 산출물의 Agreement/WorkingAssumption은 0건이다. 또한 Chairman Summary, Session Notes 섹션도 RAN5 Final Report 양식에 없어 생성되지 않는다. Figure 는 RAN1 · RAN2 · RAN4 와 같은 그림 규칙으로 뽑아 `Figure` 노드와 `HAS_FIGURE` 로 싣고(규칙은 `step1_parsing.md` 의 그림 주의), 차트 추출기가 없어 차트 단위도 Figure 로 남기므로 Chart 노드는 두지 않는다.

| 요소 | RAN5 실측 | 비고 |
|------|----------|------|
| Conclusion 노드 | **87** | Resolution 유일 타입 |
| Agreement 노드 | 0 | 현행 파서는 Conclusion만 Resolution으로 생성 |
| WorkingAssumption 노드 | 0 | 현행 파서는 Conclusion만 Resolution으로 생성 |
| Summary 노드 | 0 | Final Report에 Chairman Summary 섹션 없음 |
| SessionNotes 노드 | 0 | 세션별 Notes 분리 기록 없음 |
| Figure 노드 · `HAS_FIGURE` | **0** | 표지 뒤 그림 단위가 모두 부록에 있다 (Spec 부록 A [P2-V07]) |
| Chart 노드 | 없음 | 차트 단위는 Figure 로 남긴다 |
| Table 노드 | **0** | 부록 앞에 캡션 표 · 기술 표가 없다 (아래 참조) |
| Tdoc.discussionText 속성 | **11,720** | **RAN5 고유 자산**: 각 Tdoc의 토의 본문을 Tdoc 노드에 속성으로 저장 |

## discussionText 추출 로직 (RAN5 고유)

RAN5 Final Report는 각 Tdoc을 다룰 때 "Discussion: ..." 뒤에 토의 내용을 기록한다.
이 텍스트는 Conclusion으로 분류한 결론과 구분되는 토의 본문이다.
답변을 생성할 때 논의 맥락을 참고할 수 있도록 Tdoc 노드 속성으로 보존한다.

### 추출 알고리즘 (`scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/decision_extractor.py`의 `extract_discussions()` 메서드, L211~)

1. **Tdoc 헤더 탐지**: 문단 머리의 공용 `decision_marks.tdoc_number("5", "6")` 패턴으로 Tdoc 블록 시작을 찾고 `canonical_tdoc`으로 번호를 정규화한다. 하이픈 주변 공백·유니코드 하이픈과 경계 조건을 만족하는 하이픈 없는 번호도 받는다.
2. **블록 범위**: Heading 문단, 다음 Tdoc 헤더, 공용 `decision_marks.classify`가 읽은 결정 표지(Conclusion·Agreement·Working assumption) 또는 `decision_marks.template_head`가 읽은 `Decision:` 처리 결과 칸 앞에서 토의 수집을 끝낸다.
3. **라인 필터링**:
   - `Type: / Source: / For: ...` (메타데이터 라인) → 제외
   - `Discussion:` 마커 → 마커 이후 inline 텍스트부터 수집 시작
   - 그 외 텍스트 paragraph → 수집
4. **병합**: 수집된 paragraph들을 `\n`으로 join.
5. **길이 필터 (Spec §4.3)**: `len(discussion_text) > 50`이면 저장한다. 이는 토의 본문의 길이 조건이며, 내용의 의미나 품질은 원문과 함께 해석한다.
6. **중복 해소**: 같은 Tdoc이 report 내 여러 위치에 등장하면 **가장 긴 텍스트** 1건만 채택 (`best_by_tdoc` dict). 여러 회의에서 논의된 Tdoc 도 JSON-LD 를 만들 때 같은 규칙으로 1건만 남긴다(`01_parse_all.generate_jsonld`) — 둘을 다 실으면 적재의 `SET` 이 파일 차례로 뒤 것을 남긴다.

### 산출 수치 근거

| 단계 | 건수 | 비고 |
|------|------|------|
| 50자 초과 필터 통과 (회의별) | 11,729 | 회의 하나 안에서 TDoc 마다 가장 긴 글 1건 |
| 여러 회의의 같은 TDoc 을 1건으로 | 11,726 | `discussions.jsonld` @graph 원소 수 |
| Phase-1 Tdoc 노드와 tdocNumber 매칭 성공 | **11,720** | `SET t.discussionText` 실행 건수 |
| 매칭 실패 (Phase-1 Tdoc 미존재) | 6 | Phase-1 Tdoc_list에 없는 R5 번호 |

## Table 채택 기준 (캡션 또는 구조)

raw `w:tbl` 요소를 기준으로 DOCX를 스캔하면 RAN5 Final Report 1건당 수백 건의 표가 검출된다. 이들 대부분은 **레이아웃용 표** (Tdoc 목록, 페이지 머리말, 회의록 포맷팅용)로 Resolution과 무관하다.

`scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/table_extractor.py`는 부록 시작 전의 표 가운데 다음 둘 중 하나에 해당하는 표를 채택한다(설계 Spec §4.5 와 같다):

1. **캡션 기반**: 표 앞 3개 블록 안의 문단에서 공용 `caption` 모듈이 표 캡션(`Table ...`)을 읽어 내면 채택한다(`_detect_caption`)
2. **구조 기반**: 캡션이 없으면 `_is_technical_table` 의 조건을 모두 만족할 때 채택한다. 행 4개 이상, 열 2개 이상, 칸 5개 이상, 글이 비어 있지 않음, 숫자·수식 기호 포함, TDoc 번호(`R5-NNNNNN`) 수가 행 수의 절반 미만(`if len(tdoc_refs) >= row_count * 0.5: return False`), 일정표 키워드(요일 · AI 번호 · Chairman 등) 3회 미만

결과: 지금 Final Report 37개에서 채택되는 표는 **0건**이라 `Table` 노드 · `CONTAINED_IN` · `HAS_TABLE` 이 없다. 앞 결과의 52건은 부록의 참석자 · WI 목록 · 일정표였고, 지금은 부록 시작(`annex.block_annex_start`) 뒤의 표를 보지 않는다. RAN5#111 Final Report 의 첫 표는 회의록 자기 머리 칸(`Agenda Item:` · `Source:` · `Title:` · `Document for:`)이라 `_is_tdoc_header` 로 빠진다. 표가 채택되면 `CONTAINED_IN` 은 회의로, `HAS_TABLE`(Conclusion→Table) 은 Conclusion JSON-LD 의 `hasTable` 배열로 만든다. 이 배열은 결론 본문이 차지한 블록 범위 안에 놓인 같은 회의의 표다(`step1_parsing.md` 의 「주의」).

## 파이프라인

```
JSON-LD Instances (11,813 = 87 + 0 + 11,726)
        │
        ▼
┌────────────────────────────────────────┐
│ 1. Conclusion Node 생성 (87)           │  UNWIND batch (500)
│    - resolutionId, content, sequence,  │
│      hasConsensus, hasFFS, hasTBD,     │
│      sessionContext, note              │
│                                        │
│ 2. Table Node 생성 (0)                 │
│    - tableId, caption, tableNumber,    │
│      filePath                          │
│    Figure Node 생성 (0)                │
│    - figureId, caption, figureNumber,  │
│      filePath                          │
│                                        │
│ 3. 관계 생성                           │
│    - MADE_AT (87)                      │
│    - RESOLUTION_BELONGS_TO (87)        │
│    - REFERENCES (4)                    │
│    - ABOUT_TDOC (87)                   │
│    - CONTAINED_IN (0)                  │
│    - HAS_FIGURE (0)                    │
│                                        │
│ 4. discussionText 업데이트 (RAN5 고유) │
│    - Tdoc.discussionText 속성          │
│    - JSON-LD 11,726 → 매칭 11,720      │
└────────────────────────────────────────┘
        │
        ▼
  Phase-1 RAN5 KG 확장 완료
  (bolt://localhost:7691)
```

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py` | JSON-LD → Neo4j 로더 (단일 파일, 모든 Stage 수행) |

### 실행 방법

```bash
# Neo4j RAN5 컨테이너 실행 확인
docker ps | grep neo4j-tdoc-ran5

# 로더 실행
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py
```

## 핵심 Cypher 예시

### Conclusion 노드 배치 생성

```cypher
UNWIND $conclusions AS r
MERGE (res:Resolution:Conclusion {resolutionId: r.resolutionId})
SET res.content = r.content,
    res.sequence = r.sequence,
    res.hasConsensus = r.hasConsensus,
    res.hasFFS = COALESCE(r.hasFFS, false),
    res.hasTBD = COALESCE(r.hasTBD, false),
    res.sessionContext = r.sessionContext,
    res.note = r.note
```

### MADE_AT: canonicalMeetingNumber 매칭

```cypher
UNWIND $resolutions AS r
MATCH (res:Resolution {resolutionId: r.resolutionId})
MATCH (m:Meeting {canonicalMeetingNumber: r.normalizedCanonical})
MERGE (res)-[e:MADE_AT]->(m)
SET e._run = $run
```

- `madeAt`는 JSON-LD에 `tdoc:meeting/RAN5_81` 형식으로 저장. `replace("_", "#")`로 `RAN5#81` 형식으로 바꾸고 `_normalize_canonical_meeting` 으로 끝의 `-e`/`_e` 를 뗀 뒤 Phase-1 Meeting 노드의 `canonicalMeetingNumber` 와 매칭.
- 로더는 Meeting 노드를 만들지 않는다(`MATCH`). 맞는 Meeting 이 없으면 간선 없이 넘어간다. Table → Meeting `CONTAINED_IN` 도 같은 방식이다.

### discussionText 속성 SET

```cypher
MATCH (t:Tdoc {tdocNumber: $tdocNum})
SET t.discussionText = $text
```

- Phase-1 Tdoc 노드가 없으면 no-op (6건). Tdoc 생성은 Phase-1의 책임이므로 Phase-2에서는 속성만 확장.

### REFERENCES: Conclusion → Tdoc

```cypher
MATCH (res:Resolution {resolutionId: $resolutionId})
MATCH (t:Tdoc {tdocNumber: $tdocNum})
MERGE (res)-[e:REFERENCES]->(t)
SET e._run = $run
```

- 로더는 JSON-LD의 `references` 번호에서 `tdoc:`를 떼어 Phase-1 `tdocNumber`와 정확히 대조한다. 번호를 읽고 정규화하는 문법은 [Step-1 파서](step1_parsing.md)의 공용 규칙을 따른다. Phase-1에 없는 Tdoc은 관계 미생성(스킵).

### ABOUT_TDOC: Conclusion → 다루는 Tdoc

```cypher
MATCH (res:Resolution {resolutionId: $resolutionId})
MATCH (t:Tdoc {tdocNumber: $tdocNum})
MERGE (res)-[e:ABOUT_TDOC]->(t)
SET e._run = $run
```

- `$tdocNum` 은 Conclusion JSON-LD 의 `aboutTdoc` 에서 `tdoc:` 를 뗀 값이다(`create_about_tdoc_relationships`). 파서는 결론 표지 줄(`Conclusion:`)에서 앞쪽으로 가장 가까운, 공용 `TDOC_LINE_PATTERN`이 읽은 Tdoc 머리 줄의 번호를 `canonical_tdoc`으로 정규화해 `aboutTdoc` 으로 적는다. 앞쪽으로 가다 제목 꼴 문단이나 앞 Tdoc 의 `Decision:` 칸을 먼저 만나면 적지 않는다(`decision_extractor.py` 의 `_subject_tdoc`). Conclusion 하나에 많아야 하나다.
- Phase-1에 없는 Tdoc은 관계 미생성(스킵). 지금 JSON-LD 는 Conclusion 87개 모두에 `aboutTdoc` 을 적고, 87건 모두 Phase-1 Tdoc 과 이어진다(적재 로그 `[ABOUT_TDOC] 선언 87건 → 부착 87행`).
- 합성 예시: 결론이 `R5-EXAMPLE-A` 항목 안에 있고 본문에서 `R5-EXAMPLE-B`를 참조한다면, `ABOUT_TDOC`은 A를, `REFERENCES`는 B를 가리킵니다. 원문을 복사하지 않고 두 관계의 차이를 보여주는 예시입니다.
- `REFERENCES` 와 따로 둔다. 결론 본문에는 Tdoc 번호가 거의 없어 `REFERENCES` 는 4건뿐이고, 그 가운데 2건은 같은 결론의 `ABOUT_TDOC` 과 같은 Tdoc 을 가리킨다.

## cleanup_stale_nodes 함수

재실행(idempotent) 보장을 위해 각 라벨별로 JSON-LD에 없는 기존 노드를 DETACH DELETE 한다.

```python
def cleanup_stale_nodes(session, label, id_field, jsonld_ids):
    # Neo4j의 현재 노드 ID 전량 조회
    result = session.run(f"MATCH (n:{label}) RETURN n.{id_field} AS nid")
    neo4j_ids = {r["nid"] for r in result}
    stale = neo4j_ids - jsonld_ids
    if stale:
        session.run(
            f"MATCH (n:{label}) WHERE n.{id_field} IN $ids DETACH DELETE n",
            ids=list(stale),
        )
```

- 호출 시점: Conclusion/Table/Figure 각각 적재 직전.
- 효과: 파서 업데이트로 인스턴스 ID가 변경되어도 stale 노드가 쌓이지 않음.
- Tdoc 노드는 지우지 않는다 — Phase-1 의 노드이기 때문. 대신 `remove_stale_discussion_text` 가 이번 JSON-LD 에 없는 TDoc 의 `discussionText` 속성만 지운다.

> 주의: `update_discussion_text` 는 JSON-LD 에 있는 TDoc 의 값을 `SET` 으로 덮어쓰기만 한다. 정리 루틴이 없으면 파서가 더는 논의 글로 읽지 않는 TDoc 에 앞 파싱의 글이 그대로 남는다. 앞 파싱은 `Decision:` 줄까지 논의 글에 넣어, 논의 칸이 비어 있는 TDoc 도 처분 문장 하나로 50자를 넘겨 실렸다. 이 정리로 34,227건이 지워지고 11,720건이 남았다. `discussionText` 를 쓰는 것은 이 적재기뿐이라 JSON-LD 가 전체 선언이다. 일부 회의만 싣는 호출을 새로 만들면 이 전제가 깨진다.

<a id="옛-간선-회수"></a>
### 옛 간선 제거

재실행 시 JSON-LD 가 더 이상 선언하지 않는 **간선**도 제거한다(`reclaim_stale_edges` 함수).
노드 정리는 입력에서 사라진 식별자만 확인한다. 결정 식별자(`CON-112-7.2-001`)는 의제와 순번으로 생성하므로, 파서가 결정을 하나 더 읽거나 덜 읽으면 같은 신원이 다른 결정을 가리키게 되고 노드는 새 내용으로 덮이지만 옛 결정의 `REFERENCES` 등은 `MERGE` 가 지우지 않아 곁에 남는다.

- 이 적재기가 쓰는 관계는 `MERGE` 할 때마다 이번 실행의 표식(`_run`)을 받는다.
- 관계 생성이 끝나면 `OWNED_EDGES`에 지정한 출발 라벨·관계 유형의 간선 중 `_run`이 이번 실행 ID와 다른 간선을 제거한다. 제거 단계는 관계 생성 조건을 다시 계산하지 않고 실행 ID를 비교한다.
- 제거는 backfill AgendaItem 고아 정리보다 먼저 돈다 — 옛 간선이 빠진 뒤에야 고아가 된 AgendaItem 이 보인다.
- 로더는 인자 없이 JSON-LD 전체를 적재하므로 한 번의 실행이 선언 전체다. 일부만 싣는 호출을 새로 만들면 이 전제가 깨진다.
- 제거 대상: Resolution → `MADE_AT` · `RESOLUTION_BELONGS_TO` · `REFERENCES` · `ABOUT_TDOC` · `HAS_TABLE` · `HAS_FIGURE`, Table → `CONTAINED_IN`, Figure → `CONTAINED_IN`(`OWNED_EDGES`). 지금 결과를 다시 적재했을 때 제거한 간선은 여섯 가지 모두 0건이다.

## Phase-1 연동 포인트

### canonicalMeetingNumber

- `canonicalMeetingNumber = "RAN5#81"` 형식으로 통일. e-meeting은 `-e` 접미사를 제거한 뒤 정규화.
- Meeting 노드는 Phase-1 이 만든다. Phase-2 로더는 `MATCH` 로 찾기만 하고, 없으면 간선을 만들지 않는다.

### Tdoc 매칭 키

- RAN5 Phase-1 생성기 `jsonld/03_tdoc_instances.py`는 `tdoc:tdocNumber`를 단일 문자열로 생성하고, `neo4j/01_load_kg.py`는 그 값을 `t.tdocNumber`에 저장한다. Phase-2 로더는 같은 번호를 `{tdocNumber: $tdocNum}`으로 정확히 대조한다.
- 재실행 시 매칭 건수는 해당 Phase-1 적재 범위와 JSON-LD의 번호를 함께 확인한다.

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-1: Report Parsing](step1_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-13 | Neo4j 로더 최초 실행 완료 |
| 2026-04-13 | 83 Conclusions + 49 Tables + 43,626 discussionText 적재 |
| 2026-04-13 | 관계 생성: MADE_AT 83, RESOLUTION_BELONGS_TO 83, REFERENCES 343, CONTAINED_IN 49 |
