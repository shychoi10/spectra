#!/usr/bin/env python3
"""
RAN2 Phase-1 Step 2: Neo4j 적재 (직접 Cypher)

RAN1 로더를 참고한 RAN2 독립 스크립트.
APOC apoc.load.json()으로 JSON-LD를 파싱하고 직접 Cypher로 노드/관계 생성.

Spec: docs/tsg/RAN/formal/RAN2/phase-1/step2_database.md
Ontology: Tdoc 및 참조 클래스의 노드·관계와 Company 신원 계약.
Cycle: Phase-1 JSON-LD 검증 후 실행한다.
배경: 회사 식별자를 쓰기 전에 검사하고 삭제 계획의 감사 기록을 먼저 게시한다.
사용: .venv/bin/python -B scripts/tsg/RAN/formal/RAN2/phase-1/neo4j/01_load_kg.py
LLM: 서비스 실행과 코드의 합성 입력 검사를 구분한다.

RAN1 대비 변경점:
- 경로: RAN1 → RAN2
- Bolt 포트: 7687 → 7688
- Phase-10 지표(##METRICS##)를 출력하지 않는다. 적재 전후 스냅샷은 RAN1 에만 있다.
"""

import json
import re
import time
from datetime import datetime
from pathlib import Path

from neo4j import GraphDatabase

import sys
# 자격증명은 공통 credentials 모듈로 읽어 루트 `.env`와 환경변수의 우선순위를 따른다.
_SCRIPTS_COMMON = Path(__file__).resolve().parents[7] / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402

# RAN2 Neo4j 접속 정보
URI = axis.bolt_uri("RAN2")
AUTH = credentials.neo4j_auth()

# JSON-LD 경로 (Docker 볼륨 마운트 기준)
JSONLD_BASE = "file:///import/output/instances/phase-1/RAN2"


def run_query(driver, query, description="", show_result=False, params=None):
    """Execute a Cypher query and return results with timing."""
    start = time.time()
    with driver.session() as session:
        result = session.run(query, params or {})
        records = list(result)
        elapsed = time.time() - start

    if "apoc.periodic.iterate" in query.lower():
        if not records:
            raise RuntimeError(f"{description}: APOC batch result is missing")
        for record in records:
            data = record.data()
            if "failedBatches" not in data or "errorMessages" not in data:
                raise RuntimeError(f"{description}: APOC failure counters are missing")
            if data["failedBatches"] or data["errorMessages"]:
                raise RuntimeError(f"{description}: APOC batch failed: {data}")

    if show_result and records:
        print(f"    Result: {records[0].data()}")
    print(f"  {description}: {elapsed:.2f}s")
    return records, elapsed


def reference_sites(source: str):
    """참조 적재 코드에서 (Tdoc 속성, 대상 라벨, 관계 유형) 목록을 추출한다.

    별도 목록과 실제 적재 코드가 어긋나지 않도록 이 파일의 질의 블록을 읽는다.
    참조 적재 블록에서 세 항목을 추출하지 못하면 RuntimeError를 발생시킨다.
    """
    sites, unparsed = [], []
    for block in re.findall(r"apoc\.periodic\.iterate\((.*?)\{batchSize", source, re.S):
        if "MERGE (t)-[:" not in block:
            continue  # 노드 생성·기존 관계 정리 블록은 새 참조를 연결하지 않는다.
        prop = re.search(r"t\._(\w+) IS NOT NULL", block)
        target = re.search(r"MATCH \(\w+:(\w+)\s*\{\s*id:", block)
        rel = re.search(r"MERGE \(t\)-\[:(\w+)\]->", block)
        if prop and target and rel:
            sites.append((prop.group(1), target.group(1), rel.group(1)))
        else:
            unparsed.append(rel.group(1) if rel else block.strip()[:60])
    if unparsed:
        raise RuntimeError(f"참조 적재 블록을 읽지 못했다 — 회계에서 빠진다: {unparsed}")
    return sites


def report_reference_misses(driver, source_path):
    """선언된 참조와 일치하는 대상 노드 수를 비교하고, 누락 참조를 표본과 함께 경고한다.

    `apoc.periodic.iterate` 의 `total` 은 바깥 질의가 돌려준 Tdoc 수이므로 안쪽
    `MATCH` 가 빗나간 횟수를 담지 않는다. 여기서 선언(Tdoc 속성에 적힌 참조)과
    해소(그 id 를 가진 노드의 존재)를 따로 세어 차이를 드러낸다.
    """
    sites = reference_sites(Path(source_path).read_text(encoding="utf-8"))
    if not sites:
        raise RuntimeError("참조 적재 블록을 하나도 찾지 못했다 — 회계가 헛돈다")

    print(f"\n[Step 4 회계] 참조 해소 — 자리 {len(sites)}곳")
    total_missing = 0
    with driver.session() as session:
        for prop, label, rel in sites:
            record = session.run(f"""
                MATCH (t:Tdoc) WHERE t._{prop} IS NOT NULL
                WITH CASE WHEN t._{prop} IS :: LIST<ANY>
                          THEN t._{prop} ELSE [t._{prop}] END AS refs
                UNWIND refs AS ref
                OPTIONAL MATCH (x:{label} {{id: ref}})
                WITH ref, x
                RETURN count(ref) AS declared, count(x) AS matched,
                       [v IN collect(DISTINCT CASE WHEN x IS NULL THEN ref END)
                          WHERE v IS NOT NULL] AS missing
            """).single()
            declared, matched, missing = record["declared"], record["matched"], record["missing"]
            if missing:
                total_missing += declared - matched
                print(f"  [WARN] {rel}: 선언 {declared} · 짝 {matched} · "
                      f"짝 없는 참조 {declared - matched}건({len(missing)}종). 샘플 5종:")
                for ref in sorted(missing)[:5]:
                    print(f"    - _{prop}={ref} → {label} 없음")
            else:
                print(f"  {rel}: 선언 {declared} · 짝 {matched}")
    print(f"  짝 없는 참조 합계 {total_missing}건")
    return total_missing


