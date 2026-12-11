#!/usr/bin/env python3
"""KG 회의 노드와 VectorDB 청크의 회의 식별자를 대조합니다.

meetingNumber, canonicalMeetingNumber, payload.meetingId는 전자회의 표시와
bis 표기가 다를 수 있습니다. meeting_id_normalization.md §3의 정규화 규칙으로
비교하되, 개최 형식은 디스크에 보관한 공식 회의 폴더와 별도로 대조합니다.

검사 항목:
  A. meetingNumber의 정규화 결과와 canonicalMeetingNumber의 불일치.
  B. 같은 정규화 식별자를 갖는 중복 회의 노드.
  C. 정규화 후에도 KG 회의에 대응하지 않는 VectorDB meetingId.
  D. VectorDB 청크가 없는 KG 회의. --strict에서만 실패로 처리합니다.
  E. meetingNumber의 개최 형식과 공식 회의 폴더가 나타내는 형식의 불일치.

A·B·C·E, KG 회의 0건, 잘못된 식별자·집계, 중복 facet 키는 종료 코드 1입니다.
VectorDB는 exact facet으로 meetingId별 포인트 수를 조회합니다. 응답이 facet
한도에 닿으면 전체 분포인지 확인할 수 없으므로 실패합니다.

TDoc이 한 건 이상 있고 모두 withdrawn인 노드는 중복 회의 검사 B에서 제외하고
never_held로 따로 보고합니다. TDoc이 없는 노드는 이 제외 조건에 해당하지 않습니다.
디스크에 대응 폴더가 없는 회의는 개최 형식 검사 E에서 비교하지 않습니다.

이 모듈은 회의 식별자를 정규화하며, Phase-10은 FTP 폴더 이름을 정규화합니다.
두 함수의 입력 형식이 다르므로 이 모듈은 식별자용 규칙을 별도로 유지합니다.

사용:
    python3 check_meeting_consistency.py [--wg RAN3] [--strict]"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

try:
    from neo4j import GraphDatabase, READ_ACCESS
except ImportError as exc:  # pragma: no cover
    print(f"[ERR] missing dependency: {exc}", file=sys.stderr)
    sys.exit(2)

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 공통 credentials 모듈로 자격증명을 읽습니다. 별도의 평문 기본값은 두지 않습니다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
#: WG별 Bolt 포트는 레지스트리에서 조회합니다.
COVERED_TSGS = ("RAN",)
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS)
QDRANT = "http://localhost:6333"
FACET_LIMIT = 1000


def canonical_meeting_id(mid: str) -> str:
    """meeting_id_normalization.md §3에 따라 회의 식별자를 정규화합니다.

    전자회의 표시를 제거하고 bis를 소문자·구분자 없는 형태로 통일합니다.

        RAN1#100-e   → RAN1#100
        RAN3#121-bis → RAN3#121bis
        RAN4#78Bis   → RAN4#78bis
        RAN4#101-bis-e → RAN4#101bis

    잘못 생성된 식별자는 자동 보정하지 않습니다. 예를 들어 RAN4#94_eBis의
    내부 e 표시는 유지해 생성 단계의 형식 오류를 별도로 확인할 수 있게 합니다.
    """
    s = mid.strip()
    s = re.sub(r"[-_](?:e|E|Electronic)$", "", s)
    s = re.sub(r"[-_]?[Bb][Ii][Ss]", "bis", s)
    s = re.sub(r"[-_](?:e|E|Electronic)$", "", s)
    return s


# 폴더 이름의 전자회의 표시는 bis 앞에도 올 수 있으므로 접미사만 검사하지 않습니다.
_E_MARK = re.compile(r"(^|[-_])e($|[-_]|(?=bis))")


def _held_facts(rest: str) -> tuple[bool, bool]:
    """회의 번호 뒤 문자열에서 (bis 여부, 전자회의 여부)를 반환합니다.

    RAN1 은 bis 를 `b` 한 글자로 적고(`124b`), 나머지 WG 는 `bis`/`Bis`/`BIS` 로 적는다.
    """
    r = rest.lower()
    bis = bool(re.search(r"bis", r)) or bool(re.match(r"^b($|[^a-z0-9])", r))
    return bis, bool(_E_MARK.search(r)) or "electronic" in r


def folder_facts(wg: str) -> dict[tuple[int, bool], list[str]]:
    """공식 회의 폴더를 (회의 번호, bis 여부)별로 묶어 반환합니다.

    같은 회의를 나타내는 폴더가 여러 개면 모두 보관해 개최 형식을 비교합니다.
    """
    src = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="source")
    out: dict[tuple[int, bool], list[str]] = {}
    if not src.is_dir():
        return out
    for d in sorted(src.iterdir()):
        if not d.is_dir():
            continue
        name = d.name
        # WG별 공식 폴더 접두사를 레지스트리에서 읽어 다른 TSG의 형식과 혼동하지 않습니다.
        stripped = axis.strip_meeting_prefix(name, wg)
        if stripped is None:    # 이 WG 의 회의 폴더가 아니다
            continue
        s = stripped.lstrip("_")
        if "cancel" in s.lower():   # 취소된 회의는 열린 적이 없다
            continue
        m = re.match(r"(\d+)(.*)$", s)
        if not m:                   # `TSGR1_AH`, `TSGR5_WorkShop…` — 회의가 아니다
            continue
        bis, _ = _held_facts(m.group(2))
        out.setdefault((int(m.group(1)), bis), []).append(name)
    return out


def held_claim(meeting_number: str, wg: str) -> tuple[int, bool, bool] | None:
    """보관된 회의 식별자에서 (번호, bis 여부, 전자회의 여부)를 반환합니다.

    지정 WG의 접두사와 번호가 일치하지 않으면 None을 반환합니다.
    """
    m = re.match(rf"{re.escape(wg)}#(\d+)(.*)$", meeting_number or "")
    if not m:
        return None
    bis, e = _held_facts(m.group(2))
    return int(m.group(1)), bis, e


def kg_meetings(wg: str) -> list[dict]:
    pw = credentials.neo4j_password()
    driver = GraphDatabase.driver(f"bolt://localhost:{BOLT_PORTS[wg]}", auth=("neo4j", pw))
    try:
        with driver.session(default_access_mode=READ_ACCESS) as s:
            nodes = [dict(r) for r in s.run(
                "MATCH (m:Meeting) OPTIONAL MATCH (t:Tdoc)-[:PRESENTED_AT]->(m) "
                "RETURN coalesce(m.meetingNumber,'') AS number, "
                "coalesce(m.canonicalMeetingNumber,'') AS canonical, coalesce(m.id,'') AS id, "
                "count(t) AS tdocs, "
                "count(CASE WHEN coalesce(t.status,'') <> 'withdrawn' THEN t END) AS live")]
    finally:
        driver.close()
    identifiers = set()
    for node in nodes:
        for field in ("number", "canonical", "id"):
            if not isinstance(node.get(field), str) or not node[field].strip():
                raise ValueError(f"KG meeting {field} must be nonempty text")
        if node["id"] in identifiers:
            raise ValueError(f"Duplicate KG meeting id: {node['id']}")
        identifiers.add(node["id"])
        for field in ("tdocs", "live"):
            if type(node.get(field)) is not int or node[field] < 0:
                raise ValueError(f"KG meeting {field} must be a nonnegative integer")
        if node["live"] > node["tdocs"]:
            raise ValueError("KG live Tdocs exceed total Tdocs")
    return nodes


def vdb_meeting_ids(wg: str) -> dict[str, int]:
    """컬렉션 전체의 meetingId 분포. facet 은 표본이 아니라 전수를 센다."""
    body = json.dumps({"key": "meetingId", "limit": FACET_LIMIT, "exact": True}).encode()
    req = urllib.request.Request(
        f"{QDRANT}/collections/{axis.qdrant_collection(wg, 'tdoc_chunks')}/facet",
        data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        hits = json.load(r)["result"]["hits"]
    if not isinstance(hits, list) or len(hits) >= FACET_LIMIT:
        raise ValueError("Meeting facet is malformed or reaches its observation limit")
    meetings = {}
    for hit in hits:
        if not isinstance(hit, dict):
            raise ValueError("Meeting facet entry must be an object")
        mid, count = hit.get("value"), hit.get("count")
        if not isinstance(mid, str) or not mid.strip():
            raise ValueError("Meeting facet identity must be nonempty text")
        if type(count) is not int or count <= 0:
            raise ValueError("Meeting facet count must be a positive integer")
        if mid in meetings:
            raise ValueError(f"Duplicate meeting facet identity: {mid}")
        meetings[mid] = count
    return meetings


def check_wg(wg: str) -> dict:
    nodes = kg_meetings(wg)
    if not nodes:
        raise ValueError("KG meeting observation is empty")
    vdb = vdb_meeting_ids(wg)

    field_mismatch = [n for n in nodes if canonical_meeting_id(n["number"]) != n["canonical"]]

    # canonical 필드도 정규화한 뒤 묶어, 필드 형식 불일치와 회의 노드 중복을 각각 확인합니다.
    by_canon: defaultdict[str, list[dict]] = defaultdict(list)
    for n in nodes:
        by_canon[canonical_meeting_id(n["canonical"] or n["number"])].append(n)
    # TDoc이 존재하고 전부 withdrawn인 노드는 중복 회의 집계에서 제외합니다.
    never_held = [n for n in nodes if n["tdocs"] and not n["live"]]
    held_ids = {n["id"] for n in nodes} - {n["id"] for n in never_held}
    duplicates = {c: sorted(x["id"] for x in v) for c, v in by_canon.items()
                  if len([x for x in v if x["id"] in held_ids]) > 1}

    kg_canon = set(by_canon)
    vdb_canon: defaultdict[str, int] = defaultdict(int)
    aliases: defaultdict[str, set[str]] = defaultdict(set)
    for mid, count in vdb.items():
        canonical = canonical_meeting_id(mid)
        vdb_canon[canonical] += count
        aliases[canonical].add(mid)

    unmatched = {mid: c for mid, c in vdb.items() if canonical_meeting_id(mid) not in kg_canon}
    chunkless = sorted(c for c in kg_canon if c not in vdb_canon)

    # 여러 별칭에 청크가 나뉘면 단일 meetingId 필터로 전체를 조회할 수 없어 따로 보고합니다.
    # 모두 withdrawn인 별도 회의 노드의 이름은 이 별칭 비교에서 제외합니다.
    never_names = {n["number"] for n in never_held}
    split = {c: sorted(names) for c, names in aliases.items() if len(names - never_names) > 1}

    # E. 보관된 식별자의 개최 형식을 공식 회의 폴더의 표기와 대조합니다.
    disk = folder_facts(wg)
    held_wrong = []
    for n in nodes:
        claim = held_claim(n["number"], wg)
        if claim is None:
            continue
        num, bis, claims_e = claim
        folders = disk.get((num, bis))
        if not folders:             # 회의 폴더가 없으면 E의 폴더·KG 대조는 수행하지 않는다
            continue
        marks = [_held_facts(f)[1] for f in folders]
        if claims_e and not any(marks):
            held_wrong.append({"number": n["number"], "id": n["id"],
                               "claim": "e-meeting", "folders": folders})
        elif not claims_e and all(marks):
            held_wrong.append({"number": n["number"], "id": n["id"],
                               "claim": "대면", "folders": folders})

    return {
        "wg": wg,
        "kg_nodes": len(nodes),
        "vdb_meeting_ids": len(vdb),
        "vdb_points": sum(vdb.values()),
        "field_mismatch": [{"number": n["number"], "canonical": n["canonical"],
                            "rule": canonical_meeting_id(n["number"]), "id": n["id"]}
                           for n in field_mismatch],
        "duplicate_canonical": duplicates,
        "never_held": [{"id": n["id"], "number": n["number"], "tdocs": n["tdocs"]}
                       for n in never_held],
        "unmatched_vdb": unmatched,
        "chunkless_kg": chunkless,
        "split_names": split,
        "held_form_wrong": held_wrong,
        "blocking": len(field_mismatch) + len(duplicates) + len(unmatched) + len(held_wrong),
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", choices=list(BOLT_PORTS) + ["ALL"], default="ALL")
    ap.add_argument("--strict", action="store_true",
                    help="청크가 0인 회의 노드(D)도 실패로 셈한다")
    args = ap.parse_args(argv[1:])

    targets = list(BOLT_PORTS) if args.wg == "ALL" else [args.wg]
    results, blocking, warn = [], 0, 0

    for wg in targets:
        try:
            r = check_wg(wg)
        except Exception as exc:
            print(f"[{wg}] ERROR: {exc}")
            results.append({"wg": wg, "error": str(exc)})
            blocking += 1
            continue
        results.append(r)
        blocking += r["blocking"]
        warn += len(r["chunkless_kg"])
        mark = "🔴" if r["blocking"] else ("🟡" if r["chunkless_kg"] else "✅")
        print(f"\n{mark} [{wg}] KG 회의 {r['kg_nodes']} · VDB meetingId {r['vdb_meeting_ids']} "
              f"(포인트 {r['vdb_points']})")
        for m in r["field_mismatch"]:
            print(f"  🔴 KG 내부 불일치: meetingNumber={m['number']!r} → 규칙 {m['rule']!r} "
                  f"이나 canonicalMeetingNumber={m['canonical']!r} ({m['id']})")
        for c, ids in r["duplicate_canonical"].items():
            print(f"  🔴 한 회의가 두 노드로: {c} → {ids}")
        for n in r["never_held"]:
            print(f"  ℹ️ 열리지 않은 회의 노드(Tdoc {n['tdocs']}건 모두 withdrawn): "
                  f"{n['number']!r} ({n['id']}) — 중복 계수에서 뺐다")
        for mid, n in sorted(r["unmatched_vdb"].items(), key=lambda x: -x[1]):
            print(f"  🔴 VDB 청크 {n}개가 KG 에 없는 회의 이름 {mid!r} "
                  f"(정규화 {canonical_meeting_id(mid)!r})")
        for c, names in r["split_names"].items():
            print(f"  🟡 한 회의가 VDB 안에서 두 이름으로: {c} → {names}")
        for h in r.get("held_form_wrong", []):
            print(f"  🔴 보유형이 사실과 다름: meetingNumber={h['number']!r} 는 "
                  f"{h['claim']} 을 주장하나 폴더는 {h['folders']} ({h['id']})")
        if r["chunkless_kg"]:
            print(f"  🟡 청크 0인 회의 {len(r['chunkless_kg'])}: {r['chunkless_kg'][:8]}")
        if not r["blocking"] and not r["chunkless_kg"] and not r["split_names"]:
            print("  ✅ 정규화 후 KG↔VDB 회의가 완전히 대응한다")

    out = PROJECT_ROOT / "logs" / "common" / "data-integrity" / "meeting_consistency_check.json"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(out, results)
    except OSError as exc:
        print(f"[ERROR] 기록 저장 실패: {exc}")
        return 1
    print(f"\n기록: {out.relative_to(PROJECT_ROOT)}")

    if blocking:
        print(f"🔴 정규화해도 맞지 않는 자리 {blocking}건")
        return 1
    if warn and args.strict:
        print(f"🔴 --strict: 청크 0인 회의 {warn}건")
        return 1
    print(f"✅ 차단 사유 없음 (청크 0인 회의 {warn}건은 보고만)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
