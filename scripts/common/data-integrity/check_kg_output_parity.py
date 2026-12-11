#!/usr/bin/env python3
"""Phase-1 JSON-LD와 Neo4j의 회의·TDoc 식별자 및 관계를 대조한다.

meetings.jsonld와 tdocs.jsonld를 읽어 누락된 노드, presentedAt 속성 불일치,
누락되거나 선언 범위 밖에 있는 PRESENTED_AT 관계를 찾는다. 관계가 하나 바뀌어도
전체 노드 수는 같을 수 있으므로 건수와 함께 식별자·관계를 대조한다.

허용하는 회의 관계는 Phase-1의 _presentedAt과 Phase-2 보고서의 _reportedAt을
함께 고려한다. Phase-2 산출에 회의가 있는데 적재본에 _reportedAt이 없는 경우와
그 속성이 가리키는 회의 관계가 없는 경우도 각각 검사한다.

추가로 Phase-1 산출에 없고 _createdBy도 없는 적재본 TDoc, 선언되지 않은 회의를
가리키는 산출 TDoc, TDoc이 없는 산출 회의를 찾는다. 이 결과만으로 _createdBy의
내용이나 과거 생성 이력 전체를 검증한 것으로 보지는 않는다. 분류 키는 CLASSES다.

회의 식별자는 정규화하지 않고 대조한다. 구분자·개최 형식 표기의 차이는 별도
회의 식별자 검사에서 확인한다. Phase-1 산출이 없는 WG는 건너뛰되 모든 WG의
검사 대상이 0건이면 실패한다. 실제 그래프 조회는 읽기 전용이다.

--freeze는 현재 관측을 로컬 baseline으로 저장한다. 일반 실행은 결함 식별자의
추가·제거와 관측 WG의 변화를 모두 실패로 처리하므로, baseline과 같다는 결과는
기록된 차이가 그대로라는 의미다.

사용:
    python3 check_kg_output_parity.py
    python3 check_kg_output_parity.py --freeze
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 자격증명은 공용 credentials 모듈의 환경변수·.env 읽기 규칙을 사용한다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "kg_output_parity_baseline.json"
#: 이 게이트가 판정하는 TSG. 다른 TSG 를 넣으려면 그 TSG 의 phase-1 산출 트리와
#: Neo4j 인스턴스 배정이 먼저 있어야 한다.
COVERED_TSGS = ("RAN",)
#: WG별 포트는 axis 레지스트리에서 조회한다.
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS)

CLASSES = (
    "meeting_absent",
    "tdoc_absent",
    "attribution_drift",
    "stale_edge",
    "edge_missing",
    "report_declaration_absent",
    "report_edge_missing",
    "unaccounted_node",
    "dangling_attribution",
    "meeting_without_tdoc",
)
LABEL = {
    "meeting_absent": "산출 회의가 적재본에 없음",
    "tdoc_absent": "산출 TDoc 이 적재본에 없음",
    "attribution_drift": "적재본이 옛 회의 귀속을 이고 있음",
    "stale_edge": "PRESENTED_AT 간선이 어느 선언에도 없음",
    "edge_missing": "선언된 회의로 가는 간선이 없음",
    "report_declaration_absent": "phase-2 보고 선언이 적재본에 없음",
    "report_edge_missing": "보고 선언된 회의로 가는 간선이 없음",
    "unaccounted_node": "생산자 표기 없는 적재본 잉여",
    "dangling_attribution": "산출 TDoc 이 선언되지 않은 회의를 가리킴",
    "meeting_without_tdoc": "산출 회의에 TDoc 이 하나도 없음",
}


def jsonld_nodes(path: Path, *, required: bool = False) -> list[dict]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if required:
            raise ValueError(f"필수 JSON-LD 산출이 없다: {path}")
        return []
    graph = doc.get("@graph", doc) if isinstance(doc, dict) else doc
    if not isinstance(graph, list):
        raise ValueError(f"JSON-LD @graph 는 배열이어야 한다: {path}")
    seen = set()
    for node in graph:
        if not isinstance(node, dict) or not isinstance(node.get("@id"), str) or not node["@id"].strip():
            raise ValueError(f"JSON-LD 노드에 문자열 @id 가 필요하다: {path}")
        if node["@id"] in seen:
            raise ValueError(f"JSON-LD @id 가 중복된다: {path}: {node['@id']}")
        seen.add(node["@id"])
    return graph


def output_side(wg: str) -> tuple[set[str], dict[str, str]] | None:
    """산출의 회의 식별자 집합과 TDoc별 presentedAt 매핑을 반환한다."""
    # WG의 TSG와 Phase-1 산출 경로는 axis 레지스트리에서 함께 조회한다.
    base = axis.tree_path("ontology_instances", wg=wg, phase=1, root=PROJECT_ROOT)
    meetings_path, tdocs_path = base / "meetings.jsonld", base / "tdocs.jsonld"
    if not meetings_path.exists() and not tdocs_path.exists():
        return None
    meetings = {n["@id"] for n in jsonld_nodes(meetings_path, required=True)}
    tdocs = {}
    for node in jsonld_nodes(tdocs_path, required=True):
        if not isinstance(node.get("presentedAt"), str) or not node["presentedAt"].strip():
            raise ValueError(f"TDoc 에 문자열 presentedAt 이 필요하다: {tdocs_path}: {node['@id']}")
        tdocs[node["@id"]] = node["presentedAt"]
    if not meetings or not tdocs:
        raise ValueError(f"phase-1 회의 또는 TDoc 신원이 0건입니다: {wg}")
    return meetings, tdocs


def report_side(wg: str) -> set[str]:
    """phase-2 산출이 회의를 적어 둔 TDoc(요약·세션 노트). 산출이 없는 WG 는 빈 집합."""
    base = axis.tree_path("ontology_instances", wg=wg, phase=2, root=PROJECT_ROOT)
    return {
        n["@id"]
        for name in ("summaries.jsonld", "session_notes.jsonld")
        for n in jsonld_nodes(base / name)
        if n.get("meeting")
    }


def kg_side(wg: str) -> dict:
    pw = credentials.neo4j_password()
    driver = GraphDatabase.driver(
        f"bolt://localhost:{BOLT_PORTS[wg]}",
        auth=("neo4j", pw),
        warn_notification_severity="OFF",
    )
    try:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            meetings = {r["id"] for r in session.run("MATCH (m:Meeting) RETURN m.id AS id") if r["id"]}
            tdocs = {
                r["id"]: (r["declared"], r["by"])
                for r in session.run(
                    "MATCH (t:Tdoc) WHERE t.id IS NOT NULL "
                    "RETURN t.id AS id, t._presentedAt AS declared, t._createdBy AS by"
                )
            }
            stale = [
                f"{r['t']}→{r['m']}"
                for r in session.run(
                    "MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting) "
                    "WHERE (t._presentedAt IS NOT NULL OR t._reportedAt IS NOT NULL) "
                    "AND m.id <> coalesce(t._presentedAt, '') "
                    "AND NOT m.id IN coalesce(t._reportedAt, []) "
                    "RETURN t.id AS t, m.id AS m"
                )
            ]
            missing = [
                r["t"]
                for r in session.run(
                    "MATCH (t:Tdoc) WHERE t.id IS NOT NULL AND t._presentedAt IS NOT NULL "
                    "AND NOT (t)-[:PRESENTED_AT]->(:Meeting {id: t._presentedAt}) "
                    "RETURN t.id AS t"
                )
            ]
            reported = {
                r["t"]
                for r in session.run(
                    "MATCH (t:Tdoc) WHERE t.id IS NOT NULL AND t._reportedAt IS NOT NULL "
                    "RETURN t.id AS t"
                )
            }
            report_missing = [
                f"{r['t']}→{r['m']}"
                for r in session.run(
                    "MATCH (t:Tdoc) WHERE t.id IS NOT NULL AND t._reportedAt IS NOT NULL "
                    "UNWIND t._reportedAt AS mid "
                    "WITH t, mid WHERE NOT (t)-[:PRESENTED_AT]->(:Meeting {id: mid}) "
                    "RETURN t.id AS t, mid AS m"
                )
            ]
            report_only = session.run(
                "MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting) "
                "WHERE m.id IN coalesce(t._reportedAt, []) "
                "AND m.id <> coalesce(t._presentedAt, '') "
                "RETURN count(*) AS c"
            ).single()["c"]
    finally:
        driver.close()
    return {
        "meetings": meetings,
        "tdocs": tdocs,
        "stale": stale,
        "missing": missing,
        "reported": reported,
        "report_missing": report_missing,
        "report_only": report_only,
    }


def survey() -> tuple[dict[str, dict[str, list[str]]], list[str]]:
    observed: dict[str, dict[str, list[str]]] = {}
    skipped: list[str] = []
    observed_tdocs = 0
    for wg in BOLT_PORTS:
        out = output_side(wg)
        if out is None:
            skipped.append(wg)
            print(f"⚠ [{wg}] phase-1 산출이 없어 판정 대상이 아니다")
            continue
        out_meetings, out_tdocs = out
        observed_tdocs += len(out_tdocs)
        kg = kg_side(wg)
        reported_out = report_side(wg)

        found = {cls: [] for cls in CLASSES}
        found["meeting_absent"] = sorted(out_meetings - kg["meetings"])
        found["tdoc_absent"] = sorted(set(out_tdocs) - set(kg["tdocs"]))
        found["attribution_drift"] = sorted(
            f"{tid}|{declared}|{kg['tdocs'][tid][0]}"
            for tid, declared in out_tdocs.items()
            if tid in kg["tdocs"] and kg["tdocs"][tid][0] != declared
        )
        found["stale_edge"] = sorted(kg["stale"])
        found["edge_missing"] = sorted(kg["missing"])
        found["report_declaration_absent"] = sorted(reported_out - kg["reported"])
        found["report_edge_missing"] = sorted(kg["report_missing"])
        found["unaccounted_node"] = sorted(
            tid for tid, (_, by) in kg["tdocs"].items() if tid not in out_tdocs and not by
        )
        attributed = set(out_tdocs.values())
        found["dangling_attribution"] = sorted(attributed - out_meetings)
        found["meeting_without_tdoc"] = sorted(out_meetings - attributed)

        total = sum(len(v) for v in found.values())
        mark = "✅" if total == 0 else "🔴"
        print(
            f"{mark} [{wg}] 산출 회의 {len(out_meetings)} / TDoc {len(out_tdocs):,} · "
            + " · ".join(f"{LABEL[c]} {len(found[c]):,}" for c in CLASSES)
        )
        for cls in CLASSES:
            if found[cls]:
                shown = ", ".join(found[cls][:5])
                print(f"     {LABEL[cls]}: {shown}" + (" …" if len(found[cls]) > 5 else ""))

        if kg["report_only"]:
            print(f"     정보: phase-1 선언 밖에서 보고 선언만이 붙든 간선 {kg['report_only']:,}")

        observed[wg] = {c: found[c] for c in CLASSES if found[c]}
    if not observed_tdocs:
        raise RuntimeError("검사한 phase-1 산출 TDoc 신원이 0건입니다")
    return observed, skipped


def _baseline_known(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("known"), dict):
        raise ValueError("baseline known 은 WG별 객체여야 한다")
    for wg, classes in data["known"].items():
        if not isinstance(wg, str) or not wg.strip() or not isinstance(classes, dict):
            raise ValueError("baseline WG 이름과 결함 객체가 필요하다")
        if set(classes) - set(CLASSES):
            raise ValueError(f"baseline 에 알 수 없는 결함 부류가 있다: {wg}")
        for name, identities in classes.items():
            if not isinstance(identities, list) or any(
                    not isinstance(value, str) or not value.strip() for value in identities):
                raise ValueError(f"baseline 결함 신원은 문자열 배열이어야 한다: {wg}/{name}")
            if len(set(identities)) != len(identities):
                raise ValueError(f"baseline 결함 신원이 중복된다: {wg}/{name}")
    return data["known"]


def _run(freeze: bool) -> int:
    observed, skipped = survey()
    total = sum(len(v) for wg in observed.values() for v in wg.values())

    if freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, {"known": observed})
        print(f"\n동결: {BASELINE.relative_to(PROJECT_ROOT)} — 알려진 어긋남 {total:,}건을 신원으로 기록")
        return 0

    if not BASELINE.exists():
        print(f"\n🔴 baseline 이 없다: {BASELINE.relative_to(PROJECT_ROOT)} — --freeze 로 먼저 얼릴 것")
        return 1

    base = _baseline_known(BASELINE)
    drift = 0
    if set(base) != set(observed):
        print(f"🔴 baseline 과 관측 WG 가 다르다: baseline={sorted(base)}, 관측={sorted(observed)}")
        drift += 1
    for wg in sorted(set(base) | set(observed)):
        for cls in CLASSES:
            before = set(base.get(wg, {}).get(cls, []))
            now = set(observed.get(wg, {}).get(cls, []))
            added, gone = sorted(now - before), sorted(before - now)
            if added:
                print(
                    f"🔴 [{wg}] baseline 에 없던 {LABEL[cls]} {len(added)}: {', '.join(added[:5])}"
                    + (" …" if len(added) > 5 else "")
                )
                drift += 1
            if gone:
                print(
                    f"🔴 [{wg}] baseline 에 있던 {LABEL[cls]} 가 사라짐 {len(gone)}: {', '.join(gone[:5])}"
                    + (" …" if len(gone) > 5 else "")
                    + " — 수리했다면 --freeze 로 다시 얼릴 것"
                )
                drift += 1

    if drift:
        print(f"\n🔴 baseline 대비 표류 {drift}건")
        return 1

    print(
        f"\n✅ phase-1 산출과 적재본의 어긋남 {total:,}건이 baseline 과 동일"
        + (f" (판정 대상 아님: {', '.join(skipped)})" if skipped else "")
    )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true", help="현 실측을 baseline 으로 동결")
    args = ap.parse_args()

    try:
        return _run(args.freeze)
    except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
        print(f"🔴 {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