# 관계 0 Contact 정리(Step 4.18)의 대상. 세 조건이 모두 이 적재기의 소유를 가리킨다.
# 1. 라벨이 Contact 하나뿐이다. Contact 를 만드는 것은 이 적재기의 2.7 MERGE 하나이고, 다른 Phase 는
#    Contact 를 MATCH 로만 찾는다(이메일 적재기의 ANCHORS 도 기존 Contact 를 MATCH 한다). 다른 라벨이
#    더 붙은 노드는 다른 생성 코드가 손댄 것이라 대상에서 뺀다.
# 2. id 가 Phase-1 생성기(`02_reference_classes.py` 의 `generate_contacts`)가 붙이는 `tdoc:contact/`
#    이름공간에 있다.
# 3. 어느 방향 · 어느 유형의 관계도 없다. 다른 Phase 가 이 Contact 에 건 간선(ANCHORS 등)이 하나라도
#    있으면 대상이 아니다.
# 지우는 질의는 DETACH 없이 `DELETE c` 만 쓴다. 관계가 남은 노드를 지우려 하면 Neo4j 가 트랜잭션을
# 거부하므로, 술어가 틀려도 간선이 달린 노드는 지워지지 않는다.
ORPHAN_CONTACT_WHERE = ("labels(c) = ['Contact'] AND c.id STARTS WITH 'tdoc:contact/' "
                        "AND NOT EXISTS { (c)--() }")


def remove_orphan_contacts(driver, dry_run=False):
    """관계가 하나도 없는 Contact 를 지운다. `dry_run` 이면 READ 세션으로 대상만 센다.

    이 적재기는 MERGE 로만 더하므로 Tdoc 의 `hasContact` 가 바뀌어 4.17 이 옛 HAS_CONTACT 간선을 거두면
    그 Contact 는 간선 없이 남는다. 생성기가 Tdoc 으로 내지 않는 행의 Contact 를 contacts.jsonld 에 싣는
    경우도 같은 모양으로 남는다. 어느 쪽이든 질의에서 그 사람을 거쳐 닿는 문서가 없다.
    """
    with driver.session(default_access_mode="READ") as session:
        record = session.run(f"""
            MATCH (c:Contact) WHERE {ORPHAN_CONTACT_WHERE}
            RETURN count(c) AS n, collect(c.id)[..5] AS sample
        """).single()
    print(f"  관계 0 Contact 대상: {record['n']}건 (표본 {record['sample']})")
    if dry_run or record["n"] == 0:
        return record["n"]
    _, elapsed = run_query(driver, f"""
        MATCH (c:Contact) WHERE {ORPHAN_CONTACT_WHERE}
        DELETE c
        RETURN count(*) AS deleted
    """, "orphan Contact nodes removed", True)
    return record["n"]


# 원본 목록의 셀이 정본인 역관계 — Step 4.16 이 상대의 선언을 뒤집어 이 관계형의 간선을 만들 때, 도착 Tdoc 자신이
# 이 관계형의 원본 자료의 선언을 갖고 있으면 뒤집지 않는다. 4.17 도 같은 규칙으로 되찾는다.
# isRevisionOf 는 TBox 에서 Functional(0..1)이다. 원본 목록의 두 셀(A 의 `Revised to` = B, B 의 `Is revision of` = C)이
# 서로 다른 짝을 가리킬 때 A 의 revisedTo 를 뒤집으면 B 에서 IS_REVISION_OF 가 두 개(C · A) 나가고, 추론기는
# C 와 A 를 같은 개체로 묶는다. B 의 `Is revision of` 칸은 B 행 자신의 기록이므로 그 값을 따른다.
# 값은 그 관계형의 출발 노드 선언 속성이다.
SOURCE_FIRST_INVERSE = {"IS_REVISION_OF": "_isRevisionOf"}


# 이번 적재의 Company 정본은 companies.jsonld 다(2.5 가 읽는 파일).
COMPANIES_JSONLD = f"{JSONLD_BASE}/companies.jsonld"

# 도착을 이번 companies.jsonld 의 Company 로 한정하는 관계형. 2.5 는 MERGE 만 하므로 예전 적재가 만든 Company 는
# 파일에서 빠져도 노드로 남는다. 4.5 가 그런 노드를 id 로 MATCH 하면, 파일에 없어 노드도 없는 저빈도 회사는 간선을
# 얻지 못하는데 옛 노드가 남은 저빈도 회사만 SUBMITTED_BY 를 얻는다. 그래서 4.5 는 이 목록 안의 id 로만 잇고,
# 4.17 은 목록 밖 도착의 간선을 선언이 있어도 거둔다.
CURRENT_TARGET_ONLY = {"SUBMITTED_BY"}

# 고아 Company 정리(`--prune-orphan-companies`)가 지워도 되는 관계형. 이 적재기가 Company 에 거는 관계는 4.5 의
# SUBMITTED_BY(Tdoc → Company) 하나다. 다른 관계(다른 Phase 의 MODERATED_BY 등)가 하나라도 달린 노드는 보류한다.
PRUNABLE_COMPANY_RELS = {"SUBMITTED_BY"}
ORPHAN_COMPANY_LOG = axis.tree_path("logs", wg="RAN2", phase=1) / "orphan_company_prune.json"


def current_company_ids(driver):
    """2.5 가 읽는 companies.jsonld 의 @id 목록. 같은 파일을 READ 세션으로 읽는다."""
    with driver.session(default_access_mode="READ") as session:
        record = session.run(f"""
            CALL apoc.load.json("{COMPANIES_JSONLD}") YIELD value
            UNWIND value['@graph'] AS item
            RETURN collect(DISTINCT item['@id']) AS ids, count(item) AS n
        """).single()
    ids = [i for i in record["ids"] if i is not None]
    if (not ids or len(ids) != record["n"]
            or any(not isinstance(item, str) or not item.strip() for item in ids)):
        raise RuntimeError(f"companies.jsonld 의 @id 가 비었거나 겹치거나 빠졌다: 항목 {record['n']} · 고유 id {len(ids)}")
    return ids


