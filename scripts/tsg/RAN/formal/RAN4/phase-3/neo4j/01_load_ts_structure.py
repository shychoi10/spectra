#!/usr/bin/env python3
"""
01_load_ts_structure.py — RAN4 Phase-3 release-aware TS structure loader (Neo4j 7690).

Spec: docs/tsg/RAN/formal/RAN4/phase-3/design-spec/tdoc_ontology_specs(TS).md §5~7
Ontology: tdoc-ontology.ttl v4.1.0 (release-aware hybrid Spec model)
배경: 구 로더는 spec당 latest-only Section(sectionId `{spec}-{sec}`)만 적재했다. release-aware
  파서가 이미 release-키 ID(`{spec}-{release}-{sec}`, 테이블/그림 동일)를 생성하므로, 본 로더는
  ① release-키 Spec 노드(specNumber+specRelease) 생성 + IN_RELEASE_OF → 추상 hub 연결,
  ② Section을 release-키 Spec에 BELONGS_TO_SPEC로 매다는 것이 핵심 차이다. 추상 hub의
  release-blind 문서 엣지(MODIFIES/AFFECTS_CORE_SPEC/AFFECTS_TEST_SPEC/IMPACTS_SPEC)는 불변.
사용: python3 01_load_ts_structure.py   (migrate_to_release_aware.py가 delete 후 호출)
LLM 호출: 없음

입력: ontology/output/tsg/RAN/formal/parsed_ts/RAN4/ts_*_Rel-*.json  (release-키 파서 직접 출력)
출력: neo4j-tdoc-ran4 컨테이너 (bolt://localhost:7690)

노드: Section, TSTable, TSFigure, release-키 Spec  (추상 hub Spec은 Phase-1에서 이미 존재)
관계:
  0. IN_RELEASE_OF        (release-키 Spec → 추상 hub)
  0b. SPEC_IN_RELEASE     (release-키 Spec → Release, best-effort)
  1. HAS_SECTION          (release-키 Spec → Section, level-1)
  2. BELONGS_TO_SPEC      (Section → release-키 Spec)
  3. HAS_SUB_SECTION / 4. PARENT_SECTION
  5. REFERENCES_SECTION / 6. REFERENCED_BY_SECTION
  7. CONTAINS_TABLE / 8. TABLE_IN_SECTION
  9. CONTAINS_FIGURE / 10. FIGURE_IN_SECTION
 11. REFERENCES_SPEC      (Section → 추상 hub Spec, TS-only 참조 = release-blind)

RAN4 특이점:
- 파서가 sectionId/tableId/figureId를 이미 release-키로 출력 → 로더는 ID 재계산 없음.
- referencesSpec = plain specNumber 리스트(['38.101-2', ...]). release-blind → hub(specRelease IS NULL).
- 28 spec 전부 release-키 파일 보유(RAN3 38.475식 draft-gap 없음, 실측).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
_FORMAL_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_FORMAL_COMMON) not in sys.path:
    sys.path.append(str(_FORMAL_COMMON))
from ts_structure_reconcile import reconcile_structure, _spec_of  # noqa: E402
_CLASSIFICATION = _FORMAL_COMMON / "classification"
if str(_CLASSIFICATION) not in sys.path:
    sys.path.append(str(_CLASSIFICATION))
from add_neo4j_section_labels import stamp_labels  # noqa: E402
PARSED_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_ts" / "RAN4"

NEO4J_URI = axis.bolt_uri("RAN4")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()

BATCH_SIZE = 500

# 이 적재기가 MERGE 하는 구조 간선 — 적재 전에 입력 범위에서 걷고 다시 세운다.
OWNED_REL_TYPES = ["BELONGS_TO_SPEC", "HAS_SECTION", "HAS_SUB_SECTION", "PARENT_SECTION",
                   "CONTAINS_TABLE", "TABLE_IN_SECTION", "CONTAINS_FIGURE", "FIGURE_IN_SECTION",
                   "REFERENCES_SECTION", "REFERENCED_BY_SECTION", "REFERENCES_SPEC"]


def _touches(only_spec: str | None, file_spec: str, other_id: str | None) -> bool:
    """only_spec 가 없으면 전부, 있으면 항목이 실린 파일의 spec 이나 상대 노드 ID 의 spec 이 그것인 항목.

    spec 단위 reconcile 은 그 spec 범위 노드에 닿은 소유 간선을 상대가 어느 spec 이든 걷는다.
    그래서 spec 사이를 잇는 간선은 양 끝 spec 의 적재가 모두 다시 세워야 한다. 상대 노드의 spec 은
    reconcile 범위와 같은 정의(_spec_of)로 정한다.
    """
    return only_spec is None or file_spec == only_spec or _spec_of(other_id or "") == only_spec


def load_all_parsed() -> list[dict]:
    """Load release-keyed ts_*_Rel-*.json files (NOT latest-only). One dict per (spec, release)."""
    results = []
    for p in sorted(PARSED_DIR.glob("ts_*_Rel-*.json")):
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        # sections 가 빈 파일은 본문을 얻지 못한 파싱 결과다. 그대로 받으면 reconcile 이 그 release 의
        # 기존 Section 을 모두 입력 밖으로 보고 지운다. 표 · 그림은 없을 수 있어 목록이기만 하면 된다.
        if not isinstance(data, dict) or not isinstance(data.get("spec_number"), str):
            raise ValueError(f"{p.name}: spec_number 가 있는 객체가 아니다")
        if not isinstance(data.get("sections"), list) or not data["sections"]:
            raise ValueError(f"{p.name}: sections 가 비었거나 목록이 아니다")
        if not isinstance(data.get("tables"), list) or not isinstance(data.get("figures"), list):
            raise ValueError(f"{p.name}: tables · figures 가 목록이 아니다")
        results.append(data)
    if not results:
        raise ValueError("No selected parsed TS inputs")
    return results


# -------------------- Schema / indexes --------------------
def create_indexes(session):
    indexes = [
        "CREATE INDEX IF NOT EXISTS FOR (s:Section) ON (s.sectionId)",
        "CREATE INDEX IF NOT EXISTS FOR (t:TSTable) ON (t.tableId)",
        "CREATE INDEX IF NOT EXISTS FOR (f:TSFigure) ON (f.figureId)",
        "CREATE INDEX IF NOT EXISTS FOR (sp:Spec) ON (sp.specNumber)",
    ]
    for q in indexes:
        session.run(q)
    print(f"  Created {len(indexes)} indexes")


# -------------------- Release-keyed Spec nodes + IN_RELEASE_OF → hub --------------------
def load_release_spec_nodes(session, parsed: list[dict]) -> tuple[int, int, int]:
    """MERGE release-keyed Spec (specNumber+specRelease), carry specVersion/specInRelease,
    SPEC_IN_RELEASE → Release (best-effort), IN_RELEASE_OF → abstract hub. BEFORE sections."""
    rspec = inrel = sir = 0
    for d in parsed:
        spec_number = d["spec_number"]
        release = d["release"]                       # e.g. Rel-15
        release_id = "tdoc:release/" + release.replace("-", "_")   # tdoc:release/Rel_15
        r = session.run(
            """
            // release-keyed Spec — distinct from hub (hub has no specRelease)
            MERGE (rsp:Spec {specNumber: $specNumber, specRelease: $specRelease})
            SET rsp.specVersion = $specVersion,
                rsp.specInRelease = $releaseId   // 설계서 Release Integrity R5: Release 노드 IRI(tdoc:release/Rel_NN)
            WITH rsp
            // SPEC_IN_RELEASE → Release (Release nodes pre-exist; best-effort)
            OPTIONAL MATCH (rel:Release {id: $releaseId})
            FOREACH (_ IN CASE WHEN rel IS NULL THEN [] ELSE [1] END |
                MERGE (rsp)-[:SPEC_IN_RELEASE]->(rel))
            WITH rsp, rel
            // IN_RELEASE_OF → abstract hub (specNumber only, no specRelease)
            MATCH (hub:Spec {specNumber: $specNumber}) WHERE hub.specRelease IS NULL
            MERGE (rsp)-[:IN_RELEASE_OF]->(hub)
            RETURN count(hub) AS linked, count(rel) AS sir
            """,
            specNumber=spec_number, specRelease=release,
            specVersion=d.get("specVersion", "unknown"),
            releaseId=release_id,
        ).single()
        rspec += 1
        inrel += r["linked"]
        sir += r["sir"]
    return rspec, inrel, sir


# -------------------- Section nodes + BELONGS_TO_SPEC --------------------
def load_sections(session, parsed: list[dict]) -> tuple[int, int]:
    """Create Section nodes and BELONGS_TO_SPEC → release-keyed Spec. Returns (sec, belongs)."""
    sec_count = 0
    belong_count = 0
    for d in parsed:
        spec_number = d["spec_number"]
        release = d["release"]
        sections = d["sections"]
        for i in range(0, len(sections), BATCH_SIZE):
            batch = sections[i:i + BATCH_SIZE]
            params = [
                {
                    "sectionId": s["sectionId"],
                    "sectionNumber": s["sectionNumber"],
                    "sectionTitle": s["sectionTitle"],
                    "level": s["level"],
                    "isVoid": s.get("isVoid", False),
                }
                for s in batch
            ]
            r = session.run(
                """
                UNWIND $batch AS s
                MERGE (sec:Section {sectionId: s.sectionId})
                SET sec.sectionNumber = s.sectionNumber,
                    sec.sectionTitle   = s.sectionTitle,
                    sec.level          = s.level,
                    sec.isVoid         = s.isVoid
                WITH sec
                MATCH (sp:Spec {specNumber: $specNumber, specRelease: $specRelease})
                MERGE (sec)-[:BELONGS_TO_SPEC]->(sp)
                // specNumber 는 방금 건 소속 관계의 사본이다 (정의: scripts/common/common/section_spec_number.py)
                SET sec.specNumber = sp.specNumber
                RETURN count(sec) AS cnt
                """,
                batch=params, specNumber=spec_number, specRelease=release,
            )
            cnt = r.single()["cnt"]
            sec_count += cnt
            belong_count += cnt
    return sec_count, belong_count


# -------------------- Hierarchy --------------------
def load_hierarchy(session, parsed: list[dict], only_spec: str | None = None) -> int:
    pairs = []
    for d in parsed:
        for s in d["sections"]:
            pid = s.get("parentSectionId")
            if pid and _touches(only_spec, d["spec_number"], pid):
                pairs.append({"cid": s["sectionId"], "pid": pid})

    count = 0
    for i in range(0, len(pairs), BATCH_SIZE):
        batch = pairs[i:i + BATCH_SIZE]
        r = session.run(
            """
            UNWIND $batch AS p
            MATCH (child:Section  {sectionId: p.cid})
            MATCH (parent:Section {sectionId: p.pid})
            MERGE (parent)-[:HAS_SUB_SECTION]->(child)
            MERGE (child)-[:PARENT_SECTION]->(parent)
            RETURN count(*) AS cnt
            """,
            batch=batch,
        )
        count += r.single()["cnt"]
    return count


# -------------------- HAS_SECTION (release-keyed Spec → level-1 Section) --------------------
def load_has_section(session, parsed: list[dict]) -> int:
    """release-keyed Spec -[HAS_SECTION]-> Section (최상위 level-1 섹션만)."""
    count = 0
    for d in parsed:
        spec_number = d["spec_number"]
        release = d["release"]
        level1_ids = [
            s["sectionId"] for s in d["sections"]
            if s.get("parentSectionId") is None
        ]
        if not level1_ids:
            continue
        r = session.run(
            """
            MATCH (sp:Spec {specNumber: $sn, specRelease: $rel})
            UNWIND $ids AS sid
            MATCH (sec:Section {sectionId: sid})
            MERGE (sp)-[:HAS_SECTION]->(sec)
            RETURN count(*) AS cnt
            """,
            sn=spec_number, rel=release, ids=level1_ids,
        )
        count += r.single()["cnt"]
    return count


# -------------------- TSTable + CONTAINS_TABLE/TABLE_IN_SECTION --------------------
def load_tables(session, parsed: list[dict], only_spec: str | None = None) -> tuple[int, int]:
    tbl_count = 0
    link_count = 0
    for d in parsed:
        tables = [t for t in d["tables"]
                  if _touches(only_spec, d["spec_number"], t.get("sectionId"))]
        for i in range(0, len(tables), BATCH_SIZE):
            batch = tables[i:i + BATCH_SIZE]
            params = [
                {
                    "tableId": t["tableId"],
                    "tableNumber": t["tableNumber"],
                    "tableCaption": t.get("tableCaption"),
                    "sectionId": t.get("sectionId"),
                }
                for t in batch
            ]
            r = session.run(
                """
                UNWIND $batch AS t
                MERGE (tbl:TSTable {tableId: t.tableId})
                SET tbl.tableNumber = t.tableNumber,
                    tbl.tableCaption = t.tableCaption
                WITH tbl, t
                WHERE t.sectionId IS NOT NULL
                MATCH (sec:Section {sectionId: t.sectionId})
                MERGE (sec)-[:CONTAINS_TABLE]->(tbl)
                MERGE (tbl)-[:TABLE_IN_SECTION]->(sec)
                RETURN count(tbl) AS cnt
                """,
                batch=params,
            )
            link_count += r.single()["cnt"]
            tbl_count += len(batch)
    return tbl_count, link_count


# -------------------- TSFigure + CONTAINS_FIGURE/FIGURE_IN_SECTION --------------------
def load_figures(session, parsed: list[dict], only_spec: str | None = None) -> tuple[int, int]:
    fig_count = 0
    link_count = 0
    for d in parsed:
        figures = [f for f in d["figures"]
                   if _touches(only_spec, d["spec_number"], f.get("sectionId"))]
        for i in range(0, len(figures), BATCH_SIZE):
            batch = figures[i:i + BATCH_SIZE]
            params = [
                {
                    "figureId": f["figureId"],
                    "figureNumber": f["figureNumber"],
                    "figureCaption": f.get("figureCaption"),
                    "sectionId": f.get("sectionId"),
                }
                for f in batch
            ]
            r = session.run(
                """
                UNWIND $batch AS f
                MERGE (fig:TSFigure {figureId: f.figureId})
                SET fig.figureNumber = f.figureNumber,
                    fig.figureCaption = f.figureCaption
                WITH fig, f
                WHERE f.sectionId IS NOT NULL
                MATCH (sec:Section {sectionId: f.sectionId})
                MERGE (sec)-[:CONTAINS_FIGURE]->(fig)
                MERGE (fig)-[:FIGURE_IN_SECTION]->(sec)
                RETURN count(fig) AS cnt
                """,
                batch=params,
            )
            link_count += r.single()["cnt"]
            fig_count += len(batch)
    return fig_count, link_count


# -------------------- REFERENCES_SECTION / REFERENCED_BY_SECTION --------------------
def load_refs_section(session, parsed: list[dict], only_spec: str | None = None) -> int:
    pairs = []
    for d in parsed:
        for s in d["sections"]:
            src = s["sectionId"]
            for tgt in s.get("references", []):
                if _touches(only_spec, d["spec_number"], tgt):
                    pairs.append({"src": src, "tgt": tgt})

    count = 0
    for i in range(0, len(pairs), BATCH_SIZE):
        batch = pairs[i:i + BATCH_SIZE]
        r = session.run(
            """
            UNWIND $batch AS p
            MATCH (src:Section {sectionId: p.src})
            MATCH (tgt:Section {sectionId: p.tgt})
            MERGE (src)-[:REFERENCES_SECTION]->(tgt)
            MERGE (tgt)-[:REFERENCED_BY_SECTION]->(src)
            RETURN count(*) AS cnt
            """,
            batch=batch,
        )
        count += r.single()["cnt"]
    return count


# -------------------- REFERENCES_SPEC (Section → abstract hub) --------------------
def load_refs_spec(session, parsed: list[dict]) -> int:
    """TS-only references = release-blind → connect to abstract hub (specRelease IS NULL)."""
    pairs = []
    for d in parsed:
        for s in d["sections"]:
            src = s["sectionId"]
            for tgt_spec in s.get("referencesSpec", []):
                pairs.append({"src": src, "spec": tgt_spec})

    count = 0
    for i in range(0, len(pairs), BATCH_SIZE):
        batch = pairs[i:i + BATCH_SIZE]
        r = session.run(
            """
            UNWIND $batch AS p
            MATCH (src:Section {sectionId: p.src})
            MATCH (sp:Spec {specNumber: p.spec}) WHERE sp.specRelease IS NULL
            MERGE (src)-[:REFERENCES_SPEC]->(sp)
            RETURN count(*) AS cnt
            """,
            batch=batch,
        )
        count += r.single()["cnt"]
    return count


# -------------------- Main --------------------
def main():
    global NEO4J_URI
    ap = argparse.ArgumentParser(description="RAN4 Phase-3 TS structure loader")
    ap.add_argument("--dry-run", action="store_true", help="쓰지 않고 reconcile 로 바꿀 수만 센다")
    ap.add_argument("--neo4j-uri", default=NEO4J_URI, help="적재 대상 URI; migration과 같은 대상을 명시한다")
    args = ap.parse_args()
    NEO4J_URI = args.neo4j_uri

    print("=" * 70)
    print("RAN4 Phase-3: Load TS Structure into Neo4j (release-aware)")
    print(f"  URI: {NEO4J_URI}")
    print("=" * 70)
    print()

    print("[1/8] Loading parsed JSON (release-keyed)...")
    parsed = load_all_parsed()
    specs = {d["spec_number"] for d in parsed}
    total_sections = sum(len(d["sections"]) for d in parsed)
    total_tables = sum(len(d["tables"]) for d in parsed)
    total_figures = sum(len(d["figures"]) for d in parsed)
    print(f"  (spec,release) files={len(parsed)}, distinct specs={len(specs)}, "
          f"sections={total_sections}, tables={total_tables}, figures={total_figures}")
    print()

    print("[2/8] Connecting to Neo4j...")
    driver = None
    try:
        try:
            driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
            driver.verify_connectivity()
        except Exception as e:
            print(f"  ERROR: {e}")
            sys.exit(1)
        print("  connected")
        print()

        t0 = time.time()
        with driver.session() as session:
            print("[3/8] Creating indexes...")
            # dry-run 은 쓰지 않는다는 계약이라 인덱스 DDL 도 보내지 않는다(빈 DB 에서는 스키마가 바뀐다).
            if args.dry_run:
                print("  dry-run: 인덱스 생성 요청을 보내지 않음")
            else:
                create_indexes(session)
            print()

            print("[reconcile] 입력 범위의 소유 구조를 입력과 맞춤" + (" (dry-run)" if args.dry_run else ""))
            desired = {
                "Section": {s["sectionId"] for d in parsed for s in d["sections"]},
                "TSTable": {t["tableId"] for d in parsed for t in d["tables"]},
                "TSFigure": {f["figureId"] for d in parsed for f in d["figures"]},
            }
            if args.dry_run:
                counts, kept = reconcile_structure(session, specs, desired, OWNED_REL_TYPES,
                                                   args.dry_run, BATCH_SIZE)
                for k, v in counts.items():
                    print(f"  {k}: {v}")
                for label, ids in kept.items():
                    print(f"  {label} kept 예시: {', '.join(ids[:5])}")
                print()
                return

            # reconcile 은 spec 범위의 소유 구조 간선과 입력 밖 노드를 걷고, 이어지는 적재가 다시 세운다.
            # spec 마다 둘을 한 트랜잭션에 두어, 적재가 중간에 끊기면 그 spec 에서 걷은 것까지 함께
            # 되돌린다(커밋하지 않은 트랜잭션은 세션이 닫힐 때 롤백된다). 이미 커밋한 spec 은 완결된
            # 상태로 남는다. WG 전체를 한 트랜잭션에 두면 소유 간선 수십만의 삭제와 재생성이 한 번에
            # 들어가므로 spec 단위로 나눈다. 인덱스 DDL 은 데이터 쓰기와 한 트랜잭션에 둘 수 없어
            # 위에서 따로 보냈다. spec 사이를 잇는 간선은 양 끝 spec 의 reconcile 이 모두 걷으므로,
            # 절 사이를 잇는 적재는 only_spec 으로 그 spec 에 닿는 항목을 모두 다시 세운다.
            rspec_cnt = inrel_cnt = sir_cnt = sec_cnt = belong_cnt = hier = has_sec = 0
            tbl_cnt = tbl_link = fig_cnt = fig_link = rs_cnt = rsp_cnt = 0
            totals: dict[str, int] = {}
            print("[4-8/8] spec 마다 reconcile + 적재 (spec 하나 = 트랜잭션 하나)...")
            for i, spec in enumerate(sorted(specs), 1):
                part = [d for d in parsed if d["spec_number"] == spec]
                tx = session.begin_transaction()
                counts, kept = reconcile_structure(tx, {spec}, desired, OWNED_REL_TYPES,
                                                   False, BATCH_SIZE)
                before = (inrel_cnt, belong_cnt, hier, has_sec, tbl_link, fig_link)
                a, b, c = load_release_spec_nodes(tx, part)
                rspec_cnt, inrel_cnt, sir_cnt = rspec_cnt + a, inrel_cnt + b, sir_cnt + c
                a, b = load_sections(tx, part)
                sec_cnt, belong_cnt = sec_cnt + a, belong_cnt + b
                hier += load_hierarchy(tx, parsed, spec)
                has_sec += load_has_section(tx, part)
                a, b = load_tables(tx, parsed, spec)
                tbl_cnt, tbl_link = tbl_cnt + a, tbl_link + b
                a, b = load_figures(tx, parsed, spec)
                fig_cnt, fig_link = fig_cnt + a, fig_link + b
                rs_cnt += load_refs_section(tx, parsed, spec)
                rsp_cnt += load_refs_spec(tx, part)
                # Release nodes and out-of-scope spec references are best-effort. Required
                # structural parents must cover the selected input before this spec commits.
                observed = (inrel_cnt, belong_cnt, hier, has_sec, tbl_link, fig_link)
                expected = (
                    len(part), sum(len(d["sections"]) for d in part),
                    sum(bool(s.get("parentSectionId")) for d in parsed for s in d["sections"]
                        if _touches(spec, d["spec_number"], s.get("parentSectionId"))),
                    sum(s.get("parentSectionId") is None for d in part for s in d["sections"]),
                    sum(t.get("sectionId") is not None for d in parsed for t in d["tables"]
                        if _touches(spec, d["spec_number"], t.get("sectionId"))),
                    sum(f.get("sectionId") is not None for d in parsed for f in d["figures"]
                        if _touches(spec, d["spec_number"], f.get("sectionId"))),
                )
                names = ("IN_RELEASE_OF", "BELONGS_TO_SPEC", "PARENT_SECTION", "HAS_SECTION",
                         "TABLE_IN_SECTION", "FIGURE_IN_SECTION")
                missing = {name: (actual - prior, wanted)
                           for name, actual, prior, wanted in zip(names, observed, before, expected)
                           if actual - prior != wanted}
                if missing:
                    raise RuntimeError(f"TS structure required relationships differ from input: {missing}")
                tx.commit()
                for k, v in counts.items():
                    totals[k] = totals.get(k, 0) + v
                print(f"  [{i}/{len(specs)}] {spec}: files={len(part)}, "
                      + ", ".join(f"{k}={v}" for k, v in counts.items()))
                for label, ids in kept.items():
                    print(f"    {label} kept 예시: {', '.join(ids[:5])}")
            print("  reconcile spec 별 합 (spec 사이 참조 간선은 양 끝 spec 에서 한 번씩 센다):")
            for k, v in totals.items():
                print(f"    {k}: {v}")
            print(f"  release-keyed Spec={rspec_cnt}, IN_RELEASE_OF={inrel_cnt}, SPEC_IN_RELEASE={sir_cnt}")
            print(f"  Section={sec_cnt}, BELONGS_TO_SPEC={belong_cnt}")
            print(f"  HAS_SUB_SECTION/PARENT_SECTION={hier}, HAS_SECTION={has_sec}")
            print(f"  TSTable={tbl_cnt}, CONTAINS_TABLE={tbl_link}")
            print(f"  TSFigure={fig_cnt}, CONTAINS_FIGURE={fig_link}")
            print(f"  REFERENCES_SECTION={rs_cnt}, REFERENCES_SPEC={rsp_cnt} "
                  "(spec 사이 참조는 양 끝 spec 에서 한 번씩 센다)")
            print()

            # 클래스 라벨은 적재가 끝난 자리에서 찍는다. 별도 스크립트에만 두면 재적재 때
            # 새로 생긴 절이 라벨 없이 남는다.
            print("[labels] 클래스 라벨 부여 (PLAN['RAN4'])")
            label_rows = stamp_labels(session, "RAN4", apply=True)
            for row in label_rows:
                print(f"  :{row['label']} target={row['target']} verified={row.get('verified', 0)}")
            print()

    finally:
        if driver is not None:
            active_error = sys.exc_info()[0] is not None
            try:
                driver.close()
            except BaseException:
                if not active_error:
                    raise
    if any(row.get("verified", 0) != row["target"] for row in label_rows):
        raise SystemExit("클래스 라벨 수가 대상 절 수와 다르다")
    elapsed = time.time() - t0

    print("=" * 70)
    print("Summary")
    print("=" * 70)
    print(f"  Nodes:   release-keyed Spec={rspec_cnt}, Section={sec_cnt}, "
          f"TSTable={tbl_cnt}, TSFigure={fig_cnt}")
    print(f"  Edges:   IN_RELEASE_OF={inrel_cnt}, SPEC_IN_RELEASE={sir_cnt}, HAS_SECTION={has_sec}")
    print(f"           BELONGS_TO_SPEC={belong_cnt}")
    print(f"           HAS_SUB_SECTION+PARENT_SECTION={hier * 2} (forward+inverse)")
    print(f"           CONTAINS_TABLE+TABLE_IN_SECTION={tbl_link * 2}")
    print(f"           CONTAINS_FIGURE+FIGURE_IN_SECTION={fig_link * 2}")
    print(f"           REFERENCES_SECTION+REFERENCED_BY_SECTION={rs_cnt * 2}")
    print(f"           REFERENCES_SPEC={rsp_cnt}")
    print(f"  Elapsed: {elapsed:.1f}s")
    print("=" * 70)


if __name__ == "__main__":
    main()