def prune_orphan_companies(driver, apply=False):
    """companies.jsonld 에 없는 Company 를 찾아 SUBMITTED_BY 만 달린 것을 지운다. `apply` 가 아니면 READ 로 세기만 한다.

    지울 수 있는 노드: 라벨이 Company 하나뿐이고, 모든 관계가 Tdoc 에서 들어오는 `PRUNABLE_COMPANY_RELS` 다.
    그 밖의 노드는 보류하고 이유를 남긴다. 지우기 전에 노드 속성과 관계 전부(양 끝 · 관계 속성 · 출발 Tdoc 의
    `_submittedBy` 에 이 id 가 있는지)를 `ORPHAN_COMPANY_LOG` 에 덧적고, 기록이 실패하면 지우지 않는다.
    끝나면(dry-run 이면 예상값으로) Company 수가 companies.jsonld 항목 수와 같은지 본다.
    """
    ids = current_company_ids(driver)
    with driver.session(default_access_mode="READ") as session:
        rows = session.run("""
            MATCH (c:Company) WHERE c.id IS NULL OR NOT c.id IN $ids
            OPTIONAL MATCH (c)-[r]-(o)
            WITH c, collect(CASE WHEN r IS NULL THEN NULL ELSE {
                type: type(r),
                direction: CASE WHEN startNode(r) = c THEN 'out' ELSE 'in' END,
                other_id: o.id, other_labels: labels(o), properties: properties(r),
                other_declares: CASE WHEN o._submittedBy IS NULL THEN false
                    WHEN o._submittedBy IS :: LIST<ANY> THEN c.id IN o._submittedBy
                    ELSE c.id = o._submittedBy END
            } END) AS rels
            RETURN c.id AS id, labels(c) AS labels, properties(c) AS properties, rels
            ORDER BY id
        """, ids=ids).data()
        nodes_before = session.run("MATCH (c:Company) RETURN count(c) AS n").single()["n"]

    prunable, held = [], []
    for row in rows:
        reasons = []
        if row["labels"] != ["Company"]:
            reasons.append(f"라벨 {row['labels']}")
        for rel in row["rels"]:
            if not (rel["type"] in PRUNABLE_COMPANY_RELS and rel["direction"] == "in"
                    and "Tdoc" in rel["other_labels"]):
                reasons.append(f"관계 {rel['direction']} {rel['type']} {rel['other_labels']}")
        (held if reasons else prunable).append({**row, "hold_reasons": reasons} if reasons else row)

    edges = sum(len(r["rels"]) for r in prunable)
    expected = nodes_before - len(prunable)
    plan = {
        "wg": "RAN2", "mode": "apply" if apply else "dry-run",
        "companies_jsonld_items": len(ids), "company_nodes_before": nodes_before,
        "orphans": len(rows), "prunable": prunable, "held": held,
        "prunable_submitted_by_edges": edges,
        "prunable_edges_declared_by_source_tdoc": sum(1 for r in prunable for e in r["rels"] if e["other_declares"]),
        "company_nodes_expected_after": expected,
    }
    print(f"  고아 Company {len(rows)}개: 정리 가능 {len(prunable)}(SUBMITTED_BY {edges}) · 보류 {len(held)}")
    for row in held:
        print(f"    보류 {row['id']}: {'; '.join(sorted(set(row['hold_reasons'])))}")
    if not apply:
        print(f"  [dry-run] Company {nodes_before} → 예상 {expected}, companies.jsonld {len(ids)}"
              f" — {'같다' if expected == len(ids) else '다르다'}")
        print("##PRUNE_PLAN##" + json.dumps(plan, ensure_ascii=False, default=str))
        return plan

    # 지우기 전에 기록한다. 기록 쓰기가 실패하면 예외로 멈추고 아무것도 지우지 않는다.
    plan["recorded_at"] = datetime.now().astimezone().isoformat()
    ORPHAN_COMPANY_LOG.parent.mkdir(parents=True, exist_ok=True)
    if ORPHAN_COMPANY_LOG.is_symlink():
        raise ValueError(f"Company 감사 기록의 심볼릭 링크를 보존합니다: {ORPHAN_COMPANY_LOG}")
    history = json.loads(ORPHAN_COMPANY_LOG.read_text(encoding="utf-8")) if ORPHAN_COMPANY_LOG.exists() else []
    history.append(plan)
    write_text_atomic(ORPHAN_COMPANY_LOG, json.dumps(history, ensure_ascii=False, indent=1, default=str))

    deleted = 0
    for row in prunable:
        # 판정과 삭제 사이에 다른 관계가 붙었으면 지우지 않도록 같은 조건을 트랜잭션 안에서 다시 건다.
        with driver.session() as session:
            deleted += session.execute_write(lambda tx, cid=row["id"]: tx.run("""
                MATCH (c:Company {id: $cid})
                WHERE labels(c) = ['Company'] AND NOT c.id IN $ids
                  AND NOT EXISTS { MATCH (c)-[r]-(o)
                                   WHERE NOT (type(r) IN $rels AND startNode(r) = o AND o:Tdoc) }
                DETACH DELETE c
                RETURN count(*) AS n
            """, cid=cid, ids=ids, rels=sorted(PRUNABLE_COMPANY_RELS)).single()["n"])
    with driver.session(default_access_mode="READ") as session:
        nodes_after = session.run("MATCH (c:Company) RETURN count(c) AS n").single()["n"]
    print(f"  고아 Company 지움 {deleted}/{len(prunable)} · Company {nodes_before} → {nodes_after},"
          f" companies.jsonld {len(ids)}")
    plan.update({"deleted": deleted, "company_nodes_after": nodes_after})
    return plan


def main():
    print("=" * 60)
    print("RAN2 Phase-1 Step 2: Neo4j 적재")
    print("=" * 60)

    _revision_root = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
    sys.path.insert(0, str(_revision_root / 'scripts/tsg/RAN/formal/common'))
    from tdoc_revision_evidence import preflight_revision_document, load_evidence
    revision_document = preflight_revision_document(_revision_root, 'RAN2')
    driver = GraphDatabase.driver(URI, auth=AUTH)
    total_start = time.time()

    try:
        # 빈 회사 카탈로그는 DB를 변경하기 전에 확인한다. 소량 구축은
        # 정규화 단계의 --min-company-tdocs 1로 해당 범위의 회사를 포함한다.
        company_ids = current_company_ids(driver)

        # Step 1: Create indexes
        print("\n[Step 1] Creating indexes...")
        indexes = [
            ("CREATE INDEX idx_meeting_id IF NOT EXISTS FOR (m:Meeting) ON (m.id)", "Meeting index"),
            ("CREATE INDEX idx_release_id IF NOT EXISTS FOR (r:Release) ON (r.id)", "Release index"),
            ("CREATE INDEX idx_company_id IF NOT EXISTS FOR (c:Company) ON (c.id)", "Company index"),
            ("CREATE INDEX idx_contact_id IF NOT EXISTS FOR (c:Contact) ON (c.id)", "Contact index"),
            ("CREATE INDEX idx_workitem_id IF NOT EXISTS FOR (w:WorkItem) ON (w.id)", "WorkItem index"),
            ("CREATE INDEX idx_agenda_id IF NOT EXISTS FOR (a:AgendaItem) ON (a.id)", "AgendaItem index"),
            # 구조 결함 수정: AgendaItem 복합키 (agendaNumber + meetingNumber)
            ("CREATE INDEX idx_agenda_composite IF NOT EXISTS FOR (a:AgendaItem) ON (a.agendaNumber, a.meetingNumber)", "AgendaItem composite index"),
            ("CREATE INDEX idx_spec_id IF NOT EXISTS FOR (s:Spec) ON (s.id)", "Spec index"),
            ("CREATE INDEX idx_wg_id IF NOT EXISTS FOR (w:WorkingGroup) ON (w.id)", "WorkingGroup index"),
            ("CREATE INDEX idx_tdoc_id IF NOT EXISTS FOR (t:Tdoc) ON (t.id)", "Tdoc index"),
            ("CREATE INDEX idx_tdoc_number IF NOT EXISTS FOR (t:Tdoc) ON (t.tdocNumber)", "Tdoc number index"),
        ]
        for query, desc in indexes:
            run_query(driver, query, desc)

        # Step 2: Load Reference Classes
        print("\n[Step 2] Loading Reference Classes...")

        # 2.1 Meetings
        run_query(driver, f"""
            CALL apoc.load.json("{JSONLD_BASE}/meetings.jsonld") YIELD value
            UNWIND value['@graph'] AS item
            MERGE (m:Meeting {{id: item['@id']}})
            SET m.meetingNumber = item['tdoc:meetingNumber'],
                m.canonicalMeetingNumber = item['tdoc:canonicalMeetingNumber'],
                m.meetingNumberInt = item['tdoc:meetingNumberInt'],
                m.workingGroup = item['tdoc:workingGroup']
            RETURN count(m) AS count
        """, "Meetings loaded", True)

        # 2.2 Releases
        run_query(driver, f"""
            CALL apoc.load.json("{JSONLD_BASE}/releases.jsonld") YIELD value
            UNWIND value['@graph'] AS item
            MERGE (r:Release {{id: item['@id']}})
            SET r.releaseName = item['tdoc:releaseName']
            RETURN count(r) AS count
        """, "Releases loaded", True)

        # 2.3 Specs
        run_query(driver, f"""
            CALL apoc.load.json("{JSONLD_BASE}/specs.jsonld") YIELD value
            UNWIND value['@graph'] AS item
            MERGE (s:Spec {{id: item['@id']}})
            SET s.specNumber = item['tdoc:specNumber'],
                s.specVersion = item['tdoc:specVersion'],
                s.specTitle = item['tdoc:specTitle']
            RETURN count(s) AS count
        """, "Specs loaded", True)

        # 2.4 Working Groups
        run_query(driver, f"""
            CALL apoc.load.json("{JSONLD_BASE}/working_groups.jsonld") YIELD value
            UNWIND value['@graph'] AS item
            MERGE (w:WorkingGroup {{id: item['@id']}})
            SET w.wgName = item['tdoc:wgName']
            RETURN count(w) AS count
        """, "Working Groups loaded", True)

        # 2.5 Companies
        run_query(driver, f"""
            CALL apoc.load.json("{COMPANIES_JSONLD}") YIELD value
            UNWIND value['@graph'] AS item
            MERGE (c:Company {{id: item['@id']}})
            SET c.companyName = item['tdoc:companyName'],
                c.aliases = item['tdoc:aliases']
            RETURN count(c) AS count
        """, "Companies loaded", True)

        # 2.6 Work Items
        run_query(driver, f"""
            CALL apoc.load.json("{JSONLD_BASE}/work_items.jsonld") YIELD value
            UNWIND value['@graph'] AS item
            MERGE (w:WorkItem {{id: item['@id']}})
            SET w.workItemCode = item['tdoc:workItemCode']
            RETURN count(w) AS count
        """, "Work Items loaded", True)

        # 2.7 Contacts
        run_query(driver, f"""
            CALL apoc.load.json("{JSONLD_BASE}/contacts.jsonld") YIELD value
            UNWIND value['@graph'] AS item
            MERGE (c:Contact {{id: item['@id']}})
            SET c.contactName = item['tdoc:contactName'],
                c.contactId = item['tdoc:contactId']
            RETURN count(c) AS count
        """, "Contacts loaded", True)

        # 2.8 Agenda Items
        # Phase-2는 (agendaNumber, meetingNumber) 복합키로 AgendaItem을 생성하고, 여기서는 `id`로 식별한다.
        # 같은 의제가 별도 노드로 생성되면 결정 간선이 분리될 수 있다.
        # 복합키가 같은 id 없는 노드가 정확히 하나이고 대상 id의 노드가 없으면, 기존 노드에 id를 설정해 재사용한다.
        # 여러 후보 또는 이미 분리된 경우는 ambiguous/already_split 건수로 기록한다.
        run_query(driver, f"""
            CALL apoc.load.json("{JSONLD_BASE}/agenda_items.jsonld") YIELD value
            UNWIND value['@graph'] AS item
            WITH item['@id'] AS id,
                 item['tdoc:agendaNumber'] AS agendaNumber,
                 item['tdoc:meetingNumber'] AS meetingNumber
            OPTIONAL MATCH (taken:AgendaItem {{id: id}})
            OPTIONAL MATCH (orphan:AgendaItem {{agendaNumber: agendaNumber,
                                               meetingNumber: meetingNumber}})
            WHERE orphan.id IS NULL
            WITH id, taken, collect(DISTINCT orphan) AS orphans
            WITH id, taken, orphans,
                 CASE WHEN taken IS NULL AND size(orphans) = 1 THEN 1 ELSE 0 END AS adopt
            FOREACH (o IN CASE WHEN adopt = 1 THEN orphans ELSE [] END |
                SET o.id = id
            )
            RETURN sum(adopt) AS adopted,
                   sum(CASE WHEN taken IS NULL AND size(orphans) > 1 THEN 1 ELSE 0 END)
                     AS ambiguous,
                   sum(CASE WHEN taken IS NOT NULL AND size(orphans) > 0 THEN 1 ELSE 0 END)
                     AS already_split
        """, "Agenda Items: id 없는 기존 노드에 id 추가", True)

        # 구조 결함 수정: meetingNumber SET 추가 (Phase-2 복합키 조인용).
        run_query(driver, f"""
            CALL apoc.load.json("{JSONLD_BASE}/agenda_items.jsonld") YIELD value
            UNWIND value['@graph'] AS item
            MERGE (a:AgendaItem {{id: item['@id']}})
            SET a.agendaNumber = item['tdoc:agendaNumber'],
                a.meetingNumber = item['tdoc:meetingNumber'],
                a.agendaDescription = item['tdoc:agendaDescription']
            RETURN count(a) AS count
        """, "Agenda Items loaded", True)

        # Step 3: Load Tdocs
        print("\n[Step 3] Loading Tdocs (batch processing)...")

        run_query(driver, f"""
            CALL apoc.periodic.iterate(
                "CALL apoc.load.json('{JSONLD_BASE}/tdocs.jsonld') YIELD value
                 UNWIND value['@graph'] AS item RETURN item",
                "WITH item
                 MERGE (t:Tdoc {{id: item['@id']}})
                 SET t.tdocNumber = item['tdoc:tdocNumber'],
                     t.title = item['tdoc:title'],
                     t.type = item['tdoc:type'],
                     t.status = item['tdoc:status'],
                     t.`for` = item['tdoc:for'],
                     t.abstract = item['tdoc:abstract'],
                     t.reservationDate = item['tdoc:reservationDate'],
                     t.uploadedDate = item['tdoc:uploadedDate'],
                     t.secretaryRemarks = item['tdoc:secretaryRemarks'],
                     t.crNumber = item['tdoc:crNumber'],
                     t.crCategory = item['tdoc:crCategory'],
                     t.crRevision = item['tdoc:crRevision'],
                     t.clausesAffected = item['tdoc:clausesAffected'],
                     t.tsgCRPack = item['tdoc:tsgCRPack'],
                     t.affectsUICC = item['tdoc:affectsUICC'],
                     t.affectsME = item['tdoc:affectsME'],
                     t.affectsRAN = item['tdoc:affectsRAN'],
                     t.affectsCN = item['tdoc:affectsCN'],
                     t.direction = item['tdoc:direction'],
                     t._p1ReferenceSource = true,
                     t._submittedBy = item['submittedBy'],
                     t._hasContact = item['hasContact'],
                     t._belongsTo = item['belongsTo'],
                     t._presentedAt = item['presentedAt'],
                     t._targetRelease = coalesce(item['targetRelease'], item['tdoc:targetRelease']),
                     t._relatedTo = coalesce(item['relatedTo'], item['tdoc:relatedTo']),
                     t._modifies = item['modifies'],
                     t._isRevisionOf = coalesce(item['isRevisionOf'], item['tdoc:isRevisionOf']),
                     t._revisedTo = coalesce(item['revisedTo'], item['tdoc:revisedTo']),
                     t._replyTo = item['replyTo'],
                     t._replyIn = coalesce(item['replyIn'], item['tdoc:replyIn']),
                     t._sentTo = item['sentTo'],
                     t._ccTo = coalesce(item['ccTo'], item['tdoc:ccTo']),
                     t._originalLS = coalesce(item['originalLS'], item['tdoc:originalLS']),
                     t._originatedFrom = item['originatedFrom']
                 WITH item, t
                 CALL apoc.do.case([
                     item['@type'] = 'tdoc:CR', 'REMOVE t:LS SET t:CR',
                     item['@type'] = 'tdoc:LS', 'REMOVE t:CR SET t:LS'
                 ], 'REMOVE t:CR, t:LS', {{t: t}})
                 YIELD value RETURN count(*)",
                {{batchSize: 5000, parallel: false}}
            ) YIELD batches, total, failedBatches, errorMessages
            RETURN batches, total, failedBatches, errorMessages
        """, "Tdoc nodes created", True)

        # Step 4: Create relationships
        print("\n[Step 4] Creating relationships...")

        # 4.1 presentedAt (Tdoc -> Meeting, single)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._presentedAt IS NOT NULL RETURN t",
                "WITH t
                 MATCH (m:Meeting {id: t._presentedAt})
                 MERGE (t)-[:PRESENTED_AT]->(m)",
                {batchSize: 5000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "presentedAt relationships", True)

        # 4.1b Reclaim PRESENTED_AT edges that contradict the declaration
        #
        # 이 적재기는 MERGE 로만 이루어져 있어 더하기만 한다. 어떤 TDoc 의 회의 귀속이
        # 바뀌면(승격된 목록이 고쳐지거나, 한 칸에 접혀 있던 두 회의가 갈라지거나) 새
        # 간선은 더해지고 옛 간선은 남는다 — 재적재가 고침이 아니라 겹침이 된다. 노드
        # 수도 간선 수도 줄지 않으므로 **세는 검사는 아무것도 보지 못한다.**
        #
        # 지우는 범위는 이 적재기가 스스로 선언한 것에만 미친다: `_presentedAt` 을 적어
        # 둔 TDoc 의, 그 선언과 다른 회의로 가는 간선. 선언이 없는 노드(다른 생성 코드의
        # backfill 등)는 건드리지 않는다.
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc)-[r:PRESENTED_AT]->(m:Meeting)
                 WHERE (coalesce(t._p1ReferenceSource, false) OR t._presentedAt IS NOT NULL)
                   AND NOT m.id IN CASE WHEN t._presentedAt IS NULL THEN [] ELSE [t._presentedAt] END
                 RETURN r",
                "DELETE r",
                {batchSize: 5000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "stale presentedAt relationships removed", True)

        # 4.2 belongsTo (Tdoc -> AgendaItem, single)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._belongsTo IS NOT NULL RETURN t",
                "WITH t
                 MATCH (a:AgendaItem {id: t._belongsTo})
                 MERGE (t)-[:BELONGS_TO]->(a)",
                {batchSize: 5000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "belongsTo relationships", True)

        # 4.3 hasContact (Tdoc -> Contact, single)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._hasContact IS NOT NULL RETURN t",
                "WITH t
                 MATCH (c:Contact {id: t._hasContact})
                 MERGE (t)-[:HAS_CONTACT]->(c)",
                {batchSize: 5000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "hasContact relationships", True)

        # 4.4 targetRelease (Tdoc -> Release, single)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._targetRelease IS NOT NULL RETURN t",
                "WITH t
                 MATCH (r:Release {id: t._targetRelease})
                 MERGE (t)-[:TARGET_RELEASE]->(r)",
                {batchSize: 5000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "targetRelease relationships", True)

        # 4.5 submittedBy (Tdoc -> Company, array) — 도착은 이번 companies.jsonld 의 Company 로 한정한다(CURRENT_TARGET_ONLY)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._submittedBy IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._submittedBy IS :: LIST<ANY> THEN t._submittedBy ELSE [t._submittedBy] END AS refs
                 UNWIND refs AS companyRef
                 WITH t, companyRef WHERE companyRef IN $companyIds
                 MATCH (c:Company {id: companyRef})
                 MERGE (t)-[:SUBMITTED_BY]->(c)",
                {batchSize: 2000, params: {companyIds: $companyIds}}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "submittedBy relationships", True, params={"companyIds": company_ids})

        # 4.6 relatedTo (Tdoc -> WorkItem, array)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._relatedTo IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._relatedTo IS :: LIST<ANY> THEN t._relatedTo ELSE [t._relatedTo] END AS refs
                 UNWIND refs AS wiRef
                 MATCH (w:WorkItem {id: wiRef})
                 MERGE (t)-[:RELATED_TO]->(w)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "relatedTo relationships", True)

        # 4.7 modifies (CR -> Spec, 0..* — ontology tdoc:modifies 다중값,
        # 단일 spec은 문자열, 복수 병기는 리스트로 적재됨)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._modifies IS NOT NULL RETURN t",
                "WITH t, (CASE WHEN t._modifies IS :: LIST<ANY> THEN t._modifies ELSE [t._modifies] END) AS specIds
                 UNWIND specIds AS specId
                 MATCH (s:Spec {id: specId})
                 MERGE (t)-[:MODIFIES]->(s)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "modifies relationships", True)

        # 4.8 isRevisionOf (Tdoc -> Tdoc, single 0..1)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._isRevisionOf IS NOT NULL RETURN t",
                "WITH t
                 MATCH (t2:Tdoc {id: t._isRevisionOf})
                 MERGE (t)-[:IS_REVISION_OF]->(t2)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "isRevisionOf relationships", True)

        # 4.9 revisedTo (Tdoc -> Tdoc, 0..* — 다중값 UNWIND)
        # Spec Step 6 §3.1 revisedTo Cardinality 0..* — 하나의 TDoc이 여러 버전으로 분기 가능
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._revisedTo IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._revisedTo IS :: LIST<ANY> THEN t._revisedTo ELSE [t._revisedTo] END AS refs
                 UNWIND refs AS ref
                 MATCH (t2:Tdoc {id: ref})
                 MERGE (t)-[:REVISED_TO]->(t2)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "revisedTo relationships (multi-value)", True)

        # 4.10 replyTo (Tdoc -> Tdoc, 0..* — 다중값 UNWIND)
        # Spec Step 6 §3.1 replyTo Cardinality 0..* — 하나의 TDoc이 여러 문서에 답변 가능
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._replyTo IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._replyTo IS :: LIST<ANY> THEN t._replyTo ELSE [t._replyTo] END AS refs
                 UNWIND refs AS ref
                 MATCH (t2:Tdoc {id: ref})
                 MERGE (t)-[:REPLY_TO]->(t2)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "replyTo relationships (multi-value)", True)

        # 4.11 replyIn (Tdoc -> Tdoc, 0..* — 다중값 UNWIND)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._replyIn IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._replyIn IS :: LIST<ANY> THEN t._replyIn ELSE [t._replyIn] END AS refs
                 UNWIND refs AS ref
                 MATCH (t2:Tdoc {id: ref})
                 MERGE (t)-[:REPLY_IN]->(t2)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "replyIn relationships (multi-value)", True)

        # 4.12 sentTo (LS -> WorkingGroup, array)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._sentTo IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._sentTo IS :: LIST<ANY> THEN t._sentTo ELSE [t._sentTo] END AS refs
                 UNWIND refs AS wgRef
                 MATCH (w:WorkingGroup {id: wgRef})
                 MERGE (t)-[:SENT_TO]->(w)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "sentTo relationships", True)

        # 4.13 ccTo (LS -> WorkingGroup, array)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._ccTo IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._ccTo IS :: LIST<ANY> THEN t._ccTo ELSE [t._ccTo] END AS refs
                 UNWIND refs AS wgRef
                 MATCH (w:WorkingGroup {id: wgRef})
                 MERGE (t)-[:CC_TO]->(w)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "ccTo relationships", True)

        # 4.14 originalLS (LS -> Tdoc, 0..*: 한 칸의 여러 문서는 생성기가 배열로 낸다)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._originalLS IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._originalLS IS :: LIST<ANY> THEN t._originalLS ELSE [t._originalLS] END AS refs
                 UNWIND refs AS ref
                 MATCH (ls:Tdoc {id: ref})
                 MERGE (t)-[:ORIGINAL_LS]->(ls)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "originalLS relationships", True)

        # 4.15 originatedFrom (LS -> WorkingGroup, single)
        run_query(driver, """
            CALL apoc.periodic.iterate(
                "MATCH (t:Tdoc) WHERE t._originatedFrom IS NOT NULL RETURN t",
                "WITH t
                 WITH t, CASE WHEN t._originatedFrom IS :: LIST<ANY> THEN t._originatedFrom ELSE [t._originatedFrom] END AS refs
                 UNWIND refs AS wgRef
                 MATCH (w:WorkingGroup {id: wgRef})
                 MERGE (t)-[:ORIGINATED_FROM]->(w)",
                {batchSize: 2000}
            ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
        """, "originatedFrom relationships", True)

        # 4.16 역관계 자동 보완 (JSON-LD 데이터 비대칭 보정)
        # Spec Step 6 §7: isRevisionOf ↔ revisedTo, replyTo ↔ replyIn 역관계 쌍
        print("\n[Step 4.16] 역관계 자동 보완...")
        for fwd, rev in [("REVISED_TO", "IS_REVISION_OF"), ("IS_REVISION_OF", "REVISED_TO"),
                         ("REPLY_TO", "REPLY_IN"), ("REPLY_IN", "REPLY_TO")]:
            # 도착 Tdoc 이 이 관계형의 원본 자료의 선언을 가졌으면 그 값을 따르고 뒤집지 않는다(SOURCE_FIRST_INVERSE)
            own = SOURCE_FIRST_INVERSE.get(rev)
            guard = f"AND b.{own} IS NULL" if own else ""
            run_query(driver, f"""
                MATCH (a:Tdoc)-[:{fwd}]->(b:Tdoc)
                WHERE NOT EXISTS {{ MATCH (b)-[:{rev}]->(a) }} {guard}
                MERGE (b)-[:{rev}]->(a)
                RETURN count(*) AS total
            """, f"{fwd} → {rev} 보완", False)

        # 4.17 현재 선언과 일치하지 않는 기존 관계 정리 — 4.1b를 나머지 관계 유형에 적용한다.
        #
        # 4.1b 는 PRESENTED_AT 한 관계형에만 되찾기를 두었다. 같은 결함은 이 적재기가
        # MERGE 하는 관계형 전부에 있다 — 선언(`_xxx`)은 적재마다 다시 씌어 언제나 오늘
        # 산출물을 뜻하는데 간선은 시기를 넘어 쌓이므로, 회사 정규화나 참조 해소 규칙이
        # 바뀌면 옛 간선이 그대로 남는다. 노드 수도 간선 수도 줄지 않아 세는 검사는
        # 아무것도 보지 못한다.
        #
        # 이 로더가 원본 자료에서 생성한 Tdoc은 `_p1ReferenceSource`로 구분한다.
        # 해당 노드는 현재 선언이 비어 있어도 이 로더가 담당하는 기존 관계를 정리한다.
        # 이 표지도 `_xxx` 선언도 없는 다른 생성 코드의 backfill은 보존한다.
        # TARGET_RELEASE 는 phase-5
        # `01_load_tr_ontology.py` 도 쓰지만 그쪽 출발은 TechnicalReport 라
        # `MATCH (t:Tdoc)` 에 걸리지 않는다.
        #
        # 목록 판정은 타입 술어 `IS :: LIST<ANY>` 로 한다. `valueType()` 은
        # `LIST<STRING NOT NULL> NOT NULL` 같은 문자열을 돌려주므로 `'LIST<ANY>'` 와의
        # 문자열 비교는 결코 참이 되지 않아, 배열 선언이 전부 [[...]] 로 싸여 어느
        # 간선과도 안 맞는 거짓 어긋남이 된다.
        #
        # 역관계 쌍(isRevisionOf↔revisedTo, replyTo↔replyIn)은 4.16 이 반대편에서
        # 만들어 준 간선이라 출발 노드에 정방향 선언이 없다. 그래서 이 네 쌍만은
        # 도착 노드의 역선언도 받아 주고, 대신 손대는 범위도 그만큼 넓힌다 — 양쪽 중
        # 어느 한쪽이라도 이 적재기가 쓰는 선언을 달고 있으면 본다. 받아 주기만 하고
        # 범위를 그대로 두면 정방향 선언이 바뀌어 짝이 지워진 뒤에도 4.16 이 만든
        # 역방향 간선은 출발 노드에 선언이 없다는 이유로 영영 남는다.
        #
        print("\n[Step 4.17] 선언 밖 간선 되찾기...")
        stale_edge_reclaim = [
            ("BELONGS_TO", "_belongsTo", None),
            ("HAS_CONTACT", "_hasContact", None),
            ("TARGET_RELEASE", "_targetRelease", None),
            ("SUBMITTED_BY", "_submittedBy", None),
            ("RELATED_TO", "_relatedTo", None),
            ("MODIFIES", "_modifies", None),
            ("IS_REVISION_OF", "_isRevisionOf", "_revisedTo"),
            ("SENT_TO", "_sentTo", None),
            ("CC_TO", "_ccTo", None),
            ("REPLY_TO", "_replyTo", "_replyIn"),
            ("ORIGINAL_LS", "_originalLS", None),
            ("REVISED_TO", "_revisedTo", "_isRevisionOf"),
            ("REPLY_IN", "_replyIn", "_replyTo"),
            ("ORIGINATED_FROM", "_originatedFrom", None),
        ]
        for rel, prop, inv in stale_edge_reclaim:
            declared = (f"CASE WHEN t.{prop} IS NULL THEN [] "
                        f"WHEN t.{prop} IS :: LIST<ANY> THEN t.{prop} "
                        f"ELSE [t.{prop}] END")
            if inv is None:
                scope, inverse = f"(coalesce(t._p1ReferenceSource, false) OR t.{prop} IS NOT NULL)", "[]"
            else:
                scope = (f"(coalesce(t._p1ReferenceSource, false) OR t.{prop} IS NOT NULL "
                         f"OR coalesce(x._p1ReferenceSource, false) OR x.{inv} IS NOT NULL)")
                inverse = (f"CASE WHEN x.{inv} IS NULL THEN [] "
                           f"WHEN x.{inv} IS :: LIST<ANY> THEN x.{inv} "
                           f"ELSE [x.{inv}] END")
                # 출발 노드가 원본 자료의 선언을 가졌으면 역선언은 받아 주지 않는다(4.16 과 같은 규칙).
                # 그래야 예전 적재가 뒤집어 만든, 원본 자료와 어긋난 간선이 재적재 때 지워진다.
                if rel in SOURCE_FIRST_INVERSE:
                    inverse = f"CASE WHEN t.{prop} IS NOT NULL THEN [] ELSE {inverse} END"
            keep = f"(x.id IN {declared} OR t.id IN {inverse})"
            # 도착을 이번 정본 목록으로 한정하는 관계형은 목록 밖 도착의 간선을 선언이 있어도 거둔다(4.5 와 같은 규칙).
            if rel in CURRENT_TARGET_ONLY:
                keep = f"({keep} AND x.id IN $targetIds)"
            run_query(driver, f"""
                CALL apoc.periodic.iterate(
                    "MATCH (t:Tdoc)-[r:{rel}]->(x)
                     WHERE {scope}
                       AND NOT {keep}
                     RETURN r",
                    "DELETE r",
                    {{batchSize: 5000, params: {{targetIds: $targetIds}}}}
                ) YIELD batches, total, failedBatches, errorMessages RETURN batches, total, failedBatches, errorMessages
            """, f"stale {rel} relationships removed", True, params={"targetIds": company_ids})

        # 4.18 관계 0 Contact 정리 — 4.17 이 HAS_CONTACT 를 거둔 뒤에 돌아야 그 Contact 까지 본다
        print("\n[Step 4.18] 관계 0 Contact 정리...")
        remove_orphan_contacts(driver)

        # Step 4 회계: 짝을 못 찾은 참조는 간선도 오류도 남기지 않으므로 따로 센다
        report_reference_misses(driver, __file__)

        # Retain source registration claims without materializing rejected immediate lineage.
        with driver.session() as revision_session:
            revision_session.execute_write(load_evidence, revision_document)

        # Step 5: Verification
        print("\n" + "=" * 60)
        print("[Step 5] Verification")
        print("=" * 60)

        # Node counts by label
        print("\n[5.1] Node counts by label:")
        with driver.session() as session:
            result = session.run(
                """MATCH (n)
                   RETURN labels(n)[0] AS label, count(n) AS count
                   ORDER BY count DESC"""
            )
            total_nodes = 0
            for record in result:
                print(f"    {record['label']}: {record['count']}")
                total_nodes += record['count']
            print(f"    TOTAL: {total_nodes}")

        # Relationship counts
        print("\n[5.2] Relationship counts by type:")
        with driver.session() as session:
            result = session.run(
                """MATCH ()-[r]->()
                   RETURN type(r) AS relType, count(r) AS count
                   ORDER BY count DESC"""
            )
            total_rels = 0
            for record in result:
                print(f"    {record['relType']}: {record['count']}")
                total_rels += record['count']
            print(f"    TOTAL: {total_rels}")

        # Summary
        total_elapsed = time.time() - total_start
        print("\n" + "=" * 60)
        print("Summary")
        print("=" * 60)
        print(f"  Total nodes: {total_nodes}")
        print(f"  Total relationships: {total_rels}")
        print(f"  Total time: {total_elapsed:.2f}s ({total_elapsed/60:.1f}m)")
        print("=" * 60)

    finally:
        driver.close()


if __name__ == "__main__":
    # 인자 없이 돌면 전체 적재가 실행된다. 도움말이나 모르는 인자가 그 경로로 새지 않도록 적재 전에 끝낸다.
    _USAGE = "usage: 01_load_kg.py [--dry-run] [--prune-orphan-companies [--apply]]"
    if {"-h", "--help"} & set(sys.argv[1:]):
        print(_USAGE)
        sys.exit(0)
    _unknown = [a for a in sys.argv[1:] if a not in {"--dry-run", "--prune-orphan-companies", "--apply"}]
    if _unknown:
        print(_USAGE, file=sys.stderr)
        print(f"  [FAIL] 알 수 없는 인자: {_unknown}", file=sys.stderr)
        sys.exit(2)
    if "--apply" in sys.argv[1:] and "--prune-orphan-companies" not in sys.argv[1:]:
        print(_USAGE, file=sys.stderr)
        print("  [FAIL] --apply requires --prune-orphan-companies", file=sys.stderr)
        sys.exit(2)
    if "--dry-run" in sys.argv[1:] and "--apply" in sys.argv[1:]:
        print(_USAGE, file=sys.stderr)
        print("  [FAIL] Choose --dry-run or --apply", file=sys.stderr)
        sys.exit(2)
    if "--prune-orphan-companies" in sys.argv[1:]:
        # 적재 없이 companies.jsonld 에 없는 Company 를 정리한다. `--apply` 가 없으면 READ 세션으로 세기만 한다.
        _driver = GraphDatabase.driver(URI, auth=AUTH)
        try:
            _plan = prune_orphan_companies(_driver, apply="--apply" in sys.argv[1:])
        finally:
            _driver.close()
        if _plan["mode"] == "apply" and _plan["company_nodes_after"] != _plan["companies_jsonld_items"]:
            print("  [FAIL] Company 수가 companies.jsonld 항목 수와 다르다")
            sys.exit(1)
        sys.exit(0)
    if "--dry-run" in sys.argv[1:]:
        # 적재 없이 Step 4.18 이 지울 관계 0 Contact 만 READ 세션으로 센다.
        _driver = GraphDatabase.driver(URI, auth=AUTH)
        try:
            remove_orphan_contacts(_driver, dry_run=True)
        finally:
            _driver.close()
        sys.exit(0)
    main()
